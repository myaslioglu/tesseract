#!/usr/bin/env python3
"""The survival study, as planned in docs/SURVIVAL_STUDY.md. Written before any run.

    python3 docs/make_survival.py

Arms, seeds 7 to 26, every one at the settings of evolve-3's evolve arm:
  C  control, no survival flag: the evolve-3 evolve arm, read from data/evolve3/
  R  --reserve:  data/survival/reserve-s<seed>.jsonl  (+ .organisms.jsonl)
  F  --frontier: data/survival/frontier-s<seed>.jsonl (+ .organisms.jsonl)

A population that dies out ends its log early. It has not recovered in any era
it did not reach 0.9 in, and its accuracy after extinction counts as 0 (the rule
evolve-3 adopted as a deviation; here it is part of the plan).

For a check of this script on small runs: SURVIVAL_TEST=1 SURVIVAL_DATA=<dir>
SURVIVAL_SEEDS=7,8,9 reads control-/reserve-/frontier-s<seed> files from <dir>.
"""
import json
import os
from math import comb
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
TEST = bool(os.environ.get("SURVIVAL_TEST"))
DATA = Path(os.environ.get("SURVIVAL_DATA", ROOT / "data" / "survival"))
SEEDS = ([int(s) for s in os.environ["SURVIVAL_SEEDS"].split(",")]
         if os.environ.get("SURVIVAL_SEEDS") else list(range(7, 27)))
NAMES = {"C": "control", "R": "reserve", "F": "frontier"}
SOLVER = 0.95
REPS = 100_000
SIGMA = 0.05                      # mutation step of the genes hold and push
CLIP = {"hold": 0.9, "push": 1.0}  # their upper bounds; both are clipped at 0 below


def jsonl(path):
    return [json.loads(line) for line in open(path)]


def path(arm, s, kind):
    if arm == "C" and not TEST:
        return ROOT / "data" / "evolve3" / ("evolve-s%d%s" % (s, kind))
    return DATA / ("%s-s%d%s" % (NAMES[arm], s, kind))


runs = {arm: {s: jsonl(p) for s in SEEDS if (p := path(arm, s, ".jsonl")).exists()} for arm in NAMES}
orgs = {arm: {s: jsonl(p) for s in SEEDS if (p := path(arm, s, ".organisms.jsonl")).exists()} for arm in NAMES}
C0 = max(runs["C"].values(), key=len)              # a control run that lived to the end
G = len(C0) if TEST else 30
hops = [rec["hops"] for rec in C0[:G]]
starts = [g for g in range(G) if g == 0 or hops[g] != hops[g - 1]]
eras = list(zip(starts, starts[1:] + [G]))          # [(0, 3), (3, 15), (15, 30)] for --eras 3,12,15
TWO, THREE = 1, 2                                    # era indices: two hops, three hops

# A log that ends early is an extinction only if its last generation left no survivor and no child.
# Anything else is a failed run (killed or crashed); it must be rerun with the same seed first.
failed = [(arm, s) for arm, rs in runs.items() for s, r in rs.items()
          if len(r) < G and not (r[-1]["surv"] == 0 and r[-1]["born"] == 0)]
if failed:
    raise SystemExit("runs that ended early without dying out (failed; rerun them first): %s" % failed)


def lived_outside(os_):
    """For each organism record, whether it lived that generation on outside ground: iff it was born
    outside, i.e. its parent's record one generation earlier shows side 1. A crosser is logged with
    side 1 in the generation it crossed, but it lived that generation inside (capped fertility)."""
    by = {(o["gen"], o["id"]): o for o in os_}
    return {(o["gen"], o["id"]): bool((p := by.get((o["gen"] - 1, o["parent"]))) and p.get("side"))
            for o in os_}


def recovered(r, era):
    g0, g1 = eras[era]
    return any(rec["mean_acc"] >= 0.9 for rec in r[g0:g1])


def last3(r, era):
    g1 = eras[era][1]
    return float(np.mean([r[g]["mean_acc"] if g < len(r) else 0.0 for g in range(g1 - 3, g1)]))


def perm_two(x, y, reps=REPS, seed=0):
    """Two-sided permutation p for the difference in means, random splits."""
    rng = np.random.default_rng(seed)
    pool, n = np.array(x + y, dtype=float), len(x)
    obs = abs(np.mean(x) - np.mean(y))
    hits = 0
    for _ in range(reps):
        p = rng.permutation(pool)
        hits += abs(p[:n].mean() - p[n:].mean()) >= obs - 1e-12
    return (hits + 1) / (reps + 1)


def fisher_two(a, n1, b, n2):
    """Two-sided Fisher exact p: tables no more probable than the observed one."""
    k, n = a + b, n1 + n2
    P = lambda i: comb(k, i) * comb(n - k, n1 - i) / comb(n, n1)   # noqa: E731
    p0 = P(a)
    return min(1.0, sum(P(i) for i in range(max(0, k - n2), min(k, n1) + 1) if P(i) <= p0 * (1 + 1e-9)))


def holm(pvals):
    out, adj = {}, 0.0
    for i, (k, p) in enumerate(sorted(pvals.items(), key=lambda t: t[1])):
        adj = max(adj, min(1.0, (len(pvals) - i) * p))
        out[k] = adj
    return out


print("seeds per arm:", {arm: len(rs) for arm, rs in runs.items()})
print("eras:", eras)
for arm, rs in runs.items():
    dead = [s for s, r in rs.items() if len(r) < G]
    print("%s %-9s recovered: two hops %2d of %d | three hops %2d of %d | last-3 two hops %.3f, three hops %.3f"
          " | died out %d %s" % (arm, NAMES[arm], sum(recovered(r, TWO) for r in rs.values()), len(rs),
                                 sum(recovered(r, THREE) for r in rs.values()), len(rs),
                                 np.mean([last3(r, TWO) for r in rs.values()]),
                                 np.mean([last3(r, THREE) for r in rs.values()]), len(dead), dead))

C, R, F = runs["C"], runs["R"], runs["F"]
l3 = {arm: {era: [last3(r, era) for r in runs[arm].values()] for era in (TWO, THREE)} for arm in NAMES}

print("\nPRIMARY  last-3 accuracy, three-hop era, R vs C: %.3f vs %.3f, two-sided permutation p = %.4f"
      % (np.mean(l3["R"][THREE]), np.mean(l3["C"][THREE]), perm_two(l3["R"][THREE], l3["C"][THREE])))

sec = {"R vs C, last-3 two hops": perm_two(l3["R"][TWO], l3["C"][TWO]),
       "F vs C, last-3 three hops": perm_two(l3["F"][THREE], l3["C"][THREE]),
       "F vs C, last-3 two hops": perm_two(l3["F"][TWO], l3["C"][TWO])}
adj = holm(sec)
means = {"R vs C, last-3 two hops": (l3["R"][TWO], l3["C"][TWO]),
         "F vs C, last-3 three hops": (l3["F"][THREE], l3["C"][THREE]),
         "F vs C, last-3 two hops": (l3["F"][TWO], l3["C"][TWO])}
print("SECONDARY (two-sided permutation, Holm over the three)")
for k, p in sec.items():
    x, y = means[k]
    print("    %-28s %.3f vs %.3f  p = %.4f  Holm %.4f" % (k, np.mean(x), np.mean(y), p, adj[k]))

print("\nDESCRIPTIVE (no tests in the plan; p-values below are for orientation only)")
for arm in ("R", "F"):
    for era, name in ((TWO, "two hops"), (THREE, "three hops")):
        a = sum(recovered(r, era) for r in runs[arm].values())
        b = sum(recovered(r, era) for r in C.values())
        print("  recovery, %s, %s vs C: %d/%d vs %d/%d (Fisher p %.3f)"
              % (name, arm, a, len(runs[arm]), b, len(C), fisher_two(a, len(runs[arm]), b, len(C))))
    a = sum(len(r) < G for r in runs[arm].values())
    b = sum(len(r) < G for r in C.values())
    print("  extinctions, %s vs C: %d/%d vs %d/%d (Fisher p %.3f)"
          % (arm, a, len(runs[arm]), b, len(C), fisher_two(a, len(runs[arm]), b, len(C))))

for arm in ("C", "R", "F"):
    for s, r in runs[arm].items():
        if len(r) < G:
            os_ = orgs[arm].get(s)
            last = [o for o in os_ if o["gen"] == len(r) - 1] if os_ else []
            extra = ""
            if last and "side" in last[0]:
                lo = lived_outside(os_)
                extra = " | lived outside %d of %d" % (sum(lo[(o["gen"], o["id"])] for o in last), len(last))
            print("  %s seed %d died at generation %d (accuracy then %.2f; fertility %s%s)"
                  % (arm, s, len(r), r[-1]["mean_acc"],
                     " ".join("%.2f" % f for f in sorted({o["fert"] for o in last})) or "not logged", extra))

lives = {arm: np.mean([sum(rec["pop"] for rec in r[:G]) for r in rs.values()]) for arm, rs in runs.items() if rs}
print("  brain lives per run:", {arm: round(v) for arm, v in lives.items()})


def neutral(gene, n_max, reps=50_000, seed=1):
    """One lineage's gene after n mutations (n = 1..n_max), started at 0, step N(0, SIGMA), clipped.
    Small populations coalesce fast, so this approximates the population mean with no selection."""
    rng = np.random.default_rng(seed)
    x, mean, hi = np.zeros(reps), [], []
    for _ in range(n_max):
        x = np.clip(x + rng.normal(0, SIGMA, reps), 0, CLIP[gene])
        mean.append(x.mean())
        hi.append(np.quantile(x, 0.95))
    return np.array(mean), np.array(hi)


def gene_track(arm, key):
    a = np.array([[r[g][key] if g < len(r) else np.nan for g in range(G)] for r in runs[arm].values()], float)
    return np.nanmean(a, 0)


tracks = {}
for arm, gene, key in (("R", "hold", "mean_hold"), ("F", "push", "mean_push")):
    if not runs[arm] or key not in next(iter(runs[arm].values()))[0]:
        print("  %s: no %s field in the data" % (arm, key))
        continue
    obs = gene_track(arm, key)
    nm, nh = neutral(gene, G)
    tracks[arm] = (obs, nm, nh)
    ends = [g1 - 1 for _, g1 in eras]
    print("  %s mean %s at the end of each era: %s | neutral reference (one lineage, no selection): %s"
          % (arm, gene, " ".join("%.3f" % obs[g] for g in ends), " ".join("%.3f" % nm[g] for g in ends)))
    finals = [r[min(len(r), G) - 1][key] for r in runs[arm].values() if len(r) == G]
    if finals:
        print("    runs alive at the end: final mean %s %.3f; share of runs above the neutral 95%% bound %.2f"
              % (gene, np.mean(finals), np.mean([v > nh[G - 1] for v in finals])))

if orgs["R"]:
    # counted in the era in which the renewed individual lives (one generation after the decision;
    # a renewal decided in the last generation never lives and is not counted)
    print("  R renewed individuals living in each era (all runs):",
          [sum(1 for os_ in orgs["R"].values() for o in os_ if o.get("renew") and g0 <= o["gen"] < g1)
           for g0, g1 in eras])
    held = solv = chain = 0
    for s, os_ in orgs["R"].items():
        by_id = {(o["gen"], o["id"]): o for o in os_}
        for o in os_:
            if not o.get("renew"):
                continue
            held += 1
            parent = by_id.get((o["gen"] - 1, o["parent"]))
            if parent and parent["acc"] >= SOLVER:
                solv += 1
            if parent and parent.get("renew"):
                chain += 1
    if held:
        print("  R renewed individuals: %d; a solver (>= %.2f) when it held back: %.2f; renewed again in a row: %.2f"
              % (held, SOLVER, solv / held, chain / held))

if orgs["F"]:
    print("  F crossings per era (all runs):", [sum(r[g].get("crossed", 0) for r in F.values() for g in range(g0, min(g1, len(r))))
                                              for g0, g1 in eras])
    lived = {s: lived_outside(os_) for s, os_ in orgs["F"].items()}
    for i, (g0, g1) in enumerate(eras):
        rows = [(s, o) for s, os_ in orgs["F"].items() for o in os_ if g0 <= o["gen"] < g1]
        out = [o for s, o in rows if lived[s][(o["gen"], o["id"])]]
        ins = [o for s, o in rows if not lived[s][(o["gen"], o["id"])]]
        crs = [o for o in ins if o.get("side")]          # crossed this generation (lived it inside)
        if rows:
            print("  F era %d: share that lived outside %.2f | accuracy outside %s, inside %s"
                  " | crossers %d (accuracy %s; >= 0.80 by the gate)"
                  % (i + 1, len(out) / len(rows), "%.2f" % np.mean([o["acc"] for o in out]) if out else "-",
                     "%.2f" % np.mean([o["acc"] for o in ins]) if ins else "-", len(crs),
                     "%.2f" % np.mean([o["acc"] for o in crs]) if crs else "-"))

import matplotlib                                     # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt                       # noqa: E402

plt.rcParams.update({"font.family": "serif", "font.size": 8, "axes.linewidth": 0.6, "pdf.fonttype": 42})
fig, ((a1, a2), (a3, a4)) = plt.subplots(2, 2, figsize=(7.0, 4.6))
g = np.arange(G)
style = {"C": ("#7a8fb8", "--", "control (evolve-3)"), "R": ("#1f4e9c", "-", "--reserve"),
         "F": ("#c0782f", "-", "--frontier")}
for arm, (color, ls, label) in style.items():
    if runs[arm]:
        acc = np.array([[r[t]["mean_acc"] if t < len(r) else 0.0 for t in range(G)] for r in runs[arm].values()])
        a1.plot(g, acc.mean(0), ls, color=color, lw=1.3, label="%s, %d seeds" % (label, len(runs[arm])))
a1.set_ylabel("mean accuracy, this era")
a1.set_ylim(0, 1.05)
a1.legend(frameon=False, fontsize=6.5)
for ax, arm, gene in ((a2, "R", "hold"), (a3, "F", "push")):
    if arm in tracks:
        obs, nm, nh = tracks[arm]
        ax.fill_between(g, 0, nh[:G], color="0.85", lw=0, label="no selection, 95% band")
        ax.plot(g, nm[:G], ":", color="0.4", lw=1.0, label="no selection, mean")
        ax.plot(g, obs, "-", color=style[arm][0], lw=1.3, label="observed mean")
        ax.legend(frameon=False, fontsize=6.5)
    ax.set_ylabel("mean %s" % gene)
if orgs["F"]:
    lived = {s: lived_outside(os_) for s, os_ in orgs["F"].items()}
    share = []
    for t in range(G):
        rows = [lived[s][(o["gen"], o["id"])] for s, os_ in orgs["F"].items() for o in os_ if o["gen"] == t]
        share.append(np.mean(rows) if rows else np.nan)
    a4.plot(g, share, "-", color=style["F"][0], lw=1.3)
a4.set_ylabel("share living outside (F)")
a4.set_ylim(0, 1)
for ax in (a1, a2, a3, a4):
    for s in starts[1:]:
        ax.axvline(s - 0.5, color="0.6", lw=0.6, ls=":")
    ax.spines[["top", "right"]].set_visible(False)
    ax.set_xlim(0, G - 1)
for ax in (a3, a4):
    ax.set_xlabel("generation")
fig.tight_layout(pad=0.3)
out = (DATA / "survival_test.png") if TEST else (ROOT / "docs" / "img" / "survival.png")
fig.savefig(out, dpi=200, bbox_inches="tight", pad_inches=0.04)
print("wrote", out)
