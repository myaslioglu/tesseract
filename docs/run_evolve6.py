#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Run the study of evolve-6: every arm in the same hundred fresh hives. Its plan stands in docs/EVOLVE6.md.

The world, the ancestors and the rule are those of the pilot's last round, as committed: no number is a flag here.
The hives are the first fifty seeds from 1001 up in which guarding shelters from storms and the first fifty in which
studying does; what kind a hive is follows from its seed alone, before anything has run.

Usage: python3 docs/run_evolve6.py        # about an hour on an eight-core machine; stopped, it goes on where it was
A row for each run goes to data/evolve6/study/runs.jsonl; the raw records stay in runs/evolve6-study (not in git).
"""
import argparse
import dataclasses
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

for _name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(_name, "1")                      # one thread a world: several worlds run side by side
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import pilot_evolve6 as pilot                             # noqa: E402
from beings import SHELTERS, Params, Ways                 # noqa: E402

FIRST_SEED, OF_EACH = 1001, 50
ALONE = ("whole", "alone", "instinct", "knowing", "careless", "fixed", "told", "deaf", "lottery")      # arms that copy no other
ARMS = ALONE + tuple(name for name, _ in pilot.ROTAS)


def hives():
    """The study's seeds, by what shelters in their hive."""
    found, seed = {kind: [] for kind in SHELTERS}, FIRST_SEED
    while min(map(len, found.values())) < OF_EACH:
        kind = Ways.of(Params(), seed).shelter
        if len(found[kind]) < OF_EACH:
            found[kind].append(seed)
        seed += 1
    return found


def run(seeds, days, out, raw, jobs, params=None, only=ARMS):
    """Every arm in every hive that has no row yet; a row is written as soon as it and those before it are done."""
    ancestors = json.loads((HERE.parent / "data" / "evolve6" / "ancestors.json").read_text(encoding="utf-8"))
    numbers = dataclasses.asdict(params or Params())
    if params is None and pilot.other_world(ancestors["params"], numbers):
        raise SystemExit("the ancestors lived in another world than beings.Params says")
    out.parent.mkdir(parents=True, exist_ok=True)
    done = {(r["arm"], r["seed"]) for r in map(json.loads, out.read_text(encoding="utf-8").splitlines())} if out.exists() else set()
    models = {arm: None for arm in ALONE} | dict(pilot.ROTAS)
    for wave in (ALONE, tuple(arm for arm in ARMS if arm not in ALONE)):                     # a rota needs its model's days
        todo = [(seed, arm, models[arm], days, numbers, ancestors["genes"], str(raw))
                for seed in seeds for arm in wave if arm in only and (arm, seed) not in done]
        with open(out, "a", encoding="utf-8") as fh:
            if jobs == 1:
                for job in todo:
                    fh.write(json.dumps(pilot.one_run(job)) + "\n")
                continue
            with ProcessPoolExecutor(jobs) as pool:
                for n, row in enumerate(pool.map(pilot.one_run, todo), 1):
                    fh.write(json.dumps(row) + "\n")
                    fh.flush()
                    if n % 50 == 0:
                        print("%d of %d" % (n, len(todo)), flush=True)


def main():
    p = argparse.ArgumentParser(allow_abbrev=False, description=__doc__.splitlines()[0])
    p.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    p.add_argument("--out", type=Path, default=HERE.parent / "data" / "evolve6" / "study" / "runs.jsonl")
    p.add_argument("--raw", type=Path, default=HERE.parent / "runs" / "evolve6-study")
    opt = p.parse_args()
    run(sorted(seed for seeds in hives().values() for seed in seeds), 400, opt.out, opt.raw, opt.jobs)
    return 0


if __name__ == "__main__":
    sys.exit(main())
