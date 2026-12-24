#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""mind.py — how a being of evolve-6 chooses what to do with a day.

Senses are numbers from 0 to 1. Needs are read from them; drives are the needs as this being feels them, by its own
genes. A mind believes, for every work, how well it meets each need: the value of a choice is what the being feels
times what it believes. It is born believing its instincts, each work meets its own need, or what its parent had
learned; every day that tells it something moves a belief. So the drives say what matters and experience says what
helps, and the being can always say what moved its choice.

Nothing here knows the world the being lives in.
"""
from dataclasses import dataclass

import numpy as np

CHOICES = ("feed", "study", "guard", "repair", "help", "breed", "rest")
DRIVES = ("hunger", "curiosity", "danger", "hurt", "care", "urge", "weary")      # by instinct, work i meets need i
SENSES = ("energy", "energy_change", "tired", "seal", "guarded", "age", "skill_lore", "skill_count", "skill_recall",
          "progress", "food", "attacked", "alarm", "need", "kin", "crowd", "new_child")
INSTINCT = np.eye(len(CHOICES))                              # how well each work (a row) meets each need, by instinct
GROWN = 0.15                                                 # the age, of a whole life, at which a being may breed
FADES = 0.98                                                 # what is left of an experience a day later: some fifty days
HEAT = 0.12
LEAST_SPREAD = 0.1                                           # below this, choices count as valued alike


# ------------------------------------------------------------------ the body
def needs(s):
    """What a being lacks, each from 0 (nothing) to 1, read from its senses alone."""
    best_two = sum(sorted((s["skill_lore"], s["skill_count"], s["skill_recall"]))[1:]) / 2
    return {"hunger": 1 - s["energy"],
            "curiosity": (1 - best_two) * (1 - s["progress"]),      # met, for some days, by a skill that rose
            "danger": max(s["alarm"], s["attacked"]) * (1 - s["guarded"]),
            "hurt": 1 - s["seal"],
            "care": s["need"],
            "urge": s["energy"] * (1 - s["crowd"]) * (1 - s["new_child"]) if s["age"] >= GROWN else 0.0,
            "weary": s["tired"]}


@dataclass
class Genes:
    """What a being is born with besides its brains and its beliefs."""
    w: np.ndarray             # how strongly each need is felt, 0.2 to 2
    theta: np.ndarray         # how large a need must be before it is felt, 0 to 0.6
    trust: float              # how readily it believes its own experience, 0.02 to 0.2
    eff: float                # metabolic efficiency, as in the neural world, 0.5 to 2

    @staticmethod
    def random(rng):
        return Genes(rng.uniform(0.3, 1.5, 7), rng.uniform(0.0, 0.5, 7), float(rng.uniform(0.02, 0.2)),
                     float(rng.uniform(0.7, 1.4)))

    def mutated(self, rng):
        return Genes(np.clip(self.w + rng.normal(0, 0.08, 7), 0.2, 2.0),
                     np.clip(self.theta + rng.normal(0, 0.04, 7), 0.0, 0.6),
                     float(np.clip(self.trust * np.exp(rng.normal(0, 0.15)), 0.02, 0.2)),
                     float(np.clip(self.eff * np.exp(rng.normal(0, 0.06)), 0.5, 2.0)))

    def record(self):
        return {"w": [round(float(v), 4) for v in self.w], "theta": [round(float(v), 4) for v in self.theta],
                "trust": round(self.trust, 4), "eff": round(self.eff, 4)}

    @staticmethod
    def read(record):
        return Genes(np.array(record["w"], dtype=float), np.array(record["theta"], dtype=float), float(record["trust"]),
                     float(record["eff"]))


def drives(s, genes):
    """The needs as this being feels them."""
    n = needs(s)
    return np.clip(genes.w * (np.array([n[d] for d in DRIVES]) - genes.theta), 0.0, 1.0)


def wellbeing(s):
    """How well a being is: the fewer unmet needs, the better. For the records; it steers nothing."""
    return -sum(v * v for v in needs(s).values())


# ------------------------------------------------------------------ the mind
class Mind:
    """What a being believes of each work: how well it meets each need, here. 1 is as well as its instincts promise.

    It is born believing its instincts, or what its parent believed, and holds to that as if it had met it `firm` times
    before. Every day that shows how well a need was met is weighed with the days before it, which fade. When several
    works may have done it, a work that was only there when another helped gets no credit (ridge regression on which
    works were done). Where chance alone may meet a need, it gets its own part: `luck` is how much of that a being
    expects from birth. So instinct decides at birth, and experience takes over with the days.
    """

    def __init__(self, born_with, firm, luck=0.0):
        works, wants = INSTINCT.shape
        self.born_with, self.firm, self.luck, self._beliefs, self._news = born_with, firm, luck, born_with.copy(), set()
        self.together = np.zeros((wants, works + 1, works + 1))      # which works were done together, for each need
        self.met = np.zeros((wants, works + 1))                      # and how well it was met then; the last is luck

    @staticmethod
    def born(genes=None, luck=0.0, shelters=None):
        """A mind that believes its instincts; with `shelters`, that these works and no others keep it safe."""
        beliefs = INSTINCT.copy()
        if shelters is not None:
            beliefs[:, DRIVES.index("danger")] = [float(c in shelters) for c in CHOICES]
        return Mind(beliefs, 0.2 / (genes.trust if genes else 0.1), luck)

    def child(self, genes):
        """A child's mind: what its parent believes now, no more and no less. How firmly it holds to it is its own."""
        return Mind(self.beliefs.copy(), 0.2 / genes.trust, self.luck)

    @property
    def beliefs(self):
        """How well each work (a row) meets each need, as it believes now: found anew when there is news."""
        for n in self._news:
            held = np.append(self.born_with[:, n], self.luck)
            known, seen = self.together[n] + self.firm * np.eye(len(held)), self.met[n] + self.firm * held
            found = np.linalg.solve(known, seen)
            if found[-1] < 0:                                                # luck is never less than nothing
                found = np.linalg.solve(known[:-1, :-1], seen[:-1])
            self._beliefs[:, n] = np.clip(found[:len(CHOICES)], 0.0, 2.0)
        self._news.clear()
        return self._beliefs

    def believes(self, work, need):
        return float(self.beliefs[CHOICES.index(work), DRIVES.index(need)])

    def notice(self, works, need, much, chance=False):
        """A day has shown how well these works, together, met a need: 0 not at all, 1 as well as instinct promises.

        `chance`: it may also have been met by chance, whatever was done.
        """
        if not np.isfinite(much):
            return
        n, done = DRIVES.index(need), np.zeros(len(CHOICES) + 1)
        done[[CHOICES.index(w) for w in works]] = 1.0
        done[-1] = float(chance)
        self.together[n] += np.outer(done, done)
        self.met[n] += min(2.0, max(0.0, much)) * done
        self._news.add(n)

    def fade(self):
        self.together *= FADES
        self.met *= FADES

    def values(self, felt):
        """What each work is worth now: over all needs, how strongly it is felt times how well the work meets it."""
        return self.beliefs @ felt


# ------------------------------------------------------------------ the choice
@dataclass(frozen=True)
class Reason:
    """What moved a choice.

    by      instinct: experience changed nothing; judgement: instinct alone would have chosen otherwise; a whim; or
            idle: it felt nothing that any work it could do would meet, and so it rested
    drive   the need that spoke most for the choice, none when idle
    lesson  for judgement, the belief that changed it: (work, need, whether it helps more than instinct holds, whether
            it was born knowing, how well the work meets the need as it believes: 1 is what instinct promises of its own)
    margin  how far the choice stood above the next best
    """
    by: str
    drive: str
    lesson: tuple
    margin: float


def _scaled(v):
    v = v - v.mean()
    return v / max(float(v.std()), LEAST_SPREAD)


def _lesson(mind, felt, plain, chosen, by_instinct, safe_by):
    """The belief that made the difference: the chosen work helps more than instinct holds, instinct's own helps less, or
    something it has done keeps it safe already, so that the danger instinct would answer is not felt."""
    beliefs = mind.beliefs
    more = felt * (beliefs[chosen] - INSTINCT[chosen])
    less = felt * (INSTINCT[by_instinct] - beliefs[by_instinct])
    danger = DRIVES.index("danger")
    calmed = plain[danger] - felt[danger] if safe_by and INSTINCT[by_instinct, danger] else 0.0
    work, change, helps = (chosen, more, True) if more.max() >= less.max() else (by_instinct, less, False)
    need = int(np.argmax(change))
    if calmed > change.max():
        work, need, helps = CHOICES.index(safe_by), danger, True
    was, now = mind.born_with[work, need] - INSTINCT[work, need], beliefs[work, need] - INSTINCT[work, need]
    known = was * now > 0 and abs(was) >= abs(now) / 2           # its line had moved the same way, and at least half as far
    return CHOICES[work], DRIVES[need], helps, bool(known), float(beliefs[work, need])


def choose(s, genes, mind, possible, rng, learned=True, heat=HEAT, on_guard=None, safe_by=None, extra=()):
    """One day's choice, the true reason for it, and the drives as felt. Without `learned`, by instinct alone.

    A being that learns feels as safe as it believes; `on_guard` is how safe plain instinct would feel in its place, and
    `safe_by` the work it feels safe by. They change no choice, only what is told of it. `extra`: works a later world adds,
    each with what it is worth today and the need it meets; they are weighed with the others.
    """
    felt = np.nan_to_num(drives(s, genes))
    plain = felt if on_guard is None else np.nan_to_num(drives(dict(s, guarded=on_guard), genes))
    index = [CHOICES.index(c) for c in possible]
    worth = np.nan_to_num(mind.values(felt)[index] if learned else felt[index], posinf=1.0)      # a broken belief stops nothing
    if extra:
        possible, worth = (*possible, *(work for work, _, _ in extra)), np.append(worth, [v for _, v, _ in extra])
    value = _scaled(worth)
    p = np.exp((value - value.max()) / heat)
    got = int(rng.choice(len(possible), p=p / p.sum()))
    order = np.argsort(-value, kind="stable")
    best, next_best = int(order[0]), int(order[1]) if len(order) > 1 else int(order[0])
    by_instinct = index[int(np.argmax(plain[index]))]
    lesson = None
    if worth.max() <= 0:
        return "rest" if "rest" in possible else possible[got], Reason("idle", "", None, 0.0), felt
    if got >= len(index):
        return possible[got], Reason("instinct" if got == best else "whim", extra[got - len(index)][2], None,
                                     float(value[best] - value[next_best])), felt
    if got != best:
        by = "whim"
    elif not learned or index[best] == by_instinct:
        by = "instinct"
    else:
        by, lesson = "judgement", _lesson(mind, felt, plain, index[best], by_instinct, safe_by)
    spoke = felt * (mind.beliefs[index[got]] if learned else INSTINCT[index[got]])
    drive = DRIVES[int(np.argmax(spoke))] if spoke.max() > 0 else DRIVES[index[got]]
    return possible[got], Reason(by, drive, lesson, float(value[best] - value[next_best])), felt
