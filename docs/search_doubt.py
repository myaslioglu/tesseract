#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Find how much the first beings of an evolve-7 hive should doubt themselves, for each arm, and the numbers of the rule.

Bred inside the hives from random beginnings (docs/evolve_doubt.py), doubt was still too weak after twelve rounds. So
the founders' genes for doubt are looked for as the numbers of the rule are, with the same effort for every arm: 64
settings drawn at random, each tried in six hives, the best eight of them in sixteen more, and the best of those is
kept. From the founders on, doubt is inherited and mutates as every gene does.
The hives (seeds 2001-2006 and 2011-2026) are used by nothing else.

Usage: python3 docs/search_doubt.py             # about an hour and a half on an eight-core machine
It writes data/evolve7/ancestors.json. Every number of the world can be given as NAME=VALUE.
"""
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

for _name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(_name, "1")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import dataclasses                                        # noqa: E402

import numpy as np                                        # noqa: E402

from selves import DOUBTS, Numbers, Selves                # noqa: E402
from world_net import code_version                        # noqa: E402

SETTINGS, KEPT, DAYS = 64, 8, 400
FIRST, THEN = tuple(range(2001, 2007)), tuple(range(2011, 2027))
DOUBT = (("answers", (0.05, 0.1, 0.2, 0.4)), ("trouble", (0.3, 0.5, 0.8)), ("keeps", (0.8, 0.9, 0.97)),
         ("w", (0.8, 1.2, 1.6, 2.0)), ("theta", (0.0, 0.1, 0.2, 0.3)), ("mends", (0.7, 1.2, 2.0)))
RULE = (("rule_short", (0.15, 0.25, 0.35, 0.5)), ("rule_meals", (1, 2, 3, 4)), ("rule_weary", (1, 2, 3, 4, 6)))
# who looks by the rule needs one gene only: it repairs gladly
MENDS = {"answers": 0.1, "trouble": 0.5, "keeps": 0.9, "w": 1.0, "theta": 0.2, "mends": 2.0}


def settings(arm):
    """The settings, always the same: every number drawn by lot from a few."""
    rng, of = np.random.default_rng(43), RULE if arm == "rule" else DOUBT
    return [{name: type(values[0])(rng.choice(values)) for name, values in of} for _ in range(SETTINGS)]


def days_lived(job):
    arm, setting, seed, genes, numbers = job
    numbers, doubt = ({**numbers, **setting}, MENDS) if arm == "rule" else (numbers, setting)
    w = Selves(Numbers(**numbers), seed, arm, ancestors=genes, doubt=[doubt]).run(DAYS)
    return sum(r["alive"] for r in w.records if r["day"] > DAYS // 2)


def search(arm, genes, numbers, pool):
    drawn = settings(arm)

    def tried(which, seeds):
        jobs = [(arm, drawn[i], seed, genes, numbers) for i in which for seed in seeds]
        lived = np.array(list(pool.map(days_lived, jobs))).reshape(len(which), -1)
        return dict(zip(which, lived.mean(axis=1)))
    first = tried(range(SETTINGS), FIRST)
    then = tried(sorted(first, key=first.get)[-KEPT:], THEN)
    best = max(then, key=then.get)
    print("%s: %s, %.0f days in the first hives, %.0f in the others" % (arm, drawn[best], first[best], then[best]), flush=True)
    return drawn[best], [{"setting": s, "first": round(float(first[i]), 1),
                          "then": round(float(then[i]), 1) if i in then else None} for i, s in enumerate(drawn)]


def main(argv=None):
    given = dict(a.split("=") for a in (sys.argv[1:] if argv is None else argv))
    numbers = {**dataclasses.asdict(Numbers()), **{k: type(getattr(Numbers(), k))(float(v)) for k, v in given.items()}}
    genes = json.loads((ROOT / "data" / "evolve6" / "ancestors.json").read_text(encoding="utf-8"))["genes"]
    best, tries = {}, {}
    with ProcessPoolExecutor(max(1, (os.cpu_count() or 2) - 2)) as pool:
        for arm in (*DOUBTS, "rule"):
            best[arm], tries[arm] = search(arm, genes, numbers, pool)
    out = ROOT / "data" / "evolve7" / "ancestors.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    head = {"first": list(FIRST), "then": list(THEN), "days": DAYS, "numbers": numbers, "rule": best.pop("rule"),
            "code": code_version(("selves.py", "beings.py", "mind.py", "crafts.py", "pill.py", "world_net.py")),
            "genes": genes,
            "doubt": {**{arm: [d] for arm, d in best.items()}, "rule": [MENDS]}}
    lines = ["%s: %s" % (json.dumps(k), json.dumps(v)) for k, v in head.items()]
    rows = ['%s: [\n%s\n]' % (json.dumps(arm), ",\n".join(map(json.dumps, some))) for arm, some in tries.items()]
    lines.append('"tries": {\n%s\n}' % ",\n".join(rows))
    out.write_text("{\n" + ",\n".join(lines) + "\n}\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
