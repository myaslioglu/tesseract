#!/usr/bin/env python3
"""What was seen in evolve-3's logs before the ranking study was planned (docs/RANKING_STUDY.md).

    python3 docs/seen_before_ranking.py

Exploratory, from the published organism logs in data/evolve3/ only. A life
is measured twice on its era's task, each time on 128 fresh questions: `acc`
is the accuracy survival sees, `acc_by_hop` (at the era's depth) is logged
and used for nothing. The two are parallel forms of one test, so their
agreement among the brains of a generation says how reliable the first is.

A brain counts as a solver here when the accuracy survival saw is 0.95 or
more, as in evolve-3's write-up. Everything is computed within a generation:
each brain's value less the mean of its generation.
"""
import json
from pathlib import Path

import numpy as np

DATA = Path(__file__).resolve().parent.parent / "data" / "evolve3"
ERAS = {2: range(3, 15), 3: range(15, 30)}              # --eras 3,12,15
ARMS = {"evolve": "the evolving population (survival ranks points)",
        "evolveE": "the energy rule (seeds 12 to 26 have organism logs)",
        "drift": "random survival"}
SOLVED, COST = 0.95, 5


def generations(arm):
    """Every generation of every run of an arm: (seed, generation, its brains)."""
    for path in sorted(DATA.glob("%s-s*.organisms.jsonl" % arm)):
        seed = int(path.name[len(arm) + 2:-len(".organisms.jsonl")])
        by_gen = {}
        for line in open(path):
            o = json.loads(line)
            by_gen.setdefault(o["gen"], []).append(o)
        for gen, brains in sorted(by_gen.items()):
            yield seed, gen, brains


def phase(brains):
    solvers = sum(b["acc"] >= SOLVED for b in brains)
    return "no solver yet" if solvers == 0 else ("solvers a minority" if solvers < len(brains) / 2 else "solvers half or more")


def within(values):
    v = np.array(values, float)
    return v - v.mean()


def corr(x, y):
    x, y = np.array(x), np.array(y)
    return float((x * y).sum() / np.sqrt((x ** 2).sum() * (y ** 2).sum()))


print("1. How well two measurements of one brain agree (128 questions each), among the brains of a generation")
for arm, name in ARMS.items():
    print("  %s" % name)
    for hops, gens in ERAS.items():
        cells = {}
        for seed, gen, brains in generations(arm):
            if gen not in gens or len(brains) < 3:
                continue
            seen = [b["acc"] for b in brains]
            unseen = [b["acc_by_hop"][hops - 1] for b in brains]
            kept = sum(b["survived"] for b in brains)
            c = cells.setdefault(phase(brains), {"x": [], "y": [], "err": [], "same": [], "chance": [], "sd": [], "gens": 0})
            c["x"] += list(within(seen))
            c["y"] += list(within(unseen))
            c["err"] += [(a - b) ** 2 / 2 for a, b in zip(seen, unseen)]
            top_seen = set(np.argsort(-np.array(seen), kind="stable")[:kept])
            top_unseen = set(np.argsort(-np.array(unseen), kind="stable")[:kept])
            c["same"].append(len(top_seen & top_unseen) / max(1, kept))
            c["chance"].append(kept / len(brains))
            c["sd"].append(np.std(seen, ddof=1))
            c["gens"] += 1
        for ph in ("no solver yet", "solvers a minority", "solvers half or more"):
            if ph in cells:
                c = cells[ph]
                r = corr(c["x"], c["y"])
                print("    %d hops, %-21s %3d generations, %4d brains | sd of accuracy in a generation %.3f, of its error %.3f"
                      " | r = %.2f (Spearman-Brown, 1024 questions: %.2f)"
                      " | the top by one measurement that are the top by the other: %.2f (by chance %.2f)"
                      % (hops, ph + ":", c["gens"], len(c["x"]), np.mean(c["sd"]), np.sqrt(np.mean(c["err"])), r,
                         8 * r / (1 + 7 * r), np.mean(c["same"]), np.mean(c["chance"])))

print("\n2. The points survival ranks, in the evolving population, in generations without a solver")
for hops, gens in ERAS.items():
    a, b, total, kept_ret, hunters, n, pairs, tied = [], [], [], [], 0, 0, 0, 0
    for seed, gen, brains in generations("evolve"):
        if gen not in gens or len(brains) < 3 or phase(brains) != "no solver yet":
            continue
        a += list(within([round(o["acc"] * 24) for o in brains]))
        b += list(within([round(o["acc_by_hop"][hops - 1] * 24) for o in brains]))
        total += list(within([o["pts"] for o in brains]))
        kept_ret += [o["ret"] for o in brains]
        hunters += sum(o["hunter"] for o in brains)
        n += len(brains)
        pts = [o["pts"] for o in brains]
        pairs += len(pts) * (len(pts) - 1) // 2
        tied += sum(pts[i] == pts[j] for i in range(len(pts)) for j in range(i + 1, len(pts)))
    print("  %d hops: accuracy points (24 x accuracy, rounded) of the two measurements: r = %.2f"
          " | the points ranked against the other measurement's accuracy points: r = %.2f"
          " | retention is 1.00 in %.1f%% of brains | hunters %.1f%% | pairs of brains of a generation tied on points: %.1f%%"
          % (hops, corr(a, b), corr(total, b), 100 * np.mean(np.array(kept_ret) >= 0.9995), 100 * hunters / n, 100 * tied / pairs))

print("\n3. Who does not survive, and why (energy below %d is below the floor)" % COST)
for arm, name in ARMS.items():
    for hops, gens in ERAS.items():
        n = below = starved = outranked = solvers = solvers_below = 0
        for seed, gen, brains in generations(arm):
            if gen not in gens:
                continue
            n += len(brains)
            below += sum(o["energy"] < COST for o in brains)
            starved += sum(o["energy"] < COST and not o["survived"] for o in brains)
            outranked += sum(o["energy"] >= COST and not o["survived"] for o in brains)
            solvers += sum(o["acc"] >= SOLVED for o in brains)
            solvers_below += sum(o["acc"] >= SOLVED and o["energy"] < COST for o in brains)
        print("  %-52s %d hops: %4d brains, %4.1f%% below the floor | did not survive: %4d below the floor, %4d above it"
              " | solvers below the floor: %d of %d" % (name, hops, n, 100 * below / n, starved, outranked, solvers_below, solvers))

print("\n4. Is partial progress passed on? Children on parents, parents below 0.5 on both measurements, same era")
for arm, name in ARMS.items():
    for hops, gens in ERAS.items():
        by_run = {}
        for seed, gen, brains in generations(arm):
            by_run.setdefault(seed, {})[gen] = brains
        x, y = [], []
        for run in by_run.values():
            for gen in gens:
                if gen + 1 not in gens or gen not in run or gen + 1 not in run:
                    continue
                parents = {o["id"]: o for o in run[gen]}
                pairs = [(parents[k["parent"]], k) for k in run[gen + 1] if k["parent"] in parents and not k["hunter"]]
                pairs = [(p, k) for p, k in pairs if max(p["acc"], p["acc_by_hop"][hops - 1]) < 0.5]
                if len(pairs) >= 3:
                    x += list(within([p["acc_by_hop"][hops - 1] for p, k in pairs]))
                    y += list(within([(k["acc"] + k["acc_by_hop"][hops - 1]) / 2 for p, k in pairs]))
        x, y = np.array(x), np.array(y)
        print("  %-52s %d hops: %4d pairs | child's accuracy (mean of its two measurements) on the parent's unseen one:"
              " r = %+.2f, slope %+.2f" % (name, hops, len(x), corr(x, y), float((x * y).sum() / (x ** 2).sum())))

print("\n5. Runs in which a solver appears in the two-hop era, and runs that recover (mean accuracy 0.9 at some generation)")
for arm, name in ARMS.items():
    found, runs = set(), set()
    for seed, gen, brains in generations(arm):
        runs.add(seed)
        if gen in ERAS[2] and any(o["acc"] >= SOLVED for o in brains):
            found.add(seed)
    recovered = 0
    for seed in runs:
        log = [json.loads(line) for line in open(DATA / ("%s-s%d.jsonl" % (arm, seed)))]
        recovered += any(g < len(log) and log[g]["mean_acc"] >= 0.9 for g in ERAS[2])
    print("  %-52s a solver in %d of %d runs, recovered %d" % (name, len(found), len(runs), recovered))
