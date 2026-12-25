"""evolve-8 (memory.py): a great hunger that comes back when all who saw it are dead, and what a hive still knows of it."""
import collections
import contextlib
import copy
import gzip
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import memory                                             # noqa: E402
import selves                                             # noqa: E402
from memory import ARMS, WAYS, Lore, Memory, Numbers, fate      # noqa: E402
from mind import Reason                                   # noqa: E402
from selves import Selves                                 # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
BORN = json.loads((ROOT / "data" / "evolve7" / "ancestors.json").read_text(encoding="utf-8"))
QUIET = dict(harm_poison=0.0, harm_lie=0.0, fog_starts=0.0, bad_nights=0.0)
SOON = dict(first_from=12, first_to=13, again_from=40, again_to=41, lasts=6)     # a hunger on day 12, the next on day 52


def hive(arm, seed=7, days=0, changes=False, **numbers):
    numbers = Numbers(**{"founder_blocks": 2, **numbers})
    w = Memory(numbers, seed, arm, changes, ancestors=BORN["genes"], doubt=BORN["doubt"]["all"])
    return w.run(days) if days else w


def still(*args, **numbers):
    """A hive some days after it began, on a day on which nothing happens but what the test does."""
    w = hive(*args, **numbers)
    w.today = 5
    return w


def beings(w):
    return [(b.id, b.born, b.died, b.energy, b.tired, b.estimate, b.counts) for b in w.dead + w.alive]


def lived_through(w, right=0.9, wrong=0.1):
    """A hunger as told: a third of the hive did each of the three, and those who did what helps came through."""
    helps = WAYS.index(w.helps(0))
    return [(np.eye(3)[k % 3], right if k % 3 == helps else wrong) for k in range(12)]


class World(unittest.TestCase):
    def test_before_the_first_red_evening_nothing_is_different(self):
        numbers = dict(founder_blocks=3, harm_poison=1 / 30, harm_lie=1 / 30)
        a = Selves(selves.Numbers(**numbers), 7, "whole", ancestors=BORN["genes"], doubt=BORN["doubt"]["all"]).run(40)
        plain = lambda records: [{**r, "choices": {k: n for k, n in r["choices"].items() if n}} for r in records]
        for arm in ARMS:
            b = hive(arm, days=40, **numbers)
            self.assertEqual((plain(a.records), beings(a), a.tally), (plain(b.records), beings(b), b.tally), arm)

    def test_until_there_is_something_to_remember_all_live_the_same_days(self):
        """To the end of the first hunger every arm; and where nobody gives up a day to tell, until the evenings turn red
        again."""
        hives = {arm: hive(arm, days=17, founder_blocks=6, **{**SOON, "again_from": 20, "again_to": 21}) for arm in ARMS}
        first = hives["forgets"]
        days = lambda w: (beings(w), [b.did for b in w.dead + w.alive], w.hungers[0])
        for arm, w in hives.items():
            self.assertEqual(days(w), days(first), arm)
        for arm in ("forgets", "descent", "told", "written", "both", "weighed", "knowing"):
            self.assertEqual(days(hives[arm].run(7)), days(first), arm)
            self.assertIsNotNone(first.red(first.today + 1))

    def test_when_it_comes_and_what_helps(self):
        now, later = collections.Counter(), collections.Counter()
        for seed in range(300):
            starts, (first, then) = fate(Numbers(), seed)
            self.assertTrue(90 <= starts[0] <= 120 and all(120 <= b - a <= 150 for a, b in zip(starts, starts[1:])))
            self.assertNotEqual(first, then)
            now[first] += 1
            later[then] += 1
        self.assertGreater(min(count[way] for count in (now, later) for way in WAYS), 70)
        for arm in ("forgets", "written"):
            w, x = (hive(arm, 5, changes=changes, founder_blocks=1) for changes in (False, True))
            starts, (first, then) = fate(w.p, 5)
            self.assertEqual((w.starts, x.starts), (starts, starts))
            self.assertEqual([w.helps(k) for k in range(5)], [first] * 5)
            self.assertEqual([x.helps(k) for k in range(5)], [first, first, then, then, then])

    def test_hardly_any_food_is_left_and_only_then(self):
        w = hive("told", **SOON)
        plain = Selves(selves.Numbers(founder_blocks=2), 7, "whole").weather
        for day in range(1, 25):
            share = np.array(w.weather.richness(day)) / np.array(plain.richness(day))
            self.assertTrue(np.allclose(share, w.p.leaves if 12 <= day < 18 else 1.0), day)
        self.assertEqual([w.red(d) for d in (4, 5, 11, 12)], [None, 0, 0, None])
        self.assertEqual([w.hungry(d) for d in (11, 12, 17, 18, 52)], [None, 0, 0, None, 1])

    def test_when_the_evenings_turn_red_a_being_sets_its_mind(self):
        plans = collections.Counter()
        for seed in range(12):
            w = hive("told", seed, **{**SOON, "first_from": 9, "first_to": 10}, **QUIET)
            w.run(1)
            self.assertTrue(all(b.plan is None for b in w.alive))
            w.run(1)
            plans.update(b.plan for b in w.alive)
        first = {b.id: b.plan for b in w.alive}
        w.run(5)
        self.assertTrue(all(b.plan == first[b.id] for b in w.alive if b.id in first))
        self.assertGreater(min(plans[way] for way in WAYS), sum(plans.values()) / 6)
        sure = 0
        w = hive("told", **SOON, **QUIET)
        for b in w.alive:
            b.lore = Lore(w.p, held=[0.1, 0.9, 0.1], links=1)
        w.run(5)
        sure = sum(b.plan == WAYS[1] for b in w.alive)
        self.assertGreaterEqual(sure, len(w.alive) - 1)

    def test_who_is_told_by_the_world_is_told_from_the_second_hunger_on(self):
        w = hive("knowing", founder_blocks=6, leaves=1.0, **{**SOON, "again_from": 20, "again_to": 21}, **QUIET)
        w.run(5)
        self.assertTrue(all(b.me.note["plan"]["held"] is None for b in w.alive))       # no memory could have helped it either
        w.run(20)
        plans = [b.me.note["plan"] for b in w.alive if "plan" in b.me.note]
        self.assertGreater(len(plans), 0)
        self.assertTrue(all((x["held"], x["how"]) == ([w.helps(1), True], "world") for x in plans))
        self.assertGreaterEqual(sum(x["way"] == w.helps(1) for x in plans), len(plans) - 1)

    def test_it_does_what_it_has_set_its_mind_on_until_it_is_ready(self):
        w = hive("told", founder_blocks=12, founder_energy=35.0, first_from=12, first_to=13, red_evenings=10, **QUIET)
        for b in w.alive:
            b.lore = Lore(w.p, held=[0.9, 0.0, 0.0], links=1)
        w.run(11)
        did = [b.did["store"] for b in w.alive + w.dead if b.generation == 1]
        self.assertGreaterEqual(np.mean(did), 3)
        self.assertLessEqual(max(did), w.p.ready_days + 1)
        did = {b.id: dict(b.did) for b in w.alive}
        w.weigh = lambda b, s, possible: ("study", Reason("lot", "doubt", None, 0.0))
        w.run(2)
        self.assertTrue(all(b.did == did[b.id] for b in w.alive if b.id in did))      # in the hunger it is too late
        self.assertTrue(all(b.plan is None for b in w.alive))

    def test_who_is_ready_is_spared(self):
        w = hive("told", **SOON, **QUIET)
        w.today, helps = 12, w.helps(0)
        other = next(way for way in WAYS if way != helps)
        a, b, c, d = w.alive[:4]
        for x, did in ((a, {helps: 4}), (b, {helps: 2}), (c, {other: 4}), (d, {helps: 9})):
            x.did, x.energy = {**dict.fromkeys(WAYS, 0), **did}, 10.0
        w.evening()
        self.assertEqual([round(x.energy - 10.0, 6) for x in (a, b, c, d)], [w.p.spares, w.p.spares / 2, 0.0, w.p.spares])
        w.today = 30
        w.evening()
        self.assertEqual(a.energy, 10.0 + w.p.spares)


class Held(unittest.TestCase):
    """What a being holds of the hunger, and how it is handed on."""

    def test_from_a_story_it_draws_what_helped(self):
        w = hive("told")
        lore = Lore(w.p)
        self.assertEqual((lore.strength(), lore.links), (0.0, None))
        for did, came in lived_through(w):
            lore.learn(did, came)
        self.assertEqual(WAYS[int(np.argmax(lore.value()))], w.helps(0))
        self.assertGreater(lore.strength(), 0.3)

    def test_what_is_handed_on_is_paler(self):
        w = hive("descent")
        lore = Lore(w.p, held=[0.95, 0.05, 0.05], links=0)
        once = lore.paler("line")
        twice = once.paler("told")
        self.assertTrue(np.allclose(once.value() - w.p.guess, 0.7 * (lore.value() - w.p.guess)))
        self.assertTrue(np.allclose(twice.value() - w.p.guess, 0.49 * (lore.value() - w.p.guess)))
        self.assertEqual((once.links, once.how, twice.links, twice.how), (1, "line", 2, "told"))
        self.assertTrue(np.allclose(lore.value(), [0.95, 0.05, 0.05]))            # what was handed on is still there

    def test_a_child_holds_what_its_parent_held(self):
        for arm in ARMS:
            w = hive(arm)
            b = w.alive[0]
            b.lore = Lore(w.p, held=[0.95, 0.05, 0.05], links=0)
            child = w._child(b)
            if arm in ("forgets", "knowing"):
                self.assertEqual((child.lore.strength(), child.lore.links), (0.0, None), arm)
            else:
                self.assertAlmostEqual(child.lore.strength(), 0.7 * b.lore.strength(), msg=arm)
                self.assertEqual((child.lore.links, child.lore.how), (1, "line"))

    def test_after_a_hunger_all_hold_the_story_of_all(self):
        w = hive("told", founder_blocks=12, founder_energy=30.0, **SOON, **QUIET)
        w.run(11)
        there = list(w.alive)
        w.run(1)
        w.alive[0].energy = -50.0                                                 # one starves in it,
        w.alive[1].lifespan = 0                                           # and one dies of old age, which is no lesson
        w.run(5)
        story = w.book[0][1]
        starved = sum(b.cause == "starved" for b in there if b.died is not None)
        self.assertGreaterEqual(starved, 1)
        self.assertEqual(len(story), sum(b.died is None or b.cause == "starved" for b in there))
        self.assertLess(len(story), len(there))
        self.assertEqual(sum(came == 0.0 for _, came in story), starved)
        fates = {cause: sum(b.died is not None and b.cause == cause for b in there) for cause in ("starved", "old age", "killed")}
        self.assertEqual(w.hungers[0]["died"], fates)
        self.assertGreaterEqual(fates["old age"], 1)
        self.assertTrue(all(b.lore.links == 0 and b.lore.how == "lived" and b.lore.strength() > 0.05 for b in w.alive))
        self.assertEqual(len({tuple(np.round(b.lore.value(), 9)) for b in w.alive if b.generation == 1}), 1)
        self.assertEqual(w.hungers[0]["there"], len(there))
        self.assertEqual(w.hungers[0]["through"], sum(b.died is None for b in there))

    def test_a_lesson_can_be_wrong(self):
        for right in (True, False):
            w = still("told", **QUIET)
            w.today = w.starts[0] + w.p.lasts - 1
            w.hungers, w.there = [{}], list(w.alive)
            good, bad = w.helps(0), next(way for way in WAYS if way != w.helps(0))
            for i, b in enumerate(w.alive):
                b.did = {**dict.fromkeys(WAYS, 0), (good if i % 2 else bad): 4}
                b.energy = 20.0 if bool(i % 2) == right else 1.0
            w.it_is_over(0)
            self.assertIs(w.hungers[0]["lesson"], right)
            self.assertEqual(w.alive[0].lore.says(), [good if right else bad, True])
        w.hungers, w.alive = [{}], []
        w.it_is_over(0)
        self.assertIsNone(w.hungers[0]["lesson"])                                 # nobody is left to draw one

    def test_what_it_says(self):
        w = still("told")
        for held, says in (([0.9, 0.2, 0.2], ["store", True]), ([0.2, 0.36, 0.9], ["guard", True]),
                           ([0.35, 0.05, 0.3], ["study", False]), ([0.37, 0.33, 0.35], None), (None, None)):
            self.assertEqual(Lore(w.p, held=held, links=1).says(), says)

    def test_who_was_there_heeds_no_story_and_who_begins_again_none_at_all(self):
        w = still("told", **QUIET)
        saw, shut, other, teller = w.alive[:4]
        saw.lore = Lore(w.p, held=[0.45, 0.3, 0.3], links=0)
        shut.me.alone_until = w.today + 3
        teller.lore = Lore(w.p, held=[0.95, 0.05, 0.05], links=0)
        self.assertEqual([w.listen(b, teller) for b in (saw, shut, other)], [False, False, True])
        self.assertEqual((saw.lore.links, shut.lore.links, other.lore.links, other.lore.how), (0, None, 1, "told"))

    def test_word_of_mouth(self):
        w = still("told", **QUIET)
        for b in w.alive:
            b.lore = Lore(w.p)
        saw = w.alive[0]
        saw.lore = Lore(w.p, held=[0.95, 0.05, 0.05], links=0)
        strong = saw.lore.strength()
        for _ in range(400):
            w.word_of_mouth()
        self.assertAlmostEqual(saw.lore.strength(), strong)
        others = [b.lore for b in w.alive[1:]]
        self.assertTrue(all(abs(x.strength() - 0.7 * strong) < 1e-9 and x.links == 1 for x in others))      # from the one who saw
        w = still("told", **QUIET)
        w.alive[0].lore = Lore(w.p, held=[0.95, 0.05, 0.05], links=0)
        for _ in range(30):
            w.evening()
        self.assertGreater(sum(b.lore.strength() > 0 for b in w.alive), 5)              # it goes round of itself
        silent = still("descent", **QUIET)
        silent.alive[0].lore = Lore(silent.p, held=[0.95, 0.05, 0.05], links=0)
        for _ in range(30):
            silent.evening()
        self.assertEqual(sum(b.lore.strength() > 0 for b in silent.alive), 1)

    def test_the_book(self):
        for arm, old in (("written", 1.0), ("weighed", 0.5)):
            w = hive(arm, **SOON, **QUIET)
            w.run(5)                                                      # the first red evening: nothing is written yet
            self.assertTrue(all(b.lore.strength() == 0 for b in w.alive))
            w.book.append((w.today - 80, lived_through(w)))
            b = w.alive[0]
            w.read(b)
            alone = Lore(w.p)
            for did, came in lived_through(w):
                alone.learn(did, came, weight=old)
            self.assertTrue(np.allclose(b.lore.value(), alone.value()), arm)
            w.read(b)
            self.assertTrue(np.allclose(b.lore.value(), alone.value()), arm)      # read twice, it says the same,
            self.assertEqual(b.lore.links, 1)                                     # and it was not there itself
        for arm in ARMS:
            w = hive(arm, **SOON, **QUIET)
            w.book.append((1, lived_through(w)))
            w.run(5)
            read = [b.lore.how == "read" and b.lore.says() == [w.helps(0), True] for b in w.alive]
            self.assertEqual((all(read), any(read)), (arm in memory.READS,) * 2, arm)      # who has no book reads none

    def test_who_begins_again_puts_this_aside_too(self):
        w = hive("written", **SOON, **QUIET)
        b = w.alive[0]
        b.lore, b.plan, w.today = Lore(w.p, held=[0.95, 0.05, 0.05], links=1), "store", 6
        w.book.append((1, lived_through(w)))
        w.begin_again(b)
        self.assertEqual((b.lore.strength(), b.plan), (0.0, None))
        w.set_its_mind(b, 0)
        self.assertEqual(b.lore.strength(), 0.0)                                  # for ten days it takes nothing from others
        self.assertIn(b.plan, WAYS)


class Tellers(unittest.TestCase):
    def ready(self, **numbers):
        w = hive("tellers", founder_blocks=12, **{**QUIET, **numbers})
        w.today = 60
        old, *others = w.alive
        old.teller, old.born, old.lifespan, old.lore = True, 5, 70, Lore(w.p, held=[0.95, 0.05, 0.05], links=0)
        for b in others:
            b.teller, b.born, b.lore = False, 50, Lore(w.p)
        return w, old, others

    def test_one_in_four_is_born_a_storyteller_and_only_there(self):
        born = [b.teller for seed in range(20) for b in hive("tellers", seed, founder_blocks=1).alive]
        self.assertAlmostEqual(np.mean(born), 0.25, delta=0.1)
        self.assertFalse(any(b.teller for b in hive("told", founder_blocks=1).alive))

    def test_who_feels_that_it_should_tell(self):
        w, old, others = self.ready()
        self.assertGreater(w.need_to_tell(old), 0.5)
        self.assertEqual(w.need_to_tell(others[0]), 0.0)                          # who is no storyteller
        old.teller, strong = False, old.lore
        self.assertEqual(w.need_to_tell(old), 0.0)
        old.teller, old.lore = True, Lore(w.p, held=[w.p.guess + 0.04] + [w.p.guess] * 2, links=3)
        self.assertEqual(w.need_to_tell(old), 0.0)                                # nor whose story has faded to nothing,
        old.lore, old.born = strong, 45
        self.assertEqual(w.need_to_tell(old), 0.0)                                # nor who is young,
        old.born, old.lore = 5, Lore(w.p)
        self.assertEqual(w.need_to_tell(old), 0.0)                                # or knows nothing,
        old.lore = Lore(w.p, held=[0.95, 0.05, 0.05], links=0)
        for b in others:
            b.lore = old.lore.paler("told", 0.1)
        self.assertEqual(w.need_to_tell(old), 0.0)                                # or nothing that the young do not
        w.alive = [old]
        self.assertEqual(w.need_to_tell(old), 0.0)

    def test_a_day_of_telling(self):
        w, old, others = self.ready(hearers=6)
        energy, others[0].born, others = old.energy, 39, others[1:]               # one of them is no longer young
        self.assertEqual(w.would_learn(old), others)
        self.assertEqual(w._act(old, "tell", 12), [])
        heard = [b for b in others if b.lore.links == 1]
        self.assertEqual(len(heard), 6)
        self.assertTrue(all(abs(b.lore.strength() - 0.9 * old.lore.strength()) < 1e-9 for b in heard))      # told well
        self.assertEqual(old.energy, energy)
        self.assertGreater(old.tired, 0)
        self.assertEqual((w.told_days, w.listened), (1, 6))
        self.assertEqual(w.alive[1].lore.links, None)
        says = [["store", True]] * 6
        self.assertEqual([b.me.note["heard"] for b in heard], [[old.id, x] for x in says])
        self.assertEqual((set(old.me.note["tells"]["to"]), old.me.note["tells"]["says"]), ({b.id for b in heard}, says[0]))
        w, old, others = self.ready()
        old.lore = Lore(w.p, held=[w.p.guess + 0.053] + [w.p.guess] * 2, links=3)              # what is left of it once told is nothing
        w.teach(old)
        self.assertGreater(w.listened, 0)
        self.assertFalse(any("heard" in b.me.note for b in others))

    def test_it_is_weighed_with_the_rest(self):
        tells = {}
        w, old, _ = self.ready()
        for energy in (30.0, 1.0):
            old.energy, old.tired = energy, 0.1
            tells[energy] = sum(w.decide(old, w.senses(old), w.possible(old))[0] == "tell" for _ in range(30))
        self.assertGreaterEqual(tells[30.0], 20)
        self.assertLessEqual(tells[1.0], 5)


class NoLeak(unittest.TestCase):
    def test_nobody_knows_what_will_help(self):
        """The answer changed by hand: until the first hunger has begun no day may be different, and none until the next has, for
        those the world does not tell."""
        for arm in ARMS:
            a, b = (hive(arm, founder_blocks=3, **SOON) for _ in range(2))
            b.ways_out = tuple(WAYS[(WAYS.index(x) + 1) % 3] for x in b.ways_out)
            self.assertEqual(beings(a.run(11)), beings(b.run(11)), arm)
            c, d = (hive(arm, founder_blocks=6, **{**SOON, "again_from": 20, "again_to": 21}).run(18) for _ in range(2))
            d.ways_out = tuple(WAYS[(WAYS.index(x) + 1) % 3] for x in d.ways_out)
            self.assertEqual(beings(c.run(13)) == beings(d.run(13)), arm != "knowing", arm)

    def test_until_the_change_both_worlds_are_one(self):
        numbers = dict(founder_blocks=5, first_from=10, first_to=11, again_from=14, again_to=15, lasts=3, red_evenings=5)
        a, b = (hive("written", changes=changes, **numbers) for changes in (False, True))
        self.assertEqual(beings(a.run(37)), beings(b.run(37)))                    # the third hunger begins on day 38


class Books(unittest.TestCase):
    def test_a_measured_hive(self):
        w = hive("told", days=27, founder_blocks=8, first_from=15, first_to=16, again_from=20, again_to=21, lasts=5, spares=2.5,
                 **QUIET)
        w.alive.append(w._child(w.alive[0]))
        w.run(1)                                                         # the sign of the second hunger, which begins on day 35
        saw, alive = sum(b.born <= 19 for b in w.alive), len(w.alive)
        know = np.mean([b.lore.says() == [w.helps(1), True] for b in w.alive])
        self.assertEqual((w.hungers[1]["saw"], w.hungers[1]["alive_at_sign"], w.hungers[1]["know"]), (saw, alive, know))
        w.alive[-1].lore = Lore(w.p)                                              # one that holds no story is not one to whom it came
        links = [b.lore.links for b in w.alive if b.lore.links is not None]       # by no mouth at all
        self.assertEqual(w.what_is_known(1)["links"], np.mean(links))
        self.assertEqual(w.what_is_known(1)["hold"], len(links) / alive)
        self.assertLess(saw, alive)
        w.run(97)
        m = memory.measure(w)
        alive = {r["day"]: r["alive"] for r in w.records}
        self.assertEqual((m["arm"], m["changes"], m["starts"]), ("told", False, [15, 35, 55, 75, 95, 115]))
        self.assertEqual(m["from_second"], sum(n for day, n in alive.items() if day >= 35))
        self.assertEqual(m["third"], sum(n for day, n in alive.items() if 55 <= day < 115))
        self.assertEqual(m["from_third"], sum(n for day, n in alive.items() if day >= 55))
        for h in m["hungers"]:
            self.assertEqual(h["way"], w.helps(0))
            self.assertLessEqual(h.get("through", 0), h.get("there", 0))      # it can die out between sign and hunger
        self.assertEqual((m["hungers"][0]["know"], m["hungers"][0]["saw"]), (0.0, 0))
        json.dumps(m)

    def test_a_hive_that_dies_out_in_a_hunger(self):
        w = hive("forgets", days=12, **{**SOON, "lasts": 25}, leaves=0.0, spares=0.0, **QUIET)
        for b in w.alive:
            b.energy = min(b.energy, 4.0)
        w.run(20)
        self.assertEqual(len(w.alive), 0)
        first = memory.measure(w)["hungers"][0]
        self.assertGreater(first["there"], 0)
        self.assertEqual((first["through"], first["lesson"]), (0, None))
        self.assertEqual(first["died"]["starved"], sum(b.cause == "starved" for b in w.there))
        self.assertEqual(sum(first["died"].values()), first["there"])

    def test_a_story_as_it_is_told(self):
        did = ((1, 0, 0), (0.75, 0.25, 0), (0, 0.5, 0), (0, 1, 0), (0.25, 0, 0.25))
        story = [(np.array(x), came) for x, came in zip(did, (0.9, 0.05, 0.0, 0.3, 0.0))]
        self.assertEqual(memory.told_of(story), {
            "store": [2, 2, 0.475], "study": [2, 1, 0.15], "guard": [0, 0, None], "nothing": [1, 0, 0.0]})

    def test_what_is_kept_for_the_diary(self):
        """What a being heard or drew in the evening stands in its record of the next day; the rest, in that of the day."""
        with tempfile.TemporaryDirectory() as folder:
            w = hive("told", founder_blocks=10, founder_energy=25.0, **{**SOON, "again_from": 30, "again_to": 31}, **QUIET)
            evening = w.evening

            def and_three_forget():
                evening()
                if w.today == 19:
                    for i, b in enumerate(reversed(w.alive)):
                        b.lore = Lore(w.p) if i < 3 else Lore(w.p, held=[0.95, 0.05, 0.05], links=0, how="lived")
            w.evening = and_three_forget
            w.run(45, folder, choices=True)
            with gzip.open(Path(folder) / "choices.jsonl.gz", "rt", encoding="utf-8") as fh:
                rows = [json.loads(line) for line in fh]
            kept = collections.defaultdict(list)
            for r in rows:
                for what in ("plan", "over", "heard"):
                    if what in r["me"]:
                        kept[what].append((r["day"], r["id"], r["me"][what]))
                if "hunger" in r["truth"]:
                    kept["hunger"].append((r["day"], r["id"], r["truth"]["hunger"]))
            self.assertEqual({day for day, _, _ in kept["hunger"]}, {12, 42})
            self.assertTrue(all(way == w.helps(0) and 0 <= ready <= 1 for _, _, (way, ready) in kept["hunger"]))
            first = [what for day, _, what in kept["plan"] if day < 12]
            self.assertTrue(first)
            self.assertTrue(all(what["held"] is None and what["how"] is None and what["way"] in WAYS for what in first))
            over = [what for day, _, what in kept["over"] if day == 18]
            self.assertEqual({day for day, _, _ in kept["over"]}, {18})
            self.assertTrue(over and all(what["before"] is None and what["after"] == over[0]["after"] for what in over))
            self.assertTrue(kept["heard"])
            self.assertTrue(all(day > 18 and who != teller and says[0] in WAYS for day, who, (teller, says) in kept["heard"]))
            later = [what for day, _, what in kept["plan"] if day >= 35]
            self.assertEqual({what["how"] for what in later} - {"lived", "line", "told"}, set())
            config = json.loads((Path(folder) / "config.json").read_text(encoding="utf-8"))
            self.assertEqual((config["starts"], config["helps"]), ([12, 42], [w.helps(0)] * 2))
            book = json.loads((Path(folder) / "book.json").read_text(encoding="utf-8"))
            self.assertEqual([(h["start"], h.get("day"), "story" in h) for h in book], [(12, 17, True), (42, None, False)])
            self.assertEqual(sum(there for there, _, _ in book[0]["story"].values()), book[0]["through"] + book[0]["died"]["starved"])

    def test_a_run_from_the_command_line(self):
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()) as said:
            out = Path(folder) / "run"
            said_so = ["--days", "24", "--seed", "3", "--arm", "written", "--changes", "--choices", "--out", str(out),
                       "--founder-blocks", "2", "--founder-energy", "40", "--first-from", "10", "--first-to", "11", "--lasts", "5"]
            self.assertEqual(memory.main(said_so), 0)
            config = json.loads((out / "config.json").read_text(encoding="utf-8"))
            self.assertEqual([config[k] for k in ("world", "arm", "changes", "starts")], ["evolve-8", "written", True, [10]])
            self.assertIn("memory.py", config["code"])
            self.assertEqual(json.loads((out / "book.json").read_text(encoding="utf-8"))[0]["day"], 14)
            with gzip.open(out / "choices.jsonl.gz", "rt", encoding="utf-8") as fh:
                self.assertEqual(json.loads(next(fh))["day"], 1)
        self.assertIn("written, seed 3", said.getvalue())
        for wrong in (["--arm", "nobody"], ["--leaves", "2"], ["--lasts", "0"]):
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                memory.options(["--out", "x", *wrong])


if __name__ == "__main__":
    unittest.main()
