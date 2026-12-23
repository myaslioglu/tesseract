#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""crafts.py — what the beings of evolve-6 can learn, each with a small brain of its own.

Three crafts, three kinds of knowing:
  * lore    — facts: which of eight answers belongs to a pair of things (a table of 16 x 24, the world's own)
  * count   — how often the last thing stands among the twelve before it
  * recall  — three pairs, then a key: the value it came with

Each is learned by degrees in about a week of study days (STUDY_STEPS SGD steps each). A craft has its own brain,
so that learning one never costs another: one brain for all of them loses what it knew within a few study days.
The brain is pill.py's transformer, width 16.
"""
import numpy as np

import pill

CRAFTS = ("lore", "count", "recall")
STUDY_STEPS = 60
LR = {"lore": 0.05, "count": 0.02, "recall": 0.05}  # count at 0.05 lost up to a third of its skill in one day
WIDTH, MLP = 16, 2
LAYERS = {"lore": 1, "count": 1, "recall": 2}

THINGS, KINDS, ANSWERS = 16, 24, 8                 # lore: a pair of a thing and a kind, one of eight answers
SPAN, MARKS = 12, 6                                # count: how long the row is, and how many things stand in it
PAIRS, KEYS = 3, 8                                 # recall: how many pairs, and how many keys and values there are


def _binomial_mode(n, p):
    """The share of the most frequent count in a row of n: what an answer by habit alone gets."""
    share, best = (1 - p) ** n, 0.0
    for c in range(n + 1):
        best = max(best, share)
        share *= (n - c) / (c + 1) * p / (1 - p)
    return best


CHANCE = {"lore": 1 / ANSWERS, "count": _binomial_mode(SPAN, 1 / MARKS), "recall": 1 / KEYS}
SHAPE = {"lore": (THINGS + KINDS, 2), "count": (MARKS, SPAN + 1), "recall": (2 * KEYS, 2 * PAIRS + 1)}  # vocab, length


def make_facts(rng):
    """The lore of one world: the answer to every pair of a thing and a kind."""
    return rng.integers(0, ANSWERS, (THINGS, KINDS))


def drift(facts, share, rng):
    """The same lore with that share of its facts drawn again: the world moves on, and lore grows old."""
    new = facts.copy()
    which = rng.random(facts.shape) < share
    new[which] = rng.integers(0, ANSWERS, int(which.sum()))
    return new


def questions(craft, n, rng, facts):
    """n questions of a craft and their answers."""
    if craft == "lore":
        thing, kind = rng.integers(0, THINGS, n), rng.integers(0, KINDS, n)
        return np.stack([thing, THINGS + kind], axis=1), facts[thing, kind]
    if craft == "count":
        x = rng.integers(0, MARKS, (n, SPAN + 1))
        return x, np.minimum((x[:, :SPAN] == x[:, SPAN:]).sum(axis=1), MARKS - 1)
    keys = rng.permuted(np.tile(np.arange(KEYS), (n, 1)), axis=1)[:, :PAIRS]
    values = KEYS + rng.integers(0, KEYS, (n, PAIRS))
    asked = rng.integers(0, PAIRS, n)
    x = np.empty((n, 2 * PAIRS + 1), dtype=np.int64)
    x[:, 0:-1:2], x[:, 1:-1:2] = keys, values
    x[:, -1] = keys[np.arange(n), asked]
    return x, values[np.arange(n), asked]


def new_brain(craft, rng):
    """A brain that knows nothing of the craft yet."""
    vocab, length = SHAPE[craft]
    return pill.init_params({"d": WIDTH, "mlp": MLP, "layers": LAYERS[craft]}, rng, vocab, length)


def study(brain, craft, rng, facts, tired=0.0, pace=1.0):
    """One study day: a new brain, a little better. A tired being studies less, and so does one where learning is slow
    (`pace`); a brain that broke is not kept."""
    steps = round(STUDY_STEPS * pace * (1 - 0.5 * tired))
    new = {k: v.copy() for k, v in brain.items()}
    with np.errstate(all="ignore"):
        pill.train_online(new, {"layers": LAYERS[craft]}, steps, LR[craft], rng, batch=lambda n, r: questions(craft, n, r, facts))
    return new if all(np.isfinite(v).all() for v in new.values()) else brain


def skill(brain, craft, rng, facts, n=64):
    """How good a brain is at its craft: 0 is an answer by habit or luck, 1 is every answer right."""
    x, y = questions(craft, n, rng, facts)
    right = pill.accuracy(brain, {"layers": LAYERS[craft]}, x, y)
    return float(np.clip((right - CHANCE[craft]) / (1 - CHANCE[craft]), 0.0, 1.0))


def mutate_brain(brain, rng, sigma=0.02):
    """A child's brain: its parent's with a little noise, scaled to each tensor's own spread."""
    return {k: v + rng.normal(0, 1, v.shape) * sigma * v.std() for k, v in brain.items()}
