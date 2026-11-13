"""The expression world: one organism at a time, then the world that runs them."""
import ast
import importlib.util
import json
import random
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from helpers import REPO, jsonl, own_folder, run

sys.path.insert(0, str(REPO))
import world                                           # noqa: E402


def load(path):
    """An organism file as a module, so its own functions can be called."""
    spec = importlib.util.spec_from_file_location("organism_" + Path(path).stem.replace("-", "_"), path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Organism(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def organism(self, name="g000-root", **genes):
        return world.seed_file(self.dir / (name + ".py"), dict(world.SEED, **genes) if genes else None)

    def answers(self, path):
        return world.run_organism(path, stdin=json.dumps({"cases": world.CASES}))

    def test_the_founder_answers_five_cases_of_six(self):
        """It sums the squares of the even numbers, but only the positive ones."""
        out = self.answers(self.organism())
        self.assertEqual(out["answers"], [56, 0, 164, 0, 144, 128])
        self.assertEqual(world.score(out["answers"]), (10, 5))

    def test_a_perfect_organism_earns_the_bonus(self):
        self.assertEqual(world.score([56, 0, 164, 20, 144, 128]), (16, 6))
        self.assertEqual(world.score([None] * 6), (0, 0))

    def test_the_whitelist_refuses_whatever_could_reach_outside(self):
        organism = load(self.organism())
        for strategy in ("().__class__", "c.pop()", "__import__('os')", "open('/etc/passwd')", "eval('1')",
                         "(lambda: 1)()", "(y := 3)", "f'{c}'", "{1: 2}", "print(c)", "z + 1",
                         "c(1)", "(max if c else min)(c)"):
            with self.subTest(strategy=strategy):
                with self.assertRaises(SyntaxError):
                    organism.compile_strategy(strategy)

    def test_the_whitelist_accepts_arithmetic_and_its_nine_builtins(self):
        organism = load(self.organism())
        cases = {"sum(x*x for x in c if x%2==0)": 56, "sorted(c)[0]": 2, "max(c) if c else 0": 6,
                 "len([x for x in c if x>4])": 1, "abs(min(c))-len(c)": -1, "all(x>0 for x in c)": True,
                 "any(x>5 for x in c)": True, "sum(range(len(c)))": 3}
        for strategy, want in cases.items():
            with self.subTest(strategy=strategy):
                self.assertEqual(organism.compile_strategy(strategy)([2, 4, 6]), want)
        self.assertIsNone(organism.verify(ast.parse("c*10**9", mode="eval")),
                          "the whitelist lets this through; the memory limit is what stops it")

    @unittest.skipUnless(sys.platform.startswith("linux"), "macOS does not enforce the address-space limit")
    def test_an_organism_that_asks_for_too_much_memory_starves(self):
        """800 MB: more than the 512 MB an organism may address, less than any machine has."""
        path = self.organism(strategy="len([0]*10**8)")
        out = self.answers(path)
        self.assertEqual(out["answers"], [None] * 6)
        self.assertEqual(world.score(out["answers"]), (0, 0))
        with mock.patch.object(world, "resource", None):       # without the limit it would have answered
            self.assertEqual(self.answers(path)["answers"], [10 ** 8] * 6)

    def test_an_organism_that_runs_too_long_is_stopped(self):
        path = self.organism(strategy="sum(range(10**10))")
        with mock.patch.object(world, "TIME_LIMIT", 1):
            out = self.answers(path)
        self.assertEqual(out, {"answers": [], "error": "timeout"})

    def test_a_genome_mutated_into_nonsense_dies_instead_of_running(self):
        out = self.answers(self.organism(strategy="sum(x*x for x in c if"))
        self.assertEqual(out["answers"], [None] * 6)
        self.assertTrue(out["dead_reason"].startswith("SyntaxError"), out["dead_reason"])

    def test_reproduction_copies_the_file_and_rewrites_only_the_genome(self):
        parent = self.organism()
        nursery = self.dir / "next"
        nursery.mkdir()
        out = world.run_organism(parent, ["--reproduce", "30", str(nursery)])
        self.assertEqual(len(out["children"]), 1, "the founder's brood is 1")
        child = nursery / (out["children"][0] + ".py")
        theirs, mine = child.read_text().splitlines(), parent.read_text().splitlines()
        self.assertEqual([a for a, b in zip(theirs, mine) if a != b], [l for l in theirs if l.startswith("_G = ")])
        self.assertEqual(len(theirs), len(mine))
        g = world.read_genome(child)
        self.assertEqual((g["id"], g["gen"], g["parent"]), (child.stem, 1, "g000-root"))
        self.assertEqual(g["energy"], 15, "30 shared between the parent and one child")
        self.assertEqual(g["lineage"], ["g000-root", child.stem])

    def test_a_child_never_overwrites_another_child(self):
        """Ids are 16 random bits. Two children of one generation can draw the same one."""
        organism = load(self.organism())
        first_dir, second_dir = self.dir / "a", self.dir / "b"
        first_dir.mkdir()
        second_dir.mkdir()
        random.seed(11)
        first = organism.write_child(organism.genome(), 12, str(first_dir))
        (second_dir / (first + ".py")).write_text("# the first child\n")
        random.seed(11)                                # the same draws: the same id comes up again
        second = organism.write_child(organism.genome(), 12, str(second_dir))
        self.assertNotEqual(second, first)
        self.assertEqual((second_dir / (first + ".py")).read_text(), "# the first child\n")
        self.assertEqual(world.read_genome(second_dir / (second + ".py"))["id"], second)


class Program(unittest.TestCase):
    """world.py as it is started from a shell, in a folder of its own."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = own_folder(self.tmp.name, "world.py")

    def test_a_small_world_lives_three_generations(self):
        done = run(self.dir / "world.py", ["--gens", "3", "--K", "8", "--soup", "6"], cwd=self.dir)
        self.assertEqual(done.returncode, 0, done.stderr)
        gens = jsonl(self.dir / "world.jsonl")
        self.assertEqual([g["gen"] for g in gens], [0, 1, 2])
        self.assertEqual(gens[0]["pop"], 6, "the founder and five children")
        for before, after in zip(gens, gens[1:]):
            self.assertEqual(after["pop"], before["born"], "a child that was born is missing")
        self.assertEqual(len(jsonl(self.dir / "positions.jsonl")), sum(g["pop"] for g in gens))
        self.assertTrue((self.dir / "report.md").exists())

    def test_a_mistyped_flag_stops_the_run(self):
        done = run(self.dir / "world.py", ["--gens", "1", "--soup", "3", "--Kx", "5"], cwd=self.dir)
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("--Kx", done.stderr)
        self.assertFalse((self.dir / "world.jsonl").exists(), "the run started anyway")

    def test_a_flag_given_twice_stops_the_run(self):
        done = run(self.dir / "world.py", ["--gens", "1", "--gens", "2", "--soup", "3"], cwd=self.dir)
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("--gens", done.stderr)
        self.assertFalse((self.dir / "world.jsonl").exists(), "the run started anyway")

    def test_a_shortened_flag_stops_the_run(self):
        done = run(self.dir / "world.py", ["--gens", "1", "--soup", "3", "--ki", "2"], cwd=self.dir)
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("--ki", done.stderr)
        self.assertFalse((self.dir / "world.jsonl").exists(), "the run started anyway")


if __name__ == "__main__":
    unittest.main()
