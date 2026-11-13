#!/usr/bin/env python3
"""The single-brain study's analysis, as planned in docs/SINGLE_BRAIN_STUDY.md.

    python3 docs/make_single_brain.py            # the study: every run must be there
    python3 docs/make_single_brain.py --pilot    # the same code on the pilot runs; not results

data/single_brain/<arm>-s<seed>.jsonl            one record per generation
data/single_brain/<arm>-s<seed>.organisms.jsonl  the brain, every generation
New arms, seeds 7 to 26:
  train1, train3, train5, train6   one brain born with that many layers
  grow, grow1, grow4               one brain that adds a layer when it stalls (patience 2, 1, 4)
  line4, line4a                    one lineage born with four layers, mutated at every birth,
                                   without and with mutation of the architecture
Reused from data/evolve3/: evolve (the population, --rank score), train2, train4.

Written before the data. A run recovers from a step when its mean accuracy on
the era's task reaches 0.9 at some generation of that era; last-3 accuracy is
the mean over the era's last three generations; a population that died out
counts as 0 from then on (only the population can die out).
"""
import json
import sys
from math import comb
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
PILOT = "--pilot" in sys.argv
DATA = ROOT / "data" / "single_brain" / ("pilot" if PILOT else "")
OLD = ROOT / "data" / "evolve3"
SEEDS = list(range(7, 27))
NEW = ["train1", "train3", "train5", "train6", "grow", "grow1", "grow4", "line4", "line4a"]
REUSED = ["evolve", "train2", "train4"]
NAMES = {"evolve": "the evolving population (evolve-3)", "train1": "one brain, 1 layer",
         "train2": "one brain, 2 layers (evolve-3)", "train3": "one brain, 3 layers",
         "train4": "one brain, 4 layers (evolve-3)", "train5": "one brain, 5 layers",
         "train6": "one brain, 6 layers", "grow": "one brain that grows, patience 2",
         "grow1": "one brain that grows, patience 1", "grow4": "one brain that grows, patience 4",
         "line4": "one lineage, 4 layers, mutated at birth",
         "line4a": "one lineage, 4 layers, architecture mutated too"}
G = 30


def jsonl(path):
    return [json.loads(line) for line in open(path)]


def load(folder, arm, suffix=".jsonl"):
    """Every run of an arm in a folder, by seed."""
    found = {}
    for p in folder.glob("%s-s*%s" % (arm, suffix)):
        seed = p.name[len(arm) + 2:-len(suffix)]
        if seed.isdigit():
            found[int(seed)] = jsonl(p)
    return dict(sorted(found.items()))


runs = {arm: load(OLD, arm) for arm in REUSED}
runs.update({arm: load(DATA, arm) for arm in NEW})
orgs = {arm: load(DATA, arm, ".organisms.jsonl") for arm in NEW}
orgs["train4"] = load(OLD, "train4", ".organisms.jsonl")
if PILOT:
    print("PILOT: seeds outside the study's, to try this script. Nothing below is a result of the study.\n")
    runs = {arm: rs for arm, rs in runs.items() if rs}
else:
    short = {arm: sorted(set(SEEDS) - set(rs)) for arm, rs in runs.items() if set(rs) != set(SEEDS)}
    if short:
        sys.exit("not every run is here; the analysis runs once, on all of them. Missing seeds: %s" % short)
    cut = {arm: [s for s, r in rs.items() if len(r) < G] for arm, rs in runs.items() if arm != "evolve"}
    if any(cut.values()):
        sys.exit("a single brain cannot die out, yet these logs end early (failed runs, to be rerun): %s" % cut)

hops = [rec["hops"] for rec in runs["train4"][SEEDS[0]][:G]]
starts = [g for g in range(G) if g == 0 or hops[g] != hops[g - 1]]
eras = list(zip(starts, starts[1:] + [G]))              # [(0, 3), (3, 15), (15, 30)] for --eras 3,12,15
STEP = {1: "two hops", 2: "three hops"}


def acc(r, g):
    return r[g]["mean_acc"] if g < len(r) else 0.0     # a population that died out answers nothing


def recovered(r, era):
    return any(acc(r, g) >= 0.9 for g in range(*eras[era]))


def to_recovery(r, era):
    """Generations from the start of the era to the first at 0.9, or None."""
    return next((g - eras[era][0] for g in range(*eras[era]) if acc(r, g) >= 0.9), None)


def last3(r, era):
    g1 = eras[era][1]
    return float(np.mean([acc(r, g) for g in range(g1 - 3, g1)]))


def perm_two_sided(x, y, reps=100_000, seed=0):
    """Two-sided permutation p for the difference in means, random splits."""
    rng = np.random.default_rng(seed)
    pool, n = np.array(list(x) + list(y)), len(x)
    obs = abs(np.mean(x) - np.mean(y))
    hits = 0
    for _ in range(reps):
        p = rng.permutation(pool)
        hits += abs(p[:n].mean() - p[n:].mean()) >= obs - 1e-12
    return (hits + 1) / (reps + 1)


def fisher_two_sided(a, n1, b, n2):
    """Two-sided Fisher exact p: tables no more likely than the one seen, given the margins."""
    k, n = a + b, n1 + n2
    prob = lambda i: comb(k, i) * comb(n - k, n1 - i) / comb(n, n1)        # noqa: E731
    return sum(prob(i) for i in range(max(0, k - n2), min(k, n1) + 1) if prob(i) <= prob(a) * (1 + 1e-9))


def compare(a, b, era):
    """Last-3 accuracy of arm a against arm b in an era: the two means and the permutation p."""
    x, y = [last3(r, era) for r in runs[a].values()], [last3(r, era) for r in runs[b].values()]
    return np.mean(x), np.mean(y), perm_two_sided(x, y)


print("runs per arm:", {arm: len(rs) for arm, rs in runs.items()})
print("\n%-48s %-22s %-22s %s" % ("arm", "recovered: two hops", "recovered: three hops", "last-3 accuracy: two hops, three hops"))
for arm in ["evolve", "train1", "train2", "train3", "train4", "train5", "train6", "grow", "grow1", "grow4", "line4", "line4a"]:
    if arm in runs:
        rs = runs[arm].values()
        print("%-48s %2d of %-16d %2d of %-16d %.2f, %.2f"
              % (NAMES[arm], sum(recovered(r, 1) for r in rs), len(rs), sum(recovered(r, 2) for r in rs), len(rs),
                 np.mean([last3(r, 1) for r in rs]), np.mean([last3(r, 2) for r in rs])))

if {"grow", "evolve"} <= set(runs):
    print("\nPRIMARY  last-3 accuracy, two hops, the brain that grows against the population: "
          "%.3f against %.3f, two-sided permutation p = %.4f" % compare("grow", "evolve", 1))

planned = [("the brain that grows against the population, three hops", "grow", "evolve", 2),
           ("the brain that grows against one born with 4 layers, two hops", "grow", "train4", 1),
           ("3 layers against 4 layers, two hops", "train3", "train4", 1),
           ("the mutated lineage against the same brain left alone, two hops", "line4", "train4", 1),
           ("6 layers against 4 layers, three hops", "train6", "train4", 2)]
tested = [(name, compare(a, b, era)) for name, a, b, era in planned if {a, b} <= set(runs)]
print("\nSECONDARY  last-3 accuracy, two-sided permutation tests, Holm's correction over the %d:" % len(tested))
adjusted, worst = {}, 0.0
for i, (name, (_, _, p)) in enumerate(sorted(tested, key=lambda t: t[1][2])):
    worst = max(worst, min(1.0, (len(tested) - i) * p))
    adjusted[name] = worst
for n, (name, (ma, mb, p)) in enumerate(tested, start=1):
    print("  %d. %-66s %.3f against %.3f, p = %.4f, Holm %.4f" % (n, name, ma, mb, p, adjusted[name]))

print("\nDESCRIPTIVE (no test; Fisher's p for orientation only)")
print("  recovery counts against the population and against one brain born with 4 layers:")
for arm in NEW:
    if arm in runs:
        for era in (1, 2):
            a, n1 = sum(recovered(r, era) for r in runs[arm].values()), len(runs[arm])
            out = []
            for other in ("evolve", "train4"):
                b, n2 = sum(recovered(r, era) for r in runs[other].values()), len(runs[other])
                out.append("%s %d of %d, p = %.3f" % (other, b, n2, fisher_two_sided(a, n1, b, n2)))
            print("    %-7s %-10s %2d of %2d | %s" % (arm, STEP[era], a, n1, " | ".join(out)))
print("  generations from the step to 0.9, runs that recovered (median, range):")
for arm in ["evolve", "train3", "train4", "train5", "train6", "grow", "grow1", "grow4", "line4", "line4a"]:
    if arm in runs:
        out = []
        for era in (1, 2):
            t = [to_recovery(r, era) for r in runs[arm].values()]
            t = [v for v in t if v is not None]
            out.append("%s: %s" % (STEP[era], "%.1f (%d to %d), n = %d" % (np.median(t), min(t), max(t), len(t)) if t else "none"))
        print("    %-7s %s" % (arm, " | ".join(out)))
print("  the brains that grow: layers at the end of each era, and the generation each layer was added:")
for arm in ("grow", "grow1", "grow4"):
    if arm in runs:
        ends = [[r[g1 - 1]["mean_layers"] for r in runs[arm].values()] for _, g1 in eras]
        print("    %-6s layers at the end of the one-, two- and three-hop eras: %s"
              % (arm, " | ".join("mean %.2f (%s)" % (np.mean(e), " ".join("%d" % v for v in sorted(e))) for e in ends)))
        added = [[rec["gen"] for rec in r if rec.get("grew")] for r in runs[arm].values()]
        print("           layers added after generation, per run: %s" % "; ".join(",".join(map(str, a)) or "-" for a in added))
        four = [next((rec["gen"] for rec in r[eras[1][0]:eras[1][1]] if rec["mean_layers"] >= 4), None) for r in runs[arm].values()]
        print("           first generation of the two-hop era lived with 4 layers or more: %s"
              % " ".join("-" if g is None else str(g) for g in four))
print("  setbacks (a life ending 0.2 or more below the one before it, same era), mean per run:")
for arm in ("train4", "line4", "line4a"):
    if arm in runs:
        falls = [sum(acc(r, g - 1) - acc(r, g) >= 0.2 for g0, g1 in eras for g in range(g0 + 1, g1)) for r in runs[arm].values()]
        print("    %-7s %.2f (in %d of %d runs)" % (arm, np.mean(falls), sum(f > 0 for f in falls), len(falls)))
if "line4a" in runs:
    print("  line4a, layers at the last generation: %s" % " ".join("%d" % r[-1]["mean_layers"] for r in runs["line4a"].values()))
print("  brain lives per run, and lives weighted by layers:")
for arm in ["evolve", "train4", "grow", "grow1", "grow4", "line4a"]:
    if arm in runs:
        rs = runs[arm].values()
        print("    %-7s %5.0f | %5.0f" % (arm, np.mean([sum(rec["pop"] for rec in r) for r in rs]),
                                         np.mean([sum(rec["pop"] * rec["mean_layers"] for rec in r) for r in rs])))
if PILOT:
    sys.exit(0)

import matplotlib                                     # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt                       # noqa: E402

plt.rcParams.update({"font.family": "serif", "font.size": 8, "axes.linewidth": 0.6,
                     "xtick.major.width": 0.6, "ytick.major.width": 0.6, "pdf.fonttype": 42})
SHOW = {"evolve": ("#1f4e9c", "-"), "train4": ("#8a3b7a", "-."), "train3": ("#3b8a5a", ":"),
        "grow": ("#c0782f", "-"), "line4": ("#7a8fb8", "--")}
fig, (ax, bx) = plt.subplots(2, 1, figsize=(5.2, 3.6), sharex=True, gridspec_kw={"height_ratios": [1.6, 1]})
g = np.arange(G)
for arm, (color, ls) in SHOW.items():
    a = np.array([[acc(r, t) for t in range(G)] for r in runs[arm].values()])
    ax.plot(g, a.mean(0), ls, color=color, lw=1.4, label=NAMES[arm])
for arm, color, ls in (("grow1", "#e0b070", ":"), ("grow", "#c0782f", "-"), ("grow4", "#8a5a20", "--")):
    d = np.array([[r[t]["mean_layers"] for t in range(G)] for r in runs[arm].values()])
    bx.plot(g, d.mean(0), ls, color=color, lw=1.4, label=NAMES[arm])
for axis in (ax, bx):
    for g0, _ in eras[1:]:
        axis.axvline(g0 - 0.5, color="0.6", lw=0.6, ls=":")
    axis.spines[["top", "right"]].set_visible(False)
for g0, g1 in eras:
    ax.text((g0 + g1 - 1) / 2, 1.07, "%d hop%s" % (hops[g0], "" if hops[g0] == 1 else "s"),
            ha="center", fontsize=7, color="0.35")
ax.set_ylim(0, 1.12)
ax.set_ylabel("mean accuracy, this era")
bx.set_ylabel("layers")
bx.set_xlabel("generation (800 SGD steps each)")
bx.set_xlim(0, G - 1)
ax.legend(frameon=False, fontsize=6, ncol=2, loc="lower left")
bx.legend(frameon=False, fontsize=6, loc="upper left")
fig.tight_layout(pad=0.3)
out = ROOT / "docs" / "img" / "single_brain.png"
fig.savefig(out, dpi=220, bbox_inches="tight", pad_inches=0.04)
print("wrote", out.relative_to(ROOT))
