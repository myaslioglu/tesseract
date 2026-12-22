"""The colony of evolve-6: its days, bodies, hive, weather, arms and records."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import beings                                             # noqa: E402
import crafts                                             # noqa: E402
from beings import ARMS, Params, World                    # noqa: E402
from mind import CHOICES, Genes, Reason                   # noqa: E402

CALM = dict(storm_start=0.0)                              # no storm ever


def world(arm="fixed", seed=7, **changed):
    return World(Params(**changed), seed, arm)


def scripted(w, plan):
    """The world, with each being's choice taken from `plan(being, possible)`."""
    def decide(being, senses, possible, felt_day):
        return plan(being, possible), Reason("instinct", "hunger", "energy", True, 0.0)
    return mock.patch.object(w, "decide", decide)


class Bodies(unittest.TestCase):
    def test_energy_is_accounted_for(self):
        w = world("lottery")
        seen = {}
        for _ in range(60):
            w.day()
            for b in w.alive + w.dead:
                seen[b.id] = b
        self.assertGreater(len(seen), 12)
        for b in seen.values():
            self.assertAlmostEqual(b.start_energy + b.income + b.received - b.spent - b.given, b.energy, places=9, msg=b.id)

    def test_each_choice_does_what_it_says(self):
        rows = {"rest": lambda b, e, t: self.assertLess(b.tired, t),
                "guard": lambda b, e, t: self.assertGreater(b.guard_until, 0),
                "study": lambda b, e, t: self.assertGreater(b.days_studied, 0)}
        for choice, check in rows.items():
            w = world(**CALM)
            b = w.alive[0]
            b.tired = 0.5
            with scripted(w, lambda being, possible, c=choice: c):
                w.day()
            check(b, b.start_energy, 0.5)
        w = world(**CALM)
        b = w.alive[0]
        b.hurt_since = 0
        with scripted(w, lambda being, possible: "repair" if "repair" in possible else "rest"):
            w.day()
        self.assertIsNone(b.hurt_since)

    def test_feeding_pays_by_skill_and_is_shared(self):
        rich = world(**CALM)
        for b in rich.alive:
            b.estimate = dict.fromkeys(crafts.CRAFTS, 1.0)
        with scripted(rich, lambda being, possible: "feed"), mock.patch.object(beings.crafts, "skill", return_value=1.0):
            rich.day()
        poor = world(**CALM)
        with scripted(poor, lambda being, possible: "feed"), mock.patch.object(beings.crafts, "skill", return_value=0.0):
            poor.day()
        self.assertGreater(sum(b.income for b in rich.alive), 0)
        self.assertEqual(sum(b.income for b in poor.alive), 0)
        crowded = world(supply=1.0, **CALM)
        for b in crowded.alive:
            b.estimate = dict.fromkeys(crafts.CRAFTS, 1.0)
        with scripted(crowded, lambda being, possible: "feed"), mock.patch.object(beings.crafts, "skill", return_value=1.0):
            crowded.day()
        self.assertLess(sum(b.income for b in crowded.alive), sum(b.income for b in rich.alive) / 2)

    def test_hurt_costs_until_repaired(self):
        w = world(**CALM)
        b = w.alive[0]
        b.hurt_since = 0
        before = {k: v.copy() for k, v in b.brains["recall"].items()}
        with scripted(w, lambda being, possible: "rest"):
            w.day()
        self.assertFalse(np.array_equal(before["Wu"], b.brains["recall"]["Wu"]))
        b.hurt_since = None
        kept = b.brains["recall"]["Wu"].copy()
        with scripted(w, lambda being, possible: "rest"):
            w.day()
        self.assertTrue(np.array_equal(kept, b.brains["recall"]["Wu"]))

    def test_a_hungry_being_asks_and_can_be_helped(self):
        w = world(**CALM)
        b, rich = w.alive[0], w.alive[1]
        b.energy, b.start_energy = 5.0, 5.0
        with scripted(w, lambda being, possible: "rest"):
            w.day()
        self.assertIn(b.id, w.board.needs)
        rich.energy, rich.start_energy = 30.0, 30.0
        rich.income = rich.spent = rich.given = rich.received = 0.0
        with scripted(w, lambda being, possible: "help" if being is rich and "help" in possible else "rest"):
            w.day()
        self.assertGreater(b.received, 0)
        self.assertEqual(b.received, rich.given)

    def test_starving_and_old_age_end_a_life(self):
        w = world(**CALM)
        a, b = w.alive[:2]
        a.energy, a.start_energy = 0.2, 0.2
        b.lifespan = 0
        with scripted(w, lambda being, possible: "rest"):
            w.day()
        causes = {x.id: x.cause for x in w.dead}
        self.assertEqual((causes[a.id], causes[b.id]), ("starved", "old age"))

    def test_a_child_inherits_and_starts_without_memory(self):
        w = world(**CALM)
        p = w.alive[0]
        p.energy = p.start_energy = 40.0
        p.born = -30
        with scripted(w, lambda being, possible: "breed" if being is p and "breed" in possible else "rest"):
            w.day()
        child = [b for b in w.alive if b.parent == p.id][0]
        self.assertEqual(child.generation, p.generation + 1)
        self.assertEqual((len(child.memory), child.days_learned), (0, 0))
        self.assertFalse(np.array_equal(child.genes.w, p.genes.w))
        self.assertLess(np.abs(child.genes.w - p.genes.w).max(), 0.5)
        near = np.abs(child.brains["lore"]["Wu"] - p.brains["lore"]["Wu"]).max()
        self.assertTrue(0 < near < p.brains["lore"]["Wu"].std())
        self.assertIn(child.id, p.children)
        fresh = w.senses(p)["new_child"]
        self.assertGreater(fresh, 0.8)
        for _ in range(9):
            with scripted(w, lambda being, possible: "rest"):
                w.day()
        self.assertEqual(w.senses(p)["new_child"] if p in w.alive else 0.0, 0.0)      # it fades as it may breed again

    def test_a_being_always_has_something_to_do(self):
        w = world(**CALM)
        b = w.alive[0]
        b.energy = 0.5
        self.assertEqual(set(w.possible(b)), {"feed", "study", "guard", "rest"})


class Hive(unittest.TestCase):
    def test_marks_fade(self):
        w = world(**CALM)
        w.board.alarm("x", 1.0)
        first = w.board.alarm_level()
        w.board.fade()
        self.assertAlmostEqual(w.board.alarm_level(), first * 0.6)
        for _ in range(20):
            w.board.fade()
        self.assertEqual(w.board.alarm_level(), 0.0)

    def test_an_attack_leaves_an_alarm(self):
        w = world(storm_start=1.0, storm_end=0.0, attack=1.0, breach=1.0, breach_guarded=1.0)
        w.day()
        self.assertTrue(all(b.hurt_since is not None for b in w.alive))
        self.assertGreater(w.board.alarm_level(), 0)

    def test_deaf_beings_hear_other_days(self):
        w = world("deaf")
        for _ in range(20):
            w.day()
        w.board.alarm("x", 1.0)
        heard = [w.senses(b, deaf=True)["alarm"] for b in w.alive for _ in range(8)]
        self.assertLess(np.mean(heard), 1.0)


class Weather(unittest.TestCase):
    def test_the_same_seed_gives_the_same_weather_in_every_arm(self):
        skies = {}
        for arm in ARMS:
            w = world(arm)
            for _ in range(40):
                w.day()
            skies[arm] = [(r["storm"], r["richness"]) for r in w.records], w.weather.draws
        first = skies["whole"]
        for arm in ARMS[1:]:
            self.assertEqual(skies[arm][0], first[0], arm)
            self.assertTrue(np.array_equal(skies[arm][1], first[1]), arm)

    def test_food_is_rich_and_lean_for_weeks(self):
        w = world(**CALM)
        r = np.array([w.weather.richness(d) for d in range(400)])
        self.assertTrue(((r >= 0.2) & (r <= 1.6)).all())
        for k in range(3):
            self.assertGreater(np.ptp(r[:, k]), 0.5)                       # it changes
            self.assertGreater(np.corrcoef(r[:-7, k], r[7:, k])[0, 1], 0.5)  # but not from one week to the next


class Arms(unittest.TestCase):
    def test_every_arm_runs_sixty_days(self):
        for arm in ARMS:
            with self.subTest(arm=arm), tempfile.TemporaryDirectory() as tmp:
                w = World(Params(), 7, arm, shares={"feed": 3, "study": 3, "guard": 1, "rest": 1})
                w.run(60, Path(tmp), choices=True)
                text = (Path(tmp) / "days.jsonl").read_text()
                days = [json.loads(line) for line in text.splitlines()]
                self.assertTrue(len(days) == 60 or days[-1]["alive"] == 0, len(days))   # a colony may die out
                self.assertNotIn("NaN", text)

    def test_the_fixed_rule_follows_its_list(self):
        w = world()
        b = w.alive[0]
        b.tired, b.energy = 0.0, 30.0
        cases = [(dict(hurt_since=0), {}, "repair"), (dict(energy=5.0), {}, "feed"),
                 (dict(energy=30.0), {"alarm": 0.5}, "guard"), (dict(energy=30.0, tired=0.9), {}, "rest"),
                 (dict(energy=30.0), {}, "study")]
        for body, hive, want in cases:
            for k, v in body.items():
                setattr(b, k, v)
            s = dict(w.senses(b), **hive)
            self.assertEqual(w.fixed_rule(b, s, w.possible(b)), want)
            b.hurt_since, b.tired, b.energy = None, 0.0, 30.0

    def test_the_rota_does_its_shares(self):
        w = World(Params(**CALM), 7, "rota", shares={"feed": 1, "rest": 3})
        for _ in range(30):
            w.day()
        counts = {c: sum(r["choices"].get(c, 0) for r in w.records) for c in CHOICES}
        self.assertGreater(counts["rest"], 2 * counts["feed"])
        self.assertEqual(sum(v for c, v in counts.items() if c not in ("feed", "rest")), 0)


class Records(unittest.TestCase):
    def test_a_run_writes_the_same_bytes_twice(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("a", "b"):
                World(Params(), 11, "whole").run(40, Path(tmp) / name, choices=True)
            for file in sorted((Path(tmp) / "a").iterdir()):
                self.assertEqual(file.read_bytes(), (Path(tmp) / "b" / file.name).read_bytes(), file.name)

    def test_a_run_writes_only_in_its_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            inside, outside = Path(tmp) / "run", Path(tmp) / "before"
            outside.mkdir()
            World(Params(), 7, "instinct").run(5, inside)
            self.assertEqual({p.name for p in Path(tmp).iterdir()}, {"run", "before"})
            self.assertEqual({p.name for p in inside.iterdir()}, {"config.json", "days.jsonl", "lives.jsonl"})

    def test_a_colony_that_dies_out_says_when(self):
        with tempfile.TemporaryDirectory() as tmp:
            w = World(Params(upkeep=20.0), 7, "whole")
            w.run(60, Path(tmp))
            days = [json.loads(line) for line in (Path(tmp) / "days.jsonl").read_text().splitlines()]
            self.assertEqual(days[-1]["alive"], 0)
            self.assertLess(len(days), 60)
            lives = [json.loads(line) for line in (Path(tmp) / "lives.jsonl").read_text().splitlines()]
            self.assertTrue(all(life["cause"] == "starved" for life in lives))

    def test_every_life_is_told_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            w = World(Params(), 7, "lottery")
            w.run(80, Path(tmp))
            ids = [json.loads(line)["id"] for line in (Path(tmp) / "lives.jsonl").read_text().splitlines()]
            self.assertEqual(len(ids), len(set(ids)))
            self.assertEqual(len(ids), len(w.dead) + len(w.alive))

    def test_ancestors_give_their_genes(self):
        genes = [Genes.random(np.random.default_rng(k)) for k in range(12)]
        w = World(Params(), 7, "whole", ancestors=[g.record() for g in genes])
        self.assertEqual([b.genes.record() for b in w.alive], [g.record() for g in genes])


class Ancestors(unittest.TestCase):
    """docs/evolve_ancestors.py: instincts that lived, not typed in."""

    def run_it(self, out, *args):
        script = Path(__file__).resolve().parent.parent / "docs" / "evolve_ancestors.py"
        done = subprocess.run([sys.executable, str(script), "--seeds", "1", "2", "3", "--days", "40", "--jobs", "1",
                               "--out", str(out), "--upkeep", "0.8", *args], capture_output=True, text=True, timeout=600)
        self.assertEqual(done.returncode, 0, done.stderr[-2000:])
        return json.loads(Path(out).read_text(encoding="utf-8"))

    def test_ancestors_are_drawn_from_the_living(self):
        with tempfile.TemporaryDirectory() as tmp:
            a = self.run_it(Path(tmp) / "a.json")
            b = self.run_it(Path(tmp) / "b.json")
            self.assertEqual(a, b)
            self.assertEqual(len(a["genes"]), 12)
            living = [json.dumps(g, sort_keys=True) for g in a["living"]]
            self.assertTrue(all(json.dumps(g, sort_keys=True) in living for g in a["genes"]))
            self.assertEqual(a["params"]["upkeep"], 0.8)
            World(Params(upkeep=0.8), 5, "whole", ancestors=a["genes"]).run(3)         # they can begin a colony


if __name__ == "__main__":
    unittest.main()
