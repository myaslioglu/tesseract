"""How a being of evolve-6 chooses: needs, drives, a mind that learns, trust, and the reason it can give."""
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
    return Genes(**dict(dict(w=np.ones(7), theta=np.zeros(7), child=0.5, trust=0.1, eff=1.0), **changed))

SURE = 1e9                                                # evidence that leaves no doubt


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

    def test_no_sense_and_no_drive_share_a_name(self):
        self.assertEqual(len(set(mind.INPUTS)), len(SENSES) + len(DRIVES))      # a shared name would hide a reason

    def test_drives_have_a_threshold_and_a_ceiling(self):
        genes = plain_genes(w=np.full(7, 2.0), theta=np.full(7, 0.3))
        self.assertAlmostEqual(mind.drives(senses(energy=0.8), genes)[0], 0.0)
        self.assertAlmostEqual(mind.drives(senses(energy=0.5), genes)[0], 0.4)
        self.assertAlmostEqual(mind.drives(senses(energy=0.0), genes)[0], 1.0)

    def test_a_being_cannot_feel_better_by_not_caring(self):
        s = senses(energy=0.2, seal=0.0, alarm=0.6)
        eager, numb = plain_genes(w=np.full(7, 2.0)), plain_genes(w=np.full(7, 0.2), theta=np.full(7, 0.6))
        self.assertEqual(mind.wellbeing(s, 0.0, eager), mind.wellbeing(s, 0.0, numb))
        self.assertLess(mind.wellbeing(s, 0.0, eager), mind.wellbeing(senses(), 0.0, eager))
        self.assertGreater(mind.wellbeing(senses(), 0.8, eager), mind.wellbeing(senses(), 0.0, eager))


class Judgement(unittest.TestCase):
    def test_parts_sum_to_the_value(self):
        rng = np.random.default_rng(0)
        for _ in range(200):
            m, genes = Mind.random(rng), Genes.random(rng)
            s = {name: float(rng.random()) for name in SENSES}
            f = mind.features(s, mind.drives(s, genes))
            for i, choice in enumerate(CHOICES):
                parts = m.parts(f, choice)
                self.assertEqual(set(parts), set(SENSES) | set(DRIVES) | {"habit"})
                self.assertAlmostEqual(sum(parts.values()), m.values(f)[i], places=9)

    def life(self, rng, m, pays, days=60, genes=None):
        """Sixty days in a toy world where the alarm and the energy are drawn anew each day and `pays` says a day's reward."""
        genes, memory = genes or plain_genes(), []
        for _ in range(days):
            s = senses(alarm=float(rng.random()), energy=float(rng.random()), crowd=0.5)
            f = mind.features(s, mind.drives(s, genes))
            c = int(rng.integers(0, len(CHOICES)))
            day = (f, c, pays(CHOICES[c], s), f)
            m.weigh(day)
            memory.append(day)
            m.learn(memory)
        return m

    def test_the_mind_learns_what_pays(self):
        """Guarding pays when the alarm is high, nothing else ever does; three lives, each born with the last one's mind."""
        def pays(choice, s):
            return 0.0 if choice != "guard" else 1.0 if s["alarm"] > 0.5 else -0.3
        rng, genes, m = np.random.default_rng(1), plain_genes(), Mind.nothing()
        for _ in range(3):
            m = self.life(rng, m.mutated(rng), pays)
        m.evidence = SURE
        counts = {0.9: 0, 0.0: 0}
        for alarm in counts:
            for _ in range(300):
                got, _, _ = mind.choose(senses(alarm=alarm, crowd=0.5), genes, m, ALL, rng)
                counts[alarm] += got == "guard"
        self.assertGreater(counts[0.9] / 300, 0.7)
        self.assertLess(counts[0.0] / 300, 0.2)

    def test_a_good_day_is_not_the_choice_s_merit(self):
        """When the state alone makes a day good, no choice comes out better than another."""
        rng, m = np.random.default_rng(5), Mind.nothing()
        self.life(rng, m, lambda choice, s: s["energy"])
        rich, poor = (mind.features(senses(energy=e, crowd=0.5), mind.drives(senses(energy=e, crowd=0.5), plain_genes())) for e in (1.0, 0.0))
        self.assertGreater(m.worth(rich) - m.worth(poor), 0.5)
        self.assertLess(np.ptp(m.values(rich)), (m.worth(rich) - m.worth(poor)) / 2)

    def test_what_was_never_tried_is_believed_as_at_birth(self):
        rng = np.random.default_rng(6)
        m = Mind.random(rng)
        f = mind.features(senses(), np.zeros(7))
        m.learn([(f, 0, 1.0, f)] * 5)
        self.assertTrue(np.array_equal(m.weights[1:7], m.born_with[1:7]))
        self.assertFalse(np.array_equal(m.weights[0], m.born_with[0]))

    def test_days_that_are_no_number_are_passed_over(self):
        m = Mind.nothing()
        f = mind.features(senses(), np.zeros(7))
        bad = (f, 0, float("nan"), f)
        m.weigh(bad)
        m.learn([bad, (f, 1, 1.0, f)])
        self.assertTrue(np.isfinite(m.weights).all() and np.isfinite(m.evidence))
        self.assertGreater(m.values(f)[1], 0)
        self.assertEqual(m.values(f)[0], 0)
        m.learn([bad])                                          # nothing to learn from: nothing changes

    def test_trust_starts_at_zero_and_ends_at_ninety_percent(self):
        genes = plain_genes(trust=0.1)
        self.assertEqual(mind.trust(genes, 0.0), 0.0)
        self.assertEqual(mind.trust(genes, -1.0), 0.0)
        self.assertLess(mind.trust(genes, 1.0), mind.trust(genes, 4.0))
        self.assertAlmostEqual(mind.trust(genes, SURE), 0.9)

    def test_trust_is_earned_by_foreseeing(self):
        def pays(choice, s):
            return 0.4 if choice == "guard" else -0.1
        rng = np.random.default_rng(7)
        seer = self.life(rng, Mind.nothing(), pays)
        wrong = Mind.nothing()
        wrong.weights[CHOICES.index("rest"), -1] = 1.0           # it was born believing that rest is best, and it is not
        first = [(mind.features(senses(), np.zeros(7)), CHOICES.index("rest"), -0.1, mind.features(senses(), np.zeros(7)))] * 5
        for day in first:
            wrong.weigh(day)
        self.assertGreater(seer.evidence, 2.0)
        self.assertLess(wrong.evidence, 0.0)

    def test_a_child_mind_is_close_to_its_parents(self):
        rng = np.random.default_rng(3)
        parent = Mind.random(rng)
        parent.evidence = 5.0
        child = parent.mutated(rng)
        self.assertFalse(np.array_equal(parent.weights, child.weights))
        self.assertLess(np.abs(parent.weights - child.weights).mean(), 0.01)
        self.assertTrue(np.array_equal(child.weights, child.born_with))
        self.assertEqual(child.evidence, 0.0)                    # it has to earn its own trust


class Choosing(unittest.TestCase):
    def draws(self, s, m, evidence, n=300, possible=ALL, genes=None, **kw):
        rng = np.random.default_rng(4)
        m.evidence = evidence
        return [mind.choose(s, genes or plain_genes(), m, possible, rng, **kw) for _ in range(n)]

    def test_only_possible_choices_are_drawn(self):
        possible = ("feed", "study", "rest")
        got = {c for c, _, _ in self.draws(senses(seal=0.0, alarm=1.0), Mind.nothing(), 0, 500, possible)}
        self.assertTrue(got <= set(possible))

    def test_at_birth_instinct_decides(self):
        wrong = Mind.nothing()
        wrong.weights[CHOICES.index("rest"), -1] = 5.0         # a mind that always says: rest
        got = [c for c, _, _ in self.draws(senses(seal=0.0, energy=0.8), wrong, 0)]
        self.assertGreater(got.count("repair") / len(got), 0.8)

    def test_instinct_mode_ignores_the_mind(self):
        wrong = Mind.nothing()
        wrong.weights[CHOICES.index("rest"), -1] = 5.0
        got = [c for c, _, _ in self.draws(senses(seal=0.0, energy=0.8), wrong, SURE, mode="instinct")]
        self.assertGreater(got.count("repair") / len(got), 0.8)

    def test_the_reason_names_what_moved_it(self):
        c, why, felt = self.draws(senses(energy=0.1), Mind.nothing(), 0, 1)[0]
        self.assertEqual((c, why.by, why.drive), ("feed", "instinct", "hunger"))
        self.assertAlmostEqual(felt[DRIVES.index("hunger")], 0.9)
        watchful = Mind.nothing()                               # a mind that turns on the alarm alone
        k = mind.first_feature("alarm")
        watchful.weights[CHOICES.index("guard"), k:k + 4] = [0.0, 1.0, 2.0, 3.0]
        # hunger and danger felt alike: instinct is undecided, the mind is not
        s = senses(alarm=0.7, energy=0.3)
        got = [(c, w) for c, w, _ in self.draws(s, watchful, SURE) if w.by != "whim"]
        self.assertTrue(all(c == "guard" and w.by == "judgement" and w.sense == "alarm" for c, w in got), got[:3])
        self.assertGreater(len(got), 200)

    def test_what_is_always_so_is_no_reason(self):
        """A being that was never attacked must not say that an attack moved it: what never changes is its habit."""
        m, genes = Mind.nothing(), plain_genes()
        m.weights[CHOICES.index("guard"), mind.first_feature("attacked")] = 1.0       # it likes guarding when unattacked,
        k = mind.first_feature("alarm")
        m.weights[CHOICES.index("guard"), k:k + 4] = [0.0, 0.2, 0.4, 0.6]             # and a little more in an alarm
        m.born_with = m.weights.copy()
        calm = mind.features(senses(), mind.drives(senses(), genes))
        m.learn([(calm, CHOICES.index("feed"), 0.0, calm)] * 20)                      # twenty days without attack or alarm
        s = senses(alarm=0.9)
        f = mind.features(s, mind.drives(s, genes))
        parts = m.parts(f, "guard")
        self.assertAlmostEqual(parts["attacked"], 0.0)
        self.assertAlmostEqual(parts["habit"], 1.0)
        self.assertAlmostEqual(sum(parts.values()), m.values(f)[CHOICES.index("guard")])
        self.assertEqual(max((n for n in parts if n != "habit"), key=parts.get), "alarm")

    def test_a_whim_is_called_a_whim(self):
        hot = self.draws(senses(energy=0.1), Mind.nothing(), 0, 400, heat=5.0)
        whims = [(c, w) for c, w, _ in hot if w.by == "whim"]
        self.assertGreater(len(whims), 100)
        self.assertTrue(all(c != "feed" for c, _ in whims))

    def test_agreement_is_told(self):
        agree = Mind.nothing()
        agree.weights[CHOICES.index("feed"), -1] = 3.0
        c, why, _ = self.draws(senses(energy=0.1), agree, SURE, 1)[0]
        self.assertTrue(why.agreed and c == "feed")
        against = Mind.nothing()
        against.weights[CHOICES.index("study"), -1] = 3.0
        got = [w for c, w, _ in self.draws(senses(energy=0.1), against, SURE) if c == "study"]
        self.assertTrue(got and not any(w.agreed for w in got))


if __name__ == "__main__":
    unittest.main()
