"""The colony of evolve-6: its days, bodies, hive, weather, arms and records."""
import dataclasses
import gzip
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import beings                                             # noqa: E402
import crafts                                             # noqa: E402
from beings import ARMS, World                            # noqa: E402
from mind import CHOICES, DRIVES, Genes, Reason           # noqa: E402

CALM = dict(storm_start=0.0)                              # no storm ever


def Params(**changed):
    """The numbers of the world, but for founders that studied one day and not twelve: a world is made ten times faster."""
    return beings.Params(**dict(dict(founder_blocks=1), **changed))


def world(arm="fixed", seed=7, **changed):
    return World(Params(**changed), seed, arm)


def scripted(w, plan):
    """The world, with each being's choice taken from `plan(being, possible)`."""
    def decide(being, senses, possible):
        return plan(being, possible), Reason("instinct", "hunger", None, 0.0)
    return mock.patch.object(w, "decide", decide)


class Bodies(unittest.TestCase):
    def test_energy_is_accounted_for(self):
        w = world("lottery", founder_blocks=12, income=25.0, supply=60.0, breed_from=14.0)      # plenty: children are born
        for _ in range(60):
            w.day()
        seen = {b.id: b for b in w.alive + w.dead}
        self.assertGreater(sum(r["births"] for r in w.records), 0)
        self.assertGreater(sum(b.received for b in seen.values()), 0)
        for b in seen.values():
            self.assertAlmostEqual(b.start_energy + b.income + b.received - b.spent - b.given, b.energy, places=9, msg=b.id)

    def after(self, work, b_changes=None, **changed):
        """A being after one day of a work in a calm hive of its own ways, and what its energy changed by."""
        w = World(Params(**dict(dict(CALM, ways=0, upkeep=3.0, founder_energy=30.0), **changed)), 7, "alone")
        b = w.alive[0]
        b.genes.eff = 1.0
        for k, v in (b_changes or {}).items():
            setattr(b, k, v)
        with scripted(w, lambda being, possible: work if being is b else "rest"):
            w.day()
        return w, b, b.energy - 30.0

    def test_every_work_costs_what_it_says(self):
        self.assertAlmostEqual(self.after("rest")[2], -1.5)                                # half the upkeep
        self.assertAlmostEqual(self.after("study", study_cost=0.7)[2], -3.7)
        self.assertAlmostEqual(self.after("guard", guard_cost=0.4)[2], -3.4)
        self.assertAlmostEqual(self.after("repair", dict(hurt_since=0), repair_cost=2.5)[2], -5.5)
        w, b, change = self.after("breed", dict(born=-20), child_energy=11.0)
        self.assertAlmostEqual(change, -14.0)
        self.assertEqual([c.start_energy for c in w.alive if c.parent == b.id], [11.0])
        storm = dict(storm_start=1.0, storm_end=0.0, attack=0.9999, breach=1.0, breach_sheltered=0.0, breach_cost=4.0)
        self.assertAlmostEqual(self.after("study", study_cost=0.0, **storm)[2], -7.0)      # an attack got through
        self.assertAlmostEqual(self.after("guard", guard_cost=0.0, **storm)[2], -3.0)      # and here it did not

    def test_a_meal_is_skill_times_richness(self):
        for skill in (0.25, 1.0):
            with mock.patch.object(beings.crafts, "skill", return_value=skill):
                w, b, change = self.after("feed", dict(estimate={"lore": 1.0, "count": 0.0, "recall": 0.0}), income=4.0, supply=99.0)
            self.assertAlmostEqual(change + 3.0, 4.0 * skill * w.records[0]["richness"][0])

    def test_study_goes_at_the_pace_of_the_hive(self):
        with mock.patch.object(beings.crafts, "study", wraps=crafts.study) as study:
            w = World(Params(**CALM), 7, "alone")
            with scripted(w, lambda being, possible: "study"):
                w.day()
        self.assertEqual({call.kwargs["pace"] for call in study.call_args_list[-12:]}, {w.ways.pace})
        self.assertNotEqual(w.ways.pace, 1.0)

    def test_each_choice_does_what_it_says(self):
        rows = {"rest": lambda b, e, t: self.assertLess(b.tired, t),
                "guard": lambda b, e, t: self.assertEqual(b.last, {"guard": 1}),
                "study": lambda b, e, t: self.assertGreater(b.days_studied, 0)}
        for choice, check in rows.items():
            w = world(**CALM)
            b = w.alive[0]
            b.tired = 0.5
            with scripted(w, lambda being, possible, c=choice: c):
                w.day()
            check(b, b.start_energy, 0.5)
        w = world(**CALM)
        b = w.alive[0]
        b.hurt_since = 0
        with scripted(w, lambda being, possible: "repair" if "repair" in possible else "rest"):
            w.day()
        self.assertIsNone(b.hurt_since)

    def test_feeding_pays_by_skill_and_is_shared(self):
        rich = world(**CALM)
        for b in rich.alive:
            b.estimate = dict.fromkeys(crafts.CRAFTS, 1.0)
        with scripted(rich, lambda being, possible: "feed"), mock.patch.object(beings.crafts, "skill", return_value=1.0):
            rich.day()
        poor = world(**CALM)
        with scripted(poor, lambda being, possible: "feed"), mock.patch.object(beings.crafts, "skill", return_value=0.0):
            poor.day()
        self.assertGreater(sum(b.income for b in rich.alive), 0)
        self.assertEqual(sum(b.income for b in poor.alive), 0)
        crowded = world(supply=1.0, **CALM)
        for b in crowded.alive:
            b.estimate = dict.fromkeys(crafts.CRAFTS, 1.0)
        with scripted(crowded, lambda being, possible: "feed"), mock.patch.object(beings.crafts, "skill", return_value=1.0):
            crowded.day()
        self.assertLess(sum(b.income for b in crowded.alive), sum(b.income for b in rich.alive) / 2)

    def fed(self, skill=1.0, estimate=1.0, arm="fixed", **changed):
        """A world after one day on which every being fed, answering `skill` of its questions."""
        w = world(arm, **dict(CALM, **changed))
        for b in w.alive:
            b.estimate = dict.fromkeys(crafts.CRAFTS, estimate)
        with scripted(w, lambda being, possible: "feed"), mock.patch.object(beings.crafts, "skill", return_value=skill):
            w.day()
        return w

    def test_a_body_holds_no_more_than_full(self):
        w = self.fed(founder_energy=39.5, income=50.0)
        for b in w.alive:
            self.assertAlmostEqual(b.income, 0.5)                                  # the rest of the meal is lost
            self.assertAlmostEqual(b.energy, w.p.full - w.p.upkeep * b.genes.eff ** 2)

    def test_a_tired_being_wins_less(self):
        for costs in (0.3, 0.8):
            w = world(tired_costs=costs, supply=99.0, **CALM)
            rested, weary = w.alive[:2]
            weary.genes.eff = rested.genes.eff
            weary.tired = 1.0
            with scripted(w, lambda being, possible: "feed"), mock.patch.object(beings.crafts, "skill", return_value=0.5):
                w.day()
            self.assertAlmostEqual(weary.income / rested.income, 1 - costs)

    def test_a_being_remembers_what_it_got(self):
        alone, crowded = self.fed(supply=99.0), self.fed(supply=6.0)               # twelve on a food for six
        self.assertAlmostEqual(alone.records[0]["richness"][0], crowded.records[0]["richness"][0])
        food = max(alone.records[0]["richness"])
        for w, got in ((alone, food), (crowded, food / 2)):
            b = w.alive[0]
            went = [c for c in crafts.CRAFTS if b.richness[c] != 0.8]
            self.assertEqual(len(went), 1)
            here = w.records[0]["richness"][crafts.CRAFTS.index(went[0])] * (got / food)
            self.assertAlmostEqual(b.richness[went[0]], 0.8 + 0.5 * (here - 0.8))

    def test_what_was_learned_contents_for_some_days(self):
        w = world(**CALM)
        b = w.alive[0]
        b.estimate = dict.fromkeys(crafts.CRAFTS, 0.1)
        with scripted(w, lambda being, possible: "study"), mock.patch.object(beings.crafts, "skill", return_value=0.3):
            w.day()
        first = w.senses(b)["progress"]
        self.assertGreater(first, 0.3)
        with scripted(w, lambda being, possible: "rest"):
            seen = []
            for _ in range(8):
                w.day()
                seen.append(w.senses(b)["progress"])
        self.assertEqual(seen, sorted(seen, reverse=True))
        self.assertLess(seen[-1], first / 5)

    def test_hurt_costs_until_repaired(self):
        w = world(**CALM)
        b = w.alive[0]
        b.hurt_since = 0
        before = {k: v.copy() for k, v in b.brains["recall"].items()}
        with scripted(w, lambda being, possible: "rest"):
            w.day()
        self.assertFalse(np.array_equal(before["Wu"], b.brains["recall"]["Wu"]))
        b.hurt_since = None
        kept = b.brains["recall"]["Wu"].copy()
        with scripted(w, lambda being, possible: "rest"):
            w.day()
        self.assertTrue(np.array_equal(kept, b.brains["recall"]["Wu"]))

    def test_a_hungry_being_asks_and_can_be_helped(self):
        w = world(**CALM)
        b, rich = w.alive[0], w.alive[1]
        b.energy, b.start_energy = 5.0, 5.0
        with scripted(w, lambda being, possible: "rest"):
            w.day()
        self.assertIn(b.id, w.board.needs)
        rich.energy, rich.start_energy = 30.0, 30.0
        rich.income = rich.spent = rich.given = rich.received = 0.0
        with scripted(w, lambda being, possible: "help" if being is rich and "help" in possible else "rest"):
            w.day()
        self.assertGreater(b.received, 0)
        self.assertEqual(b.received, rich.given)

    def test_help_goes_to_the_neediest_and_once(self):
        w = world(**CALM)
        first, second, needy, needier = w.alive[:4]
        for b in w.alive:
            b.energy = 30.0
        needy.energy, needier.energy = 9.0, 5.0
        w.board.needs = {needy.id: 0.6 / 0.6, needier.id: 0.9 / 0.6}
        with scripted(w, lambda being, possible: "help" if being is first else "rest"):
            w.day()
        self.assertGreater(needier.received, 0)
        self.assertEqual((needy.received, first.came), (0, needier.id))
        self.assertNotIn(needier.id, {k for k, v in w.board.needs.items() if v > 0.9})      # its mark was taken down
        w = world(**CALM)
        w.alive[2].energy = 5.0
        w.board.needs = {w.alive[2].id: 1.0}
        with scripted(w, lambda being, possible: "help" if being in w.alive[:2] and "help" in possible else "rest"):
            w.day()
        self.assertEqual(sorted(b.came is None for b in w.alive[:2]), [False, True])        # one came too late: it gave nothing
        self.assertEqual(sum(b.given > 0 for b in w.alive[:2]), 1)

    def test_a_full_hive_has_no_place_for_a_child(self):
        w = world(most=13, founder_energy=39.0, **CALM)
        for b in w.alive:
            b.born = -20
        with scripted(w, lambda being, possible: "breed"):
            w.day()
        self.assertEqual(w.records[0]["births"], 1)
        came = [b.came for b in w.alive[:12]]
        self.assertEqual(sum(c is not None for c in came), 1)
        self.assertEqual([c for c in came if c][0], w.alive[-1].id)

    def test_a_storm_kills_only_when_it_gets_through(self):
        storm = dict(storm_start=1.0, storm_end=0.0, attack=0.9999, breach=1.0, breach_sheltered=0.0, breach_cost=5.0, ways=0,
                     founder_energy=1.0, upkeep=3.0)
        for work, cause in (("guard", "starved"), ("study", "killed")):
            w = World(Params(**dict(storm, upkeep=3.0 if work == "guard" else 0.01, study_cost=0.0)), 7, "alone")
            with scripted(w, lambda being, possible: work):
                w.day()
            self.assertEqual({b.cause for b in w.dead}, {cause}, work)

    def test_starving_and_old_age_end_a_life(self):
        w = world(**CALM)
        a, b = w.alive[:2]
        a.energy, a.start_energy = 0.2, 0.2
        b.lifespan = 0
        with scripted(w, lambda being, possible: "rest"):
            w.day()
        causes = {x.id: x.cause for x in w.dead}
        self.assertEqual((causes[a.id], causes[b.id]), ("starved", "old age"))

    def test_a_child_inherits_and_starts_without_memory(self):
        w = world(**CALM)
        p = w.alive[0]
        p.energy = p.start_energy = 40.0
        p.born = -30
        with scripted(w, lambda being, possible: "breed" if being is p and "breed" in possible else "rest"):
            w.day()
        child = [b for b in w.alive if b.parent == p.id][0]
        self.assertEqual(child.generation, p.generation + 1)
        self.assertEqual(float(child.mind.together.sum()), 0.0)
        self.assertFalse(np.array_equal(child.genes.w, p.genes.w))
        self.assertLess(np.abs(child.genes.w - p.genes.w).max(), 0.5)
        near = np.abs(child.brains["lore"]["Wu"] - p.brains["lore"]["Wu"]).max()
        self.assertTrue(0 < near < p.brains["lore"]["Wu"].std())
        self.assertIn(child.id, p.children)
        fresh = w.senses(p)["new_child"]
        self.assertGreater(fresh, 0.8)
        for _ in range(9):
            with scripted(w, lambda being, possible: "rest"):
                w.day()
        self.assertEqual(w.senses(p)["new_child"] if p in w.alive else 0.0, 0.0)      # it fades as it may breed again

    def test_a_being_always_has_something_to_do(self):
        w = world(**CALM)
        b = w.alive[0]
        b.energy = 0.5
        self.assertEqual(set(w.possible(b)), {"feed", "study", "guard", "rest"})


class Hive(unittest.TestCase):
    def test_marks_fade(self):
        w = world(**CALM)
        w.board.alarm("x", 1.0)
        first = w.board.alarm_level()
        w.board.fade()
        self.assertAlmostEqual(w.board.alarm_level(), first * 0.6)
        for _ in range(20):
            w.board.fade()
        self.assertEqual(w.board.alarm_level(), 0.0)

    def test_an_attack_leaves_an_alarm(self):
        w = world(storm_start=1.0, storm_end=0.0, attack=1.0, breach=1.0, breach_sheltered=1.0)
        w.day()
        self.assertTrue(all(b.hurt_since is not None for b in w.alive))
        self.assertGreater(w.board.alarm_level(), 0)

    def test_deaf_beings_hear_other_days(self):
        w = world("deaf")
        w.heard = [{"alarm": k / 10, "need": 0.0, "crowd": k / 20, "tales": [("b%04d" % k, ("guard",), 0.0)]} for k in range(1, 9)]
        heard = [w.hears() for _ in range(200)]
        self.assertTrue(all(h in w.heard for h in heard))                                    # whole days, tales and all,
        self.assertEqual(len({h["alarm"] for h in heard}), 8)                                # now one, now another
        b = w.alive[0]
        self.assertEqual((w.senses(b, w.heard[4])["alarm"], w.senses(b, w.heard[4])["crowd"]), (0.5, 0.25))
        self.assertEqual(world("whole").hears(), None)                                       # the others hear their own day

    def test_the_lore_drifts_alike_in_every_arm(self):
        w, other = World(Params(), 7, "fixed"), World(Params(), 7, "instinct")
        del other.alive[6:]                                                                  # however many live to hear it
        for _ in range(31):
            w.day()
            other.day()
        self.assertNotEqual([r["alive"] for r in w.records], [r["alive"] for r in other.records])
        self.assertTrue(np.array_equal(w.facts, other.facts))


class Ways(unittest.TestCase):
    """What is true in one hive and not in another, and how a being finds it out."""
    STORM = dict(storm_start=1.0, storm_end=0.0, attack=1.0, breach=1.0, breach_sheltered=0.0)     # every day, everyone, every blow lands

    def hive(self, shelter, arm="alone", **changed):
        seed = next(s for s in range(100) if beings.Ways.of(Params(), s).shelter == shelter)
        return World(Params(**dict(self.STORM, **changed)), seed, arm)

    def test_a_hive_has_ways_of_its_own(self):
        seen = [beings.Ways.of(Params(), seed) for seed in range(40)]
        self.assertEqual({w.shelter for w in seen}, set(beings.SHELTERS))
        self.assertEqual(({w.mends for w in seen}, {w.pace for w in seen}), ({Params().mends, Params().lingers}, {Params().pays, Params().poor}))
        self.assertEqual(len({World(Params(), 7, arm).ways for arm in ARMS}), 1)          # the same in every arm
        alike = beings.Ways.of(Params(ways=0), 7)
        self.assertEqual((alike.shelter, alike.mends, alike.pace), ("guard", Params().rest_mends, 1.0))

    def test_only_the_sheltering_work_keeps_an_attack_out_and_for_three_days(self):
        for shelter in beings.SHELTERS:
            for work in ("guard", "study", "rest"):
                w = self.hive(shelter)
                with scripted(w, lambda being, possible: work if w.today == 1 else "feed"):
                    breaches = [w.day()["breaches"] for _ in range(4)]
                self.assertEqual(breaches[0], 0 if work == shelter else 12, "%s where %s shelters" % (work, shelter))
                if work == shelter:
                    self.assertEqual(breaches, [0, 0, 0, 12])

    def test_a_being_learns_what_kept_it_safe(self):
        w = self.hive("study", arm="alone", attack=0.999)
        first, second = w.alive[:2]
        with scripted(w, lambda being, possible: "study" if being is first else "guard"):
            w.day()
        self.assertGreater(first.mind.believes("study", "danger"), 0.0)
        self.assertLess(second.mind.believes("guard", "danger"), 1.0)
        self.assertEqual(first.mind.believes("guard", "danger"), 1.0)                     # it saw nothing of the others
        born = self.hive("study", arm="instinct")
        with scripted(born, lambda being, possible: "guard"):
            born.day()
        self.assertEqual(born.alive[0].mind.believes("guard", "danger"), 1.0)

    def test_a_shelter_that_holds_is_worth_what_instinct_promises(self):
        w = World(Params(ways=0, storm_start=1.0, storm_end=0.0, attack=0.999, founder_energy=39.0, income=40.0, supply=60.0), 7, "alone")
        with scripted(w, lambda being, possible: "guard" if w.today % 3 == 1 else "feed" if w.today % 3 else "rest"):
            for _ in range(30):
                w.day()
        self.assertAlmostEqual(np.mean([b.mind.believes("guard", "danger") for b in w.alive]), 1.0, delta=0.2)

    def test_a_whole_being_learns_from_what_others_tell(self):
        for arm in ("whole", "alone"):
            w = self.hive("study", arm=arm, founder_energy=39.0)
            studies, watches = w.alive[:2]
            with scripted(w, lambda being, possible: "study" if being is studies else "guard"):
                w.day()
                self.assertEqual(studies.mind.believes("guard", "danger"), 1.0)
                w.day()                                                                   # the morning after, it hears the alarms
            of_guard, of_study = studies.mind.believes("guard", "danger"), watches.mind.believes("study", "danger")
            if arm == "whole":
                self.assertLess(of_guard, 0.6)
                self.assertGreater(of_study, 0.0)
            else:
                self.assertEqual((of_guard, of_study), (1.0, 0.0), arm)

    def test_every_being_is_born_knowing_luck(self):
        w = World(Params(**CALM), 7, "whole")
        w.alive[0].energy = w.alive[0].start_energy = 40.0
        w.alive[0].born = -30
        with scripted(w, lambda being, possible: "breed" if "breed" in possible else "rest"):
            w.day()
        self.assertEqual(len(w.alive), 13)
        self.assertAlmostEqual(w.luck(), 0.2 / 0.7)
        self.assertEqual({b.mind.luck for b in w.alive}, {w.luck()})

    def test_nobody_is_told_its_own_tale(self):
        w = self.hive("study", arm="whole", founder_energy=39.0, attack=0.999)
        del w.alive[1:]                                                                   # alone in the hive
        only = w.alive[0]
        with scripted(w, lambda being, possible: "guard"):
            w.day()
        once = only.mind.believes("guard", "danger")
        w.p = dataclasses.replace(w.p, attack=0.0)
        with scripted(w, lambda being, possible: "feed"):
            w.day()
        self.assertLess(once, 1.0)
        self.assertAlmostEqual(only.mind.believes("guard", "danger"), once, delta=0.02)     # it only fades a little

    def test_the_deaf_hear_the_tales_of_another_day(self):
        w = self.hive("study", arm="deaf", founder_energy=39.0)
        quiet = w.alive[0]
        w.heard = [{"alarm": 0.0, "need": 0.0, "crowd": 0.3, "tales": [("b9999", ("guard",), 0.0)] * 20}]      # one day, long gone
        w.p = dataclasses.replace(w.p, attack=0.0)
        with scripted(w, lambda being, possible: "rest"):
            w.day()
        self.assertLess(quiet.mind.believes("guard", "danger"), 0.7)

    def test_a_being_feels_as_safe_as_it_believes(self):
        w = World(Params(ways=0, **CALM), 7, "whole")
        b = w.alive[0]
        with scripted(w, lambda being, possible: "guard"):
            w.day()
        w.today += 1
        w.board.alarm("x", 1.0)
        self.assertAlmostEqual(w.senses(b)["guarded"], 2 / 3)                             # on guard for two days more
        b.mind.beliefs[CHOICES.index("guard"), DRIVES.index("danger")] = 0.3              # but guarding has failed it here
        self.assertAlmostEqual(w.senses(b)["guarded"], 0.2)
        b.last = {"study": w.today - 1}
        self.assertAlmostEqual(w.senses(b)["guarded"], 0.0)
        b.mind.beliefs[CHOICES.index("study"), DRIVES.index("danger")] = 0.9
        self.assertAlmostEqual(w.senses(b)["guarded"], 0.6)

    def test_a_day_teaches_what_it_brought(self):
        fed = Bodies.fed(self, skill=1.0, arm="whole", meal=2.0, income=9.0, supply=99.0)
        b = fed.alive[0]
        self.assertGreater(b.mind.believes("feed", "hunger"), 1.0)                        # it filled more than its body hoped
        self.assertLess(Bodies.fed(self, skill=0.0, arm="whole").alive[0].mind.believes("feed", "hunger"), 1.0)
        slow, quick = (World(Params(ways=0, rest_mends=0.5, **CALM), 7, "whole") for _ in range(2))
        slow.ways, quick.ways = (beings.Ways("guard", m, 1.0) for m in (0.2, 0.9))
        for w in (slow, quick):
            w.alive[0].tired = 0.95
            with scripted(w, lambda being, possible: "rest"):
                w.day()
        self.assertLess(slow.alive[0].mind.believes("rest", "weary"), 1.0)
        self.assertGreater(quick.alive[0].mind.believes("rest", "weary"), 1.0)
        studied = World(Params(lesson=0.05, **CALM), 7, "whole")
        studied.alive[0].estimate = dict.fromkeys(crafts.CRAFTS, 0.1)
        with scripted(studied, lambda being, possible: "study"), mock.patch.object(beings.crafts, "skill", return_value=0.1):
            studied.day()
        self.assertLess(studied.alive[0].mind.believes("study", "curiosity"), 1.0)        # a day that taught it nothing

    def test_a_little_weariness_all_gone_is_a_rest_that_mends(self):
        w = World(Params(ways=0, rest_mends=0.5, **CALM), 7, "whole")
        w.alive[0].tired = 0.1
        with scripted(w, lambda being, possible: "rest"):
            w.day()
        self.assertGreaterEqual(w.alive[0].mind.believes("rest", "weary"), 0.99)


class Weather(unittest.TestCase):
    def test_the_same_seed_gives_the_same_weather_in_every_arm(self):
        skies = {}
        for arm in ARMS:
            w = world(arm)
            for _ in range(40):
                w.day()
            skies[arm] = [(r["storm"], r["richness"]) for r in w.records], w.weather.draws
        first = skies["whole"]
        for arm in ARMS[1:]:
            self.assertEqual(skies[arm][0], first[0], arm)
            self.assertTrue(np.array_equal(skies[arm][1], first[1]), arm)

    def test_food_is_rich_and_lean_for_weeks(self):
        w = world(**CALM)
        r = np.array([w.weather.richness(d) for d in range(400)])
        self.assertTrue(((r >= 0.2) & (r <= 1.6)).all())
        for k in range(3):
            self.assertGreater(np.ptp(r[:, k]), 0.5)                       # it changes
            self.assertGreater(np.corrcoef(r[:-7, k], r[7:, k])[0, 1], 0.5)  # but not from one week to the next


class Arms(unittest.TestCase):
    def test_every_arm_runs_sixty_days(self):
        for arm in ARMS:
            with self.subTest(arm=arm), tempfile.TemporaryDirectory() as tmp:
                w = World(Params(), 7, arm, shares={"feed": 3, "study": 3, "guard": 1, "rest": 1})
                w.run(60, Path(tmp), choices=True)
                text = (Path(tmp) / "days.jsonl").read_text()
                days = [json.loads(line) for line in text.splitlines()]
                self.assertTrue(len(days) == 60 or days[-1]["alive"] == 0, len(days))   # a colony may die out
                self.assertNotIn("NaN", text)

    def test_the_fixed_rule_follows_its_list(self):
        w = world(rule_alarm=0.1, rule_starving=8.0, rule_weary=0.7, rule_learned=0.4, rule_studies=16.0, rule_hungry=30.0)
        b = w.alive[0]
        b.tired, b.energy, b.estimate = 0.0, 39.0, dict.fromkeys(crafts.CRAFTS, 0.8)
        cases = [(dict(hurt_since=0, energy=1.0), {"alarm": 0.5}, "repair"), (dict(energy=1.0), {"alarm": 0.5}, "guard"),
                 (dict(energy=1.0, tired=1.0), {}, "feed"), (dict(energy=20.0, tired=1.0), {}, "rest"),
                 (dict(energy=20.0), {}, "feed"), (dict(energy=20.0), {"skill_lore": 0.0, "skill_count": 0.1, "skill_recall": 0.1}, "study"),
                 (dict(energy=9.0), {"skill_lore": 0.0, "skill_count": 0.1, "skill_recall": 0.1}, "feed"),
                 (dict(tired=1.0), {}, "rest"), (dict(), {}, "study")]
        for body, hive, want in cases:
            for k, v in body.items():
                setattr(b, k, v)
            s = dict(w.senses(b), **hive)
            self.assertEqual(w.fixed_rule(b, s, w.possible(b)), want)
            b.hurt_since, b.tired, b.energy = None, 0.0, 39.0

    def test_two_arms_never_learn_and_differ_in_what_they_are_born_believing(self):
        danger = DRIVES.index("danger")
        for shelter in beings.SHELTERS:
            seed = next(s for s in range(100) if beings.Ways.of(Params(), s).shelter == shelter)
            for arm, born in (("knowing", {shelter: 1.0}), ("careless", {})):
                w = World(Params(storm_start=0.5), seed, arm)
                want = np.eye(7)
                want[:, danger] = [born.get(c, 0.0) for c in CHOICES]
                for _ in range(30):
                    w.day()
                self.assertGreater(sum(r["attacks"] for r in w.records), 0)
                for b in w.alive + w.dead:
                    self.assertTrue(np.array_equal(b.mind.beliefs, want), (arm, shelter))

    def test_who_knows_what_instinct_says_lives_as_instinct_does(self):
        seed = next(s for s in range(100) if beings.Ways.of(Params(), s).shelter == "guard")
        knowing, instinct = (World(Params(), seed, arm).run(60).records for arm in ("knowing", "instinct"))
        self.assertEqual(knowing, instinct)

    def test_the_careless_guard_only_by_a_whim(self):
        with tempfile.TemporaryDirectory() as tmp:
            World(Params(storm_start=0.5), 7, "careless").run(40, Path(tmp), choices=True)
            with gzip.open(Path(tmp) / "choices.jsonl.gz", "rt", encoding="utf-8") as fh:
                rows = [json.loads(line) for line in fh]
        self.assertGreater(sum(r["senses"]["alarm"] > 0.3 for r in rows), 20)
        self.assertLessEqual({r["by"] for r in rows if r["choice"] == "guard"}, {"whim"})
        self.assertFalse([r for r in rows if r["lesson"] and not r["lesson"][3]])            # nothing it tells was learned

    def test_the_told_rule_shelters(self):
        for shelter in beings.SHELTERS:
            seed = next(s for s in range(100) if beings.Ways.of(Params(), s).shelter == shelter)
            w = World(Params(rule_alarm=0.1), seed, "told")
            b, plain = w.alive[0], World(Params(rule_alarm=0.1), seed, "fixed")
            deaf = World(Params(rule_alarm=2.0), seed, "told")                           # it is told, and heeds alarms by a measure of its own
            self.assertEqual(deaf.fixed_rule(deaf.alive[0], dict(deaf.senses(deaf.alive[0]), alarm=0.9), ("feed", "rest")), shelter)
            b.energy = plain.alive[0].energy = 20.0
            s = dict(w.senses(b), alarm=0.9)
            self.assertEqual(w.fixed_rule(b, s, w.possible(b)), shelter)
            self.assertEqual(plain.fixed_rule(plain.alive[0], s, plain.possible(plain.alive[0])), "guard")

    def test_the_rota_does_its_shares(self):
        w = World(Params(**CALM), 7, "rota", shares={"feed": 1, "rest": 3})
        for _ in range(30):
            w.day()
        counts = {c: sum(r["choices"].get(c, 0) for r in w.records) for c in CHOICES}
        self.assertGreater(counts["rest"], 2 * counts["feed"])
        self.assertEqual(sum(v for c, v in counts.items() if c not in ("feed", "rest")), 0)

    def test_the_rota_owes_what_was_not_possible(self):
        # nobody can breed before its tenth day, nor again for eight days: the rota still ends with its amounts
        amounts = {"feed": 60, "study": 15, "guard": 5, "breed": 4, "rest": 16}
        w = World(Params(income=25.0, supply=60.0, most=80, **CALM), 7, "rota", shares=amounts).run(100)
        done = {c: sum(r["choices"][c] for r in w.records) for c in CHOICES}
        for c in CHOICES:
            self.assertAlmostEqual(done[c] / sum(done.values()), amounts.get(c, 0) / 100, delta=0.01, msg=c)


class Records(unittest.TestCase):
    def test_no_number_bounds_a_hive(self):
        self.assertGreater(Params().most, 300)                                               # food does; 109 lived at once at most, in the study

    def test_a_run_writes_the_same_bytes_twice(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("a", "b"):
                World(Params(), 11, "whole").run(40, Path(tmp) / name, choices=True)
            for file in sorted((Path(tmp) / "a").iterdir()):
                self.assertEqual(file.read_bytes(), (Path(tmp) / "b" / file.name).read_bytes(), file.name)

    def test_a_run_writes_only_in_its_folder(self):
        written, watching = [], [True]

        def watch(event, args):                                                     # the interpreter tells of every file it opens
            if watching[0] and event == "open" and isinstance(args[0], (str, bytes)) and (
                    set(args[1] or "") & set("wax+") or (args[1] is None and args[2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT))):
                written.append(Path(os.fsdecode(args[0])).resolve())
        with tempfile.TemporaryDirectory() as tmp:
            inside, w = Path(tmp) / "run", World(Params(), 7, "instinct")
            sys.addaudithook(watch)
            try:
                w.run(5, inside, choices=True)
            finally:
                watching[0] = False
            self.assertEqual({p.name for p in written}, {"config.json", "days.jsonl", "lives.jsonl", "choices.jsonl.gz"})
            self.assertEqual({p.parent for p in written}, {inside.resolve()})

    def test_a_run_leaves_nothing_of_the_one_before(self):
        with tempfile.TemporaryDirectory() as tmp:
            World(Params(), 7, "whole").run(5, Path(tmp), choices=True)
            (Path(tmp) / "diary.html").write_text("of the first run", encoding="utf-8")
            World(Params(), 8, "instinct").run(5, Path(tmp))
            self.assertEqual({p.name for p in Path(tmp).iterdir()}, {"config.json", "days.jsonl", "lives.jsonl"})

    def test_the_records_say_who_was_sheltered_and_what_came_of_a_day(self):
        for shelter in beings.SHELTERS:
            seed = next(s for s in range(100) if beings.Ways.of(Params(), s).shelter == shelter)
            with tempfile.TemporaryDirectory() as tmp:
                World(Params(), seed, "lottery").run(25, Path(tmp), choices=True)
                with gzip.open(Path(tmp) / "choices.jsonl.gz", "rt", encoding="utf-8") as fh:
                    rows = [json.loads(line) for line in fh]
                births = sum(json.loads(line)["births"] for line in (Path(tmp) / "days.jsonl").read_text().splitlines())
            last = {}
            for r in rows:
                if r["choice"] == shelter:
                    last[r["id"]] = r["day"]
                self.assertEqual(r["sheltered"], r["day"] - last.get(r["id"], -9) < 3, r)
            self.assertEqual({r["sheltered"] for r in rows}, {True, False})
            self.assertEqual(sum(r["choice"] == "breed" and r["came"] is not None for r in rows), births)
            self.assertTrue(all(r["came"] is None for r in rows if r["choice"] not in ("breed", "help")))

    def test_flags_that_make_no_world_are_refused(self):
        for flags in (["--shelter-days", "0"], ["--rest-mends", "0"], ["--seed", "-1"], ["--life-min", "90"], ["--questions", "0"],
                      ["--founders", "0"], ["--days", "0"], ["--breach", "0.1"]):
            with self.subTest(flags=flags), mock.patch("sys.stderr", io.StringIO()) as said, self.assertRaises(SystemExit) as stop:
                beings.options(["--out", "x"] + flags)
            self.assertEqual(stop.exception.code, 2)
            self.assertIn(flags[0], said.getvalue())

    def test_a_colony_that_dies_out_says_when(self):
        with tempfile.TemporaryDirectory() as tmp:
            w = World(Params(upkeep=20.0), 7, "whole")
            w.run(60, Path(tmp))
            days = [json.loads(line) for line in (Path(tmp) / "days.jsonl").read_text().splitlines()]
            self.assertEqual(days[-1]["alive"], 0)
            self.assertLess(len(days), 60)
            lives = [json.loads(line) for line in (Path(tmp) / "lives.jsonl").read_text().splitlines()]
            self.assertTrue(all(life["cause"] == "starved" for life in lives))

    def test_every_life_is_told_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            w = World(Params(), 7, "lottery")
            w.run(80, Path(tmp))
            ids = [json.loads(line)["id"] for line in (Path(tmp) / "lives.jsonl").read_text().splitlines()]
            self.assertEqual(len(ids), len(set(ids)))
            self.assertEqual(len(ids), len(w.dead) + len(w.alive))

    def test_ancestors_give_their_genes(self):
        genes = [Genes.random(np.random.default_rng(k)) for k in range(12)]
        w = World(Params(), 7, "whole", ancestors=[g.record() for g in genes])
        self.assertEqual([b.genes.record() for b in w.alive], [g.record() for g in genes])


class BuiltOn(unittest.TestCase):
    """A later world (selves.py) is a hive with other works, other harm and more to tell; it changes no line of this one."""

    def test_a_hive_can_be_built_on(self):
        calls = {"answers": 0, "ate": 0, "breached": 0, "listens": 0}

        class Other(beings.World):
            works = CHOICES + ("look",)

            def decide(self, b, s, possible):
                choice, why = super().decide(b, s, possible)
                return ("look", why) if self.today % 5 == 0 else (choice, why)

            def answers(self, b, craft):
                calls["answers"] += 1
                return super().answers(b, craft)

            def ate(self, craft, crowd, got):
                calls["ate"] += 1
                assert len(crowd) == len(got) and all(0 <= g <= 1 for g in got)

            def breached(self, b):
                calls["breached"] += 1

            def listens(self, b):
                calls["listens"] += 1
                return False

            def more(self, b):
                return {"mark": b.generation}

            def more_of_life(self, b):
                return {"looked": b.counts.get("look", 0)}

        with tempfile.TemporaryDirectory() as folder:
            w = Other(beings.Params(founder_blocks=1, storm_start=0.9, storm_end=0.05), 3, "whole").run(12, Path(folder), choices=True)
            lives = [json.loads(line) for line in (Path(folder) / "lives.jsonl").read_text().splitlines()]
            with gzip.open(Path(folder) / "choices.jsonl.gz", "rt") as fh:
                rows = [json.loads(line) for line in fh]
        self.assertEqual({r["day"] for r in w.records if r["choices"]["look"]}, {5, 10})
        self.assertTrue(all(sum(r["choices"].values()) == len([x for x in rows if x["day"] == r["day"]]) for r in w.records))
        self.assertTrue(all(row["mark"] >= 1 for row in rows))
        self.assertEqual([v["looked"] for v in lives], [v["choices"].get("look", 0) for v in lives])
        self.assertTrue(all(calls.values()), calls)
        self.assertTrue(all(b.hurt_since is None for b in w.alive + w.dead))                     # what `breached` does is all that happens


class Ancestors(unittest.TestCase):
    """docs/evolve_ancestors.py: instincts that lived, not typed in."""

    def run_it(self, out, *args):
        path = Path(__file__).resolve().parent.parent / "docs" / "evolve_ancestors.py"
        done = subprocess.run([sys.executable, str(path), "--rounds", "2", "--colonies", "3", "--days", "25", "--jobs", "2",
                               "--draws", "2", "--trials", "2", "--out", str(out), "--upkeep", "0.8", "--founder-blocks", "1", *args],
                              capture_output=True, text=True, timeout=600)
        self.assertEqual(done.returncode, 0, done.stderr[-2000:])
        return json.loads(Path(out).read_text(encoding="utf-8"))

    def test_ancestors_are_drawn_from_the_living(self):
        with tempfile.TemporaryDirectory() as tmp:
            a = self.run_it(Path(tmp) / "a.json")
            self.assertEqual(a, self.run_it(Path(tmp) / "b.json"))
        self.assertEqual(len(a["genes"]), 12)
        lived = [(g["w"], g["theta"], g["eff"]) for g in a["living"]]
        self.assertTrue(all((g["w"], g["theta"], g["eff"]) in lived for g in a["genes"]))
        anew = {g["trust"] for g in a["genes"]} - {g["trust"] for g in a["living"]}
        self.assertGreater(len(anew), 6)                                           # it does nothing by instinct alone; a few may meet
        self.assertEqual(a["params"]["upkeep"], 0.8)
        self.assertEqual([h["hardness"] for h in a["history"]], [0.33333, 0.46667])
        self.assertEqual((len(a["trials"]), a["drawn"]), (2, int(np.argmax(a["trials"]))))      # the draw whose colonies lived best
        World(Params(upkeep=0.8), 5, "whole", ancestors=a["genes"]).run(3)             # they can begin a colony

    def test_the_world_hardens(self):
        ancestors, p = script("evolve_ancestors"), Params(upkeep=3.0, attack=0.3, breach_cost=9.0, tired_costs=0.6)
        half = ancestors.eased(p, 0.5)
        self.assertEqual((half.upkeep, half.attack, half.breach_cost, half.tired_costs), (1.5, 0.15, 4.5, 0.3))
        self.assertEqual(ancestors.eased(p, 1.0), p)


def script(name):
    path = Path(__file__).resolve().parent.parent / "docs" / (name + ".py")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def a_day(day, alive=10, storm=False, attacks=0, rich=1.0, **choices):
    return {"day": day, "alive": alive, "storm": storm, "attacks": attacks, "alarm": 0.0, "richness": [rich] * 3, "births": 0, "deaths": {},
            "skill": {"lore": 0.4, "count": 0.6, "recall": 0.8}, "energy": 20.0, "wellbeing": -1.0,
            "choices": dict(dict.fromkeys(CHOICES, 0), **choices)}


def a_choice(day, being, choice, strongest="hunger", well=-1.0, by="instinct", sheltered=False, **senses):
    felt = [0.9 if d == strongest else 0.1 for d in DRIVES]
    return {"day": day, "id": being, "choice": choice, "drives": felt, "wellbeing": well, "by": by, "sheltered": sheltered,
            "senses": dict({"seal": 1.0, "attacked": 0.0, "guarded": 0.0, "alarm": 0.0}, **senses)}


class Pilot(unittest.TestCase):
    """docs/pilot_evolve6.py: its arithmetic, on records made by hand."""

    @classmethod
    def setUpClass(cls):
        cls.pilot = script("pilot_evolve6")

    def test_the_second_half_is_counted_in_days_of_life(self):
        days = [a_day(d, alive=10) for d in range(1, 301)]                       # it died out on day 300 of 400
        self.assertEqual(self.pilot.being_days(days, first=201), 1000)
        self.assertEqual(self.pilot.being_days(days[:150], first=201), 0)

    def test_the_shares_of_the_choices(self):
        days = [a_day(1, feed=3, rest=1), a_day(2, storm=True, guard=4)]
        self.assertEqual(self.pilot.shares(days)["feed"], 3 / 8)
        self.assertEqual(self.pilot.shares([d for d in days if d["storm"]])["guard"], 1.0)
        self.assertIsNone(self.pilot.shares([]))

    def test_how_much_a_choice_says_of_the_strongest_drive(self):
        same = [("hunger", "feed"), ("weary", "rest")] * 50
        self.assertAlmostEqual(self.pilot.information(same), 1.0)
        free = [(a, b) for a in ("hunger", "weary") for b in ("feed", "rest")] * 25
        self.assertAlmostEqual(self.pilot.information(free), 0.0)

    def test_the_turn_of_the_unharmed(self):
        # a storm from day 10; the first attack is on day 11, so its alarm is heard from day 12
        days = [a_day(d, storm=10 <= d <= 16, attacks=int(d == 11)) for d in range(1, 21)]
        rows = []
        for d in range(1, 21):
            heard = 0.5 if 12 <= d <= 14 else 0.0
            rows.append(a_choice(d, "b1", "guard" if d in (12, 13) else "feed", alarm=heard))
            rows.append(a_choice(d, "b2", "feed", alarm=heard))
            rows.append(a_choice(d, "b3", "guard", alarm=heard, attacked=0.8))         # attacked itself: not counted
            rows.append(a_choice(d, "b4", "feed", alarm=heard, guarded=0.7))           # on guard already: not counted
        before, after, storms = self.pilot.turn(days, rows)
        self.assertEqual((before, storms), (0.0, 1))
        self.assertAlmostEqual(after, 2 / 6)

    def test_how_often_the_unhurt_are_sheltered(self):
        rows = [a_choice(d, "b1", "guard", sheltered=d > 30, alarm=0.6) for d in range(1, 51)]
        rows += [a_choice(d, "b2", "rest", sheltered=True, alarm=0.0) for d in range(1, 51)]             # no alarm: nothing to fear
        rows += [a_choice(d, "b3", "rest", sheltered=True, alarm=0.9, seal=0.0) for d in range(1, 51)]   # hurt: it has other cares
        self.assertEqual(self.pilot.sheltered(rows, 1, 30), 0.0)
        self.assertEqual(self.pilot.sheltered(rows, 31, 50), 1.0)
        self.assertIsNone(self.pilot.sheltered(rows, 60, 70))

    def test_early_and_late_in_a_life(self):
        rows = [a_choice(d + 100, "b1", "guard", sheltered=d > 30, alarm=0.6) for d in range(1, 41)]
        self.assertEqual(self.pilot.early_and_late(rows), (0.0, 1.0))
        self.assertEqual(self.pilot.early_and_late(rows[:20]), (0.0, None))

    def verdict(self, fixed=6000, rota=3000, ended=400, lottery_ended=100, share=0.2, seconds=9.0, told=7000):
        rows = []
        for seed in range(1, 7):
            for arm, main, last in (("fixed", fixed, ended), ("rota of fixed", rota, 400), ("lottery", 0, lottery_ended),
                                    ("whole", 7000, 400), ("told", told if seed > 2 else fixed, 400)):
                rows.append({"seed": seed, "arm": arm, "main": main, "last_day": last, "alive": int(last == 400), "seconds": seconds,
                             "shares": dict.fromkeys(CHOICES, share), "shelter": "guard" if seed < 3 else "study"})
        return [passed for _, passed, _ in self.pilot.verdict(rows, days=400)]

    def test_the_five_conditions(self):
        self.assertEqual(self.verdict(), [True] * 5)
        self.assertEqual(self.verdict(rota=6000), [False, True, True, True, True])           # a tie is no win
        self.assertEqual(self.verdict(share=0.005), [True, False, True, True, True])
        self.assertEqual(self.verdict(share=0.61), [True, False, True, True, True])
        self.assertEqual(self.verdict(ended=399), [True, True, False, True, True])
        self.assertEqual(self.verdict(lottery_ended=400), [True, True, False, True, True])
        self.assertEqual(self.verdict(seconds=601), [True, True, True, False, True])
        self.assertEqual(self.verdict(told=6000), [True, True, True, True, False])           # knowing must be worth something

    def test_ancestors_of_another_world_are_known(self):
        here = {"upkeep": 2.0, "attack": 0.3, "rule_hungry": 27.0}
        self.assertEqual(self.pilot.other_world(dict(here), here), [])
        self.assertEqual(self.pilot.other_world(dict(here, rule_hungry=9.0), here), [])        # no instinct follows the rule
        self.assertEqual(self.pilot.other_world({"upkeep": 1.0, "rule_hungry": 27.0}, here), ["attack", "upkeep"])

    def test_a_small_pilot_runs(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "p.json"
            script = Path(self.pilot.__file__)
            done = subprocess.run([sys.executable, str(script), "--seeds", "1", "--days", "24", "--jobs", "1", "--out", str(out),
                                   "--upkeep", "0.8", "--founder-blocks", "1", "--keep", str(Path(tmp) / "kept")], capture_output=True, text=True, timeout=600)
            self.assertEqual(done.returncode, 0, done.stderr[-2000:])
            got = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual([r["arm"] for r in got["runs"]], ["whole", "alone", "instinct", "fixed", "told", "lottery", "deaf",
                                                               "rota", "rota of fixed"])
            self.assertEqual(got["params"]["upkeep"], 0.8)
            self.assertEqual(len(got["verdict"]), 5)
            self.assertIsNone(got["ancestors"])
            kept = Path(tmp) / "kept"
            for rota, model in (("rota", "whole"), ("rota-of-fixed", "fixed")):              # each copies its own model
                shares = json.loads((kept / (rota + "-1") / "config.json").read_text(encoding="utf-8"))["shares"]
                self.assertEqual(shares, beings.shares_of(kept / (model + "-1") / "days.jsonl"))
            days = [json.loads(line) for line in (kept / "whole-1" / "days.jsonl").read_text(encoding="utf-8").splitlines()]
            self.assertEqual(got["runs"][0]["main"], sum(d["alive"] for d in days if d["day"] > 12))


if __name__ == "__main__":
    unittest.main()
