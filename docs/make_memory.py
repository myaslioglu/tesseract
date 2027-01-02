#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The analysis of the study of evolve-8: its planned tests, tables and figures, from the rows of the runs.

What is tested was fixed before the first run and stands in docs/MEMORY.md. Whatever else the tables show is description.
The rows are all that it needs: the programs that made them are the core of Tesseract and are not here.

Usage: python3 docs/make_memory.py       # reads data/evolve8/study/runs.jsonl; prints the tables in Markdown, writes
                                         # results.json beside it and docs/img/memory_*.png (needs matplotlib)
"""
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from make_evolve6 import holm                             # noqa: E402
from make_evolve7 import compared                         # noqa: E402

ARMS = ("forgets", "descent", "told", "tellers", "written", "both", "weighed", "knowing")
WORLDS = {False: "The world stays as it is", True: "The world changes before the third hunger"}
# Of each hive: its days from the second hunger to the end, where the world stays as it is; where it changes, those in the sixty
# days from the beginning of the third hunger, and those from then to the end.
OF = {"": (False, "from_second"), "it changes": (True, "third"), "after the change": (True, "from_third")}
PLANNED = (("main", "told", "descent", ""), ("main", "written", "told", ""), ("main", "written", "told", "it changes"),
           ("second", "tellers", "descent", ""), ("second", "tellers", "told", ""), ("second", "descent", "forgets", ""),
           ("second", "both", "written", ""), ("second", "weighed", "written", ""), ("second", "knowing", "written", ""),
           ("second", "written", "forgets", "it changes"), ("second", "weighed", "written", "after the change"),
           ("second", "written", "told", "after the change"))
WORTH = {"told - descent": "stories, beside what birth hands on", "written - told": "a book, not stories",
         "written - told, it changes": "a book, not stories, when it is out of date",
         "tellers - descent": "storytellers, beside what birth hands on", "tellers - told": "a few who teach, not all who chat",
         "descent - forgets": "what birth hands on", "both - written": "stories, beside a book",
         "weighed - written": "to trust old pages less, where they are right", "knowing - written": "to be told what helps, not to read it",
         "written - forgets, it changes": "a book out of date, not no memory",
         "weighed - written, after the change": "to trust old pages less, after the change",
         "written - told, after the change": "a book, not stories, from the change to the end"}


def complete(rows):
    """Every run that was planned, and none besides: a hundred and fifty hives of each kind of shelter, every arm once in both worlds."""
    kinds = {r["seed"]: r["shelter"] for r in rows}
    if sorted(kinds.values()) != ["guard"] * 150 + ["study"] * 150:
        raise SystemExit("there are %d hives, 150 of each kind were planned" % len(kinds))
    have, wanted = [(r["arm"], r["changes"], r["seed"]) for r in rows], {(arm, changes, seed) for arm in ARMS for changes in WORLDS for seed in kinds}
    if set(have) != wanted or len(have) != len(wanted):
        raise SystemExit("%d planned runs are missing, %d rows are not of the plan" % (len(wanted - set(have)), len(have) - len(wanted & set(have))))


def by_arm(rows, changes):
    """Arm by arm the rows of one of the two worlds, each by its hive."""
    of = {}
    for r in (r for r in rows if r["changes"] == changes):
        of.setdefault(r["arm"], {})[r["seed"]] = r
    return of


def met(some, k):
    """What is told of hunger `k` in those of these hives in which somebody was there when it began."""
    return [h for r in some for h in r["hungers"][k:k + 1] if "there" in h]


def per_cent(part, whole):
    return "%.0f %%" % (100 * part / whole) if whole else ""


def worlds(rows):
    """The rows of both worlds, by arm and hive, none missing."""
    of, seeds = {changes: by_arm(rows, changes) for changes in WORLDS}, sorted({r["seed"] for r in rows})
    for changes in WORLDS:
        for arm in ARMS:
            if set(of[changes].get(arm, ())) != set(seeds):
                raise SystemExit("%s is missing in %d hives" % (arm, len(set(seeds) - set(of[changes].get(arm, ())))))
    return of, seeds


def planned(rows):
    """The twelve planned tests, each with Holm's correction within its family."""
    of, seeds = worlds(rows)
    out = []
    for family, a, b, what in PLANNED:
        changes, number = OF[what]
        days = [[of[changes][arm][s][number] for s in seeds] for arm in (a, b)]
        out.append({"family": family, "name": "%s - %s%s" % (a, b, ", " + what if what else ""), "of": what, **compared(*days)})
    for family in ("main", "second"):
        mine = [t for t in out if t["family"] == family]
        for t, p in zip(mine, holm([t["p"] for t in mine])):
            t["p_holm"] = p
    return out


def references(rows):
    """What a per cent is of: the days that hives which forget live over the same time, in the same world."""
    of, _ = worlds(rows)
    return {number: float(np.mean([r[number] for r in of[changes]["forgets"].values()])) for changes, number in OF.values()}


def days_and_knowing(rows, changes, number):
    """One world, every arm in one line: the days lived, and how many of all its beings could have said on the first red evening what helps;
    in brackets by how many mouths the story had come, over those who held one."""
    of = by_arm(rows, changes)
    hundred = np.mean([r[number] for r in of["forgets"].values()])
    heads = ("arm", "days of life", "of forgets", "alive at the end", "knew what helps, 2nd (mouths)", "3rd", "4th", "right lesson from the first")
    lines = ["| %s |" % " | ".join(heads), "|" + "---|" * len(heads)]
    for arm, some in of.items():
        R, lived = list(some.values()), np.mean([r[number] for r in some.values()])
        cells = [arm, "%.0f" % lived, "%.0f %%" % (100 * lived / hundred), "%d of %d" % (sum(bool(r["alive"]) for r in R), len(R))]
        for k in (1, 2, 3):
            H = [h for r in R for h in r["hungers"][k:k + 1]]
            beings, holders = [h["alive_at_sign"] for h in H], [h["hold"] * h["alive_at_sign"] for h in H]
            knew = per_cent(sum(h["know"] * n for h, n in zip(H, beings)), sum(beings))
            cells.append(knew + (" (%.1f)" % (sum(h["links"] * n for h, n in zip(H, holders)) / sum(holders)) if sum(holders) else ""))
        cells.append(per_cent(sum(r["hungers"][0].get("lesson") is True for r in R), len(R)))
        lines.append("| %s |" % " | ".join(cells))
    return "\n".join(lines)


def how_they_fared(rows, changes):
    """One world, hunger by hunger, over the beings of all hives that saw it begin: how far they were ready, who was alive at its end, who
    starved. The others died of old age or in storms."""
    lines = ["| arm | " + " | ".join(what + ", 1st | 2nd | 3rd | 4th" for what in ("ready", "alive at its end", "starved")) + " |", "|" + "---|" * 13]
    for arm, some in by_arm(rows, changes).items():
        over = [[h for h in met(some.values(), k) if "through" in h] for k in range(4)]
        ready, through, starved = [], [], []
        for H in over:
            there = sum(h["there"] for h in H)
            ready.append(per_cent(sum(h["ready"] * h["there"] for h in H), there))
            through.append(per_cent(sum(h["through"] for h in H), there))
            starved.append(per_cent(sum(h["died"]["starved"] for h in H), there))
        lines.append("| %s |" % " | ".join([arm] + ready + through + starved))
    return "\n".join(lines)


def told(rows):
    """Beyond the tests, in both worlds: how often a hive drew the wrong lesson from each hunger, of those in which anybody was left to
    draw one, and in how many nobody was; how many hives died out; and what the storytellers gave."""
    of, _ = worlds(rows)
    out = []
    for changes, name in WORLDS.items():
        out.append("**%s.**\n\n| arm | wrong lesson, 1st hunger | 2nd | 3rd | 4th | hives that nobody was left in, 1st to 4th | died out in all |\n|%s"
                   % (name, "---|" * 7))
        for arm, some in of[changes].items():
            R = list(some.values())
            H = [[h["lesson"] for h in met(R, k) if "lesson" in h] for k in range(4)]
            out.append("| %s | %s | %s | %d |" % (arm, " | ".join("%d of %d" % (L.count(False), len(L) - L.count(None)) for L in H),
                                                  ", ".join(str(L.count(None)) for L in H), sum(r["alive"] == 0 for r in R)))
        tell = list(of[changes]["tellers"].values())
        out.append("\nStorytellers: %.1f days a hive given to telling, %.1f heard" % tuple(
            np.mean([r[k] for r in tell]) for k in ("told_days", "listened")))
    each = {arm: [r["third"] / r["hungers"][2]["there"] for r in some.values() if met([r], 2)] for arm, some in of[True].items()}
    out.append("\nDays of life in the sixty days from the third hunger, for each being that saw it begin, mean of the hives that met it: "
               + ", ".join("%s %.1f" % (arm, np.mean(v)) for arm, v in each.items()))
    return "\n".join(out)


def figures(rows, tests, folder):
    """What each way of remembering is worth, and how many make themselves ready, hunger by hunger."""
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
        marks += [(WORTH[t["name"]], *(100 * v / refs[OF[t["of"]][1]] for v in (t["mean"], *t["interval"])), family == "main")
                  for t in tests if t["family"] == family]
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
    fig.savefig(folder / "memory_worth.png", dpi=220, bbox_inches="tight", pad_inches=0.04)
    plt.close(fig)

    of, _ = worlds(rows)
    fig, both = plt.subplots(1, 2, figsize=(6.4, 3.1), sharey=True)
    for ax, changes in zip(both, WORLDS):
        for arm, colour, style, width in (("knowing", ink, ":", 2), ("written", blue, "-", 4.5), ("weighed", "#1baf7a", "-", 1.6),
                                          ("told", "#eb6834", "-", 2), ("forgets", grey, "--", 2)):
            H = [met(list(of[changes][arm].values()), k) for k in range(4)]
            ready = [100 * sum(h["ready"] * h["there"] for h in L) / max(1, sum(h["there"] for h in L)) for L in H]
            ax.plot(range(1, 5), ready, color=colour, linewidth=width, linestyle=style, marker="o", markersize=3 + width, label=arm)
        ax.set(xticks=range(1, 5), xticklabels=("1st", "2nd", "3rd", "4th"), xlim=(0.8, 4.2), ylim=(0, 100))
        ax.set_title("the world stays" if not changes else "it changes before the 3rd", fontsize=9, loc="left")
        ax.grid(axis="y", color=line, linewidth=0.8)
        clean(ax)
    both[0].set_ylabel("had made themselves ready (%)")
    fig.supxlabel("great hunger", fontsize=9, color=soft, y=0.0)
    handles, labels = both[0].get_legend_handles_labels()
    fig.legend(handles, labels, frameon=False, fontsize=8.5, loc="lower center", bbox_to_anchor=(0.5, 0.96), ncol=5)
    fig.savefig(folder / "memory_ready.png", dpi=220, bbox_inches="tight", pad_inches=0.04)
    plt.close(fig)


def main():
    study = HERE.parent / "data" / "evolve8" / "study"
    rows = [json.loads(line) for line in (study / "runs.jsonl").read_text(encoding="utf-8").splitlines()]
    complete(rows)
    tests, refs = planned(rows), references(rows)
    print("| | mean difference (95 of 100) | per cent | median | better, worse | p | p, corrected |\n|" + "---|" * 7)
    for t in tests:
        print("| %s | %+.0f (%+.0f to %+.0f) | %+.1f | %+.0f | %d, %d | %.2g | %.2g |" % (
            t["name"], t["mean"], *t["interval"], 100 * t["mean"] / refs[OF[t["of"]][1]], t["median"], t["better"], t["worse"], t["p"],
            t["p_holm"]))
    for changes, number, days in ((False, "from_second", "from the second hunger to the end"), (True, "third", "in the sixty days"),
                                  (True, "from_third", "from the third hunger to the end")):
        print("\n**%s.** Days of life %s.\n\n%s" % (WORLDS[changes], days, days_and_knowing(rows, changes, number)))
        if number != "from_third":                                 # the same hungers
            print("\n" + how_they_fared(rows, changes))
    print("\n" + told(rows))
    (study / "results.json").write_text(json.dumps({"tests": tests, "a hundred per cent": refs}, indent=1) + "\n", encoding="utf-8")
    figures(rows, tests, HERE / "img")
    return 0


if __name__ == "__main__":
    sys.exit(main())
