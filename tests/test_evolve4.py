"""evolve-4's planned analysis, docs/make_evolve4.py, and the script that makes the study's runs, docs/run_evolve4.py.

No world runs in these tests. The analysis reads made-up runs, written here with numbers that add up as a world's
do; the runner's worlds are stand-ins that write files or fail, and its git is a repository made for the test.
"""
import contextlib
import dataclasses
import importlib.util
import inspect
import io
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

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
runner = script("run_evolve4")
CAN_DRAW = importlib.util.find_spec("matplotlib") is not None
PLAN = ["pill.py", "world_net.py", "immune.py", "immune_world.py", "docs/EVOLVE4.md", "docs/make_evolve4.py",
        "docs/run_evolve4.py"]
KEPT = (".config.json", ".organisms.jsonl", ".trapdoors.jsonl", ".report.md", ".jsonl")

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


def stub_matplotlib(folder, working):
    """A stand-in for matplotlib, to put on PYTHONPATH: one that cannot be imported (`working` false), as on an
    interpreter without it; or one that draws nothing and writes a placeholder figure, so that every output can be
    tried where the real library is missing. Returns the folder to put on the path."""
    package = Path(folder) / "matplotlib"
    package.mkdir(parents=True)
    if not working:
        (package / "__init__.py").write_text('raise ImportError("No module named \'matplotlib\' (a stand-in)")\n')
        return Path(folder)
    (package / "__init__.py").write_text("def use(*args, **kwargs):\n    pass\n")
    (package / "pyplot.py").write_text('''from pathlib import Path


class Anything:
    """Takes any call, attribute or item, and gives itself back; unpacked, it is two empty lists."""
    def __getattr__(self, name):
        return self

    def __call__(self, *args, **kwargs):
        return self

    def __getitem__(self, key):
        return self

    def __iter__(self):
        return iter([[], []])


class Figure(Anything):
    def savefig(self, path, **kwargs):
        Path(path).write_bytes(b"a stand-in figure\\n")


rcParams = {}


def subplots(*args, **kwargs):
    return Figure(), (Anything(), Anything())


def close(*args, **kwargs):
    pass
''')
    return Path(folder)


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


class Plan(unittest.TestCase):
    def test_the_constants_are_the_plans(self):
        self.assertEqual((make.G, make.T_Q, list(make.SEEDS), make.REPS, make.RESAMPLES, make.ALPHA),
                         (30, 15, list(range(7, 27)), 100_000, 10_000, 0.05))
        self.assertEqual((make.ARMS, make.CHANNEL, make.CAREFUL), (ARMS, CHANNEL, 44))
        self.assertEqual(make.PRIMARY, ("both", "vertical", "breach rate"))
        self.assertEqual(make.SECONDARY, (("both", "sham", "breach rate"), ("vertical", "none", "breach rate"),
                                          ("horizontal", "none", "breach rate"), ("both", "fixed", "breach rate"),
                                          ("both", "fixed", "mean energy"),
                                          ("vertical", "peace", "final mean effective strength")))
        self.assertEqual(make.OUTCOME, {"breach rate": "breach", "mean energy": "energy",
                                        "final mean effective strength": "strength"})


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

    def test_the_pooled_standard_deviation_is_the_textbooks(self):
        """x = 1, 2, 3, 4 and y = 2, 4, 6: squares about the means 5 and 8, over 3 + 2 degrees of freedom: 2.6."""
        self.assertAlmostEqual(make.pooled_sd([1, 2, 3, 4], [2, 4, 6]), 2.6 ** 0.5)
        self.assertAlmostEqual(make.pooled_sd([0.5, 0.5, 0.5], [0.1, 0.3]), (0.02 / 3) ** 0.5)
        self.assertIsNone(make.pooled_sd([1], [2, 3]))

    def test_the_bootstrap_interval_is_the_percentiles_of_differences_of_resampled_means(self):
        """Counted again by hand: x's 10,000 resamples, then y's, as indices from default_rng(0); the difference of
        their means; and the linear percentiles 2.5 and 97.5 of the differences, sorted."""
        r = np.random.default_rng(11)
        x, y = list(r.uniform(0, 1, 20)), list(r.uniform(0.2, 1, 20))
        rng = np.random.default_rng(0)
        ix, iy = rng.integers(0, 20, size=(10_000, 20)), rng.integers(0, 20, size=(10_000, 20))
        d = sorted(sum(x[i] for i in a) / 20 - sum(y[j] for j in b) / 20 for a, b in zip(ix.tolist(), iy.tolist()))

        def percentile(q):
            at = q / 100 * (len(d) - 1)
            low = int(at)
            return d[low] + (d[low + 1] - d[low]) * (at - low)

        low, high = make.bootstrap(x, y)
        self.assertAlmostEqual(low, percentile(2.5), places=12)
        self.assertAlmostEqual(high, percentile(97.5), places=12)
        self.assertEqual(make.bootstrap(x, y), (low, high))                  # default_rng(0), every time

    def test_holm_on_a_known_vector(self):
        """Sorted upward the six are 0.005, 0.01, 0.02, 0.03, 0.04, 0.5; times 6, 5, 4, 3, 2, 1 they are 0.03, 0.05,
        0.08, 0.09, 0.08 and 0.5, and none may be smaller than the one before: 0.04's becomes 0.09."""
        adjusted = make.holm([0.01, 0.04, 0.03, 0.005, 0.5, 0.02])
        for got, want in zip(adjusted, [0.05, 0.09, 0.09, 0.03, 0.5, 0.08]):
            self.assertAlmostEqual(got, want)
        self.assertEqual(make.holm([0.3, 0.2, 0.9, 0.04, 0.5, 0.6]), [1.0, 1.0, 1.0, 0.24, 1.0, 1.0])   # capped at 1
        self.assertEqual(make.holm([0.0] * 6), [0.0] * 6)


# ---------------------------------------------------------------- output 7, the forgeries
def forged(scheme, trapdoored, broke, accepted, gen=20):
    """A ledger line with what output 7 reads."""
    return {"gen": gen, "round": 0, "tag": "0" * 16, "recipient": "a", "impersonated": "b",
            "impersonated_scheme": scheme, "impersonated_bits": 44, "impersonated_trapdoored": trapdoored,
            "broke": broke, "accepted": accepted}


class Forgeries(unittest.TestCase):
    LINES = ([forged("hash", True, True, True)] * 3 + [forged("hash", True, True, False)] * 2      # the trapdoor
             + [forged("hash", False, True, True)] + [forged("hash", False, False, False)] * 4   # hash's own bits
             + [forged("classical", False, True, True)] * 5 + [forged("classical", True, True, False)]
             + [forged("none", False, True, False)] * 2
             + [forged("classical", False, False, True)])                                         # though not broken

    def test_the_forgeries_are_counted_in_a_table_of_scheme_by_trapdoored_with_its_margins(self):
        """Each cell: forged offers, keys broken, accepted, accepted though not broken. A forgery in the name of a
        trapdoored hash member is told apart from one in the name of an untrapdoored one."""
        table = make.forgeries(self.LINES)
        self.assertEqual(set(table), {(s, t) for s in ("none", "classical", "hash", "all")
                                      for t in (False, True, "all")})
        for cell, counts in {("hash", True): (5, 5, 3, 0), ("hash", False): (5, 1, 1, 0),
                             ("classical", False): (6, 5, 6, 1), ("classical", True): (1, 1, 0, 0),
                             ("none", False): (2, 2, 0, 0), ("none", True): (0, 0, 0, 0),
                             ("hash", "all"): (10, 6, 4, 0), ("classical", "all"): (7, 6, 6, 1),
                             ("none", "all"): (2, 2, 0, 0), ("all", False): (13, 8, 7, 1),
                             ("all", True): (6, 6, 3, 0), ("all", "all"): (19, 14, 10, 1)}.items():
            with self.subTest(cell=cell):
                self.assertEqual(table[cell], counts)
        self.assertEqual(make.forgeries([])["all", "all"], (0, 0, 0, 0))

    def test_the_table_is_printed_scheme_by_row_and_trapdoored_by_column(self):
        rows = {line.split()[0]: [int(n) for n in line.split()[1:]]
                for line in make.forgery_lines(make.forgeries(self.LINES))
                if line.split() and line.split()[0] in ("none", "classical", "hash", "all")}
        self.assertEqual(rows, {"none": [2, 2, 0, 0, 0, 0, 0, 0, 2, 2, 0, 0],
                                "classical": [6, 5, 6, 1, 1, 1, 0, 0, 7, 6, 6, 1],
                                "hash": [5, 1, 1, 0, 5, 5, 3, 0, 10, 6, 4, 0],
                                "all": [13, 8, 7, 1, 6, 6, 3, 0, 19, 14, 10, 1]})
        head = make.forgery_lines(make.forgeries(self.LINES))[0]
        self.assertLess(head.index("not trapdoored"), head.index(" trapdoored", head.index("not trapdoored") + 4))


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
            "an organism record missing": ("both-s12", edit(".organisms.jsonl",
                                                            lambda recs: [o for o in recs if o["id"] != "005-0001"]),
                                           r"2 organism records, its pop is 3"),
            "a generation record repeated": ("sham-s20", edit(".jsonl", lambda recs: recs[:8] + recs[7:]),
                                             r"not generations 0 to \d+, each once and in order"),
            "a generation record missing in between": ("none-s22", edit(".jsonl",
                                                                        lambda recs: recs[:12] + recs[13:]),
                                                       r"not generations 0 to \d+, each once and in order"),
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

    def drawing(self):
        """The environment a run gets: the real matplotlib where this interpreter has it, else the stand-in that
        draws nothing, so that every output is tried either way."""
        if CAN_DRAW:
            return {}
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        return {"PYTHONPATH": str(stub_matplotlib(folder.name, working=True))}

    def blocked(self):
        """The environment of an interpreter without matplotlib."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        return {"PYTHONPATH": str(stub_matplotlib(folder.name, working=False))}

    def test_try_runs_every_output_on_made_up_runs_and_says_first_that_nothing_is_a_result(self):
        here = self.root()
        tried = here / "made-up"
        tried.mkdir()
        for arm in ARMS:
            for seed in (101, 102, 103):
                made_up_run(tried, arm, seed, **({"collapse_from": 18} if (arm, seed) == ("both", 102) else
                                                 {"last": 9} if (arm, seed) == ("sham", 103) else {}))
        done = run(here / "docs" / "make_evolve4.py", ["--try", tried], cwd=here, timeout=600, env=self.drawing())
        self.assertEqual(done.returncode, 0, done.stderr)
        first = done.stdout.splitlines()[0]
        self.assertRegex(first, r"(?i)nothing below is a result")
        self.assertEqual(self.outputs(done.stdout), list(range(0, 14)), done.stdout[-3000:])
        self.assertIn("skipped", done.stdout.split("\n1. ")[0])          # output 0's checks are not made
        seven = done.stdout.split("\n7. ")[1].split("\n8. ")[0]
        self.assertEqual(seven.count("not trapdoored"), 6)              # a table for each channel arm and period
        self.assertTrue((tried / "evolve4.png").exists())                # its figure goes into DIR,
        self.assertFalse((here / "docs" / "img" / "evolve4.png").exists())   # never over the study's

    def test_try_never_reads_the_studys_own_runs_nor_draws_over_its_figure(self):
        """By identity, however the folder is spelled: a path through '..', a link, and on a volume that ignores
        case the same name in capitals; and a DIR whose evolve4.png would be docs/img/evolve4.png."""
        here = self.root()
        made_up_study(here / "data" / "evolve4", seeds=(7,))
        (here / "alias").symlink_to(here / "data" / "evolve4")
        elsewhere = here / "elsewhere"
        elsewhere.mkdir()
        (elsewhere / "evolve4.png").symlink_to(here / "docs" / "img" / "evolve4.png")
        refused = {r"never data/evolve4/": [here / "data" / "evolve4", here / "data" / ".." / "data" / "evolve4",
                                            here / "alias"],
                   r"the study's figure": [here / "docs" / "img", here / "docs" / ".." / "docs" / "img", elsewhere]}
        if (here / "data" / "EVOLVE4").exists():                      # this volume ignores case, as macOS's does
            refused[r"never data/evolve4/"].append(here / "data" / "EVOLVE4")
            refused[r"the study's figure"].append(here / "docs" / "IMG")
        for said, folders in refused.items():
            for given in folders:
                with self.subTest(given=str(given)):
                    done = run(here / "docs" / "make_evolve4.py", ["--try", given], cwd=here, timeout=120,
                               env=self.drawing())
                    self.assertNotEqual(done.returncode, 0)
                    self.assertRegex(done.stderr, said)
                    self.assertEqual(done.stdout, "")
        self.assertFalse((here / "data" / "evolve4" / "evolve4.png").exists())
        self.assertFalse((here / "docs" / "img" / "evolve4.png").exists())

    def test_without_matplotlib_the_script_stops_before_it_reads_anything(self):
        """It imports matplotlib first: the study's folder here is incomplete and its checks would fail, but the
        script stops before them, and before --try reads a run. The module itself, and --power, never need it."""
        here = self.root()
        made_up_study(here / "data" / "evolve4", seeds=(7,))
        tried = here / "made-up"
        tried.mkdir()
        made_up_run(tried, "both", 101)
        for args in ([], ["--try", tried]):
            with self.subTest(args=[str(a) for a in args]):
                done = run(here / "docs" / "make_evolve4.py", args, cwd=here, timeout=120, env=self.blocked())
                self.assertNotEqual(done.returncode, 0)
                self.assertRegex(done.stderr, r"matplotlib is needed.*nothing was read or computed")
                self.assertRegex(done.stderr, r"tesseract-analysis/bin/python")
                self.assertEqual(done.stdout, "")
        self.assertFalse((tried / "evolve4.png").exists())
        imported = subprocess.run(                                   # what the tests do: import the module
            [sys.executable, "-c", "import importlib.util, sys; s = importlib.util.spec_from_file_location('m', "
             "sys.argv[1]); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); "
             "print('matplotlib' in sys.modules)", str(here / "docs" / "make_evolve4.py")],
            capture_output=True, text=True, timeout=120, env=dict(os.environ, **self.blocked()))
        self.assertEqual((imported.returncode, imported.stdout.strip()), (0, "False"), imported.stderr)

    def test_the_study_on_a_complete_made_up_set_passes_its_checks_and_prints_every_output(self):
        here = self.root()
        made_up_study(here / "data" / "evolve4")
        done = run(here / "docs" / "make_evolve4.py", cwd=here, timeout=600, env=self.drawing())
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertRegex(done.stdout.splitlines()[0], r"^0\. Checks passed")
        self.assertEqual(self.outputs(done.stdout), list(range(0, 14)), done.stdout[-3000:])
        self.assertIn("PRIMARY", done.stdout)
        self.assertTrue((here / "docs" / "img" / "evolve4.png").exists())

    def test_the_study_stops_before_anything_is_computed_when_a_check_fails(self):
        here = self.root()
        made_up_study(here / "data" / "evolve4")
        (here / "data" / "evolve4" / "both-s17.trapdoors.jsonl").unlink()
        done = run(here / "docs" / "make_evolve4.py", cwd=here, timeout=600, env=self.drawing())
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
        done = run(here / "docs" / "make_evolve4.py", ["--try", tried], cwd=here, timeout=600, env=self.drawing())
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("fixed-s101", done.stderr)
        self.assertEqual(self.outputs(done.stdout), [0])                 # stopped before output 1

    def test_power_prints_six_lines(self):
        """With no matplotlib to import: --power never needs it."""
        done = run(REPO / "docs" / "make_evolve4.py", ["--power"], cwd=REPO, timeout=600, env=self.blocked())
        self.assertEqual(done.returncode, 0, done.stderr)
        lines = done.stdout.splitlines()
        self.assertEqual(len(lines), 6, done.stdout)
        for line, d in zip(lines, ("0.50", "0.65", "0.80", "0.90", "1.00", "1.10")):
            self.assertRegex(line, r"\b%s\b.*\b(0\.\d{3}|1\.000)\b" % re.escape(d))


class Figure(unittest.TestCase):
    def test_the_figure_draws_the_six_attacked_arms_and_names_peace_in_its_legend(self):
        """Six arms are drawn in the upper panel, peace is named in the legend as having no attacker, the channel
        arms' trapdoored shares are drawn below, and both panels run from -0.03 to 1.03, so that lines at 0 and 1
        are not clipped."""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name)
        for arm in ARMS:
            made_up_run(folder, arm, 101)
        runs = make.load(folder, make.runs_in(folder))
        plt, fig, ax, bx = mock.MagicMock(), mock.MagicMock(), mock.MagicMock(), mock.MagicMock()
        plt.subplots.return_value = (fig, (ax, bx))
        ax.get_legend_handles_labels.return_value = ([], [])
        make.figure(runs, folder / "f.png", plt)
        drawn = [(c.kwargs["label"], len(c.args[0])) for c in ax.plot.call_args_list]
        self.assertEqual(drawn, [("%s (1 runs)" % arm, 30) for arm in ARMS[:-1]] + [("peace: no attacker", 0)])
        self.assertEqual(len(bx.plot.call_args_list), 3)
        ax.set_ylim.assert_called_once_with(-0.03, 1.03)
        bx.set_ylim.assert_called_once_with(-0.03, 1.03)
        ax.axvline.assert_called_once()
        self.assertEqual(ax.axvline.call_args.args[0], T_Q - 0.5)                      # T_Q marked
        self.assertEqual(fig.savefig.call_args.args[0], folder / "f.png")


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


# ---------------------------------------------------------------- the runner
def git(folder, *args):
    done = subprocess.run(["git", "-C", str(folder)] + list(args), capture_output=True, text=True)
    if done.returncode != 0:
        raise AssertionError("git %s: %s" % (" ".join(args), done.stderr))
    return done.stdout


def repository(folder, files=PLAN, commit=True):
    """A git repository in `folder` holding `files`, each a line of text, committed unless `commit` is false."""
    folder = Path(folder)
    git(folder.parent, "init", "-q", str(folder))
    git(folder, "config", "user.name", "test")
    git(folder, "config", "user.email", "test@example.invalid")
    git(folder, "config", "commit.gpgsign", "false")
    for name in files:
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text("%s as it stands\n" % name, encoding="utf-8")
    if commit:
        git(folder, "add", "--", *files)
        git(folder, "commit", "-q", "-m", "the plan")
    return folder


def world_files(out, arm, report=True, extra=()):
    """What a world of `arm` writes in `out`: its five files (the report only if `report`), with something in each,
    and its bulk folders, net_pop and net_dead, each with a genome in it. `extra` names more files to write."""
    out = Path(out)
    for name, text in (("net_config-immune-%s.json" % arm, '{"arm": "%s"}' % arm),
                       ("net_organisms-immune-%s.jsonl" % arm, '{"gen": 0, "id": "a"}\n'),
                       ("net_trapdoors-immune-%s.jsonl" % arm, ""),
                       ("net_world-immune-%s.jsonl" % arm, '{"gen": 0}\n{"gen": 1}\n')) + tuple(
                           (name, "x") for name in extra):
        (out / name).write_text(text, encoding="utf-8")
    for bulk in ("net_pop-immune-%s/gen001" % arm, "net_dead-immune-%s" % arm):
        (out / bulk).mkdir(parents=True)
        (out / bulk / "001-0001.json").write_text("{}", encoding="utf-8")
    if report:
        (out / ("net_report-immune-%s.md" % arm)).write_text("# report\n", encoding="utf-8")


class Stand:
    """A stand-in for world_net.py: it writes what a world would, or fails, as told; and counts its launches."""

    def __init__(self, fail=lambda arm, seed, attempt: False):
        self.fail, self.launched = fail, []

    def __call__(self, arm, seed, out):
        self.launched.append((arm, seed))
        attempt = self.launched.count((arm, seed))
        if self.fail(arm, seed, attempt):
            (Path(out) / ("net_config-immune-%s.json" % arm)).write_text("{}", encoding="utf-8")   # killed early
            return 1
        world_files(out, arm)
        return 0


def notes(batch):
    return [json.loads(line) for line in batch.status.read_text(encoding="utf-8").splitlines()]


class Runner(unittest.TestCase):
    def folder(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return Path(tmp.name)

    def batch(self, launch, backup=False, root=None):
        """A batch in a repository made for the test, its plan committed, begun as run_all begins one; what it would
        print on the terminal is kept in b.out."""
        root = root or repository(self.folder() / "repo")
        b = runner.Batch(root, backup=backup, launch=launch)
        b.out = io.StringIO()
        b.runs.mkdir(parents=True, exist_ok=True)
        b.data.mkdir(parents=True, exist_ok=True)
        b.begin()
        return b

    def test_the_runner_refuses_to_start_unless_its_seven_files_are_committed_as_they_stand(self):
        self.assertEqual(runner.PLAN, PLAN)
        here = repository(self.folder() / "repo", commit=False)
        self.assertRegex(runner.refusal(here), r"the plan comes before the runs")        # in no commit yet
        git(here, "add", "--", *PLAN)
        self.assertRegex(runner.refusal(here), r"docs/EVOLVE4\.md")                       # added, not committed
        git(here, "commit", "-q", "-m", "the plan")
        self.assertIsNone(runner.refusal(here))                                           # committed as it stands
        (here / "immune_world.py").write_text("changed\n", encoding="utf-8")
        self.assertRegex(runner.refusal(here), r"immune_world\.py")                       # changed since
        git(here, "checkout", "--", "immune_world.py")
        self.assertIsNone(runner.refusal(here))
        git(here, "rm", "-q", "--cached", "docs/make_evolve4.py")
        self.assertRegex(runner.refusal(here), r"docs/make_evolve4\.py")                  # no longer in git
        self.assertIsNotNone(runner.refusal(self.folder()))                               # no repository at all
        other = repository(self.folder() / "other", files=PLAN[:-1])                       # one never added
        self.assertRegex(runner.refusal(other), r"the plan comes before the runs")

    def test_the_runner_stops_before_anything_runs_when_it_refuses(self):
        here = repository(self.folder() / "repo", commit=False)
        shutil.copy(REPO / "docs" / "run_evolve4.py", here / "docs" / "run_evolve4.py")
        done = run(here / "docs" / "run_evolve4.py", cwd=here, timeout=120)
        self.assertNotEqual(done.returncode, 0)
        self.assertRegex(done.stderr, r"the plan comes before the runs")
        self.assertFalse((here / "runs").exists())
        self.assertFalse((here / "data").exists())

    def test_the_queue_goes_seed_by_seed_so_the_seven_arms_advance_together(self):
        self.assertEqual(len(runner.JOBS), 140)
        self.assertEqual(len(set(runner.JOBS)), 140)
        for k in range(20):
            self.assertEqual(runner.JOBS[7 * k:7 * k + 7], [(arm, 7 + k) for arm in ARMS])

    def test_eight_runs_at_a_time_unless_evolve4_workers_says_another_number(self):
        self.assertEqual(runner.workers({}), 8)
        self.assertEqual(runner.workers({"EVOLVE4_WORKERS": ""}), 8)
        self.assertEqual(runner.workers({"EVOLVE4_WORKERS": "3"}), 3)
        self.assertEqual(runner.workers({"EVOLVE4_WORKERS": "0"}), 1)

    def test_each_world_is_the_plans_line_with_one_thread(self):
        """The command is the line of docs/EVOLVE4.md, Design, with the arm, the seed and the run's own folder; and
        its linear algebra has one thread, the macOS library's too."""
        line = re.search(r"```\n(python3 world_net\.py .*?)```", (REPO / "docs" / "EVOLVE4.md").read_text("utf-8"),
                         re.S).group(1).split()
        out = Path("/somewhere/runs/evolve4/both-s12")
        made = runner.command("both", 12, out)
        self.assertEqual(made[0], sys.executable)
        self.assertEqual(Path(made[1]).name, "world_net.py")
        planned = [{"ARM": "both", "SEED": "12", "runs/evolve4/ARM-sSEED": str(out)}.get(t, t) for t in line[2:]]
        self.assertEqual(made[2:], planned)
        self.assertEqual(runner.ONE_THREAD, {"OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1",
                                             "MKL_NUM_THREADS": "1", "VECLIB_MAXIMUM_THREADS": "1"})
        with mock.patch.object(runner.subprocess, "run", return_value=mock.Mock(returncode=0)) as launched:
            out = self.folder()
            self.assertEqual(runner.world("fixed", 7, out), 0)
        args, kwargs = launched.call_args
        self.assertEqual(args[0], runner.command("fixed", 7, out))
        self.assertTrue(all(kwargs["env"][k] == "1" for k in runner.ONE_THREAD))
        self.assertTrue((out / "run.log").exists())                       # the world's output goes to its run.log

    def test_the_analysis_checks_for_what_the_runners_line_makes_the_world_record(self):
        """The world's own parser reads the runner's command; the settings it makes, and the immune parameters it
        resolves, are those docs/make_evolve4.py's checks require of every config."""
        sys.path.insert(0, str(REPO))
        import immune_world
        import world_net
        for arm in ARMS:
            with self.subTest(arm), mock.patch.object(sys, "argv", runner.command(arm, 7, Path("/x"))[1:]):
                opt = world_net.options()
            given = {field: getattr(opt, field) for _, field, _, _ in world_net.IMMUNE_FLAGS
                     if getattr(opt, field) is not None}
            params = immune_world.ImmuneParams(arm, gens=opt.gens, K=opt.K, **given)
            resolved = dict(dataclasses.asdict(params), forge_rate=params.attack_rate if params.forge_rate is None
                            else params.forge_rate)
            self.assertEqual({k: resolved[k] for k in make.IMMUNE}, make.IMMUNE)
            world = {"gens": opt.gens, "K": opt.K, "steps": opt.steps, "eras": opt.eras, "momentum": opt.momentum,
                     "arch_mu": opt.arch_mu, "max_layers": opt.max_layers, "rank": opt.rank, "control": opt.control,
                     "questions": opt.questions, "founder_layers": opt.layers or world_net.SEED["arch"]["layers"],
                     "kin": opt.kin, "foreign": opt.foreign, "net": opt.net}
            self.assertEqual(world, make.WORLD)
            self.assertEqual((opt.immune, opt.seed, opt.out), (arm, 7, Path("/x")))

    def test_a_run_is_complete_only_after_exit_0_with_its_report_and_one_of_each_log(self):
        def made(exit_code=0, **kw):
            out = self.folder()
            world_files(out, "both", **kw)
            return runner.complete(out, "both", exit_code), out

        files, out = made()
        self.assertEqual([p.name for p in files], ["net_config-immune-both.json", "net_organisms-immune-both.jsonl",
                                                   "net_trapdoors-immune-both.jsonl", "net_report-immune-both.md",
                                                   "net_world-immune-both.jsonl"])       # the generation log last
        self.assertTrue(all(p.parent == out for p in files))
        self.assertIsNone(made(exit_code=1)[0])                                          # exited with an error
        self.assertIsNone(made(exit_code=-9)[0])                                         # killed
        self.assertIsNone(made(report=False)[0])                                         # no report: cut short
        self.assertIsNone(made(extra=["net_world-immune-both.jsonl.old"])[0])            # two generation logs
        self.assertIsNone(made(extra=["net_config-immune-none.json"])[0])                # another arm's config
        out = self.folder()
        world_files(out, "both")
        (out / "net_trapdoors-immune-both.jsonl").unlink()
        self.assertIsNone(runner.complete(out, "both", 0))                               # no ledger
        self.assertIsNone(runner.complete(out, "none", 0))                               # another arm's files

    def test_the_keep_step_copies_the_five_files_unopened_each_through_a_part_file_the_generation_log_last(self):
        b = self.batch(Stand())
        out = b.runs / "sham-s9"
        out.mkdir()
        world_files(out, "sham")
        moved, replace = [], os.replace

        def renaming(source, target):
            moved.append((Path(source).name, Path(target).name))
            replace(source, target)

        with mock.patch.object(runner.os, "replace", side_effect=renaming):
            kept = b.keep("sham-s9", runner.complete(out, "sham", 0))
        self.assertEqual(moved, [("sham-s9%s.part" % s, "sham-s9%s" % s) for s in KEPT])   # .jsonl last
        self.assertEqual([p.name for p in kept], ["sham-s9" + s for s in KEPT])
        for suffix, source in zip(KEPT, runner.complete(out, "sham", 0)):
            self.assertEqual((b.data / ("sham-s9" + suffix)).read_bytes(), source.read_bytes())   # byte for byte
        self.assertEqual(sorted(p.name for p in b.data.iterdir()), sorted("sham-s9" + s for s in KEPT))   # no .part

    def test_a_kept_run_loses_its_pop_and_dead_folders_and_keeps_its_logs(self):
        stand = Stand()
        b = self.batch(stand)
        b.job("vertical", 11)
        out = b.runs / "vertical-s11"
        self.assertEqual(stand.launched, [("vertical", 11)])
        self.assertEqual(sorted(p.name for p in out.iterdir()),
                         ["net_config-immune-vertical.json", "net_organisms-immune-vertical.jsonl",
                          "net_report-immune-vertical.md", "net_trapdoors-immune-vertical.jsonl",
                          "net_world-immune-vertical.jsonl"])
        self.assertTrue(all((b.data / ("vertical-s11" + s)).exists() for s in KEPT))
        said = notes(b)
        self.assertEqual(said[0]["job"], "vertical-s11")
        self.assertEqual((said[0]["attempt"], said[0]["exit"], said[0]["report"]), (1, 0, True))
        self.assertEqual(said[0]["files"], {"net_config": 1, "net_organisms": 1, "net_trapdoors": 1,
                                            "net_report": 1, "net_world": 1})
        self.assertEqual((said[1]["kept"], said[1]["deleted"]), (5, ["net_pop-immune-vertical",
                                                                    "net_dead-immune-vertical"]))

    def test_bulk_folders_that_cannot_be_deleted_stop_nothing(self):
        stand = Stand()
        b = self.batch(stand)
        with mock.patch.object(b, "drop_bulk", side_effect=PermissionError("busy")):
            b.job("peace", 8)
            b.job("peace", 9)
        self.assertEqual(stand.launched, [("peace", 8), ("peace", 9)])
        self.assertTrue(b.kept("peace", 8) and b.kept("peace", 9))
        self.assertEqual([n["deleted"] for n in notes(b) if "kept" in n], ["not deleted: busy"] * 2)

    def test_only_the_two_bulk_folders_of_a_run_folder_are_ever_deleted(self):
        b = self.batch(Stand())
        out = b.runs / "fixed-s7"
        out.mkdir()
        world_files(out, "fixed", extra=["net_pop-notes.txt"])
        (out / "net_pop-immune-other").mkdir()                            # a folder by another name stays
        self.assertEqual(b.drop_bulk(out, "fixed"), ["net_pop-immune-fixed", "net_dead-immune-fixed"])
        self.assertEqual(sorted(p.name for p in out.iterdir() if p.is_dir()), ["net_pop-immune-other"])
        self.assertTrue((out / "net_pop-notes.txt").exists())
        elsewhere = self.folder() / "fixed-s7"                           # a run folder's name, elsewhere
        elsewhere.mkdir()
        for folder, arm in ((elsewhere, "fixed"), (b.runs, "fixed"), (out, ""), (out, "fixed/.."), (out, "both"),
                            (b.runs / "fixed-s7" / "..", "fixed")):
            with self.subTest(folder=str(folder), arm=arm), self.assertRaises(ValueError):
                b.drop_bulk(folder, arm)

    def test_a_run_already_kept_is_skipped(self):
        stand = Stand()
        b = self.batch(stand)
        (b.data / "both-s20.jsonl").write_text('{"gen": 0}\n', encoding="utf-8")
        b.job("both", 20)
        self.assertEqual(stand.launched, [])
        self.assertFalse((b.runs / "both-s20").exists())
        (b.data / "both-s21.config.json").write_text("{}", encoding="utf-8")   # a keep cut short: made again
        b.job("both", 21)
        self.assertEqual(stand.launched, [("both", 21)])

    def test_a_run_not_complete_is_made_again_from_scratch_three_times_in_all(self):
        stand = Stand(fail=lambda arm, seed, attempt: attempt < 3)
        b = self.batch(stand)
        seen = []
        launch = b.launch

        def looking(arm, seed, out):                                       # what the folder holds before each try
            seen.append(sorted(p.name for p in Path(out).iterdir()))
            return launch(arm, seed, out)

        b.launch = looking
        b.job("horizontal", 13)
        self.assertEqual(stand.launched, [("horizontal", 13)] * 3)
        self.assertEqual(seen, [[]] * 3)                                   # from scratch: nothing left of a try
        self.assertTrue((b.data / "horizontal-s13.jsonl").exists())
        self.assertEqual([(n["attempt"], n["exit"]) for n in notes(b) if "attempt" in n], [(1, 1), (2, 1), (3, 0)])
        self.assertFalse(b.stopping.is_set())

    def test_a_run_that_fails_three_times_stops_the_batch_without_its_done_mark(self):
        stand = Stand(fail=lambda arm, seed, attempt: (arm, seed) == ("horizontal", 7))
        b = self.batch(stand)
        jobs = runner.JOBS[:10]
        self.assertRegex(b.run_all(jobs, workers=1), r"^8 runs are not kept")
        self.assertEqual(stand.launched, [("none", 7), ("vertical", 7)] + [("horizontal", 7)] * 3)   # then no more
        self.assertFalse((b.runs / "batch.done").exists())
        said = notes(b)
        self.assertEqual([(n["job"], n["error"]) for n in said if "error" in n],
                         [("horizontal-s7", "not complete three times: the study stops")])
        self.assertEqual(said[-1]["batch"], "finished")
        self.assertEqual(said[-1]["not_kept"], ["%s-s%d" % j for j in jobs[2:]])
        self.assertEqual(sum(1 for n in said if n.get("skipped")), 7)      # the seven queued behind it never start

    def test_a_whole_batch_is_kept_noted_and_marked_done(self):
        stand = Stand()
        b = self.batch(stand)
        (b.data / "none-s7.jsonl").write_text("{}\n", encoding="utf-8")   # kept by an earlier batch
        self.assertIsNone(b.run_all(runner.JOBS[:14], workers=3))
        self.assertEqual(sorted(stand.launched), sorted(runner.JOBS[1:14]))
        self.assertTrue((b.runs / "batch.done").exists())
        start = notes(b)[0]
        self.assertEqual(start["batch"], "started")
        for key in ("commit", "branch", "workers", "to_run", "of", "platform", "machine", "processor", "cpu",
                    "python", "numpy"):
            self.assertIn(key, start)
        lines = b.out.getvalue().splitlines()                         # one line to start, one a kept run, one to end
        self.assertEqual(len(lines), 1 + 13 + 1, lines)
        self.assertRegex(lines[0], r"13 of 14 runs to make, 3 at a time")
        for line in lines[1:-1]:
            self.assertRegex(line, r"^\d\d:\d\d:\d\d  [a-z]+ +s\d+ +kept after \d+\.\d min; \d+ of 14 runs kept$")
        self.assertEqual(sorted(int(re.search(r"(\d+) of 14 runs kept", line).group(1)) for line in lines[1:-1]),
                         list(range(2, 15)))
        self.assertRegex(lines[-1], r"every run is kept; batch\.done written")
        self.assertEqual((start["workers"], start["to_run"], start["of"]), (3, 13, 14))
        self.assertEqual(start["numpy"], np.__version__)
        self.assertEqual(start["python"], "%d.%d.%d" % sys.version_info[:3])
        if sys.platform == "darwin":
            self.assertTrue(start["cpu"])                                 # sysctl machdep.cpu.brand_string

    def kept_pair(self, root):
        """Two runs kept as the runner keeps them, under `root`: both-s7 and fixed-s8. Their files hold bytes that are
        no JSON at all, and a sentence that must never be printed: --verify compares bytes and reads no record."""
        b = runner.Batch(root, launch=Stand())
        b.runs.mkdir(parents=True)
        b.data.mkdir(parents=True)
        for arm, seed in (("both", 7), ("fixed", 8)):
            out = b.folder(arm, seed)
            out.mkdir()
            world_files(out, arm)
            for p in out.iterdir():
                if p.is_file():
                    p.write_bytes(b"\xff\x00 SECRET RECORD of %s \xfe\n" % p.name.encode())
            b.keep("%s-s%d" % (arm, seed), runner.complete(out, arm, 0))
        return b

    def test_verify_compares_every_kept_file_byte_for_byte_with_its_source_in_the_run_folder(self):
        b = self.kept_pair(self.folder())
        self.assertEqual(sorted(runner.verify(b.root)), sorted(("match", "%s%s" % (name, s))
                                                               for name in ("both-s7", "fixed-s8") for s in KEPT))
        changed = b.data / "both-s7.organisms.jsonl"                     # one byte changed: it differs
        changed.write_bytes(changed.read_bytes()[:-2] + b"X\n")
        (b.runs / "fixed-s8" / "net_trapdoors-immune-fixed.jsonl").unlink()   # its source gone: missing
        (b.data / "both-s7.report.md").unlink()                          # a kept file gone: missing
        found = dict((name, status) for status, name in runner.verify(b.root))
        self.assertEqual(found.pop("both-s7.organisms.jsonl"), "differs")
        self.assertEqual(found.pop("fixed-s8.trapdoors.jsonl"), "missing in runs/evolve4/fixed-s8/")
        self.assertEqual(found.pop("both-s7.report.md"), "missing in data/evolve4/")
        self.assertEqual(set(found.values()), {"match"})                 # the seven others
        self.assertEqual(len(found), 7)

    def test_verify_from_the_command_line_prints_only_which_files_match_and_starts_nothing(self):
        """In a folder that is no repository at all, where the runs could never start: --verify needs no refusal
        check. It exits 0 when every kept file matches, and 1 when one differs or is missing."""
        here = self.folder()
        b = self.kept_pair(here)
        (here / "docs").mkdir()
        shutil.copy(REPO / "docs" / "run_evolve4.py", here / "docs" / "run_evolve4.py")
        before = sorted(str(p.relative_to(here)) for p in here.rglob("*"))
        done = run(here / "docs" / "run_evolve4.py", ["--verify"], cwd=here, timeout=120)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(len(re.findall(r"^match ", done.stdout, re.M)), 10)
        self.assertRegex(done.stdout.splitlines()[-1], r"10 kept files: 10 match, 0 differ, 0 missing")
        self.assertNotIn("SECRET", done.stdout + done.stderr)            # no record is read, none is shown
        self.assertEqual(sorted(str(p.relative_to(here)) for p in here.rglob("*")), before)   # nothing made
        (b.runs / "both-s7" / "net_world-immune-both.jsonl").write_bytes(b"another run\n")
        (b.data / "fixed-s8.config.json").unlink()
        done = run(here / "docs" / "run_evolve4.py", ["--verify"], cwd=here, timeout=120)
        self.assertEqual(done.returncode, 1)
        self.assertRegex(done.stdout, r"(?m)^differs +both-s7\.jsonl")
        self.assertRegex(done.stdout, r"(?m)^missing in data/evolve4/ +fixed-s8\.config\.json")
        self.assertRegex(done.stdout.splitlines()[-1], r"10 kept files: 8 match, 1 differ, 1 missing")
        self.assertNotIn("SECRET", done.stdout + done.stderr)
        empty = self.folder()
        (empty / "docs").mkdir()
        shutil.copy(REPO / "docs" / "run_evolve4.py", empty / "docs" / "run_evolve4.py")
        done = run(empty / "docs" / "run_evolve4.py", ["--verify"], cwd=empty, timeout=120)
        self.assertEqual(done.returncode, 1)                             # nothing kept: nothing is verified
        self.assertRegex(done.stdout + done.stderr, r"no kept file")
        self.assertFalse((empty / "runs").exists() or (empty / "data").exists())

    def test_with_backup_each_kept_run_is_committed_alone_marked_skip_ci_and_pushed_every_fifteen_minutes(self):
        top = self.folder()
        remote = top / "remote.git"
        git(top, "init", "-q", "--bare", str(remote))
        here = repository(top / "repo", files=PLAN + ["notes.txt"])
        git(here, "remote", "add", "origin", str(remote))
        (here / "notes.txt").write_text("an unrelated change, staged\n", encoding="utf-8")
        git(here, "add", "notes.txt")
        stand = Stand()
        b = self.batch(stand, backup=True, root=here)
        self.assertEqual(b.push(), 0)                                     # as the batch starts
        with mock.patch.dict(os.environ, {"COMMIT_TRAILER": "\n\nCo-Authored-By: Someone <someone@example.invalid>"}):
            b.job("both", 7)
            b.job("both", 8)                                              # within fifteen minutes: not pushed
        self.assertEqual(git(here, "log", "-1", "--format=%B").rstrip("\n"),       # exactly this, whatever the
                         "evolve-4: backup of a kept run's logs (not analysed) [skip ci]\n\n"   # environment holds
                         "both-s8 is complete (exit 0, its report written); 2 of 140 runs are now in\n"
                         "data/evolve4/. Copied without analysis.")
        log = git(here, "log", "--format=%s%n%b%n--", "-2")
        self.assertEqual(log.count("[skip ci]"), 2)
        self.assertNotIn("Co-Authored-By", log)
        shown = git(here, "show", "--name-only", "--format=", "HEAD").split()
        self.assertEqual(sorted(shown), sorted("data/evolve4/both-s8" + s for s in KEPT))   # logs only
        self.assertEqual(git(here, "diff", "--cached", "--name-only").split(), ["notes.txt"])  # left as it was
        branch = "refs/heads/" + git(here, "rev-parse", "--abbrev-ref", "HEAD").strip()
        self.assertEqual(git(remote, "rev-parse", branch), git(here, "rev-parse", "HEAD~2"))   # the plan alone
        b.pushed_at -= runner.PUSH_EVERY                                  # fifteen minutes later
        b.job("both", 9)
        self.assertEqual(git(remote, "rev-parse", branch), git(here, "rev-parse", "HEAD"))
        said = [n for n in notes(b) if "commit_exit" in n]
        self.assertEqual([(n["commit_exit"], n["push_exit"]) for n in said], [(0, None), (0, None), (0, 0)])
        self.assertEqual(stand.launched, [("both", 7), ("both", 8), ("both", 9)])   # its own commits stop nothing

    def test_git_never_waits_for_a_terminal_and_never_waits_forever(self):
        with mock.patch.object(runner.subprocess, "run", return_value=mock.Mock(returncode=0)) as ran:
            runner.git_in(Path("/somewhere"), "status")
            runner.git_in(Path("/somewhere"), "push", timeout=runner.PUSH_TIMEOUT)
        for call, timeout in zip(ran.call_args_list, (runner.GIT_TIMEOUT, runner.PUSH_TIMEOUT)):
            self.assertIs(call.kwargs["stdin"], subprocess.DEVNULL)
            self.assertEqual(call.kwargs["env"]["GIT_TERMINAL_PROMPT"], "0")
            self.assertEqual(call.kwargs["timeout"], timeout)
        self.assertEqual((runner.GIT_TIMEOUT, runner.PUSH_TIMEOUT), (120, 120))

    def test_a_push_that_fails_is_noted_and_tried_again_at_the_next_fifteen_minute_mark(self):
        here = repository(self.folder() / "repo")
        git(here, "remote", "add", "origin", str(self.folder() / "no-such-remote.git"))
        b = self.batch(Stand(), backup=True, root=here)
        with mock.patch.object(runner, "PUSH_WAITS", (0, 0)):
            b.job("vertical", 7)                                          # due at once: tried, and it failed
            b.job("vertical", 8)                                          # fifteen minutes not passed: not tried
        said = [n for n in notes(b) if "commit_exit" in n]
        self.assertEqual([n["commit_exit"] for n in said], [0, 0])
        self.assertNotIn(said[0]["push_exit"], (0, None))
        self.assertIsNone(said[1]["push_exit"])
        self.assertTrue(b.kept("vertical", 8))                            # the batch went on
        self.assertEqual(len(re.findall(r"git push exited", b.out.getvalue())), 1)
        with mock.patch.object(runner, "PUSH_WAITS", (0,)):
            why = b.run_all([("vertical", 7), ("vertical", 8)], workers=1)
        self.assertRegex(why, r"could not be pushed")                    # every run kept, but not pushed:
        self.assertFalse((b.runs / "batch.done").exists())                # no done mark

    def test_a_push_that_hangs_is_cut_off_and_tried_again_fifteen_minutes_later(self):
        b = self.batch(Stand(), backup=True)
        real, asked = b.git, []

        def git_(*args, timeout=runner.GIT_TIMEOUT):
            if args[0] == "push":
                asked.append(timeout)
                self.assertFalse(b.lock.locked() or b.keeping.locked())   # nothing else waits on the network
                raise subprocess.TimeoutExpired(["git", "push"], timeout)
            return real(*args, timeout=timeout)

        b.git = git_
        b.job("peace", 7)
        self.assertEqual(asked, [runner.PUSH_TIMEOUT])                    # one try, cut off; no other try now
        said = [n for n in notes(b) if "commit_exit" in n]
        self.assertEqual((said[0]["commit_exit"], said[0]["push_exit"]), (0, "timeout"))
        b.job("peace", 8)
        self.assertEqual(asked, [runner.PUSH_TIMEOUT])                    # the next waits fifteen minutes
        self.assertEqual(len(re.findall(r"git push timed out after 120 s", b.out.getvalue())), 1)
        self.assertTrue(b.kept("peace", 8))

    def test_a_commit_that_hangs_is_cut_off_and_its_run_stays_kept(self):
        b = self.batch(Stand(), backup=True)
        real = b.git

        def git_(*args, timeout=runner.GIT_TIMEOUT):
            if args[0] == "commit":
                raise subprocess.TimeoutExpired(["git", "commit"], timeout)
            return real(*args, timeout=timeout)

        b.git, b.pushed_at = git_, time.time()                            # no push due
        b.job("sham", 7)
        said = [n for n in notes(b) if "commit_exit" in n]
        self.assertEqual(said[0]["commit_exit"], "timeout")
        self.assertTrue(b.kept("sham", 7))
        self.assertRegex(b.out.getvalue(), r"git commit for sham-s7 timed out after 120 s")

    def test_with_backup_a_batch_ends_with_data_evolve4_committed_or_without_its_done_mark(self):
        top = self.folder()
        remote = top / "remote.git"
        git(top, "init", "-q", "--bare", str(remote))
        here = repository(top / "repo")
        git(here, "remote", "add", "origin", str(remote))
        b = self.batch(Stand(), backup=True, root=here)
        real = b.commit
        b.commit = lambda name, kept: 1 if name == "both-s8" else real(name, kept)   # one run's commit failed
        jobs = [("both", 7), ("both", 8), ("both", 9)]
        self.assertIsNone(b.run_all(jobs, workers=1))
        self.assertTrue((b.runs / "batch.done").exists())
        self.assertEqual(git(here, "status", "--porcelain", "--", "data/evolve4"), "")
        self.assertEqual(git(here, "log", "-1", "--format=%B").rstrip("\n"),            # the sweep's commit
                         "evolve-4: backup of kept logs left uncommitted (not analysed) [skip ci]\n\n"
                         "At the end of the batch, the files of data/evolve4/ that no commit holds yet.\n"
                         "Copied without analysis.")
        self.assertEqual(sorted(git(here, "show", "--name-only", "--format=", "HEAD").split()),
                         sorted("data/evolve4/both-s8" + s for s in KEPT))
        (here / "data" / "evolve4" / "both-s7.report.md").unlink()       # a kept file gone: no sweep commits that
        self.assertRegex(b.run_all(jobs, workers=1), r"data/evolve4/ holds changes not committed")
        self.assertFalse((b.runs / "batch.done").exists())

    def test_no_run_starts_once_the_plan_its_commit_or_its_branch_has_changed(self):
        changes = {"a plan file changed": lambda here: (here / "immune.py").write_text("edited\n"),
                   "a commit by someone else": lambda here: (
                       (here / "notes.md").write_text("x\n"), git(here, "add", "notes.md"),
                       git(here, "commit", "-q", "-m", "x")),
                   "another branch": lambda here: git(here, "checkout", "-q", "-b", "elsewhere"),
                   "a commit of data alone, without --backup": lambda here: (
                       git(here, "add", "data/evolve4"), git(here, "commit", "-q", "-m", "data"))}
        for name, change in changes.items():
            with self.subTest(name):
                stand = Stand()
                b = self.batch(stand)
                b.job("none", 7)                                          # as it began: made
                change(b.root)
                b.job("none", 8)
                b.job("none", 9)
                self.assertEqual(stand.launched, [("none", 7)])           # nothing launched after the change
                self.assertTrue(b.stopping.is_set())
                said = notes(b)
                self.assertEqual([n["job"] for n in said if "stopped" in n], ["none-s8"])
                self.assertEqual([n["job"] for n in said if "skipped" in n], ["none-s9"])
                self.assertRegex(b.out.getvalue(), r"no run starts")

    def alive(self):
        """The id of a process alive until the test ends."""
        process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        return process.pid

    def test_a_stale_lock_is_noted_and_cleared_and_a_live_ones_still_refuses(self):
        runs = self.folder() / "runs" / "evolve4"
        runs.mkdir(parents=True)
        gone = subprocess.Popen([sys.executable, "-c", "pass"])
        gone.wait()                                                       # its runner is no longer alive
        (runs / "runner.lock").write_text("%d\n" % gone.pid)
        shown = io.StringIO()
        with contextlib.redirect_stdout(shown):
            self.assertIsNone(runner.take_lock(runs))
        self.assertEqual((runs / "runner.lock").read_text().strip(), str(os.getpid()))   # cleared, and taken
        said = [json.loads(line) for line in (runs / "status.jsonl").read_text().splitlines()]
        self.assertEqual([(n["lock"], n["pid"]) for n in said], [("stale, cleared", gone.pid)])
        self.assertRegex(shown.getvalue(), r"cleared a stale .*runner\.lock: process %d is not alive" % gone.pid)
        runner.drop_lock(runs)
        holder = self.alive()
        for content, why in (("%d\n" % holder, r"another runner holds .*process %d" % holder),
                             ("not a process id\n", r"another runner holds")):
            with self.subTest(content=content.strip()):
                (runs / "runner.lock").write_text(content)
                self.assertRegex(runner.take_lock(runs), why)
                self.assertEqual((runs / "runner.lock").read_text(), content)    # left as it was

    def test_a_failing_status_file_or_a_closed_terminal_still_stops_the_batch(self):
        """The first job meets an unexpected error, and the note or the line that would tell of it fails too; the
        batch stops all the same, and the jobs after it launch nothing."""
        for case in ("the status file cannot be written", "the terminal is closed"):
            with self.subTest(case):
                stand = Stand()
                b = self.batch(stand)
                if case == "the status file cannot be written":
                    b.note = mock.Mock(side_effect=OSError(28, "No space left on device"))
                else:
                    b.out.close()
                for seed in (7, 8, 9, 10):
                    b.job("none", seed)
                self.assertEqual(stand.launched, [("none", 7)])
                self.assertTrue(b.stopping.is_set())
                self.assertRegex(b.why, r"^none-s7 met an unexpected (OSError|ValueError)")

    def test_a_git_diff_that_fails_stops_the_launches_and_a_git_status_that_fails_withholds_the_done_mark(self):
        stand = Stand()
        b = self.batch(stand, backup=True)
        b.pushed_at = time.time()
        (b.data / "none-s30.jsonl").write_text("{}\n")                 # HEAD moves by a commit of data alone,
        git(b.root, "add", "data/evolve4")                                # which --backup allows, if git can say so
        git(b.root, "commit", "-q", "-m", "a backup")
        real = b.git

        def failing(*args, timeout=runner.GIT_TIMEOUT):
            if args[0] in failing.commands:
                return subprocess.CompletedProcess(args, 128, "", "fatal: something is broken")
            return real(*args, timeout=timeout)

        failing.commands, b.git = ("diff",), failing
        b.job("none", 7)
        self.assertEqual(stand.launched, [])
        self.assertTrue(b.stopping.is_set())
        self.assertRegex(b.out.getvalue(), r"no run starts: git diff exited 128")

        top = self.folder()
        git(top, "init", "-q", "--bare", str(top / "remote.git"))
        here = repository(top / "repo")
        git(here, "remote", "add", "origin", str(top / "remote.git"))
        b = self.batch(Stand(), backup=True, root=here)
        real = b.git
        failing.commands, b.git = ("status",), failing
        why = b.run_all([("both", 7)], workers=1)
        self.assertRegex(why, r"git status exited 128")
        self.assertFalse((b.runs / "batch.done").exists())
        self.assertRegex(b.out.getvalue(), r"git status of data/evolve4/ exited 128")

    def test_a_commit_that_moves_a_file_into_data_evolve4_stops_the_batch(self):
        here = repository(self.folder() / "repo", files=PLAN + ["notes.txt"])
        stand = Stand()
        b = self.batch(stand, backup=True, root=here)
        b.pushed_at = time.time()
        git(here, "mv", "notes.txt", "data/evolve4/notes.txt")           # a rename would show the new path alone
        git(here, "commit", "-q", "-m", "moved")
        b.job("none", 7)
        self.assertEqual(stand.launched, [])
        self.assertRegex(b.out.getvalue(), r"changed more than data/evolve4/")

    def test_the_sweep_commits_kept_run_files_alone(self):
        top = self.folder()
        git(top, "init", "-q", "--bare", str(top / "remote.git"))
        here = repository(top / "repo")
        git(here, "remote", "add", "origin", str(top / "remote.git"))
        b = self.batch(Stand(), backup=True, root=here)
        real = b.commit
        b.commit = lambda name, kept: 1 if name == "both-s8" else real(name, kept)   # its own commit failed
        junk = ["data/evolve4/.DS_Store", "data/evolve4/notes.txt", "data/evolve4/both-s8.jsonl.bak",
                "data/evolve4/sub/both-s9.jsonl", "data/evolve4/lottery-s7.jsonl"]
        for name in junk:
            (here / name).parent.mkdir(parents=True, exist_ok=True)
            (here / name).write_text("x\n")
        why = b.run_all([("both", 7), ("both", 8)], workers=1)
        self.assertEqual(sorted(git(here, "show", "--name-only", "--format=", "HEAD").split()),
                         sorted("data/evolve4/both-s8" + s for s in KEPT))   # the sweep took both-s8's files alone
        self.assertEqual([name for name in junk if name in git(here, "ls-files", "data/evolve4").split()], [])
        self.assertRegex(why, r"data/evolve4/ holds changes not committed")   # the rest is left, and shown:
        self.assertIn(".DS_Store", why)                                       # no batch.done while it is there
        self.assertFalse((b.runs / "batch.done").exists())
        for name in junk:
            (here / name).unlink()
        self.assertIsNone(b.run_all([("both", 7), ("both", 8)], workers=1))
        self.assertTrue((b.runs / "batch.done").exists())

    def test_one_runner_at_a_time(self):
        runs = self.folder() / "runs" / "evolve4"
        self.assertIsNone(runner.take_lock(runs))
        self.assertEqual((runs / "runner.lock").read_text().strip(), str(os.getpid()))
        self.assertRegex(runner.take_lock(runs), r"another runner holds .*runner\.lock.*%d" % os.getpid())
        (runs / "runner.lock").write_text("99999999\n")                  # another's: left alone
        runner.drop_lock(runs)
        self.assertTrue((runs / "runner.lock").exists())
        (runs / "runner.lock").write_text("%d\n" % os.getpid())
        runner.drop_lock(runs)
        self.assertFalse((runs / "runner.lock").exists())

    def test_worlds_already_at_work_in_runs_evolve4_are_found(self):
        def ran(args, **kwargs):
            if args[0] == "pgrep":
                return mock.Mock(returncode=0, stdout="101\n102\n103\n", stderr="")
            return mock.Mock(returncode=0, stderr="", stdout=(
                "101 /usr/bin/python3 /study/world_net.py --gens 30 --immune both --seed 7 "
                "--out /study/runs/evolve4/both-s7\n"
                "102 /usr/bin/python3 /elsewhere/world_net.py --gens 3 --out /scratch/x\n"
                "103 /usr/bin/python3 /study/world_net.py --gens 6 --out /study/runs/pilot4/check/both-s101\n"))

        with mock.patch.object(runner.subprocess, "run", side_effect=ran) as asked:
            found = runner.worlds_running(Path("/study/runs/evolve4"))
        self.assertEqual([pid for pid, _ in found], [101])
        self.assertEqual(asked.call_args_list[0].args[0], ["pgrep", "-f", "world_net.py"])

    def test_main_refuses_a_second_runner_or_worlds_already_at_work_and_starts_nothing(self):
        here = repository(self.folder() / "repo")
        lock = here / "runs" / "evolve4" / "runner.lock"
        holder = self.alive()
        with mock.patch.object(runner, "ROOT", here), mock.patch.object(runner, "stay_awake", return_value=None), \
                mock.patch.object(runner.Batch, "run_all", side_effect=AssertionError("no run may start")):
            lock.parent.mkdir(parents=True)
            lock.write_text("%d\n" % holder)
            with self.assertRaises(SystemExit) as stopped:
                runner.main([])
            self.assertRegex(str(stopped.exception.code), r"another runner holds")
            self.assertEqual(lock.read_text(), "%d\n" % holder)           # not ours: left alone
            lock.unlink()
            with mock.patch.object(runner, "worlds_running", return_value=[(4243, "world_net.py --out x")]), \
                    self.assertRaises(SystemExit) as stopped:
                runner.main([])
            self.assertRegex(str(stopped.exception.code), r"already at work")
            self.assertFalse(lock.exists())                               # dropped on the way out
            with mock.patch.object(runner, "worlds_running", return_value=[]), \
                    mock.patch.object(runner.Batch, "run_all", return_value=None):
                self.assertEqual(runner.main([]), 0)
            self.assertFalse(lock.exists())

    def test_an_unexpected_error_in_a_job_is_noted_and_stops_the_batch(self):
        stand = Stand()
        b = self.batch(stand)
        with mock.patch.object(b, "keep", side_effect=OSError(28, "No space left on device")):
            b.job("fixed", 7)
        b.job("fixed", 8)
        self.assertEqual(stand.launched, [("fixed", 7)])
        said = notes(b)
        self.assertEqual([(n["job"], n["error"]) for n in said if "error" in n],
                         [("fixed-s7", "unexpected: OSError: [Errno 28] No space left on device")])
        self.assertTrue(b.stopping.is_set())
        self.assertIn("No space left on device", [n["skipped"] for n in said if "skipped" in n][0])

    def test_an_interrupt_stops_the_batch_and_says_so(self):
        def interrupted(arm, seed, out):
            raise KeyboardInterrupt

        b = self.batch(interrupted)
        with self.assertRaises(KeyboardInterrupt):
            b.run_all(runner.JOBS[:4], workers=1)
        self.assertIn("interrupted", [n.get("batch") for n in notes(b)])
        self.assertTrue(b.stopping.is_set())
        self.assertFalse((b.runs / "batch.done").exists())
        b.job("vertical", 7)                                              # a run under way when it came: not made
        skipped = [n["skipped"] for n in notes(b) if "skipped" in n]
        self.assertTrue(skipped and all("interrupted" in s and "three times" not in s for s in skipped))
        self.assertRegex(b.out.getvalue(), r"interrupted")

    def test_on_macos_caffeinate_watches_this_process_and_elsewhere_nothing_starts(self):
        with mock.patch.object(runner.sys, "platform", "darwin"), \
                mock.patch.object(runner.shutil, "which", return_value="/usr/bin/caffeinate"), \
                mock.patch.object(runner.subprocess, "Popen") as started:
            runner.stay_awake()
        self.assertEqual(started.call_args.args[0], ["caffeinate", "-i", "-w", str(os.getpid())])
        with mock.patch.object(runner.sys, "platform", "linux"), \
                mock.patch.object(runner.subprocess, "Popen") as started:
            self.assertIsNone(runner.stay_awake())
        started.assert_not_called()


if __name__ == "__main__":
    unittest.main()
