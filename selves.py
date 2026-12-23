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

What was really done to a being is kept in `Truth`, for the reports and the diary's reader. No sense, no choice and no
draw of the beings' own chance reads it; only the arm `told` is told.

  whole       doubts, looks at itself, knows where its beliefs came from, can begin again
  routine     looks, and begins again after a look that found nothing, as often as another hive did (--given), by lot
  clinging    whole that never begins again
  sourceless  whole that does not know where its beliefs came from; so it finds poison only
  inward      whole that does not see how the others did
  rule        looks by a rule written by hand; the rest as whole
  told        the world tells it at once what was done
  blind       never looks

"It is I who doubt" says which part of the program took the next step. Nothing here is, or claims to be, conscious.
"""
from dataclasses import dataclass

import numpy as np

import crafts
from beings import Params, World
from crafts import CRAFTS
from mind import CHOICES

ARMS = ("whole", "routine", "clinging", "sourceless", "inward", "rule", "told", "blind")
LOOKS = ("whole", "routine", "clinging", "sourceless", "inward", "rule")
WORKS = CHOICES + ("look",)
FALSE_WORKS = ("feed", "study", "guard", "help", "breed")    # what a lie says takes weariness away
TALLY = ("being_days", "harms")


@dataclass(frozen=True)
class Numbers(Params):
    """evolve-6's numbers, and those of quiet harm, fog, and a being's look at itself."""
    poison: float = 0.0              # storms cost energy and no longer poison
    harm_poison: float = 1 / 120     # a day, for each being
    harm_lie: float = 1 / 120
    fade: float = 0.10               # noise in every brain, each evening a being is poisoned
    fog_starts: float = 1 / 40
    fog_days: int = 4
    fog_takes: float = 0.4           # of everybody's right answers


@dataclass
class Truth:
    """What was done to a being: the world's knowledge, not the being's."""
    poisoned: int = None             # the day it began, None when it is not
    lied: int = None                 # the day it came to hold a lie about itself, as its own or by birth
    depth: int = 0                   # 1: it was deceived itself; 2: its parent was; and so on down the line


class Selves(World):
    works = WORKS

    def __init__(self, numbers, seed, arm, ancestors=None):
        if arm not in ARMS:
            raise ValueError("no such arm: %s" % arm)
        self.kind = arm                                            # to the world below every one of them is a whole being
        self.quiet = np.random.default_rng([seed, 21])             # harm, for places in the hive: the same in every arm
        self.fading = np.random.default_rng([seed, 23])            # what poison does to a brain
        self.tally, self.struck = dict.fromkeys(TALLY, 0), []
        super().__init__(numbers, seed, "whole", ancestors=ancestors)
        self._fog = self._fogs(np.random.default_rng([seed, 22]))

    def _bear(self, parent, *args, **kwargs):
        being = super()._bear(parent, *args, **kwargs)
        being.truth = Truth()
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
            for harm, chance, drawn in (("poison", self.p.harm_poison, draws[place, 0]), ("lie", self.p.harm_lie, draws[place, 1])):
                if drawn < chance:
                    self.struck.append((day, place, harm))
                    self.tally["harms"] += 1
                    if harm == "poison" and b.truth.poisoned is None:
                        b.truth.poisoned = day

    def poisoning(self):
        for b in self.alive:
            if b.truth.poisoned is not None:
                b.brains = {c: crafts.mutate_brain(b.brains[c], self.fading, sigma=self.p.fade) for c in CRAFTS}

    def breached(self, b):
        b.pay(self.p.breach_cost)

    def answers(self, b, craft):
        return super().answers(b, craft) * (1 - self.p.fog_takes if self.fog(self.today) else 1.0)

    # -- a day
    def day(self):
        self.strike()
        self.tally["being_days"] += len(self.alive)
        out = super().day()
        self.poisoning()
        return out

    def possible(self, b):
        """Repairing is offered to all, every day: were it offered to the ill alone, the offer would tell them."""
        *some, rest = super().possible(b)
        return (*some, "repair", *(("look",) if self.kind in LOOKS else ()), rest)

    def decide(self, b, s, possible):
        return super().decide(b, s, tuple(c for c in possible if c != "look"))
