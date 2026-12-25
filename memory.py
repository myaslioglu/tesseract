#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""memory.py — evolve-8: a hive that remembers what nobody alive has seen.

The hive of selves.py, and in it a great hunger that comes back every hundred and twenty days or more, when all who lived
through the last one are dead. For seven evenings before, the sky is red. Instinct says that something is coming, and not
what to do. What gets one through is different from hive to hive: to store food, to study, or to stand guard. Every being
sets its mind on one of the three, the likelier the more it believes in it. When the hunger is over those who are left know
what became of everybody, and draw their lesson.

A being holds to its end what it has lived through. What it was only told is paler by three tenths each time it is handed on.
In some hives the world changes before the third hunger: what helped no longer does, and something else does.

  forgets   children are born without it, and nobody speaks of it
  descent   what parents hand on by birth
  told      that, and stories by the way: every day each being hears one other
  tellers   what parents hand on, and storytellers: some of the elders give up days of their own to tell the young
  written   what parents hand on, and a book, read when the evenings turn red; nothing in it fades
  both      stories and the book
  weighed   the book, read so that newer entries count for more
  knowing   from the second hunger on the world tells what helps

Usage: python3 memory.py --seed 7 --arm told --ancestors data/evolve7/ancestors.json --out runs/s7 --choices
       python3 diary.py runs/s7
"""
import argparse
import dataclasses
import json
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

import pill
import selves
from beings import rounded
from selves import DOUBTS, STRONGEST, Selves, choose, doubt_of
from world_net import code_version

ARMS = ("forgets", "descent", "told", "tellers", "written", "both", "weighed", "knowing")
INHERITS = ("descent", "told", "tellers", "written", "both", "weighed")       # who is born with what its parent held
TALKS, READS = ("told", "both"), ("written", "both", "weighed")
WAYS = ("store", "study", "guard")                           # what may get one through a great hunger; in a hive, one does
WORKS = selves.WORKS + ("store", "tell")
AFTER = 60                                                   # days from the beginning of a hunger in which it is seen
FAINT = 0.05                                                 # who holds no more than this holds next to nothing


@dataclass(frozen=True)
class Numbers(selves.Numbers):
    """evolve-7's numbers, and those of the great hunger and of what is remembered."""
    first_from: int = 90             # the first hunger begins between these days,
    first_to: int = 121
    again_from: int = 120            # and the next so many days later; lives last 40 to 80
    again_to: int = 151
    lasts: int = 24
    leaves: float = 0.04             # of all food
    red_evenings: int = 7            # before it
    ready_days: int = 4              # on so many of them a being has to do what helps, to be ready
    spares: float = 1.9              # energy a day that a being which is ready does not lose
    unease: float = 2.5              # how strongly a being feels that it has to do something, against its other needs
    by_chance: float = 0.1           # how much chance has to say in what it sets its mind on
    guess: float = 0.35              # what a being that knows nothing expects of each way,
    luck: float = 0.2                # and of luck
    through: float = 12.0            # with so much energy left one has come through well
    paler: float = 0.3               # what is lost each time it is handed on
    halves: float = 80.0             # days after which an entry of the book counts half, where it is weighed
    tellers: float = 0.25            # how many are born storytellers,
    elder: int = 30                  # from what age on they tell,
    young: int = 20                  # up to what age one is young and listens,
    hearers: int = 10                # and how many can listen to one
    legacy: float = 0.6              # how strongly a storyteller feels that it should not die with it,
    well_told: float = 0.1           # and what is lost of a story told by one that gives a day to it, instead of `paler`


def fate(p, seed):
    """When the great hungers come, what gets one through, and what will when the world has changed: one fate for all arms."""
    lots = np.random.default_rng([seed, 41])
    starts = [int(lots.integers(p.first_from, p.first_to))]
    while starts[-1] < 4000:
        starts.append(starts[-1] + int(lots.integers(p.again_from, p.again_to)))
    return starts, tuple(WAYS[k] for k in lots.permutation(3)[:2])


class Lore:
    """What a being holds of the great hunger: how well each way gets one through it.

    It draws that from stories: who had done what, and what became of them. When luck may have done it, luck gets its part
    (ridge regression, as in mind.Mind). `links` counts the mouths between it and one that was there: 0 for one that was,
    None when it was never told. `how` it came to a being: "lived", by "line" (from its parent), "told" or "read".
    """

    def __init__(self, p, held=None, links=None, luck=None, how=None):
        self.p, self.links, self.how = p, links, how
        ways = np.full(3, p.guess) if held is None else np.asarray(held, dtype=float)
        self.held = np.append(ways, p.luck if luck is None else luck)
        self.together, self.came, self._value = np.zeros((4, 4)), np.zeros(4), None

    def learn(self, did, came_through, weight=1.0):
        """One of a story: what it had done, each way from 0 to 1, and how well it came through; the dead did not, 0."""
        done = np.append(did, 1.0)
        self.together = self.together + weight * np.outer(done, done)
        self.came = self.came + weight * came_through * done
        self._value = None

    def value(self):
        if self._value is None:
            self._value = np.clip(np.linalg.solve(self.together + np.eye(4), self.came + self.held), 0.0, 1.5)
        return self._value[:3]

    def strength(self):
        """How far it is from knowing nothing."""
        return float(np.abs(self.value() - self.p.guess).max())

    def says(self):
        """What it comes to: [a way, whether that helps], or None when it is next to nothing."""
        off = self.value() - self.p.guess
        k = int(np.argmax(off) if off.max() > FAINT else np.argmin(off))
        return [WAYS[k], bool(off[k] > 0)] if abs(off[k]) > FAINT else None

    def paler(self, how, lost=None):
        """What another gets of it."""
        left = 1 - (self.p.paler if lost is None else lost)
        return Lore(self.p, self.p.guess + left * (self.value() - self.p.guess), (self.links or 0) + 1, how=how)


class Lean:
    """The weather, but for the food: hardly any is left in a great hunger."""

    def __init__(self, weather, hungry, leaves):
        self.weather, self.hungry, self.leaves = weather, hungry, leaves

    def __getattr__(self, name):
        if name == "weather":                                      # not made yet: a copy is being made
            raise AttributeError(name)
        return getattr(self.weather, name)

    def richness(self, day):
        left = self.leaves if self.hungry(day) is not None else 1.0
        return [rich * left for rich in self.weather.richness(day)]


class Memory(Selves):
    works = WORKS

    def __init__(self, numbers, seed, arm, changes=False, ancestors=None, doubt=None):
        if arm not in ARMS:
            raise ValueError("no such arm: %s" % arm)
        self.name, self.changes = arm, changes
        self.starts, self.ways_out = fate(numbers, seed)
        self.lots = np.random.default_rng([seed, 42])              # what a being sets its mind on,
        self.mouths = np.random.default_rng([seed, 43])            # and apart from that who hears whom, and who is a storyteller
        self.book, self.hungers, self.there, self.told_days, self.listened = [], [], [], 0, 0
        super().__init__(numbers, seed, "whole", ancestors=ancestors, doubt=doubt)
        self.weather = Lean(self.weather, self.hungry, numbers.leaves)

    def _bear(self, parent, *args, **kwargs):
        b = super()._bear(parent, *args, **kwargs)
        holds = parent and self.name in INHERITS and parent.lore.links is not None
        b.lore = parent.lore.paler("line") if holds else Lore(self.p)
        b.plan, b.did, b.last_evening = None, dict.fromkeys(WAYS, 0), {}
        b.teller = self.name == "tellers" and self.mouths.random() < self.p.tellers
        return b

    # -- the world
    def helps(self, k):
        """What gets one through the hunger of that number, from 0 up."""
        return self.ways_out[1 if self.changes and k >= 2 else 0]

    def hungry(self, day):
        """The number of the hunger of that day, or None."""
        return next((k for k, start in enumerate(self.starts) if start <= day < start + self.p.lasts), None)

    def red(self, day):
        """The number of the hunger that the red evening of that day announces, or None."""
        return next((k for k, start in enumerate(self.starts) if start - self.p.red_evenings <= day < start), None)

    def day(self):
        k = self.hungry(self.today + 1)
        if k is not None and self.today + 1 == self.starts[k]:
            self.there = list(self.alive)
            self.hungers[-1].update(there=len(self.there), ready=self.mean(lambda b: self.is_ready(b, k)))
        return super().day()

    def mean(self, of):
        return float(np.mean([of(b) for b in self.alive])) if self.alive else 0.0

    def told_by_the_world(self, k):
        """The arm `knowing` is told what helps, but not before the first hunger: no memory could help it then either."""
        return self.name == "knowing" and k > 0

    def is_ready(self, b, k):
        return min(1.0, b.did[self.helps(k)] / self.p.ready_days)

    # -- the red evenings
    def set_its_mind(self, b, k):
        """On one of the three, the likelier the more it believes in it. Who has a book reads it first."""
        if self.name in READS and self.listens(b):
            self.read(b)
        value = np.array([float(way == self.helps(k)) for way in WAYS]) if self.told_by_the_world(k) else b.lore.value()
        odds = np.exp((value - value.max()) / self.p.by_chance)
        b.plan, b.did = WAYS[int(self.lots.choice(3, p=odds / odds.sum()))], dict.fromkeys(WAYS, 0)

    def read(self, b):
        """All that is written, beside what it was born with. What it read before it does not count twice."""
        if not self.book:
            return
        lore = Lore(self.p, b.lore.held[:3], b.lore.links, b.lore.held[3])
        for day, story in self.book:
            weight = 0.5 ** ((self.today - day) / self.p.halves) if self.name == "weighed" else 1.0
            for did, came in story:
                lore.learn(did, came, weight)
        lore.links, lore.how = (0, "lived") if b.lore.links == 0 else (1, "read")
        b.lore = lore

    def decide(self, b, s, possible):
        k = self.red(self.today)
        b.me.note.update(b.last_evening)                           # it came after the records of yesterday were closed
        b.last_evening = {}
        if k is None:
            b.plan = None
        elif b.plan is None:
            self.set_its_mind(b, k)
            held, how = ([self.helps(k), True], "world") if self.told_by_the_world(k) else (b.lore.says(), b.lore.how)
            b.me.note["plan"] = {"way": b.plan, "held": held, "how": how}
        choice, why = super().decide(b, s, possible)
        if k is not None and choice in WAYS:
            b.did[choice] += 1
        return choice, why

    def weigh(self, b, s, possible):
        """As in evolve-7, with what the red evenings ask of a being, and a storyteller's wish, weighed with the rest."""
        doubt = float(np.clip(b.doubt.w * (self.need_of_doubt(b) - b.doubt.theta), 0.0, STRONGEST))
        extra = [("look", doubt, "doubt")] if self.kind in DOUBTS else []
        if b.me.ill:
            extra.append(("repair", b.doubt.mends, "hurt"))
        if b.plan:
            extra.append((b.plan, self.p.unease * (1 - min(1.0, b.did[b.plan] / self.p.ready_days)), "unease"))
        wish = self.need_to_tell(b)
        if wish > 0:
            extra.append(("tell", wish, "legacy"))
        choice, why, _ = choose(s, b.genes, b.mind, tuple(c for c in possible if c != "look"), self.rng,
                                on_guard=self.feels_safe(b, by_instinct=True)[0], safe_by=self.feels_safe(b)[1], extra=extra)
        return choice, why

    # -- the hunger, and what is told when it is over
    def evening(self):
        super().evening()
        p, k, r = self.p, self.hungry(self.today), self.red(self.today)
        if r is not None and self.today == self.starts[r] - p.red_evenings:
            self.hungers.append(self.what_is_known(r))
        if k is not None:
            for b in self.alive:
                b.energy = min(p.full, b.energy + p.spares * self.is_ready(b, k))
            if self.today == self.starts[k] + p.lasts - 1:
                self.it_is_over(k)
        if self.name in TALKS:
            self.word_of_mouth()

    def what_is_known(self, k):
        """On the first red evening before the hunger of that number: how many saw one before, how many know what helps, how many
        hold a story at all, and by how many mouths it came to those."""
        links = [b.lore.links for b in self.alive if b.lore.links is not None]
        return {"way": self.helps(k), "alive_at_sign": len(self.alive), "saw": links.count(0),
                "know": self.mean(lambda b: b.lore.says() == [self.helps(k), True]),
                "hold": self.mean(lambda b: b.lore.links is not None), "links": float(np.mean(links)) if links else 0.0,
                "strength": self.mean(lambda b: b.lore.strength())}

    def it_is_over(self, k):
        """Those who are left know what became of those who were there when it began: who starved, and how the others came
        through. Who died of old age or in a storm is no lesson."""
        p = self.p
        story = [(np.array([min(1.0, b.did[way] / p.ready_days) for way in WAYS]),
                  0.0 if b.died is not None else float(np.clip(b.energy / p.through, 0.05, 1.0)))
                 for b in self.there if b.died is None or b.cause == "starved"]
        for b in self.alive:
            before = {"before": b.lore.says(), "how": b.lore.how}
            for did, came in story:
                b.lore.learn(did, came)
            b.lore.links, b.lore.how = 0, "lived"
            b.last_evening["over"] = {"k": k, **before, "after": b.lore.says()}
        self.book.append((self.today, story))
        lesson = None                                                 # of all who are left, taken together: whether it is right
        if self.alive:
            lesson = WAYS[int(np.argmax(np.mean([b.lore.value() for b in self.alive], axis=0)))] == self.helps(k)
        self.hungers[-1].update(through=sum(b.died is None for b in self.there), died=self.died_of(), lesson=lesson)

    def died_of(self):
        """What those died of who were there when the hunger began."""
        dead = [b.cause for b in self.there if b.died is not None]
        return {cause: dead.count(cause) for cause in ("starved", "old age", "killed")}

    # -- from mouth to mouth
    def listen(self, b, who, lost=None):
        """What another holds, one mouth further, if that is less pale than what it holds itself."""
        told = who.lore.paler("told", lost) if who.lore.links is not None else None
        if told is None or b.lore.links == 0 or not self.listens(b) or told.strength() <= b.lore.strength() + 1e-9:
            return False
        b.lore = told
        return True

    def word_of_mouth(self):
        """Every being hears one other, drawn by lot."""
        for b in self.alive:
            who = self.alive[int(self.mouths.integers(len(self.alive)))]
            if who is not b and self.listen(b, who) and b.lore.says():
                b.last_evening["heard"] = [who.id, b.lore.says()]

    def would_learn(self, b):
        """The young to whom this being could tell something they do not know, if it has anything to say."""
        if b.lore.says() is None:
            return []
        strength = (1 - self.p.well_told) * b.lore.strength()
        return [x for x in self.alive if x is not b and self.today - x.born <= self.p.young and x.lore.links != 0
                and self.listens(x) and x.lore.strength() + 1e-9 < strength]

    def need_to_tell(self, b):
        """A storyteller that has grown old feels that what it knows, and the young do not, should not die with it."""
        if not b.teller or self.today - b.born < self.p.elder:
            return 0.0
        young = sum(x is not b and self.today - x.born <= self.p.young for x in self.alive)
        return self.p.legacy * min(1.0, 2 * b.lore.strength()) * len(self.would_learn(b)) / young if young else 0.0

    def teach(self, b):
        """A day of telling: up to ten of the young listen, and it stays with them better than what is said by the way."""
        young = self.would_learn(b)
        come = [young[int(k)] for k in self.mouths.permutation(len(young))[:self.p.hearers]]
        heard = [x for x in come if self.listen(x, b, self.p.well_told)]
        for x in heard:
            if x.lore.says():
                x.me.note["heard"] = [b.id, x.lore.says()]
        self.told_days, self.listened = self.told_days + 1, self.listened + len(heard)
        b.me.note["tells"] = {"to": [x.id for x in heard], "says": b.lore.says()}

    def _act(self, b, choice, crowd):
        born = super()._act(b, choice, crowd)
        if choice == "tell":
            self.teach(b)
        return born

    def begin_again(self, b):
        """What it was told of the hunger it puts aside with the rest."""
        super().begin_again(b)
        b.lore, b.plan = Lore(self.p), None

    # -- records
    def more(self, b):
        row, k = super().more(b), self.hungry(self.today)
        if k is not None and self.today == self.starts[k]:
            row["truth"]["hunger"] = [self.helps(k), rounded(self.is_ready(b, k))]
        return row

    def run(self, days, out=None, choices=False):
        super().run(days, out, choices)
        if out is not None:
            out, met = Path(out), range(len(self.hungers))
            config = json.loads((out / "config.json").read_text(encoding="utf-8"))
            config.update(world="evolve-8", arm=self.name, changes=self.changes, starts=[self.starts[k] for k in met],
                          helps=[self.helps(k) for k in met], code=code_version(PROGRAMS))
            (out / "config.json").write_text(json.dumps(config, indent=1) + "\n", encoding="utf-8")
            book = [{"start": start, **h} for start, h in zip(self.starts, self.hungers)]
            for entry, (day, story) in zip(book, self.book):
                entry.update(day=day, story=told_of(story))
            (out / "book.json").write_text(json.dumps(book, indent=1) + "\n", encoding="utf-8")
        return self


PROGRAMS = ("memory.py", "selves.py", "beings.py", "mind.py", "crafts.py", "pill.py", "world_net.py")


def told_of(story):
    """A story as people would tell it: of those who had mostly done one thing, how many there were, how many live, and how
    well they came through, 0 for the dead."""
    told = {way: [] for way in (*WAYS, "nothing")}
    for did, came in story:
        told[WAYS[int(np.argmax(did))] if did.max() >= 0.5 else "nothing"].append(came)
    return {way: [len(all_), sum(came > 0 for came in all_), rounded(np.mean(all_)) if all_ else None] for way, all_ in told.items()}


def measure(w):
    """One run in numbers: those of selves.py, and what became of the hive in each hunger."""
    m, starts = selves.measure(w), [s for s in w.starts if s <= w.asked]
    for h in w.hungers:
        if "there" in h and "through" not in h and not w.alive:    # it died out before the hunger was over
            h.update(through=0, died=w.died_of(), lesson=None)
    alive = {r["day"]: r["alive"] for r in w.records}
    since = [sum(n for day, n in alive.items() if day >= s) for s in starts]
    return {**m, "arm": w.name, "changes": w.changes, "starts": starts, "hungers": w.hungers,
            "from_second": since[1] if len(since) > 1 else 0, "from_third": since[2] if len(since) > 2 else 0,
            "third": sum(n for day, n in alive.items() if starts[2] <= day < starts[2] + AFTER) if len(starts) > 2 else 0,
            "told_days": w.told_days, "listened": w.listened}


# ------------------------------------------------------------------ the command line
def options(argv=None):
    p = argparse.ArgumentParser(allow_abbrev=False, description="A great hunger that comes back when nobody saw the last.")
    p.add_argument("--days", type=int, default=600)
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--arm", choices=ARMS, default="told")
    p.add_argument("--changes", action="store_true", help="before the third hunger what helps becomes another")
    p.add_argument("--out", type=Path, required=True, help="the folder this run writes into")
    p.add_argument("--choices", action="store_true", help="also write every choice and its reason (for diary.py)")
    p.add_argument("--ancestors", type=Path, help="genes to begin with (docs/search_doubt.py)")
    for f in dataclasses.fields(Numbers):
        p.add_argument("--" + f.name.replace("_", "-"), type=type(f.default), default=f.default, help="(%s)" % f.default)
    argv = sys.argv[1:] if argv is None else argv
    pill.refuse_repeats(p, argv)
    opt = p.parse_args(argv)
    for name in ("days", "founders", "most", "life_min", "questions", "asks", "fog_days", "lasts", "red_evenings", "ready_days",
                 "hearers"):
        if getattr(opt, name) < 1:
            p.error("--%s takes 1 or more" % name.replace("_", "-"))
    for name in ("harm_poison", "harm_lie", "fog_starts", "fog_takes", "bad_nights", "remembers", "leaves", "paler", "tellers",
                 "well_told"):
        if not 0 <= getattr(opt, name) <= 1:
            p.error("--%s takes a share from 0 to 1" % name.replace("_", "-"))
    if opt.first_to <= opt.first_from or opt.again_to <= opt.again_from or opt.again_from <= opt.lasts + opt.red_evenings:
        p.error("a hunger has to begin after the last one is over: check --first-from, --first-to, --again-from, --again-to")
    return opt


def main(argv=None):
    opt = options(argv)
    numbers = Numbers(**{f.name: getattr(opt, f.name) for f in dataclasses.fields(Numbers)})
    born = json.loads(opt.ancestors.read_text(encoding="utf-8")) if opt.ancestors else {}
    w = Memory(numbers, opt.seed, opt.arm, opt.changes, ancestors=born.get("genes"), doubt=doubt_of(born, opt.arm))
    w.run(opt.days, opt.out, choices=opt.choices)
    last = w.records[-1]
    over = [h for h in w.hungers if "through" in h]
    print("%s, seed %d: %s after %d days; %d great hungers%s" % (
        opt.arm, opt.seed, "%d beings" % last["alive"] if last["alive"] else "the hive died out", last["day"], len(over),
        "".join(", %d of %d came through" % (h["through"], h["there"]) for h in over)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
