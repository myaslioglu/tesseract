"""The immune system's cryptography: hash-based signatures, what they cost, the seal and signed offers."""
import hashlib
import hmac
import json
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
        # a budget far past the bits is still a certain break, and one far short of them no chance: nothing overflows
        self.assertEqual([immune.break_probability(2000, 0), immune.break_probability(1e308, 64),
                          immune.break_probability(float("inf"), 64), immune.break_probability(8, 2000)],
                         [1.0, 1.0, 1.0, 0.0])

    def test_required_bits_round_up_to_the_step(self):
        self.assertEqual([immune.required_bits(8, False), immune.required_bits(9, False),
                          immune.required_bits(immune.budget_bits(29, 8, 3), True),
                          immune.required_bits(40, True)], [12, 16, 44, 64])
        # at the cap however large the budget, even where 2·(b + m) is too large for a float
        self.assertEqual([immune.required_bits(1e308, False), immune.required_bits(1e308, True),
                          immune.required_bits(float("inf"), True)], [64, 64, 64])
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


TAG = "0123456789abcdef"
CASSETTE = {"scheme": "hash", "bits": 40, "tag": TAG}
SEALING_KEY = bytes(range(32, 64))
DONOR, RECIPIENT = "003-00aa", "003-00bb"


def sealed_genome():
    """A genome as world_net writes one, with an immune record, sealed under SEALING_KEY."""
    g = {"id": DONOR, "gen": 3, "energy": 12, "weights": "QUJD", "arch": {"d": 32, "mlp": 2, "layers": 2, "lr": 0.05},
         "memory": [[[1, 2, 3, 4], 5], [[6, 7, 8, 9], 10]], "lineage": ["n000-root", DONOR],
         "immune": dict(CASSETTE, pub="ab" * 21)}           # the key is in the record but not under the seal
    g["immune"]["seal"] = immune.seal(g, SEALING_KEY)
    return g


class Seal(unittest.TestCase):
    def test_the_seal_holds_on_an_untouched_genome(self):
        g = sealed_genome()
        self.assertIs(immune.seal_holds(g, SEALING_KEY), True)
        self.assertIs(immune.seal_holds(json.loads(json.dumps(g)), SEALING_KEY), True)   # written, then read back
        self.assertEqual(immune.canonical({"b": [1, (2, 3)], "a": {"y": 0.5, "x": None}}),
                         b'{"a":{"x":null,"y":0.5},"b":[1,[2,3]]}')
        state = {"weights": "QUJD", "arch": g["arch"], "memory": g["memory"], "cassette": CASSETTE}
        self.assertEqual(immune.state_digest(g), hashlib.sha256(immune.canonical(state)).digest())
        self.assertEqual(g["immune"]["seal"], hmac.new(SEALING_KEY, immune.state_digest(g), hashlib.sha256).hexdigest())

    def test_the_seal_breaks_when_any_sealed_part_changes(self):
        for part, change in (("weights", lambda g: g.update(weights="QUJE")),
                             ("arch lr", lambda g: g["arch"].update(lr=0.06)),
                             ("an exemplar appended", lambda g: g.update(memory=g["memory"] + [[[1, 2, 3, 4], 6]])),
                             ("a label changed", lambda g: g.update(memory=[g["memory"][0], [[6, 7, 8, 9], 11]])),
                             ("scheme", lambda g: g["immune"].update(scheme="classical")),
                             ("bits", lambda g: g["immune"].update(bits=44)),
                             ("tag", lambda g: g["immune"].update(tag="fedcba9876543210"))):
            with self.subTest(part):
                g = sealed_genome()
                change(g)
                self.assertIs(immune.seal_holds(g, SEALING_KEY), False)

    def test_the_seal_ignores_what_it_does_not_cover(self):
        for part, change in (("energy", lambda g: g.update(energy=3)),
                             ("lineage", lambda g: g["lineage"].append("004-00cc")),
                             ("id", lambda g: g.update(id="003-00dd"))):
            with self.subTest(part):
                g = sealed_genome()
                change(g)
                self.assertIs(immune.seal_holds(g, SEALING_KEY), True)

    def test_a_seal_under_another_key_does_not_hold(self):
        g = sealed_genome()
        self.assertIs(immune.seal_holds(g, bytes(32)), False)
        g["immune"]["seal"] = immune.seal(g, bytes(32))        # resealed by someone without the runner's key
        self.assertIs(immune.seal_holds(g, SEALING_KEY), False)


class Offers(unittest.TestCase):
    def setUp(self):
        self.root = immune.MerkleKey(bytes(32), 256, 1)
        self.notary = immune.MerkleKey(bytes(range(32)), 256, 2)
        self.notary_cert = immune.notary_certificate(self.root, 2, self.notary.public, 2)   # generation 2's notary
        self.registry = {}
        immune.register_notary(self.registry, self.notary_cert, self.root.public, 1)
        self.key = immune.MerkleKey(bytes(range(1, 33)), 40, immune.ORG_HEIGHT)   # the donor's, born in generation 2
        self.cert = immune.birth_certificate(self.notary, 2, DONOR, self.key.public, CASSETTE)

    def offer(self, key=None, cert=None, cas=CASSETTE):
        """An offer to RECIPIENT in round 1 of generation 3: by default the donor's own."""
        return immune.make_offer(key or self.key, cert or self.cert, cas, RECIPIENT, 3, 1)

    def valid(self, offer, registry=None):
        return immune.offer_valid(offer, self.registry if registry is None else registry, RECIPIENT, 3, 1)

    def signed(self, **fields):
        """The donor's offer with `fields` changed, signed again with the donor's own key."""
        body = dict({"cassette": CASSETTE, "donor": DONOR, "recipient": RECIPIENT, "gen": 3, "round": 1}, **fields)
        return dict(body, cert=self.cert, sig=self.key.sign(immune.canonical(body)).hex())

    def test_an_honest_offer_is_valid(self):
        offer = self.offer()
        self.assertEqual(list(offer), ["cassette", "donor", "recipient", "gen", "round", "cert", "sig"])
        self.assertEqual({k: v for k, v in self.cert.items() if k != "sig"},
                         {"id": DONOR, "gen": 2, "pub": self.key.public.hex(), "cassette": CASSETTE})
        self.assertIs(self.valid(offer), True)
        self.assertIs(self.valid(json.loads(json.dumps(offer))), True)    # its certificate is kept in a genome file
        body = {k: offer[k] for k in ("cassette", "donor", "recipient", "gen", "round")}
        self.assertTrue(immune.verify(self.key.public, immune.canonical(body), bytes.fromhex(offer["sig"]),
                                      40, immune.ORG_HEIGHT))
        small = immune.MerkleKey(bytes(range(2, 34)), immune.MIN_KEY_BITS, immune.ORG_HEIGHT)
        none = {"scheme": "none", "bits": 0, "tag": "fedcba9876543210"}     # no bits, so a key of MIN_KEY_BITS
        cert = immune.birth_certificate(self.notary, 2, DONOR, small.public, none)
        self.assertIs(self.valid(self.offer(small, cert, none)), True)

    def test_a_replayed_offer_is_refused(self):
        offer = self.offer()
        for field, value, context in (("recipient", "003-00cc", ("003-00cc", 3, 1)),
                                      ("round", 2, (RECIPIENT, 3, 2)), ("gen", 4, (RECIPIENT, 4, 1))):
            with self.subTest(field):
                self.assertIs(immune.offer_valid(offer, self.registry, *context), False)
                relabelled = dict(offer, **{field: value})            # made to fit, so the signature refuses it
                self.assertIs(immune.offer_valid(relabelled, self.registry, *context), False)
                self.assertIs(self.valid(relabelled), False)          # and it no longer fits where it was sent

    def test_an_offer_signed_by_another_key_is_refused(self):
        other = immune.MerkleKey(bytes(range(2, 34)), 40, immune.ORG_HEIGHT)
        self.assertIs(self.valid(self.offer(key=other)), False)
        own = immune.birth_certificate(self.notary, 2, "003-00ee", other.public, CASSETTE)
        self.assertIs(self.valid(self.offer(other, own)), True)               # with its own certificate it is valid,
        self.assertIs(self.valid(dict(self.offer(other, own), donor=DONOR)), False)   # but not in the donor's name

    def test_a_certificate_from_an_unregistered_notary_is_refused(self):
        self.assertIs(self.valid(self.offer(), registry={}), False)
        rogue = immune.MerkleKey(bytes(range(64, 96)), 256, 2)
        cert = immune.birth_certificate(rogue, 2, DONOR, self.key.public, CASSETTE)   # in generation 2's name
        self.assertIs(self.valid(self.offer(cert=cert)), False)

    def test_a_notary_certificate_not_signed_by_the_root_is_not_registered(self):
        self.assertEqual(self.notary_cert["pub"], self.notary.public.hex())
        self.assertEqual(self.registry, {2: (self.notary.public, 2)})
        rogue = immune.MerkleKey(bytes(range(64, 96)), 256, 1)
        registry = {}
        forged = immune.notary_certificate(rogue, 2, self.notary.public, 2)
        self.assertIs(immune.register_notary(registry, forged, self.root.public, 1), False)
        for field, value in (("pub", rogue.public.hex()), ("height", 3), ("gen", 4)):
            with self.subTest(field):
                tampered = dict(self.notary_cert, **{field: value})
                self.assertIs(immune.register_notary(registry, tampered, self.root.public, 1), False)
        self.assertEqual(registry, {})

    def test_a_donors_key_can_vouch_for_any_cassette(self):
        offer = self.offer(cas={"scheme": "hash", "bits": 64, "tag": "fedcba9876543210"})
        self.assertNotEqual(offer["cassette"], self.cert["cassette"])
        self.assertIs(self.valid(offer), True)

    def test_a_malformed_cassette_in_an_offer_is_refused(self):
        self.assertIs(self.valid(self.signed()), True)                      # signed again, unchanged: still valid
        for cas in ({"scheme": "rsa", "bits": 40, "tag": TAG}, {"scheme": "hash", "bits": 42, "tag": TAG},
                    {"scheme": "hash", "bits": 68, "tag": TAG}, {"scheme": "hash", "bits": "40", "tag": TAG},
                    {"scheme": "hash", "bits": 40, "tag": "xyz"}, {"scheme": "hash", "bits": 40},
                    dict(CASSETTE, code="print(1)"), None, ["hash", 40, TAG], "hash"):
            with self.subTest(cassette=cas):
                self.assertIs(self.valid(self.signed(cassette=cas)), False)
        with self.assertRaises(ValueError):                                 # a notary certifies only a cassette,
            immune.birth_certificate(self.notary, 2, DONOR, self.key.public, dict(CASSETTE, bits="40"))
        body = {"id": DONOR, "gen": 2, "pub": self.key.public.hex(), "cassette": dict(CASSETTE, bits="40")}
        cert = dict(body, sig=self.notary.sign(immune.canonical(body)).hex())     # but its word is checked anyway
        self.assertIs(self.valid(self.offer(cert=cert)), False)
        honest = self.offer()
        cert = honest["cert"]
        for broken in (None, "offer", {}, {k: v for k, v in honest.items() if k != "cert"}, dict(honest, note=1),
                       dict(honest, sig="zz"), dict(honest, sig=None), dict(honest, cert=None),
                       dict(honest, cert=dict(cert, gen=[2])), dict(honest, cert=dict(cert, pub="zz")),
                       dict(honest, cert=dict(cert, sig="zz")), dict(honest, cert=dict(cert, cassette=None))):
            with self.subTest(offer=broken):
                self.assertIs(self.valid(broken), False)


if __name__ == "__main__":
    unittest.main()
