#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""What was looked at beyond the plan of evolve-8's study, after its results were known: exploratory, and said to be in docs/MEMORY.md.

From the rows of the study: how strongly what was known was held, what became of hives that went on believing the old, and of
hives in which nobody had done what helps now. From hives lived for this: what becomes of forty of them after day 600; what one
being is worth to them that does otherwise than all the others; and at which share of a hive that does what helps now its readers
change their minds.

Usage: python3 docs/explore_memory.py       # some forty minutes on an eight-core machine
       python3 docs/explore_memory.py --rows   # only what is read from the rows of the study
"""
import argparse
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import numpy as np                                        # noqa: E402

from make_evolve7 import compared                         # noqa: E402
from memory import WAYS, Memory, Numbers                  # noqa: E402
from pilot_memory import by_arm, met                      # noqa: E402
from run_memory import hives, rows_of, workers            # noqa: E402

BORN = json.loads((HERE.parent / "data" / "evolve7" / "ancestors.json").read_text(encoding="utf-8"))
LONG = ("forgets", "told", "written", "weighed")          # the arms that are followed beyond day 600


def world(seed, arm, changes, **numbers):
    return Memory(Numbers(**numbers), seed, arm, changes, ancestors=BORN["genes"], doubt=BORN["doubt"]["all"])


def share(part, whole):
    return "%.0f %%" % (100 * part / whole) if whole else ""


# ---------------------------------------------------------------- from the rows of the study
def held(rows):
    """Where the world stays, before the second hunger: who knew, how strongly it was held, and how many were ready."""
    out = ["| arm | knew what helps | how far from knowing nothing | ready |", "|" + "---|" * 4]
    for arm, some in by_arm(rows, False).items():
        H = met(list(some.values()), 1)
        n = [h["alive_at_sign"] for h in H]
        out.append("| %s | %s | %.2f | %s |" % (arm, share(sum(h["know"] * k for h, k in zip(H, n)), sum(n)),
                                               sum(h["strength"] * k for h, k in zip(H, n)) / sum(n),
                                               share(sum(h["ready"] * h["there"] for h in H), sum(h["there"] for h in H))))
    return "\n".join(out)


def after_the_third(rows):
    """Where the world has changed: hives that had drawn the right lesson from the third hunger and hives that had not, at the
    fourth."""
    out = ["| arm | lesson of the third | hives | ready at the fourth | starved in it | alive at the end |", "|" + "---|" * 6]
    for arm, some in by_arm(rows, True).items():
        for right in (True, False):
            R = [r for r in some.values() if len(r["hungers"]) > 2 and r["hungers"][2].get("lesson") is right]
            H = met(R, 3)
            there = sum(h["there"] for h in H)
            if R:
                out.append("| %s | %s | %d | %s | %s | %d of %d |" % (
                    arm, "right" if right else "wrong", len(R), share(sum(h["ready"] * h["there"] for h in H), there),
                    share(sum(h["died"]["starved"] for h in H if "died" in h), there), sum(r["alive"] > 0 for r in R), len(R)))
    return "\n".join(out)


def who_did_otherwise(rows):
    """Where the world has changed: hives in which somebody had done something of what helps now before the third hunger, and hives in
    which nobody had, by how many beings saw it begin."""
    out = ["| arm | who saw the third hunger begin | what helps now was done by | hives | right lesson, wrong, nobody left | alive at the end |",
           "|" + "---|" * 6]
    for arm in ("told", "written"):
        for least, most in ((1, 20), (21, 40), (41, 999)):
            for some in (False, True):
                R = [r for r in by_arm(rows, True)[arm].values() if met([r], 2) and least <= r["hungers"][2]["there"] <= most
                     and (r["hungers"][2]["ready"] > 0) == some]
                L = [r["hungers"][2].get("lesson") for r in R]
                out.append("| %s | %s | %s | %d | %d, %d, %d | %s |" % (
                    arm, "%d to %d" % (least, most) if most < 999 else "more than 40", "somebody" if some else "nobody", len(R),
                    L.count(True), L.count(False), L.count(None), share(sum(r["alive"] > 0 for r in R), len(R))))
    return "\n".join(out)


def over_all(rows):
    """Where the world changes, gain and loss together: from the second hunger to the end, of what hives that forget live."""
    of = by_arm(rows, True)
    days = {arm: np.mean([r["from_second"] for r in some.values()]) for arm, some in of.items()}
    return ", ".join("%s %.0f %%" % (arm, 100 * d / days["forgets"]) for arm, d in days.items())


def in_parts(rows):
    """The three main tests in parts of the hives: by the work that shelters from storms, whether it is the one that helps in the
    hunger, and by which one helps."""
    kind, out = {s: k for k, seeds in hives(6001, 150).items() for s in seeds}, []
    way = {r["seed"]: r["hungers"][0]["way"] for r in rows}
    parts = {"guarding shelters": lambda s: kind[s] == "guard", "studying shelters": lambda s: kind[s] == "study",
             "the same work helps": lambda s: kind[s] == way[s], "another work helps": lambda s: kind[s] != way[s],
             **{"%s helps" % w: (lambda s, w=w: way[s] == w) for w in WAYS}}
    for a, b, changes, number in (("told", "descent", False, "from_second"), ("written", "told", False, "from_second"),
                                  ("written", "told", True, "third")):
        of = by_arm(rows, changes)
        hundred = np.mean([r[number] for r in of["forgets"].values()]) / 100
        found = {name: compared(*([of[arm][s][number] for s in sorted(kind) if there(s)] for arm in (a, b))) for name, there in parts.items()}
        out.append("- %s less %s%s: %s" % (a, b, ", where it changes" if changes else "", "; ".join(
            "%s %+.1f %% (%+.1f to %+.1f)" % (name, t["mean"] / hundred, *(v / hundred for v in t["interval"])) for name, t in found.items())))
    return "\n".join(out)


# ---------------------------------------------------------------- hives lived for this
def one_young(job):
    """A hive of the study in the world that changes. Before the third hunger all follow what they know; or all but one, a young being
    drawn by lot, that does what helps now."""
    seed, arm, one, numbers = job
    w = world(seed, arm, True, **numbers)
    lot, plain, eve = np.random.default_rng([seed, 98]), w.set_its_mind, w.starts[2] - w.p.red_evenings - 1
    w.run(eve)
    young = [b.id for b in w.alive if w.today - b.born <= w.p.young]
    chosen = young[int(lot.integers(len(young)))] if one and young else None

    def and_all_follow(b, k):
        plain(b, k)
        if k == 2:
            says = b.lore.says()
            b.plan = w.helps(2) if b.id == chosen else says[0] if says and says[1] else b.plan
    w.set_its_mind = and_all_follow
    w.run(600 - eve if w.alive else 0)
    return {"arm": arm, "one": one, "seed": seed, "met": bool(met([{"hungers": w.hungers}], 2)), "hungers": w.hungers,
            "alive": w.records[-1]["alive"], "after": sum(r["alive"] for r in w.records if r["day"] >= w.starts[2])}


def what_one_is_worth(got):
    out = ["| arm | who does what helps now | right lesson, wrong, nobody left | ready at the fourth hunger | days from the third hunger to the "
           "end | alive on day 600 |", "|" + "---|" * 6]
    for arm in ("told", "written"):
        both = {seed for seed in {g["seed"] for g in got} if all(g["met"] for g in got if g["seed"] == seed and g["arm"] == arm)}
        for one in (False, True):
            R = [g for g in got if g["arm"] == arm and g["one"] == one and g["seed"] in both]
            if not R:
                continue
            L, H = [g["hungers"][2].get("lesson") for g in R], met(R, 3)
            out.append("| %s | %s | %d, %d, %d | %s | %.0f | %d of %d |" % (
                arm, "one of the young" if one else "nobody", L.count(True), L.count(False), L.count(None),
                share(sum(h["ready"] * h["there"] for h in H), sum(h["there"] for h in H)), np.mean([g["after"] for g in R]),
                sum(g["alive"] > 0 for g in R), len(R)))
    return "\n".join(out)


def on_and_on(job):
    """A hive of the study in the world that changes, to day 900."""
    seed, arm, days, numbers = job
    w = world(seed, arm, True, **numbers).run(days)
    alive = {r["day"]: r["alive"] for r in w.records}
    return {"seed": seed, "arm": arm, "alive": {day: alive.get(day, 0) for day in (600, 900)}, "hungers": w.hungers}


def later(got):
    out = ["| arm | ready, 3rd | 4th | 5th | 6th | alive on day 600 | on day 900 |", "|" + "---|" * 7]
    for arm in LONG:
        R = [r for r in got if r["arm"] == arm]
        ready = [share(sum(h["ready"] * h["there"] for h in H), sum(h["there"] for h in H)) for H in (met(R, k) for k in range(2, 6))]
        out.append("| %s | %s | %s |" % (arm, " | ".join(ready), " | ".join("%d of %d" % (sum(r["alive"][day] > 0 for r in R), len(R)) for day in (600, 900))))
    return "\n".join(out)


def shown(job):
    """A hive with a book in the world that changes. At the third hunger some of it, drawn by lot, set their mind on what helps now:
    is that what is most believed in afterwards? (share, whether it is, how many of the story had done it)"""
    seed, some, numbers = job
    w = world(seed, "written", True, **numbers)
    lot, plain = np.random.default_rng([seed, 99]), w.set_its_mind

    def and_some_are_shown(b, k):
        plain(b, k)
        if k == 2 and lot.random() < some:
            b.plan = w.helps(2)
    w.set_its_mind = and_some_are_shown
    w.run(w.starts[2] + w.p.lasts - 1)
    if len(w.hungers) < 3 or w.hungers[2].get("lesson") is None:
        return some, None, None
    did = [d[WAYS.index(w.helps(2))] >= 0.5 for d, _ in w.book[2][1]]
    return some, w.hungers[2]["lesson"], float(np.mean(did)) if did else None


def minds(got):
    out = []
    for some in sorted({g[0] for g in got}):
        L = [g for g in got if g[0] == some and g[1] is not None]
        out.append("- %.0f %% are shown what helps now: %s of those in the story had done it, and it is what is most believed in afterwards in %d of %d hives"
                   % (100 * some, share(sum(g[2] for g in L if g[2] is not None), sum(g[2] is not None for g in L)), sum(g[1] for g in L), len(L)))
    return "\n".join(out)


def main():
    p = argparse.ArgumentParser(allow_abbrev=False, description=__doc__.splitlines()[0])
    p.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    p.add_argument("--rows", action="store_true", help="only what is read from the rows of the study")
    opt = p.parse_args()
    rows = rows_of(HERE.parent / "data" / "evolve8" / "study" / "runs.jsonl")
    print("Where the world stays, before the second hunger:\n\n%s\n\nWhere it has changed:\n\n%s\n\n%s"
          % (held(rows), after_the_third(rows), who_did_otherwise(rows)))
    print("\nWhere it changes, from the second hunger to the end, of what hives that forget live: %s\n\nThe main tests in parts of the "
          "hives:\n\n%s" % (over_all(rows), in_parts(rows)))
    if opt.rows:
        return 0
    of = {(r["arm"], r["seed"]): r for r in rows if r["changes"]}
    some = sorted(s for seeds in hives(6001, 20).values() for s in seeds)
    with workers(opt.jobs) as pool:
        got = list(pool.map(on_and_on, [(s, arm, 900, {}) for s in some for arm in LONG]))
        told = list(pool.map(shown, [(s, x, {}) for x in (0.0, 0.3, 0.6) for s in range(2031, 2047)]))
        ones = list(pool.map(one_young, [(s, arm, one, {}) for s in some for arm in ("told", "written") for one in (False, True)]))
    for r in got:                                          # to day 600 it is the hive of the study
        mine = of[r["arm"], r["seed"]]["hungers"][:4]
        if json.loads(json.dumps(r["hungers"][:4]))[:len(mine)] != mine and of[r["arm"], r["seed"]]["alive"] > 0:
            raise SystemExit("seed %d, %s: not the hive of the study" % (r["seed"], r["arm"]))
    print("\nForty hives of the study in the world that changes, to day 900:\n\n%s\n\nThe same hives, when all follow what they know, and when "
          "one does not:\n\n%s\n\nHives with a book (tuning hives 2031-2046):\n\n%s" % (later(got), what_one_is_worth(ones), minds(told)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
