#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Find how much the first beings of an evolve-7 hive should doubt themselves, and the numbers of the rule.

Bred inside the hives from random beginnings (docs/evolve_doubt.py), doubt was still too weak after twelve rounds. So the
founders' genes for doubt are looked for as the numbers of the rule are: 64 settings drawn at random, each tried in six
hives, the best eight of them in sixteen more, and the best of those is kept. All arms that doubt begin with the same
genes, those that are best on average over the four that differ in what they can do about a lie (whole, clinging,
sourceless, neither). With founders of its own for each arm, the luck of the search was as large as the differences the
study asks about. From the founders on, doubt is inherited and mutates as every gene does.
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
import itertools                                          # noqa: E402

import numpy as np                                        # noqa: E402

from selves import Numbers, Selves                        # noqa: E402
from world_net import code_version                        # noqa: E402

SETTINGS, KEPT, DAYS = 64, 8, 400
AVERAGED = ("whole", "clinging", "sourceless", "neither")
FIRST, THEN = tuple(range(2001, 2007)), tuple(range(2011, 2027))
DOUBT = (("answers", (0.05, 0.1, 0.2, 0.4)), ("trouble", (0.3, 0.5, 0.8)), ("keeps", (0.8, 0.9, 0.97)),
         ("w", (0.8, 1.2, 1.6, 2.0)), ("theta", (0.0, 0.1, 0.2, 0.3)), ("mends", (0.7, 1.2, 2.0)))
RULE = (("rule_short", (0.15, 0.25, 0.35, 0.5)), ("rule_meals", (1, 2, 3, 4)), ("rule_weary", (1, 2, 3, 4, 6)))
# who looks by the rule needs one gene only: it repairs gladly
MENDS = {"answers": 0.1, "trouble": 0.5, "keeps": 0.9, "w": 1.0, "theta": 0.2, "mends": 2.0}


def settings(rule=False):
    """The settings, always the same: 64 different ones, drawn by lot from all that the few values allow."""
    names, values = zip(*(RULE if rule else DOUBT))
    every = list(itertools.product(*values))
    return [dict(zip(names, every[int(k)])) for k in np.random.default_rng(43).choice(len(every), SETTINGS, replace=False)]


def days_lived(job):
    arm, setting, seed, genes, numbers = job
    numbers, doubt = ({**numbers, **setting}, MENDS) if arm == "rule" else (numbers, setting)
    w = Selves(Numbers(**numbers), seed, arm, ancestors=genes, doubt=[doubt]).run(DAYS)
    return sum(r["alive"] for r in w.records if r["day"] > DAYS // 2)


def search(arms, genes, numbers, pool):
    """The best setting on average over the arms, and every try: the mean days of life in each arm."""
    drawn = settings(rule=arms == ("rule",))

    def tried(which, seeds):
        jobs = [(arm, drawn[i], seed, genes, numbers) for i in which for arm in arms for seed in seeds]
        lived = np.array(list(pool.map(days_lived, jobs))).reshape(len(which), len(arms), len(seeds))
        return dict(zip(which, lived.mean(axis=2)))
    first = tried(range(SETTINGS), FIRST)
    then = tried(sorted(first, key=lambda i: first[i].mean())[-KEPT:], THEN)
    best = max(then, key=lambda i: then[i].mean())
    print("%s: %s, %.0f days in the first hives, %.0f in the others" % (
        ", ".join(arms), drawn[best], first[best].mean(), then[best].mean()), flush=True)

    def told(of, i):
        return {arm: round(float(v), 1) for arm, v in zip(arms, of[i])} if i in of else None
    return drawn[best], [{"setting": s, "first": told(first, i), "then": told(then, i)} for i, s in enumerate(drawn)]


def main(argv=None):
    given = dict(a.split("=") for a in (sys.argv[1:] if argv is None else argv))
    numbers = {**dataclasses.asdict(Numbers()), **{k: type(getattr(Numbers(), k))(float(v)) for k, v in given.items()}}
    genes = json.loads((ROOT / "data" / "evolve6" / "ancestors.json").read_text(encoding="utf-8"))["genes"]
    with ProcessPoolExecutor(max(1, (os.cpu_count() or 2) - 2)) as pool:
        doubt, tries = search(AVERAGED, genes, numbers, pool)
        rule, tries_of_rule = search(("rule",), genes, numbers, pool)
    out = ROOT / "data" / "evolve7" / "ancestors.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    head = {"first": list(FIRST), "then": list(THEN), "days": DAYS, "numbers": numbers, "rule": rule,
            "code": code_version(("selves.py", "beings.py", "mind.py", "crafts.py", "pill.py", "world_net.py")),
            "genes": genes, "doubt": {"all": [doubt], "rule": [MENDS]}}
    lines = ["%s: %s" % (json.dumps(k), json.dumps(v)) for k, v in head.items()]
    rows = ['%s: [\n%s\n]' % (json.dumps(name), ",\n".join(map(json.dumps, some)))
            for name, some in (("doubt", tries), ("rule", tries_of_rule))]
    lines.append('"tries": {\n%s\n}' % ",\n".join(rows))
    out.write_text("{\n" + ",\n".join(lines) + "\n}\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
