"""evolve-7: how doubt evolves, the search for the rule, the pilot's verdict and the study's scripts."""
import contextlib
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import selves                                             # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "evolve7"


def script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "docs" / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module                            # its workers have to find it by name
    spec.loader.exec_module(module)
    return module


class Evolved(unittest.TestCase):
    def test_only_doubt_evolves(self):
        old = json.loads((ROOT / "data" / "evolve6" / "ancestors.json").read_text(encoding="utf-8"))["genes"]
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()):
            out = Path(folder) / "ancestors.json"
            script("evolve_doubt").main(["--rounds", "2", "--hives", "1", "--days", "6", "--draws", "2", "--trials", "1", "--jobs", "1",
                                         "--founder-blocks", "1", "--founders", "18", "--arms", "whole", "inward", "--out", str(out)])
            new = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(new["genes"], old)
        self.assertEqual(set(new["doubt"]), {"whole", "inward"})
        self.assertNotEqual(new["doubt"]["whole"], new["doubt"]["inward"])
        self.assertEqual(len(new["history"]["whole"]["trials"]), 2)
        for genes in new["doubt"].values():
            self.assertEqual(len(genes), 12)
            for g in genes:
                self.assertEqual(selves.Doubt.read(g).record(), g)

    def test_all_who_doubt_begin_with_the_same_doubt(self):
        born = json.loads((DATA / "ancestors.json").read_text(encoding="utf-8"))
        self.assertEqual(set(born["doubt"]), {"all", "rule"})
        self.assertEqual(born["genes"], json.loads((ROOT / "data" / "evolve6" / "ancestors.json").read_text(encoding="utf-8"))["genes"])
        self.assertEqual({arm: selves.doubt_of(born, arm) for arm in selves.ARMS},
                         {arm: born["doubt"]["rule" if arm == "rule" else "all"] for arm in selves.ARMS})
        world = [{k: v for k, v in n.items() if not k.startswith("rule_")} for n in (born["numbers"], selves.dataclasses.asdict(selves.Numbers()))]
        self.assertEqual(*world)

    def test_the_founders_and_the_rule_are_the_best_that_the_search_found(self):
        born, search = json.loads((DATA / "ancestors.json").read_text(encoding="utf-8")), script("search_doubt")
        for name, tries in born["tries"].items():
            self.assertEqual([t["setting"] for t in tries], search.settings(rule=name == "rule"))
            self.assertEqual(len({json.dumps(t["setting"]) for t in tries}), 64)
            best = max((t for t in tries if t["then"]), key=lambda t: sum(t["then"].values()))["setting"]
            self.assertEqual(best, {k: getattr(selves.Numbers(), k) for k in best} if name == "rule" else born["doubt"]["all"][0], name)
        self.assertEqual(set(born["tries"]["doubt"][0]["first"]), {"whole", "clinging", "sourceless", "neither"})
        self.assertEqual(born["doubt"]["rule"], [search.MENDS])


class Verdict(unittest.TestCase):
    """The pilot's seven conditions, set before its first round: each fails by itself when only it is not met."""

    def rows(self, **change):
        """Sixteen hives in which every condition holds, by a little."""
        c = {"told": 1080, "told_wins": 13, "found": 11, "right": 8, "looks": 100, "most": 0.64, "alive": 14, "seconds": 500, **change}
        out = []
        for k in range(16):
            for arm, harm in script("pilot_evolve7").RUNS:
                main = 1000 if arm != "told" else (c["told"] if k < c["told_wins"] else 990)
                out.append({"arm": arm, "harm": harm, "seed": k, "shelter": "study" if k % 2 else "guard", "main": main, "first": 900,
                            "alive": 5 if k < c["alive"] or arm != "whole" else 0, "last_day": 400, "seconds": c["seconds"],
                            "deaths": {"old age": 10, "killed": 3, "starved": 2}, "attacks": 10, "breaches": 5,
                            "shares": {"feed": c["most"], "look": c["looks"] / 10_000, "rest": 1 - c["most"] - c["looks"] / 10_000},
                            "harmed": 25, "found": 13, "delay": 8.0, "harmed_long": 20, "found_long": c["found"],
                            "by_kind": {k: {"done": 12, "found": 6, "shed": 1, "delay": 8.0, "done_long": 10, "found_long": c["found"] // 2,
                                            "shed_long": 1} for k in ("poison", "lie")}, "born_deceived": {"2": 3, "3": 1},
                            "tally": {"being_days": 10_000, "looks": c["looks"], "for_nothing": c["looks"] - c["right"] * c["looks"] // 20,
                                      "empty": 20, "begun": 3, "begun_false": 2, "fog_days": 900, "fog_looks": 9, "lied_days": 300,
                                      "deepest": 3, "harms": 30}})
        return out

    def test_all_seven_hold(self):
        found = script("pilot_evolve7").verdict(self.rows())
        self.assertEqual(len(found), 7)
        self.assertTrue(all(ok for _, ok, _ in found), found)

    def test_each_can_fail_alone(self):
        pilot = script("pilot_evolve7")
        for place, change in ((0, {"told_wins": 11}), (0, {"told": 1040}), (1, {"found": 9}), (2, {"right": 6}), (3, {"looks": 40}),
                              (3, {"looks": 1100}), (4, {"most": 0.66}), (5, {"alive": 13}), (6, {"seconds": 700})):
            found = [ok for _, ok, _ in pilot.verdict(self.rows(**change))]
            self.assertEqual([i for i, ok in enumerate(found) if not ok], [place], change)

    def test_routine_copies_the_looks_of_its_own_hive(self):
        pilot = script("pilot_evolve7")
        born = {"genes": json.loads((ROOT / "data" / "evolve6" / "ancestors.json").read_text(encoding="utf-8"))["genes"]}
        rows = pilot.runs((("whole", True), ("routine", True)), (3, 4), {"founder_blocks": 1}, born, days=20, jobs=1)
        self.assertEqual([(r["arm"], r["seed"]) for r in rows], [("whole", 3), ("whole", 4), ("routine", 3), ("routine", 4)])
        self.assertEqual([r["given"] for r in rows[2:]], [selves.given(r["tally"]) for r in rows[:2]])
        self.assertIn("| whole |", pilot.table(rows))

    def test_the_table_tells_each_harm_by_itself(self):
        told = script("pilot_evolve7").table(self.rows())
        self.assertIn("poison found", told)
        self.assertIn("lies found, shed", told)
        self.assertIn("| looks of the unharmed | looks that found nothing |", told)
        self.assertIn("| 50 % | 50 %, 10 % |", told)


class Study(unittest.TestCase):
    """docs/run_evolve7.py and docs/make_evolve7.py, on rows whose answer is known."""

    def test_the_hives_are_fresh_and_half_of_each_kind(self):
        run = script("run_evolve7")
        hives = run.hives()
        self.assertEqual({k: len(v) for k, v in hives.items()}, {"guard": 100, "study": 100})
        self.assertGreaterEqual(min(min(v) for v in hives.values()), 3001)

    def rows(self, gain):
        hives = script("run_evolve7").hives()
        out = []
        for arm, harm in script("pilot_evolve7").RUNS:
            for kind, seeds in hives.items():
                for k, seed in enumerate(seeds):
                    name = arm + ("" if harm else ", no harm")
                    out.append({"arm": arm, "harm": harm, "seed": seed, "shelter": kind, "main": 5000 + k % 7 + gain(name, k), "alive": 30,
                                "tally": {"being_days": 1000, "fog_days": 100, "looks": 28 if name != "inward" else 37,
                                          "fog_looks": 1 + (k % 3 == 0) if name != "inward" else 10 + k % 2}})
        return out

    def test_the_planned_tests_find_what_is_there_and_nothing_else(self):
        make = script("make_evolve7")
        rows = self.rows(lambda name, k: {"whole": 300, "clinging": 300 + (-1) ** k * 40, "routine": -200, "blind": 0, "sourceless": 290,
                                          "neither": -100, "told": 900, "rule": 300 + (-1) ** k * 25, "whole, no harm": 1000,
                                          "blind, no harm": 1050 - k % 3}.get(name, 0))
        tests = {t["name"]: t for t in make.planned(rows)}
        self.assertEqual(list(tests), ["whole - routine", "whole - clinging", "sourceless - neither", "whole - blind", "whole - sourceless",
                                       "clinging - neither", "whole - rule", "whole - told", "whole - blind, no harm", make.IN_FOG])
        self.assertEqual([t["family"] for t in tests.values()], ["main"] * 3 + ["second"] * 7)
        self.assertAlmostEqual(tests["whole - routine"]["mean"], 500)
        self.assertLess(tests["whole - routine"]["p_holm"], 1e-20)
        self.assertGreater(tests["whole - clinging"]["p_holm"], 0.5)
        self.assertAlmostEqual(tests["sourceless - neither"]["mean"], 390)
        self.assertAlmostEqual(tests["whole - sourceless"]["mean"], 10)
        self.assertGreater(tests["whole - rule"]["p_holm"], 0.5)
        self.assertLess(tests["whole - told"]["mean"], 0)
        self.assertAlmostEqual(tests["whole - blind, no harm"]["mean"], -49, delta=1)
        fog = tests["inward - whole, looks in fog less looks outside"]
        self.assertAlmostEqual(fog["mean"], 100 * ((10.5 / 100 - 26.5 / 900) - (1.335 / 100 - 26.665 / 900)), delta=0.2)
        self.assertLess(fog["p_holm"], 1e-20)

    @unittest.skipUnless(importlib.util.find_spec("matplotlib"), "needs matplotlib")
    def test_every_planned_difference_is_drawn_and_named(self):
        make = script("make_evolve7")
        rows = self.rows(lambda name, k: {"whole": 300 + k % 5, "told": 900}.get(name, 0))
        with tempfile.TemporaryDirectory() as folder:
            make.figures(rows, make.planned(rows), Path(folder))
            self.assertEqual({f.name for f in Path(folder).iterdir()}, {"evolve7_arms.png", "evolve7_worth.png"})

    def test_a_missing_run_is_not_passed_over(self):
        with self.assertRaises(SystemExit):
            script("make_evolve7").planned(self.rows(lambda name, k: 0)[:-1])

    def test_a_row_a_run_and_it_goes_on_where_it_was(self):
        run = script("run_evolve7")
        born = {"genes": json.loads((ROOT / "data" / "evolve6" / "ancestors.json").read_text(encoding="utf-8"))["genes"]}
        some = (("whole", True), ("routine", True), ("blind", False))              # three of the ten: a hive takes a second to make
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(run.pilot, "RUNS", some):
            out = Path(folder) / "runs.jsonl"
            run.run((3, 4), out, born, jobs=1, days=12, numbers={"founder_blocks": 1})
            all_of_them = out.read_text(encoding="utf-8").splitlines()
            out.write_text("\n".join(all_of_them[:3]) + "\n", encoding="utf-8")
            run.run((3, 4), out, born, jobs=1, days=12, numbers={"founder_blocks": 1})
            again = out.read_text(encoding="utf-8").splitlines()
            made = json.loads((Path(folder) / "made.json").read_text(encoding="utf-8"))
            self.assertIn("selves.py", made["code"])
            (Path(folder) / "made.json").write_text(json.dumps({**made, "code": {**made["code"], "commit": "a later one"}}), encoding="utf-8")
            run.run((3, 4), out, born, jobs=1, days=12, numbers={"founder_blocks": 1})      # a commit that left the programs alone
            (Path(folder) / "made.json").write_text(json.dumps({**made, "code": {**made["code"], "selves.py": "another"}}), encoding="utf-8")
            with self.assertRaises(SystemExit):                                   # rows of two programs are not one study
                run.run((3, 4), out, born, jobs=1, days=12, numbers={"founder_blocks": 1})

        def plain(lines):
            return sorted(json.dumps({k: v for k, v in json.loads(line).items() if k != "seconds"}, sort_keys=True) for line in lines)
        self.assertEqual(len(all_of_them), 6)
        self.assertEqual([json.loads(line)["arm"] for line in all_of_them[-2:]], ["routine"] * 2)
        self.assertEqual(plain(again), plain(all_of_them))


if __name__ == "__main__":
    unittest.main()
