# Tesseract beings, stage 1, part B: the study — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **Changed on the way.** The owner approved this plan and asked that the limit of 40 beings go (2026-12-23). So a fifth round
> of the pilot came first, with Task 1 in it, and the study runs in the world of round 5, not of round 4. The text that binds
> the analysis stands in docs/EVOLVE6.md; where the two differ, that one holds.

**Goal:** answer, on 100 fresh hives, whether beings that learn what helps in their hive keep it more alive than the same beings by instinct alone, and why.

**Architecture:** two arms more in `beings.py`; `docs/run_evolve6.py` runs every arm on the study's hives with the pilot's own `measure`; `docs/make_evolve6.py` makes the tests, tables and figures. The plan of the analysis stands in `docs/EVOLVE6.md`, committed with both scripts before the first run.

**Tech Stack:** Python 3.10+, NumPy; Matplotlib in `docs/` only.

**Spec:** docs/superpowers/specs/2026-12-23-tesseract-beings-design.md (with its Amendment); docs/EVOLVE6.md for what the pilot showed.

## Global Constraints

- World, ancestors and rule are those of the pilot's round 4, unchanged: `Params()` as committed, `data/evolve6/ancestors.json`. No number is tuned from here on.
- Fresh hives only: the first 50 seeds from 1001 up in which guarding shelters, and the first 50 in which studying does (`beings.Ways.of`). They are listed in the plan before a run.
- Every planned test is two-sided and is reported whatever it says. Nothing is added to the planned tests after the first run; what is looked at later is called exploratory.
- A hive that dies out counts as 0 and stays in.

## What is asked

The main number: days lived by all beings together, days 201-400 (at most 8000).

**Main tests** (paired by hive, Wilcoxon's signed-rank test, Holm's correction over the two, alpha 0.05):
1. *whole* against *instinct* in the 50 hives where studying shelters: does learning pay where instinct is wrong?
2. *whole* against *instinct* in the 50 hives where guarding shelters: what does learning cost where instinct is right?

**Second tests** (the same test, Holm's correction over all of them):
3. *whole* against *alone*, all 100: what is learning from each other worth?
4. *whole* against *deaf*, all 100: what is hearing one's own day worth?
5. *knowing* against *instinct*, where studying shelters: what is there to know?
6. *whole* against *knowing*, where studying shelters: how much of it is learned?
7. *careless* against *instinct*, where studying shelters: is it only that useless guarding stops?
8. *whole* against *fixed*, all 100: the beings beside the rule written by hand.
9. *told* against *fixed*, all 100.

**Told without a test:** the difference over all hives as a mixture; for every arm deaths by cause, attacks that got through, days at the limit of 40, choices, share of judgement; how often the unhurt are sheltered early and late in a run and in a life; the conditions of the pilot.

Two new arms, neither of which ever learns: *knowing*, instinct born believing what is true in its hive about shelter; *careless*, instinct that answers danger with nothing.

By the 80 hives already seen, test 1 has power near 1; test 2, a difference of -160 with a spread of 550, about one half: a cost that small may stay unproven, and the report says so.

---

### Task 1: The two arms

**Files:** Modify `beings.py`, `diary.py` (their names); Test `tests/test_beings.py`.

**Interfaces — Produces:** `ARMS` gains `"knowing"` and `"careless"`; both choose with `learned=True` on beliefs that no day changes.

- [ ] **Step 1: tests:** a *knowing* being's beliefs about danger are 1 for its hive's shelter and 0 for the rest, a *careless* one's are all 0; neither changes in 30 stormy days; where guarding shelters *knowing* chooses as *instinct* does, day by day; *careless* never goes on guard but by lot or whim; both tell no lesson as learned.
- [ ] **Steps 2-4:** fail; implement; pass.
- [ ] **Step 5: Commit** `feat(evolve-6): two arms that never learn, one that knows and one that does not care`

### Task 2: The plan of the analysis, and the two scripts

**Files:** Create `docs/run_evolve6.py`, `docs/make_evolve6.py`, `tests/test_evolve6_study.py`; Modify `docs/EVOLVE6.md` (a section "The study": the seeds and the text of "What is asked").

**Interfaces — Consumes:** `measure`, `one_run`, `table` of `docs/pilot_evolve6.py`. **Produces:** `data/evolve6/study/runs.json`, a row for each arm and hive; `signed_rank(differences) -> p` (exact up to 25 non-zero differences, normal with ties above); `holm(ps) -> list`.

- [ ] **Step 1: tests:** `signed_rank` against published small cases and against 10,000 sign flips; `holm` on a worked example; the seeds are 50 and 50, all above 1000, none used before; the whole analysis on built rows with a known answer.
- [ ] **Steps 2-4:** fail; implement; pass, and one small dry run (2 hives, 40 days) through both scripts.
- [ ] **Step 5: Commit** `docs(evolve-6): the study's plan, seeds and scripts, before its first run`

### Task 3: The runs

- [ ] **Step 1:** `python3 docs/run_evolve6.py` (100 hives, 11 arms, about an hour on this Mac). It can be stopped and goes on where it stopped.
- [ ] **Step 2:** ten runs again from their command lines: the same bytes.
- [ ] **Step 3: Commit** `data(evolve-6): the study's runs`

### Task 4: The report

- [ ] **Step 1:** `python3 docs/make_evolve6.py`: tests, tables and two figures (the differences hive by hive, by kind; sheltering over the days of a run) into `docs/EVOLVE6.md` and `docs/img/`.
- [ ] **Step 2:** README section 3.6, short, with a link.
- [ ] **Step 3:** a fresh reader checks every number and claim against the data; fix what it finds.
- [ ] **Step 4:** the whole suite; PR; merge on green CI.

**Then, with the owner's word:** the paper's fourth version, release 2.2.0 and its Zenodo version.
