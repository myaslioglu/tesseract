"""evolve-8: the pilot's verdict and the study's scripts, on rows whose answer is known."""
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from memory import ARMS                                   # noqa: E402

DATA = ROOT / "data" / "evolve8"


def script(name):
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, ROOT / "docs" / (name + ".py"))
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module                        # its workers have to find it by name
        spec.loader.exec_module(module)
    return sys.modules[name]


def hunger(k, right=True, saw=0, know=0.8, **more):
    return {"way": "store", "alive_at_sign": 30, "saw": saw if k else 0, "know": know if k else 0.0, "links": 2.0 if k else 0.0,
            "strength": 0.2 if k else 0.0, "there": 30, "ready": 0.7 if k else 0.3, "through": 18 if k else 12,
            "died": {"starved": 3, "old age": 6, "killed": 3} if k else {"starved": 9, "old age": 6, "killed": 3}, "lesson": right, **more}


def row(arm, changes, seed, days, alive=30, right=True, saw=0, **more):
    """One run whose numbers are known."""
    return {"arm": arm, "changes": changes, "seed": seed, "shelter": "study" if seed % 2 else "guard", "first": 9000, "main": 9000,
            "alive": alive, "last_day": 600 if alive else 400, "starts": [100, 230, 370, 500],
            "hungers": [hunger(k, right if k == 0 else True, saw) for k in range(4 if alive else 2)],
            "from_second": days, "third": days // 5, "from_third": days // 2, "told_days": 9 if arm == "tellers" else 0,
            "listened": 40 if arm == "tellers" else 0, "seconds": 30.0, **more}


class Pilot(unittest.TestCase):
    """The five conditions, set in the design: each fails by itself when only it is not met."""

    def rows(self, **change):
        c = {"gain": 1300, "wins": 12, "alive": 8, "right": 12, "saw": 1, "seconds": 599, **change}
        out = []
        for k in range(16):
            for arm in ARMS:
                for changes in (False, True):
                    days = (c["gain"] if k < c["wins"] else 990) if arm == "knowing" else 1000
                    gone = arm == "forgets" and not changes and k >= c["alive"]
                    out.append(row(arm, changes, k, days, alive=0 if gone else 30, right=k < c["right"], saw=3 * (k < c["saw"]),
                                   seconds=c["seconds"] if k == 3 else 30.0))
        return out

    def test_all_five_hold(self):
        found = script("pilot_memory").verdict(self.rows())
        self.assertEqual(len(found), 5)
        self.assertTrue(all(ok for _, ok, _ in found), found)

    def test_each_can_fail_alone(self):
        for place, change in ((0, {"saw": 2}), (1, {"wins": 11, "gain": 1500}), (1, {"gain": 1190}), (2, {"alive": 7}), (3, {"right": 11}),
                              (4, {"seconds": 600})):
            found = [bool(ok) for _, ok, _ in script("pilot_memory").verdict(self.rows(**change))]
            self.assertEqual([i for i, ok in enumerate(found) if not ok], [place], change)

    def test_what_is_told_of_the_two_worlds(self):
        pilot = script("pilot_memory")
        said = pilot.told(self.rows())
        self.assertIn("| descent | 1000 | 100 % | 16 of 16 | 80 % (2.0) | 80 % (2.0) | 80 % (2.0) | 30 %, 30 % | 70 %, 10 % | 70 %, 10 % | 70 %, 10 % | 75 % |", said)
        self.assertIn("| forgets | 1000 | 100 % | 8 of 16 |", said)
        self.assertIn("- knowing less forgets: +22.2 % (standard error 3.5), better in 12 of 16", said)
        self.assertIn("- told less descent: +0.0 % (standard error 0.0), better in 0 of 16", said)

    def test_a_round_has_hives_of_its_own(self):
        pilot = script("pilot_memory")
        seen = [seed for first in pilot.FIRST_SEED.values() for seed in range(first, first + pilot.MOST_HIVES)]
        self.assertEqual(len(set(seen)), len(seen))
        self.assertTrue(2900 < min(seen) and max(seen) < 3001)                    # the study of evolve-7 begins there

    def test_a_few_real_runs(self):
        pilot = script("pilot_memory")
        born = json.loads((ROOT / "data" / "evolve7" / "ancestors.json").read_text(encoding="utf-8"))
        quick = {"founder_blocks": 1, "first_from": 10, "first_to": 11, "again_from": 14, "again_to": 15, "lasts": 3, "red_evenings": 5}
        rows = pilot.runs((("told", False), ("written", True)), (3, 4), quick, born, days=15)
        self.assertEqual([(r["arm"], r["changes"], r["seed"]) for r in rows],
                         [("told", False, 3), ("told", False, 4), ("written", True, 3), ("written", True, 4)])
        json.dumps(rows)


class Study(unittest.TestCase):
    """docs/run_memory.py and docs/make_memory.py, on rows whose answer is known."""
    STAYS = {"forgets": 0, "descent": 800, "told": 1000, "tellers": 700, "written": 2000, "both": 2000, "weighed": 1900, "knowing": 2600}
    CHANGES = {"forgets": 0, "descent": -200, "told": -300, "tellers": -350, "written": -500, "both": -500, "weighed": -480, "knowing": 900}

    def rows(self, hives=40):
        out = []
        for k in range(hives):
            for i, arm in enumerate(ARMS):
                luck = (k * 37 % 11 - 5) * 8 + (k * 13 % 7 - 3) * i
                for changes in (False, True):
                    r = row(arm, changes, k, 9000 + self.STAYS[arm] + luck)
                    r["third"] = 1200 + luck + (self.CHANGES[arm] if changes else self.STAYS[arm] // 4)
                    r["from_third"] = 5000 + luck + (300 if arm == "weighed" else 0)
                    out.append(r)
        return out

    def test_the_hives_are_fresh_and_half_of_each_kind(self):
        run = script("run_memory")
        hives = run.hives(6001, 100)
        self.assertEqual({k: len(v) for k, v in hives.items()}, {"guard": 100, "study": 100})
        self.assertTrue(6001 <= min(map(min, hives.values())) and max(map(max, hives.values())) < 7000)
        todo = run.todo()
        self.assertEqual(len(todo), 200 * 8 * 2)
        self.assertEqual(len(set(todo)), len(todo))

    def test_the_planned_tests_find_what_is_there(self):
        make = script("make_memory")
        tests = {t["name"]: t for t in make.planned(self.rows())}
        self.assertEqual([t["family"] for t in tests.values()], ["main"] * 3 + ["second"] * 9)
        self.assertEqual(set(tests), set(make.WORTH))
        about = lambda name: tests[name]["mean"]
        self.assertAlmostEqual(about("told - descent"), 200, delta=20)
        self.assertAlmostEqual(about("written - told"), 1000, delta=20)
        self.assertAlmostEqual(about("written - told, it changes"), -200, delta=20)
        self.assertAlmostEqual(about("written - told, what the change does"), (-500 - 500) - (-300 - 250), delta=1)
        self.assertAlmostEqual(about("weighed - written, after the change"), 300, delta=20)
        self.assertAlmostEqual(about("knowing - written"), 600, delta=20)
        self.assertLess(tests["written - told"]["p_holm"], 1e-6)
        self.assertEqual(tests["written - told"]["p_holm"], 3 * tests["written - told"]["p"])
        refs = make.references(self.rows())
        self.assertAlmostEqual(refs["from_second"], 9000, delta=30)
        self.assertAlmostEqual(refs["third"], 1200, delta=30)

    def test_a_missing_run_is_not_passed_over(self):
        rows = self.rows()
        for changes in (False, True):
            with self.assertRaises(SystemExit):
                script("make_memory").planned([r for r in rows if (r["arm"], r["changes"], r["seed"]) != ("told", changes, 3)])

    def test_a_study_cut_short_is_noticed(self):
        run, make = script("run_memory"), script("make_memory")
        rows = [row(arm, changes, seed, 1000) for (arm, changes), seed in run.todo()]
        make.complete(rows)
        with self.assertRaises(SystemExit):
            make.complete(rows[:-1])

    def test_what_is_told_beside_the_tests(self):
        rows = self.rows(4)
        rows[0]["hungers"][1]["lesson"] = False                                   # forgets, where the world stays, its second hunger
        del rows[16]["hungers"][2:]                                               # the same arm in the next hive: died in the second hunger
        rows[16].update(alive=0, last_day=240)
        said = script("make_memory").told(rows)
        self.assertIn("| forgets | 0 of 4 | 1 of 4 | 0 of 3 | 0 of 3 | 1 |", said)
        self.assertIn("| tellers | 0 of 4 | 0 of 4 | 0 of 4 | 0 of 4 | 0 |", said)
        self.assertIn("9.0 days a hive given to telling, 40.0 heard", said)

    @unittest.skipUnless(importlib.util.find_spec("matplotlib"), "needs matplotlib")
    def test_both_figures_are_drawn(self):
        make, rows = script("make_memory"), self.rows()
        with tempfile.TemporaryDirectory() as folder:
            make.figures(rows, make.planned(rows), Path(folder))
            self.assertEqual({f.name for f in Path(folder).iterdir()}, {"memory_worth.png", "memory_ready.png"})

    def test_a_row_a_run_and_it_goes_on_where_it_was(self):
        run = script("run_memory")
        born = json.loads((ROOT / "data" / "evolve7" / "ancestors.json").read_text(encoding="utf-8"))
        some = [((arm, changes), seed) for arm, changes in (("told", False), ("written", True)) for seed in (3, 4)]
        quick = {"founder_blocks": 1, "first_from": 10, "first_to": 11, "again_from": 14, "again_to": 15, "lasts": 3, "red_evenings": 5}
        with tempfile.TemporaryDirectory() as folder:
            out, made = Path(folder) / "runs.jsonl", Path(folder) / "made.json"
            again = lambda: run.run(some, out, born, jobs=1, days=15, numbers=quick)
            again()
            lines = out.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 4)
            out.write_text("\n".join(lines[:2]) + "\n" + lines[2][:50], encoding="utf-8")                         # cut in the middle of a row
            again()
            plain = lambda text: [{k: v for k, v in json.loads(line).items() if k != "seconds"} for line in text]
            self.assertEqual(plain(out.read_text(encoding="utf-8").splitlines()), plain(lines))
            code = json.loads(made.read_text(encoding="utf-8"))
            made.write_text(json.dumps({"code": {**code["code"], "commit": "later"}}), encoding="utf-8")
            again()
            made.write_text(json.dumps({"code": {**code["code"], "memory.py": "another"}}), encoding="utf-8")
            with self.assertRaises(SystemExit):
                again()


if __name__ == "__main__":
    unittest.main()
