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


if __name__ == "__main__":
    unittest.main()
