#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The analysis of the study of evolve-7: its planned tests, its tables and its figures, from the rows of the runs.

What is tested was fixed before the first run and stands in docs/EVOLVE7.md. Whatever else the tables show is
description. The rows are all that it needs: the programs that made them are the core of Tesseract and are not here.

Usage: python3 docs/make_evolve7.py       # reads data/evolve7/study/runs.jsonl; prints the tables in Markdown, writes
                                          # data/evolve7/study/results.json and docs/img/evolve7_*.png
"""
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from make_evolve6 import holm, interval, signed_rank      # noqa: E402

ARMS = ("whole", "clinging", "sourceless", "neither", "inward", "routine", "rule", "told", "blind")
RUNS = [(arm, True) for arm in ARMS] + [("whole", False), ("blind", False)]               # an arm, and whether its beings are harmed
PLANNED = (("main", "whole", "routine"), ("main", "whole", "clinging"), ("main", "sourceless", "neither"),
           ("second", "whole", "blind"), ("second", "whole", "sourceless"), ("second", "clinging", "neither"),
           ("second", "whole", "rule"), ("second", "whole", "told"), ("second", "whole, no harm", "blind, no harm"))
IN_FOG = "inward - whole, looks in fog less looks outside"
# the pairs of arms whose difference is told under the table of the arms
BESIDE = [x.split(" / ") for x in (
    "whole / routine", "whole / clinging", "sourceless / neither", "whole / blind", "whole / sourceless", "clinging / neither", "whole / rule",
    "whole / told", "whole / inward", "whole, no harm / blind, no harm", "told / blind", "routine / blind", "neither / blind")]


def name_of(row):
    return row["arm"] if row["harm"] else row["arm"] + ", no harm"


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
def table(rows):
    """Every arm in one line of Markdown, and under it how far the arms of each pair lie apart."""
    of, seeds = by_arm(rows)
    hundred = np.mean([r["main"] for r in of["blind, no harm"].values()])
    heads = ("arm", "days of life, 201-400", "of blind, no harm", "died out", "days looking", "looks of the unharmed",
             "looks that found nothing", "poison found", "lies found, shed", "began again (rightly)", "days with a lie",
             "looks in fog, outside")
    lines = ["| %s |" % " | ".join(heads), "|" + "---|" * len(heads)]
    for name, some in of.items():
        R = list(some.values())
        n = {k: sum(r["tally"][k] for r in R) for k in R[0]["tally"]}
        days, looks, lived = max(1, n["being_days"]), n["looks"], np.mean([r["main"] for r in R])
        cells = [name, "%.0f" % lived, "%.0f %%" % (100 * lived / hundred), "%d" % sum(not r["alive"] for r in R),
                 "%.2f %%" % (100 * looks / days)]
        cells += ["%.0f %%" % (100 * n[k] / looks) if looks else "" for k in ("for_nothing", "empty")]
        # of the harms done to beings that lived ten days longer: how many were found, and of the lies how many were shed
        long = {(kind, k): sum(r["by_kind"][kind][k] for r in R) for kind in ("poison", "lie")
                for k in ("done_long", "found_long", "shed_long")} if any(r["harmed"] for r in R) else None
        of_these = lambda kind, k: "%.0f %%" % (100 * long[kind, k] / max(1, long[kind, "done_long"]))                   # noqa: E731
        cells += [of_these("poison", "found_long"), of_these("lie", "found_long") + ", " + of_these("lie", "shed_long")] if long else ["", ""]
        cells += ["%d (%d)" % (n["begun"], n["begun_false"]), "%.1f %%" % (100 * n["lied_days"] / days)]
        inside = 100 * n["fog_looks"] / max(1, n["fog_days"])
        outside = 100 * (looks - n["fog_looks"]) / max(1, n["being_days"] - n["fog_days"])
        lines.append("| %s |" % " | ".join(cells + ["%.2f %%, %.2f %%" % (inside, outside) if looks else ""]))
    lines.append("")
    for a, b in BESIDE:
        d = np.array([of[a][s]["main"] - of[b][s]["main"] for s in seeds], dtype=float)
        kind = np.array([of[a][s]["shelter"] for s in seeds])
        apart = " ".join("%s %+.1f %%;" % (k, 100 * d[kind == k].mean() / hundred) for k in ("study", "guard"))
        lines.append("- %s less %s: %+.1f %% (standard error %.1f), better in %d of %d; where shelter is %s" % (
            a, b, 100 * d.mean() / hundred, 100 * d.std(ddof=1) / len(d) ** 0.5 / hundred, (d > 0).sum(), len(d), apart))
    return "\n".join(lines)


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


WORTH = {"whole - routine": "its own signs, not looking by lot", "whole - clinging": "beginning again, sources known",
         "sourceless - neither": "beginning again, sources not known", "whole - blind": "all of it",
         "whole - sourceless": "knowing its sources, able to begin again",
         "clinging - neither": "knowing its sources, never beginning again",
         "whole - rule": "doubt, not a rule written by hand", "whole - told": "finding out, not being told",
         "whole - blind, no harm": "all of it, where nobody is harmed"}


def figures(rows, tests, folder):
    """What each arm lived, and what each ability is worth: the planned differences of days of life."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    of, seeds = by_arm(rows)
    ink, soft, line, blue, grey = "#191919", "#666666", "#e4e4e0", "#257de0", "#8f8f8a"
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": line, "text.color": ink,
                         "axes.labelcolor": soft, "xtick.color": soft, "ytick.color": ink})
    ref = np.mean([of["blind, no harm"][s]["main"] for s in seeds])

    def drawn(marks, height, name, label, number, zero):
        """`marks`: from top to bottom, a heading or (label, mean, low, high, whether in blue)."""
        fig, ax = plt.subplots(figsize=(6.4, height))
        for y, mark in zip(range(len(marks) - 1, -1, -1), marks):
            if isinstance(mark, str):
                ax.annotate(mark, (0, y), xycoords=("axes fraction", "data"), xytext=(-6, 0), textcoords="offset points",
                            ha="right", va="center", fontsize=8, color=soft)
                continue
            colour = blue if mark[4] else grey
            ax.plot(mark[2:4], [y, y], color=colour, linewidth=2, solid_capstyle="round")
            ax.plot([mark[1]], [y], "o", color=colour, markersize=8, markeredgecolor="white", markeredgewidth=1)
            ax.annotate(number % mark[1], (mark[3], y), xytext=(8, 0), textcoords="offset points", va="center",
                        bbox={"facecolor": "white", "edgecolor": "none", "pad": 1})
        ax.set(yticks=[len(marks) - 1 - k for k, m in enumerate(marks) if not isinstance(m, str)],
               yticklabels=[m[0] for m in marks if not isinstance(m, str)], xlabel=label, ylim=(-0.6, len(marks) - 0.4))
        if zero:
            ax.axvline(0, color=ink, linewidth=0.8, zorder=1.5)
        ax.margins(x=0.12)
        ax.grid(axis="x", color=line, linewidth=0.8)
        ax.set_axisbelow(True)
        for side in ("top", "right", "left"):
            ax.spines[side].set_visible(False)
        ax.tick_params(length=0)
        fig.savefig(folder / name, dpi=220, bbox_inches="tight", pad_inches=0.04)
        plt.close(fig)

    arms = []
    for n in of:
        if "no harm" not in n:
            v = [100 * of[n][s]["main"] / ref for s in seeds]
            arms.append((n, float(np.mean(v)), *interval(v), n == "whole"))
    drawn(sorted(arms, key=lambda m: -m[1]), 3.0, "evolve7_arms.png",
          "days of life, of a hive that is never harmed (%)", "%.0f %%", zero=False)
    worth = []
    for family, heading in (("main", "main tests"), ("second", "second tests")):
        worth.append(heading)
        for t in tests:
            if t["family"] == family and t["name"] != IN_FOG:
                worth.append((WORTH[t["name"]], *(100 * v / ref for v in (t["mean"], *t["interval"])), family == "main"))
    drawn(worth, 3.6, "evolve7_worth.png", "more days of life, in % of a hive that is never harmed", "%+.1f %%", zero=True)


def main():
    study = HERE.parent / "data" / "evolve7" / "study"
    rows = [json.loads(line) for line in (study / "runs.jsonl").read_text(encoding="utf-8").splitlines()]
    tests = planned(rows)
    print("| | mean difference (95 of 100) | median | better, worse | p | p, corrected |\n|---|---|---|---|---|---|")
    for t in tests:
        number = "%+.0f (%+.0f to %+.0f) | %+.0f" if t["name"] != IN_FOG else "%+.2f (%+.2f to %+.2f) | %+.2f"
        print("| %s | %s | %d, %d | %.2g | %.2g |" % (
            t["name"], number % (t["mean"], *t["interval"], t["median"]), t["better"], t["worse"], t["p"], t["p_holm"]))
    print("\n" + table(rows) + "\n\n" + told(rows))
    (study / "results.json").write_text(json.dumps({"tests": tests}, indent=1) + "\n", encoding="utf-8")
    figures(rows, tests, HERE / "img")
    return 0


if __name__ == "__main__":
    sys.exit(main())
