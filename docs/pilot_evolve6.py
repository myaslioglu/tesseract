#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The pilot of evolve-6: does this world reward a being that reads its own state? Asked before any study is run.

And is there anything in it to learn? Runs every arm on the same seeds, and a second rota that does the amounts of
the *fixed* rule in a blind order. Prints what each arm did, and five conditions. If one fails, the world is changed
(beings.Params), never an arm's rule to favour it, and the pilot runs again on fresh seeds; docs/EVOLVE6.md tells the
rounds.

Usage: python3 docs/pilot_evolve6.py --seeds 1 2 3 4 5 6 --ancestors data/evolve6/ancestors.json --out runs/pilot.json
Every number of the world is a flag here too, as in beings.py. --keep FOLDER keeps the records of every run.
"""
import argparse
import dataclasses
import gzip
import hashlib
import json
import math
import os
import sys
import tempfile
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

for _name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(_name, "1")                      # one thread a world: several worlds run side by side
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import numpy as np                                        # noqa: E402

from beings import SHELTERS, Params, World, shares_of     # noqa: E402
from crafts import CRAFTS                                 # noqa: E402
from mind import CHOICES, DRIVES                          # noqa: E402
from world_net import code_version                        # noqa: E402

FIRST = ("whole", "alone", "instinct", "fixed", "told", "lottery", "deaf")
ROTAS = (("rota", "whole"), ("rota of fixed", "fixed"))   # a rota, and whose amounts of work it does
YOUNG, OLD = 15, 30                                        # up to this day of its life, and from the day after this one
PARTS = 8                                                  # parts of a run in which sheltering is counted apart
ALARMED = 0.3                                              # an alarm this strong counts as one


# ------------------------------------------------------------------ the arithmetic
def being_days(days, first):
    """The main number: days lived by all beings together, from day `first` on. A colony that died out adds none."""
    return sum(d["alive"] for d in days if d["day"] >= first)


def shares(days):
    """The share of each choice in all the choices of these days; None without any."""
    total = {c: sum(d["choices"][c] for d in days) for c in CHOICES}
    every = sum(total.values())
    return {c: n / every for c, n in total.items()} if every else None


def information(pairs):
    """How much one of two labels says of the other, in bits (their mutual information)."""
    n, both = len(pairs), Counter(pairs)
    one, other = Counter(a for a, _ in pairs), Counter(b for _, b in pairs)
    return sum(k / n * math.log2(k * n / (one[a] * other[b])) for (a, b), k in both.items()) if n else 0.0


def strongest(row):
    felt = row["drives"]
    return DRIVES[int(np.argmax(felt))] if max(felt) > 0 else "none"


def turn(days, rows):
    """How often the unharmed go on guard in the three days before and after a storm's first alarm; and how many storms.

    The unharmed: neither attacked in the last days nor hurt, and not on guard already. A storm whose first attack
    came while an older alarm still stood is left out.
    """
    by_day = defaultdict(list)
    for r in rows:
        s = r["senses"]
        if s["attacked"] == 0 and s["seal"] == 1 and s["guarded"] == 0:
            by_day[r["day"]].append(r["choice"] == "guard")
    before, after, storms, raging, heard = [], [], 0, False, False
    for d in days:
        if not d["storm"]:
            raging = heard = False
            continue
        if not raging:
            raging, heard = True, False
        if d["attacks"] and not heard:
            heard = True
            if d["alarm"] < 0.05:
                storms += 1
                before += [g for k in range(d["day"] - 2, d["day"] + 1) for g in by_day[k]]
                after += [g for k in range(d["day"] + 1, d["day"] + 4) for g in by_day[k]]
    return (float(np.mean(before)) if before else None, float(np.mean(after)) if after else None, storms)


def alarmed(rows, first, last):
    """The days of the unhurt while the alarm stands, from day `first` to `last`."""
    return [r for r in rows if first <= r["day"] <= last and r["senses"]["alarm"] > ALARMED and r["senses"]["seal"] == 1]


def share(found):
    found = list(found)
    return float(np.mean(found)) if found else None


def sheltered(rows, first, last):
    """How often the unhurt are sheltered while the alarm stands, by what does shelter in their hive; None without alarms."""
    return share(r["sheltered"] for r in alarmed(rows, first, last))


def early_and_late(rows):
    """How often a being is sheltered while the alarm stands, in its first days and in its later ones."""
    began = {}
    for r in rows:
        began[r["id"]] = min(r["day"], began.get(r["id"], r["day"]))
    aged = [dict(r, day=r["day"] - began[r["id"]] + 1) for r in rows]
    return sheltered(aged, 1, YOUNG), sheltered(aged, OLD + 1, 10_000)


def verdict(runs, days):
    """The five conditions: (what, whether it holds, what was seen)."""
    by = {(r["arm"], r["seed"]): r for r in runs}
    seeds = sorted({r["seed"] for r in runs})
    enough = math.ceil(5 / 6 * len(seeds))
    wins = sum(by["fixed", s]["main"] > by["rota of fixed", s]["main"] for s in seeds)
    mean = {c: float(np.mean([by["whole", s]["shares"][c] for s in seeds])) for c in CHOICES}
    most, least = max(mean, key=mean.get), min(mean, key=mean.get)
    lasted = {arm: sum(by[arm, s]["alive"] > 0 and by[arm, s]["last_day"] >= days for s in seeds) for arm in ("fixed", "lottery")}
    slowest = max(r["seconds"] for r in runs)
    learn = [s for s in seeds if by["fixed", s]["shelter"] != "guard"]                      # hives the rule is wrong about
    knew = sum(by["told", s]["main"] > by["fixed", s]["main"] for s in learn)
    return [
        ("fixed beats the rota that does its amounts blindly, in %d of %d seeds" % (enough, len(seeds)), wins >= enough,
         "in %d" % wins),
        ("in whole, no choice takes more than 60 % or less than 1 % of the days", mean[most] <= 0.6 and mean[least] >= 0.01,
         "%s %.1f %%, %s %.1f %%" % (most, 100 * mean[most], least, 100 * mean[least])),
        ("fixed lives to the last day in %d of %d seeds, lottery not always" % (enough, len(seeds)),
         lasted["fixed"] >= enough and lasted["lottery"] < len(seeds), "fixed in %(fixed)d, lottery in %(lottery)d" % lasted),
        ("a run takes less than ten minutes", slowest < 600, "%.0f s at most" % slowest),
        ("where guarding does not shelter, told beats fixed in 5 of 6 hives", bool(learn) and knew >= 5 / 6 * len(learn),
         "in %d of %d" % (knew, len(learn)))]


def other_world(theirs, ours):
    """The numbers in which two worlds differ, but for the fixed rule's, which no instinct follows."""
    return sorted(k for k in ours if not k.startswith(("rule_", "told_")) and theirs.get(k) != ours[k])


# ------------------------------------------------------------------ the runs
def measure(folder, first):
    config = json.loads((folder / "config.json").read_text(encoding="utf-8"))
    shelter, third = config["ways"]["shelter"], config["days"] // 3
    days = [json.loads(line) for line in (folder / "days.jsonl").read_text(encoding="utf-8").splitlines()]
    lives = [json.loads(line) for line in (folder / "lives.jsonl").read_text(encoding="utf-8").splitlines()]
    with gzip.open(folder / "choices.jsonl.gz", "rt", encoding="utf-8") as fh:
        rows = [json.loads(line) for line in fh]
    late = [d for d in days if d["day"] >= first and d["alive"]]
    alive = sum(d["alive"] for d in late)
    rich = [float(np.mean(d["richness"])) for d in days]
    middle = float(np.median(rich))
    deaths = Counter()
    for d in days:
        deaths.update(d["deaths"])
    kinds = {"storm": [d for d in days if d["storm"]], "calm": [d for d in days if not d["storm"]],
             "rich": [d for d, r in zip(days, rich) if r > middle], "lean": [d for d, r in zip(days, rich) if r <= middle]}
    return {
        "ways": config["ways"], "shelter": shelter, "main": being_days(days, first),
        "fed": sum(d["alive"] * d["energy"] for d in late) / config["params"]["full"], "last_day": days[-1]["day"], "alive": days[-1]["alive"], "lived": len(lives),
        "children": sum(d["births"] for d in days) / len(lives), "generations": max(x["generation"] for x in lives),
        "deaths": dict(deaths), "attacks": sum(d["attacks"] for d in days), "breaches": sum(d["breaches"] for d in days),
        "skill": {c: sum(d["skill"][c] * d["alive"] for d in late) / alive for c in CRAFTS} if alive else None,
        "energy": sum(d["energy"] * d["alive"] for d in late) / alive if alive else None,
        "wellbeing": float(np.mean([r["wellbeing"] for r in rows])),
        "shares": shares(days), "shares_by_day": {k: shares(v) for k, v in kinds.items()},
        "information": information([(strongest(r), r["choice"]) for r in rows]),
        "turn": turn(days, rows), "early_and_late": early_and_late(rows),
        "sheltered": [sheltered(rows, 1, third), sheltered(rows, config["days"] - third + 1, config["days"])],
        "sheltered_by_part": [sheltered(rows, k * config["days"] // PARTS + 1, (k + 1) * config["days"] // PARTS) for k in range(PARTS)],
        "guarding": [share(r["choice"] == "guard" for r in alarmed(rows, a, b))
                     for a, b in ((1, third), (config["days"] - third + 1, config["days"]))],
        "by": {k: n / len(rows) for k, n in sorted(Counter(r["by"] for r in rows).items())}}


def one_run(job):
    seed, name, model, days, params, ancestors, base = job
    arm = "rota" if model else name
    folder = Path(base) / ("%s-%d" % (name.replace(" ", "-"), seed))
    given = shares_of(Path(base) / ("%s-%d" % (model, seed)) / "days.jsonl") if model else None
    began = time.perf_counter()
    World(Params(**params), seed, arm, ancestors=ancestors, shares=given).run(days, folder, choices=True)
    seconds = time.perf_counter() - began
    return {"seed": seed, "arm": name, "seconds": round(seconds, 1), **measure(folder, days // 2 + 1)}


def table(runs):
    """What each arm did, a line for each."""
    arms = list(dict.fromkeys(r["arm"] for r in runs))
    of = {a: [r for r in runs if r["arm"] == a] for a in arms}

    def mean(rows, get):
        got = [v for v in (get(r) for r in rows) if v is not None]
        return float(np.mean(got)) if got else float("nan")
    lines = ["%-14s %18s %6s %6s %6s %6s %5s  %-14s %6s %6s %5s  %-13s %-15s" % (
        "arm", "main (least-most)", "fed", "lasted", "lived", "child", "gens", "lore/count/rec", "bits", "energy", "well", "guard turn", "sheltered young > old")]
    for a in arms:
        rows = of[a]
        main = [r["main"] for r in rows]
        lines.append("%-14s %6.0f (%4d-%5d) %6.0f %4d/%d %6.0f %6.2f %5.1f  %.2f %.2f %.2f %6.2f %6.1f %5.2f  %.2f > %.2f   %.2f > %.2f" % (
            a, np.mean(main), min(main), max(main), mean(rows, lambda r: r["fed"]), sum(r["alive"] > 0 for r in rows), len(rows),
            mean(rows, lambda r: r["lived"]), mean(rows, lambda r: r["children"]), mean(rows, lambda r: r["generations"]),
            *(mean(rows, lambda r, c=c: r["skill"] and r["skill"][c]) for c in CRAFTS), mean(rows, lambda r: r["information"]),
            mean(rows, lambda r: r["energy"]), mean(rows, lambda r: r["wellbeing"]),
            mean(rows, lambda r: r["turn"][0]), mean(rows, lambda r: r["turn"][1]),
            mean(rows, lambda r: r["early_and_late"][0]), mean(rows, lambda r: r["early_and_late"][1])))
    lines += ["", "by what shelters: main number; share sheltered in an alarm, first third > last third; share going on guard, the same"]
    for a in arms:
        parts = []
        for kind in SHELTERS:
            rows = [r for r in of[a] if r["shelter"] == kind]
            parts.append("%s (%d) %5.0f  %.2f > %.2f  %.2f > %.2f" % (kind, len(rows), mean(rows, lambda r: r["main"]), *(
                mean(rows, lambda r, k=k, i=i: r[k][i]) for k in ("sheltered", "guarding") for i in (0, 1))))
        lines.append("%-14s " % a + "   ".join(parts))
    lines += ["", "%-22s" % "choices, % of the days" + "".join("%8s" % c for c in CHOICES) + "   why"]
    for a in arms:
        why = Counter()
        for r in of[a]:
            why.update({k: v / len(of[a]) for k, v in r["by"].items()})
        lines.append("%-22s" % a + "".join("%8.1f" % (100 * mean(of[a], lambda r, c=c: r["shares"][c])) for c in CHOICES)
                     + "   " + ", ".join("%s %.0f" % (k, 100 * v) for k, v in why.most_common()))
    for a in ("whole", "instinct", "fixed"):
        for kind in ("storm", "calm", "rich", "lean"):
            lines.append("  %-20s" % ("%s, %s" % (a, kind)) + "".join(
                "%8.1f" % (100 * mean(of[a], lambda r, c=c: r["shares_by_day"][kind] and r["shares_by_day"][kind][c])) for c in CHOICES))
    return "\n".join(lines)


def main():
    p = argparse.ArgumentParser(allow_abbrev=False, description=__doc__.splitlines()[0])
    p.add_argument("--seeds", type=int, nargs="+", default=[101, 102, 103, 104, 105, 106])
    p.add_argument("--days", type=int, default=400)
    p.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    p.add_argument("--ancestors", type=Path, help="genes to begin with (docs/evolve_ancestors.py); random ones otherwise")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--keep", type=Path, help="keep the records of every run in this folder")
    for f in dataclasses.fields(Params):
        p.add_argument("--" + f.name.replace("_", "-"), type=type(f.default), default=f.default)
    opt = p.parse_args()
    params = {f.name: getattr(opt, f.name) for f in dataclasses.fields(Params)}
    ancestors = None
    if opt.ancestors:
        told = json.loads(opt.ancestors.read_text(encoding="utf-8"))
        other = other_world(told["params"], params)
        if other:
            p.error("these ancestors lived in another world: %s" % ", ".join(other))
        ancestors = told["genes"]
    with tempfile.TemporaryDirectory() as tmp:
        base = str(opt.keep or tmp)
        first = [(s, a, None, opt.days, params, ancestors, base) for s in opt.seeds for a in FIRST]
        then = [(s, name, model, opt.days, params, ancestors, base) for s in opt.seeds for name, model in ROTAS]
        if opt.jobs == 1:
            runs = [one_run(j) for j in first] + [one_run(j) for j in then]
        else:
            with ProcessPoolExecutor(opt.jobs) as pool:
                runs = list(pool.map(one_run, first)) + list(pool.map(one_run, then))
    judged = verdict(runs, opt.days)
    print(table(runs) + "\n")
    for what, holds, seen in judged:
        print("%s  %s: %s" % ("holds" if holds else "FAILS", what, seen))
    opt.out.parent.mkdir(parents=True, exist_ok=True)
    opt.out.write_text(json.dumps({
        "seeds": opt.seeds, "days": opt.days, "params": params,
        "ancestors": hashlib.sha256(opt.ancestors.read_bytes()).hexdigest() if opt.ancestors else None,
        "verdict": [{"condition": w, "holds": h, "seen": s} for w, h, s in judged], "runs": runs, "numpy": np.__version__,
        "code": code_version(("beings.py", "mind.py", "crafts.py", "pill.py", "world_net.py"))}, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
