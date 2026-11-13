# Single-brain study: how far does one brain get where a population evolves?

This is the plan. It, the analysis script `docs/make_single_brain.py`, the
script that starts the runs (`docs/run_single_brain.py`) and the code the new
arms run are committed before any run of the study starts. Results will be
added below the plan, unchanged above them.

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
  wrote this plan, before the study was thought of; what bears on it: in the
  populations' two-hop era, brains with three layers whose parent had not
  solved the task ended their own life as solvers in 26 of 1,455 lives, brains
  with four or more in 41 of 395; and 91% to 94% of a solver's children were
  still solvers at the end of their own life, against all 247 for the single
  brain born with four layers, which is never mutated.
- Pilot runs at the study's settings, on seeds outside the study's, kept in
  [data/single_brain/pilot/](../data/single_brain/pilot/):
  - one brain born with three layers, seeds 101 to 108: it recovered from the
    step to two hops in 1 of 8 runs and from the step to three hops in none;
  - the brain that grows (patience 2), seeds 101 to 104: it recovered from the
    step to two hops in none of 4 runs (last-3 accuracy 0.22) and from the step
    to three hops in 1 of 4. In every run it went on stalling, lived its first
    life with four layers in generations 8 to 10, and had the six layers of
    the cap by the end of the two-hop era;
  - the mutated lineage born with four layers (no mutation of the
    architecture), seeds 101 to 104: it recovered from the step to two hops in
    4 of 4 runs, 5 to 8 generations after the step (the same brain left alone:
    3 to 6), and from the step to three hops in none.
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

Two-sided permutation tests on last-3 accuracy, Holm's correction over the
five:

1. G against C, three-hop era;
2. G against L4, two-hop era (what growing costs against being told);
3. L3 against L4, two-hop era (is the smallest depth that can solve the task
   enough within an era?);
4. M against L4, two-hop era (what the mutation of weights costs);
5. L6 against L4, three-hop era (does more depth than the task needs help?).

### Descriptive, no test

Recovery counts of every arm at each step, with Fisher p-values against C and
against L4 for orientation only; generations from a step to recovery; the
ladder of depths 1 to 6; for the brains that grow, the layers they have at the
end of each era, the generation after which each layer was added, and the first
generation of the two-hop era lived with four layers; G1 and G4 against G, to
show how much the choice of patience matters; for the lineages, setbacks (a
life ending 0.2 or more below the one before it) and, for Ma, the depth it
ends with; brain lives per run, plain and weighted by layers.

### Power

C's last-3 accuracy at two hops has mean 0.44 and standard deviation 0.31. With
20 runs per arm, the primary test detects a shift of 0.2 with probability about
0.46, 0.3 with about 0.79, and 0.4 with about 0.96 (the survival study's
method: 20 runs per arm drawn with replacement from C's values, the shift added
to one arm and clipped to [0, 1], two-sided permutation test with 2,000 splits,
1,000 trials per shift). A single brain's accuracies are likely to be more
two-valued than C's, which this simulation does not model. No seeds will be
added to this test after the fact.

### Deviations

Anything this plan does not cover will be decided after the data and reported
as a deviation, with the reason.

## Procedure

`python3 docs/run_single_brain.py --backup` runs the 180 new runs four at a
time (the machine has four cores), queued by seed so that every arm advances
together: about eleven core-hours, three hours in all. The script refuses to
start unless this plan, the analysis script, itself and the two programs are
committed as they stand, and every run's settings file records the commit.
Each run has its own directory (`--out`); its logs and settings are copied to
`data/single_brain/`. While the runs go, only exit statuses are read; a run that
exits with an error is rerun with the same seed. Finished logs are committed
and pushed as a backup without being opened. If the machine is reclaimed, the
script is started again: runs already kept are skipped and the others start
from scratch with the same seed. The analysis script runs once, after all 180
runs have finished. Before the first run the plan and the scripts were reviewed
independently; the changes that review led to are in a second commit, also
made before any run.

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
  never replaced by a hunt. M adds mutation to L4 and nothing else; it does not
  make L4 a member of a population.
- In M and Ma the energy genes and the habitat mutate as in the population but
  do nothing: a single lineage ignores the energy floor.
- If the brain that grows fails at two hops as it did in the pilot, the study
  will not say why. Getting four layers late, getting them as identity layers
  on a brain that has already trained shallow, and the choice of rule are not
  separated: no arm grows on a fixed schedule, and none is born deep and then
  grows. G1 and G4 vary only the patience.
- The world deepens on a clock set by hand; one task family; thirty
  generations.
