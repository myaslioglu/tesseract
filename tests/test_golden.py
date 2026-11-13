"""The neural world still produces, flag for flag and seed for seed, the organisms it produced in version 2.0.0
(and, for the two controls added since, the organisms it produced when they were added).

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


if __name__ == "__main__":
    unittest.main()
