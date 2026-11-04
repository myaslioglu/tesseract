#!/usr/bin/env python3
"""Rebuild the paper's figures from data/, and the neural-world numbers of version 1.

    python3 paper/make_figure.py

Fig. 1  paper/fig_arms.pdf     version 1: data/neural/<arm>-s<seed>.jsonl (and .arch.jsonl)
Fig. 2  paper/fig_hops.pdf     version 2, one run: data/evolve2/evolve-s8.jsonl
Fig. 3  paper/fig_evolve3.pdf  version 2, twenty seeds per arm: data/evolve3/ (the energy
                               rule's seeds 7 to 11 are the evolve-2 runs in data/evolve2/)

The numbers of the paper's version-2 sections come from docs/make_evolve2.py and
docs/make_evolve3.py.
"""
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "neural"
SEEDS = [7, 8, 9, 10, 11]
ARMS = {"evolve": ("#1f4e9c", "-", "evolve"),
        "drift": ("#c0782f", "--", "drift (random survival)"),
        "train": ("#3b8a5a", ":", "train (one brain, no evolution)")}
PDF = {"metadata": {"CreationDate": None}}             # same data, same bytes


def jsonl(path):
    return [json.loads(line) for line in open(path)]


curves = {}
for arm in ARMS:
    runs = [jsonl(DATA / ("%s-s%d.jsonl" % (arm, s))) for s in SEEDS]
    shapes = [jsonl(DATA / ("%s-s%d.arch.jsonl" % (arm, s))) for s in SEEDS]
    acc = np.array([[r["mean_acc"] for r in rows] for rows in runs])
    curves[arm] = acc
    first = [next(g for g, a in enumerate(row) if a >= 0.95) for row in acc]
    print("== %s, seeds %s" % (arm, SEEDS))
    print("  first generation at >= 0.95: %s (mean %.1f)" % (first, np.mean(first)))
    print("  generation 3: %.2f +- %.2f" % (acc[:, 3].mean(), acc[:, 3].std(ddof=1)))
    print("  hunts per run: %s" % [sum(r["hunts"] for r in rows) for rows in runs])
    print("  organisms with 3 layers per run: %s" % [sum(o["layers"] == 3 for o in sh) for sh in shapes])
    print("  organisms with 1 layer per run:  %s" % [sum(o["layers"] == 1 for o in sh) for sh in shapes])

import matplotlib                                     # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt                       # noqa: E402

plt.rcParams.update({"font.family": "serif", "font.size": 8, "axes.linewidth": 0.6,
                     "xtick.major.width": 0.6, "ytick.major.width": 0.6, "pdf.fonttype": 42})

# Fig. 1: version 1, the one-hop task, three arms
fig, ax = plt.subplots(figsize=(3.3, 1.75))
for arm, (color, ls, label) in ARMS.items():
    a = curves[arm]
    g = np.arange(a.shape[1])
    m, sd = a.mean(0), a.std(0, ddof=1)
    ax.fill_between(g, np.clip(m - sd, 0, 1), np.clip(m + sd, 0, 1), color=color, alpha=0.15, lw=0)
    ax.plot(g, m, ls, color=color, lw=1.3, label=label)
ax.axhline(1 / 7, color="0.5", lw=0.6, ls="-.")
ax.text(10.9, 1 / 7 + 0.025, "one-layer ceiling (1/7)", ha="right", fontsize=6.5, color="0.4")
ax.set_xlabel("generation (800 SGD steps each)")
ax.set_ylabel("held-out accuracy")
ax.set_ylim(0, 1.04)
ax.set_xlim(0, 11)
ax.set_xticks(range(0, 12, 2))
ax.spines[["top", "right"]].set_visible(False)
ax.legend(frameon=False, fontsize=6.5, loc="center right", bbox_to_anchor=(1.0, 0.52))
fig.tight_layout(pad=0.2)
fig.savefig(ROOT / "paper" / "fig_arms.pdf", bbox_inches="tight", pad_inches=0.02, **PDF)
fig.savefig(ROOT / "docs" / "img" / "arms.png", dpi=220, bbox_inches="tight", pad_inches=0.04)
plt.close(fig)
print("wrote paper/fig_arms.pdf and docs/img/arms.png")

# Fig. 2: version 2, one evolving population (evolve-2, seed 8) generation by generation
r = jsonl(ROOT / "data" / "evolve2" / "evolve-s8.jsonl")
G = len(r)
g = np.arange(G)
hops = [rec["hops"] for rec in r]
eras = [t for t in range(1, G) if hops[t] != hops[t - 1]]
fig, (ax, bx) = plt.subplots(2, 1, figsize=(3.3, 2.7), sharex=True, gridspec_kw={"height_ratios": [1.2, 1]})
for k, (color, ls, label) in enumerate((("#9aa7b8", ":", "1-hop questions"), ("#c0782f", "--", "2-hop questions"),
                                        ("#1f4e9c", "-", "3-hop questions"))):
    ax.plot(g, [rec["acc_by_hop"][k] for rec in r], ls, color=color, lw=1.3, label=label)
for s, e in zip([0] + eras, eras + [G]):
    ax.text((s + e - 1) / 2, 1.08, "%d hop%s" % (hops[s], "" if hops[s] == 1 else "s"),
            ha="center", fontsize=6.5, color="0.35")
shades = {1: "#e8e1d4", 2: "#c9d3e3", 3: "#8ea6cc", 4: "#4f6fa8", 5: "#26407a", 6: "#111f40"}
bottom = np.zeros(G)
for L, color in shades.items():
    n = np.array([rec["layer_hist"].get(str(L), 0) / rec["pop"] for rec in r])
    if n.any():
        bx.bar(g, n, bottom=bottom, color=color, width=0.9, label="%d layer%s" % (L, "" if L == 1 else "s"))
        bottom += n
for axis in (ax, bx):
    for e in eras:
        axis.axvline(e - 0.5, color="0.55", lw=0.6, ls=":")
    axis.spines[["top", "right"]].set_visible(False)
ax.set_ylim(0, 1.14)
ax.set_ylabel("accuracy")
ax.legend(frameon=False, fontsize=6.5, loc="center right", bbox_to_anchor=(1.02, 0.55), handlelength=1.8)
bx.set_ylim(0, 1)
bx.set_ylabel("share of brains")
bx.set_xlabel("generation")
bx.set_xlim(-0.5, G - 0.5)
bx.legend(frameon=False, fontsize=6.5, ncol=5, loc="upper center", bbox_to_anchor=(0.45, -0.36),
          handlelength=0.9, handletextpad=0.35, columnspacing=0.8)
fig.tight_layout(pad=0.2, h_pad=0.4)
fig.savefig(ROOT / "paper" / "fig_hops.pdf", bbox_inches="tight", pad_inches=0.02, **PDF)
plt.close(fig)
print("wrote paper/fig_hops.pdf")

# Fig. 3: version 2, five arms, twenty seeds each (evolve-3)
E3, E2 = ROOT / "data" / "evolve3", ROOT / "data" / "evolve2"
SEEDS3 = range(7, 27)
ARMS3 = {"evolve": ("#1f4e9c", "-", "evolve, survival ranks score"),
         "evolveE": ("#7a8fb8", "--", "evolve, survival ranks energy"),
         "drift": ("#c0782f", "--", "drift (random survival)"),
         "train2": ("#3b8a5a", ":", "one brain, 2 layers"),
         "train4": ("#8a3b7a", "-.", "one brain, 4 layers")}
G = 30


def run3(arm, s):
    p = E3 / ("%s-s%d.jsonl" % (arm, s))
    if not p.exists() and arm == "evolveE":
        p = E2 / ("evolve-s%d.jsonl" % s)
    return jsonl(p)


runs3 = {arm: [run3(arm, s) for s in SEEDS3] for arm in ARMS3}
hops = [rec["hops"] for rec in runs3["train2"][0][:G]]
starts = [t for t in range(G) if t == 0 or hops[t] != hops[t - 1]]
fig, (ax, bx) = plt.subplots(1, 2, figsize=(7.0, 2.05), gridspec_kw={"width_ratios": [1.35, 1]})
g = np.arange(G)
for arm, (color, ls, label) in ARMS3.items():
    for axis, key in ((ax, "mean_acc"), (bx, "mean_layers")):
        dead = 0.0 if key == "mean_acc" else np.nan    # died out: no brain answers, and no depth
        a = np.array([[rr[t][key] if t < len(rr) else dead for t in range(G)] for rr in runs3[arm]], dtype=float)
        axis.plot(g, np.nanmean(a, 0), ls, color=color, lw=1.3, label=label)
for axis in (ax, bx):
    for s in starts[1:]:
        axis.axvline(s - 0.5, color="0.55", lw=0.6, ls=":")
    axis.spines[["top", "right"]].set_visible(False)
    axis.set_xlim(0, G - 1)
    axis.set_xlabel("generation (800 SGD steps each)")
for s, e in zip(starts, starts[1:] + [G]):
    ax.text(max((s + e - 1) / 2, 1.3), 1.07, "%d hop%s" % (hops[s], "" if hops[s] == 1 else "s"),
            ha="center", fontsize=6.5, color="0.35")
ax.set_ylim(0, 1.12)
ax.set_ylabel("mean accuracy, this era")
bx.set_ylabel("mean layers")
bx.set_ylim(1.5, 5.0)
fig.tight_layout(pad=0.2, w_pad=1.6)
handles, labels = ax.get_legend_handles_labels()
fig.legend(handles, labels, frameon=False, fontsize=6.5, ncol=5, loc="upper center",
           bbox_to_anchor=(0.5, 0.02), handlelength=2.2, columnspacing=1.4)
fig.savefig(ROOT / "paper" / "fig_evolve3.pdf", bbox_inches="tight", pad_inches=0.02, **PDF)
plt.close(fig)
print("wrote paper/fig_evolve3.pdf")
