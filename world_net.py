#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""world_net.py — organisms that carry a trained transformer in their genome.

Each organism's genome now contains:
  * arch     — d, mlp multiplier, layers, learning rate  (evolvable)
  * weights  — the trained attention parameters, float64 (evolvable)
  * memory   — a replay buffer of past (sequence, answer) pairs (retention)
  * the usual economics: eff, brood, diet, mu, and a habitat coordinate

Life cycle, one generation after another:
  1. load brain, train `steps` on fresh batches AND on its own stored memory
  2. the world measures held-out accuracy (new data) and retention accuracy
     (the data it kept from earlier generations)
  3. energy buys reproduction; the child inherits the weights, mutated
  4. a hunter may steal a neighbour's brain wholesale — foreign weights only

Import is allowed (numpy), which the old world forbade. The network is used by
the environment, not by the organisms: word statistics are fetched once and the
task is sampled from them. Organisms never get a socket — a mutated child could
otherwise send your files anywhere, and nothing about this experiment needs it.

Usage: python3 world_net.py --gens 25 --K 12 --net
       python3 world_net.py --control train    # one brain, no evolution: the baseline
       python3 world_net.py --control drift    # same world, survivors drawn by lottery
       python3 world_net.py --control floor    # the lottery, but a brain below the energy floor starves
       python3 world_net.py --control grow     # one brain that adds a layer when it stops improving
       python3 world_net.py --control line     # one lineage: each life a mutated child, no selection
       python3 world_net.py --seed 8 --out runs/s8    # a folder per run: several can run at once
       python3 world_net.py --help             # every flag
"""
import argparse
import base64
import hashlib
import io
import json
import math
import random
import re
import shutil
import subprocess
import sys
import time
from collections import Counter
from functools import lru_cache
from pathlib import Path

import numpy as np

import pill

ROOT = Path(__file__).resolve().parent
CORPUS = ROOT / "corpus.txt"

COST = 5
UPKEEP = 6.0
EFF_EXP = 0.5
HUNT_COST = 4
HUNT_SHARE = 0.45
MAXITER_0 = 60
MAXITER_STEP = 3
KIN_DEPTH = 2      # kin = share a parent or grandparent; the whole tree is one family
FOREIGN = 0.10     # relative weight distance; siblings ~0.06, second cousins ~0.12
ARCH_MU = 0.02     # chance per birth that the architecture mutates (--arch-mu)
MAX_LAYERS = 3     # cap on attention blocks (--max-layers)
MAX_HOPS = pill.MAXHOPS   # deepest era in a hop schedule; accuracy is logged at each depth
MOMENTUM = 0.0     # SGD momentum inside a life (--momentum); 0 is the paper's learner
RANK = "energy"    # what survival ranks (--rank): energy (the paper), gain (this life's
                   # net gain, without inherited wealth), score (this life's points only),
                   # exact (those points before they are rounded)
QUESTIONS = 128    # held-out questions a life's accuracy is measured on (--questions)
SINGLE = ("train", "grow", "line")   # --control: one brain at a time, never culled, never hunted
GROW_GAIN = 0.05   # --control grow: a life is progress if it beats its era's best accuracy by more than this
SOLVED = 0.9       # --control grow: ...or if it reaches this; a brain that has solved its task does not grow
RANKS = {"energy": lambda r: (-r["energy"], -r["acc"]),
         "gain": lambda r: (-r["gain"], -r["energy"]),
         "score": lambda r: (-r["pts"], -r["energy"]),
         "exact": lambda r: (-r["exact"], -r["energy"])}
IMMUNE_ARMS = ("none", "vertical", "horizontal", "both", "sham", "fixed", "peace")   # --immune: immune_world.ARMS
# --immune's parameters, each refused without it: the flag, the immune_world.ImmuneParams field it sets, its type
# and what it is. A flag not given leaves its field at the default, the value fixed a priori (spec §5.5).
IMMUNE_FLAGS = (
    ("--attack-rate", "attack_rate", float, "the chance that an organism is attacked in a round (0.3)"),
    ("--attack-rounds", "rounds", int, "attack rounds a generation, 3 to 16 (3)"),
    ("--attack-b0", "b0", float, "the attacker's budget in bits at generation 0 (8)"),
    ("--attack-double", "double_every", float, "the attacker's budget doubles every so many generations (3)"),
    ("--quantum-gen", "quantum_gen", int, "the first generation of the quantum era (15)"),
    ("--quantum-ramp", "quantum_ramp", int, "generations over which quantum attacks take over; 0 is a cliff (0)"),
    ("--forge-rate", "forge_rate", float, "the chance of a forged offer to an organism open to one (the attack rate)"),
    ("--breach-loss", "breach_loss", float, "the share of its energy a breach takes (0.2)"),
    ("--breach-poison", "breach_poison", int, "wrong-labelled exemplars a breach slips into memory (2)"),
    ("--immune-upkeep", "upkeep", float, "energy per byte of a cassette's signature, each life (0.05)"),
    ("--immune-offer", "offer_cost", int, "what a donor pays for an offer (1)"),
    ("--bits-mu", "bits_mu", float, "the chance at birth that a cassette's bits move (0.2)"),
    ("--scheme-mu", "scheme_mu", float, "the chance at birth that a cassette's scheme changes (0.05)"))

SEED = {
    "id": "n000-root",
    "gen": 0,
    "parent": None,
    "energy": 18,
    "mu": 0.16,
    "eff": 1.0,
    "brood": 1,
    "diet": 0.05,
    "cr": -0.75,
    "ci": 0.11,
    "arch": {"d": 32, "mlp": 2, "layers": 2, "lr": 0.05},
    "weights": None,
    "memory": [],
    "lineage": ["n000-root"],
}


# ---------------------------------------------------------------- encoding
def encode_weights(p):
    buf = io.BytesIO()
    np.savez_compressed(buf, **p)
    return base64.b64encode(buf.getvalue()).decode()


def decode_weights(blob):
    buf = io.BytesIO(base64.b64decode(blob))
    z = np.load(buf)
    return {k: z[k].astype(np.float64) for k in z.files}


# ---------------------------------------------------------------- network
def fetch_corpus(url="https://www.gutenberg.org/files/1342/1342-0.txt", limit=400_000):
    """The environment may use the network. Organisms may not."""
    if CORPUS.exists():
        return CORPUS.read_text(encoding="utf-8", errors="ignore")[:limit]
    try:
        import urllib.request
        with urllib.request.urlopen(url, timeout=20) as fh:
            text = fh.read(limit).decode("utf-8", "ignore")
        CORPUS.write_text(text, encoding="utf-8")
        return text
    except Exception as exc:
        pass
    try:                                  # this machine's python has a broken cert chain
        import subprocess
        raw = subprocess.run(["curl", "-sL", "--max-time", "25", url],
                             capture_output=True).stdout
        if raw:
            text = raw.decode("utf-8", "ignore")[:limit]
            CORPUS.write_text(text, encoding="utf-8")
            return text
    except Exception as exc:
        print("  corpus fetch failed (%s) — synthetic" % exc)
    return None


@lru_cache(maxsize=4)
def letter_stream(text, size=pill.VOCAB):
    """The text's `size` most frequent letters, lowercased, and where each occurs.

    The text is reduced to a stream of just those letters. Returns the letters
    (most frequent first), the stream length, and for each letter the sorted
    positions at which it occurs in the stream. Cached: the corpus is the same
    string on every call, and recounting 400k characters per batch is slow.
    """
    low = text.lower()
    counts = Counter(c for c in low if c.isalpha())
    chars = tuple(sorted(counts, key=lambda c: (-counts[c], c))[:size])
    idx = {c: i for i, c in enumerate(chars)}
    stream = np.array([idx[c] for c in low if c in idx], dtype=np.int64)
    where = tuple(np.flatnonzero(stream == v) for v in range(len(chars)))
    return chars, stream.size, where


def make_task(text, n, rng, seqlen=9):
    """Induction sequences whose token statistics come from real text, if given.

    Vocabulary: the `pill.VOCAB` (12) most frequent letters of the text,
    lowercased. Each sequence starts at a random point in the text and reads
    forward, keeping a letter only the first time it appears, until it holds
    `seqlen-1` distinct letters. The prefix follows the text's order, but
    nothing repeats. As in `pill.make_batch`, the query is one of those
    letters, so it occurs exactly once earlier and the letter after it is the
    only right answer.
    """
    if text:
        chars, size, where = letter_stream(text)
        m = seqlen - 1
        if len(chars) >= m and size > 4096:
            # starts at or before the m-th latest final occurrence still have m
            # distinct letters ahead of them; later starts do not
            last = sorted((int(w[-1]) for w in where), reverse=True)[m - 1]
            j = rng.integers(0, last + 1, size=n)
            nxt = np.full((len(chars), n), size, dtype=np.int64)
            for v, w in enumerate(where):           # first occurrence of v at or after j
                at = np.searchsorted(w, j)
                ok = at < w.size
                nxt[v, ok] = w[at[ok]]
            prefix = np.argsort(nxt, axis=0, kind="stable")[:m].T   # by first appearance
            k = rng.integers(0, m - 1, size=n)
            rows = np.arange(n)
            x = np.zeros((n, seqlen), dtype=np.int64)
            x[:, :m] = prefix
            x[:, m] = prefix[rows, k]
            y = prefix[rows, k + 1]
            return x, y, len(chars)
    x, y = pill.make_batch(n, rng)
    return x, y, pill.VOCAB


def task(text, n, rng, hops):
    """The environment's task this generation: `hops`-hop induction in a hop
    era (--eras), otherwise the one-hop task of the paper. Each era asks
    only its own depth; old eras survive only in what organisms remember."""
    if hops:
        x, y = pill.make_hops(n, rng, hops)
        return x, y, pill.HOPVOCAB
    return make_task(text, n, rng)


def exemplars_for(text, hops):
    """With --immune: what a breach slips into a memory, before the immune world makes each answer wrong.

    `n` items [sequence, answer] of this generation's task, drawn from `r`,
    the generator the immune world passes, which is always its own.
    """
    return lambda n, r: [[x.tolist(), int(y)] for x, y in zip(*task(text, n, r, hops)[:2])]


def seqlen_for(hops):
    return pill.HOPLEN if hops else pill.SEQLEN


def era_at(eras, gen):
    """Hops asked in generation `gen`: era k lasts eras[k-1] generations, and
    the last era runs on to the end. 0 means no eras: the paper's task."""
    for k, length in enumerate(eras, start=1):
        if gen < length:
            return k
        gen -= length
    return len(eras)


# ---------------------------------------------------------------- habitat
def escape(cr, ci, maxiter):
    zr = zi = 0.0
    for _ in range(maxiter):
        zr, zi = zr * zr - zi * zi + cr, 2.0 * zr * zi + ci
        if zr * zr + zi * zi > 4.0:
            return _
    return maxiter


def fertility(cr, ci, maxiter):
    n = escape(cr, ci, maxiter)
    if n >= maxiter:
        return 0.30
    return round(0.35 + 2.40 * (n / maxiter), 4)


# ---------------------------------------------------------------- mutation
def mutate(g, rng):
    """Brains drift: weights get noise, architecture rarely changes."""
    p = decode_weights(g["weights"])
    arch = dict(g["arch"])

    # architecture mutation: rare, and reshaped rather than wiped
    if rng.random() < ARCH_MU:
        which = rng.choice(["layers", "d", "mlp"])
        if which == "layers":
            arch["layers"] = max(1, min(MAX_LAYERS, arch["layers"] + rng.choice([-1, 1])))
        elif which == "d":
            arch["d"] = int(rng.choice([16, 24, 32, 48]))
        else:
            arch["mlp"] = max(1, min(3, arch["mlp"] + rng.choice([-1, 1])))
        arch = {"d": int(arch["d"]), "mlp": int(arch["mlp"]),
                "layers": int(arch["layers"]), "lr": float(arch["lr"])}
        if not pill.arch_ok(p, arch):
            p = pill.morph(p, g["arch"], arch, rng)  # reshaped, not wiped
    arch["lr"] = float(np.clip(arch["lr"] * np.exp(rng.normal(0, 0.10)), 0.005, 0.12))

    sigma = 0.006 * (1.0 + g["mu"])
    for k in p:
        p[k] = p[k] + rng.normal(0, sigma, p[k].shape)
        if rng.random() < 0.01:                     # occasional hard reset
            p[k] = pill.init_params(arch, rng, p["tok"].shape[0], p["pos"].shape[0])[k]

    g["arch"] = arch
    g["weights"] = encode_weights(p)
    g["mu"] = round(float(np.clip(g["mu"] + rng.normal(0, 0.02), 0.02, 0.60)), 4)
    g["eff"] = round(float(np.clip(g["eff"] * np.exp(rng.normal(0, 0.07)), 0.02, 8.0)), 4)
    g["brood"] = int(max(1, min(3, g["brood"] + rng.choice([0, 0, 0, 1, -1]))))
    g["diet"] = round(float(np.clip(g["diet"] + rng.normal(0, 0.07), 0.0, 1.0)), 3)
    step = 0.004 if rng.random() > 0.08 else 0.05
    g["cr"] = round(g["cr"] + rng.normal(0, step), 7)
    g["ci"] = round(g["ci"] + rng.normal(0, step), 7)

    # retention: the memory buffer is inherited, and it leaks
    mem = [m for m in g.get("memory", []) if rng.random() > 0.08]
    g["memory"] = mem[-32:]
    return g


def kin(a, b):
    """Share an ancestor within KIN_DEPTH generations, self included."""
    n = KIN_DEPTH + 1
    return bool(set(a.get("lineage", [])[-n:]) & set(b.get("lineage", [])[-n:]))


def brain_distance(pa, pb):
    """Relative L2 distance between two brains; different shapes are infinitely far."""
    if set(pa) != set(pb) or any(pa[k].shape != pb[k].shape for k in pa):
        return float("inf")
    diff = np.sqrt(sum(float(((pa[k] - pb[k]) ** 2).sum()) for k in pa))
    na = np.sqrt(sum(float((v * v).sum()) for v in pa.values()))
    nb = np.sqrt(sum(float((v * v).sum()) for v in pb.values()))
    return diff / (0.5 * (na + nb) + 1e-12)


def write_child(parent, energy, outdir, rng, mutant=True, immune=None, gen=0):
    child = {k: (v if not isinstance(v, list) else list(v)) for k, v in parent.items()}
    if mutant:
        child = mutate(child, rng)
    child["gen"] = parent["gen"] + 1
    child["parent"] = parent["id"]
    child["energy"] = max(2, energy)
    while True:                # ids are 16 random bits: if another child has this one, draw again
        child["id"] = "%03d-%04x" % (child["gen"], rng.integers(0, 0xFFFF))
        path = Path(outdir) / (child["id"] + ".json")
        if not path.exists():
            break
    child["lineage"] = (parent["lineage"] + [child["id"]])[-24:]
    if immune is not None:     # --immune: a cassette, key and seal of its own, from generation `gen`'s notary
        immune.bear(parent, child, gen)
    path.write_text(json.dumps(child), encoding="utf-8")
    return child["id"]


# ---------------------------------------------------------------- growing (--control grow)
class Stall:
    """Has a brain stopped getting better?

    A life is progress if its accuracy reaches SOLVED or beats the best of its
    era so far by more than GROW_GAIN. After `patience` lives in a row without
    progress a layer is due, and the count starts again. A new era starts the
    count and the best afresh: the task has changed.
    """

    def __init__(self, patience):
        self.patience, self.era = patience, None

    def due(self, era, acc):
        """Record a life in `era` that ended at accuracy `acc`; True if a layer is due now."""
        if era != self.era:
            self.era, self.best, self.idle = era, 0.0, 0
        progress = acc >= SOLVED or acc > self.best + GROW_GAIN
        self.best = max(self.best, acc)
        self.idle = 0 if progress else self.idle + 1
        if self.idle < self.patience:
            return False
        self.idle = 0
        return True


def grown(g, rng):
    """A copy of a genome with one more attention layer, inserted as the identity (pill.morph)."""
    new = dict(g["arch"], layers=g["arch"]["layers"] + 1)
    return dict(g, arch=new, weights=encode_weights(pill.morph(decode_weights(g["weights"]), g["arch"], new, rng)))


# ---------------------------------------------------------------- provenance
def code_version(names=("pill.py", "world_net.py")):
    """Which code a run was made with, for its config file.

    git's own hash of each of the files that decide a run, `names`: the two
    programs, and with --immune the two modules it imports as well (what `git
    hash-object` prints, so it can be checked against any commit); the commit
    of the checkout this program sits in, if that commit holds those files
    (None outside git, and in someone else's repository); and whether the
    files are the commit's own: False means the run was made with uncommitted
    changes.
    """
    code = {}
    for name in names:
        data = (ROOT / name).read_bytes()
        code[name] = hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()

    def git(*args):
        done = subprocess.run(["git", "-C", str(ROOT)] + list(args), capture_output=True, text=True, timeout=20)
        return done.stdout.strip() if done.returncode == 0 else None

    commit = committed = None
    try:
        commit = git("rev-parse", "HEAD")
        if commit:                                     # here in the commit's tree, or at its top (a copy in a subfolder)
            held = {name: git("rev-parse", "HEAD:./" + name) or git("rev-parse", "HEAD:" + name) for name in code}
            if all(held.values()):
                committed = held == code
            else:
                commit = None                          # a repository that does not hold these programs
    except (OSError, subprocess.SubprocessError):      # no git on this machine
        commit = committed = None
    return dict(code, commit=commit, committed=committed)


# ---------------------------------------------------------------- training
def live(g, rng, text, steps, vocab, hops=0):
    """One organism's generation: train, then be measured.

    With a hop schedule, `hops` is this generation's task depth. Fitness is
    held-out accuracy at that depth; accuracy at every depth up to MAX_HOPS is
    measured too, so the log shows what a brain can still do and cannot yet do.
    """
    arch = g["arch"]
    L = seqlen_for(hops)
    p = decode_weights(g["weights"]) if g["weights"] else pill.init_params(arch, rng, vocab, L)
    if not pill.arch_ok(p, arch):
        p = pill.init_params(arch, rng, vocab, L)

    vel = {k: np.zeros_like(v) for k, v in p.items()} if MOMENTUM else None
    for _ in range(steps):
        xf, yf, _ = task(text, 32, rng, hops)
        mem = g.get("memory") or []
        if mem:
            xm = np.array([m[0] for m in mem], dtype=np.int64)
            ym = np.array([m[1] for m in mem], dtype=np.int64)
            x = np.concatenate([xf, xm])[:64]
            y = np.concatenate([yf, ym])[:64]
        else:
            x, y = xf, yf
        logits, cache = pill.forward(p, x, arch["layers"])
        loss, dlogits, _ = pill.softmax_xent(logits, y)
        grad = pill.backward(p, cache, dlogits, arch["layers"])
        norm = np.sqrt(sum(float((v * v).sum()) for v in grad.values()))
        scale = min(1.0, 1.0 / (norm + 1e-12))
        for k in p:
            if vel is None:
                p[k] = p[k] - arch["lr"] * scale * grad[k]
            else:                                   # velocity starts at zero each life
                vel[k] = MOMENTUM * vel[k] - arch["lr"] * scale * grad[k]
                p[k] = p[k] + vel[k]

    xh, yh, _ = task(text, QUESTIONS, rng, hops)
    acc = pill.accuracy(p, arch, xh, yh)
    ret = 0.0
    mem = g.get("memory") or []
    if len(mem) >= 4:
        xm = np.array([m[0] for m in mem], dtype=np.int64)
        ym = np.array([m[1] for m in mem], dtype=np.int64)
        ret = pill.accuracy(p, arch, xm, ym)
    by_hop = []
    if hops:
        for k in range(1, MAX_HOPS + 1):
            xk, yk = pill.make_hops(128, rng, k)
            by_hop.append(pill.accuracy(p, arch, xk, yk))

    # remember what it just saw, up to 32 exemplars
    mem = (g.get("memory") or [])[-24:] + [[xh[i].tolist(), int(yh[i])] for i in range(8)]
    g["memory"] = mem[-32:]
    g["weights"] = encode_weights(p)
    return g, acc, ret, by_hop


def eras_of(text):
    """--eras 3,12,15: generations of 1 hop, then of 2, then of 3."""
    eras = [int(n) for n in text.split(",")]
    if not 1 <= len(eras) <= MAX_HOPS or min(eras) < 1:
        raise argparse.ArgumentTypeError("takes 1 to %d positive era lengths, e.g. 4,12,16" % MAX_HOPS)
    return eras


def questions_of(text):
    """--questions 1024: how many held-out questions measure a life."""
    n = int(text)
    if n < 8:
        raise argparse.ArgumentTypeError("takes 8 or more: a life remembers eight of the questions it was asked")
    return n


def options():
    """The command line. A flag it does not know stops the run: a mistyped flag
    used to be passed over in silence, and the run went ahead in the default world."""
    p = argparse.ArgumentParser(
        allow_abbrev=False,
        description="Organisms that carry a trained transformer in their genome. "
                    "Without flags this is version 1's world; seed 7 reproduces its run.")
    p.add_argument("--gens", type=int, default=25, help="generations (25)")
    p.add_argument("--K", type=int, default=12, help="the population the world holds near (12)")
    p.add_argument("--steps", type=int, default=800, help="SGD steps in one life (800)")
    p.add_argument("--seed", type=int, default=7, help="fixes every random draw (7)")
    p.add_argument("--eras", type=eras_of, default=[], metavar="N,N,N",
                   help="a world that deepens: generations of 1 hop, then 2, then 3, e.g. 3,12,15")
    p.add_argument("--rank", choices=list(RANKS), default=RANK,
                   help="what survival ranks: energy, this life's gain, this life's points, "
                        "or those points before rounding (energy)")
    p.add_argument("--questions", type=questions_of, default=QUESTIONS, metavar="N",
                   help="held-out questions a life's accuracy is measured on (128)")
    p.add_argument("--momentum", type=float, default=MOMENTUM, help="SGD momentum inside a life (0)")
    p.add_argument("--arch-mu", type=float, default=ARCH_MU,
                   help="chance per birth that the architecture mutates (0.02)")
    p.add_argument("--max-layers", type=int, default=MAX_LAYERS, help="cap on attention blocks (3)")
    p.add_argument("--layers", type=int, default=None, help="the founding brain's depth (2)")
    p.add_argument("--kin", type=int, default=KIN_DEPTH,
                   help="generations back that make two organisms kin (2: a shared parent or grandparent)")
    p.add_argument("--foreign", type=float, default=FOREIGN,
                   help="relative weight distance from which a brain is worth eating (0.10)")
    p.add_argument("--control", choices=("train", "drift", "floor", "grow", "line"), default=None,
                   help="train: one brain, no evolution; drift: the same world, survivors drawn by lottery; "
                        "floor: that lottery, but a brain below the energy floor starves as under selection; "
                        "grow: one brain that adds a layer when it stops improving; "
                        "line: one lineage, each life a mutated child, no selection")
    p.add_argument("--patience", type=int, default=2,
                   help="with --control grow: lives in a row without progress before a layer is added (2)")
    p.add_argument("--net", action="store_true", help="draw the one-hop task from the letters of a real text")
    p.add_argument("--out", type=Path, default=ROOT, metavar="DIR",
                   help="the folder the run writes into (default: this program's own); "
                        "with a folder each, several runs can go at once")
    p.add_argument("--immune", choices=IMMUNE_ARMS, default=None,
                   help="evolve-4: every genome carries a signed defence cassette, under an attacker whose budget "
                        "grows; the arm decides whether a child inherits its parent's cassette and whether "
                        "cassettes pass between organisms (peace: no attacker). Not with --control")
    for flag, field, kind, meaning in IMMUNE_FLAGS:
        p.add_argument(flag, dest=field, type=kind, default=None, help="with --immune: " + meaning)
    pill.refuse_repeats(p, sys.argv[1:])
    opt = p.parse_args()
    given = [(flag, getattr(opt, field)) for flag, field, _, _ in IMMUNE_FLAGS if getattr(opt, field) is not None]
    if given and opt.immune is None:
        p.error("%s needs --immune" % given[0][0])
    if opt.immune is not None and opt.control:
        p.error("--immune runs in the evolving world, not with --control %s" % opt.control)
    # what each value may be. Every one is finite: inf would reach the config as Infinity, or crash the run. More
    # than 16 rounds would spend an organism key: it has 16 leaves, and a resister signs one offer a round with it
    for flag, value in given:
        if not math.isfinite(value):
            p.error("%s takes a finite value, not %s" % (flag, value))
    for flags, ok, rule in ((("--attack-rate", "--forge-rate", "--breach-loss", "--bits-mu", "--scheme-mu"),
                             lambda v: 0 <= v <= 1, "a value from 0 to 1"),
                            (("--attack-rounds",), lambda v: 3 <= v <= 16, "3 to 16"),
                            (("--breach-poison",), lambda v: v >= 1, "1 or more"),
                            (("--attack-b0", "--attack-double"), lambda v: v > 0, "a value above 0"),
                            (("--quantum-gen", "--quantum-ramp", "--immune-upkeep", "--immune-offer"),
                             lambda v: v >= 0, "0 or more")):
        for flag, value in given:
            if flag in flags and not ok(value):
                p.error("%s takes %s, not %s" % (flag, rule, value))
    return opt


def main():
    global KIN_DEPTH, FOREIGN, ARCH_MU, MAX_LAYERS, MOMENTUM, RANK, QUESTIONS
    opt = options()
    gens, K, steps, seed, control = opt.gens, opt.K, opt.steps, opt.seed, opt.control
    eras, layers0, pop0 = opt.eras, opt.layers, 10
    arm, immune = opt.immune, None      # --immune: the arm, and the immune world, built once vocab is known
    KIN_DEPTH, FOREIGN, ARCH_MU, MAX_LAYERS = opt.kin, opt.foreign, opt.arch_mu, opt.max_layers
    MOMENTUM, RANK, QUESTIONS = opt.momentum, opt.rank, opt.questions
    text = None
    if opt.net:
        text = fetch_corpus()
        print("corpus: %s" % ("fetched %d chars" % len(text) if text else "synthetic"))
        if text:
            print("task letters: %s" % "".join(letter_stream(text)[0]))

    tag = "-" + control if control else ""
    if arm is not None:                 # never with --control: options() refuses it
        tag = "-immune-" + arm
    out = opt.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    POP, DEAD = out / ("net_pop" + tag), out / ("net_dead" + tag)
    LOG, REPORT = out / ("net_world%s.jsonl" % tag), out / ("net_report%s.md" % tag)
    ORGS, CONFIG = out / ("net_organisms%s.jsonl" % tag), out / ("net_config%s.json" % tag)
    if control in SINGLE:
        pop0 = 1                     # one brain at a time: never culled, never hunted
    stall = Stall(opt.patience) if control == "grow" else None

    rng = np.random.default_rng(seed)
    for d in (POP, DEAD):
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True)
    LOG.unlink(missing_ok=True)

    cur = POP / "gen000"
    cur.mkdir(parents=True)
    vocab = pill.HOPVOCAB if eras else pill.VOCAB
    if arm is not None:                 # imported only here: a run without --immune needs pill.py and this file alone
        from immune_world import ImmuneParams, ImmuneWorld
        given = {field: getattr(opt, field) for _, field, _, _ in IMMUNE_FLAGS if getattr(opt, field) is not None}
        immune = ImmuneWorld(ImmuneParams(arm, gens=gens, K=K, **given), seed, vocab, kin,
                             out / ("net_trapdoors%s.jsonl" % tag))   # the runner's ledger, never in the population
        immune.begin(0)
    root = dict(SEED)
    if layers0:
        root["arch"] = dict(SEED["arch"], layers=layers0)
    root["weights"] = encode_weights(
        pill.init_params(root["arch"], rng, vocab, seqlen_for(1 if eras else 0)))
    if immune is not None:
        immune.found(root)
    (cur / "n000-root.json").write_text(json.dumps(root), encoding="utf-8")
    for _ in range(pop0 - 1):
        write_child(root, 12, cur, rng, immune=immune, gen=0)
    print("primordial soup: %d brains, the founder has %d layers%s%s"
          % (pop0, root["arch"]["layers"],
             " | control arm: %s" % control if control else "",
             " | eras of %s generations at 1..%d hops" % ("/".join(map(str, eras)), len(eras))
             if eras else ""))

    CONFIG.write_text(json.dumps({
        "gens": gens, "K": K, "steps": steps, "seed": seed, "control": control, "eras": eras,
        "momentum": MOMENTUM, "arch_mu": ARCH_MU, "max_layers": MAX_LAYERS, "rank": RANK,
        "questions": QUESTIONS,
        "founder_layers": root["arch"]["layers"], "kin": KIN_DEPTH, "foreign": FOREIGN,
        "net": text is not None, **({"patience": opt.patience} if control == "grow" else {}),
        **({"immune": immune.config()} if immune is not None else {}),
        "code": code_version() if immune is None else code_version(
            ("pill.py", "world_net.py", "immune.py", "immune_world.py")),
        "python": "%d.%d.%d" % sys.version_info[:3], "numpy": np.__version__,
        "started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}, indent=1), encoding="utf-8")
    hist, log = [], open(LOG, "w", encoding="utf-8")
    orgs = open(ORGS, "w", encoding="utf-8")       # every organism, every generation
    t0 = time.time()

    for gen in range(gens):
        maxiter = MAXITER_0 + gen * MAXITER_STEP
        hops = era_at(eras, gen)
        files = sorted(cur.glob("*.json"))
        if not files:
            print("EXTINCTION at gen %d" % gen)
            break
        if immune is not None:
            immune.begin(gen)

        # predation: steal a foreign brain
        gmap = {f: json.loads(f.read_text(encoding="utf-8")) for f in files}
        brains = {f: decode_weights(gmap[f]["weights"]) for f in files}
        energy = {f: gmap[f].get("energy", 0) for f in files}
        hunts = refused_kin = refused_clone = 0
        hunted = set()
        for f in files:
            g = gmap[f]
            if len(files) < 2 or rng.random() >= g.get("diet", 0.0):
                continue
            strangers = [x for x in files if x != f and not kin(g, gmap[x])]
            prey = [x for x in strangers if brain_distance(brains[f], brains[x]) >= FOREIGN]
            if not prey:
                if strangers:
                    refused_clone += 1        # unrelated by descent, same brain: nothing to gain
                else:
                    refused_kin += 1
                continue
            victim = prey[int(rng.integers(0, len(prey)))]
            share = int(energy[victim] * HUNT_SHARE)
            if share < 2:
                continue
            energy[f] += share - HUNT_COST
            energy[victim] -= share
            g["weights"] = gmap[victim]["weights"]     # the brain is eaten
            g["arch"] = dict(gmap[victim]["arch"])
            brains[f] = brains[victim]
            hunted.add(f)
            hunts += 1
        if immune is not None:              # a hunter's brain is not the one it was sealed with; then the rounds
            for f in sorted(hunted):
                immune.reseal(gmap[f])
            immune.rounds(gen, files, gmap, energy, exemplars_for(text, hops))

        rows = []
        for f in files:
            g = gmap[f]
            g, acc, ret, by_hop = live(g, rng, text, steps, vocab, hops)
            gmap[f] = g
            imm_cost = 0
            if immune is not None:          # a life changes brain and memory: sealed again, and its cassette paid
                immune.reseal(g)
                imm_cost = immune.upkeep(g)
            fert = fertility(g["cr"], g["ci"], maxiter)
            pts = round(acc * 24) + round(ret * 4)
            exact = acc * 24 + ret * 4          # the same points before rounding (--rank exact)
            if f in hunted:
                pts = round(pts * 0.6)          # hunting costs foraging time
                exact *= 0.6
            gain = max(0.0, pts * fert * (g["eff"] ** EFF_EXP))
            cost = UPKEEP * (g["eff"] ** 2)
            rows.append({"file": f, "g": g, "acc": acc, "ret": ret, "by_hop": by_hop,
                         "energy": energy[f] + round(gain) - round(cost) - imm_cost,
                         "inherited": energy[f], "fert": fert, "gain": round(gain) - round(cost),
                         "pts": pts, "exact": exact})

        rows.sort(key=RANKS[RANK])
        mean_brood = sum(r["g"]["brood"] for r in rows) / len(rows)
        n_surv = max(3, min(len(rows), int(round(K / max(1.0, mean_brood)))))
        if control in SINGLE:
            survivors = rows
        elif control == "drift":                    # same world, survival by lottery
            survivors = [rows[i] for i in rng.permutation(len(rows))][:n_surv]
        elif control == "floor":                    # the lottery, among brains above the energy floor
            fed = [r for r in rows if r["energy"] >= COST]
            survivors = [fed[i] for i in rng.permutation(len(fed))][:n_surv]
        else:
            survivors = [r for r in rows if r["energy"] >= COST][:n_surv]
        for r in rows:
            g = r["g"]
            orgs.write(json.dumps({
                "gen": gen, "id": g["id"], "parent": g["parent"], "lineage": g["lineage"][-4:],
                "d": g["arch"]["d"], "mlp": g["arch"]["mlp"], "layers": g["arch"]["layers"],
                "lr": round(g["arch"]["lr"], 4), "acc": round(r["acc"], 3),
                "acc_by_hop": [round(a, 3) for a in r["by_hop"]], "ret": round(r["ret"], 3),
                "energy": r["energy"], "inherited": r["inherited"], "fert": r["fert"],
                "gain": r["gain"], "pts": r["pts"], "eff": g["eff"], "brood": g["brood"], "diet": g["diet"],
                "hunter": r["file"] in hunted, "survived": any(r is x for x in survivors),
                **(immune.organism_fields(g) if immune is not None else {})}) + "\n")
        orgs.flush()
        for r in [x for x in rows if x not in survivors]:
            shutil.move(str(r["file"]), str(DEAD / f"{gen:03d}-{r['file'].name}"))

        nxt = POP / ("gen%03d" % (gen + 1))
        nxt.mkdir(exist_ok=True)
        born = grew = 0
        for r in survivors:
            parent = r["g"]
            kids = 1 if control in SINGLE else parent["brood"]
            if control == "grow" and stall.due(hops, r["acc"]) and parent["arch"]["layers"] < MAX_LAYERS:
                parent = grown(parent, rng)         # the same brain lives on, one layer deeper
                grew += 1
            for _ in range(kids):
                write_child(parent, max(2, r["energy"] // (1 + kids)), nxt, rng,
                            mutant=control not in ("train", "grow"), immune=immune, gen=gen)
                born += 1
            shutil.move(str(r["file"]), str(DEAD / f"{gen:03d}-{r['file'].name}"))

        fittest = rows[0]
        layers = [r["g"]["arch"]["layers"] for r in rows]
        layer_hist = {L: layers.count(L) for L in sorted(set(layers))}
        by_hop = [round(sum(r["by_hop"][k] for r in rows) / len(rows), 3)
                  for k in range(MAX_HOPS)] if hops else []
        rec = {"gen": gen, "arm": control or "evolve", "seed": seed, "maxiter": maxiter,
               "hops": hops,
               "pop": len(rows), "surv": len(survivors), "born": born, "hunts": hunts,
               "refused_kin": refused_kin, "refused_clone": refused_clone,
               "top_acc": round(max(r["acc"] for r in rows), 3),
               "fittest_acc": round(fittest["acc"], 3), "fittest_ret": round(fittest["ret"], 3),
               "mean_acc": round(sum(r["acc"] for r in rows) / len(rows), 3),
               "mean_ret": round(sum(r["ret"] for r in rows) / len(rows), 3),
               "acc_by_hop": by_hop,
               "mean_layers": round(sum(layers) / len(layers), 2),
               "max_layers": max(layers),
               "layer_hist": {str(L): n for L, n in layer_hist.items()},
               "two_plus": sum(1 for L in layers if L >= 2),
               "mean_eff": round(sum(r["g"]["eff"] for r in rows) / len(rows), 3),
               "fittest_arch": fittest["g"]["arch"]}
        if control == "grow":
            rec["grew"] = grew                      # layers added after this life
        if immune is not None:
            rec.update(arm="immune-" + arm, **immune.generation_fields())
        hist.append(rec)
        log.write(json.dumps(rec) + "\n")
        log.flush()
        depth = ("by hop " + " ".join("%.2f" % a for a in by_hop) + " | ") if hops else ""
        print("gen %02d%s pop %2d surv %2d born %2d hunt %d (kin %d clone %d) | "
              "acc top %.2f fittest %.2f mean %.2f | %slayers %.1f %s | eff %.2f%s"
              % (gen, " h%d" % hops if hops else "", rec["pop"], rec["surv"], born, hunts,
                 refused_kin, refused_clone, rec["top_acc"], rec["fittest_acc"], rec["mean_acc"],
                 depth, rec["mean_layers"],
                 " ".join("%dx%d" % (n, L) for L, n in layer_hist.items()), rec["mean_eff"],
                 " | att %d br %d inst %d forg %d/%d" % (rec["attacks"], rec["breaches"], rec["installs"],
                                                        rec["forgeries_accepted"], rec["forgeries"])
                 if immune is not None else ""))
        cur = nxt

    log.close()
    orgs.close()
    print("\n--- %d generations, %.0fs ---" % (len(hist), time.time() - t0))
    if hist:
        first, last = hist[0], hist[-1]
        print("accuracy %0.2f -> %0.2f | layers %0.1f -> %0.1f"
              % (first["mean_acc"], last["mean_acc"],
                 first["mean_layers"], last["mean_layers"]))

    with open(REPORT, "w", encoding="utf-8") as fh:
        fh.write("# HCS net world — evolving attention, generation by generation\n\n")
        fh.write("arm: **%s**, seed %d, kin depth %d, foreign distance %.2f, "
                 "architecture mutation %.2f, max layers %d, momentum %.2f, survival ranks %s%s\n\n"
                 % ("immune-" + arm if immune is not None else control or "evolve", seed, KIN_DEPTH, FOREIGN,
                    ARCH_MU, MAX_LAYERS, MOMENTUM, RANK,
                    ", eras of %s generations" % "/".join(map(str, eras)) if eras else ""))
        hop_cols = "".join(" acc@%dhop |" % (k + 1) for k in range(MAX_HOPS)) if eras else ""
        fh.write("| gen | hops | pop | surv | born | hunts | refused kin/clone | top acc | fittest acc |"
                 " mean acc |%s retention | layers | max layers | eff |\n" % hop_cols)
        fh.write("|---" * (14 + (MAX_HOPS if eras else 0)) + "|\n")
        for h in hist:
            hop_vals = "".join(" %.2f |" % a for a in h["acc_by_hop"]) if eras else ""
            fh.write("| %s | %s | %s | %s | %s | %s | %d/%d | %.2f | %.2f | %.2f |%s %.2f | %.1f | %d | %.2f |\n" % (
                h["gen"], h["hops"] or "-", h["pop"], h["surv"], h["born"], h["hunts"],
                h["refused_kin"], h["refused_clone"], h["top_acc"], h["fittest_acc"],
                h["mean_acc"], hop_vals, h["mean_ret"], h["mean_layers"], h["max_layers"],
                h["mean_eff"]))
        if immune is not None:
            fh.write("\n## Immune\n\n| gen | b | quantum | attacks | breaches | installs | forged accepted/all |"
                     " mean bits | schemes |\n" + "|---" * 9 + "|\n")
            for h in hist:
                fh.write("| %s | %.2f | %.2f | %d | %d | %d | %d/%d | %.2f | %s |\n" % (
                    h["gen"], h["b"], h["quantum_share"], h["attacks"], h["breaches"], h["installs"],
                    h["forgeries_accepted"], h["forgeries"], h["mean_bits"],
                    ", ".join("%s %d" % (s, n) for s, n in h["scheme_hist"].items() if n)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
