#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The pilot of evolve-8: is there something to remember here, and can a hive that forgets live to be compared with?

Every arm lives in the same sixteen hives, once in a world that stays as it is and once in one that changes before the third
great hunger. The five conditions were set in the design. What a round found, and what was changed after it and why, stands in
docs/MEMORY.md.

Usage: python3 docs/pilot_memory.py --round 1        # about a quarter of an hour on an eight-core machine
It writes data/evolve8/round-1.json. Every number of the world (memory.Numbers) is a flag here too.
"""
import argparse
import dataclasses
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

for _name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(_name, "1")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import numpy as np                                        # noqa: E402

from memory import ARMS, PROGRAMS, Memory, Numbers, measure                            # noqa: E402
from selves import doubt_of                               # noqa: E402
from world_net import code_version                        # noqa: E402

DAYS = 600
WORLDS = {False: "The world stays as it is", True: "The world changes before the third hunger"}
ALL = tuple((arm, changes) for changes in WORLDS for arm in ARMS)
FIRST_SEED, MOST_HIVES = {1: 2901, 2: 2921, 3: 2961}, 20                      # hives that no earlier work has seen


def one_run(job):
    (arm, changes), seed, numbers, born, days = job
    began = time.perf_counter()
    w = Memory(Numbers(**numbers), seed, arm, changes, ancestors=born["genes"], doubt=doubt_of(born, arm)).run(days)
    return {**measure(w), "seconds": round(time.perf_counter() - began, 1)}


def runs(which, seeds, numbers, born, days=DAYS, jobs=1):
    todo = [(run, seed, numbers, born, days) for run in which for seed in seeds]
    if jobs == 1:
        return list(map(one_run, todo))
    with ProcessPoolExecutor(jobs) as pool:
        return list(pool.map(one_run, todo))


def by_arm(rows, changes):
    """The rows of one of the two worlds, by arm and hive."""
    of = {}
    for r in rows:
        if r["changes"] == changes:
            of.setdefault(r["arm"], {})[r["seed"]] = r
    return of


def verdict(rows):
    """The five conditions of the design, each with what was found."""
    stays = by_arm(rows, False)
    seeds = sorted(stays["forgets"])
    again = [h["saw"] == 0 for r in rows for h in r["hungers"][1:]]
    gone = float(np.mean(again))
    knowing, forgets = (np.array([stays[arm][s]["from_second"] for s in seeds], dtype=float) for arm in ("knowing", "forgets"))
    wins, gain = float(np.mean(knowing > forgets)), float(knowing.mean() / forgets.mean() - 1)
    lives = float(np.mean([r["alive"] > 0 for r in stays["forgets"].values()]))
    right = float(np.mean([r["hungers"][0].get("lesson") is True for r in stays["forgets"].values()]))       # it is one in all arms
    longest = max(r["seconds"] for r in rows)
    return [("when a hunger returns nobody who lived through the last one is alive, in 9 cases of 10", gone >= 0.9,
             "%.0f %% of %d" % (100 * gone, len(again))),
            ("knowing beats forgets in 3 hives of 4, by 15 % of the days from the second hunger on", wins >= 0.75 and gain >= 0.15,
             "%.0f %% of hives, by %.1f %%" % (100 * wins, 100 * gain)),
            ("half of the hives that forget live to the end", lives >= 0.5, "%.0f %%" % (100 * lives)),
            ("7 hives of 10 draw the right lesson from the first hunger", right >= 0.7, "%.0f %%" % (100 * right)),
            ("a run takes less than ten minutes", longest < 600, "the longest %.0f s" % longest)]


def met(R, k):
    """The hungers of that number that hives met."""
    return [r["hungers"][k] for r in R if len(r["hungers"]) > k and "there" in r["hungers"][k]]


def share(part, whole):
    return "%.0f %%" % (100 * part / whole) if whole else ""


def table(rows, changes, number):
    """One world: every arm in one line of Markdown. Who knew is counted over the beings of all hives, and by how many mouths
    over those who held a story at all."""
    of = by_arm(rows, changes)
    ref = np.mean([r[number] for r in of["forgets"].values()])
    out = ["| arm | days of life | of forgets | alive at the end | knew what helps, 2nd (mouths) | 3rd | 4th | right lesson from the first |",
           "|" + "---|" * 8]
    for name, some in of.items():
        R, knew = list(some.values()), []
        for k in range(1, 4):
            H = [r["hungers"][k] for r in R if len(r["hungers"]) > k]
            hold = [h["hold"] * h["alive_at_sign"] for h in H]
            mouths = "(%.1f)" % (sum(h["links"] * n for h, n in zip(H, hold)) / sum(hold)) if sum(hold) else ""
            knew.append(("%s %s" % (share(sum(h["know"] * h["alive_at_sign"] for h in H), sum(h["alive_at_sign"] for h in H)), mouths)).strip())
        out.append("| %s | %.0f | %.0f %% | %d of %d | %s | %s |" % (
            name, np.mean([r[number] for r in R]), 100 * np.mean([r[number] for r in R]) / ref, sum(r["alive"] > 0 for r in R), len(R),
            " | ".join(knew), share(sum(r["hungers"][0].get("lesson") is True for r in R), len(R))))
    return "\n".join(out)


def table_fared(rows, changes):
    """One world, hunger by hunger, over the beings of all hives: how many were ready, how many of those who saw it begin were alive
    at its end, and how many starved. The others died of old age or in storms."""
    of = {"ready": lambda h: h["ready"] * h["there"], "alive at its end": lambda h: h["through"], "starved": lambda h: h["died"]["starved"]}
    out = ["| arm | " + " | ".join("%s, 1st | 2nd | 3rd | 4th" % what for what in of) + " |", "|" + "---|" * 13]
    for name, some in by_arm(rows, changes).items():
        H = [[h for h in met(list(some.values()), k) if "through" in h] for k in range(4)]
        out.append("| %s | %s |" % (name, " | ".join(share(sum(map(count, L)), sum(h["there"] for h in L)) for count in of.values() for L in H)))
    return "\n".join(out)


def differences(rows, pairs, changes, number):
    of = by_arm(rows, changes)
    ref = np.mean([r[number] for r in of["forgets"].values()])
    out = []
    for a, b in pairs:
        d = np.array([of[a][s][number] - of[b][s][number] for s in sorted(of[a])], dtype=float)
        out.append("- %s less %s: %+.1f %% (standard error %.1f), better in %d of %d" % (
            a, b, 100 * d.mean() / ref, 100 * d.std(ddof=1) / len(d) ** 0.5 / ref, (d > 0).sum(), len(d)))
    return "\n".join(out)


PAIRS = (("told", "descent"), ("written", "told"), ("tellers", "descent"), ("tellers", "told"), ("descent", "forgets"),
         ("weighed", "written"), ("both", "written"), ("knowing", "written"), ("knowing", "forgets"))
PAIRS_CHANGED = (("written", "told"), ("written", "forgets"), ("told", "forgets"), ("descent", "forgets"), ("tellers", "told"))
PAIRS_AFTER = (("written", "told"), ("weighed", "written"), ("written", "forgets"), ("told", "forgets"))


def told(rows):
    return "\n\n".join((
        "**%s.** Days of life from the second hunger to the end." % WORLDS[False], table(rows, False, "from_second"),
        table_fared(rows, False), differences(rows, PAIRS, False, "from_second"),
        "**%s.** Days of life in the sixty days from the beginning of the third hunger." % WORLDS[True], table(rows, True, "third"),
        table_fared(rows, True),
        differences(rows, PAIRS_CHANGED, True, "third"), "From the third hunger to the end:",
        differences(rows, PAIRS_AFTER, True, "from_third") + "\n\n(all in per cent of *forgets*)"))


def main(argv=None):
    p = argparse.ArgumentParser(allow_abbrev=False, description=__doc__.splitlines()[0])
    p.add_argument("--round", type=int, required=True, choices=sorted(FIRST_SEED))
    p.add_argument("--hives", type=int, default=16)
    p.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    p.add_argument("--ancestors", type=Path, default=ROOT / "data" / "evolve7" / "ancestors.json")
    p.add_argument("--out", type=Path)
    for f in dataclasses.fields(Numbers):
        p.add_argument("--" + f.name.replace("_", "-"), type=type(f.default), default=f.default)
    opt = p.parse_args(argv)
    if not 1 <= opt.hives <= MOST_HIVES:
        p.error("--hives takes 1 to %d" % MOST_HIVES)
    numbers = {f.name: getattr(opt, f.name) for f in dataclasses.fields(Numbers)}
    born, seed = json.loads(opt.ancestors.read_text(encoding="utf-8")), FIRST_SEED[opt.round]
    rows = runs(ALL, range(seed, seed + opt.hives), numbers, born, jobs=opt.jobs)
    print(told(rows))
    print("\n| condition | | found |\n|---|---|---|")
    for what, ok, got in verdict(rows):
        print("| %s | %s | %s |" % (what, "holds" if ok else "**fails**", got))
    out = opt.out or ROOT / "data" / "evolve8" / ("round-%d.json" % opt.round)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"round": opt.round, "numbers": numbers, "code": code_version(PROGRAMS)})[:-1] + ', "runs": [\n'
                   + ",\n".join(json.dumps(r) for r in rows) + "\n]}\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
