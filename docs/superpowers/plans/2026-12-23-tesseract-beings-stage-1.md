# Tesseract beings, stage 1, part A: the colony that chooses — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **Changed on the way.** The learner of Task 2, the numbers, arms and hives of Task 3, the evolution of Task 4 and the
> conditions of Task 6 are not what was built in the end. What was, and why, stands in the design's Amendment and in
> docs/EVOLVE6.md; the text below is left as it was planned.

**Goal:** a colony of small beings that choose each day what to do, from drives and a mind that learns, with the six arms, a diary the owner can read, and a pilot that shows whether this world rewards choosing.

**Architecture:** four new programs beside the neural world. `crafts.py` holds the small tasks and a small `pill.py` brain for each; `mind.py` holds senses, drives, the learning mind, trust, choice and reason, and knows no world; `beings.py` is the world (hive, weather, storms, bodies, days, arms, logs); `diary.py` turns a run into one HTML file. `docs/evolve_ancestors.py` evolves the starting instincts; `docs/pilot_evolve6.py` runs the pilot. The study itself (part B) gets its own plan after the pilot, because its exact tests and numbers come from it.

**Tech Stack:** Python 3.10+, NumPy, Pillow (figures only), the standard library's `unittest`.

**Spec:** docs/superpowers/specs/2026-12-23-tesseract-beings-design.md

## Global Constraints

- Python 3.10 or newer; NumPy only in the four programs; Matplotlib only in scripts under `docs/`.
- New files only. `pill.py`, `world_net.py`, `immune.py`, `immune_world.py` and every golden record stay byte-identical; `beings.py` may import from them.
- Beings are data. No code in a genome, no subprocess, no socket, no file outside the run's `--out` folder.
- Every random draw comes from generators seeded by the run's seed. The same command writes the same bytes. Arms with the same seed see the same weather, storms and attack times (each has its own generator, `world`, `weather`, `beings`).
- Tests: `python3 -m unittest discover -s tests` stays under two minutes more than today on CI (Python 3.10 and 3.13, Ubuntu). Floats in comparisons across processors: one part in a billion.
- A run of 400 days takes under ten minutes on one core.
- No attribution line in commits, no machine-specific detail (names, paths, addresses) in any file.

## Measured before this plan (this Mac, one thread)

A brain of width 16 with a study block of 60 SGD steps (learning rate 0.05, momentum 0.9), accuracy after each block, means of four seeds:

| craft | layers | ms a step | after 1, 2, 3 … 14 blocks, % |
|---|---|---|---|
| lore (a table of 16 × 24 facts, 8 answers) | 1 | 0.16 | 20 26 31 39 42 45 56 57 66 66 69 73 76 81 |
| count (how often the last token stands in the 12 before it) | 1 | 0.36 | 30 36 46 59 68 81 87 86 84 87 89 87 91 88 |
| recall (3 pairs, then a key: its value) | 2 | 0.59 | 39 43 46 50 59 69 79 87 92 97 98 100 100 100 |

Each rises by degrees; none shares weights with another. Drifting the hive along the main cardioid of the Mandelbrot set by 0.002 rad a day, with a food's richness averaged over six points 0.006 around its spot, gives rich and lean stretches; smoothing over ten days makes them last weeks.

## Review Focus

1. **A colony that dies out early:** every record, the diary and the pilot still work, and say on which day it ended.
2. **A being with nothing it can do** (no energy to breed, nobody in need, not hurt): it always has at least feed, study, guard and rest.
3. **Numbers that run away** in a brain or a mind (NaN, very large values): the being is not saved by them and the run does not stop.
4. **The same seed in two arms:** the weather and storms are the same, day by day, however differently the beings behave.
5. **A diary of a long run:** one file under 20 MB that opens without a network.

## File Structure

| file | one responsibility |
|---|---|
| `crafts.py` | the crafts: questions, a new brain, a study block, measured skill, drifting facts |
| `mind.py` | senses → drives → instinct and mind → a choice and its true reason; learning from memory |
| `beings.py` | the world and its days, bodies, hive, arms, logs, command line |
| `diary.py` | one HTML file, Turkish and English, from a run folder |
| `docs/evolve_ancestors.py` | instinct-only worlds that evolve the starting genes |
| `docs/pilot_evolve6.py` | the pilot: does this world reward choosing |
| `tests/test_crafts.py`, `test_mind.py`, `test_beings.py`, `test_diary.py` | |
| `data/evolve6/ancestors.json` | the evolved starting genes |

---

### Task 1: Crafts

**Files:** Create `crafts.py`, `tests/test_crafts.py`.

**Interfaces — Produces:**
- `CRAFTS: tuple[str, ...] = ("lore", "count", "recall")`; `STUDY_STEPS = 60`; `LR = 0.05`.
- `Facts` (the lore table, `ndarray (16, 24)` of 0..7): `make_facts(rng) -> Facts`, `drift(facts, share, rng) -> Facts` (re-draws that share of the entries).
- `questions(craft, n, rng, facts) -> (x, y)`.
- `new_brain(craft, rng) -> dict[str, ndarray]` (float64, `pill.init_params` shapes: width 16, MLP 2, layers 1 for lore and count, 2 for recall).
- `study(brain, craft, rng, facts, tired=0.0) -> brain`: `STUDY_STEPS` steps, `round(STUDY_STEPS * (1 - 0.5 * tired))` of them when tired; returns a new brain; a NaN anywhere returns the old brain.
- `skill(brain, craft, rng, facts, n=64) -> float`: `(accuracy - chance) / (1 - chance)`, clipped to 0..1; chance is 1/8 for lore, the share of the most frequent answer for count, 1/8 for recall.
- `mutate_brain(brain, rng, sigma=0.02) -> brain`: adds noise scaled to each tensor's own spread.

- [ ] **Step 1: tests**

```python
def test_each_craft_rises_by_degrees(): # 3 seeds, 14 blocks: mean skill after 2 blocks < 0.45, after 14 > 0.65, and no jump of more than 0.35 between two blocks for lore and count
def test_a_craft_never_costs_another():  # studying count leaves the bytes of the lore and recall brains alone
def test_skill_is_zero_at_chance_and_one_when_perfect(): # a constant brain ~0 (±0.1), a brain trained for 40 blocks on recall > 0.95
def test_a_tired_study_is_shorter():      # tired=1.0 trains 30 steps (count the calls of pill.backward)
def test_drifting_facts_cost_lore_its_share(): # drift 0.25 of the table: a skilled lore brain loses 0.15 to 0.35 of its skill
def test_a_broken_brain_is_not_returned():     # a gradient made NaN by a patched pill.backward: the old brain comes back
def test_same_seed_same_bytes():               # new_brain + 3 studies twice: identical arrays
```

- [ ] **Step 2:** run `python3 -m unittest tests.test_crafts`; expected: errors, no module `crafts`.
- [ ] **Step 3:** implement; questions of recall and count are drawn with vectorised NumPy, no Python loop per question.
- [ ] **Step 4:** run again; expected: OK, under 15 s.
- [ ] **Step 5: Commit** `feat(evolve-6): the crafts, each with a small brain of its own`

### Task 2: The mind

**Files:** Create `mind.py`, `tests/test_mind.py`.

**Interfaces — Produces:**
- `CHOICES = ("feed", "study", "guard", "repair", "help", "breed", "rest")`; `DRIVES = ("hunger", "curiosity", "danger", "hurt", "care", "urge", "tired")`, drive *i* speaks for choice *i*.
- `SENSES: tuple[str, ...]`: energy, energy_change, tired, seal, guarded, age, skill_lore, skill_count, skill_recall, progress, food, attacked, alarm, need, kin, crowd (16).
- `Genes` (dataclass of floats): `w` and `theta` for each drive (weight 0.2..2, threshold 0..0.6), `child` (0..1, how much its children's wellbeing counts), `trust` (0.02..0.2, how fast it trusts itself), `eff` (0.5..2). `Genes.random(rng)`, `Genes.mutated(rng)`.
- `needs(senses) -> dict[str, float]`: the raw needs 0..1: hunger `1 - energy`; curiosity `1 - mean of the two best skills`, halved when `progress` is near 0; danger `max(alarm, attacked) * (1 - guarded)`; hurt `1 - seal`; care `need`; urge `energy * (age > 0.15) * (1 - crowd)`; tired `tired`.
- `drives(senses, genes) -> ndarray(7)`: `clip(w * (need - theta), 0, 1)`.
- `wellbeing(senses, child_wellbeing, genes) -> float`: `-sum(need²) + child * child_wellbeing`; the weights of the needs are 1 for every being, so that no being can feel better by ceasing to care.
- `features(senses, drives) -> ndarray`: for each of the 23 inputs, 4 hat functions with knots at 0, 1/3, 2/3, 1; plus a constant (93 features).
- `Mind(weights: ndarray(7, 93))`: `values(f) -> ndarray(7)`; `parts(f, choice) -> dict[str, float]` (one number per input, plus "habit" for the constant; they sum to the value); `learn(memory, rng, gamma=0.9, lr=0.05, passes=4)`: for each remembered day (features, choice, reward, next features, possible next choices), `target = reward + gamma * max(next values over the possible)`; a target that is not finite is skipped; weights are pulled toward the inherited ones by 0.001 a pass; `Mind.random(rng)`, `Mind.mutated(rng, sigma=0.05)`.
- `trust(genes, days_learned) -> float`: `0.9 * (1 - exp(-genes.trust * days_learned))`.
- `Reason(by, drive, sense, agreed, margin)`; `by` is `"instinct"`, `"judgement"` or `"whim"`.
- `choose(senses, genes, mind, days_learned, possible, rng, mode="whole", heat=0.12) -> (choice, Reason, drives)`: instinct and value of each possible choice are scaled to zero mean and unit spread over the possible ones; the blend is `(1 - t) * instinct + t * value` with `t = trust(...)`, `0` in mode `"instinct"`; a draw from softmax(blend / heat). The reason: `"whim"` when the draw is not the blend's best; else the larger of the two parts of the winner's lead over the runner-up says `by`; `drive` is the choice's drive; `sense` is the input whose part grew the value of the winner most over the runner-up; `agreed` when instinct's best and the values' best are the same choice.

- [ ] **Step 1: tests**

```python
def test_every_need_reads_what_it_says():             # one row per need, from senses that change only it
def test_drives_have_a_threshold_and_a_ceiling():
def test_a_being_cannot_feel_better_by_not_caring():  # wellbeing does not depend on w or theta
def test_parts_sum_to_the_value():                    # 200 random states and minds, to 1e-9
def test_only_possible_choices_are_drawn():           # 500 draws, two choices impossible
def test_trust_starts_at_zero_and_grows_to_ninety_percent():
def test_at_birth_instinct_decides():                 # days_learned 0, a mind that says otherwise: the draw follows the strongest drive in > 80 % of draws
def test_the_mind_learns_what_pays():                 # a toy world of 200 days where guarding pays when alarm is high and nothing else does: after it, with t at its top, guard is chosen > 70 % when alarm > 0.7 and < 20 % when 0
def test_the_reason_names_what_moved_it():            # built cases: instinct only, a mind that turns on "alarm" only, a whim (heat high, fixed rng); the reason says instinct + the drive, judgement + alarm, whim
def test_targets_that_are_not_finite_are_skipped():
def test_instinct_mode_ignores_the_mind():
```

- [ ] **Steps 2–4:** see them fail; implement; pass (`python3 -m unittest tests.test_mind`, under 10 s).
- [ ] **Step 5: Commit** `feat(evolve-6): drives, a mind that learns and can say what moved it`

### Task 3: The world and its days

**Files:** Create `beings.py`, `tests/test_beings.py`.

**Interfaces:**
- **Consumes:** `crafts`, `mind`, `world_net.encode_weights/decode_weights`, `world_net.fertility`.
- **Produces:**
  - `Params` (frozen dataclass with every number of the world; defaults below; `Params.from_args`).
  - `World(params, seed, arm, ancestors=None, shares=None)`: `day() -> DayRecord`; `run(days, out=None, choices=False)`; `alive: list[Being]`.
  - `ARMS = ("whole", "instinct", "fixed", "rota", "lottery", "deaf")`.
  - Command line: `python3 beings.py --days 400 --seed 7 --arm whole --out runs/s7 [--choices] [--shares JSON] [--ancestors FILE]`; a flag it does not know stops the run, as in `world_net.py`.
  - Files in `--out`: `config.json` (params, seed, arm, code version as in `world_net.code_version`), `days.jsonl` (per day: alive, counts by choice, mean energy, mean wellbeing, mean skill by craft, births, deaths by cause, breaches, alarm level, storm, richness by food), `lives.jsonl` (per being at its end: id, name, parents, generation, born, days, cause, children, choices counted, skills at birth, at 20 days and at the end, genes, mean trust), and with `--choices` also `choices.jsonl.gz` (per being and day: senses, drives, choice, reason, energy, wellbeing).

**The world's rules, with starting numbers (all in `Params`, tuned in the pilot):**
- Colony: 12 at the start, at most 40; energy 20 at the start, 40 is full.
- A day: weather and storm move; the board fades (marks × 0.6, gone below 0.05); then the beings, in an order drawn that day, sense, choose and act; attacks come; evening: each being learns from its memory of its last 60 days (the reward of a day is its wellbeing the next morning less its wellbeing that morning), tiredness and upkeep (`1.6 * eff²`, half when it rested) are paid; the dead and the newborn.
- **feed:** the craft with the highest `skill_estimate * remembered richness`; 16 questions; income `9 * skill * richness * eff^0.5 * (1 - 0.5 * tired) * share`, with `share = min(1, supply / feeders)` of that food, supply 10 a day; the being remembers the richness and updates its estimate of that skill (moving mean, 0.3).
- **study:** the craft with the largest recent gain, or the least known one if none is moving; one block; energy −1.
- **guard:** guarded for 3 days; energy −1. **repair:** only when hurt; seal whole again, poison dropped; energy −2. **help:** only when a need mark of another being stands; gives that being `min(4, energy / 4)`; its need mark is taken down.
- **breed:** energy ≥ 26, age ≥ 10 days, last child ≥ 8 days ago, colony below 40; the child gets 10, brains and mind and genes mutated, no memories, trust from zero. **rest:** half upkeep, tiredness −0.5 (other work +0.15, floor 0, ceiling 1).
- Weather: the hive starts at a random point of the main cardioid's boundary and drifts 0.002 rad a day; each food's richness is `world_net.fertility` averaged over six points 0.006 around its own spot just outside the boundary, smoothed over ten days, scaled to 0.2..1.6. Once a month 3 % of the lore facts are re-drawn.
- Storm: calm for 25 days on average, storm for 8; in a storm each being is attacked with chance 0.15 a day; it gets through with 0.6, with 0.15 when guarded. A breach takes 5 energy, breaks the seal, poisons: while hurt, each evening every brain of the being gets noise of 0.03 of its spread. An attack leaves an alarm mark, a hungry being (energy below 8) a need mark.
- Death: energy at or below 0, or a lifespan drawn at birth from 40 to 80 days.
- Arms: *instinct* `choose(mode="instinct")`; *fixed* hurt → repair; alarm > 0.3 and not guarded → guard; energy < 14 → feed; can breed → breed; need mark and energy > 24 → help; tired > 0.7 → rest; else study; *rota* draws each being's day from the colony-wide shares `shares` (the counts of the *whole* run with the same seed), without its state, impossible ones redrawn; *lottery* uniform over the possible; *deaf* *whole* with alarm, need, kin and crowd taken from a random earlier day of the same run.
- Every being has a short name from a fixed list plus its generation, drawn from its own generator.

- [ ] **Step 1: tests**

```python
def test_energy_is_accounted_for():                 # over 60 days: income - spending - gifts + start = end, for every being, to 1e-9
def test_each_choice_does_what_the_table_says():    # one row per choice on a hand-set being
def test_hurt_costs_until_repaired():               # skill falls evening by evening, stops after repair
def test_a_hungry_being_asks_and_can_be_helped():
def test_marks_fade():
def test_starving_and_old_age_end_a_life():
def test_a_child_inherits_and_starts_without_memory():
def test_the_same_seed_gives_the_same_weather_in_every_arm():   # richness, storms and attack days equal in all six arms
def test_a_run_writes_the_same_bytes_twice():
def test_a_run_writes_only_in_its_folder():
def test_every_arm_runs_sixty_days():               # each arm, seed 7, days 60: under 6 s each, no NaN in days.jsonl
def test_a_colony_that_dies_out_says_when():        # params that starve everyone: the last day recorded, no error
def test_a_being_always_has_something_to_do():
def test_deaf_beings_hear_other_days():
def test_the_fixed_rule_follows_its_list():
```

- [ ] **Steps 2–4:** fail; implement; pass; the whole suite `python3 -m unittest discover -s tests` OK.
- [ ] **Step 5: Commit** `feat(evolve-6): the colony and its days`

### Task 4: The ancestors

**Files:** Create `docs/evolve_ancestors.py`, `data/evolve6/ancestors.json`; tests in `tests/test_beings.py`.

**Interfaces — Produces:** `python3 docs/evolve_ancestors.py [--seeds 1..8] [--days 3000] [--out data/evolve6/ancestors.json]`: runs *instinct* worlds whose founders have `Genes.random`, in `--jobs` processes; writes the genes of 12 beings drawn from the living at the end, the settings, the mean genes every 100 days, and the code version. `World(ancestors=...)` starts from them; the ancestors of a study run get minds of zero weights and fresh brains.

- [ ] **Step 1: test** `test_ancestors_are_drawn_from_the_living` (tiny: 2 seeds, 120 days, a temp folder; the 12 genes all belong to beings alive at the end; the same command writes the same bytes).
- [ ] **Steps 2–4:** fail; implement; pass.
- [ ] **Step 5:** run it in full on this Mac (expected: under 30 minutes on 8 processes); look at the mean genes over time: they must have moved from their start and settled (state it in the commit message). Commit `feat(evolve-6): instincts evolved before the study, not typed in`.

### Task 5: The diary

**Files:** Create `diary.py`, `tests/test_diary.py`.

**Interfaces:** `python3 diary.py runs/s7` writes `runs/s7/diary.html` from the run's files (needs `--choices`).

The page, one file, no network, no script from anywhere else:
- top: the colony over time, one row per being and one cell per day, coloured by choice; storms, alarms and rich or lean foods as thin bands above; the colony's day in a sentence when a day is pointed at or tapped;
- a being, opened by a tap on its row: its name, parents, children, and its life in sentences, one a day, folding runs of the same choice for the same reason ("feeds, four days: hungry");
- every sentence comes from the recorded reason: instinct names its drive, judgement names the sense that moved it and whether it agreed with instinct, a whim says so;
- Turkish and English, switched by one button; the words live in one table per language in `diary.py`;
- readable on a phone, light and dark.

- [ ] **Step 1: tests**

```python
def test_both_languages_have_every_word():          # every choice, drive, sense, cause of death, reason kind
def test_a_day_is_told_as_it_was_recorded():        # three built days: instinct, judgement against instinct, whim -> the exact sentences in both languages
def test_the_page_needs_nothing_from_outside():     # no http, no src=, no @import
def test_a_long_run_stays_small():                  # 400 days, 40 beings of synthetic records: under 20 MB
def test_a_colony_that_died_out_is_told():
```

- [ ] **Steps 2–4:** fail; implement; pass. Look at the page of a real 120-day run in the browser, at phone and desk width, light and dark, and fix what does not read.
- [ ] **Step 5: Commit** `feat(evolve-6): the diary of a colony, in Turkish and English`

### Task 6: The pilot

**Files:** Create `docs/pilot_evolve6.py`; results in `data/evolve6/pilot/` and in `docs/EVOLVE6.md` (a "Pilot" section).

`python3 docs/pilot_evolve6.py --seeds 101..106` runs the six arms (rota after whole, with the shares of *whole*), and a second rota with the shares of *fixed*, 400 days each, and prints for each arm: days lived in the second half (the candidate for the main number), survival of the colony, mean skill by craft, the shares of the choices overall and in storms, calm, rich and lean days, how strongly a choice depends on the strongest drive (mutual information, bits), the turn of the unharmed to guarding in the three days after a storm's first alarm, and wellbeing early and late in life; and the run times.

**What the pilot must show, before any study:**
1. *fixed* beats the rota with its own shares on the main number in at least 5 of 6 seeds: the world rewards reading one's state.
2. In *whole*, no choice makes up more than 60 % or less than 1 % of the days: no being rests, or breeds, for ever.
3. *fixed* colonies live to day 400 in at least 5 of 6 seeds, and *lottery* ones do not always.
4. A run takes under ten minutes.

If one fails, change `Params` (never the rules of an arm to favour it), note every change and its reason in `docs/EVOLVE6.md`, and run again on fresh seeds. At most five rounds; then stop and bring it to the owner.

- [ ] **Step 1:** tests for the script's own arithmetic on built records (`tests/test_beings.py`).
- [ ] **Step 2:** run round 1; write what it shows, with the diary of one *whole* and one *fixed* colony.
- [ ] **Step 3:** adjust and repeat as above until the four conditions hold.
- [ ] **Step 4: Commit** `study(evolve-6): the pilot`

**Checkpoint with the owner:** the diary of a colony, and the pilot's answer in a few lines. Then part B's plan: the main number fixed, the size of the study from the pilot's spread, the tests, the runs, the report and README section 3.6.
