#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Run the study of evolve-8: what a hive still knows of a danger that nobody alive has seen. Its plan stands in docs/MEMORY.md.

Two hundred fresh hives, the first hundred seeds from 6001 up of each kind of shelter; eight arms; each hive in a world that stays
as it is and in one that changes before the third great hunger. No number of the world is a flag here.

Usage: python3 docs/run_memory.py        # three or four hours on an eight-core machine; stopped, it goes on where it was
A row for each run goes to data/evolve8/study/runs.jsonl, and beside it made.json says which programs made them: with others it
does not go on. `python3 memory.py --choices` makes the days of any one again.
"""
import argparse
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

for _name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(_name, "1")
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import pilot_memory as pilot                              # noqa: E402
from beings import SHELTERS, Ways                         # noqa: E402
from memory import PROGRAMS, Numbers                      # noqa: E402
from world_net import code_version                        # noqa: E402


def hives(first, of_each):
    """The first seeds from `first` up, so many of each kind of shelter; the kind follows from the seed alone."""
    found, seed = {kind: [] for kind in SHELTERS}, first
    while min(map(len, found.values())) < of_each:
        kind = Ways.of(Numbers(), seed).shelter
        if len(found[kind]) < of_each:
            found[kind].append(seed)
        seed += 1
    return found


def todo():
    """Every run of the study: (arm, whether the world changes), and its hive."""
    return [(run, seed) for seed in sorted(s for seeds in hives(6001, 100).values() for s in seeds) for run in pilot.ALL]


def rows_of(path):
    """The rows there are; a last one that was cut in the middle is not one."""
    lines = path.read_text(encoding="utf-8").split("\n") if path.exists() else [""]
    return [json.loads(line) for line in lines[:-1]]


def run(wanted, out, born, jobs, days=pilot.DAYS, numbers=None):
    out.parent.mkdir(parents=True, exist_ok=True)
    made, code, rows = out.parent / "made.json", code_version(PROGRAMS), rows_of(out)
    if out.exists():
        begun = json.loads(made.read_text(encoding="utf-8"))["code"]
        if any(begun[name] != code[name] for name in PROGRAMS):
            raise SystemExit("%s was begun with other programs: move it away to begin anew" % out)
        code = begun
    made.write_text(json.dumps({"code": code}, indent=1) + "\n", encoding="utf-8")
    out.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    have = {((r["arm"], r["changes"]), r["seed"]) for r in rows}
    left = [(which, seed, numbers or {}, born, days) for which, seed in wanted if (which, seed) not in have]
    with open(out, "a", encoding="utf-8") as fh:
        if jobs == 1:
            for job in left:
                fh.write(json.dumps(pilot.one_run(job)) + "\n")
            return
        with ProcessPoolExecutor(jobs) as pool:
            for n, row in enumerate(pool.map(pilot.one_run, left), 1):
                fh.write(json.dumps(row) + "\n")
                fh.flush()
                if n % 200 == 0:
                    print("%d of %d" % (n, len(left)), flush=True)


def main():
    p = argparse.ArgumentParser(allow_abbrev=False, description=__doc__.splitlines()[0])
    p.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    p.add_argument("--out", type=Path, default=HERE.parent / "data" / "evolve8" / "study" / "runs.jsonl")
    opt = p.parse_args()
    born = json.loads((HERE.parent / "data" / "evolve7" / "ancestors.json").read_text(encoding="utf-8"))
    run(todo(), opt.out, born, opt.jobs)
    return 0


if __name__ == "__main__":
    sys.exit(main())
