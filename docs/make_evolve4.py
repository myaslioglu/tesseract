#!/usr/bin/env python3
"""evolve-4's analysis, as planned in docs/EVOLVE4.md ("The analysis script"), written before any run of the study.

    python docs/make_evolve4.py              # the study, once, after all 140 runs are kept in data/evolve4/
    python docs/make_evolve4.py --try DIR    # the same code on whatever runs DIR holds: nothing it prints is a result
    python docs/make_evolve4.py --power      # what the primary test can detect, in standard deviations

`python` is the analysis interpreter, ~/.venvs/tesseract-analysis/bin/python (Python 3.15.2, numpy 2.5.4,
matplotlib 3.11.2); Homebrew's python3 has no matplotlib. The study and --try import matplotlib before they read
anything, so that without it they stop before any result is computed; --power never needs it.

docs/run_evolve4.py keeps each run's five files in data/evolve4/, unopened:
  ARM-sSEED.config.json        its settings, and the code it was made with
  ARM-sSEED.jsonl              its generation log, one record a generation
  ARM-sSEED.organisms.jsonl    one record for every organism of every generation
  ARM-sSEED.trapdoors.jsonl    the trapdoor ledger, one line a forged offer
  ARM-sSEED.report.md          the world's report, written last
Seven arms (none, vertical, horizontal, both, sham, fixed, peace), seeds 7 to 26, thirty generations (G), the
quantum era from generation 15 (T_Q).

It prints, in this order:
   0  the checks, before anything is computed; any failure stops the script
   1  runs per arm; the extinct runs, with the last generation each recorded
   2  every run: breach rate, mean energy, final mean effective strength, protected share, collapse, extinct
   3  by arm: mean, standard deviation (n - 1), least and greatest of the breach rate, mean energy, final strength
   4  PRIMARY: both against vertical, breach rate; the effect in pooled standard deviations, a bootstrap interval
   5  SECONDARY: the six tests, p and Holm's p
   6  by arm and generation: breach rate, mean_bits, share of hash, share trapdoored, pop
   7  forgeries from the ledger, by channel arm, before and from T_Q: a table of impersonated scheme by
      impersonated_trapdoored
   8  the poisoned-channel collapse; the last honest install; both's breach rates, collapsed seeds and the others
   9  the channel's volumes and starved share; costs per life by arm; imm_costs and sink per run
  10  what a breach took, by attacked arm
  11  protected at the end
  12  the world beside it
  13  the figure, docs/img/evolve4.png
--try DIR runs the same code on the runs DIR holds (ARM-sSEED with the arm one of the seven and any seed), skips
the checks of output 0, and says first that nothing below is a result. Its figure goes into DIR, as
DIR/evolve4.png: it is tried to the end, and the study's figure is never drawn from made-up records. It refuses
data/evolve4/ itself, by identity however it is spelled, whose runs are read once, by the study's analysis, after
its checks; and a DIR whose evolve4.png would be the study's figure, docs/img/evolve4.png. --power prints the six
power figures of the plan and exits.

The definitions are the plan's (Outcomes, Descriptive), each in a function below. Where the plan leaves a choice
open, this script makes it here, before the data:
  - a sample's values are in the order of their seeds; the first-named arm of a test is its x
  - an arm that is never attacked, peace, has no breach rate, even in a run that died out
  - a generation's breach rate leaves out a seed whose record has no attack, as a run's does
  - per generation, mean_bits, the share of hash (scheme_hist), the share trapdoored (trapdoored / pop), pop,
    mean_acc, mean_ret, mean_layers and hunts are means over the seeds with a record of it; mean_acc and mean_ret
    "over generations 15 to 29" are the mean of those means over the generations some seed recorded
  - the bootstrap draws an arm's 10,000 resamples at once, first arm first, from one default_rng(0); its interval is
    numpy's percentiles 2.5 and 97.5 of the differences
  - output 7's table, scheme by impersonated_trapdoored, has its margins as well (each scheme over both, each
    state over the schemes, and all), the first of which is the plan's split by impersonated_scheme; its counts
    are summed over the arm's runs
  - the share of generations with an honest install is given for each seed (of its recorded generations from 15 on)
    and pooled over the arm's seeds; channel volumes are summed over the arm's runs; costs per life are means over
    every organism record of the arm; imm_costs and sink per run are summed over a run's generations
  - in --try, an arm without runs is left out, and so is a test that needs it; Holm's correction is then over the
    tests made (the study, which output 0 makes complete, always makes six)
"""
import argparse
import json
import os
import re
import statistics
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "evolve4"
FIGURE = ROOT / "docs" / "img" / "evolve4.png"
G, T_Q = 30, 15                                         # generations in a run; the first of the quantum era
SEEDS = range(7, 27)
ARMS = ("none", "vertical", "horizontal", "both", "sham", "fixed", "peace")
CHANNEL = ("horizontal", "both", "sham")                # cassettes pass between organisms, and a forger writes
ATTACKED = tuple(arm for arm in ARMS if arm != "peace")
SCHEMES = ("none", "classical", "hash")
REPS = 100_000                                          # random splits of a permutation test
RESAMPLES = 10_000                                      # bootstrap resamples within each arm
ALPHA = 0.05
CAREFUL = 44                                            # bits of the careful defender's cassette at generation 29
KINDS = (".config.json", ".organisms.jsonl", ".trapdoors.jsonl", ".report.md", ".jsonl")   # a kept run's five files
# The settings of Design: the world's line, the defaults it leaves as they are, and the immune values it sets or
# fixes a priori. A config must hold every one of them.
WORLD = {"gens": 30, "K": 12, "steps": 800, "eras": [30], "momentum": 0.9, "arch_mu": 0.3, "max_layers": 6,
         "rank": "score", "control": None, "questions": 128, "founder_layers": 2, "kin": 2, "foreign": 0.1,
         "net": False}
IMMUNE = {"attack_rate": 0.9, "rounds": 3, "b0": 8, "double_every": 3, "quantum_gen": 15, "quantum_ramp": 15,
          "forge_rate": 0.9, "breach_loss": 0.4, "breach_poison": 2, "upkeep": 0.0494792, "offer_cost": 1,
          "bits_mu": 0.5, "scheme_mu": 0.2}
PROGRAMS = ("pill.py", "world_net.py", "immune.py", "immune_world.py")
SUMS = (("attacked", "attacks"), ("breached", "breaches"), ("imm_loss", "sink"), ("imm_cost", "imm_costs"))
PRIMARY = ("both", "vertical", "breach rate")
SECONDARY = (("both", "sham", "breach rate"), ("vertical", "none", "breach rate"),
             ("horizontal", "none", "breach rate"), ("both", "fixed", "breach rate"), ("both", "fixed", "mean energy"),
             ("vertical", "peace", "final mean effective strength"))
OUTCOME = {"breach rate": "breach", "mean energy": "energy", "final mean effective strength": "strength"}


# ---------------------------------------------------------------- outcomes (Outcomes, Descriptive)
def breach_rate(gens, quantum_gen, total):
    """A run's breach rate (spec §5.2): the mean of breaches / attacks over generations `quantum_gen` to `total` − 1.

    `gens` is its generation log. A generation with no record, after an
    extinction, counts as 1; one without attacks is left out; None if none is
    left. The mean is exact before it is rounded, so a rate that sits on a
    threshold is not pushed off it by the order of a sum.
    """
    have = {rec["gen"]: rec for rec in gens}
    rates = [have[t]["breaches"] / have[t]["attacks"] if t in have else 1.0
             for t in range(quantum_gen, total) if t not in have or have[t]["attacks"]]
    return statistics.mean(rates) if rates else None


def by_gen(records):
    """Records by generation."""
    found = defaultdict(list)
    for rec in records:
        found[rec["gen"]].append(rec)
    return found


def energies(orgs):
    """For each generation 0 to G − 1, the mean energy of its organism records, every organism that lived it, survivor
    or not; 0 for a generation without one (after an extinction)."""
    lived = by_gen(orgs)
    return [sum(o["energy"] for o in lived[t]) / len(lived[t]) if lived.get(t) else 0.0 for t in range(G)]


def mean_energy(orgs):
    """A run's mean energy: the mean of the thirty generations' means."""
    return sum(energies(orgs)) / G


def final_strength(orgs):
    """A run's final mean effective strength: over its organism records of generation 29, the mean of imm_bits / 2
    where imm_scheme is hash and imm_trapdoor is false, and 0 otherwise; 0 for an extinct run."""
    last = [o for o in orgs if o["gen"] == G - 1]
    stands = [o["imm_bits"] / 2 if o["imm_scheme"] == "hash" and not o["imm_trapdoor"] else 0.0 for o in last]
    return sum(stands) / len(stands) if stands else 0.0


def protected(orgs):
    """The share of a run's organisms of generation 29 that hold the careful defender's cassette: hash, not
    trapdoored, at 44 bits or more; 0 for an extinct run."""
    last = [o for o in orgs if o["gen"] == G - 1]
    held = [o["imm_scheme"] == "hash" and not o["imm_trapdoor"] and o["imm_bits"] >= CAREFUL for o in last]
    return sum(held) / len(held) if held else 0.0


def extinct(gens):
    """Whether a run died out: its generation log holds no record of generation 29."""
    return not any(rec["gen"] == G - 1 for rec in gens)


def collapse(gens):
    """The generation at which a run collapsed, or None: the first g such that every record from g to the run's last
    has trapdoored == pop. A run whose last record has trapdoored < pop has not collapsed."""
    at = None
    for rec in sorted(gens, key=lambda r: r["gen"], reverse=True):
        if rec["trapdoored"] != rec["pop"]:
            break
        at = rec["gen"]
    return at


def honest(rec, arm):
    """A generation's honest installs, those not forged (installs − forgeries_accepted, ruling R11); in sham, where
    nothing is installed, its honest offers taken (accepted − forgeries_accepted)."""
    return rec["accepted" if arm == "sham" else "installs"] - rec["forgeries_accepted"]


def forgeries(lines):
    """Output 7's table: ledger lines counted by the impersonated member's scheme and by impersonated_trapdoored,
    whether its cassette was trapdoored when the forgery was made, with the margins under "all". Each cell, by
    (scheme, trapdoored): (forged offers, keys broken, accepted, accepted though not broken)."""
    table = {}
    for scheme in SCHEMES + ("all",):
        for flag in (False, True, "all"):
            part = [ln for ln in lines if scheme in ("all", ln["impersonated_scheme"])
                    and (flag == "all" or ln["impersonated_trapdoored"] is flag)]
            table[scheme, flag] = (len(part), sum(ln["broke"] is True for ln in part),
                                   sum(ln["accepted"] is True for ln in part),
                                   sum(ln["accepted"] is True and ln["broke"] is not True for ln in part))
    return table


def forgery_lines(table):
    """forgeries()'s table as printed: a heading, then a row for each scheme and one for all; the columns not
    trapdoored, trapdoored and all, each cell's four counts side by side."""
    columns = ((False, "not trapdoored"), (True, "trapdoored"), ("all", "all"))
    lines = [("%-10s" % "scheme" + "".join("  " + label.center(23) for _, label in columns)).rstrip()]
    for scheme in SCHEMES + ("all",):
        lines.append("%-10s" % scheme + "".join("  %5d %5d %5d %5d" % table[scheme, flag] for flag, _ in columns))
    return lines


# ---------------------------------------------------------------- tests
def perm_two_sided(x, y, reps=REPS, seed=0):
    """Two-sided permutation p for the difference in means, random splits (docs/make_ranking.py's): (hits + 1) /
    (reps + 1), a hit a split of the pooled values whose means differ by at least the observed difference."""
    rng = np.random.default_rng(seed)
    pool, n = np.array(list(x) + list(y)), len(x)
    obs = abs(np.mean(x) - np.mean(y))
    hits = 0
    for _ in range(reps):
        p = rng.permutation(pool)
        hits += abs(p[:n].mean() - p[n:].mean()) >= obs - 1e-12
    return float((hits + 1) / (reps + 1))


def holm(ps):
    """Holm's p-values, in the order given: sorted upward, the i-th (from 0) times len − i (6 − i for the six),
    capped at 1, each no smaller than the one before."""
    adjusted, worst = [0.0] * len(ps), 0.0
    for i, k in enumerate(sorted(range(len(ps)), key=lambda k: ps[k])):
        worst = max(worst, min(1.0, (len(ps) - i) * ps[k]))
        adjusted[k] = worst
    return adjusted


def pooled_sd(x, y):
    """The pooled standard deviation of two samples, each with n − 1; None without two values in each."""
    if len(x) < 2 or len(y) < 2:
        return None
    return float(np.sqrt(((len(x) - 1) * np.var(x, ddof=1) + (len(y) - 1) * np.var(y, ddof=1))
                         / (len(x) + len(y) - 2)))


def bootstrap(x, y, resamples=RESAMPLES, seed=0):
    """A 95% percentile bootstrap interval of mean(x) − mean(y): `resamples` resamples within each arm, drawn from
    default_rng(seed), x's at once and then y's."""
    rng = np.random.default_rng(seed)
    bx = rng.choice(np.asarray(x, float), size=(resamples, len(x)))
    by = rng.choice(np.asarray(y, float), size=(resamples, len(y)))
    low, high = np.percentile(bx.mean(axis=1) - by.mean(axis=1), [2.5, 97.5])
    return float(low), float(high)


def power(diffs=(0.5, 0.65, 0.8, 0.9, 1.0, 1.1), trials=1000, n=20, splits=2000, seed=0):
    """The plan's power figures: for each difference d, the share of `trials` trials whose permutation p is at most
    0.05. With rng = default_rng(seed), each trial draws n values from N(0, 1), then n from N(d, 1), then `splits`
    permutations of the pooled values from the same generator; p is perm_two_sided's, (hits + 1) / (splits + 1)."""
    rng = np.random.default_rng(seed)
    shares = []
    for d in diffs:
        detected = 0
        for _ in range(trials):
            x, y = rng.normal(0, 1, n), rng.normal(d, 1, n)
            pool, obs = np.concatenate([x, y]), abs(x.mean() - y.mean())
            perms = np.array([rng.permutation(pool) for _ in range(splits)])
            hits = np.sum(np.abs(perms[:, :n].mean(axis=1) - perms[:, n:].mean(axis=1)) >= obs - 1e-12)
            detected += (hits + 1) / (splits + 1) <= ALPHA
        shares.append(detected / trials)
    return shares


# ---------------------------------------------------------------- the files
def name_of(arm, seed):
    return "%s-s%d" % (arm, seed)


def path(folder, arm, seed, suffix):
    return Path(folder) / (name_of(arm, seed) + suffix)


def jsonl(file):
    with open(file, encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def runs_in(folder):
    """The runs a folder holds: (arm, seed) of each generation log ARM-sSEED.jsonl, the arm one of the seven."""
    found = []
    for file in Path(folder).glob("*-s*.jsonl"):
        m = re.fullmatch(r"([a-z]+)-s(\d+)\.jsonl", file.name)
        if m and m.group(1) in ARMS:
            found.append((m.group(1), int(m.group(2))))
    return sorted(found, key=lambda k: (ARMS.index(k[0]), k[1]))


def load(folder, keys):
    """The runs named by `keys`, (arm, seed), by arm in the order of their seeds, each with its records and outcomes."""
    runs = {arm: [] for arm in ARMS}
    for arm, seed in sorted(keys, key=lambda k: (ARMS.index(k[0]), k[1])):
        files = {suffix: path(folder, arm, seed, suffix) for suffix in (".jsonl", ".organisms.jsonl",
                                                                        ".trapdoors.jsonl")}
        for file in files.values():
            if not file.is_file():
                sys.exit("%s has no %s: a run is read with its organism log and its ledger" % (name_of(arm, seed),
                                                                                              file.name))
        gens = sorted((rec for rec in jsonl(files[".jsonl"]) if rec["gen"] < G), key=lambda r: r["gen"])
        orgs = [o for o in jsonl(files[".organisms.jsonl"]) if o["gen"] < G]
        ledger = [line for line in jsonl(files[".trapdoors.jsonl"]) if line["gen"] < G]
        runs[arm].append({"arm": arm, "seed": seed, "name": name_of(arm, seed), "gens": gens, "orgs": orgs,
                          "ledger": ledger, "rec": {r["gen"]: r for r in gens},
                          "last": gens[-1]["gen"] if gens else None,
                          "breach": breach_rate(gens, T_Q, G) if arm in ATTACKED else None,
                          "energy": mean_energy(orgs), "strength": final_strength(orgs),
                          "protected": protected(orgs), "collapse": collapse(gens), "extinct": extinct(gens)})
    return runs


# ---------------------------------------------------------------- output 0
def checks(folder, seeds=SEEDS):
    """Output 0: what in `folder` is not as the plan says the study's runs are, one sentence each, and the hashes of
    the four programs the runs name if they all name the same ones: (problems, programs). [] when all is as it must
    be. The runs' files are only read here; nothing is computed from them."""
    folder = Path(folder)
    missing = [path(folder, arm, seed, suffix).name for arm in ARMS for seed in seeds for suffix in KINDS
               if not path(folder, arm, seed, suffix).is_file()]
    if missing:
        return ["%d of the %d runs' files are missing: %s%s" % (len(missing), len(ARMS) * len(seeds),
                                                                ", ".join(missing[:20]),
                                                                ", ..." if len(missing) > 20 else "")], None
    problems, versions = [], defaultdict(list)
    for arm in ARMS:
        for seed in seeds:
            name = name_of(arm, seed)
            try:
                config = json.loads(path(folder, arm, seed, ".config.json").read_text(encoding="utf-8"))
                gens, orgs, ledger = (jsonl(path(folder, arm, seed, suffix))
                                      for suffix in (".jsonl", ".organisms.jsonl", ".trapdoors.jsonl"))
                found, programs = config_problems(name, arm, seed, config)
                found += log_problems(name, arm, gens, orgs, ledger)
            except (ValueError, KeyError, TypeError, AttributeError) as error:   # unreadable, or a field missing
                found, programs = ["%s: a file cannot be read as a run of the study (%s: %s)"
                                   % (name, type(error).__name__, error)], None
            problems += found
            versions[programs].append(name)
    if len(versions) != 1 or None in versions or any(None in v for v in versions if v):
        problems.append("the runs name %d versions of the four programs, not one: %s" % (len(versions), "; ".join(
            "%d (%s%s) name %s" % (len(names), ", ".join(names[:5]), ", ..." if len(names) > 5 else "",
                                   "/".join(str(h)[:10] for h in v) if v else "none")
            for v, names in sorted(versions.items(), key=lambda kv: len(kv[1])))))
    return problems, (next(iter(versions)) if len(versions) == 1 and not problems else None)


def config_problems(name, arm, seed, config):
    """What is wrong in a run's config: its arm, its seed, the settings of Design, committed code. Returns (problems,
    the hashes of the four programs it names)."""
    found = []
    immune, code = config.get("immune") or {}, config.get("code") or {}
    if immune.get("arm") != arm:
        found.append("%s: its config's arm is %r, not %r" % (name, immune.get("arm"), arm))
    if config.get("seed") != seed:
        found.append("%s: its config's seed is %r, not %d" % (name, config.get("seed"), seed))
    for where, held, want in (("", config, WORLD), ("immune ", immune, IMMUNE)):
        for key, value in want.items():
            if key not in held or held[key] != value or isinstance(held[key], bool) != isinstance(value, bool):
                found.append("%s: %s%s is %r, not %r" % (name, where, key, held.get(key, "missing"), value))
    if code.get("committed") is not True:
        found.append("%s: not made with committed code (committed is %r)" % (name, code.get("committed")))
    return found, tuple(code.get(program) if isinstance(code.get(program), str) else None for program in PROGRAMS)


def log_problems(name, arm, gens, orgs, ledger):
    """What does not add up in a run's logs, generation by generation, and what its arm forbids."""
    if not gens:
        return ["%s: its generation log is empty" % name]
    found = []
    order = [r["gen"] for r in gens]
    if order != list(range(len(order))):
        found.append("%s: its generation records are not generations 0 to %d, each once and in order: %s%s"
                     % (name, len(order) - 1, order[:40], " ..." if len(order) > 40 else ""))
    last = max(gens, key=lambda r: r["gen"])
    if last["gen"] < G - 1 and last["born"] != 0:
        found.append("%s: its generation log ends at generation %d with born %r, not 0: a run cut short, not an "
                     "extinction" % (name, last["gen"], last["born"]))
    recs, lived, forged = {r["gen"]: r for r in gens}, by_gen(orgs), by_gen(ledger)
    for t in sorted(set(recs) | set(lived) | set(forged)):
        where, rec, mine, lines = "%s generation %d" % (name, t), recs.get(t), lived.get(t, []), forged.get(t, [])
        if rec is None:
            found.append("%s: %d organism records and %d ledger lines, and no generation record" % (where, len(mine),
                                                                                                  len(lines)))
            continue
        if len(mine) != rec["pop"]:
            found.append("%s: %d organism records, its pop is %r" % (where, len(mine), rec["pop"]))
        for own, total in SUMS + ((("forged_installed", "forgeries_accepted"),) if arm != "sham" else ()):
            have = sum(o[own] for o in mine)
            if have != rec[total]:
                found.append("%s: the organisms' %s add up to %r, its %s is %r" % (where, own, have, total, rec[total]))
        if len(lines) != rec["forgeries"]:
            found.append("%s: %d ledger lines, its forgeries are %r" % (where, len(lines), rec["forgeries"]))
        taken = sum(line["accepted"] is True for line in lines)
        if taken != rec["forgeries_accepted"]:
            found.append("%s: %d ledger lines accepted, its forgeries_accepted are %r" % (where, taken,
                                                                                         rec["forgeries_accepted"]))
        if arm not in CHANNEL:
            for key in ("offers", "installs", "forgeries"):
                if rec[key] != 0:
                    found.append("%s: %s %r in an arm without a channel" % (where, key, rec[key]))
            for o in mine:
                channel = o["imm_cost"] - (o["inherited"] + o["gain"] - o["energy"])
                if channel != 0:
                    found.append("%s, organism %s: a channel cost of %r in an arm without a channel"
                                 % (where, o.get("id"), channel))
        if arm == "peace" and rec["attacks"] != 0:
            found.append("%s: %r attacks in peace, where the attacker never comes" % (where, rec["attacks"]))
        if arm == "fixed":
            for o in mine:
                if (o["imm_scheme"], o["imm_bits"]) != ("hash", CAREFUL):
                    found.append("%s, organism %s: %s at %r bits, not hash at %d" % (where, o.get("id"),
                                                                                    o["imm_scheme"], o["imm_bits"],
                                                                                    CAREFUL))
    if arm not in CHANNEL and ledger:
        found.append("%s: %d ledger lines in an arm without a channel" % (name, len(ledger)))
    return found


# ---------------------------------------------------------------- printing
def num(x, form="%.3f"):
    return "none" if x is None else form % x


def spread(values):
    """mean, sd (n − 1), least and greatest, in columns; 'none' for an sd that is not defined (a single run)."""
    sd = statistics.stdev(values) if len(values) > 1 else None
    return "%8.3f %7s %8.3f %8.3f" % (statistics.fmean(values), num(sd), min(values), max(values))


def mean_or_none(values):
    values = [v for v in values if v is not None]
    return statistics.fmean(values) if values else None


def generation_breach(runs, t):
    """The breach rate of generation t over an arm's runs: the mean of breaches / attacks, a seed without a record of
    t (it died out) counting 1, a seed whose record has no attack left out; None if none is left."""
    rates = []
    for r in runs:
        rec = r["rec"].get(t)
        if rec is None:
            rates.append(1.0)
        elif rec["attacks"]:
            rates.append(rec["breaches"] / rec["attacks"])
    return statistics.fmean(rates) if rates else None


def over_seeds(runs, t, value):
    """The mean over an arm's runs with a record of generation t of value(record); None if none has one."""
    return mean_or_none([value(r["rec"][t]) for r in runs if t in r["rec"]])


def hash_share(rec):
    hist = rec["scheme_hist"]
    return hist["hash"] / sum(hist.values())


def trapdoored_share(rec):
    return rec["trapdoored"] / rec["pop"]


def report(runs):
    """Outputs 1 to 12, printed."""
    order = [arm for arm in ARMS if runs[arm]]
    width = max(len(arm) for arm in ARMS)

    print("1. Runs per arm: %s" % ", ".join("%s %d" % (arm, len(runs[arm])) for arm in ARMS))
    for arm in order:
        gone = [r for r in runs[arm] if r["extinct"]]
        print("   %-*s extinct: %s" % (width, arm, ", ".join("s%d (last generation %s)" % (r["seed"], r["last"])
                                                             for r in gone) or "none"))

    print("\n2. Every run (breach rate from generation %d; final strength and protected share at generation %d; "
          "collapse: the generation, or -)" % (T_Q, G - 1))
    print("   %-*s %5s %12s %12s %15s %10s %9s %8s" % (width, "arm", "seed", "breach rate", "mean energy",
                                                       "final strength", "protected", "collapse", "extinct"))
    for arm in order:
        for r in runs[arm]:
            print("   %-*s %5d %12s %12.3f %15.3f %10.3f %9s %8s"
                  % (width, arm, r["seed"], num(r["breach"]), r["energy"], r["strength"], r["protected"],
                     "-" if r["collapse"] is None else r["collapse"], "yes" if r["extinct"] else "no"))

    print("\n3. By arm: mean, standard deviation (n - 1), least and greatest")
    columns = "%8s %7s %8s %8s" % ("mean", "sd", "least", "greatest")
    print("   %-*s | %-33s | %-33s | %s" % (width, "", "breach rate", "mean energy", "final mean effective strength"))
    print("   %-*s | %s | %s | %s" % (width, "arm", columns, columns, columns))
    for arm in order:
        rs = runs[arm]
        print("   %-*s | %-33s | %s | %s" % (width, arm, spread([r["breach"] for r in rs]) if arm in ATTACKED
                                            else "none: no attacker", spread([r["energy"] for r in rs]),
                                            spread([r["strength"] for r in rs])))

    def sample(arm, outcome):
        return [r[OUTCOME[outcome]] for r in runs[arm]]

    a, b, outcome = PRIMARY
    print("\n4. PRIMARY  %s, %s against %s: two-sided permutation test on the difference in means, %s random splits, "
          "alpha %.2f" % (outcome, a, b, "{:,}".format(REPS), ALPHA))
    if runs[a] and runs[b]:
        x, y = sample(a, outcome), sample(b, outcome)
        diff, sd = statistics.fmean(x) - statistics.fmean(y), pooled_sd(x, y)
        low, high = bootstrap(x, y)
        print("   %s %.3f, %s %.3f, difference %s - %s %+.3f, p = %.5f"
              % (a, statistics.fmean(x), b, statistics.fmean(y), a, b, diff, perm_two_sided(x, y)))
        print("   beside it, descriptively: the difference is %s pooled standard deviations (%s); a 95%% percentile "
              "bootstrap interval of it, %s resamples within each arm: [%+.3f, %+.3f]"
              % ("none" if not sd else "%+.2f" % (diff / sd), num(sd), "{:,}".format(RESAMPLES), low, high))
    else:
        print("   not made: no runs of %s" % " or ".join(arm for arm in (a, b) if not runs[arm]))

    made = [(a, b, outcome) for a, b, outcome in SECONDARY if runs[a] and runs[b]]
    print("\n5. SECONDARY  two-sided permutation tests, %s random splits each (a generator seeded 0 anew for each), "
          "Holm's correction over the %d" % ("{:,}".format(REPS), len(made)))
    ps = [perm_two_sided(sample(a, outcome), sample(b, outcome)) for a, b, outcome in made]
    adjusted = holm(ps)
    for n, (a, b, outcome) in enumerate(SECONDARY, start=1):
        if (a, b, outcome) in made:
            k = made.index((a, b, outcome))
            print("   (%d) %s against %s, %s: %.3f against %.3f, p = %.5f, Holm %.5f"
                  % (n, a, b, outcome, statistics.fmean(sample(a, outcome)), statistics.fmean(sample(b, outcome)),
                     ps[k], adjusted[k]))
        else:
            print("   (%d) %s against %s, %s: not made, no runs of %s"
                  % (n, a, b, outcome, " or ".join(arm for arm in (a, b) if not runs[arm])))

    print("\n6. By arm and generation, each a mean over the seeds with a record (the breach rate over every seed, one "
          "that died out counting 1)")
    for arm in order:
        rs = runs[arm]
        print("   %s" % arm)
        print("     %3s %8s %10s %6s %11s %6s" % ("gen", "breach", "mean_bits", "hash", "trapdoored", "pop"))
        for t in range(G):
            print("     %3d %8s %10s %6s %11s %6s"
                  % (t, num(generation_breach(rs, t)) if arm in ATTACKED else "-",
                     num(over_seeds(rs, t, lambda rec: rec["mean_bits"]), "%.2f"),
                     num(over_seeds(rs, t, hash_share), "%.2f"), num(over_seeds(rs, t, trapdoored_share), "%.2f"),
                     num(over_seeds(rs, t, lambda rec: rec["pop"]), "%.1f")))

    print("\n7. Forgeries from the ledger, by channel arm, before T_Q (generations 0 to %d) and from it, summed over "
          "the arm's runs: a table of the impersonated member's scheme (rows) by impersonated_trapdoored, whether "
          "its cassette was trapdoored when the forgery was made (columns), with the totals; in each cell, forged "
          "offers, keys broken, accepted, and accepted though not broken" % (T_Q - 1))
    for arm in (arm for arm in CHANNEL if runs[arm]):
        lines = [line for r in runs[arm] for line in r["ledger"]]
        for period, inside in (("before T_Q", lambda g: g < T_Q), ("from T_Q", lambda g: g >= T_Q)):
            print("   %s, %s" % (arm, period))
            for row in forgery_lines(forgeries([line for line in lines if inside(line["gen"])])):
                print("     " + row)

    print("\n8. The poisoned-channel collapse: the first generation from which every record to the run's last has "
          "trapdoored == pop")
    for arm in (arm for arm in ("both", "horizontal") if runs[arm]):
        fell = [r for r in runs[arm] if r["collapse"] is not None]
        print("   %s: %d of %d seeds collapsed, %d before T_Q%s" % (arm, len(fell), len(runs[arm]),
                                                                    sum(r["collapse"] < T_Q for r in fell),
                                                                    ":" if fell else ""))
        for r in fell:
            print("     s%d at generation %d, %s" % (r["seed"], r["collapse"], "extinct (last generation %d)"
                                                     % r["last"] if r["extinct"] else "alive at the end"))
    print("   by seed, the last generation with an honest install (in sham, an honest offer taken), and the share of "
          "its recorded generations from %d on with at least one; then pooled over the seeds:" % T_Q)
    lanes = [arm for arm in CHANNEL if runs[arm]]
    cell, pooled = {}, {}
    for arm in lanes:
        had = recorded = 0
        for r in runs[arm]:
            with_one = [rec["gen"] for rec in r["gens"] if honest(rec, arm) >= 1]
            window = [rec for rec in r["gens"] if rec["gen"] >= T_Q]
            ones = sum(honest(rec, arm) >= 1 for rec in window)
            had, recorded = had + ones, recorded + len(window)
            cell[arm, r["seed"]] = "%6s %6s" % (max(with_one) if with_one else "none",
                                                num(ones / len(window) if window else None, "%.2f"))
        pooled[arm] = "%13s" % ("%s of %d" % (num(had / recorded if recorded else None, "%.2f"), recorded))
    print("     %-6s %s" % ("seed", " ".join("%-13s" % arm for arm in lanes)))
    print("     %-6s %s" % ("", " ".join("%6s %6s" % ("last", "share") for _ in lanes)))
    for seed in sorted({r["seed"] for arm in lanes for r in runs[arm]}):
        print("     %-6s %s" % ("s%d" % seed, " ".join(cell.get((arm, seed), "%13s" % "-") for arm in lanes)))
    print("     %-6s %s" % ("pooled", " ".join(pooled[arm] for arm in lanes)))
    if runs["both"]:
        print("   both's breach rates, the seeds that collapsed and the others (a split made by an outcome: a "
              "description, no comparison):")
        for label, part in (("collapsed", [r for r in runs["both"] if r["collapse"] is not None]),
                            ("the others", [r for r in runs["both"] if r["collapse"] is None])):
            print("     %-10s %2d seeds, mean %s: %s"
                  % (label, len(part), num(mean_or_none([r["breach"] for r in part])),
                     " ".join("s%d %s" % (r["seed"], num(r["breach"])) for r in part) or "-"))

    counts = ("offers", "starved", "forgeries", "accepted", "installs", "forgeries_accepted", "reverts", "competent")
    print("\n9. The channel's volumes, summed over the arm's runs, over all generations and from %d on; the starved "
          "share is starved / (offers + starved)" % T_Q)
    print("     %-12s %-8s %s %14s" % ("arm", "period", " ".join("%9s" % c for c in counts), "starved share"))
    for arm in (arm for arm in CHANNEL if runs[arm]):
        for period, first in (("all", 0), ("from %d" % T_Q, T_Q)):
            recs = [rec for r in runs[arm] for rec in r["gens"] if rec["gen"] >= first]
            total = {c: sum(rec[c] for rec in recs) for c in counts}
            sent = total["offers"] + total["starved"]
            print("     %-12s %-8s %s %14s"
                  % (arm, period, " ".join("%*d" % (max(9, len(c)), total[c]) for c in counts),
                     num(total["starved"] / sent if sent else None)))
    print("   costs per life, the mean over the arm's organism records: the cassette's upkeep (inherited + gain - "
          "energy), the channel's costs (imm_cost less that upkeep), what breaches took (imm_loss); and per run, "
          "summed over its generations, imm_costs and sink (mean, least and greatest over the arm's runs)")
    print("     %-12s %8s %8s %8s   %-24s %s" % ("arm", "upkeep", "channel", "breach", "imm_costs per run",
                                                 "sink per run"))
    for arm in order:
        orgs = [o for r in runs[arm] for o in r["orgs"]]
        upkeep = [o["inherited"] + o["gain"] - o["energy"] for o in orgs]
        channel = [o["imm_cost"] - u for o, u in zip(orgs, upkeep)]
        per_run = {key: [sum(rec[key] for rec in r["gens"]) for r in runs[arm]] for key in ("imm_costs", "sink")}
        print("     %-12s %8s %8s %8s   %-24s %s"
              % (arm, num(mean_or_none(upkeep)), num(mean_or_none(channel)),
                 num(mean_or_none([o["imm_loss"] for o in orgs])),
                 "%.1f [%d, %d]" % (statistics.fmean(per_run["imm_costs"]), min(per_run["imm_costs"]),
                                    max(per_run["imm_costs"])),
                 "%.1f [%d, %d]" % (statistics.fmean(per_run["sink"]), min(per_run["sink"]), max(per_run["sink"]))))

    print("\n10. What a breach took, by attacked arm, from generation %d on, pooled over the arm's runs (ruling I3)"
          % T_Q)
    for arm in (arm for arm in ATTACKED if runs[arm]):
        recs = [rec for r in runs[arm] for rec in r["gens"] if rec["gen"] >= T_Q]
        breaches = sum(rec["breaches"] for rec in recs)
        print("     %-12s %6d breaches; the mean energy a breach took (sink / breaches) %s; the share that took at "
              "least 1 (1 - free_breaches / breaches) %s"
              % (arm, breaches, num(sum(rec["sink"] for rec in recs) / breaches if breaches else None, "%.2f"),
                 num(100 * (1 - sum(rec["free_breaches"] for rec in recs) / breaches) if breaches else None,
                     "%.1f%%")))

    print("\n11. Protected at the end: the share of a run's organisms of generation %d holding hash, not trapdoored, "
          "at %d bits or more (0 for a run that died out)" % (G - 1, CAREFUL))
    for arm in order:
        shares = [r["protected"] for r in runs[arm]]
        print("     %-12s mean %.3f; runs at a half or more: %d of %d" % (arm, statistics.fmean(shares),
                                                                         sum(s >= 0.5 for s in shares), len(shares)))

    print("\n12. The world beside it, by arm: mean energy over generations 0 to %d and %d to %d (a generation after an "
          "extinction counting 0); mean_acc and mean_ret over generations %d to %d; mean_layers at generations 0, %d "
          "and %d; hunts per generation (each a mean over the seeds with a record)"
          % (T_Q - 1, T_Q, G - 1, T_Q, G - 1, T_Q - 1, G - 1))
    print("     %-12s %10s %10s %9s %9s   %s" % ("arm", "energy <15", "energy 15+", "mean_acc", "mean_ret",
                                                 "mean_layers at 0 / %d / %d" % (T_Q - 1, G - 1)))
    for arm in order:
        rs = runs[arm]
        halves = [statistics.fmean([statistics.fmean(energies(r["orgs"])[part]) for r in rs])
                  for part in (slice(0, T_Q), slice(T_Q, G))]
        late = [mean_or_none([over_seeds(rs, t, lambda rec, key=key: rec[key]) for t in range(T_Q, G)])
                for key in ("mean_acc", "mean_ret")]
        layers = [num(over_seeds(rs, t, lambda rec: rec["mean_layers"]), "%.2f") for t in (0, T_Q - 1, G - 1)]
        print("     %-12s %10.2f %10.2f %9s %9s   %s"
              % (arm, halves[0], halves[1], num(late[0]), num(late[1]), " / ".join(layers)))
    print("   hunts per generation, generations 0 to %d:" % (G - 1))
    for arm in order:
        print("     %-12s %s" % (arm, " ".join(num(over_seeds(runs[arm], t, lambda rec: rec["hunts"]), "%.1f")
                                               for t in range(G))))


# ---------------------------------------------------------------- output 13
def plotting():
    """matplotlib's pyplot, drawing into files. main() asks for it before anything is read: without matplotlib the
    script stops here, before any result is computed. --power, and the tests that import this module, never do."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError as error:
        sys.exit("matplotlib is needed for the figure, output 13, and is imported before anything is read: nothing "
                 "was read or computed. Run this script with the analysis interpreter docs/EVOLVE4.md names, "
                 "~/.venvs/tesseract-analysis/bin/python (%s)" % error)
    return plt


def figure(runs, out, plt):
    """The breach rate by generation for the six arms attacked (a mean over the seeds, T_Q marked), peace named in
    the legend as having no attacker; and below it the share of the population trapdoored in the channel arms. Both
    panels run from -0.03 to 1.03, so that a line at 0 or at 1 is not clipped. `plt` is plotting()'s."""
    plt.rcParams.update({"font.family": "serif", "font.size": 8, "axes.linewidth": 0.6,
                         "xtick.major.width": 0.6, "ytick.major.width": 0.6, "pdf.fonttype": 42})
    show = {"none": ("0.55", ":"), "vertical": ("#1f4e9c", "-"), "horizontal": ("#3b8a5a", "--"),
            "both": ("#c0782f", "-"), "sham": ("#8a3b7a", "-."), "fixed": ("0.2", "--"), "peace": ("0.75", "-")}
    fig, (ax, bx) = plt.subplots(2, 1, figsize=(5.2, 4.0), sharex=True, gridspec_kw={"height_ratios": [1.6, 1]})
    g = np.arange(G)
    for arm, (color, ls) in show.items():
        if not runs[arm]:
            continue
        if arm in ATTACKED:
            rates = [generation_breach(runs[arm], t) for t in g]
            ax.plot(g, [np.nan if v is None else v for v in rates], ls, color=color, lw=1.3,
                    label="%s (%d runs)" % (arm, len(runs[arm])))
        else:
            ax.plot([], [], ls, color=color, lw=1.3, label="%s: no attacker" % arm)
        if arm in CHANNEL:
            shares = [over_seeds(runs[arm], t, trapdoored_share) for t in g]
            bx.plot(g, [np.nan if v is None else v for v in shares], ls, color=color, lw=1.3)
    for axis in (ax, bx):
        axis.axvline(T_Q - 0.5, color="0.6", lw=0.6, ls=":")
        axis.spines[["top", "right"]].set_visible(False)
    ax.text(T_Q - 0.3, 1.01, "quantum era from $T_Q$ = %d" % T_Q, fontsize=7, color="0.35",
            transform=ax.get_xaxis_transform())                 # just above the panel, whatever its limits
    ax.set_ylim(-0.03, 1.03)
    ax.set_ylabel("breach rate\n(mean over seeds)")
    bx.set_ylim(-0.03, 1.03)
    bx.set_ylabel("share trapdoored\n(channel arms)")
    bx.set_xlabel("generation")
    bx.set_xlim(0, G - 1)
    fig.legend(*ax.get_legend_handles_labels(), frameon=False, fontsize=6, ncol=4, loc="upper center")
    fig.tight_layout(pad=0.3, rect=(0, 0, 1, 0.88))
    fig.savefig(out, dpi=220, bbox_inches="tight", pad_inches=0.04)
    plt.close(fig)


# ---------------------------------------------------------------- the command line
def options(argv):
    p = argparse.ArgumentParser(allow_abbrev=False, description="evolve-4's planned analysis (docs/EVOLVE4.md). "
                                "Without a flag: the study, on data/evolve4/, once all 140 runs are kept.")
    how = p.add_mutually_exclusive_group()
    how.add_argument("--try", dest="tried", type=Path, metavar="DIR",
                     help="the same code on the runs DIR holds, the checks skipped; nothing it prints is a result, "
                          "and its figure goes into DIR")
    how.add_argument("--power", action="store_true", help="the power figures of the plan, then exit")
    return p.parse_args(argv)


def same_place(a, b):
    """Whether two paths name the same file or folder, however spelled: one resolves to the other, or both exist and
    are one (a volume that ignores case, a link)."""
    a, b = Path(a), Path(b)
    if a.resolve() == b.resolve():
        return True
    try:
        return a.exists() and b.exists() and os.path.samefile(a, b)
    except OSError:
        return False


def main(argv=None):
    opt = options(sys.argv[1:] if argv is None else argv)
    if opt.power:
        for d, share in zip((0.5, 0.65, 0.8, 0.9, 1.0, 1.1), power()):
            print("a difference of %.2f standard deviations: detected (p <= %.2f) in %.3f of 1000 trials, 20 runs an "
                  "arm drawn from N(0, 1) and N(d, 1), 2000 random splits each" % (d, ALPHA, share))
        return 0
    if opt.tried is not None:
        folder = opt.tried.resolve()
        if same_place(folder, DATA):
            sys.exit("--try reads made-up or partial runs, never data/evolve4/: the study's runs are read once, by "
                     "the study's analysis, after its checks")
        if same_place(folder, FIGURE.parent) or same_place(folder / FIGURE.name, FIGURE):
            sys.exit("--try draws its figure as DIR/evolve4.png, and here that is the study's figure, "
                     "docs/img/evolve4.png: give --try another folder")
        plt = plotting()                                        # before anything is read
        print("TRY: the runs in %s, made up or partial, to try this script. Nothing below is a result of the study."
              % folder)
        if not folder.is_dir():
            sys.exit("--try: %s is not a folder" % folder)
        keys = runs_in(folder)
        if not keys:
            sys.exit("--try: %s holds no run (ARM-sSEED.jsonl, the arm one of %s)" % (folder, ", ".join(ARMS)))
        print("0. Checks: skipped (--try)\n")
        out = folder / "evolve4.png"
    else:
        plt = plotting()                                        # before anything is read
        problems, programs = checks(DATA)
        if problems:
            sys.exit("0. CHECKS FAILED: the analysis stops before anything is computed. %d problem%s:\n  %s%s"
                     % (len(problems), "" if len(problems) == 1 else "s", "\n  ".join(problems[:40]),
                        "\n  ... and %d more" % (len(problems) - 40) if len(problems) > 40 else ""))
        print("0. Checks passed: the %d runs have their five files; each config holds its arm, its seed and the "
              "settings of Design, and was made with committed code, the same four programs for all (%s); in every "
              "generation the organism records and the ledger add up to the generation's; the arms without a channel "
              "have no offer, install, forgery, ledger line or channel cost, peace no attack, and every organism of "
              "fixed holds hash at %d bits.\n"
              % (len(ARMS) * len(SEEDS), ", ".join("%s %s" % (p, h[:10]) for p, h in zip(PROGRAMS, programs)),
                 CAREFUL))
        folder, keys, out = DATA, [(arm, seed) for arm in ARMS for seed in SEEDS], FIGURE
    runs = load(folder, keys)
    empty = [r["name"] for arm in ATTACKED for r in runs[arm] if r["breach"] is None]
    if empty:
        sys.exit("nothing is left of the breach rate of %s (no generation from %d on with an attack): the analysis "
                 "stops, and this is reported as a deviation" % (", ".join(empty), T_Q))
    report(runs)
    figure(runs, out, plt)
    print("\n13. The figure: wrote %s" % (out.relative_to(ROOT) if out == FIGURE else out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
