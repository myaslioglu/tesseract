#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""What is the gain of the study of evolve-6 made of? Arms added by a reader of its report, after the study.

None of this was planned; docs/EVOLVE6.md tells it as such. The arms, in eighty hives of their own (seeds 9600-9689):
  only_danger      whole that learns only what keeps it safe, from its own days and from what the attacked tell
  not_danger       learns only what a meal, a rest and a study day bring; about danger it stays with instinct
  only_hunger      learns only how well a meal fills it
  knowing_plus     born knowing what shelters, and learns what not_danger learns
  born_and_learns  whole, born knowing what shelters
  no_inheritance   whole whose children are born believing instinct, not what their parent believed
  old_tales        whole that hears its own day's alarm, but tales of another day
and instinct, whole, knowing and deaf as in the study.

Usage: python3 docs/extra_evolve6.py --out FILE      # some 25 minutes on an eight-core machine
The rows of the reader's runs are in data/evolve6/study/extra.jsonl.
"""
import argparse
import json
import os
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

for _name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(_name, "1")                      # one thread a world: several worlds run side by side
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from beings import SHELTERS, Params, Ways, World          # noqa: E402
from mind import Mind                                     # noqa: E402

BASE = {"only_danger": "whole", "not_danger": "alone", "only_hunger": "alone", "knowing_plus": "alone", "born_and_learns": "whole",
        "no_inheritance": "whole", "old_tales": "deaf"}
ARMS = {"guard": ("instinct", "whole", "deaf", "only_danger", "not_danger", "only_hunger", "no_inheritance", "old_tales"),
        "study": ("instinct", "whole", "deaf", "knowing", *BASE)}
FIRST_SEED, OF_EACH = 9600, 40


class Extra(World):
    """A hive of the study with one thing taken from its beings' minds, or given to them."""

    def __init__(self, params, seed, name, ancestors=None):
        self.name = name
        super().__init__(params, seed, BASE.get(name, name), ancestors=ancestors)
        if name in ("knowing_plus", "born_and_learns"):
            for b in self.alive:
                b.mind = Mind.born(b.genes, self.luck(), (self.ways.shelter,))

    def _learn(self, b, works, need, much, chance=False):
        learns = {"only_danger": need == "danger", "not_danger": need != "danger", "knowing_plus": need != "danger", "only_hunger": need == "hunger"}
        if learns.get(self.name, True):
            super()._learn(b, works, need, much, chance)

    def _child(self, b):
        child = super()._child(b)
        if self.name == "no_inheritance":
            child.mind = Mind.born(child.genes, self.luck())
        return child

    def senses(self, b, heard=None):
        return super().senses(b, None if self.name == "old_tales" else heard)


def hives():
    found, seed = {kind: [] for kind in SHELTERS}, FIRST_SEED
    while min(map(len, found.values())) < OF_EACH:
        kind = Ways.of(Params(), seed).shelter
        if len(found[kind]) < OF_EACH:
            found[kind].append(seed)
        seed += 1
    return found


def one(job):
    seed, name, genes, days = job
    w = Extra(Params(), seed, name, genes).run(days)
    deaths = Counter()
    for r in w.records:
        deaths.update(r["deaths"])
    lived = [sum(r["alive"] for r in w.records if (r["day"] > days // 2) == late) for late in (False, True)]
    return {"seed": seed, "arm": name, "shelter": w.ways.shelter, "first": lived[0], "main": lived[1], "alive": w.records[-1]["alive"],
            "last_day": w.records[-1]["day"], "deaths": dict(deaths)}


def main():
    p = argparse.ArgumentParser(allow_abbrev=False, description=__doc__.splitlines()[0])
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    opt = p.parse_args()
    genes = json.loads((ROOT / "data" / "evolve6" / "ancestors.json").read_text(encoding="utf-8"))["genes"]
    jobs = [(seed, arm, genes, 400) for kind, seeds in hives().items() for seed in seeds for arm in ARMS[kind]]
    with ProcessPoolExecutor(opt.jobs) as pool, open(opt.out, "w", encoding="utf-8") as fh:
        for row in pool.map(one, jobs):
            fh.write(json.dumps(row) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
