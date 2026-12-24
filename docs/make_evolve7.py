#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The analysis of the study of evolve-7: its planned tests, its tables and its figures, from the rows of the runs.

What is tested was fixed before the first run and stands in docs/EVOLVE7.md. Whatever else the tables show is
description.

Usage: python3 docs/make_evolve7.py       # reads data/evolve7/study/runs.jsonl; prints the tables in Markdown, writes
                                          # data/evolve7/study/results.json and docs/img/evolve7_*.png
"""
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from make_evolve6 import holm, interval, signed_rank      # noqa: E402
from pilot_evolve7 import RUNS, name_of, table            # noqa: E402

PLANNED = (("main", "whole", "routine"), ("main", "whole", "clinging"), ("main", "sourceless", "neither"),
           ("second", "whole", "blind"), ("second", "whole", "sourceless"), ("second", "clinging", "neither"),
           ("second", "whole", "rule"), ("second", "whole", "told"), ("second", "whole, no harm", "blind, no harm"))
IN_FOG = "inward - whole, looks in fog less looks outside"


def compared(a, b):
    d = [float(x - y) for x, y in zip(a, b)]
    return {"hives": len(d), "mean": float(np.mean(d)), "sd": float(np.std(d, ddof=1)), "median": float(np.median(d)),
            "interval": interval(d), "better": sum(v > 0 for v in d), "worse": sum(v < 0 for v in d), "p": signed_rank(d)}


def fog_rise(row):
    """How many more looks in a hundred being-days a hive took in fog than outside it."""
    t = row["tally"]
    outside = (t["looks"] - t["fog_looks"]) / max(1, t["being_days"] - t["fog_days"])
    return 100 * (t["fog_looks"] / max(1, t["fog_days"]) - outside)


def by_arm(rows):
    of = {}
    for r in rows:
        of.setdefault(name_of(r), {})[r["seed"]] = r
    seeds = sorted({r["seed"] for r in rows})
    for arm, harm in RUNS:
        name = name_of({"arm": arm, "harm": harm})
        if set(of.get(name, ())) != set(seeds):
            raise SystemExit("%s is missing in %d hives" % (name, len(set(seeds) - set(of.get(name, ())))))
    return of, seeds


def planned(rows):
    """The ten planned tests, each with Holm's correction within its family."""
    of, seeds = by_arm(rows)
    out = [{"family": family, "name": "%s - %s" % (a.replace(", no harm", ""), b),
            **compared([of[a][s]["main"] for s in seeds], [of[b][s]["main"] for s in seeds])} for family, a, b in PLANNED]
    rise = [[fog_rise(of[arm][s]) for s in seeds] for arm in ("inward", "whole")]
    out.append({"family": "second", "name": IN_FOG, **compared(*rise)})
    for family in ("main", "second"):
        mine = [t for t in out if t["family"] == family]
        for t, p in zip(mine, holm([t["p"] for t in mine])):
            t["p_holm"] = p
    return out


# ------------------------------------------------------------------ what is told without a test
def told(rows):
    """What was found of each harm, how far lies went down the lines, and the main tests by what shelters."""
    of, seeds = by_arm(rows)
    out = ["| arm | poison found, of those with ten days to find it | after | lies found | after "
           "| looks that found an illness, and were right | born deceived | furthest from the first lie |", "|" + "---|" * 8]
    for name, some in of.items():
        R = list(some.values())
        if not any(r["harmed"] for r in R):
            continue
        cells = []
        for kind in ("poison", "lie"):
            k = [r["by_kind"][kind] for r in R]
            cells.append("%.0f %%" % (100 * sum(x["found_long"] for x in k) / max(1, sum(x["done_long"] for x in k))))
            days = [x["delay"] for x in k if x["delay"] is not None]
            cells.append("%.0f days" % np.mean(days) if days else "")
        deep = {}
        for r in R:
            for d, n in r["born_deceived"].items():
                deep[int(d)] = deep.get(int(d), 0) + n
        ill, right = (sum(r["tally"][k] for r in R) for k in ("ill", "ill_rightly"))
        out.append("| %s | %s | %s | %.1f a hive | %d generations |" % (
            name, " | ".join(cells), "%d, %.0f %%" % (ill, 100 * right / ill) if ill else "", sum(deep.values()) / len(R),
            max(deep, default=1) - 1))
    out.append("")
    for a, b in (("whole", "routine"), ("whole", "clinging"), ("sourceless", "neither")):
        for kind in ("study", "guard"):
            some = [s for s in seeds if of[a][s]["shelter"] == kind]
            c = compared([of[a][s]["main"] for s in some], [of[b][s]["main"] for s in some])
            out.append("- %s less %s where %sing shelters: %+.0f days (%+.0f to %+.0f), better in %d of %d" % (
                a, b, kind, c["mean"], *c["interval"], c["better"], len(some)))
    return "\n".join(out)


def figures(rows, folder):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    of, seeds = by_arm(rows)
    ink, soft, line, blue, grey = "#191919", "#666666", "#e4e4e0", "#257de0", "#a9a9a4"
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": line, "text.color": ink,
                         "axes.labelcolor": soft, "xtick.color": soft, "ytick.color": ink})
    ref = np.mean([of["blind, no harm"][s]["main"] for s in seeds])
    names = sorted((n for n in of if "no harm" not in n), key=lambda n: np.mean([of[n][s]["main"] for s in seeds]))
    fig, ax = plt.subplots(figsize=(6.4, 3.0))
    for y, n in enumerate(names):
        v = [100 * of[n][s]["main"] / ref for s in seeds]
        low, high = interval(v)
        colour = blue if n == "whole" else grey
        ax.plot([low, high], [y, y], color=colour, linewidth=2, solid_capstyle="round")
        ax.plot([np.mean(v)], [y], "o", color=colour, markersize=8)
        ax.annotate("%.0f %%" % np.mean(v), (high, y), xytext=(8, 0), textcoords="offset points", va="center", fontsize=9,
                    color=ink)
    ax.set(yticks=range(len(names)), yticklabels=names, xlim=(None, 101),
           xlabel="days of life, of a hive that is never harmed (%)")
    ax.grid(axis="x", color=line, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.tick_params(length=0)
    fig.savefig(folder / "evolve7_arms.png", dpi=220, bbox_inches="tight", pad_inches=0.04)
    plt.close(fig)


def main():
    study = HERE.parent / "data" / "evolve7" / "study"
    rows = [json.loads(line) for line in (study / "runs.jsonl").read_text(encoding="utf-8").splitlines()]
    tests = planned(rows)
    print("| | mean difference (95 of 100) | better, worse | p | p, corrected |\n|---|---|---|---|---|")
    for t in tests:
        number = "%+.0f (%+.0f to %+.0f)" if t["name"] != IN_FOG else "%+.2f (%+.2f to %+.2f)"
        print("| %s | %s | %d, %d | %.2g | %.2g |" % (
            t["name"], number % (t["mean"], *t["interval"]), t["better"], t["worse"], t["p"], t["p_holm"]))
    print("\n" + table(rows) + "\n\n" + told(rows))
    (study / "results.json").write_text(json.dumps({"tests": tests}, indent=1) + "\n", encoding="utf-8")
    figures(rows, HERE / "img")
    return 0


if __name__ == "__main__":
    sys.exit(main())
