"""The brain: its gradients, its tasks, and growing without forgetting."""
import unittest

import numpy as np

import sys
from helpers import REPO, run

sys.path.insert(0, str(REPO))
import pill                                            # noqa: E402


def loss_of(p, x, y, layers):
    return pill.softmax_xent(pill.forward(p, x, layers)[0], y)[0]


def a_trained_brain(arch, steps=200, seed=0):
    """A brain that has learned something of the one-hop task, and questions to ask it."""
    rng = np.random.default_rng(seed)
    p = pill.init_params(arch, rng, vocab=pill.HOPVOCAB, seqlen=pill.HOPLEN)
    p, _ = pill.train_online(p, arch, steps, 0.05, rng, batch=lambda n, r: pill.make_hops(n, r, 1))
    x, y = pill.make_hops(256, rng, 1)
    return p, x, y


class Gradients(unittest.TestCase):
    def test_backward_agrees_with_finite_differences_on_a_three_layer_brain(self):
        rng = np.random.default_rng(3)
        arch = {"d": 6, "mlp": 2, "layers": 3}
        p = pill.init_params(arch, rng, vocab=pill.HOPVOCAB, seqlen=pill.HOPLEN)
        x, y = pill.make_hops(4, rng, 2)
        logits, cache = pill.forward(p, x, 3)
        _, dlogits, _ = pill.softmax_xent(logits, y)
        analytic = pill.backward(p, cache, dlogits, 3)
        self.assertEqual(set(analytic), set(p))
        eps = 1e-6
        for key in sorted(p):
            flat = p[key].reshape(-1)                  # a view: writing to it moves the weight
            for i in rng.choice(flat.size, size=min(6, flat.size), replace=False):
                old = flat[i]
                flat[i] = old + eps
                up = loss_of(p, x, y, 3)
                flat[i] = old - eps
                down = loss_of(p, x, y, 3)
                flat[i] = old
                numeric = (up - down) / (2 * eps)
                got = analytic[key].reshape(-1)[i]
                self.assertLess(abs(numeric - got) / max(1.0, abs(numeric) + abs(got)), 1e-6,
                                "%s[%d]: backward gives %r, finite differences %r" % (key, i, got, numeric))

    def test_the_built_in_gradient_check_passes(self):
        worst, where = pill.gradcheck(np.random.default_rng(0))
        self.assertLess(worst, 1e-6, "worst relative error at %s" % where)


class Tasks(unittest.TestCase):
    def test_induction_has_exactly_one_right_answer(self):
        x, y = pill.make_batch(200, np.random.default_rng(1))
        for row, answer in zip(x, y):
            prefix, query = list(row[:-1]), row[-1]
            self.assertEqual(len(set(prefix)), len(prefix), "a token repeats in the prefix")
            self.assertEqual(prefix.count(query), 1)
            self.assertEqual(answer, prefix[prefix.index(query) + 1])

    def test_k_hops_means_following_the_chain_k_times(self):
        rng = np.random.default_rng(2)
        for hops in (1, 2, 3):
            x, y = pill.make_hops(200, rng, hops)
            self.assertEqual(x.shape, (200, pill.HOPLEN))
            for row, answer in zip(x, y):
                pairs = row[:2 * pill.PAIRS].reshape(pill.PAIRS, 2)
                step = {int(a): int(b) for a, b in pairs}
                self.assertEqual(len(step), pill.PAIRS, "two edges leave the same node")
                self.assertEqual(row[-2], pill.VOCAB + hops - 1, "the marker does not say how many hops")
                node = int(row[-1])
                for _ in range(hops):
                    node = step[node]                  # KeyError here: the chain ends before k hops
                self.assertEqual(node, answer)


class Growth(unittest.TestCase):
    """pill.morph: a brain can grow a layer, width or MLP units without changing one output."""
    OLD = {"d": 32, "mlp": 2, "layers": 2}

    def grown(self, new):
        p, x, y = a_trained_brain(self.OLD)
        before = pill.forward(p, x, 2, keep=False)[0]
        q = pill.morph(p, self.OLD, new, np.random.default_rng(1))
        self.assertTrue(pill.arch_ok(q, new))
        return before, pill.forward(q, x, new["layers"], keep=False)[0], q, x, y

    def test_a_new_layer_changes_no_output_at_all(self):
        before, after, *_ = self.grown(dict(self.OLD, layers=3))
        self.assertTrue(np.array_equal(before, after), "largest change %g" % np.abs(before - after).max())

    def test_new_width_changes_outputs_only_by_rounding(self):
        before, after, *_ = self.grown(dict(self.OLD, d=48))
        self.assertLess(np.abs(before - after).max(), 1e-12)

    def test_new_mlp_units_change_outputs_only_by_rounding(self):
        before, after, *_ = self.grown(dict(self.OLD, mlp=3))
        self.assertLess(np.abs(before - after).max(), 1e-12)

    def test_a_new_layer_is_not_frozen(self):
        """Its output weights get a gradient on the first step, everything behind them from the second."""
        new = dict(self.OLD, layers=3)
        _, _, q, x, y = self.grown(new)
        added = next(l for l in range(3) if not q["%d.Wo" % l].any())

        def gradient(params):
            logits, cache = pill.forward(params, x, 3)
            return pill.backward(params, cache, pill.softmax_xent(logits, y)[1], 3)

        g = gradient(q)
        self.assertGreater(np.abs(g["%d.Wo" % added]).max(), 0)
        self.assertGreater(np.abs(g["%d.W2" % added]).max(), 0)
        self.assertEqual(np.abs(g["%d.Wq" % added]).max(), 0, "nothing reaches behind a zero output yet")
        q = {k: v - 0.05 * g[k] for k, v in q.items()}
        self.assertGreater(np.abs(gradient(q)["%d.Wq" % added]).max(), 0)

    def test_shrinking_leaves_a_brain_of_exactly_the_new_shape(self):
        p, x, _ = a_trained_brain(self.OLD)
        for new in (dict(self.OLD, layers=1), dict(self.OLD, d=16), dict(self.OLD, mlp=1)):
            q = pill.morph(p, self.OLD, new, np.random.default_rng(1))
            self.assertTrue(pill.arch_ok(q, new), new)
            self.assertEqual(pill.forward(q, x, new["layers"], keep=False)[0].shape, (len(x), pill.HOPVOCAB))

    def test_a_two_layer_brain_is_not_a_one_layer_brain_with_leftovers(self):
        p, *_ = a_trained_brain(self.OLD, steps=1)
        self.assertTrue(pill.arch_ok(p, self.OLD))
        self.assertFalse(pill.arch_ok(p, dict(self.OLD, layers=1)))
        self.assertFalse(pill.arch_ok(p, dict(self.OLD, layers=3)))
        self.assertFalse(pill.arch_ok(p, dict(self.OLD, d=16)))


class Depth(unittest.TestCase):
    def test_induction_needs_the_second_layer(self):
        """The paper, section 2: two layers reach 1.00 in 800 steps; one layer can only copy an earlier token (1/7)."""
        acc = {}
        for layers in (1, 2):
            rng = np.random.default_rng(0)
            arch = {"d": 32, "mlp": 2, "layers": layers}
            p = pill.init_params(arch, rng)
            p, _ = pill.train_online(p, arch, 800, 0.05, rng)
            acc[layers] = pill.accuracy(p, arch, *pill.make_batch(512, rng))
        self.assertGreater(acc[2], 0.95)
        self.assertLess(acc[1], 0.30)


class Program(unittest.TestCase):
    """pill.py as it is started from a shell."""

    def test_the_hop_table_can_be_asked_for_in_part(self):
        done = run(REPO / "pill.py", ["--hops", "--steps", "20", "--layers", "2"])
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("k-hop induction, d=32, 20 steps from scratch", done.stdout)
        rows = [line for line in done.stdout.splitlines() if line.strip().startswith("2 ")]
        self.assertEqual(len(rows[-1].split("|")), 4, "one row for two layers: the depth, then 1, 2 and 3 hops")

    def test_a_flag_given_twice_stops_the_run(self):
        done = run(REPO / "pill.py", ["--hops", "--layers", "2", "--steps", "5", "--steps", "6"])
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("--steps", done.stderr)

    def test_a_mistyped_flag_stops_the_run(self):
        done = run(REPO / "pill.py", ["--hopps"])
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("--hopps", done.stderr)


if __name__ == "__main__":
    unittest.main()
