"""Part D of evolve-7: the search for how much to heed, the pilot's verdict and the study's scripts."""
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from mirrors import SAID                                  # noqa: E402
from selves import TALLY                                  # noqa: E402

DATA = ROOT / "data" / "evolve7" / "mirrors"


def script(name):
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, ROOT / "docs" / (name + ".py"))
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module                        # its workers have to find it by name
        spec.loader.exec_module(module)
    return sys.modules[name]


def row(arm, harm, shared, seed, main, alive=30, **more):
    """One run whose numbers are known."""
    kind = {"done": 12, "found": 6, "shed": 1, "delay": 8.0, "done_long": 10, "found_long": 5, "shed_long": 1}
    return {"arm": arm, "harm": harm, "shared": shared, "seed": seed, "shelter": "study" if seed % 2 else "guard", "main": main,
            "early": main, "whole_run": 2 * main, "alive": alive, "last_day": 400, "by_kind": {"poison": kind, "lie": kind}, "born_deceived": {"2": 4},
            "tally": {**dict.fromkeys(TALLY, 0), "begun": 4, "begun_false": 2, "being_days": 10_000, "looks": more.pop("looks", 300), "lied_days": 500},
            "said": {**dict.fromkeys(SAID, 0), "looks_by_words": 100, "called_rightly": more.pop("rightly", 30), "advice": 200,
                     "advice_false": 20, "found_out": 2, "taught": 1},
            "lied": {"20": 0.5, "50": 0.25, "100": 0.1, "400": 0.05}, "alive_on": {"20": 20, "400": alive}, "seconds": 20.0, **more}


class Search(unittest.TestCase):
    def test_the_founders_heed_as_the_best_setting_that_was_tried(self):
        search, found = script("search_heeding"), json.loads((DATA / "ancestors.json").read_text(encoding="utf-8"))
        evolve7 = json.loads((ROOT / "data" / "evolve7" / "ancestors.json").read_text(encoding="utf-8"))
        self.assertEqual((found["genes"], found["doubt"]["all"]), (evolve7["genes"], evolve7["doubt"]["all"]))
        self.assertEqual([t["setting"] for t in found["tries"]], search.SETTINGS)
        mean = lambda t, of: sum(t[of].values()) / len(t[of])
        then = [t for t in found["tries"] if t["then"]]
        self.assertEqual(found["heeds"], [max(then, key=lambda t: mean(t, "then"))["setting"]])
        least = min(mean(t, "first") for t in then)
        self.assertTrue(all(mean(t, "first") <= least for t in found["tries"] if not t["then"]))
        self.assertEqual(len(then), search.KEPT)


class Pilot(unittest.TestCase):
    """The five conditions, set in the design: each fails by itself when only it is not met."""

    def rows(self, **change):
        pilot = script("pilot_mirrors")
        c = {"alone": 1080, "wins": 12, "rightly": 26, "looks": 990, "lives": 14, "still": 12, **change}
        out = []
        for k in range(16):
            for arm, harm, shared in pilot.USUAL + pilot.SHARED:
                main = c["alone"] if arm == "mirrored-alone" and k < c["wins"] else 990 if arm == "mirrored-alone" else 1000
                gone = arm == "whole" and k >= (c["still"] if shared else c["lives"])
                out.append(row(arm, harm, shared, k + int(50 * shared), main, alive=0 if gone else 30, looks=c["looks"],
                               rightly=c["rightly"]))
        return out

    def test_all_five_hold(self):
        found = script("pilot_mirrors").verdict(self.rows())
        self.assertEqual(len(found), 5)
        self.assertTrue(all(ok for _, ok, _ in found), found)

    def test_each_can_fail_alone(self):
        for place, change in ((0, {"wins": 11, "alone": 1200}), (0, {"alone": 1040}), (1, {"rightly": 24}), (2, {"looks": 1010}),
                              (3, {"lives": 13}), (4, {"still": 11})):
            found = [bool(ok) for _, ok, _ in script("pilot_mirrors").verdict(self.rows(**change))]
            self.assertEqual([i for i, ok in enumerate(found) if not ok], [place], change)

    def test_what_is_told_of_the_two_worlds(self):
        pilot = script("pilot_mirrors")
        said = pilot.told(self.rows())
        self.assertIn("| company | 1000 | 100 % | 0 | 9.90 % | 10 % | 26 % | 50 % | 50 % | 64 (32) | 32 of 64, 16 | 10 % | 5.0 % |", said)
        self.assertIn("| whole | 1000 | 2000 | 12 of 16 | 50 % | 25 % | 10 % | 5 % | 64 (32) | 9.90 % |", said)
        self.assertIn("- company less whole: +0.0 % (standard error 0.0), better in 0 of 16", said)

    def test_a_few_real_runs(self):
        pilot = script("pilot_mirrors")
        born = json.loads((ROOT / "data" / "evolve7" / "ancestors.json").read_text(encoding="utf-8"))
        rows = pilot.runs((("company", True, 0.0), ("whole", True, 1.0), ("blind", False, 0.0)), (3, 4), {"founder_blocks": 1}, born, days=15)
        self.assertEqual([(r["arm"], r["harm"], r["shared"], r["seed"]) for r in rows],
                         [("company", True, 0.0, 3), ("company", True, 0.0, 4), ("whole", True, 1.0, 3), ("whole", True, 1.0, 4),
                          ("blind", False, 0.0, 3), ("blind", False, 0.0, 4)])
        self.assertEqual(sum(r["tally"]["harms"] for r in rows[4:]), 0)
        json.dumps(rows)


class Study(unittest.TestCase):
    """docs/run_mirrors.py and docs/make_mirrors.py, on rows whose answer is known."""

    def test_the_hives_are_fresh_and_half_of_each_kind(self):
        run = script("run_mirrors")
        for first, of_each in ((4001, 100), (5001, 50)):
            hives = run.hives(first, of_each)
            self.assertEqual({k: len(v) for k, v in hives.items()}, {"guard": of_each, "study": of_each})
            self.assertTrue(first <= min(map(min, hives.values())) and max(map(max, hives.values())) < first + 1000)
        todo = run.todo()
        self.assertEqual(len(todo), 200 * 14 + 100 * 12)
        self.assertEqual(len(set(todo)), len(todo))

    def rows(self):
        pilot, run, out = script("pilot_mirrors"), script("run_mirrors"), []
        gain = {"company": 300, "company-alone": 40, "told": 900, "mirrored": 100, "advised": 150, "blind": -800, "mirrored-alone": 0,
                "advised-alone": -790, "compared-alone": 0, "remembered-alone": -500, "astray": -300, "blind, no harm": 1000, "advised-alone, no harm": 1010}
        for k in range(40):
            for arm, harm, shared in pilot.USUAL + pilot.SHARED + run.SOME_SHARE:
                luck = (k * 37 % 11 - 5) * (8 if arm != "company-alone" else -8)
                main = 5000 + luck + (-gain.get(arm, 0) if shared else gain.get(arm if harm else arm + ", no harm", 0))
                out.append(row(arm, harm, shared, k + int(1000 * (shared > 0)), main + (40 * (-1) ** k if arm == "company-alone" else 0)))
        return out

    def test_the_planned_tests_find_what_is_there(self):
        make = script("make_mirrors")
        tests = {t["name"]: t for t in make.planned(self.rows())}
        self.assertEqual([t["family"] for t in tests.values()], ["main"] * 3 + ["second"] * 9)
        self.assertEqual(set(tests), set(make.WORTH))
        self.assertAlmostEqual(tests["company - whole"]["mean"], 300)
        self.assertAlmostEqual(tests["company - whole, all share a lie"]["mean"], -300)
        self.assertAlmostEqual(tests["compared-alone - remembered-alone"]["mean"], 500)
        self.assertAlmostEqual(tests["company - told"]["mean"], -600)
        self.assertLess(tests["company - whole"]["p_holm"], 1e-6)
        self.assertEqual(tests["company - whole"]["p_holm"], 3 * tests["company - whole"]["p"])

    def test_a_missing_run_is_not_passed_over(self):
        rows = self.rows()
        for gone in (("company", 0.0), ("company", 1.0)):
            some = [r for r in rows if (r["arm"], r["shared"], r["seed"] % 1000) != (*gone, 3)]
            with self.assertRaises(SystemExit):
                script("make_mirrors").planned(some)

    def test_a_study_cut_short_is_noticed(self):
        run, make = script("run_mirrors"), script("make_mirrors")
        rows = [row(arm, harm, shared, seed, 1000) for (arm, harm, shared), seed in run.todo()]
        make.complete(rows)
        last = rows[-1]["seed"]
        with self.assertRaises(SystemExit):
            make.complete([r for r in rows if r["seed"] != last])

    @unittest.skipUnless(importlib.util.find_spec("matplotlib"), "needs matplotlib")
    def test_both_figures_are_drawn(self):
        make, rows = script("make_mirrors"), self.rows()
        with tempfile.TemporaryDirectory() as folder:
            make.figures(rows, make.planned(rows), Path(folder))
            self.assertEqual({f.name for f in Path(folder).iterdir()}, {"mirrors_worth.png", "mirrors_shared.png"})

    def test_a_row_a_run_and_it_goes_on_where_it_was(self):
        run = script("run_mirrors")
        born = json.loads((ROOT / "data" / "evolve7" / "ancestors.json").read_text(encoding="utf-8"))
        some = [((arm, True, shared), seed) for arm, shared in (("company", 0.0), ("whole", 1.0)) for seed in (3, 4)]
        with tempfile.TemporaryDirectory() as folder:
            out, made = Path(folder) / "runs.jsonl", Path(folder) / "made.json"
            again = lambda: run.run(some, out, born, jobs=1, days=12, numbers={"founder_blocks": 1})
            again()
            lines = out.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 4)
            out.write_text("\n".join(lines[:2]) + "\n", encoding="utf-8")
            again()
            plain = lambda text: [{k: v for k, v in json.loads(line).items() if k != "seconds"} for line in text]
            self.assertEqual(plain(out.read_text(encoding="utf-8").splitlines()), plain(lines))
            code = json.loads(made.read_text(encoding="utf-8"))
            made.write_text(json.dumps({"code": {**code["code"], "commit": "later"}}), encoding="utf-8")
            again()
            made.write_text(json.dumps({"code": {**code["code"], "mirrors.py": "another"}}), encoding="utf-8")
            with self.assertRaises(SystemExit):
                again()


if __name__ == "__main__":
    unittest.main()
