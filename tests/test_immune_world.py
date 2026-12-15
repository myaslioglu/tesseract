"""The immune world: keys, a notary a generation, founders and births by arm."""
import copy
import dataclasses
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from helpers import REPO, jsonl

sys.path.insert(0, str(REPO))
import immune                                          # noqa: E402
import immune_world                                    # noqa: E402

TAG = "0123456789abcdef"


def genome(i):
    return {"id": "000-%04x" % i, "gen": 0, "weights": "QUJD", "arch": {"d": 32, "mlp": 2, "layers": 2, "lr": 0.05},
            "memory": [], "lineage": ["n000-root", "000-%04x" % i], "energy": 12}


def shallow_child(parent, i):          # what write_child does: lists copied, dicts shared
    child = {k: (v if not isinstance(v, list) else list(v)) for k, v in parent.items()}
    child.update(id="001-%04x" % i)
    return child


def cassette_of(g):
    return {k: g["immune"][k] for k in ("scheme", "bits", "tag")}


def recast(w, g, scheme, bits, tag=TAG):
    """Give `g` another cassette and reseal it, as an install does: its current cassette is no longer its first."""
    g["immune"].update(scheme=scheme, bits=bits, tag=tag)
    w.reseal(g)


class Case(unittest.TestCase):
    def world(self, arm="both", **kw):
        """A world of seed 1 that has begun generation 0; its ledger is in a folder removed after the test."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        params = immune_world.ImmuneParams(arm=arm, gens=kw.pop("gens", 30), K=kw.pop("K", 6), **kw)
        w = immune_world.ImmuneWorld(params, seed=1, vocab=12, kin=lambda a, b: False,
                                     ledger=Path(folder.name) / "trapdoors.jsonl")
        w.begin(0)
        return w


class Births(Case):
    def test_founders_carry_a_twelve_bit_classical_cassette(self):
        for arm in immune_world.ARMS:
            with self.subTest(arm):
                forge_rate = 0.1 if arm == "both" else None                   # None: the attack rate
                w = self.world(arm, attack_rate=0.5, forge_rate=forge_rate)
                root = genome(0)
                self.assertIs(w.found(root), root)
                kind = ("hash", 44) if arm == "fixed" else ("classical", 12)
                self.assertEqual((root["immune"]["scheme"], root["immune"]["bits"]), kind)
                self.assertEqual(cassette_of(root), w.fixed_cassette if arm == "fixed" else w.founder)
                self.assertTrue(immune.seal_holds(root, w.sealing_key))          # certified and sealed like a child
                self.assertEqual(root["immune"]["cert"]["cassette"], cassette_of(root))
                config = w.config()
                self.assertEqual((config["arm"], config["founder"], config["fixed_cassette"], config["forge_rate"]),
                                 (arm, w.founder, w.fixed_cassette, 0.5 if forge_rate is None else forge_rate))
        fields = {f.name for f in dataclasses.fields(immune_world.ImmuneParams)}
        self.assertEqual(set(config), fields | {"founder", "fixed_cassette", "root_public", "notary_height",
                                                "org_height", "seal"})
        self.assertEqual((config["root_public"], config["notary_height"], config["org_height"], config["seal"]),
                         (w.root.public.hex(), 8, immune.ORG_HEIGHT, "hmac-sha256"))
        self.assertEqual(json.loads(json.dumps(config)), config)
        with self.assertRaises(ValueError):
            immune_world.ImmuneParams(arm="horizonal")                           # an arm the world does not know

    def test_a_child_inherits_its_parents_current_cassette_where_the_arm_inherits(self):
        for arm in ("vertical", "both", "sham", "peace"):
            with self.subTest(arm):
                w = self.world(arm, bits_mu=0, scheme_mu=0)
                parent = w.found(genome(0))
                recast(w, parent, "hash", 40)
                child = w.bear(parent, shallow_child(parent, 1), 0)
                self.assertEqual(cassette_of(child), {"scheme": "hash", "bits": 40, "tag": TAG})

    def test_a_child_starts_from_the_founders_cassette_in_none_and_horizontal(self):
        for arm in ("none", "horizontal"):
            with self.subTest(arm):
                w = self.world(arm, bits_mu=0, scheme_mu=0)
                parent = w.found(genome(0))
                recast(w, parent, "hash", 40)
                child = w.bear(parent, shallow_child(parent, 1), 0)
                self.assertEqual(cassette_of(child), w.founder)

    def test_a_mutation_moves_bits_by_four_and_draws_a_new_tag(self):
        w = self.world(bits_mu=1, scheme_mu=0)
        parent = w.found(genome(0))
        children = [w.bear(parent, shallow_child(parent, i), 0) for i in range(1, 13)]
        for child in children:
            self.assertEqual(abs(child["immune"]["bits"] - parent["immune"]["bits"]), 4)
            self.assertNotEqual(child["immune"]["tag"], parent["immune"]["tag"])
            self.assertEqual(child["immune"]["scheme"], "classical")
        self.assertEqual({c["immune"]["bits"] for c in children}, {8, 16})          # both ways
        self.assertEqual(len({c["immune"]["tag"] for c in children}), len(children))   # a tag of its own each

    def test_a_mutated_scheme_is_one_of_the_other_two(self):
        w = self.world(bits_mu=0, scheme_mu=1)
        parent = w.found(genome(0))
        for scheme in immune.SCHEMES:
            with self.subTest(scheme):
                recast(w, parent, scheme, 12)
                children = [w.bear(parent, shallow_child(parent, i), 0) for i in range(1, 11)]
                self.assertEqual({c["immune"]["scheme"] for c in children}, set(immune.SCHEMES) - {scheme})
                for child in children:
                    self.assertEqual(child["immune"]["bits"], 12)
                    self.assertNotEqual(child["immune"]["tag"], TAG)

    def test_the_fixed_cassette_never_mutates(self):
        w = self.world("fixed", bits_mu=1, scheme_mu=1)
        parent = w.found(genome(0))
        for i in range(1, 11):
            child = w.bear(parent, shallow_child(parent, i), 0)
            self.assertEqual(cassette_of(child), w.fixed_cassette)
            self.assertEqual((child["immune"]["scheme"], child["immune"]["bits"]), ("hash", 44))

    def test_bits_stay_between_zero_and_sixty_four(self):
        for start, reached in ((0, {0, 4}), (64, {60, 64})):
            with self.subTest(start=start):
                w = self.world(bits_mu=1, scheme_mu=0)
                parent = w.found(genome(0))
                recast(w, parent, "hash", start)
                children = [w.bear(parent, shallow_child(parent, i), 0) for i in range(200)]
                self.assertEqual({c["immune"]["bits"] for c in children}, reached)
                for child in children:       # a step clipped back to where it began changes nothing, tag included
                    self.assertEqual(child["immune"]["tag"] == TAG, child["immune"]["bits"] == start)

    def test_siblings_never_share_an_immune_record(self):
        w = self.world(bits_mu=0, scheme_mu=0)
        parent = w.found(genome(0))
        record, before = parent["immune"], copy.deepcopy(parent["immune"])
        a = w.bear(parent, shallow_child(parent, 1), 0)
        b = w.bear(parent, shallow_child(parent, 2), 0)
        self.assertIsNot(a["immune"], b["immune"])
        self.assertIsNot(a["immune"]["cert"], b["immune"]["cert"])
        self.assertIs(parent["immune"], record)
        self.assertEqual(parent["immune"], before)
        self.assertEqual(cassette_of(a), cassette_of(b))                    # the same cassette,
        self.assertNotEqual(a["immune"]["pub"], b["immune"]["pub"])         # under keys of their own
        for g in (parent, a, b):
            self.assertTrue(immune.seal_holds(g, w.sealing_key))

    def test_a_trapdoor_follows_its_cassette_through_mutation(self):
        w = self.world(bits_mu=1, scheme_mu=0)
        parent = w.found(genome(0))
        source = parent["immune"]["tag"]
        honest = w.bear(parent, shallow_child(parent, 1), 0)
        self.assertNotIn(honest["immune"]["tag"], w.trapdoors)
        self.assertEqual(w.ledger.read_text(encoding="utf-8"), "")         # there from the start, and empty
        w.trapdoors.add(source)
        child = w.bear(parent, shallow_child(parent, 2), 0)
        tag = child["immune"]["tag"]
        self.assertNotEqual(tag, source)
        self.assertIn(tag, w.trapdoors)
        self.assertEqual(jsonl(w.ledger), [{"gen": 0, "tag": tag, "from": source}])
        grandchild = w.bear(child, shallow_child(child, 3), 0)               # and on, one more mutation down
        self.assertIn(grandchild["immune"]["tag"], w.trapdoors)
        self.assertEqual(jsonl(w.ledger)[1:], [{"gen": 0, "tag": grandchild["immune"]["tag"], "from": tag}])


class Keys(Case):
    def test_a_child_is_certified_and_sealed(self):
        w = self.world()
        parent = w.found(genome(0))
        parent["memory"] = [[[1, 2, 3], 4]]
        w.reseal(parent)
        child = w.bear(parent, shallow_child(parent, 1), 0)
        self.assertTrue(immune.seal_holds(child, w.sealing_key))
        self.assertEqual(w.sealed[child["id"]], [[[1, 2, 3], 4]])           # its memory as sealed,
        self.assertIsNot(w.sealed[child["id"]][0], child["memory"][0])     # a copy of its own
        cert = child["immune"]["cert"]
        self.assertEqual(cert["cassette"], cassette_of(child))
        self.assertEqual((cert["id"], cert["gen"], cert["pub"]), (child["id"], 0, child["immune"]["pub"]))
        kept = json.loads(json.dumps(child))                       # as world_net writes it and reads it back
        self.assertTrue(immune.seal_holds(kept, w.sealing_key))
        offer = immune.make_offer(w.keys[child["id"]], kept["immune"]["cert"], kept["immune"], "001-0002", 1, 2)
        self.assertTrue(immune.offer_valid(offer, w.registry, "001-0002", 1, 2))   # an offer the next generation
        with self.assertRaises(ValueError):                         # generation 1 has not begun: no notary yet
            w.bear(parent, shallow_child(parent, 2), 1)
        w.begin(1)
        late = w.bear(child, shallow_child(child, 3), 1)            # certified by generation 1's own notary
        self.assertEqual(late["immune"]["cert"]["gen"], 1)
        offer = immune.make_offer(w.keys[late["id"]], late["immune"]["cert"], late["immune"], "001-0002", 2, 0)
        self.assertTrue(immune.offer_valid(offer, w.registry, "001-0002", 2, 0))
        with self.assertRaises(ValueError):                         # and generation 0's is gone
            w.bear(parent, shallow_child(parent, 4), 0)

    def test_no_private_key_reaches_a_genome(self):
        w = self.world()
        drawn = []

        def keep(n, draw=w.rng.bytes):
            drawn.append(draw(n))
            return drawn[-1]

        w.rng = mock.Mock(wraps=w.rng, bytes=keep)
        parent = w.found(genome(0))
        child = w.bear(parent, shallow_child(parent, 1), 0)
        seeds = [b for b in drawn if len(b) == 32]                 # each organism's key seed, in order of birth
        self.assertEqual(len(seeds), 2)
        written = json.dumps(w.config()) + w.ledger.read_text(encoding="utf-8")
        for g, seed in zip((parent, child), seeds):
            self.assertEqual(set(g["immune"]), {"scheme", "bits", "tag", "pub", "cert", "seal"})
            bits = max(g["immune"]["bits"], immune.MIN_KEY_BITS)
            self.assertEqual(immune.MerkleKey(seed, bits, immune.ORG_HEIGHT).public.hex(), g["immune"]["pub"])
            for text in (json.dumps(g), written):
                self.assertNotIn(seed[16:].hex(), text)
                self.assertNotIn(w.sealing_key.hex(), text)

    def test_the_same_seed_gives_the_same_immune_history(self):
        histories = []
        for _ in range(2):
            w = self.world(bits_mu=0.5, scheme_mu=0.5)
            family = [w.found(genome(0))]
            w.trapdoors.add(family[0]["immune"]["tag"])
            for i in range(1, 9):
                parent = family[(i - 1) // 2]
                family.append(w.bear(parent, shallow_child(parent, i), 0))
            histories.append((family, sorted(w.trapdoors), w.ledger.read_text(encoding="utf-8"), w.config()))
        self.assertEqual(histories[0], histories[1])
        self.assertEqual(w.sealing_key, np.random.default_rng([1, 0x1AA]).bytes(32))   # the immune stream's first draw

    def test_a_notary_covers_the_busiest_generation(self):
        for K in (1, 6, 12, 40):
            for rounds in (3, 5):
                busiest = (1 + 2 * rounds) * max(10, 3 * max(3, K))
                leaves = 2 ** immune_world.notary_height(K, rounds)
                self.assertGreaterEqual(leaves, busiest, (K, rounds))
                self.assertGreaterEqual(leaves, 2 * busiest, (K, rounds))          # and a level to spare
        for gens in (1, 2, 30, 32, 100):
            self.assertGreaterEqual(2 ** immune_world.root_height(gens), gens)   # the root: a notary a generation
        w = self.world(K=4)
        notary, height = w.notary, immune_world.notary_height(4, 3)
        self.assertEqual(w.registry, {0: (notary.public, height)})
        w.begin(0)                                                   # begun again: the same notary
        self.assertIs(w.notary, notary)
        for i in range(7 * 12):                                      # (1 + 2·3) · max(10, 3·4) certificates
            immune.birth_certificate(w.notary, 0, "001-%04x" % i, bytes(18), w.founder)


class Costs(Case):
    def test_upkeep_is_whole_energy(self):
        w = self.world(upkeep=0.05)
        g = w.found(genome(0))
        self.assertEqual(w.upkeep(g), 0)                             # classical at 12: round(0.05 · 6) = round(0.3)
        recast(w, g, "hash", 40)
        cost = w.upkeep(g)
        self.assertEqual(cost, 4)                                    # round(0.05 · 82)
        self.assertIsInstance(cost, int)
        self.assertEqual(w.tallies["imm_costs"], 4)
        w.begin(0)
        self.assertEqual(w.tallies["imm_costs"], 0)


if __name__ == "__main__":
    unittest.main()
