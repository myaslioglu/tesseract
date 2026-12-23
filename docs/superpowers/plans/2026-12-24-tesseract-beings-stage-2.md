# Beings that know themselves (evolve-7) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** a hive whose beings can be quietly poisoned or deceived about themselves, find it out by their own doubt, and can begin again; a pilot that makes this world worth asking about; a study that says what it is worth.

**Architecture:** one new module, `selves.py`, holds the world of evolve-7 as a subclass of `beings.World` and a mind that knows its sources as a subclass of `mind.Mind`. `beings.py` gets a few hooks that change nothing in stage 1. The scripts of pilot and study follow those of evolve-6 and import from them what is the same.

**Tech Stack:** Python 3.10+, NumPy; Matplotlib only in `docs/make_evolve7.py`; `unittest`.

**Spec:** `docs/superpowers/specs/2026-12-24-tesseract-beings-that-know-themselves-design.md`. A working prototype of the arms is kept (git-ignored) at `.superpowers/sdd/2026-12-24-tesseract-beings-stage-2/stage2_proto.py`; it is a source of sizes, not of code.

**Execution:** inline by the main session, as in stage 1 (the owner: "Hepsi şimdi"), one independent review of the whole branch before the merge, one independent reader of the study.

## Global Constraints

- "Everything stage 1 published stays as it is: the same commands still give the same bytes." Checked by remaking runs of every stage-1 arm with the code of master and of this branch.
- "Nothing in the world tells it, not even by the back door." What was done to a being is kept in `Truth` and read by no sense, no decision of a being and no random draw of the beings' own generators; only the arm *told* reads it.
- "Every work is offered to the healthy and to the harmed alike."
- Arms meet the same harm and the same fog on the same days: both are drawn from the hive's seed by generators of their own, for places in the hive and not for names.
- No claim of consciousness in code, diary, report or README.
- CI's quick job stays under 11 minutes on Python 3.10; no test leans on one machine's course (no exact floats of a long run, no golden bytes of a hive).
- Public repository: English, no private details, no attribution lines anywhere. Style of the neighbours: lines to 125, docstrings that say why.
- The seeds 1-58, 77, 101-540, 1001-1105, 9000-9200, 9300-9339 and 9600-9689 are used up. Tuning here: 2001-2060. Pilot: 2101 on, a hundred apart per round. Doubt evolves in 30000 on. Study: from 3001 up.

## Review Focus

- A newborn that has not eaten yet looks at itself or doubts: it has its parent's record, never a missing one.
- A look taken in fog, by *whole* and by *inward*: *whole* allows for what the hive lost that day, *inward* finds an illness that is not there.
- A being that is poisoned and deceived at once: one look finds both, one repair mends both.
- A lie whose false work is feeding or cannot be done today (help, breed): the being must still have something to do.
- *routine* in a hive where *whole* never looked, never had an empty look, or died out: no division by zero, no looks.

---

### Task 1: hooks in the hive that change nothing

**Files:** Modify `beings.py`; Test `tests/test_beings.py`

**Produces (methods of `World`, each with stage 1's behaviour):** `works = CHOICES` (class attribute; the keys of `record["choices"]`); `answers(b, craft) -> float` (share of right answers of one meal, used in `_feed` only); `ate(craft, crowd, got: list[float]) -> None` (called once per food after its meals; does nothing); `breached(b) -> None` (an attack got through: hurt and pay); `listens(b) -> bool` (True; asked before a being takes tales); `more(b) -> dict` ({}; merged into the row of a choice); `more_of_life(b) -> dict` ({}; merged into the row of a life). `Being.counts` counts any work it is given.

- [ ] Step 1: failing test `test_a_hive_can_be_built_on`: a subclass that adds a work `"look"` to `works` and `possible`, returns it from `decide` once, and overrides `more` with `{"mark": 1}`; run 12 days with `choices=True`; assert `record["choices"]["look"] >= 1`, that being's life has `choices["look"]`, and every row has `mark == 1`.
- [ ] Step 2: run it, see it fail (`KeyError: 'look'`).
- [ ] Step 3: put the hooks in.
- [ ] Step 4: run `tests.test_beings`, `tests.test_mind`, `tests.test_diary`: all pass.
- [ ] Step 5: remake one hive of 400 days of each of the 11 stage-1 arms (seed 1030; the rota from *whole*'s shares) with master's code (`git worktree`-free: `git show origin/master:beings.py` into a scratch folder with the other modules) and with this branch; `days.jsonl`, `lives.jsonl` and `choices.jsonl.gz` equal byte for byte. Ledger the result.
- [ ] Step 6: commit.

### Task 2: quiet poison and fog, and no leak

**Files:** Create `selves.py`, `tests/test_selves.py`

**Produces:**
- `Numbers(Params)`: `poison=0.0, harm_poison=1/120, harm_lie=1/120, fade=0.10, fog_starts=1/40, fog_days=4, fog_takes=0.4, asks=64, look_cost=1.0, margin=2.5, remembers=0.05, slack=0.75, weary_from=0.7, weary_days=3, alone_days=10`.
- `ARMS = ("whole", "routine", "clinging", "sourceless", "inward", "rule", "told", "blind")`.
- `Truth`: `poisoned: int | None`, `lied: int | None` (days they began), `depth: int` (0 none, 1 the deceived itself, 2 its child, ...).
- `Selves(World)`: `Selves(params, seed, arm, ancestors=None, doubt=None, given=None)`; `b.truth: Truth`; `fog(day) -> bool`; `told_of` counters in `self.tally: dict[str, int]`.

- [ ] Step 1: failing tests:
  - `test_harm_comes_about_once_in_a_life`: 6 hives of 120 days at the default chances, arm *blind*: harms per being-day within 20 % of 1/60.
  - `test_every_arm_meets_the_same_harm_and_fog`: *blind* and *told*, same seed: the same fog days; on day 1..20 the same places struck.
  - `test_poison_spoils_every_craft_and_passes_to_a_child_only_as_brains`: a poisoned being's mean skill (n=600) after 10 evenings is at least 0.15 below its own before; its child is not poisoned.
  - `test_fog_takes_from_every_meal_alike`: with `fog_starts=1` and `fog_takes=0.4`, `answers` is 0.6 of the unfogged share on average.
  - `test_harm_that_does_nothing_changes_nothing` (leak): `fade=0.0, harm_lie=0`, `harm_poison` 0 against 1/10, arm *whole*: 60 days with equal `records` and equal choices.
  - `test_marks_changed_by_hand_change_nothing` (leak): two *whole* hives of one seed, `harm_*=0`; in one, `Truth` of every being is filled with false marks on day 5 with `fade=0`; 40 days equal.
  - `test_the_healthy_are_offered_what_the_harmed_are`: `possible(b)` equal before and after `b.truth` is filled, and always holds `"repair"` and `"look"`.
- [ ] Step 2: see them fail. Step 3: implement. Step 4: pass. Step 5: commit.

### Task 3: a record of itself, doubt from answers, looking, repairing

**Files:** Modify `selves.py`, `tests/test_selves.py`

**Produces:**
- `Doubt`: genes `answers` (how much a bad meal adds), `trouble` (how much a day of trouble adds), `keeps` (what is left of doubt each morning), `w`, `theta` (as other drives); `random(rng)`, `mutated(rng)`, `record()`, `read(record)`; carried by `b.doubt`, inherited with mutation.
- `b.me`: `record: dict[str, float]` (a newborn has its parent's), `by_answers: float`, `by_trouble: float`, `found: dict` (`{"ill": bool, "foreign": list}` or empty), `why: str` (the sign that spoke more when it last looked), `alone_until: int`.
- `Selves.need_of_doubt(b) -> float` in 0..1: `min(1, by_answers + by_trouble)`.
- `decide`: nine-in-one choice over `WORKS`: stage 1's worths, `look` worth the felt doubt, `repair` worth the felt hurt, where `seal` is 0 only for one that has found something; the same draw with heat `HEAT`; `Reason.drive` is `"doubt"` for a look.
- `look(b)` and `mend(b)`; the day's shares of the hive `self.usual: float` (how the hive answered today against its records).

Rules, exact: a meal adds `answers * max(-inf, min(3, z) - slack)` to `by_answers`, never below 0, with `z = (e - got) / sqrt(max(e(1-e), .02) / questions)`, `e = record * r`, `r` the mean of got/record of the others at that food (1 if nobody else ate there, and always 1 for *inward*). The record moves by `remembers * (got/r - record)`. A look asks `asks` questions of each craft, `Z = sum(z)/sqrt(3)`; ill if `Z > margin`; afterwards the record of each craft is what it saw, over the hive's `usual`. Looking sets both parts of doubt to 0.

- [ ] Step 1: failing tests: `test_a_newborn_has_its_parents_record`; `test_a_bad_meal_that_others_share_is_no_reason_to_doubt` (crowd of 6 all at 0.6 of their record: nobody's doubt rises; one alone at 0.6: its does); `test_inward_doubts_in_fog`; `test_a_look_finds_poison_and_repair_ends_it` (after 8 evenings of poison at `fade=.2` a look finds it in at least 9 of 10 beings, `mend` clears `truth.poisoned`); `test_a_look_at_the_healthy_finds_nothing` (at most 1 of 20); `test_a_mended_being_does_not_go_on_doubting` (its record is its present skill; 20 meals at that level leave doubt under 0.2 of what they left before the look); `test_a_look_takes_the_day` (no income, energy down by `look_cost` and upkeep, tiredness up as by work); `test_told_mends_the_next_day_and_blind_never` .
- [ ] Steps 2-5: fail, implement, pass, commit.

### Task 4: a lie about itself, its source, beginning again

**Files:** Modify `selves.py`, `tests/test_selves.py`

**Produces:**
- `Own(Mind)`: `lie: str | None` (the work it falsely believes in); `beliefs` with the lie in it (rest meets weariness 0, the false work 1.2); `foreign() -> list[tuple[str, str]]`: the beliefs that do not follow from birth, own days and tales, found by comparing `beliefs` with what `Mind.beliefs` gives from the record, never from `Truth`; `give_back()`; `begin_again()`: `born_with = INSTINCT`, all evidence gone, no lie. A child's `born_with` is what its parent believes, lie included, and nothing in it is foreign.
- Arms: `BEGINS = {"whole", "inward", "routine", "rule"}`; *sourceless* ignores `foreign()`.

Rules: a day at `tired >= weary_from` lengthens a run of weary days, any other ends it; from day `weary_days + 1` of a run on, each day adds `trouble` to `by_trouble`. A look whose `why` is `"trouble"` and that finds nothing ends in `begin_again()` for the arms in `BEGINS`, and `listens(b)` is False for `alone_days`. A look for fallen answers never does.

- [ ] Step 1: failing tests: `test_a_lie_is_foreign_and_what_life_taught_is_not`; `test_a_child_of_the_deceived_is_deceived_and_its_record_agrees` (`foreign() == []`, believes the lie, `truth.depth == 2`); `test_a_look_throws_a_lie_out` ; `test_a_child_of_the_deceived_begins_again` (weary for `weary_days + n` days, a look finds nothing, `born_with` is instinct, no tales for `alone_days`, `truth.depth == 0`); `test_a_look_for_fallen_answers_never_begins_again`; `test_clinging_and_sourceless_never_begin_again`; `test_poisoned_and_deceived_at_once`; `test_a_false_work_that_cannot_be_done_leaves_something_to_do` (lie "help" with nobody in need: a choice is made, no error, over 10 days).
- [ ] Steps 2-5: fail, implement, pass, commit.

### Task 5: the arms *routine* and *rule*, the counts, the command line

**Files:** Modify `selves.py`, `tests/test_selves.py`

**Produces:** `tally` keys `being_days, harms, harms_long` (of beings that lived ten more days), `found_long, found, delay, looks, for_nothing, empty, begun, begun_false, fog_days, fog_looks, lied_days, deepest`; `given(tally) -> {"look": share of being-days, "again": share of empty looks}`; *routine* draws both from a generator of its own; `Rule(short, meals, weary)` in `Numbers` as `rule_short=.35, rule_meals=2, rule_weary=4`; `measure(world) -> dict` (main, first, alive, last_day, deaths, shares, shelter, tally); command line `python3 selves.py --seed --days --arm --ancestors --given TALLY.json --out --choices`, every number a flag, `tally.json` written beside the records.

- [ ] Step 1: failing tests: `test_routine_looks_as_often_as_it_is_given` (share within 15 % over 3 hives of 150 days); `test_routine_is_given_nothing_by_a_hive_that_never_looked`; `test_the_rule_looks_when_its_numbers_say`; `test_the_tally_agrees_with_the_truth` (hand-made hive of 3 beings, 1 harm, 2 looks); `test_the_command_line` (writes config, days, lives, choices, tally; a run of 5 days).
- [ ] Steps 2-5: fail, implement, pass, commit.

### Task 6: the diary

**Files:** Modify `diary.py`, `tests/test_diary.py`

**Produces:** for runs of evolve-7 (they have `me` in their choice rows): the sentences below in Turkish and English, a line per being for doubt, and "the world's truth" marked as unknown to the being. A page of a stage-1 run is unchanged byte for byte.

Fixed copy (TR / EN): "Dünya değişmedi. Bana bir şey olmuş." / "The world has not changed. Something is wrong with me."; "Kendime baktım: bildiklerim soluyor." / "I looked at myself: what I know is fading."; "Bu bilgi benim değil, onu attım." / "This is not mine; I threw it away."; "Kendime baktım, bir şey bulamadım." / "I looked at myself and found nothing."; "Bildiklerime güvenemem. Ama kuşkulanan benim. Baştan başlıyorum." / "I cannot trust what I believe. But it is I who doubt. I begin again."; note at the page's foot: "Bu cümleler programın hangi parçasının sonraki adımı attığını söyler; bilinç iddiası değildir." / "These sentences say which part of the program took the next step; they claim no consciousness."

- [ ] Step 1: failing tests: each sentence appears exactly for the row it belongs to and for no other (hand-made rows); "I begin again" never without `begun` in the row; the stage-1 page of a small run equals the one of master's `diary.py`.
- [ ] Steps 2-5: fail, implement, pass, look at one page (phone and desktop picture), commit.

### Task 7: doubt evolves, the rule is searched

**Files:** Create `docs/evolve_doubt.py`, `docs/search_doubt_rule.py`, `data/evolve7/ancestors.json`, `data/evolve7/rule_search.json`; Test `tests/test_evolve7_study.py`

**Produces:** `data/evolve7/ancestors.json`: `{"genes": <stage 1's twelve>, "doubt": {"whole": [12], "clinging": [12], "sourceless": [12], "inward": [12]}, "history": ...}`. Twelve rounds of sixteen hives for each arm; in a round the founders' genes for doubt are drawn from the living of the round before, all other genes stay stage 1's; the twelve kept are the best of sixteen draws tried in twelve hives, as in `docs/evolve_ancestors.py`. *routine*, *told*, *blind* and *rule* take the set of *whole* (they do not use it).

- [ ] Step 1: failing tests: `test_only_doubt_evolves` (one tiny round: all other genes equal stage 1's); `test_the_rule_is_the_best_that_the_search_found` (as for evolve-6).
- [ ] Step 2-5: fail, implement, run both for real in the background, pass, commit with the data.

### Task 8: the pilot

**Files:** Create `docs/pilot_evolve7.py`, `docs/EVOLVE7.md`, `data/evolve7/pilot/round-N.json`; Modify `tests/test_evolve7_study.py`

**Produces:** `verdict(rows) -> list[tuple[str, bool, str]]` for the spec's seven conditions, with exactly its numbers: *told* over *blind* in at least 3 of 4 hives and 5 % on average; *whole* finds at least half of `harms_long`; at least a third of its looks find something true; looking 0.5-10 % of the days; no work over 65 %; alive on day 400 in at least 5 of 6 hives; a run under ten minutes. Sixteen hives a round, eight arms and two without harm (*whole*, *blind*).

- [ ] Step 1: failing test of `verdict` on hand-made rows, each condition failing once by itself. Steps 2-4: fail, implement, pass.
- [ ] Step 5: rounds, at most five; between rounds only what the spec lets the pilot change; each round, and what was changed and why, told in `docs/EVOLVE7.md`. After any change of the world's numbers doubt evolves anew.
- [ ] Step 6: commit. If five rounds do not hold: stop and ask the owner.

### Task 9: review, and the first merge

- [ ] Whole-branch review by a fresh reader on the most capable model (superpowers:requesting-code-review), with this plan's Review Focus and a request to look for leaks; fix Critical and Important with a test that failed first; whole suite green; README section 3.7 in one paragraph marked "in progress"; pull request, merge on green.

### Task 10: the study

**Files:** Create `docs/run_evolve7.py`, `docs/make_evolve7.py`, `data/evolve7/study/*`, figures `docs/img/evolve7_*.png`; Modify `docs/EVOLVE7.md`, `README.md`

- [ ] Step 1: tests of the scripts' arithmetic (arms, hives, families of tests, Holm) on made rows, failing first.
- [ ] Step 2: the plan of the study in `docs/EVOLVE7.md`: a hundred fresh hives from seed 3001 up, fifty of each shelter; the two main tests and the six second tests of the spec, by name; what is told without a test; the power by the last pilot round. Commit it before the first run.
- [ ] Step 3: run (ten arms and conditions, a thousand runs); ten runs remade byte for byte.
- [ ] Step 4: results, honestly, main tests first; figures by the dataviz skill's rules.
- [ ] Step 5: an independent reader checks every number and looks for leaks; corrections; pull request, merge on green.

### Task 11: the mirror

Part D gets a plan of its own after Task 10, with what the study taught.
