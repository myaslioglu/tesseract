"""evolve-7: how doubt evolves, the search for the rule, the pilot's verdict and the study's scripts."""
import contextlib
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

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
            script("evolve_doubt").main(["--rounds", "2", "--hives", "2", "--days", "8", "--draws", "2", "--trials", "1", "--jobs", "1",
                                         "--founder-blocks", "1", "--arms", "whole", "inward", "--out", str(out)])
            new = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(new["genes"], old)
        self.assertEqual(set(new["doubt"]), {"whole", "inward"})
        self.assertNotEqual(new["doubt"]["whole"], new["doubt"]["inward"])
        for genes in new["doubt"].values():
            self.assertEqual(len(genes), 12)
            for g in genes:
                self.assertEqual(selves.Doubt.read(g).record(), g)

    def test_every_arm_that_doubts_has_founders_of_its_own(self):
        born = json.loads((DATA / "ancestors.json").read_text(encoding="utf-8"))
        self.assertEqual(set(born["doubt"]), {*selves.DOUBTS, "rule"})
        self.assertEqual(born["genes"], json.loads((ROOT / "data" / "evolve6" / "ancestors.json").read_text(encoding="utf-8"))["genes"])
        self.assertEqual(selves.doubt_of(born, "told"), born["doubt"]["whole"])
        self.assertEqual(selves.doubt_of(born, "inward"), born["doubt"]["inward"])
        world = [{k: v for k, v in n.items() if not k.startswith("rule_")} for n in (born["numbers"], selves.dataclasses.asdict(selves.Numbers()))]
        self.assertEqual(*world)

    def test_every_arm_begins_with_the_best_that_the_search_found_for_it(self):
        born, search = json.loads((DATA / "ancestors.json").read_text(encoding="utf-8")), script("search_doubt")
        for arm, tries in born["tries"].items():
            self.assertEqual([t["setting"] for t in tries], search.settings(arm))
            best = max((t for t in tries if t["then"] is not None), key=lambda t: t["then"])["setting"]
            self.assertEqual(best, {k: getattr(selves.Numbers(), k) for k in best} if arm == "rule" else born["doubt"][arm][0], arm)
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
        self.assertTrue(pilot.table(rows))


if __name__ == "__main__":
    unittest.main()
