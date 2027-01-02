#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The analysis of the study of evolve-6: its planned tests, its tables and its figures, from the rows of the runs.

What is tested was fixed before the first run and stands in docs/EVOLVE6.md. Whatever else the tables show is
description.

Usage: python3 docs/make_evolve6.py       # reads data/evolve6/study/runs.jsonl; prints the tables in Markdown, writes
                                          # data/evolve6/study/results.json and docs/img/evolve6_*.png
"""
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
KINDS = {"guard": "where guarding shelters", "study": "where studying shelters"}
PLANNED = (("main", "whole", "instinct", "study"), ("main", "whole", "instinct", "guard"),
           ("second", "whole", "alone", None), ("second", "whole", "deaf", None), ("second", "knowing", "instinct", "study"),
           ("second", "whole", "knowing", "study"), ("second", "careless", "instinct", "study"), ("second", "whole", "fixed", None),
           ("second", "told", "fixed", None))


def signed_rank(differences):
    """Wilcoxon's signed-rank test, two-sided and exact: how often signs drawn by lot would lie as far to one side.

    Differences of nothing are left out; equal ones share their ranks.
    """
    d = np.array([v for v in differences if v != 0], dtype=float)
    if not len(d):
        return 1.0
    size = np.abs(d)
    twice = np.array([2 * (size < v).sum() + (size == v).sum() + 1 for v in size])           # twice the rank: a whole number
    ways = np.zeros(int(twice.sum()) + 1)
    ways[0] = 1.0
    for rank in twice:                                                                        # the chance of every sum of positive ranks
        moved = np.zeros_like(ways)
        moved[rank:] = ways[:len(ways) - rank]
        ways = (ways + moved) / 2
    middle, seen = twice.sum() / 2, twice[d > 0].sum()
    far = np.abs(np.arange(len(ways)) - middle) >= abs(seen - middle) - 1e-9
    return float(min(1.0, ways[far].sum()))


def holm(ps):
    """Holm's correction: each p-value as it stands among the others of its family."""
    out, largest = [0.0] * len(ps), 0.0
    for place, i in enumerate(sorted(range(len(ps)), key=lambda i: ps[i])):
        largest = max(largest, (len(ps) - place) * ps[i])
        out[i] = float(min(1.0, largest))
    return out


def interval(differences, draws=20_000):
    """Where the mean lies 95 times in 100 when the hives are drawn again (bootstrap, one fixed seed)."""
    d = np.array(differences, dtype=float)
    means = d[np.random.default_rng(6).integers(0, len(d), (draws, len(d)))].mean(axis=1)
    return [float(v) for v in np.percentile(means, [2.5, 97.5])]


def compare(by, a, b, seeds, key="main"):
    d = [by[a, s][key] - by[b, s][key] for s in seeds]
    return {"hives": len(d), "mean": float(np.mean(d)), "sd": float(np.std(d, ddof=1)), "median": float(np.median(d)),
            "interval": interval(d), "better": sum(v > 0 for v in d), "worse": sum(v < 0 for v in d), "p": signed_rank(d)}


def planned(rows):
    """The nine planned tests, each with Holm's correction within its family."""
    by = {(r["arm"], r["seed"]): r for r in rows}
    seeds = {kind: sorted({r["seed"] for r in rows if r["shelter"] == kind}) for kind in KINDS}
    every = sorted(sum(seeds.values(), []))
    out = []
    for family, a, b, kind in PLANNED:
        name = "%s - %s%s" % (a, b, ", " + KINDS[kind] if kind else "")
        out.append({"family": family, "name": name, **compare(by, a, b, seeds[kind] if kind else every)})
    for family in ("main", "second"):
        mine = [t for t in out if t["family"] == family]
        for t, p in zip(mine, holm([t["p"] for t in mine])):
            t["p_holm"] = p
    return out


# ------------------------------------------------------------------ what is told without a test
def tables(rows):
    arms = list(dict.fromkeys(r["arm"] for r in rows))
    of = {(a, k): [r for r in rows if r["arm"] == a and r["shelter"] == k] for a in arms for k in KINDS}

    def mean(some, get):
        got = [v for v in map(get, some) if v is not None]
        return float(np.mean(got)) if got else float("nan")
    called = {"rota": "rota of whole"}
    out = ["| arm | main number, mean (least to most) | %s | %s | alive at the end |" % tuple(KINDS.values()), "|---|---|---|---|---|"]
    order = sorted(arms, key=lambda a: -mean(of[a, "guard"] + of[a, "study"], lambda r: r["main"]))
    for a in order:
        some = of[a, "guard"] + of[a, "study"]
        out.append("| %s | %.0f (%d-%d) | %.0f | %.0f | %d of %d |" % (
            called.get(a, a), mean(some, lambda r: r["main"]), min(r["main"] for r in some), max(r["main"] for r in some),
            *(mean(of[a, k], lambda r: r["main"]) for k in KINDS), sum(r["alive"] > 0 for r in some), len(some)))
    out += ["", "| arm | died of old age | killed by storms | starved | attacks that got through | choices by judgement |", "|---|---|---|---|---|---|"]
    for a in order:
        some = of[a, "guard"] + of[a, "study"]
        died = {c: sum(r["deaths"].get(c, 0) for r in some) for c in ("old age", "killed", "starved")}
        out.append("| %s | %s | %.0f %% | %.0f %% |" % (
            called.get(a, a), " | ".join("%.0f %%" % (100 * n / max(1, sum(died.values()))) for n in died.values()),
            100 * sum(r["breaches"] for r in some) / max(1, sum(r["attacks"] for r in some)),
            100 * mean(some, lambda r: r["by"].get("judgement", 0.0))))
    out += ["", "| sheltered while an alarm stands | " + " | ".join("%s: first third, last third; young, older" % v for v in KINDS.values()) + " |",
            "|---|---|---|"]
    for a in order:
        out.append("| %s | " % called.get(a, a) + " | ".join("%s, %s; %s, %s" % tuple(
            ("%.2f" % v) if v == v else "-" for v in (mean(of[a, k], lambda r, key=key, i=i: r[key][i])
                                                       for key in ("sheltered", "early_and_late") for i in (0, 1))) for k in KINDS) + " |")
    return "\n".join(out)


def tell(tests):
    out = ["| | hives | mean difference (95 of 100) | better, worse | p | p, corrected |", "|---|---|---|---|---|---|"]
    for t in tests:
        out.append("| %s | %d | %+.0f (%+.0f to %+.0f) | %d, %d | %.2g | %.2g |" % (
            t["name"], t["hives"], t["mean"], *t["interval"], t["better"], t["worse"], t["p"], t["p_holm"]))
    return "\n".join(out)


def figures(rows, folder):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.family": "serif", "font.size": 9, "axes.linewidth": 0.6, "axes.spines.top": False, "axes.spines.right": False})
    by = {(r["arm"], r["seed"]): r for r in rows}
    ink, colours = "#333333", {"whole": "#257de0", "alone": "#00a37f", "instinct": "#8a8a85", "knowing": "#e0651f"}
    fig, axes = plt.subplots(1, 2, figsize=(7.0, 2.9), sharey=True, gridspec_kw={"wspace": 0.08})
    for ax, kind in zip(axes, ("study", "guard")):
        d = sorted(by["whole", s]["main"] - by["instinct", s]["main"] for s in {r["seed"] for r in rows if r["shelter"] == kind})
        ax.bar(range(len(d)), d, width=0.8, color=[colours["whole"] if v > 0 else colours["instinct"] for v in d])
        low, high = interval(d)
        ax.axhline(0, color=ink, linewidth=0.6)
        ax.axhspan(low, high, color=colours["whole"], alpha=0.12, linewidth=0, zorder=0)
        ax.axhline(np.mean(d), color=colours["whole"], linewidth=1.2)
        ax.set_title(KINDS[kind], fontsize=9)
        ax.set_xticks([])
        ax.set_xlabel("%d hives, in order" % len(d))
    axes[0].set_ylabel("days of life, whole less instinct")
    fig.savefig(folder / "evolve6_whole_instinct.png", dpi=220, bbox_inches="tight", pad_inches=0.04)
    plt.close(fig)
    fig, axes = plt.subplots(1, 2, figsize=(7.0, 2.7), sharey=True, gridspec_kw={"wspace": 0.08})
    for ax, kind in zip(axes, ("study", "guard")):
        ends, drawn = [], {}
        for arm, colour in colours.items():
            same = json.dumps([r["main"] for r in rows if r["arm"] == arm and r["shelter"] == kind])
            if same in drawn:                                               # where guarding shelters, knowing is instinct
                drawn[same][1] += ", " + arm
                continue
            parts = np.array([[np.nan if v is None else v for v in r["sheltered_by_part"]] for r in rows if r["arm"] == arm and r["shelter"] == kind], dtype=float)
            x, y = 25 + 50 * np.arange(parts.shape[1]), np.nanmean(parts, axis=0)
            ax.plot(x, y, color=colour, linewidth=2, marker="o", markersize=4)
            ends.append([y[-1], arm])
            drawn[same] = ends[-1]
        ends.sort()
        for i in range(1, len(ends)):                                       # names beside the lines, never on each other
            ends[i][0] = max(ends[i][0], ends[i - 1][0] + 0.07)
        for y, arm in ends:
            ax.annotate(arm, (380, y), xytext=(6, 0), textcoords="offset points", va="center", fontsize=8, color=ink)
        ax.set(title=KINDS[kind], xlabel="day", xlim=(0, 535), ylim=(0, 1), xticks=(0, 100, 200, 300, 400))
        ax.title.set_fontsize(9)
    axes[0].set_ylabel("sheltered while an alarm stands")
    fig.savefig(folder / "evolve6_shelter.png", dpi=220, bbox_inches="tight", pad_inches=0.04)
    plt.close(fig)


def main():
    study = HERE.parent / "data" / "evolve6" / "study"
    rows = [json.loads(line) for line in (study / "runs.jsonl").read_text(encoding="utf-8").splitlines()]
    runs = {(r["arm"], r["seed"]) for r in rows}
    if len(runs) != len(rows) or len(runs) != len({a for a, _ in runs}) * len({s for _, s in runs}):
        raise SystemExit("some run is missing or there twice: %d rows" % len(rows))
    tests = planned(rows)
    by = {(r["arm"], r["seed"]): r for r in rows}
    mixture = compare(by, "whole", "instinct", sorted({r["seed"] for r in rows}))
    print(tell(tests) + "\n\nOver all hives, whole - instinct (no test): %+.0f (%+.0f to %+.0f), better in %d, worse in %d\n" % (
        mixture["mean"], *mixture["interval"], mixture["better"], mixture["worse"]))
    print(tables(rows))
    (study / "results.json").write_text(json.dumps({"tests": tests, "mixture": mixture}, indent=1) + "\n", encoding="utf-8")
    figures(rows, HERE / "img")
    return 0


if __name__ == "__main__":
    sys.exit(main())
