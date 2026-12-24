#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The analysis of the study of part D of evolve-7: its planned tests, tables and figures, from the rows of the runs.

What is tested was fixed before the first run and stands in docs/MIRRORS.md. Whatever else the tables show is description.

Usage: python3 docs/make_mirrors.py       # reads data/evolve7/mirrors/study/runs.jsonl; prints the tables in Markdown, writes
                                          # results.json beside it and docs/img/mirrors_*.png (needs matplotlib)
"""
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from make_evolve6 import holm                             # noqa: E402
from make_evolve7 import compared                         # noqa: E402
from pilot_mirrors import SHARED, USUAL, by_arm, name_of, table, table_shared          # noqa: E402
from run_mirrors import SOME_SHARE, todo                  # noqa: E402

# family, arm, arm, in hives that share a lie or not
PLANNED = (("main", "company", "whole", False), ("main", "company-alone", "whole", False), ("main", "company", "whole", True),
           ("second", "mirrored", "whole", False), ("second", "advised", "whole", False),
           ("second", "mirrored-alone", "blind", False), ("second", "advised-alone", "blind", False),
           ("second", "compared-alone", "remembered-alone", False), ("second", "company", "astray", False),
           ("second", "company", "told", False), ("second", "mirrored", "whole", True), ("second", "advised", "whole", True))
WORTH = {"company - whole": "all they say, beside its own doubt", "company-alone - whole": "all they say, instead of its own doubt",
         "company - whole, all share a lie": "all they say, where all share a lie", "mirrored - whole": "the mirrors, beside its own doubt",
         "advised - whole": "advice, beside its own doubt", "mirrored-alone - blind": "the mirrors alone",
         "advised-alone - blind": "advice alone", "compared-alone - remembered-alone": "to be compared, not remembered",
         "company - astray": "that it reaches the right one", "company - told": "to be spoken to, not told what was done",
         "mirrored - whole, all share a lie": "the mirrors, where all share a lie",
         "advised - whole, all share a lie": "advice, where all share a lie"}


def complete(rows):
    """Every run that was planned, and none besides."""
    have, wanted = {((r["arm"], r["harm"], r["shared"]), r["seed"]) for r in rows}, set(todo())
    if have != wanted:
        raise SystemExit("%d planned runs are missing, %d were not planned" % (len(wanted - have), len(have - wanted)))


def world(rows, shared):
    """The rows of the usual world, or of the hives in which all share a lie: by arm and hive, none missing."""
    of, wanted = by_arm(rows, float(shared)), SHARED if shared else USUAL
    seeds = sorted({r["seed"] for r in rows if (r["shared"] > 0) == shared})
    for arm, harm, _ in wanted:
        name = name_of({"arm": arm, "harm": harm})
        if set(of.get(name, ())) != set(seeds):
            raise SystemExit("%s is missing in %d hives" % (name, len(set(seeds) - set(of.get(name, ())))))
    return of, seeds, "early" if shared else "main"


def planned(rows):
    """The twelve planned tests, each with Holm's correction within its family."""
    out = []
    for family, a, b, shared in PLANNED:
        of, seeds, number = world(rows, shared)
        out.append({"family": family, "name": "%s - %s%s" % (a, b, ", all share a lie" if shared else ""),
                    **compared([of[a][s][number] for s in seeds], [of[b][s][number] for s in seeds])})
    for family in ("main", "second"):
        mine = [t for t in out if t["family"] == family]
        for t, p in zip(mine, holm([t["p"] for t in mine])):
            t["p_holm"] = p
    return out


def references(rows):
    """What a per cent is of: a hive that is never harmed, and *whole* where all share the lie."""
    usual, shared = world(rows, False)[0], world(rows, True)[0]
    return (float(np.mean([r["main"] for r in usual["blind, no harm"].values()])),
            float(np.mean([r["early"] for r in shared["whole"].values()])))


def told(rows):
    """Beyond the tests: hives in which only some of the founders hold the lie."""
    out = ["| founders who hold the lie | arm | days of life, 1-60 | 1-400 | hives alive on day 400 | in hives still alive, who hold a "
           "lie on day 50 |", "|" + "---|" * 6]
    for share in (0.0, *sorted({s for _, _, s in SOME_SHARE}), 1.0):
        for arm in ("whole", "company-alone"):
            some = list(by_arm(rows, share).get(arm, {}).values()) if share else []
            if some:
                lied = [r["lied"]["50"] for r in some if "50" in r["lied"]]
                out.append("| %.0f %% | %s | %.0f | %.0f | %d of %d | %s |" % (
                    100 * share, arm, *(np.mean([r[k] for r in some]) for k in ("early", "whole_run")),
                    sum(r["alive"] > 0 for r in some), len(some),
                    "%.0f %%" % (100 * np.mean(lied)) if lied else ""))
    return "\n".join(out)


def figures(rows, tests, folder):
    """What others' words are worth, and how many live, day by day, in hives that share a lie."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    ink, soft, line, blue, grey = "#191919", "#666666", "#e4e4e0", "#257de0", "#8f8f8a"
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": line, "text.color": ink,
                         "axes.labelcolor": soft, "xtick.color": soft, "ytick.color": ink})

    def clean(ax):
        ax.set_axisbelow(True)
        for side in ("top", "right", "left"):
            ax.spines[side].set_visible(False)
        ax.tick_params(length=0)
    refs, marks = references(rows), []
    for family, heading in (("main", "main tests"), ("second", "second tests")):
        marks.append(heading)
        for t in tests:
            if t["family"] == family:
                ref = refs[t["name"].endswith("share a lie")]
                marks.append((WORTH[t["name"]], *(100 * v / ref for v in (t["mean"], *t["interval"])), family == "main"))
    fig, ax = plt.subplots(figsize=(6.4, 4.4))
    for y, mark in zip(range(len(marks) - 1, -1, -1), marks):
        if isinstance(mark, str):
            ax.annotate(mark, (0, y), xycoords=("axes fraction", "data"), xytext=(-6, 0), textcoords="offset points", ha="right",
                        va="center", fontsize=8, color=soft)
            continue
        colour = blue if mark[4] else grey
        ax.plot(mark[2:4], [y, y], color=colour, linewidth=2, solid_capstyle="round")
        ax.plot([mark[1]], [y], "o", color=colour, markersize=8, markeredgecolor="white", markeredgewidth=1)
        ax.annotate("%+.1f %%" % mark[1], (mark[3], y), xytext=(8, 0), textcoords="offset points", va="center",
                    bbox={"facecolor": "white", "edgecolor": "none", "pad": 1})
    ax.set(yticks=[len(marks) - 1 - k for k, m in enumerate(marks) if not isinstance(m, str)],
           yticklabels=[m[0] for m in marks if not isinstance(m, str)], ylim=(-0.6, len(marks) - 0.4), xlabel="more days of life (%)")
    ax.axvline(0, color=ink, linewidth=0.8, zorder=1.5)
    ax.margins(x=0.12)
    ax.grid(axis="x", color=line, linewidth=0.8)
    clean(ax)
    fig.savefig(folder / "mirrors_worth.png", dpi=220, bbox_inches="tight", pad_inches=0.04)
    plt.close(fig)

    of, seeds, _ = world(rows, True)
    days = list(range(20, 401, 20))
    fig, ax = plt.subplots(figsize=(6.4, 2.9))
    for arm, colour, said in (("whole", blue, "its own doubt"), ("company", "#eb6834", "its own doubt, and the others speak"),
                              ("company-alone", ink, "only the others speak"), ("blind", grey, "nobody doubts, nobody speaks")):
        alive = [np.mean([of[arm][s]["alive_on"].get(str(d), 0) for s in seeds]) for d in days]
        ax.plot([0] + days, [12] + alive, color=colour, linewidth=2, label=said, linestyle="--" if arm == "blind" else "-")
    ax.set(xlabel="day", ylabel="beings alive, on average", xlim=(0, 400), ylim=(0, None))
    ax.grid(axis="y", color=line, linewidth=0.8)
    clean(ax)
    ax.legend(frameon=False, fontsize=8.5, loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=2)
    fig.savefig(folder / "mirrors_shared.png", dpi=220, bbox_inches="tight", pad_inches=0.04)
    plt.close(fig)


def main():
    study = HERE.parent / "data" / "evolve7" / "mirrors" / "study"
    rows = [json.loads(line) for line in (study / "runs.jsonl").read_text(encoding="utf-8").splitlines()]
    complete(rows)
    tests, refs = planned(rows), references(rows)
    print("| | mean difference (95 of 100) | per cent | median | better, worse | p | p, corrected |\n|" + "---|" * 7)
    for t in tests:
        print("| %s | %+.0f (%+.0f to %+.0f) | %+.1f | %+.0f | %d, %d | %.2g | %.2g |" % (
            t["name"], t["mean"], *t["interval"], 100 * t["mean"] / refs[t["name"].endswith("share a lie")], t["median"], t["better"],
            t["worse"], t["p"], t["p_holm"]))
    print("\n" + table(rows) + "\n\n" + table_shared(rows) + "\n\n" + told(rows))
    (study / "results.json").write_text(json.dumps({"tests": tests, "a hundred per cent": refs}, indent=1) + "\n", encoding="utf-8")
    figures(rows, tests, HERE / "img")
    return 0


if __name__ == "__main__":
    sys.exit(main())
