"""The immune system's cryptography: hash-based signatures, and what they cost."""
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


if __name__ == "__main__":
    unittest.main()
