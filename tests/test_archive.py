"""The archived runs still come out of this code.

Each run below is started again with the flags of its archive and compared,
record for record, over its first generations: three for the populations,
which is where the first hunts happen, four for the single brains. Lives are
the real 800 steps, so this takes five to ten minutes on four cores. It runs
when TESSERACT_ARCHIVE is set, and in the repository's CI:

    TESSERACT_ARCHIVE=1 python3 -m unittest discover -s tests -p test_archive.py

A seed fixes a run on one kind of processor. The archive in data/ was made on
processors with AVX-512. Without it the linear-algebra library (OpenBLAS,
inside NumPy) uses other kernels, which round differently, and after a few
hundred SGD steps the same seed has gone another way: the single brain with
four layers, seed 7, ends its first life at 0.977 with those kernels and at
0.953 on the path below. No code can make a machine without AVX-512
reproduce the archive. So the records a run is compared with depend on the
machine:

  with AVX-512     the runs as the machine computes them, against the archive
                   in data/;
  without it       the runs on the one path every x86-64 processor of the
                   last ten years can take (PORTABLE below), against
                   tests/portable/: the records this code produced on that
                   path when they were made (tests/make_portable.py).

Either way a change to what a seed produces fails. Only the first is a
comparison with the archive; TESSERACT_ARCHIVE=portable makes the second on
any machine. The test says on stderr which one it made.

A full run (30 generations, about 40 minutes) is the reproduction itself; see
docs/EVOLVE3.md, "Reproduce".
"""
import os
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from helpers import ONE_THREAD, REPO, first_difference, jsonl, run

DATA, KEPT_PORTABLE = REPO / "data", REPO / "tests" / "portable"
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

# The path every machine can take: OpenBLAS's kernels for AVX2 with FMA, and NumPy's own loops without the
# instruction sets it would otherwise pick at run time (their names in several NumPy versions; it passes over
# the ones it does not know).
PORTABLE = {"OPENBLAS_CORETYPE": "Haswell",
            "NPY_DISABLE_CPU_FEATURES": "X86_V3 X86_V4 AVX512_ICL AVX512_SPR "
                                        "AVX2 FMA3 AVX512F AVX512CD AVX512_SKX AVX512_CLX AVX512_CNL"}
WIDE = ("SkylakeX",)     # OpenBLAS's kernels for AVX-512, as NumPy's builds name them: the archive's path


def kernels():
    """The kernels OpenBLAS picks on this machine, by its own account; None if it does not say."""
    probe = subprocess.run([sys.executable, "-c", "import numpy; numpy.ones((8, 8)) @ numpy.ones((8, 8))"],
                           capture_output=True, text=True, env=dict(os.environ, OPENBLAS_VERBOSE="2", **ONE_THREAD))
    said = [line.split(":", 1)[1].strip() for line in probe.stderr.splitlines() if line.startswith("Core:")]
    return said[0] if said else None


def again(name, out, env=None):
    """Start an archived run again; its fresh generation and organism records."""
    _, gens, flags = RUNS[name]
    done = run(REPO / "world_net.py", ["--gens", gens, "--out", out] + flags, env=env)
    if done.returncode != 0:
        raise AssertionError("%s failed:\n%s" % (name, done.stderr[-2000:]))
    return jsonl(next(Path(out).glob("net_world*.jsonl"))), jsonl(next(Path(out).glob("net_organisms*.jsonl")))


@unittest.skipUnless(os.environ.get("TESSERACT_ARCHIVE"), "slow: set TESSERACT_ARCHIVE=1 to start the archived runs again")
class Archive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        core = kernels()
        if core in WIDE and os.environ.get("TESSERACT_ARCHIVE") != "portable":
            cls.kept, env = DATA, None
            cls.which = "OpenBLAS uses its %s kernels here: the runs are compared with the archive in data/" % core
        else:
            cls.kept, env = KEPT_PORTABLE, PORTABLE
            cls.which = ("OpenBLAS would use its %s kernels here%s: the runs are made on the portable path and "
                         "compared with tests/portable/, not with the archive"
                         % (core or "unnamed", "" if core not in WIDE else ", but the portable path was asked for"))
        print("\ntest_archive: %s" % cls.which, file=sys.stderr)
        cls.tmp = tempfile.TemporaryDirectory()
        with ThreadPoolExecutor(os.cpu_count() or 2) as pool:
            cls.fresh = {name: pool.submit(again, name, Path(cls.tmp.name) / str(i), env)
                         for i, name in enumerate(RUNS)}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def same(self, fresh, kept):
        difference = first_difference(fresh, kept)
        self.assertIsNone(difference, "%s\n(%s)" % (difference, self.which))

    def test_every_generation_is_reproduced(self):
        for name, (log, gens, _) in RUNS.items():
            with self.subTest(run=name):
                fresh, _ = self.fresh[name].result()
                self.same(fresh, jsonl(self.kept / log)[:gens])

    def test_every_organism_is_reproduced(self):
        """evolve-3 logged every organism: its parent, its energy and where that came from, whether it survived."""
        for name, (log, gens, _) in RUNS.items():
            kept = self.kept / log.replace(".jsonl", ".organisms.jsonl")
            if kept.exists():
                with self.subTest(run=name):
                    _, fresh = self.fresh[name].result()
                    self.same(fresh, [o for o in jsonl(kept) if o["gen"] < gens])

    def test_every_architecture_of_version_1_is_reproduced(self):
        """Version 1 kept each organism's id and architecture. (On the portable path every organism is kept whole.)"""
        for name, (log, gens, _) in RUNS.items():
            kept = self.kept / log.replace(".jsonl", ".arch.jsonl")
            if kept.exists():
                with self.subTest(run=name):
                    _, fresh = self.fresh[name].result()
                    shape = lambda o: (o["gen"], o["id"], o["layers"], o["d"], o["mlp"])   # noqa: E731
                    self.assertEqual(sorted(map(shape, fresh)),
                                     sorted(shape(o) for o in jsonl(kept) if o["gen"] < gens), self.which)

    def test_the_runs_compared_include_hunts(self):
        """A hunt copies a whole brain and moves energy; the comparison should cover some."""
        hunts = {name: sum(g["hunts"] for g in jsonl(self.kept / log)[:gens]) for name, (log, gens, _) in RUNS.items()}
        self.assertGreaterEqual(sum(1 for n in hunts.values() if n), 4, hunts)


class TwoPaths(unittest.TestCase):
    """The records kept for the portable path are what they are said to be."""

    def test_every_run_has_its_portable_records(self):
        for name, (log, gens, _) in RUNS.items():
            with self.subTest(run=name):
                self.assertEqual([g["gen"] for g in jsonl(KEPT_PORTABLE / log)], list(range(gens)))
                organisms = jsonl(KEPT_PORTABLE / log.replace(".jsonl", ".organisms.jsonl"))
                self.assertEqual(sorted({o["gen"] for o in organisms}), list(range(gens)))

    def test_the_portable_path_is_not_the_archive_s(self):
        """Were the two sets of records the same, a machine's kernels would not matter and one set would do."""
        differ = [name for name, (log, gens, _) in RUNS.items()
                  if first_difference(jsonl(KEPT_PORTABLE / log), jsonl(DATA / log)[:gens]) is not None]
        self.assertGreaterEqual(len(differ), 3, differ)


if __name__ == "__main__":
    unittest.main()
