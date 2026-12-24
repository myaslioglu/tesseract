"""Part D of evolve-7: the search for how much to heed, the pilot's verdict and the study's scripts."""
import importlib.util
import json
import sys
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
            "whole_run": 2 * main, "alive": alive, "last_day": 400, "by_kind": {"poison": kind, "lie": kind}, "born_deceived": {"2": 4},
            "tally": {**dict.fromkeys(TALLY, 0), "being_days": 10_000, "looks": more.pop("looks", 300), "lied_days": 500},
            "said": {**dict.fromkeys(SAID, 0), "looks_by_words": 100, "called_rightly": more.pop("rightly", 30), "advice": 200,
                     "advice_false": 20, "found_out": 2, "taught": 1},
            "lied": {"20": 0.5, "50": 0.25, "100": 0.1, "200": 0.05}, "alive_on": {"20": 20, "400": alive}, "seconds": 20.0, **more}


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
        self.assertIn("| company | 1000 | 100 % | 0 | 9.90 % | 10 % | 26 % | 50 % | 50 % | 32 of 64, 16 | 10 % | 5.0 % |", said)
        self.assertIn("| whole | 2000 | 12 of 16 | 50 % | 25 % | 10 % | 5 % | 9.90 % |", said)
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


if __name__ == "__main__":
    unittest.main()
