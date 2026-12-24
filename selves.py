#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""selves.py — evolve-7: beings that know themselves.

The hive of evolve-6 (beings.py), in which harm now comes quietly. Once in a life or so a being is poisoned, and all it
knows fades a little every evening; or it is made to believe something false about itself: that rest does nothing for
its weariness and some other work does. Nobody tells it. It has a record of itself, how it usually answers and where
each of its beliefs came from, and an eighth need, doubt, which grows when its answers fall and the others' do not, or
when its weariness does not pass. Then it can spend a day looking at itself, and repair what it finds. A being that
finds nothing although its trouble goes on cannot trust its record either: it puts aside all it was given and begins
again. Now and then there is fog, and everybody answers badly: a being has to tell its own misfortune from the world's.
And some nights rest does not come: a trouble that does not pass may be a lie, or no more than bad luck.

What was really done to a being is kept in `Truth`, for the reports and the diary's reader. No sense, no choice and no
draw of the beings' own chance reads it; only the arm `told` is told.

  whole       doubts, looks at itself, knows where its beliefs came from, can begin again
  clinging    whole that never begins again
  sourceless  whole that does not know where its beliefs came from: it finds poison only, and sheds a lie by beginning again
  neither     does not know its sources and never begins again: against a lie it can do nothing
  inward      whole that does not see how the others did
  routine     looks, and begins again after a look that found nothing, as often as another hive did (--given), by lot
  rule        looks by a rule written by hand; the rest as whole
  told        the world tells it at once what was done
  blind       never looks

Usage: python3 selves.py --seed 7 --arm whole --ancestors data/evolve7/ancestors.json --out runs/self7 --choices
       python3 diary.py runs/self7

"It is I who doubt" says which part of the program took the next step. Nothing here is, or claims to be, conscious.
"""
import argparse
import dataclasses
import json
import math
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

import crafts
import pill
from beings import Params, World, rounded
from crafts import CRAFTS
from mind import CHOICES, DRIVES, INSTINCT, Mind, Reason, choose
from world_net import code_version

ARMS = ("whole", "clinging", "sourceless", "neither", "inward", "routine", "rule", "told", "blind")
DOUBTS = ("whole", "clinging", "sourceless", "neither", "inward")                       # who looks when its doubt says so
LOOKS = DOUBTS + ("routine", "rule")
NO_SOURCES = ("sourceless", "neither")                       # who does not know where its beliefs came from
WORKS = CHOICES + ("look",)
BEGINS = ("whole", "sourceless", "inward", "rule")           # who can begin again; routine does it by lot
FALSE_WORKS = ("feed", "study", "guard", "help", "breed")    # what a lie says takes weariness away
FALSELY = 1.0                                                # and how well: as instinct promises of rest
STRONGEST = 2.0                                              # doubt can weigh twice as much as any other need: it has to win
#                                                              against a being that is weary and sure of what would help
REST, WEARY = CHOICES.index("rest"), DRIVES.index("weary")
KNOWN_BEST = 600                                             # a record rests on no more questions than so many: it moves on
TALLY = ("being_days", "harms", "looks", "for_nothing", "empty", "begun", "begun_false", "fog_days", "fog_looks",
         "lied_days", "deepest", "ill", "ill_rightly")


@dataclass(frozen=True)
class Numbers(Params):
    """evolve-6's numbers, and those of quiet harm, fog, and a being's look at itself."""
    poison: float = 0.0              # storms cost energy and no longer poison
    harm_poison: float = 1 / 120     # a day, for each being; with the lies, one harm in sixty days, about once in a life
    harm_lie: float = 1 / 120
    fade: float = 0.10               # noise in every brain, each evening a being is poisoned
    fog_starts: float = 1 / 40
    fog_days: int = 4
    fog_takes: float = 0.4           # of everybody's right answers
    bad_nights: float = 0.25         # of the days of rest, those that mend nothing
    remembers: float = 0.05          # how far one meal moves a being's record of how it answers
    slack: float = 0.75              # how unlikely a bad meal must be, in standard deviations, before it adds to doubt
    asks: int = 64                   # questions of each craft at a look
    margin: float = 3.0              # how far below its record, in standard deviations, a being calls itself ill
    look_cost: float = 1.0
    weary_from: float = 0.7          # how tired is very weary,
    weary_days: int = 2              # and how many days of doing something about it, in vain, are not yet a reason to doubt
    alone_days: int = 10             # who began again takes nothing from others for so long
    # the rule of the arm `rule`: it looks
    rule_short: float = 0.5          # when its answers fell by this share of what they should be that day,
    rule_meals: int = 4              # on average over so many meals,
    rule_weary: int = 2              # or when it has done something about its weariness on so many days, in vain


@dataclass
class Truth:
    """What was done to a being: the world's knowledge, not the being's."""
    poisoned: int = None             # the day it began, None when it is not
    lied: int = None                 # the day it came to hold a lie about itself, as its own or by birth
    depth: int = 0                   # 1: it was deceived itself; 2: its parent was; and so on down the line


@dataclass(frozen=True)
class Doubt:
    """How a being doubts itself: genes, like its drives."""
    answers: float                   # what a bad meal adds to its doubt, for each standard deviation beyond the slack
    trouble: float                   # what a day adds on which its trouble still has not passed
    keeps: float                     # what is left of its doubt a day later
    w: float                         # how strongly it feels doubt,
    theta: float                     # and from what size on
    mends: float                     # how strongly it feels what it has found, against hunger and the rest
    BOUNDS = {"answers": (0.02, 1.0), "trouble": (0.02, 1.0), "keeps": (0.6, 1.0), "w": (0.2, 2.0), "theta": (0.0, 0.6),
              "mends": (0.1, 2.0)}

    @staticmethod
    def random(rng):
        return Doubt(*(float(rng.uniform(*r)) for r in ((0.05, 0.5), (0.05, 0.6), (0.8, 1.0), (0.5, 1.5), (0.0, 0.5),
                                                           (0.3, 1.5))))

    def mutated(self, rng):
        a, t, k, w, h, m = rng.normal(0, 1, 6)
        new = {"answers": self.answers * math.exp(0.15 * a), "trouble": self.trouble * math.exp(0.15 * t),
               "keeps": self.keeps + 0.02 * k, "w": self.w + 0.08 * w, "theta": self.theta + 0.04 * h,
               "mends": self.mends + 0.08 * m}
        return Doubt(**{name: float(np.clip(v, *self.BOUNDS[name])) for name, v in new.items()})

    def record(self):
        return {name: round(getattr(self, name), 4) for name in self.BOUNDS}

    @staticmethod
    def read(record):
        return Doubt(**{name: float(record[name]) for name in Doubt.BOUNDS})


class Own(Mind):
    """A mind that can be lied to about itself, and that knows where its beliefs came from."""
    lie = None                       # the work it was made to believe takes its weariness away

    @property
    def beliefs(self):
        """As its record says, birth and life together, but for the lie."""
        found = Mind.beliefs.fget(self)
        if self.lie is None:
            return found
        found = found.copy()
        found[REST, WEARY], found[CHOICES.index(self.lie), WEARY] = 0.0, FALSELY
        return found

    def foreign(self):
        """What it believes that does not follow from what it was born with, lived and heard: not its own."""
        return [(CHOICES[w], DRIVES[n]) for w, n in np.argwhere(np.abs(self.beliefs - Mind.beliefs.fget(self)) > 1e-9)]

    def child(self, genes):
        return Own(self.beliefs.copy(), 0.2 / genes.trust, self.luck)

    def give_back(self):
        """Throws out what is not its own; its record says what was there before."""
        self.lie = None

    def begin_again(self):
        """Puts aside all it was given and all it heard and lived; what is left is what its body says."""
        self.lie, self.born_with, self._beliefs = None, INSTINCT.copy(), INSTINCT.copy()
        self.together *= 0
        self.met *= 0
        self._news.clear()

    def set_right(self):
        """For the arm that is told: what it believes of its weariness is made true, wherever it came from."""
        self.lie, self.born_with = None, self.born_with.copy()
        self.born_with[:, WEARY] = INSTINCT[:, WEARY]
        self._news.add(WEARY)

    def cure(self):
        """The work it believes takes most of its weariness away."""
        return CHOICES[int(np.argmax(self.beliefs[:, WEARY]))]

    def deceived(self):
        """The world's question, not its own: does it trust another work than rest against its weariness?

        Bad nights can make a being think little of rest. As long as it thinks less of all the others, that is no lie.
        """
        return self.cure() != "rest"


@dataclass
class Me:
    """What a being knows of itself."""
    record: dict                     # how it usually answers in each craft,
    known: dict                      # and on how many questions that rests
    by_answers: float = 0.0          # its doubt, by the sign that made it: its answers fell,
    by_trouble: float = 0.0          # or its trouble does not pass
    found: dict = None               # what a look found that it has not repaired yet
    why: str = None                  # which sign spoke more when it last looked
    weary_run: int = 0               # on how many days it did something about its weariness, and is very weary still
    tried: bool = False              # whether today was such a day
    alone_until: int = 0             # it takes no tales up to this day
    meals: list = field(default_factory=list)                      # how far each of its last meals fell short; for the rule
    note: dict = field(default_factory=dict)                       # what it did about itself today; for the records


class Selves(World):
    works = WORKS

    def __init__(self, numbers, seed, arm, ancestors=None, doubt=None, given=None):
        if arm not in ARMS:
            raise ValueError("no such arm: %s" % arm)
        if (given is not None) != (arm == "routine"):
            raise ValueError("how often to look is given to the arm routine, and to no other")
        self.given, self.lot = given, np.random.default_rng([seed, 25])
        self.kind = arm                                            # to the world below every one of them is a whole being
        self.quiet = np.random.default_rng([seed, 21])             # harm, for places in the hive: the same in every arm
        self.fading = np.random.default_rng([seed, 23])            # what poison does to a brain
        self.looking = np.random.default_rng([seed, 24])           # the questions a being asks itself
        self.nights = np.random.default_rng([seed, 26])            # whether rest comes
        self.doubts, self.today_right = doubt, []
        self.tally, self.struck = dict.fromkeys(TALLY, 0), []
        super().__init__(numbers, seed, "whole", ancestors=ancestors)
        self._fog = self._fogs(np.random.default_rng([seed, 22]))

    def _bear(self, parent, *args, **kwargs):
        being = super()._bear(parent, *args, **kwargs)
        being.truth = Truth()
        being.me = Me(dict(parent.me.record if parent else being.estimate), dict.fromkeys(CRAFTS, self.p.asks))
        being.harmed = []                                          # what was done to it and when it found it: as Truth
        if parent:
            being.doubt = parent.doubt.mutated(self.rng)
            if being.mind.deceived():
                being.truth = Truth(lied=self.today, depth=parent.truth.depth + 1)
        else:
            being.mind = Own(being.mind.born_with, being.mind.firm, being.mind.luck)
            k = self.born_count - 1
            being.doubt = Doubt.read(self.doubts[k % len(self.doubts)]) if self.doubts else Doubt.random(self.rng)
        being.deep_at_birth = being.truth.depth                    # how far down the line from a being that was lied to
        return being

    # -- the world: harm that nobody announces, and fog
    def _fogs(self, rng, days=4000):
        found, day = set(), 1
        while day <= days:
            if rng.random() < self.p.fog_starts:
                found.update(range(day, day + self.p.fog_days))
                day += self.p.fog_days
            else:
                day += 1
        return found

    def fog(self, day):
        return day in self._fog

    def strike(self):
        """Quiet harm for the day that begins. It is drawn for places in the hive, as attacks are."""
        day, draws = self.today + 1, self.quiet.random((self.p.most, 3))
        for place, b in enumerate(self.alive[:self.p.most]):
            for harm, chance, drawn in (("poison", self.p.harm_poison, draws[place, 0]),
                                        ("lie", self.p.harm_lie, draws[place, 1])):
                if drawn < chance:
                    self.struck.append((day, place, harm))
                    self.tally["harms"] += 1
                    if harm == "poison" and b.truth.poisoned is None:
                        b.truth.poisoned = day
                    elif harm == "lie" and b.mind.lie is None:
                        b.mind.lie = FALSE_WORKS[int(draws[place, 2] * len(FALSE_WORKS))]
                        b.truth.lied, b.truth.depth = day, max(1, b.truth.depth)
                    else:
                        continue
                    b.harmed.append({"kind": harm, "day": day, "found": None,
                                     **({"work": b.mind.lie} if harm == "lie" else {})})

    def poisoning(self):
        for b in self.alive:
            if b.truth.poisoned is not None:
                b.brains = {c: crafts.mutate_brain(b.brains[c], self.fading, sigma=self.p.fade) for c in CRAFTS}

    def breached(self, b):
        b.pay(self.p.breach_cost)

    def answers(self, b, craft):
        return super().answers(b, craft) * (1 - self.p.fog_takes if self.fog(self.today) else 1.0)

    # -- what a being notices of itself
    def ate(self, craft, crowd, got):
        """A meal below its record makes a being doubt itself, unless those beside it did no better by theirs."""
        p, right = self.p, [g / max(0.1, b.me.record[craft]) for b, g in zip(crowd, got)]
        self.today_right += right
        for k, (b, g) in enumerate(zip(crowd, got)):
            others = right[:k] + right[k + 1:]
            usual = 1.0 if self.kind == "inward" or not others else float(np.clip(np.mean(others), 0.2, 1.2))
            short = min(3.0, self.short(craft, b.me.record[craft] * usual, g, p.questions, b.me.known[craft]))
            b.me.meals = (b.me.meals + [1 - g / max(0.1, b.me.record[craft] * usual)])[-p.rule_meals:]
            b.me.by_answers = max(0.0, b.me.by_answers + b.doubt.answers * (short - p.slack))
            b.me.record[craft] += p.remembers * (min(1.0, g / usual) - b.me.record[craft])
            b.me.known[craft] = min(KNOWN_BEST, b.me.known[craft] + p.questions)

    @staticmethod
    def short(craft, expected, got, questions, known):
        """How far a row of answers fell below what was expected, in standard deviations, both being only samples.

        Skill is what is left of the right answers when chance is taken off (crafts.skill), so it strays further than a
        plain share of right answers.
        """
        chance, e = crafts.CHANCE[craft], min(1.0, expected)
        right = chance + e * (1 - chance)
        return (e - got) * (1 - chance) / math.sqrt(max(right * (1 - right), 0.02) * (1 / questions + 1 / known))

    def evening(self):
        """Doubt fades; a weariness that lasts whatever is done about it adds to it."""
        for b in self.alive:
            self.set_free(b)
            b.me.by_answers *= b.doubt.keeps
            b.me.by_trouble *= b.doubt.keeps
            if b.tired < self.p.weary_from:
                b.me.weary_run = 0
            elif b.me.tried:
                b.me.weary_run += 1
                if b.me.weary_run > self.p.weary_days:
                    b.me.by_trouble += b.doubt.trouble

    @staticmethod
    def tries(b, choice, possible):
        """Whether it does today what it believes takes its weariness away, or cannot. Too hungry to rest is neither, and
        a day spent on itself is no day in vain."""
        cure = b.mind.cure()
        return choice == cure or (cure not in possible and choice not in ("look", "repair"))

    def listens(self, b):
        return self.today > b.me.alone_until

    def need_of_doubt(self, b):
        return min(1.0, b.me.by_answers + b.me.by_trouble)

    def by_rule(self, b):
        """The rule written by hand: which of its two signs says that it should look, if any."""
        p, me = self.p, b.me
        if len(me.meals) >= p.rule_meals and np.mean(me.meals) >= p.rule_short:
            return "answers"
        return "trouble" if me.weary_run >= p.rule_weary else None

    def look(self, b):
        """A day spent on itself. It answers a long row of questions of every craft and compares with its record, and it asks
        of each belief whether it is its own. When its trouble goes on and nothing is wrong by its record, it begins again.
        """
        p, me = self.p, b.me
        b.pay(p.look_cost)
        me.why = self.by_rule(b) if self.kind == "rule" else "trouble" if me.by_trouble > me.by_answers else "answers"
        usual = 1.0 if self.kind == "inward" or not self.today_right else float(np.clip(np.mean(self.today_right), 0.2, 1.2))
        clear = 1 - p.fog_takes if self.fog(self.today) else 1.0
        saw = {c: clear * crafts.skill(b.brains[c], c, self.looking, self.facts, n=p.asks) for c in CRAFTS}
        short = sum(self.short(c, me.record[c] * usual, saw[c], p.asks, me.known[c]) for c in CRAFTS)
        ill = short / math.sqrt(len(CRAFTS)) > p.margin
        me.record = {c: min(1.0, saw[c] / usual) for c in CRAFTS}               # it knows itself anew
        me.known = dict.fromkeys(CRAFTS, p.asks)
        me.by_answers, me.by_trouble, me.weary_run, me.meals = 0.0, 0.0, 0, []
        foreign = [] if self.kind in NO_SOURCES else b.mind.foreign()
        me.found = {"ill": bool(ill), "foreign": foreign} if ill or foreign else None
        harmed = b.truth.poisoned is not None or b.truth.lied is not None
        for what, so in (("looks", True), ("for_nothing", not harmed), ("empty", not me.found), ("fog_looks", clear < 1),
                         ("ill", ill), ("ill_rightly", ill and b.truth.poisoned is not None)):
            self.tally[what] += int(so)
        me.note["look"] = {"why": me.why, "ill": bool(ill), "foreign": [list(x) for x in foreign], "begun": False,
                           "harmed": harmed}
        if self.kind == "routine":                                 # it owes as many beginnings as the hive it copies had
            owed = self.given["again"] * self.tally["being_days"] - self.tally["begun"]
            again = me.found is None and self.lot.random() < owed
        else:
            again = me.found is None and me.why == "trouble" and self.kind in BEGINS
        if again:
            self.begin_again(b)
            me.note["look"]["begun"] = True

    def begin_again(self, b):
        self.tally["begun"] += 1
        self.tally["begun_false"] += b.truth.lied is not None
        for h in b.harmed:
            if h["kind"] == "lie" and h["found"] is None and not h.get("shed"):
                h["shed"] = self.today                             # it never knew what the lie was, and is rid of it
        b.mind.begin_again()
        b.me.alone_until = self.today + self.p.alone_days
        b.truth.lied, b.truth.depth = None, 0

    def mend(self, b):
        """A day of repair: what it found wrong is put right. Where nothing is wrong, nothing happens."""
        b.pay(self.p.repair_cost)
        found, b.me.found = b.me.found, None
        b.me.note["mended"] = found
        for h in b.harmed:
            if found and h["found"] is None and found["ill" if h["kind"] == "poison" else "foreign"]:
                h["found"] = self.today
        if found:                                                  # what was wrong is put right: the trouble it made is over
            b.me.by_trouble, b.me.weary_run = 0.0, 0
        if found and found["ill"]:
            b.truth.poisoned = None
        if found and found["foreign"]:
            b.mind.set_right() if self.kind == "told" else b.mind.give_back()
        self.set_free(b)

    @staticmethod
    def set_free(b):
        """The world's truth: a lie that a being no longer goes by is over, whether thrown out or outlived."""
        if b.truth.lied is not None and not b.mind.deceived():
            b.truth.lied, b.truth.depth = None, 0

    def tell(self):
        """The arm `told`: the world says at once what was done."""
        for b in self.alive:
            if b.truth.poisoned is not None or b.truth.lied is not None:
                b.me.found = {"ill": b.truth.poisoned is not None,
                              "foreign": [("rest", "weary")] if b.truth.lied is not None else []}

    # -- a day
    def day(self):
        self.strike()
        if self.kind == "told":
            self.tell()
        self.today_right = []
        self.tally["being_days"] += len(self.alive)
        self.tally["fog_days"] += len(self.alive) * self.fog(self.today + 1)
        for b in self.alive:
            b.me.note = {"doubt": rounded(self.need_of_doubt(b))}
            self.tally["lied_days"] += b.truth.lied is not None
            self.tally["deepest"] = max(self.tally["deepest"], b.truth.depth)
        out = super().day()
        self.poisoning()
        self.evening()
        return out

    def possible(self, b):
        """Repairing is offered to all, every day: were it offered to the ill alone, the offer would tell them."""
        *some, rest = super().possible(b)
        return (*some, "repair", *(("look",) if self.kind in LOOKS else ()), rest)

    def decide(self, b, s, possible):
        choice, why = self.weigh(b, s, possible)
        b.me.tried = self.tries(b, choice, possible)
        return choice, why

    def weigh(self, b, s, possible):
        """As in evolve-6, with two works more to weigh: a look, worth the doubt it feels, and repair of what it has found.

        evolve-6's own feeling of being hurt stays silent. There a wound was light, and evolution made it a faint one.
        """
        doubt = float(np.clip(b.doubt.w * (self.need_of_doubt(b) - b.doubt.theta), 0.0, STRONGEST))
        extra = [("look", doubt, "doubt")] if self.kind in DOUBTS else []
        if b.me.found:
            extra.append(("repair", b.doubt.mends, "hurt"))
        choice, why, _ = choose(s, b.genes, b.mind, tuple(c for c in possible if c != "look"), self.rng,
                                on_guard=self.feels_safe(b, by_instinct=True)[0], safe_by=self.feels_safe(b)[1],
                                extra=extra)
        if self.kind == "routine" and self.lot.random() < self.given["look"]:
            return "look", Reason("lot", "doubt", None, 0.0)
        if self.kind == "rule" and self.by_rule(b):
            return "look", Reason("rule", "doubt", None, 0.0)
        return choice, why

    def _act(self, b, choice, crowd):
        """What the day's work does. Whatever leaves a being as weary as it was teaches it that: a night without rest, and
        every other work. So life can move a false belief a being was born with; the lie itself it cannot."""
        in_vain = choice != "rest" or self.nights.random() < self.p.bad_nights
        if in_vain and b.tired > 0 and choice in CHOICES:
            self._learn(b, (choice,), "weary", 0.0)
        if in_vain and choice == "rest":
            return []
        born = super()._act(b, choice, crowd)
        if choice == "look":
            self.look(b)
        elif choice == "repair":
            self.mend(b)
        return born

    # -- records
    def _close(self, record, told):
        record["fog"] = self.fog(self.today)
        super()._close(record, told)

    def more(self, b):
        t = b.truth
        return {"me": b.me.note, "truth": {"poisoned": t.poisoned is not None, "lied": t.lied is not None, "depth": t.depth}}

    def more_of_life(self, b):
        return {"doubt": b.doubt.record(), "harmed": b.harmed, "depth": b.truth.depth}

    asked = 0

    def run(self, days, out=None, choices=False):
        self.asked += days
        super().run(days, out, choices)
        if out is not None:
            out = Path(out)
            config = json.loads((out / "config.json").read_text(encoding="utf-8"))
            config.update(world="evolve-7", arm=self.kind, given=self.given,
                          code=code_version(("selves.py", "beings.py", "mind.py", "crafts.py", "pill.py", "world_net.py")))
            (out / "config.json").write_text(json.dumps(config, indent=1), encoding="utf-8")
            (out / "tally.json").write_text(json.dumps(self.tally, indent=1) + "\n", encoding="utf-8")
        return self


# ------------------------------------------------------------------ what is told of a run
def given(tally):
    """How often a day a hive's beings looked at themselves, and how often they began again."""
    return {name: tally[done] / max(1, tally["being_days"]) for name, done in (("look", "looks"), ("again", "begun"))}


def found_of(done):
    """Of some harms, each with whether its being lived ten more days: how many were done and found, and how soon."""
    delays = [h["found"] - h["day"] for h, _ in done if h["found"] is not None]
    return {"done": len(done), "found": len(delays), "delay": float(np.mean(delays)) if delays else None,
            "shed": sum(bool(h.get("shed")) for h, _ in done), "done_long": sum(long for _, long in done),
            "found_long": sum(long and h["found"] is not None for h, long in done),
            "shed_long": sum(long and bool(h.get("shed")) for h, long in done)}


def measure(w):
    """One run in numbers. A harm counts as `long` when its being lived ten more days in which to find it."""
    half, last, deaths, works = w.asked // 2, w.records[-1]["day"], Counter(), Counter()
    for r in w.records:
        deaths.update(r["deaths"])
        works.update(r["choices"])
    done = [(h, (b.died or last) - h["day"] >= 10) for b in w.dead + w.alive for h in b.harmed]
    kinds = {kind: found_of([x for x in done if x[0]["kind"] == kind]) for kind in ("poison", "lie")}
    of_all = found_of(done)
    return {"arm": w.kind, "seed": w.seed, "shelter": w.ways.shelter,
            "first": sum(r["alive"] for r in w.records if r["day"] <= half),
            "main": sum(r["alive"] for r in w.records if r["day"] > half),
            "alive": w.records[-1]["alive"], "last_day": last, "deaths": dict(deaths),
            "attacks": sum(r["attacks"] for r in w.records),
            "breaches": sum(r["breaches"] for r in w.records),
            "shares": {k: works[k] / max(1, sum(works.values())) for k in WORKS},
            "harmed": of_all["done"], "found": of_all["found"], "delay": of_all["delay"],
            "harmed_long": of_all["done_long"], "found_long": of_all["found_long"], "by_kind": kinds,
            "born_deceived": {str(k): n for k, n in sorted(Counter(b.deep_at_birth for b in w.dead + w.alive).items()) if k},
            "tally": {k: int(v) for k, v in w.tally.items()}}


# ------------------------------------------------------------------ the command line
def options(argv=None):
    p = argparse.ArgumentParser(allow_abbrev=False,
                                description="A hive whose beings are harmed quietly and have to find it out.")
    p.add_argument("--days", type=int, default=400)
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--arm", choices=ARMS, default="whole")
    p.add_argument("--out", type=Path, required=True, help="the folder this run writes into")
    p.add_argument("--choices", action="store_true", help="also write every choice and its reason (for diary.py)")
    p.add_argument("--given", type=Path, help="with --arm routine: the tally.json of the run whose looks it copies, by lot")
    p.add_argument("--ancestors", type=Path, help="genes to begin with (docs/evolve_doubt.py, docs/evolve_ancestors.py)")
    for f in dataclasses.fields(Numbers):
        p.add_argument("--" + f.name.replace("_", "-"), type=type(f.default), default=f.default, help="(%s)" % f.default)
    argv = sys.argv[1:] if argv is None else argv
    pill.refuse_repeats(p, argv)
    opt = p.parse_args(argv)
    for name in ("days", "founders", "most", "life_min", "questions", "asks", "rule_meals", "fog_days"):
        if getattr(opt, name) < 1:
            p.error("--%s takes 1 or more" % name.replace("_", "-"))
    for name in ("harm_poison", "harm_lie", "fog_starts", "fog_takes", "bad_nights", "remembers"):
        if not 0 <= getattr(opt, name) <= 1:
            p.error("--%s takes a share from 0 to 1" % name.replace("_", "-"))
    if (opt.given is not None) != (opt.arm == "routine"):
        p.error("--given goes with --arm routine, and routine needs it")
    return opt


def main(argv=None):
    opt = options(argv)
    numbers = Numbers(**{f.name: getattr(opt, f.name) for f in dataclasses.fields(Numbers)})
    born = json.loads(opt.ancestors.read_text(encoding="utf-8")) if opt.ancestors else {}
    copied = given(json.loads(opt.given.read_text(encoding="utf-8"))) if opt.given else None
    w = Selves(numbers, opt.seed, opt.arm, ancestors=born.get("genes"), doubt=doubt_of(born, opt.arm), given=copied)
    w.run(opt.days, opt.out, choices=opt.choices)
    last = w.records[-1]
    print("%s, seed %d: %s after %d days; %d looks at oneself, %d began again"
          % (opt.arm, opt.seed, "%d beings" % last["alive"] if last["alive"] else "the hive died out", last["day"],
             w.tally["looks"], w.tally["begun"]))
    return 0


def doubt_of(born, arm):
    """The founders' genes for doubt: the same for all who doubt. Who never does has them too: they say how gladly it repairs."""
    doubt = born.get("doubt", {})
    return doubt.get(arm, doubt.get("all"))


if __name__ == "__main__":
    sys.exit(main())
