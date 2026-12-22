#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""mind.py — how a being of evolve-6 chooses what to do with a day.

Senses are numbers from 0 to 1. Needs are read from them; drives are the needs as this being feels them, by its own
genes. Instinct lets each drive speak for its own choice. The mind gives every choice a value it has learned from its
own days. Trust, zero at birth, says how much the mind counts. What is chosen is drawn from the two together, and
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
LEAST_SPREAD = 0.1                                           # below this, choices count as felt or valued alike


# ------------------------------------------------------------------ the body
def needs(s):
    """What a being lacks, each from 0 (nothing) to 1, read from its senses alone."""
    best_two = sum(sorted((s["skill_lore"], s["skill_count"], s["skill_recall"]))[1:]) / 2
    return {"hunger": 1 - s["energy"],
            "curiosity": (1 - best_two) * (0.5 + 0.5 * s["progress"]),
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
    trust: float              # how fast it comes to trust its own judgement, 0.02 to 0.2 a day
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
    """A value for each choice, a sum of parts for each sense and drive, learned from the being's own days."""
    weights: np.ndarray
    born_with: np.ndarray = field(default=None)

    def __post_init__(self):
        if self.born_with is None:
            self.born_with = self.weights.copy()

    @staticmethod
    def nothing():
        return Mind(np.zeros((len(CHOICES), len(INPUTS) * len(KNOTS) + 1)))

    @staticmethod
    def random(rng, sigma=0.05):
        return Mind(rng.normal(0, sigma, (len(CHOICES), len(INPUTS) * len(KNOTS) + 1)))

    def mutated(self, rng, sigma=0.05):
        return Mind(self.weights + rng.normal(0, sigma, self.weights.shape))

    def values(self, f):
        return self.weights @ f

    def parts(self, f, choice):
        """What each sense and drive, and habit (the constant), adds to the value of a choice."""
        row = self.weights[CHOICES.index(choice)] * f
        sums = row[:-1].reshape(len(INPUTS), len(KNOTS)).sum(axis=1)
        parts = dict(zip(INPUTS, (float(v) for v in sums)))
        parts["habit"] = float(row[-1])
        return parts

    def learn(self, memory, rng, gamma=0.9, lr=0.1, passes=4):
        """From remembered days (features, choice, reward, next features, what was possible next).

        `lr` is the share of the error a day corrects. A pull toward what the being was born with keeps a mind that
        has seen little from running away. A target that is no number is passed over.
        """
        for _ in range(passes):
            for i in rng.permutation(len(memory)):
                f, c, reward, after, possible = memory[i]
                hope = 0.0
                if possible:
                    v = self.values(after)
                    hope = gamma * max(v[CHOICES.index(p) if isinstance(p, str) else p] for p in possible)
                error = reward + hope - self.weights[c] @ f
                if np.isfinite(error):
                    self.weights[c] += lr * error / (f @ f) * f
            self.weights += 0.001 * (self.born_with - self.weights)


# ------------------------------------------------------------------ the choice
@dataclass(frozen=True)
class Reason:
    """What moved a choice: instinct (its drive), judgement (the sense that moved the mind most), or a whim."""
    by: str
    drive: str
    sense: str
    agreed: bool              # whether instinct and judgement would have chosen the same
    margin: float             # how far the choice stood above the next best


def trust(genes, days_learned):
    """How much a being's judgement counts beside its instinct: none at birth, most of it after a life of days."""
    return TOP_TRUST * (1 - float(np.exp(-genes.trust * days_learned)))


def _scaled(v):
    v = v - v.mean()
    return v / max(float(v.std()), LEAST_SPREAD)


def choose(s, genes, mind, days_learned, possible, rng, mode="whole", heat=HEAT):
    """One day's choice, the true reason for it, and the drives as felt."""
    felt = drives(s, genes)
    index = [CHOICES.index(c) for c in possible]
    f = features(s, felt)
    instinct, value = _scaled(felt[index]), _scaled(mind.values(f)[index])
    t = trust(genes, days_learned) if mode == "whole" else 0.0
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

