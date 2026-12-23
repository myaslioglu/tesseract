#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Find the numbers of the rule written by hand, the `fixed` arm of evolve-6: the best of 64 settings drawn at random.

A rule is a fair opponent only if somebody has tried to make it good. Each setting is tried in eight hives, the best
eight of them in sixteen more, and the best of those is the rule: the defaults of beings.Params. The hives are those
that every change of this world was tried in (seeds 1-8 and 11-26); no round of the pilot since the second and no run
of the study uses them.

Usage: python3 docs/search_rule.py        # about ten minutes on an eight-core machine
It writes data/evolve6/rule_search.json.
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
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import numpy as np                                        # noqa: E402

from beings import Params, World                          # noqa: E402
from world_net import code_version                        # noqa: E402

SETTINGS, KEPT, DAYS = 64, 8, 400
FIRST, THEN = tuple(range(1, 9)), tuple(range(11, 27))
CHOICES = (("rule_alarm", (0.3, 0.6, 2.0, 2.0)),           # above 1 it never stands guard: half of the draws
           ("rule_starving", (4, 8, 12)), ("rule_weary", (0.15, 0.3, 0.45, 0.6)), ("rule_hungry", (24, 27, 30, 34)),
           ("rule_gives", (24, 30, 38)), ("rule_learned", (0.4, 0.6, 0.7, 0.8)), ("rule_studies", (8, 12, 16, 20)))


def settings():
    """The 64 settings, always the same: every number of the rule drawn by lot from a few."""
    rng = np.random.default_rng(41)
    return [{name: float(rng.choice(values)) for name, values in CHOICES} for _ in range(SETTINGS)]


def days_lived(job):
    """The main number of evolve-6: the days lived by all beings of a hive in the second half of a run."""
    setting, seed, genes = job
    records = World(dataclasses.replace(Params(), **setting), seed, "fixed", ancestors=genes).run(DAYS).records
    return sum(r["alive"] for r in records if r["day"] > DAYS // 2)


def main():
    p = argparse.ArgumentParser(allow_abbrev=False, description=__doc__.splitlines()[0])
    p.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    p.add_argument("--out", type=Path, default=ROOT / "data" / "evolve6" / "rule_search.json")
    opt = p.parse_args()
    genes = json.loads((ROOT / "data" / "evolve6" / "ancestors.json").read_text(encoding="utf-8"))["genes"]
    drawn = settings()
    with ProcessPoolExecutor(opt.jobs) as pool:
        def tried(which, seeds):
            jobs = [(drawn[i], seed, genes) for i in which for seed in seeds]
            return dict(zip(which, np.array(list(pool.map(days_lived, jobs))).reshape(len(which), -1).mean(axis=1)))
        first = tried(range(SETTINGS), FIRST)
        then = tried(sorted(first, key=first.get)[-KEPT:], THEN)
    rows = [{"setting": s, "first": float(first[i]), "then": float(then[i]) if i in then else None} for i, s in enumerate(drawn)]
    best = max(then, key=then.get)
    head = {"first": list(FIRST), "then": list(THEN), "days": DAYS, "best": best, "code": code_version(("beings.py", "mind.py", "crafts.py", "pill.py", "world_net.py"))}
    opt.out.write_text("{\n" + "".join("%s: %s,\n" % (json.dumps(k), json.dumps(v)) for k, v in head.items())
                       + '"settings": [\n' + ",\n".join(json.dumps(r) for r in rows) + "\n]\n}\n", encoding="utf-8")
    print("the best: %s, %.0f days in the first hives, %.0f in the others" % (drawn[best], first[best], then[best]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
