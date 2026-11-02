# evolve-3: survival that can see a better brain

evolve-2 ([EVOLVE2.md](EVOLVE2.md)) found that selection could lose its best
brains. evolve-3 finds out why, changes what survival ranks, and repeats the
comparison at twenty seeds per arm.

## Why the best brains were lost

Seed 9 of evolve-2 was rerun with every organism logged
(`net_organisms.jsonl`; the rerun reproduces the original run exactly over 25
generations). In the three-hop era, near-perfect brains appeared three times
and were lost each time. Their energy shows why:

| generation | solver's accuracy | its habitat's fertility | its energy | rank | survivors' accuracy | survivors' fertility |
|---|---|---|---|---|---|---|
| 20 | 0.99 | 0.30 | 3 | 8 of 14 | 0.36 to 0.62 | 0.85 to 1.21 |
| 23 | 1.00, 1.00 | 0.63, 0.63 | 16, 15 | 6 and 7 of 14 | 0.54 to 0.70 | 1.47 to 2.40 |

(In generation 22 a solver at 0.99 did survive, ranked third; its two children
are the generation-23 pair.) Inherited energy was small for everyone (2 to 11)
and did not decide anything. The habitat did: energy gained in a life is
points times fertility, and fertility runs from 0.30 to 2.75, so a brain on
rich ground with half the accuracy outranks a perfect brain on poor ground.

## The change

`--rank score`: survival ranks the points a brain earned this life (accuracy
and retention), with energy only breaking ties. The habitat still feeds each
brain's energy, energy is still split among its children, and a brain whose
energy falls below the cost of reproduction still starves. With the default
(`--rank energy`) the world is unchanged; seed 7 still reproduces the paper's
run exactly.

## Plan, fixed before the twenty-seed runs finished

Arms, seeds 7 to 26 (20 per arm), every other setting as in evolve-2
(30 generations, eras 3/12/15, K = 12, 800 steps per life, momentum 0.9,
architecture mutation 0.3, up to 6 layers), every organism logged:

- **evolve**: `--rank score`;
- **evolve, energy rule**: `--rank energy`, the evolve-2 rule (seeds 7 to 11
  are the evolve-2 runs, which this code reproduces);
- **drift**: survivors drawn by lottery;
- **one brain, 2 layers** and **one brain, 4 layers**.

A run *recovers* from an era change when its population's mean accuracy on the
era's task reaches 0.9 at any generation of that era.

**Primary test.** Recovery from the step to two hops, evolve against drift:
one-sided Fisher exact test on the counts of recovered runs, at the 0.05
level.

**Secondary, reported as such.**
1. The same for three hops.
2. Mean accuracy over the era's last three generations, evolve against drift,
   one-sided permutation test on the difference in means (100,000 random
   splits), for each era.
3. Recovery counts, evolve against the energy rule (does ranking by score help?).
4. Solver retention: the share of brains at 0.95 accuracy or more that survive
   to reproduce, in each arm.
5. Generations from the first solver to recovery.
6. Evolve against one brain born with four layers: recovery counts and brain
   lives spent.

The result counts against selection if evolve does not recover from the step
to two hops more often than drift.

## Results, twenty seeds per arm

<p align="center"><img src="img/evolve3.png" width="620" alt="Mean accuracy on each era's task and mean depth per generation, five arms, twenty seeds each"></p>

| arm | recovered: two hops | recovered: three hops | last 3 generations: two hops | three hops | died out |
|---|---|---|---|---|---|
| evolve (survival ranks score) | 6 of 20 | 7 of 20 | 0.44 | 0.49 | 2 |
| evolve, energy rule (evolve-2) | 8 of 20 | 3 of 20 | 0.52 | 0.43 | 2 |
| drift (random survival) | 0 of 20 | 0 of 20 | 0.28 | 0.22 | 0 |
| one brain, 2 layers | 0 of 20 | 0 of 20 | 0.19 | 0.19 | 0 |
| one brain, 4 layers | 20 of 20 | 9 of 20 | 1.00 | 0.77 | 0 |

**Primary test.** Recovery from the step to two hops, evolve against drift: 6
of 20 runs against 0 of 20, one-sided Fisher exact p = 0.010, below the 0.05
set in the plan. A recount straight from the raw logs gives the same numbers.

**Secondary tests**, as planned (not corrected for multiplicity):

1. Three hops, evolve against drift: 7 of 20 against 0 of 20, p = 0.004.
2. Accuracy over each era's last three generations, evolve against drift:
   two hops 0.44 against 0.28 (p = 0.022), three hops 0.49 against 0.22
   (p = 0.001).
3. Ranking by score against the energy rule: two hops 6 against 8 of 20
   (p = 0.84), three hops 7 against 3 of 20 (p = 0.14). The change did not
   measurably improve recovery.
4. Solver retention, as planned (the share of brains at 0.95 or more that
   survive): 0.63 under evolve, 0.61 under the energy rule, 0.71 under drift.
   The measure does not do what it was meant to. Most solver brains appear
   after a population has recovered, when most of its brains are solvers and
   only about half of any population can survive, so it mostly counts that.
   The first exploratory measure below asks the intended question.
5. Generations from the first solver to recovery: evolve recovered after 13 of
   its 16 first solvers, in 0 to 5 generations; the energy rule after 8 of 12,
   two of them taking 8 and 11 generations; drift after none of 6.
6. One brain born with four layers, against evolve: two hops 20 against 6 of
   20, three hops 9 against 7, on 30 brain lives per run against 330.

**Deviation from the plan.** Four populations died out in the three-hop era
(evolve seeds 11 and 23, energy rule seeds 22 and 26). The plan did not say how
to count them: they count as not recovered in any era they did not reach 0.9
in, and their accuracy after extinction counts as 0.

**Exploratory, outside the plan:**

- **Solvers kept while they are a minority.** In generations where some
  brains, but under half, are at 0.95 or more, evolve kept at least one solver
  in 31 of 32 and raised their share from 22% of the population to 43% of the
  survivors. The energy rule kept one in 20 of 23 and raised the share from 23%
  to 34%; drift kept one in 12 of 15 and left it at 24% to 26%, as a lottery
  should. This is the footprint of selection that the planned retention
  measure missed, and ranking by score strengthens it.
- **The energy rule against drift**: 8 of 20 against 0 of 20 at two hops
  (Fisher p = 0.002). evolve-2's comparison was right in direction and short
  of seeds.
- **Depth.** At the end of the runs, populations averaged 3.7 layers under
  evolve, 3.2 under the energy rule and 2.6 under drift (evolve against drift,
  permutation p = 0.007). With five seeds evolve-2 saw no such difference; with
  twenty, selection grows brains deeper than mutation alone does.
- **Extinction is not caused by ranking by score.** Two populations died out
  under each rule and none under drift, whose lottery ignores starvation, or
  in the single brains. In the two- and three-hop eras about a quarter of the
  brains in both evolving arms ended their lives below the cost of
  reproduction (26% to 27% under score, 21% to 22% under energy): while every
  brain is at chance, a population lives close to starvation.

## What it means

Selection on ability helps a population climb in depth, and the planned test
confirms it at twenty seeds. The help is modest: about a third of evolving
populations recover from each step, and a single brain that is simply given
the right depth recovers from the first step every time, on an eleventh of the
compute. Evolution earns its place here as search. It finds a depth nobody told
it, and at three hops, where even the right-depth brain struggles (9 of 20),
the score-ranked population comes close (7 of 20).

## Limits

- One task family, populations of twelve, thirty generations.
- One planned primary test; the six secondary tests are not corrected for
  multiplicity, and the exploratory results above are not tests of anything
  planned.
- Two survival rules were tried. Others (accuracy with energy as a floor,
  larger populations, slower eras) were not.
- The world deepens on a clock set by hand.

## Reproduce

```bash
python3 docs/make_evolve3.py      # every number above, and the figure, from data/evolve3/
```

Each run in [data/evolve3/](../data/evolve3/) has its settings in
`<arm>-s<seed>.config.json`. To rerun one, for example evolve seed 7:

```bash
python3 world_net.py --gens 30 --K 12 --steps 800 --seed 7 --eras 3,12,15 \
  --momentum 0.9 --arch-mu 0.3 --max-layers 6 --rank score
```

Drift adds `--control drift` (and no `--rank`), the single brains
`--control train --layers 2` or `--layers 4`, the energy rule `--rank energy`.
Run each in its own folder.
