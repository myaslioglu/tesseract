#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Evolve how much the beings of evolve-7 doubt themselves, for each arm that doubts, in hives where harm comes quietly.

The founders of the study do not come from here but from docs/search_doubt.py: from random beginnings doubt was still too
weak after twelve rounds. With --start the breeding begins from given founders; so it shows whether evolution keeps a
strong doubt (it does: docs/EVOLVE7.md).

Only the genes for doubt evolve (selves.Doubt). All other genes are those evolve-6 left (data/evolve6/ancestors.json),
in every arm and every round, so that no arm is better born for anything but doubting. The first founders doubt by
measures drawn at random; the founders of each later round are drawn from all who were alive at the end of the round
before. Of the living of the last round twelve are drawn many times over, each draw is tried in fresh hives, and the
ancestors are the draw whose hives lived the most days. Every arm goes through the same hives, with the same effort:
none has to doubt by a measure that was bred for another.

Usage: python3 docs/evolve_doubt.py --out runs/bred.json       # about half an hour an arm on an eight-core machine
Every number of the world (selves.Numbers) is a flag here too.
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
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import numpy as np                                        # noqa: E402

from selves import DOUBTS, Numbers, Selves, doubt_of      # noqa: E402
from world_net import code_version                        # noqa: E402

DRAWN = 12
FIRST_SEED, TRIAL_SEED = 30_000, 40_000                   # far from the seeds of the pilot and the study


def one_hive(job):
    """Who is alive at the end of a hive's days, by how they doubt; or, for a trial, the days lived in its second half."""
    seed, days, numbers, arm, genes, doubt, trial = job
    w = Selves(Numbers(**numbers), seed, arm, ancestors=genes, doubt=doubt).run(days)
    return sum(r["alive"] for r in w.records if r["day"] > days // 2) if trial else [b.doubt.record() for b in w.alive]


def evolve(arm, genes, numbers, opt, pool):
    rng, history = np.random.default_rng([opt.seed, len(arm)]), []
    living = opt.start and doubt_of(opt.start, arm)

    def draw():
        return [living[int(k)] for k in rng.integers(0, len(living), DRAWN)]
    for r in range(opt.rounds):
        jobs = [(FIRST_SEED + 100 * r + k, opt.days, numbers, arm, genes, draw() if living else None, False)
                for k in range(opt.hives)]
        ends = list(pool(one_hive, jobs))
        living = [d for end in ends for d in end]
        if len(living) < DRAWN:
            raise SystemExit("in round %d of %s only %d beings lived to the end, of all hives" % (r + 1, arm, len(living)))
        history.append({"round": r + 1, "lasted": sum(map(bool, ends)), "living": len(living),
                        **{k: [round(float(f([d[k] for d in living])), 4) for f in (np.mean, np.std)] for k in living[0]}})
        means = {k: v[0] for k, v in history[-1].items() if isinstance(v, list)}
        print("%s, round %d: %d alive; %s" % (arm, r + 1, len(living), means), flush=True)
    draws = ([doubt_of(opt.start, arm)] if opt.start else []) + [draw() for _ in range(opt.draws)]
    jobs = [(TRIAL_SEED + k, opt.days, numbers, arm, genes, d, True) for d in draws for k in range(opt.trials)]
    lived = np.array(list(pool(one_hive, jobs))).reshape(len(draws), opt.trials)
    each, lived = lived, lived.mean(axis=1)
    print("%s: days lived in the second half, by draw: %.0f to %.0f; kept the best" % (arm, lived.min(), lived.max()), flush=True)
    found = {"rounds": history, "trials": [round(float(v), 1) for v in lived]}
    if opt.start:                                          # the first of the draws are the founders it began from
        less = each[1:].mean(axis=0) - each[0]
        found["bred less start, by hive"] = [round(float(v), 1) for v in less]
        print("%s: the bred lived %+.0f days beside those they come from (standard error %.0f)" % (
            arm, less.mean(), less.std(ddof=1) / len(less) ** 0.5), flush=True)
    return draws[int(np.argmax(lived))], found


def main(argv=None):
    p = argparse.ArgumentParser(allow_abbrev=False, description=__doc__.splitlines()[0])
    for name, default in (("rounds", 12), ("hives", 16), ("days", 400), ("draws", 16), ("trials", 12), ("seed", 7),
                          ("jobs", max(1, (os.cpu_count() or 2) - 2))):
        p.add_argument("--" + name, type=int, default=default)
    p.add_argument("--arms", nargs="+", choices=DOUBTS, default=list(DOUBTS))
    p.add_argument("--start", type=lambda f: json.loads(Path(f).read_text(encoding="utf-8")), help="founders to begin from")
    p.add_argument("--out", type=Path, required=True)
    for f in dataclasses.fields(Numbers):
        p.add_argument("--" + f.name.replace("_", "-"), type=type(f.default), default=f.default)
    opt = p.parse_args(argv)
    numbers = {f.name: getattr(opt, f.name) for f in dataclasses.fields(Numbers)}
    genes = json.loads((ROOT / "data" / "evolve6" / "ancestors.json").read_text(encoding="utf-8"))["genes"]
    doubt, history = {}, {}
    if opt.jobs == 1:
        for arm in opt.arms:
            doubt[arm], history[arm] = evolve(arm, genes, numbers, opt, map)
    else:
        with ProcessPoolExecutor(opt.jobs) as workers:
            for arm in opt.arms:
                doubt[arm], history[arm] = evolve(arm, genes, numbers, opt, workers.map)
    opt.out.parent.mkdir(parents=True, exist_ok=True)
    head = {k: getattr(opt, k) for k in ("rounds", "hives", "days", "draws", "trials", "seed")}
    code = code_version(("selves.py", "beings.py", "mind.py", "crafts.py", "pill.py", "world_net.py"))
    head.update(numbers=numbers, code=code, genes=genes)
    lines = ["%s: %s" % (json.dumps(k), json.dumps(v)) for k, v in head.items()]
    for name, of in (("doubt", doubt), ("history", history)):
        rows = ",\n".join("%s: %s" % (json.dumps(arm), json.dumps(v)) for arm, v in of.items())
        lines.append("%s: {\n%s\n}" % (json.dumps(name), rows))
    opt.out.write_text("{\n" + ",\n".join(lines) + "\n}\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
