#!/usr/bin/env python3
"""Rebuild the paper's two figures of the hives after evolve-6 from data/, and print the numbers that they show.

    python3 paper/make_figure_hives.py

fig_evolve8.pdf   evolve-8: how far the beings of a hive had made themselves ready when a great hunger began, hunger by hunger,
                  where the world stays and where it changes before the third: data/evolve8/study/runs.jsonl
fig_evolve10.pdf  evolve-10: what the sentence promised on each of sixteen nights brought over 600 days on the scale, and
                  whether it was proven: data/benches/evolve10-nights.json

The tests and tables of evolve-8 come from docs/make_memory.py, those of evolve-10 stand in docs/BETTER.md. Needs NumPy and Matplotlib.
"""
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
PAPER = ROOT / "paper"
PDF = {"metadata": {"CreationDate": None}}             # same data, same bytes
BLUE, ORANGE, GREEN, GREY, INK, SOFT = "#1f4e9c", "#d9622b", "#00947a", "#7d7d78", "#191919", "#666666"

# evolve-8. Ready: on how many of four of the seven red evenings a being had done what helps, from 0 to 1. Counted over the beings
# of all hives that met the hunger.
WAYS = (("written", "book", BLUE, "-", 1.6), ("weighed", "book, old pages\ncount less", BLUE, "--", 1.1),
        ("told", "stories", ORANGE, "-", 1.4), ("descent", "birth alone", GREEN, "-", 1.4), ("forgets", "nothing", GREY, ":", 1.4))
rows = [json.loads(line) for line in open(ROOT / "data" / "evolve8" / "study" / "runs.jsonl", encoding="utf-8")]


def ready(arm, changes):
    out = []
    for k in range(4):
        met = [r["hungers"][k] for r in rows if r["arm"] == arm and r["changes"] == changes and len(r["hungers"]) > k
               and "there" in r["hungers"][k]]
        out.append(100 * sum(h["ready"] * h["there"] for h in met) / sum(h["there"] for h in met))
    return out


shares = {(arm, changes): ready(arm, changes) for arm, *_ in WAYS for changes in (False, True)}
for (arm, changes), share in shares.items():
    print("evolve-8, %-7s %s: ready at the four hungers %s" % (arm, "it changes " if changes else "world stays", " ".join("%.0f" % x for x in share)))

# evolve-10. What a promise brought over 600 days, forty copies with it beside forty without, and the range that holds it 95 times in 100.
HIVES = (40016, 40017, 40019, 40020)
nights = []
for night in json.load(open(ROOT / "data" / "benches" / "evolve10-nights.json", encoding="utf-8"))["nights"]:
    mean, low, high = (100 * (np.exp(x) - 1) for x in night["600 days"]["log"])
    nights.append((HIVES.index(night["hive"]), night["night"], mean, low, high, night["proven"], night["why not"]))
    print("evolve-10, hive %d, night %d: %+.1f %% (%+.1f to %+.1f), %s" % (
        night["hive"], night["night"], mean, low, high, "proven" if night["proven"] else "not proven (%s)" % night["why not"]))

import matplotlib                                     # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt                       # noqa: E402

plt.rcParams.update({"font.family": "serif", "font.size": 7.5, "axes.linewidth": 0.6, "xtick.major.width": 0.6,
                     "ytick.major.width": 0.6, "pdf.fonttype": 42, "axes.labelcolor": INK, "text.color": INK})

fig, both = plt.subplots(1, 2, figsize=(3.3, 2.1), sharey=True)
for ax, changes in zip(both, (False, True)):
    for arm, name, color, style, width in WAYS:
        share = shares[arm, changes]
        ax.plot(range(1, 5), share, style, color=color, lw=width, marker="o", ms=3.4, mec="white", mew=0.5, label=name, clip_on=False, zorder=3)
    ax.set(xticks=range(1, 5), xticklabels=("1st", "2nd", "3rd", "4th"), xlim=(0.85, 4.15), ylim=(0, 100), yticks=range(0, 101, 25))
    ax.set_title("the world stays" if not changes else "it changes before the 3rd", fontsize=7.5, pad=5, loc="left")
    ax.grid(axis="y", color="#e7e7e7", lw=0.5)
    ax.set_axisbelow(True)
    ax.spines[["top", "right"]].set_visible(False)
for name, arm, lift in (("stories", "told", 2), ("birth alone", "descent", 1), ("book, old pages\ncount less", "weighed", -7), ("nothing", "forgets", 2),
                        ("book", "written", -2)):
    both[1].annotate(name, (4, shares[arm, True][3]), xytext=(5, lift), textcoords="offset points", fontsize=6.3, va="center", annotation_clip=False)
both[0].set_ylabel("had made themselves ready (%)")
fig.tight_layout(pad=0.2, w_pad=0.8)
fig.subplots_adjust(bottom=0.17)
fig.text(0.44, 0.015, "great hunger", ha="center", fontsize=7.5)
fig.savefig(PAPER / "fig_evolve8.pdf", bbox_inches="tight", pad_inches=0.02, **PDF)
plt.close(fig)
print("wrote paper/fig_evolve8.pdf")

fig, ax = plt.subplots(figsize=(3.3, 1.85))
ax.axhline(0, color=INK, lw=0.6, zorder=1)
for place, night, mean, low, high, passed, why in nights:
    x = night + 0.13 * (place - 1.5)
    color = BLUE if passed else GREY
    ax.plot([x, x], [low, high], color=color, lw=1.1, solid_capstyle="round", zorder=2)
    ax.plot([x], [mean], "o", ms=4.6, color=color if passed else "white", mec=color, mew=1.0, zorder=3)
ax.annotate("the same pair\nin all four hives", (2.22, 45), xytext=(8, 0), textcoords="offset points", fontsize=6.5, va="center")
ax.annotate("refused: the beings\ndied younger", (4.0, 20.8), xytext=(-6, 9), textcoords="offset points", fontsize=6.5, ha="center")
ax.plot([], [], "o", ms=4.6, color=BLUE, label="proven")
ax.plot([], [], "o", ms=4.6, color="white", mec=GREY, mew=1.0, label="not proven")
ax.legend(frameon=False, fontsize=6.5, loc="upper left", bbox_to_anchor=(-0.01, 1.03), ncol=2, columnspacing=1.0, handletextpad=0.2, borderpad=0.1)
ax.set(xticks=range(1, 5), xticklabels=["night %d" % n for n in range(1, 5)], xlim=(0.55, 4.45), ylim=(-12, 68), yticks=range(0, 61, 20))
ax.set_ylabel("more days of life (%)")
ax.grid(axis="y", color="#e7e7e7", lw=0.5)
ax.set_axisbelow(True)
ax.tick_params(axis="x", length=0)
ax.spines[["top", "right", "bottom"]].set_visible(False)
fig.tight_layout(pad=0.2)
fig.savefig(PAPER / "fig_evolve10.pdf", bbox_inches="tight", pad_inches=0.02, **PDF)
plt.close(fig)
print("wrote paper/fig_evolve10.pdf")
