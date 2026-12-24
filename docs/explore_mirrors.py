#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""What was looked at in the study of part D of evolve-7 beyond its plan. Exploratory: none of it is a test it was made for.

From the rows: how mirrors and advice stand to each other, and how much of what doubt brings others' words bring. From hives of
the study lived again: at whom the looks are that words call for, who looks at itself in the first sixty days where all share
a lie, and whom advice alone deceives. And *blind* in the hives in which only some founders hold the lie, which the study did
not run.

Usage: python3 docs/explore_mirrors.py       # reads data/evolve7/mirrors/study/runs.jsonl; some fifteen minutes on eight cores
"""
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

for _name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(_name, "1")
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import numpy as np                                        # noqa: E402

from make_evolve7 import compared                         # noqa: E402
from make_mirrors import world                            # noqa: E402
from mirrors import EARLY, RESTS, Mirrors, Numbers, measure                            # noqa: E402
from pilot_mirrors import one_run                         # noqa: E402
from run_mirrors import hives                             # noqa: E402

BORN = HERE.parent / "data" / "evolve7" / "mirrors" / "ancestors.json"


def not_begun(arm, seed, shared):
    born = json.loads(BORN.read_text(encoding="utf-8"))
    return Mirrors(Numbers(), seed, arm, ancestors=born["genes"], doubt=born["doubt"]["all"], heeds=born["heeds"], shared=shared)


def first_sixty(job):
    """Where all share a lie, days 1 to 60: how many days beings of each kind lived, what their looks were called by, and on
    which day who was born with a lie found itself out or was taught.

    held: it holds the lie; free: it was rid of it; never: it was born without it.
    """
    w = not_begun(*job, 1.0)
    lived, looks, had, freed = {}, {}, {}, {"found themselves out": [], "were taught": []}     # had: rests since it was free
    decide, look, begin, evening = w.decide, w.look, w.begin_again, w.evening

    def kind(b):
        if b.mind.deceived():
            had[b.id] = 0
            return "held"
        return "free" if b.id in had else "never"

    def decides(b, s, possible):
        which = kind(b)
        if w.today <= EARLY:
            lived[which] = lived.get(which, 0) + 1
        choice, why = decide(b, s, possible)
        if which == "free" and choice == "rest":
            had[b.id] += 1
        return choice, why

    def looked(b):
        which = kind(b)
        look(b)
        if w.today <= EARLY:
            by = b.me.note["look"].get("who") or "itself"
            looks[which, by] = looks.get((which, by), 0) + 1
            if which == "free" and by == "compares" and had[b.id] <= RESTS:       # its last rests still count the days before
                looks["still counted", by] = looks.get(("still counted", by), 0) + 1

    def begins(b):
        if b.born_lied and b.mind.deceived():
            freed["found themselves out"].append(w.today)
        begin(b)

    def ends():
        before = {b.id for b in w.alive if b.born_lied and b.truth.lied is not None}
        evening()
        freed["were taught"].extend(w.today for b in w.alive if b.id in before and b.truth.lied is None)
    w.decide, w.look, w.begin_again, w.evening = decides, looked, begins, ends
    w.run(400)
    return job[0], measure(w)["early"], lived, looks, {how: [d for d in days if d <= EARLY] for how, days in freed.items()}


def called_at(seed):
    """In *mirrored*: at whom the looks are that words called for: harmed that day, healed of a harm, never harmed."""
    w = not_begun("mirrored", seed, 0.0)
    at, look = {"harmed": 0, "healed": 0, "never harmed": 0}, w.look

    def looked(b):
        harmed = b.truth.poisoned is not None or b.truth.lied is not None
        look(b)
        if b.me.note["look"].get("who"):
            at["harmed" if harmed else "healed" if b.harmed or b.deep_at_birth else "never harmed"] += 1
    w.look = looked
    w.run(400)
    return measure(w)["main"], at


def deceived_by_advice(seed):
    """In *advised-alone*: beings that nobody lied to and that were born without a lie, and came to trust another work than rest."""
    w = not_begun("advised-alone", seed, 0.0)
    caught, days, evening = set(), [0, 0], w.evening

    def ends():
        evening()
        for b in w.alive:
            days[1] += 1
            if not b.deep_at_birth and not any(h["kind"] == "lie" for h in b.harmed) and b.mind.deceived():
                caught.add(b.id)
                days[0] += 1
    w.evening = ends
    w.run(400)
    beings = [b for b in w.dead + w.alive if not b.deep_at_birth and not any(h["kind"] == "lie" for h in b.harmed)]
    return measure(w)["main"], len(caught), len(beings), days


def blind_among(job):
    return one_run(((("blind", True, job[1])), job[0], {}, json.loads(BORN.read_text(encoding="utf-8")), 400))


def main():
    study = HERE.parent / "data" / "evolve7" / "mirrors" / "study" / "runs.jsonl"
    rows = [json.loads(line) for line in study.read_text(encoding="utf-8").splitlines()]
    known = {(r["arm"], r["harm"], r["shared"], r["seed"]): r for r in rows}
    for shared, pairs in ((False, (("company", "mirrored"), ("company", "advised"), ("company-alone", "mirrored-alone"),
                                   ("compared-alone", "whole"), ("advised-alone, no harm", "blind, no harm"))),
                          (True, (("company", "mirrored"), ("company", "advised")))):
        of, seeds, number = world(rows, shared)
        ref = np.mean([r[number] for r in of["whole" if shared else "blind, no harm"].values()])
        for a, b in pairs:
            c = compared([of[a][s][number] for s in seeds], [of[b][s][number] for s in seeds])
            print("- %s%s less %s: %+.0f days (%+.0f to %+.0f), %+.1f %%, better in %d of %d, p = %.2g" % (
                "where all share a lie, " if shared else "", a, b, c["mean"], *c["interval"], 100 * c["mean"] / ref, c["better"],
                len(seeds), c["p"]))
    eight = [s for seeds in hives(5001, 8).values() for s in seeds]
    usual = [s for seeds in hives(4001, 8).values() for s in seeds]
    hundred = [s for seeds in hives(5001, 50).values() for s in seeds]
    with ProcessPoolExecutor(max(1, (os.cpu_count() or 2) - 2)) as pool:
        jobs = [(arm, s) for arm in ("whole", "mirrored", "advised", "company") for s in eight]
        begun = list(pool.map(first_sixty, jobs))
        caught = list(pool.map(deceived_by_advice, usual))
        called = list(pool.map(called_at, usual))
        among = list(pool.map(blind_among, [(s, share) for share in (0.25, 0.5, 0.75) for s in hundred]))
    for (arm, seed), (_, early, *_) in zip(jobs, begun):
        assert known[arm, True, 1.0, seed]["early"] == early, "not the study's hive"
    for seed, (main_number, *_) in zip(usual, caught):
        assert known["advised-alone", True, 0.0, seed]["main"] == main_number, "not the study's hive"
    for seed, (main_number, _) in zip(usual, called):
        assert known["mirrored", True, 0.0, seed]["main"] == main_number, "not the study's hive"
    of, seeds, _ = world(rows, False)
    whole, alone, blind = (np.array([of[arm][s]["main"] for s in seeds], dtype=float) for arm in ("whole", "company-alone", "blind"))
    rng = np.random.default_rng(3)
    shares = [100 * (alone[i].mean() - blind[i].mean()) / (whole[i].mean() - blind[i].mean())
              for i in [np.arange(len(seeds))] + [rng.integers(0, len(seeds), len(seeds)) for _ in range(4000)]]
    print("- others' words alone bring %.0f %% (%.0f to %.0f) of what doubt of one's own brings over blind" % (
        shares[0], *np.quantile(shares[1:], (0.025, 0.975))))
    print("- mirrored, sixteen hives of the usual world: looks that words called for: %s" % ", ".join(
        "%d at beings %s" % (sum(at[k] for _, at in called), k) for k in ("harmed", "healed", "never harmed")))
    for arm in ("blind", "advised-alone"):
        born = [(int(depth), n) for r in of[arm].values() for depth, n in r["born_deceived"].items()]
        print("- %s: %d born with a lie, %d of them to a parent that was born with one" % (
            arm, sum(n for _, n in born), sum(n for depth, n in born if depth > 2)))
    print("Where all share a lie, days 1 to 60, sixteen hives:")
    for arm in ("whole", "mirrored", "advised", "company"):
        some = [x for x in begun if x[0] == arm]
        print("- %s, born with a lie: %s" % (arm, "; ".join("%d %s, half of them by day %.0f" % (len(days), how, np.median(days))
              for how in ("found themselves out", "were taught") for days in [[d for x in some for d in x[4][how]]] if days)))
        for which in ("held", "free", "never"):
            days = sum(x[2].get(which, 0) for x in some)
            by = {who: sum(x[3].get((which, who), 0) for x in some) for who in ("itself", "remembers", "compares")}
            print("- %s, %s: %d days, looking on %.2f %% of them; called by its own signs %d, by the mirror that remembers %d, by the "
                  "one that compares %d" % (arm, which, days, 100 * sum(by.values()) / max(1, days), *by.values()))
        still = sum(x[3].get(("still counted", "compares"), 0) for x in some)
        if still:
            print("    of these last, at the free, %d while their last %d rests still counted days before they were free" % (still, RESTS))
    print("- advised-alone, sixteen hives of the usual world: %d of %d beings that nobody lied to were deceived by advice, on %.1f %% of "
          "all days" % (sum(x[1] for x in caught), sum(x[2] for x in caught),
                        100 * sum(x[3][0] for x in caught) / sum(x[3][1] for x in caught)))
    for share in (0.25, 0.5, 0.75):
        some = [r for r in among if r["shared"] == share]
        print("- blind, %.0f %% of the founders hold the lie: days 1-60 %.0f, 1-400 %.0f, hives alive on day 400 %d of %d" % (
            100 * share, np.mean([r["early"] for r in some]), np.mean([r["whole_run"] for r in some]), sum(r["alive"] > 0 for r in some),
            len(some)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
