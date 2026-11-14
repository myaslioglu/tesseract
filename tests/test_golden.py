"""The neural world still produces, flag for flag and seed for seed, the organisms it produced in version 2.0.0
(and, for the controls and flags added since, the organisms it produced when they were added).

The records are in tests/golden/ (see tests/make_golden.py). Each run happens
in a folder of its own, with copies of pill.py and world_net.py, the way the
reproduction notes describe.
"""
import json
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from helpers import GOLDEN, first_difference, jsonl, neural_run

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
