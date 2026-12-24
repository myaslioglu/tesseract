"""Part D of evolve-7 (mirrors.py): beings to whom others say something about themselves."""
import contextlib
import copy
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
import mirrors                                            # noqa: E402
import selves                                             # noqa: E402
from crafts import CRAFTS                                 # noqa: E402
from mirrors import ARMS, Heeds, Mirrors, Numbers         # noqa: E402
from selves import Selves, Truth                          # noqa: E402

BORN = json.loads((Path(__file__).resolve().parent.parent / "data" / "evolve7" / "ancestors.json").read_text(encoding="utf-8"))
QUIET = dict(harm_poison=0.0, harm_lie=0.0, fog_starts=0.0, bad_nights=0.0)
HEEDS = Heeds(answers=0.2, rest=0.4)
HEAR = [name for name, company in ARMS.items() if company and (company.speaks or company.advice)]


def hive(arm, seed=7, days=0, shared=0.0, **numbers):
    w = Mirrors(Numbers(**{"founder_blocks": 2, **numbers}), seed, arm, ancestors=BORN["genes"], doubt=BORN["doubt"]["all"],
                heeds=[HEEDS.record()], shared=shared)
    if days:
        return w.run(days)
    w.today = 1
    return w


def course(w):
    """All that happened in a hive, and what every being is in the end."""
    return w.records, [(b.id, b.born, b.died, b.energy, b.tired, b.estimate, b.counts) for b in w.dead + w.alive]


def evenings(w, days, rests):
    """So many days pass on which nothing happens but that some rest: `rests(place, day)`."""
    for day in range(days):
        for place, b in enumerate(w.alive):
            b.rested = bool(rests(place, day))
        w.evening()


class Same(unittest.TestCase):
    def test_where_nobody_speaks_the_days_are_those_of_evolve_7(self):
        numbers = dict(founder_blocks=5, harm_poison=1 / 20, harm_lie=1 / 20)
        for arm in ("whole", "blind", "told"):
            a = Selves(selves.Numbers(**numbers), 7, arm, ancestors=BORN["genes"], doubt=BORN["doubt"]["all"]).run(40)
            b = hive(arm, days=40, **numbers)
            self.assertEqual(course(a), course(b), arm)
            self.assertEqual(a.tally, b.tally, arm)

    def test_no_such_arm(self):
        with self.assertRaises(ValueError):
            hive("nobody")


class Seen(unittest.TestCase):
    """What others see, and when a mirror speaks."""

    def told(self, w, place):
        return {(who, what) for who, what in w.alive[place].said}

    def test_the_mirror_that_remembers(self):
        w = hive("remembered-alone", **QUIET)
        evenings(w, 20, lambda place, day: place != 1 and day % 2)                 # 1 has never rested: it was always so
        self.assertEqual([self.told(w, place) for place in (0, 1, 2)], [set()] * 3)
        evenings(w, 7, lambda place, day: place > 1 and day % 2)                   # and 0 does not any more
        self.assertEqual([self.told(w, place) for place in (0, 1, 2)], [{("remembers", "rest")}, set(), set()])
        self.assertGreater(w.need_of_doubt(w.alive[0]), 0)
        self.assertEqual(w.need_of_doubt(w.alive[1]), 0)

    def test_what_lasts_becomes_the_usual(self):
        w = hive("remembered-alone", **QUIET)
        evenings(w, 20, lambda place, day: day % 2)
        evenings(w, 12, lambda place, day: place and day % 2)
        self.assertEqual(self.told(w, 0), {("remembers", "rest")})
        evenings(w, 80, lambda place, day: day % 2 if place else day % 7 == 0)
        w.alive[0].said = []
        evenings(w, 14, lambda place, day: day % 2 if place else day % 7 == 0)
        self.assertEqual(self.told(w, 0), set())

    def test_the_mirror_that_compares(self):
        w = hive("compared-alone", **QUIET)
        evenings(w, 8, lambda place, day: place != 1 and day % 2)
        self.assertEqual([self.told(w, place) for place in (0, 1, 2)], [set(), {("compares", "rest")}, set()])
        w = hive("compared-alone", **QUIET)                                       # and where nobody rests, it is the one who does
        evenings(w, 9, lambda place, day: place == 0 and day % 2)
        self.assertEqual([self.told(w, place) for place in (0, 1, 2)], [{("compares", "rest")}, set(), set()])

    def test_a_newborn_is_not_told_that_it_rests_too_often(self):
        """It has gone a day without rest because it is a day old. Nobody can say more before it was seen to rest."""
        w = hive("compared-alone", **QUIET)
        evenings(w, 12, lambda place, day: False)
        w.alive.append(w._child(w.alive[0]))
        evenings(w, 3, lambda place, day: False)
        self.assertEqual(self.told(w, 12), set())
        evenings(w, 4, lambda place, day: place == 12 and day % 2)
        self.assertEqual(self.told(w, 12), {("compares", "rest")})
        self.assertEqual(self.told(w, 0), set())

    def test_age_does_not_pass_for_a_habit(self):
        """Where nobody has ever rested the older have gone longer without. That does not make them unlike the young."""
        w = hive("compared-alone", **QUIET)
        evenings(w, 30, lambda place, day: False)
        w.alive += [w._child(w.alive[0]) for _ in range(14)]
        evenings(w, 6, lambda place, day: False)
        self.assertEqual({who for b in w.alive for who, _ in b.said}, set())
        evenings(w, 9, lambda place, day: place >= 12 and day % 2)                 # now the young are seen to rest, the old are not
        self.assertEqual([self.told(w, place) for place in (0, 11)], [{("compares", "rest")}] * 2)

    def test_a_few_do_not_speak_for_all(self):
        """An old one among many young: of three it is known how often they rest, of eleven nobody can say yet."""
        w = hive("compared-alone", **QUIET)
        evenings(w, 30, lambda place, day: False)
        w.alive = w.alive[:1] + [w._child(w.alive[0]) for _ in range(14)]
        evenings(w, 8, lambda place, day: 1 <= place <= 3 and day % 2)
        self.assertEqual(self.told(w, 0), set())
        evenings(w, 8, lambda place, day: 1 <= place <= 11 and day % 2)
        self.assertEqual(self.told(w, 0), {("compares", "rest")})

    def test_answers_that_fall_and_fog(self):
        for foggy in (False, True):
            w = hive("remembered-alone", **QUIET)
            crowd = w.alive[:5]
            for _ in range(6):
                w.ate("count", crowd, [0.9] * 5)
            for b in crowd:
                b.said = []
            for _ in range(2):
                w.ate("count", crowd, [0.45] + [0.45 if foggy else 0.9] * 4)
            self.assertEqual([self.told(w, place) for place in (0, 1)], [set() if foggy else {("remembers", "answers")}, set()])

    def test_answers_beside_those_of_the_others(self):
        w = hive("compared-alone", **QUIET)
        for _ in range(2):
            w.ate("count", w.alive[:5], [0.45] + [0.9] * 4)
        self.assertEqual([self.told(w, place) for place in (0, 1)], [{("compares", "answers")}, set()])
        w.ate("count", w.alive[5:6], [0.1])                                       # who eats alone is beside nobody
        self.assertEqual(self.told(w, 5), set())

    def test_the_first_days_and_the_last_being(self):
        w = hive("mirrored-alone", **QUIET)
        child = w._child(w.alive[0])
        w.alive.append(child)
        evenings(w, 1, lambda place, day: False)
        self.assertEqual(child.said, [])
        w.alive = [child]
        evenings(w, 24, lambda place, day: day < 12 and day % 2)
        self.assertEqual({who for who, _ in child.said}, {"remembers"})           # nobody is left to compare it with


class Doubted(unittest.TestCase):
    """What a word does."""

    def test_a_word_adds_to_doubt_and_the_stronger_mirror_counts_alone(self):
        words = {}
        for arm in ("remembered-alone", "compared-alone", "mirrored-alone"):
            w = hive(arm, **QUIET)
            evenings(w, 20, lambda place, day: day % 2)
            first = 0
            while not w.alive[0].said:
                evenings(w, 1, lambda place, day: place and first % 2)
                first += 1
            words[arm] = (first, w.alive[0].words["rest"])
        alone = min(words["remembered-alone"], words["compared-alone"])
        self.assertEqual(words["mirrored-alone"][0], alone[0])
        same_day = [v for arm, (day, v) in words.items() if arm != "mirrored-alone" and day == alone[0]]
        self.assertAlmostEqual(words["mirrored-alone"][1], max(same_day))

    def test_at_the_food_too_the_stronger_mirror_counts_alone(self):
        words = {}
        for arm in ("remembered-alone", "compared-alone", "mirrored-alone"):
            w = hive(arm, **QUIET)
            for got in (0.9, 0.9, 0.9, 0.9, 0.7):                                  # not so far that both are at their loudest
                w.ate("count", w.alive[:5], [got] + [0.9] * 4)
            words[arm] = w.alive[0].words["answers"]
        self.assertGreater(min(words.values()), 0)
        self.assertAlmostEqual(words["mirrored-alone"], max(words["remembered-alone"], words["compared-alone"]))

    def test_a_word_weighs_as_its_genes_say(self):
        words = {}
        for heeds in (0.1, 0.2):
            w = hive("compared-alone", **QUIET)
            b = w.alive[0]
            b.heeds = Heeds(answers=heeds, rest=heeds)
            w.ate("count", w.alive[:5], [0.4] + [0.9] * 4)
            words[heeds] = b.words["answers"]
        self.assertAlmostEqual(words[0.2], 2 * words[0.1])
        self.assertGreater(words[0.1], 0)

    def test_nobody_says_a_word_about_a_little(self):
        w = hive("mirrored-alone", **QUIET)
        for day in range(12):                                                     # answers a little worse, rests a little less
            w.ate("count", w.alive[:5], [0.8] + [0.9] * 4)
            evenings(w, 1, lambda place, _, day=day: day % 2 if place else day % 3 == 2)
        self.assertEqual([b.said for b in w.alive], [[]] * len(w.alive))

    def test_one_day_of_rest_more_or_less_is_no_change(self):
        """Seen is how long a being goes without rest over its last three rests, and not whether it rested today."""
        w = hive("mirrored-alone", **QUIET)
        for between in (1, 3, 1, 2, 3, 1, 2, 2, 3, 1, 2):
            evenings(w, between + 1, lambda place, day, n=between: day == n if place == 0 else day % 3 == 2)
        self.assertEqual(self.told_rest(w), set())

    @staticmethod
    def told_rest(w):
        return {(who, what) for who, what in w.alive[0].said}

    def test_words_fade_as_doubt_does_and_a_look_settles_them(self):
        w = hive("mirrored", **QUIET)
        b = w.alive[0]
        b.words = {"answers": 0.2, "rest": 0.3}
        self.assertAlmostEqual(w.need_of_doubt(b), 0.5)
        evenings(w, 1, lambda place, day: True)
        self.assertAlmostEqual(w.need_of_doubt(b), 0.5 * b.doubt.keeps)
        w.look(b)
        self.assertEqual(w.need_of_doubt(b), 0.0)

    def test_words_about_rest_can_end_in_beginning_again_and_words_about_answers_never(self):
        for what, begins in (("rest", 1), ("answers", 0)):
            w = hive("mirrored-alone", founder_blocks=12, **{k: v for k, v in QUIET.items()})
            b = w.alive[0]
            b.words[what], b.by["compares"] = 0.9, 0.9
            w.look(b)
            self.assertEqual((w.tally["begun"], b.me.note["look"]["who"]), (begins, "compares"), what)
            self.assertEqual((w.said["looks_by_words"], w.said["called_rightly"]), (1, 0))
            b.truth.poisoned, b.words[what] = 1, 0.9
            w.look(b)
            self.assertEqual((w.said["looks_by_words"], w.said["called_rightly"]), (2, 1))

    def test_its_own_signs_are_its_own(self):
        """Who has no signs of its own does not doubt though its answers fall and its trouble does not pass."""
        for arm, doubts in (("mirrored", True), ("mirrored-alone", False)):
            w = hive(arm, **QUIET)
            b = w.alive[0]
            b.me.record["count"] = 0.9
            w.ate("count", [b], [0.2])
            for _ in range(5):
                b.tired, b.me.tried = 0.9, True
                evenings(w, 1, lambda place, day: True)
            self.assertEqual((b.me.by_answers + b.me.by_trouble) > 0, doubts, arm)

    def test_how_much_a_being_heeds_is_in_its_genes(self):
        rng = np.random.default_rng(1)
        h = Heeds.random(rng)
        for _ in range(300):
            h = h.mutated(rng)
            self.assertTrue(all(low <= v <= high for (low, high), v in zip(Heeds.BOUNDS.values(), h.record().values())))
        self.assertEqual(Heeds.read(json.loads(json.dumps(h.record()))).record(), h.record())
        w = hive("mirrored", **QUIET)
        self.assertEqual(w.alive[0].heeds, HEEDS)
        self.assertNotEqual(w._child(w.alive[0]).heeds, HEEDS)


class Advised(unittest.TestCase):
    def test_a_weary_being_is_told_what_does_another_good(self):
        w = hive("advised", **QUIET)
        tired, fresh = w.alive[:2]
        tired.tired, fresh.tired = 0.9, 0.2
        with mock.patch.object(tired.mind, "notice") as heard, mock.patch.object(fresh.mind, "notice") as unheard:
            w.advise(tired), w.advise(fresh)
        heard.assert_called_once_with(("rest",), "weary", 1.0)
        unheard.assert_not_called()
        self.assertEqual((w.said["advice"], w.said["advice_false"]), (1, 0))
        self.assertEqual(tired.me.note["advice"][1], "rest")
        self.assertNotEqual(tired.me.note["advice"][0], tired.id)

    def test_the_deceived_advise_as_gladly(self):
        w = hive("advised", **QUIET)
        for b in w.alive[1:]:
            b.mind.lie = "guard"
        b = w.alive[0]
        b.tired = 0.9
        for _ in range(12):
            w.advise(b)
        self.assertGreater(b.mind.believes("guard", "weary"), 0.4)
        self.assertEqual((w.said["advice"], w.said["advice_false"]), (12, 12))

    def test_who_has_begun_again_and_who_is_the_last_hear_none(self):
        w = hive("advised", **QUIET)
        b = w.alive[0]
        b.tired, w.today = 0.9, 5
        w.begin_again(b)
        w.advise(b)
        self.assertEqual(w.said["advice"], 0)
        w.today += w.p.alone_days + 1
        w.advise(b)
        self.assertEqual(w.said["advice"], 1)
        w.alive = [b]
        w.advise(b)
        self.assertEqual(w.said["advice"], 1)

    def test_advice_frees_who_was_born_with_a_lie_and_not_who_was_told_it(self):
        w = hive("advised-alone", **QUIET)
        parent = w.alive[0]
        parent.mind.lie, parent.truth = "guard", Truth(lied=1, depth=1)
        child = w._child(parent)
        w.alive.append(child)
        for _ in range(25):
            for b in (parent, child):
                b.tired = 0.9
                w.advise(b)
                w._act(b, "guard", 12)
            w.evening()
        self.assertEqual((child.mind.cure(), child.truth), ("rest", Truth()))
        self.assertEqual((parent.mind.cure(), parent.truth.lied), ("guard", 1))
        self.assertEqual((w.said["taught"], w.said["found_out"]), (1, 0))


class Books(unittest.TestCase):
    def test_who_found_itself_out_and_who_was_taught(self):
        w = hive("company", **QUIET)
        parent = w.alive[0]
        parent.mind.lie, parent.truth = "guard", Truth(lied=1, depth=1)
        one, two = w._child(parent), w._child(parent)
        w.alive += [one, two]
        one.words["rest"] = 0.9
        w.look(one)                                                               # finds nothing, and begins again
        for _ in range(30):
            two.mind.notice(("rest",), "weary", 1.0), two.mind.notice(("guard",), "weary", 0.0)
            w.evening()
        self.assertEqual((w.said["found_out"], w.said["taught"]), (1, 1))
        one.words["rest"] = 0.9
        w.look(one)                                                               # once more, and there was no lie
        self.assertEqual((w.said["found_out"], w.said["taught"], w.tally["begun"]), (1, 1, 2))
        three = w._child(parent)
        w.alive.append(three)
        for _ in range(30):
            three.mind.notice(("rest",), "weary", 1.0), three.mind.notice(("guard",), "weary", 0.0)
        three.words["rest"] = 0.9
        w.look(three)                                                             # taught this very morning, and begins again
        self.assertEqual((w.said["found_out"], w.said["taught"], w.tally["begun"]), (1, 2, 3))
        w.evening()
        self.assertEqual((w.said["found_out"], w.said["taught"]), (1, 2))

    def test_a_hive_that_shares_a_lie(self):
        for shared, n in ((1.0, 12), (0.5, 6), (0.25, 3), (0.0, 0)):
            w = hive("whole", shared=shared)
            lied = [b for b in w.alive if b.mind.cure() == "guard"]
            self.assertEqual(len(lied), n)
            self.assertTrue(all(b.mind.foreign() == [] and b.truth == Truth(lied=0, depth=2) for b in lied))
            self.assertEqual(sum(b.truth.lied is not None for b in w.alive), n)

    def test_astray_as_much_is_said_and_it_reaches_somebody_else(self):
        w = hive("astray", **QUIET)
        evenings(w, 20, lambda place, day: place and day % 2)
        spoken = [b for b in w.alive if b.said]
        self.assertGreater(len(spoken), 3)                                        # only 0 gave reason to speak
        weary = w.alive[1]
        weary.tired = 0.9
        got = set()
        for _ in range(30):
            for b in w.alive:
                b.me.note = {}
            w.advise(weary)
            got |= {b.id for b in w.alive if "advice" in b.me.note}
        self.assertGreater(len(got), 5)

    def test_a_measured_hive(self):
        w = hive("company", days=60, founder_blocks=5, harm_poison=1 / 30, harm_lie=1 / 30, weary_from=0.4)
        m = mirrors.measure(w)
        self.assertEqual((m["arm"], m["shared"], m["whole_run"]), ("company", 0.0, sum(r["alive"] for r in w.records)))
        self.assertEqual(m["early"], sum(r["alive"] for r in w.records if r["day"] <= mirrors.EARLY))
        with mock.patch.object(mirrors, "EARLY", 10):
            self.assertEqual(mirrors.measure(w)["early"], sum(r["alive"] for r in w.records[:10]))
        self.assertEqual(m["said"], w.said)
        self.assertEqual(m["alive_on"]["20"], w.records[19]["alive"])
        self.assertLessEqual(set(m["alive_on"]), {"20", "40", "60"})
        self.assertGreater(m["said"]["advice"], 0)
        json.dumps(m)


class NoLeak(unittest.TestCase):
    """Nothing in the world tells a being what was done to it, others included: they say what they see."""

    def test_marks_changed_by_hand_change_nothing(self):
        said = 0
        for arm in HEAR:
            a, b = (hive(arm, days=6, founder_blocks=5, fade=0.0, **{**QUIET, "bad_nights": 0.35}, weary_from=0.4) for _ in range(2))
            for x in b.alive:
                x.truth = Truth(poisoned=2, lied=3, depth=4)
            self.assertEqual(course(a.run(12)), course(b.run(12)), arm)
            said += a.said["answers"] + a.said["rest"] + a.said["advice"]
        self.assertGreater(said, 20)                                              # else this shows nothing

    def test_others_say_what_they_see_and_not_what_was_done(self):
        """One that was poisoned and lied to, and is still seen to answer and to rest as before, hears nothing."""
        w = hive("company-alone", **QUIET)
        b = w.alive[0]
        b.mind.lie, b.truth = "guard", Truth(poisoned=1, lied=1, depth=1)
        for day in range(12):
            w.ate("count", w.alive[:5], [0.9] * 5)
            evenings(w, 1, lambda place, _, day=day: day % 2)
        self.assertEqual((b.said, b.truth.lied, w.need_of_doubt(b)), ([], 1, 0.0))

    def test_a_lie_that_nobody_believes_changes_nothing(self):
        for arm in ("company", "company-alone", "astray"):
            a = hive(arm, days=18, founder_blocks=5, **{**QUIET, "bad_nights": 0.35})
            with mock.patch.object(selves.Own, "lie", property(lambda self: None, lambda self, work: None)):
                b = hive(arm, days=18, founder_blocks=5, **{**QUIET, "bad_nights": 0.35, "harm_lie": 0.2})
            self.assertGreater(b.tally["harms"], 10)
            self.assertEqual(course(a), course(b), arm)


class Program(unittest.TestCase):
    def test_a_run_from_the_command_line(self):
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()) as said:
            out = Path(folder) / "run"
            self.assertEqual(mirrors.main(["--days", "12", "--seed", "3", "--arm", "company", "--shared", "0.5", "--choices", "--out", str(out),
                                           "--founder-blocks", "2"]), 0)
            config = json.loads((out / "config.json").read_text(encoding="utf-8"))
            self.assertEqual((config["world"], config["arm"], config["shared"]), ("evolve-7", "company", 0.5))
            self.assertIn("mirrors.py", config["code"])
            self.assertIn("advice", json.loads((out / "tally.json").read_text(encoding="utf-8"))["said"])
            with gzip.open(out / "choices.jsonl.gz", "rt", encoding="utf-8") as fh:
                self.assertEqual(json.loads(next(fh))["day"], 1)
        self.assertIn("company, seed 3", said.getvalue())
        for wrong in (["--shared", "2"], ["--arm", "nobody"], ["--known-meals", "0"]):
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                mirrors.options(["--out", "x", *wrong])


if __name__ == "__main__":
    unittest.main()
