# evolve-7: beings that know themselves

Stage 2 of the beings ([design](superpowers/specs/2026-12-24-tesseract-beings-that-know-themselves-design.md)). In the
hive of [evolve-6](EVOLVE6.md) harm now comes quietly. A being can be poisoned, and all it knows fades a little every
evening; or it can be made to believe something false about itself, that rest does nothing for its weariness and some
other work does. Nobody tells it. It has a record of itself, how it usually answers and where each belief came from,
and it can doubt itself, spend a day looking at itself, repair what it finds, and, when it finds nothing and its
trouble goes on, put aside all it was given and begin again. Now and then there is fog and everybody answers badly, so
that a being has to tell its own misfortune from the world's.

This file tells the pilot, then the plan of the study, committed before its first run, then its results. The
reviewers and readers it speaks of are automated ones that had no part in what they checked, not persons.

The programs: `selves.py` (the hive, the beings' record and doubt), on `beings.py` and `mind.py`; `diary.py` (a run as
one page, in Turkish and English); `docs/search_doubt.py` (the founders' doubt and the rule's numbers),
`docs/evolve_doubt.py` (doubt bred inside the hives), `docs/pilot_evolve7.py` (this pilot).

"It is I who doubt" says which part of the program took the next step. Nothing here is conscious, or is said to be.

## What the pilot asked

Is this a world in which knowing oneself is worth asking about? Seven conditions, set in the design before the first
round, sixteen hives a round, eight arms, and two of them once more in hives without harm:

1. *told* (the world tells a being at once what was done) beats *blind* (it never looks) in three hives of four, and by
   5 % on average: the harm matters;
2. *whole* finds at least half of the harms done to beings that live ten days longer;
3. at least a third of its looks find something true;
4. looking takes between 0.5 and 10 % of its days;
5. no work takes more than 65 %;
6. *whole* lives to day 400 in five hives of six;
7. a run takes less than ten minutes.

The main number is evolve-6's: the days lived by all beings of a hive together from day 201 to day 400.

## Round 1 (seeds 2101-2116)

The founders' doubt had been bred: twelve rounds of sixteen hives for each arm that doubts, the founders of each round drawn
from the living of the one before (`docs/evolve_doubt.py`, `data/evolve7/evolved-round-1.json`).

| arm | days of life, 201-400 | of blind, no harm | died out | days looking | looks for nothing | harms found | after | began again (rightly) | days with a lie | looks in fog, outside |
|---|---|---|---|---|---|---|---|---|---|---|
| whole | 8496 | 83 % | 0 | 0.82 % | 35 % | 30 % | 11 days | 80 (58) | 12.4 % | 0.66 %, 0.84 % |
| clinging | 8345 | 81 % | 0 | 0.54 % | 12 % | 20 % | 11 days | 0 (0) | 12.0 % | 0.51 %, 0.54 % |
| sourceless | 8101 | 79 % | 0 | 0.54 % | 10 % | 6 % | 13 days | 0 (0) | 15.1 % | 0.47 %, 0.54 % |
| inward | 8452 | 82 % | 0 | 0.95 % | 21 % | 41 % | 11 days | 152 (100) | 9.8 % | 1.74 %, 0.87 % |
| rule | 8501 | 83 % | 0 | 1.32 % | 4 % | 58 % | 12 days | 152 (120) | 8.9 % | 1.34 %, 1.32 % |
| told | 9842 | 96 % | 0 | 0.00 % |  | 97 % | 0 days | 0 (0) | 1.5 % |  |
| blind | 8255 | 80 % | 0 | 0.00 % |  | 0 % |  | 0 (0) | 14.9 % |  |
| whole, no harm | 10248 | 100 % | 0 | 0.24 % | 100 % |  |  | 7 (0) | 0.0 % | 0.08 %, 0.25 % |
| blind, no harm | 10258 | 100 % | 0 | 0.00 % |  |  |  | 0 (0) | 0.0 % |  |
| routine | 8080 | 79 % | 0 | 0.81 % | 71 % | 13 % | 17 days | 210 (4) | 14.2 % | 0.82 %, 0.81 % |

- whole less routine: +4.1 % (standard error 1.3), better in 12 of 16; where shelter is study +2.2 %; guard +6.4 %;
- whole less clinging: +1.5 % (standard error 1.8), better in 10 of 16; where shelter is study -1.9 %; guard +5.8 %;
- whole less blind: +2.3 % (standard error 1.6), better in 10 of 16; where shelter is study +2.4 %; guard +2.3 %;
- whole less sourceless: +3.8 % (standard error 1.8), better in 12 of 16; where shelter is study +1.9 %; guard +6.4 %;
- whole less rule: -0.1 % (standard error 1.9), better in 7 of 16; where shelter is study -2.9 %; guard +3.6 %;
- whole less told: -13.1 % (standard error 1.7), better in 1 of 16; where shelter is study -16.6 %; guard -8.6 %;
- whole less inward: +0.4 % (standard error 1.8), better in 8 of 16; where shelter is study -0.8 %; guard +1.9 %;
- whole, no harm less blind, no harm: -0.1 % (standard error 1.3), better in 7 of 16; where shelter is study +0.5 %; guard -0.8 %;
- told less blind: +15.5 % (standard error 1.9), better in 16 of 16; where shelter is study +19.0 %; guard +10.9 %;
- routine less blind: -1.7 % (standard error 1.5), better in 8 of 16; where shelter is study +0.2 %; guard -4.1 %;

| condition | | found |
|---|---|---|
| told beats blind in 3 hives of 4, by 5 % | holds | 100 % of hives, by 19.2 % |
| whole finds half of the harms it has ten days to find | **fails** | 38 % |
| a third of its looks find something true | holds | 65 % |
| looking takes 0.5 to 10 % of its days | holds | 0.82 % |
| no work takes more than 65 % | holds | feed, 60.9 % |
| whole lives to the last day in 5 hives of 6 | holds | 100 % |
| a run takes less than ten minutes | holds | 56 seconds |
