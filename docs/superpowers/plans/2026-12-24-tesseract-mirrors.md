# Two mirrors, and advice (evolve-7, part D) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** beings to whom others say "you have changed", "you are not like us" and "this does me good"; a study of what that adds to doubt of one's own, whether it can stand in for it, and when it leads astray.

**Architecture:** one new module, `mirrors.py`, a subclass of `selves.Selves`. `selves.py`, `beings.py` and `mind.py` are not touched. Scripts of search, pilot, study and analysis follow those of evolve-7 and import from them what is the same.

**Tech Stack:** Python 3.10+, NumPy; Matplotlib only for figures; `unittest`.

**Spec:** `docs/superpowers/specs/2026-12-24-tesseract-mirrors-design.md`, approved by the owner. A throwaway prototype is in the git-ignored ledger folder (`proto.py`): a source of sizes, not of code.

**Execution:** inline by the main session; one independent review before the study begins, one reader of the results.

## Global Constraints

- `selves.py`, `beings.py`, `mind.py` stay byte for byte what the study of evolve-7 ran on. A hive of `mirrors.py` in which nobody says anything lives the same days as the same hive of `selves.py`.
- "What others can see of a being is what anybody beside it could: how it answers at the food, and how many days it has gone without rest. Nothing else."
- Mirrors say no more than "changed" or "not like us"; advice is what the adviser believes, true or not.
- No sense, choice or draw of a being depends on the world's truth, in any arm but *told*.
- No claim of consciousness. English in the repository, no private details, no attribution lines. Lines to 125.
- Tests lean on no single course of chance: each is tried over shifted seeds before it is committed. CI stays under 11 minutes.
- Seeds: tuning 2031-2060 and 2001-2026 (used before for that), pilot 2601 on, a hundred apart a round; study 4001 up (the usual world), 5001 up (the shared lie). All seeds below 60000 that earlier work names are not touched.

## Review Focus

- A newborn nobody has seen yet, and the last being of a hive: nobody to compare with, nobody to advise.
- A being that has just begun again hears no advice for ten days, but the mirrors go on speaking to it.
- A word that goes astray to a being that dies the same day.
- Both mirrors speak at once: the stronger counts, not the sum.
- A hive in which all share the lie and one is told another lie on top.

---

### Task 1: what others see, and what the mirrors say

**Files:** Create `mirrors.py`, `tests/test_mirrors.py`

**Produces:** `Company(own=True, remembers=False, compares=False, advice=False, astray=False)`; `ARMS: dict[str, Company | None]` with `whole, mirrored, advised, company, remembered-alone, compared-alone, mirrored-alone, advised-alone, company-alone, astray, blind, told`; `Numbers(selves.Numbers)` with `known_meals=3`, `known_days=6`, `too_far=1.5`; `Heeds(answers, rest)` with `BOUNDS`, `random(rng)`, `mutated(rng)`, `record()`, `read(record)`; `Mirrors(numbers, seed, arm, ancestors=None, doubt=None, heeds=None, shared=0.0)`.

- [ ] Test: for `whole`, `blind`, `told` a hive of `Mirrors` and one of `Selves` with the same seed, founders and numbers have the same `records` and the same beings in the end (60 days). Genes for heeding draw from a generator of their own.
- [ ] Test: a being that rested every other day for twenty days and not for the last seven hears "remembers, rest"; one that never rested does not; one that rests in a hive whose others have not for eight days hears "compares, rest", and so does one that does not where the others do.
- [ ] Test: a being whose answers fall by half hears "remembers, answers", in fog (all fall alike) it does not; one that answers half as well as the others at its table hears "compares, answers".
- [ ] Test: a word adds `heeds x (strength - slack)` to doubt; with both mirrors the stronger word counts alone; words fade as doubt does; a look settles them; words about rest that call an empty look lead to beginning again, words about answers never.
- [ ] Test: with `own=False` a being's own signs leave its doubt at 0.
- [ ] Implement; planted mistakes; commit.

### Task 2: advice, words that go astray, the shared lie, the books, the command line

**Produces:** `measure(w) -> dict` = `selves.measure` with `arm` the name here, `shared`, `whole_run` (days lived 1 to the end), and `said` = counts `answers, rest, looks_by_words, advice, advice_false, found_out, taught`; `main(argv)` with `--arm --shared --ancestors --choices --out`.

- [ ] Test: a weary being hears one other's advice each morning, a rested one none; the lesson is the adviser's `cure()` and how well it believes in it; a deceived adviser advises its false work; who has just begun again hears none for `alone_days`; the last being of a hive hears none.
- [ ] Test: a being born with a lie, advised to rest day after day, rests again; one that was told the lie itself does not.
- [ ] Test: in `astray` every word and advice reaches a being drawn by lot, and as many are said as in `company` on a first day.
- [ ] Test: `shared=1.0` makes every founder believe that standing guard takes weariness away, by birth: `foreign()` is empty, `truth.depth` 2; `shared=0.5` half of them.
- [ ] Test: `found_out` counts beings born with a lie that began again, `taught` those freed without; nobody is counted twice.
- [ ] Leak tests as in `test_selves.NoLeak`, for every arm that hears; planted leaks caught.
- [ ] Implement; commit.

### Task 3: the diary

- [ ] Test, both languages: "the others: you have changed" / "ötekiler: değişmişsin"; "the others: you are not like us" / "ötekiler: bize benzemiyorsun"; "Duru: resting does me good" / "Duru: dinlenmek bana iyi geliyor"; a look called by words says whose; a lesson from advice is told as learned only if it was. A page of evolve-7 and one of evolve-6 stay byte for byte what they were.
- [ ] Implement in `diary.py`; look at one page on a phone; commit.

### Task 4: how much to heed, and the pilot

**Files:** Create `docs/search_heeding.py`, `docs/pilot_mirrors.py`, `docs/MIRRORS.md`, `data/evolve7/mirrors/`

- [ ] The search: `answers` in (0.02, 0.05, 0.1) and `rest` in (0.1, 0.25, 0.5), best on average over *mirrored*, *mirrored-alone*, *company*, *company-alone* in 8 hives, the best three in 16 more.
- [ ] `verdict(rows)`: the five conditions of the spec, each failing alone in a test on made rows.
- [ ] One round of sixteen hives of each world; a second if one fails, with what was changed and why. If two do not hold: stop and ask the owner.

### Task 5: review, plan of the study, merge

- [ ] A fresh reader on the most capable model checks the branch as evolve-7's second reader did (prices and gifts, leaks, books, scripts, words). Fix with tests that failed first. Plan of the study in `docs/MIRRORS.md`, committed. Pull request, merge on green.

### Task 6: the study

- [ ] `docs/run_mirrors.py`: 12 arms in 200 fresh hives from 4001 up (a hundred of each shelter), 6 arms in 100 hives that share a lie from 5001 up, and *company-alone* and *whole* with a quarter, a half and three quarters of the founders deceived in the same hundred.
- [ ] `docs/make_mirrors.py`: three main tests, eight second tests, Holm in each family; tables; two figures.
- [ ] Ten runs made again; results honestly in `docs/MIRRORS.md`, README 3.7; a reader checks every number and the telling; pull request, merge on green.
