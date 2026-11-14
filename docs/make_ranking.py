#!/usr/bin/env python3
"""The ranking study's analysis, as planned in docs/RANKING_STUDY.md.

    python3 docs/make_ranking.py            # the study: every run must be there
    python3 docs/make_ranking.py --pilot    # the same code on the pilot runs; not results
    python3 docs/make_ranking.py --power    # what the tests can detect (archived runs only)

data/ranking/<arm>-s<seed>.jsonl            one record per generation
data/ranking/<arm>-s<seed>.organisms.jsonl  every brain, every generation
Arms, fifteen generations each (one hop for 3, two hops for 12):
  evolve    survival ranks points (--rank score): seeds 7 to 26 are the first fifteen
            generations of evolve-3's evolve arm (data/evolve3/), seeds 27 to 46 are new
  exact     survival ranks the points before rounding, accuracy measured on 1024 questions
            (--rank exact --questions 1024), seeds 7 to 46
  exact128  the same ranking with accuracy measured on 128 questions as in every other arm
            (--rank exact), seeds 7 to 46
  floor     random survival among the brains above the energy floor (--control floor), seeds 7 to 46
  drift     random survival (evolve-3's drift arm, seeds 7 to 26): a reference, in no test

Written before the data. The accuracy of a generation is the population's mean
accuracy on the era's task on the questions survival does not see (acc_by_hop
in the generation log): 128 a brain in every arm, where the accuracy survival
sees is measured on 1024 in one arm. A run recovers when that accuracy reaches
0.9 at some generation of the two-hop era; last-3 accuracy is its mean over the
era's last three generations; a population that died out counts as 0 from then
on. A solver is a brain whose accuracy on the questions survival does not see
is 0.95 or more.

Before anything is computed, every new run is checked: its three files are
there, its settings are its arm's, and it was made with committed code, the
same two programs for all.
"""
import json
import sys
from math import comb
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
PILOT, POWER = "--pilot" in sys.argv, "--power" in sys.argv
DATA = ROOT / "data" / "ranking" / ("pilot" if PILOT else "")
OLD = ROOT / "data" / "evolve3"
G, STEP, COST, SOLVED = 15, 3, 5, 0.95                  # generations; the step to two hops; the energy floor
ERA = range(STEP, G)                                    # the two-hop era
ARCHIVED, ADDED, SEEDS = range(7, 27), range(27, 47), range(7, 47)
NAMES = {"evolve": "C, survival ranks points", "exact": "R, a reliable score ranked exactly",
         "exact128": "X, 128 questions ranked exactly", "floor": "F, a lottery above the energy floor",
         "drift": "D, a lottery (evolve-3, reference)"}
SETTINGS = {"gens": G, "K": 12, "steps": 800, "eras": [3, 12, 15], "momentum": 0.9, "arch_mu": 0.3, "max_layers": 6,
            "founder_layers": 2, "kin": 2, "foreign": 0.1, "net": False}
ARM = {"evolve": (None, "score", 128), "exact": (None, "exact", 1024), "exact128": (None, "exact", 128),
       "floor": ("floor", "score", 128)}
NEW = {"evolve": ADDED, "exact": SEEDS, "exact128": SEEDS, "floor": SEEDS}   # the runs this study makes
RANKED = ("evolve", "exact", "exact128")                # the arms in which survival ranks a score


def jsonl(path):
    return [json.loads(line) for line in open(path)]


def load(folder, arm, seeds, suffix):
    """The runs of an arm found in a folder, by seed, cut to the study's generations."""
    found = {}
    for s in seeds:
        path = folder / ("%s-s%d%s" % (arm, s, suffix))
        if path.exists():
            found[s] = [rec for rec in jsonl(path) if rec["gen"] < G]
    return found


def both(folder, arm, seeds):
    return load(folder, arm, seeds, ".jsonl"), load(folder, arm, seeds, ".organisms.jsonl")


runs, orgs = {}, {}
runs["evolve"], orgs["evolve"] = both(OLD, "evolve", ARCHIVED)
runs["drift"], orgs["drift"] = both(OLD, "drift", ARCHIVED)
if PILOT:
    print("PILOT: seeds outside the study's, to try this script. Nothing below is a result of the study.\n")
    for arm in ("exact", "exact128", "floor"):
        runs[arm], orgs[arm] = both(DATA, arm, range(100, 200))
elif POWER:
    pass                                               # only the archived population is used
else:
    for arm, seeds in NEW.items():
        r, o = both(DATA, arm, seeds)
        runs.setdefault(arm, {}).update(r)
        orgs.setdefault(arm, {}).update(o)
    want_seeds = {"evolve": SEEDS, "exact": SEEDS, "exact128": SEEDS, "floor": SEEDS, "drift": ARCHIVED}
    short = {arm: sorted(set(want_seeds[arm]) - set(runs[arm])) for arm in want_seeds if set(runs[arm]) != set(want_seeds[arm])}
    if short:
        sys.exit("not every run is here; the analysis runs once, on all of them. Missing seeds: %s" % short)
    wrong, programs = [], set()
    for arm, (control, rank, questions) in ARM.items():
        for s in NEW[arm]:
            name = "%s-s%d" % (arm, s)
            if s not in orgs[arm] or not (DATA / (name + ".config.json")).exists():
                wrong.append(name + ": a file is missing")
                continue
            c = json.load(open(DATA / (name + ".config.json")))
            want = dict(SETTINGS, seed=s, control=control, rank=rank, questions=questions)
            if any(c.get(k) != v for k, v in want.items()):
                wrong.append(name + ": not its arm's settings")
            if c.get("code", {}).get("committed") is not True:
                wrong.append(name + ": not made with committed code")
            programs.add((c.get("code", {}).get("pill.py"), c.get("code", {}).get("world_net.py")))
    if wrong or len(programs) != 1:
        sys.exit("the runs are not all the study's: %s; %d versions of the two programs" % (wrong[:10], len(programs)))
    print("every new run has its three files and its arm's settings; all were made with committed code, "
          "pill.py %s and world_net.py %s\n" % tuple(h[:10] for h in programs.pop()))
if not POWER:
    cut = {arm: [s for s, r in rs.items() if len(r) < G and r[-1]["born"] > 0] for arm, rs in runs.items()}
    if any(cut.values()):                              # a population that died out leaves no child in its last record
        sys.exit("these logs end early without an extinction (failed runs, to be rerun): %s" % cut)


def hops_at(g):
    return 1 if g < STEP else 2


def acc(r, g):
    """Mean accuracy at the era's depth on the questions survival does not see; 0 after an extinction."""
    return r[g]["acc_by_hop"][hops_at(g) - 1] if g < len(r) else 0.0


def seen(r, g):
    """The same on the questions survival does see: evolve-3's measure."""
    return r[g]["mean_acc"] if g < len(r) else 0.0


def recovered(r, measure=acc):
    return any(measure(r, g) >= 0.9 for g in ERA)


def to_recovery(r):
    """Generations from the step to the first at 0.9, or None."""
    return next((g - STEP for g in ERA if acc(r, g) >= 0.9), None)


def last3(r, measure=acc):
    return float(np.mean([measure(r, g) for g in range(G - 3, G)]))


def unseen(o):
    """A brain's accuracy at the era's depth on the questions survival does not see."""
    return o["acc_by_hop"][hops_at(o["gen"]) - 1]


def first_solver(o):
    """Generations from the step to the first generation with a solver, or None. `o` is a run's organism records."""
    return min((b["gen"] - STEP for b in o if b["gen"] in ERA and unseen(b) >= SOLVED), default=None)


def wait(o):
    """Generations from the step to the first solver; a run without one counts as the era's length."""
    t = first_solver(o)
    return len(ERA) if t is None else t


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


if POWER:
    C = np.array([last3(r) for r in runs["evolve"].values()])
    print("the archived population, 20 runs, last-3 accuracy at two hops on the questions survival does not see: "
          "mean %.2f, sd %.2f; recovered %d" % (C.mean(), C.std(ddof=1), sum(recovered(r) for r in runs["evolve"].values())))
    print("the same on the questions survival sees, evolve-3's measure: mean %.2f; recovered %d"
          % (np.mean([last3(r, seen) for r in runs["evolve"].values()]), sum(recovered(r, seen) for r in runs["evolve"].values())))
    W = np.array([wait(o) for o in orgs["evolve"].values()])
    print("generations from the step to the first solver: mean %.2f, sd %.2f; a solver in %d of 20 runs"
          % (W.mean(), W.std(ddof=1), sum(first_solver(o) is not None for o in orgs["evolve"].values())))
    rng = np.random.default_rng(0)

    def quick_p(x, y, splits=2000):
        pool, n, obs = np.concatenate([x, y]), len(x), abs(x.mean() - y.mean())
        idx = np.array([rng.permutation(len(pool)) for _ in range(splits)])
        return (np.sum(np.abs(pool[idx[:, :n]].mean(1) - pool[idx[:, n:]].mean(1)) >= obs - 1e-12) + 1) / (splits + 1)

    print("40 runs an arm, both drawn with replacement from those 20 values, one arm shifted and clipped to [0, 1]:")
    for shift in (0.1, 0.15, 0.2, 0.25, 0.3):
        up = sum(quick_p(rng.choice(C, 40), np.clip(rng.choice(C, 40) + shift, 0, 1)) <= 0.05 for _ in range(1000))
        down = sum(quick_p(rng.choice(C, 40), np.clip(rng.choice(C, 40) - shift, 0, 1)) <= 0.05 for _ in range(1000))
        print("  a shift of %.2f: detected in %.2f of 1000 trials upwards, %.2f downwards" % (shift, up / 1000, down / 1000))
    solved, rest = C[C >= 0.9], C[C < 0.9]
    print("40 runs an arm, the other arm ending solved (as the archived runs that did) with probability q, "
          "else as those that did not (in the archive q is %.2f):" % (len(solved) / len(C)))
    for q in (0.0, 0.05, 0.4, 0.5, 0.6):
        hits = 0
        for _ in range(1000):
            k = rng.binomial(40, q)
            hits += quick_p(rng.choice(C, 40), np.concatenate([rng.choice(solved, k), rng.choice(rest, 40 - k)])) <= 0.05
        print("  q = %.2f: detected in %.2f of 1000 trials" % (q, hits / 1000))
    sys.exit(0)


ORDER = [arm for arm in ("evolve", "exact", "exact128", "floor", "drift") if runs.get(arm)]
print("runs per arm:", {arm: len(runs[arm]) for arm in ORDER})
print("\n%-38s %-10s %-22s %-22s %-18s %s" % ("arm", "recovered", "last-3 accuracy", "as survival saw it", "a solver appeared", "died out"))
for arm in ORDER:
    rs, os_ = runs[arm].values(), orgs[arm].values()
    print("%-38s %2d of %-4d %-22.3f %-22.3f %2d of %-12d %d"
          % (NAMES[arm], sum(recovered(r) for r in rs), len(rs), np.mean([last3(r) for r in rs]),
             np.mean([last3(r, seen) for r in rs]), sum(first_solver(o) is not None for o in os_), len(rs),
             sum(len(r) < G for r in rs)))


def compare(a, b, measure, source):
    x, y = [measure(v) for v in source[a].values()], [measure(v) for v in source[b].values()]
    return np.mean(x), np.mean(y), perm_two_sided(x, y)


if {"exact", "evolve"} <= set(ORDER):
    print("\nPRIMARY  last-3 accuracy at two hops, the reliable score against the points: "
          "%.3f against %.3f, two-sided permutation p = %.5f" % compare("exact", "evolve", last3, runs))

planned = [("last-3 accuracy, the lottery above the floor against the points", "floor", "evolve", last3, runs),
           ("generations to the first solver, the reliable score against the points", "exact", "evolve", wait, orgs),
           ("last-3 accuracy, 128 questions ranked exactly against the points", "exact128", "evolve", last3, runs),
           ("last-3 accuracy, the reliable score against 128 questions ranked exactly", "exact", "exact128", last3, runs)]
tested = [(name, compare(a, b, measure, source)) for name, a, b, measure, source in planned if {a, b} <= set(ORDER)]
print("\nSECONDARY  two-sided permutation tests, Holm's correction over the %d:" % len(tested))
adjusted, worst = {}, 0.0
for i, (name, (_, _, p)) in enumerate(sorted(tested, key=lambda t: t[1][2])):
    worst = max(worst, min(1.0, (len(tested) - i) * p))
    adjusted[name] = worst
for n, (name, (ma, mb, p)) in enumerate(tested, start=1):
    print("  %d. %-74s %.3f against %.3f, p = %.5f, Holm %.5f" % (n, name, ma, mb, p, adjusted[name]))

print("\nDESCRIPTIVE (no test; Fisher's p for orientation only)")
print("  counts of runs, against the points and against the lottery of evolve-3:")
for arm in ("exact", "exact128", "floor"):
    if arm in ORDER:
        for what, count in (("recovered", lambda a: sum(recovered(r) for r in runs[a].values())),
                            ("a solver appeared", lambda a: sum(first_solver(o) is not None for o in orgs[a].values()))):
            out = ["%s %d of %d, p = %.3f" % (other, count(other), len(runs[other]),
                                              fisher_two_sided(count(arm), len(runs[arm]), count(other), len(runs[other])))
                   for other in ("evolve", "drift")]
            print("    %-8s %-18s %2d of %2d | %s" % (arm, what, count(arm), len(runs[arm]), " | ".join(out)))
print("  generations (median, range; runs): from the step to recovery | to the first solver | from the first solver to recovery:")
for arm in ORDER:
    out = []
    rec = [to_recovery(r) for r in runs[arm].values()]
    sol = [first_solver(o) for o in orgs[arm].values()]
    gap = [a - b for a, b in zip(rec, sol) if a is not None and b is not None]
    for t in ([v for v in rec if v is not None], [v for v in sol if v is not None], gap):
        out.append("%.1f (%d to %d; %d)" % (np.median(t), min(t), max(t), len(t)) if t else "none")
    lost = sum(a is None and b is not None for a, b in zip(rec, sol))
    print("    %-8s %s | a solver appeared and the run did not recover: %d" % (arm, " | ".join(out), lost))


def score(o):
    """What survival ranked in a brain's arm, from the log (accuracy there has three decimals)."""
    return round((o["acc"] * 24 + o["ret"] * 4) * (0.6 if o["hunter"] else 1.0), 6)


print("  the accuracy survival saw, among the brains of a two-hop generation without a solver"
      " (seen or unseen accuracy of 0.95):")
for arm in ORDER:
    sx = sy = sxy = sxx = syy = 0.0
    n = gens = pairs = tied = 0
    same, chance = [], []
    for o in orgs[arm].values():
        by_gen = {}
        for b in o:
            if b["gen"] in ERA:
                by_gen.setdefault(b["gen"], []).append(b)
        for brains in by_gen.values():
            if len(brains) < 3 or any(max(b["acc"], unseen(b)) >= SOLVED for b in brains):
                continue
            x, y = np.array([b["acc"] for b in brains]), np.array([unseen(b) for b in brains])
            dx, dy = x - x.mean(), y - y.mean()
            sxy += float((dx * dy).sum()); sxx += float((dx * dx).sum()); syy += float((dy * dy).sum())
            n += len(brains); gens += 1
            kept = sum(b["survived"] for b in brains)
            same.append(len(set(np.argsort(-x, kind="stable")[:kept]) & set(np.argsort(-y, kind="stable")[:kept])) / max(1, kept))
            chance.append(kept / len(brains))
            if arm in RANKED:                          # a lottery ranks nothing
                key = [b["pts"] if arm == "evolve" else score(b) for b in brains]
                pairs += len(key) * (len(key) - 1) // 2
                tied += sum(key[i] == key[j] for i in range(len(key)) for j in range(i + 1, len(key)))
    if n and sxx > 0 and syy > 0:
        print("    %-8s %4d generations, %5d brains | reliability (its covariance with the unseen accuracy over its variance) %.2f"
              " | r with the unseen accuracy %.2f | the top by it that are the top by the unseen: %.2f (by chance %.2f)"
              " | pairs tied on what survival ranked: %s"
              % (arm, gens, n, sxy / sxx, sxy / np.sqrt(sxx * syy), np.mean(same), np.mean(chance),
                 "%.1f%%" % (100 * tied / max(1, pairs)) if arm in RANKED else "nothing is ranked"))
print("  the two-hop era: brains below the energy floor | of those that did not survive, below the floor and above it"
      " | brain lives a run | layers at generation %d (mean of runs alive)" % (G - 1))
for arm in ORDER:
    n = below = starved = passed = 0
    for o in orgs[arm].values():
        for b in o:
            if b["gen"] in ERA:
                n += 1
                below += b["energy"] < COST
                starved += b["energy"] < COST and not b["survived"]
                passed += b["energy"] >= COST and not b["survived"]
    alive = [r[G - 1]["mean_layers"] for r in runs[arm].values() if len(r) == G]
    print("    %-8s %4.1f%% | %5d and %5d | %5.0f | %.2f"
          % (arm, 100 * below / n, starved, passed, np.mean([sum(rec["pop"] for rec in r) for r in runs[arm].values()]),
             np.mean(alive) if alive else float("nan")))
if not PILOT and "evolve" in ORDER:
    for name, seeds in (("archived, seeds 7 to 26", ARCHIVED), ("new, seeds 27 to 46", ADDED)):
        part = [runs["evolve"][s] for s in seeds]
        print("  the points, %-24s recovered %2d of %d, last-3 accuracy %.3f"
              % (name + ":", sum(recovered(r) for r in part), len(part), np.mean([last3(r) for r in part])))
if PILOT:
    sys.exit(0)

import matplotlib                                     # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt                       # noqa: E402

plt.rcParams.update({"font.family": "serif", "font.size": 8, "axes.linewidth": 0.6,
                     "xtick.major.width": 0.6, "ytick.major.width": 0.6, "pdf.fonttype": 42})
SHOW = {"evolve": ("#1f4e9c", "-"), "exact": ("#c0782f", "-"), "exact128": ("#8a3b7a", "-."),
        "floor": ("#3b8a5a", "--"), "drift": ("0.45", ":")}
fig, (ax, bx) = plt.subplots(2, 1, figsize=(5.2, 3.6), sharex=True, gridspec_kw={"height_ratios": [1.6, 1]})
g = np.arange(G)
for arm, (color, ls) in SHOW.items():
    a = np.array([[acc(r, t) for t in range(G)] for r in runs[arm].values()])
    ax.plot(g, a.mean(0), ls, color=color, lw=1.4, label="%s (%d runs)" % (NAMES[arm], len(a)))
    first = [first_solver(o) for o in orgs[arm].values()]
    had = np.array([[t is not None and t + STEP <= gen for gen in range(G)] for t in first], float)
    bx.plot(g, had.mean(0), ls, color=color, lw=1.4)
for axis in (ax, bx):
    axis.axvline(STEP - 0.5, color="0.6", lw=0.6, ls=":")
    axis.spines[["top", "right"]].set_visible(False)
ax.text((STEP - 1) / 2, 1.07, "1 hop", ha="center", fontsize=7, color="0.35")
ax.text((STEP + G - 1) / 2, 1.07, "2 hops", ha="center", fontsize=7, color="0.35")
ax.set_ylim(0, 1.12)
ax.set_ylabel("mean accuracy, this era")
bx.set_ylim(0, 1.0)
bx.set_ylabel("share of runs\nwith a solver so far")
bx.set_xlabel("generation (800 SGD steps each)")
bx.set_xlim(0, G - 1)
fig.legend(*ax.get_legend_handles_labels(), frameon=False, fontsize=6, ncol=2, loc="upper center")   # clear of the curves
fig.tight_layout(pad=0.3, rect=(0, 0, 1, 0.88))
out = ROOT / "docs" / "img" / "ranking.png"
fig.savefig(out, dpi=220, bbox_inches="tight", pad_inches=0.04)
print("wrote", out.relative_to(ROOT))
