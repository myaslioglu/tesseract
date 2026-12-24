#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Run the study of evolve-7: every arm in the same two hundred fresh hives. Its plan stands in docs/EVOLVE7.md.

The world and the founders are those of the pilot's last round, as committed: no number is a flag here. The hives are
the first hundred seeds from 3001 up in which guarding shelters from storms and the first hundred in which studying
does; what kind a hive is follows from its seed, before anything has run.

Usage: python3 docs/run_evolve7.py        # an hour or two on an eight-core machine; stopped, it goes on where it was
A row for each run goes to data/evolve7/study/runs.jsonl, and beside it made.json says which programs made them: with others
it does not go on. `python3 selves.py --choices` makes the days of any one again.
"""
import argparse
import dataclasses
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

for _name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(_name, "1")                      # one thread a hive: several hives run side by side
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import pilot_evolve7 as pilot                             # noqa: E402
from beings import SHELTERS, Ways                         # noqa: E402
from selves import Numbers, given                         # noqa: E402
from world_net import code_version                        # noqa: E402

FIRST_SEED, OF_EACH = 3001, 100


def hives():
    """The study's seeds, by what shelters in their hive."""
    found, seed = {kind: [] for kind in SHELTERS}, FIRST_SEED
    while min(map(len, found.values())) < OF_EACH:
        kind = Ways.of(Numbers(), seed).shelter
        if len(found[kind]) < OF_EACH:
            found[kind].append(seed)
        seed += 1
    return found


def run(seeds, out, born, jobs, days=400, numbers=None):
    """Every arm in every hive that has no row yet; routine last, for it copies how often *whole* looked in the same hive."""
    out.parent.mkdir(parents=True, exist_ok=True)
    numbers, made = numbers or {}, out.parent / "made.json"
    code = code_version(("selves.py", "beings.py", "mind.py", "crafts.py", "pill.py", "world_net.py"))
    if out.exists():
        begun = json.loads(made.read_text(encoding="utf-8"))["code"]
        if any(begun[name] != code[name] for name in code if name.endswith(".py")):
            raise SystemExit("%s was begun with other programs: move it away to begin anew" % out)
        code = begun
    made.write_text(json.dumps({"code": code}, indent=1) + "\n", encoding="utf-8")

    def rows():
        return [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()] if out.exists() else []
    for routine in (False, True):
        have = {(r["arm"], r["harm"], r["seed"]): r for r in rows()}
        todo = [(arm, harm, s, numbers, born, given(have["whole", True, s]["tally"]) if routine else None, days)
                for s in seeds for arm, harm in pilot.RUNS if (arm == "routine") == routine and (arm, harm, s) not in have]
        with open(out, "a", encoding="utf-8") as fh:
            if jobs == 1:
                for job in todo:
                    fh.write(json.dumps(pilot.one_run(job)) + "\n")
                continue
            with ProcessPoolExecutor(jobs) as pool:
                for n, row in enumerate(pool.map(pilot.one_run, todo), 1):
                    fh.write(json.dumps(row) + "\n")
                    fh.flush()
                    if n % 100 == 0:
                        print("%d of %d" % (n, len(todo)), flush=True)


def main():
    p = argparse.ArgumentParser(allow_abbrev=False, description=__doc__.splitlines()[0])
    p.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    p.add_argument("--out", type=Path, default=HERE.parent / "data" / "evolve7" / "study" / "runs.jsonl")
    opt = p.parse_args()
    born = json.loads((HERE.parent / "data" / "evolve7" / "ancestors.json").read_text(encoding="utf-8"))
    world = {k: v for k, v in dataclasses.asdict(Numbers()).items() if not k.startswith("rule_")}
    if {k: v for k, v in born["numbers"].items() if not k.startswith("rule_")} != world:
        raise SystemExit("the founders' doubt was searched in another world than selves.Numbers says")
    run(sorted(seed for seeds in hives().values() for seed in seeds), opt.out, born, opt.jobs)
    return 0


if __name__ == "__main__":
    sys.exit(main())
