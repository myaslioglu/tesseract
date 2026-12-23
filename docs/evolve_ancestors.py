#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Evolve the instincts the beings of evolve-6 start from, in colonies that live by instinct alone.

The study compares a mind that learns with instinct. If the instincts were typed in, how well they were typed would
decide the answer; so they are what lived. The first colonies begin with genes drawn at random. At the end of a round
twelve founders for each new colony are drawn from all who are still alive, in all colonies: one that died out leaves
nobody. The world hardens over the first rounds; put into its full hardness at once, nearly every colony of random
genes dies. Of the living of the last round twelve are drawn, many times over; each draw is tried in fresh colonies,
and the ancestors are the draw whose colonies lived the most days: instinct should be as good an opponent as evolution
makes it, and not depend on one lucky or unlucky draw.

One gene does nothing by instinct alone: how readily a being believes its own experience. What it drifted to means
nothing, so the ancestors get it anew. Every colony has ways of its own (beings.Ways), so these are the best general
instincts, not those of one kind of hive.

Usage: python3 docs/evolve_ancestors.py --out data/evolve6/ancestors.json
Every number of the world (beings.Params) is a flag here too, as in beings.py.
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
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import numpy as np                                        # noqa: E402

from beings import Params, World, rounded                 # noqa: E402
from mind import Genes                                    # noqa: E402
from world_net import code_version                        # noqa: E402

DRAWN = 12
FIRST_SEED, TRIAL_SEED = 10_000, 20_000                   # far from the seeds of the pilot and the study


def eased(params, part):
    """A milder world: what it takes from a being, cut to a part of its full measure."""
    return dataclasses.replace(params, **{k: getattr(params, k) * part for k in ("upkeep", "attack", "breach_cost", "tired_costs")})


def one_colony(job):
    seed, days, params, founders = job
    world = World(params, seed, "instinct", ancestors=founders).run(days)
    return [b.genes.record() for b in world.alive]


def one_trial(job):
    """Days lived by a colony of these founders in the second half of a run, by instinct alone."""
    seed, days, params, founders = job
    records = World(params, seed, "instinct", ancestors=founders).run(days).records
    return sum(r["alive"] for r in records if r["day"] > days // 2)


def spread(rows, name):
    """The mean and the standard deviation of a gene among the living."""
    values = np.array([g[name] for g in rows], dtype=float)
    return {"mean": np.round(values.mean(axis=0), 4).tolist(), "sd": np.round(values.std(axis=0), 4).tolist()}


def main():
    p = argparse.ArgumentParser(allow_abbrev=False, description=__doc__.splitlines()[0])
    p.add_argument("--rounds", type=int, default=12)
    p.add_argument("--colonies", type=int, default=16, help="colonies in a round")
    p.add_argument("--days", type=int, default=400, help="days of a round, as many as a run of the study")
    p.add_argument("--ease", type=int, default=5, help="rounds over which the world comes to its full hardness")
    p.add_argument("--draws", type=int, default=16, help="draws of twelve from the living of the last round")
    p.add_argument("--trials", type=int, default=12, help="colonies in which each draw is tried")
    p.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    p.add_argument("--seed", type=int, default=0, help="seeds the draws of founders and ancestors")
    p.add_argument("--out", type=Path, required=True)
    for f in dataclasses.fields(Params):
        p.add_argument("--" + f.name.replace("_", "-"), type=type(f.default), default=f.default)
    opt = p.parse_args()
    params = {f.name: getattr(opt, f.name) for f in dataclasses.fields(Params)}
    rng, living, history = np.random.default_rng([opt.seed, 6]), None, []

    def draw(n):
        return [living[i] for i in sorted(rng.choice(len(living), n, replace=False))]
    with ProcessPoolExecutor(opt.jobs) as pool:
        for r in range(opt.rounds):
            part = min(1.0, (1 + 2 * r / opt.ease) / 3) if opt.ease else 1.0
            world = eased(Params(**params), part)
            jobs = [(FIRST_SEED + 100 * r + k, opt.days, world, draw(DRAWN) if living else None) for k in range(opt.colonies)]
            ends = list(pool.map(one_colony, jobs))
            living = [genes for end in ends for genes in end]
            if len(living) < DRAWN:
                p.error("in round %d only %d beings lived to the end, of all colonies" % (r + 1, len(living)))
            history.append({"round": r + 1, "hardness": rounded(part), "lasted": sum(bool(e) for e in ends), "living": len(living),
                            "genes": {k: spread(living, k) for k in ("w", "theta", "eff")}})
            print("round %d, hardness %.2f: %d of %d colonies lasted, %d alive" % (
                r + 1, part, history[-1]["lasted"], opt.colonies, len(living)), flush=True)
        draws, world = [draw(DRAWN) for _ in range(opt.draws)], Params(**params)
        jobs = [(TRIAL_SEED + k, opt.days, world, founders) for founders in draws for k in range(opt.trials)]
        lived = np.array(list(pool.map(one_trial, jobs))).reshape(opt.draws, opt.trials).mean(axis=1)
    best = int(np.argmax(lived))
    print("days lived in the second half, by draw: %.0f to %.0f; kept the best" % (lived.min(), lived.max()))
    genes = [dict(g, trust=Genes.random(rng).record()["trust"]) for g in draws[best]]
    opt.out.parent.mkdir(parents=True, exist_ok=True)
    head = {"rounds": opt.rounds, "colonies": opt.colonies, "days": opt.days, "ease": opt.ease, "seed": opt.seed, "params": params,
            "drawn": best, "trials": [rounded(v) for v in lived],
            "code": code_version(("beings.py", "mind.py", "crafts.py", "pill.py", "world_net.py")), "history": history}
    lines = ["%s: %s" % (json.dumps(k), json.dumps(v)) for k, v in head.items()]
    lines += ["%s: [\n%s\n]" % (json.dumps(k), ",\n".join(json.dumps(g) for g in rows)) for k, rows in (("genes", genes), ("living", living))]
    opt.out.write_text("{\n" + ",\n".join(lines) + "\n}\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
