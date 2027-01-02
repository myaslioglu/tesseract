# Single-brain study: how far does one brain get where a population evolves?

This is the plan. It, the analysis script `docs/make_single_brain.py`, the
script that starts the runs (`docs/run_single_brain.py`) and the code the new
arms run are committed before any run of the study starts. Results will be
added below the plan, unchanged above them.

> The plan stands here as it was. The README that it speaks of is the one of its
> time, and the commits that are named here are those of the author's working
> repository, which is not public. The programs, the records and the analysis of
> this study are here.

## Why

evolve-3 ([EVOLVE3.md](EVOLVE3.md)) compared an evolving population with single
brains of fixed depth. A brain born with four layers recovered from the step to
two hops in 20 of 20 runs, the population in 6 of 20, a brain born with two
layers in none; a single brain lives 30 lives in a run, the population about
330. "Knowing the depth beats evolving it" rests on that comparison. It left
three things open, which the README (section 4.2) and
[EVOLVE2.md](EVOLVE2.md) name:

- **Which depths.** Two were tried: two layers, which cannot solve two hops,
  and four, the depth the last era needs. Trained from scratch, three layers
  solve two hops as well (`python3 pill.py --hops`).
- **A learner that is not told the depth.** "Whether a population beats a
  single brain that grows a layer whenever it stalls is open; no such arm has
  been run."
- **Mutation.** "The single brains carry no mutational load." A brain in the
  population is mutated at every birth; the single brains never are.

Two controls have been added for this, each off by default:

- `--control grow`: one brain, never mutated, that adds a layer with `morph()`
  when it stops getting better: after `--patience` lives in a row (default 2)
  in which its accuracy neither reached 0.9 nor beat the best of its era by
  more than 0.05. A new era starts the count afresh. Only its depth changes, up
  to `--max-layers`.
- `--control line`: one lineage. Each life is a mutated child of the last, as
  a birth in the population would make it; nothing is culled and nobody hunts.

## Hypotheses, stated before any study run

- **The brain that grows.** It gets its depth without being told, but late: it
  has to stall twice to get from two layers to four, and the two-hop era lasts
  twelve generations. It could do as well as the brain born with four layers,
  or run out of era. Against the population, no direction is assumed.
- **The ladder of depths.** Three layers are expected to recover from the step
  to two hops rarely (the pilot below), five and six layers as four do. Whether
  more than four layers help at three hops, where four recover in 9 of 20
  runs, is open.
- **The mutated lineage.** Mutation should cost: a later recovery, or a rarer
  one, than the same brain left alone.

## What was seen before this plan

- evolve-3's results. Its organism logs were also explored in the session that
  wrote this plan, before the study was thought of. Two counts bear on it;
  `python3 docs/seen_before_single_brain.py` prints both. In them a brain has
  solved a task when the accuracy survival saw at the end of its life was 0.95
  or more, which is not the study's measure of a run.
  - In the two-hop era of evolve-3's three kinds of population (`evolve`,
    `evolveE` and `drift` in `data/evolve3/`: survival by score, survival by
    energy, random survival; counted together), among brains that did not
    hunt and whose parent had not solved two hops, those with three layers
    ended their own life solving it in 26 of 1,455 lives, those with four or
    more in 41 of 395.
  - In the two- and three-hop eras, a brain whose parent had solved the task
    solved it again in 780 of 858 lives (91%) under survival by score, 567 of
    607 (93%) under survival by energy and 57 of 66 (86%) under random
    survival; the single brain born with four layers, which is never mutated,
    in all 247.
- Pilot runs at the study's settings, on seeds outside the study's, kept in
  [data/single_brain/pilot/](../data/single_brain/pilot/):
  - one brain born with three layers, seeds 101 to 108: it recovered from the
    step to two hops in 1 of 8 runs and from the step to three hops in none.
    These eight were run before a run recorded its code, so their settings
    files do not name it; seed 101 was run again with the study's code and
    gave the same two logs, byte for byte;
  - the brain that grows (patience 2), seeds 101 to 104: it recovered from the
    step to two hops in none of 4 runs (last-3 accuracy 0.22) and from the step
    to three hops in 1 of 4. In every run it went on stalling, lived its first
    life with four layers in generations 8 to 10, and had the six layers of
    the cap by the end of the two-hop era. These four ran with the default
    `--arch-mu 0.02`, the study's with 0.3; a brain that is never mutated
    does not read the flag (Design);
  - the mutated lineage born with four layers (no mutation of the
    architecture), seeds 101 to 104: it recovered from the step to two hops in
    4 of 4 runs, 5 to 8 generations after the step (the same brain left alone:
    3 to 6), and from the step to three hops in none. No life of it ended 0.2
    or more below the one before.
- The hypotheses above were written before the last two pilots were read
  (commit 84f0075 has them, with these lines still empty), and are left as
  they were. The pilot of the brain that grows speaks against it at two hops.
- The rule by which a brain grows (patience 2, a margin of 0.05, solved at
  0.9) was fixed before its pilot and was not changed after it.
- Tiny runs of both controls, for the tests (`tests/golden/grow*`, `line*`):
  fifteen SGD steps a life, which teach nothing. They show the mechanics only.
- Parity anchor: this code, at the study's settings, reproduces evolve-3's
  single brain with four layers, seed 7, in full (30 generation records and
  30 organism records), and its evolve arm, seed 7, over 6 generations (6
  generation records and all 66 organism records). It reproduces published
  data and carries no information about the new arms.
- Not run at the study's settings before this plan: one brain with one, five or
  six layers; the brain that grows with patience 1 or 4; the lineage with
  mutation of the architecture.

## Design

Every arm runs evolve-3's settings: `--gens 30 --K 12 --steps 800 --eras
3,12,15 --momentum 0.9 --max-layers 6`, seeds 7 to 26 (20 per arm), one BLAS
thread per run.

| arm | flags | runs |
|---|---|---|
| C, the evolving population | `--rank score --arch-mu 0.3` | evolve-3's evolve arm, reused (`data/evolve3/evolve-s*`) |
| L2, L4 | `--control train --layers 2`, `--layers 4` | evolve-3's, reused (`data/evolve3/train2-s*`, `train4-s*`) |
| L1, L3, L5, L6 | `--control train --layers 1`, `3`, `5`, `6` | new, `data/single_brain/train1-s*`, `train3-s*`, `train5-s*`, `train6-s*` |
| G | `--control grow --patience 2` | new, `data/single_brain/grow-s*` |
| G1, G4 | `--control grow --patience 1`, `--patience 4` | new, `grow1-s*`, `grow4-s*` |
| M | `--control line --layers 4 --arch-mu 0` | new, `line4-s*` |
| Ma | `--control line --layers 4 --arch-mu 0.3` | new, `line4a-s*` |

`--arch-mu` is read only when a brain is mutated. L1 to L6 and the brains that
grow never are, so the 0.3 the runner passes them changes nothing: tiny runs
of `train` and of `grow` with 0.02 and with 0.3 give the same logs. It is passed so
that their settings files read as those of evolve-3's L2 and L4 do.

A birth in M and Ma is all that a birth in the population is (`mutate()` in
`world_net.py`): noise on every weight, of standard deviation 0.006 × (1 + the
brain's own mutation gene, 0.16 at the start and itself drifting); each tensor
of weights drawn afresh with chance 0.01, which for the 36 tensors of a brain
with four layers means that about 30% of births reset at least one; the
learning rate multiplied by a random factor (log-normal, standard deviation
0.10, kept between 0.005 and 0.12); and each example in the replay memory
dropped with chance 0.08. In Ma, with chance 0.3, the depth, the width or the
size of the MLP changes as well and the brain is reshaped by `morph()`. M
against L4 therefore measures what a birth costs, not weight noise alone.

C, L2 and L4 are reused because the code they ran (commits 0d72f5c and
2d7043c) and the code of this study differ only in changes that leave those
arms alone: `tests/test_archive.py` starts one run of each again and compares
its first generations with the archive, record for record, and the parity
anchor above covers a full run. They were not rerun in full for this study.

Definitions, as in evolve-3. A run *recovers* from a step when its mean
accuracy on the era's task reaches 0.9 at some generation of that era. *Last-3
accuracy* is the mean over the era's last three generations. A population that
dies out has not recovered in any era it did not reach 0.9 in, and its accuracy
after extinction counts as 0. A single brain cannot die out: the single-brain
controls do not apply the energy floor. A log of a new arm that ends before
generation 30 is therefore a failed run, rerun with the same seed before the
analysis.

### Primary test

**G against C, last-3 accuracy in the two-hop era** (generations 12 to 14),
two-sided permutation test on the difference in means (100,000 random splits),
at the 0.05 level.

Why this test: it is the question the README leaves open, asked at the step
where evolve-3 made its own primary test and where the brain born with four
layers was furthest ahead of the population. Why last-3 accuracy and not
recovery counts: it uses more of each run than a yes or a no, as the survival
study's plan argues; recovery counts are reported beside it.

What each outcome would mean. G significantly above C: at the first step, a
rule of a few lines does at least what the population does, on an eleventh of
its brain lives, and "nobody has to choose the depth" is no longer the
population's alone. G significantly below C: the population's way to depth is
worth something that rule does not give. Neither: twenty seeds do not separate
the two.

### Secondary tests

Two-sided permutation tests, Holm's correction over the five; on last-3
accuracy, except the fourth:

1. G against C, three-hop era;
2. G against L4, two-hop era (what growing costs against being told);
3. L3 against L4, two-hop era (is the smallest depth that can solve the task
   enough within an era?);
4. M against L4, two-hop era, on the generations from the step to recovery, a
   run that does not recover counting as the era's twelve (what a birth
   costs);
5. L6 against L4, three-hop era (does more depth than the task needs help?).

The fourth test was first planned on last-3 accuracy (commit 4b3604d). Its
measure was changed after M's pilot and before any run of the study: in the
pilot both arms end the era at 1.00, where no cost can show, while the
hypothesis names a later recovery. The new measure was thus chosen knowing the
pilot's 5 to 8 generations against L4's 3 to 6 (L4's runs are evolve-3's and
were known in full); the pilot's seeds are not the study's. Last-3 accuracy of
M and L4 is still reported.

### Descriptive, no test

Recovery counts and last-3 accuracy of every arm at each step, with Fisher
p-values of the counts against C and against L4 for orientation only;
generations from a step to recovery; the
ladder of depths 1 to 6; for the brains that grow, the layers they have at the
end of each era, the generation after which each layer was added, and the first
generation of the two-hop era lived with four layers; G1 and G4 against G, to
show how much the choice of patience matters; for the lineages, setbacks (a
life ending 0.2 or more below the one before it, within an era) and, for Ma,
the depth it ends with; brain lives per run, plain and weighted by layers; and
a check that G's accuracies are those of evolve-3's L2, generation for
generation, until its first layer is added (by the code the two are the same
brain until then).

### Power

C's last-3 accuracy at two hops has mean 0.44 and standard deviation 0.31. With
20 runs per arm, the primary test detects a shift of 0.2 with probability about
0.46, 0.3 with about 0.79, and 0.4 with about 0.96 (the survival study's
method: 20 runs per arm drawn with replacement from C's values, the shift added
to one arm and clipped to [0, 1], two-sided permutation test with 2,000 splits,
1,000 trials per shift). A single brain's accuracies are likely to be more
two-valued than C's, which this simulation does not model. If G's runs are
what its pilot suggests, each ending the era either at 1.00 or near 0.22, the
test is coarser still: against C as it is, p falls below 0.05 only if at most
1 or at least 12 of G's 20 runs solve two hops (1 run: p about 0.03; 2: 0.11;
11: 0.08; 12: 0.03). `python3 docs/make_single_brain.py --power` prints all of
these numbers from C's archived runs. No seeds will be added to this test
after the fact.

### Deviations

Anything this plan does not cover will be decided after the data and reported
as a deviation, with the reason.

## Procedure

`python3 docs/run_single_brain.py --backup` runs the 180 new runs four at a
time (the machine has four cores), queued by seed so that every arm advances
together: about eleven core-hours, three hours in all. The script refuses to
start unless this plan, the analysis script, itself and the two programs are
committed as they stand, and every run's settings file records the commit.
Each run has its own directory (`--out`); when it exits 0 its settings and
logs are copied to `data/single_brain/`, the generation log last, so that a
run whose generation log is there is a run kept whole. While the runs go, only
exit statuses are read; a run that exits with an error is rerun with the same
seed, up to three times. A run that fails three times stops the study: the
batch ends without its mark, nothing is analysed, and what is done about it is
reported as a deviation. Finished logs are committed as a backup without being
opened, and the commits are pushed at least every fifteen minutes. If the
machine is reclaimed, the script is started again: runs already kept and
pushed are skipped and the others start from scratch with the same seed. The analysis script runs once, after all 180 runs are kept.
Before it computes anything it checks every one of them (its three files, its
arm's settings, committed code, the same two programs for all) and stops if a
check fails.

### What the review changed

Before the first run the plan and the scripts were reviewed independently.
What that led to is in a second commit, also made before any run:

- the fourth secondary test is on generations to recovery, not on last-3
  accuracy (above);
- a run is kept generation log last, kept runs are checked before the
  analysis, and a run that fails three times stops the study;
- the power of the primary test against a two-valued arm is stated, and the
  analysis script prints the power numbers (`--power`);
- said in full: what a birth does in M and Ma; that `--arch-mu` does nothing
  for a brain that is never mutated; how the two counts from evolve-3's logs
  were made, with the script that makes them (the first commit gave the
  second as "91% to 94%"); what the pilots' settings files record; that
  setbacks are counted within an era; and the check of G against L2.

The hypotheses, the arms, the seeds, the primary test and the other four
secondary tests are as they were.

## Limits known in advance

- The primary test sees only large effects (above).
- C, L2 and L4 were run in an earlier batch with earlier code; the tests and
  the anchor say that code path has not changed, but the runs were not redone.
- One brain is compared with a population at an eleventh of its brain lives. An
  equal budget, eleven brains or 330 lives, is not tried.
- The rule by which a brain grows has three constants chosen by hand. One other
  patience each way is run; the margin and the threshold are not varied. It
  grows depth only, never width, and never shrinks.
- A single brain differs from a brain of the population in more than mutation:
  it is never culled or starved, never hunts or is hunted, and its memory is
  never replaced by a hunt. M adds a birth's mutation to L4, all of it
  (Design), and nothing else: it does not make L4 a member of a population,
  and it does not say which part of a birth costs what.
- In M and Ma the energy genes and the habitat mutate as in the population but
  do nothing: a single lineage ignores the energy floor.
- If the brain that grows fails at two hops as it did in the pilot, the study
  will not say why. Getting four layers late, getting them as identity layers
  on a brain that has already trained shallow, and the choice of rule are not
  separated: no arm grows on a fixed schedule, and none is born deep and then
  grows. G1 and G4 vary only the patience.
- The world deepens on a clock set by hand; one task family; thirty
  generations.

## Results

Added after the runs. Everything above this heading is the plan as it was
committed before the first run (commit 3d9c50c), unchanged.

### How the runs went

- The batch started from commit 3d9c50c at 21:43 UTC on 13 November 2026 and
  ended at 00:55 UTC on 14 November. No run exited with an error, so none was
  run again for one. The kept runs took 12.5 core-hours.
- The machine restarted once, at 23:44 UTC, with 111 runs kept. Its disk
  survived. The four runs going at that moment (`grow`, `grow1`, `grow4` and
  `train6`, seed 19) were lost with it. The script was started again at 23:46
  and ran the 69 runs still to do, those four from scratch with the same
  seed. Nine of the 111 had been committed but not yet pushed. Before the
  script was started again, the 333 files kept by then were compared with the
  files in their run folders, byte for byte, their lines were counted, the
  settings files were parsed to see that they were whole, and the nine were
  pushed; none of the 111 was run again (Deviations).
- Until the analysis only exit statuses were read. Besides the check at the
  restart, three were made before the analysis that the plan does not name;
  none of them reads a result. Each of the 540 kept files was compared, byte
  for byte, with the file in its run folder. Every log was counted: 30 lines
  each. And the analysis script was tried once, from its first line to its
  figure, on a made-up data set (the pilot's logs copied under the study's
  names, in a scratch folder).
- The analysis script, unchanged since commit 3d9c50c, ran once, at 00:57 UTC
  on 14 November, on commit 5ed162e (the last backup). What it printed is in
  `tests/expected/make_single_brain.txt`. Its random splits are seeded, so it
  prints the same every time; the test suite now runs it and compares. The
  write-up below was then checked by an independent reviewer, who recomputed
  its numbers from the logs and found none that differed; several sentences
  were made more careful after that review.
- The settings files name 173 different commits, because the backups were
  committed while the batch ran: each is commit 3d9c50c or a backup made after
  it. The two programs are the same in all 180 runs (`pill.py` 29be97d5,
  `world_net.py` 2241a91e, as git hashes them).

### The numbers

<p align="center"><img src="img/single_brain.png" width="620" alt="Mean accuracy on each era's task per generation for the evolving population, one brain born with three layers, one born with four, the brain that grows and the mutated lineage; below it, the mean number of layers of the three brains that grow; twenty seeds each"></p>

| arm | recovered: two hops | recovered: three hops | last-3 accuracy: two hops | three hops |
|---|---|---|---|---|
| C, the evolving population (evolve-3) | 6 of 20 | 7 of 20 | 0.44 | 0.49 |
| L1, one brain, 1 layer | 0 of 20 | 0 of 20 | 0.18 | 0.19 |
| L2, one brain, 2 layers (evolve-3) | 0 of 20 | 0 of 20 | 0.19 | 0.19 |
| L3, one brain, 3 layers | 4 of 20 | 0 of 20 | 0.45 | 0.28 |
| L4, one brain, 4 layers (evolve-3) | 20 of 20 | 9 of 20 | 1.00 | 0.77 |
| L5, one brain, 5 layers | 20 of 20 | 19 of 20 | 1.00 | 0.98 |
| L6, one brain, 6 layers | 20 of 20 | 20 of 20 | 1.00 | 1.00 |
| G, one brain that grows, patience 2 | 8 of 20 | 3 of 20 | 0.46 | 0.48 |
| G1, patience 1 | 6 of 20 | 2 of 20 | 0.46 | 0.41 |
| G4, patience 4 | 3 of 20 | 2 of 20 | 0.29 | 0.36 |
| M, one lineage, 4 layers, mutated at birth | 20 of 20 | 7 of 20 | 1.00 | 0.63 |
| Ma, the same with the architecture mutated too | 14 of 20 | 6 of 20 | 0.68 | 0.48 |

A single brain lives 30 lives in a run, the population 330 on average.
Weighted by layers that is 940 for the population, 120 for L4, 140 for G, 153
for G1, 112 for G4 and 127 for Ma.

### Primary test

**G against C, last-3 accuracy in the two-hop era: 0.457 against 0.442,
two-sided permutation p = 0.88.** The test does not separate the brain that
grows from the population. Of the three outcomes the plan named, this is the
third: twenty seeds do not separate the two. The recovery counts beside it are
8 of 20 against 6 of 20.

This is not a finding that the two do equally well. The plan's power figures
say what the test could have seen: a difference of 0.3 with probability about
0.79, one of 0.2 with about 0.46. The plan also said what the test could see
if G's runs ended the era either solved or near 0.22: p below 0.05 only with
at most 1 or at least 12 of them solved. That is not how they ended. The
eight recoveries came late, at least half of them in the era's last two
generations (a median of 10 generations after the step), and a run that
recovers that late has a last-3 accuracy below 1.00. The sentence about 1 and
12 therefore does not apply as it stands.

### Secondary tests

Two-sided permutation tests; the last column is the p-value after Holm's
correction over the five. Three survive it.

| | result | p | Holm |
|---|---|---|---|
| 1. G against C, three hops, last-3 accuracy | 0.478 against 0.488 | 0.92 | 0.92 |
| 2. G against L4, two hops, last-3 accuracy | 0.457 against 1.000 | 0.00001 | 0.00005 |
| 3. L3 against L4, two hops, last-3 accuracy | 0.453 against 1.000 | 0.00001 | 0.00005 |
| 4. M against L4, two hops, generations from the step to recovery | 4.90 against 4.35 | 0.17 | 0.34 |
| 5. L6 against L4, three hops, last-3 accuracy | 1.000 against 0.765 | 0.00006 | 0.00018 |

0.00001 is the smallest p the test can give: none of its 100,000 random
splits was as far apart as the data.

1. At three hops, too, the test does not separate the brain that grows from
   the population (recovery: 3 of 20 against 7 of 20).
2. Growing does worse than being told. Last-3 accuracy at two hops is 0.46
   for the brain that grows and 1.00 for the brain born with four layers.
3. Three layers, the smallest depth that can solve two hops, are seldom enough
   within an era: 4 of 20 runs recover.
4. No cost of a birth is detected at two hops. The mutated lineage recovers in
   all 20 runs, as the brain left alone does, 4.9 generations after the step
   on average against 4.35.
5. More depth than four layers helps at three hops: six layers recover in 20
   of 20 runs, four in 9 of 20.

### Descriptive, as planned (no test)

Fisher's p is given for orientation only.

- **The ladder of depths.** One and two layers never recover. Three recover
  from the first step in 4 of 20 runs and never from the second; four in 20
  and 9; five in 20 and 19; six in 20 and 20. Against L4 at three hops, five
  layers: Fisher p = 0.001; six: below 0.001. Born with four layers or more, a
  brain is back at 0.9 three to six generations after the step to two hops,
  with a median of 4 at each depth.
- **The brains that grow.** All of them end the one-hop era with the two
  layers they were born with. G first lives with four layers in generation 8
  in 16 of 20 runs (9 in one, 10 in three), which leaves it seven of the era's
  twelve generations, and it ends the era with 5.65 layers on average (six in
  14 runs). The eight runs that recover do so 6 to 11 generations after the
  step (median 10), where a brain born with four layers takes 3 to 6. Every G
  run has six layers by the end. Until its first layer is added, G is
  evolve-3's L2, generation for generation, in 20 of 20 runs. The commonest
  schedule: G adds a layer after generations 5, 7, 9 and 11 (11 runs), G1
  after 4, 5, 6 and 7 (15 runs), G4 after 7, 11, 19 and 23 (10 runs); every
  run's is in `tests/expected/make_single_brain.txt`.
- **Patience.** G1 has four layers from generation 6 in 17 of 20 runs (7 in
  two, 8 in one) and six layers in every run by generation 10; 6 of 20 recover
  from the step to two hops. G4 has four layers from generation 12 at the
  earliest, with three generations of the era left, and in one run not within
  the era; 3 of 20 recover. It ends the run with six layers in 16 runs and
  five in four. At three hops 2 of 20 recover under either, and 3 of 20 under
  G. Depth two generations sooner (G1 against G) did not come with more
  frequent recovery at two hops (6 against 8 of 20); depth much later (G4)
  came with rarer recovery (3 of 20). No test was planned on these.
- **The lineages.** M recovers from the step to two hops in 20 of 20 runs and
  from the step to three hops in 7 of 20, against L4's 9 (Fisher p = 0.75);
  its last-3 accuracy at three hops is 0.63 against 0.77. It has a setback in
  3 of 20 runs (0.20 a run); L4 has none. Ma recovers in 14 and 6 of 20 runs
  (against L4 at two hops, Fisher p = 0.020), has a setback in 8 runs (0.40 a
  run), and ends with one layer in two runs, three in three, four in six,
  five in three and six in six.
- **Generations from a step to recovery**, runs that recovered, median (range):

  | arm | two hops | runs | three hops | runs |
  |---|---|---|---|---|
  | C | 8.5 (4 to 11) | 6 | 9 (3 to 14) | 7 |
  | L3 | 5 (3 to 6) | 4 | | 0 |
  | L4 | 4 (3 to 6) | 20 | 1 (0 to 2) | 9 |
  | L5 | 4 (3 to 5) | 20 | 2 (0 to 7) | 19 |
  | L6 | 4 (3 to 6) | 20 | 1 (0 to 4) | 20 |
  | G | 10 (6 to 11) | 8 | 9 (6 to 14) | 3 |
  | G1 | 8 (7 to 10) | 6 | 4.5 (4 to 5) | 2 |
  | G4 | 10 (10 to 10) | 3 | 10.5 (10 to 11) | 2 |
  | M | 5 (3 to 8) | 20 | 2 (1 to 8) | 7 |
  | Ma | 5 (3 to 8) | 14 | 6.5 (4 to 13) | 6 |

- **Recovery counts of G against C** (Fisher, for orientation): two hops 8
  against 6 of 20, p = 0.74; three hops 3 against 7, p = 0.27. Against L4 at
  three hops: 3 against 9, p = 0.08. The script prints these for every new arm
  (`tests/expected/make_single_brain.txt`).

### The hypotheses, and what came out

- **The brain that grows** "could do as well as the brain born with four
  layers, or run out of era". It did not do as well (secondary test 2).
  Against the population no direction was assumed, and none was found.
- **The ladder of depths.** Three layers recover rarely, five and six as four
  do at two hops: as expected. The question left open has an answer: more than
  four layers help at three hops (secondary test 5).
- **The mutated lineage.** "Mutation should cost: a later recovery, or a rarer
  one." At two hops neither is shown: recovery is as frequent, and half a
  generation later on average, which the test does not tell from chance
  (secondary test 4). At three hops the lineage recovers in 7 runs against 9
  and ends lower (0.63 against 0.77); no test was planned there.

### Deviations

None in the analysis: the script ran once, as committed, and nothing was added
to what it computes. In the procedure, three things differ from the plan's
words.

- The plan's sentence on a machine that is reclaimed speaks of runs "kept and
  pushed". Here the disk survived a restart, and nine runs that were kept and
  committed, but not yet pushed, were checked, pushed and not run again. The
  plan did not cover that case.
- The check at the restart and the three checks before the analysis ("How the
  runs went") were not in the plan.
- The backups were pushed every 15 to 17 minutes, where the plan says at
  least every fifteen: the script waits fifteen minutes after a push before
  it pushes again.

### What the results say, and what they do not

- **The brain that grows was not told apart from the population.** One brain
  that adds a layer when it stalls, never mutated, on an eleventh of the brain
  lives: its last-3 accuracy is 0.46 against the population's 0.44 at two
  hops and 0.48 against 0.49 at three. The tests could have seen only large
  differences, so "the same" is not shown, and the plan's reading for a brain
  that grows doing at least what the population does was kept for a
  significant result, which this is not.
- **Depth found is not depth given.** Both ways of not being told the depth,
  the population's and the rule's, stay far below a brain that is born with
  it (6 and 8 of 20 runs recover against 20 of 20 at two hops). Why the brain
  that grows falls short is not answered here, as the limits said. The
  descriptive numbers bear on it without settling it. G1 has four layers or
  more from generation 8 at the latest in every run, which leaves it at least
  seven generations of the two-hop era, and a brain born with four layers
  needs three to six generations from the step; yet 6 of G1's 20 runs
  recover. G1 also has six layers through the whole three-hop era in every
  run, and 2 of 20 recover where a brain born with six layers recovers in 20
  of 20. Lateness alone does not look like the whole cost. That is a reading
  of descriptive numbers, not a test, and a brain that grows also comes to
  each step with another past: its layers were added as identity layers to a
  brain already trained shallow, and it meets three hops without having
  solved two in most runs. No arm separates these.
- **The four-layer brain was not the strongest single brain.** Among depths
  one to six the deepest did best: six layers, the cap every arm shares,
  recover from both steps in every run (descriptive, apart from secondary
  test 5). A brain born with them is ahead of the population at three hops
  as well (20 against 7 of 20 runs; Fisher p below 0.001, for orientation),
  where evolve-3's brain with four layers led by less (9 against 7 runs;
  last-3 accuracy 0.77 against 0.49). Depth costs a brain nothing but
  computation in this world, so within the cap the deepest brain is the
  single brain to compare a population with. The cap was set by hand, and
  nothing deeper was run.
- **A birth's mutation, architecture apart, did not keep a lineage born with
  four layers from recovering** (20 of 20 runs at two hops; descriptive, and
  secondary test 4 detects no delay). With the architecture mutated too it
  recovers in 14 of 20. A birth changes more than weights (Design), and M adds
  it to L4 and nothing else of a population's life (Limits): what mutation
  costs a population that has to find its depth is not tested here.

### What a next study could separate

- Late against added: a brain that is given its layers by `morph()` at the
  step itself, before it has trained shallow on the new task, and a brain
  born with four layers that grows by the rule from there.
- A cost on depth: here depth cost nothing but computation and the deepest
  brain allowed did best; with a cost, the right depth is something to find.
- An equal budget: eleven brains that grow, or one that lives 330 lives,
  against one population.
