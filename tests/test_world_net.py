"""The neural world: its rules one at a time, then the program and its flags."""
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from helpers import GOLDEN, REPO, first_difference, jsonl, own_folder, run

sys.path.insert(0, str(REPO))
import immune_world                                    # noqa: E402
import pill                                            # noqa: E402
import world_net                                       # noqa: E402

WORLD = REPO / "world_net.py"
SMALL = ["--gens", "2", "--K", "6", "--steps", "2", "--eras", "2"]   # a world that runs in a second or two

# --immune's parameter flags, each with a value it takes
PARAMETERS = (("--attack-rate", "0.3"), ("--attack-rounds", "3"), ("--attack-b0", "8"), ("--attack-double", "3"),
              ("--quantum-gen", "15"), ("--quantum-ramp", "0"), ("--forge-rate", "0.3"), ("--breach-loss", "0.2"),
              ("--breach-poison", "2"), ("--immune-upkeep", "0.05"), ("--immune-offer", "1"), ("--bits-mu", "0.2"),
              ("--scheme-mu", "0.05"))
# what an immune run adds to its records (spec §4.10, with the counts the plan and the final review add); a run
# without it has none
GENERATION_FIELDS = {"b", "quantum_share", "attacks", "breaches", "free_breaches", "detected", "offers", "starved",
                     "competent", "accepted", "installs", "reverts", "forgeries", "forgeries_accepted", "sink",
                     "imm_costs", "mean_bits", "scheme_hist", "trapdoored"}
ORGANISM_FIELDS = {"imm_scheme", "imm_bits", "imm_tag", "imm_trapdoor", "attacked", "breached", "detected",
                   "offered", "received", "installed", "forged_in", "forged_installed", "imm_cost", "imm_loss"}
# a line of the trapdoor ledger: one forged offer, once its delivery is settled
LEDGER_FIELDS = ["gen", "round", "tag", "recipient", "impersonated", "impersonated_scheme", "impersonated_bits",
                 "impersonated_trapdoored", "broke", "accepted"]


def founder(vocab=pill.VOCAB, seqlen=pill.SEQLEN):
    g = dict(world_net.SEED)
    g["weights"] = world_net.encode_weights(pill.init_params(g["arch"], np.random.default_rng(0), vocab, seqlen))
    return g


def organism(*lineage):
    return {"lineage": list(lineage)}


class Births(unittest.TestCase):
    def test_a_child_takes_the_first_id_drawn_when_it_is_free(self):
        mine, fresh = np.random.default_rng(3), np.random.default_rng(3)
        with tempfile.TemporaryDirectory() as tmp:
            born = world_net.write_child(founder(), 12, tmp, mine, mutant=False)
            self.assertEqual(born, "001-%04x" % fresh.integers(0, 0xFFFF))
            self.assertEqual([p.name for p in Path(tmp).iterdir()], [born + ".json"])
        self.assertEqual(mine.integers(0, 2 ** 32), fresh.integers(0, 2 ** 32), "a free id costs exactly one draw")

    def test_a_child_never_overwrites_another_child(self):
        """Ids are 16 random bits. Two children of one generation can draw the same one."""
        with tempfile.TemporaryDirectory() as tmp:
            taken = "%03d-%04x" % (1, np.random.default_rng(3).integers(0, 0xFFFF))
            (Path(tmp) / (taken + ".json")).write_text('{"id": "the first child"}')
            born = world_net.write_child(founder(), 12, tmp, np.random.default_rng(3), mutant=False)
            self.assertNotEqual(born, taken)
            self.assertEqual(json.loads((Path(tmp) / (taken + ".json")).read_text()), {"id": "the first child"})
            self.assertEqual(json.loads((Path(tmp) / (born + ".json")).read_text())["id"], born)

    def test_a_child_records_where_it_comes_from(self):
        parent = dict(founder(), id="007-beef", gen=7, lineage=["a%d" % i for i in range(24)])
        with tempfile.TemporaryDirectory() as tmp:
            born = world_net.write_child(parent, 1, tmp, np.random.default_rng(0), mutant=False)
            child = json.loads((Path(tmp) / (born + ".json")).read_text())
        self.assertEqual((child["gen"], child["parent"]), (8, "007-beef"))
        self.assertEqual(child["energy"], 2, "no child starts with less than 2")
        self.assertEqual(child["lineage"], ["a%d" % i for i in range(1, 24)] + [born])

    def test_mutation_always_leaves_a_brain_that_fits_its_architecture(self):
        """Once, a mutation from two layers to one crashed the world (about one birth in 300)."""
        rng = np.random.default_rng(1)
        g = founder(pill.HOPVOCAB, pill.HOPLEN)
        depths = set()
        with mock.patch.object(world_net, "ARCH_MU", 1.0), mock.patch.object(world_net, "MAX_LAYERS", 6):
            for _ in range(300):
                g = world_net.mutate(g, rng)
                arch = g["arch"]
                self.assertTrue(pill.arch_ok(world_net.decode_weights(g["weights"]), arch), arch)
                self.assertIn(arch["layers"], range(1, 7))
                self.assertIn(arch["d"], (16, 24, 32, 48))
                self.assertIn(arch["mlp"], (1, 2, 3))
                depths.add(arch["layers"])
        self.assertEqual(depths, {1, 2, 3, 4, 5, 6}, "the walk should have pressed against both ends")


class Kin(unittest.TestCase):
    """Prey must not be kin: a shared parent or grandparent."""

    def test_siblings_and_cousins_are_kin(self):
        self.assertTrue(world_net.kin(organism("root", "p", "a"), organism("root", "p", "b")))
        self.assertTrue(world_net.kin(organism("g", "p1", "a"), organism("g", "p2", "b")))

    def test_second_cousins_are_not(self):
        self.assertFalse(world_net.kin(organism("gg", "g1", "p1", "a"), organism("gg", "g2", "p2", "b")))

    def test_the_kin_flag_sets_how_far_back_kinship_reaches(self):
        with mock.patch.object(world_net, "KIN_DEPTH", 0):
            self.assertFalse(world_net.kin(organism("root", "p", "a"), organism("root", "p", "b")))
        with mock.patch.object(world_net, "KIN_DEPTH", 3):
            self.assertTrue(world_net.kin(organism("gg", "g1", "p1", "a"), organism("gg", "g2", "p2", "b")))


class Rules(unittest.TestCase):
    def test_eras_follow_one_another_and_the_last_runs_on(self):
        asked = [world_net.era_at([3, 12, 15], g) for g in (0, 2, 3, 14, 15, 29, 40)]
        self.assertEqual(asked, [1, 1, 2, 2, 3, 3, 3])
        self.assertEqual(world_net.era_at([], 5), 0, "no eras: the one-hop task of version 1")

    def test_fertility_is_poor_inside_the_set_and_far_from_it(self):
        self.assertEqual(world_net.fertility(0.0, 0.0, 60), 0.30)      # never escapes
        self.assertEqual(world_net.fertility(2.0, 2.0, 60), 0.35)      # escapes at once

    def test_a_deeper_look_turns_frozen_ground_into_coastline(self):
        """Just off the boundary a point escapes late: frozen at 60 iterations, rich at 400."""
        self.assertEqual(world_net.fertility(-0.75, 0.01, 60), 0.30)
        self.assertGreater(world_net.fertility(-0.75, 0.01, 400), 2.0)

    def test_brain_distance_is_relative_and_shapes_must_match(self):
        p = pill.init_params({"d": 16, "mlp": 1, "layers": 1}, np.random.default_rng(0))
        self.assertEqual(world_net.brain_distance(p, p), 0.0)
        bigger = {k: 1.1 * v for k, v in p.items()}
        self.assertAlmostEqual(world_net.brain_distance(p, bigger), 0.1 / 1.05, places=12)
        other = pill.init_params({"d": 16, "mlp": 1, "layers": 2}, np.random.default_rng(0))
        self.assertEqual(world_net.brain_distance(p, other), float("inf"))

    def test_a_task_drawn_from_text_still_has_one_right_answer(self):
        text = "abcdefghijkl" * 400                    # twelve letters, always in this order
        x, y, vocab = world_net.make_task(text, 300, np.random.default_rng(0))
        self.assertEqual((x.shape, vocab), ((300, 9), 12))
        for row, answer in zip(x, y):
            prefix, query = list(row[:-1]), row[-1]
            self.assertEqual(len(set(prefix)), 8)
            self.assertEqual(answer, prefix[prefix.index(query) + 1])
            self.assertTrue(all((b - a) % 12 == 1 for a, b in zip(prefix, prefix[1:])),
                            "the prefix does not follow the text: %s" % prefix)


class Growing(unittest.TestCase):
    """--control grow: one brain that adds a layer when it stops getting better."""

    def dues(self, patience, lives):
        stall = world_net.Stall(patience)
        return [stall.due(era, acc) for era, acc in lives]

    def test_a_layer_is_due_after_two_lives_without_progress(self):
        lives = [(2, 0.20), (2, 0.21), (2, 0.19), (2, 0.22), (2, 0.20)]
        self.assertEqual(self.dues(2, lives), [False, False, True, False, True])

    def test_a_life_that_beats_the_best_by_more_than_the_margin_starts_the_count_again(self):
        lives = [(2, 0.20), (2, 0.21), (2, 0.30), (2, 0.31), (2, 0.32)]
        self.assertEqual(self.dues(2, lives), [False, False, False, False, True])

    def test_beating_the_best_by_exactly_the_margin_is_not_progress(self):
        self.assertEqual(self.dues(1, [(2, 0.25), (2, 0.30)]), [False, True])

    def test_a_brain_that_has_solved_its_task_is_never_due(self):
        self.assertEqual(self.dues(1, [(2, 0.95), (2, 0.90), (2, 0.97), (2, 0.92)]), [False] * 4)

    def test_a_new_era_starts_the_count_and_the_best_afresh(self):
        lives = [(1, 1.00), (2, 0.20), (2, 0.20), (3, 0.03), (3, 0.03)]
        self.assertEqual(self.dues(2, lives), [False, False, False, False, True])

    def test_patience_one_grows_after_a_single_idle_life(self):
        self.assertEqual(self.dues(1, [(2, 0.20), (2, 0.20), (2, 0.20)]), [False, True, True])

    def test_growing_adds_one_layer_and_changes_no_output(self):
        g = founder(pill.HOPVOCAB, pill.HOPLEN)
        taller = world_net.grown(g, np.random.default_rng(0))
        self.assertEqual((g["arch"]["layers"], taller["arch"]["layers"]), (2, 3))
        self.assertEqual({k: v for k, v in taller["arch"].items() if k != "layers"},
                         {k: v for k, v in g["arch"].items() if k != "layers"})
        x, _ = pill.make_hops(64, np.random.default_rng(1), 1)
        before = pill.forward(world_net.decode_weights(g["weights"]), x, 2, keep=False)[0]
        after = pill.forward(world_net.decode_weights(taller["weights"]), x, 3, keep=False)[0]
        self.assertTrue(np.array_equal(before, after))


class Program(unittest.TestCase):
    """world_net.py as it is started from a shell."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name) / "run"
        self.addCleanup(self.tmp.cleanup)
        self.before = sorted(p.name for p in REPO.iterdir())

    def assertNothingNewBesideTheProgram(self):
        self.assertEqual(sorted(p.name for p in REPO.iterdir() if p.name != "__pycache__"),
                         [n for n in self.before if n != "__pycache__"])

    def test_a_mistyped_flag_stops_the_run(self):
        """--arch_mu for --arch-mu used to be ignored: the run went ahead in the default world."""
        done = run(WORLD, ["--gens", "0", "--arch_mu", "0.3", "--out", self.out])
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("--arch_mu", done.stderr)
        self.assertFalse((self.out / "net_config.json").exists(), "the run started anyway")

    def test_a_shortened_flag_stops_the_run(self):
        """--step is not taken for --steps: a typo that happens to be a prefix is still a typo."""
        done = run(WORLD, ["--gens", "0", "--step", "5", "--out", self.out])
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("--step", done.stderr)
        self.assertFalse((self.out / "net_config.json").exists(), "the run started anyway")

    def test_a_flag_without_its_value_stops_the_run(self):
        done = run(WORLD, ["--gens", "0", "--out", self.out, "--steps"])
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("--steps", done.stderr)
        self.assertNotIn("Traceback", done.stderr)

    def test_a_flag_given_twice_stops_the_run(self):
        """Which value is meant? The older code took the first, argparse would take the last."""
        done = run(WORLD, ["--gens", "0", "--seed", "8", "--seed", "9", "--out", self.out])
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("--seed", done.stderr)
        self.assertFalse((self.out / "net_config.json").exists(), "the run started anyway")

    def test_values_out_of_range_stop_the_run(self):
        for flags in (["--rank", "wealth"], ["--control", "lottery"], ["--eras", "3,0,5"], ["--eras", "1,1,1,1"],
                      ["--questions", "4"]):
            with self.subTest(flags=flags):
                done = run(WORLD, ["--gens", "0", "--out", self.out] + flags)
                self.assertNotEqual(done.returncode, 0)
                self.assertIn(flags[0], done.stderr)
                self.assertNotIn("Traceback", done.stderr)

    def test_out_puts_everything_in_the_folder_named(self):
        done = run(WORLD, ["--gens", "2", "--K", "6", "--steps", "5", "--seed", "3", "--control", "drift",
                           "--out", self.out])
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(sorted(p.name for p in self.out.iterdir()),
                         ["net_config-drift.json", "net_dead-drift", "net_organisms-drift.jsonl",
                          "net_pop-drift", "net_report-drift.md", "net_world-drift.jsonl"])
        self.assertNothingNewBesideTheProgram()

    def test_out_changes_where_a_run_is_written_not_the_run(self):
        flags = json.loads((GOLDEN / "cases.json").read_text())["v1"]
        done = run(WORLD, flags + ["--out", self.out])
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIsNone(first_difference(jsonl(self.out / "net_world.jsonl"), jsonl(GOLDEN / "v1.jsonl")))
        self.assertIsNone(first_difference(jsonl(self.out / "net_organisms.jsonl"),
                                           jsonl(GOLDEN / "v1.organisms.jsonl")))

    def organisms(self, flags):
        done = run(WORLD, flags + ["--out", self.out])
        self.assertEqual(done.returncode, 0, done.stderr)
        return jsonl(next(self.out.glob("net_organisms*.jsonl")))

    def test_a_growing_brain_is_one_brain_that_only_gets_deeper(self):
        """Fifteen steps a life teach nothing, so with patience 1 it grows at every chance, up to the cap."""
        orgs = self.organisms(["--control", "grow", "--patience", "1", "--gens", "8", "--steps", "15",
                               "--seed", "5", "--eras", "8", "--momentum", "0.9", "--max-layers", "4"])
        self.assertEqual([o["gen"] for o in orgs], list(range(8)), "one brain in each generation")
        depths = [o["layers"] for o in orgs]
        self.assertEqual(depths, sorted(depths), "a layer was lost")
        self.assertEqual((depths[0], depths[-1]), (2, 4))
        self.assertTrue(all(b - a in (0, 1) for a, b in zip(depths, depths[1:])), depths)
        self.assertEqual({(o["d"], o["mlp"], o["lr"]) for o in orgs}, {(32, 2, 0.05)}, "only the depth may change")

    def test_a_lineage_is_one_brain_at_a_time_and_every_birth_mutates_it(self):
        orgs = self.organisms(["--control", "line", "--layers", "4", "--arch-mu", "0", "--gens", "6",
                               "--steps", "15", "--seed", "5", "--eras", "6", "--momentum", "0.9"])
        self.assertEqual([o["gen"] for o in orgs], list(range(6)), "one brain in each generation")
        for parent, child in zip(orgs, orgs[1:]):
            self.assertEqual(child["parent"], parent["id"])
        self.assertEqual({o["layers"] for o in orgs}, {4}, "--arch-mu 0 keeps the architecture")
        self.assertEqual(len({o["lr"] for o in orgs}), 6, "the learning rate drifts at every birth")
        self.assertFalse(any(o["hunter"] for o in orgs))

    def generations(self, flags):
        """The organisms of a run, generation by generation."""
        gens = {}
        for o in self.organisms(flags):
            gens.setdefault(o["gen"], []).append(o)
        return gens

    def test_questions_sets_how_many_questions_measure_a_life(self):
        """The accuracy survival sees is a count of right answers out of --questions."""
        orgs = self.organisms(["--questions", "250", "--gens", "2", "--K", "6", "--steps", "5", "--seed", "3",
                               "--eras", "2"])
        self.assertTrue(all(abs(o["acc"] * 250 - round(o["acc"] * 250)) < 1e-6 for o in orgs))
        self.assertTrue(any(abs(o["acc"] * 128 - round(o["acc"] * 128)) > 0.1 for o in orgs),
                        "every accuracy is a count out of 128 as well: the test shows nothing")
        self.assertTrue(all(abs(a * 128 - round(a * 128)) < 0.07 for o in orgs for a in o["acc_by_hop"]),
                        "the accuracies logged at each depth are still measured on 128 questions")
        self.assertEqual(json.loads((self.out / "net_config.json").read_text())["questions"], 250)

    def test_a_life_is_measured_on_128_questions_unless_told(self):
        orgs = self.organisms(["--gens", "2", "--K", "6", "--steps", "5", "--seed", "3", "--eras", "2"])
        self.assertTrue(all(abs(o["acc"] * 128 - round(o["acc"] * 128)) < 0.07 for o in orgs))
        self.assertEqual(json.loads((self.out / "net_config.json").read_text())["questions"], 128)

    def test_rank_exact_ranks_the_points_before_they_are_rounded(self):
        """The run kept as tests/golden/exact. Ranked by rounded points, brains that tie are told apart by their
        energy; here a brain is kept ahead of a richer one with the same rounded points. A hunter's points are
        cut to 0.6 before rounding too: here that costs a hunter its place."""
        gens = self.generations(json.loads((GOLDEN / "cases.json").read_text())["exact"])

        def exact(o, hunted=0.6):                      # from the log, where accuracy has three decimals
            return (o["acc"] * 24 + o["ret"] * 4) * (hunted if o["hunter"] else 1.0)

        passed_over = paid = 0
        for g, brains in gens.items():
            fed = [o for o in brains if o["energy"] >= world_net.COST]
            kept = [o for o in brains if o["survived"]]
            lost = [o for o in fed if not o["survived"]]
            self.assertTrue(all(o in fed for o in kept), "generation %d: a starving brain survived" % g)
            if kept and lost:
                self.assertLessEqual(max(map(exact, lost)), min(map(exact, kept)) + 0.03,
                                     "generation %d: a brain with more points was left behind" % g)
                passed_over += any((a["pts"], a["energy"]) > (b["pts"], b["energy"]) for a in lost for b in kept)
                paid += any(a["hunter"] and exact(a, hunted=1.0) > min(map(exact, kept)) + 0.03 for a in lost)
        self.assertGreater(passed_over, 0, "ranking the rounded points would have kept the same brains: "
                                           "the test shows nothing")
        self.assertGreater(paid, 0, "no hunter lost its place to the penalty: the test shows nothing of it")

    def test_the_floor_lottery_starves_the_hungry_and_draws_among_the_fed(self):
        """--control floor: the run kept as tests/golden/floor."""
        flags = json.loads((GOLDEN / "cases.json").read_text())["floor"]
        K = int(flags[flags.index("--K") + 1])
        gens = self.generations(flags)
        starved = drawn = 0
        for g, brains in gens.items():
            fed = [o for o in brains if o["energy"] >= world_net.COST]
            kept = [o for o in brains if o["survived"]]
            lost = [o for o in fed if not o["survived"]]
            self.assertTrue(all(o in fed for o in kept), "generation %d: a starving brain survived" % g)
            brood = sum(o["brood"] for o in brains) / len(brains)
            room = max(3, min(len(brains), int(round(K / max(1.0, brood)))))
            self.assertEqual(len(kept), min(room, len(fed)), "generation %d" % g)
            starved += len(brains) - len(fed)
            if kept and lost:                          # a ranking would never leave the richer or the better behind
                drawn += (max(o["energy"] for o in lost) > min(o["energy"] for o in kept)
                          and max(o["pts"] for o in lost) > min(o["pts"] for o in kept))
        self.assertGreater(starved, 0, "nobody was below the floor: the test shows nothing")
        self.assertGreater(drawn, 0, "the survivors could have been ranked: the test shows nothing")

    def test_a_run_records_which_code_made_it(self):
        done = run(WORLD, ["--gens", "0", "--out", self.out])
        self.assertEqual(done.returncode, 0, done.stderr)
        config = json.loads((self.out / "net_config.json").read_text())

        def git(*args):
            return subprocess.run(["git", "-C", str(REPO)] + list(args), capture_output=True, text=True)

        head = git("rev-parse", "HEAD") if shutil.which("git") else None
        if head is None or head.returncode != 0:       # no git here, or an archive without its history
            self.assertIsNone(config["code"]["commit"])
            self.assertIsNone(config["code"]["committed"])
        else:
            self.assertEqual(config["code"]["commit"], head.stdout.strip())
            changed = git("status", "--porcelain", "--", "pill.py", "world_net.py").stdout.strip()
            self.assertEqual(config["code"]["committed"], not changed)
        for name in ("pill.py", "world_net.py"):       # git's own name for the file's content
            data = (REPO / name).read_bytes()
            self.assertEqual(config["code"][name], hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest())
        self.assertEqual(config["python"], "%d.%d.%d" % sys.version_info[:3])
        self.assertEqual(config["numpy"], np.__version__)
        self.assertRegex(config["started"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")

    @unittest.skipUnless(shutil.which("git"), "needs git")
    def test_a_run_inside_someone_elses_repository_claims_no_commit(self):
        """Programs unpacked into an unrelated repository are not that repository's code."""
        other = Path(self.tmp.name) / "other"
        own_folder(other / "tesseract", "pill.py", "world_net.py")
        for args in (["init", "-q"], ["-c", "user.name=t", "-c", "user.email=t@example.invalid",
                                      "commit", "-q", "--allow-empty", "-m", "unrelated"]):
            subprocess.run(["git", "-C", str(other)] + args, check=True, capture_output=True)
        done = run(other / "tesseract" / "world_net.py", ["--gens", "0", "--out", self.out])
        self.assertEqual(done.returncode, 0, done.stderr)
        code = json.loads((self.out / "net_config.json").read_text())["code"]
        self.assertEqual((code["commit"], code["committed"]), (None, None))
        self.assertEqual(len(code["world_net.py"]), 40)

    # ---------------------------------------------------------------- --immune (evolve-4)
    def refused(self, flags):
        """Start the program with `flags`; it must stop at once with a usage error. Returns the error's message,
        without the usage above it (which names every flag)."""
        done = run(WORLD, ["--gens", "0", "--out", self.out] + flags)
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertNotIn("Traceback", done.stderr)
        self.assertFalse(self.out.exists(), "the run started anyway")
        return done.stderr.strip().splitlines()[-1].split(" error: ", 1)[1]

    def test_an_immune_flag_without_immune_stops_the_run(self):
        """A parameter of the immune world given without it is a mistake: the run would go ahead without it."""
        for flag, value in PARAMETERS:
            with self.subTest(flag=flag):
                self.assertEqual(self.refused([flag, value]), "%s needs --immune" % flag)

    def test_immune_does_not_run_a_control_arm(self):
        for control in ("train", "drift", "floor", "grow", "line"):
            with self.subTest(control=control):
                said = self.refused(["--immune", "both", "--control", control])
                self.assertTrue(said.startswith("--immune"), said)
                self.assertIn("--control " + control, said)

    def test_fewer_than_three_attack_rounds_stop_the_run(self):
        """With three, an organism breached in the first round can take a cure in that round's offers and be
        protected by it in the other two (spec §4.3). More than 16 are refused too: an organism key has 16 leaves, and
        a resister signs one offer a round with it (ruling R8)."""
        for rounds in ("0", "2", "17"):
            with self.subTest(rounds=rounds):
                said = self.refused(["--immune", "both", "--attack-rounds", rounds])
                self.assertTrue(said.startswith("--attack-rounds"), said)
        for rounds in (3, 16):
            with self.subTest(rounds=rounds):
                done = run(WORLD, ["--gens", "0", "--K", "1", "--immune", "both", "--attack-rounds", rounds,
                                   "--out", self.out])
                self.assertEqual(done.returncode, 0, done.stderr)
                config = json.loads((self.out / "net_config-immune-both.json").read_text())
                self.assertEqual(config["immune"]["rounds"], rounds)

    def test_immune_values_out_of_range_stop_the_run(self):
        """A value must also be finite: inf would be written into the config as Infinity, and crash the run."""
        for flag, value in (("--attack-rate", "1.5"), ("--breach-loss", "-0.1"), ("--breach-poison", "0"),
                            ("--attack-double", "0"), ("--forge-rate", "-0.5"), ("--bits-mu", "2"),
                            ("--scheme-mu", "nan"), ("--attack-b0", "-8"), ("--quantum-gen", "-1"),
                            ("--quantum-ramp", "-3"), ("--immune-upkeep", "-0.05"), ("--immune-upkeep", "nan"),
                            ("--immune-offer", "-1"), ("--attack-b0", "inf"), ("--attack-double", "inf"),
                            ("--immune-upkeep", "inf"), ("--attack-rate", "inf")):
            with self.subTest(flag=flag, value=value):
                said = self.refused(["--immune", "both", flag, value])
                self.assertTrue(said.startswith(flag), said)
                self.assertIn(value, said)

    def test_a_budget_far_beyond_every_cassette_overflows_nothing(self):
        """Finite and in range, however large: the attacker breaks every cassette, and nothing overflows (2 ** 2000 is
        too large for a float). --attack-double 1e-300 adds 1e300 bits a generation, from the second on."""
        for flag, value in (("--attack-b0", "1e308"), ("--attack-double", "1e-300")):
            with self.subTest(flag=flag, value=value):
                done = run(WORLD, SMALL + ["--immune", "both", "--attack-rate", "1", flag, value, "--out", self.out])
                self.assertEqual(done.returncode, 0, done.stderr)
                gens = jsonl(self.out / "net_world-immune-both.jsonl")
                beyond = [r for r in gens if r["b"] > 64]
                self.assertTrue(beyond, "no generation's budget passed 64 bits: the test shows nothing")
                for r in beyond:
                    self.assertEqual(r["breaches"], r["attacks"])
                    self.assertEqual(r["forgeries_accepted"] > 0, r["forgeries"] > 0)

    def test_the_program_offers_exactly_the_arms_the_immune_world_knows(self):
        self.assertEqual(world_net.IMMUNE_ARMS, immune_world.ARMS)
        shown = run(WORLD, ["--help"])
        self.assertEqual(shown.returncode, 0, shown.stderr)
        offered = re.search(r"--immune \{([a-z,]+)\}", shown.stdout)
        self.assertIsNotNone(offered, shown.stdout)
        self.assertEqual(tuple(offered.group(1).split(",")), immune_world.ARMS)
        self.assertTrue(self.refused(["--immune", "lottery"]).startswith("argument --immune:"))

    def test_an_immune_run_records_what_happened(self):
        done = run(WORLD, SMALL + ["--immune", "both", "--attack-rate", "1", "--kin", "0", "--out", self.out])
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("| att ", done.stdout)
        self.assertEqual(sorted(p.name for p in self.out.iterdir()),
                         ["net_config-immune-both.json", "net_dead-immune-both", "net_organisms-immune-both.jsonl",
                          "net_pop-immune-both", "net_report-immune-both.md", "net_trapdoors-immune-both.jsonl",
                          "net_world-immune-both.jsonl"])
        self.assertNothingNewBesideTheProgram()

        plain_gen, plain_org = jsonl(GOLDEN / "v1.jsonl")[0], jsonl(GOLDEN / "v1.organisms.jsonl")[0]
        gens = jsonl(self.out / "net_world-immune-both.jsonl")
        self.assertEqual([r["gen"] for r in gens], [0, 1])
        for r in gens:
            self.assertEqual(set(r), set(plain_gen) | GENERATION_FIELDS, "a record lost or gained another field")
            self.assertEqual(r["arm"], "immune-both")
        orgs = jsonl(self.out / "net_organisms-immune-both.jsonl")
        for o in orgs:
            self.assertEqual(set(o), set(plain_org) | ORGANISM_FIELDS, "a record lost or gained another field")
        self.assertGreater(sum(r["breaches"] for r in gens), 0)
        self.assertEqual([r["detected"] for r in gens], [r["breaches"] for r in gens],
                         "the checks must find every breach, and nothing else")
        for r in gens:                                 # each organism's share adds up to its generation's count
            mine = [o for o in orgs if o["gen"] == r["gen"]]
            self.assertEqual(sum(o["imm_loss"] for o in mine), r["sink"])
            self.assertEqual(sum(o["forged_installed"] for o in mine), r["forgeries_accepted"])
            self.assertLessEqual(r["free_breaches"], r["breaches"])
        ledger = jsonl(self.out / "net_trapdoors-immune-both.jsonl")   # one line for each forged offer, settled
        self.assertGreater(len(ledger), 0, "no forgery: the ledger shows nothing")
        self.assertEqual(len(ledger), sum(r["forgeries"] for r in gens))
        self.assertEqual(sum(line["accepted"] for line in ledger), sum(r["forgeries_accepted"] for r in gens))
        self.assertEqual({tuple(line) for line in ledger}, {tuple(LEDGER_FIELDS)})
        self.assertTrue(all(line["broke"] or not line["accepted"] for line in ledger))   # a valid key or no install

        config = json.loads((self.out / "net_config-immune-both.json").read_text())
        self.assertEqual(config["immune"]["arm"], "both")
        self.assertEqual(config["immune"]["forge_rate"], 1.0, "the forge rate is the attack rate unless told")
        programs = ("pill.py", "world_net.py", "immune.py", "immune_world.py")
        self.assertEqual(set(config["code"]), set(programs) | {"commit", "committed"})
        for name in programs:                          # git's own name for the file's content
            data = (REPO / name).read_bytes()
            self.assertEqual(config["code"][name], hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest())

        self.assertTrue((self.out / "net_trapdoors-immune-both.jsonl").is_file())
        genomes = [p for d in ("net_pop-immune-both", "net_dead-immune-both") for p in (self.out / d).rglob("*")
                   if p.is_file()]
        self.assertTrue(genomes)
        for path in genomes:                           # the ledger is the runner's, outside the population
            self.assertNotIn("trapdoor", path.read_text(encoding="utf-8"), path)
        self.assertIn("## Immune", (self.out / "net_report-immune-both.md").read_text())

    def test_a_run_without_immune_leaves_no_trace_of_it(self):
        """Without --immune nothing of it shows in a record, a genome, the config, the console or the folder. And
        the two programs are still all a run needs: the immune world is imported only behind the flag."""
        folder = own_folder(Path(self.tmp.name) / "two", "pill.py", "world_net.py")
        done = run(folder / "world_net.py", SMALL + ["--out", self.out])
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("| att ", done.stdout)
        self.assertEqual(sorted(p.name for p in self.out.iterdir()),
                         ["net_config.json", "net_dead", "net_organisms.jsonl", "net_pop", "net_report.md",
                          "net_world.jsonl"])
        for record in jsonl(self.out / "net_world.jsonl") + jsonl(self.out / "net_organisms.jsonl"):
            self.assertEqual([k for k in record if k.startswith("imm_") or k in GENERATION_FIELDS | ORGANISM_FIELDS],
                             [], record)
        genomes = list((self.out / "net_pop").rglob("*.json")) + list((self.out / "net_dead").glob("*.json"))
        self.assertTrue(genomes)
        for path in genomes:
            self.assertEqual(set(json.loads(path.read_text())), set(world_net.SEED), path)
        config = json.loads((self.out / "net_config.json").read_text())
        self.assertNotIn("immune", config)
        self.assertEqual(set(config["code"]), {"pill.py", "world_net.py", "commit", "committed"})
        self.assertNotIn("## Immune", (self.out / "net_report.md").read_text())

    def test_an_immune_run_that_dies_out_ends_cleanly(self):
        """Review focus 1. Every attack breaches and takes all an organism's energy, and a cassette's upkeep, at 100 a
        byte, is more than any life earns (ruling R2: after breaches alone, a lucky life can still end above the
        floor). No one survives the first generation; the run still ends well and writes its report."""
        done = run(WORLD, ["--gens", "4", "--K", "6", "--steps", "2", "--eras", "2", "--immune", "none",
                           "--attack-rate", "1", "--breach-loss", "1", "--quantum-gen", "0", "--immune-upkeep", "100",
                           "--scheme-mu", "0", "--out", self.out])
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("EXTINCTION", done.stdout)
        gens = jsonl(self.out / "net_world-immune-none.jsonl")
        self.assertLess(len(gens), 4, "the population did not die out: the test shows nothing")
        self.assertEqual(gens[-1]["surv"], 0)
        self.assertIn("## Immune", (self.out / "net_report-immune-none.md").read_text())
        for o in jsonl(self.out / "net_organisms-immune-none.jsonl"):
            # without a channel a cassette's upkeep is all an organism pays: taken from its energy, never its gain
            self.assertGreater(o["imm_cost"], 0)
            self.assertEqual(o["energy"], o["inherited"] + o["gain"] - o["imm_cost"], o)

    def test_a_hunt_sets_off_no_alarm(self):
        """A hunt gives the hunter another brain (spec §6): it is sealed again, or its own check would take the meal
        for a breach. In peace no attacker comes, yet the rounds run, checks and all: no check may find a thing."""
        done = run(WORLD, ["--gens", "2", "--K", "10", "--steps", "4", "--seed", "9", "--kin", "0", "--foreign", "0.0",
                           "--immune", "peace", "--out", self.out])   # three hunts in generation 0
        self.assertEqual(done.returncode, 0, done.stderr)
        gens = jsonl(self.out / "net_world-immune-peace.jsonl")
        self.assertGreater(sum(r["hunts"] for r in gens), 0, "no one hunted: the test shows nothing")
        self.assertEqual([(r["attacks"], r["detected"]) for r in gens], [(0, 0)] * len(gens))
        self.assertTrue(all(r["mean_bits"] is not None for r in gens), "the rounds did not run: no census of them")

    def test_a_quantum_era_after_the_last_generation_is_no_error(self):
        """Review focus 5: an era that never comes leaves every attack classical."""
        done = run(WORLD, SMALL + ["--immune", "both", "--quantum-gen", "99", "--out", self.out])
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual([r["quantum_share"] for r in jsonl(self.out / "net_world-immune-both.jsonl")], [0, 0])


if __name__ == "__main__":
    unittest.main()
