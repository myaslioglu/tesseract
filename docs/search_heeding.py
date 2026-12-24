#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Find how much the first beings of a hive should heed what others say of them (evolve-7, part D).

The founders are those of evolve-7's study, with their doubt; what is looked for are the two genes for heeding a word: nine
settings, each tried in eight hives, the best three in sixteen more, and the best of those is kept. One for all arms: the
best on average over four in which mirrors speak. From the founders on, the genes are inherited and mutate.

Usage: python3 docs/search_heeding.py             # some twenty minutes on an eight-core machine
It writes data/evolve7/mirrors/ancestors.json.
"""
import dataclasses
import itertools
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

for _name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(_name, "1")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import numpy as np                                        # noqa: E402

from mirrors import PROGRAMS, Mirrors, Numbers            # noqa: E402
from world_net import code_version                        # noqa: E402

AVERAGED = ("mirrored", "mirrored-alone", "company", "company-alone")
SETTINGS = [{"answers": a, "rest": r} for a, r in itertools.product((0.03, 0.06, 0.1), (0.15, 0.3, 0.6))]
FIRST, THEN, KEPT, DAYS = tuple(range(2001, 2009)), tuple(range(2011, 2027)), 3, 400


def days_lived(job):
    arm, heeds, seed, born = job
    w = Mirrors(Numbers(), seed, arm, ancestors=born["genes"], doubt=born["doubt"]["all"], heeds=[heeds]).run(DAYS)
    return sum(r["alive"] for r in w.records if r["day"] > DAYS // 2)


def tried(which, seeds, born, pool):
    """The mean days of life of each setting in each arm."""
    jobs = [(arm, SETTINGS[i], seed, born) for i in which for arm in AVERAGED for seed in seeds]
    lived = np.array(list(pool.map(days_lived, jobs))).reshape(len(which), len(AVERAGED), len(seeds))
    return dict(zip(which, lived.mean(axis=2)))


def main():
    born = json.loads((ROOT / "data" / "evolve7" / "ancestors.json").read_text(encoding="utf-8"))
    with ProcessPoolExecutor(max(1, (os.cpu_count() or 2) - 2)) as pool:
        first = tried(range(len(SETTINGS)), FIRST, born, pool)
        then = tried(sorted(first, key=lambda i: first[i].mean())[-KEPT:], THEN, born, pool)
    best = max(then, key=lambda i: then[i].mean())
    print("%s: %.0f days in the first hives, %.0f in the others" % (SETTINGS[best], first[best].mean(), then[best].mean()))

    def told(of, i):
        return {arm: round(float(v), 1) for arm, v in zip(AVERAGED, of[i])} if i in of else None
    out = ROOT / "data" / "evolve7" / "mirrors" / "ancestors.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    head = {"first": list(FIRST), "then": list(THEN), "days": DAYS, "numbers": dataclasses.asdict(Numbers()),
            "code": code_version(PROGRAMS), "genes": born["genes"], "doubt": {"all": born["doubt"]["all"]}, "heeds": [SETTINGS[best]]}
    lines = ["%s: %s" % (json.dumps(k), json.dumps(v)) for k, v in head.items()]
    tries = [json.dumps({"setting": s, "first": told(first, i), "then": told(then, i)}) for i, s in enumerate(SETTINGS)]
    out.write_text("{\n" + ",\n".join(lines) + ',\n"tries": [\n' + ",\n".join(tries) + "\n]\n}\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
