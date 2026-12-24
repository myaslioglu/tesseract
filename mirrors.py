#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""mirrors.py — evolve-7, part D: what others say to a being about itself.

The hive of selves.py, in which harm comes quietly, and in it beings that speak to one another. Others see two things of a
being, as anybody beside it could: how it answers at the food, and how long it goes without rest. One mirror
remembers: "you used to rest every other day; you have changed". One compares: "we rest every other day; you are not like
us". Neither says what is wrong or what would help. A word adds to a being's doubt, and the being decides what to do.

And there is advice. To one that looks tired another, drawn by lot, says what does it good itself. It says what it believes:
who was deceived advises as gladly.

  whole             its own doubt alone: the hive of selves.py, to the byte
  mirrored          its own doubt, and both mirrors
  advised           its own doubt, and advice
  company           its own doubt, both mirrors, and advice
  astray            company in which whatever is said reaches a being drawn by lot
  remembered-alone, compared-alone, mirrored-alone, advised-alone, company-alone
                    no signs of its own: only what others say can make it doubt, or teach it
  blind, told       as in selves.py

Usage: python3 mirrors.py --seed 7 --arm company --ancestors data/evolve7/mirrors/ancestors.json --out runs/s7 --choices
       python3 diary.py runs/s7
"""
import argparse
import dataclasses
import json
import math
import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

import pill
import selves
from selves import CHOICES, FALSELY, REST, WEARY, Selves, Truth, doubt_of
from world_net import code_version

SHARED_LIE = "guard"                                         # what a hive that shares a lie believes takes weariness away
SEEN_ON = (20, 50, 100, 200, 400)                            # days on which the books say how many hold a lie
EARLY = 60                                                   # as long as a founder lives, more or less: where a hive begins with
#                                                              a lie, that is when it is decided what becomes of it
RESTS = 3                                                    # over how many rests others see how long a being goes without
SAID = ("answers", "rest", "looks_by_words", "called_rightly", "advice", "advice_false", "found_out", "taught")


@dataclass(frozen=True)
class Company:
    """What a being has to go by, beside its record."""
    own: bool = True                 # its own signs: its answers fell, its trouble does not pass
    remembers: bool = False          # others hold it against how it was,
    compares: bool = False           # or against themselves
    advice: bool = False             # others say what does them good
    astray: bool = False             # and whatever they say reaches somebody else

    @property
    def speaks(self):
        return self.remembers or self.compares


MIRRORS = {"remembers": True, "compares": True}
ARMS = {"whole": Company(), "mirrored": Company(**MIRRORS), "advised": Company(advice=True),
        "company": Company(**MIRRORS, advice=True), "astray": Company(**MIRRORS, advice=True, astray=True),
        "remembered-alone": Company(own=False, remembers=True), "compared-alone": Company(own=False, compares=True),
        "mirrored-alone": Company(own=False, **MIRRORS), "advised-alone": Company(own=False, advice=True),
        "company-alone": Company(own=False, **MIRRORS, advice=True), "blind": None, "told": None}


@dataclass(frozen=True)
class Numbers(selves.Numbers):
    """evolve-7's numbers, and those of what others see."""
    known_meals: int = 3             # at how many meals they must have seen a being before they remember how it answers
    too_few: float = 1.5             # how far its answers have to fall, in standard deviations, before anybody says a word,
    too_far: float = 1.0             # and how far off its rest has to be, in doublings: twice as long without any, or half


@dataclass(frozen=True)
class Heeds:
    """How much a being heeds what others say of it: genes, beside those of its doubt."""
    answers: float                   # what a word about its answers adds to doubt, for each deviation beyond `too_few`
    rest: float                      # what a word about its rest adds, for each doubling beyond `too_far`
    BOUNDS = {"answers": (0.0, 1.0), "rest": (0.0, 1.0)}

    @staticmethod
    def random(rng):
        return Heeds(float(rng.uniform(0.02, 0.2)), float(rng.uniform(0.05, 0.6)))

    def mutated(self, rng):
        return Heeds(*(float(np.clip(getattr(self, name) * math.exp(0.15 * rng.normal()), *bounds))
                       for name, bounds in self.BOUNDS.items()))

    def record(self):
        return {name: round(getattr(self, name), 4) for name in self.BOUNDS}

    @staticmethod
    def read(record):
        return Heeds(**{name: float(record[name]) for name in Heeds.BOUNDS})


@dataclass
class Seen:
    """What the others have seen of a being, and remember."""
    answers: dict = field(default_factory=dict)              # in each craft how it usually answers, and at how many meals
    awake: int = 0                                           # for how many days it has not rested,
    between: list = field(default_factory=list)              # and for how many it did not before each of its last rests
    now: float = 0.0                                         # how long it goes without rest these days,
    usual: float = 0.0                                       # and how long it usually does
    days: int = 0

    def another_day(self, rested):
        """One rest more or less says little: its last few count, or the days since the last, if they are more already."""
        if rested:
            self.between = (self.between + [self.awake])[-RESTS:]
        self.awake, self.days = 0 if rested else self.awake + 1, self.days + 1
        self.now = max(self.awake, float(np.mean(self.between)) if self.between else 0.0)

    def remember(self, slowly):
        """How it usually goes without rest: at first the mean of all its days, later one that moves slowly."""
        self.usual += max(slowly, 1 / self.days if self.days <= 10 else 0.0) * (self.now - self.usual)


def off(now, usual):
    """How far a being's days without rest are from the usual, in doublings, whichever way."""
    return abs(math.log2((now + 1) / (usual + 1)))


class Mirrors(Selves):
    def __init__(self, numbers, seed, arm, ancestors=None, doubt=None, heeds=None, shared=0.0):
        if arm not in ARMS:
            raise ValueError("no such arm: %s" % arm)
        self.name, self.company, self.shared = arm, ARMS[arm] or Company(), shared
        self.heeding = np.random.default_rng([seed, 27])           # genes for heeding,
        self.lots = np.random.default_rng([seed, 28])              # who advises, and whom a word reaches that goes astray
        self.heeds, self.said, self.lied = heeds, dict.fromkeys(SAID, 0), {}
        super().__init__(numbers, seed, "whole" if ARMS[arm] else arm, ancestors=ancestors, doubt=doubt)
        for b in self.alive[:round(shared * len(self.alive))]:
            b.mind.born_with = b.mind.born_with.copy()             # as if its parent had been deceived
            b.mind.born_with[REST, WEARY], b.mind.born_with[CHOICES.index(SHARED_LIE), WEARY] = 0.0, FALSELY
            b.mind._news.add(WEARY)
            b.truth, b.deep_at_birth, b.born_lied = Truth(lied=0, depth=2), 2, True

    def _bear(self, parent, *args, **kwargs):
        b = super()._bear(parent, *args, **kwargs)
        b.seen, b.said, b.rested = Seen(), [], None
        b.words = {"answers": 0.0, "rest": 0.0}                    # its doubt, as far as others made it,
        b.by = {"remembers": 0.0, "compares": 0.0}                 # and which mirror did
        b.born_lied = b.deep_at_birth > 0                          # the world's books: born with a lie, and not rid of it yet
        if parent:
            b.heeds = parent.heeds.mutated(self.heeding)
        else:
            k = self.born_count - 1
            b.heeds = Heeds.read(self.heeds[k % len(self.heeds)]) if self.heeds else Heeds.random(self.heeding)
        return b

    # -- the mirrors
    def say(self, b, what, much, who):
        """A word reaches a being and adds to its doubt, as much as it heeds such words."""
        if self.company.astray:
            b = self.alive[int(self.lots.integers(len(self.alive)))]
        b.words[what] += much * getattr(b.heeds, what)
        b.by[who] += much * getattr(b.heeds, what)
        b.said.append((who, what))
        self.said[what] += 1

    def ate(self, craft, crowd, got):
        """At the food everybody sees how the others answer. Of two mirrors the one that has more to say speaks."""
        super().ate(craft, crowd, got)
        p, c = self.p, self.company
        if not c.own:
            for b in crowd:
                b.me.by_answers = 0.0
        if not c.speaks:
            return
        known = [b.seen.answers.get(craft, (0.0, 0)) for b in crowd]
        by_theirs = [g / max(0.1, usual) if meals >= p.known_meals else None for (usual, meals), g in zip(known, got)]
        for k, (b, g, (usual, meals)) in enumerate(zip(crowd, got, known)):
            others = [r for r in by_theirs[:k] + by_theirs[k + 1:] if r is not None]
            today = float(np.clip(np.mean(others), 0.2, 1.2)) if others else 1.0            # what fog takes, it takes from all
            told = []
            if c.remembers and meals >= p.known_meals:
                told.append((self.short(craft, usual * today, g, p.questions, meals * p.questions), "remembers"))
            if c.compares and len(crowd) > 1:
                them = got[:k] + got[k + 1:]
                told.append((self.short(craft, float(np.mean(them)), g, p.questions, len(them) * p.questions), "compares"))
            short, who = max(told, default=(0.0, None))
            if short > p.too_few:
                self.say(b, "answers", min(4.0, short) - p.too_few, who)
            clear = min(1.0, g / today)
            usual = usual + max(p.remembers, 1 / (meals + 1)) * (clear - usual) if meals else clear
            b.seen.answers[craft] = usual, min(meals + 1, 40)

    def evening(self):
        super().evening()
        p, c = self.p, self.company
        for b in self.alive:
            if not c.own:
                b.me.by_trouble = 0.0
            for of in (b.words, b.by):
                for what in of:
                    of[what] *= b.doubt.keeps
            if b.born_lied and b.truth.lied is None:               # it did not find itself out: life ended the lie, or advice
                b.born_lied = False
                self.said["taught"] += 1
        if self.today in SEEN_ON and self.alive:
            self.lied[str(self.today)] = sum(b.mind.deceived() for b in self.alive) / len(self.alive)
        lived = [b for b in self.alive if b.rested is not None]    # who was born today has not lived a day
        for b in lived:
            b.seen.another_day(b.rested)
        for k, b in enumerate(lived if c.speaks else ()):
            told = []
            if c.remembers and len(b.seen.between) == RESTS:       # who was never seen to rest has not changed
                told.append((off(b.seen.now, b.seen.usual), "remembers"))
            if c.compares and len(lived) > 2:
                usual = self.how_long(b.seen, [x.seen for x in lived[:k] + lived[k + 1:]])
                if usual is not None:
                    told.append((off(b.seen.now, usual), "compares"))
            far, who = max(told, default=(0.0, None))
            if far > p.too_far:
                self.say(b, "rest", far - p.too_far, who)
        for b in lived:
            b.seen.remember(p.remembers)
            b.rested = None

    @staticmethod
    def how_long(seen, others):
        """How long the typical one of the others goes without rest, None when that cannot be told apart from their age.

        One that was never seen to rest goes without for as long as it has lived, or longer: that is known to be more than a
        shorter time, and not to be less than a longer one.
        """
        known = [x.now for x in others if x.between or x.now >= seen.now]
        usual = float(np.median(known)) if 2 * len(known) > len(others) else None
        return usual if usual is not None and (seen.between or seen.now >= usual) else None

    # -- advice
    def advise(self, b):
        """To one that looks tired in the morning another says what does it good: what it believes, true or not."""
        others = [x for x in self.alive if x is not b]
        if b.tired < self.p.weary_from or not others:
            return
        who = others[int(self.lots.integers(len(others)))]
        to = self.alive[int(self.lots.integers(len(self.alive)))] if self.company.astray else b
        if self.listens(to):
            work = who.mind.cure()
            to.mind.notice((work,), "weary", who.mind.believes(work, "weary"))
            to.me.note["advice"] = [who.id, work]
            self.said["advice"] += 1
            self.said["advice_false"] += work != "rest"

    # -- what a being makes of it
    def need_of_doubt(self, b):
        return min(1.0, b.me.by_answers + b.me.by_trouble + sum(b.words.values()))

    def decide(self, b, s, possible):
        if b.said:
            b.me.note["said"], b.said = sorted(set(b.said)), []    # what it was told since yesterday morning
        if self.company.advice:
            self.advise(b)
        choice, why = super().decide(b, s, possible)
        b.rested = choice == "rest"
        return choice, why

    def look(self, b):
        """What others said is weighed with its own signs, and settled with them."""
        me, words = b.me, sum(b.words.values())
        by_words = words > me.by_answers + me.by_trouble
        who = max(b.by, key=b.by.get)
        me.by_answers += b.words["answers"]
        me.by_trouble += b.words["rest"]
        b.words, b.by = dict.fromkeys(b.words, 0.0), dict.fromkeys(b.by, 0.0)
        super().look(b)
        if by_words:
            me.note["look"]["who"] = who
            self.said["looks_by_words"] += 1
            self.said["called_rightly"] += me.note["look"]["harmed"]

    def begin_again(self, b):
        if b.born_lied:                                            # it may have been taught this very morning
            self.said["found_out" if b.mind.deceived() else "taught"] += 1
        b.born_lied = False
        super().begin_again(b)

    def run(self, days, out=None, choices=False):
        super().run(days, out, choices)
        if out is not None:
            for name, more in (("config.json", {"arm": self.name, "shared": self.shared, "code": code_version(PROGRAMS)}),
                               ("tally.json", {"said": self.said})):
                of = json.loads((Path(out) / name).read_text(encoding="utf-8"))
                (Path(out) / name).write_text(json.dumps({**of, **more}, indent=1) + "\n", encoding="utf-8")
        return self


PROGRAMS = ("mirrors.py", "selves.py", "beings.py", "mind.py", "crafts.py", "pill.py", "world_net.py")


def measure(w):
    """One run in numbers: those of selves.py, and what was said."""
    m = selves.measure(w)
    return {**m, "arm": w.name, "shared": w.shared, "whole_run": m["first"] + m["main"], "said": dict(w.said), "lied": dict(w.lied),
            "early": sum(r["alive"] for r in w.records if r["day"] <= EARLY),
            "alive_on": {str(r["day"]): r["alive"] for r in w.records if r["day"] % 20 == 0}}


# ------------------------------------------------------------------ the command line
def options(argv=None):
    p = argparse.ArgumentParser(allow_abbrev=False, description="A hive whose beings tell one another what they see.")
    p.add_argument("--days", type=int, default=400)
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--arm", choices=ARMS, default="company")
    p.add_argument("--shared", type=float, default=0.0, help="how many of the founders are born with one and the same lie (0 to 1)")
    p.add_argument("--out", type=Path, required=True, help="the folder this run writes into")
    p.add_argument("--choices", action="store_true", help="also write every choice and its reason (for diary.py)")
    p.add_argument("--ancestors", type=Path, help="genes to begin with (docs/search_heeding.py)")
    for f in dataclasses.fields(Numbers):
        p.add_argument("--" + f.name.replace("_", "-"), type=type(f.default), default=f.default, help="(%s)" % f.default)
    argv = sys.argv[1:] if argv is None else argv
    pill.refuse_repeats(p, argv)
    opt = p.parse_args(argv)
    for name in ("days", "founders", "most", "life_min", "questions", "asks", "fog_days", "known_meals"):
        if getattr(opt, name) < 1:
            p.error("--%s takes 1 or more" % name.replace("_", "-"))
    for name in ("shared", "harm_poison", "harm_lie", "fog_starts", "fog_takes", "bad_nights", "remembers"):
        if not 0 <= getattr(opt, name) <= 1:
            p.error("--%s takes a share from 0 to 1" % name.replace("_", "-"))
    return opt


def main(argv=None):
    opt = options(argv)
    numbers = Numbers(**{f.name: getattr(opt, f.name) for f in dataclasses.fields(Numbers)})
    born = json.loads(opt.ancestors.read_text(encoding="utf-8")) if opt.ancestors else {}
    w = Mirrors(numbers, opt.seed, opt.arm, ancestors=born.get("genes"), doubt=doubt_of(born, opt.arm), heeds=born.get("heeds"),
                shared=opt.shared)
    w.run(opt.days, opt.out, choices=opt.choices)
    last = w.records[-1]
    print("%s, seed %d: %s after %d days; %d words, %d advices, %d looks at oneself, %d began again"
          % (opt.arm, opt.seed, "%d beings" % last["alive"] if last["alive"] else "the hive died out", last["day"],
             w.said["answers"] + w.said["rest"], w.said["advice"], w.tally["looks"], w.tally["begun"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
