"""The evolve-4 pilot, docs/pilot_evolve4.py: blind to every contrast, it judges five mechanism criteria, shows what a
breach cost in vertical as a diagnostic, and projects the study's compute; it refuses the values the design fixes a
priori, the study's seeds, and a folder outside its own. No world runs in these tests."""
import copy
import importlib.util
import re
import shutil
import tempfile
import unittest
from pathlib import Path

from helpers import REPO, run

SCRIPT = REPO / "docs" / "pilot_evolve4.py"
spec = importlib.util.spec_from_file_location("pilot_evolve4", SCRIPT)
pilot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pilot)

T_Q, GENS = 15, 30      # the quantum era's first generation and a run's length, as in the pilot's world
COUNTS = ("attacks", "breaches", "free_breaches", "detected", "offers", "starved", "competent", "accepted", "installs",
          "reverts", "forgeries", "forgeries_accepted", "sink", "imm_costs", "trapdoored")


def record(gen, **counts):
    """A generation record as an immune run writes it, its counts 0 unless given."""
    return {"gen": gen, "pop": 12, "surv": 6, "born": 12, "hunts": 0, "mean_acc": 0.9,
            "b": round(8 + gen / 3, 4), "quantum_share": 1.0 if gen >= T_Q else 0.0, **dict.fromkeys(COUNTS, 0),
            "mean_bits": 12.0, "scheme_hist": {"none": 0, "classical": 12, "hash": 0}, **counts}


def run_log(gens=GENS, **counts):
    """One seed's generation log, with the same counts every generation; fewer than GENS records: it died out."""
    return [record(gen, **counts) for gen in range(gens)]


def seeds(n=6, **counts):
    return [run_log(**counts) for _ in range(n)]


def healthy():
    """Six seeds an arm in which every criterion passes: vertical breached half the time, both's channel busy."""
    return {"vertical": seeds(attacks=10, breaches=5, detected=5, competent=4),
            "both": seeds(attacks=10, breaches=2, detected=2, competent=3, offers=9, starved=1, accepted=2,
                          installs=2, forgeries=4, forgeries_accepted=1),
            "fixed": seeds(attacks=10)}


class BreachRate(unittest.TestCase):
    def test_breach_rate_counts_missing_generations_as_one(self):
        """Rates of 0.5 at generations 15 and 16, then extinction: 17 counts as 1, so 2/3; nothing before 15 counts."""
        gens = run_log(gens=T_Q, attacks=4) + [record(15, attacks=4, breaches=2), record(16, attacks=2, breaches=1)]
        self.assertAlmostEqual(pilot.breach_rate(gens, 15, 18), 2 / 3)

    def test_breach_rate_skips_a_generation_without_attacks(self):
        """0.5, a generation no one was attacked in, then 0.25: the mean of the two rates, 0.375."""
        gens = run_log(gens=T_Q, attacks=4, breaches=4) + [record(15, attacks=2, breaches=1), record(16),
                                                           record(17, attacks=4, breaches=1)]
        self.assertAlmostEqual(pilot.breach_rate(gens, 15, 18), 0.375)

    def test_breach_rate_is_none_without_a_quantum_window(self):
        """A quantum era after the last generation, or one without an attack, has no rate; the criteria fail on it,
        and nothing divides by zero."""
        self.assertIsNone(pilot.breach_rate(run_log(attacks=4, breaches=1), 99, GENS))
        self.assertIsNone(pilot.breach_rate(run_log(), T_Q, GENS))
        judged = pilot.criteria(healthy(), 99, GENS)
        self.assertEqual(judged["M1"], {"value": {"breach_rate": None, "extinct": 0}, "pass": False})
        self.assertEqual(judged["M2"], {"value": {"seeds": 0, "of": 6, "honest_installs": 0}, "pass": False})
        for criterion in ("M3", "M4"):
            self.assertEqual(judged[criterion], {"value": None, "pass": False}, criterion)
        self.assertEqual(judged["M5"], {"value": 6, "pass": True})      # alive at the last generation all the same
        self.assertEqual(pilot.breach_cost(healthy(), 99, GENS), {"mean": None, "costly": None})


class Criteria(unittest.TestCase):
    def test_criteria_never_read_the_breaches_of_both_or_fixed(self):
        """Every breach and attack of both and fixed changed, or gone: the same criteria. Changed in vertical: not."""
        logs = healthy()
        seen = pilot.criteria(logs, T_Q, GENS)
        changes = {"every attack a breach": lambda rec: rec.update(attacks=50, breaches=50),
                   "not one breach": lambda rec: rec.update(attacks=50, breaches=0),
                   "neither count recorded": lambda rec: (rec.pop("attacks"), rec.pop("breaches"))}
        for name, change in changes.items():
            with self.subTest(change=name):
                changed = copy.deepcopy(logs)
                for arm in ("both", "fixed"):
                    for gens in changed[arm]:
                        for rec in gens:
                            change(rec)
                self.assertEqual(pilot.criteria(changed, T_Q, GENS), seen)
        changed = copy.deepcopy(logs)                   # the same change in vertical is seen: the check above can fail
        for gens in changed["vertical"]:
            for rec in gens:
                changes["every attack a breach"](rec)
        self.assertNotEqual(pilot.criteria(changed, T_Q, GENS), seen)

    def test_each_criterion_passes_and_fails_at_its_threshold(self):
        """Spec §5.5's thresholds, each met exactly and missed by a little, with every other arm as in healthy()."""
        def judged(criterion, **arms):
            return pilot.criteria(dict(healthy(), **arms), T_Q, GENS)[criterion]

        # M1: vertical's mean breach rate from 0.2 to 0.8, both ends included; at most one seed extinct
        for breaches, attacks, passes in ((1, 5, True), (4, 5, True), (19, 100, False), (81, 100, False)):
            with self.subTest(M1="breached %d of %d" % (breaches, attacks)):
                self.assertEqual(judged("M1", vertical=seeds(attacks=attacks, breaches=breaches)),
                                 {"value": {"breach_rate": breaches / attacks, "extinct": 0}, "pass": passes})
        for extinct, rate, passes in ((1, (1 + 5 * 0.2) / 6, True), (2, (2 + 4 * 0.2) / 6, False)):
            with self.subTest(M1="%d seeds extinct" % extinct):    # dead before T_Q: a breach rate of 1 from then on
                m1 = judged("M1", vertical=[run_log(gens=10, attacks=5, breaches=1) for _ in range(extinct)]
                            + seeds(6 - extinct, attacks=5, breaches=1))
                self.assertAlmostEqual(m1["value"]["breach_rate"], rate)
                self.assertEqual(m1["value"]["extinct"], extinct)
                self.assertIs(m1["pass"], passes)

        # M2 (revised with the user after the pilot): in every seed of both but at most one, an honest install,
        # installs − forgeries_accepted (ruling R11), in some generation from T_Q on. Whether the channel goes on
        # carrying cures is part of both's outcome, a poisoned channel can collapse, and M2 does not ask it.
        def without_cure(n, how):
            """healthy()'s both, with `n` seeds that carry no honest install from T_Q on, in the way `how` says."""
            logs = healthy()["both"]
            for gens in logs[:n]:
                if how == "dead before T_Q":
                    del gens[T_Q - 2:]
                for rec in gens[T_Q:]:
                    if how == "nothing installed":
                        rec.update(accepted=0, installs=0, forgeries_accepted=0)
                    elif how == "every install forged":
                        rec.update(forgeries_accepted=rec["installs"])
            return logs

        honest_from_t_q = 6 * (GENS - T_Q) * 1                  # healthy(): one honest install a generation
        for n, how, passes in ((1, "nothing installed", True), (2, "nothing installed", False),
                               (1, "every install forged", True), (2, "every install forged", False),
                               (1, "dead before T_Q", True), (2, "dead before T_Q", False)):
            with self.subTest(M2="%d seeds, %s" % (n, how)):
                m2 = judged("M2", both=without_cure(n, how))
                self.assertEqual((m2["value"]["seeds"], m2["value"]["of"], m2["pass"]), (6 - n, 6, passes))
                self.assertEqual(m2["value"]["honest_installs"], (6 - n) * (GENS - T_Q))
        self.assertEqual(judged("M2")["value"], {"seeds": 6, "of": 6, "honest_installs": honest_from_t_q})
        with self.subTest(M2="a channel that collapses after carrying a cure"):   # counts: it carried one
            both = healthy()["both"]
            for gens in both:
                for rec in gens[T_Q + 2:]:                      # honest installs at 15 and 16, then only forgeries
                    rec.update(forgeries_accepted=rec["installs"])
            m2 = judged("M2", both=both)
            self.assertEqual((m2["value"]["seeds"], m2["value"]["honest_installs"], m2["pass"]), (6, 12, True))
        with self.subTest(M2="honest installs only before T_Q"):  # the window starts at T_Q
            both = healthy()["both"]
            for gens in both[:2]:
                for rec in gens[T_Q:]:
                    rec.update(accepted=0, installs=0, forgeries_accepted=0)
            self.assertEqual(judged("M2", both=both)["value"]["seeds"], 4)

        # M3: under 25% of both's offers starved, an offer being sent or starved; before T_Q they all starved
        for starved, sent, passes in ((25, 75, False), (24, 76, True)):
            with self.subTest(M3="%d starved, %d sent" % (starved, sent)):
                both = healthy()["both"]
                for gens in both:
                    for rec in gens:
                        quantum = rec["gen"] >= T_Q
                        rec.update(starved=starved if quantum else 9, offers=sent if quantum else 0)
                self.assertEqual(judged("M3", both=both), {"value": starved / (starved + sent), "pass": passes})

        # M4: 5% to 95% of both's forged offers accepted, both ends included; none before T_Q
        for accepted, passes in ((4, False), (5, True), (95, True), (96, False)):
            with self.subTest(M4="%d of 100 forgeries accepted" % accepted):
                both = healthy()["both"]
                for gens in both:
                    for rec in gens:
                        rec.update(forgeries=100, forgeries_accepted=accepted if rec["gen"] >= T_Q else 0)
                self.assertEqual(judged("M4", both=both), {"value": accepted / 100, "pass": passes})

        # M5: fixed alive at the last generation in every seed
        for last, alive, passes in ((GENS, 6, True), (GENS - 1, 5, False)):
            with self.subTest(M5="one seed's log ends at generation %d" % (last - 1)):
                fixed = [run_log(gens=last, attacks=10)] + seeds(5, attacks=10)
                self.assertEqual(judged("M5", fixed=fixed), {"value": alive, "pass": passes})


class Diagnostic(unittest.TestCase):
    def test_what_a_breach_cost_is_read_from_vertical_alone(self):
        """In vertical from T_Q on, 5 breaches a generation took 12 energy in all, and 1 of them took none: a breach
        took 2.4 on average, and 80% took at least 1 (ruling I3). Every breach count of both and fixed changed, or
        gone: the same numbers. Changed in vertical: not."""
        logs = healthy()
        for gens in logs["vertical"]:
            for rec in gens:
                rec.update(sink=12, free_breaches=1) if rec["gen"] >= T_Q else rec.update(sink=99, free_breaches=5)
        seen = pilot.breach_cost(logs, T_Q, GENS)
        self.assertAlmostEqual(seen["mean"], 12 / 5)
        self.assertAlmostEqual(seen["costly"], 1 - 1 / 5)
        changes = {"every attack a costly breach": lambda rec: rec.update(attacks=50, breaches=50, sink=500,
                                                                           free_breaches=0),
                   "every breach free": lambda rec: rec.update(breaches=5, sink=0, free_breaches=5),
                   "no count recorded": lambda rec: [rec.pop(k) for k in ("breaches", "sink", "free_breaches")]}
        for name, change in changes.items():
            with self.subTest(change=name):
                changed = copy.deepcopy(logs)
                for arm in ("both", "fixed"):
                    for gens in changed[arm]:
                        for rec in gens:
                            change(rec)
                self.assertEqual(pilot.breach_cost(changed, T_Q, GENS), seen)
        changed = copy.deepcopy(logs)                   # the same change in vertical is seen: the check above can fail
        for gens in changed["vertical"]:
            for rec in gens:
                changes["every breach free"](rec)
        self.assertEqual(pilot.breach_cost(changed, T_Q, GENS), {"mean": 0.0, "costly": 0.0})

    def test_check_prints_the_diagnostic_as_one_and_the_honest_installs_beside_m2(self):
        lines = pilot.diagnostics({"mean": 2.4, "costly": 0.8}, T_Q)
        self.assertEqual(lines, ["diagnostic, not a criterion: vertical from generation 15, the mean energy a breach "
                                 "took: 2.40",
                                 "diagnostic, not a criterion: vertical from generation 15, breaches that took at "
                                 "least 1: 80.0%"])
        self.assertTrue(all(line.endswith("no breach to count")
                            for line in pilot.diagnostics({"mean": None, "costly": None}, T_Q)))
        m2 = [line for line in pilot.verdicts(pilot.criteria(healthy(), T_Q, GENS), T_Q, 6) if line.startswith("M2")]
        self.assertEqual(m2, ["M2 PASS  both, seeds with an honest install from generation 15: 6 of 6; "
                              "honest installs: 90   (at most 1 without)"])


class Rules(unittest.TestCase):
    def test_the_upkeep_rule(self):
        """c_u makes the fixed arm's cassette cost its share of the median gain: 44 bits sign in 96 bytes, 40 in 82.
        A life that gains nothing has no share to give: the rule refuses it."""
        self.assertAlmostEqual(pilot.cu_for(80, 0.25), 0.25 * 80 / 96)
        self.assertAlmostEqual(pilot.cu_for(80, 0.10, fixed_bits=40), 0.10 * 80 / 82)
        for median in (0, -3):
            with self.subTest(median=median), self.assertRaises(ValueError):
                pilot.cu_for(median, 0.25)

    def test_the_projection(self):
        """Runs of 300 s on average: the study's 140 take 300 × 140 / 8 s, 1.458 h, on 8 workers."""
        self.assertAlmostEqual(pilot.projection_hours([240, 300, 360]), 300 * 140 / 8 / 3600)
        self.assertEqual(round(pilot.projection_hours([300]), 3), 1.458)
        self.assertAlmostEqual(pilot.projection_hours([300], runs=70, workers=4), 300 * 70 / 4 / 3600)


class CommandLine(unittest.TestCase):
    def refused(self, args):
        """Start the pilot with `args`; it must stop with exit 2 before anything runs. Returns what it said.

        The pilot runs from a folder that holds it and immune.py but no world_net.py, so no world could run
        even if it tried; and no runs/ folder may appear.
        """
        with tempfile.TemporaryDirectory() as tmp:
            here = Path(tmp)
            (here / "docs").mkdir()
            shutil.copy(SCRIPT, here / "docs")
            shutil.copy(REPO / "immune.py", here)
            done = run(here / "docs" / SCRIPT.name, args, cwd=here, timeout=60)
            self.assertEqual(done.returncode, 2, done.stderr)
            self.assertEqual(done.stdout, "")
            self.assertFalse((here / "runs").exists())
            return done.stderr

    def test_the_pilot_refuses_values_fixed_in_advance(self):
        """A flag that would set a value fixed a priori stops the pilot with exit 2 before anything runs."""
        for flag, args in (("--forge-rate", ["check", "--immune-upkeep", "0.05", "--forge-rate", "0.5"]),
                           ("--attack-rounds", ["check", "--immune-upkeep", "0.05", "--attack-rounds=4"]),
                           ("--seed", ["gain", "--seed", "101"])):      # --seed, not --seeds
            with self.subTest(args=" ".join(args)):
                self.assertRegex(self.refused(args), re.escape(flag) + r"(?![\w-]).*a priori")   # why, not "unknown"

    def test_the_pilot_never_runs_a_study_seed_or_writes_outside_its_folder(self):
        """--seeds that reach any of the study's seeds, 7 to 26, and a --label that would leave runs/pilot4/, stop the
        pilot with exit 2 before anything runs."""
        for seeds in ("7-12", "20-30", "1-200", "26"):
            with self.subTest(seeds=seeds):
                said = self.refused(["check", "--immune-upkeep", "0.05", "--seeds", seeds])
                self.assertRegex(said, r"--seeds(?![\w-]).*seeds 7 to 26 are the study's")
        for label in ("../x", "a/b", "..", "/tmp/x"):
            with self.subTest(label=label):
                self.assertRegex(self.refused(["gain", "--label", label]), r"--label(?![\w-]).*a folder name")


if __name__ == "__main__":
    unittest.main()
