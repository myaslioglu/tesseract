"""How a being of evolve-6 chooses: needs, drives, a mind that learns what helps, and the reason it can give."""
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import mind                                               # noqa: E402
from mind import CHOICES, DRIVES, SENSES, Genes, Mind     # noqa: E402

AT_EASE = dict(energy=1.0, energy_change=0.5, tired=0.0, seal=1.0, guarded=0.0, age=0.5, skill_lore=1.0,
               skill_count=1.0, skill_recall=1.0, progress=0.0, food=0.5, attacked=0.0, alarm=0.0, need=0.0,
               kin=0.3, crowd=1.0, new_child=0.0)
ALL = tuple(CHOICES)


def senses(**changed):
    return dict(AT_EASE, **changed)


def plain_genes(**changed):
    return Genes(**dict(dict(w=np.ones(7), theta=np.zeros(7), trust=0.1, eff=1.0), **changed))


class Body(unittest.TestCase):
    def test_every_need_reads_what_it_says(self):
        rested = mind.needs(senses())
        for drive in DRIVES:
            self.assertAlmostEqual(rested[drive], 0.0, msg=drive)
        cases = {"hunger": dict(energy=0.2), "curiosity": dict(skill_lore=0.2, skill_count=0.2, skill_recall=0.2),
                 "danger": dict(alarm=0.8), "hurt": dict(seal=0.0), "care": dict(need=0.7), "urge": dict(crowd=0.2),
                 "weary": dict(tired=0.6)}
        for drive, changed in cases.items():
            felt = mind.needs(senses(**changed))
            self.assertGreater(felt[drive], 0.5, drive)
            for other in DRIVES:
                if other != drive:
                    self.assertAlmostEqual(felt[other], 0.0, msg="%s while %s" % (other, drive))
        self.assertAlmostEqual(mind.needs(senses(attacked=0.8, guarded=0.5))["danger"], 0.4)
        ignorant = dict(skill_lore=0.2, skill_count=0.2, skill_recall=0.2)                   # a skill that rose meets curiosity
        self.assertAlmostEqual(mind.needs(senses(progress=0.5, **ignorant))["curiosity"], 0.4)
        self.assertAlmostEqual(mind.needs(senses(progress=1.0, **ignorant))["curiosity"], 0.0)
        self.assertAlmostEqual(mind.needs(senses(crowd=0.2, age=0.1))["urge"], 0.0)
        self.assertAlmostEqual(mind.needs(senses(crowd=0.2, new_child=1.0))["urge"], 0.0)   # a child just born contents it

    def test_drives_have_a_threshold_and_a_ceiling(self):
        genes = plain_genes(w=np.full(7, 2.0), theta=np.full(7, 0.3))
        self.assertAlmostEqual(mind.drives(senses(energy=0.8), genes)[0], 0.0)
        self.assertAlmostEqual(mind.drives(senses(energy=0.5), genes)[0], 0.4)
        self.assertAlmostEqual(mind.drives(senses(energy=0.0), genes)[0], 1.0)

    def test_wellbeing_is_the_want_of_nothing(self):
        self.assertAlmostEqual(mind.wellbeing(senses()), 0.0)
        self.assertAlmostEqual(mind.wellbeing(senses(energy=0.5, tired=0.5)), -0.5)


class Experience(unittest.TestCase):
    """What a being learns: which work meets which need, here."""

    def test_a_being_is_born_believing_its_instincts(self):
        m = Mind.born()
        felt = np.arange(7) / 10
        self.assertTrue(np.array_equal(m.values(felt), felt))                    # each work meets its own need

    def test_experience_moves_a_belief_and_a_ready_being_faster(self):
        slow, ready = (Mind.born(plain_genes(trust=t)) for t in (0.02, 0.2))
        for m in (slow, ready):
            for _ in range(3):
                m.notice(("guard",), "danger", 0.0)                                 # three times on guard, and hurt all the same
                m.notice(("rest",), "danger", 1.0)
        for m in (slow, ready):
            self.assertLess(m.believes("guard", "danger"), 1.0)
            self.assertGreater(m.believes("rest", "danger"), 0.0)
        self.assertAlmostEqual(ready.believes("guard", "danger"), 1 / 4)         # its birth belief counts as one experience
        self.assertAlmostEqual(slow.believes("guard", "danger"), 10 / 13)        # and here as ten
        self.assertEqual(ready.believes("feed", "hunger"), 1.0)                  # what it did not meet it believes as before

    def test_credit_goes_to_the_work_that_helped(self):
        """Guarding keeps attacks out, whatever else was done in those days; without it one in five fails by luck."""
        rng, m = np.random.default_rng(1), Mind.born(plain_genes(trust=0.2), luck=0.2)
        for _ in range(200):
            works = {"guard"} if rng.random() < 0.5 else set()
            works |= {w for w in ("feed", "rest", "study") if rng.random() < 0.6} or {"feed"}
            m.notice(tuple(works), "danger", float(rng.random() < (0.9 if "guard" in works else 0.2)), chance=True)
        self.assertAlmostEqual(m.believes("guard", "danger"), 0.7, delta=0.12)
        for idle in ("feed", "rest", "study"):
            self.assertLess(m.believes(idle, "danger"), 0.1, idle)

    def test_luck_is_never_less_than_nothing(self):
        """Guarding failed twenty times: that is guarding's fault, and not bad luck."""
        m = Mind.born(plain_genes(trust=0.1), luck=0.3)
        for _ in range(20):
            m.notice(("guard",), "danger", 0.0, chance=True)
        self.assertLess(m.believes("guard", "danger"), 0.15)

    def test_old_experience_fades(self):
        m = Mind.born(plain_genes(trust=0.2))
        m.notice(("rest",), "danger", 1.0)
        fresh = m.believes("rest", "danger")
        for _ in range(100):
            m.fade()
        m.notice(("guard",), "danger", 1.0)                                      # beliefs are found anew with each experience
        self.assertLess(m.believes("rest", "danger"), fresh / 2)

    def test_no_number_and_no_wild_number_is_believed(self):
        m = Mind.born(plain_genes(trust=0.2))
        m.notice(("feed",), "hunger", float("nan"))
        self.assertEqual(m.believes("feed", "hunger"), 1.0)
        m.notice(("feed",), "hunger", 1e9)
        self.assertLessEqual(m.believes("feed", "hunger"), 2.0)
        m.notice(("feed",), "hunger", -5.0)
        self.assertGreater(m.believes("feed", "hunger"), 0.0)

    def test_a_child_is_born_with_what_its_parent_believes(self):
        parent = Mind.born(plain_genes(trust=0.2))
        for _ in range(20):
            parent.notice(("rest",), "danger", 1.0)
        child = parent.child(plain_genes(trust=0.02))
        self.assertTrue(np.array_equal(child.beliefs, parent.beliefs))           # no more and no less: nothing is invented
        for _ in range(3):
            child.notice(("rest",), "danger", 0.0)
        self.assertGreater(parent.believes("rest", "danger"), child.believes("rest", "danger"))
        self.assertGreater(parent.believes("rest", "danger"), 0.9)               # and what it learns stays its own

    def test_luck_is_no_merit_of_the_only_work_done(self):
        """One attack in five fails by chance: a being that only ever fed must not think that feeding shelters it."""
        m = Mind.born(plain_genes(trust=0.2), luck=0.2)
        for day in range(40):
            m.notice(("feed",), "danger", float(day % 5 == 0), chance=True)
        self.assertLess(m.believes("feed", "danger"), 0.05)
        for day in range(40):
            m.notice(("guard",), "danger", float(day % 10 != 0), chance=True)
        self.assertGreater(m.believes("guard", "danger"), 0.6)


class Choosing(unittest.TestCase):
    def draws(self, s, m, n=300, possible=ALL, genes=None, **kw):
        rng = np.random.default_rng(4)
        return [mind.choose(s, genes or plain_genes(), m, possible, rng, **kw) for _ in range(n)]

    def taught(self, *lessons):
        m = Mind.born(plain_genes(trust=0.2))
        for work, need, much in lessons:
            for _ in range(20):
                m.notice((work,), need, much)
        return m

    def test_only_possible_choices_are_drawn(self):
        possible = ("feed", "study", "rest")
        got = {c for c, _, _ in self.draws(senses(seal=0.0, alarm=1.0), Mind.born(), 500, possible)}
        self.assertTrue(got <= set(possible))

    def test_at_birth_instinct_decides(self):
        got = self.draws(senses(alarm=0.9, energy=0.8), Mind.born())
        self.assertGreater(sum(c == "guard" for c, _, _ in got) / len(got), 0.8)
        self.assertEqual({why.by for c, why, _ in got if c == "guard"}, {"instinct"})

    def test_what_it_learned_changes_what_it_does(self):
        m = self.taught(("guard", "danger", 0.0), ("rest", "danger", 1.0))
        got = self.draws(senses(alarm=0.9, energy=0.8), m)
        self.assertGreater(sum(c == "rest" for c, _, _ in got) / len(got), 0.8)

    def test_a_being_that_never_learns_follows_its_instinct(self):
        m = self.taught(("guard", "danger", 0.0), ("rest", "danger", 1.0))
        got = self.draws(senses(alarm=0.9, energy=0.8), m, learned=False)
        self.assertGreater(sum(c == "guard" for c, _, _ in got) / len(got), 0.8)
        self.assertNotIn("judgement", {why.by for _, why, _ in got})

    def test_the_reason_names_the_need_that_spoke(self):
        c, why, felt = self.draws(senses(energy=0.1), Mind.born(), 1)[0]
        self.assertEqual((c, why.by, why.drive, why.lesson), ("feed", "instinct", "hunger", None))
        self.assertAlmostEqual(felt[DRIVES.index("hunger")], 0.9)
        c, why, _ = self.draws(senses(alarm=0.9), self.taught(("guard", "danger", 0.0), ("rest", "danger", 1.0)), 1)[0]
        self.assertEqual((c, why.by, why.drive), ("rest", "judgement", "danger"))          # it rests, and not from weariness

    def test_the_reason_tells_the_lesson(self):
        """What it learned that changed its choice: a work that helps, or its instinct's own that does not; and how much."""
        shelter = self.taught(("rest", "danger", 2.0))
        c, why, _ = self.draws(senses(alarm=0.9), shelter, 1)[0]
        self.assertEqual((c, why.lesson[:4]), ("rest", ("rest", "danger", True, False)))
        self.assertAlmostEqual(why.lesson[4], shelter.believes("rest", "danger"))
        useless = self.taught(("guard", "danger", 0.0))
        c, why, _ = self.draws(senses(alarm=0.9, energy=0.3), useless, 1)[0]
        self.assertEqual((c, why.by, why.lesson[:4]), ("feed", "judgement", ("guard", "danger", False, False)))
        self.assertLess(why.lesson[4], 0.1)

    def test_feeling_safe_by_what_it_learned_is_judgement(self):
        """An alarm stands. Plain instinct would go on guard; it studied, believes that this keeps it safe, and feeds."""
        m = self.taught(("study", "danger", 1.0))
        s = senses(alarm=0.9, energy=0.4, guarded=0.9)                       # as safe as it believes
        c, why, _ = self.draws(s, m, 1, on_guard=0.0, safe_by="study")[0]
        self.assertEqual((c, why.by, why.drive, why.lesson[:4]), ("feed", "judgement", "hunger", ("study", "danger", True, False)))
        c, why, _ = self.draws(s, m, 1, on_guard=0.9, safe_by="guard")[0]    # on guard, as instinct has it: nothing learned here
        self.assertEqual((c, why.by), ("feed", "instinct"))

    def test_what_was_learned_before_its_birth_is_told_apart(self):
        parent = self.taught(("rest", "danger", 2.0))
        child = parent.child(plain_genes(trust=0.02))
        c, why, _ = self.draws(senses(alarm=0.9), child, 1)[0]
        self.assertEqual((c, why.lesson[:4]), ("rest", ("rest", "danger", True, True)))

    def test_a_line_did_not_know_the_opposite(self):
        """Its line held that studying hardly teaches; the being found that it teaches well: that is its own lesson."""
        parent = self.taught(("study", "curiosity", 0.0))
        child = parent.child(plain_genes(trust=0.2))
        for _ in range(20):
            child.notice(("study",), "curiosity", 2.0)
        s = senses(skill_lore=0.2, skill_count=0.2, skill_recall=0.2, energy=0.1)            # hunger 0.9, curiosity 0.8
        c, why, _ = self.draws(s, child, 1)[0]
        self.assertEqual((c, why.lesson[:4]), ("study", ("study", "curiosity", True, False)))

    def test_where_nobody_learned_nobody_judges(self):
        rng, m = np.random.default_rng(0), Mind.born(plain_genes())
        for _ in range(60):
            m = m.child(plain_genes())
        for _ in range(500):
            s = {name: float(rng.random()) for name in SENSES}
            _, why, _ = mind.choose(s, Genes.random(rng), m, ALL, rng)
            self.assertNotEqual(why.by, "judgement")

    def test_a_being_that_nothing_presses_says_so(self):
        got = self.draws(senses(), Mind.born(), 200, ("feed", "study", "guard", "rest"))      # it feels no need at all
        self.assertEqual({(c, why.by, why.drive) for c, why, _ in got}, {("rest", "idle", "")})      # and rests

    def test_a_broken_gene_or_belief_stops_nothing(self):
        broken = plain_genes(w=np.array([np.nan, 1, 1, 1, 1, 1, 1.0]))
        self.assertIn(self.draws(senses(energy=0.1, tired=0.9), Mind.born(), 1, genes=broken)[0][0], ALL)
        m = Mind.born()
        m.beliefs[0, 0] = np.inf
        self.assertIn(self.draws(senses(energy=0.1), m, 1)[0][0], ALL)

    def test_a_whim_is_called_a_whim(self):
        hot = self.draws(senses(energy=0.1), Mind.born(), 400, heat=5.0)
        whims = [(c, w) for c, w, _ in hot if w.by == "whim"]
        self.assertGreater(len(whims), 100)
        self.assertTrue(all(c != "feed" and w.lesson is None for c, w in whims))


if __name__ == "__main__":
    unittest.main()
