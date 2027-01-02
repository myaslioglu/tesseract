<h1 align="center">Tesseract</h1>

<p align="center"><b>Small digital beings that evolve, learn from each other, and have to prove what they find.</b></p>

<p align="center">
  <a href="https://doi.org/10.5281/zenodo.23831806"><img src="https://zenodo.org/badge/DOI/10.5281/zenodo.23831806.svg" alt="DOI 10.5281/zenodo.23831806, all versions"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-all%20rights%20reserved-lightgrey.svg" alt="All rights reserved"></a>
  <a href="paper/tesseract.pdf"><img src="https://img.shields.io/badge/paper-PDF-b31b1b.svg" alt="Paper (PDF)"></a>
  <a href="CITATION.cff"><img src="https://img.shields.io/badge/cite-CITATION.cff-green.svg" alt="How to cite"></a>
</p>

<p align="center">
  <a href="https://myaslioglu.github.io/tesseract/"><img src="docs/media/tesseract-film-preview.gif" width="640" alt="From the film: in a storm a small cube-shaped being sits down to study, and the attacks bounce off its shelter; what it found out is handed down from child to child, for ten generations"></a>
</p>

<p align="center">
  <b>The film:</b> <a href="https://myaslioglu.github.io/tesseract/">three minutes</a>, in English and Türkçe. Or four pages with pictures:
  <a href="docs/media/tesseract-summary-en.pdf">English</a>, <a href="docs/media/tesseract-ozet-tr.pdf">Türkçe</a>.<br>
  Its stories come from three real runs (<a href="docs/film/README.md">how it was made</a>).
</p>

## What it is, and what it is for

Tesseract is a research project in artificial life. It began with programs that copy themselves: files that carry their own genome,
earn their energy on the edge of the Mandelbrot set and, in the second of their two worlds, hand on to their children a small
transformer that can grow a layer without forgetting. From there it went on to *hives*: thirty to fifty small beings, each with genes,
beliefs and three little brains, that choose every day what to do, learn from one another what helps, find out that something was done
to them, and live by what nobody in the hive has seen. In its last steps a hive looks for better ways to live by itself, and has to
prove them on copies of itself before anything changes its life.

It is a place to ask questions in worlds small enough to be looked through. When does evolution add anything to learning? What can a
being know that its instinct cannot tell it? What is a memory worth, and what does it cost when the world has changed? And how can
something that searches for improvements be held to proof? Each question was put as an experiment, the later ones by a plan that was
fixed before the first run, and the reports tell what did not hold as plainly as what did.

Nothing here is conscious, or is said to be. When a being "doubts" or "is tired", that names a number that the program keeps.

**Türkçe.** Tesseract bir yapay yaşam araştırmasıdır. Küçük beyinli küçük varlıklar bir kovanda yaşar; her gün ne yapacaklarını
kendileri seçer, neyin işe yaradığını birbirlerinden öğrenir, kendilerine bir şey yapıldığını fark eder ve hiçbirinin görmediği bir
tehlikeyi anlatılanlardan bilirler. Geceleri kovan bilmece çözerek küçük programlar yazmayı öğrenir, daha iyi yaşamanın yollarını
kendi kopyalarında dener; bulduğu hiçbir şey, kanıtlanmadan ve sahibi "evet" demeden yaşayan kovana girmez. Bu depoda sistemin nasıl
çalıştığı, raporlar, ölçülen veriler, makale, film ve ilk sürümlerin programları var. Çekirdek, yani evolve-6 ve sonrasının
programları yazarındır ve gizli tutulur. Varlıklar canlı değildir, hiçbir şey hissetmez. Filmin ve dört sayfalık özetin Türkçesi yukarıda.

## How it works

### Programs that copy themselves

These are the first versions, and their programs are here. An organism is a file. In one world ([`world.py`](world.py)) its genome is
an arithmetic expression: the file reads its own source, solves a small task to earn energy, and writes a mutated copy of itself. In
the other ([`world_net.py`](world_net.py)) the genome is a small transformer with its weights and a memory of what it has seen. A child
starts with what its parent has learned, and a mutation can give it a new attention layer that changes nothing until it has learned
something ([`pill.py`](pill.py)). How much a place yields is read from the Mandelbrot set, and only its edge is rich. Who ends with too
little leaves no children; some hunt, and take a neighbour's code or brain. Later an attacker comes that keeps growing, and the organisms
carry a defence that they hand on to their children, and sideways to others ([`immune_world.py`](immune_world.py)).

<p align="center"><img src="docs/img/colony.gif" width="480" alt="Eighty generations of self-replicating programs drifting along the boundary of the Mandelbrot set; early generations teal, late ones gold"></p>

> **Not malware.** Organisms live in one folder, rewrite nothing but their own genome, open no network connection, and run under limits of
> time and memory. None does anything until somebody starts its world. (Only the runner `world_net.py`, which is no organism, can fetch a book
> to learn from, when it is asked to with `--net`.)

### A being's day

```mermaid
%%{init: {"flowchart": {"rankSpacing": 30, "nodeSpacing": 34, "wrappingWidth": 260}}}%%
flowchart TB
    S["<b>It senses</b><br/>its body, the food, the hive"] --> N["<b>It needs</b><br/>felt through drives<br/>that have evolved"]
    N --> C(["<b>It chooses</b><br/>need times belief"])
    B["<b>It believes</b><br/>which work helps<br/>against which need"] --> C
    C --> W["<b>It does one work</b><br/>feed, study, guard, repair,<br/>help, breed or rest"]
    W -- "what came of it" --> B
    W -- "alarms and stories:<br/>what I did, and<br/>whether it helped" --> O["<b>The others learn</b><br/>and its children are<br/>born believing it"]
    W -. "a trouble that<br/>does not pass" .-> D["<b>It doubts</b><br/>and spends a day<br/>looking at itself"]
    D -. "throws out what<br/>is not its own" .-> B
```

A being feels what it senses as needs: hunger, curiosity, danger, hurt, care for others, the urge to breed, weariness, and since
evolve-7 doubt. How strongly it feels each of them lies in its genes, and that has evolved. What helps against a need it *believes*. It is
born with its parent's beliefs, and its days correct them. So its drives say what matters, and experience says what helps. Every choice is
kept with its reason, and a diary can be read from them: "I study: there is danger; I have learned that here studying keeps me safe." It
eats by answering questions of three small crafts, each with a little brain of its own, so what it has learned is what it eats.

Hives are not all alike. In some, standing guard keeps attacks out, in others only studying does, and no being is told. One life is too
short to find that out. So whoever is attacked raises an alarm that says what it had done and whether it helped; children are born believing
what their parents believed; and a danger that returns when all who saw it are dead is told from mouth to mouth, or stands in a book. Now and
then a being is harmed and nobody tells it. Then it is its own doubt that makes it stop and look.

### The hive's night: from a riddle to a yes

```mermaid
%%{init: {"flowchart": {"rankSpacing": 30, "nodeSpacing": 34, "wrappingWidth": 260}}}%%
flowchart TB
    R["<b>A riddle</b><br/>4 9 2 → 9, and 7 3 → 7"] --> F["<b>The search</b><br/>short programs, their children,<br/>thinking back from the answer"]
    F --> K["<b>A program</b><br/>put in order, turn round,<br/>take the first"]
    K -- "one find opens the next" --> F
    L["<b>A sentence</b><br/>when the evenings redden,<br/>study"]
    K -- "if it does a work<br/>of the hive's own" --> P["<b>The scale</b><br/>new copies of the hive<br/>live with it and without"]
    L --> P
    P -- "no gain, or some<br/>die younger" --> X["it falls"]
    P -- "proven" --> O(["<b>The owner</b><br/>is asked in the morning"])
    O -- "no" --> Z["it stays out"]
    O -- "yes" --> H["<b>The living hive</b><br/>takes it up, and it goes<br/>from mouth to mouth"]
```

At night the leader, the being with the largest head, looks for something better, in two small languages in which nothing can go wrong and
nothing can reach out of the hive. A *sentence* pulls at what a being does on a morning: `red study`, when the evenings redden, study. A
*program* makes one row of numbers out of another: `x order turn first` puts them in order, turns them round and takes the first, which is
the largest. The hive learns to write programs from riddles, as children practise on sums, for two of the three crafts by which its beings
eat are riddles of this kind.

What looks best is not yet proven. For that there is a scale, and the leader has no hand in it: copies of the hive that nobody has used live on
under storms and hungers that nobody knows, each beside the same copy without the find. The gain has to lie above nothing over 110 days
and over 600, and the beings may not die younger for it. On the bench six of sixteen promises fell here, two of them although the hive
as a whole had lived more. And what was proven changes nothing before the owner has said yes. A word takes it out again.

### The house and the seed

```mermaid
%%{init: {"flowchart": {"rankSpacing": 34, "nodeSpacing": 34, "wrappingWidth": 260, "subGraphTitleMargin": {"top": 6, "bottom": 20}}}}%%
flowchart TB
    O["<b>The owner</b><br/>asks why, gives riddles,<br/>says yes or no"] <--> H
    subgraph M["the owner's computer"]
        E["<b>Five numbers<br/>a minute</b><br/>how busy it is"] --> H["<b>The living hive</b><br/>three of its days<br/>on each of the owner's"]
        H <-- "at night" --> C["<b>A closed room</b><br/>copies of the hive:<br/>no network, no files"]
    end
    H -- "every night" --> S["<b>The seed</b>, a small locked file<br/>the hive's number, its programs,<br/>all that was ever done to it"]
    S -- "seven words that<br/>only the owner has" --> A["<b>The same hive again</b><br/>it lives its life anew,<br/>to the last digit"]
```

One hive can live on its owner's computer: that is the *house*. The owner calls a being by its name and asks it why it did what it did. It
answers from its own record, in Turkish sentences that are made by written rules, and says so when it does not know; no language model speaks
for it. The house reads five numbers of the machine, how busy it is and the like, and does its own work in the hours in which it disturbs least.

The *seed* (in the reports: the grain) is the way back for a hive that was deleted. The hive is not in it. In it is what a hive is lived by: its
number, its programs, and everything that was ever done to it from outside, each with its day. Out of that it lives its life again, a year in some
ten minutes, and is the same hive to the last digit, on another machine too. Nothing comes back by itself, nothing is copied anywhere, and there is
never more than one of it.

## What was found, and what did not hold

| step | what was found | what did not hold, or is not shown | report |
|---|---|---|---|
| a world that deepens (version 2) | when the task asks for more depth, evolving populations recover in 6 of 20 runs, random survival in none (p = 0.010) | a single brain born with the right depth recovers in all 20 | [EVOLVE2](docs/EVOLVE2.md), [EVOLVE3](docs/EVOLVE3.md), [WORLD](docs/WORLD.md) |
| one brain that grows; the ranking | one brain that adds a layer when it stalls is not told apart from the whole population | nor is a more reliable score from the old one; these tests see large effects only | [SINGLE_BRAIN](docs/SINGLE_BRAIN_STUDY.md), [RANKING](docs/RANKING_STUDY.md) |
| evolve-4: a defence passed sideways | breached by 52 % of attacks; who only inherits it by 79 % (p = 0.00003) | in 10 of the 20 runs a forger poisoned the same channel, and the defence collapsed | [EVOLVE4](docs/EVOLVE4.md) |
| evolve-6: beings that choose | hives that learn have 29 % more days of life than by instinct alone where instinct is wrong, 5 % where it is right | they are not told apart from a simple rule written by hand | [EVOLVE6](docs/EVOLVE6.md) |
| evolve-7: beings that know themselves | to look at oneself when one doubts brings 9.6 % more days than to look as often by lot | a rule of two lines does 2.1 % better; others' words add nothing that can be told apart to doubt of one's own | [EVOLVE7](docs/EVOLVE7.md), [MIRRORS](docs/MIRRORS.md) |
| evolve-8: a hive that remembers | what birth hands on brings 24.8 % more days than forgetting, a book 11.5 % more than stories | when the world has changed a book costs 42.9 % against forgetting, for sixty days | [MEMORY](docs/MEMORY.md) |
| evolve-9: a being that talks | of 7337 beings that heard "you have changed" 93.4 % looked at themselves within three days | whether that is worth anything to them is not known | [TALK](docs/TALK.md) |
| evolve-10: a hive that betters itself | with the sentences proven on the scale copies live 38 to 52 % more days | most of it comes from one pair that had been known before; what the leader cares about finds no more than lot | [BETTER](docs/BETTER.md) |
| evolve-11: a life lived again | six hives, a year each, the same on every day on two other arithmetics | that the shorter numbers which this needs cost no more than 8 % of their days over 600 days: asked twice, not shown | [AGAIN](docs/AGAIN.md) |
| evolve-13, 15, 16, 17: writing programs | what a hive has learned solves 15 to 27 % more new riddles at equal effort, and it found a program for a craft of its own | a fifth had been asked for; after a night or two it stands still; words, play and riddles of its own brought little or nothing, and were left out | [CODE](docs/CODE.md) |
| evolve-14: knowing its machine | 85 of 100 hours of its work fall into the quietest third of the day, with fixed nights 75 | the day on which a disk is full it says rightly for 7 disks of 10; 8 were asked for | [MACHINE](docs/MACHINE.md) |

Much of this follows from how the worlds were built, and the reports say what does. From evolve-9 on it is engineering, tried on benches; nothing
was measured in a living house. The readers, writers and players that the reports speak of are automated ones, not persons. The
[paper](paper/tesseract.pdf) tells all of it in one piece.

## What is here, and what is not

| where | what |
|---|---|
| [`docs/`](docs/) | a report for each step: how it is built, what was asked, what came of it and what was broken on the way; and the scripts that make the tables out of the data |
| [`paper/`](paper/) | the paper, in its fifth version, with its source and figures |
| [`docs/film/`](docs/film/), [`docs/media/`](docs/media/), [`docs/site/`](docs/site/) | the film, the four pages, and the page that shows them |
| `world.py`, `fractal.py`, `world_net.py`, `pill.py`, `spore.py`, `immune.py`, `immune_world.py` | the programs of the first versions, up to evolve-4. The spore is an organism in a single file that needs nothing but Python |
| [`data/`](data/) | the records of their runs; a row of measures for each of the 12,100 runs of evolve-6 to evolve-8; and in [`data/benches/`](data/benches/) the numbers of the benches |
| [`tests/`](tests/) | tests of the programs, and of the tables that the reports take from the data |
| [`gate/`](gate/README.md) | a tool of its own that grew out of evolve-4: a gatekeeper for its owner's machines |

### The core

Not here are the programs from evolve-6 on, 64 of them with some 25,000 lines: the mind and the day of a being, what others say to it, the
sentences with the leader that looks for them and the scale that proves them, the language in which a hive writes programs, the riddles and
the books that it filled, the talk in Turkish, and the house with the seed and the eyes for the machine. They are the core of Tesseract; it
is the author's and is kept private. [docs/CORE.md](docs/CORE.md) says of each part what it is for, what goes in and what comes out, how
large it is and where one can read what was measured of it, and what follows from all this for a reader: the tables can be checked here, the
later hives cannot be run again.

## Running what is here

To run the programs, ask the author first (see the licence). They need Python 3.10 or newer.

```bash
# an organism in one file: gradients, learning, a child; it needs nothing but Python
python3 spore.py --selftest

pip install numpy pillow matplotlib

# programs that evolve on the edge of the Mandelbrot set, and their picture (into output/)
python3 world.py --gens 80 --K 60
python3 fractal.py

# small transformers that evolve: about 6 minutes
python3 world_net.py --gens 12 --K 12 --steps 800

# the same in a world that deepens: about 40 minutes on one core
python3 world_net.py --gens 30 --eras 3,12,15 --momentum 0.9 --arch-mu 0.3 \
  --max-layers 6 --rank score

# the tests, tables and figures of a study out of its rows; the other docs/make_*.py do it for theirs
python3 docs/make_evolve6.py

# the tests of what is here: a few minutes
python3 -m unittest discover -s tests
```

## How to cite

This is version 2.3.1, [10.5281/zenodo.25896947](https://doi.org/10.5281/zenodo.25896947); GitHub's *Cite this repository* button reads
[CITATION.cff](CITATION.cff). The DOI [10.5281/zenodo.23831806](https://doi.org/10.5281/zenodo.23831806) stands for all versions. Those before
this one have records of their own at Zenodo, which are closed: 2.3.0 ([10.5281/zenodo.25890230](https://doi.org/10.5281/zenodo.25890230)), 2.2.0
([10.5281/zenodo.25576456](https://doi.org/10.5281/zenodo.25576456)) and 2.1.0
([10.5281/zenodo.25315281](https://doi.org/10.5281/zenodo.25315281)).

```bibtex
@software{yaslioglu_tesseract_v231_2027,
  author  = {Ya{\c{s}}l{\i}o{\u{g}}lu, Muhsin Murat},
  title   = {Tesseract: self-replicating code organisms that evolve their own attention layers},
  year    = {2027},
  version = {2.3.1},
  doi     = {10.5281/zenodo.25896947},
  url     = {https://github.com/myaslioglu/tesseract},
  note    = {Includes the fifth version of the paper}
}
```

## Licence

All rights reserved ([LICENSE](LICENSE)). The repository is there to be read, and it may be cited and quoted with its source. Any other use, copying
and running the programs among them, needs the author's written permission beforehand. The letters of the film and of its page are Baloo 2, under the
SIL Open Font License ([docs/film/fonts/OFL.txt](docs/film/fonts/OFL.txt)).

Muhsin Murat Yaşlıoğlu, Istanbul University, School of Business.
