"""The immune world: keys, a notary a generation, founders and births by arm, the rounds of attack and check, and the
channel with its forger."""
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


def exemplars(n, r):
    """`n` items of the task, drawn from `r`: a sequence no organism's memory holds, and a random answer."""
    return [[[1] * 9, int(r.integers(12))] for _ in range(n)]


def strangers(*pairs):
    """A kin rule for a colony: any two of its organisms are kin, except the `pairs` named here.

    A pair names two positions in the colony's file order; the organism at position i has the id 001-000(i+1).
    """
    named = [{"001-%04x" % (i + 1) for i in pair} for pair in pairs]
    return lambda a, b: {a["id"], b["id"]} not in named


class Case(unittest.TestCase):
    def world(self, arm="both", **kw):
        """A world of seed 1, with 12 answers unless `vocab` is given, that has begun generation 0.

        No two organisms are kin unless `kin`, a rule like world_net's, says so. Its ledger is in a folder
        removed after the test.
        """
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        vocab, kin = kw.pop("vocab", 12), kw.pop("kin", lambda a, b: False)
        params = immune_world.ImmuneParams(arm=arm, gens=kw.pop("gens", 30), K=kw.pop("K", 6), **kw)
        w = immune_world.ImmuneWorld(params, seed=1, vocab=vocab, kin=kin,
                                     ledger=Path(folder.name) / "trapdoors.jsonl")
        w.begin(0)
        return w

    def colony(self, arm="vertical", **kw):
        """A world in `arm`, and five organisms its founder bore, each with 32 distinct exemplars and 20 energy.

        Unless `kw` says otherwise: one round (ruling R1), every organism attacked, the quantum era from
        generation 0, so that every classical cassette falls, no mutation at birth, and K = 1 for a small
        notary. Returns the world, the files in order, and the genomes and the energy by file.
        """
        w = self.world(arm, **dict(dict(rounds=1, attack_rate=1, quantum_gen=0, bits_mu=0, scheme_mu=0, K=1), **kw))
        founder = w.found(genome(0))
        files, gmap = [], {}
        for i in range(1, 6):
            g = w.bear(founder, shallow_child(founder, i), 0)
            g["memory"] = [[[i, j] + [0] * 7, j % 12] for j in range(32)]
            w.reseal(g)
            files.append(g["id"] + ".json")
            gmap[files[-1]] = g
        return w, files, gmap, dict.fromkeys(files, 20)

    def hold(self, w, gmap, files):
        """Give the organisms of `files` a hash cassette of 64 bits, resealed: no attack here breaks it."""
        for f in files:
            recast(w, gmap[f], "hash", 64)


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

    def test_a_trapdoor_is_inherited_with_an_unmutated_cassette(self):
        # An unmutated cassette keeps its tag, and with it its trapdoor
        w = self.world(bits_mu=0, scheme_mu=0)
        parent = w.found(genome(0))
        self.assertEqual(w.ledger.read_text(encoding="utf-8"), "")         # there from the start, and empty
        w.trapdoors.add(parent["immune"]["tag"])
        child = w.bear(parent, shallow_child(parent, 1), 0)
        grandchild = w.bear(child, shallow_child(child, 2), 0)             # and on, one more birth down
        for g in (child, grandchild):
            self.assertEqual(cassette_of(g), cassette_of(parent))          # the same design, tag and all,
            self.assertTrue(w.organism_fields(g)["imm_trapdoor"])          # so the same trapdoor
        self.assertEqual(w.trapdoors, {parent["immune"]["tag"]})
        self.assertEqual(w.ledger.read_text(encoding="utf-8"), "")         # a birth writes nothing in the ledger

        # A step that clipping takes back is no change: the tag stays, and with it the trapdoor. A real step draws a
        # new tag, and the trapdoor comes along (the user's ruling on R10): either way the child is trapdoored.
        w = self.world(bits_mu=1, scheme_mu=0)
        parent = w.found(genome(0))
        recast(w, parent, "hash", 64)
        w.trapdoors.add(TAG)
        children = [w.bear(parent, shallow_child(parent, i), 0) for i in range(1, 21)]
        self.assertEqual({c["immune"]["bits"] for c in children}, {60, 64})
        for child in children:
            self.assertEqual(child["immune"]["tag"] == TAG, child["immune"]["bits"] == 64)
            self.assertTrue(w.organism_fields(child)["imm_trapdoor"])
        self.assertEqual(w.trapdoors, {TAG} | {c["immune"]["tag"] for c in children})
        self.assertEqual(w.ledger.read_text(encoding="utf-8"), "")         # the ledger keeps forgeries only

    def test_a_trapdoor_follows_its_cassette_through_mutation(self):
        # The user's ruling on R10: a backdoor survives a change of design, so a mutant's new tag is a trapdoor too
        for bits_mu, scheme_mu in ((1, 0), (0, 1)):
            with self.subTest(bits_mu=bits_mu, scheme_mu=scheme_mu):
                w = self.world(bits_mu=bits_mu, scheme_mu=scheme_mu)
                parent = w.found(genome(0))
                source = parent["immune"]["tag"]
                w.trapdoors.add(source)
                child = w.bear(parent, shallow_child(parent, 1), 0)
                grandchild = w.bear(child, shallow_child(child, 2), 0)
                for g in (child, grandchild):
                    self.assertNotEqual(cassette_of(g), cassette_of(parent))      # a new design,
                    self.assertIn(g["immune"]["tag"], w.trapdoors)               # with the backdoor still in it
                    self.assertTrue(w.organism_fields(g)["imm_trapdoor"])
                    self.assertEqual(immune.effective_bits(g["immune"]["scheme"], g["immune"]["bits"], False,
                                                           g["immune"]["tag"] in w.trapdoors), 0.0)
                self.assertEqual(w.trapdoors, {source, child["immune"]["tag"], grandchild["immune"]["tag"]})
                self.assertEqual(w.ledger.read_text(encoding="utf-8"), "")   # the ledger keeps forgeries only

        # An honest parent's mutant is honest
        w = self.world(bits_mu=1, scheme_mu=0)
        parent = w.found(genome(0))
        child = w.bear(parent, shallow_child(parent, 1), 0)
        self.assertNotEqual(cassette_of(child), cassette_of(parent))
        self.assertEqual(w.trapdoors, set())
        self.assertFalse(w.organism_fields(child)["imm_trapdoor"])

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
        self.assertEqual(w.organism_fields(g)["imm_cost"], 4)       # the organism's own record carries it too
        w.begin(0)
        self.assertEqual(w.tallies["imm_costs"], 0)
        self.assertEqual(w.organism_fields(g)["imm_cost"], 0)


class Rounds(Case):
    def test_everyone_is_attacked_at_rate_one_and_no_one_at_rate_zero(self):
        for arm in sorted(immune_world.ATTACKED):
            with self.subTest(arm):
                w, files, gmap, energy = self.colony(arm, quantum_gen=15)
                w.rounds(0, files, gmap, energy, exemplars)
                self.assertEqual([w.organism_fields(gmap[f])["attacked"] for f in files], [1] * 5)
                self.assertEqual(w.generation_fields()["attacks"], 5)
        w, files, gmap, energy = self.colony(attack_rate=0, rounds=2)
        before = copy.deepcopy(gmap)
        w.rounds(0, files, gmap, energy, exemplars)
        self.assertEqual([w.organism_fields(gmap[f])["attacked"] for f in files], [0] * 5)
        self.assertEqual(w.generation_fields()["attacks"], 0)
        self.assertEqual((gmap, energy), (before, dict.fromkeys(files, 20)))

    def test_peace_attacks_no_one(self):
        w, files, gmap, energy = self.colony("peace", rounds=2)
        before = copy.deepcopy(gmap)
        w.rounds(0, files, gmap, energy, exemplars)
        self.assertEqual(gmap, before)                               # no memory, cassette or seal changed
        self.assertEqual(energy, dict.fromkeys(files, 20))
        fields = w.generation_fields()
        self.assertEqual([fields[k] for k in ("attacks", "breaches", "detected", "sink", "competent")], [0] * 5)
        self.assertEqual({w.organism_fields(gmap[f])["attacked"] for f in files}, {0})
        present = {gmap[f]["id"] for f in files}                     # the books are kept all the same: the founder,
        self.assertEqual((set(w.keys), set(w.sealed)), (present, present))   # no longer present, leaves nothing

    def test_a_breach_moves_energy_into_the_sink(self):
        w, files, gmap, energy = self.colony(breach_loss=0.5)
        self.hold(w, gmap, files[1:])
        w.rounds(0, files, gmap, energy, exemplars)
        self.assertEqual([energy[f] for f in files], [10, 20, 20, 20, 20])   # classical falls in the quantum era
        self.assertIs(type(energy[files[0]]), int)
        fields = w.generation_fields()
        self.assertEqual((fields["breaches"], fields["sink"], fields["free_breaches"]), (1, 10, 0))
        self.assertEqual([w.organism_fields(gmap[f])["breached"] for f in files], [1, 0, 0, 0, 0])
        self.assertEqual([w.organism_fields(gmap[f])["imm_loss"] for f in files], [10, 0, 0, 0, 0])   # what it lost

    def test_the_self_check_drops_only_the_poison(self):
        w, files, gmap, energy = self.colony()
        self.hold(w, gmap, files[1:])
        old = copy.deepcopy([gmap[f]["memory"] for f in files])
        w.rounds(0, files, gmap, energy, exemplars)
        g = gmap[files[0]]
        self.assertEqual(g["memory"], old[0][2:])                    # the two oldest gave way, and the poison is gone
        self.assertEqual([gmap[f]["memory"] for f in files[1:]], old[1:])
        self.assertEqual((w.generation_fields()["detected"], w.organism_fields(g)["detected"]), (1, 1))
        self.assertTrue(immune.seal_holds(g, w.sealing_key))         # resealed as it now is
        self.assertEqual(w.sealed[g["id"]], old[0][2:])

        # The poison itself, seen with the self-check blinded: in a world of three answers, three poisoned exemplars.
        blind, files, gmap, energy = self.colony(vocab=3, breach_poison=3)
        drawn = []

        def task(n, r):                                              # NumPy values, as a careless caller might give
            self.assertIs(r, blind.rng)                              # drawn on the immune stream, and no other
            drawn.extend([[1] * 9, int(r.integers(3))] for _ in range(n))
            return [[np.array(seq), np.int64(y)] for seq, y in drawn[-n:]]

        with mock.patch.object(immune_world, "seal_holds", return_value=True):
            blind.rounds(0, files, gmap, energy, task)
        self.assertEqual([gmap[f]["memory"][:29] for f in files], [m[3:] for m in old])   # the three oldest gave way
        brought = [x for f in files for x in gmap[f]["memory"][29:]]
        self.assertEqual(json.loads(json.dumps(brought)), brought)  # plain JSON,
        self.assertEqual([seq for seq, _ in brought], [seq for seq, _ in drawn])   # every sequence as drawn,
        self.assertTrue(all(y in range(3) for _, y in brought))     # every answer one of the world's,
        self.assertEqual({(y - y0) % 3 for (_, y), (_, y0) in zip(brought, drawn)}, {1, 2})   # wrong, at random

        # A poisoned exemplar that is the very twin of one the organism holds: its own copy stays, both twins go.
        w, files, gmap, energy = self.colony(vocab=2)                # two answers: the wrong one is known in advance
        self.hold(w, gmap, files[1:])
        g = gmap[files[0]]
        g["memory"][10] = [[1] * 9, 1]
        w.reseal(g)
        old = copy.deepcopy(g["memory"])
        w.rounds(0, files, gmap, energy, lambda n, r: [[[1] * 9, 0] for _ in range(n)])
        self.assertEqual(g["memory"], old[2:])

    def test_a_breach_on_an_empty_memory_is_still_detected(self):
        w, files, gmap, energy = self.colony()
        self.hold(w, gmap, files[1:])
        g = gmap[files[0]]
        g["memory"] = []                                             # as in all of generation 0
        w.reseal(g)
        w.rounds(0, files, gmap, energy, exemplars)
        fields = w.organism_fields(g)
        self.assertEqual((fields["breached"], fields["detected"]), (1, 1))   # the poison alone gave it away
        self.assertEqual(g["memory"], [])
        self.assertTrue(immune.seal_holds(g, w.sealing_key))

    def test_a_resister_is_attacked_and_untouched(self):
        for arm in sorted(immune_world.ATTACKED):
            with self.subTest(arm):
                w, files, gmap, energy = self.colony(arm, rounds=2)
                self.hold(w, gmap, files[:1])                        # the others fall (in `fixed` they hold too)
                before = copy.deepcopy(gmap[files[0]])
                with mock.patch.object(w, "_offer_step") as channel:
                    w.rounds(0, files, gmap, energy, exemplars)
                self.assertEqual(gmap[files[0]], before)             # memory, cassette and seal as they were
                self.assertEqual(energy[files[0]], 20)
                fields = w.organism_fields(gmap[files[0]])
                self.assertEqual((fields["attacked"], fields["breached"], fields["detected"]), (2, 0, 0))
                # a resister of each round, and the channel, where it is open, is told so after the self-check
                expected = [(0, rnd, files[:1], files, gmap, energy) for rnd in range(2)]
                self.assertEqual([c.args for c in channel.call_args_list],
                                 expected if arm in immune_world.CHANNEL else [])

    def test_energy_at_or_below_zero_loses_nothing_to_a_breach(self):
        w, files, gmap, energy = self.colony(breach_loss=0.5)
        energy.update({files[0]: 0, files[1]: -3, files[2]: 1})   # and 1, whose half rounds to nothing (to even)
        self.hold(w, gmap, files[3:])
        w.rounds(0, files, gmap, energy, exemplars)
        self.assertEqual([energy[f] for f in files], [0, -3, 1, 20, 20])
        fields = w.generation_fields()
        self.assertEqual((fields["breaches"], fields["sink"]), (3, 0))
        self.assertEqual(fields["free_breaches"], 3)                 # breaches that took nothing are counted apart
        self.assertEqual([w.organism_fields(gmap[f])["imm_loss"] for f in files], [0] * 5)

    def test_a_breach_makes_an_organism_competent(self):
        w, files, gmap, energy = self.colony("both", rounds=2)
        self.hold(w, gmap, files[:1])                                # a resister: never competent
        ids = [gmap[f]["id"] for f in files]
        seen = []

        def channel(gen, rnd, resisters, files, gmap, energy):      # every competent organism takes a cassette
            seen.append([i for i in ids if w.competent[i]])
            w.competent.update(dict.fromkeys(ids, False))

        with mock.patch.object(w, "_offer_step", side_effect=channel):
            w.rounds(0, files, gmap, energy, exemplars)
        self.assertEqual(seen, [ids[1:], ids[1:]])                   # breached, competent; satisfied; competent again
        self.assertEqual(w.generation_fields()["competent"], 4)      # organisms, not occasions

    def test_no_poison_survives_the_rounds(self):
        for arm in immune_world.ARMS:
            with self.subTest(arm):
                w, files, gmap, energy = self.colony(arm, rounds=2)
                w.rounds(0, files, gmap, energy, exemplars)
                for g in gmap.values():
                    self.assertTrue(immune.seal_holds(g, w.sealing_key))
                    self.assertNotIn([1] * 9, [seq for seq, _ in g["memory"]])
                    self.assertEqual(w.sealed[g["id"]], g["memory"])

        # Not even through a revert, whose new key and certificate come with a seal of its own.
        w, files, gmap, energy = self.colony("both", rounds=3)
        g, h = gmap[files[0]], gmap[files[1]]
        recast(w, g, "classical", 16, "00000000000000aa")            # born with a cassette not the founder's
        birth, old, pubs = cassette_of(g), copy.deepcopy(g["memory"]), {}
        forged = immune.cassette("hash", 24, TAG)                    # what an accepted forgery brings: a trapdoor
        w.trapdoors.add(TAG)

        def channel(gen, rnd, resisters, files, gmap, energy):      # g installs it in round 0, h in round 2, the last
            taker = {0: g, 2: h}.get(rnd)
            if taker:
                w._issue(taker, forged, gen)
                w.installed[taker["id"]] = True
                pubs[taker["id"]] = taker["immune"]["pub"]

        with mock.patch.object(w, "_offer_step", side_effect=channel) as step:
            w.rounds(0, files, gmap, energy, exemplars)
        self.assertEqual([c.args[1] for c in step.call_args_list], [0, 1, 2])
        self.assertEqual(cassette_of(g), birth)                      # breached in round 1, g went back,
        self.assertNotEqual(g["immune"]["pub"], pubs[g["id"]])       # under a new key the runner holds,
        self.assertEqual(w.keys[g["id"]].public.hex(), g["immune"]["pub"])
        self.assertEqual(g["immune"]["cert"]["cassette"], birth)     # certified anew,
        self.assertEqual(g["memory"], old[2:])                       # its poison dropped first, so none is sealed in
        self.assertEqual(cassette_of(h), forged)                     # h's install stands: no attack came after it
        for x in gmap.values():
            self.assertTrue(immune.seal_holds(x, w.sealing_key))
            self.assertNotIn([1] * 9, [seq for seq, _ in x["memory"]])
        fields = w.generation_fields()
        self.assertEqual(fields["reverts"], 1)                       # once: in round 2 g held its birth cassette
        self.assertEqual((fields["mean_bits"], fields["scheme_hist"], fields["trapdoored"]),   # and the record shows
                         (15.2, {"none": 0, "classical": 4, "hash": 1}, 1))   # the cassettes the last round left

    def test_the_counts_add_up(self):
        w, files, gmap, energy = self.colony(rounds=3, attack_rate=0.5, quantum_ramp=3)
        w.begin(1)                                                   # generation 1: b = 8⅓; 2 attacks in 3 quantum
        kinds = [("none", 0), ("classical", 12), ("hash", 16), ("hash", 64), ("hash", 64)]
        for i, (f, (scheme, bits)) in enumerate(zip(files, kinds)):
            recast(w, gmap[f], scheme, bits, "%016x" % i)
        w.trapdoors.add(gmap[files[4]]["immune"]["tag"])             # the last one's 64 bits count for nothing
        with mock.patch.object(immune_world, "effective_bits", wraps=immune.effective_bits) as strength:
            w.rounds(1, files, gmap, energy, exemplars)
        for f in files:
            w.upkeep(gmap[f])
        fields, orgs = w.generation_fields(), [w.organism_fields(gmap[f]) for f in files]
        total = lambda key: sum(o[key] for o in orgs)                # noqa: E731
        self.assertEqual(fields["attacks"], total("attacked"))
        self.assertEqual(len(strength.call_args_list), fields["attacks"])             # each attack reads the cassette,
        self.assertEqual({c.args[2] for c in strength.call_args_list}, {False, True})  # quantum or not, by the share
        self.assertEqual(fields["breaches"], total("breached"))
        self.assertEqual((fields["detected"], total("detected")), (fields["breaches"], fields["breaches"]))
        self.assertTrue(0 < fields["breaches"] < fields["attacks"] < 15)   # a mix: not all attacked, not all fell
        self.assertGreater(orgs[4]["attacked"], 0)
        self.assertEqual((orgs[3]["breached"], orgs[4]["breached"]), (0, orgs[4]["attacked"]))  # honest 64 bits hold

        def after(e, k):                                             # k breaches, each taking round(λ · max(e, 0))
            for _ in range(k):
                e -= round(0.2 * max(e, 0))
            return e

        self.assertEqual([energy[f] for f in files], [after(20, o["breached"]) for o in orgs])
        self.assertEqual(fields["sink"], sum(20 - energy[f] for f in files))
        self.assertEqual([o["imm_loss"] for o in orgs], [20 - energy[f] for f in files])   # each one's share of it
        self.assertEqual(fields["sink"], total("imm_loss"))
        self.assertEqual(fields["free_breaches"], 0)                 # from 20, a breach takes 4, then 3, then 3
        self.assertEqual([o["imm_cost"] for o in orgs], [0, 0, 1, 9, 9])    # upkeep: round(0.05 · sig_bytes)
        self.assertEqual(fields["imm_costs"], total("imm_cost"))
        self.assertEqual([o["imm_trapdoor"] for o in orgs], [False] * 4 + [True])
        self.assertEqual((fields["mean_bits"], fields["scheme_hist"], fields["trapdoored"]),
                         (31.2, {"none": 1, "classical": 1, "hash": 3}, 1))
        self.assertEqual((fields["b"], fields["quantum_share"]), (8.3333, 2 / 3))
        self.assertEqual(list(orgs[0]), ["imm_scheme", "imm_bits", "imm_tag", "imm_trapdoor", "attacked", "breached",
                                         "detected", "offered", "received", "installed", "forged_in",
                                         "forged_installed", "imm_cost", "imm_loss"])
        self.assertEqual(list(fields), ["b", "quantum_share", "attacks", "breaches", "free_breaches", "detected",
                                        "offers", "starved", "competent", "accepted", "installs", "reverts",
                                        "forgeries", "forgeries_accepted", "sink", "imm_costs", "mean_bits",
                                        "scheme_hist", "trapdoored"])
        self.assertEqual(json.loads(json.dumps([fields, orgs])), [fields, orgs])
        w.begin(1)                                                   # begun again: every count starts from zero
        self.assertEqual({k: v for k, v in w.generation_fields().items() if k not in ("b", "quantum_share")},
                         dict(dict.fromkeys(list(fields)[2:16], 0), mean_bits=None,
                              scheme_hist={"none": 0, "classical": 0, "hash": 0}, trapdoored=0))
        self.assertEqual([list(w.organism_fields(gmap[f]).values())[4:] for f in files], [[0] * 10] * 5)


class Channel(Case):
    """The offer step (spec §4.4–4.5), in a colony where every organism is attacked and classical cassettes fall."""

    def offers_made(self):
        """Every offer the world makes from now on, honest or forged, as it was made: a list that grows."""
        made = []

        def make(*args):
            made.append(immune.make_offer(*args))
            return made[-1]

        patcher = mock.patch.object(immune_world, "make_offer", side_effect=make)
        patcher.start()
        self.addCleanup(patcher.stop)
        return made

    def walk_backwards(self, w):
        """Make `w` walk every inbox from the last offer sent to the first; returns the mock asked for each order."""
        order = mock.Mock(side_effect=lambda n: np.arange(n)[::-1])
        w.rng = mock.Mock(wraps=w.rng, permutation=order)
        return order

    def test_a_resister_offers_its_cassette_to_a_non_kin_organism(self):
        # 0 to 3 are all kin, 0 and 1 among them; 4 is a stranger to each of them
        w, files, gmap, energy = self.colony("both", rounds=3, forge_rate=0,
                                             kin=strangers((0, 4), (1, 4), (2, 4), (3, 4)))
        self.hold(w, gmap, files)                                    # every organism resists every attack, and offers
        made, drawn = self.offers_made(), []

        def integers(n, draw=w.rng.integers):                       # the immune stream's draws of an index
            drawn.append((n, int(draw(n))))
            return drawn[-1][1]

        w.rng = mock.Mock(wraps=w.rng, integers=integers)
        w.rounds(0, files, gmap, energy, exemplars)
        ids = [gmap[f]["id"] for f in files]
        org = {gmap[f]["id"]: gmap[f] for f in files}
        self.assertEqual([(o["donor"], o["round"]) for o in made], [(i, r) for r in range(3) for i in ids])
        self.assertEqual([o["recipient"] for o in made if o["donor"] != ids[4]], [ids[4]] * 12)   # never to kin
        self.assertEqual([n for n, _ in drawn], [1, 1, 1, 1, 4] * 3)                # drawn among the strangers,
        self.assertEqual([o["recipient"] for o in made if o["donor"] == ids[4]],     # in file order
                         [ids[i] for n, i in drawn if n == 4])
        for o in made:                                               # its own cassette, under its own certificate
            donor = org[o["donor"]]
            self.assertEqual((o["cassette"], o["cert"]), (cassette_of(donor), donor["immune"]["cert"]))
            self.assertTrue(immune.offer_valid(o, w.registry, o["recipient"], 0, o["round"]))
        orgs = [w.organism_fields(gmap[f]) for f in files]
        self.assertEqual([(o["offered"], o["imm_cost"]) for o in orgs], [(3, 3)] * 5)
        self.assertEqual((orgs[4]["received"], sum(o["received"] for o in orgs)), (12, 15))
        self.assertEqual(energy, dict.fromkeys(files, 17))           # the donor pays 1 an offer
        fields = w.generation_fields()
        self.assertEqual([fields[k] for k in ("offers", "starved", "imm_costs", "accepted")], [15, 0, 15, 0])

    def test_with_only_kin_around_an_offer_is_starved_and_free(self):
        w, files, gmap, energy = self.colony("both", rounds=3, kin=lambda a, b: True)
        self.hold(w, gmap, files)                                    # five resisters a round, and all of them kin
        w.rounds(0, files, gmap, energy, exemplars)
        fields = w.generation_fields()
        self.assertEqual([fields[k] for k in ("offers", "starved", "imm_costs")], [0, 15, 0])
        self.assertEqual(energy, dict.fromkeys(files, 20))
        self.assertEqual({(o["offered"], o["received"], o["imm_cost"]) for o in map(w.organism_fields, gmap.values())},
                         {(0, 0, 0)})

        # Alone, a resister has no one to offer to, and the forger no one to impersonate: nothing fails, no one pays.
        for held in (True, False):
            with self.subTest(held=held):
                w, files, gmap, energy = self.colony("both", rounds=2, forge_rate=1, breach_loss=0)
                lone = files[:1]
                if held:
                    self.hold(w, gmap, lone)
                w.rounds(0, lone, {lone[0]: gmap[lone[0]]}, energy, exemplars)
                fields = w.generation_fields()
                self.assertEqual([fields[k] for k in ("starved", "offers", "forgeries", "competent")],
                                 [2, 0, 0, 0] if held else [0, 0, 0, 1])
                self.assertEqual((energy[lone[0]], w.ledger.read_text(encoding="utf-8")), (20, ""))

    def test_a_competent_organism_installs_the_first_valid_offer_with_another_tag(self):
        # 0 and 2 can only offer to 3, and 1 only to 4; 3 and 4, classical in the quantum era, fall and are competent
        w, files, gmap, energy = self.colony("both", forge_rate=0, kin=strangers((0, 3), (2, 3), (1, 4)))
        recast(w, gmap[files[0]], "hash", 64, "%016x" % 1)
        recast(w, gmap[files[1]], "hash", 64, "%016x" % 2)
        recast(w, gmap[files[2]], "hash", 64, w.founder["tag"])      # under the tag 3 and 4 were born with
        donors = [cassette_of(gmap[f]) for f in files[:3]]
        order = self.walk_backwards(w)                               # so that 3 meets 2's offer, its own tag, first
        w.rounds(0, files, gmap, energy, exemplars)
        self.assertEqual([c.args for c in order.call_args_list], [(2,), (1,)])    # one walk for each competent inbox
        self.assertEqual([cassette_of(gmap[f]) for f in files[3:]], donors[:2])   # 3 passed it over and took 0's
        fields = w.generation_fields()
        self.assertEqual([fields[k] for k in ("accepted", "installs", "forgeries", "forgeries_accepted")],
                         [2, 2, 0, 0])
        orgs = [w.organism_fields(gmap[f]) for f in files]
        self.assertEqual([(o["received"], o["installed"]) for o in orgs], [(0, 0)] * 3 + [(2, 1), (1, 1)])
        for g in (gmap[f] for f in files[3:]):
            self.assertEqual(g["immune"]["cert"]["cassette"], cassette_of(g))           # certified anew,
            self.assertTrue(immune.seal_holds(g, w.sealing_key))                       # sealed,
            self.assertEqual((w.installed[g["id"]], w.competent[g["id"]]), (True, False))   # and closed

    def test_an_organism_that_is_not_competent_ignores_offers(self):
        # 0 and 1 hold, and can only offer to 4, and 4 only to them. 4 falls in round 0 and takes one; then it holds
        w, files, gmap, energy = self.colony("both", rounds=2, forge_rate=0, breach_loss=0,
                                             kin=strangers((0, 4), (1, 4)))
        recast(w, gmap[files[0]], "hash", 64, "%016x" % 1)
        recast(w, gmap[files[1]], "hash", 64, "%016x" % 2)
        donors = [cassette_of(gmap[f]) for f in files[:2]]
        w.rounds(0, files, gmap, energy, exemplars)
        # In round 1, holding, 4 was not competent: it ignored both offers it got again, and 0 or 1, never
        # competent, ignored the one it sent.
        orgs = [w.organism_fields(gmap[f]) for f in files]
        self.assertIn(cassette_of(gmap[files[4]]), donors)
        self.assertEqual([o["installed"] for o in orgs], [0, 0, 0, 0, 1])
        self.assertEqual((orgs[4]["received"], orgs[4]["offered"], orgs[0]["received"] + orgs[1]["received"]),
                         (4, 1, 1))
        self.assertEqual([cassette_of(gmap[f]) for f in files[:2]], donors)
        self.assertEqual([energy[f] for f in files], [18, 18, 20, 20, 10])  # 1 an offer, and 9 for 4's install
        self.assertEqual(w.generation_fields()["accepted"], 1)

    def test_a_failed_forgery_walked_first_does_not_stop_the_walk(self):
        # 0 to 3 hold hash 64, and 0 can only offer to 4, which falls. The forger writes to 4 in the name of one of
        # 0 to 3, whose keys it cannot break. 4's walk meets the forgery first, passes it over, and takes 0's offer.
        w, files, gmap, energy = self.colony("both", forge_rate=1, kin=strangers((0, 4)))
        self.hold(w, gmap, files[:4])
        g, donor = gmap[files[4]], cassette_of(gmap[files[0]])
        order = self.walk_backwards(w)                               # the forgery, sent last, is walked first
        with mock.patch.object(immune_world, "offer_valid", wraps=immune.offer_valid) as valid:
            w.rounds(0, files, gmap, energy, exemplars)
        self.assertEqual([c.args for c in order.call_args_list], [(2,)])    # one inbox walked: 4's, of two offers
        forged = jsonl(w.ledger)
        self.assertEqual([(c.args[0]["cassette"]["tag"], c.args[0]["donor"]) for c in valid.call_args_list],
                         [(forged[0]["tag"], forged[0]["impersonated"]),     # the forgery first, refused,
                          (donor["tag"], gmap[files[0]]["id"])])             # then 0's offer, taken
        self.assertEqual(cassette_of(g), donor)
        fields = w.generation_fields()
        self.assertEqual([fields[k] for k in ("offers", "forgeries", "accepted", "forgeries_accepted", "installs")],
                         [1, 1, 1, 0, 1])
        self.assertEqual([(line["broke"], line["accepted"]) for line in jsonl(w.ledger)], [(False, False)])
        self.assertEqual([w.organism_fields(g)[k] for k in ("received", "installed", "forged_installed")], [2, 1, 0])

    def test_mail_to_an_organism_that_is_not_competent_is_never_walked(self):
        # Everyone holds, so no one is competent and the forger writes to no one. 0 and 4 offer to each other, each a
        # valid offer under a tag the other does not hold: open to a cassette, either would take the other's.
        w, files, gmap, energy = self.colony("both", rounds=2, forge_rate=1, kin=strangers((0, 4)))
        self.hold(w, gmap, files)
        recast(w, gmap[files[0]], "hash", 64, "%016x" % 1)
        recast(w, gmap[files[4]], "hash", 64, "%016x" % 2)
        before = [cassette_of(gmap[f]) for f in files]
        order = self.walk_backwards(w)
        with mock.patch.object(immune_world, "offer_valid", wraps=immune.offer_valid) as valid:
            w.rounds(0, files, gmap, energy, exemplars)
        self.assertEqual((order.call_args_list, valid.call_args_list), ([], []))   # no inbox walked, no offer read
        fields = w.generation_fields()
        self.assertEqual([fields[k] for k in ("offers", "starved", "forgeries", "accepted", "installs")],
                         [4, 6, 0, 0, 0])
        self.assertEqual([w.organism_fields(gmap[f])["received"] for f in files], [2, 0, 0, 0, 2])   # mail all the same
        self.assertEqual([cassette_of(gmap[f]) for f in files], before)        # nothing taken,
        self.assertEqual([energy[f] for f in files], [18, 20, 20, 20, 18])     # nothing paid but the offers
        self.assertEqual(w.ledger.read_text(encoding="utf-8"), "")

    def test_at_most_one_install_per_round(self):
        # 0 to 3 hold, each under a tag of its own, and can only offer to 4: four valid offers
        w, files, gmap, energy = self.colony("both", forge_rate=0, kin=strangers(*((i, 4) for i in range(4))))
        for i, f in enumerate(files[:4]):
            recast(w, gmap[f], "hash", 64, "%016x" % (i + 1))
        donors = [cassette_of(gmap[f]) for f in files[:4]]
        order = self.walk_backwards(w)
        w.rounds(0, files, gmap, energy, exemplars)
        self.assertEqual([c.args for c in order.call_args_list], [(4,)])
        self.assertEqual(cassette_of(gmap[files[4]]), donors[3])         # the first in the order drawn: the last sent
        fields = w.generation_fields()
        self.assertEqual([fields[k] for k in ("offers", "accepted", "installs")], [4, 1, 1])
        self.assertEqual([w.organism_fields(gmap[f])["installed"] for f in files], [0, 0, 0, 0, 1])

    def test_an_install_costs_one_lifes_upkeep_and_brings_a_new_key(self):
        # c_r: c_u · 178 bytes of hash 64, rounded up and at least 1; the donor pays c_d, whatever it is
        for upkeep, offer_cost, cost in ((0.05, 1, 9), (0.03, 2, 6), (0, 3, 1)):
            with self.subTest(upkeep=upkeep):
                # 0 holds, and can only offer to 1, which falls; with λ = 0 the fall itself costs nothing
                w, files, gmap, energy = self.colony("both", forge_rate=0, breach_loss=0, upkeep=upkeep,
                                                     offer_cost=offer_cost, kin=strangers((0, 1)))
                gmap[files[0]]["weights"] = "RE9OT1I="                       # a brain of the donor's own
                recast(w, gmap[files[0]], "hash", 64)
                g = gmap[files[1]]
                record, before, old = g["immune"], copy.deepcopy(g["immune"]), copy.deepcopy(g["memory"])
                w.rounds(0, files, gmap, energy, exemplars)
                self.assertEqual([energy[f] for f in files], [20 - offer_cost, 20 - cost, 20, 20, 20])
                self.assertIs(type(energy[files[1]]), int)
                self.assertEqual((w.organism_fields(g)["imm_cost"], w.generation_fields()["imm_costs"]),
                                 (cost, cost + offer_cost))
                self.assertEqual(cassette_of(g), cassette_of(gmap[files[0]]))
                self.assertNotEqual(g["immune"]["pub"], before["pub"])                         # a new key,
                key = w.keys[g["id"]]
                self.assertEqual((key.public.hex(), key.bits), (g["immune"]["pub"], 64))       # of the new bits,
                cert = g["immune"]["cert"]
                self.assertEqual((cert["id"], cert["gen"], cert["pub"], cert["cassette"]),
                                 (g["id"], 0, g["immune"]["pub"], cassette_of(g)))             # certified,
                self.assertTrue(immune.seal_holds(g, w.sealing_key))                           # and sealed
                # A new record: the old one is as it was, but for the seal the self-check renewed before the install.
                self.assertIsNot(g["immune"], record)
                self.assertEqual(dict(record, seal=None), dict(before, seal=None))
                # Nothing but the cassette moved: memory lost only what the poison displaced, and the brain stayed.
                self.assertEqual((g["memory"], w.sealed[g["id"]], g["weights"]), (old[2:], old[2:], "QUJD"))

    def test_a_failed_forgery_is_refused(self):
        # 0, classical, falls every round; the rest hold hash 64 and are all its kin: only the forger writes to it
        w, files, gmap, energy = self.colony("both", rounds=3, forge_rate=1, kin=lambda a, b: True)
        self.hold(w, gmap, files[1:])
        g, born = gmap[files[0]], cassette_of(gmap[files[0]])
        made = self.offers_made()
        w.rounds(0, files, gmap, energy, exemplars)
        fields = w.generation_fields()
        self.assertEqual([fields[k] for k in ("forgeries", "forgeries_accepted", "accepted", "installs")],
                         [3, 0, 0, 0])
        self.assertEqual([w.organism_fields(g)[k] for k in ("forged_in", "received", "installed", "forged_installed")],
                         [3, 3, 0, 0])
        self.assertEqual((cassette_of(g), fields["trapdoored"]), (born, 0))   # no installed tag is a trapdoor
        members = {gmap[f]["id"]: gmap[f] for f in files[1:]}
        self.assertEqual([o["round"] for o in made], [0, 1, 2])
        for o in made:                         # a lure in a member's name, in good form, failed by its signature alone
            m = members[o["donor"]]
            self.assertEqual((o["recipient"], o["cert"]), (g["id"], m["immune"]["cert"]))
            self.assertEqual((o["cassette"]["scheme"], o["cassette"]["bits"]), ("hash", 24))   # 2·(8 + 4)
            self.assertFalse(immune.offer_valid(o, w.registry, g["id"], 0, o["round"]))
            stolen = immune.make_offer(w.keys[m["id"]].copy(), o["cert"], o["cassette"], g["id"], 0, o["round"])
            self.assertTrue(immune.offer_valid(stolen, w.registry, g["id"], 0, o["round"]))
            self.assertEqual(len(o["sig"]), len(stolen["sig"]))     # a throwaway key of the member's strength
        self.assertEqual(jsonl(w.ledger), [{"gen": 0, "round": o["round"], "tag": o["cassette"]["tag"],
                                            "recipient": g["id"], "impersonated": o["donor"],
                                            "impersonated_scheme": "hash", "impersonated_bits": 64,
                                            "impersonated_trapdoored": False,
                                            "broke": False, "accepted": False} for o in made])
        self.assertEqual({o["cassette"]["tag"] for o in made}, w.trapdoors)

        # Before the quantum era a classical cassette of 64 bits holds the forger off as well; its lure is b + m bits.
        w, files, gmap, energy = self.colony("both", quantum_gen=15, forge_rate=1, kin=lambda a, b: True)
        recast(w, gmap[files[0]], "none", 0)                         # no bits: it falls to every attack
        for f in files[1:]:
            recast(w, gmap[f], "classical", 64)
        made = self.offers_made()
        w.rounds(0, files, gmap, energy, exemplars)
        self.assertEqual([(o["cassette"]["scheme"], o["cassette"]["bits"]) for o in made], [("hash", 12)])
        fields = w.generation_fields()
        self.assertEqual([fields[k] for k in ("forgeries", "forgeries_accepted")], [1, 0])

    def test_an_accepted_forgery_is_trapdoored_and_breaks_at_the_next_attack(self):
        # every member is classical in the quantum era: whoever the forger impersonates, it holds the key
        w, files, gmap, energy = self.colony("both", rounds=2, forge_rate=1)
        born = dict(w.keys)                                          # the keys the organisms were born with
        w.rounds(0, files, gmap, energy, exemplars)
        fields = w.generation_fields()
        self.assertEqual([fields[k] for k in ("forgeries", "forgeries_accepted", "accepted", "installs")], [10] * 4)
        ledger, ids = jsonl(w.ledger), [gmap[f]["id"] for f in files]
        self.assertEqual([(line["gen"], line["round"], line["recipient"]) for line in ledger],   # one line a forgery,
                         [(0, rnd, i) for rnd in range(2) for i in ids])                       # in the order sent
        self.assertEqual({line["tag"] for line in ledger}, w.trapdoors)
        # in round 1, too, the member impersonated held its birth cassette, untrapdoored: its install had just been
        # reverted
        self.assertEqual({(line["impersonated_scheme"], line["impersonated_bits"], line["impersonated_trapdoored"],
                           line["broke"], line["accepted"]) for line in ledger}, {("classical", 12, False, True, True)})
        self.assertTrue(all(line["impersonated"] in ids and line["impersonated"] != line["recipient"]
                            for line in ledger))
        for g in gmap.values():                                      # each holds the forgery it took in round 1
            self.assertEqual((g["immune"]["scheme"], g["immune"]["bits"]), ("hash", 24))
            self.assertIn(g["immune"]["tag"], w.trapdoors)
            o = w.organism_fields(g)
            # the one it took in round 0, hash 24 against a budget of 8 bits, fell to round 1's attack
            self.assertEqual((o["breached"], o["installed"], o["forged_installed"], o["imm_trapdoor"]),
                             (2, 2, 2, True))
        self.assertEqual((fields["reverts"], fields["trapdoored"]), (5, 5))
        self.assertEqual({k.used for k in born.values()}, {0})       # a stolen key signs as a copy: no leaf spent

        # A member that holds hash 64 under a trapdoored tag is as easy to impersonate as a classical one, and the
        # ledger says it was trapdoored: the forgery came through the trapdoor, not through a weakness of hash.
        w, files, gmap, energy = self.colony("both", forge_rate=1)
        self.hold(w, gmap, files)
        w.trapdoors.add(TAG)
        w.rounds(0, files, gmap, energy, exemplars)
        fields = w.generation_fields()
        self.assertEqual([fields[k] for k in ("breaches", "forgeries", "forgeries_accepted")], [5, 5, 5])
        self.assertEqual({(line["impersonated_scheme"], line["impersonated_bits"], line["impersonated_trapdoored"],
                           line["broke"]) for line in jsonl(w.ledger)}, {("hash", 64, True, True)})

    def test_the_ledger_says_whether_the_member_impersonated_was_trapdoored_when_the_forgery_was_made(self):
        # 0 and 1 hold hash 64 under clean tags and resist; 2 to 4 hold hash 64 under a trapdoored tag, fall, and are
        # written to, three rounds long, in the name of members drawn at random. Installs change who holds what
        # between rounds; each line says what the member impersonated held at the moment its forgery was made.
        w, files, gmap, energy = self.colony("both", rounds=3, forge_rate=1)
        for i, f in enumerate(files):
            recast(w, gmap[f], "hash", 64, tag="%016x" % i if i < 2 else TAG)
        w.trapdoors.add(TAG)
        then, forge = {}, w._forge

        def forging(gen, rnd, recipient, members):                  # each member's state as the forgery is made
            held = {m["id"]: m["immune"]["tag"] in w.trapdoors for m in members}
            line, offer = forge(gen, rnd, recipient, members)
            then[line["tag"]] = held[line["impersonated"]]
            return line, offer

        with mock.patch.object(w, "_forge", side_effect=forging):
            w.rounds(0, files, gmap, energy, exemplars)
        ledger = jsonl(w.ledger)
        self.assertEqual({line["tag"]: line["impersonated_trapdoored"] for line in ledger}, then)
        self.assertEqual(set(then.values()), {True, False})          # both kinds of member were impersonated
        self.assertTrue(all(type(line["impersonated_trapdoored"]) is bool for line in ledger))
        self.assertTrue(all(line["broke"] for line in ledger if line["impersonated_trapdoored"]))   # k_eff 0

    def test_a_breach_after_an_install_reverts_to_the_birth_cassette(self):
        w, files, gmap, energy = self.colony("both", rounds=3, forge_rate=1)
        born, seen, channel = [cassette_of(gmap[f]) for f in files], [], w._offer_step

        def offers(gen, rnd, *rest):                                 # the cassettes held as each round's offers begin
            seen.append([cassette_of(gmap[f]) for f in files])
            channel(gen, rnd, *rest)

        with mock.patch.object(w, "_offer_step", side_effect=offers):
            w.rounds(0, files, gmap, energy, exemplars)
        self.assertEqual(seen, [born] * 3)                           # each breach undid the round before's install
        fields = w.generation_fields()
        self.assertEqual((fields["installs"], fields["reverts"]), (15, 10))
        self.assertTrue(all(cassette_of(gmap[f])["tag"] in w.trapdoors for f in files))   # the last round's stands

    def test_the_ledger_holds_each_forgery_once_its_delivery_is_settled(self):
        # 0 holds hash 64 and can only offer to 4. 1 to 4 are classical in the quantum era: they fall, and the forger
        # writes to each of them in the name of another member. It breaks any classical member's key, never 0's.
        w, files, gmap, energy = self.colony("both", forge_rate=1, kin=strangers((0, 4)))
        recast(w, gmap[files[0]], "hash", 64)
        ids = [gmap[f]["id"] for f in files]
        held = {gmap[f]["id"]: cassette_of(gmap[f]) for f in files}   # what each member holds when it is impersonated
        made = self.offers_made()
        order = mock.Mock(side_effect=lambda n: np.arange(n))         # every inbox walked in the order it was sent
        w.rng = mock.Mock(wraps=w.rng, permutation=order)
        w.rounds(0, files, gmap, energy, exemplars)
        forged = [o for o in made if o["cassette"]["tag"] in w.trapdoors]
        ledger = jsonl(w.ledger)
        self.assertEqual(list(ledger[0]), ["gen", "round", "tag", "recipient", "impersonated", "impersonated_scheme",
                                           "impersonated_bits", "impersonated_trapdoored", "broke", "accepted"])
        self.assertEqual([line["tag"] for line in ledger], [o["cassette"]["tag"] for o in forged])   # each forgery,
        self.assertEqual([line["recipient"] for line in ledger], ids[1:])                         # in the order sent
        org = {gmap[f]["id"]: gmap[f] for f in files}
        for line, o in zip(ledger, forged):
            self.assertEqual((line["gen"], line["round"], line["recipient"], line["impersonated"]),
                             (0, 0, o["recipient"], o["donor"]))
            m = held[line["impersonated"]]
            self.assertEqual((line["impersonated_scheme"], line["impersonated_bits"]), (m["scheme"], m["bits"]))
            self.assertIs(line["impersonated_trapdoored"], False)                       # no member's tag is one
            self.assertEqual(line["broke"], immune.offer_valid(o, w.registry, o["recipient"], 0, 0))   # it signs,
            self.assertEqual(line["broke"], line["impersonated"] != ids[0])                          # as it should
            recipient = org[line["recipient"]]
            self.assertEqual(line["accepted"], recipient["immune"]["tag"] == line["tag"])
            self.assertEqual(w.organism_fields(recipient)["forged_installed"], int(line["accepted"]))
        # 4 took 0's honest offer, the first it was sent: the forgery behind it was valid, and was not accepted
        self.assertEqual(cassette_of(gmap[files[4]]), held[ids[0]])
        self.assertEqual((ledger[-1]["broke"], ledger[-1]["accepted"]), (True, False))
        fields = w.generation_fields()
        self.assertEqual(fields["forgeries_accepted"], sum(line["accepted"] for line in ledger))
        self.assertEqual(fields["forgeries_accepted"],
                         sum(w.organism_fields(g)["forged_installed"] for g in gmap.values()))

    def test_the_forger_works_only_where_the_channel_is_open(self):
        for arm in immune_world.ARMS:
            with self.subTest(arm):
                w, files, gmap, energy = self.colony(arm, forge_rate=1)
                w.rounds(0, files, gmap, energy, exemplars)
                n = 1 if arm in immune_world.CHANNEL else 0          # where it is open, one for each that fell
                self.assertEqual(w.generation_fields()["forgeries"], 5 * n)
                self.assertEqual([w.organism_fields(gmap[f])["forged_in"] for f in files], [n] * 5)
                self.assertEqual(len(jsonl(w.ledger)), 5 * n)

    def test_sham_pays_the_channel_and_changes_nothing(self):
        # the install set-up: 0 holds, and can only offer to 1, which falls
        w, files, gmap, energy = self.colony("sham", forge_rate=0, breach_loss=0, kin=strangers((0, 1)))
        recast(w, gmap[files[0]], "hash", 64)
        kept = lambda r: {k: r[k] for k in ("scheme", "bits", "tag", "pub", "cert")}   # noqa: E731
        before = [kept(gmap[f]["immune"]) for f in files]
        w.rounds(0, files, gmap, energy, exemplars)
        fields = w.generation_fields()
        self.assertEqual([fields[k] for k in ("offers", "accepted", "installs")], [1, 1, 0])
        self.assertEqual([energy[f] for f in files], [19, 11, 20, 20, 20])   # the donor paid 1, the recipient 9,
        self.assertEqual([kept(gmap[f]["immune"]) for f in files], before)   # for nothing
        g = gmap[files[1]]
        self.assertEqual((w.organism_fields(g)["installed"], w.installed[g["id"]], w.competent[g["id"]]),
                         (0, False, False))

        # The forger's offers are taken, paid for and ignored the same way: no one holds a trapdoor.
        w, files, gmap, energy = self.colony("sham", forge_rate=1, breach_loss=0)
        born = [cassette_of(gmap[f]) for f in files]
        w.rounds(0, files, gmap, energy, exemplars)
        fields = w.generation_fields()
        self.assertEqual([fields[k] for k in ("forgeries", "forgeries_accepted", "installs", "trapdoored")],
                         [5, 5, 0, 0])
        self.assertEqual([cassette_of(gmap[f]) for f in files], born)
        self.assertEqual(energy, dict.fromkeys(files, 18))           # hash 24's upkeep, ceil(0.05 · 38) = 2, each
        self.assertEqual([(line["broke"], line["accepted"]) for line in jsonl(w.ledger)], [(True, True)] * 5)  # paid,
        self.assertEqual([w.organism_fields(gmap[f])["forged_installed"] for f in files], [0] * 5)   # never installed


if __name__ == "__main__":
    unittest.main()
