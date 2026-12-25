#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Run the study of evolve-8: what a hive still knows of a danger that nobody alive has seen. Its plan stands in docs/MEMORY.md.

Three hundred fresh hives, the first hundred and fifty seeds from 6001 up of each kind of shelter; eight arms; each hive in a world
that stays as it is and in one that changes before the third great hunger. No number of the world is a flag here.

Usage: python3 docs/run_memory.py             # some five hours on an eight-core machine; stopped, it goes on where it was
       python3 docs/run_memory.py --most 1500 # so many this time, and the others another time
       python3 docs/run_memory.py --again 16  # make so many runs again, drawn by a fixed lot, and compare them
A row for each run goes to data/evolve8/study/runs.jsonl, and beside it made.json says what made them, programs, founders, days
and NumPy: with anything else it does not go on. `python3 memory.py --choices` makes the days of any one again.
"""
import argparse
import hashlib
import json
import multiprocessing
import os
import sys
import threading
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

for _name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(_name, "1")
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import numpy as np                                        # noqa: E402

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
    return [(run, seed) for seed in sorted(s for seeds in hives(6001, 150).values() for s in seeds) for run in pilot.ALL]


def _ends_with(runner):
    """A worker looks whether the runner is still there, however that was stopped, and does not outlive it."""
    def look():
        while os.getppid() == runner:
            time.sleep(1)
        os._exit(1)
    threading.Thread(target=look, daemon=True).start()


def workers(jobs):
    return ProcessPoolExecutor(jobs, mp_context=multiprocessing.get_context("spawn"), initializer=_ends_with, initargs=(os.getpid(),))


def write(path, text):
    """Beside it first, and then in its place: stopped at any moment, the old one or the new one is there."""
    new = path.with_name(path.name + ".new")
    new.write_text(text, encoding="utf-8")
    os.replace(new, path)


def rows_of(path):
    """The rows there are; a last one that was cut in the middle is not one."""
    lines = path.read_text(encoding="utf-8").split("\n") if path.exists() else [""]
    return [json.loads(line) for line in lines[:-1]]


def again(rows, n, born, jobs=1, days=pilot.DAYS, numbers=None):
    """Make so many of the runs once more, drawn by a lot that was fixed beforehand; how many are the same, and of how many."""
    some = [rows[int(k)] for k in np.random.default_rng(8).choice(len(rows), n, replace=False)]
    jobs_ = [((r["arm"], r["changes"]), r["seed"], numbers or {}, born, days) for r in some]
    if jobs == 1:
        made = list(map(pilot.one_run, jobs_))
    else:
        with workers(jobs) as pool:
            made = list(pool.map(pilot.one_run, jobs_))
    plain = lambda r: {k: v for k, v in json.loads(json.dumps(r)).items() if k != "seconds"}
    return sum(plain(a) == plain(b) for a, b in zip(some, made)), n


def run(wanted, out, born, jobs, days=pilot.DAYS, numbers=None, most=None):
    out.parent.mkdir(parents=True, exist_ok=True)
    made, rows = out.parent / "made.json", rows_of(out)
    now = {"code": code_version(PROGRAMS), "founders": hashlib.sha256(json.dumps(born, sort_keys=True).encode()).hexdigest()[:16],
           "days": days, "numbers": numbers or {}, "numpy": np.__version__}
    if out.exists():
        begun = json.loads(made.read_text(encoding="utf-8")) if made.exists() else {"code": {}}
        if any(begun["code"].get(name) != now["code"][name] for name in PROGRAMS) or any(begun[k] != now[k] for k in now if k != "code"):
            raise SystemExit("%s was begun with other programs, founders or numbers: move it away to begin anew" % out)
        if not out.read_text(encoding="utf-8").endswith("\n"):     # the last row was cut
            write(out, "".join(json.dumps(r) + "\n" for r in rows))
    else:
        write(made, json.dumps(now, indent=1) + "\n")
    have = {((r["arm"], r["changes"]), r["seed"]) for r in rows}
    left = [(which, seed, numbers or {}, born, days) for which, seed in wanted if (which, seed) not in have][:most]
    with open(out, "a", encoding="utf-8") as fh:
        if jobs == 1:
            for job in left:
                fh.write(json.dumps(pilot.one_run(job)) + "\n")
            return
        with workers(jobs) as pool:
            for n, row in enumerate(pool.map(pilot.one_run, left), 1):
                fh.write(json.dumps(row) + "\n")
                fh.flush()
                if n % 200 == 0:
                    print("%d of %d" % (n, len(left)), flush=True)


def main():
    p = argparse.ArgumentParser(allow_abbrev=False, description=__doc__.splitlines()[0])
    p.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    p.add_argument("--out", type=Path, default=HERE.parent / "data" / "evolve8" / "study" / "runs.jsonl")
    p.add_argument("--most", type=int, metavar="N", help="make no more than N this time")
    p.add_argument("--again", type=int, metavar="N", help="make N of the runs that are there once more, and compare")
    opt = p.parse_args()
    born = json.loads((HERE.parent / "data" / "evolve7" / "ancestors.json").read_text(encoding="utf-8"))
    if opt.again:
        print("%d of %d are the same" % again(rows_of(opt.out), opt.again, born, opt.jobs))
    else:
        run(todo(), opt.out, born, opt.jobs, most=opt.most)
        print("%d of %d runs are there" % (len(rows_of(opt.out)), len(todo())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
