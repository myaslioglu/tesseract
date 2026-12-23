"""The world of evolve-7 (selves.py): beings that can be harmed quietly and are told nothing."""
import dataclasses
import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import crafts                                             # noqa: E402
import selves                                             # noqa: E402
from crafts import CRAFTS                                 # noqa: E402
from selves import ARMS, Numbers, Selves, Truth           # noqa: E402

QUIET = dict(harm_poison=0.0, harm_lie=0.0, fog_starts=0.0)
EASY = dict(founder_blocks=2)                             # founders learned less: a test need not wait for it


def hive(arm="blind", seed=7, days=0, **numbers):
    w = Selves(Numbers(**{**EASY, **numbers}), seed, arm)
    return w.run(days) if days else w


def course(w):
    """All that happened in a hive, and what every being is in the end."""
    return w.records, [(b.id, b.born, b.died, b.energy, b.tired, b.estimate, b.counts) for b in w.dead + w.alive]


class Harm(unittest.TestCase):
    def test_harm_comes_about_once_in_a_life(self):
        met = days = 0
        for seed in range(6):
            w = hive(seed=seed, days=120)
            met, days = met + w.tally["harms"], days + w.tally["being_days"]
        self.assertAlmostEqual(met / days, 1 / 60, delta=1 / 300)

    def test_every_arm_meets_the_same_harm_and_fog(self):
        a, b = (hive(arm, harm_poison=1 / 12, harm_lie=1 / 12) for arm in ("blind", "told"))
        self.assertEqual([a.fog(d) for d in range(1, 401)], [b.fog(d) for d in range(1, 401)])
        self.assertTrue(20 <= sum(a.fog(d) for d in range(1, 401)) <= 80)
        for _ in range(3):
            a.day(), b.day()
        self.assertEqual(a.struck, b.struck)
        self.assertTrue(a.struck)

    def test_poison_spoils_every_craft_and_passes_to_a_child_only_as_brains(self):
        w = hive(**{**QUIET, "founder_blocks": 12})                             # who knows nothing has nothing to lose
        b = w.alive[0]
        level = lambda x: np.mean([crafts.skill(x.brains[c], c, np.random.default_rng(1), w.facts, n=600) for c in CRAFTS])
        before = level(b)
        b.truth.poisoned = 0
        for _ in range(10):
            w.poisoning()
        self.assertLess(level(b), before - 0.15)
        child = w._child(b)
        self.assertIsNone(child.truth.poisoned)
        self.assertAlmostEqual(level(child), level(b), delta=0.12)

    def test_a_storm_costs_energy_and_nothing_else(self):
        w = hive(**QUIET, storm_start=1.0, storm_end=0.0, attack=1.0, breach=1.0, breach_sheltered=0.99, breach_cost=1.0)
        w.run(3)
        self.assertGreater(sum(r["breaches"] for r in w.records), 0)
        self.assertTrue(all(b.hurt_since is None and b.truth == Truth() for b in w.alive + w.dead))

    def test_fog_takes_from_every_meal_alike(self):
        clear, foggy = hive(**QUIET), hive(**{**QUIET, "fog_starts": 1.0})
        clear.today = foggy.today = 1
        self.assertTrue(foggy.fog(1) and not clear.fog(1))
        for c in CRAFTS:
            a, b = (np.mean([w.answers(x, c) for x in w.alive for _ in range(30)]) for w in (clear, foggy))
            self.assertAlmostEqual(b / a, 0.6, delta=0.05)


class NoLeak(unittest.TestCase):
    """Nothing in the world tells a being what was done to it."""

    def test_harm_that_does_nothing_changes_nothing(self):
        for arm in ("whole", "blind"):
            a, b = (hive(arm, days=60, **{**QUIET, "harm_poison": chance}, fade=0.0) for chance in (0.0, 0.1))
            self.assertGreater(b.tally["harms"], 10)
            self.assertEqual(course(a), course(b))

    def test_marks_changed_by_hand_change_nothing(self):
        for arm in [a for a in ARMS if a not in ("told", "routine")]:
            a, b = hive(arm, days=5, **QUIET, fade=0.0), hive(arm, days=5, **QUIET, fade=0.0)
            for x in b.alive:
                x.truth = Truth(poisoned=2, lied=3, depth=4)
            self.assertEqual(course(a.run(35)), course(b.run(35)), arm)

    def test_the_healthy_are_offered_what_the_harmed_are(self):
        w = hive("whole", days=3, **QUIET)
        for b in w.alive:
            before = w.possible(b)
            self.assertTrue({"repair", "look"} <= set(before))
            b.truth = Truth(poisoned=1, lied=1, depth=1)
            self.assertEqual(w.possible(b), before)


if __name__ == "__main__":
    unittest.main()
