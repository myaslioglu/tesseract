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

<p align="center">
  <a href="https://myaslioglu.github.io/tesseract/"><img src="docs/media/tesseract-film-preview.gif" width="640" alt="From the film: in a storm a small cube-shaped being sits down to study, and the attacks bounce off its shelter; what it found out is handed down from child to child, for ten generations"></a>
</p>

<p align="center">
  <b>New here?</b> <a href="https://myaslioglu.github.io/tesseract/">Watch the film</a> (a minute and a half, English and Türkçe)
  or read two pages with pictures: <a href="docs/media/tesseract-summary-en.pdf">English</a>, <a href="docs/media/tesseract-ozet-tr.pdf">Türkçe</a>.<br>
  Its story is one real run of evolve-6 (<a href="docs/film/">how it was made and checked</a>).
</p>

## Abstract

Tesseract is an artificial-life system in which every organism is a file that
carries its own genome: an arithmetic expression in one world, a small
transformer with its weights, architecture and replay memory in the other.
Organisms earn energy on a habitat drawn from the Mandelbrot set, reproduce
with mutation, and may prey on foreign neighbours. After the original code
(v0) the work went in five steps. **evolve-1** repaired it and reported what
the repairs showed: predation had been impossible by construction, a
function-preserving morph lets a brain grow a layer without forgetting, and on
the one-hop task a single brain trained alone learns as fast as the whole
population (version 1.0.0, the first version of the paper). **evolve-2** built a world that
deepens, asking for one more hop of reasoning every few generations, where a
brain of fixed depth stays at chance. **evolve-3** traced why selection lost
its best brains, changed what survival ranks, and tested evolution against
random survival and against single brains at twenty seeds per arm (version
2.0.0). Evolving populations recovered from the step to two hops in 6 of 20
runs, random survival in none (one-sided Fisher p = 0.010); a single brain
born with the right depth did better still. Three studies planned before
their runs followed (version 2.1.0). A single brain that adds a layer when it
stalls was not told apart from the population, and ranking a more reliable
score was not told apart from ranking the points. **evolve-4** gave the organisms an
immune system against an attacker that keeps growing: populations that pass
their countermeasure sideways as well as to their children were breached less
than populations that only inherit it (breach rate 0.515 against 0.791,
two-sided permutation p = 0.00003), though in 10 of those 20 runs a forger
poisoned the channel and the defence collapsed. **evolve-6** (version
2.2.0) turned from defence to choice: small beings in a hive choose each day
among seven works, from drives that evolved and beliefs they learn from their
days and from each other. A study planned before its runs (11 arms in 100 fresh
hives, 1100 runs) found that where instinct is wrong about what shelters, hives
that learn have 29 % more days of life in the second half of a run than the same
beings by instinct alone (p = 1e-14), and 5 % more where instinct is right
(p = 2e-5); they were not told apart, by that number, from a good rule written
by hand. What is learned is a
small table of beliefs, and the world was built so that there is something to
learn. **evolve-7** (made after version 2.2.0, not yet in a release) asks
whether such a being can find out by itself that something was done to it: harm
comes quietly, and nobody tells it. A study planned before its runs (9 arms in
200 fresh hives, 2200 runs) found that a being's own doubt tells it when to look
at itself: hives gain 9.6 % over looking as often by lot (p = 7e-32), in days of
life and in per cent of a hive that is never harmed. Putting aside all it was
given and beginning again is worth 6.8 % where beings do not know where their
beliefs come from (p = 3e-20) and 1.4 %, barely found (p = 0.045), where they do.
A rule written by hand does better than doubt, by 2.1 %. In a second study of
300 fresh hives others spoke to a being ("you have changed", "you are not like
us", "this does me good"): beside doubt of one's own that adds nothing that can
be told apart; alone it does less than doubt, by 2.2 % of a hive's days
(p = 0.001), about four fifths of what doubt brings; and where all share one lie
it costs 4.2 % of the first sixty days (p = 0.017). **evolve-8** (not yet in a
release either) asks whether a hive can live by what nobody in it has seen: a
great hunger comes back when all who lived through the last one are dead. A
study planned before its runs (8 arms in 300 fresh hives, each in two worlds,
4800 runs) found, in per cent of the days that hives which forget live over
the same time, that handing on by birth alone brings 24.8 % more (p = 6e-46),
stories from mouth to mouth 4.8 % beside it (p = 1e-9), a few storytellers
5.4 % (p = 9e-10), and a book 11.5 % more than stories (p = 1e-27). When the
world has changed the more surely a hive remembers the harder it is hit: in the
first sixty days a book costs 23.6 % against stories (p = 6e-25) and 42.9 %
against forgetting (p = 2e-37). The directions were in good part built in; the
sizes were found, for the numbers we set.

**Contents**
[1 Introduction](#1-introduction) ·
[2 The system](#2-the-system) ·
[3 Development, in order](#3-development-in-order)
([evolve-1](#31-evolve-1-repairs-and-controls),
[evolve-2](#32-evolve-2-a-world-that-deepens),
[evolve-3](#33-evolve-3-why-the-best-brains-were-lost-and-twenty-seeds),
[evolve-4](#34-evolve-4-an-immune-system-that-passes-its-countermeasure-sideways),
[evolve-5](#35-evolve-5-tesseract-gate-the-immune-system-as-a-tool),
[evolve-6](#36-evolve-6-beings-that-choose-and-learn-from-each-other-what-helps),
[evolve-7](#37-evolve-7-beings-that-know-themselves),
[evolve-8](#38-evolve-8-a-hive-that-remembers-what-nobody-alive-has-seen)) ·
[4 Discussion](#4-discussion)
([version 1](#41-version-1-what-the-repairs-showed-and-what-they-needed),
[version 2](#42-version-2-what-the-deepening-world-showed-and-what-it-needs),
[uses](#43-what-the-organisms-could-be-used-for)) ·
[5 Running and reproducing](#5-running-and-reproducing) ·
[6 Versions and citation](#6-versions-and-citation) ·
[References](#references)

## 1. Introduction

Every organism here is a file. It reads its own source, decodes the genome
written inside it, earns energy on the edge of the Mandelbrot set and, if it
can afford to, writes a mutated copy of itself to disk. In the neural world
that genome is a small transformer: its weights, its architecture and a memory
of what it has seen; there the world writes each child. A child starts from
what its parent learned, and a mutation can give it a new attention layer
without erasing anything. The setting is artificial-life research in the line
of Tierra (Ray 1991) and Avida (Ofria and Wilke 2004).

The name comes from the four-dimensional cube: a system whose shape changes
along an axis you cannot see from the inside.

> **Not malware.** Organisms live in one directory, rewrite nothing but their
> own genome line, have no network access, and run under a 6 s timeout and a
> 512 MB memory cap. See [Containment](#27-containment).

> **Versions.** This page describes the current code: version 2.2.0, archived
> at Zenodo as
> [10.5281/zenodo.25576456](https://doi.org/10.5281/zenodo.25576456), and
> evolve-7 and evolve-8 (sections 3.7 and 3.8), made after it and not yet in
> a release. The concept DOI
> [10.5281/zenodo.23831806](https://doi.org/10.5281/zenodo.23831806)
> stands for every version and resolves to the newest. The
> [paper](paper/tesseract.pdf), now in its fourth version, covers versions 1
> and 2, the three studies planned and run after them (the single-brain study,
> the ranking study and evolve-4) and evolve-6. Version 2.1.0, the three
> studies and the paper's third version, is archived at Zenodo as
> [10.5281/zenodo.25315281](https://doi.org/10.5281/zenodo.25315281).
> The older versions are kept in this repository: 2.0.1, the paper's second
> version ([`v2.0.1`](https://github.com/myaslioglu/tesseract/tree/v2.0.1)),
> with the code of 2.0.0, the world that deepens
> ([`v2.0.0`](https://github.com/myaslioglu/tesseract/tree/v2.0.0)), and
> 1.0.0, behind the paper's first version
> ([`v1.0.0`](https://github.com/myaslioglu/tesseract/tree/v1.0.0) and the branch
> [`archive/v1-paper`](https://github.com/myaslioglu/tesseract/tree/archive/v1-paper));
> their Zenodo records were withdrawn (section 6).
> This code's default settings are still version 1's world: seed 7 reproduces
> its run exactly.

How to read this page. Section 2 describes the system as it is now and marks
what each step added; the options added since version 2.0.1 are described with
the studies that use them (sections 3.4 and 4.2), and evolve-6 to evolve-8, a separate
world of their own, in sections 3.6 to 3.8. Section 3 reports the steps in the order they happened.
Section 4 discusses version 1 and version 2 separately, each with what it
showed and what it left needed; the two studies that took up what version 2
needed, the single-brain study and the ranking study, are reported there, in
section 4.2, evolve-4 with its limits in section 3.4, and evolve-6 to evolve-8 with
their results in sections 3.6 to 3.8. Section 5 gives the
commands.

## 2. The system

### 2.1 Two worlds

In the *expression world* (`world.py`) an organism is a Python file with its
genome on one line: an expression of at most 240 characters, a habitat
coordinate, copy fidelity `mu`, metabolic efficiency `eff`, `brood` size and
`diet` (the chance of hunting). It evaluates its expression on six integer
lists, and to reproduce it rewrites its own genome line with character-level
mutations and writes the result as a child. The copying happens inside the
organism, not in the world that runs it.

In the *neural world* (`world_net.py`) the genome also carries `arch` (width,
MLP multiplier, layers, learning rate), float64 `weights` and a `memory` of up
to 32 examples. Each generation an organism trains 800 steps of clipped SGD on
fresh batches plus its memory, then is scored on 128 sequences it has never
seen. Children inherit the trained weights, mutated. Here the world, not the
organism, writes each child file.

### 2.2 The brain and the tasks

The brain (`pill.py`) is a causal transformer with hand-written
backpropagation in NumPy, checked against finite differences (4e-10).

**Induction (version 1).** Version 1's task: eight distinct tokens from a
vocabulary of 12, then a repeat of one of them; predict the token that
followed it. One head has to tag each position with its predecessor and a
second has to read the tag, so depth is causal here, not decoration
(Elhage et al. 2021; Olsson et al. 2022):

| one brain, 800 steps of SGD with momentum 0.9 (`python3 pill.py`) | held-out accuracy |
|---|---|
| 2 layers, d = 32 | **1.00** |
| 1 layer, d = 32 | 0.14 (copy a random earlier token: 1/7) |

**k-hop induction (added in evolve-2).** The world that deepens uses
`pill.make_hops`. The prefix lists the six edges of a path
x0 → x1 → … → x6 as pairs in random order, a marker token says how many hops
are asked, the query is a node x_j, and the answer is x_{j+k}. Each hop is one
more lookup that depends on the one before it. One brain from scratch, width 32, 16,000 steps of SGD with momentum 0.9
(`python3 pill.py --hops`):

| layers | 1 hop | 2 hops | 3 hops |
|---|---|---|---|
| 2 | 1.00 | 0.37 | 0.25 |
| 3 | 1.00 | 1.00 | 0.64 |
| 4 | 1.00 | 1.00 | 1.00 |
| 5 | 1.00 | 1.00 | 1.00 |

That k hops needed k + 1 layers here is a property of this width and training
budget, not a law: k-hop induction can be solved at a depth that grows like
log k (Sanford et al. 2024).

**Eras and momentum (added in evolve-2).** `--eras 3,12,15` gives three
generations of one hop, then twelve of two, then fifteen of three. Each era
asks only its own depth; memory still replays old questions, marker and all.
`--momentum 0.9` gives each life SGD with momentum; the version-1 learner had none.

### 2.3 Habitat and energy

Fertility at `(cr, ci)` is the Mandelbrot escape time scaled to [0.35, 2.75],
and 0.30 inside the set, so only the boundary is rich. The iteration cap grows
by three each generation, so points that looked frozen become coastline.

`gain = pts · fertility · eff^0.5`, `upkeep = 6 · eff²`. Nothing bounds `eff`;
its optimum falls out of the curve, `eff* = (pts · fertility / 24)^(2/3)`. The
`K / mean brood` organisms with the most energy survive and split their energy
among their children. Below 5 energy (the energy floor) an organism has no
children. In the neural world, `--rank score` (added in evolve-3) ranks the
points earned this life instead; energy then only breaks ties, and the floor
still holds. Random survival (`--control drift`) ignores the floor.

### 2.4 Growing a layer

Architecture mutates in 2% of births by default and in 30% in the world that
deepens (`--arch-mu`): ±1 layer, ±1 MLP multiplier, or a new width, with at
most 3 layers by default and 6 in the world that deepens (`--max-layers`).
`pill.morph()` keeps the old weights. An inserted block has
`Wo = W2 = b2 = 0`, so it is the identity until it learns otherwise; new width
reads from the residual stream but writes zeros into it; `Wq` is rescaled so
attention keeps its temperature. Growth is exact. Shrinking throws weights
away.

### 2.5 Predation

A hunter pays 4 energy, takes 45% of a neighbour's energy, adopts its
expression or its whole brain, and forages at 60% that generation. Prey must
not be kin (a shared parent or grandparent, `--kin`) and must be foreign:
different code, or a relative weight distance of at least 0.10 (`--foreign`;
siblings sit at 0.06, second cousins at 0.12, unrelated brains at 1.4).
Refusals are logged as `kin` or `clone`.

### 2.6 The spore

`spore.py` is the whole organism in one file with no dependencies. Its genome
(id, lineage, trained weights) sits on its own `_G` line; `--train` rewrites
that line, `--spawn` writes children that are this same file with a mutated
genome. Copy it to any machine with Python and it lives. Its brain is small
(d = 8) because pure Python is 52 times slower than NumPy here.

```bash
cp spore.py adam.py                # --train rewrites the file it runs from
python3 adam.py --train 400
python3 adam.py --spawn 3 kids/
python3 kids/s001-*.py             # each child reports who it is and how good
```

### 2.7 Containment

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

## 3. Development, in order

**Table 1.** The steps, from the original code to evolve-8; evolve-5 is a
separate tool (section 3.5).

| step | what it did | pull requests | version |
|---|---|---|---|
| v0 | the original code | – | tag `v0` |
| evolve-1 | repairs, control arms, the five-seed study of the paper's first version | [#1](https://github.com/myaslioglu/tesseract/pull/1) to [#4](https://github.com/myaslioglu/tesseract/pull/4) | 1.0.0 (paper, first version) |
| evolve-2 | a world that deepens, five seeds per arm | [#5](https://github.com/myaslioglu/tesseract/pull/5) | 2.0.0 |
| evolve-3 | why selection lost its best brains, `--rank score`, twenty seeds per arm | [#6](https://github.com/myaslioglu/tesseract/pull/6) | 2.0.0 |
| evolve-4 | an immune system that passes its countermeasure sideways, twenty seeds per arm | [#21](https://github.com/myaslioglu/tesseract/pull/21) to [#27](https://github.com/myaslioglu/tesseract/pull/27) | 2.1.0 |
| evolve-6 | beings that choose among seven works, from drives that evolved and beliefs they learn; stage 1, a pilot of five rounds and a study of 11 arms in 100 hives | [#40](https://github.com/myaslioglu/tesseract/pull/40), [#41](https://github.com/myaslioglu/tesseract/pull/41) | 2.2.0 |
| evolve-7 | beings that can find out by themselves that something was done to them, and can begin again from doubt; stage 2, a pilot of five rounds and a study of 9 arms in 200 hives; and what others' words add, 12 arms in 200 hives and 6 in 100 that share a lie | [#45](https://github.com/myaslioglu/tesseract/pull/45) to [#49](https://github.com/myaslioglu/tesseract/pull/49) | after 2.2.0 |
| evolve-8 | hives that can live by what nobody in them has seen, by birth, by stories, by storytellers or by a book, and what that costs when the world has changed; stage 3, a pilot and a study of 8 arms in 300 hives, each in two worlds | [#50](https://github.com/myaslioglu/tesseract/pull/50), [#51](https://github.com/myaslioglu/tesseract/pull/51) | after 2.2.0 |

### 3.1 evolve-1: repairs and controls

The original code is kept as tag `v0`. A code review found that several of its
ideas did not work as described. evolve-1 repaired them without removing a
rule or clamping a gene ([pull request #1](https://github.com/myaslioglu/tesseract/pull/1)):

- **Predation could not fire** in either world (finding 1 below).
- **A mutation from two layers to one crashed the neural world**, about one
  birth in 300. `pill.arch_ok` now checks the exact set of tensors and their
  shapes.
- **Layer evolution was rigged.** Any change of shape reinitialised the brain.
  `pill.morph()` now reshapes it instead (finding 2).
- **Containment had a memory gap.** The whitelist accepts `c*10**9`; each
  organism now runs under a 512 MB address-space limit.
- **`spore.py` was not an organism.** Its genome now lives on the file's own
  `_G` line, and `--train` and `--spawn` rewrite and copy the file itself.
- **There were no controls.** `--control train` is one brain with no
  evolution; `--control drift` is the same world with survival by lottery;
  `--seed` enables replicates. The log now separates `top_acc` (the maximum)
  from `fittest_acc` (the highest-energy organism). The old "best" was the
  latter, which is why the old table showed best below mean.
- `fractal.py` now renders on any system, inside the repository.

The first version of the paper was built on this version (pull requests #2
to #4); the current [paper](paper/tesseract.pdf) reports the later steps too. Neural world: 12 generations, K = 12, 800 SGD steps
per life, seeds 7 to 11, three arms (evolve, drift, train). Expression world:
one 80-generation run with K = 60. It reports three findings.

**1. The predator that never ate.** Predators in the first version refused to
eat kin, and two organisms counted as kin if they shared any ancestor among
the last 24. The whole population grows from one root, so for 24 generations
everyone was everyone's cousin and not one hunt could happen; re-running the
original code gave no hunt in 34 expression-world generations or in 12
neural-world generations. The refusals had been blamed on a clonal population.
With kin limited to parents and grandparents, the neural world makes 5 to 19
hunts per run (five seeds), and an 80-generation expression world makes 62
while the hunting gene climbs from 0.05 to 0.40.

**2. A layer born without forgetting.** Any change of shape used to wipe the
brain, so every mutant raced its trained parents from random weights and
starved. `pill.morph()` now grows a brain without changing its outputs beyond rounding
(exactly for a new layer, |Δ logit| < 1e-12 for a new width): a new block starts as the identity, new width writes
zeros. Three-layer brains appeared in two of five runs, and in one the line
lived to the end. Under selection the single one-layer brain that was born
died; under random survival one lasted to the last generation.

**3. Selection is not yet doing the work.**

<p align="center"><img src="docs/img/arms.png" width="520" alt="Mean held-out accuracy per generation for the evolving population and two controls, five seeds"></p>

*Figure 1. Mean held-out accuracy per generation of the evolving population
and the two controls, seeds 7 to 11.*

The full world against two controls: the same world with survivors drawn by
lottery (**drift**), and one brain trained alone with no mutation and no
selection (**train**). All three cross 0.95 held-out accuracy between
generations 4 and 6 (mean over five seeds: evolve 4.4, drift 4.6, train 4.0).
A single brain trained alone is as fast as the population. What carries the
learning down a lineage is the inherited trained weights; on this task,
selection rides along. The next experiment follows from it: a task that one
learner cannot crack alone, because it shifts, splits into niches, or needs
more compute than one lineage gets.

### 3.2 evolve-2: a world that deepens

evolve-2 ([docs/EVOLVE2.md](docs/EVOLVE2.md)) took that next experiment: a
world that keeps changing what the brains have to be.

**The world.** The k-hop task of section 2.2, in three eras of 3, 12 and 15
generations (one, two and three hops), with momentum and architecture
mutation at 30% (section 2.4). Each era asks only its own depth: with one- and
two-hop questions mixed in every batch, a three-layer brain stays near chance
on two hops for 8,000 steps (`python3 docs/probes_evolve2.py mix`). With version 1's plain SGD one hop took four generations; with momentum it takes one or
none.

<p align="center"><img src="docs/img/evolve2_s8.png" width="560" alt="One of the evolving runs over 30 generations: accuracy at each depth the world asks for, and the share of brains with each number of layers"></p>

*Figure 2. One evolving run (seed 8, the best of five): accuracy at each depth
the world asks for, and the share of brains with each number of layers. The
population had drifted to three-layer brains when the world asked for two
hops, and its mean accuracy jumped to 0.84 in a single generation; when the world
asked for three hops, it did it again with four layers.*

**Design.** Four arms, five seeds each (7 to 11), K = 12, 800 steps per life:
*evolve* (the full world), *drift* (survivors drawn by lottery), and *one
brain* with 2 layers or with 4 layers (no mutation, no selection). A run
*recovers* from a step when its population's mean accuracy on the new task
reaches 0.9 within the era.

**Table 2.** Runs that recovered, of five.

| arm | two hops | three hops |
|---|---|---|
| evolve | 2 | 1 |
| drift | 0 | 0 |
| one brain, 2 layers | 0 | 0 |
| one brain, 4 layers | 5 | 1 |

What the runs showed:

1. **The world outgrows a fixed brain.** The two-layer brain stayed at chance
   for all 27 generations after the first era.
2. **Depth grows with or without selection.** Layer mutation is a random walk
   that spreads depth out; under drift the mean depth ended at 3.7, against
   3.4 under selection. A rising layer count is not, by itself, a sign of
   adaptation.
3. **Evolving populations recovered more often than drifting ones, not
   significantly at five seeds** (2 of 5 against 0 of 5, Fisher p = 0.22).
4. **The jumps were simultaneous, not a sweep from one winner.** In seed 8 no
   brain had solved two hops in generation 7 (best 0.29); in generation 8 the
   mean was 0.84 over ten brains, so at least eight had if the rest stayed at
   0.29 or below, all children of five parents that had not.
5. **Selection can lose its best brains.** In seed 9, brains at 0.99 or 1.00
   appeared in the three-hop era in generations 20, 22 and 23, and those of
   generations 20 and 23 were lost.
6. **Brains lose the depths no longer asked.** In the runs that solved a new
   depth, accuracy on the old depths fell to 0.00 to 0.06.
7. **Evolution did not beat knowing the answer.** A single brain born with
   four layers solved two hops in all five runs, in three to five generations,
   on an eleventh of the population's brain lives (30 against 334 per run).

Two questions remained: why were the best brains lost, and could five seeds
separate selection from chance? Drift also differs from evolve in more than
survival (it skips the starvation rule and hunts less), so the comparison is a
bundle. These are the questions evolve-3 took up.

### 3.3 evolve-3: why the best brains were lost, and twenty seeds

evolve-3 ([docs/EVOLVE3.md](docs/EVOLVE3.md)) has three parts: a diagnosis, a
change, and a planned test at twenty seeds.

**Diagnosis.** Seed 9 of evolve-2 was rerun with every organism logged; the
rerun reproduces the original run exactly over the 25 generations it covers.
The solver of generation 20 (0.99) lived on barren ground (fertility 0.30) and
ended its life with energy 3, below the cost of reproduction (5): it starved,
and would have under any ranking. The pair of generation 23 (1.00 and 1.00)
lived on poorer ground than the survivors and ranked 6th and 7th of 14 by
energy; the survivors were brains at 0.54 to 0.70 on ground with fertility 1.47
to 2.40. Energy gained in a life is points times fertility, so a brain on rich
ground with half the accuracy outranks a perfect brain on poor ground.

**Change.** `--rank score`: survival ranks the points a brain earned this
life, with energy only breaking ties. The habitat still feeds each brain's
energy, and a brain whose energy falls below the cost of reproduction still
starves. With the default (`--rank energy`) the world is unchanged.

**Plan.** Fixed before the twenty-seed runs finished. Arms, seeds 7 to 26 (20
per arm), every other setting as in evolve-2, every organism logged:
*evolve* (`--rank score`), *evolve with the energy rule* (`--rank energy`,
the evolve-2 rule), *drift*, *one brain with 2 layers* and *one brain with 4
layers*. The primary test: recovery from the step to two hops, evolve against
drift, one-sided Fisher exact test at the 0.05 level. Six secondary analyses
were named in advance. The result would count against selection if evolve did
not recover from the step to two hops more often than drift.

The plan was committed after the control runs had started. They began 37 minutes before it was committed, and the first two evolve runs
49 seconds before; by then six control runs had finished and their
logs had not been opened, and no evolve run had finished. The plan was written
knowing evolve-2's five-seed results. Next time it goes in before any run
starts.

<p align="center"><img src="docs/img/evolve3.png" width="620" alt="Mean accuracy on each era's task and mean depth per generation, five arms, twenty seeds each; populations that died out leave the depth average"></p>

*Figure 3. Mean accuracy on each era's task and mean depth per generation,
five arms, twenty seeds each; populations that died out leave the depth
average.*

**Table 3.** Twenty seeds per arm.

| arm | recovered: two hops | recovered: three hops | died out |
|---|---|---|---|
| evolve, survival ranks score | 6 of 20 | 7 of 20 | 2 |
| evolve, survival ranks energy (version 1's rule) | 8 of 20 | 3 of 20 | 2 |
| random survival (drift) | 0 of 20 | 0 of 20 | 0 |
| one brain, 2 layers | 0 of 20 | 0 of 20 | 0 |
| one brain, 4 layers | 20 of 20 | 9 of 20 | 0 |

**Primary test.** Recovery from the step to two hops, evolve against drift: 6
of 20 runs against 0 of 20, one-sided Fisher exact p = 0.010, below the 0.05
set in the plan. At thresholds of 0.8 and 0.95 instead of 0.9 the result
holds (p = 0.010 and 0.024); at 0.7 it does not (6 against 2, p = 0.12).

**Table 4.** Secondary tests, as planned; the last column is the p-value after
Holm's correction over the five tested secondaries. Two survive it.

| | result | p | Holm |
|---|---|---|---|
| three hops, evolve against drift | 7 of 20 against 0 of 20 | 0.004 | 0.017 |
| last-3 accuracy, two hops, evolve against drift | 0.44 against 0.28 | 0.022 | 0.066 |
| last-3 accuracy, three hops, evolve against drift | 0.49 against 0.22 | 0.001 | 0.007 |
| recovery, two hops, score against energy rule | 6 against 8 of 20 | 0.84 | 0.84 |
| recovery, three hops, score against energy rule | 7 against 3 of 20 | 0.14 | 0.27 |

A single brain born with four layers recovered from the step to two hops in
20 of 20 runs against 6 of 20 for evolve, and at three hops in 9 of 20
against 7. It spent 30 brain lives per run against evolve's 330, an eleventh
(an eighth when each life is weighted by its layers).

**Deviation from the plan.** Four populations died out in the three-hop era.
The plan did not say how to count them: they count as not recovered in any era
they did not reach 0.9 in, and their accuracy after extinction counts as 0.

**Exploratory, outside the plan** (described, not tested):

- **Finding a solver, and spreading it.** At two hops a brain at 0.95 or more
  appeared in 8 evolving runs, 10 under the energy rule and 6 under drift;
  those runs went on to recover in 6, 8 and 0 cases. At two hops, then,
  selection's measurable effect is spreading solvers, not finding them. At
  three hops solvers appeared in 8, 6 and 0 runs, and 7, 3 and 0 recovered.
- **What the change of ranking changed.** Under the energy rule, 17 of the 20
  minority solvers that were lost had been outranked. Under ranking by score
  3 of 12 were; the other 9 starved below the energy floor, which no ranking
  prevents.
- **Depth follows recovery.** Counting populations alive at the end, depth
  averaged 3.96 layers under evolve, 3.26 under the energy rule and 2.57 under
  drift. Runs that recovered in some era ended at 4.72 (evolve) and 3.92
  (energy rule) layers; runs that never recovered ended at 3.19 and 2.84, not
  clearly deeper than drift (p = 0.13 and 0.27).
- **Extinction has two faces.** Two populations died under each rule, all in
  the three-hop era. The two under the energy rule had settled on barren
  ground (fertility 0.30) and died within two generations of the change to
  three hops. The two under ranking by score lived on ordinary ground
  (fertility 0.8 to 1.0) and starved while every brain was at chance.
- **Random survival is not the same world with only survival changed.** Its
  lottery ignores the energy floor (68% of its brains in the two-hop era and
  90% in the three-hop era end below it, and such brains make up 69% and 90%
  of its survivors), its habitat decays
  further (mean fertility from 1.16 to 0.40, against 0.83 under evolve), and
  it hunts less (a median of 2 hunts per run against 12).

Every number above is rebuilt from the run records by
`python3 docs/make_evolve3.py`.

### 3.4 evolve-4: an immune system that passes its countermeasure sideways

evolve-4 ([docs/EVOLVE4.md](docs/EVOLVE4.md)) asked, in a study planned before
its runs: does a population that passes its defence horizontally, to organisms
that are not its kin, on top of passing it to its children, fare differently
against a cracker whose budget keeps growing and a quantum era, when a forger
can poison the same channel? No direction was assumed; every test is
two-sided. The
[design](docs/superpowers/specs/2026-12-15-evolve4-immune-design.md), the code
and a pilot came first (pull requests
[#21](https://github.com/myaslioglu/tesseract/pull/21) to
[#25](https://github.com/myaslioglu/tesseract/pull/25)), then the plan
([#26](https://github.com/myaslioglu/tesseract/pull/26)), then the runs
and the results ([#27](https://github.com/myaslioglu/tesseract/pull/27)).

**What was added.** Everything is off unless `--immune ARM` is given; without
it a run is byte-identical to what it was before.

- **A cassette** in each genome: a scheme (`none`, `classical`, `hash`), bits
  (0 to 64 in steps of 4) and a tag. Founders carry `classical` at 12 bits.
  The cassette mutates at birth, and a life pays upkeep for it.
- **A cracker** in the runner, whose budget grows from 8 to 17.67 bits. From
  generation 15 a rising share of its attacks is quantum; against those
  `hash` stands with half its bits and `classical` with none. A breach takes
  energy and slips wrong exemplars into memory.
- **A self-check** after every attack step, in every arm: a breached organism
  finds the breach by its seal, drops the poison and becomes open to
  another's cassette.
- **A channel**, in three arms: an attacked organism that was not breached
  offers its cassette, signed, to one organism not its kin, and an organism
  open to a cassette installs the first valid offer.
- **A forger**, where the channel is open: offers in the name of a random
  member, under a trapdoored tag, valid only if an attack on that member's
  cassette breaks it. A trapdoored cassette stands with no bits, is
  inherited, and a mutant of one is trapdoored too.

**Design.** One hop for all thirty generations, the rest of the world as in
evolve-3; seven arms, seeds 7 to 26 (20 an arm), 140 runs. In `none` a child
starts from the founder's cassette and there is no channel; in `vertical` it
starts from its parent's; `horizontal` has the channel without inheritance,
`both` has the two; `sham` is `both` with every offer taken paid for and
ignored; in `fixed` every organism carries, unmutated, `hash` at 44 bits,
what a careful defender needs at generation 29; `peace` is `vertical` with no
attacker. A run's *breach rate* is the mean over generations 15 to 29 of
breaches per attack, a generation after an extinction counting 1. The primary
test: `both` against `vertical`, breach rate, two-sided permutation test at
the 0.05 level; six secondary tests, with Holm's correction. A pilot on six
seeds outside the study's fixed the attack rate, the breach loss, the
mutation rates and the quantum ramp; the one look it took beyond its criteria
is declared in the plan.

**The runs.** The plan, the analysis script and the runner were committed
before any run of the study started. One machine made the 140 runs in 6 hours
42 minutes, each at the first attempt, and the analysis script ran once.
Neither deviated from the plan.

<p align="center"><img src="docs/img/evolve4.png" width="620" alt="The breach rate by generation for the six attacked arms, the start of the quantum era at generation 15 marked; below it, the share of the population trapdoored in the three channel arms"></p>

*Figure 4. The breach rate by generation for the six attacked arms, and the
share of the population trapdoored in the three channel arms; means over
seeds, an extinct seed counting as a breach rate of 1.*

**Table 5.** Means over twenty seeds per arm. *Protected*: the share of
generation 29 holding `hash`, not trapdoored, at 44 bits or more.

| arm | breach rate | mean energy | protected at the end | died out |
|---|---|---|---|---|
| `none` | 0.937 | 23.214 | 0.000 | 0 |
| `vertical` | 0.791 | 23.651 | 0.017 | 0 |
| `horizontal` | 0.942 | 15.742 | 0.000 | 7 |
| `both` | 0.515 | 20.556 | 0.372 | 1 |
| `sham` | 0.658 | 19.879 | 0.026 | 0 |
| `fixed` | 0.012 | 23.935 | 1.000 | 0 |
| `peace` | none: no attacker | 29.953 | 0.000 | 0 |

**Primary test.** `both` against `vertical`, breach rate: 0.515 against
0.791, a difference of −0.276, two-sided permutation p = 0.00003, below the
0.05 set in the plan (−1.56 pooled standard deviations). Passing the cassette
sideways, on top of inheritance, protected in this world although a forger
shared the channel.

**A two-valued outcome.** A case the plan had named in advance happened: 10
of the 20 seeds of `both` collapsed into a poisoned channel, every organism
trapdoored to the end of the run, each between generations 23 and 27. Their
breach rates run from 0.624 to 0.738 (mean 0.685), the other ten's from 0.195
to 0.561 (mean 0.344). The split is made by an outcome, so it is a
description and no test is made on it. The collapsed seeds ended with no
organism protected, a state the rules give no way out of, and one died out;
in the other ten the protected share runs from 0.462 to 1.000. The primary
test compares means and is not a finding that the channel is safe.

**Secondary tests.** Each p below is after Holm's correction over the six;
four survive it.

- **The cassette, not the channel's costs.** `both` is breached less than
  `sham` (0.515 against 0.658, p = 0.03060). But `sham` itself lies below
  `vertical`'s 0.791 though nothing it takes is installed; no test was
  planned on that, and nothing measured says why.
- **Inheritance lowered the breach rate** (`vertical` against `none`: 0.791
  against 0.937, p = 0.00020) **but did not build the defence the quantum era
  needs**: `vertical`'s final effective strength is not told apart from
  `peace`'s (2.994 against 2.100 bits, p = 0.73555; a careful defender has
  22).
- **Sideways alone does not help here.** `horizontal` is not told apart from
  `none` (0.942 against 0.937, p = 0.73555), which is "not separated", not
  "no effect"; it lost 7 of 20 runs and collapsed in 12.
- **Knowing the end beats adapting to it, in safety and in energy**: `fixed`
  against `both`, breach rate 0.012 against 0.515 and mean energy 23.935
  against 20.556 (p = 0.00006 each). `fixed` was given the horizon, which no
  real defender has.

**Limits.** One forger intensity was run; another could move the share of
`both` that collapses, and with it the sign of the primary contrast. Twenty
seeds an arm see large effects only, and the split of `both` rests on ten
seeds a side. The settings were tuned on the pilot to put `vertical` in the
middle of the scale. Detection is certain, strength is a formula at toy
sizes, the runner holds every key, and the brain at one hop is close to a
constant (accuracy 0.98 in every arm). The results are about this simulated
world at these values, and say nothing about the security of any real system.

Every number in the results above is rebuilt from the run records in
`data/evolve4/` by `python3 docs/make_evolve4.py`.

### 3.5 evolve-5: tesseract-gate, the immune system as a tool

evolve-4 (section 3.4) gave the organisms an immune system whose cryptography
is a model at toy sizes, made to be studied, not to protect anything.

evolve-5 takes that structure out of the simulation and builds a real tool
for the author's own machines: [`gate/`](gate/), a gatekeeper that checks its
own code first and then what enters and leaves the machine it runs on. The
chain root → notary → organism became root → machine certificate → signed
statement, with real hybrid signatures (Ed25519 and ML-DSA, both of which must
hold); a cassette that held became a signed countermeasure that every machine
applies; the channel became a private git feed the machines share; and the
forger's lesson became a rule: an automatic countermeasure never stops signed
code and never changes a verdict on a document, so a poisoned channel can make
noise but cannot make the machines block one another's work. It is a separate
Python project with its own tests and CI. Its releases go out in its private
feed repository, never as Tesseract releases, so that Zenodo does not archive
them as versions of this research. The design is
[docs/superpowers/specs/2026-12-16-tesseract-gate-core-design.md](docs/superpowers/specs/2026-12-16-tesseract-gate-core-design.md);
how to install and use it is in [gate/README.md](gate/README.md).

### 3.6 evolve-6: beings that choose, and learn from each other what helps

The steps so far gave the organisms better brains and a defence. evolve-6 asks for something else: small beings that decide
for themselves what to do with a day. In a hive bounded only by its food, each being feels its needs through drives it was
born with, chooses among seven works (feed, study, guard, repair, help, breed, rest), and learns from its days which work
meets which need. Every choice carries the reason that moved it, and [`diary.py`](diary.py) tells a hive's life from those
reasons, in Turkish and English: "I study: there is danger; I have learned that here studying keeps me safe."

Every hive has ways of its own that no being is told: in some, standing guard keeps attacks out, in others only studying
does. Instinct says guard. A pilot of five rounds, told with what failed, made the world and the opponents; then a study with
its plan committed first ran eleven arms in a hundred fresh hives, fifty of each kind.

![How often the unhurt are sheltered while an alarm stands](docs/img/evolve6_shelter.png)

*How often a being that is not hurt is sheltered while an alarm stands.* whole *learns from its days and from what the attacked
tell,* alone *only from its own days,* instinct *never learns,* knowing *is instinct born knowing what shelters.*

The two main tests, on the days all beings of a hive lived in the second half of a run (Wilcoxon's signed-rank test, corrected
by Holm's method):

- Where instinct is wrong about the shelter, hives that learn have 29 % more days of life than the same beings by instinct
  alone: 2471 days (2120 to 2834), in 49 of 50 hives, p = 1e-14.
- Where instinct is right they have 5 % more: 440 days (266 to 615), in 38 of 50, p = 2e-5.

And beside them:

- What shelters they learn mostly from each other: an alarm says what its author had done and whether it helped. Beings that
  learn only from their own days hardly find out. Children are born with their parent's beliefs, so later generations begin
  knowing.
- A hive that learns ends close to one born knowing.
- It is not told apart, by this number, from a good rule written by hand. The rule loses nearly half of its beings to storms and
  hunger, the hive that learns a quarter.

The world was built so that there is something to learn, and what is learned is a small table of beliefs; the report says what
that does and does not show. Everything is in [docs/EVOLVE6.md](docs/EVOLVE6.md). This is the first of four steps toward
beings that also know themselves, grow wiser over generations, and relate to the person who keeps them.

### 3.7 evolve-7: beings that know themselves

In evolve-6 nobody has to find out anything about itself: the world tells a being that it was hurt. evolve-7 takes that away.
In the same hive harm now comes quietly. A being is poisoned, and what it knows fades a little every evening; or it comes to
believe something false about itself, that rest does nothing for its weariness and some other work does. Nobody tells it, and no
number it can sense marks the day. It has a record of itself, how it usually answers and where each of its beliefs came from,
and an eighth need, doubt, which grows when its answers fall and those of the others do not, or when its weariness does not
pass whatever it does about it. Then it can spend a day looking at itself, and repair what it finds. When it finds nothing and
its trouble goes on, it cannot trust its record either: it puts aside all it was given and begins again from what its body
says. "It is I who doubt", in the diary, tells which part of the program took the next step, and no more than that.

A pilot of five rounds and two readings by automated reviewers that had no part in the work, told with what they found wrong, made
the world and the opponents; then a study with its plan committed first ran nine arms in two hundred fresh hives, and two of
them once more without harm.

![What each ability is worth, in days of life](docs/img/evolve7_worth.png)

*What each ability is worth: the planned differences in days of life, hive by hive, in per cent of a hive that is never harmed,
with the interval that holds the mean 95 times in 100.*

The three main tests, on the days all beings of a hive lived in the second half of a run (Wilcoxon's signed-rank test, corrected
by Holm's method). The per cents are of what a hive lives in which nobody is ever harmed, 10108 days:

- A being's own signs tell it when to look at itself. Hives whose beings look when they doubt have 967 more days of life than hives
  whose beings look, and begin again, as often by lot (818 to 1122), 9.6 %, in 171 of 200 hives, p = 7e-32. By lot it is worth
  nothing.
- To a being that does not know where its beliefs come from, beginning again is worth 687 days (530 to 846), 6.8 %, in 160 of 200,
  p = 3e-20.
- To a being that knows it, beginning again is worth 138 days (30 to 250), 1.4 %, in 110 of 200, p = 0.045: found by the rule set
  beforehand, and barely. Without the one hive that died out p is 0.058.

A second planned test found that a rule of two lines, written by hand, does better than doubt, by 2.1 %. Doubt finds nearly every
lie a being was told itself, and misses more than half of the poison.

And beyond the plan:

- The two abilities stand in for each other. Beings that cannot tell where any of their beliefs came from, and put aside
  everything they were given, are not told apart in their days from beings that can tell.
- Life by itself frees hardly anybody of a lie about itself that it was born with. Who believes that rest is useless does not try
  it, and so does not learn otherwise.
- Of what being told at once would save, a being that has to find out by itself wins back two fifths.

Much of this follows from how the world was built, and the report says what does and what does not. Nothing here is conscious, or
is said to be. Everything is in [docs/EVOLVE7.md](docs/EVOLVE7.md).

**What others say.** In a second study ([docs/MIRRORS.md](docs/MIRRORS.md)) beings speak to one another. Others see how a being
answers at the food and how long it goes without rest, and nothing else. One mirror remembers: "you have changed". One compares:
"you are not like us". And one that looks tired gets advice: "resting does me good". Who was deceived advises as gladly. The plan
was committed first; before the first run an automated reader had found in it a question that would have been answered wrongly,
and it was changed.

![How many live, day by day, where all share a lie](docs/img/mirrors_shared.png)

*Beings alive in a hundred hives whose founders are all born with the same lie about themselves.*

- To beings with doubt of their own others' words add nothing that can be told apart: +15 days (-109 to +140) in two hundred hives,
  p = 0.89.
- Others' words alone, without doubt of one's own, do less than doubt does: -231 days (-359 to -106), 2.2 % of a hive that is never
  harmed (10343 days), p = 0.001. That is about four fifths of what doubt brings.
- Where all share a lie the others cost a hive 4.2 % of its first sixty days (p = 0.017); by day 80 nothing of it is left. The mirrors
  cost it, advice brings a part back. Where only the others speak and nobody doubts, all hundred such hives died out; that follows
  from how the world was built.
- Beyond the plan: the mirrors go on speaking to those who have healed. Who has healed has changed, and a mirror cannot tell a change
  for the better from one for the worse.

### 3.8 evolve-8: a hive that remembers what nobody alive has seen

So far a child was born believing all its parent believed, and a hive that cannot forget has nothing to remember. evolve-8 builds
forgetting, and a danger that calls for memory. Every four months or so a great hunger comes, when all who lived through the last one
are dead. For seven evenings before it the sky is red. Instinct says that something is coming, and not what to do: in some hives
storing food gets one through, in some studying, in some standing guard. When it is over those who are left know what became of the
others and draw their lesson. What a being has lived it holds to its end; what it was only told is paler each time it is handed on.
Some hives hand it on by birth alone, some also by stories from mouth to mouth, some by storytellers, a few of the old who give days
of their own to tell the young, and some by a book in which nothing fades. And every hive lives twice: in a world that stays as it
is, and in one in which what helps becomes another thing before the third hunger, and no sign tells of it.

An automated reader that had no part in the work twice advised against beginning the study. It found a question that would have
been answered wrongly and a sentence that was not true. Then the study, its plan committed first, ran eight arms in three hundred
fresh hives, each in both worlds: six ways of remembering, a hive that forgets, and one that is told by the world. Whenever the
evenings turned red again nobody was alive who had lived through a hunger before.

![How many had made themselves ready, hunger by hunger](docs/img/memory_ready.png)

*How far the beings of all hives had made themselves ready when a hunger began; five of the eight arms.* written *has a book,*
weighed *a book whose old pages count less,* told *stories from mouth to mouth,* forgets *nothing, and* knowing *is told by the
world from the second hunger on.*

The three main tests (Wilcoxon's signed-rank test, corrected by Holm's method). The per cents are of what hives that forget live
over the same days, 9604 from the second hunger to the end where the world stays, and 1163 in the sixty days from the third where
it changes:

- Stories are worth 459 more days of life beside what birth hands on (179 to 737), 4.8 %, in 191 of 300 hives, p = 1e-9.
- A book is worth 1108 days more than stories (886 to 1341), 11.5 %, in 229 of 300 hives, p = 1e-27.
- When it is out of date a book misleads more than stories do: 274 days fewer in the sixty days (226 to 323), 23.6 %, in 203 of 300
  hives, p = 6e-25.

| how a hive remembers | the world stays | it changes: the first sixty days | from the change to the end | died out by day 600 where it changed |
|---|---|---|---|---|
| not at all | 100 | 100 | 100 | 70 of 300 |
| by birth | 125 | 86 | 104 | 67 |
| by birth and stories | 130 | 81 | 97 | 84 |
| by birth and storytellers | 130 | 71 | 90 | 99 |
| by birth and a book whose old pages count less | 140 | 58 | 74 | 128 |
| by birth and a book | 141 | 57 | 63 | 147 |

*Days of life, of a hundred that hives which forget live.*

- By birth alone, the palest way, a hive already gains 24.8 % (p = 6e-46). Beyond the plan: stories alone, without birth, bring as
  much or more, and so does a book (30 and 37 % in forty hives). Any one way brings most of it. Birth adds little to the other
  two, but a book added to birth still brings 16 %.
- The storytellers' days are well spent: 5.4 % beside birth (p = 9e-10). Between a few who teach and all who chat nothing was
  found. Once the world has changed hives with storytellers do worse than those (9.2 % fewer days in the sixty; that was not
  planned).
- By the next hunger after the change hives with stories mostly do the new thing, hives with a book the old one: in 173 of the 232
  with a book in which anybody was left the pages outweighed what had been seen.
- Beyond the plan: when we made one young being do what helps now, which nobody could know, 33 of 37 hives with stories lived to
  day 600 instead of 21; with a book 25 instead of 22, which may be chance. When we made it do another thing, one that helps
  nothing, no more hives lived than without it: it has to be the right other thing.

That it goes in these directions follows in good part from how the world was built, and the report says from what: that a page
counts as much as one's own eyes, for one, and that a storyteller's story loses a tenth where a word by the way loses three. The
sizes are what was found, for the numbers we set. Which way is best over all depends on how often the world changes. Nothing here
is conscious, or is said to be. Everything is in [docs/MEMORY.md](docs/MEMORY.md), with the way of one story from mouth to mouth
as the [diary](diary.py) tells it. This is the third of the four steps.

## 4. Discussion

### 4.1 Version 1: what the repairs showed, and what they needed

**What the repairs showed.**

- **A rule can make a behaviour impossible without anyone noticing.** A
  kin-recognition window longer than the population's coalescence time
  (Kingman 1982) makes everyone kin. The first README blamed the refusals on a
  clonal population, a diagnosis the repair showed to be wrong.
- **Reinitialising mutants measures forgetting.** An architecture search that
  reinitialises its mutants measures the cost of forgetting, not the value of
  the architecture. "Layers never dropped below two" had measured a handicap,
  not a necessity.
- **Inheritance learns; selection rides along.** Lineages here are
  Lamarckian: a child starts where its parent's training ended, as in
  population-based training (Jaderberg et al. 2017). When gradient descent can
  solve the task inside one lineage within a few generations, selection has
  nothing left to choose. Building the controls changed what could be claimed.

**What version 1 needed.** A task that one learner cannot crack alone, where
evolution has a reason to matter: tasks that shift, competing niches, or a
compute budget too small for one lineage. Version 2 took the first.

**Limits of version 1.**

- K = 12, five seeds, one task family; the expression-world numbers come from
  single runs. Each organism is scored on 128 sequences, a standard error of
  about ±0.04.
- Retention flatters itself: replayed examples score high because they were
  trained on. Held-out accuracy is the number that counts.
- Metabolism does not track habitat in the expression world. Theory says rich
  ground selects a heavy `eff`; the data shows no sorting. Untested candidates:
  migration erases local adaptation, or the payoff is flat near its optimum
  (at a perfect score on fertility 1.5, ±20% `eff` costs about 0.36 energy,
  less than the rounding of gain and upkeep).
- Pure Python trades reach for size. The spore runs anywhere, but at d = 8 it
  stays at the copy-a-random-token level (0.14 after 300 steps).

### 4.2 Version 2: what the deepening world showed, and what it needs

The paper's first version predicted that evolution should matter where a single learner cannot
get there alone, for example when the task shifts. In a world that deepens, a
learner whose depth stays too small cannot: the single two-layer brain stayed
at chance after the first era. There selection mattered, modestly, and a
single learner given the right depth from birth still did better.

**Inheritance learns; selection spreads.** On a task one learner can solve,
inheritance is enough: the brain trained alone was as fast as the population
(section 3.1, finding 3). When the world outgrows the brain, selection starts
to count, and the evolving arms' clearest advantage is spreading a rare solver. At two hops,
random survival produced a solving brain in 6 runs and a recovered population
in none; of the runs that produced one, 6 of 8 recovered under ranking by
score and 8 of 10 under the energy rule. At three hops selection also found
solvers more often: in 8 runs under ranking by score and 6 under the energy
rule, against none. "Selection" here is everything that separates the
evolving arms from random survival: ranking, the energy floor, a habitat that
decays less, and more hunting; a hunt copies a whole brain, so part of the
spreading may be predation.

*Since version 2.0.0 two parts of that bundle, the ranking and the energy
floor, have been studied at the first step*, in a study planned before its
runs ([docs/RANKING_STUDY.md](docs/RANKING_STUDY.md),
[pull request #20](https://github.com/myaslioglu/tesseract/pull/20); the first fifteen generations of evolve-3's world,
forty seeds an arm, 140 new runs). It asked two things. First, is the ranking
limited by the reliability of its score? Survival ranks points made from an
accuracy measured on 128 questions and rounded; a new arm ranked, unrounded,
an accuracy measured on 1024. Among the brains of a two-hop generation
without a solver that score had a reliability of 0.93 where the points had
0.48, and it left 1.9% of the pairs of brains tied against 27.6%. The
primary test did not separate the two: last-3 accuracy at two hops 0.520
against 0.470 (two-sided permutation p = 0.50), with recovery in 14 against
13 of 40 runs. This is not a finding that the two do equally well: forty
seeds would have seen a difference of 0.2 with probability about 0.75, and a
shift of 0.15 would have been missed about half the time. Ranking 128
questions exactly, a third arm, was not told apart from the points either
(0.462 against 0.470, p = 0.91). Second, how much of selection is the
ranking? A lottery among the brains above the energy floor lies between the
ranked population and evolve-3's lottery, which ignores the floor: it
recovered in 6 of 40 runs, against 13 of 40 and 0 of 20, with last-3 accuracy
0.33 against 0.47 and 0.28. The one planned test on it, against the ranked
population, gave p = 0.033 before Holm's correction over the four secondary
tests and 0.13 after it, which by the plan's rule is not a result; none of
the four survives the correction, and no test was planned against evolve-3's
lottery. The floor and the ranking are therefore not taken apart: the numbers
are compatible with both contributing, and no test shows either. Described,
not tested: the runs in which a solver appeared and the population did not
recover were 6 of 19 under the points, 2 of 16 under the reliable score, 4 of
10 under the lottery above the floor and 6 of 6 under evolve-3's lottery,
which agrees with the reading above that selection's measurable effect at
two hops is spreading solvers, not finding them. The 140 new runs were made
on a processor of another kind than the archive's (section 5.3); the ranked
arm's archived and new halves recovered in 6 and 7 of 20 runs.

**Knowing the depth beats evolving it.** A single brain born with four layers
recovered from the step to two hops in all 20 runs, on an eleventh of the
brain lives; at three hops its lead shrank (9 against 7 of 20 for ranking by
score). What a population offers instead is that nobody has to choose the
depth. Populations that recovered under ranking by score ended at 4.7 layers
on average; those that never recovered ended at 3.2, not clearly deeper than
random survival's 2.6 (p = 0.13). Whether a population beats a single brain
that grows a layer whenever it stalls is open; no such arm has been run.

*Since version 2.0.0 that arm has been run*, in a study planned before its
runs ([docs/SINGLE_BRAIN_STUDY.md](docs/SINGLE_BRAIN_STUDY.md); nine new arms
of one brain or one lineage, twenty seeds each). One brain that adds a layer
when it stalls was not told apart from the population at either step: last-3
accuracy 0.46 against 0.44 at two hops (the primary test, two-sided
permutation p = 0.88) and 0.48 against 0.49 at three, on an eleventh of the
brain lives. The test sees only large differences, so this does not show that
the two are equal. Both stayed far below brains born deep: one born with six
layers, the cap every arm shares, recovered from both steps in all 20 runs.
And a single lineage born with four layers and mutated at every birth as the
population's brains are, architecture apart, still recovered from the step to
two hops in 20 of 20 runs (14 of 20 with the architecture mutated too); what
mutation costs a population that has to find its depth was not tested.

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

**Lessons that travel.**

1. When survival ranks resources earned, a better brain on poorer ground can
   lose.
2. A control that differs in more than one way measures the bundle: random
   survival here also skipped starvation, let its habitat decay further
   (mean fertility 0.40 at the end, against 0.83 under ranking by score) and
   hunted less.

**Limits of version 2.**

- One task family, populations of twelve, thirty generations. Two survival
  rules were tried; larger populations, slower eras and a softer floor were
  not.
- One planned primary test. Of the five tested secondaries, two survive Holm's
  correction (both at three hops); the exploratory results are descriptions,
  not tests of anything planned. The plan was committed after the control runs
  had started (section 3.3).
- Random survival is not the same world with only survival changed.
- The world deepens on a clock set by hand, not in response to the
  population.

**What version 2 needs.**

- To take "selection" apart: a lottery that respects the energy floor (run
  since, without separating the floor from the ranking:
  [docs/RANKING_STUDY.md](docs/RANKING_STUDY.md)), and a world without
  hunting.
- To separate selection from search: a single brain that grows a layer with
  `morph()` whenever it stalls (run since:
  [docs/SINGLE_BRAIN_STUDY.md](docs/SINGLE_BRAIN_STUDY.md)), and a population
  of random fixed depths with no selection.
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

### 4.3 What the organisms could be used for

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

**Teaching.** The five programs are about 2,300 lines of Python, the two
of the immune system (evolve-4) about 1,000 more, the four of evolve-6
about 1,700, the two evolve-7 adds about 920 and the one of evolve-8 about 440; they need only NumPy and
Pillow (the analysis scripts add Matplotlib), and the spore needs neither. Every organism is a file a student can open. A course can show
backpropagation written by hand and checked against finite differences, why
induction needs a second attention layer, drift against selection, and why a
kin rule longer than the coalescence time makes everyone kin. A methods course
can take evolve-3 as a planned experiment with its flaws in view: the plan was
committed 37 minutes after the control runs started (and 49 seconds after
the first evolve runs), and says so; the rule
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
network connection ([Containment](#27-containment)). On this scale one can
watch what happens once learners replicate: which variants spread, and what
resource limits, kin rules and selection do to that. Brains of width 32 in
populations of 12 say nothing about large models.

## 5. Running and reproducing

### 5.1 Run it

```bash
git clone https://github.com/myaslioglu/tesseract && cd tesseract
python3 spore.py --selftest                         # no dependencies: gradients, learning, a child
pip install numpy pillow
python3 world_net.py --gens 30 --eras 3,12,15 --momentum 0.9 --arch-mu 0.3 --max-layers 6 --rank score
                                                    # a world that deepens (about 40 min on one core)
python3 world_net.py --gens 12 --K 12 --steps 800   # version 1's world: evolve attention (about 6 min)
python3 world.py --gens 80 --K 60                   # evolve programs on the boundary
python3 fractal.py                                  # draw the colony into output/
```

`--help` lists every flag of `world_net.py`, `world.py` and `pill.py`. In these
three, a flag the program does not know, or one given twice, stops the run.

### 5.2 Reproduce version 2.0.0 and the studies since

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
Give each run a folder of its own with `--out`, for example
`--out runs/evolve-s7`; several can then run at once.

The single-brain study that followed version 2.0.0
([docs/SINGLE_BRAIN_STUDY.md](docs/SINGLE_BRAIN_STUDY.md)) has its runs in
[data/single_brain/](data/single_brain/):

```bash
python3 docs/make_single_brain.py    # its numbers and figure, from data/
python3 world_net.py --gens 30 --K 12 --steps 800 --seed 7 --eras 3,12,15 \
  --momentum 0.9 --arch-mu 0.3 --max-layers 6 --control grow --patience 2 \
  --out runs/grow-s7                 # one of its runs again: the brain that grows, seed 7
```

[data/single_brain/README.md](data/single_brain/README.md) has the flags of
every arm. `docs/run_single_brain.py` made the 180 runs, four at a time (12.5
core-hours); it skips a run whose logs are already in `data/single_brain/`.

The ranking study ([docs/RANKING_STUDY.md](docs/RANKING_STUDY.md)) has its
140 new runs in [data/ranking/](data/ranking/); its arm of ranked points also
reuses the first fifteen generations of twenty runs in `data/evolve3/`:

```bash
python3 docs/make_ranking.py         # its numbers and figure, from data/
python3 world_net.py --gens 15 --K 12 --steps 800 --seed 7 --eras 3,12,15 \
  --momentum 0.9 --arch-mu 0.3 --max-layers 6 --rank exact --questions 1024 \
  --out runs/exact-s7                # one of its runs again: the reliable score, seed 7
```

[data/ranking/README.md](data/ranking/README.md) has the flags of every arm.
`docs/run_ranking.py --backup` made the 140 runs (22.1 core-hours), eight at
a time with `RANKING_WORKERS=8`; its default is four. It refuses to start
unless the plan, the analysis script, itself and the two programs are
committed as they stand, and it skips a run whose generation log is already
in `data/ranking/`. The figure needs matplotlib; the study's analysis ran
with matplotlib 3.11.2 in a virtual environment. The new runs were made on an
Apple M4, not on the archive's kind of processor, and what a seed gives
depends on the processor (section 5.3).

evolve-4 ([docs/EVOLVE4.md](docs/EVOLVE4.md), section 3.4) has its 140 runs
in `data/evolve4/`:

```bash
python3 docs/make_evolve4.py         # its numbers and figure, from data/evolve4/ (needs matplotlib)
python3 world_net.py --gens 30 --K 12 --steps 800 --seed 7 --eras 30 \
  --momentum 0.9 --arch-mu 0.3 --max-layers 6 --rank score \
  --attack-rate 0.9 --breach-loss 0.4 --bits-mu 0.5 --scheme-mu 0.2 \
  --quantum-ramp 15 --immune-upkeep 0.0494792 \
  --immune both --out runs/evolve4/both-s7
                                     # one of its runs again: the arm `both`, seed 7
```

The other arms are `none`, `vertical`, `horizontal`, `sham`, `fixed` and
`peace`, each with the same flags. The analysis script imports matplotlib
before it reads a record and stops without it; the study ran it with
`~/.venvs/tesseract-analysis/bin/python`, a virtual environment with Python
3.15.2, numpy 2.5.4 and matplotlib 3.11.2. `docs/run_evolve4.py --backup`
made the 140 runs on an Apple M4, eight at a time (`EVOLVE4_WORKERS` sets
another number), in 6 hours 42 minutes, 52.9 hours summed over the runs. It
refuses to start unless the four programs, the plan, the analysis script and
itself are committed and unchanged, skips a run whose generation log is
already in `data/evolve4/`, and deletes a kept run's population folders
(about 108 MB a run); `python3 docs/run_evolve4.py --verify` compares every
kept file with the file in its run folder, byte for byte.

evolve-6 ([docs/EVOLVE6.md](docs/EVOLVE6.md), section 3.6) has a row for each of its 1100 runs in `data/evolve6/study/`:

```bash
python3 docs/make_evolve6.py         # its tests, tables and figures, from data/evolve6/ (needs matplotlib)
python3 beings.py --seed 1001 --ancestors data/evolve6/ancestors.json --choices --out runs/whole-1001
                                     # one of its hives again: the arm `whole`, seed 1001
python3 diary.py runs/whole-1001     # that hive's life as a page: runs/whole-1001/diary.html
```

`docs/run_evolve6.py` made the 1100 runs on an Apple M4, eight at a time, in about an hour, 7.1 hours summed over the
runs. Stopped, it goes on where it was.

evolve-7 ([docs/EVOLVE7.md](docs/EVOLVE7.md), section 3.7) has a row for each of its 2200 runs in `data/evolve7/study/`:

```bash
python3 docs/make_evolve7.py         # its tests, tables and figures, from data/evolve7/ (needs matplotlib)
python3 docs/explore_evolve7.py      # what was looked at beyond its plan (lives 32 of its hives again, a few minutes)
python3 selves.py --seed 3003 --arm whole --ancestors data/evolve7/ancestors.json --choices --out runs/whole-3003
                                     # one of its hives again: the arm `whole`, seed 3003
python3 diary.py runs/whole-3003     # that hive's life as a page: runs/whole-3003/diary.html
```

`docs/run_evolve7.py` made the 2200 runs on an Apple M4, eight at a time, in an hour and 52 minutes. Stopped, it goes on where
it was.

Its part D ([docs/MIRRORS.md](docs/MIRRORS.md)) has a row for each of its 4000 runs in `data/evolve7/mirrors/study/`:

```bash
python3 docs/make_mirrors.py         # its tests, tables and figures, from data/evolve7/mirrors/ (needs matplotlib)
python3 docs/explore_mirrors.py      # what was looked at beyond its plan (some twenty minutes)
python3 mirrors.py --seed 5002 --arm company --shared 1 --ancestors data/evolve7/mirrors/ancestors.json --choices --out runs/m5002
                                     # one of its hives again: everybody speaks, and all founders hold the same lie
python3 diary.py runs/m5002          # that hive's life as a page: runs/m5002/diary.html
```

`docs/run_mirrors.py` made the 4000 runs on the same machine in three hours and ten minutes.

evolve-8 ([docs/MEMORY.md](docs/MEMORY.md), section 3.8) has a row for each of its 4800 runs in `data/evolve8/study/`:

```bash
python3 docs/make_memory.py          # its tests, tables and figures, from data/evolve8/ (needs matplotlib)
python3 docs/explore_memory.py       # what was looked at beyond its plan (some fifty minutes)
python3 docs/run_memory.py --again 16   # sixteen of its runs once more, drawn by a fixed lot, and compared (two minutes)
python3 memory.py --seed 6045 --arm tellers --changes --ancestors data/evolve7/ancestors.json --choices --out runs/h6045
                                     # one of its hives again: storytellers, in the world that changes
python3 diary.py runs/h6045          # that hive's life as a page: runs/h6045/diary.html
```

`docs/run_memory.py` made the 4800 runs on the same machine in five hours and twenty minutes. Stopped, it goes on where it was.

### 5.3 Reproduce version 1.0.0

```bash
for s in 7 8 9 10 11; do
  python3 world_net.py --gens 12 --K 12 --steps 800 --seed $s
  python3 world_net.py --gens 12 --K 12 --steps 800 --seed $s --control drift
  python3 world_net.py --gens 12 --K 12 --steps 800 --seed $s --control train
done
python3 world.py --gens 80 --K 60 && python3 fractal.py
```

The records of every version-1 run are in [data/neural/](data/neural/) and
[data/expression/](data/expression/). `python3 paper/make_figure.py` rebuilds
the paper's three figures from `data/`, and the neural-world numbers of
version 1. Each new
run writes `net_world*.jsonl` (one record per generation),
`net_organisms*.jsonl` (one per organism per generation), a `net_report*.md`
table and `net_config*.json`: its settings, and the code that made it (the
commit, and git's hash of `pill.py` and `world_net.py`). They go next to the
program, or into the folder named with `--out`. A seed fixes every random draw in the neural world.
What the seed gives still depends on the processor. The archive was made on
processors with AVX-512; on one without it the linear-algebra kernels round
differently, and after a few hundred SGD steps the same seed has gone another
way (the single brain with four layers, seed 7, ends its first life at 0.977
with AVX-512 and at 0.945 or 0.953 without). A run made there is a run of the
same world, but not the run in `data/`. The
expression world is not seeded. The same commands run on
[`archive/v1-paper`](https://github.com/myaslioglu/tesseract/tree/archive/v1-paper),
with the code exactly as the paper's first version used it. [docs/WORLD.md](docs/WORLD.md) has
the expression world in full.

### 5.4 Tests

```bash
python3 -m unittest discover -s tests                 # a few minutes
TESSERACT_ARCHIVE=1 python3 -m unittest discover -s tests -p test_archive.py
                                                      # a few minutes on four cores
```

The first command runs 559 tests (five are skipped: four archive
comparisons unless the second command's switch is set, and a memory-limit
test on macOS, which does not enforce the limit; without Matplotlib three more). It checks the brain (gradients against finite differences;
growing a layer, width or MLP units changes no output), the spore against the
NumPy brain, the expression world's containment (whitelist, memory limit,
timeout), the neural world's rules and flags, and the immune system of
evolve-4: its signatures, seal and signed offers (`immune.py`), and the
births, attacks, channel and forger of its world (`immune_world.py`). It runs
twenty small neural worlds and compares every organism with the records in
`tests/golden/`: nine made with the code of version 2.0.0, two for the
single-brain controls `grow` and `line`, two for `--rank exact` with
`--questions` and for `--control floor`, and seven for the arms of
`--immune`, each made when those were added. It reruns eight scripts against
the numbers kept in `tests/expected/`: the three analysis scripts of versions
1 and 2 (`docs/make_evolve2.py`, `docs/make_evolve3.py`,
`paper/make_figure.py`), the planned analyses of the single-brain study, the
ranking study and evolve-4, and the two scripts behind the counts that the
single-brain and ranking plans cite. evolve-4's analysis prints nothing
without matplotlib and is compared only where it is installed. evolve-4's
runner, its analysis and its pilot script also have tests of their own, in
which no world runs. Five files cover evolve-6 (section 3.6):
`tests/test_crafts.py` holds the small tasks and the brain each being learns
them with, `tests/test_mind.py` how a being chooses (its needs, drives, beliefs
and the reason it gives), `tests/test_beings.py` the hive (bodies, works, food
and weather, alarms and what is told, the arms, the records a run writes, and
the pilot's measures), `tests/test_diary.py` the diary page (that it tells what
was recorded and nothing else, in both languages) and
`tests/test_evolve6_study.py` the study's signed-rank test, Holm's correction,
planned tests and runner, on numbers whose answer is known. Two cover evolve-7
(section 3.7): `tests/test_selves.py` quiet harm, fog, doubt, looking, repairing
and beginning again, and that nothing a being can sense, choose or draw gives
the world's truth away; and `tests/test_evolve7_study.py` the search for doubt,
the pilot's conditions and the study's planned tests and runner. Two more cover its
part D: `tests/test_mirrors.py` what others see, say and advise, and
`tests/test_mirrors_study.py` its search, pilot and study. And two cover evolve-8
(section 3.8): `tests/test_memory.py` the hunger, its sign, what a being holds of
it and how that fades, storytellers and the book, and that no way of remembering
lives otherwise than the others before there is something to remember; and
`tests/test_memory_study.py` the pilot's conditions, the study's planned tests and
its runner, which can be stopped at any moment. The second command
starts nine archived runs again and compares their first generations with
`data/`, record for record. A processor without AVX-512 cannot reproduce the
archive (section 5.3): there the nine runs are made on a path every processor
can take and compared with `tests/portable/`, the records this code produced
on that path, and the test says which comparison it made. Both commands run
on every pull request and every push to master
(`.github/workflows/tests.yml`). Records are compared exactly, except that a
float may differ by one part in a billion: the last bits of a learning rate
differ between processors. The gatekeeper (section 3.5) is not covered by
these commands: its tests are in `gate/tests` and run under pytest in a
workflow of their own (`.github/workflows/gate.yml`), when something under
`gate/` changes.

## 6. Versions and citation

- **`v0`** (tag): the original code. What evolve-1 changed, and why, is in
  [pull request #1](https://github.com/myaslioglu/tesseract/pull/1).
- **`v1.0.0`** (tag and release): the version behind the paper's first version.
  The branch
  [`archive/v1-paper`](https://github.com/myaslioglu/tesseract/tree/archive/v1-paper)
  keeps it as it stood when the paper's first version went out: the same code, with the DOI
  written into the README, the paper and CITATION.cff and the name in LICENSE
  corrected.
- **`v2.0.0`** (tag and release): the world that deepens.
  It comes from [pull request #5](https://github.com/myaslioglu/tesseract/pull/5)
  (evolve-2) and [pull request #6](https://github.com/myaslioglu/tesseract/pull/6)
    (evolve-3). Every new flag defaults to version 1's world.
- **`v2.0.1`** (tag and release): the paper's second version, with the code
  and data of 2.0.0. It was
  cut by the release workflow (`.github/workflows/release.yml`), which tags a
  branch and publishes a release on manual dispatch.

  The author withdrew the Zenodo records of 1.0.0, 2.0.0 and 2.0.1 on
  7 November 2026. Their DOIs (ending in 23831807, 23887768 and 23963156) lead
  to a notice of removal. Their code stands under the three tags, and their run
  records are part of every version since.
- **`v2.1.0`** (tag and release, 2026-12-17): three studies
  planned before their runs, the code and tests they needed, and the paper's
  third version, which covers them. It is what master gained since 2.0.1,
  from pull requests
  [#17](https://github.com/myaslioglu/tesseract/pull/17) and
  [#20](https://github.com/myaslioglu/tesseract/pull/20) to
  [#31](https://github.com/myaslioglu/tesseract/pull/31). Zenodo
  archived it as [10.5281/zenodo.25315281](https://doi.org/10.5281/zenodo.25315281).
  - **Tests and stricter programs**
    ([#17](https://github.com/myaslioglu/tesseract/pull/17)): the tests
    of section 5.4, `--out`, `--help`, and a config file that records the
    code behind each run. A flag a program does not know now stops the run; before, a mistyped
    flag was passed over and the run went ahead in the default world. So does
    a flag given twice; before, the first was taken. This page said weights
    were stored as float32; they are and were float64.
  - **One fault repaired**
    ([#17](https://github.com/myaslioglu/tesseract/pull/17)): two
    children of one generation could draw the same 16-bit id, and the second
    file replaced the first. In the 3,558
    generation changes of the archive that happened twice: in evolve-3,
    energy rule, seed 24 (13 born in generation 5, 12 alive in generation 6)
    and in the expression-world run (59 born in generation 57, 58 alive in
    generation 58). A child now draws again, so that one neural run goes a
    different way from generation 6 on; the code of version 2.0.0 still
    reproduces it as archived. What a seed produces is otherwise unchanged;
    the tests hold the code to that.
  - **The single-brain study**
    ([#17](https://github.com/myaslioglu/tesseract/pull/17);
    [docs/SINGLE_BRAIN_STUDY.md](docs/SINGLE_BRAIN_STUDY.md), section 4.2):
    two single-brain controls, `--control grow` (with `--patience`) and
    `--control line`, and the 180 runs made with them.
  - **The ranking study**
    ([#20](https://github.com/myaslioglu/tesseract/pull/20);
    [docs/RANKING_STUDY.md](docs/RANKING_STUDY.md), section 4.2): three
    options, each off by default, and the 140 runs made with them:
    `--questions N`, the number of held-out questions a life's accuracy is
    measured on (128); `--rank exact`, survival by this life's points before
    they are rounded; and `--control floor`, random survival among the brains
    above the energy floor.
  - **evolve-4**
    ([#21](https://github.com/myaslioglu/tesseract/pull/21) to
    [#27](https://github.com/myaslioglu/tesseract/pull/27), and
    [#31](https://github.com/myaslioglu/tesseract/pull/31) for section
    3.4; [docs/EVOLVE4.md](docs/EVOLVE4.md)): `--immune ARM`, also off by default,
    adds the immune system (two new programs, `immune.py` and
    `immune_world.py`), and with it the study's 140 runs.
  - **The paper's third version** ([paper/](paper/)), which adds the three
    studies to what the second version reported.
  - **`gate/`**
    ([#28](https://github.com/myaslioglu/tesseract/pull/28) to
    [#30](https://github.com/myaslioglu/tesseract/pull/30), section 3.5)
    is in this tree but is a separate tool, not part of this version's
    research: its releases are never Tesseract releases.
- **`v2.2.0`** (tag and release, 2026-12-23): evolve-6, stage 1,
  beings that choose, and the paper's fourth version, which covers it. It
  is what the research gained since 2.1.0 (`gate/`, a separate tool, moved on
  too), from pull requests
  [#40](https://github.com/myaslioglu/tesseract/pull/40) to
  [#42](https://github.com/myaslioglu/tesseract/pull/42). Zenodo
  archived it as [10.5281/zenodo.25576456](https://doi.org/10.5281/zenodo.25576456).
  - **evolve-6** ([docs/EVOLVE6.md](docs/EVOLVE6.md), section 3.6): a new
    world, four programs (`crafts.py`, `mind.py`, `beings.py` and
    `diary.py`) and the scripts of its ancestors, its
    pilot and its study
    (`docs/evolve_ancestors.py`, `docs/search_rule.py`, `docs/pilot_evolve6.py`,
    `docs/run_evolve6.py`, `docs/make_evolve6.py`, `docs/explore_evolve6.py`,
    `docs/extra_evolve6.py`), a diary page of each hive in Turkish and
    English, the pilot of five rounds and the study planned before its runs
    (11 arms in 100 fresh hives, a row of measures for each of the 1100 runs
    in `data/evolve6/`), and five test files (section 5.4).
  - **The paper's fourth version** ([paper/](paper/)), which adds evolve-6 to
    what the third version reported.

- **After `v2.2.0`**, on this page and not yet in a release: evolve-7, stage 2, beings that know themselves
  ([docs/EVOLVE7.md](docs/EVOLVE7.md), section 3.7), and its part D, what others say ([docs/MIRRORS.md](docs/MIRRORS.md)): two new
  programs (`selves.py`, `mirrors.py`), what the diary says of them, twelve scripts and their data (`docs/*evolve7.py`,
  `docs/*mirrors.py`, `docs/search_doubt.py`, `docs/evolve_doubt.py`, `docs/search_heeding.py`, `docs/see_rest.py`,
  `data/evolve7/`) and four test files, from pull requests [#45](https://github.com/myaslioglu/tesseract/pull/45) to
  [#49](https://github.com/myaslioglu/tesseract/pull/49). And evolve-8, stage 3, a hive that remembers what nobody alive has seen
  ([docs/MEMORY.md](docs/MEMORY.md), section 3.8): one new program (`memory.py`), what the diary says of it, four scripts and their
  data (`docs/*_memory.py`, `data/evolve8/`) and two test files, from pull requests
  [#50](https://github.com/myaslioglu/tesseract/pull/50) and [#51](https://github.com/myaslioglu/tesseract/pull/51).

If you use this code, please cite the software. Versions since 2.1.0 have
their own DOI at Zenodo, and there is a concept DOI,
[10.5281/zenodo.23831806](https://doi.org/10.5281/zenodo.23831806), that
stands for every version and resolves to the newest.

- Version 1 (the paper's first version), the world that deepens and the
  paper's second version: versions 1.0.0, 2.0.0 and 2.0.1, by their tags.
- The three studies since and the paper's third version: version 2.1.0,
  [10.5281/zenodo.25315281](https://doi.org/10.5281/zenodo.25315281).
- evolve-6, stage 1, and the paper's fourth version: version 2.2.0,
  [10.5281/zenodo.25576456](https://doi.org/10.5281/zenodo.25576456).

GitHub's *Cite this repository* button reads [CITATION.cff](CITATION.cff),
which names version 2.2.0.

```bibtex
@software{yaslioglu_tesseract_2026,
  author  = {Ya{\c{s}}l{\i}o{\u{g}}lu, Muhsin Murat},
  title   = {Tesseract: self-replicating code organisms that evolve their own attention layers},
  year    = {2026},
  version = {1.0.0},
  url     = {https://github.com/myaslioglu/tesseract/tree/v1.0.0}
}

@software{yaslioglu_tesseract_v2_2026,
  author  = {Ya{\c{s}}l{\i}o{\u{g}}lu, Muhsin Murat},
  title   = {Tesseract: self-replicating code organisms that evolve their own attention layers},
  year    = {2026},
  version = {2.0.0},
  url     = {https://github.com/myaslioglu/tesseract/tree/v2.0.0}
}

@software{yaslioglu_tesseract_v201_2026,
  author  = {Ya{\c{s}}l{\i}o{\u{g}}lu, Muhsin Murat},
  title   = {Tesseract: self-replicating code organisms that evolve their own attention layers},
  year    = {2026},
  version = {2.0.1},
  url     = {https://github.com/myaslioglu/tesseract/tree/v2.0.1},
  note    = {Includes the second version of the paper}
}

@software{yaslioglu_tesseract_v210_2026,
  author  = {Ya{\c{s}}l{\i}o{\u{g}}lu, Muhsin Murat},
  title   = {Tesseract: self-replicating code organisms that evolve their own attention layers},
  year    = {2026},
  version = {2.1.0},
  doi     = {10.5281/zenodo.25315281},
  url     = {https://github.com/myaslioglu/tesseract},
  note    = {Includes the third version of the paper}
}

@software{yaslioglu_tesseract_v220_2026,
  author  = {Ya{\c{s}}l{\i}o{\u{g}}lu, Muhsin Murat},
  title   = {Tesseract: self-replicating code organisms that evolve their own attention layers},
  year    = {2026},
  version = {2.2.0},
  doi     = {10.5281/zenodo.25576456},
  url     = {https://github.com/myaslioglu/tesseract},
  note    = {Includes the fourth version of the paper}
}
```

The paper is in [paper/](paper/) ([PDF](paper/tesseract.pdf)). Its fourth
version (December 2026) adds evolve-6; its third version (December 2026) adds
the single-brain study, the ranking study and evolve-4; its second version
(November 2026), which reports the first three
steps, went out with release 2.0.1; its first version is on
[`archive/v1-paper`](https://github.com/myaslioglu/tesseract/tree/archive/v1-paper).
MIT licensed.

## References

- Alchian, A. A. (1950). Uncertainty, evolution, and economic theory.
  *Journal of Political Economy*, 58(3), 211–221.
- Chen, T., Goodfellow, I., and Shlens, J. (2016). Net2Net: accelerating
  learning via knowledge transfer. *ICLR 2016*.
- Elhage, N., et al. (2021). A mathematical framework for transformer
  circuits. *Transformer Circuits Thread*.
- Gomulkiewicz, R., and Holt, R. D. (1995). When does evolution by natural
  selection prevent extinction? *Evolution*, 49(1), 201–207.
- Hannan, M. T., and Freeman, J. (1977). The population ecology of
  organizations. *American Journal of Sociology*, 82(5), 929–964.
- Hinton, G. E., and Nowlan, S. J. (1987). How learning can guide evolution.
  *Complex Systems*, 1(3), 495–502.
- Jaderberg, M., et al. (2017). Population based training of neural networks.
  arXiv:1711.09846.
- Kingman, J. F. C. (1982). The coalescent. *Stochastic Processes and their
  Applications*, 13(3), 235–248.
- Kinniment, M., et al. (2023). Evaluating language-model agents on realistic
  autonomous tasks. arXiv:2312.11671.
- McCloskey, M., and Cohen, N. J. (1989). Catastrophic interference in
  connectionist networks: the sequential learning problem. *Psychology of
  Learning and Motivation*, 24, 109–165.
- Nelson, R. R., and Winter, S. G. (1982). *An Evolutionary Theory of Economic
  Change*. Belknap Press of Harvard University Press.
- Nosek, B. A., Ebersole, C. R., DeHaven, A. C., and Mellor, D. T. (2018). The
  preregistration revolution. *PNAS*, 115(11), 2600–2606.
- Ofria, C., and Wilke, C. O. (2004). Avida: a software platform for research
  in computational evolutionary biology. *Artificial Life*, 10(2), 191–229.
- Olsson, C., et al. (2022). In-context learning and induction heads.
  arXiv:2209.11895.
- Ray, T. S. (1991). An approach to the synthesis of life. In C. G. Langton et
  al. (eds.), *Artificial Life II*, 371–408. Addison-Wesley.
- Sanford, C., Hsu, D., and Telgarsky, M. (2024). Transformers, parallel
  computation, and logarithmic depth. *ICML 2024*. arXiv:2402.09268.
- Wang, R., Lehman, J., Clune, J., and Stanley, K. O. (2019). Paired
  open-ended trailblazer (POET): endlessly generating increasingly complex and
  diverse learning environments and their solutions. arXiv:1901.01753.
