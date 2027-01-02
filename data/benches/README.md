# data/benches

What was measured on the benches of evolve-10 and of evolve-13, 15, 16 and 17: the numbers alone. The sentences, the riddles and the programs that they
are about belong to [the core of Tesseract](../../docs/CORE.md) and are not in this repository; what they are like, and what came of them, stands in
[docs/BETTER.md](../../docs/BETTER.md) and [docs/CODE.md](../../docs/CODE.md). Each file is plain JSON and says in `what` what it holds.

| file | what it holds |
|---|---|
| `evolve10-nights.json` | four hives, four nights each: what the promise of each night brought on the scale, and whether it was proven |
| `evolve10-last-exams.json` | the books after the last night: whole, with one sentence taken out, and carried by half of the beings |
| `evolve10-spread.json` | how many beings carried each sentence, evening by evening |
| `evolve10-nothing-worth.json` | forty sentences with a hundredth of the strength, weighed like a promise |
| `evolve13-nights.json` | nights of three hives that learn to write programs, and the exam after each (evolve-13 and the two forms of evolve-16) |
| `evolve13-exams.json` | the exams at equal effort, hive by hive, arm by arm, two lots each (evolve-13, 15 and 16) |
| `evolve13-worth-of-recall.json` | what a program for one of their own crafts is worth to the beings |
| `evolve17-nights.json` | two hives for eight nights: the exam after each |
| `evolve17-sixty-riddles.json` | sixty riddles of a person's kind: right, wrong and nothing, by day, after a night, and in each way of telling that was tried |
| `evolve17-between.json`, `evolve17-sense.json` | what was tried last, and not built |

`python3 paper/make_figure_hives.py` draws the paper's figure of the sixteen nights from the first of them. evolve-14, a hive that knows its machine, has no
file of its own: its numbers stand in [docs/MACHINE.md](../../docs/MACHINE.md).
