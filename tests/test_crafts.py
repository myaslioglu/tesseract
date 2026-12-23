"""The crafts of evolve-6: small tasks, each with a small brain of its own."""
import sys
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import crafts                                             # noqa: E402
import pill                                               # noqa: E402


def curve(craft, seed, blocks):
    """The skill after each study block of a new brain."""
    rng = np.random.default_rng(seed)
    facts = crafts.make_facts(rng)
    brain, out = crafts.new_brain(craft, rng), []
    for _ in range(blocks):
        brain = crafts.study(brain, craft, rng, facts)
        out.append(crafts.skill(brain, craft, rng, facts, n=400))
    return out


class Crafts(unittest.TestCase):
    def test_each_craft_rises_by_degrees(self):
        for craft in crafts.CRAFTS:
            with self.subTest(craft=craft):
                curves = np.array([curve(craft, seed, 14) for seed in range(3)])
                mean = curves.mean(0)
                self.assertLess(mean[1], 0.45)
                self.assertGreater(mean[-1], 0.65)
                if craft != "recall":
                    self.assertLess(np.abs(np.diff(curves, axis=1)).max(), 0.35)

    def test_a_craft_never_costs_another(self):
        rng = np.random.default_rng(1)
        facts = crafts.make_facts(rng)
        brains = {c: crafts.new_brain(c, rng) for c in crafts.CRAFTS}
        before = {c: {k: v.copy() for k, v in brains[c].items()} for c in crafts.CRAFTS}
        brains["count"] = crafts.study(brains["count"], "count", rng, facts)
        for c in ("lore", "recall"):
            for k, v in before[c].items():
                self.assertTrue(np.array_equal(v, brains[c][k]))
        self.assertFalse(np.array_equal(before["count"]["Wu"], brains["count"]["Wu"]))

    def test_study_leaves_the_brain_it_was_given_alone(self):
        rng = np.random.default_rng(2)
        facts = crafts.make_facts(rng)
        brain = crafts.new_brain("lore", rng)
        kept = {k: v.copy() for k, v in brain.items()}
        crafts.study(brain, "lore", rng, facts)
        for k, v in kept.items():
            self.assertTrue(np.array_equal(v, brain[k]))

    def test_skill_is_zero_at_chance_and_one_when_perfect(self):
        rng = np.random.default_rng(3)
        facts = crafts.make_facts(rng)
        for craft in crafts.CRAFTS:
            with self.subTest(craft=craft):
                blind = {k: np.zeros_like(v) for k, v in crafts.new_brain(craft, rng).items()}
                self.assertLess(crafts.skill(blind, craft, rng, facts, n=2000), 0.1)
        brain = crafts.new_brain("recall", rng)
        for _ in range(40):
            brain = crafts.study(brain, "recall", rng, facts)
        self.assertGreater(crafts.skill(brain, "recall", rng, facts, n=2000), 0.95)

    def test_a_tired_study_is_shorter(self):
        rng = np.random.default_rng(4)
        facts = crafts.make_facts(rng)
        brain = crafts.new_brain("lore", rng)
        for tired, pace, steps in ((0.0, 1.0, crafts.STUDY_STEPS), (1.0, 1.0, crafts.STUDY_STEPS // 2), (0.0, 1.5, 90), (1.0, 0.5, 15)):
            with mock.patch.object(pill, "backward", wraps=pill.backward) as backward:
                crafts.study(brain, "lore", rng, facts, tired=tired, pace=pace)
                self.assertEqual(backward.call_count, steps)

    def test_drifting_facts_cost_lore_its_share(self):
        losses = []
        for seed in range(3):
            rng = np.random.default_rng(seed)
            facts = crafts.make_facts(rng)
            brain = crafts.new_brain("lore", rng)
            for _ in range(20):
                brain = crafts.study(brain, "lore", rng, facts)
            before = crafts.skill(brain, "lore", rng, facts, n=2000)
            after = crafts.skill(brain, "lore", rng, crafts.drift(facts, 0.25, rng), n=2000)
            losses.append((before - after) / before)
        self.assertGreater(np.mean(losses), 0.15)
        self.assertLess(np.mean(losses), 0.35)

    def test_a_broken_brain_is_not_returned(self):
        rng = np.random.default_rng(5)
        facts = crafts.make_facts(rng)
        brain = crafts.new_brain("count", rng)
        real = pill.backward

        def broken(*args, **kwargs):
            grad = real(*args, **kwargs)
            grad["Wu"] = np.full_like(grad["Wu"], np.nan)
            return grad

        with mock.patch.object(pill, "backward", broken):
            back = crafts.study(brain, "count", rng, facts)
        for k, v in brain.items():
            self.assertTrue(np.array_equal(v, back[k]))

    def test_same_seed_same_bytes(self):
        def once():
            rng = np.random.default_rng(6)
            facts = crafts.make_facts(rng)
            brain = crafts.new_brain("recall", rng)
            for _ in range(3):
                brain = crafts.study(brain, "recall", rng, facts)
            return crafts.mutate_brain(brain, rng)
        a, b = once(), once()
        for k in a:
            self.assertTrue(np.array_equal(a[k], b[k]))

    def test_a_mutated_brain_is_close_and_different(self):
        rng = np.random.default_rng(7)
        brain = crafts.new_brain("count", rng)
        child = crafts.mutate_brain(brain, rng)
        for k, v in brain.items():
            if v.std() > 0:
                self.assertFalse(np.array_equal(v, child[k]))
                self.assertLess(np.abs(child[k] - v).max(), 0.2 * v.std())


if __name__ == "__main__":
    unittest.main()
