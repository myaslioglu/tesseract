"""evolve-8: the pilot's verdict and the study's scripts, on rows whose answer is known."""
import contextlib
import importlib.util
import io
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import memory                                             # noqa: E402
from memory import ARMS                                   # noqa: E402

DATA = ROOT / "data" / "evolve8"


def script(name):
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, ROOT / "docs" / (name + ".py"))
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module                        # its workers have to find it by name
        spec.loader.exec_module(module)
    return sys.modules[name]


def there(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def hunger(k, right=True, saw=0, know=0.8, **more):
    return {"way": "store", "alive_at_sign": 30, "saw": saw if k else 0, "know": know if k else 0.0, "links": 2.0 if k else 0.0,
            "hold": 0.9 if k else 0.0, "strength": 0.2 if k else 0.0, "there": 30, "ready": 0.7 if k else 0.3, "through": 18 if k else 12,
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
                    days = (c["gain"] if k < c["wins"] else 990) if arm == "knowing" else 1250 if arm == "written" else 1000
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
        self.assertIn("| descent | 1000 | 100 % | 16 of 16 | 80 % (2.0) | 80 % (2.0) | 80 % (2.0) | 75 % |", said)
        self.assertIn("| descent | 30 % | 70 % | 70 % | 70 % | 40 % | 60 % | 60 % | 60 % | 30 % | 10 % | 10 % | 10 % |", said)
        self.assertIn("| forgets | 1000 | 100 % | 8 of 16 |", said)
        self.assertIn("- knowing less forgets: +22.2 % (standard error 3.5), better in 12 of 16", said)
        self.assertIn("- told less descent: +0.0 % (standard error 0.0), better in 0 of 16", said)

    def test_mouths_are_counted_for_those_who_hold_a_story(self):
        rows = [row(arm, changes, k, 1000) for k in range(2) for arm in ARMS for changes in (False, True)]
        for r in rows[:16]:                                                       # in the first hive ten beings hold one, by one mouth
            r["hungers"][1].update(hold=1 / 3, links=1.0)
        self.assertIn("80 %% (%.1f)" % ((10 * 1 + 27 * 2) / 37), script("pilot_memory").table(rows, False, "from_second"))

    def test_a_round_has_hives_of_its_own(self):
        pilot = script("pilot_memory")
        seen = [seed for first in pilot.FIRST_SEED.values() for seed in range(first, first + pilot.MOST_HIVES)]
        self.assertEqual(len(set(seen)), len(seen))
        self.assertTrue(2900 < min(seen) and max(seen) < 3001)                    # the study of evolve-7 begins there
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            pilot.main(["--round", "1", "--hives", str(pilot.MOST_HIVES + 1)])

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
                    r["from_third"] = 5000 + luck + {"weighed": 300, "told": 400}.get(arm, 0)
                    out.append(r)
        return out

    def test_the_hives_are_fresh_and_half_of_each_kind(self):
        run = script("run_memory")
        hives = run.hives(6001, 150)
        self.assertEqual({k: len(v) for k, v in hives.items()}, {"guard": 150, "study": 150})
        self.assertTrue(6001 <= min(map(min, hives.values())) and max(map(max, hives.values())) < 7000)
        todo = run.todo()
        self.assertEqual(len(todo), 300 * 8 * 2)
        self.assertEqual(len(set(todo)), len(todo))
        self.assertEqual({seed for _, seed in todo}, set(hives["guard"] + hives["study"]))

    def test_the_planned_tests_find_what_is_there(self):
        make = script("make_memory")
        tests = {t["name"]: t for t in make.planned(self.rows())}
        self.assertEqual([t["family"] for t in tests.values()], ["main"] * 3 + ["second"] * 9)
        self.assertEqual(set(tests), set(make.WORTH))
        about = lambda name: tests[name]["mean"]
        self.assertAlmostEqual(about("told - descent"), 200, delta=20)
        self.assertAlmostEqual(about("written - told"), 1000, delta=20)
        self.assertAlmostEqual(about("written - told, it changes"), -200, delta=20)
        self.assertAlmostEqual(about("written - told, after the change"), -400, delta=20)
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
        rows[16]["hungers"][1]["lesson"] = None
        rows[16].update(alive=0, last_day=240)
        rows[1]["hungers"][2]["lesson"] = False                                   # the same arm, where it changes, its third
        rows[1]["hungers"][2]["there"] = 60
        stays, changes = script("make_memory").told(rows).split("before the third hunger")
        self.assertIn("| forgets | 0 of 4 | 1 of 3 | 0 of 3 | 0 of 3 | 0, 1, 0, 0 | 1 |", stays)
        self.assertIn("| tellers | 0 of 4 | 0 of 4 | 0 of 4 | 0 of 4 | 0, 0, 0, 0 | 0 |", stays)
        self.assertIn("| forgets | 0 of 4 | 0 of 4 | 1 of 4 | 0 of 4 | 0, 0, 0, 0 | 0 |", changes)
        self.assertIn("9.0 days a hive given to telling, 40.0 heard", stays)
        self.assertIn("9.0 days a hive given to telling, 40.0 heard", changes)
        each = {r["seed"]: r["third"] / r["hungers"][2]["there"] for r in rows if r["arm"] == "forgets" and r["changes"]}
        self.assertIn("forgets %.1f" % (sum(each.values()) / 4), changes)                      # days for each being that was there

    @unittest.skipUnless(importlib.util.find_spec("matplotlib"), "needs matplotlib")
    def test_both_figures_are_drawn(self):
        make, rows = script("make_memory"), self.rows()
        with tempfile.TemporaryDirectory() as folder:
            make.figures(rows, make.planned(rows), Path(folder))
            self.assertEqual({f.name for f in Path(folder).iterdir()}, {"memory_worth.png", "memory_ready.png"})

    def test_a_run_made_again_is_compared(self):
        run = script("run_memory")
        born = json.loads((ROOT / "data" / "evolve7" / "ancestors.json").read_text(encoding="utf-8"))
        some, quick = [(("told", False), 3), (("written", True), 4)], {"founder_blocks": 1}
        rows = [script("pilot_memory").one_run((which, seed, quick, born, 12)) for which, seed in some]
        self.assertEqual(run.again(rows, 2, born, jobs=1, days=12, numbers=quick), (2, 2))
        rows[0]["main"] += 1
        self.assertEqual(run.again(rows, 2, born, jobs=1, days=12, numbers=quick), (1, 2))

    def test_a_row_a_run_and_it_goes_on_where_it_was(self):
        run = script("run_memory")
        born = json.loads((ROOT / "data" / "evolve7" / "ancestors.json").read_text(encoding="utf-8"))
        some = [((arm, changes), seed) for arm, changes in (("told", False), ("written", True)) for seed in (3, 4)]
        quick = {"founder_blocks": 1, "first_from": 10, "first_to": 11, "again_from": 14, "again_to": 15, "lasts": 3, "red_evenings": 5}
        with tempfile.TemporaryDirectory() as folder:
            out, made = Path(folder) / "runs.jsonl", Path(folder) / "made.json"
            again = lambda most=None: run.run(some, out, born, jobs=1, days=15, numbers=quick, most=most)
            again(1)
            self.assertEqual(len(run.rows_of(out)), 1)
            again()
            lines = out.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 4)
            out.write_text("\n".join(lines[:2]) + "\n" + lines[2][:50], encoding="utf-8")                         # cut in the middle of a row
            again()
            plain = lambda text: [{k: v for k, v in json.loads(line).items() if k != "seconds"} for line in text]
            self.assertEqual(plain(out.read_text(encoding="utf-8").splitlines()), plain(lines))
            self.assertEqual({f.name for f in Path(folder).iterdir()}, {"runs.jsonl", "made.json"})
            code = json.loads(made.read_text(encoding="utf-8"))
            made.write_text(json.dumps({**code, "code": {**code["code"], "commit": "later"}}), encoding="utf-8")
            again()
            for other in ({"code": {**code["code"], "memory.py": "another"}}, {"days": 16}, {"founders": "others"}, {"numpy": "0.1"},
                          {"numbers": {}}):
                made.write_text(json.dumps({**code, **other}), encoding="utf-8")
                with self.assertRaises(SystemExit, msg=other):
                    again()
            made.unlink()
            with self.assertRaises(SystemExit):                                   # rows that nobody knows the programs of
                again()

    def test_a_worker_ends_with_the_runner(self):
        """However the runner is stopped, nothing goes on in the background."""
        code = ("import os, sys, time; sys.path[:0] = [%r, %r]; import run_memory as r\n"
                "if __name__ == '__main__':\n    pool = r.workers(2)\n"
                "    print(*{pool.submit(os.getpid).result() for _ in range(2)}, flush=True); time.sleep(60)\n")
        with tempfile.TemporaryDirectory() as folder:
            main = Path(folder) / "main.py"
            main.write_text(code % (str(ROOT / "docs"), str(ROOT)), encoding="utf-8")
            runner = subprocess.Popen([sys.executable, "-B", str(main)], stdout=subprocess.PIPE, text=True)
            pids = {int(x) for x in runner.stdout.readline().split()}
            self.addCleanup(lambda: [os.kill(pid, signal.SIGKILL) for pid in pids if there(pid)])
            self.assertTrue(pids and runner.pid not in pids)
            runner.kill()
            runner.wait()
            runner.stdout.close()
            for _ in range(100):
                if not any(map(there, pids)):
                    break
                time.sleep(0.2)
            self.assertFalse(any(map(there, pids)))


class Beyond(unittest.TestCase):
    """docs/explore_memory.py: what is told beyond the plan, on rows whose answer is known, and that its hives are those of the study."""
    QUICK = {"founder_blocks": 2, "founder_energy": 30.0, "first_from": 12, "first_to": 13, "again_from": 20, "again_to": 21, "lasts": 4,
             "red_evenings": 5}

    def test_what_is_read_from_the_rows(self):
        explore = script("explore_memory")
        rows = [row(arm, changes, k, 1000) for k in range(4) for arm in ARMS for changes in (False, True)]
        for r in rows[:16]:                                                       # in the first hive ten beings, and all of them know
            r["hungers"][1].update(alive_at_sign=10, know=1.0, strength=0.5)
        self.assertIn("| told | %.0f %% | %.2f | 70 %% |" % (100 * (10 + 3 * 24) / 100, (10 * 0.5 + 90 * 0.2) / 100), explore.held(rows))
        for r in rows:
            if r["arm"] == "written" and r["changes"] and r["seed"] < 3:
                r["hungers"][2]["lesson"], r["hungers"][3]["ready"] = False, 0.1
        rows[-1]["hungers"][2]["lesson"] = None                                   # nobody was left in it
        said = explore.after_the_third(rows)
        self.assertIn("| written | right | 1 | 70 % | 10 % | 1 of 1 |", said)
        self.assertIn("| written | wrong | 3 | 10 % | 10 % | 3 of 3 |", said)
        self.assertIn("| knowing | right | 3 | 70 % | 10 % | 3 of 3 |", said)
        for r in rows:
            if r["arm"] == "told":
                r["from_second"] = 1100
        self.assertIn("told 110 %, tellers 100 %", explore.over_all(rows))
        for r in rows:
            r["third"], r["from_third"] = (160, 400) if r["arm"] == "tellers" else (200, 500)
        said = explore.after_the_change(rows)
        self.assertIn("- in the sixty days, tellers less told: -20.0 % (-20.0 to -20.0), better in 0 hives, worse in 4", said)
        self.assertIn("- from the third hunger to the end, written less forgets: +0.0 %", said)
        self.assertIn("more than 100 fewer in 0, 25 or less either way in 4", said)
        whole = [row(arm, changes, seed, 1000 + 100 * (arm == "told" and seed % 2)) for (arm, changes), seed in script("run_memory").todo()]
        for r in whole:
            r["hungers"][0]["way"] = memory.WAYS[r["seed"] % 3]
        said = explore.in_parts(whole)                                            # better by a tenth, in the hives of odd seeds
        self.assertEqual(len(said.splitlines()), 3)
        odd = [seed for seed in script("run_memory").hives(6001, 150)["guard"]]
        self.assertIn("- told less descent: guarding shelters %+.1f %%" % (10 * sum(s % 2 for s in odd) / len(odd)), said)

    def test_a_hive_goes_on_as_it_was(self):
        explore, born = script("explore_memory"), json.loads((ROOT / "data" / "evolve7" / "ancestors.json").read_text(encoding="utf-8"))
        long = explore.on_and_on((3, "written", 60, self.QUICK))
        short = script("pilot_memory").one_run((("written", True), 3, self.QUICK, born, 40))
        self.assertEqual(long["hungers"][0], short["hungers"][0])
        self.assertEqual([h["way"] for h in long["hungers"][:2]], [h["way"] for h in short["hungers"][:2]])

    def test_one_that_is_made_to_do_otherwise(self):
        explore = script("explore_memory")
        got = [explore.one_young((seed, "written", one, {**self.QUICK, "leaves": 1.0})) for seed in (3, 4, 5) for one in (None, "right", "other")]
        self.assertTrue(all(g["hungers"][:2] == got[3 * (k // 3)]["hungers"][:2] for k, g in enumerate(got)))         # one hive until then
        ready = [sum(g["hungers"][2]["ready"] * g["hungers"][2]["there"] for g in got[k::3] if g["met"]) for k in range(3)]
        self.assertGreater(ready[1], ready[0])
        self.assertLessEqual(ready[2], ready[0])
        self.assertTrue(all(0 <= g["of_it"] <= g["alive"] and 0 <= g["holds"][0] <= g["holds"][1] for g in got))
        self.assertTrue(all(g["holds"][2] <= g["holds"][1] for g in got))
        self.assertTrue(all(g["of_it"] == 0 for g in got[0::3]))
        said = explore.what_one_is_worth(got)
        self.assertIn("| written | one young being, what helps nothing |", said)
        self.assertRegex(said, r"- written, one young being, what helps now: [+-]\d+ days \(")
        self.assertIn("- written: where nobody was made to, somebody did something of what helps now in", said)

    def test_what_a_wrong_lesson_is(self):
        explore = script("explore_memory")
        rows = [row(arm, True, k, 1000) for k in range(3) for arm in ARMS]
        for r in rows:
            r["hungers"][2]["lesson"] = r["seed"] != 1 if r["arm"] in ("told", "written") else False
        self.assertEqual(explore.wrong_in(rows), [(1, "told", {}), (1, "written", {})])
        got = [explore.left_with((k, "written", self.QUICK)) for k in (3, 4)]
        self.assertTrue(all(0 <= g["hold"] <= g["left"] for g in got))
        known = [{"arm": "told", "left": 4, "hold": 1, "believed": 0.2}, {"arm": "told", "left": 6, "hold": 0, "believed": 0.3},
                 {"arm": "told", "left": 0, "hold": 0, "believed": None}]
        self.assertIn("- told: in 2 hives with a wrong lesson 1 of 10 beings left hold that what helped before helps; it is believed 0.25, "
                      "where who knows nothing expects 0.35", explore.what_wrong_means(known))

    def test_what_a_way_is_worth_without_birth(self):
        explore = script("explore_memory")
        rows = [row(arm, False, k, {"forgets": 1000, "descent": 1200}.get(arm, 1300)) for k in (3, 4) for arm in ARMS]
        got = [explore.without_birth((k, arm, self.QUICK)) for k in (3, 4) for arm in ("told", "written")]
        self.assertTrue(all(g["from_second"] >= 0 for g in got))
        known = [{"seed": k, "arm": arm, "from_second": 1100} for k in (3, 4) for arm in ("told", "written")]
        said = explore.worth_alone(known, rows)
        self.assertIn("- told without birth less forgets: +10.0 % (+10.0 to +10.0), better in 2 of 2 hives, worse in 0", said)
        self.assertIn("- written less written without birth: +20.0 %", said)
        for kind, knows in ((memory.Memory, True), (explore.NotByBirth, False)):
            w = explore.world(3, "told", False, kind, **self.QUICK)
            w.alive[0].lore = memory.Lore(w.p, held=[0.9, 0.1, 0.1], links=0)
            self.assertEqual(w._child(w.alive[0]).lore.strength() > 0, knows)

    def test_who_is_shown_what_helps_does_it(self):
        explore = script("explore_memory")
        got = [explore.shown((seed, some, {**self.QUICK, "leaves": 1.0})) for some in (0.0, 1.0) for seed in (3, 4, 5)]
        done = {some: [g[2] for g in got if g[0] == some and g[2] is not None] for some in (0.0, 1.0)}
        self.assertTrue(done[0.0] and done[1.0])
        self.assertGreater(sum(done[1.0]) / len(done[1.0]), sum(done[0.0]) / len(done[0.0]))
        self.assertGreater(sum(done[1.0]) / len(done[1.0]), 0.7)
        self.assertIn("- 100 % are shown what helps now:", explore.minds(got))


if __name__ == "__main__":
    unittest.main()
