"""The immune system's cryptography: hash-based signatures, and what they cost."""
import random
import subprocess
import sys
import unittest

from helpers import REPO

sys.path.insert(0, str(REPO))
import immune                                          # noqa: E402


class Signatures(unittest.TestCase):
    def test_a_signature_verifies_at_every_strength(self):
        for bits in (8, 12, 40, 64, 256):
            key = immune.MerkleKey(bytes(range(32)), bits, 2)
            self.assertTrue(immune.verify(key.public, b"offer", key.sign(b"offer"), bits, 2))

    def test_a_changed_message_signature_or_key_is_refused(self):
        key, other = immune.MerkleKey(bytes(32), 40, 2), immune.MerkleKey(bytes(range(32)), 40, 2)
        sig = key.sign(b"offer")
        bad = sig[:-1] + bytes([sig[-1] ^ 1])
        for args in ((key.public, b"offeR", sig), (key.public, b"offer", bad), (other.public, b"offer", sig),
                     (key.public, b"offer", sig[:5]), (b"", b"offer", sig)):
            self.assertFalse(immune.verify(*args, 40, 2))
        self.assertFalse(immune.verify(key.public, b"offer", sig, 44, 2))

    def test_a_key_signs_each_leaf_once_then_refuses(self):
        key = immune.MerkleKey(bytes(32), 12, 2)
        self.assertEqual(len({key.sign(b"x%d" % i)[:2] for i in range(4)}), 4)
        with self.assertRaises(immune.KeyExhausted):
            key.sign(b"x4")

    def test_an_attackers_copy_signs_without_using_the_owners_leaves(self):
        key = immune.MerkleKey(bytes(32), 12, 1)
        key.sign(b"a"); stolen = key.copy()
        self.assertTrue(immune.verify(key.public, b"b", stolen.sign(b"b"), 12, 1))
        key.sign(b"c")                                  # the owner's second leaf is still there

    def test_the_same_seed_makes_the_same_key(self):
        self.assertEqual(immune.MerkleKey(bytes(32), 40, 2).public, immune.MerkleKey(bytes(32), 40, 2).public)
        self.assertNotEqual(immune.MerkleKey(bytes(32), 40, 2).public, immune.MerkleKey(bytes(range(32)), 40, 2).public)

    def test_signature_length_is_the_length_of_a_real_signature(self):
        for bits in range(8, 68, 4):
            for height in (2, 4):
                self.assertEqual(len(immune.MerkleKey(bytes(32), bits, height).sign(b"m")),
                                 immune.signature_length(bits, height))

    def test_longer_keys_cost_more_and_more(self):
        L = lambda b: immune.signature_length(b, 4)
        self.assertTrue(all(L(b + 4) > L(b) for b in range(8, 64, 4)))
        self.assertGreater(L(64) - L(60), L(12) - L(8))
        self.assertEqual((L(8), L(12), L(40), L(64)), (10, 16, 82, 178))

    def test_neither_public_key_nor_signature_carries_the_secret_seed(self):
        seed = bytes(range(100, 132))
        key = immune.MerkleKey(seed, 64, 2)
        for blob in (key.public, key.sign(b"m")):
            self.assertNotIn(seed[16:24], blob)

    def test_immune_imports_only_the_standard_library(self):
        code = "import sys; sys.modules['numpy'] = None; sys.path.insert(0, %r); import immune" % str(REPO)
        done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)


class Model(unittest.TestCase):
    def test_the_budget_doubles_every_n_generations(self):
        self.assertEqual([immune.budget_bits(g, 8, 3) for g in (0, 3, 6)], [8.0, 9.0, 10.0])
        self.assertAlmostEqual(immune.budget_bits(29, 8, 3), 17.6667, places=4)

    def test_the_quantum_era_is_a_cliff_or_a_ramp(self):
        self.assertEqual([immune.quantum_share(g, 15, 0) for g in (14, 15, 29)], [0.0, 1.0, 1.0])
        self.assertEqual([round(immune.quantum_share(g, 15, 3), 4) for g in (14, 15, 16, 17, 20)],
                         [0.0, 0.3333, 0.6667, 1.0, 1.0])

    def test_effective_bits_by_era_and_scheme(self):
        e = immune.effective_bits
        self.assertEqual([e("hash", 40, False), e("hash", 40, True), e("classical", 12, False),
                          e("classical", 40, True), e("none", 64, False), e("hash", 40, False, True)],
                         [40, 20, 12, 0, 0, 0])
        with self.assertRaises(ValueError):
            e("rsa", 40, False)

    def test_break_probability_is_two_to_the_shortfall(self):
        self.assertEqual([immune.break_probability(8, 12), immune.break_probability(8, 8),
                          immune.break_probability(8, 0)], [0.0625, 1.0, 1.0])

    def test_required_bits_round_up_to_the_step(self):
        self.assertEqual([immune.required_bits(8, False), immune.required_bits(9, False),
                          immune.required_bits(immune.budget_bits(29, 8, 3), True),
                          immune.required_bits(40, True)], [12, 16, 44, 64])
        for g in range(30):
            b = immune.budget_bits(g, 8, 3)
            for q in (False, True):
                p = immune.break_probability(b, immune.effective_bits("hash", immune.required_bits(b, q), q))
                self.assertLessEqual(p, 2 ** -immune.MARGIN, (g, q))

    def test_upkeep_bytes_by_scheme(self):
        self.assertEqual([immune.sig_bytes("none", 40), immune.sig_bytes("classical", 12),
                          immune.sig_bytes("hash", 40), immune.sig_bytes("hash", 0)], [0, 6, 82, 10])
        with self.assertRaises(ValueError):
            immune.sig_bytes("rsa", 40)

    def test_a_brute_force_attack_matches_the_formula(self):
        rng = random.Random(7)
        for k in (12, 16):
            tries = 2 ** (k - 4)
            reached = {immune.digest_bits(i.to_bytes(4, "big"), k) for i in range(tries)}
            hits = sum(rng.getrandbits(k) in reached for _ in range(400))
            self.assertTrue(10 <= hits <= 39, (k, hits))     # 400 targets, p = 0.0606, three sd either side
        self.assertLess(abs(immune.break_probability(8, 12) - (1 - (1 - 2 ** -12) ** 256)), 0.005)

    def test_a_cassette_is_checked(self):
        self.assertEqual(immune.cassette("hash", 40, "0" * 16), {"scheme": "hash", "bits": 40, "tag": "0" * 16})
        self.assertEqual([immune.cassette(s, b, "0123456789abcdef")["bits"]
                          for s, b in (("none", 0), ("classical", 64))], [0, 64])
        for bad in (("rsa", 40, "0" * 16), ("hash", 42, "0" * 16), ("hash", 68, "0" * 16), ("hash", 40, "xyz"),
                    ("hash", -4, "0" * 16), ("hash", 40.0, "0" * 16), ("hash", "40", "0" * 16),
                    ("none", False, "0" * 16), ("hash", 40, "0" * 15 + "A"), ("hash", 40, None)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                immune.cassette(*bad)


if __name__ == "__main__":
    unittest.main()
