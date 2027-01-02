"""The neural world still produces, flag for flag and seed for seed, the organisms it produced in version 2.0.0
(and, for the controls and flags added since, the organisms it produced when they were added).

The records are in tests/golden/ (see tests/make_golden.py). Each run happens
in a folder of its own, with copies of pill.py and world_net.py, the way the
reproduction notes describe; an --immune run also gets the two modules it
imports.
"""
import json
import os
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from helpers import GOLDEN, REPO, first_difference, jsonl, neural_run

sys.path.insert(0, str(REPO))
import immune                                          # noqa: E402

CASES = json.loads((GOLDEN / "cases.json").read_text(encoding="utf-8"))


class Golden(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        with ThreadPoolExecutor(os.cpu_count() or 2) as pool:
            cls.runs = {name: pool.submit(neural_run, args, Path(cls.tmp.name) / name)
                        for name, args in CASES.items()}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_every_generation_is_reproduced(self):
        for name in CASES:
            with self.subTest(run=name, flags=" ".join(CASES[name])):
                gens, _ = self.runs[name].result()
                self.assertIsNone(first_difference(gens, jsonl(GOLDEN / (name + ".jsonl"))))

    def test_every_organism_is_reproduced(self):
        for name in CASES:
            with self.subTest(run=name, flags=" ".join(CASES[name])):
                _, orgs = self.runs[name].result()
                self.assertIsNone(first_difference(orgs, jsonl(GOLDEN / (name + ".organisms.jsonl"))))


class ImmuneCoverage(unittest.TestCase):
    """The imm-* records, read and not run: between them every event of the immune world happens."""

    ARMS = [name for name in CASES if name.startswith("imm-")]

    def total(self, name, key):
        return sum(r[key] for r in jsonl(GOLDEN / (name + ".jsonl")))

    def test_the_immune_records_exercise_every_event(self):
        both = lambda k: self.total("imm-both", k)
        for key in ("breaches", "detected", "offers", "installs", "reverts", "forgeries", "forgeries_accepted",
                    "trapdoored"):
            self.assertGreater(both(key), 0, key)
        self.assertGreater(both("forgeries"), both("forgeries_accepted"))
        self.assertGreater(both("installs"), both("forgeries_accepted"))     # honest uptake: not every install forged
        self.assertGreater(self.total("imm-horizontal", "starved"), 0)
        self.assertGreater(self.total("imm-sham", "accepted"), 0)
        self.assertEqual(self.total("imm-sham", "installs"), 0)
        self.assertEqual(self.total("imm-peace", "attacks"), 0)
        self.assertEqual(self.total("imm-vertical", "forgeries"), 0)

    def test_every_immune_record_reaches_the_quantum_era(self):
        """Every arm meets the quantum attacker (ruling R9), the fixed arm is attacked there, and an arm with the
        channel open lives a generation past its first quantum one, so the channel works across a quantum birth."""
        quantum = {name: [r for r in jsonl(GOLDEN / (name + ".jsonl")) if r["quantum_share"] == 1.0]
                   for name in self.ARMS}
        self.assertEqual(len(quantum), 7)
        for name, records in quantum.items():
            self.assertTrue(records, name)
        self.assertTrue(any(r["attacks"] > 0 for r in quantum["imm-fixed"]))
        self.assertTrue(any(len(quantum[name]) >= 2 for name in ("imm-horizontal", "imm-both", "imm-sham")),
                        {name: [r["gen"] for r in quantum[name]] for name in quantum})

    def test_each_organisms_share_adds_up_to_its_generation(self):
        """What breaches took, and the forged cassettes installed (none in sham, where nothing is), organism by
        organism, add up to the generation's sink and accepted forgeries."""
        for name in self.ARMS:
            with self.subTest(run=name):
                orgs = jsonl(GOLDEN / (name + ".organisms.jsonl"))
                for r in jsonl(GOLDEN / (name + ".jsonl")):
                    mine = [o for o in orgs if o["gen"] == r["gen"]]
                    self.assertEqual(sum(o["imm_loss"] for o in mine), r["sink"])
                    installed = sum(o["forged_installed"] for o in mine)
                    self.assertEqual(installed, 0 if name == "imm-sham" else r["forgeries_accepted"])
                    self.assertLessEqual(r["free_breaches"], r["breaches"])

    def test_the_fixed_arm_carries_one_cassette_throughout(self):
        flags = CASES["imm-fixed"]
        value = lambda flag: float(flags[flags.index(flag) + 1])
        bits = immune.required_bits(immune.budget_bits(int(value("--gens")) - 1, value("--attack-b0"),
                                                       value("--attack-double")), True)
        orgs = jsonl(GOLDEN / "imm-fixed.organisms.jsonl")
        self.assertEqual({(o["imm_scheme"], o["imm_bits"]) for o in orgs}, {("hash", bits)})
        self.assertEqual(len({o["imm_tag"] for o in orgs}), 1)               # one tag: the very same cassette


class Comparison(unittest.TestCase):
    """first_difference: what counts as the same record."""
    KEPT = [{"gen": 0, "pop": 10, "mean_acc": 0.172, "fittest_arch": {"layers": 2, "lr": 0.05698970063820635}}]

    def fresh(self, **changes):
        return [dict(self.KEPT[0], **changes)]

    def test_the_last_bit_of_a_float_may_differ_between_processors(self):
        """Seen with NumPy's AVX-512 kernels off: exp() rounds a learning rate the other way."""
        arch = {"layers": 2, "lr": 0.05698970063820637}
        self.assertIsNone(first_difference(self.fresh(fittest_arch=arch), self.KEPT))

    def test_a_float_that_really_changed_is_reported(self):
        arch = {"layers": 2, "lr": 0.05698970063820635 * (1 + 1e-6)}
        self.assertIn("fittest_arch", first_difference(self.fresh(fittest_arch=arch), self.KEPT))
        self.assertIn("mean_acc", first_difference(self.fresh(mean_acc=0.173), self.KEPT))

    def test_counts_and_names_must_match_exactly(self):
        self.assertIn("pop", first_difference(self.fresh(pop=11), self.KEPT))
        self.assertIn("fittest_arch", first_difference(self.fresh(fittest_arch={"layers": 3, "lr": 0.05698970063820635}),
                                                       self.KEPT))
        self.assertIn("pop", first_difference([{k: v for k, v in self.KEPT[0].items() if k != "pop"}], self.KEPT))

    def test_a_log_may_gain_a_field_but_not_lose_a_record(self):
        self.assertIsNone(first_difference(self.fresh(new_field=1), self.KEPT))
        self.assertIn("1 records now, 2 kept", first_difference(self.KEPT, self.KEPT * 2))


if __name__ == "__main__":
    unittest.main()
