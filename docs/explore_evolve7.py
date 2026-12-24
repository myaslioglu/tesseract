#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""What was looked at in the study of evolve-7 beyond its plan. Exploratory: none of it is a test the study was made for.

From the rows: how the two abilities stand to each other, and how much of what being told would save each arm wins back. From
hives of the study lived again: what becomes of beings born with a lie, and how soon a truth returns that was put aside.

Usage: python3 docs/explore_evolve7.py       # reads data/evolve7/study/runs.jsonl; some four minutes on eight cores
"""
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

for _name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(_name, "1")
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import numpy as np                                        # noqa: E402

from make_evolve7 import by_arm, compared                 # noqa: E402
from mind import CHOICES                                  # noqa: E402
from selves import WEARY, Numbers, Selves, doubt_of, measure                          # noqa: E402

EIGHT = tuple(range(3001, 3009))                           # of both kinds
STUDYING = (3003, 3006, 3007, 3008, 3012, 3013, 3014, 3018)                             # where studying shelters
AFTER = (0, 5, 10, 15, 20, 30)


def alive_again(arm, seed):
    """A hive of the study, not begun yet."""
    born = json.loads((HERE.parent / "data" / "evolve7" / "ancestors.json").read_text(encoding="utf-8"))
    return Selves(Numbers(), seed, arm, ancestors=born["genes"], doubt=doubt_of(born, arm))


def born_deceived(job):
    """Of every being but the founders: its group, how it lived, and after how many days a lie it was born with was over."""
    w = alive_again(*job)
    free, evening = {}, w.evening

    def ends():
        evening()
        for b in w.alive:
            if b.deep_at_birth and b.truth.lied is None:
                free.setdefault(b.id, w.today - b.born)
    w.evening = ends
    w.run(400)
    beings = []
    for b in w.dead + w.alive:
        if b.generation > 1:
            lied_to = any(h["kind"] == "lie" for h in b.harmed)
            false = CHOICES[int(np.argmax(b.mind.born_with[:, WEARY]))]           # what it was born trusting against weariness
            beings.append({"group": "born deceived" if b.deep_at_birth else "lied to" if lied_to else "neither",
                           "whole_life": b.died is not None, "days": (b.died or w.today) - b.born, "free": free.get(b.id),
                           "children": len(b.children), "rest": b.counts["rest"], "lived": sum(b.counts.values()),
                           "cause": b.cause, "false": false, "did_it": b.counts.get(false, 0),
                           "doubted": b.mind.believes(false, "weary") < b.mind.born_with[CHOICES.index(false), WEARY] / 2})
    return job, measure(w)["main"], beings


def returning(seed):
    """How strongly beings believe that studying shelters, just before they begin again and on the days after."""
    w = alive_again("sourceless", seed)
    begun, begin, evening = [], w.begin_again, w.evening

    def begins(b):
        begun.append((b, w.today, b.mind.believes("study", "danger"), {}))
        begin(b)

    def ends():
        evening()
        for b, day, _, later in begun:
            if w.today - day in AFTER and b.died is None:
                later[w.today - day] = b.mind.believes("study", "danger")
    w.begin_again, w.evening = begins, ends
    w.run(400)
    return seed, measure(w)["main"], [(before, later) for _, day, before, later in begun if day > 200]


def from_rows(rows):
    of, seeds = by_arm(rows)
    days = {name: np.array([of[name][s]["main"] for s in seeds], dtype=float) for name in of}
    ref = days["blind, no harm"].mean()
    known, unknown = days["whole"] - days["clinging"], days["sourceless"] - days["neither"]
    lived_on = [min(of[arm][s]["alive"] for arm in ("whole", "clinging")) > 0 for s in seeds]
    for name, d in (("told less blind", days["told"] - days["blind"]), ("neither less blind", days["neither"] - days["blind"]),
                    ("routine less blind", days["routine"] - days["blind"]),
                    ("beginning again is worth more to who does not know its sources, by", unknown - known),
                    ("both abilities together, over neither", days["whole"] - days["neither"]),
                    ("whole less clinging, without hives that died out in either", known[lived_on])):
        c = compared(d, np.zeros(len(d)))
        print("- %s: %+.0f days (%+.0f to %+.0f), %+.1f %%, better in %d of %d, p = %.2g" % (
            name, c["mean"], *c["interval"], 100 * c["mean"] / ref, c["better"], len(d), c["p"]))
    rng = np.random.default_rng(3)
    draws = [np.arange(len(seeds))] + [rng.integers(0, len(seeds), len(seeds)) for _ in range(4000)]
    won = []
    for arm in ("whole", "clinging", "sourceless", "neither", "inward", "rule", "routine"):
        whole, some, least = days["told"], days[arm], days["blind"]
        share = [100 * (some[i].mean() - least[i].mean()) / (whole[i].mean() - least[i].mean()) for i in draws]
        won.append("%s %.0f %% (%.0f to %.0f)" % (arm, share[0], *np.quantile(share[1:], (0.025, 0.975))))
    print("- of what being told would save, beside never looking:", "; ".join(won))


def main():
    study = HERE.parent / "data" / "evolve7" / "study" / "runs.jsonl"
    rows = [json.loads(line) for line in study.read_text(encoding="utf-8").splitlines()]
    known = {(r["arm"], r["seed"]): r["main"] for r in rows if r["harm"]}
    from_rows(rows)
    with ProcessPoolExecutor(max(1, (os.cpu_count() or 2) - 2)) as pool:
        lives = list(pool.map(born_deceived, [(arm, seed) for arm in ("blind", "neither", "whole") for seed in EIGHT]))
        truths = list(pool.map(returning, STUDYING))
    for (arm, seed), main_number in [(job, n) for job, n, _ in lives] + [(("sourceless", s), n) for s, n, _ in truths]:
        if known[arm, seed] != main_number:
            raise SystemExit("%s, seed %d, did not live the days it lived in the study" % (arm, seed))
    for arm in ("blind", "neither", "whole"):
        some = [b for job, _, beings in lives if job[0] == arm for b in beings]
        lied = [b for b in some if b["group"] == "born deceived"]
        free = [b["free"] for b in lied if b["free"] is not None]
        print("- %s: %d born deceived, %d of them rid of it while they lived%s" % (
            arm, len(lied), len(free), ", half of these within %.0f days" % np.median(free) if free else ""))
        if not free:
            print("    %d of them came to believe less than half as much in the false work; %d trusted having children, and %d of "
                  "these never had one" % (sum(b["doubted"] for b in lied), sum(b["false"] == "breed" for b in lied),
                                           sum(b["false"] == "breed" and not b["did_it"] for b in lied)))
        for group in ("born deceived", "lied to", "neither"):
            g = [b for b in some if b["group"] == group and b["whole_life"]]
            print("    %-13s %5d whole lives: %.0f days, %.2f children, rest on %.1f %% of the days, %.0f %% starved" % (
                group, len(g), np.mean([b["days"] for b in g]), np.mean([b["children"] for b in g]),
                100 * sum(b["rest"] for b in g) / sum(b["lived"] for b in g),
                100 * np.mean([b["cause"] == "starved" for b in g])))
    begun = [x for _, _, some in truths for x in some]
    print("- sourceless, where studying shelters: %d began again after day 200; they believe that studying shelters:" % len(begun),
          "%.2f just before;" % np.mean([before for before, _ in begun]), "; ".join(
              "day %d %.2f (%d alive)" % (k, np.mean(held), len(held))
              for k in AFTER for held in [[later[k] for _, later in begun if k in later]]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
