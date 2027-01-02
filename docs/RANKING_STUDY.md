# Ranking study: how much of selection is the ranking, and is the ranking limited by the reliability of its score?

This is the plan. It, the analysis script `docs/make_ranking.py`, the script
that starts the runs (`docs/run_ranking.py`) and the code the new arms run are
committed before any run of the study starts. Results will be added below the
plan, unchanged above them.

> The plan stands here as it was. The README that it speaks of is the one of its
> time, and the commits that are named here are those of the author's working
> repository, which is not public. The programs, the records and the analysis of
> this study are here.

## Why

evolve-3 ([EVOLVE3.md](EVOLVE3.md)) found that evolving populations recover
from the step to two hops in 6 of 20 runs and populations under random
survival in none. The README (section 4.2) says what that comparison cannot
say: "selection" there is everything that separates the two arms, the ranking
and the energy floor among them, and it asks for "a lottery that respects the
energy floor". The single-brain study
([SINGLE_BRAIN_STUDY.md](SINGLE_BRAIN_STUDY.md)) then found that one brain
that adds a layer when it stalls is not told apart from the population. What
the population's selection does is the open question. This study asks two
things about it at the first step.

- **How much is the ranking?** Under selection a brain dies in one of two
  ways: its energy is below the floor (it starves), or it is ranked below the
  brains the world has room for. Random survival, as evolve-3 ran it, removes
  both. A lottery among the brains above the floor removes the ranking only.
- **Is the ranking limited by what it sees?** Survival ranks points: 24 times
  an accuracy measured on 128 questions, rounded, plus retention. Each life is
  measured a second time on 128 other questions, which nothing uses. In
  evolve-3's logs the two measurements agree badly as long as no brain of the
  generation has solved the task (below). A test of 128 questions tells brains
  apart only when they differ by more than its error.

Three options have been added for this, each off by default:

- `--questions N`: the number of held-out questions a life's accuracy is
  measured on (128). The second measurement, logged at every depth, stays at
  128 questions.
- `--rank exact`: survival ranks the points before they are rounded: 24 times
  accuracy plus 4 times retention, times 0.6 for a hunter. Energy still breaks
  ties, and the energy a life earns still comes from the rounded points.
- `--control floor`: random survival among the brains above the energy floor.
  It is `--control drift` except that a brain below the floor starves, as it
  does under selection.

## Hypotheses, stated before any study run

- **A reliable score.** More questions can matter only where the brains of a
  generation differ by less than the error of 128 questions, which in
  evolve-3's logs is before the first solver. If what selection does there
  matters (weights are inherited, so a brain's partial progress is passed on),
  a population ranked on a reliable score should find a solver sooner and
  recover more often. If selection works by spreading a solver once one is
  there, as evolve-3's exploratory counts suggest ("at two hops, selection's
  measurable effect is spreading solvers, not finding them"), nothing should
  change: once solvers exist the two measurements agree almost perfectly. It
  could also do worse: an exact ranking leaves almost no ties, which energy
  used to break, and it may narrow a population sooner. No direction is
  assumed.
- **A lottery above the floor.** A solver earns many points and seldom starves;
  a quarter of all brains do. The floor alone may therefore spread a solver,
  and the lottery above it may recover as the ranked population does. If the
  ranking is what spreads solvers, it should recover rarely, as random
  survival does. No direction is assumed.
- **The exact ranking by itself** (arm X; written with the arm, after the
  pilots were read). If the pilots' recoveries come from the longer test, X
  should do as C does and R better than X. If they come from ranking exactly,
  which leaves almost no ties for energy to break, X should do as R does.
  Both may hold in part. No direction is assumed.

## What was seen before this plan

- evolve-3's results and the single-brain study's.
- evolve-3's organism logs, explored in the session that wrote this plan.
  `python3 docs/seen_before_ranking.py` prints everything that was looked at;
  in it a brain is a solver when the accuracy survival saw is 0.95 or more.
  The counts that shaped the plan, all from the two-hop era of the evolving
  population (`--rank score`, 20 runs):
  - Among the brains of a generation without a solver (191 of the era's 240
    generations), accuracy has a standard deviation of 0.043 and the error of
    one measurement one of 0.035. The two measurements correlate 0.50; by the
    Spearman-Brown formula a test of 1024 questions would have a reliability
    of 0.89. Of the brains that are the top by one measurement, 55% are the top
    by the other; chance would give 48%.
  - Once solvers are a minority of a generation the correlation is 0.99.
  - The points survival ranks correlate 0.41 with the accuracy points of the
    other measurement. Retention is 1.00 for 99.9% of brains and tells no
    brains apart; 28% of the pairs of brains of a generation are tied on
    points.
  - 25.7% of brains end their life below the floor. Of the brains that do not
    survive, 699 are below the floor and 764 above it. Of 346 solvers, 5 are
    below the floor. Under random survival 67.6% of brains are below the
    floor, and 28 of 77 solvers.
  - Among parents that had not solved the task, a child's accuracy rises with
    its parent's unseen accuracy (slope 0.35, correlation 0.19): some partial
    progress is passed on.
  - A solver appears in 8 of 20 runs under selection and in 6 of 20 under
    random survival; 6 and 0 recover.
- Pilot runs at the study's settings, on seeds outside the study's, kept in
  [data/ranking/pilot/](../data/ranking/pilot/); `python3 docs/make_ranking.py
  --pilot` prints them:
  - the reliable score, seeds 101 and 102: both recovered from the step to two
    hops, 6 and 8 generations after it (last-3 accuracy 0.97). A solver
    appeared 4 and 7 generations after the step. The two populations ended
    with 3.96 layers on average; C's archived runs end the era with 2.77. In
    the 11 generations without a solver the reliability of the accuracy
    survival saw came out at 0.65, and 1.5% of the pairs of brains were tied;
  - the lottery above the floor, seeds 101 and 102: neither recovered (last-3
    accuracy 0.38). A solver appeared in one of them, 9 generations after the
    step. 22.5% of the brains were below the floor.
- The hypotheses above were written before the pilots were read (commit
  ce5cbdb has them, with these lines still empty), and are left as they were.
  The pilot of the reliable score speaks for an effect, on two seeds. Because
  of it one arm, X, was added before any run of the study (Design), so that
  an effect of R can be taken apart; X has had no pilot.
- Tiny runs of the new options for the tests (`tests/golden/exact*`,
  `floor*`): twenty to forty SGD steps a life, which teach nothing. They show
  the mechanics only.
- Parity anchor: this code, at the study's settings, seed 7, `--rank score`,
  `--gens 15`, reproduces the first fifteen generations of evolve-3's evolve
  arm, seed 7, in full (15 generation records and all 170 organism records).
  It reproduces published data and carries no information about the new arms.
- Not run at the study's settings before this plan: any run with
  `--questions`, `--rank exact` or `--control floor` other than the pilots.

## Design

Every arm runs evolve-3's settings, cut to its first fifteen generations:
`--gens 15 --K 12 --steps 800 --eras 3,12,15 --momentum 0.9 --arch-mu 0.3
--max-layers 6`, seeds 7 to 46 (40 per arm), one BLAS thread per run. Three
generations ask one hop and twelve ask two; the third era does not begin.

| arm | flags | runs |
|---|---|---|
| C, survival ranks points | `--rank score` | seeds 7 to 26: the first fifteen generations of evolve-3's evolve arm, reused (`data/evolve3/evolve-s*`); seeds 27 to 46: new, `data/ranking/evolve-s*` |
| R, a reliable score ranked exactly | `--rank exact --questions 1024` | new, `data/ranking/exact-s*` |
| X, 128 questions ranked exactly | `--rank exact --questions 128` | new, `data/ranking/exact128-s*` |
| F, a lottery above the energy floor | `--control floor --rank score` | new, `data/ranking/floor-s*` |
| D, a lottery (reference, in no test) | `--control drift` | the first fifteen generations of evolve-3's drift arm, seeds 7 to 26, reused |

Why fifteen generations and forty seeds. Both questions are about the first
step. Nothing in a run depends on how long it will be, so the first fifteen
generations of a run of thirty are a run of fifteen (the parity anchor checks
it). Half the length pays for twice the seeds, and evolve-3's twenty seeds
could see only large effects.

R changes two things together, the number of questions and the rounding,
because either alone leaves the other's error in place: at 1024 questions the
error of a measurement and the error of rounding to a 24th are about the same
size (0.012 each). X changes the rounding alone: the test keeps its 128
questions and its reliability, but its result is ranked as it is, which
leaves few ties for energy to break. C against X is therefore the exact
ranking by itself, and X against R the longer test by itself, under one
ranking rule. X was added after the pilots were read (above); the draft of
this plan (commit ce5cbdb) had C, R and F. In F `--rank score` does not
change who survives a lottery; it sets which brain the log calls the fittest.

C's seeds 7 to 26 are reused because the code they ran (commit 0d72f5c) and
the code of this study differ only in changes that leave that arm alone:
`tests/test_archive.py` starts archived runs again and compares their first
generations with the archive, and the parity anchor above covers the study's
fifteen. They were not rerun for this study.

Definitions. The *accuracy* of a generation is the population's mean accuracy
on the era's task on the questions survival does not see (`acc_by_hop` in the
generation log): 128 questions a brain in every arm. evolve-3 used the
accuracy survival sees (`mean_acc`); in R that one is measured on 1024
questions, so the other is used here for every arm, and the two are reported
side by side. A run *recovers* when its accuracy reaches 0.9 at some
generation of the two-hop era (generations 3 to 14). *Last-3 accuracy* is the
mean over generations 12 to 14. A population that dies out has not recovered
unless it had reached 0.9, and its accuracy after extinction counts as 0. A
*solver* is a brain whose accuracy on the questions survival does not see is
0.95 or more. A log that ends before generation 15 is an extinction only if
its last generation left no child; any other early end is a failed run, rerun
with the same seed before the analysis.

### Primary test

**R against C, last-3 accuracy at two hops**, two-sided permutation test on
the difference in means (100,000 random splits), at the 0.05 level. It is the
primary test of the draft, fixed before the pilots were read.

Why this test: it asks whether selection in this world is limited by the
quality of its measurement, which is the one of the two questions that has not
been asked of it before. Why last-3 accuracy: as in the survival study and the
single-brain study, it uses more of a run than a yes or a no.

What each outcome would mean. R significantly above C: the ranking is limited
by the reliability of its score, and part of what looked like the limit of
selection at the first step was the limit of a test of 128 questions. R
significantly below C: an exact ranking hurts, and the secondary and
descriptive results have to say whether by narrowing the population or by
taking the ground out of the ranking. Neither: no large effect of reliability;
forty seeds would have seen a difference of 0.2 with probability about 0.75.

### Secondary tests

Two-sided permutation tests, Holm's correction over the four:

1. F against C, last-3 accuracy at two hops (what the ranking adds to the
   floor);
2. R against C, generations from the step to the first solver, a run without a
   solver counting as the era's twelve (where a reliable score could act);
3. X against C, last-3 accuracy at two hops (the exact ranking by itself);
4. R against X, last-3 accuracy at two hops (the longer test by itself).

Tests 3 and 4 came with X, after the pilots. They are what tells a longer
test from an exact ranking if R differs from C; if it does not, they say
little.

### Descriptive, no test

For every arm, with D beside them: recovery counts and the number of runs in
which a solver appears (Fisher p-values against C and against D for
orientation only); last-3 accuracy as survival saw it; generations from the
step to recovery, to the first solver, and from the first solver to recovery;
runs in which a solver appears and the population does not recover;
extinctions. The reliability of the accuracy survival saw in each arm, among
the brains of a two-hop generation without a solver: its covariance with the
unseen accuracy over its own variance (if the two measure one thing with
independent errors, that is the share of its variance that is not error), the
plain correlation, how many of the top by one measurement are the top by the
other, and how many pairs of brains are tied on what survival ranked. The
share of brains below the floor; of the brains that do not survive, how many
were below the floor and how many above; brain lives per run; depth at the
last generation. C's archived and new seeds side by side.

### Power

C's last-3 accuracy at two hops, on the questions survival does not see, has
mean 0.44 and standard deviation 0.32 in the 20 archived runs. With 40 runs
per arm the primary test detects a shift of 0.15 with probability about 0.5,
0.2 with about 0.75 and 0.25 with about 0.9 (40 runs per arm drawn with
replacement from those 20 values, the shift added to one arm and clipped to
[0, 1], two-sided permutation test with 2,000 splits, 1,000 trials per shift).
Runs are closer to two-valued than that simulation assumes: 4 of the 20 end
the era solved. If the other arm ended solved with probability 0.5 the test
would detect it with probability about 0.7, with 0.6 about 0.9; if none of its
runs ended solved, about 0.55. `python3 docs/make_ranking.py --power` prints
these numbers from the archived runs. No seeds will be added to a test after
the fact.

### Deviations

Anything this plan does not cover will be decided after the data and reported
as a deviation, with the reason.

## Procedure

`python3 docs/run_ranking.py --backup` runs the 140 new runs four at a time
(the machine has four cores), queued by seed so that every arm advances
together: about forty-five core-hours, eleven or twelve hours in all. The script refuses to
start unless this plan, the analysis script, itself and the two programs are
committed as they stand, and every run's settings file records the commit.
Each time it starts it notes the processor and the kernels the
linear-algebra library picks for it (Limits).
Each run has its own directory (`--out`); when it exits 0 its settings and
logs are copied to `data/ranking/`, the generation log last, so that a run
whose generation log is there is a run kept whole. While the runs go, only
exit statuses are read; a run that exits with an error is rerun with the same
seed, up to three times. A run that fails three times stops the study: the
batch ends without its mark, nothing is analysed, and what is done about it is
reported as a deviation. Finished logs are committed as a backup without being
opened; the commits are pushed when fifteen minutes have passed since the last
push, when the script starts and when it ends.

If the batch is cut short, the script is started again. A run whose generation
log is in `data/ranking/` is skipped, pushed or not: before the script is
started again, every kept file is compared with the file in its run folder,
byte for byte, if the run folders survived, and unpushed backups are pushed.
Runs that were going start from scratch with the same seed.

The analysis script runs once, after all 140 runs are kept. Before that, two
checks that read no result: every kept file is compared with the file in its
run folder, and the script is tried from its first line to its figure on a
made-up data set (the pilot's logs under the study's names, in a scratch
folder). Before it computes anything the script itself checks every new run
(its three files, its arm's settings, committed code, the same two programs
for all) and stops if a check fails.

### Review

The single-brain study's plan, scripts and code were reviewed independently
before its runs. This study's were not. A reviewer was started; it was stopped
by a usage limit before it reported, and stopped again, after it had been
resumed, to spare the quota, so nothing of it is used. The study goes ahead
without that review. What was done instead: the code of the new options has
its own tests (golden records for each, and deliberate faults put in one at a
time, which the tests noticed); the pilots; the parity anchor; and the
analysis script was tried from its first line to its figure on made-up data,
which found and removed two faults. A flaw found in the plan, the analysis
script or the runner after the runs have started is reported as a deviation,
with what it changed; a flaw in the two programs the runs ran means that the
runs concerned are made again.

## Limits known in advance

- One step, two hops, and twelve generations after it. Whether the same holds
  at three hops, where the two measurements already agree better before a
  solver exists (0.77), is not asked.
- R is a reliable score, not only a longer test: more questions and no
  rounding together. X takes the two apart as far as one arm can; a longer
  test under rounded points is not run. An exact ranking also leaves few ties
  for energy to break, so the ground a brain stands on counts for less in who
  survives, in R and in X; and in R the energy a life earns comes from points
  rounded from the more exact accuracy. The reliability of 0.89 is a
  projection from evolve-3's logs; what R's score reaches is reported.
- F against C changes the ranking and nothing else in the rules, but a
  population under a lottery becomes a different population (in evolve-3's
  drift arm two thirds of the brains were below the floor), so F differs from
  C in more than the rule by the end of a run.
- C mixes twenty archived runs with twenty new ones. The code path is the same
  (tests, parity anchor); the two halves are shown side by side.
- The accuracy of a generation is measured on other questions than in
  evolve-3, so C's numbers here differ a little from evolve-3's for the same
  runs; both are reported.
- A solver is defined on 128 questions; a brain a little below 0.95 can pass
  by chance, in every arm alike.
- The power figures come from C's twenty archived runs and say what a shift of
  a given size would do, not what size to expect.
- Hunting, the habitat and the clock of the eras are as in evolve-3; none is
  varied.
- A seed fixes a run on one kind of processor. The archive was made, and this
  study is run, on processors with AVX-512; without it the linear-algebra
  kernels round differently and the same seed goes another way after a few
  hundred SGD steps (found while this plan was written: on such a machine the
  comparison of `tests/test_archive.py` fails, and forcing those kernels here
  reproduces its numbers). Every run then is a run of the same world, but not
  the run the archive holds. If the machine is replaced by another kind while
  the study runs, that is reported, with the runs made on each.

## Results

Added after the runs. Everything above this heading is the plan as it was
committed before the first run (commit f8fcb8d), unchanged.

### How the runs went

- The batch started from commit f8fcb8d at 05:31 UTC on 14 November 2026 and
  ended at 08:21 UTC the same day. The script was started once and never
  again: there was no restart. No run exited with an error, so none was run
  again. The kept runs took 22.1 core-hours (4.8 to 19.4 minutes a run), not
  the forty-five the plan expected, and the batch 2 hours 51 minutes, eight
  runs at a time (Deviations).
- All 140 new runs were made on one machine: an Apple M4 (arm64; ten cores,
  four performance and six efficiency; 16 GB), Python 3.15.2 and numpy 2.5.4,
  whose linear-algebra library there is Apple's Accelerate. It is not a
  processor with AVX-512 (Deviations).
- Every run was committed as it was kept. The commits were pushed when the
  batch started, ten times while it ran, 15 to 19 minutes apart, and when it
  ended; every commit and every push succeeded.
- Until the analysis only exit statuses were read. The two checks the plan
  names before the analysis were made, and neither reads a result. Each of the
  420 kept files was compared, byte for byte, with the file in its run folder:
  all were the same. The analysis script was tried from its first line to its
  figure on a made-up data set in a scratch folder: the pilot's logs copied
  under the study's names, F's pilot for F and R's for the others, since C's
  new seeds and X had no pilot of their own.
- The analysis script, unchanged since commit f8fcb8d, ran once, at 09:50 UTC
  on 14 November, on commit 7762953 (the last backup), with matplotlib 3.11.2
  in a virtual environment beside the same numpy. What it printed is in
  `tests/expected/make_ranking.txt`. Its random splits are seeded, so it
  prints the same every time; the test suite now runs it and compares. Unlike
  the single-brain study's, this write-up has not been checked by an
  independent reviewer.
- The script's own checks passed: every new run has its three files and its
  arm's settings, all were made with committed code, and the two programs are
  the same in all 140 (`pill.py` 29be97d5, `world_net.py` 0f1dbb75, as git
  hashes them); no log ends early without an extinction. The settings files
  name 132 different commits, because the backups were committed while the
  batch ran: each is commit f8fcb8d or a backup made after it.

### The numbers

<p align="center"><img src="img/ranking.png" width="620" alt="Mean accuracy on each era's task per generation for the points, the reliable score, 128 questions ranked exactly, the lottery above the energy floor and evolve-3's lottery; below it, the share of runs in which a solver has appeared so far; forty seeds an arm, twenty for the lottery of evolve-3"></p>

Accuracy is on the questions survival does not see, at two hops; "as
survival saw it" is the same on the questions it does see (evolve-3's
measure). A solver is counted in the two-hop era.

| arm | recovered | last-3 accuracy | as survival saw it | a solver appeared | died out |
|---|---|---|---|---|---|
| C, survival ranks points | 13 of 40 | 0.47 | 0.47 | 19 of 40 | 0 |
| R, a reliable score ranked exactly | 14 of 40 | 0.52 | 0.52 | 16 of 40 | 0 |
| X, 128 questions ranked exactly | 13 of 40 | 0.46 | 0.46 | 16 of 40 | 1 |
| F, a lottery above the energy floor | 6 of 40 | 0.33 | 0.33 | 10 of 40 | 2 |
| D, a lottery (evolve-3, reference) | 0 of 20 | 0.28 | 0.28 | 6 of 20 | 0 |

C's two halves: the archived seeds 7 to 26 recover in 6 of 20 runs (last-3
accuracy 0.44), the new seeds 27 to 46 in 7 of 20 (0.50).

### Primary test

**R against C, last-3 accuracy at two hops: 0.520 against 0.470, two-sided
permutation p = 0.50.** The test does not separate a reliable score from the
points. Of the three outcomes the plan named, this is the third: no large
effect of reliability. The recovery counts beside it are 14 against 13 of 40.

This is not a finding that the two do equally well. The difference seen,
0.05, is a quarter of the 0.2 that forty seeds would have seen with
probability about 0.75, and a shift of 0.15 would have been missed about half
the time.

### Secondary tests

Two-sided permutation tests; the last column is the p-value after Holm's
correction over the four. None survives it.

| | result | p | Holm |
|---|---|---|---|
| 1. F against C, last-3 accuracy | 0.326 against 0.470 | 0.033 | 0.13 |
| 2. R against C, generations from the step to the first solver (twelve without one) | 9.400 against 8.825 | 0.51 | 1.00 |
| 3. X against C, last-3 accuracy | 0.462 against 0.470 | 0.91 | 1.00 |
| 4. R against X, last-3 accuracy | 0.520 against 0.462 | 0.44 | 1.00 |

1. The lottery above the floor ends lower than the points, 0.33 against 0.47,
   with p = 0.033 before the correction and 0.13 after it: by the plan's rule,
   not a result.
2. A reliable score did not bring the first solver sooner (9.4 generations
   against 8.8, a run without one counting as twelve); fewer of its runs had
   one (16 against 19 of 40).
3. Ranking 128 questions exactly is not told apart from ranking the points.
4. The longer test, under one ranking rule, is not told apart from the
   shorter.

### Descriptive, as planned (no test)

Fisher's p is given for orientation only.

- **Counts.** Recovered: R 14, X 13 and F 6 of 40, against C's 13 of 40 (p =
  1.00, 1.00, 0.11) and D's 0 of 20 (p = 0.002, 0.003, 0.17). A solver
  appeared: R 16, X 16 and F 10 of 40, against C's 19 of 40 (p = 0.65, 0.65,
  0.062) and D's 6 of 20 (p = 0.57, 0.57, 0.76).
- **Generations**, median (range; runs):

  | arm | from the step to recovery | to the first solver | from the first solver to recovery | a solver appeared, no recovery |
  |---|---|---|---|---|
  | C | 9 (4 to 11; 13) | 5 (1 to 10; 19) | 3 (1 to 5; 13) | 6 |
  | R | 7 (3 to 11; 14) | 5.5 (2 to 10; 16) | 2 (0 to 5; 14) | 2 |
  | X | 8 (5 to 11; 13) | 6 (3 to 11; 16) | 2 (0 to 4; 13) | 3 |
  | F | 8 (5 to 10; 6) | 6 (3 to 11; 10) | 3 (2 to 5; 6) | 4 |
  | D | none | 8 (4 to 11; 6) | none | 6 |

- **What survival saw**, among the brains of a two-hop generation without a
  solver (368 to 416 generations an arm, 220 in D):

  | arm | reliability | r with the unseen accuracy | the top by it that are the top by the unseen (chance) | pairs tied on what survival ranked |
  |---|---|---|---|---|
  | C | 0.48 | 0.48 | 0.54 (0.47) | 27.6% |
  | R | 0.93 | 0.77 | 0.54 (0.44) | 1.9% |
  | X | 0.44 | 0.44 | 0.54 (0.45) | 5.0% |
  | F | 0.37 | 0.38 | 0.52 (0.44) | nothing is ranked |
  | D | 0.35 | 0.34 | 0.47 (0.43) | nothing is ranked |

  R's score reached a reliability of 0.93; the plan projected 0.89. The
  measurement it is compared with is itself a test of 128 questions, as
  reliable as C's (about 0.45), which bounds how far any score can agree with
  it at the top.
- **The floor.** Brains below the energy floor in the two-hop era: C 24.1%, R
  23.6%, X 23.0%, F 31.4%, D 67.6%. Of the brains that did not survive, below
  the floor and above it: C 1302 and 1654, R 1318 and 1881, X 1272 and 1875,
  F 1672 and 1365, D 1090 and 544. Brain lives a run: 168, 172, 171, 167 and
  176. Layers at generation 14 (mean of runs alive): 2.85, 2.86, 2.78, 2.58
  and 2.36.

### The hypotheses, and what came out

- **A reliable score.** No direction was assumed, and none was found. R's
  score was reliable (0.93 against the points' 0.48) and left almost no ties
  (1.9% of pairs against 27.6%), yet the first solver came no sooner and
  appeared in no more runs. The pilot, which spoke "for an effect, on two
  seeds", was not borne out at forty: 14 recoveries against 13. Its deeper
  populations (3.96 layers) did not recur either: R ends with 2.86, C with
  2.85.
- **A lottery above the floor.** The plan named two readings: F recovers as
  the ranked population does, or rarely, as random survival does. The counts
  lie between: F recovers in 6 of 40 runs, C in 13 of 40, D in 0 of 20; last-3
  accuracy is 0.33 against 0.47 and 0.28. The one planned test on it does not
  survive the correction.
- **The exact ranking by itself.** X does as C does (0.46 against 0.47), and R
  is not told apart from X. Since R does not differ from C, the plan said
  that tests 3 and 4 "say little"; they say no more here.

### Deviations

None in the analysis: the script ran once, as committed, and nothing was added
to what it computes. In the procedure, these differ from the plan's words.

- **The processor.** The plan says this study is run on processors with
  AVX-512, as the archive was. The 140 new runs were made on an Apple M4
  (arm64, without AVX), with Accelerate. By the plan's Limits, a seed there
  gives another run of the same world. In C this means the archived half
  (seeds 7 to 26) and the new half (27 to 46) were made on different kinds of
  processor, while R, X and F were all made on the M4; the two halves of C are
  shown side by side above. The machine did not change while the study ran.
- **The note of the processor.** The runner notes the processor each time it
  starts. Here its note reads `"cpu": "unknown"`, `"avx2": false`,
  `"avx512f": false` and `"blas_core": "unknown"`, because it reads
  `/proc/cpuinfo` and OpenBLAS's report, and macOS with Accelerate has
  neither. The processor is named in this section instead.
- **Eight runs at a time, not four** ("the machine has four cores"; this one
  has ten), set with `RANKING_WORKERS=8`; the runner's note reads
  `"workers": 8`. A run does not depend on how many
  others are going (its own folder, its seed, one BLAS thread), and the queue
  kept the plan's order.
- **One BLAS thread.** The runner sets one thread for OpenMP, OpenBLAS and
  MKL; Accelerate reads none of these. `VECLIB_MAXIMUM_THREADS=1` was set in
  the batch's environment so that each run had one, as the plan says. No file
  was changed for it.
- **No independent review.** The plan's independent review was not completed
  before the runs, as its Review section says.

### What the results say, and what they do not

- **A more reliable score did not detectably change recovery from the first
  step.** R's score told the brains of a generation apart with a reliability
  of 0.93 where the points had 0.48, and survival ranked it with almost no
  ties; recovery (14 against 13 of 40) and last-3 accuracy (0.52 against 0.47)
  were not told apart from the points'. A small effect is not excluded: the
  test misses a shift of 0.15 about half the time. What the planned power
  speaks against is an effect as large as the pilot's two seeds suggested.
- **Where a solver appeared, ranked populations mostly recovered; under
  evolve-3's lottery none did** (descriptive): runs with a solver that did not
  recover were 6 of 19 in C, 2 of 16 in R, 3 of 16 in X, 4 of 10 in F and 6 of
  6 in D. This agrees with evolve-3's exploratory reading that selection's
  measurable effect at two hops is spreading solvers, not finding them; no
  test was planned on it.
- **The floor and the ranking are not taken apart.** F lies between C and D
  in every count, and neither difference is shown: the planned test against C
  does not survive the correction, and none was planned against D. The
  numbers are compatible with both the floor and the ranking contributing; no
  test here shows either.
- **The processor.** Every new run was made on a processor of another kind
  than the archive's. C's two halves, one of each kind, recover in 6 and 7 of
  20 runs; twenty seeds a half see only large differences.

### What a next study could separate

- The floor against the ranking, with the power to see a difference of the
  size seen here (0.33 against 0.47, a shift of 0.14, which forty seeds an
  arm see a little less than half the time).
- The spreading of a solver: arms that differ only from the generation in
  which the first solver appears, where ranked and unranked populations part
  in these counts.
