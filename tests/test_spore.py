"""The spore: one file that carries its brain, trains it, and writes mutated copies of itself."""
import os
import random
import re
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

from helpers import REPO, own_folder, run

sys.path.insert(0, str(REPO))
import pill                                            # noqa: E402
import spore                                           # noqa: E402

GENOME_LINE = re.compile(r'^_G = ".*"$')


def differing_lines(a, b):
    a, b = Path(a).read_text().splitlines(), Path(b).read_text().splitlines()
    assert len(a) == len(b)
    return [(x, y) for x, y in zip(a, b) if x != y]


class Brain(unittest.TestCase):
    def test_gradients_agree_with_finite_differences(self):
        worst, where = spore.gradcheck(random.Random(7))
        self.assertLess(worst, 1e-6, "worst relative error at %s" % where)

    def test_the_spore_computes_what_the_numpy_brain_computes(self):
        """Pure Python and NumPy are two writings of one network: same outputs, same gradients."""
        rng = random.Random(3)
        p = spore.init_params(rng)
        x, y = spore.make_batch(5, rng)
        logits, cache = spore.forward(p, x)
        _, dlogits = spore.softmax_xent(logits, y)
        grads = spore.backward(p, cache, dlogits)

        pn = {k: np.array(v) for k, v in p.items()}
        xn, yn = np.array(x), np.array(y)
        logits_n, cache_n = pill.forward(pn, xn, spore.LAYERS)
        _, dlogits_n, _ = pill.softmax_xent(logits_n, yn)
        grads_n = pill.backward(pn, cache_n, dlogits_n, spore.LAYERS)

        self.assertLess(np.abs(np.array(logits) - logits_n).max(), 1e-9)
        self.assertEqual(set(grads), set(grads_n))
        for k in grads:
            self.assertLess(np.abs(np.array(grads[k]) - grads_n[k]).max(), 1e-9, k)


class Self(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = own_folder(self.tmp.name, "spore.py")
        self.adam = self.dir / "spore.py"

    def test_training_rewrites_only_its_own_genome_line(self):
        done = run(self.adam, ["--train", "3"], cwd=self.dir)
        self.assertEqual(done.returncode, 0, done.stderr)
        changed = differing_lines(self.adam, REPO / "spore.py")
        self.assertEqual(len(changed), 1)
        self.assertRegex(changed[0][0], GENOME_LINE)
        _, g = spore.read_self(self.adam)
        self.assertEqual((g["id"], g["steps"]), ("s000-root", 3))
        run(self.adam, ["--train", "2"], cwd=self.dir)
        self.assertEqual(spore.read_self(self.adam)[1]["steps"], 5, "training continues from what it saved")

    def test_children_are_this_file_with_a_mutated_genome(self):
        run(self.adam, ["--train", "1"], cwd=self.dir)
        done = run(self.adam, ["--spawn", "2", "kids"], cwd=self.dir)
        self.assertEqual(done.returncode, 0, done.stderr)
        kids = sorted((self.dir / "kids").glob("*.py"))
        self.assertEqual(len(kids), 2)
        _, parent = spore.read_self(self.adam)
        for kid in kids:
            changed = differing_lines(kid, self.adam)
            self.assertEqual(len(changed), 1)
            self.assertRegex(changed[0][0], GENOME_LINE)
            _, g = spore.read_self(kid)
            self.assertEqual((g["id"], g["gen"], g["parent"]), (kid.stem, 1, "s000-root"))
            self.assertEqual(g["lineage"], ["s000-root", kid.stem])
            self.assertEqual({k: np.shape(v) for k, v in g["params"].items()},
                             {k: np.shape(v) for k, v in parent["params"].items()})
            matrices = [k for k, v in g["params"].items() if isinstance(v[0], list)]
            self.assertTrue(any(g["params"][k] != parent["params"][k] for k in matrices),
                            "a child is a mutant, not a copy")
        who = run(kids[0], cwd=self.dir)
        self.assertIn("%s, generation 1" % kids[0].stem, who.stdout)

    def test_the_self_test_passes(self):
        """The README's first command: gradients, learning, two children, and a child read back."""
        done = run(self.adam, ["--selftest"], cwd=self.dir)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertRegex(done.stdout, r"child reads its own genome: s001-[0-9a-f]{6}, gen 1, parent s000-root")
        self.assertEqual(len(list((self.dir / "spores").glob("s001-*.py"))), 2)

    def test_a_child_never_overwrites_another_child(self):
        src, _ = spore.read_self(REPO / "spore.py")
        g = spore.newborn(random.Random(1))
        first_dir, second_dir = self.dir / "a", self.dir / "b"
        first = os.path.basename(spore.spawn(g, src, random.Random(5), str(first_dir))[0])
        second_dir.mkdir()
        (second_dir / first).write_text("# the first child\n")
        second = os.path.basename(spore.spawn(g, src, random.Random(5), str(second_dir))[0])
        self.assertNotEqual(second, first)
        self.assertEqual((second_dir / first).read_text(), "# the first child\n")
        self.assertEqual(spore.read_self(second_dir / second)[1]["id"], second[:-3])


if __name__ == "__main__":
    unittest.main()
