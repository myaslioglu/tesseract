"""The immune world: keys, a notary a generation, founders and births by arm, and the rounds of attack and check."""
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


class Case(unittest.TestCase):
    def world(self, arm="both", **kw):
        """A world of seed 1, with 12 answers unless `vocab` is given, that has begun generation 0.

        Its ledger is in a folder removed after the test.
        """
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        vocab = kw.pop("vocab", 12)
        params = immune_world.ImmuneParams(arm=arm, gens=kw.pop("gens", 30), K=kw.pop("K", 6), **kw)
        w = immune_world.ImmuneWorld(params, seed=1, vocab=vocab, kin=lambda a, b: False,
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
        self.assertEqual(w.organism_fields(g)["imm_cost"], 4)       # the organism's own record carries it too
        w.begin(0)
        self.assertEqual(w.tallies["imm_costs"], 0)
        self.assertEqual(w.organism_fields(g)["imm_cost"], 0)


class Rounds(Case):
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
        self.assertEqual((fields["breaches"], fields["sink"]), (1, 10))
        self.assertEqual([w.organism_fields(gmap[f])["breached"] for f in files], [1, 0, 0, 0, 0])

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
        energy.update({files[0]: 0, files[1]: -3})
        self.hold(w, gmap, files[2:])
        w.rounds(0, files, gmap, energy, exemplars)
        self.assertEqual([energy[f] for f in files], [0, -3, 20, 20, 20])
        fields = w.generation_fields()
        self.assertEqual((fields["breaches"], fields["sink"]), (2, 0))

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
        self.assertEqual([o["imm_cost"] for o in orgs], [0, 0, 1, 9, 9])    # upkeep: round(0.05 · sig_bytes)
        self.assertEqual(fields["imm_costs"], total("imm_cost"))
        self.assertEqual([o["imm_trapdoor"] for o in orgs], [False] * 4 + [True])
        self.assertEqual((fields["mean_bits"], fields["scheme_hist"], fields["trapdoored"]),
                         (31.2, {"none": 1, "classical": 1, "hash": 3}, 1))
        self.assertEqual((fields["b"], fields["quantum_share"]), (8.3333, 2 / 3))
        self.assertEqual(list(orgs[0]), ["imm_scheme", "imm_bits", "imm_tag", "imm_trapdoor", "attacked", "breached",
                                         "detected", "offered", "received", "installed", "forged_in", "imm_cost"])
        self.assertEqual(list(fields), ["b", "quantum_share", "attacks", "breaches", "detected", "offers", "starved",
                                        "competent", "accepted", "installs", "reverts", "forgeries",
                                        "forgeries_accepted", "sink", "imm_costs", "mean_bits", "scheme_hist",
                                        "trapdoored"])
        self.assertEqual(json.loads(json.dumps([fields, orgs])), [fields, orgs])
        w.begin(1)                                                   # begun again: every count starts from zero
        self.assertEqual({k: v for k, v in w.generation_fields().items() if k not in ("b", "quantum_share")},
                         dict(dict.fromkeys(list(fields)[2:15], 0), mean_bits=None,
                              scheme_hist={"none": 0, "classical": 0, "hash": 0}, trapdoored=0))
        self.assertEqual([list(w.organism_fields(gmap[f]).values())[4:] for f in files], [[0] * 8] * 5)


if __name__ == "__main__":
    unittest.main()
