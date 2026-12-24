#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The pilot of evolve-7: is this a world in which knowing oneself is worth asking about?

Every arm lives in the same hives; two arms live in them once more without harm. The conditions were set before the
first round, in the design. What a round found, and what was changed after it and why, stands in docs/EVOLVE7.md.

Usage: python3 docs/pilot_evolve7.py --round 1        # about ten minutes on an eight-core machine
It writes data/evolve7/pilot/round-1.json. Every number of the world (selves.Numbers) is a flag here too.
"""
import argparse
import dataclasses
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

for _name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(_name, "1")                      # one thread a hive: several hives run side by side
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import numpy as np                                        # noqa: E402

from selves import ARMS, Numbers, Selves, doubt_of, given, measure            # noqa: E402
from world_net import code_version                        # noqa: E402

RUNS = (*((arm, True) for arm in ARMS), ("whole", False), ("blind", False))               # an arm, and whether harm comes
NO_HARM = {"harm_poison": 0.0, "harm_lie": 0.0}
FIRST_SEED = 2001                                          # round 1 begins at 2101, round 2 at 2201, and so on


def name_of(row):
    return row["arm"] + ("" if row["harm"] else ", no harm")


def one_run(job):
    arm, harm, seed, numbers, born, copied, days = job
    began = time.perf_counter()
    w = Selves(Numbers(**{**numbers, **({} if harm else NO_HARM)}), seed, arm, ancestors=born["genes"],
               doubt=doubt_of(born, arm), given=copied).run(days)
    row = measure(w)
    return {**row, "harm": harm, "given": copied, "seconds": round(time.perf_counter() - began, 1)}


def runs(which, seeds, numbers, born, days=400, jobs=1):
    """Every arm of `which` in every hive; routine last, for it copies how often *whole* looked in the same hive."""
    first = [(arm, harm, s, numbers, born, None, days) for arm, harm in which if arm != "routine" for s in seeds]
    if jobs == 1:
        rows = list(map(one_run, first))
    else:
        with ProcessPoolExecutor(jobs) as pool:
            rows = list(pool.map(one_run, first))
    whole = {r["seed"]: r for r in rows if r["arm"] == "whole" and r["harm"]}
    last = [(arm, harm, s, numbers, born, given(whole[s]["tally"]), days)
            for arm, harm in which if arm == "routine" for s in seeds]
    if jobs == 1 or not last:
        return rows + list(map(one_run, last))
    with ProcessPoolExecutor(jobs) as pool:
        return rows + list(pool.map(one_run, last))


def verdict(rows):
    """The seven conditions of the design, each with what was found."""
    of = {}
    for r in rows:
        of.setdefault(name_of(r), []).append(r)
    whole, told, blind = (sorted(of[a], key=lambda r: r["seed"]) for a in ("whole", "told", "blind"))
    gain = np.mean([t["main"] for t in told]) / np.mean([b["main"] for b in blind]) - 1
    wins = np.mean([t["main"] > b["main"] for t, b in zip(told, blind)])
    tally = {k: sum(r["tally"][k] for r in whole) for k in whole[0]["tally"]}
    found = sum(r["found_long"] for r in whole) / max(1, sum(r["harmed_long"] for r in whole))
    right = 1 - tally["for_nothing"] / max(1, tally["looks"])
    looking = tally["looks"] / max(1, tally["being_days"])
    shares = {k: float(np.mean([r["shares"].get(k, 0.0) for r in whole])) for k in whole[0]["shares"]}
    most = max(shares, key=shares.get)
    lived = np.mean([r["alive"] > 0 for r in whole])
    slowest = max(r["seconds"] for r in rows)
    return [("told beats blind in 3 hives of 4, by 5 %", bool(wins >= 0.75 and gain >= 0.05),
             "%.0f %% of hives, by %.1f %%" % (100 * wins, 100 * gain)),
            ("whole finds half of the harms it has ten days to find", bool(found >= 0.5), "%.0f %%" % (100 * found)),
            ("a third of its looks find something true", bool(right >= 1 / 3), "%.0f %%" % (100 * right)),
            ("looking takes 0.5 to 10 % of its days", bool(0.005 <= looking <= 0.1), "%.2f %%" % (100 * looking)),
            ("no work takes more than 65 %", bool(shares[most] <= 0.65), "%s, %.1f %%" % (most, 100 * shares[most])),
            ("whole lives to the last day in 5 hives of 6", bool(lived >= 5 / 6), "%.0f %%" % (100 * lived)),
            ("a run takes less than ten minutes", bool(slowest < 600), "%.0f seconds" % slowest)]


def of_kind(some):
    """Of the harms done to beings that lived ten more days: how much poison was found, how many lies were found and shed."""
    def share(kind, what):
        done, so = (sum(r["by_kind"][kind][n] for r in some) for n in ("done_long", what))
        return "%.0f %%" % (100 * so / max(1, done))
    return share("poison", "found_long"), "%s, %s" % (share("lie", "found_long"), share("lie", "shed_long"))


def table(rows):
    """Every arm in one line of Markdown, and the differences the study will ask about."""
    names = list(dict.fromkeys(name_of(r) for r in rows))
    of = {n: {r["seed"]: r for r in rows if name_of(r) == n} for n in names}
    base = "blind, no harm" if "blind, no harm" in of else names[0]
    ref = np.mean([r["main"] for r in of[base].values()]) or 1.0
    out = ["| arm | days of life, 201-400 | of %s | died out | days looking | looks of the unharmed | looks that found nothing "
           "| poison found | lies found, shed | began again (rightly) | days with a lie | looks in fog, outside |" % base,
           "|" + "---|" * 12]
    for n in names:
        R = list(of[n].values())
        t = {k: sum(r["tally"][k] for r in R) for k in R[0]["tally"]}
        out.append("| %s | %.0f | %.0f %% | %d | %.2f %% | %s | %s | %s | %s | %d (%d) | %.1f %% | %s |" % (
            n, np.mean([r["main"] for r in R]), 100 * np.mean([r["main"] for r in R]) / ref,
            sum(r["alive"] == 0 for r in R), 100 * t["looks"] / max(1, t["being_days"]),
            *("%.0f %%" % (100 * t[k] / t["looks"]) if t["looks"] else "" for k in ("for_nothing", "empty")),
            *(of_kind(R) if any(r["harmed"] for r in R) else ("", "")),
            t["begun"], t["begun_false"], 100 * t["lied_days"] / max(1, t["being_days"]),
            "%.2f %%, %.2f %%" % (100 * t["fog_looks"] / max(1, t["fog_days"]),
                                  100 * (t["looks"] - t["fog_looks"]) / max(1, t["being_days"] - t["fog_days"]))
            if t["looks"] else ""))
    out.append("")
    for a, b in (("whole", "routine"), ("whole", "clinging"), ("sourceless", "neither"), ("whole", "blind"),
                 ("whole", "sourceless"), ("clinging", "neither"), ("whole", "rule"), ("whole", "told"), ("whole", "inward"),
                 ("whole, no harm", "blind, no harm"), ("told", "blind"), ("routine", "blind"), ("neither", "blind")):
        if a in of and b in of:
            d = np.array([of[a][s]["main"] - of[b][s]["main"] for s in sorted(of[a])], dtype=float)
            here = {k: [v for v, s in zip(d, sorted(of[a])) if of[a][s]["shelter"] == k] for k in ("study", "guard")}
            kinds = " ".join("%s %+.1f %%;" % (k, 100 * np.mean(v) / ref) for k, v in here.items() if v)
            out.append("- %s less %s: %+.1f %% (standard error %.1f), better in %d of %d; where shelter is %s" % (
                a, b, 100 * d.mean() / ref, 100 * d.std(ddof=1) / len(d) ** 0.5 / ref if len(d) > 1 else 0.0,
                (d > 0).sum(), len(d), kinds))
    return "\n".join(out)


def main(argv=None):
    p = argparse.ArgumentParser(allow_abbrev=False, description=__doc__.splitlines()[0])
    p.add_argument("--round", type=int, required=True)
    p.add_argument("--hives", type=int, default=16)
    p.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    p.add_argument("--ancestors", type=Path, default=ROOT / "data" / "evolve7" / "ancestors.json")
    p.add_argument("--out", type=Path)
    for f in dataclasses.fields(Numbers):
        p.add_argument("--" + f.name.replace("_", "-"), type=type(f.default), default=f.default)
    opt = p.parse_args(argv)
    numbers = {f.name: getattr(opt, f.name) for f in dataclasses.fields(Numbers)}
    seeds = [FIRST_SEED + 100 * opt.round + k for k in range(opt.hives)]
    rows = runs(RUNS, seeds, numbers, json.loads(opt.ancestors.read_text(encoding="utf-8")), jobs=opt.jobs)
    print(table(rows))
    for what, ok, got in verdict(rows):
        print("%s  %s: %s" % ("holds " if ok else "FAILS ", what, got))
    out = opt.out or ROOT / "data" / "evolve7" / "pilot" / ("round-%d.json" % opt.round)
    out.parent.mkdir(parents=True, exist_ok=True)
    code = code_version(("selves.py", "beings.py", "mind.py", "crafts.py", "pill.py", "world_net.py"))
    out.write_text(json.dumps({"round": opt.round, "numbers": numbers, "code": code})[:-1] + ', "runs": [\n'
                   + ",\n".join(json.dumps(r) for r in rows) + "\n]}\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
