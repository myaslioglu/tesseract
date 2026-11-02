<p align="center">
  <img src="docs/img/colony.gif" width="640" alt="Eighty generations of self-replicating programs drifting along the boundary of the Mandelbrot set; early generations teal, late ones gold">
</p>

<h1 align="center">Tesseract</h1>

<p align="center"><b>Self-replicating code organisms that evolve their own attention layers.</b></p>

<p align="center">
  <a href="https://doi.org/10.5281/zenodo.23831806"><img src="https://zenodo.org/badge/DOI/10.5281/zenodo.23831806.svg" alt="DOI 10.5281/zenodo.23831806, all versions"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="MIT license"></a>
  <img src="https://img.shields.io/badge/python-3.10%2B-blue.svg" alt="Python 3.10+">
  <a href="paper/tesseract.pdf"><img src="https://img.shields.io/badge/paper-PDF-b31b1b.svg" alt="Paper (PDF)"></a>
  <a href="CITATION.cff"><img src="https://img.shields.io/badge/cite-CITATION.cff-green.svg" alt="How to cite"></a>
</p>

Every organism here is a file. It reads its own source, decodes the genome
written inside it, earns energy on the edge of the Mandelbrot set and, if it
can afford to, writes a mutated copy of itself to disk. In the neural world
that genome is a small transformer: its weights, its architecture and a memory
of what it has seen; there the world writes each child. A child starts from
what its parent learned, and a mutation can give it a new attention layer
without erasing anything.

The name comes from the four-dimensional cube: a system whose shape changes
along an axis you cannot see from the inside.

This version puts the organisms in a world that deepens. Every few
generations it asks for one more hop of reasoning, and a brain of the old
depth stays at chance. Populations under selection recovered more often than
populations under random survival (6 of 20 runs against none at the first
step, p = 0.010), and those that recovered had grown deeper; a single brain
born with the right depth still did better.

> **Not malware.** Organisms live in one directory, rewrite nothing but their
> own genome line, have no network access, and run under a 6 s timeout and a
> 512 MB memory cap. See [Containment](#containment). This is artificial-life
> research in the line of Tierra and Avida.

> **Versions.** This page describes the current code, version 2.0.0, archived
> at Zenodo as [10.5281/zenodo.23887768](https://doi.org/10.5281/zenodo.23887768).
> The version behind the [paper](paper/tesseract.pdf), 1.0.0, is archived at
> Zenodo as [10.5281/zenodo.23831807](https://doi.org/10.5281/zenodo.23831807)
> (tag [`v1.0.0`](https://github.com/myaslioglu/tesseract-alife/tree/v1.0.0))
> and kept on the branch
> [`archive/v1-paper`](https://github.com/myaslioglu/tesseract-alife/tree/archive/v1-paper).
> Its findings are [below](#version-100-the-paper). This code's default
> settings are still the paper's world: seed 7 reproduces the paper's run
> exactly.

## A world that deepens

<p align="center"><img src="docs/img/evolve2_s8.png" width="560" alt="One of the evolving runs over 30 generations: accuracy at each depth the world asks for, and the share of brains with each number of layers"></p>

Here the world asks for one more hop of reasoning every few generations: find
the node after the query, then the node after that, then the one after that.
In this setting two hops needed three attention layers and three hops needed
four, so a brain of the old depth stays at chance.

In the run above (the best of the first five), the population had drifted to
three-layer brains when the world asked for two hops, and eight of ten of them
cracked it in the same generation; when the world asked for three hops, it did
it again with four.

### Twenty seeds per arm

<p align="center"><img src="docs/img/evolve3.png" width="620" alt="Mean accuracy on each era's task and mean depth per generation, five arms, twenty seeds each; populations that died out leave the depth average"></p>

Seeds 7 to 26, thirty generations (three of one hop, twelve of two, fifteen of
three), populations of twelve. A run *recovers* from a step when its
population's mean accuracy on the new task reaches 0.9 within the era.

| arm | recovered: two hops | recovered: three hops | died out |
|---|---|---|---|
| evolve, survival ranks score | 6 of 20 | 7 of 20 | 2 |
| evolve, survival ranks energy (the paper's rule) | 8 of 20 | 3 of 20 | 2 |
| random survival (drift) | 0 of 20 | 0 of 20 | 0 |
| one brain, 2 layers | 0 of 20 | 0 of 20 | 0 |
| one brain, 4 layers | 20 of 20 | 9 of 20 | 0 |

The planned primary test:

- **Selection helps.** Evolving populations recovered from the step to two
  hops in 6 of 20 runs, random survival in none (one-sided Fisher p = 0.010).
  A planned secondary test: from the step to three hops, 7 of 20 against none
  (p = 0.017 after Holm's correction).

Outside the plan, described rather than tested:

- **What selection does at the first step is spread solvers.** Random
  survival found a solving brain in 6 runs and spread it in none.
- **Brains grow deep where depth pays off.** Populations that recovered ended
  at 4.7 layers; those that never did were not clearly deeper than random
  survival's 2.6.
- **It is modest.** A single brain born with the right depth recovered from
  the step to two hops in every run, on an eleventh of the brain lives (an
  eighth weighted by layers). At three hops: 9 of 20 for that brain, 7 of 20
  for evolution ranked by score, 3 of 20 under the older energy rule.
- **Hard eras are dangerous.** 4 of 40 evolving populations died out after the
  world asked for three hops: some had settled on barren ground, others
  starved while every brain was at chance.
- **Random survival is not the same world with only survival changed:** it
  ignores starvation, its habitat decays further, and it hunts less.

Diagnosis, method, all tests and limits: [docs/EVOLVE3.md](docs/EVOLVE3.md);
the five-seed first round: [docs/EVOLVE2.md](docs/EVOLVE2.md).

## Version 1.0.0: the paper

The paper ([PDF](paper/tesseract.pdf)) reports three findings from version
1.0.0, all on the one-hop task. Its code and runs are archived at Zenodo
([10.5281/zenodo.23831807](https://doi.org/10.5281/zenodo.23831807)) and kept
on the branch
[`archive/v1-paper`](https://github.com/myaslioglu/tesseract-alife/tree/archive/v1-paper).
The third finding led to the world above.

### 1. The predator that never ate

Predators in the first version refused to eat kin, and two organisms counted
as kin if they shared any ancestor among the last 24. The whole population
grows from one root, so for 24 generations everyone was everyone's cousin and
not one hunt could happen. The refusals had been blamed on a clonal
population. With kin limited to parents and grandparents, the neural world
makes 5 to 19 hunts per run (five seeds), and an 80-generation expression
world makes 62 while the hunting gene climbs from 0.05 to 0.40.

### 2. A layer born without forgetting

Any change of shape used to wipe the brain, so every mutant raced its trained
parents from random weights and starved; a mutation from two layers to one crashed the run
outright. `pill.morph()` now grows a brain without changing one output
(|Δ logit| < 1e-15): a new block starts as the identity, new width writes
zeros. Three-layer brains appeared in two of five runs, and in one the line
lived to the end. Under selection the single one-layer brain that was born
died; under random survival one lasted to the last generation.

### 3. Selection is not yet doing the work

<p align="center"><img src="docs/img/arms.png" width="520" alt="Mean held-out accuracy per generation for the evolving population and two controls, five seeds"></p>

The full world against two controls: the same world with survivors drawn by
lottery (**drift**), and one brain trained alone with no mutation and no
selection (**train**). All three cross 0.95 held-out accuracy between
generations 4 and 6 (mean over five seeds: evolve 4.4, drift 4.6, train 4.0).
A single brain trained alone is as fast as the population. What carries the
learning down a lineage is the inherited trained weights; on this task,
selection rides along. The next experiment follows from it: a task that one
learner cannot crack alone, because it shifts, splits into niches, or needs
more compute than one lineage gets. The world that deepens is the first of
these.

## Discussion

### What the results add up to

The paper's Discussion predicted that evolution should matter where a single
learner cannot get there alone, for example when the task shifts. In a world
that deepens, a learner whose depth stays too small cannot: the single
two-layer brain stayed at chance after the first era. There selection
mattered, modestly, and a single learner given the right depth from birth
still did better.

**Inheritance learns; selection spreads.** A child starts where its parent's
training ended, so a lineage learns the way one long-trained network does. On
a task one learner can solve, that is enough: the brain trained alone was as
fast as the population (finding 3). When the world outgrows the brain,
selection starts to count, and its clearest effect is to spread a rare
solver. At two hops, random survival produced a solving brain in 6 runs and a
recovered population in none; of the runs that produced one, 6 of 8 recovered
under ranking by score and 8 of 10 under the energy rule. At three hops
selection also found solvers more often: in 8 runs under ranking by score and
6 under the energy rule, against none.

**Knowing the depth beats evolving it.** A single brain born with four layers
recovered from the step to two hops in all 20 runs, on an eleventh of the
brain lives; at three hops its lead shrank (9 against 7 of 20 for ranking by
score). What a population offers instead is that nobody has to choose the
depth. Populations that recovered under ranking by score ended at 4.7 layers
on average; those that never recovered ended at 3.2, not clearly deeper than
random survival's 2.6 (p = 0.13). Whether a population beats a single brain
that grows a layer whenever it stalls is open; no such arm has been run.

**What survival ranks is what gets selected.** Under the energy rule, survival
ranked energy, which grows with a brain's points times the fertility of its
ground. In the rerun of evolve-2's seed 9 that evolve-3 diagnosed, a brain at
0.99 accuracy on barren ground starved, which no ranking would have
prevented, and two perfect brains on poor ground were outranked by brains at
0.54 to 0.70 on rich ground. Alchian (1950, p. 214) made the point with plants
and animals, as a model for firms: survivors "may appear to be those having
adapted themselves to the environment, whereas the truth may well be that the
environment has adopted them." Ranking by score changed how solvers were
lost. Counting the solver brains lost while solvers were a minority, over all
generations, 17 of 20 had been outranked under the energy rule (its 15 seeds
with organism logs) and 3 of 12 under ranking by score, where the other 9
starved below the energy floor. Recovery did not differ significantly between
the rules (score against energy: 6 against 8 of 20 at two hops, 7 against 3
at three; p = 0.84 and 0.14).

**The floor that selects also kills.** Under selection a brain below the
energy floor (5 units) leaves no children, and that is how populations die: 4
of 40 evolving populations died out after the world asked for three hops,
none under random survival, which ignores the floor. A sudden harder world is
the setting of evolutionary rescue (Gomulkiewicz and Holt 1995): a population
must adapt before it starves. At three hops, 10 of the 40 recovered, 4 died
out and 26 lived on without recovering.

**Old depths are lost.** Once the world stopped asking for a depth, accuracy
on it fell. In the first round it fell to 0.00 to 0.06 in both runs that
solved a new depth, whose brains answer at the current depth whatever the
marker asks, and one-hop accuracy fell as low (0.01 to 0.02) in three runs
that never solved one; the single two-layer brain ended at 0.17 to 0.24.
Survival barely rewards a skill the world no longer asks for, and a replay
memory of 32 examples turns over within a few generations. A design probe
found no easy cure: with one- and two-hop questions mixed in every batch, a
single three-layer brain trained from scratch stayed near chance on two hops
for 8,000 steps (two seeds); the world itself was never run that way. These
populations did not escape catastrophic interference (McCloskey and Cohen
1989).

**Lessons that travel.** Two from the paper, two from the deepening world:

1. A kin-recognition window longer than the population's coalescence time
   makes everyone kin.
2. An architecture search that reinitialises its mutants measures the cost of
   forgetting, not the value of the architecture.
3. When survival ranks resources earned, a better brain on poorer ground can
   lose.
4. A control that differs in more than one way measures the bundle: random
   survival here also skipped starvation, let its habitat decay further
   (mean fertility 0.40 at the end, against 0.83 under ranking by score) and
   hunted less.

### What these organisms could be used for

**A laboratory for evolving learners.** Does selection add anything to
gradient descent, and when? What should survival rank? Does copying a whole
brain, as a hunt does, spread solutions? Here such questions can be asked with
every organism logged (parent, energy, accuracy at each depth) and a
thirty-generation world running in about 40 minutes on one core. The survival
rule, kin rule, foreignness threshold, architecture mutation, era schedule and
both controls are command-line switches. Baldwinian inheritance, where a child
gets the weights its parent was born with and not those it learned (Hinton and
Nowlan 1987), and a world without hunting are small changes to `world_net.py`.

**Capacity on demand.** `pill.morph()` adds a layer or width to a trained
brain without changing one output, as Net2Net does for wider and deeper
networks (Chen et al. 2016). A learner whose task gets harder in steps, such
as longer chains of lookup, can grow without starting over, and selection
decides which grown brains stay. Two cautions from the data: a brain given
the right depth from the start did better, and growing did not protect old
skills.

**A market in miniature.** Alchian (1950, p. 220): "The economic counterparts
of genetic heredity, mutations, and natural selection are imitation,
innovation, and positive profits." Tesseract has rough counterparts of all
three: a hunt copies a rival's whole brain and takes a share of its energy, a
mutation can add a layer, and an organism needs a minimum of energy to leave
heirs. Income grows with ability and with the richness of one's ground,
upkeep with the square of metabolic efficiency. Questions from evolutionary
economics and organisational ecology (Nelson and Winter 1982; Hannan and
Freeman 1977) can be asked here: what changes when survival ranks wealth
instead of performance, when a resource floor removes capable newcomers, how
fast imitation spreads a capability. The mapping is an analogy, not a
calibrated model of firms.

**Teaching.** The five programs are about 2,000 lines of Python that need only
NumPy and Pillow (the analysis scripts add Matplotlib), and the spore needs
neither. Every organism is a file a student can open. A course can show
backpropagation written by hand and checked against finite differences, why
induction needs a second attention layer, drift against selection, and why a
kin rule longer than the coalescence time makes everyone kin. A methods course
can take evolve-3 as a planned experiment with its flaws in view: the plan was
committed 34 minutes after the control runs started, and says so; the rule
for extinct populations is declared as a deviation; Holm's correction leaves
two of the five secondary tests; and five seeds could not tell 2 recoveries
from 0 (p = 0.22), where twenty seeds of the same rule gave 8 against 0
(p = 0.002, outside the plan). Nosek et al. (2018) make the general case for
planning first.

**Self-replication in full view.** Autonomous replication is among the
capabilities that evaluations of large language-model agents measure as a
risk (Kinniment et al. 2023). The spore is a self-replicating learner in the
literal sense: one file that trains the network it carries and writes mutated
copies of itself. The expression-world organisms copy themselves too; in the
neural world, the world writes each child. Nothing here is autonomous: an
organism does nothing until the world, or a person, runs it; it writes only
its own genome and its children's files; and no organism's code opens a
network connection ([Containment](#containment)). On this scale one can watch
what happens once learners replicate: which variants spread, and what
resource limits, kin rules and selection do to that. Brains of width 32 in
populations of 12 say nothing about large models.

### Next

- To take "selection" apart: a lottery that respects the energy floor, and a
  world without hunting.
- To separate selection from search: a single brain that grows a layer with
  `morph()` whenever it stalls, and a population of random fixed depths with
  no selection.
- Baldwin against Lamarck: children that start from their parent's birth
  weights.
- Keeping old skills: in a probe, mixing depths stalled a single brain, and in
  the world one depth at a time erased the last; old questions at a low rate,
  or niches that keep asking them, are untested.
- A world that responds to the population: eras that begin when the
  population has mastered the current depth, or tasks that evolve with it as
  in POET (Wang et al. 2019), in place of a clock set by hand.
- Larger populations and slower eras, which give selection more to choose
  from.

### References

- Alchian, A. A. (1950). Uncertainty, evolution, and economic theory.
  *Journal of Political Economy*, 58(3), 211–221.
- Chen, T., Goodfellow, I., and Shlens, J. (2016). Net2Net: accelerating
  learning via knowledge transfer. *ICLR 2016*.
- Gomulkiewicz, R., and Holt, R. D. (1995). When does evolution by natural
  selection prevent extinction? *Evolution*, 49(1), 201–207.
- Hannan, M. T., and Freeman, J. (1977). The population ecology of
  organizations. *American Journal of Sociology*, 82(5), 929–964.
- Hinton, G. E., and Nowlan, S. J. (1987). How learning can guide evolution.
  *Complex Systems*, 1(3), 495–502.
- Kinniment, M., et al. (2023). Evaluating language-model agents on realistic
  autonomous tasks. arXiv:2312.11671.
- McCloskey, M., and Cohen, N. J. (1989). Catastrophic interference in
  connectionist networks: the sequential learning problem. *Psychology of
  Learning and Motivation*, 24, 109–165.
- Nelson, R. R., and Winter, S. G. (1982). *An Evolutionary Theory of Economic
  Change*. Belknap Press of Harvard University Press.
- Nosek, B. A., Ebersole, C. R., DeHaven, A. C., and Mellor, D. T. (2018). The
  preregistration revolution. *PNAS*, 115(11), 2600–2606.
- Wang, R., Lehman, J., Clune, J., and Stanley, K. O. (2019). Paired
  open-ended trailblazer (POET): endlessly generating increasingly complex and
  diverse learning environments and their solutions. arXiv:1901.01753.

## Run it

```bash
git clone https://github.com/myaslioglu/tesseract-alife && cd tesseract-alife
python3 spore.py --selftest                         # no dependencies: gradients, learning, a child
pip install numpy pillow
python3 world_net.py --gens 30 --eras 3,12,15 --momentum 0.9 --arch-mu 0.3 --max-layers 6 --rank score
                                                    # a world that deepens (about 40 min on one core)
python3 world_net.py --gens 12 --K 12 --steps 800   # the paper's world: evolve attention (about 6 min)
python3 world.py --gens 80 --K 60                   # evolve programs on the boundary
python3 fractal.py                                  # draw the colony into output/
```

## How it works

**Two worlds.** In the *expression world* (`world.py`) an organism is a
Python file with its genome on one line: an expression of at most 240
characters, a habitat coordinate, copy fidelity `mu`, metabolic efficiency
`eff`, `brood` size and `diet` (the chance of hunting). It evaluates its
expression on six integer lists, and to reproduce it rewrites its own genome
line with character-level mutations and writes the result as a child. The
copying happens inside the organism, not in the world that runs it.

In the *neural world* (`world_net.py`) the genome also carries `arch` (width,
MLP multiplier, layers, learning rate), float32 `weights` and a `memory` of up
to 32 examples. Each generation an organism trains 800 steps of clipped SGD on
fresh batches plus its memory, then is scored on 128 sequences it has never
seen. Children inherit the trained weights, mutated.

**The brain** (`pill.py`) is a causal transformer with hand-written
backpropagation in NumPy, checked against finite differences (4e-10).

**The tasks.** The paper's task is induction: eight distinct tokens from a
vocabulary of 12, then a repeat of one of them; predict the token that
followed it. One head has to tag each position with its predecessor and a
second has to read the tag, so depth is causal here, not decoration:

| model, 800 steps (`python3 pill.py`) | held-out accuracy |
|---|---|
| 2 layers, d = 32 | **1.00** |
| 1 layer, d = 32 | 0.14 (copy a random earlier token: 1/7) |

The world that deepens asks for k-hop induction (`pill.make_hops`). The prefix
lists the six edges of a path x0 → x1 → … → x6 as pairs in random order, a
marker token says how many hops are asked, the query is a node x_j, and the
answer is x_{j+k}. One brain from scratch, width 32, 16,000 steps
(`python3 pill.py --hops`):

| layers | 1 hop | 2 hops | 3 hops |
|---|---|---|---|
| 2 | 1.00 | 0.37 | 0.25 |
| 3 | 1.00 | 1.00 | 0.64 |
| 4 | 1.00 | 1.00 | 1.00 |
| 5 | 1.00 | 1.00 | 1.00 |

That k hops needed k + 1 layers here is a property of this width and
training budget, not a law ([docs/EVOLVE2.md](docs/EVOLVE2.md)).

**Eras.** `--eras 3,12,15` gives three generations of one hop, then twelve of
two, then fifteen of three. Each era asks only its own depth; memory still
replays old questions, marker and all. `--momentum 0.9` gives each life SGD
with momentum; the paper's learner had none.

**The habitat.** Fertility at `(cr, ci)` is the Mandelbrot escape time scaled
to [0.35, 2.75], and 0.30 inside the set, so only the boundary is rich. The
iteration cap grows by three each generation, so points that looked frozen
become coastline.

**Energy.** `gain = pts · fertility · eff^0.5`, `upkeep = 6 · eff²`. Nothing
bounds `eff`; its optimum falls out of the curve,
`eff* = (pts · fertility / 24)^(2/3)`. The `K / mean brood` organisms with the
most energy survive and split their energy among their children. Below 5
energy (the energy floor) an organism has no children. In the neural world,
`--rank score` ranks the points earned this life instead; energy then only
breaks ties, and the floor still holds. Random survival (`--control drift`)
ignores the floor.

**Growing a layer.** Architecture mutates in 2% of births by default and in
30% in the world that deepens (`--arch-mu`): ±1 layer, ±1 MLP multiplier, or a
new width, with at most 3 layers by default and 6 in the world that deepens
(`--max-layers`). `morph()` keeps the old weights. An inserted block has
`Wo = W2 = b2 = 0`, so it is the identity until it learns otherwise; new width
reads from the residual stream but writes zeros into it; `Wq` is rescaled so
attention keeps its temperature. Growth is exact. Shrinking throws weights
away.

**Predation.** A hunter pays 4 energy, takes 45% of a neighbour's energy,
adopts its expression or its whole brain, and forages at 60% that generation.
Prey must not be kin (a shared parent or grandparent, `--kin`) and must be
foreign: different code, or a relative weight distance of at least 0.10
(`--foreign`; siblings sit at 0.06, second cousins at 0.12, unrelated brains
at 1.4). Refusals are logged as `kin` or `clone`.

**The spore.** `spore.py` is the whole organism in one file with no
dependencies. Its genome (id, lineage, trained weights) sits on its own `_G`
line; `--train` rewrites that line, `--spawn` writes children that are this
same file with a mutated genome. Copy it to any machine with Python and it
lives. Its brain is small (d = 8) because pure Python is 52 times slower than
NumPy here.

```bash
cp spore.py adam.py                # --train rewrites the file it runs from
python3 adam.py --train 400
python3 adam.py --spawn 3 kids/
python3 kids/s001-*.py             # each child reports who it is and how good
```

## Containment

- organisms are written into one population directory and never leave it
- an expression must pass an AST whitelist before it runs: arithmetic,
  comparisons, booleans, conditionals, comprehensions, calls to nine
  built-ins, names, literals; no attribute access, imports or assignment
- each organism runs in a subprocess with a 6 s timeout and a 512 MB
  address-space limit, so `c*10**9` passes the whitelist, dies of
  `MemoryError` and starves (macOS ignores the memory limit; there only the
  timeout holds)
- no sockets in organism code; only the environment may fetch a corpus
- a child that mutates into nonsense dies instead of running

## Reproduce

### This version

```bash
python3 docs/make_evolve3.py      # every number and figure of evolve-3, from data/evolve3/
python3 docs/make_evolve2.py      # the five-seed first round, from data/evolve2/
```

Each run in [data/evolve3/](data/evolve3/) has its settings in
`<arm>-s<seed>.config.json`, and [data/evolve3/README.md](data/evolve3/README.md)
names the code each arm ran. To rerun one, for example the evolving arm with
seed 7:

```bash
python3 world_net.py --gens 30 --K 12 --steps 800 --seed 7 --eras 3,12,15 \
  --momentum 0.9 --arch-mu 0.3 --max-layers 6 --rank score
```

Random survival adds `--control drift` (and no `--rank`), the single brains
`--control train --layers 2` or `--layers 4`, the energy rule `--rank energy`.
Run each in its own folder.

### The paper (version 1.0.0)

```bash
for s in 7 8 9 10 11; do
  python3 world_net.py --gens 12 --K 12 --steps 800 --seed $s
  python3 world_net.py --gens 12 --K 12 --steps 800 --seed $s --control drift
  python3 world_net.py --gens 12 --K 12 --steps 800 --seed $s --control train
done
python3 world.py --gens 80 --K 60 && python3 fractal.py
```

The records of every run in the paper are in [data/neural/](data/neural/) and
[data/expression/](data/expression/), and `python3 paper/make_figure.py`
rebuilds Fig. 1 and the paper's neural-world numbers from them. Each new run
writes `net_world*.jsonl` (one record per generation) and a `net_report*.md`
table. A seed fixes every random draw in the neural world, though
floating-point differences between machines can still nudge a run. The
expression world is not seeded. The same commands run on
[`archive/v1-paper`](https://github.com/myaslioglu/tesseract-alife/tree/archive/v1-paper),
with the code exactly as the paper used it.

## Honest limits

1. **Selection does modest work.** None measurable on the one-hop task
   (finding 3). In the world that deepens, a third of evolving populations
   recovered from the step to two hops and a quarter from the step to three,
   and a brain born with the right depth did better at the first step
   ([docs/EVOLVE3.md](docs/EVOLVE3.md)).
2. **Small and few.** K = 12; five seeds for the paper, twenty per arm for
   evolve-3; one task family; the expression-world numbers come from single
   runs. Each organism is scored on 128 sequences, a standard error of about
   ±0.04.
3. **Random survival is not the same world with only survival changed.** It
   ignores the energy floor, its habitat decays further and it hunts less, so
   the comparison with it measures all three together.
4. **The world deepens on a clock set by hand**, not in response to the
   population.
5. **Retention flatters itself.** Replayed examples score high because they
   were trained on. Held-out accuracy is the number that counts.
6. **Metabolism does not track habitat** in the expression world. Theory says
   rich ground selects a heavy `eff`; the data shows no sorting. Untested
   candidates: migration erases local adaptation, or the payoff is flat near
   its optimum (at a perfect score on fertility 1.5, ±20% `eff` costs about
   0.36 energy, less than the rounding of gain and upkeep).
7. **Pure Python trades reach for size.** The spore runs anywhere, but at
   d = 8 it stays at the copy-a-random-token level (0.14 after 300 steps).

## Versions

- **`v0`** (tag): the original code. What changed since, and why, is in
  [pull request #1](https://github.com/myaslioglu/tesseract-alife/pull/1): the
  kin window, the two-to-one-layer crash, the wipe-on-mutation handicap, the
  missing memory cap, a spore that did not replicate, and a results table that
  did not reproduce from its own code.
- **`v1.0.0`** (tag and release): the version behind the paper, archived at
  Zenodo as [10.5281/zenodo.23831807](https://doi.org/10.5281/zenodo.23831807).
  The branch
  [`archive/v1-paper`](https://github.com/myaslioglu/tesseract-alife/tree/archive/v1-paper)
  keeps it as it stood when the paper went out: the same code, with the DOI
  written into the README, the paper and CITATION.cff and the name in LICENSE
  corrected.
- **`v2.0.0`** (tag and release; this page): the world that deepens, archived
  at Zenodo as [10.5281/zenodo.23887768](https://doi.org/10.5281/zenodo.23887768).
  It comes from [pull request #5](https://github.com/myaslioglu/tesseract-alife/pull/5)
  (evolve-2) and [pull request #6](https://github.com/myaslioglu/tesseract-alife/pull/6)
  (evolve-3). Every new flag defaults to the paper's world.

[docs/WORLD.md](docs/WORLD.md) has the expression world in full.

## Cite

If you use this code, please cite the software. Zenodo gives each version its
own DOI, and a concept DOI,
[10.5281/zenodo.23831806](https://doi.org/10.5281/zenodo.23831806), that
stands for every version and resolves to the newest.

- The paper's results: version 1.0.0,
  [10.5281/zenodo.23831807](https://doi.org/10.5281/zenodo.23831807).
- The world that deepens: version 2.0.0,
  [10.5281/zenodo.23887768](https://doi.org/10.5281/zenodo.23887768).

GitHub's *Cite this repository* button reads [CITATION.cff](CITATION.cff),
which names version 2.0.0.

```bibtex
@software{yaslioglu_tesseract_2026,
  author  = {Ya{\c{s}}l{\i}o{\u{g}}lu, Muhsin Murat},
  title   = {Tesseract: self-replicating code organisms that evolve their own attention layers},
  year    = {2026},
  version = {1.0.0},
  doi     = {10.5281/zenodo.23831807},
  url     = {https://github.com/myaslioglu/tesseract-alife}
}

@software{yaslioglu_tesseract_v2_2026,
  author  = {Ya{\c{s}}l{\i}o{\u{g}}lu, Muhsin Murat},
  title   = {Tesseract: self-replicating code organisms that evolve their own attention layers},
  year    = {2026},
  version = {2.0.0},
  doi     = {10.5281/zenodo.23887768},
  url     = {https://github.com/myaslioglu/tesseract-alife}
}
```

The paper is in [paper/](paper/) ([PDF](paper/tesseract.pdf)).

MIT licensed.
