#!/usr/bin/env python3
"""What evolve-3's organism logs had shown before the single-brain study was planned.

    python3 docs/seen_before_single_brain.py

It prints the two counts that docs/SINGLE_BRAIN_STUDY.md cites under "What was
seen before this plan". They were explored, not planned: no test is made on
them.

A life is one record of data/evolve3/<arm>-s<seed>.organisms.jsonl. Here a
brain "solved" its era's task when the accuracy survival saw at the end of its
life (128 questions) was 0.95 or more. The study's own measure is another: a
run has recovered when its mean accuracy reaches 0.9.
"""
import json
from pathlib import Path

OLD = Path(__file__).resolve().parent.parent / "data" / "evolve3"
SOLVED = 0.95
POPULATIONS = {"evolve": "the evolving population", "evolveE": "the energy rule (15 runs)",
               "drift": "random survival"}


def era(gen):
    return 0 if gen < 3 else 1 if gen < 15 else 2          # --eras 3,12,15: one, two, three hops


def lives(arm):
    """Every life of an arm, with the record of its parent's life (None for a founder)."""
    for path in sorted(OLD.glob(arm + "-s*.organisms.jsonl")):
        orgs = [json.loads(line) for line in open(path)]
        by_id = {(o["gen"], o["id"]): o for o in orgs}
        for o in orgs:
            yield o, by_id.get((o["gen"] - 1, o["parent"]))


def by_depth(arm):
    """Two-hop era, hunters left out, parent had not solved two hops: [solved, lives] at 3 layers and at 4 or more."""
    count = {3: [0, 0], 4: [0, 0]}
    for o, p in lives(arm):
        if era(o["gen"]) != 1 or o["hunter"] or o["layers"] < 3:
            continue
        if p is not None and era(p["gen"]) == 1 and p["acc"] >= SOLVED:
            continue
        depth = min(o["layers"], 4)
        count[depth][1] += 1
        count[depth][0] += o["acc"] >= SOLVED
    return count


def kept(arm):
    """Lives of the two- and three-hop eras whose parent had solved the same task: [solved again, lives]."""
    again = n = 0
    for o, p in lives(arm):
        if p is not None and era(o["gen"]) > 0 and era(p["gen"]) == era(o["gen"]) and p["acc"] >= SOLVED:
            n += 1
            again += o["acc"] >= SOLVED
    return again, n


print("brains of the two-hop era that did not hunt and whose parent had not solved two hops:")
print("how many ended their own life solving it, by depth")
total = {3: [0, 0], 4: [0, 0]}
for arm, name in POPULATIONS.items():
    c = by_depth(arm)
    print("  %-28s 3 layers %2d of %4d | 4 or more %2d of %3d" % (name, *c[3], *c[4]))
    for depth in total:
        total[depth] = [a + b for a, b in zip(total[depth], c[depth])]
print("  %-28s 3 layers %2d of %4d (%.1f%%) | 4 or more %2d of %3d (%.1f%%)"
      % ("the three together", *total[3], 100 * total[3][0] / total[3][1], *total[4], 100 * total[4][0] / total[4][1]))
print("\nlives of the two- and three-hop eras whose parent had solved the same task (hunters included):")
print("how many ended solving it again")
for arm, name in list(POPULATIONS.items()) + [("train4", "one brain born with 4 layers")]:
    again, n = kept(arm)
    print("  %-28s %3d of %3d (%.0f%%)" % (name, again, n, 100 * again / n))
