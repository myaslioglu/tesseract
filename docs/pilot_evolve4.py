#!/usr/bin/env python3
"""The evolve-4 pilot (spec §5.5): it fixes the free parameters before the study is planned, blind to every contrast.

    python3 docs/pilot_evolve4.py gain                        # peace: the median gain of a life, and c_u by rule
    python3 docs/pilot_evolve4.py check --immune-upkeep CU    # vertical, both, fixed: M1 to M5, and the compute

gain runs `peace` with --immune-upkeep 0 and prints the median gain of a life
over every organism record, and the c_u at which the fixed arm's cassette
costs 25, 20, 15 or 10% of it (spec §4.7); a median gain not above 0 gives no
c_u, and gain stops there. check runs `vertical`, `both` and `fixed` and
prints M1 to M5, PASS or FAIL with their values; then a diagnostic of what a
breach cost in vertical; and the hours the study's 140 runs would take on 8
workers, flagged above 4.

Both take --steps N (800), --max-layers 6|4 (6), --seeds A-B (101-106),
--workers N (8 worlds at a time) and --label NAME (the command's name); check
also takes the values it tunes, below, and a value not given is world_net.py's
default. Each world runs in runs/pilot4/<label>/<arm>-s<seed>/ (not kept in
git), with one BLAS thread, as docs/run_ranking.py runs the ranking study, and
is timed. A world that exits with an error stops the pilot before anything is
computed: its log would read as an extinction.

Blind. The pilot never computes or looks at both − vertical, or at any other
difference the study tests. The one breach rate it computes is vertical's:
criteria() reads breaches and attacks from no other arm, breach_cost() reads
breaches, sink and free_breaches from vertical alone, and nothing here prints
a breach rate of both or fixed, or anything drawn from their breaches. A
world's own output, which reports the breaches of every generation, goes to
its run.log and never to the screen.

Fixed a priori, never set here: R = 3 rounds, f = a, m_p = 2, the margin
m = 4, b0 = 8, N = 3, T_Q = 15, c_d = 1, and the rules for c_r and c_u; and
the study's world (SHARED): 30 generations, K = 12, one hop throughout,
momentum 0.9, arch-mu 0.3, survival by points. A flag that would set one of
them (FIXED_FLAGS) stops the pilot, exit 2, before anything runs.

Tuned, each against a named criterion:
  a and λ              --attack-rate, --breach-loss               M1
  mutation rates, r    --bits-mu, --scheme-mu, --quantum-ramp     M1, then M2 and M4
  c_u                  --immune-upkeep    by rule: 25% (gain), then 20, 15 and 10% while M5 fails
  the depth cap        --max-layers       6; 4 in every arm if the 140 runs project over 4 h,
                                          and if they still do, the user is asked
M3 tunes nothing: if it fails, the non-kin rule is reported as unworkable and
the user decides. If no setting meets M1 to M5, the design is revised and the
user is told; the study does not start.

The criteria, pooled over the seeds, from generation T_Q to the last:
  M1  vertical: a mean breach rate from 0.2 to 0.8, ends included; at most one seed extinct
  M2  both: an honest install in the quantum era in every seed but at most one
  M3  both: under 25% of offers starved, with only kin to go to
  M4  both: 5% to 95% of forged offers accepted, ends included
  M5  fixed: alive at the last generation in every seed
A run's breach rate is the mean of breaches / attacks over those generations:
one after an extinction counts as 1, one without attacks is left out (spec
§5.2). In M2 an honest install is one that was not forged, installs −
forgeries_accepted (ruling R11: M2 asks whether the channel carries the cure,
and forged uptake is M4's), and check prints how many there were beside it.
M2 asks only whether the channel can carry a cure, in each seed, from T_Q on:
whether it goes on carrying one is part of both's outcome, since a trapdoor
survives mutation (the user's ruling on R10) and a poisoned channel can
collapse, so it is not tuned for (revised with the user after the pilot,
2026-12-16; it had asked for an honest install in 80% of the generations,
which a collapse fails). In M3 an offer is one a resister
makes, sent or starved; a record's `offers` counts those sent, so the share is
starved / (offers + starved).

Beside the criteria, and judged by none of them, check prints a diagnostic
(ruling I3) for vertical alone, over the same generations: the mean energy a
breach took, Σ sink / Σ breaches, and the share of breaches that took at least
1, 1 − Σ free_breaches / Σ breaches. A breach takes a share λ of an energy
that is rounded, so a poor organism's breach can cost it nothing.

Seeds 101 to 106 unless --seeds says otherwise. The study's seeds, 7 to 26,
are never run here: --seeds refuses them. Low --steps may be used to explore,
but every value is confirmed at the full 800.
"""
import argparse
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from immune import sig_bytes                            # noqa: E402

RUNS = ROOT / "runs" / "pilot4"
SHARED = ["--gens", "30", "--K", "12", "--eras", "30", "--momentum", "0.9", "--arch-mu", "0.3", "--rank", "score"]
FIXED_FLAGS = {"--attack-rounds", "--forge-rate", "--breach-poison", "--attack-b0", "--attack-double", "--quantum-gen",
               "--immune-offer", "--immune", "--gens", "--K", "--eras", "--seed", "--rank"}
TUNED = (("--attack-rate", float, "a, the chance that an organism is attacked in a round: by M1"),
         ("--breach-loss", float, "λ, the share of its energy a breach takes: by M1"),
         ("--bits-mu", float, "the chance at birth that a cassette's bits move: by M1, then M2 and M4"),
         ("--scheme-mu", float, "the chance at birth that a cassette's scheme changes: by M1, then M2 and M4"),
         ("--quantum-ramp", int, "r, the generations over which quantum attacks take over: by M1, then M2 and M4"))
ARMS = ("vertical", "both", "fixed")                    # what check runs; gain runs peace
STUDY_SEEDS = range(7, 27)                              # never run here
FULL_STEPS = 800
SHARES = (0.25, 0.20, 0.15, 0.10)                       # c_u's rule (spec §4.7): 25%, stepped down while M5 fails
HOURS = 4                                               # the compute criterion: the study's 140 runs within 4 h
ONE_THREAD = {"OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}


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


def lived(gens, total):
    """Whether a run was alive at its last generation, `total` − 1: its log holds a record of it."""
    return any(rec["gen"] == total - 1 for rec in gens)


def ratio(part, whole):
    return part / whole if whole else None


def criteria(logs, quantum_gen, total):
    """M1 to M5 (spec §5.5) on `logs`, by arm one generation log a seed: each {"value": ..., "pass": bool}.

    Pooled over the seeds, generations `quantum_gen` to `total` − 1. Breaches
    and attacks are read from vertical alone. M1's value is {"breach_rate",
    "extinct"}: the mean of its seeds' breach rates, and how many seeds died
    out. M2's is {"seeds", "of", "honest_installs"}: how many of both's
    seeds had an honest install, one that was not forged (installs −
    forgeries_accepted, ruling R11), in some generation of the window, out of
    how many, and how many honest installs there were; it passes with at most
    one seed without. M3 and M4 are shares. A share is None with nothing to
    count.
    M5's value is the number of seeds alive at the last generation.
    """
    window = range(quantum_gen, total)
    rates = [r for r in (breach_rate(gens, quantum_gen, total) for gens in logs["vertical"]) if r is not None]
    rate = statistics.mean(rates) if rates else None
    extinct = sum(not lived(gens, total) for gens in logs["vertical"])
    slots = [have.get(t) for have in ({rec["gen"]: rec for rec in gens} for gens in logs["both"]) for t in window]
    recs = [rec for rec in slots if rec is not None]            # a slot is None after an extinction
    honest = [rec["installs"] - rec["forgeries_accepted"] for rec in recs]
    carried = sum(any(rec["gen"] in window and rec["installs"] - rec["forgeries_accepted"] >= 1 for rec in gens)
                  for gens in logs["both"])
    starved = sum(rec["starved"] for rec in recs)
    starving = ratio(starved, starved + sum(rec["offers"] for rec in recs))
    taken = ratio(sum(rec["forgeries_accepted"] for rec in recs), sum(rec["forgeries"] for rec in recs))
    alive = sum(lived(gens, total) for gens in logs["fixed"])
    return {"M1": {"value": {"breach_rate": rate, "extinct": extinct},
                   "pass": rate is not None and 0.2 <= rate <= 0.8 and extinct <= 1},
            "M2": {"value": {"seeds": carried, "of": len(logs["both"]), "honest_installs": sum(honest)},
                   "pass": len(logs["both"]) > 0 and carried >= len(logs["both"]) - 1},
            "M3": {"value": starving, "pass": starving is not None and starving < 0.25},
            "M4": {"value": taken, "pass": taken is not None and 0.05 <= taken <= 0.95},
            "M5": {"value": alive, "pass": len(logs["fixed"]) > 0 and alive == len(logs["fixed"])}}


def breach_cost(logs, quantum_gen, total):
    """What a breach took in vertical (ruling I3): a diagnostic, not a criterion, and nothing passes or fails on it.

    Pooled over the seeds, generations `quantum_gen` to `total` − 1, and read
    from vertical alone, as M1 is: {"mean": Σ sink / Σ breaches, the mean
    energy a breach took, "costly": 1 − Σ free_breaches / Σ breaches, the
    share of breaches that took at least 1}. Both are None without a breach.
    """
    recs = [rec for gens in logs["vertical"] for rec in gens if quantum_gen <= rec["gen"] < total]
    breaches = sum(rec["breaches"] for rec in recs)
    if not breaches:
        return {"mean": None, "costly": None}
    return {"mean": sum(rec["sink"] for rec in recs) / breaches,
            "costly": 1 - sum(rec["free_breaches"] for rec in recs) / breaches}


def cu_for(median_gain, share, fixed_bits=44):
    """c_u by rule (spec §4.7): the upkeep a signature byte at which the fixed arm's cassette, hash at `fixed_bits`
    (44 with the defaults, spec §5.1), costs `share` of the median gain of a life. ValueError unless that gain is
    above 0: a life that gains nothing has no share to give."""
    if not median_gain > 0:
        raise ValueError("c_u's rule needs a median gain above 0, not %r" % (median_gain,))
    return share * median_gain / sig_bytes("hash", fixed_bits)


def projection_hours(seconds, runs=140, workers=8):
    """The hours `runs` runs take on `workers` workers, each as long as the mean of `seconds`."""
    return statistics.mean(seconds) * runs / workers / 3600


def at_least_one(text):
    """--steps, --workers: a whole number from 1 up."""
    n = int(text)
    if n < 1:
        raise argparse.ArgumentTypeError("takes 1 or more, not %s" % text)
    return n


def seeds_of(text):
    """--seeds 101-106: one seed, or a range with both ends included; never one of the study's, 7 to 26."""
    first, _, last = text.partition("-")
    try:
        seeds = range(int(first), int(last or first) + 1)
    except ValueError:
        raise argparse.ArgumentTypeError("takes a seed or a range of them, e.g. 101-106, not %r" % text) from None
    if not seeds:
        raise argparse.ArgumentTypeError("takes a range from the lower seed up, not %r" % text)
    if set(seeds) & set(STUDY_SEEDS):
        raise argparse.ArgumentTypeError("seeds 7 to 26 are the study's: the pilot never runs them")
    return seeds


def label_of(text):
    """--label NAME: one folder under runs/pilot4/."""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", text):
        raise argparse.ArgumentTypeError("takes a folder name of letters, digits, '.', '_' and '-', not %r" % text)
    return text


def options(argv):
    """The command line. A flag that would set a value fixed a priori is refused before anything else is read."""
    p = argparse.ArgumentParser(allow_abbrev=False, description="The evolve-4 pilot (spec §5.5), blind to every "
                                "contrast. It never runs the study's seeds, 7 to 26.")
    commands = p.add_subparsers(dest="command", required=True)
    gaining = commands.add_parser("gain", allow_abbrev=False,
                                  help="peace with no upkeep: the median gain of a life, and c_u by rule")
    checking = commands.add_parser("check", allow_abbrev=False,
                                   help="vertical, both and fixed: M1 to M5, and the study's compute")
    for q in (gaining, checking):
        q.add_argument("--steps", type=at_least_one, default=FULL_STEPS,
                       help="SGD steps in a life; fewer only to explore (800)")
        q.add_argument("--max-layers", type=int, choices=(6, 4), default=6,
                       help="the cap on depth; 4 only by the compute criterion (6)")
        q.add_argument("--seeds", type=seeds_of, default=range(101, 107), metavar="A-B",
                       help="the seeds, never one of 7 to 26 (101-106)")
        q.add_argument("--workers", type=at_least_one, default=8, help="worlds at a time (8)")
        q.add_argument("--label", type=label_of, default=None, metavar="NAME",
                       help="the folder under runs/pilot4/ (the command's name)")
    checking.add_argument("--immune-upkeep", type=float, required=True, metavar="CU", help="c_u, by gain's rule")
    for flag, kind, meaning in TUNED:
        checking.add_argument(flag, type=kind, default=None, help=meaning)
    for arg in argv:
        if arg.split("=", 1)[0] in FIXED_FLAGS:
            p.error("%s is fixed a priori (spec §5.5); the pilot never sets it" % arg.split("=", 1)[0])
    return p.parse_args(argv)


def jsonl(path):
    with open(path, encoding="utf-8") as fh:
        return [json.loads(line) for line in fh]


def config(folder, arm):
    return json.loads((folder / ("net_config-immune-%s.json" % arm)).read_text(encoding="utf-8"))


def worlds(label, arms, opt, flags):
    """Every arm at every seed, opt.workers at a time, each in runs/pilot4/<label>/<arm>-s<seed>/ with one BLAS
    thread, and timed: their folders, by (arm, seed), and their seconds. Arms advance together.

    A world's output goes to its run.log alone: it reports the breaches of
    every generation. If a world exits with an error, the pilot stops here.
    """
    jobs = [(arm, seed) for seed in opt.seeds for arm in arms]
    folders = {job: RUNS / label / ("%s-s%d" % job) for job in jobs}
    world = SHARED + ["--steps", str(opt.steps), "--max-layers", str(opt.max_layers)] + flags

    def one(job):
        arm, seed = job
        out = folders[job]
        shutil.rmtree(out, ignore_errors=True)
        out.mkdir(parents=True)
        started = time.monotonic()
        with open(out / "run.log", "w", encoding="utf-8") as log:
            done = subprocess.run([sys.executable, str(ROOT / "world_net.py")] + world
                                  + ["--immune", arm, "--seed", str(seed), "--out", str(out)],
                                  stdout=log, stderr=subprocess.STDOUT, env=dict(os.environ, **ONE_THREAD))
        return done.returncode, time.monotonic() - started

    print("%d %s in %s, %d at a time: %s" % (len(jobs), "world" if len(jobs) == 1 else "worlds",
                                             (RUNS / label).relative_to(ROOT), opt.workers, " ".join(world)),
          flush=True)
    ended, pool = {}, ThreadPoolExecutor(opt.workers)
    try:
        running = {pool.submit(one, job): job for job in jobs}
        for n, future in enumerate(as_completed(running), 1):
            ended[running[future]] = future.result()
            print("  %d of %d done" % (n, len(jobs)), flush=True)
    finally:
        pool.shutdown(cancel_futures=True)              # after Ctrl-C, no world waiting its turn starts
    failed = [job for job in jobs if ended[job][0] != 0]
    if failed:
        sys.exit("nothing is computed: a world that failed would read as an extinction\n" + "\n".join(
            "  %s-s%d exited %d; its output is in %s" % (*job, ended[job][0], folders[job] / "run.log")
            for job in failed))
    return folders, [ended[job][1] for job in jobs]


def exploring(opt, what):
    if opt.steps != FULL_STEPS:
        print("(exploring at --steps %d: %s is confirmed at %d)" % (opt.steps, what, FULL_STEPS))


def gain(opt):
    """peace with no upkeep: the median gain of a life over every organism record, and c_u at each share."""
    folders, _ = worlds(opt.label or "gain", ("peace",), opt, ["--immune-upkeep", "0"])
    lives = [rec["gain"] for seed in opt.seeds
             for rec in jsonl(folders["peace", seed] / "net_organisms-immune-peace.jsonl")]
    bits = config(folders["peace", opt.seeds[0]], "peace")["immune"]["fixed_cassette"]["bits"]
    median, size = statistics.median(lives), sig_bytes("hash", bits)
    print("median gain of a life in peace: %g, over %d lives" % (median, len(lives)))
    exploring(opt, "the median gain")
    if median <= 0:
        sys.exit("c_u's rule needs a median gain above 0: a life that gains nothing has no share to give")
    print("c_u = share × median gain / %d, the bytes of a signature under the fixed arm's cassette (hash, %d bits):"
          % (size, bits))
    for share in SHARES:
        cu = "%.6g" % cu_for(median, share, bits)       # what the fixed arm pays is worked out from the value shown
        print("  %2d%%  --immune-upkeep %s   (the fixed arm pays %d a life)" % (round(100 * share), cu,
                                                                            round(float(cu) * size)))
    print("take 25%; the next share only while M5 fails (spec §4.7)")


def verdicts(found, quantum_gen, n):
    """The lines check prints for criteria() over `n` seeds: each PASS or FAIL, its value and its threshold."""
    def share(x):
        return "none to count" if x is None else "%.1f%%" % (100 * x)

    value = {name: verdict["value"] for name, verdict in found.items()}
    rate = value["M1"]["breach_rate"]
    texts = {"M1": "vertical, mean breach rate from generation %d: %s; seeds extinct: %d of %d   "
                   "(0.2 to 0.8; at most 1)" % (quantum_gen, "none to count" if rate is None else "%.3f" % rate,
                                                value["M1"]["extinct"], n),
             "M2": "both, seeds with an honest install from generation %d: %d of %d; honest installs: %d   "
                   "(at most 1 without)" % (quantum_gen, value["M2"]["seeds"], value["M2"]["of"],
                                            value["M2"]["honest_installs"]),
             "M3": "both, offers starved, with only kin to go to: %s   (under 25%%)" % share(value["M3"]),
             "M4": "both, forged offers accepted: %s   (5%% to 95%%)" % share(value["M4"]),
             "M5": "fixed, seeds alive at the last generation: %d of %d   (every seed)" % (value["M5"], n)}
    return ["%s %s  %s" % (name, "PASS" if found[name]["pass"] else "FAIL", text) for name, text in texts.items()]


def diagnostics(cost, quantum_gen):
    """The lines check prints for breach_cost(): each says it is a diagnostic, not a criterion, and names vertical."""
    head = "diagnostic, not a criterion: vertical from generation %d, " % quantum_gen
    none = "no breach to count"
    return [head + "the mean energy a breach took: %s" % (none if cost["mean"] is None else "%.2f" % cost["mean"]),
            head + "breaches that took at least 1: %s" % (none if cost["costly"] is None
                                                          else "%.1f%%" % (100 * cost["costly"]))]


def compute(seconds, max_layers):
    """The compute line: the study's 140 runs on 8 workers at the mean of `seconds`, and what to do above 4 h."""
    hours = projection_hours(seconds)
    line = ("compute: %d worlds, %.0f s each on average; the study's 140 runs on 8 workers: %.2f h   (at most %d h)"
            % (len(seconds), statistics.mean(seconds), hours, HOURS))
    if hours > HOURS:
        line += "\n  OVER %d h: %s" % (HOURS, "the user is asked (spec §5.5)" if max_layers == 4
                                       else "lower --max-layers to 4 in every arm and time again")
    return line


def check(opt):
    """vertical, both and fixed: M1 to M5, PASS or FAIL with their values, vertical's breach cost as a diagnostic, and
    the compute projection."""
    flags = ["--immune-upkeep", repr(opt.immune_upkeep)]
    for flag, _, _ in TUNED:
        value = getattr(opt, flag[2:].replace("-", "_"))
        if value is not None:
            flags += [flag, repr(value)]
    folders, seconds = worlds(opt.label or "check", ARMS, opt, flags)
    made = config(folders["vertical", opt.seeds[0]], "vertical")
    quantum_gen, total = made["immune"]["quantum_gen"], made["gens"]
    logs = {arm: [jsonl(folders[arm, seed] / ("net_world-immune-%s.jsonl" % arm)) for seed in opt.seeds]
            for arm in ARMS}
    print("\n".join(verdicts(criteria(logs, quantum_gen, total), quantum_gen, len(opt.seeds))))
    print("\n".join(diagnostics(breach_cost(logs, quantum_gen, total), quantum_gen)))
    print(compute(seconds, opt.max_layers))
    exploring(opt, "every value, and the compute,")


def main():
    opt = options(sys.argv[1:])
    (gain if opt.command == "gain" else check)(opt)


if __name__ == "__main__":
    main()
