#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""mind.py — how a being of evolve-6 chooses what to do with a day.

Senses are numbers from 0 to 1. Needs are read from them; drives are the needs as this being feels them, by its own
genes. Instinct lets each drive speak for its own choice. The mind gives every choice a value it has learned from its
own days: how much better or worse than usual such a day turned out after it. Trust, zero at birth, says how much the
mind counts; a mind earns it by foreseeing how its days turn out. What is chosen is drawn from the two together, and
the being records what really moved the choice.

The mind's value of a choice is a sum of parts, one for each sense and drive, so that it can always say which one
moved it. Nothing here knows the world the being lives in.
"""
from dataclasses import dataclass, field

import numpy as np

CHOICES = ("feed", "study", "guard", "repair", "help", "breed", "rest")
DRIVES = ("hunger", "curiosity", "danger", "hurt", "care", "urge", "weary")      # drive i speaks for choice i
SENSES = ("energy", "energy_change", "tired", "seal", "guarded", "age", "skill_lore", "skill_count", "skill_recall",
          "progress", "food", "attacked", "alarm", "need", "kin", "crowd", "new_child")
INPUTS = SENSES + DRIVES                                     # what the mind reads: the senses, then the drives
KNOTS = np.array([0.0, 1 / 3, 2 / 3, 1.0])                  # each input's part is a curve through four points
GROWN = 0.15                                                 # the age, of a whole life, at which a being may breed
TOP_TRUST = 0.9
HEAT = 0.12
AHEAD = 0.9                                                  # what a day ahead counts beside today: about ten days in sight
HOLDS = {"worth": 10.0, "choice": 30.0}                      # how firmly a mind holds to what it was born believing
LEAST_SPREAD = 0.1                                           # below this, choices count as felt or valued alike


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
    """What a being is born with besides its brains and its mind."""
    w: np.ndarray             # how strongly each need is felt, 0.2 to 2
    theta: np.ndarray         # how large a need must be before it is felt, 0 to 0.6
    child: float              # how much its children's wellbeing counts for its own, 0 to 1
    trust: float              # how readily it comes to trust its own judgement, 0.02 to 0.2
    eff: float                # metabolic efficiency, as in the neural world, 0.5 to 2

    @staticmethod
    def random(rng):
        return Genes(rng.uniform(0.3, 1.5, 7), rng.uniform(0.0, 0.5, 7), float(rng.random()),
                     float(rng.uniform(0.02, 0.2)), float(rng.uniform(0.7, 1.4)))

    def mutated(self, rng):
        return Genes(np.clip(self.w + rng.normal(0, 0.08, 7), 0.2, 2.0),
                     np.clip(self.theta + rng.normal(0, 0.04, 7), 0.0, 0.6),
                     float(np.clip(self.child + rng.normal(0, 0.06), 0, 1)),
                     float(np.clip(self.trust * np.exp(rng.normal(0, 0.15)), 0.02, 0.2)),
                     float(np.clip(self.eff * np.exp(rng.normal(0, 0.06)), 0.5, 2.0)))

    def record(self):
        return {"w": [round(float(v), 4) for v in self.w], "theta": [round(float(v), 4) for v in self.theta],
                "child": round(self.child, 4), "trust": round(self.trust, 4), "eff": round(self.eff, 4)}

    @staticmethod
    def read(record):
        return Genes(np.array(record["w"], dtype=float), np.array(record["theta"], dtype=float), float(record["child"]),
                     float(record["trust"]), float(record["eff"]))


def drives(s, genes):
    """The needs as this being feels them."""
    n = needs(s)
    return np.clip(genes.w * (np.array([n[d] for d in DRIVES]) - genes.theta), 0.0, 1.0)


def wellbeing(s, children, genes):
    """How well a being is: the fewer unmet needs, the better, and its children's lot (0 to 1) as its genes say.

    The needs count alike in every being: none feels better by feeling less.
    """
    return -sum(v * v for v in needs(s).values()) + genes.child * children


# ------------------------------------------------------------------ the mind
def first_feature(name):
    """The index of the first of an input's four features."""
    return INPUTS.index(name) * len(KNOTS)


def features(s, felt):
    """The mind's inputs: for each sense and drive, how near it is to each of its four points; and a constant."""
    x = np.concatenate([[s[name] for name in SENSES], felt])
    near = np.maximum(0.0, 1.0 - np.abs(np.clip(x, 0.0, 1.0)[:, None] - KNOTS[None, :]) * 3)
    return np.append(near.reshape(-1), 1.0)


@dataclass
class Mind:
    """What a being has made of its days: the worth of a state, and for each choice how much better or worse than that
    such a day turned out. Both are sums of parts, one for each sense and drive, so it can always say which one moved it.

    It starts from what it was born believing, its parent's mind at that time, and moves from there only as far as its
    last days speak for it: one life is short, and most of what happens in a day is chance.
    """
    weights: np.ndarray                                      # a row for each choice, and a last one: the worth of a state
    born_with: np.ndarray = field(default=None)
    evidence: float = 0.0                                    # how much its judgement helped to foresee its days
    usual: float = 0.09                                      # the square of a usual day's surprise
    usual_day: np.ndarray = field(default=None)              # the mean of the days it remembers

    def __post_init__(self):
        if self.born_with is None:
            self.born_with = self.weights.copy()
        if self.usual_day is None:
            self.usual_day = np.zeros(self.weights.shape[1])

    @staticmethod
    def nothing():
        return Mind(np.zeros((len(CHOICES) + 1, len(INPUTS) * len(KNOTS) + 1)))

    @staticmethod
    def random(rng, sigma=0.05):
        return Mind(rng.normal(0, sigma, Mind.nothing().weights.shape))

    def mutated(self, rng, sigma=0.003):
        return Mind(self.weights + rng.normal(0, sigma, self.weights.shape))

    def values(self, f):
        return self.weights[:-1] @ f

    def worth(self, f):
        return float(self.weights[-1] @ f)

    def parts(self, f, choice):
        """What each sense and drive adds to the value of a choice today, beside a usual day; the rest is habit.

        Measured from the usual day, a sense that never changes adds nothing: a being that was never attacked must not
        say that an attack moved it. The parts sum to the value.
        """
        row = self.weights[CHOICES.index(choice)]
        today = row * (f - self.usual_day)
        sums = today[:-1].reshape(len(INPUTS), len(KNOTS)).sum(axis=1)
        parts = dict(zip(INPUTS, (float(v) for v in sums)))
        parts["habit"] = float(row @ self.usual_day + today[-1])
        return parts

    def weigh(self, day):
        """Hold its judgement of a choice against how the day turned out, before learning from that day.

        `day` is (features, choice, reward, features of the next morning). Evidence grows when the choice's value
        foretold the surprise, falls when it misled, and fades over a month.
        """
        f, choice, reward, after = day
        came, said = reward + AHEAD * self.worth(after) - self.worth(f), float(self.weights[choice] @ f)
        if np.isfinite(came) and np.isfinite(said):
            self.evidence = max(-2.0, 0.97 * self.evidence + said * (2 * came - said) / self.usual)
            self.usual = 0.97 * self.usual + 0.03 * came * came

    def learn(self, memory):
        """The beliefs nearest to those it was born with that fit its remembered days (ridge regression, exact)."""
        days = [d for d in memory if np.isfinite(d[2])]
        if not days:
            return
        f, after = np.array([d[0] for d in days]), np.array([d[3] for d in days])
        choice, reward = np.array([d[1] for d in days]), np.array([d[2] for d in days])
        born, one = self.born_with, np.eye(len(days))
        step = f - AHEAD * after
        worth = born[-1] + f.T @ np.linalg.solve(step @ f.T + HOLDS["worth"] * one, reward - step @ born[-1])
        surprise = reward - step @ worth
        new = born.copy()
        new[-1] = worth
        for c in np.unique(choice):
            x, y = f[choice == c], surprise[choice == c]
            new[c] = born[c] + x.T @ np.linalg.solve(x @ x.T + HOLDS["choice"] * np.eye(len(x)), y - x @ born[c])
        if np.isfinite(new).all():
            self.weights, self.usual_day = new, f.mean(axis=0)


# ------------------------------------------------------------------ the choice
@dataclass(frozen=True)
class Reason:
    """What moved a choice: instinct (its drive), judgement (the sense that moved the mind most), or a whim."""
    by: str
    drive: str
    sense: str
    agreed: bool              # whether instinct and judgement would have chosen the same
    margin: float             # how far the choice stood above the next best


def trust(genes, evidence):
    """How much a being's judgement counts beside its instinct: nothing at birth, more as it proves right."""
    return TOP_TRUST * (1 - float(np.exp(-3 * genes.trust * max(0.0, evidence))))


def _scaled(v):
    v = v - v.mean()
    return v / max(float(v.std()), LEAST_SPREAD)


def choose(s, genes, mind, possible, rng, mode="whole", heat=HEAT):
    """One day's choice, the true reason for it, and the drives as felt."""
    felt = drives(s, genes)
    index = [CHOICES.index(c) for c in possible]
    f = features(s, felt)
    instinct, value = _scaled(felt[index]), _scaled(mind.values(f)[index])
    t = trust(genes, mind.evidence) if mode == "whole" else 0.0
    blend = (1 - t) * instinct + t * value
    p = np.exp((blend - blend.max()) / heat)
    got = int(rng.choice(len(index), p=p / p.sum()))
    order = np.argsort(-blend, kind="stable")
    best, next_best = int(order[0]), int(order[1]) if len(order) > 1 else int(order[0])
    agreed = int(np.argmax(instinct)) == int(np.argmax(value))
    choice = possible[got]
    if got != best:
        by, sense = "whim", ""
    else:
        from_instinct = (1 - t) * (instinct[best] - instinct[next_best])
        from_value = t * (value[best] - value[next_best])
        by = "instinct" if from_instinct >= from_value else "judgement"
        a, b = mind.parts(f, choice), mind.parts(f, possible[next_best])
        sense = max(a, key=lambda name: a[name] - b[name])
    return choice, Reason(by, DRIVES[CHOICES.index(choice)], sense, agreed, float(blend[best] - blend[next_best])), felt

