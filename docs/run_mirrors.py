#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Run the study of part D of evolve-7: what others say to a being. Its plan stands in docs/MIRRORS.md.

Two hundred fresh hives of the usual world, the first hundred seeds from 4001 up of each kind of shelter, twelve arms, and
two of them without harm. And a hundred fresh hives, the first fifty of each kind from 5001 up, whose founders share a lie: six arms
where all of them do, and two where a quarter, a half or three quarters do. No number of the world is a flag here.

Usage: python3 docs/run_mirrors.py        # two or three hours on an eight-core machine; stopped, it goes on where it was
A row for each run goes to data/evolve7/mirrors/study/runs.jsonl, and beside it made.json says which programs made them: with
others it does not go on. `python3 mirrors.py --choices` makes the days of any one again.
"""
import argparse
import dataclasses
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

for _name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(_name, "1")
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import pilot_mirrors as pilot                             # noqa: E402
from beings import SHELTERS, Ways                         # noqa: E402
from mirrors import PROGRAMS, Numbers                     # noqa: E402
from world_net import code_version                        # noqa: E402

SOME_SHARE = tuple((arm, True, share) for share in (0.25, 0.5, 0.75) for arm in ("whole", "company-alone"))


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
    """Every run of the study: (arm, whether harm comes, who shares a lie), and its hive."""
    usual, shared = (sorted(s for seeds in hives(*x).values() for s in seeds) for x in ((4001, 100), (5001, 50)))
    return ([(run, seed) for seed in usual for run in pilot.USUAL]
            + [(run, seed) for seed in shared for run in pilot.SHARED + SOME_SHARE])


def run(wanted, out, born, jobs, days=400, numbers=None):
    out.parent.mkdir(parents=True, exist_ok=True)
    made, code = out.parent / "made.json", code_version(PROGRAMS)
    if out.exists():
        begun = json.loads(made.read_text(encoding="utf-8"))["code"]
        if any(begun[name] != code[name] for name in PROGRAMS):
            raise SystemExit("%s was begun with other programs: move it away to begin anew" % out)
        code = begun
    made.write_text(json.dumps({"code": code}, indent=1) + "\n", encoding="utf-8")
    rows = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()] if out.exists() else []
    have = {((r["arm"], r["harm"], r["shared"]), r["seed"]) for r in rows}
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
    p.add_argument("--out", type=Path, default=HERE.parent / "data" / "evolve7" / "mirrors" / "study" / "runs.jsonl")
    opt = p.parse_args()
    born = json.loads((HERE.parent / "data" / "evolve7" / "mirrors" / "ancestors.json").read_text(encoding="utf-8"))
    if born["numbers"] != dataclasses.asdict(Numbers()):
        raise SystemExit("how much to heed was searched in another world than mirrors.Numbers says")
    run(todo(), opt.out, born, opt.jobs)
    return 0


if __name__ == "__main__":
    sys.exit(main())
