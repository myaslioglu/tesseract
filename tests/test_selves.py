"""The world of evolve-7 (selves.py): beings that can be harmed quietly and are told nothing."""
import contextlib
import copy
import dataclasses
import gzip
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import crafts                                             # noqa: E402
import selves                                             # noqa: E402
from crafts import CRAFTS                                 # noqa: E402
from selves import ARMS, Doubt, Numbers, Selves, Truth    # noqa: E402

QUIET = dict(harm_poison=0.0, harm_lie=0.0, fog_starts=0.0, bad_nights=0.0)
EASY = dict(founder_blocks=2)                             # founders learned less: a test need not wait for it


def hive(arm="blind", seed=7, days=0, **numbers):
    w = Selves(Numbers(**{**EASY, **numbers}), seed, arm)
    return w.run(days) if days else w


def course(w):
    """All that happened in a hive, and what every being is in the end."""
    return w.records, [(b.id, b.born, b.died, b.energy, b.tired, b.estimate, b.counts) for b in w.dead + w.alive]


class Harm(unittest.TestCase):
    def test_harm_comes_as_often_as_the_numbers_say(self):
        met = days = 0
        for seed in range(6):
            w = hive(seed=seed, days=120, harm_poison=0.1, harm_lie=0.2)
            met, days = met + w.tally["harms"], days + w.tally["being_days"]
        self.assertAlmostEqual(met / days, 0.3, delta=0.3 / 4)
        self.assertAlmostEqual(Numbers().harm_poison + Numbers().harm_lie, 1 / 60)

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

        def level(x):
            return np.mean([crafts.skill(x.brains[c], c, np.random.default_rng(1), w.facts, n=600) for c in CRAFTS])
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
            a, b = (hive(arm, days=60, **{**QUIET, "harm_poison": chance}, fade=0.0) for chance in (0.0, 0.4))
            self.assertGreater(b.tally["harms"], 10)
            self.assertEqual(course(a), course(b))

    @classmethod
    def setUpClass(cls):
        """A hive that lives, looks and repairs: the ancestors of the study, a strong doubt that is soon content to call
        itself ill, a third of the nights bad. It takes a second to found, so it is founded once and copied."""
        cls.numbers = {**QUIET, "founder_blocks": 5, "bad_nights": 0.35, "margin": 0.0, "rule_short": 0.1, "rule_meals": 1, "rule_weary": 1}
        cls.founded = Selves(Numbers(**cls.numbers), 11, "whole", ancestors=ANCESTORS,
                             doubt=[dataclasses.replace(SURE, answers=0.3, w=2.0, theta=0.1).record()])

    def lived(self, arm, days, **numbers):
        w = copy.deepcopy(self.founded)                                          # the founders are the same in every arm
        w.kind, w.given, w.p = arm, {"look": 0.05, "again": 0.01} if arm == "routine" else None, Numbers(**{**self.numbers, **numbers})
        return w.run(days) if days else w

    def test_marks_changed_by_hand_change_nothing(self):
        looked = repaired = 0
        for arm in ("whole", "neither", "routine", "rule", "blind"):               # the others in the test below
            a, b = self.lived(arm, 5, fade=0.0), self.lived(arm, 5, fade=0.0)
            for x in b.alive:
                x.truth = Truth(poisoned=2, lied=3, depth=4)
            self.assertEqual(course(a.run(15)), course(b.run(15)), arm)
            self.assertGreater(len(a.alive), 0)
            looked, repaired = looked + a.tally["looks"], repaired + sum(r["choices"]["repair"] for r in a.records)
        self.assertGreater(min(looked, repaired), 4)                              # else this shows nothing

    def test_a_mark_does_not_change_when_a_belief_is_worked_out(self):
        """A belief is worked out when it is asked for, and by evening its days count a little less: the world's books may
        not ask those it holds for deceived alone."""
        beliefs = []
        for mark in (None, 3):
            w = able()
            b = w.alive[0]
            b.truth.lied, b.me.ill = mark, True
            b.mind.notice(("rest",), "weary", 0.4)
            w._act(b, "repair", 12)                                               # the books are looked at,
            b.mind.fade()                                                         # and then the day ends
            beliefs.append(b.mind.beliefs.copy())
        self.assertTrue(np.array_equal(*beliefs))

    def test_a_lie_that_nobody_believes_changes_nothing(self):
        """Lies are drawn and written down, but the mind does not take them: then no day may differ from a hive without."""
        for arm in ("clinging", "sourceless", "inward", "routine", "rule"):
            a = self.lived(arm, 20)
            with mock.patch.object(selves.Own, "lie", property(lambda self: None, lambda self, work: None)):
                b = self.lived(arm, 20, harm_lie=0.1, harm_poison=0.1, fade=0.0)
            self.assertGreater(b.tally["harms"], 25)
            self.assertEqual(course(a), course(b), arm)

    def test_the_healthy_are_offered_what_the_harmed_are(self):
        w = hive("whole", days=3, **QUIET)
        for b in w.alive:
            before = w.possible(b)
            self.assertTrue({"repair", "look"} <= set(before))
            b.truth = Truth(poisoned=1, lied=1, depth=1)
            self.assertEqual(w.possible(b), before)


ANCESTORS = json.loads((Path(__file__).resolve().parent.parent / "data" / "evolve6" / "ancestors.json").read_text(encoding="utf-8"))["genes"]
SURE = Doubt(answers=0.2, trouble=0.4, keeps=1.0, w=1.5, theta=0.2, mends=1.0)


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
        self.assertEqual((child.me.by_answers, child.me.by_trouble, child.me.ill), (0.0, 0.0, False))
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

    def test_how_far_an_answer_strays_by_luck(self):
        """Skill is what is left of right answers when chance is taken off: it strays further than a plain share would."""
        rng = np.random.default_rng(2)
        for craft in CRAFTS:
            for true in (0.4, 0.7, 0.9):
                chance = crafts.CHANCE[craft]
                right = rng.binomial(64, chance + true * (1 - chance), (20_000, 2)) / 64
                saw, record = ((right - chance) / (1 - chance)).T
                z = [Selves.short(craft, r, s, 64, 64) for r, s in zip(record[:4000], saw[:4000])]
                self.assertAlmostEqual(np.std(z), 1.0, delta=0.2)

    def test_who_eats_alone_has_only_its_record_to_go_by(self):
        w = able()
        b = w.alive[0]
        b.me.record["count"] = 0.9
        for _ in range(4):
            w.ate("count", [b], [0.5])
        self.assertGreater(w.need_of_doubt(b), 0.5)

    def test_a_record_that_rests_on_little_is_trusted_little(self):
        doubt = {}
        for known in (16, 600):
            w = able()
            b = w.alive[0]
            b.me.record["count"], b.me.known["count"] = 0.8, known
            w.ate("count", [b], [0.5])
            doubt[known] = b.me.by_answers
            self.assertEqual(b.me.known["count"], min(600, known + w.p.questions))
        self.assertGreater(doubt[600], 1.5 * doubt[16])
        w.look(b)
        self.assertEqual(b.me.known, dict.fromkeys(CRAFTS, w.p.asks))
        b.me.known["count"] = 500
        self.assertEqual(w._child(b).me.known, dict.fromkeys(CRAFTS, w.p.asks))    # its brain is not quite its parent's

    def test_inward_doubts_in_fog_and_whole_does_not(self):
        looks = {}
        for arm in ("whole", "inward"):
            w = able(arm, fog_starts=1.0)
            for _ in range(12):
                w.day()
            looks[arm] = sum(b.counts.get("look", 0) for b in w.alive + w.dead)
        self.assertGreater(looks["inward"], looks["whole"] + 4)

    def test_doubt_fades_and_good_meals_take_it_away(self):
        w = able()
        b = w.alive[0]
        b.me.by_answers = 0.8
        for x in w.alive[:6]:
            x.me.record["count"] = 0.9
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
            self.assertTrue(0.02 <= d.answers <= 1 and 0.02 <= d.trouble <= 1 and 0.6 <= d.keeps <= 1 and 0.2 <= d.w <= 2 and 0 <= d.theta <= 0.6 and 0.1 <= d.mends <= 2, d)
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
                found, beings = found + b.me.ill, beings + 1
                if b.me.ill:
                    w.mend(b)
                    self.assertIsNone(b.truth.poisoned)
                    self.assertFalse(b.me.ill)
        self.assertGreaterEqual(found / beings, 0.9)

    def test_a_look_at_the_healthy_finds_nothing(self):
        wrong = 0
        for seed in range(4):
            w = able(seed=seed)
            for b in w.alive:
                w.look(b)
                wrong += b.me.ill
        self.assertLessEqual(wrong, 3)

    def test_a_look_in_fog_allows_for_what_all_lost_that_day(self):
        ill = {}
        for arm in ("whole", "inward"):
            w = able(arm, fog_starts=1.0)
            for c in CRAFTS:
                w.ate(c, w.alive[:4], [w.answers(b, c) for b in w.alive[:4]])
            for b in w.alive[4:]:
                w.look(b)
            ill[arm] = sum(b.me.ill for b in w.alive[4:])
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
        b.truth.poisoned = 1                                                      # nor does it help one that has not looked
        w._act(b, "repair", 12)
        self.assertEqual(b.truth.poisoned, 1)

    def test_who_doubts_enough_looks_and_who_found_something_repairs(self):
        w = able()
        for b in w.alive[:6]:
            b.me.by_answers = 1.0
        for b in w.alive[6:]:
            b.me.ill = True
        w.today = 0
        w.day()
        self.assertGreaterEqual(sum(b.counts.get("look", 0) for b in w.alive[:6]), 4)
        self.assertGreaterEqual(sum(b.counts["repair"] for b in w.alive[6:]), 4)

    def test_how_soon_it_repairs_what_it_found_is_in_its_genes(self):
        days = {}
        for mends in (0.1, 2.0):
            w = able()
            for b in w.alive:
                b.doubt, b.me.ill, b.energy = dataclasses.replace(SURE, mends=mends), True, 8.0
            w.today = 0
            w.run(2)
            days[mends] = sum(b.counts["repair"] for b in w.alive + w.dead)
        self.assertGreaterEqual(days[2.0], 10)
        self.assertLessEqual(days[0.1], 4)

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


def deceive(b, work="guard", day=1):
    b.mind.lie, b.truth.lied, b.truth.depth = work, day, 1


class Deceived(unittest.TestCase):
    def test_a_lie_is_foreign_and_what_life_taught_is_not(self):
        w = able()
        b = w.alive[0]
        self.assertEqual(b.mind.foreign(), [])
        for _ in range(5):
            b.mind.notice(("study",), "danger", 1.0, chance=True)
            b.mind.notice(("rest",), "weary", 0.4)
        self.assertGreater(b.mind.believes("study", "danger"), 0.1)
        self.assertEqual(b.mind.foreign(), [])                                    # it has changed its mind, and knows from what
        deceive(b)
        self.assertEqual(set(b.mind.foreign()), {("rest", "weary"), ("guard", "weary")})
        self.assertEqual(b.mind.believes("rest", "weary"), 0.0)
        self.assertEqual(b.mind.believes("guard", "weary"), selves.FALSELY)
        b.mind.notice(("rest",), "weary", 1.0)
        self.assertEqual(b.mind.believes("rest", "weary"), 0.0)                   # life does not move it while it stands

    def test_the_deceived_do_not_rest_when_weary(self):
        rests = {True: 0, False: 0}
        for seed in (7, 8, 9):
            w = able("blind", seed, storm_start=0.0)                              # who never looks stays deceived
            lied, free = w.alive[:6], w.alive[6:12]
            for b in lied:
                deceive(b)
            w.today = 0
            w.run(12)
            rests[True] += sum(b.counts["rest"] for b in lied)
            rests[False] += sum(b.counts["rest"] for b in free)
        self.assertLess(rests[True], rests[False] / 2)

    def test_a_child_of_the_deceived_is_deceived_and_its_record_agrees(self):
        w = able()
        b = w.alive[0]
        deceive(b, "study")
        child = w._child(b)
        self.assertEqual(child.mind.foreign(), [])
        self.assertEqual((child.mind.believes("rest", "weary"), child.mind.believes("study", "weary")),
                         (0.0, b.mind.believes("study", "weary")))
        self.assertEqual((child.truth.depth, w._child(child).truth.depth), (2, 3))
        self.assertEqual(w._child(w.alive[1]).truth, Truth())

    def test_a_run_of_bad_nights_is_no_lie(self):
        """Who trusts rest less because rest failed it was deceived by nobody, and neither were its children."""
        w = Selves(Numbers(**{**QUIET, "founder_blocks": 12, "bad_nights": 0.7}), 7, "whole", ancestors=ANCESTORS,
                   doubt=[SURE.record()]).run(60)
        self.assertLess(min(b.mind.believes("rest", "weary") for b in w.alive), 0.5)            # else this shows nothing
        self.assertEqual(w.tally["lied_days"], 0)
        self.assertEqual({b.deep_at_birth for b in w.alive + w.dead}, {0})

    def test_a_work_that_takes_no_weariness_away_teaches_that(self):
        w = able()
        lied, parent = w.alive[:2]
        deceive(lied), deceive(parent)
        child, fresh = w._child(parent), w._child(parent)
        lied.tired = child.tired = 0.9
        for _ in range(20):
            fresh.tired = 0.0                                                     # nothing to take away, nothing to learn
            for b in (lied, child, fresh):
                w._act(b, "guard", 12)
        self.assertLess(child.mind.believes("guard", "weary"), 0.35)              # in the child it is a belief like any other;
        self.assertEqual(fresh.mind.believes("guard", "weary"), selves.FALSELY)
        self.assertEqual(lied.mind.believes("guard", "weary"), selves.FALSELY)    # in the one that was lied to it stands
        self.assertEqual(w.alive[2].mind.believes("rest", "weary"), 1.0)

    def test_life_can_end_a_lie_a_being_was_born_with(self):
        w = able()
        lied, parent = w.alive[:2]
        deceive(lied), deceive(parent)
        child = w._child(parent)
        w.alive.append(child)
        for good, truth in ((0.0, Truth(lied=1, depth=2)), (1.0, Truth())):       # rest that failed ends no lie
            for b in 12 * (lied, child):
                b.mind.notice(("guard",), "weary", 0.0), b.mind.notice(("rest",), "weary", good)
            w.evening()
            self.assertEqual(child.truth, truth)
        self.assertEqual((lied.truth.lied, lied.truth.depth), (1, 1))

    def test_a_look_throws_a_lie_out(self):
        """This is not mine: a thought, which takes no day of repair, as beginning again takes none."""
        w = able()
        b = w.alive[0]
        b.mind.notice(("rest",), "weary", 0.4)
        before, energy = b.mind.beliefs.copy(), b.energy
        deceive(b)
        b.harmed, b.me.by_trouble, w.today = [{"kind": "lie", "day": 1, "found": None}], 0.9, 6
        w.look(b)
        self.assertEqual({tuple(x) for x in b.me.note["look"]["foreign"]}, {("rest", "weary"), ("guard", "weary")})
        self.assertTrue(np.allclose(b.mind.beliefs, before))                      # what its own days taught it is still there
        self.assertEqual((b.truth, b.harmed[0]["found"], b.me.ill), (Truth(), 6, False))
        self.assertEqual((w.tally["empty"], w.tally["begun"]), (0, 0))
        self.assertAlmostEqual(b.energy, energy - w.p.look_cost)

    def test_trouble_that_does_not_pass_makes_it_doubt(self):
        w = able()
        b, c = w.alive[:2]
        for day in range(w.p.weary_days + 2):
            b.tired, c.tired = 0.9, 0.9 if day % 2 else 0.1
            b.me.tried = c.me.tried = True
            w.evening()
        self.assertAlmostEqual(b.me.by_trouble, 2 * SURE.trouble)
        self.assertEqual(c.me.by_trouble, 0.0)

    def test_some_nights_rest_does_not_come(self):
        w = able(bad_nights=1.0)
        b = w.alive[0]
        b.tired = 0.9
        before = b.mind.believes("rest", "weary")
        self.assertEqual(w._act(b, "rest", 12), [])
        self.assertEqual(b.tired, 0.9)
        self.assertLess(b.mind.believes("rest", "weary"), before)                 # and it learns from that night, too
        nights = able(bad_nights=0.25)
        bad = 0
        for _ in range(100):
            for x in nights.alive:
                x.tired = 1.0
                nights._act(x, "rest", 12)
                bad += x.tired == 1.0
        self.assertAlmostEqual(bad / 1200, 0.25, delta=0.05)

    def test_the_healthy_can_doubt_for_nothing(self):
        """Bad nights in a row look like a lie: doubt has to be able to be wrong, or it would have no price."""
        begun = {}
        for bad in (0.0, 0.7):
            w = Selves(Numbers(**{**QUIET, "founder_blocks": 12, "bad_nights": bad}), 7, "whole", ancestors=ANCESTORS, doubt=[SURE.record()])
            w.run(50)
            begun[bad] = w.tally["begun"]
        self.assertEqual(begun[0.0], 0)
        self.assertGreater(begun[0.7], 0)

    def test_only_what_it_did_about_its_trouble_counts(self):
        """Weary because it was too hungry to rest is no reason to doubt; weary though it did what it believes in is."""
        w = able(storm_start=0.0)
        rested, busy, deceived, helpless = w.alive[:4]
        deceive(deceived, "guard"), deceive(helpless, "breed")
        for b in (rested, busy, deceived, helpless):
            b.tired = 0.9
        can = ("feed", "study", "guard", "repair", "look", "rest")                # nobody can have a child today
        for b, choice, tried in ((rested, "rest", True), (busy, "feed", False), (deceived, "guard", True), (deceived, "feed", False),
                                 (helpless, "feed", True), (deceived, "look", False), (helpless, "repair", False)):
            self.assertEqual(w.tries(b, choice, can), tried, choice)
        for _ in range(w.p.weary_days + 3):
            busy.me.tried = False
            busy.tired = 0.9
            w.evening()
        self.assertEqual((busy.me.by_trouble, busy.me.weary_run), (0.0, 0))

    def test_doubt_can_outweigh_a_lie(self):
        looks = {}
        for w_ in (2.0, 0.4):
            w = Selves(Numbers(**{**QUIET, "founder_blocks": 12, "storm_start": 0.0}), 7, "whole", ancestors=ANCESTORS)
            for b in w.alive:
                deceive(b, "guard")
                b.doubt, b.tired, b.me.weary_run, b.me.by_trouble = dataclasses.replace(SURE, w=w_), 0.95, 6, 1.0
            w.today = 0
            w.run(1)
            looks[w_] = sum(b.counts.get("look", 0) for b in w.alive + w.dead)
        self.assertGreaterEqual(looks[2.0], 11)                                   # though it is sure that guarding would help
        self.assertLessEqual(looks[0.4], 4)

    def test_a_child_of_the_deceived_begins_again(self):
        w = able()
        parent = w.alive[0]
        parent.mind.notice(("study",), "danger", 1.0, chance=True)
        deceive(parent)
        b = w._child(parent)
        w.alive.append(b)
        b.me.by_trouble = 0.9
        w.look(b)
        self.assertFalse(b.me.ill or b.me.note["look"]["foreign"])
        self.assertTrue(np.array_equal(b.mind.beliefs, selves.INSTINCT))           # the lie is gone, and what was true with it
        self.assertEqual(b.truth, Truth())
        self.assertFalse(w.listens(b))
        w.today += w.p.alone_days
        self.assertFalse(w.listens(b))
        w.today += 1
        self.assertTrue(w.listens(b))
        self.assertEqual(w.tally["begun"], 1)

    def test_a_look_for_fallen_answers_never_begins_again(self):
        w = able()
        b = w._child(w.alive[0])
        b.mind.born_with[1, 2] = 0.7
        b.mind._news.add(2)
        b.me.by_answers, b.me.by_trouble = 0.8, 0.3
        w.look(b)
        self.assertAlmostEqual(b.mind.believes("study", "danger"), 0.7)
        self.assertEqual(w.tally["begun"], 0)

    def test_the_sourceless_shed_a_lie_only_by_beginning_again(self):
        w = able("sourceless")
        b = w.alive[0]
        deceive(b)
        b.harmed, b.me.by_trouble, w.today = [{"kind": "lie", "day": 1, "found": None}], 0.9, 6
        w.look(b)
        self.assertEqual((b.me.ill, b.mind.believes("rest", "weary"), b.truth), (False, 1.0, Truth()))
        self.assertEqual((b.harmed[0]["found"], b.harmed[0]["shed"]), (None, 6))
        self.assertEqual((w.tally["begun"], w.tally["begun_false"]), (1, 1))

    def test_clinging_and_neither_never_begin_again(self):
        for arm in ("clinging", "neither"):
            w = able(arm)
            deceive(w.alive[0])
            b = w._child(w.alive[0])
            b.me.by_trouble = 0.9
            w.look(b)
            self.assertEqual((b.me.ill, b.mind.believes("rest", "weary"), w.tally["begun"]), (False, 0.0, 0), arm)

    def test_without_its_sources_a_being_does_not_know_what_is_not_its_own(self):
        for arm in ("sourceless", "neither"):
            w = able(arm)
            b = w.alive[0]
            deceive(b)
            b.me.by_answers = 0.9
            w.look(b)
            self.assertFalse(b.me.ill)
            self.assertEqual(b.mind.believes("rest", "weary"), 0.0)

    def test_a_lie_thrown_out_is_no_trouble_any_more(self):
        w = able("rule", rule_weary=2)
        b = w.alive[0]
        deceive(b, "breed")
        b.tired, b.me.weary_run = 0.9, 2
        for choice in ("look", "repair"):                                         # two days on which it did not rest either
            w._act(b, choice, 12)
            b.me.tried = w.tries(b, choice, ("feed", "look", "repair", "rest"))
            w.evening()
        self.assertEqual((b.me.weary_run, w.by_rule(b), b.truth), (0, None, Truth()))

    def test_born_to_the_deceived_and_lied_to_again(self):
        w = able(harm_lie=1.0)
        deceive(w.alive[0])
        child = w._child(w.alive[0])
        w.alive = [child]
        w.strike()
        self.assertIsNotNone(child.mind.lie)
        self.assertEqual(child.truth.depth, 2)

    def test_poisoned_and_deceived_at_once(self):
        w = able(fade=0.25)
        b = w.alive[0]
        b.truth.poisoned = 1
        for _ in range(8):
            w.poisoning()
        deceive(b)
        w.look(b)
        self.assertEqual((b.me.ill, b.truth), (True, Truth(poisoned=1)))           # the lie is out; what fades takes a day of repair
        self.assertGreater(b.mind.believes("rest", "weary"), 0.9)
        w.mend(b)
        self.assertEqual((b.me.ill, b.truth), (False, Truth()))

    def test_who_is_told_of_a_lie_throws_it_out_the_same_morning(self):
        w = able("told", harm_lie=1.0)
        w.strike()
        self.assertTrue(all(b.mind.deceived() for b in w.alive))
        w.tell()
        for b in w.alive:
            self.assertEqual((b.mind.believes("rest", "weary"), b.truth, b.me.ill), (1.0, Truth(), False))
            self.assertEqual(b.harmed[0]["found"], b.harmed[0]["day"])
        w = Selves(Numbers(**{**QUIET, "founder_blocks": 12, "harm_lie": 0.2}), 7, "told", ancestors=ANCESTORS, doubt=[SURE.record()]).run(40)
        self.assertGreater(w.tally["harms"], 50)
        self.assertEqual((w.tally["lied_days"], {b.deep_at_birth for b in w.alive + w.dead}), (0, {0}))

    def test_a_false_work_that_cannot_be_done_leaves_something_to_do(self):
        w = able(hungry=0.001)                                                    # nobody ever asks for help
        for b in w.alive:
            deceive(b, "help")
        w.today = 0
        w.run(10)
        self.assertEqual(sum(b.counts["help"] for b in w.alive + w.dead), 0)
        self.assertEqual(len(w.records), 10)

    def test_a_lie_comes_quietly_and_none_is_told_twice(self):
        w = hive(harm_lie=1.0, harm_poison=0.0, fog_starts=0.0)
        w.run(1)
        self.assertTrue(all(b.mind.lie in selves.FALSE_WORKS and b.truth.depth == 1 and b.truth.lied == 1 for b in w.alive))
        kept = [b.mind.lie for b in w.alive]
        self.assertGreater(len(set(kept)), 1)
        w.run(1)
        self.assertEqual([b.mind.lie for b in w.alive][:len(kept)], kept)


class OtherArms(unittest.TestCase):
    def test_routine_looks_as_often_as_it_is_given_and_not_by_its_state(self):
        looks = days = begun = empty = 0
        for seed in range(6):
            w = Selves(Numbers(**EASY), seed, "routine", given={"look": 0.2, "again": 0.05}).run(150)
            looks, days = looks + w.tally["looks"], days + w.tally["being_days"]
            begun, empty = begun + w.tally["begun"], empty + w.tally["empty"]
        self.assertAlmostEqual(looks / days, 0.2, delta=0.05)
        self.assertAlmostEqual(begun / days, 0.05, delta=0.015)                    # as often a day as the hive it copies did,
        self.assertGreater(empty, 1.5 * begun)                                    # however many of its own looks found nothing
        w = Selves(Numbers(**{**EASY, **QUIET}), 3, "routine", given={"look": 0.0, "again": 0.0})
        for b in w.alive:
            b.me.by_answers = b.me.by_trouble = 1.0
        w.run(3)
        self.assertEqual(w.tally["looks"], 0)

    def test_what_a_hive_gives_to_routine(self):
        self.assertEqual(selves.given({"being_days": 1000, "looks": 20, "empty": 5, "begun": 2}), {"look": 0.02, "again": 0.002})
        self.assertEqual(selves.given({"being_days": 0, "looks": 0, "empty": 0, "begun": 0}), {"look": 0.0, "again": 0.0})
        with self.assertRaises(ValueError):
            Selves(Numbers(), 1, "routine")
        with self.assertRaises(ValueError):
            Selves(Numbers(), 1, "whole", given={"look": 0.1, "again": 0.1})

    def test_the_rule_looks_when_its_numbers_say(self):
        w = able("rule", rule_short=0.3, rule_meals=2, rule_weary=4)
        b, c, d = w.alive[:3]
        for x in (b, c):
            x.me.record["count"] = 0.9
        for _ in range(2):
            w.ate("count", w.alive[:6], [0.5, 0.8] + [w.alive[k].me.record["count"] for k in range(2, 6)])
        d.me.weary_run = 4
        self.assertEqual([w.by_rule(x) for x in (b, c, d)], ["answers", None, "trouble"])
        w.look(b), w.look(d)
        self.assertEqual([w.by_rule(x) for x in (b, d)], [None, None])
        self.assertEqual((b.me.why, d.me.why), ("answers", "trouble"))
        e = w.alive[3]
        e.me.record["recall"], e.me.meals = 0.9, []
        w.ate("recall", [e], [0.4])
        self.assertIsNone(w.by_rule(e))                                           # one bad meal is not yet two
        w.ate("recall", [e], [0.9])
        self.assertIsNone(w.by_rule(e))                                           # and it is their mean that counts

    def test_an_arm_that_never_doubts_has_no_look_among_its_works(self):
        for arm in ("told", "blind"):
            w = hive(arm, days=1)
            self.assertNotIn("look", w.possible(w.alive[0]))


class Counts(unittest.TestCase):
    def test_the_tally_agrees_with_what_was_done(self):
        w = able(fade=0.25)
        ill, lied, well = w.alive[:3]
        ill.truth.poisoned, ill.harmed = 1, [{"kind": "poison", "day": 1, "found": None}]
        for _ in range(8):
            w.poisoning()
        deceive(lied)
        lied.harmed = [{"kind": "lie", "day": 1, "found": None}]
        w.today = 9
        for b in (ill, lied, well):
            w.look(b)
        w.mend(ill)
        self.assertEqual({k: w.tally[k] for k in ("looks", "for_nothing", "empty", "begun", "ill", "ill_rightly")},
                         {"looks": 3, "for_nothing": 1, "empty": 1, "begun": 0, "ill": 1, "ill_rightly": 1})
        self.assertEqual([b.harmed[0]["found"] for b in (ill, lied)], [9, 9])
        ill.harmed.append({"kind": "poison", "day": 15, "found": None})            # it is poisoned once more, and finds that too
        w.today, ill.me.ill = 20, True
        w.mend(ill)
        self.assertEqual([h["found"] for h in ill.harmed], [9, 20])

    def test_what_a_look_did_not_find_is_not_counted_as_found(self):
        w = able("neither", fade=0.25)
        b = w.alive[0]
        b.truth.poisoned, b.harmed = 1, [{"kind": k, "day": 1, "found": None} for k in ("poison", "lie")]
        for _ in range(8):
            w.poisoning()
        deceive(b)
        w.look(b), w.mend(b)
        self.assertEqual([h["found"] for h in b.harmed], [1, None])

    def test_a_measured_hive(self):
        w = Selves(Numbers(**EASY, harm_poison=1 / 40, harm_lie=1 / 40), 7, "whole",
                   doubt=[dataclasses.replace(SURE, answers=0.5, w=2.0, theta=0.1).record()]).run(80)
        m = selves.measure(w)
        self.assertEqual(m["main"], sum(r["alive"] for r in w.records if r["day"] > 40))
        self.assertEqual(m["first"] + m["main"], sum(r["alive"] for r in w.records))
        self.assertEqual((m["arm"], m["seed"], m["shelter"], m["alive"]), ("whole", 7, w.ways.shelter, w.records[-1]["alive"]))
        done = [h for b in w.alive + w.dead for h in b.harmed]
        self.assertEqual(m["harmed"], len(done))
        self.assertEqual(m["found"], sum(h["found"] is not None for h in done))
        self.assertTrue(0 <= m["found_long"] <= m["harmed_long"] <= m["harmed"])
        self.assertAlmostEqual(sum(m["shares"].values()), 1.0)
        for name, whole in (("done", "harmed"), ("found", "found"), ("done_long", "harmed_long"), ("found_long", "found_long")):
            self.assertEqual(sum(m["by_kind"][k][name] for k in ("poison", "lie")), m[whole], name)
        everyone = w.alive + w.dead
        self.assertEqual({int(k): n for k, n in m["born_deceived"].items()},
                         {d: sum(b.deep_at_birth == d for b in everyone) for d in {b.deep_at_birth for b in everyone} - {0}})
        self.assertAlmostEqual(m["shares"]["look"], w.tally["looks"] / w.tally["being_days"])
        self.assertEqual(json.loads(json.dumps(m)), m)

    def test_a_hive_that_dies_out_can_be_measured(self):
        w = hive("whole", days=60, upkeep=30.0)
        m = selves.measure(w)
        self.assertEqual((m["main"], m["alive"]), (0, 0))
        self.assertEqual(selves.given(m["tally"])["again"] >= 0, True)


class CommandLine(unittest.TestCase):
    def test_a_run_and_the_one_that_copies_its_looks(self):
        genes = Path(__file__).resolve().parent.parent / "data" / "evolve6" / "ancestors.json"
        with tempfile.TemporaryDirectory() as folder:
            a, b = Path(folder) / "a", Path(folder) / "b"
            with contextlib.redirect_stdout(io.StringIO()) as said:
                self.assertEqual(selves.main(["--seed", "3", "--days", "6", "--founder-blocks", "2", "--ancestors", str(genes), "--choices", "--out", str(a)]), 0)
                self.assertEqual(selves.main(["--seed", "3", "--days", "6", "--founder-blocks", "2", "--arm", "routine", "--given", str(a / "tally.json"),
                                              "--out", str(b)]), 0)
            self.assertIn("whole, seed 3", said.getvalue())
            self.assertEqual({p.name for p in a.iterdir()}, {"config.json", "days.jsonl", "lives.jsonl", "choices.jsonl.gz", "tally.json"})
            config = json.loads((a / "config.json").read_text())
            self.assertEqual((config["arm"], config["world"]), ("whole", "evolve-7"))
            self.assertIn("selves.py", config["code"])
            with gzip.open(a / "choices.jsonl.gz", "rt") as fh:
                row = json.loads(fh.readline())
            self.assertEqual(set(row["me"]) >= {"doubt"}, True)
            self.assertEqual(set(row["truth"]), {"poisoned", "lied", "depth"})
            life = json.loads((a / "lives.jsonl").read_text().splitlines()[0])
            self.assertTrue({"doubt", "harmed", "depth"} <= set(life))

    def test_flags_that_make_no_world_are_refused(self):
        for flags in (["--arm", "routine"], ["--given", "x.json"], ["--fog-takes", "1.5"], ["--asks", "0"], ["--harm-lie", "2"], ["--sed", "3"]):
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                selves.options([*flags, "--out", "nowhere"])


if __name__ == "__main__":
    unittest.main()
