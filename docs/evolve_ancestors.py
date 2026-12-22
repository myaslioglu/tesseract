#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Evolve the instincts the beings of evolve-6 start from, in colonies that live by instinct alone.

The study compares a mind that learns with instinct. If the instincts were typed in, how well they were typed would
decide the answer; so they are what lived: genes drawn at random, colonies on the instinct arm for a few thousand
days, and twelve beings drawn from all those still alive at the end.

Usage: python3 docs/evolve_ancestors.py --seeds 1 2 3 4 5 6 7 8 --days 3000 --out data/evolve6/ancestors.json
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
from world_net import code_version                        # noqa: E402

DRAWN = 12


def mean_genes(alive):
    rows = [b.genes for b in alive]
    return {"w": [rounded(v) for v in np.mean([g.w for g in rows], axis=0)],
            "theta": [rounded(v) for v in np.mean([g.theta for g in rows], axis=0)],
            **{k: rounded(np.mean([getattr(g, k) for g in rows])) for k in ("child", "trust", "eff")}}


def one_world(job):
    seed, days, params = job
    world, history = World(Params(**params), seed, "instinct"), []
    for _ in range(days):
        world.day()
        if not world.alive:
            break
        if world.today % 100 == 0 or world.today == 1:
            history.append({"day": world.today, "alive": len(world.alive), **mean_genes(world.alive)})
    return {"seed": seed, "days": world.today, "lived": len(world.dead) + len(world.alive),
            "living": [b.genes.record() for b in world.alive], "history": history}


def main():
    p = argparse.ArgumentParser(allow_abbrev=False, description=__doc__.splitlines()[0])
    p.add_argument("--seeds", type=int, nargs="+", default=list(range(1, 9)))
    p.add_argument("--days", type=int, default=3000)
    p.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    p.add_argument("--draw", type=int, default=0, help="seeds the draw of the ancestors from the living")
    p.add_argument("--out", type=Path, required=True)
    for f in dataclasses.fields(Params):
        p.add_argument("--" + f.name.replace("_", "-"), type=type(f.default), default=f.default)
    opt = p.parse_args()
    params = {f.name: getattr(opt, f.name) for f in dataclasses.fields(Params)}
    jobs = [(seed, opt.days, params) for seed in opt.seeds]
    if opt.jobs == 1:
        worlds = [one_world(j) for j in jobs]
    else:
        with ProcessPoolExecutor(opt.jobs) as pool:
            worlds = list(pool.map(one_world, jobs))
    living = [genes for w in worlds for genes in w["living"]]
    for w in worlds:
        print("seed %d: %s, %d lived in all" % (w["seed"], "%d alive at day %d" % (len(w["living"]), w["days"])
                                                 if w["living"] else "died out on day %d" % w["days"], w["lived"]))
    if len(living) < DRAWN:
        p.error("only %d beings lived to the end, of all worlds: no ancestors to draw" % len(living))
    rng = np.random.default_rng(opt.draw)
    genes = [living[i] for i in sorted(rng.choice(len(living), DRAWN, replace=False))]
    opt.out.parent.mkdir(parents=True, exist_ok=True)
    opt.out.write_text(json.dumps({
        "genes": genes, "living": living, "seeds": opt.seeds, "days": opt.days, "draw": opt.draw, "params": params,
        "worlds": [{k: w[k] for k in ("seed", "days", "lived", "history")} for w in worlds],
        "code": code_version(("beings.py", "mind.py", "crafts.py", "pill.py", "world_net.py"))}, indent=1) + "\n",
        encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
