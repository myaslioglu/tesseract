# A hive that remembers (evolve-8) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** a great hunger that comes back when all who saw it are dead, seven ways in which a hive can still know what to do, and a study of what each is worth and what it costs when the world has changed.

**Architecture:** one new module, `memory.py`, a subclass of `selves.Selves`. `selves.py`, `beings.py` and `mind.py` are not touched. What a being holds of the hunger is a small table of its own (`Lore`), beside the table of beliefs. Scripts of pilot, study and analysis follow those of part D of evolve-7.

**Tech Stack:** Python 3.10+, NumPy; Matplotlib only for figures; `unittest`.

**Spec:** `docs/superpowers/specs/2026-12-25-tesseract-beings-that-remember-design.md`, approved by the owner with storytellers added. A throwaway prototype is in the git-ignored ledger folder (`proto.py`): a source of sizes, not of code.

**Execution:** inline by the main session; one independent review before the study, one reader of its results. Background commands are cut after two hours; the owner said to go on with them where they were.

## Global Constraints

- `selves.py`, `beings.py`, `mind.py`, `mirrors.py` stay byte for byte as they are. Before the first red evening a hive of `memory.py` lives the same days as the same hive of `selves.py`, in every arm.
- "Nobody tells them which it is": no sense, choice or draw of a being depends on what helps, before the hunger has shown it; only *knowing* is told.
- "What a being has lived through it holds to its end. What it has only heard is paler by three tenths each time it is handed on, by birth or by word; by one tenth only when a storyteller gave a day to it."
- All arms meet the same hungers on the same days with the same answer; the world that changes is the same as the one that stays until the third red evenings.
- No claim of consciousness. English in the repository, no private details, no attribution lines. Lines to 125.
- Every test is tried over shifted seeds before it is committed. CI stays under 11 minutes a job.
- An explanation is measured before it is written.
- Seeds: tuning 2031-2060, pilot 2901 on (a hundred apart a round), study 6001 up. Seeds that earlier work names are not touched.

## Review Focus

- A being born while the evenings are red, or in the hunger: it has no plan yet, was not there at the start, and is in no story.
- A hive in which nobody lives to the end of the hunger, or nobody who was there at its start.
- A being that begins again in the red evenings: it has put aside what it was told, and its plan with it.
- A storyteller with nobody young to tell, and one that itself holds only a pale story.
- The book in its first red evenings: it is empty.

---

### Task 1: the hunger, its sign, and getting ready

**Files:** Create `memory.py`, `tests/test_memory.py`

**Produces:** `ARMS = ("forgets", "descent", "told", "tellers", "written", "both", "weighed", "knowing")`; `WAYS = ("store", "study", "guard")`; `Numbers(selves.Numbers)`; `Memory(numbers, seed, arm, changes=False, ancestors=None, doubt=None)` with `starts: list[int]`, `helps(k) -> str`, `red(day) -> int | None`, `hungry(day) -> int | None`.

- [ ] Test: until the first red evening a hive of every arm has the records of the same hive of `selves.Selves`, to the byte.
- [ ] Test: hungers come at 90-120 and then 120-150 days apart, last 24, are the same in all arms; what helps is each of the three in a third of 300 seeds; with `changes=True` it is the same twice and another from the third on.
- [ ] Test: food falls to 4 % in the hunger and is untouched outside it, the red evenings included.
- [ ] Test: in the red evenings a being sets its mind once, by lot when it knows nothing (each way a third over many), nearly always on what it believes in strongly; it does it on `ready_days` and then stops; a being at the end of its strength may feed instead.
- [ ] Test: who did what helps on four days loses less in the hunger, in proportion on fewer days; the other two ways help nothing.

### Task 2: what is held, drawn and handed on

**Produces:** `Lore` with `value() -> dict[str, float]`, `learn(done, came_through, weight=1.0)`, `paler(keep) -> Lore`, `strength() -> float`, `links: int`; `Memory.book: list`.

- [ ] Test: after a hunger every being alive holds the story of all who were there at its start, dead and living, and believes most in what helped, when a third did each; a being born since holds the same as its parent, paler by three tenths, `links + 1`; in *forgets* it holds nothing.
- [ ] Test: *told*: a being that holds nothing hears one that lived it and holds seven tenths; what it holds more strongly it keeps; who lived it changes nothing.
- [ ] Test: *tellers*: one in four is born a storyteller; only an old one that knows more than the young tells; it costs the day; at most ten of the young hear, one link further; a day of telling is refused while it starves.
- [ ] Test: *written*: read once, on the first red evening; empty the first time; nothing in it fades; *weighed*: an entry eighty days older counts half.
- [ ] Test: who begins again holds nothing, and has no plan.
- [ ] Leak tests: with `helps` changed by hand before the first hunger no day differs until the hunger begins, in every arm but *knowing*.

### Task 3: the books, the command line, the diary

- [ ] `measure(w)`: `selves.measure`, `arm`, `changes`, `hungers` (for each: `way`, `alive_at_sign`, `saw`, `know`, `ready`, `there`, `through`, `links`, `lesson`), `from_second`, `third`, `from_third`. Recounted by hand in a test.
- [ ] `main(argv)` with `--arm --changes --ancestors --choices --out`.
- [ ] Diary, both languages: red evenings and the reason for what is done in them (nothing known, told, handed on, read, lived), the story at the end of a hunger, telling and listening, the book as a section of the page. Pages of earlier worlds stay the same to the byte. One page looked at on a phone.

### Task 4: the pilot

- [ ] `docs/pilot_memory.py`, `docs/MEMORY.md`, `tests/test_memory_study.py`: the five conditions of the spec, each failing alone; sixteen hives and more, at most three rounds; if they do not hold the owner is asked.

### Task 5: review, plan of the study, merge

- [ ] As in part D of evolve-7.

### Task 6: the study

- [ ] `docs/run_memory.py`, `docs/make_memory.py`: 8 arms, 200 fresh hives from 6001 up, each in both worlds: 3200 runs. Three main tests, the second ones of the spec, Holm in each family; what the plan promises beside; two figures. Runs made again; explanations measured; a reader; README 3.8; merge.
