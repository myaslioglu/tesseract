#!/usr/bin/env python3
"""The evolve-3 analysis, as planned in docs/EVOLVE3.md, from data/evolve3/.

    python3 docs/make_evolve3.py

data/evolve3/<arm>-s<seed>.jsonl            one record per generation
data/evolve3/<arm>-s<seed>.organisms.jsonl  one record per organism per generation
Arms: evolve (--rank score), evolveE (--rank energy; seeds 7-11 are the
evolve-2 runs in data/evolve2/, which have no organism logs), drift, train2,
train4. Seeds 7 to 26.

A population that dies out ends its log early. Such a run has not recovered
in any era it did not reach 0.9 in, and its accuracy after extinction is 0:
no living brain answers. The plan did not anticipate extinction; this is the
rule applied.
"""
import json
from math import comb
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "evolve3"
OLD = ROOT / "data" / "evolve2"
SEEDS = list(range(7, 27))
ARMS = {"evolve": ("#1f4e9c", "-", "evolve (survival ranks score)"),
        "evolveE": ("#7a8fb8", "--", "evolve, energy rule (evolve-2)"),
        "drift": ("#c0782f", "--", "drift (random survival)"),
        "train2": ("#3b8a5a", ":", "one brain, 2 layers"),
        "train4": ("#8a3b7a", "-.", "one brain, 4 layers")}
SOLVER = 0.95


def jsonl(path):
    return [json.loads(line) for line in open(path)]


def gens_of(arm, s):
    p = DATA / ("%s-s%d.jsonl" % (arm, s))
    if not p.exists() and arm == "evolveE":
        p = OLD / ("evolve-s%d.jsonl" % s)
    return jsonl(p) if p.exists() else None


def orgs_of(arm, s):
    p = DATA / ("%s-s%d.organisms.jsonl" % (arm, s))
    return jsonl(p) if p.exists() else None


runs = {arm: {s: r for s in SEEDS if (r := gens_of(arm, s)) is not None} for arm in ARMS}
G = 30
hops = [rec["hops"] for rec in runs["train2"][SEEDS[0]][:G]]
starts = [g for g in range(G) if g == 0 or hops[g] != hops[g - 1]]
eras = list(zip(starts, starts[1:] + [G]))           # [(0, 3), (3, 15), (15, 30)] for --eras 3,12,15


def recovered(r, era):
    g0, g1 = eras[era]
    return any(rec["mean_acc"] >= 0.9 for rec in r[g0:g1])


def last3(r, era):
    g1 = eras[era][1]
    return float(np.mean([r[g]["mean_acc"] if g < len(r) else 0.0 for g in range(g1 - 3, g1)]))


def fisher_greater(a, n1, b, n2):
    """One-sided Fisher exact p: P(first group has >= a successes | margins)."""
    k, n = a + b, n1 + n2
    return sum(comb(k, i) * comb(n - k, n1 - i) for i in range(a, min(k, n1) + 1)) / comb(n, n1)


def perm_greater(x, y, reps=100_000, seed=0):
    """One-sided permutation p for mean(x) - mean(y), random splits."""
    rng = np.random.default_rng(seed)
    pool, n = np.array(x + y), len(x)
    obs = np.mean(x) - np.mean(y)
    hits = 0
    for _ in range(reps):
        p = rng.permutation(pool)
        hits += p[:n].mean() - p[n:].mean() >= obs - 1e-12
    return (hits + 1) / (reps + 1)


print("seeds per arm:", {arm: len(rs) for arm, rs in runs.items()})
print("extinct runs:", {arm: [s for s, r in rs.items() if len(r) < G] for arm, rs in runs.items()})
table = {}
for arm, rs in runs.items():
    table[arm] = {era: sum(recovered(r, era) for r in rs.values()) for era in (1, 2)}
    print("%-8s recovered: 2 hops %2d of %d | 3 hops %2d of %d | last-3 accuracy 2 hops %.2f, 3 hops %.2f"
          % (arm, table[arm][1], len(rs), table[arm][2], len(rs),
             np.mean([last3(r, 1) for r in rs.values()]), np.mean([last3(r, 2) for r in rs.values()])))

ev, dr, ee, t4 = runs["evolve"], runs["drift"], runs["evolveE"], runs["train4"]
print("\nPRIMARY  recovery from the step to two hops, evolve vs drift: %d/%d vs %d/%d, one-sided Fisher p = %.4f"
      % (table["evolve"][1], len(ev), table["drift"][1], len(dr),
         fisher_greater(table["evolve"][1], len(ev), table["drift"][1], len(dr))))
print("secondary 1  three hops, evolve vs drift: %d/%d vs %d/%d, Fisher p = %.4f"
      % (table["evolve"][2], len(ev), table["drift"][2], len(dr),
         fisher_greater(table["evolve"][2], len(ev), table["drift"][2], len(dr))))
for era, name in ((1, "two hops"), (2, "three hops")):
    x, y = [last3(r, era) for r in ev.values()], [last3(r, era) for r in dr.values()]
    print("secondary 2  last-3 accuracy, %s: evolve %.3f vs drift %.3f, permutation p = %.4f"
          % (name, np.mean(x), np.mean(y), perm_greater(x, y)))
for era, name in ((1, "two hops"), (2, "three hops")):
    print("secondary 3  recovery, %s, evolve vs energy rule: %d/%d vs %d/%d, Fisher p = %.4f"
          % (name, table["evolve"][era], len(ev), table["evolveE"][era], len(ee),
             fisher_greater(table["evolve"][era], len(ev), table["evolveE"][era], len(ee))))

print("secondary 4  solver retention (brains at >= %.2f that survive to reproduce):" % SOLVER)
for arm in ("evolve", "evolveE", "drift"):
    solvers = [o for s in SEEDS if (os_ := orgs_of(arm, s)) for o in os_ if o["acc"] >= SOLVER]
    kept = sum(o["survived"] for o in solvers)
    print("    %-8s %4d of %4d (%.2f); %.2f of these brains are from the one-hop era%s"
          % (arm, kept, len(solvers), kept / max(1, len(solvers)),
             np.mean([o["gen"] < eras[1][0] for o in solvers]) if solvers else float("nan"),
             "  (energy rule: the 15 seeds with organism logs)" if arm == "evolveE" else ""))

print("secondary 5  generations from the first solver to recovery (organism logs):")
for arm in ("evolve", "evolveE", "drift"):
    out = []
    for s in SEEDS:
        os_, r = orgs_of(arm, s), runs[arm].get(s)
        if os_ is None or r is None:
            continue
        for era in (1, 2):
            g0, g1 = eras[era]
            first = next((g for g in range(g0, g1) if any(o["acc"] >= SOLVER for o in os_ if o["gen"] == g)), None)
            if first is None:
                continue
            rec = next((g for g in range(first, min(g1, len(r))) if r[g]["mean_acc"] >= 0.9), None)
            out.append("-" if rec is None else str(rec - first))
    print("    %-8s %s" % (arm, " ".join(out) if out else "no solvers"))

print("\nEXPLORATORY (not in the plan)")
print("  minority solvers: generations where some brains, but under half, are at >= %.2f:" % SOLVER)
for arm in ("evolve", "evolveE", "drift"):
    gens = keep_any = 0
    pop_share, surv_share = [], []
    for s in SEEDS:
        os_ = orgs_of(arm, s)
        if os_ is None:
            continue
        for gen in sorted({o["gen"] for o in os_}):
            row = [o for o in os_ if o["gen"] == gen]
            solv = [o for o in row if o["acc"] >= SOLVER]
            if not solv or 2 * len(solv) >= len(row):
                continue
            gens += 1
            keep_any += any(o["survived"] for o in solv)
            pop_share.append(len(solv) / len(row))
            surv_share.append(sum(o["survived"] for o in solv) / max(1, sum(o["survived"] for o in row)))
    if gens:
        print("    %-8s %3d generations; a solver kept in %3d (%.2f); solvers are %.2f of the population, %.2f of survivors"
              % (arm, gens, keep_any, keep_any / gens, np.mean(pop_share), np.mean(surv_share)))
print("  energy margin: brains below the cost of reproduction (energy < 5), and survivors' energy, per era:")
for arm in ("evolve", "evolveE", "drift"):
    out = []
    for era, (g0, g1) in enumerate(eras):
        rows = [o for s in SEEDS if (os_ := orgs_of(arm, s)) for o in os_ if g0 <= o["gen"] < g1]
        if rows:
            surv = [o["energy"] for o in rows if o["survived"]]
            out.append("%d hop%s: %.2f starving, survivors %.1f" % (era + 1, "" if era == 0 else "s",
                       np.mean([o["energy"] < 5 for o in rows]), np.mean(surv) if surv else float("nan")))
    if out:
        print("    %-8s %s" % (arm, " | ".join(out)))

print("  holm: the five tested secondaries (1, 2, 3), adjusted step-down")
sec = {"three hops recovery": fisher_greater(table["evolve"][2], len(ev), table["drift"][2], len(dr)),
       "last-3 two hops": perm_greater([last3(r, 1) for r in ev.values()], [last3(r, 1) for r in dr.values()]),
       "last-3 three hops": perm_greater([last3(r, 2) for r in ev.values()], [last3(r, 2) for r in dr.values()]),
       "score vs energy, two hops": fisher_greater(table["evolve"][1], len(ev), table["evolveE"][1], len(ee)),
       "score vs energy, three hops": fisher_greater(table["evolve"][2], len(ev), table["evolveE"][2], len(ee))}
adj = 0.0
for i, (k, p) in enumerate(sorted(sec.items(), key=lambda t: t[1])):
    adj = max(adj, min(1.0, (len(sec) - i) * p))
    print("    %-30s raw %.4f  adjusted %.4f" % (k, p, adj))
print("  primary comparison at other recovery thresholds (sensitivity):")
for t in (0.7, 0.8, 0.9, 0.95):
    a = sum(any(rec["mean_acc"] >= t for rec in r[eras[1][0]:eras[1][1]]) for r in ev.values())
    b = sum(any(rec["mean_acc"] >= t for rec in r[eras[1][0]:eras[1][1]]) for r in dr.values())
    print("    %.2f: evolve %2d vs drift %2d, Fisher p = %.4f" % (t, a, b, fisher_greater(a, len(ev), b, len(dr))))
print("  energy rule vs drift: two hops %d/20 vs %d/20, p = %.4f; three hops %d/20 vs %d/20, p = %.4f"
      % (table["evolveE"][1], table["drift"][1], fisher_greater(table["evolveE"][1], len(ee), table["drift"][1], len(dr)),
         table["evolveE"][2], table["drift"][2], fisher_greater(table["evolveE"][2], len(ee), table["drift"][2], len(dr))))
print("  finding vs spreading: runs where some brain reached %.2f in the era, and runs that recovered:" % SOLVER)
for arm in ("evolve", "evolveE", "drift"):
    rs = runs[arm].values()
    found = [sum(any(rec["top_acc"] >= SOLVER for rec in r[g0:g1]) for r in rs) for g0, g1 in eras[1:]]
    print("    %-8s two hops: found %2d, recovered %2d | three hops: found %2d, recovered %2d"
          % (arm, found[0], table[arm][1], found[1], table[arm][2]))
print("  depth at the last generation, populations alive at the end (rule: extinct runs are left out and counted):")
depth = {}
for arm in ("evolve", "evolveE", "drift"):
    alive = {s: r for s, r in runs[arm].items() if len(r) == G}
    got = {s: r[G - 1]["mean_layers"] for s, r in alive.items()}
    rcv = [got[s] for s, r in alive.items() if recovered(r, 1) or recovered(r, 2)]
    nev = [got[s] for s, r in alive.items() if not (recovered(r, 1) or recovered(r, 2))]
    depth[arm] = (list(got.values()), nev)
    print("    %-8s alive %2d of %d: %.2f layers | runs that recovered in some era %2d: %.2f | never recovered %2d: %.2f"
          % (arm, len(got), len(runs[arm]), np.mean(list(got.values())), len(rcv),
             np.mean(rcv) if rcv else float("nan"), len(nev), np.mean(nev) if nev else float("nan")))
for arm in ("evolve", "evolveE"):
    print("    %s vs drift: all alive p = %.4f; never-recovered runs only p = %.4f (one-sided permutation)"
          % (arm, perm_greater(depth[arm][0], depth["drift"][0]), perm_greater(depth[arm][1], depth["drift"][1])))
print("  lost minority solvers, and how many were below the energy floor (energy < 5):")
for arm in ("evolve", "evolveE"):
    lost = floor = 0
    for s in SEEDS:
        os_ = orgs_of(arm, s)
        if os_ is None:
            continue
        for gen in sorted({o["gen"] for o in os_}):
            row = [o for o in os_ if o["gen"] == gen]
            solv = [o for o in row if o["acc"] >= SOLVER]
            if solv and 2 * len(solv) < len(row):
                gone = [o for o in solv if not o["survived"]]
                lost += len(gone)
                floor += sum(o["energy"] < 5 for o in gone)
    print("    %-8s lost %3d, below the floor %3d" % (arm, lost, floor))
gens = ties = 0
for s in SEEDS:
    os_ = orgs_of("evolve", s)
    for gen in sorted({o["gen"] for o in os_}):
        row = [o for o in os_ if o["gen"] == gen]
        kept = [o for o in row if o["survived"]]
        cut = [o for o in row if not o["survived"] and o["energy"] >= 5]
        if kept and cut:
            gens += 1
            ties += min(o["pts"] for o in kept) == max(o["pts"] for o in cut)
print("  score rule: generations where the survival cut falls inside a tie in points: %d of %d" % (ties, gens))
print("  how drift differs: habitat fertility at generations 0 and 29 (populations alive at the end), hunts per run:")
for arm in ("evolve", "evolveE", "drift"):
    seeds = [s for s in SEEDS if orgs_of(arm, s)]
    f0 = np.mean([np.mean([o["fert"] for o in orgs_of(arm, s) if o["gen"] == 0]) for s in seeds])
    f29 = np.mean([np.mean([o["fert"] for o in orgs_of(arm, s) if o["gen"] == G - 1])
                   for s in seeds if len(runs[arm][s]) == G])
    hunts = [sum(rec["hunts"] for rec in r[:G]) for r in runs[arm].values()]
    print("    %-8s fertility %.2f -> %.2f | hunts per run: median %.0f, range %d to %d"
          % (arm, f0, f29, np.median(hunts), min(hunts), max(hunts)))
print("  extinctions: run, generation of death, and the fertility the last generation lived on:")
for arm in ("evolve", "evolveE"):
    for s, r in runs[arm].items():
        if len(r) < G:
            os_ = orgs_of(arm, s)
            fert = sorted({o["fert"] for o in os_ if o["gen"] == len(r) - 1}) if os_ else []
            print("    %-8s seed %d died at generation %d (accuracy then %.2f; fertility %s)"
                  % (arm, s, len(r), r[-1]["mean_acc"], " ".join("%.2f" % f for f in fert) or "not logged"))

lives = {arm: np.mean([sum(rec["pop"] for rec in r[:G]) for r in rs.values()]) for arm, rs in runs.items()}
layer_lives = {arm: np.mean([sum(rec["pop"] * rec["mean_layers"] for rec in r[:G]) for r in rs.values()])
               for arm, rs in runs.items()}
print("secondary 6  evolve vs one brain with 4 layers: recovered 2 hops %d/%d vs %d/%d, 3 hops %d/%d vs %d/%d;"
      " brain lives per run %.0f vs %.0f (%.1fx), weighted by layers %.0f vs %.0f (%.1fx)"
      % (table["evolve"][1], len(ev), table["train4"][1], len(t4), table["evolve"][2], len(ev),
         table["train4"][2], len(t4), lives["evolve"], lives["train4"], lives["evolve"] / lives["train4"],
         layer_lives["evolve"], layer_lives["train4"], layer_lives["evolve"] / layer_lives["train4"]))

import matplotlib                                     # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt                       # noqa: E402

plt.rcParams.update({"font.family": "serif", "font.size": 8, "axes.linewidth": 0.6,
                     "xtick.major.width": 0.6, "ytick.major.width": 0.6, "pdf.fonttype": 42})
fig, (ax, bx) = plt.subplots(2, 1, figsize=(5.2, 3.6), sharex=True, gridspec_kw={"height_ratios": [1.6, 1]})
g = np.arange(G)
for arm, (color, ls, label) in ARMS.items():
    rs = list(runs[arm].values())
    for axis, key in ((ax, "mean_acc"), (bx, "mean_layers")):
        dead = 0.0 if key == "mean_acc" else np.nan    # extinct: no brain answers, no depth
        a = np.array([[r[t][key] if t < len(r) else dead for t in range(G)] for r in rs], dtype=float)
        axis.plot(g, np.nanmean(a, 0), ls, color=color, lw=1.4, label="%s, %d seeds" % (label, len(rs)))
for axis in (ax, bx):
    for g0, _ in eras[1:]:
        axis.axvline(g0 - 0.5, color="0.6", lw=0.6, ls=":")
    axis.spines[["top", "right"]].set_visible(False)
for (g0, g1) in eras:
    ax.text((g0 + g1 - 1) / 2, 1.07, "%d hop%s" % (hops[g0], "" if hops[g0] == 1 else "s"),
            ha="center", fontsize=7, color="0.35")
ax.set_ylim(0, 1.12)
ax.set_ylabel("mean accuracy, this era")
bx.set_ylabel("mean layers")
bx.set_xlabel("generation (800 SGD steps each)")
bx.set_xlim(0, G - 1)
fig.tight_layout(pad=0.3)
handles, labels = ax.get_legend_handles_labels()
fig.legend(handles, labels, frameon=False, fontsize=6.5, ncol=2, loc="upper center", bbox_to_anchor=(0.5, 0.0))
out = ROOT / "docs" / "img" / "evolve3.png"
fig.savefig(out, dpi=220, bbox_inches="tight", pad_inches=0.04)
print("wrote", out.relative_to(ROOT))
