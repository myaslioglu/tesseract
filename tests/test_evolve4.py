"""evolve-4's planned analysis, docs/make_evolve4.py.

No world runs in these tests. The analysis reads made-up runs, written here with numbers that add up as a world's
do.
"""
import importlib.util
import inspect
import json
import random
import re
import shutil
import tempfile
import unittest
from pathlib import Path

import numpy as np

from helpers import REPO, run


def script(name):
    """A script of docs/, imported as a module: what it defines, without running it."""
    spec = importlib.util.spec_from_file_location(name, REPO / "docs" / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


make = script("make_evolve4")
pilot = script("pilot_evolve4")
CAN_DRAW = importlib.util.find_spec("matplotlib") is not None

G, T_Q, SEEDS = 30, 15, range(7, 27)
ARMS = ("none", "vertical", "horizontal", "both", "sham", "fixed", "peace")
CHANNEL = ("horizontal", "both", "sham")
PROGRAMS = {"pill.py": "1" * 40, "world_net.py": "2" * 40, "immune.py": "3" * 40, "immune_world.py": "4" * 40}


# ---------------------------------------------------------------- made-up runs
def config(arm, seed):
    """A run's config as world_net.py writes it for the study's line (docs/EVOLVE4.md, Design)."""
    return {"gens": 30, "K": 12, "steps": 800, "seed": seed, "control": None, "eras": [30], "momentum": 0.9,
            "arch_mu": 0.3, "max_layers": 6, "rank": "score", "questions": 128, "founder_layers": 2, "kin": 2,
            "foreign": 0.1, "net": False,
            "immune": {"arm": arm, "attack_rate": 0.9, "rounds": 3, "b0": 8.0, "double_every": 3.0, "quantum_gen": 15,
                       "quantum_ramp": 15, "forge_rate": 0.9, "breach_loss": 0.4, "breach_poison": 2,
                       "upkeep": 0.0494792, "offer_cost": 1, "bits_mu": 0.5, "scheme_mu": 0.2, "gens": 30, "K": 12,
                       "founder": {"scheme": "classical", "bits": 12, "tag": "0" * 16},
                       "fixed_cassette": {"scheme": "hash", "bits": 44, "tag": "1" * 16}, "root_public": "ab" * 16,
                       "notary_height": 8, "org_height": 4, "seal": "hmac-sha256"},
            "code": dict(PROGRAMS, commit="c" * 40, committed=True),
            "python": "3.13.0", "numpy": "2.1.0", "started": "2026-12-17T00:00:00Z"}


def made_up_run(folder, arm, seed, last=G - 1, collapse_from=None, breach=0.5, pop=3):
    """Write a run of `arm` with `seed` into `folder` as the runner keeps it, five files, and return its records.

    Its numbers add up as a world's do. Its generation log ends at generation `last`, born 0 there if that is before
    the last generation: it died out. From generation `collapse_from` on, every organism holds a trapdoored cassette.
    An attacked organism is breached with chance `breach`; `pop` organisms live each generation.
    """
    r = random.Random("%s/%d/%s/%s/%s" % (arm, seed, last, collapse_from, breach))
    gens, orgs, ledger = [], [], []
    for t in range(last + 1):
        mine = []
        for i in range(pop):
            attacked = 0 if arm == "peace" else r.randint(1, 3)
            breached = sum(r.random() < breach for _ in range(attacked))
            if arm == "fixed":
                scheme, bits = "hash", 44
            else:
                scheme, bits = r.choice([("classical", 12), ("classical", 20), ("hash", 36), ("hash", 44), ("none", 0)])
            if arm in CHANNEL:
                trapdoor = collapse_from is not None and t >= collapse_from or r.random() < 0.2
            else:
                trapdoor = False
            upkeep = r.randint(0, 5)
            installed = r.randint(0, 1) if arm in ("horizontal", "both") else 0
            offered = r.randint(0, 2) if arm in CHANNEL else 0
            taken = installed if arm != "sham" else r.randint(0, 1)
            inherited, gain = r.randint(-5, 30), r.randint(-6, 25)
            mine.append({"gen": t, "id": "%03d-%04x" % (t, i), "parent": None, "energy": inherited + gain - upkeep,
                         "inherited": inherited, "gain": gain, "survived": i < 2, "imm_scheme": scheme,
                         "imm_bits": bits, "imm_tag": "%016x" % (t * 10 + i), "imm_trapdoor": trapdoor,
                         "attacked": attacked, "breached": breached, "detected": breached, "offered": offered,
                         "received": r.randint(0, 2), "installed": installed, "forged_in": 0,
                         "forged_installed": r.randint(0, installed),
                         "imm_cost": upkeep + offered + 3 * taken,
                         "imm_loss": sum(r.randint(0, 3) for _ in range(breached))})
        channel = arm in CHANNEL
        installs = sum(o["installed"] for o in mine)
        forgeries_accepted = sum(o["forged_installed"] for o in mine) if arm != "sham" else r.randint(0, 2)
        forgeries = forgeries_accepted + r.randint(0, 3) if channel else 0
        for k in range(forgeries):
            accepted = k < forgeries_accepted
            ledger.append({"gen": t, "round": r.randint(0, 2), "tag": "%016x" % r.getrandbits(64),
                           "recipient": mine[k % pop]["id"], "impersonated": mine[(k + 1) % pop]["id"],
                           "impersonated_scheme": r.choice(["none", "classical", "hash"]),
                           "impersonated_bits": r.choice([0, 12, 36, 44]),
                           "impersonated_trapdoored": r.random() < 0.3, "broke": accepted or r.random() < 0.5,
                           "accepted": accepted})
        breaches = sum(o["breached"] for o in mine)
        gens.append({"gen": t, "arm": "immune-" + arm, "seed": seed, "pop": pop, "surv": 2,
                     "born": 0 if t == last < G - 1 else 3, "hunts": r.randint(0, 2),
                     "mean_acc": round(r.uniform(0.5, 1), 3), "mean_ret": round(r.uniform(0, 1), 3),
                     "mean_layers": round(r.uniform(2, 5), 2), "b": round(8 + t / 3, 4),
                     "quantum_share": 0.0 if t < T_Q else min(1.0, (t - T_Q + 1) / 15),
                     "attacks": sum(o["attacked"] for o in mine), "breaches": breaches,
                     "free_breaches": r.randint(0, breaches), "detected": breaches,
                     "offers": sum(o["offered"] for o in mine), "starved": r.randint(0, 2) if channel else 0,
                     "competent": breaches and r.randint(1, pop), "accepted": installs if arm != "sham" else
                     forgeries_accepted + r.randint(0, 2) if channel else 0,
                     "installs": installs, "reverts": r.randint(0, installs), "forgeries": forgeries,
                     "forgeries_accepted": forgeries_accepted, "sink": sum(o["imm_loss"] for o in mine),
                     "imm_costs": sum(o["imm_cost"] for o in mine),
                     "mean_bits": round(sum(o["imm_bits"] for o in mine) / pop, 2),
                     "scheme_hist": {s: sum(o["imm_scheme"] == s for o in mine) for s in ("none", "classical", "hash")},
                     "trapdoored": sum(o["imm_trapdoor"] for o in mine)})
        orgs += mine
    stem = Path(folder) / ("%s-s%d" % (arm, seed))
    write(stem, ".config.json", json.dumps(config(arm, seed), indent=1))
    write(stem, ".report.md", "# HCS net world\n")
    for suffix, records in ((".organisms.jsonl", orgs), (".trapdoors.jsonl", ledger), (".jsonl", gens)):
        write(stem, suffix, "".join(json.dumps(rec) + "\n" for rec in records))
    return gens, orgs, ledger


def write(stem, suffix, text):
    Path(str(stem) + suffix).write_text(text, encoding="utf-8")


def made_up_study(folder, seeds=SEEDS):
    """All 140 runs, made up: vertical s9 dies out at generation 10, both s8 collapses at 12 and dies out at 20,
    both s11 collapses at 22, and horizontal s7 collapses at 3 and dies out at 4."""
    special = {("vertical", 9): {"last": 10}, ("both", 8): {"collapse_from": 12, "last": 20},
               ("both", 11): {"collapse_from": 22, "breach": 0.9}, ("horizontal", 7): {"collapse_from": 3, "last": 4}}
    Path(folder).mkdir(parents=True, exist_ok=True)
    for arm in ARMS:
        for seed in seeds:
            made_up_run(folder, arm, seed, **dict({"breach": 0.3 + 0.02 * (seed % 10)}, **special.get((arm, seed), {})))


def record(gen, **counts):
    """A generation record with what breach_rate reads, its counts 0 unless given."""
    return {"gen": gen, "pop": 12, "born": 12, "attacks": 0, "breaches": 0, **counts}


def log(gens=G, **counts):
    return [record(t, **counts) for t in range(gens)]


def organism(gen, energy=10, scheme="classical", bits=12, trapdoor=False):
    return {"gen": gen, "energy": energy, "imm_scheme": scheme, "imm_bits": bits, "imm_trapdoor": trapdoor}


# ---------------------------------------------------------------- outcomes
class BreachRate(unittest.TestCase):
    def test_the_breach_rate_is_the_pilots_function_copied_unchanged(self):
        self.assertEqual(inspect.getsource(make.breach_rate), inspect.getsource(pilot.breach_rate))

    def test_the_breach_rate_is_the_pilots_on_the_same_records(self):
        varying = [record(t, attacks=10, breaches=t % 7) for t in range(G)]
        cases = {"thirty generations, rates that vary": (varying, np.mean([t % 7 / 10 for t in range(T_Q, G)])),
                 "extinct at generation 20: the nine after it count 1": (varying[:21],
                                                                          (sum(t % 7 / 10 for t in range(T_Q, 21))
                                                                           + 9) / 15),
                 "extinct before T_Q: every generation counts 1": (varying[:10], 1.0),
                 "a generation without attacks is left out": ([record(t, attacks=4, breaches=1) for t in range(G - 1)]
                                                              + [record(G - 1)], 0.25),
                 "no attack from T_Q on: nothing is left": (log(), None)}
        r = random.Random(1)
        for k in range(5):
            last = r.randint(5, G)
            cases["made up %d" % k] = ([record(t, attacks=r.randint(0, 9), breaches=r.randint(0, 9))
                                        for t in range(last)], "same")
        gens, _, _ = made_up_run(tempfile.mkdtemp(dir=self.tmp()), "both", 8, last=20, collapse_from=12)
        cases["a made-up run of both"] = (gens, "same")
        for name, (gens, expected) in cases.items():
            with self.subTest(name):
                for rec in gens:                      # breaches no more than attacks, as in a world
                    rec["breaches"] = min(rec["breaches"], rec["attacks"])
                ours, theirs = make.breach_rate(gens, T_Q, G), pilot.breach_rate(gens, T_Q, G)
                self.assertEqual(ours, theirs)
                if expected is None:
                    self.assertIsNone(ours)
                elif expected != "same":
                    self.assertAlmostEqual(ours, expected)

    def tmp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        return folder.name


class Outcomes(unittest.TestCase):
    def test_mean_energy_is_the_mean_of_thirty_generation_means_a_missing_generation_counting_0(self):
        """Ten generations of two organisms each, one that survived and one that did not, with 10 and 20: the mean is
        15 in each of the ten and 0 in the twenty after the extinction, 5 over the thirty."""
        orgs = [organism(t, energy=e) for t in range(10) for e in (10, 20)]
        self.assertAlmostEqual(make.mean_energy(orgs), 150 / 30)
        whole = [organism(t, energy=t) for t in range(G)] + [organism(t, energy=-t) for t in range(G)]
        self.assertAlmostEqual(make.mean_energy(whole), 0.0)             # a negative energy counts as it is
        uneven = [organism(0, energy=3)] + [organism(0, energy=6)] * 2 + [organism(t, energy=30) for t in range(1, G)]
        self.assertAlmostEqual(make.mean_energy(uneven), (5 + 29 * 30) / 30)   # each generation weighs the same
        self.assertEqual(make.mean_energy([]), 0.0)

    def test_final_strength_counts_half_the_bits_of_an_untrapdoored_hash_cassette_and_0_otherwise(self):
        last = [organism(29, scheme="hash", bits=44), organism(29, scheme="hash", bits=40, trapdoor=True),
                organism(29, scheme="classical", bits=64), organism(29, scheme="none", bits=0),
                organism(29, scheme="hash", bits=36)]
        earlier = [organism(28, scheme="hash", bits=64) for _ in range(5)]   # only generation 29 counts
        self.assertAlmostEqual(make.final_strength(earlier + last), (22 + 0 + 0 + 0 + 18) / 5)
        self.assertEqual(make.final_strength(earlier), 0.0)                  # extinct: no record of generation 29
        self.assertEqual(make.final_strength([]), 0.0)

    def test_protected_is_the_share_holding_untrapdoored_hash_at_44_bits_or_more(self):
        last = [organism(29, scheme="hash", bits=44), organism(29, scheme="hash", bits=48),
                organism(29, scheme="hash", bits=40), organism(29, scheme="hash", bits=44, trapdoor=True),
                organism(29, scheme="classical", bits=64)]
        self.assertAlmostEqual(make.protected([organism(28, scheme="hash", bits=64)] + last), 2 / 5)
        self.assertEqual(make.protected([organism(28, scheme="hash", bits=64)]), 0.0)   # extinct
        self.assertEqual(make.protected([]), 0.0)

    def test_a_run_is_extinct_without_a_record_of_generation_29(self):
        self.assertFalse(make.extinct(log()))
        self.assertTrue(make.extinct(log(G - 1)))
        self.assertTrue(make.extinct(log(3)))
        self.assertTrue(make.extinct([]))

    def test_a_run_collapses_at_the_first_generation_from_which_every_record_to_its_last_is_all_trapdoored(self):
        def trapdoored(gens, *spans):
            for first, last in spans:
                for rec in gens[first:last + 1]:
                    rec["trapdoored"] = rec["pop"]
            return gens

        for name, gens, expected in (
                ("from 20 to the end", trapdoored(log(trapdoored=11), (20, 29)), 20),
                ("from the first generation", trapdoored(log(trapdoored=0), (0, 29)), 0),
                ("all but the last", trapdoored(log(trapdoored=11), (5, 28)), None),
                ("never", log(trapdoored=11), None),
                ("left and reached again: the second time counts", trapdoored(log(trapdoored=0), (5, 10), (24, 29)),
                 24),
                ("from 12, then extinct after 18", trapdoored(log(19, trapdoored=3), (12, 18)), 12),
                ("one organism left, trapdoored, in the last record", trapdoored(log(trapdoored=0), (29, 29)), 29),
                ("no record", [], None)):
            with self.subTest(name):
                self.assertEqual(make.collapse(gens), expected)
        shuffled = trapdoored(log(trapdoored=11), (20, 29))
        random.Random(0).shuffle(shuffled)                          # the order in which the records come is no matter
        self.assertEqual(make.collapse(shuffled), 20)


class Statistics(unittest.TestCase):
    def test_identical_samples_give_p_1(self):
        x = [0.5, 0.7, 0.9, 0.6]
        self.assertEqual(make.perm_two_sided(x, list(x), reps=500), 1.0)
        self.assertEqual(make.perm_two_sided([0.3] * 6, [0.3] * 6, reps=500), 1.0)

    def test_clearly_separated_samples_give_a_small_p(self):
        p = make.perm_two_sided([0.1, 0.12, 0.15, 0.11, 0.13] * 4, [0.9, 0.95, 0.85, 0.92, 0.88] * 4, reps=2000)
        self.assertLess(p, 0.001)
        self.assertGreaterEqual(p, 1 / 2001)                         # never 0: the split seen counts

    def test_the_permutation_p_is_deterministic_for_a_seed(self):
        r = np.random.default_rng(5)
        x, y = r.normal(0, 1, 20), r.normal(0.4, 1, 20)
        self.assertEqual(make.perm_two_sided(x, y, reps=3000), make.perm_two_sided(x, y, reps=3000))
        self.assertEqual(make.perm_two_sided(x, y, reps=3000, seed=9), make.perm_two_sided(x, y, reps=3000, seed=9))
        self.assertNotEqual(make.perm_two_sided(x, y, reps=3000, seed=0), make.perm_two_sided(x, y, reps=3000, seed=9))

    def test_the_permutation_p_is_hits_plus_one_over_splits_plus_one(self):
        """The splits counted again here, from the same generator: a hit is a split whose means differ by at least
        the observed difference less 1e-12. The 100,000 splits and seed 0 are the defaults."""
        r = np.random.default_rng(3)
        x, y = list(r.normal(0, 1, 20)), list(r.normal(0.5, 1, 20))
        for reps, seed in ((4000, 0), (4000, 1)):
            rng, pool = np.random.default_rng(seed), np.array(x + y)
            obs = abs(np.mean(x) - np.mean(y))
            hits = 0
            for _ in range(reps):
                p = rng.permutation(pool)
                hits += abs(p[:20].mean() - p[20:].mean()) >= obs - 1e-12
            self.assertEqual(make.perm_two_sided(x, y, reps=reps, seed=seed), (hits + 1) / (reps + 1))
        defaults = inspect.signature(make.perm_two_sided).parameters
        self.assertEqual((defaults["reps"].default, defaults["seed"].default), (100_000, 0))

    def test_holm_on_a_known_vector(self):
        """Sorted upward the six are 0.005, 0.01, 0.02, 0.03, 0.04, 0.5; times 6, 5, 4, 3, 2, 1 they are 0.03, 0.05,
        0.08, 0.09, 0.08 and 0.5, and none may be smaller than the one before: 0.04's becomes 0.09."""
        adjusted = make.holm([0.01, 0.04, 0.03, 0.005, 0.5, 0.02])
        for got, want in zip(adjusted, [0.05, 0.09, 0.09, 0.03, 0.5, 0.08]):
            self.assertAlmostEqual(got, want)
        self.assertEqual(make.holm([0.3, 0.2, 0.9, 0.04, 0.5, 0.6]), [1.0, 1.0, 1.0, 0.24, 1.0, 1.0])   # capped at 1
        self.assertEqual(make.holm([0.0] * 6), [0.0] * 6)


# ---------------------------------------------------------------- output 0, the checks
class Checks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.study = Path(cls.tmp.name) / "study"
        made_up_study(cls.study)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def copy(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        shutil.copytree(self.study, Path(folder.name) / "study")
        return Path(folder.name) / "study"

    def test_a_complete_made_up_study_passes_every_check(self):
        problems, programs = make.checks(self.study)
        self.assertEqual(problems, [])
        self.assertEqual(programs, tuple(PROGRAMS[p] for p in ("pill.py", "world_net.py", "immune.py",
                                                               "immune_world.py")))

    def test_each_kind_of_inconsistency_is_caught(self):
        def edit(suffix, change):
            """A change to one file of a run, applied to every record (or to the config, a dict)."""
            def apply(folder, name):
                path = folder / (name + suffix)
                if suffix == ".config.json":
                    c = json.loads(path.read_text(encoding="utf-8"))
                    change(c)
                    path.write_text(json.dumps(c), encoding="utf-8")
                else:
                    records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
                    records = change(records)
                    path.write_text("".join(json.dumps(rec) + "\n" for rec in records), encoding="utf-8")
            return apply

        def at(t, field, delta):
            """Change `field` by `delta` in the records of generation `t` (the first organism's, for organisms)."""
            def change(records):
                for rec in records:
                    if rec["gen"] == t:
                        rec[field] += delta
                        break
                return records
            return change

        def drop_line(records):
            return records[1:]

        def accept_one(records):
            refused = next(line for line in records if not line["accepted"])
            refused["accepted"] = True
            return records

        cases = {
            "a missing file": ("both-s9", lambda folder, name: (folder / (name + ".report.md")).unlink(),
                               r"both-s9\.report\.md"),
            "a missing generation log": ("peace-s26", lambda folder, name: (folder / (name + ".jsonl")).unlink(),
                                         r"peace-s26\.jsonl"),
            "another attack rate": ("both-s10", edit(".config.json", lambda c: c["immune"].update(attack_rate=0.3)),
                                    r"attack_rate"),
            "another upkeep": ("fixed-s7", edit(".config.json", lambda c: c["immune"].update(upkeep=0.05)),
                               r"upkeep"),
            "another world": ("sham-s12", edit(".config.json", lambda c: c.update(steps=100)), r"steps"),
            "another depth cap": ("none-s20", edit(".config.json", lambda c: c.update(max_layers=4)), r"max_layers"),
            "another seed": ("vertical-s13", edit(".config.json", lambda c: c.update(seed=14)), r"seed"),
            "another arm": ("horizontal-s15", edit(".config.json", lambda c: c["immune"].update(arm="both")),
                            r"arm"),
            "uncommitted code": ("both-s7", edit(".config.json", lambda c: c["code"].update(committed=False)),
                                 r"committed"),
            "another version of a program": ("none-s8", edit(".config.json",
                                                             lambda c: c["code"].update({"immune.py": "5" * 40})),
                                             r"versions of the four programs"),
            "the organisms' attacks do not add up": ("vertical-s7", edit(".organisms.jsonl", at(16, "attacked", 1)),
                                                     r"attacked.*attacks"),
            "the organisms' breaches do not add up": ("both-s7", edit(".jsonl", at(3, "breaches", -1)),
                                                      r"breached.*breaches"),
            "the sink does not add up": ("fixed-s21", edit(".organisms.jsonl", at(25, "imm_loss", 2)),
                                         r"imm_loss.*sink"),
            "the immune costs do not add up": ("sham-s7", edit(".jsonl", at(0, "imm_costs", 1)),
                                               r"imm_cost.*imm_costs"),
            "the forged installs do not add up": ("horizontal-s8", edit(".jsonl", at(29, "forgeries_accepted", 1)),
                                                  r"forged_installed.*forgeries_accepted"),
            "a ledger line missing": ("both-s14", edit(".trapdoors.jsonl", drop_line), r"ledger lines.*forgeries"),
            "a ledger line accepted too many": ("sham-s16", edit(".trapdoors.jsonl", accept_one),
                                                r"accepted.*forgeries_accepted"),
            "a log cut short without an extinction": ("none-s11", edit(".jsonl", lambda recs: recs[:17]),
                                                      r"ends at generation 16 with born 3"),
            "an offer without a channel": ("vertical-s19", edit(".jsonl", at(4, "offers", 1)), r"offers.*without"),
            "an install without a channel": ("peace-s19", edit(".jsonl", at(4, "installs", 1)), r"installs.*without"),
            "a ledger line without a channel": ("fixed-s18", lambda folder, name: (folder / (name + ".trapdoors.jsonl"))
                                                .write_text(json.dumps({"gen": 2, "accepted": False}) + "\n"),
                                                r"ledger"),
            "a channel cost without a channel": ("none-s7", edit(".organisms.jsonl", at(6, "imm_cost", 1)),
                                                 r"channel cost"),
            "an attack in peace": ("peace-s7", edit(".jsonl", at(2, "attacks", 1)), r"attacks.*peace"),
            "a fixed organism off the fixed cassette": ("fixed-s9", edit(".organisms.jsonl", at(9, "imm_bits", -4)),
                                                        r"hash at 44"),
        }
        for kind, (name, change, said) in cases.items():
            with self.subTest(kind):
                folder = self.copy()
                change(folder, name)
                problems, _ = make.checks(folder)
                self.assertTrue(problems, "not caught")
                self.assertTrue(any(name in p and re.search(said, p) for p in problems), problems[:5])


# ---------------------------------------------------------------- the command line
class CommandLine(unittest.TestCase):
    def root(self):
        """A folder that holds a copy of the script in docs/, as the repository does: it reads data/evolve4/ and
        draws docs/img/evolve4.png next to it."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        here = Path(folder.name)
        (here / "docs" / "img").mkdir(parents=True)
        shutil.copy(REPO / "docs" / "make_evolve4.py", here / "docs")
        return here

    def outputs(self, text):
        """The numbers of the outputs printed, in the order printed: lines that begin 'N. '."""
        return [int(m.group(1)) for m in re.finditer(r"^(\d+)\. ", text, re.M)]

    def test_try_runs_every_output_on_made_up_runs_and_says_first_that_nothing_is_a_result(self):
        here = self.root()
        tried = here / "made-up"
        tried.mkdir()
        for arm in ARMS:
            for seed in (101, 102, 103):
                made_up_run(tried, arm, seed, **({"collapse_from": 18} if (arm, seed) == ("both", 102) else
                                                 {"last": 9} if (arm, seed) == ("sham", 103) else {}))
        done = run(here / "docs" / "make_evolve4.py", ["--try", tried], cwd=here, timeout=600)
        first = done.stdout.splitlines()[0]
        self.assertRegex(first, r"(?i)nothing below is a result")
        self.assertEqual(self.outputs(done.stdout), list(range(0, 14 if CAN_DRAW else 13)), done.stdout[-3000:])
        self.assertIn("skipped", done.stdout.split("\n1. ")[0])          # output 0's checks are not made
        self.assertFalse((here / "docs" / "img" / "evolve4.png").exists())   # never the study's figure
        if CAN_DRAW:
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertTrue((tried / "evolve4.png").exists())
        else:                                          # every number is printed before the figure
            self.assertIn("No module named 'matplotlib'", done.stderr)

    def test_try_never_reads_the_studys_own_runs(self):
        here = self.root()
        made_up_study(here / "data" / "evolve4", seeds=(7,))
        for given in (here / "data" / "evolve4", here / "data" / ".." / "data" / "evolve4"):
            with self.subTest(str(given)):
                done = run(here / "docs" / "make_evolve4.py", ["--try", given], cwd=here, timeout=120)
                self.assertNotEqual(done.returncode, 0)
                self.assertRegex(done.stderr, r"never data/evolve4/")
                self.assertEqual(done.stdout, "")
        self.assertFalse((here / "data" / "evolve4" / "evolve4.png").exists())

    def test_the_study_on_a_complete_made_up_set_passes_its_checks_and_prints_every_output(self):
        here = self.root()
        made_up_study(here / "data" / "evolve4")
        done = run(here / "docs" / "make_evolve4.py", cwd=here, timeout=600)
        self.assertRegex(done.stdout.splitlines()[0], r"^0\. Checks passed")
        self.assertEqual(self.outputs(done.stdout), list(range(0, 14 if CAN_DRAW else 13)), done.stdout[-3000:])
        self.assertIn("PRIMARY", done.stdout)
        if CAN_DRAW:
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertTrue((here / "docs" / "img" / "evolve4.png").exists())
        else:
            self.assertIn("No module named 'matplotlib'", done.stderr)

    def test_the_study_stops_before_anything_is_computed_when_a_check_fails(self):
        here = self.root()
        made_up_study(here / "data" / "evolve4")
        (here / "data" / "evolve4" / "both-s17.trapdoors.jsonl").unlink()
        done = run(here / "docs" / "make_evolve4.py", cwd=here, timeout=600)
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("both-s17.trapdoors.jsonl", done.stderr)
        self.assertRegex(done.stderr, r"(?i)checks failed")
        self.assertEqual(self.outputs(done.stdout), [])                  # nothing computed, nothing printed

    def test_a_tested_run_without_a_breach_rate_stops_the_analysis(self):
        here = self.root()
        tried = here / "made-up"
        tried.mkdir()
        for arm in ARMS:
            made_up_run(tried, arm, 101)
        gens = [json.loads(line) for line in (tried / "fixed-s101.jsonl").read_text().splitlines()]
        for rec in gens:
            if rec["gen"] >= T_Q:
                rec["attacks"] = rec["breaches"] = 0
        (tried / "fixed-s101.jsonl").write_text("".join(json.dumps(rec) + "\n" for rec in gens))
        done = run(here / "docs" / "make_evolve4.py", ["--try", tried], cwd=here, timeout=600)
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("fixed-s101", done.stderr)
        self.assertEqual(self.outputs(done.stdout), [0])                 # stopped before output 1

    def test_power_prints_six_lines(self):
        done = run(REPO / "docs" / "make_evolve4.py", ["--power"], cwd=REPO, timeout=600)
        self.assertEqual(done.returncode, 0, done.stderr)
        lines = done.stdout.splitlines()
        self.assertEqual(len(lines), 6, done.stdout)
        for line, d in zip(lines, ("0.50", "0.65", "0.80", "0.90", "1.00", "1.10")):
            self.assertRegex(line, r"\b%s\b.*\b(0\.\d{3}|1\.000)\b" % re.escape(d))


class Power(unittest.TestCase):
    def test_the_power_is_the_share_of_trials_detected(self):
        """No difference is detected about as often as alpha; three standard deviations, almost always. The same
        generator gives the same figures."""
        shares = make.power(diffs=(0.0, 3.0), trials=200, splits=300)
        self.assertLess(shares[0], 0.12)
        self.assertGreater(shares[1], 0.95)
        self.assertEqual(make.power(diffs=(0.8,), trials=30, splits=200), make.power(diffs=(0.8,), trials=30,
                                                                                    splits=200))
        defaults = inspect.signature(make.power).parameters
        self.assertEqual({k: defaults[k].default for k in ("diffs", "trials", "n", "splits", "seed")},
                         {"diffs": (0.5, 0.65, 0.8, 0.9, 1.0, 1.1), "trials": 1000, "n": 20, "splits": 2000,
                          "seed": 0})


if __name__ == "__main__":
    unittest.main()
