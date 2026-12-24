#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The pilot of part D of evolve-7: do others' words matter here, and does the hive that shares a lie leave a question open?

Every arm lives in the same sixteen hives; and six arms in sixteen others whose founders all share one lie. The five
conditions were set in the design. What a round found, and what was changed after it and why, stands in docs/MIRRORS.md.

Usage: python3 docs/pilot_mirrors.py --round 1        # about a quarter of an hour on an eight-core machine
It writes data/evolve7/mirrors/round-1.json. Every number of the world (mirrors.Numbers) is a flag here too.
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
    os.environ.setdefault(_name, "1")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import numpy as np                                        # noqa: E402

from mirrors import ARMS, PROGRAMS, Mirrors, Numbers, measure                          # noqa: E402
from selves import doubt_of                               # noqa: E402
from world_net import code_version                        # noqa: E402

NO_HARM = {"harm_poison": 0.0, "harm_lie": 0.0}
# an arm, whether harm comes, how many of the founders share a lie
USUAL = (*((arm, True, 0.0) for arm in ARMS), ("blind", False, 0.0), ("advised-alone", False, 0.0))
SHARED = tuple((arm, True, 1.0) for arm in ("whole", "mirrored", "advised", "company", "company-alone", "blind"))
FIRST_SEED = 2501                                          # round 1 begins at 2601, its hives that share a lie at 2651


def name_of(row):
    return row["arm"] + ("" if row["harm"] else ", no harm")


def one_run(job):
    (arm, harm, shared), seed, numbers, born, days = job
    began = time.perf_counter()
    w = Mirrors(Numbers(**{**numbers, **({} if harm else NO_HARM)}), seed, arm, ancestors=born["genes"], doubt=doubt_of(born, arm),
                heeds=born.get("heeds"), shared=shared).run(days)
    return {**measure(w), "harm": harm, "seconds": round(time.perf_counter() - began, 1)}


def runs(which, seeds, numbers, born, days=400, jobs=1):
    todo = [(run, seed, numbers, born, days) for run in which for seed in seeds]
    if jobs == 1:
        return list(map(one_run, todo))
    with ProcessPoolExecutor(jobs) as pool:
        return list(pool.map(one_run, todo))


def by_arm(rows, shared):
    """The rows of one of the two worlds, by arm and hive."""
    of = {}
    for r in rows:
        if r["shared"] == shared:
            of.setdefault(name_of(r), {})[r["seed"]] = r
    return of


def verdict(rows):
    """The five conditions of the design, each with what was found."""
    usual, shared = by_arm(rows, 0.0), by_arm(rows, 1.0)
    seeds = sorted(usual["blind"])
    alone, blind = (np.array([usual[arm][s]["main"] for s in seeds], dtype=float) for arm in ("mirrored-alone", "blind"))
    wins, gain = float(np.mean(alone > blind)), float(alone.mean() / blind.mean() - 1)
    speaking = [r for arm in ("mirrored", "mirrored-alone", "company", "company-alone") for r in usual[arm].values()]
    called, rightly = (sum(r["said"][k] for r in speaking) for k in ("looks_by_words", "called_rightly"))
    looking = max(sum(r["tally"]["looks"] for r in some.values()) / max(1, sum(r["tally"]["being_days"] for r in some.values()))
                  for some in usual.values())
    lives, still = (float(np.mean([r["alive"] > 0 for r in of["whole"].values()])) for of in (usual, shared))
    return [("mirrors alone beat blind in 3 hives of 4, by 5 %", wins >= 0.75 and gain >= 0.05,
             "%.0f %% of hives, by %.1f %%" % (100 * wins, 100 * gain)),
            ("a quarter of the looks that words call for are at beings to whom something was done", rightly >= called / 4 > 0,
             "%.0f %%" % (100 * rightly / max(1, called))),
            ("looking takes no more than 10 % of the days in any arm", looking <= 0.1, "%.1f %%" % (100 * looking)),
            ("whole lives to the last day in 5 hives of 6", lives >= 5 / 6, "%.0f %%" % (100 * lives)),
            ("and in 3 of 4 where all share the lie", still >= 3 / 4, "%.0f %%" % (100 * still))]


def share(part, whole, form="%.0f %%"):
    return form % (100 * part / whole) if whole else ""


def table(rows):
    """The usual world: every arm in one line of Markdown."""
    of = by_arm(rows, 0.0)
    ref = np.mean([r["main"] for r in of["blind, no harm"].values()])
    out = ["| arm | days of life, 201-400 | of blind, no harm | died out | days looking | looks by others' words | of these at the "
           "harmed | poison found | lies found | began again (rightly) | born with a lie: found themselves out, were taught "
           "| false advice | days with a lie |", "|" + "---|" * 13]
    for name, some in of.items():
        R = list(some.values())
        t = {k: sum(r["tally"][k] for r in R) for k in R[0]["tally"]}
        said = {k: sum(r["said"][k] for r in R) for k in R[0]["said"]}
        kind = {k: {n: sum(r["by_kind"][k][n] for r in R) for n in ("done_long", "found_long")} for k in ("poison", "lie")}
        born = sum(n for r in R for n in r["born_deceived"].values())
        out.append("| %s | %.0f | %.0f %% | %d | %.2f %% | %s | %s | %s | %s | %s | %s | %s | %.1f %% |" % (
            name, np.mean([r["main"] for r in R]), 100 * np.mean([r["main"] for r in R]) / ref, sum(r["alive"] == 0 for r in R),
            100 * t["looks"] / max(1, t["being_days"]), share(said["looks_by_words"], t["looks"]),
            share(said["called_rightly"], said["looks_by_words"]),
            *(share(kind[k]["found_long"], kind[k]["done_long"]) for k in ("poison", "lie")),
            "%d (%d)" % (t["begun"], t["begun_false"]) if t["begun"] else "",
            "%d of %d, %d" % (said["found_out"], born, said["taught"]) if born else "",
            share(said["advice_false"], said["advice"]), 100 * t["lied_days"] / max(1, t["being_days"])))
    return "\n".join(out)


def table_shared(rows, shared=1.0):
    """The hives that share a lie: every arm in one line. Who holds a lie is counted in the hives still alive on that day."""
    of = by_arm(rows, shared)
    out = ["| arm | days of life, 1-60 | 1-400 | hives alive on day 400 | in hives still alive, who hold a lie on day 20 | 50 | 100 "
           "| 400 | began again (rightly) | days looking |", "|" + "---|" * 10]
    for name, some in of.items():
        R = list(some.values())
        lied = [[r["lied"][k] for r in R if k in r["lied"]] for k in ("20", "50", "100", "400")]
        looks, days, begun, rightly = (sum(r["tally"][k] for r in R) for k in ("looks", "being_days", "begun", "begun_false"))
        out.append("| %s | %.0f | %.0f | %d of %d | %s | %s | %s |" % (
            name, np.mean([r["early"] for r in R]), np.mean([r["whole_run"] for r in R]), sum(r["alive"] > 0 for r in R), len(R),
            " | ".join("%.0f %%" % (100 * np.mean(v)) if v else "" for v in lied), "%d (%d)" % (begun, rightly) if begun else "",
            share(looks, days, "%.2f %%")))
    return "\n".join(out)


def differences(rows, pairs, shared=0.0, number="main"):
    of = by_arm(rows, shared)
    ref = np.mean([r[number] for r in of["whole"].values()]) if shared else np.mean([r["main"] for r in of["blind, no harm"].values()])
    out = []
    for a, b in pairs:
        d = np.array([of[a][s][number] - of[b][s][number] for s in sorted(of[a])], dtype=float)
        out.append("- %s less %s: %+.1f %% (standard error %.1f), better in %d of %d" % (
            a, b, 100 * d.mean() / ref, 100 * d.std(ddof=1) / len(d) ** 0.5 / ref, (d > 0).sum(), len(d)))
    return "\n".join(out)


PAIRS = (("company", "whole"), ("company-alone", "whole"), ("mirrored", "whole"), ("advised", "whole"), ("mirrored-alone", "blind"),
         ("advised-alone", "blind"), ("compared-alone", "remembered-alone"), ("company", "astray"), ("company", "told"),
         ("whole", "blind"), ("advised-alone, no harm", "blind, no harm"))
PAIRS_SHARED = (("company", "whole"), ("mirrored", "whole"), ("advised", "whole"))


def told(rows):
    return "\n\n".join((table(rows), differences(rows, PAIRS), "Where all share a lie:", table_shared(rows),
                        differences(rows, PAIRS_SHARED, 1.0, "early") + "\n(days 1-60, in per cent of *whole* there)"))


def main(argv=None):
    p = argparse.ArgumentParser(allow_abbrev=False, description=__doc__.splitlines()[0])
    p.add_argument("--round", type=int, required=True)
    p.add_argument("--hives", type=int, default=16)
    p.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    p.add_argument("--ancestors", type=Path, default=ROOT / "data" / "evolve7" / "mirrors" / "ancestors.json")
    p.add_argument("--out", type=Path)
    for f in dataclasses.fields(Numbers):
        p.add_argument("--" + f.name.replace("_", "-"), type=type(f.default), default=f.default)
    opt = p.parse_args(argv)
    numbers = {f.name: getattr(opt, f.name) for f in dataclasses.fields(Numbers)}
    born, seed = json.loads(opt.ancestors.read_text(encoding="utf-8")), FIRST_SEED + 100 * opt.round
    rows = (runs(USUAL, range(seed, seed + opt.hives), numbers, born, jobs=opt.jobs)
            + runs(SHARED, range(seed + 50, seed + 50 + opt.hives), numbers, born, jobs=opt.jobs))
    print(told(rows))
    print("\n| condition | | found |\n|---|---|---|")
    for what, ok, got in verdict(rows):
        print("| %s | %s | %s |" % (what, "holds" if ok else "**fails**", got))
    out = opt.out or ROOT / "data" / "evolve7" / "mirrors" / ("round-%d.json" % opt.round)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"round": opt.round, "numbers": numbers, "code": code_version(PROGRAMS)})[:-1] + ', "runs": [\n'
                   + ",\n".join(json.dumps(r) for r in rows) + "\n]}\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
