# Survival study: do the survival drives change how populations fare in a world that deepens?

This is the plan. It, the analysis script `docs/make_survival.py` and the code
the new arms run are committed before any run of the study starts. Results will
be added below the plan, unchanged above them.

## Why

evolve-3 ([EVOLVE3.md](EVOLVE3.md)) found that in a world that deepens, about a
third of evolving populations recover from each step, a tenth die out at the
step to three hops, and a single brain born with the right depth does better.
Two survival drives have since been added, each off by default
([SURVIVAL.md](SURVIVAL.md)):

- `--reserve`: a survivor can hold back part of its energy (gene `hold`) and
  persist itself, unmutated, into the next generation;
- `--frontier`: organisms start inside a region of scarce ground (fertility
  capped at 1.0); one that is accurate enough (≥ 0.80) and pays a toll can
  cross (gene `push`) to rich ground outside (fertility × 1.6).

This study asks whether either changes how populations fare in the same world.

## Hypotheses, stated before any study run

- **Reserve.** Keeping a proven brain alive could help a population through a
  hard step (the brain keeps training each life, and it is not damaged by
  mutation). It could also hurt: what is held back is taken from the children,
  who then starve more easily; and the pilot runs below suggest the reserve
  stays dormant exactly when energy collapses at a step. No direction is
  assumed.
- **Frontier.** Inside ground is poorer than in the control world, which
  should make life harder; a population that gets accurate enough can escape to
  richer ground. No direction is assumed.

## What was seen before this plan

All of these were checks of the mechanics, at settings different from the
study's. None used the study's settings with `--reserve` or `--frontier`.

- Parity checks (flags off; tiny runs, seed 7): logs identical to the code
  before the flags, in a plain world and in a world of eras.
- `--reserve`, founder `hold` forced to 0.4, plain world, 6 generations: 20
  self-renewals. Natural `hold` (founder 0), short runs at 15 and 100 SGD steps:
  `hold` rose to 0.26 with no renewal (accuracy, hence energy, stayed low).
  Plain world, 800 steps, 8 generations, seed 7: renewals began once accuracy
  passed 0.8 (10 in all).
- `--frontier`, `push` forced to 0.6 and the accuracy gate lowered to 0.05:
  crossings happen, inside fertility is capped, outside is × 1.6. Natural
  `push`, 20 steps: no crossing.
- Both flags, eras 3/5, 400 steps, 10 generations, seed 7: accuracy fell to
  about 0.2 at the step to two hops and did not recover; 2 renewals; 1
  crossing; up to 4 organisms outside, then none.
- In those runs the rise of `hold` and `push` was within what mutation alone
  produces, since both genes start at 0 and are clipped there (probability
  under no selection 0.10 to 0.40).
- Parity anchor: this code with no flag, at the study's settings, seed 7, 6
  generations, reproduces evolve-3's evolve arm exactly (every generation record
  and all 66 organism records). It reproduces published data and carries no
  information about the new arms.
- The frontier constants (`FR_CAP`, `FR_BONUS`, `FR_TOLL`, `FR_GATE`,
  `FR_TRY`) and the reserve threshold (the cost of reproduction, 5) were set in
  the specification before any run. They are not tuned here.

## Design

Every arm runs evolve-3's evolve-arm settings: `--gens 30 --K 12 --steps 800
--eras 3,12,15 --momentum 0.9 --arch-mu 0.3 --max-layers 6 --rank score`, seeds
7 to 26 (20 per arm), one BLAS thread per run.

| arm | flags | runs |
|---|---|---|
| C, control | none | evolve-3's evolve arm, reused (`data/evolve3/evolve-s*.jsonl`) |
| R | `--reserve` | new, `data/survival/reserve-s*` |
| F | `--frontier` | new, `data/survival/frontier-s*` |

C is reused because `world_net.py` and `pill.py` did not change between the
code it ran (commit 0d72f5c) and the paper state (c67035c), by `git diff`. Every
later change to `world_net.py` adds code that runs only under `--reserve` or
`--frontier`; with no flag the logs are identical, checked at each commit and by
the parity anchor above. The anchor ran with one BLAS thread, as the study does;
how many threads C's runs used was not recorded. Not run here: both flags together, and arms
that would separate the frontier's cap from its crossing.

Definitions, as in evolve-3. A run *recovers* from a step when its population's
mean accuracy on the era's task reaches 0.9 at some generation of that era.
*Last-3 accuracy* is the mean over the era's last three generations. A
population that dies out has not recovered in any era it did not reach 0.9 in,
and its accuracy after extinction counts as 0. A log that ends early counts as an extinction
only if its last generation left no survivor and no child; any other early end
is a failed run, rerun with the same seed before the analysis.

### Primary test

**R against C, last-3 accuracy in the three-hop era** (generations 27 to 29),
two-sided permutation test on the difference in means (100,000 random splits),
at the 0.05 level.

Why not extinctions: C lost 2 of 20 populations; even 0 of 20 under R would
give a two-sided Fisher p of 0.49, so a test on extinction counts could detect
no plausible effect. Last-3 accuracy counts a population that died out as 0,
so it still measures survival.

### Secondary tests

Two-sided permutation tests, Holm's correction over the three:

1. R against C, last-3 accuracy, two-hop era;
2. F against C, last-3 accuracy, three-hop era;
3. F against C, last-3 accuracy, two-hop era.

F differs from C both by the cap on inside ground and by the chance to cross;
these tests measure the two together.

### Descriptive, no test

Recovery counts at each step and extinction counts (with Fisher p-values for
orientation only); when and on what ground populations died out; brain lives
per run (renewals add brains, so R may spend more compute); the mean of `hold` and `push` over generations against what
mutation alone would produce (one lineage, no selection). That reference is
approximate and conservative: its 95% band is for one lineage, wider than for
the mean of a population, and a renewed individual skips a mutation, so under R
the gene drifts slightly less than the reference assumes. Renewals per era are
counted in the era in which the renewed individual lives (the generation after
the decision; a renewal decided in the last generation never lives), with how
often it was a solver (≥ 0.95) when it held back and how often it renewed
again. For the frontier, an organism *lived outside* in a generation if and only
if it was born outside (its parent was outside): one that crosses is logged with
its new side in the generation it crossed, but it lived that generation inside,
on capped ground. Crossers are reported separately; crossings per era, the share
living outside, and accuracy outside against inside.

### Power

C's last-3 accuracy at three hops is bimodal (mean 0.49, standard deviation
0.37). With 20 runs per arm, the primary test detects a shift of 0.1 with
probability about 0.12, 0.2 with about 0.28, and 0.3 with about 0.56
(simulation: 20 runs per arm drawn with replacement from C's values, the shift
added to one arm and clipped to [0, 1], two-sided permutation test with 2,000
splits, 1,000 trials per shift). This study can see only large effects. A result that is
not significant means no large effect was found, not that there is none. No
seeds will be added to this test after the fact.

### Deviations

Anything this plan does not cover will be decided after the data and reported
as a deviation, with the reason.

## Procedure

Four runs at a time (the machine has four cores), queued R7, F7, R8, F8, … so
both arms advance together; about 9 to 10 hours in all. Each run has its own
directory; its logs and settings are copied to `data/survival/`. While the runs go, only exit statuses are read; a run that exits with an error, or ends
early without dying out, is rerun with the same seed. Finished logs may be pushed to the
working branch as a backup without being opened. The analysis script runs once, after all 40 runs have finished. Before the first run the plan
and script were reviewed independently; the changes that review led to are in a
second commit, also made before any run.

## Limits known in advance

- Low power (above).
- C was run in an earlier batch; the code is the same and the anchor matches,
  but it was not rerun.
- F bundles a poorer inside with a chance to escape it.
- Both genes start at 0 and are clipped there, so they drift upward without
  selection; the neutral reference used to judge this is approximate.
- Organism ids have four hex digits per generation; a collision (about 0.6
  expected over the study) merges two records. It is old behaviour and the same
  in every arm.
- One task family, populations of twelve, thirty generations.
