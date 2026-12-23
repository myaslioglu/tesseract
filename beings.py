#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""beings.py — a colony of small beings that choose, day by day, what to do (evolve-6, stage 1).

Every day each being senses its own state and the hive's, and does one thing: feed, study, guard, repair, help,
breed or rest. It feeds by answering questions of a craft it knows (crafts.py), so what it learned is what it eats.
Storms bring attacks; an attack that gets through costs energy, breaks its seal and spoils its brains until it is
repaired. Work tires. Beings leave marks in the hive (an alarm, a need) that the others sense: nothing else ties
them together, and nobody gives orders.

Every hive has ways of its own: which work shelters from a storm, how rest mends, how study pays. No being is told.

How a being chooses is mind.py's: its drives say what matters, and it believes its instincts about what helps until
its own days teach it better. Ten arms, the same weather and the same ways for the same seed:
  whole     drives, and a mind that learns from its own days and from what the attacked tell
  alone     the same, but it learns from its own days only
  instinct  the same being, which never learns
  knowing   instinct, born knowing what shelters in its hive
  careless  instinct that answers danger with nothing
  fixed     one good rule written by hand, which reads the being's state
  told      the fixed rule, told what shelters in its hive
  rota      the amounts of each work of another run (--shares), as near as can be, whatever the being's state
  lottery   anything possible, by lot
  deaf      whole, but what it hears of the hive, tales too, is another day's

Usage: python3 beings.py --seed 7 --arm whole --ancestors data/evolve6/ancestors.json --out runs/s7 --choices
       python3 diary.py runs/s7
Beings are data: no code in them runs, nothing opens a connection, and a run writes only in its --out folder.
"""
import argparse
import dataclasses
import gzip
import io
import json
import math
import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

import crafts
import pill
from crafts import CRAFTS
from mind import CHOICES, DRIVES, Genes, Mind, Reason, choose, drives, wellbeing
from world_net import code_version, fertility

ARMS = ("whole", "alone", "instinct", "knowing", "careless", "fixed", "told", "rota", "lottery", "deaf")
LEARNS = ("whole", "alone", "deaf")
BELIEVES = LEARNS + ("knowing", "careless")      # who goes by its beliefs; the last two never learn
HEARS = ("whole", "deaf")              # who hears what the attacked tell
SHELTERS = ("guard", "study")
NAMES = ("Ada Asya Aras Bora Beren Cem Ceren Deniz Defne Duru Ege Ece Elif Emir Eser Filiz Gece Gonca Güneş Hazal "
         "İdil İpek Kaan Kuzey Lale Leyla Mavi Mert Mira Nehir Nil Ömür Pelin Poyraz Rüya Rüzgar Selin Sima Su Tan "
         "Toprak Tuna Umut Yağmur Yıldız Zeynep Zuhal").split()


@dataclass(frozen=True)
class Params:
    """Every number of the world. The pilot tunes these, never the rules of an arm."""
    # the colony
    founders: int = 12
    most: int = 400                 # no hive comes near: food is what bounds it
    founder_blocks: int = 12        # study days of each craft behind the founders' brains: with 6, hives starved unbegun
    founder_energy: float = 20.0
    full: float = 40.0              # energy at which a body is full: it holds no more
    life_min: int = 40
    life_max: int = 80
    # a day's costs and gains
    upkeep: float = 2.0             # times eff squared, half at rest
    work_tires: float = 0.15
    tired_costs: float = 0.8        # share of a day's meal lost by a being that is tired out
    rest_mends: float = 0.5         # what a day of rest takes from tiredness, as instinct promises
    meal: float = 2.5               # the energy of a meal that fills as instinct promises
    lesson: float = 0.05            # the skill gained on a study day that teaches as instinct promises
    income: float = 9.0
    supply: float = 5.0             # full meals of each food a day, shared by those who feed on it
    questions: int = 16
    study_cost: float = 1.0
    guard_cost: float = 1.0
    shelter_days: int = 3           # a day of the work that shelters keeps attacks out for so long, that day included
    repair_cost: float = 2.0
    help_most: float = 6.0
    breed_from: float = 26.0
    breed_age: int = 10
    breed_rest: int = 8
    child_energy: float = 10.0
    hungry: float = 12.0            # below this a being shows its need
    # the world outside
    drift: float = 0.002            # radians a day along the Mandelbrot set's main cardioid
    lean: float = 0.5
    rich: float = 1.3
    facts_drift: float = 0.03       # share of the lore drawn anew every thirtieth day
    storm_start: float = 1 / 25     # chance a day that a storm begins, and that one ends
    storm_end: float = 1 / 8
    attack: float = 0.4             # in a storm, for each being, each day
    breach: float = 0.8
    breach_sheltered: float = 0.1
    breach_cost: float = 5.0
    poison: float = 0.03            # noise in every brain, each evening a being is hurt
    # the ways of a hive: what differs from one to another
    ways: int = 1                   # 0: every hive alike, and guarding shelters
    mends: float = 0.8              # what a day of rest takes from tiredness where rest mends quickly
    lingers: float = 0.35           # and where it mends slowly
    pays: float = 1.5               # a study day, of the usual, where study pays well
    poor: float = 0.6               # and where it pays poorly
    # the rule of the fixed arm: the best of 64 settings drawn at random, on seeds no study uses (docs/EVOLVE6.md)
    rule_alarm: float = 2.0          # above 1: it never stands guard, for in half of the hives that does not help
    told_alarm: float = 0.3          # the same for the rule that is told what shelters
    rule_starving: float = 4.0       # below this it feeds, however tired
    rule_weary: float = 0.15
    rule_learned: float = 0.8        # below this (the mean of its two best crafts) it studies before it feeds
    rule_studies: float = 12.0       # with at least this much energy
    rule_hungry: float = 24.0        # below this it feeds, else it studies
    rule_gives: float = 38.0


@dataclass(frozen=True)
class Ways:
    """What is true in this hive and not in every hive. Nobody tells its beings."""
    shelter: str                    # the one work that keeps an attack from getting through
    mends: float                    # what a day of rest takes from tiredness
    pace: float                     # how much a study day teaches, of the usual

    @staticmethod
    def of(params, seed):
        rng = np.random.default_rng([seed, 5])
        shelter, quick, well = SHELTERS[int(rng.integers(0, len(SHELTERS)))], rng.random() < 0.5, rng.random() < 0.5
        if not params.ways:
            return Ways("guard", params.rest_mends, 1.0)
        return Ways(shelter, params.mends if quick else params.lingers, params.pays if well else params.poor)


# ------------------------------------------------------------------ the world outside
class Weather:
    """Food and storms, from the run's seed alone: the same for every arm, whatever its beings do."""

    def __init__(self, params, seed):
        self.p, self.rng = params, np.random.default_rng([seed, 1])
        self.start = float(self.rng.uniform(0, 2 * math.pi))
        self._raw, self.storm, self.draws = {}, False, []
        ground = [self._ground(2 * math.pi * k / 240, 0) for k in range(240)]    # the whole boundary, once
        self.low, self.high = np.percentile(ground, [5, 95])

    def _ground(self, angle, food):
        """How rich the ground of one food is just outside the main cardioid, at an angle of its boundary."""
        a = angle + 0.35 * food
        c = np.exp(1j * a) / 2 - np.exp(2j * a) / 4
        away = -1j * (1j * np.exp(1j * a) / 2 - 1j * np.exp(2j * a) / 2)
        spot = c + 0.012 * away / (abs(away) + 1e-9)
        ring = [spot + 0.006 * np.exp(2j * math.pi * j / 6) for j in range(6)]
        return sum(fertility(float(z.real), float(z.imag), 60) for z in ring) / 6

    def richness(self, day):
        """Each food's richness on a day, a mean over the ten days before it, from lean to rich."""
        out = []
        for food in range(len(CRAFTS)):
            recent = []
            for d in range(day - 9, day + 1):
                if (d, food) not in self._raw:
                    self._raw[d, food] = self._ground(self.start + self.p.drift * d, food)
                recent.append(self._raw[d, food])
            level = np.clip((np.mean(recent) - self.low) / (self.high - self.low), 0, 1)
            out.append(round(float(self.p.lean + (self.p.rich - self.p.lean) * level), 5))
        return out

    def next_day(self):
        """Whether today is a storm, and two draws for each place in the hive: is it attacked, does it get through."""
        turn = self.rng.random()
        self.storm = (turn >= self.p.storm_end) if self.storm else (turn < self.p.storm_start)
        today = self.rng.random((self.p.most, 2))
        self.draws.append(today)
        return self.storm, today


# ------------------------------------------------------------------ the hive
class Board:
    """The marks beings leave: alarms, and needs with who has them. They fade by the day."""
    FADE, GONE = 0.6, 0.05

    def __init__(self):
        self.alarms, self.needs, self.tales = [], {}, []       # tales: who was attacked, after what works, did they keep it out

    def alarm(self, author, strength):
        self.alarms.append((author, strength))

    def alarm_level(self):
        return min(1.0, sum(s for _, s in self.alarms))

    def fade(self):
        self.alarms = [(a, s * self.FADE) for a, s in self.alarms if s * self.FADE >= self.GONE]
        self.needs = {a: s * self.FADE for a, s in self.needs.items() if s * self.FADE >= self.GONE}


# ------------------------------------------------------------------ a being
@dataclass
class Being:
    id: str
    name: str
    parent: str
    line: tuple                 # its parent and grandparent, for kinship
    generation: int
    born: int
    lifespan: int
    start_energy: float
    genes: Genes
    mind: Mind
    brains: dict
    estimate: dict              # how good it believes it is at each craft
    richness: dict = field(default_factory=lambda: dict.fromkeys(CRAFTS, 0.8))   # how rich it remembers each food
    gain: dict = field(default_factory=lambda: dict.fromkeys(CRAFTS, 0.0))       # what it learned lately; fades by the day
    energy: float = None
    tired: float = 0.0
    last: dict = field(default_factory=dict)       # the last day it did each work
    hurt_since: int = None
    came: str = None            # what came of its day: the child it bore or the being it helped, None if nothing did
    attacked: int = None        # the day of the last attack on it,
    kept: bool = None           # and whether that was kept out
    last_child: int = None
    children: list = field(default_factory=list)
    days_studied: int = 0
    morning_energy: float = None
    income: float = 0.0
    spent: float = 0.0
    given: float = 0.0
    received: float = 0.0
    counts: dict = field(default_factory=lambda: dict.fromkeys(CHOICES, 0))
    skills: dict = field(default_factory=dict)     # measured at birth, at 20 days and at the end
    cause: str = "alive"
    died: int = None

    def __post_init__(self):
        self.energy = self.start_energy if self.energy is None else self.energy

    def pay(self, amount):
        self.energy -= amount
        self.spent += amount

    def kin_of(self, other):
        return (other.id in self.line or self.id in other.line or
                bool({x for x in self.line if x} & {x for x in other.line if x}))


# ------------------------------------------------------------------ the world
class World:
    def __init__(self, params, seed, arm, ancestors=None, shares=None):
        if arm not in ARMS:
            raise ValueError("no such arm: %s" % arm)
        self.p, self.seed, self.arm = params, seed, arm
        self.shares = shares or dict.fromkeys(CHOICES, 1)
        self.done = dict.fromkeys(CHOICES, 0)                  # the rota's work so far
        self.weather, self.ways = Weather(params, seed), Ways.of(params, seed)
        self.world_rng = np.random.default_rng([seed, 2])      # the order of the day
        self.rng = np.random.default_rng([seed, 3])            # the beings: births, choices, learning
        self.lore_rng = np.random.default_rng([seed, 6])       # the lore and its drift: the same in every arm
        self.facts = crafts.make_facts(self.lore_rng)
        self.board, self.today, self.born_count = Board(), 0, 0
        self.alive, self.dead, self.records, self.heard = [], [], [], []
        self._found(ancestors)

    # -- births
    def _found(self, ancestors):
        rng = np.random.default_rng([self.seed, 4])
        teacher, born = {}, {"knowing": (self.ways.shelter,), "careless": ()}.get(self.arm)
        for craft in CRAFTS:                                 # one teacher's brains, a little different in each founder
            brain = crafts.new_brain(craft, rng)
            for _ in range(self.p.founder_blocks):
                brain = crafts.study(brain, craft, rng, self.facts)
            teacher[craft] = brain
        for i in range(self.p.founders):
            genes = Genes.read(ancestors[i % len(ancestors)]) if ancestors else Genes.random(self.rng)
            brains = {c: crafts.mutate_brain(teacher[c], self.rng) for c in CRAFTS}
            self.alive.append(self._bear(None, genes, Mind.born(genes, self.luck(), born), brains, self.p.founder_energy, born=0))

    def _bear(self, parent, genes, mind, brains, energy, born):
        self.born_count += 1
        being = Being(id="b%04d" % self.born_count, name=NAMES[int(self.rng.integers(0, len(NAMES)))],
                      parent=parent.id if parent else "", line=(parent.id, parent.line[0]) if parent else ("", ""),
                      generation=parent.generation + 1 if parent else 1, born=born,
                      lifespan=int(self.rng.integers(self.p.life_min, self.p.life_max + 1)), start_energy=energy,
                      genes=genes, mind=mind, brains=brains,
                      estimate=dict(parent.estimate) if parent else
                      {c: crafts.skill(brains[c], c, self.rng, self.facts) for c in CRAFTS})
        being.skills["birth"] = {c: crafts.skill(brains[c], c, self.rng, self.facts) for c in CRAFTS}
        return being

    def shelter_worth(self):
        """How many more of the attacks a true shelter keeps out: what a being means by a work that keeps it safe."""
        return max(0.1, self.p.breach - self.p.breach_sheltered)

    def luck(self):
        """The share of attacks that fail by themselves, by the same measure: a being is born knowing it."""
        return (1 - self.p.breach) / self.shelter_worth()

    # -- what a world built on this one may change (selves.py); here they are the plain things they say
    works = CHOICES

    def answers(self, b, craft):
        """The share of right answers of one meal."""
        return crafts.skill(b.brains[craft], craft, self.rng, self.facts, n=self.p.questions)

    def ate(self, craft, crowd, got):
        """Those who came for one food have eaten, and each has seen how the others answered."""

    def breached(self, b):
        """An attack got through."""
        b.hurt_since = self.today if b.hurt_since is None else b.hurt_since
        b.pay(self.p.breach_cost)

    def listens(self, b):
        """Whether it takes what others tell."""
        return True

    def more(self, b):
        """What else the row of its choice should hold, and the row of its life."""
        return {}

    def more_of_life(self, b):
        return {}

    # -- what a being senses and may do
    def hears(self):
        """For a deaf being the hive of some earlier day, one drawn for each morning; for the others None: their own day's."""
        return self.heard[int(self.rng.integers(0, len(self.heard)))] if self.arm == "deaf" and self.heard else None

    def senses(self, b, heard=None):
        p, d = self.p, self.today
        level, mine = self.board.alarm_level(), self.board.needs.get(b.id, 0.0)
        hive = {"alarm": level, "need": min(1.0, sum(self.board.needs.values()) - mine),
                "kin": sum(b.kin_of(x) for x in self.alive if x is not b) / max(1, len(self.alive) - 1),
                "crowd": len(self.alive) / p.most}
        childed = 0.0 if b.last_child is None else max(0.0, 1 - (d - b.last_child) / p.breed_rest)
        if heard:
            hive.update({k: heard[k] for k in ("alarm", "need", "crowd")})
        change = 0.0 if b.morning_energy is None else b.energy - b.morning_energy
        return {"energy": min(1.0, max(0.0, b.energy / p.full)), "energy_change": min(1.0, max(0.0, 0.5 + change / 20)),
                "tired": b.tired, "seal": 0.0 if b.hurt_since is not None else 1.0,
                "guarded": self.feels_safe(b)[0],
                "age": min(1.0, (d - b.born) / max(1, b.lifespan)),
                "skill_lore": b.estimate["lore"], "skill_count": b.estimate["count"], "skill_recall": b.estimate["recall"],
                "progress": min(1.0, 8 * sum(b.gain.values())), "food": max(b.richness.values()) / p.rich,
                "attacked": 0.0 if b.attacked is None else max(0.0, 1 - (d - 1 - b.attacked) / 5), "new_child": childed, **hive}

    def recent(self, b):
        """The works whose shelter would still stand today, and how much of their days is left."""
        days = self.p.shelter_days
        left = {w: (days - (self.today - day)) / days for w, day in b.last.items() if w in CHOICES}
        return {w: share for w, share in left.items() if share > 0}

    def feels_safe(self, b, by_instinct=False):
        """How safe a being feels, 0 to 1, and by which work: as it believes, or by instinct only while it is on guard."""
        believes = self.arm in BELIEVES and not by_instinct
        safe = [(min(1.0, left * (b.mind.believes(w, "danger") if believes else float(w == "guard"))), w)
                for w, left in self.recent(b).items()]
        return max(safe, default=(0.0, None))

    def possible(self, b):
        p = self.p
        out = ["feed", "study", "guard"]
        if b.hurt_since is not None:
            out.append("repair")
        if any(a != b.id for a in self.board.needs):
            out.append("help")
        if (b.energy >= p.breed_from and self.today - b.born >= p.breed_age and len(self.alive) < p.most
                and (b.last_child is None or self.today - b.last_child >= p.breed_rest)):
            out.append("breed")
        return tuple(out + ["rest"])

    # -- the arms
    def decide(self, b, s, possible):
        if self.arm == "instinct" or self.arm in BELIEVES:
            choice, why, _ = choose(s, b.genes, b.mind, possible, self.rng, learned=self.arm in BELIEVES,
                                    on_guard=self.feels_safe(b, by_instinct=True)[0], safe_by=self.feels_safe(b)[1])
            return choice, why
        if self.arm in ("fixed", "told"):
            choice, by = self.fixed_rule(b, s, possible), "rule"
        elif self.arm == "rota":
            choice, by = self.next_on_the_rota(possible), "rota"
        else:
            choice, by = possible[int(self.rng.integers(0, len(possible)))], "lot"
        return choice, Reason(by, DRIVES[CHOICES.index(choice)], None, 0.0)

    def fixed_rule(self, b, s, possible):
        p = self.p
        if "repair" in possible:
            return "repair"
        refuge, alarm = (self.ways.shelter, p.told_alarm) if self.arm == "told" else ("guard", p.rule_alarm)
        if s["alarm"] > alarm and refuge not in self.recent(b):
            return refuge
        if b.energy < p.rule_starving:
            return "feed"
        if b.tired > p.rule_weary:
            return "rest"
        if "breed" in possible:
            return "breed"
        if "help" in possible and b.energy > p.rule_gives:
            return "help"
        best_two = sum(sorted((s["skill_lore"], s["skill_count"], s["skill_recall"]))[1:]) / 2
        if best_two < p.rule_learned and b.energy > p.rule_studies:
            return "study"
        return "feed" if b.energy < p.rule_hungry else "study"

    def next_on_the_rota(self, possible):
        """The amounts of each work of another colony, as near as can be, in an order that ignores the being's state.

        Work is drawn by how much of it is owed. What was not possible for a while (nobody could breed, nobody was
        hurt) stays owed until it is: with a plain draw by shares, the rota would breed and repair less than its
        model, and lose for that reason alone.
        """
        total, days = sum(self.shares.values()), sum(self.done.values()) + 1
        owed = np.array([max(0.0, days * self.shares.get(c, 0) / total - self.done[c]) for c in possible])
        if owed.sum() <= 0:
            owed = np.array([float(self.shares.get(c, 0)) for c in possible])
        owed = owed if owed.sum() > 0 else np.ones(len(possible))
        choice = possible[int(self.rng.choice(len(possible), p=owed / owed.sum()))]
        self.done[choice] += 1
        return choice

    # -- a day
    def day(self):
        p, self.today = self.p, self.today + 1
        d = self.today
        storm, draws = self.weather.next_day()
        food = dict(zip(CRAFTS, self.weather.richness(d)))
        self.board.fade()
        if d % 30 == 0:
            self.facts = crafts.drift(self.facts, p.facts_drift, self.lore_rng)
        record = {"day": d, "storm": bool(storm), "richness": list(food.values()), "alarm": self.board.alarm_level(),
                  "choices": dict.fromkeys(self.works, 0), "breaches": 0, "attacks": 0, "births": 0, "deaths": {}}
        plan, told = [], []
        tales, self.board.tales = self.board.tales, []
        for b in self.alive:                                       # everyone wakes and chooses
            heard = self.hears()
            if self.arm in HEARS and self.listens(b):
                for who, works, kept in heard["tales"] if heard else tales:
                    if who != b.id:
                        b.mind.notice(works, "danger", kept, chance=True)
            s = self.senses(b, heard)
            felt = drives(s, b.genes)
            choice, why = self.decide(b, s, self.possible(b))
            b.morning_energy, b.came = b.energy, None
            b.counts[choice] = b.counts.get(choice, 0) + 1
            record["choices"][choice] += 1
            plan.append((b, choice))
            told.append((b, s, felt, choice, why, b.kept if b.attacked == d - 1 else None))
        self.heard.append({"alarm": self.board.alarm_level(), "need": min(1.0, sum(self.board.needs.values())),
                           "crowd": len(self.alive) / p.most, "tales": tales})
        order = [plan[i] for i in self.world_rng.permutation(len(plan))]
        self._feed([b for b, c in order if c == "feed"], food)
        newborn = []
        for b, choice in order:
            newborn += self._act(b, choice, len(self.alive) + len(newborn))
        for b, choice in plan:
            b.last[choice] = d
        for i, b in enumerate(self.alive):                         # the storm comes for places in the hive, not for names
            if storm and i < p.most and draws[i, 0] < p.attack:
                record["attacks"] += 1
                b.attacked = d
                self.board.alarm(b.id, 0.6)
                works = tuple(self.recent(b))                          # what it did these days, today included
                held = draws[i, 1] >= (p.breach_sheltered if self.ways.shelter in works else p.breach)
                b.kept = bool(held)
                kept = float(held) / self.shelter_worth()
                self._learn(b, works, "danger", kept, chance=True)
                self.board.tales.append((b.id, works, kept))
                if not held:
                    record["breaches"] += 1
                    self.breached(b)
        rested = {b.id for b, c in plan if c == "rest"}
        for b in self.alive:                                       # evening
            if b.hurt_since is not None:
                b.brains = {c: crafts.mutate_brain(b.brains[c], self.rng, sigma=p.poison) for c in CRAFTS}
            b.pay(p.upkeep * b.genes.eff ** 2 * (0.5 if b.id in rested else 1.0))
            b.gain = {c: 0.7 * g for c, g in b.gain.items()}
            b.mind.fade()
            if d - b.born == 20:
                b.skills["day 20"] = {c: crafts.skill(b.brains[c], c, self.rng, self.facts) for c in CRAFTS}
            if b.energy < p.hungry:
                self.board.needs[b.id] = 0.5 + (p.hungry - max(0.0, b.energy)) / (2 * p.hungry)
        self._bury(record)
        self.alive += newborn
        record["births"] = len(newborn)
        self._close(record, told)
        return record

    def _learn(self, b, works, need, much, chance=False):
        """What a day has shown of how well these works meet a need here. Only beings that learn take note."""
        if self.arm in LEARNS:
            b.mind.notice(works, need, much, chance)

    def _feed(self, eaters, food):
        """Each feeder picks the craft it thinks will pay most; each food is shared by those who came for it.

        It remembers what a full answer brought it there, its share included, so a crowd spreads over the foods. A
        full body takes no more.
        """
        p = self.p
        at = {}
        for b in eaters:
            craft = max(CRAFTS, key=lambda c: b.estimate[c] * b.richness[c])
            at.setdefault(craft, []).append(b)
        for craft, crowd in at.items():
            share, right = min(1.0, p.supply / len(crowd)), []
            for b in crowd:
                got = self.answers(b, craft)
                right.append(got)
                b.estimate[craft] += 0.3 * (got - b.estimate[craft])
                b.richness[craft] += 0.5 * (food[craft] * share - b.richness[craft])
                won = p.income * got * food[craft] * math.sqrt(b.genes.eff) * (1 - p.tired_costs * b.tired) * share
                won = min(won, max(0.0, p.full - b.energy))
                b.energy += won
                b.income += won
                self._learn(b, ("feed",), "hunger", max(won / p.meal, float(b.energy >= p.full)))
            self.ate(craft, crowd, right)

    def _act(self, b, choice, crowd):
        """What the day's work does, beyond feeding. Returns a newborn, if there is one."""
        p, d = self.p, self.today
        before = b.tired
        b.tired = max(0.0, before - self.ways.mends) if choice == "rest" else min(1.0, before + p.work_tires)
        if choice == "rest" and before > 0:                        # it met the need if nothing of it is left
            self._learn(b, ("rest",), "weary", max((before - b.tired) / p.rest_mends, float(b.tired == 0)))
        if choice == "study":
            craft = max(CRAFTS, key=lambda c: b.gain[c]) if max(b.gain.values()) > 0.02 else min(CRAFTS, key=lambda c: b.estimate[c])
            before = b.estimate[craft]
            b.brains[craft] = crafts.study(b.brains[craft], craft, self.rng, self.facts, tired=b.tired, pace=self.ways.pace)
            now = crafts.skill(b.brains[craft], craft, self.rng, self.facts, n=8 * p.questions)
            b.estimate[craft] += 0.5 * (now - before)
            rose = max(0.0, b.estimate[craft] - before)
            b.gain[craft] += rose
            self._learn(b, ("study",), "curiosity", rose / p.lesson)
            b.days_studied += 1
            b.pay(p.study_cost)
        elif choice == "guard":
            b.pay(p.guard_cost)
        elif choice == "repair" and b.hurt_since is not None:
            b.hurt_since = None
            b.pay(p.repair_cost)
        elif choice == "help":
            waiting = [a for a in self.alive if a.id in self.board.needs and a is not b]
            if waiting:
                needy = max(waiting, key=lambda a: (self.board.needs[a.id], a.id))
                gift = min(p.help_most, b.energy / 4)
                b.energy, b.given = b.energy - gift, b.given + gift
                needy.energy, needy.received = needy.energy + gift, needy.received + gift
                del self.board.needs[needy.id]
                b.came = needy.id
        elif choice == "breed" and crowd < p.most and b.energy >= p.breed_from:
            b.energy, b.given = b.energy - p.child_energy, b.given + p.child_energy
            child = self._child(b)
            b.came = child.id
            return [child]                                         # it joins the hive at the day's end
        return []

    def _child(self, b):
        genes = b.genes.mutated(self.rng)
        child = self._bear(b, genes, b.mind.child(genes),
                           {c: crafts.mutate_brain(b.brains[c], self.rng) for c in CRAFTS}, self.p.child_energy, self.today)
        b.last_child = self.today
        b.children.append(child.id)
        return child

    def _bury(self, record):
        staying = []
        for b in self.alive:
            if b.energy <= 0:
                b.cause = "killed" if b.attacked == self.today and not b.kept and b.energy + self.p.breach_cost > 0 else "starved"
            elif self.today - b.born >= b.lifespan:
                b.cause = "old age"
            else:
                staying.append(b)
                continue
            b.died = self.today
            record["deaths"][b.cause] = record["deaths"].get(b.cause, 0) + 1
            self.board.needs.pop(b.id, None)
            self._leave(b)
        self.alive = staying

    def _leave(self, b):
        b.skills["end"] = {c: crafts.skill(b.brains[c], c, self.rng, self.facts) for c in CRAFTS}
        b.brains = {}
        self.dead.append(b)
        if self._lives is not None:
            self._lives.write(json.dumps({**life(b), **self.more_of_life(b)}, ensure_ascii=False) + "\n")

    # -- records
    _lives = _days = _choices = None

    def _close(self, record, told):
        n = len(self.alive)
        record.update(alive=n, energy=rounded(np.mean([b.energy for b in self.alive]) if n else 0.0),
                      wellbeing=rounded(np.mean([wellbeing(t[1]) for t in told]) if told else 0.0),
                      skill={c: rounded(np.mean([b.estimate[c] for b in self.alive]) if n else 0.0) for c in CRAFTS},
                      alarm=rounded(record["alarm"]))
        self.records.append(record)
        if self._days is not None:
            self._days.write(json.dumps(record) + "\n")
        if self._choices is not None:
            for b, s, felt, choice, why, kept in told:
                self._choices.write(json.dumps({
                    "day": self.today, "id": b.id, "choice": choice, "energy": rounded(b.energy), "wellbeing": rounded(wellbeing(s)),
                    "senses": {k: rounded(v) for k, v in s.items()}, "drives": [rounded(v) for v in felt],
                    "by": why.by, "drive": why.drive, "lesson": why.lesson, "margin": rounded(why.margin),
                    "came": b.came,                                    # the child born, or the being helped
                    "kept": kept,                                      # an attack yesterday: was it kept out
                    "sheltered": self.ways.shelter in self.recent(b), **self.more(b)}) + "\n")         # the world's truth: no being is told

    def run(self, days, out=None, choices=False):
        """Live `days` more days, or fewer if the colony dies out; with `out`, write its records there."""
        files = []
        if out is not None:
            out = Path(out)
            out.mkdir(parents=True, exist_ok=True)
            for left in ("choices.jsonl.gz", "diary.html"):        # of a run before this one
                (out / left).unlink(missing_ok=True)
            (out / "config.json").write_text(json.dumps({
                "arm": self.arm, "seed": self.seed, "days": days, "shares": self.shares if self.arm == "rota" else None,
                "ways": dataclasses.asdict(self.ways),
                "params": dataclasses.asdict(self.p), "numpy": np.__version__,
                "code": code_version(("beings.py", "mind.py", "crafts.py", "pill.py", "world_net.py"))}, indent=1),
                encoding="utf-8")
            self._days = open(out / "days.jsonl", "w", encoding="utf-8")
            self._lives = open(out / "lives.jsonl", "w", encoding="utf-8")
            files = [self._days, self._lives]
            if choices:
                raw = open(out / "choices.jsonl.gz", "wb")
                zipped = gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0)      # no name, no time: same bytes
                self._choices = io.TextIOWrapper(zipped, encoding="utf-8")
                files += [self._choices, raw]
        try:
            for _ in range(days):
                self.day()
                if not self.alive:
                    break
            for b in self.alive:                                   # still living: told as they are now
                b.skills["end"] = {c: crafts.skill(b.brains[c], c, self.rng, self.facts) for c in CRAFTS}
                if self._lives is not None:
                    self._lives.write(json.dumps({**life(b), **self.more_of_life(b)}, ensure_ascii=False) + "\n")
        finally:
            for f in files:
                f.close()
            self._days = self._lives = self._choices = None
        return self


def rounded(v):
    return round(float(v), 5)


def life(b):
    """A being's life, for the records."""
    return {"id": b.id, "name": b.name, "parent": b.parent, "generation": b.generation, "born": b.born, "died": b.died,
            "cause": b.cause, "children": b.children, "days_studied": b.days_studied, "choices": b.counts,
            "energy": rounded(b.energy), "income": rounded(b.income), "given": rounded(b.given), "received": rounded(b.received),
            "beliefs": {"danger": {w: rounded(b.mind.believes(w, "danger")) for w in CHOICES},
                        **{need: rounded(b.mind.believes(w, need)) for w, need in (("feed", "hunger"), ("rest", "weary"), ("study", "curiosity"))}},
            "genes": b.genes.record(),
            "skills": {when: {c: rounded(v) for c, v in by.items()} for when, by in b.skills.items()}}


# ------------------------------------------------------------------ the command line
def options(argv=None):
    p = argparse.ArgumentParser(allow_abbrev=False, description="A colony of small beings that choose what to do each day.")
    p.add_argument("--days", type=int, default=400)
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--arm", choices=ARMS, default="whole")
    p.add_argument("--out", type=Path, required=True, help="the folder this run writes into")
    p.add_argument("--choices", action="store_true", help="also write every choice and its reason (for diary.py)")
    p.add_argument("--shares", type=Path, help="with --arm rota: a days.jsonl whose amounts of each work it follows")
    p.add_argument("--ancestors", type=Path, help="genes to begin with (docs/evolve_ancestors.py); random ones otherwise")
    for f in dataclasses.fields(Params):
        p.add_argument("--" + f.name.replace("_", "-"), type=type(f.default), default=f.default, help="(%s)" % f.default)
    argv = sys.argv[1:] if argv is None else argv
    pill.refuse_repeats(p, argv)
    opt = p.parse_args(argv)
    for name, least in (("days", 1), ("seed", 0), ("founders", 1), ("most", 1), ("life_min", 1), ("questions", 1), ("shelter_days", 1),
                        ("breed_rest", 1)):
        if getattr(opt, name) < least:
            p.error("--%s takes %d or more" % (name.replace("_", "-"), least))
    for name in ("full", "rest_mends", "meal", "lesson", "rich"):
        if not getattr(opt, name) > 0:
            p.error("--%s takes more than 0" % name.replace("_", "-"))
    if opt.life_min > opt.life_max:
        p.error("--life-min is more than --life-max")
    if not opt.breach_sheltered < opt.breach <= 1:
        p.error("--breach takes a chance above --breach-sheltered")
    if (opt.shares is not None) != (opt.arm == "rota"):
        p.error("--shares goes with --arm rota, and rota needs it")
    return opt


def shares_of(path):
    """The amounts of each work in another run, from its days.jsonl."""
    total = dict.fromkeys(CHOICES, 0)
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        for choice, n in json.loads(line)["choices"].items():
            total[choice] += n
    return total


def main():
    opt = options()
    params = Params(**{f.name: getattr(opt, f.name) for f in dataclasses.fields(Params)})
    ancestors = json.loads(opt.ancestors.read_text(encoding="utf-8"))["genes"] if opt.ancestors else None
    world = World(params, opt.seed, opt.arm, ancestors=ancestors, shares=shares_of(opt.shares) if opt.shares else None)
    world.run(opt.days, opt.out, choices=opt.choices)
    last = world.records[-1]
    print("%s, seed %d: %s after %d days; %d lived in all"
          % (opt.arm, opt.seed, "%d beings" % last["alive"] if last["alive"] else "the colony died out", last["day"],
             len(world.dead) + len(world.alive)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
