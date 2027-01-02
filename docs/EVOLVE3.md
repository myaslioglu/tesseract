# evolve-3: survival that can see a better brain

evolve-2 ([EVOLVE2.md](EVOLVE2.md)) found that selection could lose its best
brains. evolve-3 finds out why, changes what survival ranks, and repeats the
comparison at twenty seeds per arm.

> Commits that are named here are those of the author's working repository,
> which is not public. The programs of this step, its records and its analysis
> are here.

## Why the best brains were lost

Seed 9 of evolve-2 was rerun with every organism logged (code of commit
2d7043c; the rerun reproduces the original run exactly over the 25 generations
it covers; its logs are in [data/evolve3/diagnosis/](../data/evolve3/diagnosis/)).
In the three-hop era, near-perfect brains appeared in generations 20, 22 and
23; those of generations 20 and 23 were lost. Their energy shows why:

| generation | solver's accuracy | its habitat's fertility | its energy | rank | survivors' accuracy | survivors' fertility |
|---|---|---|---|---|---|---|
| 20 | 0.99 | 0.30 | 3 | 8 of 14 | 0.36 to 0.62 | 0.85 to 1.21 |
| 23 | 1.00, 1.00 | 0.63, 0.63 | 16, 15 | 6 and 7 of 14 | 0.54 to 0.70 | 1.47 to 2.40 |

(In generation 22 a solver at 0.99 did survive, ranked third; its two children
are the generation-23 pair.) Inherited energy was small for everyone (2 to 11)
and did not decide anything. The habitat did: energy gained in a life is
points times fertility, and fertility runs from 0.30 to 2.75, so a brain on
rich ground with half the accuracy outranks a perfect brain on poor ground.
Two different losses hide in the table, though. The generation-20 solver ended
its life with energy 3, below the cost of reproduction (5): it starved, and
would have under any ranking. Only the generation-23 pair was outranked, and
only that kind of loss can a change of ranking prevent.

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

## When the plan was committed

Written afterwards, so a reader can judge the plan for themselves. The control
runs (drift and the two single brains) were started with the code of commit 2d7043c 37 minutes before the plan was
committed (ff876c9), and the first two evolve runs (seeds 7 and 8) 49 seconds
before it. (An earlier version of this note said 34 minutes, the time since
commit 0d72f5c.) By then six of them
had finished (drift, one brain with 2 layers and one with 4, seeds 7 and 8);
their logs had not been opened. No evolve run had finished. The plan was written
knowing evolve-2's five-seed results, which the control runs with seeds 7 to 11
reproduce exactly, and the primary test is the same recovery measure evolve-2
used. Next time the plan goes in before any run starts.

## Results, twenty seeds per arm

<p align="center"><img src="img/evolve3.png" width="620" alt="Mean accuracy on each era's task and mean depth per generation, five arms, twenty seeds each; populations that died out leave the depth average"></p>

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
The threshold of 0.9 is the plan's; at 0.8 and 0.95 the result holds (p = 0.010
and 0.024), at 0.7 it does not (6 against 2, p = 0.12).

**Secondary tests**, as planned. The last column is the p-value after Holm's
correction over the five tested secondaries.

| | result | p | Holm |
|---|---|---|---|
| 1. three hops, evolve against drift | 7 of 20 against 0 of 20 | 0.004 | 0.017 |
| 2. last-3 accuracy, two hops, evolve against drift | 0.44 against 0.28 | 0.022 | 0.066 |
| 2. last-3 accuracy, three hops, evolve against drift | 0.49 against 0.22 | 0.001 | 0.007 |
| 3. recovery, two hops, score against energy rule | 6 against 8 of 20 | 0.84 | 0.84 |
| 3. recovery, three hops, score against energy rule | 7 against 3 of 20 | 0.14 | 0.27 |

4. Solver retention, as planned (the share of brains at 0.95 or more that
   survive): 0.63 under evolve, 0.61 under the energy rule, 0.71 under drift.
   The measure does not measure what it was meant to: 43% of evolve's solver
   brains, and 89% of drift's, come from the one-hop era, which every arm
   solves. The exploratory measures below ask the intended question.
5. Generations from the first solver to recovery: evolve recovered after 13 of
   its 16 first solvers, in 0 to 5 generations; the energy rule after 8 of 12,
   two of them taking 8 and 11 generations; drift after none of 6.
6. One brain born with four layers, against evolve: two hops 20 against 6 of
   20, three hops 9 against 7. It spends 30 brain lives per run against
   evolve's 330, an eleventh (an eighth when each life is weighted by its
   layers).

The analyses of organism logs for the energy rule (4, 5 and below) use its 15
new seeds; seeds 7 to 11 are the evolve-2 runs, which have no organism logs.
The current code reproduced one of those, seed 9, exactly over 25 generations;
the other four were not rerun.

**Deviation from the plan.** Four populations died out in the three-hop era.
The plan did not say how to count them: they count as not recovered in any era
they did not reach 0.9 in, and their accuracy after extinction counts as 0.

**Exploratory, outside the plan:**

- **Finding a solver, and spreading it.** At two hops a brain at 0.95 or more
  appeared in 8 evolving runs, 10 under the energy rule and 6 under drift;
  those runs went on to recover in 6, 8 and 0 cases. At two hops, then,
  selection's measurable effect is spreading solvers, not finding them. At
  three hops it is both: solvers appeared in 8, 6 and 0 runs, and 7, 3 and 0
  recovered.
- **Solvers kept while they are a minority.** In generations where some
  brains, but under half, are solvers, evolve kept at least one in 31 of 32
  and raised their share from 22% of the population to 43% of the survivors;
  under ranking by score this follows from the rule itself, so it checks that
  the rule works. The energy rule kept one in 20 of 23 (23% to 34%), drift in
  12 of 15 (24% to 26%, as a lottery should).
- **What the change of ranking changed.** Under the energy rule, 17 of the 20
  minority solvers that were lost had been outranked. Under ranking by score
  3 of 12 were; the other 9 starved below the energy floor, which no ranking
  prevents. Points are coarse, though: in 341 of 480 generations the survival
  cut fell inside a tie in points, and energy decided it.
- **The energy rule against drift**: 8 of 20 against 0 of 20 at two hops
  (p = 0.002), 3 against 0 at three hops (p = 0.12). evolve-2's comparison was
  right in direction at two hops and short of seeds.
- **Depth follows recovery.** Counting populations alive at the end (extinct
  ones left out), depth averaged 3.96 layers under evolve, 3.26 under the
  energy rule and 2.57 under drift (p = 0.002 and 0.046 against drift). But
  the runs that recovered in some era account for it: they ended at 4.72
  (evolve) and 3.92 (energy rule) layers, while runs that never recovered
  ended at 3.19 and 2.84, not clearly deeper than drift (p = 0.13 and 0.27).
  Brains grow deep where depth pays off.
- **Extinction has two faces.** Two populations died under each rule, all in
  the three-hop era. The two under the energy rule had settled entirely on
  barren ground (fertility 0.30) and died within two generations of the change
  to three hops. The two under ranking by score lived on ordinary ground
  (fertility 0.8 to 1.0) and starved while every brain was at chance. In both
  evolving arms a fifth to a quarter of brains ended their lives below the
  cost of reproduction in the two- and three-hop eras.

## What it means

Selection helps a population climb in depth, and the planned test confirms it
at twenty seeds. Its effect at the first step is to spread a solver once one
appears, which random survival never does; at the second step populations
under selection also found solvers where drift found none. The help is
modest: about a third of evolving populations recover from each step, and a
single brain that is simply given the right depth recovers from the first
step every time, on an eleventh of the brain lives. At three hops that brain
recovers in 9 of 20 runs, against 7 under ranking by score and 3 under the
energy rule (10 of 40 for the two evolving arms together).

"Selection" here is more than survival ranked by ability. Drift differs from
the evolving arms in three ways at once: its lottery ignores the energy floor (68% of its brains in the two-hop era and
90% in the three-hop era end below it, and such brains make up 69% and 90% of
its survivors), its habitat decays (mean fertility falls from 1.16 to 0.40,
against 0.83 under evolve), and it hunts less (a median of 2 hunts
per run against 12), and a hunt copies a whole brain. The comparison measures
all of that together.

## Limits

- One task family, populations of twelve, thirty generations.
- One planned primary test. Of the five tested secondaries, two survive Holm's
  correction (both at three hops); the exploratory results are descriptions,
  not tests of anything planned.
- Drift is not the same world with only survival changed (above). A lottery
  that respects the energy floor, and a world without hunting, would separate
  the parts.
- Two survival rules were tried, energy and points with the energy floor.
  Others (larger populations, slower eras, a softer floor) were not.
- The world deepens on a clock set by hand.

## Reproduce

```bash
python3 docs/make_evolve3.py      # every number above, and the figure, from data/evolve3/
```

Each run in [data/evolve3/](../data/evolve3/) has its settings in
`<arm>-s<seed>.config.json`; [data/evolve3/README.md](../data/evolve3/README.md)
names the code each arm ran. To rerun one, for example evolve seed 7:

```bash
python3 world_net.py --gens 30 --K 12 --steps 800 --seed 7 --eras 3,12,15 \
  --momentum 0.9 --arch-mu 0.3 --max-layers 6 --rank score
```

Drift adds `--control drift` (and no `--rank`), the single brains
`--control train --layers 2` or `--layers 4`, the energy rule `--rank energy`.
Give each run a folder of its own with `--out`, for example
`--out runs/evolve-s7` (added after these runs; before, each ran in a folder
with its own copy of the two programs).
