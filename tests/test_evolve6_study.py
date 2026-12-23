"""The study of evolve-6: its hives, its tests, its two scripts, on numbers whose answer is known."""
import gzip
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import beings                                             # noqa: E402


def script(name):
    path = Path(__file__).resolve().parent.parent / "docs" / (name + ".py")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module                            # its workers have to find it by name
    spec.loader.exec_module(module)
    return module


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.make = script("make_evolve6")

    def test_the_signed_rank_test(self):
        self.assertAlmostEqual(self.make.signed_rank([1, 2, 3, 4, 5]), 2 / 32)
        self.assertAlmostEqual(self.make.signed_rank([-1, 2, 3, 4, 5]), 4 / 32)
        self.assertAlmostEqual(self.make.signed_rank([1, 2, 3, 4, 5, 0, 0]), 2 / 32)          # no difference says nothing
        self.assertAlmostEqual(self.make.signed_rank([0, 0]), 1.0)
        maize = [6, 8, 14, 16, 23, 24, 28, 29, 41, -48, 49, 56, 60, -67, 75]                    # Darwin's maize, as Fisher gave it
        self.assertAlmostEqual(self.make.signed_rank(maize), 0.041259765625)
        self.assertAlmostEqual(self.make.signed_rank([-v for v in maize]), 0.041259765625)

    def test_the_signed_rank_test_with_ties_against_flipped_signs(self):
        rng = np.random.default_rng(1)
        d = np.array([3, 3, -3, 5, 5, 8, -1, 1, 9, 12, 12, -2])
        size = np.abs(d)
        rank = np.array([(size < v).sum() + ((size == v).sum() + 1) / 2 for v in size])
        far = abs(rank[d > 0].sum() - rank.sum() / 2)
        flips = rng.random((200_000, len(d))) < 0.5
        self.assertAlmostEqual(self.make.signed_rank(d), np.mean(np.abs(flips @ rank - rank.sum() / 2) >= far - 1e-9), delta=0.005)

    def test_holm(self):
        got = self.make.holm([0.01, 0.04, 0.03, 0.005])
        for a, b in zip(got, [0.03, 0.06, 0.06, 0.02]):
            self.assertAlmostEqual(a, b)
        self.assertEqual(self.make.holm([0.6, 0.9]), [1.0, 1.0])

    def rows(self, gain):
        """Made rows: every arm lives 5000 days in a hive, but for what `gain(arm, kind, k)` adds."""
        run = script("run_evolve6")
        hives = run.hives()
        kinds = {seed: kind for kind, seeds in hives.items() for seed in seeds}
        return [{"arm": arm, "seed": seed, "shelter": kinds[seed], "main": 5000 + k % 7 + gain(arm, kinds[seed], k)}
                for arm in run.ARMS for k, seed in enumerate(sorted(kinds))]

    def test_the_planned_tests_find_what_was_put_in(self):
        rows = self.rows(lambda arm, kind, k: {("whole", "study"): 900 + k, ("whole", "guard"): -100 - k}.get((arm, kind), 0))
        found = {t["name"]: t for t in self.make.planned(rows)}
        first, second = found["whole - instinct, where studying shelters"], found["whole - instinct, where guarding shelters"]
        self.assertEqual((first["hives"], second["hives"], first["better"], second["better"]), (50, 50, 50, 0))
        self.assertGreater(first["mean"], 900)
        self.assertLess(second["mean"], -100)
        self.assertLess(max(first["p"], second["p"]), 1e-9)
        self.assertEqual(sum(t["family"] == "main" for t in found.values()), 2)
        self.assertEqual(sum(t["family"] == "second" for t in found.values()), 7)
        self.assertEqual(found["whole - alone"]["hives"], 100)
        self.assertEqual(found["knowing - instinct, where studying shelters"]["p"], 1.0)        # nothing was put in
        low, high = first["interval"]
        self.assertTrue(low < first["mean"] < high)

    def test_a_hive_that_died_out_counts_as_nothing_and_stays_in(self):
        rows = self.rows(lambda arm, kind, k: 100)
        for r in rows:
            if r["arm"] == "whole" and r["seed"] == rows[0]["seed"]:
                r["main"] = 0
        found = {t["name"]: t for t in self.make.planned(rows)}
        self.assertEqual(found["whole - alone"]["hives"], 100)
        self.assertLess(found["whole - alone"]["mean"], 0)

    def test_a_missing_run_is_not_passed_over(self):
        rows = self.rows(lambda *_: 0)
        rows.remove(next(r for r in rows if r["arm"] == "deaf"))
        with self.assertRaises(KeyError):
            self.make.planned(rows)


class Runs(unittest.TestCase):
    def test_the_hives_are_fresh_and_half_of_each_kind(self):
        hives = script("run_evolve6").hives()
        self.assertEqual({kind: len(seeds) for kind, seeds in hives.items()}, {"guard": 50, "study": 50})
        for kind, seeds in hives.items():
            self.assertTrue(all(1001 <= s < 9000 and beings.Ways.of(beings.Params(), s).shelter == kind for s in seeds))
            self.assertEqual(seeds, sorted(set(seeds)))
        first = min(hives["guard"] + hives["study"])
        self.assertEqual(first, 1001)                      # the first that come, none passed over

    def test_a_small_study_runs_stops_and_goes_on(self):
        run = script("run_evolve6")
        params = beings.Params(founder_blocks=1)
        with tempfile.TemporaryDirectory() as tmp:
            out, raw = Path(tmp) / "runs.jsonl", Path(tmp) / "raw"
            run.run([1001], 24, out, raw, jobs=1, params=params, only=("whole", "fixed"))
            first = out.read_text(encoding="utf-8")
            run.run([1001], 24, out, raw, jobs=1, params=params)
            whole = out.read_text(encoding="utf-8")
            self.assertTrue(whole.startswith(first))        # what was done is not done again
            rows = [json.loads(line) for line in whole.splitlines()]
            self.assertEqual(sorted(r["arm"] for r in rows), sorted(run.ARMS))
            self.assertEqual({len(r["sheltered_by_part"]) for r in rows}, {8})
            run.run([1001], 24, out, raw, jobs=1, params=params)
            self.assertEqual(out.read_text(encoding="utf-8"), whole)


class Extra(unittest.TestCase):
    """docs/extra_evolve6.py: each arm lacks, or has, the one thing it says."""

    def test_each_arm_is_what_it_says(self):
        extra, danger = script("extra_evolve6"), 2
        seed = next(s for s in range(100) if beings.Ways.of(beings.Params(), s).shelter == "study")
        said = {}
        for name in extra.BASE:
            w = extra.Extra(beings.Params(founder_blocks=1, storm_start=0.5, breach_cost=1.0, founder_energy=39.0), seed, name).run(15)
            b = w.alive[0]
            child = w._child(b)
            moved = [np.abs(b.mind.beliefs - b.mind.born_with) > 1e-9 for b in w.alive + w.dead]
            said[name] = {"danger": any(m[:, danger].any() for m in moved), "rest": any(np.delete(m, danger, 1).any() for m in moved),
                          "born": {b.mind.born_with[1, danger] for b in w.alive + w.dead if not b.parent},
                          "inherits": np.array_equal(child.mind.born_with, b.mind.beliefs)}
        self.assertEqual({n: (v["danger"], v["rest"]) for n, v in said.items()}, {
            "only_danger": (True, False), "not_danger": (False, True), "only_hunger": (False, True), "knowing_plus": (False, True),
            "born_and_learns": (True, True), "no_inheritance": (True, True), "old_tales": (True, True)})
        self.assertEqual({n for n, v in said.items() if v["born"] == {1.0}}, {"knowing_plus", "born_and_learns"})
        self.assertEqual({n for n, v in said.items() if not v["inherits"]}, {"no_inheritance"})

    def test_the_rows_kept_are_those_the_script_makes(self):
        extra = script("extra_evolve6")
        path = Path(__file__).resolve().parent.parent / "data" / "evolve6" / "study" / "extra.jsonl"
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        self.assertEqual({(r["arm"], r["seed"]) for r in rows}, {(a, s) for k, seeds in extra.hives().items() for s in seeds for a in extra.ARMS[k]})


class BeyondThePlan(unittest.TestCase):
    """docs/explore_evolve6.py and docs/search_rule.py: what the report and the paper tell beside the planned tests."""

    def test_what_is_read_from_the_records_of_a_run(self):
        explore = script("explore_evolve6")
        taught = {"choice": "study", "by": "judgement", "lesson": ["study", "danger", True, True, 0.9]}
        choices = [dict(taught, day=2), dict(taught, day=3), dict(taught, day=4), dict(taught, day=4, lesson=["study", "danger", True, False, 0.6]),
                   dict(taught, day=4, lesson=["study", "curiosity", True, True, 1.5]), dict(taught, day=4, choice="rest", lesson=["guard", "danger", False, True, 0.1]),
                   dict(taught, day=4, choice="feed"),                              # it feeds, for having studied keeps it safe
                   {"day": 4, "choice": "study", "by": "instinct", "lesson": None}]
        days = [{"day": d, "alive": a, "births": b, "deaths": c} for d, a, b, c in (
            (1, 12, 3, {}), (2, 15, 0, {"killed": 1}), (3, 14, 2, {"old age": 1, "starved": 2}), (4, 13, 1, {}))]
        with tempfile.TemporaryDirectory() as folder:
            run = Path(folder) / "rota-of-fixed-7"
            run.mkdir()
            (run / "config.json").write_text(json.dumps({"arm": "rota", "seed": 7, "days": 4, "ways": {"shelter": "study"}}))
            (run / "days.jsonl").write_text("".join(json.dumps(d) + "\n" for d in days))
            with gzip.open(run / "choices.jsonl.gz", "wt") as fh:
                fh.write("".join(json.dumps(c) + "\n" for c in choices))
            self.assertEqual(explore.measured(run), {"arm": "rota of fixed", "seed": 7, "shelter": "study", "first": 27, "main": 27,
                                                     "born": 3, "died": 3, "taught": 3, "born_knowing": 2})

    def test_the_rows_kept_agree_with_the_rows_of_the_study(self):
        study = Path(__file__).resolve().parent.parent / "data" / "evolve6" / "study"
        kept, runs = ({(r["arm"], r["seed"]): r for r in map(json.loads, (study / name).read_text(encoding="utf-8").splitlines())}
                      for name in ("explore.jsonl", "runs.jsonl"))
        self.assertEqual({k: (r["shelter"], r["main"]) for k, r in kept.items()}, {k: (r["shelter"], r["main"]) for k, r in runs.items()})

    def test_the_rule_is_the_best_that_the_search_found(self):
        path = Path(__file__).resolve().parent.parent / "data" / "evolve6" / "rule_search.json"
        found = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(len(found["settings"]), 64)
        self.assertEqual([s["setting"] for s in found["settings"]], script("search_rule").settings())
        best = max((s for s in found["settings"] if s["then"] is not None), key=lambda s: s["then"])
        self.assertEqual(best["setting"], {k: getattr(beings.Params(), k) for k in best["setting"]})


if __name__ == "__main__":
    unittest.main()
