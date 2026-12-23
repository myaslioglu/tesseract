#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""What the report of evolve-6 and the paper tell beside the planned tests. None of it was planned: it is exploratory.

It reads the day-by-day records of the study, which are not archived (docs/run_evolve6.py makes them again), and keeps
a row for each run in data/evolve6/study/explore.jsonl. From those rows it prints what is told: the gains over all 400
days, the two halves of what beings learn from each other, the hives in which only the rule's beings died out, births
and deaths, and how many of those who study because of danger were born believing that it helps.

Usage: python3 docs/explore_evolve6.py            # from the rows
       python3 docs/explore_evolve6.py --raw runs/evolve6-study       # makes the rows first
"""
import argparse
import gzip
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from make_evolve6 import KINDS, compare                    # noqa: E402

ROWS = HERE.parent / "data" / "evolve6" / "study" / "explore.jsonl"


def measured(folder):
    """One run: days lived in each half, births and deaths in the second, and in it the days on which a being studied
    because it believed that this keeps it safe: how many there were, and how many by beings born believing it."""
    config = json.loads((folder / "config.json").read_text(encoding="utf-8"))
    half = config["days"] // 2
    days = [json.loads(line) for line in (folder / "days.jsonl").read_text(encoding="utf-8").splitlines()]
    late = [d for d in days if d["day"] > half]
    taught = []
    with gzip.open(folder / "choices.jsonl.gz", "rt", encoding="utf-8") as fh:
        for line in fh:
            if '["study", "danger"' in line:                                 # most lines are not worth reading
                c = json.loads(line)
                if c["day"] > half and c["choice"] == "study":
                    taught.append(bool(c["lesson"][3]))
    return {"arm": folder.name.rsplit("-", 1)[0].replace("-", " "), "seed": config["seed"], "shelter": config["ways"]["shelter"],
            "first": sum(d["alive"] for d in days) - sum(d["alive"] for d in late), "main": sum(d["alive"] for d in late),
            "born": sum(d["births"] for d in late), "died": sum(sum(d["deaths"].values()) for d in late),
            "taught": len(taught), "born_knowing": sum(taught)}


def tell(rows):
    by = {(r["arm"], r["seed"]): dict(r, all=r["first"] + r["main"]) for r in rows}
    seeds = {kind: sorted({r["seed"] for r in rows if r["shelter"] == kind}) for kind in KINDS}
    every = sorted(sum(seeds.values(), []))

    def line(name, a, b, some, key):
        got = compare(by, a, b, some, key)
        print("%-62s %+6.0f (%+.0f to %+.0f), %+.1f %%, better in %d of %d" % (
            name, got["mean"], *got["interval"], 100 * got["mean"] / (sum(by[b, s][key] for s in some) / len(some)), got["better"], len(some)))
    for kind, where in KINDS.items():
        line("all 400 days: whole - instinct, " + where, "whole", "instinct", seeds[kind], "all")
    line("all 400 days: whole - knowing, " + KINDS["study"], "whole", "knowing", seeds["study"], "all")
    line("all 400 days: whole - fixed", "whole", "fixed", every, "all")
    for kind, where in KINDS.items():
        line("days 201-400: whole - alone, " + where, "whole", "alone", seeds[kind], "main")
    line("days 201-400: told - whole", "told", "whole", every, "main")
    gone = {arm: {s for s in every if not by[arm, s]["main"]} for arm in ("whole", "fixed")}
    only = gone["fixed"] - gone["whole"]
    line("days 201-400: whole - fixed, but for %d hives" % len(only), "whole", "fixed", [s for s in every if s not in only], "main")
    print("    those %d: only the rule's beings died out, and before day 201" % len(only))
    for arm in ("whole", "fixed"):
        print("%s: %.0f births and %.0f deaths a hive in days 201-400" % (arm, *(sum(by[arm, s][k] for s in every) / len(every) for k in ("born", "died"))))
    some = [by["whole", s] for s in seeds["study"]]
    print("whole, %s, days 201-400: %.1f %% of the days of study for safety were of beings born believing it" % (
        KINDS["study"], 100 * sum(r["born_knowing"] for r in some) / sum(r["taught"] for r in some)))


def main():
    p = argparse.ArgumentParser(allow_abbrev=False, description=__doc__.splitlines()[0])
    p.add_argument("--raw", type=Path)
    p.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    opt = p.parse_args()
    if opt.raw:
        with ProcessPoolExecutor(opt.jobs) as pool:
            rows = list(pool.map(measured, sorted(d for d in opt.raw.iterdir() if d.is_dir()), chunksize=8))
        ROWS.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    tell([json.loads(line) for line in ROWS.read_text(encoding="utf-8").splitlines()])
    return 0


if __name__ == "__main__":
    sys.exit(main())
