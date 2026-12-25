#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""What was looked at beyond the plan of evolve-8's study, after its results were known: exploratory, and said to be in docs/MEMORY.md.

From the rows of the study: how strongly what was known was held, what became of hives that went on believing the old, and of
hives in which nobody had done what helps now, and what the change costs each arm. From hives lived for this: what becomes of forty
of them after day 600; what one being is worth to them that is made to do what helps now, or another thing that does not; what stories
and a book are worth without what birth hands on; and at which share of a hive that does what helps now its readers change their minds.

Usage: python3 docs/explore_memory.py       # some fifty minutes on an eight-core machine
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
from memory import WAYS, Lore, Memory, Numbers, measure                                # noqa: E402
from pilot_memory import by_arm, met                      # noqa: E402
from run_memory import hives, rows_of, workers            # noqa: E402

BORN = json.loads((HERE.parent / "data" / "evolve7" / "ancestors.json").read_text(encoding="utf-8"))
LONG = ("forgets", "told", "written", "weighed")          # the arms that are followed beyond day 600


class NotByBirth(Memory):
    """Children are born knowing nothing of the hunger, whatever else their hive does to remember it."""

    def _bear(self, parent, *args, **kwargs):
        b = super()._bear(parent, *args, **kwargs)
        b.lore = Lore(self.p)
        return b


def world(seed, arm, changes, kind=Memory, **numbers):
    return kind(Numbers(**numbers), seed, arm, changes, ancestors=BORN["genes"], doubt=BORN["doubt"]["all"])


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
        for least, most in ((1, 999), (1, 20), (21, 40), (41, 999)):
            for some in (False, True):
                R = [r for r in by_arm(rows, True)[arm].values() if met([r], 2) and least <= r["hungers"][2]["there"] <= most
                     and (r["hungers"][2]["ready"] > 0) == some]
                L = [r["hungers"][2].get("lesson") for r in R]
                out.append("| %s | %s | %s | %d | %d, %d, %d | %s |" % (
                    arm, "%d to %d" % (least, most) if most < 999 else "more than 40" if least > 1 else "all", "somebody" if some else "nobody", len(R),
                    L.count(True), L.count(False), L.count(None), share(sum(r["alive"] > 0 for r in R), len(R))))
    return "\n".join(out)


def after_the_change(rows):
    """Where the world changes: the arms against forgetting, and storytellers against those who chat, in the sixty days and from there
    to the end."""
    of, out = by_arm(rows, True), []
    for number, when in (("third", "in the sixty days"), ("from_third", "from the third hunger to the end")):
        hundred = np.mean([r[number] for r in of["forgets"].values()]) / 100
        for a, b in (("descent", "forgets"), ("told", "forgets"), ("tellers", "forgets"), ("weighed", "forgets"), ("written", "forgets"),
                     ("tellers", "told")):
            t = compared([of[a][s][number] for s in sorted(of[a])], [of[b][s][number] for s in sorted(of[a])])
            out.append("- %s, %s less %s: %+.1f %% (%+.1f to %+.1f), better in %d hives, worse in %d" % (
                when, a, b, t["mean"] / hundred, *(v / hundred for v in t["interval"]), t["better"], t["worse"]))
    d = np.array([of["weighed"][s]["from_third"] - of["written"][s]["from_third"] for s in of["written"]])
    out.append("- weighed less written, from the third hunger to the end: more than 100 days more in %d hives, more than 100 fewer in %d, 25 or "
               "less either way in %d" % ((d > 100).sum(), (d < -100).sum(), (abs(d) <= 25).sum()))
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
    """A hive of the study in the world that changes. Before the third hunger all who know something follow it. All but one, or none:
    a young being drawn by lot, that is made to do what helps now ("right"), which nobody could know, or the third thing, which helps
    nothing ("other"). To the red evenings the three are one hive."""
    seed, arm, one, numbers = job
    w = world(seed, arm, True, **numbers)
    lot, plain, eve = np.random.default_rng([seed, 98]), w.set_its_mind, w.starts[2] - w.p.red_evenings - 1
    w.run(eve)
    young = [b.id for b in w.alive if w.today - b.born <= w.p.young]
    chosen = young[int(lot.integers(len(young)))] if one and young else None
    does = w.helps(2) if one == "right" else next(way for way in WAYS if way not in w.ways_out)

    def and_all_follow(b, k):
        plain(b, k)
        if k == 2:
            says = b.lore.says()
            b.plan = does if b.id == chosen else says[0] if says and says[1] else b.plan
    over, holds = w.it_is_over, [0, 0, 0]

    def and_what_they_hold(k):
        over(k)
        if k == 2:                                                 # who holds that the new thing helps, who is left, and who else saw it all
            holds[:] = (sum(b.lore.says() == [w.helps(2), True] for b in w.alive), len(w.alive),
                        sum(b.died is None and b.id != chosen for b in w.there))
    w.set_its_mind, w.it_is_over = and_all_follow, and_what_they_hold
    if w.alive:
        w.run(600 - eve)
    parent = {b.id: b.parent for b in w.dead + w.alive}

    def of_it(i):
        while i and i != chosen:
            i = parent.get(i)
        return bool(i)
    return {"arm": arm, "one": one, "seed": seed, "met": bool(met([{"hungers": w.hungers}], 2)), "hungers": w.hungers, "holds": holds,
            "alive": len(w.alive), "of_it": sum(of_it(b.id) for b in w.alive),
            "after": sum(r["alive"] for r in w.records if r["day"] >= w.starts[2])}


def what_one_is_worth(got):
    out = ["| arm | who was made to do otherwise | right lesson, wrong, nobody left | of the beings left hold that the new thing helps | ready at "
           "the fourth hunger | days from the third hunger to the end | alive on day 600 |", "|" + "---|" * 7]
    said, who = [], {None: "nobody", "right": "one young being, what helps now", "other": "one young being, what helps nothing"}
    for arm in ("told", "written"):
        of = {(g["one"], g["seed"]): g for g in got if g["arm"] == arm}
        S = sorted({seed for _, seed in of if all((one, seed) in of and of[one, seed]["met"] for one in who)})
        if not S:
            continue
        for one in who:
            R = [of[one, s] for s in S]
            L, H = [g["hungers"][2].get("lesson") for g in R], met(R, 3)
            hold, left = (sum(g["holds"][k] for g in R) for k in (0, 1))
            out.append("| %s | %s | %d, %d, %d | %d of %d | %s | %.0f | %d of %d |" % (
                arm, who[one], L.count(True), L.count(False), L.count(None), hold, left,
                share(sum(h["ready"] * h["there"] for h in H), sum(h["there"] for h in H)), np.mean([g["after"] for g in R]),
                sum(g["alive"] > 0 for g in R), len(R)))
        for one in ("right", "other"):
            t = compared([of[one, s]["after"] for s in S], [of[None, s]["after"] for s in S])
            only = [s for s in S if of[one, s]["alive"] and not of[None, s]["alive"]]
            without = sum(of[None, s]["alive"] > 0 and not of[one, s]["alive"] for s in S)
            said.append("- %s, %s: %+.0f days (%+.0f to %+.0f), more in %d hives, fewer in %d (p = %.2g); %d hives live to day 600 only with it, %d "
                        "only without it; in %d of the %d all who live then descend from it, and in %d nobody else who had seen the hunger begin "
                        "was left at its end" % (arm, who[one], t["mean"], *t["interval"], t["better"], t["worse"], t["p"], len(only), without,
                                                 sum(of[one, s]["of_it"] == of[one, s]["alive"] for s in only), len(only),
                                                 sum(of[one, s]["holds"][2] == 0 for s in only)))
        said.append("- %s: where nobody was made to, somebody did something of what helps now in %d of %d hives" % (
            arm, sum(of[None, s]["hungers"][2]["ready"] > 0 for s in S), len(S)))
    return "\n".join(out) + "\n\n" + "\n".join(said)


def without_birth(job):
    """A hive of the study in the world that stays as it is, in which children are born knowing nothing of the hunger: what stories or a
    book are worth alone."""
    seed, arm, numbers = job
    return {"seed": seed, "arm": arm, "from_second": measure(world(seed, arm, False, NotByBirth, **numbers).run(600))["from_second"]}


def worth_alone(got, rows):
    """Each way against forgetting and against the others, with birth and without it, in the same hives."""
    S = sorted({g["seed"] for g in got})
    days = {arm: {s: by_arm(rows, False)[arm][s]["from_second"] for s in S} for arm in ("forgets", "descent", "told", "written")}
    days.update({arm + " without birth": {g["seed"]: g["from_second"] for g in got if g["arm"] == arm} for arm in ("told", "written")})
    hundred, out = np.mean(list(days["forgets"].values())) / 100, []
    for a, b in (("descent", "forgets"), ("told without birth", "forgets"), ("written without birth", "forgets"),
                 ("written without birth", "descent"), ("told", "told without birth"), ("written", "written without birth"),
                 ("told", "descent"), ("written", "descent")):
        t = compared([days[a][s] for s in S], [days[b][s] for s in S])
        out.append("- %s less %s: %+.1f %% (%+.1f to %+.1f), better in %d of %d hives, worse in %d, p = %.2g" % (
            a, b, t["mean"] / hundred, *(v / hundred for v in t["interval"]), t["better"], len(S), t["worse"], t["p"]))
    return "\n".join(out)


def left_with(job):
    """A hive of the study that drew the wrong lesson from the third hunger, where the world has changed: how many of the beings left
    hold that what helped before still helps, and what is believed of it on average."""
    seed, arm, numbers = job
    w = world(seed, arm, True, **numbers)
    w.run(w.starts[2] + w.p.lasts - 1)
    old = w.helps(0)
    return {"arm": arm, "left": len(w.alive), "hold": sum(b.lore.says() == [old, True] for b in w.alive),
            "believed": float(np.mean([b.lore.value()[WAYS.index(old)] for b in w.alive])) if w.alive else None}


def wrong_in(rows):
    """Hives that drew the wrong lesson from the third hunger where the world had changed: all with stories, and forty with a book."""
    return [(s, arm, {}) for arm, most in (("told", None), ("written", 40)) for s in sorted(
        r["seed"] for r in by_arm(rows, True)[arm].values() if len(r["hungers"]) > 2 and r["hungers"][2].get("lesson") is False)[:most]]


def what_wrong_means(got):
    out = []
    for arm in ("told", "written"):
        R = [g for g in got if g["arm"] == arm and g["left"]]
        if R:
            out.append("- %s: in %d hives with a wrong lesson %d of %d beings left hold that what helped before helps; it is believed %.2f, where "
                       "who knows nothing expects %.2f" % (arm, len(R), sum(g["hold"] for g in R), sum(g["left"] for g in R),
                                                          np.mean([g["believed"] for g in R]), Numbers().guess))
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
    print("\n%s\n\nWhere it changes, from the second hunger to the end, of what hives that forget live: %s\n\nThe main tests in parts of the "
          "hives:\n\n%s" % (after_the_change(rows), over_all(rows), in_parts(rows)))
    if opt.rows:
        return 0
    of = {(r["arm"], r["seed"]): r for r in rows if r["changes"]}
    some = sorted(s for seeds in hives(6001, 20).values() for s in seeds)
    with workers(opt.jobs) as pool:
        got = list(pool.map(on_and_on, [(s, arm, 900, {}) for s in some for arm in LONG]))
        told = list(pool.map(shown, [(s, x, {}) for x in (0.0, 0.3, 0.6) for s in range(2031, 2047)]))
        ones = list(pool.map(one_young, [(s, arm, one, {}) for s in some for arm in ("told", "written") for one in (None, "right", "other")]))
        alone = list(pool.map(without_birth, [(s, arm, {}) for s in some for arm in ("told", "written")]))
        wrong = list(pool.map(left_with, wrong_in(rows)))
    for r in got:                                          # to day 600 it is the hive of the study
        mine = of[r["arm"], r["seed"]]["hungers"][:4]
        if json.loads(json.dumps(r["hungers"][:4]))[:len(mine)] != mine and of[r["arm"], r["seed"]]["alive"] > 0:
            raise SystemExit("seed %d, %s: not the hive of the study" % (r["seed"], r["arm"]))
    print("\nForty hives of the study in the world that changes, to day 900:\n\n%s\n\nThe same hives, when all follow what they know, and when "
          "one is made not to:\n\n%s\n\nThe same hives in the world that stays, stories and a book without what birth hands on:\n\n%s\n\nHives "
          "with the wrong lesson from the third hunger, where the world has changed:\n\n%s\n\nHives with a book (tuning hives 2031-2046):\n\n%s"
          % (later(got), what_one_is_worth(ones), worth_alone(alone, rows), what_wrong_means(wrong), minds(told)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
