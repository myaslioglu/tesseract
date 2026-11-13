"""The archived runs still come out of this code.

Each run below is started again with the flags of its archive and compared
with data/, record for record, over its first generations: three for the
populations, which is where the first hunts happen, four for the single
brains. Lives are the real 800 steps, so this takes a few minutes on four
cores. It runs when TESSERACT_ARCHIVE=1 is set, and in the repository's CI:

    TESSERACT_ARCHIVE=1 python3 -m unittest discover -s tests -p test_archive.py

A full run (30 generations, about 40 minutes) is the reproduction itself; see
the README, section 5.
"""
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from helpers import REPO, first_difference, jsonl, run

DATA = REPO / "data"
V1 = ["--K", "12", "--steps", "800"]
DEEP = V1 + ["--eras", "3,12,15", "--momentum", "0.9", "--arch-mu", "0.3", "--max-layers", "6"]

# name: (archived generation log, generations compared, flags)
RUNS = {
    "version 1, evolve, seed 8": ("neural/evolve-s8.jsonl", 3, V1 + ["--seed", "8"]),
    "version 1, drift, seed 7": ("neural/drift-s7.jsonl", 3, V1 + ["--seed", "7", "--control", "drift"]),
    "version 1, one brain, seed 7": ("neural/train-s7.jsonl", 4, V1 + ["--seed", "7", "--control", "train"]),
    "evolve-2, evolve, seed 8": ("evolve2/evolve-s8.jsonl", 3, DEEP + ["--seed", "8"]),
    "evolve-3, survival ranks score, seed 13":
        ("evolve3/evolve-s13.jsonl", 3, DEEP + ["--seed", "13", "--rank", "score"]),
    "evolve-3, survival ranks energy, seed 13":
        ("evolve3/evolveE-s13.jsonl", 3, DEEP + ["--seed", "13", "--rank", "energy"]),
    "evolve-3, drift, seed 14": ("evolve3/drift-s14.jsonl", 3, DEEP + ["--seed", "14", "--control", "drift"]),
    "evolve-3, one brain with 2 layers, seed 7":
        ("evolve3/train2-s7.jsonl", 4, DEEP + ["--seed", "7", "--control", "train", "--layers", "2"]),
    "evolve-3, one brain with 4 layers, seed 7":
        ("evolve3/train4-s7.jsonl", 4, DEEP + ["--seed", "7", "--control", "train", "--layers", "4"]),
}


def again(name, out):
    """Start an archived run again; its fresh generation and organism records."""
    _, gens, flags = RUNS[name]
    done = run(REPO / "world_net.py", ["--gens", gens, "--out", out] + flags)
    if done.returncode != 0:
        raise AssertionError("%s failed:\n%s" % (name, done.stderr[-2000:]))
    return jsonl(next(Path(out).glob("net_world*.jsonl"))), jsonl(next(Path(out).glob("net_organisms*.jsonl")))


@unittest.skipUnless(os.environ.get("TESSERACT_ARCHIVE"), "slow: set TESSERACT_ARCHIVE=1 to start the archived runs again")
class Archive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        with ThreadPoolExecutor(os.cpu_count() or 2) as pool:
            cls.fresh = {name: pool.submit(again, name, Path(cls.tmp.name) / str(i))
                         for i, name in enumerate(RUNS)}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_every_generation_is_reproduced(self):
        for name, (log, gens, _) in RUNS.items():
            with self.subTest(run=name):
                fresh, _ = self.fresh[name].result()
                self.assertIsNone(first_difference(fresh, jsonl(DATA / log)[:gens]))

    def test_every_organism_is_reproduced(self):
        """evolve-3 logged every organism: its parent, its energy and where that came from, whether it survived."""
        for name, (log, gens, _) in RUNS.items():
            kept = DATA / log.replace(".jsonl", ".organisms.jsonl")
            if kept.exists():
                with self.subTest(run=name):
                    _, fresh = self.fresh[name].result()
                    self.assertIsNone(first_difference(fresh, [o for o in jsonl(kept) if o["gen"] < gens]))

    def test_every_architecture_of_version_1_is_reproduced(self):
        """Version 1 kept each organism's id and architecture."""
        for name, (log, gens, _) in RUNS.items():
            kept = DATA / log.replace(".jsonl", ".arch.jsonl")
            if kept.exists():
                with self.subTest(run=name):
                    _, fresh = self.fresh[name].result()
                    shape = lambda o: (o["gen"], o["id"], o["layers"], o["d"], o["mlp"])   # noqa: E731
                    self.assertEqual(sorted(map(shape, fresh)),
                                     sorted(shape(o) for o in jsonl(kept) if o["gen"] < gens))

    def test_the_runs_compared_include_hunts(self):
        """A hunt copies a whole brain and moves energy; the comparison should cover some."""
        hunts = {name: sum(g["hunts"] for g in jsonl(DATA / log)[:gens]) for name, (log, gens, _) in RUNS.items()}
        self.assertGreaterEqual(sum(1 for n in hunts.values() if n), 4, hunts)


if __name__ == "__main__":
    unittest.main()
