#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Find the numbers of the rule by which the arm `rule` of evolve-7 looks at itself: the best of 64 settings drawn at random.

Is doubt that evolved as good as a rule somebody wrote and tried hard to make good? Each setting is tried in eight
hives, the best eight of them in sixteen more, and the best of those is the rule: the defaults of selves.Numbers.
The hives (seeds 2001-2008 and 2011-2026) are used by nothing else.

Usage: python3 docs/search_doubt_rule.py        # about twenty minutes on an eight-core machine
It writes data/evolve7/rule_search.json. Every number of the world can be given as NAME=VALUE.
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
import numpy as np                                        # noqa: E402

from selves import Numbers, Selves                        # noqa: E402
from world_net import code_version                        # noqa: E402

SETTINGS, KEPT, DAYS = 64, 8, 400
FIRST, THEN = tuple(range(2001, 2009)), tuple(range(2011, 2027))
CHOICES = (("rule_short", (0.15, 0.25, 0.35, 0.5)), ("rule_meals", (1, 2, 3, 4)), ("rule_weary", (2, 3, 4, 6, 8)))


def settings():
    """The settings, always the same: every number of the rule drawn by lot from a few."""
    rng = np.random.default_rng(43)
    return [{name: type(values[0])(rng.choice(values)) for name, values in CHOICES} for _ in range(SETTINGS)]


def days_lived(job):
    setting, seed, genes, numbers = job
    w = Selves(Numbers(**{**numbers, **setting}), seed, "rule", ancestors=genes).run(DAYS)
    return sum(r["alive"] for r in w.records if r["day"] > DAYS // 2)


def main(argv=None):
    given = dict(a.split("=") for a in (sys.argv[1:] if argv is None else argv))
    numbers = {k: type(getattr(Numbers(), k))(float(v)) for k, v in given.items()}
    genes, drawn = json.loads((ROOT / "data" / "evolve6" / "ancestors.json").read_text(encoding="utf-8"))["genes"], settings()
    with ProcessPoolExecutor(max(1, (os.cpu_count() or 2) - 2)) as pool:
        def tried(which, seeds):
            jobs = [(drawn[i], seed, genes, numbers) for i in which for seed in seeds]
            return dict(zip(which, np.array(list(pool.map(days_lived, jobs))).reshape(len(which), -1).mean(axis=1)))
        first = tried(range(SETTINGS), FIRST)
        then = tried(sorted(first, key=first.get)[-KEPT:], THEN)
    rows = [{"setting": s, "first": float(first[i]), "then": float(then[i]) if i in then else None} for i, s in enumerate(drawn)]
    best = max(then, key=then.get)
    head = {"first": list(FIRST), "then": list(THEN), "days": DAYS, "best": best, "numbers": numbers,
            "code": code_version(("selves.py", "beings.py", "mind.py", "crafts.py", "pill.py", "world_net.py"))}
    out = ROOT / "data" / "evolve7" / "rule_search.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("{\n" + "".join("%s: %s,\n" % (json.dumps(k), json.dumps(v)) for k, v in head.items())
                   + '"settings": [\n' + ",\n".join(json.dumps(r) for r in rows) + "\n]\n}\n", encoding="utf-8")
    print("the best: %s, %.0f days in the first hives, %.0f in the others" % (drawn[best], first[best], then[best]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
