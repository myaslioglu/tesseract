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


class Body(unittest.TestCase):
    def test_every_need_reads_what_it_says(self):
        rested = mind.needs(senses())
        for drive in DRIVES:
            self.assertAlmostEqual(rested[drive], 0.0, msg=drive)
        cases = {"hunger": dict(energy=0.2), "curiosity": dict(skill_lore=0.2, skill_count=0.2, skill_recall=0.2, progress=1.0),
                 "danger": dict(alarm=0.8), "hurt": dict(seal=0.0), "care": dict(need=0.7), "urge": dict(crowd=0.2),
                 "weary": dict(tired=0.6)}
        for drive, changed in cases.items():
            felt = mind.needs(senses(**changed))
            self.assertGreater(felt[drive], 0.5, drive)
            for other in DRIVES:
                if other != drive:
                    self.assertAlmostEqual(felt[other], 0.0, msg="%s while %s" % (other, drive))
        self.assertAlmostEqual(mind.needs(senses(attacked=0.8, guarded=0.5))["danger"], 0.4)
        self.assertLess(mind.needs(senses(skill_lore=0.2, skill_count=0.2, skill_recall=0.2, progress=0.0))["curiosity"],
                        mind.needs(senses(skill_lore=0.2, skill_count=0.2, skill_recall=0.2, progress=1.0))["curiosity"])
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

    def test_the_mind_learns_what_pays(self):
        """A toy world: guarding pays when the alarm is high, nothing else ever does."""
        rng, genes = np.random.default_rng(1), plain_genes()
        m, memory = Mind.nothing(), []
        for _ in range(200):
            alarm = float(rng.random())
            s = senses(alarm=alarm, crowd=0.5)
            f = mind.features(s, mind.drives(s, genes))
            c = int(rng.integers(0, len(CHOICES)))
            reward = 1.0 if CHOICES[c] == "guard" and alarm > 0.5 else (-0.3 if CHOICES[c] == "guard" else 0.0)
            memory.append((f, c, reward, f, ()))            # each day stands alone: nothing to hope for after it
            m.learn(memory[-60:], rng)
        counts = {0.9: 0, 0.0: 0}
        for alarm in counts:
            for _ in range(300):
                got, _, _ = mind.choose(senses(alarm=alarm, crowd=0.5), genes, m, 10_000, ALL, rng)
                counts[alarm] += got == "guard"
        self.assertGreater(counts[0.9] / 300, 0.7)
        self.assertLess(counts[0.0] / 300, 0.2)

    def test_targets_that_are_not_finite_are_skipped(self):
        rng, m = np.random.default_rng(2), Mind.nothing()
        f = mind.features(senses(), np.zeros(7))
        m.learn([(f, 0, float("nan"), f, (1,)), (f, 1, 1.0, f, ())], rng)
        self.assertTrue(np.isfinite(m.weights).all())
        self.assertGreater(m.values(f)[1], 0)
        self.assertEqual(m.values(f)[0], 0)

    def test_trust_starts_at_zero_and_grows_to_ninety_percent(self):
        genes = plain_genes(trust=0.1)
        self.assertEqual(mind.trust(genes, 0), 0.0)
        self.assertLess(mind.trust(genes, 5), mind.trust(genes, 20))
        self.assertAlmostEqual(mind.trust(genes, 10_000), 0.9)

    def test_a_child_mind_is_close_to_its_parents(self):
        rng = np.random.default_rng(3)
        parent = Mind.random(rng)
        child = parent.mutated(rng)
        self.assertFalse(np.array_equal(parent.weights, child.weights))
        self.assertLess(np.abs(parent.weights - child.weights).mean(), 0.1)
        self.assertTrue(np.array_equal(child.weights, child.born_with))


class Choosing(unittest.TestCase):
    def draws(self, s, m, days, n=300, possible=ALL, genes=None, **kw):
        rng = np.random.default_rng(4)
        return [mind.choose(s, genes or plain_genes(), m, days, possible, rng, **kw) for _ in range(n)]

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
        got = [c for c, _, _ in self.draws(senses(seal=0.0, energy=0.8), wrong, 10_000, mode="instinct")]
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
        got = [(c, w) for c, w, _ in self.draws(s, watchful, 10_000) if w.by != "whim"]
        self.assertTrue(all(c == "guard" and w.by == "judgement" and w.sense == "alarm" for c, w in got), got[:3])
        self.assertGreater(len(got), 200)

    def test_a_whim_is_called_a_whim(self):
        hot = self.draws(senses(energy=0.1), Mind.nothing(), 0, 400, heat=5.0)
        whims = [(c, w) for c, w, _ in hot if w.by == "whim"]
        self.assertGreater(len(whims), 100)
        self.assertTrue(all(c != "feed" for c, _ in whims))

    def test_agreement_is_told(self):
        agree = Mind.nothing()
        agree.weights[CHOICES.index("feed"), -1] = 3.0
        c, why, _ = self.draws(senses(energy=0.1), agree, 10_000, 1)[0]
        self.assertTrue(why.agreed and c == "feed")
        against = Mind.nothing()
        against.weights[CHOICES.index("study"), -1] = 3.0
        got = [w for c, w, _ in self.draws(senses(energy=0.1), against, 10_000) if c == "study"]
        self.assertTrue(got and not any(w.agreed for w in got))


if __name__ == "__main__":
    unittest.main()
