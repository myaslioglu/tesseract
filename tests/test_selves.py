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
from selves import ARMS, Doubt, Numbers, Selves, Truth    # noqa: E402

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


SURE = Doubt(answers=0.2, trouble=0.4, keeps=1.0, w=1.5, theta=0.2)


def able(arm="whole", seed=7, **numbers):
    """A hive of founders who know their crafts, nobody harmed, all doubting by the same measure."""
    w = hive(arm, seed, **{**QUIET, "founder_blocks": 12, **numbers})
    for b in w.alive:
        b.doubt = SURE
    w.today = 1
    return w


class Doubting(unittest.TestCase):
    def test_a_newborn_has_its_parents_record(self):
        w = able()
        b = w.alive[0]
        b.me.record = {"lore": 0.9, "count": 0.8, "recall": 0.7}
        child = w._child(b)
        self.assertEqual(child.me.record, b.me.record)
        self.assertIsNot(child.me.record, b.me.record)
        self.assertEqual((child.me.by_answers, child.me.by_trouble, child.me.found), (0.0, 0.0, None))
        self.assertNotEqual(child.doubt, b.doubt)
        self.assertEqual(w.need_of_doubt(child), 0.0)

    def test_a_bad_meal_that_others_share_is_no_reason_to_doubt(self):
        for bad, others, doubts in ((0.6, 0.6, False), (0.6, 1.0, True), (1.0, 1.0, False)):
            w = able()
            crowd = w.alive[:6]
            for b in crowd:
                b.me.record["count"] = 0.9
            for _ in range(4):
                w.ate("count", crowd, [0.9 * bad] + [0.9 * others] * 5)
            self.assertEqual(w.need_of_doubt(crowd[0]) > 0.5, doubts, (bad, others))
            self.assertLess(max(w.need_of_doubt(b) for b in crowd[1:]), 0.05)

    def test_who_eats_alone_has_only_its_record_to_go_by(self):
        w = able()
        b = w.alive[0]
        b.me.record["count"] = 0.9
        for _ in range(4):
            w.ate("count", [b], [0.5])
        self.assertGreater(w.need_of_doubt(b), 0.5)

    def test_inward_doubts_in_fog_and_whole_does_not(self):
        looks = {}
        for arm in ("whole", "inward"):
            w = able(arm, fog_starts=1.0)
            for _ in range(12):
                w.day()
            looks[arm] = sum(b.counts.get("look", 0) for b in w.alive + w.dead)
        self.assertGreater(looks["inward"], 3 * max(1, looks["whole"]))

    def test_doubt_fades_and_good_meals_take_it_away(self):
        w = able()
        b = w.alive[0]
        b.me.record["count"], b.me.by_answers = 0.9, 0.8
        w.ate("count", w.alive[:6], [0.9] * 6)
        self.assertLess(b.me.by_answers, 0.8)
        b.me.by_answers, b.doubt = 0.8, dataclasses.replace(SURE, keeps=0.5)
        w.evening()
        self.assertAlmostEqual(b.me.by_answers, 0.4)

    def test_the_genes_for_doubt_are_kept_in_bounds_and_read_back(self):
        rng = np.random.default_rng(1)
        d = Doubt.random(rng)
        for _ in range(400):
            d = d.mutated(rng)
            self.assertTrue(0.02 <= d.answers <= 1 and 0.02 <= d.trouble <= 1 and 0.6 <= d.keeps <= 1 and 0.2 <= d.w <= 2 and 0 <= d.theta <= 0.6, d)
        self.assertEqual(Doubt.read(json.loads(json.dumps(d.record()))).record(), d.record())


class Looking(unittest.TestCase):
    def test_a_look_finds_poison_and_repair_ends_it(self):
        found = beings = 0
        for seed in range(3):
            w = able(seed=seed, fade=0.2)
            for b in w.alive:
                b.truth.poisoned = 1
            for _ in range(8):
                w.poisoning()
            for b in w.alive:
                w.look(b)
                found, beings = found + bool(b.me.found and b.me.found["ill"]), beings + 1
                if b.me.found:
                    w.mend(b)
                    self.assertIsNone(b.truth.poisoned)
                    self.assertIsNone(b.me.found)
        self.assertGreaterEqual(found / beings, 0.9)

    def test_a_look_at_the_healthy_finds_nothing(self):
        wrong = 0
        for seed in range(4):
            w = able(seed=seed)
            for b in w.alive:
                w.look(b)
                wrong += b.me.found is not None
        self.assertLessEqual(wrong, 3)

    def test_a_look_in_fog_allows_for_what_all_lost_that_day(self):
        ill = {}
        for arm in ("whole", "inward"):
            w = able(arm, fog_starts=1.0)
            for c in CRAFTS:
                w.ate(c, w.alive[:4], [w.answers(b, c) for b in w.alive[:4]])
            for b in w.alive[4:]:
                w.look(b)
            ill[arm] = sum(b.me.found is not None for b in w.alive[4:])
        self.assertLessEqual(ill["whole"], 1)
        self.assertGreaterEqual(ill["inward"], 7)

    def test_a_mended_being_does_not_go_on_doubting(self):
        w = able(fade=0.2)
        b = w.alive[0]
        b.truth.poisoned = 1
        for _ in range(8):
            w.poisoning()
        w.look(b), w.mend(b)
        for _ in range(20):
            for c in CRAFTS:
                w.ate(c, [b], [w.answers(b, c)])
        self.assertLess(w.need_of_doubt(b), 0.3)

    def test_a_look_takes_the_day(self):
        w = able()
        b = w.alive[0]
        energy, tired, income = b.energy, b.tired, b.income
        self.assertEqual(w._act(b, "look", 12), [])
        self.assertAlmostEqual(b.energy, energy - w.p.look_cost)
        self.assertAlmostEqual(b.tired, min(1.0, tired + w.p.work_tires))
        self.assertEqual(b.income, income)
        self.assertEqual((b.me.by_answers, b.me.by_trouble), (0.0, 0.0))

    def test_repairing_the_healthy_costs_and_does_nothing(self):
        w = able()
        b = w.alive[0]
        brains, energy = b.brains, b.energy
        w._act(b, "repair", 12)
        self.assertAlmostEqual(b.energy, energy - w.p.repair_cost)
        self.assertIs(b.brains, brains)

    def test_who_doubts_enough_looks_and_who_found_something_repairs(self):
        w = able()
        for b in w.alive[:6]:
            b.me.by_answers = 1.0
        for b in w.alive[6:]:
            b.me.found = {"ill": True, "foreign": []}
        w.today = 0
        w.day()
        self.assertGreaterEqual(sum(b.counts.get("look", 0) for b in w.alive[:6]), 4)
        self.assertGreaterEqual(sum(b.counts["repair"] for b in w.alive[6:]), 4)

    def test_told_mends_within_days_and_blind_never(self):
        for arm, mended in (("told", True), ("blind", False)):
            w = able(arm)
            for b in w.alive:
                b.truth.poisoned = 0
            w.today = 0
            w.run(6)
            left = sum(b.truth.poisoned is not None for b in w.alive)
            self.assertEqual(left <= 2, mended, (arm, left))
            self.assertEqual(sum(b.counts.get("look", 0) for b in w.alive + w.dead), 0)


if __name__ == "__main__":
    unittest.main()
