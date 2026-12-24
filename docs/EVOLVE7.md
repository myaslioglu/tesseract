# evolve-7: beings that know themselves

Stage 2 of the beings ([design](superpowers/specs/2026-12-24-tesseract-beings-that-know-themselves-design.md)). In the
hive of [evolve-6](EVOLVE6.md) harm now comes quietly. A being can be poisoned, and all it knows fades a little every
evening; or it can be made to believe something false about itself, that rest does nothing for its weariness and some
other work does. Nobody tells it. It has a record of itself, how it usually answers and where each belief came from,
and it can doubt itself, spend a day looking at itself, repair what it finds, and, when it finds nothing and its
trouble goes on, put aside all it was given and begin again. Now and then there is fog and everybody answers badly, so
that a being has to tell its own misfortune from the world's; and some nights rest does not come, so that a trouble that
does not pass may be no more than bad luck.

**In short,** from two hundred fresh hives and a plan fixed before the first run, in per cent of the days a hive lives that is
never harmed: A being's own signs tell it when to look at itself; that is worth 9.6 % over looking, and beginning again, as
often by lot, which is worth nothing. Beginning again from doubt is worth 6.8 % to beings that do not know where their
beliefs come from, and 1.4 %, barely told from chance, to beings that do. A rule of two lines, written by hand, does better
than doubt by 2.1 %. Beyond the plan: the two abilities stand in for each other; and life by itself frees hardly anybody of a
lie about itself that it was born with, for who believes that rest is useless does not try it.

This file tells the pilot, then the plan of the study, committed before its first run, then its results. The
reviewers and readers it speaks of are automated ones that had no part in what they checked, not persons.

The programs: `selves.py` (the hive, the beings' record and doubt), on `beings.py` and `mind.py`; `diary.py` (a run as
one page, in Turkish and English); `docs/search_doubt.py` (the founders' doubt and the rule's numbers),
`docs/evolve_doubt.py` (doubt bred inside the hives), `docs/pilot_evolve7.py` (the pilot), `docs/run_evolve7.py` and
`docs/make_evolve7.py` (the study), `docs/explore_evolve7.py` (what was looked at beyond its plan).

"It is I who doubt" says which part of the program took the next step. Nothing here is conscious, or is said to be.

## What the pilot asked

Is this a world in which knowing oneself is worth asking about? Seven conditions, set in the design before the first
round, sixteen hives a round, every arm, and two of them once more in hives without harm:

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

What it showed, sixteen hives, not a study:

- **The harm matters and can be found,** but *whole* found too little of it. Bred inside the hives, its doubt at its fullest
  weighed 0.64 beside a hunger or a weariness of up to 1: a being that was sure something was wrong with it went to eat all
  the same. On sixteen tuning hives the bred doubt gave 3.5 % more days of life than *blind*, one strong set of genes the same
  for all 9.6 %.
- Of 80 beings that began again, 22 had never been deceived. They had been weary for days because they were too hungry to rest.

## What was changed after round 1, and why

Tried on seeds 1901-1916 and 2031-2060.

- **The founders' doubt is searched for, not bred,** for each arm with the same effort: 64 settings in six hives, the best
  eight in sixteen more (`data/evolve7/ancestors-rounds-2-3.json`). *Whole* and *sourceless* found much the same: doubt
  little for bad answers, much for a trouble that does not pass, and repair at once; *clinging* heeds bad answers four times
  as much. Begun from the best founders of *whole*, twelve rounds of breeding kept their doubt about as strong as it was
  (weight 1.6 to 1.7, threshold 0.20 to 0.18), and in 24 hives the bred lived 34 days fewer than those they came from
  (standard error 125): no difference. Evolution can hold a strong doubt; from random beginnings it had not found it in that
  time (`data/evolve7/bred-from-best.json`).
- **Trouble counts only when something was done about it:** on a day on which the being did what it believes takes its
  weariness away, or could not. Of the next 248 that began again 247 carried a lie. (As the world then was it could hardly be
  otherwise: see the review below.)
- **Lies come twice as often as poison,** 1/60 a day, and doubt may begin after two vain days instead of three. Beginning
  again was worth 1.0 % on thirty hives before (standard error 1.3), and 1.5 % after (1.3).

Before round 1, on the same tuning hives, two things had been added that the design did not see: how strongly a being feels
what it has found is a gene of its own (stage 1 left beings that hardly feel hurt), and doubt may weigh twice as much as any
other need.

## Round 2 (seeds 2201-2216)

| arm | days of life, 201-400 | of blind, no harm | died out | days looking | looks for nothing | harms found | after | began again (rightly) | days with a lie | looks in fog, outside |
|---|---|---|---|---|---|---|---|---|---|---|
| whole | 9001 | 81 % | 0 | 1.29 % | 2 % | 59 % | 9 days | 228 (227) | 13.1 % | 1.28 %, 1.29 % |
| clinging | 8691 | 78 % | 0 | 3.69 % | 39 % | 77 % | 7 days | 0 (0) | 13.0 % | 3.02 %, 3.75 % |
| sourceless | 7929 | 71 % | 0 | 4.56 % | 2 % | 18 % | 12 days | 0 (0) | 25.1 % | 4.58 %, 4.56 % |
| inward | 8919 | 80 % | 0 | 1.91 % | 19 % | 67 % | 9 days | 216 (216) | 13.2 % | 3.44 %, 1.75 % |
| rule | 9264 | 83 % | 0 | 2.10 % | 13 % | 77 % | 8 days | 880 (263) | 9.8 % | 2.14 %, 2.10 % |
| told | 10506 | 94 % | 0 | 0.00 % |  | 100 % | 0 days | 0 (0) | 1.7 % |  |
| blind | 7648 | 69 % | 0 | 0.00 % |  | 0 % |  | 0 (0) | 29.4 % |  |
| whole, no harm | 11154 | 100 % | 0 | 0.01 % | 100 % |  |  | 0 (0) | 0.0 % | 0.00 %, 0.01 % |
| blind, no harm | 11120 | 100 % | 0 | 0.00 % |  |  |  | 0 (0) | 0.0 % |  |
| routine | 7555 | 68 % | 0 | 1.33 % | 65 % | 22 % | 15 days | 1675 (57) | 24.0 % | 1.31 %, 1.34 % |

- whole less routine: +13.0 % (standard error 2.0), better in 15 of 16; where shelter is study +11.5 %; guard +15.0 %;
- whole less clinging: +2.8 % (standard error 1.8), better in 10 of 16; where shelter is study +1.3 %; guard +4.7 %;
- whole less blind: +12.2 % (standard error 1.7), better in 15 of 16; where shelter is study +14.1 %; guard +9.7 %;
- whole less sourceless: +9.6 % (standard error 1.7), better in 16 of 16; where shelter is study +7.2 %; guard +12.7 %;
- whole less rule: -2.4 % (standard error 2.5), better in 5 of 16; where shelter is study -2.3 %; guard -2.4 %;
- whole less told: -13.5 % (standard error 1.7), better in 0 of 16; where shelter is study -15.5 %; guard -11.0 %;
- whole less inward: +0.7 % (standard error 1.5), better in 9 of 16; where shelter is study +0.2 %; guard +1.4 %;
- whole, no harm less blind, no harm: +0.3 % (standard error 1.5), better in 9 of 16; where shelter is study -0.9 %; guard +1.9 %;
- told less blind: +25.7 % (standard error 2.0), better in 16 of 16; where shelter is study +29.6 %; guard +20.7 %;
- routine less blind: -0.8 % (standard error 1.7), better in 6 of 16; where shelter is study +2.7 %; guard -5.3 %;

| condition | | found |
|---|---|---|
| told beats blind in 3 hives of 4, by 5 % | holds | 100 % of hives, by 37.4 % |
| whole finds half of the harms it has ten days to find | holds | 73 % |
| a third of its looks find something true | holds | 98 % |
| looking takes 0.5 to 10 % of its days | holds | 1.29 % |
| no work takes more than 65 % | holds | feed, 59.0 % |
| whole lives to the last day in 5 hives of 6 | holds | 100 % |
| a run takes less than ten minutes | holds | 46 seconds |

**All seven conditions hold.** One arm was not what the design says: *routine* began again after as large a share of its own
empty looks as *whole*, and as most of its looks find nothing, seven times as often as *whole* (1675 times, 228). That made
it weaker than it should be. It now begins again as often a day as the hive it copies did, and the round was run once more
on fresh hives.

## Round 3 (seeds 2301-2316)

| arm | days of life, 201-400 | of blind, no harm | died out | days looking | looks for nothing | harms found | after | began again (rightly) | days with a lie | looks in fog, outside |
|---|---|---|---|---|---|---|---|---|---|---|
| whole | 9051 | 82 % | 0 | 1.27 % | 1 % | 58 % | 9 days | 223 (223) | 13.3 % | 1.16 %, 1.28 % |
| clinging | 8466 | 77 % | 1 | 3.50 % | 38 % | 76 % | 7 days | 0 (0) | 13.4 % | 2.73 %, 3.58 % |
| sourceless | 8242 | 75 % | 0 | 4.50 % | 3 % | 19 % | 12 days | 0 (0) | 23.7 % | 4.29 %, 4.52 % |
| inward | 9049 | 82 % | 0 | 1.95 % | 20 % | 68 % | 9 days | 243 (243) | 13.8 % | 3.52 %, 1.78 % |
| rule | 9362 | 85 % | 0 | 2.12 % | 13 % | 79 % | 8 days | 856 (246) | 10.0 % | 2.09 %, 2.13 % |
| told | 10499 | 95 % | 0 | 0.00 % |  | 100 % | 0 days | 0 (0) | 1.7 % |  |
| blind | 7719 | 70 % | 0 | 0.00 % |  | 0 % |  | 0 (0) | 27.2 % |  |
| whole, no harm | 11214 | 102 % | 0 | 0.01 % | 100 % |  |  | 0 (0) | 0.0 % | 0.00 %, 0.01 % |
| blind, no harm | 11043 | 100 % | 0 | 0.00 % |  |  |  | 0 (0) | 0.0 % |  |
| routine | 7950 | 72 % | 0 | 1.25 % | 66 % | 20 % | 14 days | 202 (7) | 23.8 % | 1.27 %, 1.25 % |

- whole less routine: +10.0 % (standard error 1.7), better in 15 of 16; where shelter is study +10.3 %; guard +9.2 %;
- whole less clinging: +5.3 % (standard error 4.5), better in 8 of 16; where shelter is study +8.3 %; guard -1.4 %;
- whole less blind: +12.1 % (standard error 2.4), better in 14 of 16; where shelter is study +13.1 %; guard +9.9 %;
- whole less sourceless: +7.3 % (standard error 1.7), better in 13 of 16; where shelter is study +8.1 %; guard +5.6 %;
- whole less rule: -2.8 % (standard error 2.3), better in 6 of 16; where shelter is study -2.8 %; guard -2.9 %;
- whole less told: -13.1 % (standard error 1.6), better in 0 of 16; where shelter is study -14.0 %; guard -11.1 %;
- whole less inward: +0.0 % (standard error 1.3), better in 7 of 16; where shelter is study -0.2 %; guard +0.4 %;
- whole, no harm less blind, no harm: +1.6 % (standard error 1.8), better in 10 of 16; where shelter is study +3.4 %; guard -2.5 %;
- told less blind: +25.2 % (standard error 1.7), better in 16 of 16; where shelter is study +27.1 %; guard +21.0 %;
- routine less blind: +2.1 % (standard error 1.6), better in 9 of 16; where shelter is study +2.7 %; guard +0.7 %;

| condition | | found |
|---|---|---|
| told beats blind in 3 hives of 4, by 5 % | holds | 100 % of hives, by 36.0 % |
| whole finds half of the harms it has ten days to find | holds | 72 % |
| a third of its looks find something true | holds | 99 % |
| looking takes 0.5 to 10 % of its days | holds | 1.27 % |
| no work takes more than 65 % | holds | feed, 59.5 % |
| whole lives to the last day in 5 hives of 6 | holds | 100 % |
| a run takes less than ten minutes | holds | 62 seconds |

**All seven hold again,** and this round was to stand.

## A review before the study, and what was changed after it

An independent reader went through the branch and ran 400-day hives of its own (seeds 50001-50040). Two of the planned
comparisons would have answered other questions than the ones they are named for:

- **Sources and beginning again were mixed.** *Sourceless* could neither know where its beliefs come from nor begin again:
  against a lie it could do nothing. The 7 to 10 % by which *whole* was better were the price of having no remedy, not the
  worth of knowing one's sources. A *sourceless* that may begin again lived 99 days more than *whole* with the same founders
  (standard error 118).
- **Every arm that doubts had founders of its own,** each the best of a search with luck in it. What beginning again is worth
  moved with the founders by as much as the difference asked about: 179 days (126) as planned, -31 (100) when both arms had
  the founders of *whole*, 284 (120) when both had those of *clinging*. The comparison in fog leaned on its founders too.

Therefore:

- **Four arms, two by two.** *Sourceless* may now begin again, and *neither* is what it was before. So the question what
  beginning again is worth is asked twice, of a being that knows its sources and of one that does not.

  | | can begin again | never begins again |
  |---|---|---|
  | knows where its beliefs come from | whole | clinging |
  | does not | sourceless | neither |

- **All who doubt begin with one and the same doubt,** the best of 64 settings on average over these four arms
  (`docs/search_doubt.py`, every try in `data/evolve7/ancestors.json`).

The reader found more, and it was changed too:

- **The second sign could not be wrong.** One day of rest always took enough weariness away, so only the deceived could be
  weary for days on end. That of 223 that began again 223 carried a lie, in round 3, was so by construction, and in hives
  without harm doubt cost nothing for the same reason. Now one night of rest in four mends nothing. A trouble that does not
  pass may be a lie or bad luck, and beginning again can be a mistake.
- **The first sign was nearly silent.** One look of *whole* in twenty was called by fallen answers, and it found 37 % of the
  poison; that it found half of all harms, as the pilot asks, it owed to the lies. Poison now comes as often as lies, each
  1/120 a day for each being, which makes one harm in a life or so. With 1/60 each, whole hives died out in the tuning runs.
  What is found is told for each kind by itself.
- **The rule counted the day of its look and that of its repair as days in vain** and began again though it had just been
  cured. That is why 880 and 856 began again by the rule in rounds 2 and 3, and only some 250 of them carried a lie. A day
  spent on itself no longer counts, and the numbers of the rule were searched for anew.
- **The tests for leaks passed with leaks put in.** In their hives nobody ever looked at itself. They now run the founders of the
  study, demand that looks and repairs happened, and catch the leaks the reader had put in. In the program itself that reader
  found none; a second reader found a very small one later (after round 5).
- **The diary said untrue things** of three kinds of beings: that a seal was broken, which in this world cannot be; that a being
  did not know what the world had just told it; and "it is I who doubt" of one that looked by lot or by rule.

Preparing the new search one more fault was found:

- **Nothing a being lived could move a lie it was born with.** Of weariness only days of rest taught it anything. Standing guard
  against weariness, day after day in vain, taught it nothing. So a child of the deceived held to the end what by the design is
  "a belief like any other, which life may move", and beginning again looked better than it is. Now each day that leaves a
  being as weary as before teaches it that this work did not help. On sixteen tuning hives (seeds 2031-2046) beginning again
  was worth 8.5 % (2.4) to a being without sources before this, and 3.9 % (3.0) after. (Put right after the study: that is a
  difference chance can make, and we had read it as the effect of the change. How far life gets against such a lie stands
  under "What was found, and how soon".)

## Round 4 (seeds 2401-2416)

With founders and a rule searched for in the world as it now was (`data/evolve7/ancestors-round-4.json`). All who doubt
began alike: a bad meal adds 0.05 to doubt for each standard deviation beyond 0.75 by which it falls short, a third day of
trouble in vain adds 0.8; nine tenths of it are left the next day; it is felt from 0.1 up, and at its fullest nearly twice as
strongly as any other need. The rule looks after one meal that brought half of what it should, or after one day of trouble in
vain.

| arm | days of life, 201-400 | of blind, no harm | died out | days looking | looks for nothing | poison found | lies found, shed | began again (rightly) | days with a lie | looks in fog, outside |
|---|---|---|---|---|---|---|---|---|---|---|
| whole | 8256 | 79 % | 1 | 1.49 % | 12 % | 60 % | 88 %, 0 % | 166 (105) | 7.0 % | 1.27 %, 1.51 % |
| clinging | 8815 | 85 % | 0 | 1.59 % | 13 % | 59 % | 91 %, 0 % | 0 (0) | 7.5 % | 1.37 %, 1.61 % |
| sourceless | 8900 | 85 % | 0 | 1.36 % | 15 % | 61 % | 0 %, 98 % | 1912 (1846) | 5.7 % | 1.18 %, 1.37 % |
| neither | 8382 | 80 % | 0 | 2.80 % | 5 % | 52 % | 0 %, 0 % | 0 (0) | 13.5 % | 2.71 %, 2.81 % |
| inward | 8701 | 84 % | 0 | 1.52 % | 18 % | 58 % | 91 %, 0 % | 188 (115) | 6.7 % | 2.57 %, 1.41 % |
| rule | 9025 | 87 % | 0 | 3.04 % | 51 % | 92 % | 100 %, 0 % | 2341 (110) | 4.0 % | 3.52 %, 2.99 % |
| told | 9472 | 91 % | 0 | 0.00 % |  | 100 % | 99 %, 0 % | 0 (0) | 1.2 % |  |
| blind | 7625 | 73 % | 1 | 0.00 % |  | 0 % | 0 %, 0 % | 0 (0) | 15.3 % |  |
| whole, no harm | 10341 | 99 % | 0 | 0.08 % | 100 % |  |  | 66 (0) | 0.0 % | 0.04 %, 0.09 % |
| blind, no harm | 10419 | 100 % | 0 | 0.00 % |  |  |  | 0 (0) | 0.0 % |  |
| routine | 7662 | 74 % | 0 | 1.45 % | 73 % | 30 % | 25 %, 0 % | 161 (5) | 13.6 % | 1.55 %, 1.44 % |

- whole less routine: +5.7 % (standard error 5.6), better in 13 of 16; where shelter is study +3.2 %; guard +9.8 %;
- whole less clinging: -5.4 % (standard error 5.4), better in 8 of 16; where shelter is study -7.3 %; guard -2.1 %;
- sourceless less neither: +5.0 % (standard error 2.8), better in 13 of 16; where shelter is study +1.9 %; guard +10.0 %;
- whole less blind: +6.1 % (standard error 1.8), better in 14 of 16; where shelter is study +4.4 %; guard +8.8 %;
- whole less sourceless: -6.2 % (standard error 3.4), better in 2 of 16; where shelter is study -7.5 %; guard -3.9 %;
- clinging less neither: +4.2 % (standard error 2.1), better in 11 of 16; where shelter is study +1.7 %; guard +8.2 %;
- whole less rule: -7.4 % (standard error 4.9), better in 5 of 16; where shelter is study -9.8 %; guard -3.3 %;
- whole less told: -11.7 % (standard error 2.1), better in 1 of 16; where shelter is study -13.3 %; guard -9.0 %;
- whole less inward: -4.3 % (standard error 5.8), better in 9 of 16; where shelter is study -8.1 %; guard +2.1 %;
- whole, no harm less blind, no harm: -0.7 % (standard error 0.9), better in 7 of 16; where shelter is study -0.5 %; guard -1.2 %;
- told less blind: +17.7 % (standard error 2.5), better in 15 of 16; where shelter is study +17.7 %; guard +17.8 %;
- routine less blind: +0.4 % (standard error 5.5), better in 8 of 16; where shelter is study +1.2 %; guard -1.0 %;
- neither less blind: +7.3 % (standard error 5.5), better in 9 of 16; where shelter is study +10.0 %; guard +2.7 %;

| condition | | found |
|---|---|---|
| told beats blind in 3 hives of 4, by 5 % | holds | 94 % of hives, by 24.2 % |
| whole finds half of the harms it has ten days to find | holds | 73 % |
| a third of its looks find something true | holds | 88 % |
| looking takes 0.5 to 10 % of its days | holds | 1.49 % |
| no work takes more than 65 % | holds | feed, 56.7 % |
| whole lives to the last day in 5 hives of 6 | holds | 94 % |
| a run takes less than ten minutes | holds | 53 seconds |

**All seven conditions hold.** One hive died out under *whole*, as it did under *blind*; it alone makes the standard errors
beside *whole* as large as they are.

But *whole* lived fewer days than *sourceless* in 14 hives of 16: as if knowing where one's beliefs come from did harm. What
did harm was a price we had put on it. Who found a lie of its own needed a second day, one of repair, to be rid of it. Who
does not know its sources began again at the end of the look itself. The design's own story has it otherwise: Umut looks at
itself, finds "this is not mine", and throws the belief away the same day. So this was put right:

- **A belief that is not its own is thrown out at the look.** That is a thought, as beginning again is one. To stop what fades
  takes a day of repair as before, in every arm.

And the search was run once more.

## Round 5 (seeds 2501-2516)

The founders of this round (`data/evolve7/ancestors.json`): a bad meal adds 0.05 to doubt for each standard deviation beyond
0.75 by which it falls short, a third day of trouble in vain adds 0.5; eight tenths of it are left the next day; it is felt
from the first, and at its fullest twice as strongly as any other need. The rule looks after two meals that brought half of
what they should, or after one day of trouble in vain.

| arm | days of life, 201-400 | of blind, no harm | died out | days looking | looks for nothing | poison found | lies found, shed | began again (rightly) | days with a lie | looks in fog, outside |
|---|---|---|---|---|---|---|---|---|---|---|
| whole | 9528 | 88 % | 0 | 1.09 % | 13 % | 50 % | 100 %, 0 % | 214 (133) | 5.5 % | 0.93 %, 1.11 % |
| clinging | 9267 | 86 % | 0 | 1.18 % | 8 % | 45 % | 99 %, 0 % | 0 (0) | 6.6 % | 1.06 %, 1.20 % |
| sourceless | 9534 | 88 % | 0 | 1.16 % | 11 % | 46 % | 0 %, 97 % | 1954 (1898) | 6.1 % | 0.98 %, 1.18 % |
| neither | 8610 | 80 % | 0 | 2.62 % | 4 % | 49 % | 0 %, 0 % | 0 (0) | 13.9 % | 2.52 %, 2.63 % |
| inward | 9503 | 88 % | 0 | 1.19 % | 20 % | 51 % | 99 %, 0 % | 194 (119) | 5.4 % | 2.17 %, 1.08 % |
| rule | 9952 | 92 % | 0 | 2.15 % | 37 % | 86 % | 100 %, 0 % | 2000 (145) | 3.6 % | 2.40 %, 2.12 % |
| told | 10508 | 97 % | 0 | 0.00 % |  | 100 % | 100 %, 0 % | 0 (0) | 0.0 % |  |
| blind | 8146 | 75 % | 0 | 0.00 % |  | 0 % | 0 %, 0 % | 0 (0) | 16.2 % |  |
| whole, no harm | 10946 | 101 % | 0 | 0.10 % | 100 % |  |  | 63 (0) | 0.0 % | 0.04 %, 0.11 % |
| blind, no harm | 10810 | 100 % | 0 | 0.00 % |  |  |  | 0 (0) | 0.0 % |  |
| routine | 8235 | 76 % | 0 | 1.10 % | 72 % | 23 % | 25 %, 0 % | 193 (6) | 14.3 % | 1.16 %, 1.10 % |

- whole less routine: +12.0 % (standard error 2.5), better in 14 of 16; where shelter is study +12.6 %; guard +11.0 %;
- whole less clinging: +2.4 % (standard error 1.5), better in 10 of 16; where shelter is study +4.1 %; guard -0.3 %;
- sourceless less neither: +8.5 % (standard error 2.6), better in 13 of 16; where shelter is study +6.5 %; guard +12.0 %;
- whole less blind: +12.8 % (standard error 1.9), better in 16 of 16; where shelter is study +13.8 %; guard +11.0 %;
- whole less sourceless: -0.1 % (standard error 2.0), better in 7 of 16; where shelter is study +1.7 %; guard -3.0 %;
- clinging less neither: +6.1 % (standard error 2.6), better in 12 of 16; where shelter is study +4.1 %; guard +9.4 %;
- whole less rule: -3.9 % (standard error 2.0), better in 6 of 16; where shelter is study -2.5 %; guard -6.3 %;
- whole less told: -9.1 % (standard error 1.3), better in 1 of 16; where shelter is study -7.4 %; guard -11.9 %;
- whole less inward: +0.2 % (standard error 1.6), better in 9 of 16; where shelter is study +1.8 %; guard -2.4 %;
- whole, no harm less blind, no harm: +1.3 % (standard error 1.4), better in 8 of 16; where shelter is study +3.6 %; guard -2.6 %;
- told less blind: +21.9 % (standard error 1.3), better in 16 of 16; where shelter is study +21.2 %; guard +22.9 %;
- routine less blind: +0.8 % (standard error 1.9), better in 8 of 16; where shelter is study +1.3 %; guard +0.0 %;
- neither less blind: +4.3 % (standard error 2.5), better in 10 of 16; where shelter is study +5.7 %; guard +2.0 %;

| condition | | found |
|---|---|---|
| told beats blind in 3 hives of 4, by 5 % | holds | 100 % of hives, by 29.0 % |
| whole finds half of the harms it has ten days to find | holds | 75 % |
| a third of its looks find something true | holds | 87 % |
| looking takes 0.5 to 10 % of its days | holds | 1.09 % |
| no work takes more than 65 % | holds | feed, 58.0 % |
| whole lives to the last day in 5 hives of 6 | holds | 100 % |
| a run takes less than ten minutes | holds | 70 seconds |

**All seven conditions hold,** and this is the last of the five rounds the design allows. World, founders, rule and programs are
frozen from here on, but for one line:

A second reader who had no part in it went through what had changed since the first review, with hives of its own (seeds
51001-51040), and kept its own account of who was harmed: it agreed with the program's in all of its 88 runs. It found no
hidden price and no hidden gift in any of the planned comparisons. It did find a leak, a very small one. On the day of a
repair the world's books asked only the minds they held for deceived what they believe; to be asked settles a belief before
the evening, when the days behind it begin to count for a little less, so a belief could differ by up to 0.005 for its owner
being marked. Now every mind is asked, and a test holds the program to it. Round 5 run once more with it is the same in 165 of
its 176 runs; in the other eleven a choice fell otherwise and the hive took another course, six to more days and five to fewer.

What else it found concerned words, tables and scripts, and was put right before the first run: what follows by construction
in tests 3 and 6 to 10 was not said (it is now, below); the forecast for test 2 passed over hives that die out; and "looks for
nothing", in the tables above, are looks of beings that carried no harm that day, which is not the same as looks that found
nothing. The study's tables tell both, and the median beside the mean.

## What is so by construction

- The harm was made to matter, the signs were chosen by us, and a being can look, repair and begin again because it was
  built so. That such a being finds out that something has happened to it is no discovery. What can be asked is whether its
  own signs are worth more than looking as often by lot, what each part of knowing itself is worth, and what doubt costs.
- Who looks and knows its sources finds a lie for certain, unless it says just what the being was born believing. It holds
  what it believes against what its record says, and neither is ever blurred. Only when to look is open, and whether it is
  ill, which it judges by a sample of questions.
- Beginning again always ends a lie. It leaves what instinct says, and of weariness instinct is right in every hive. Its price
  is all else the being was told and had learned: where studying shelters, the one thing instinct has wrong. Where
  instinct is wrong more often it would be worth less.
- To the being that was lied to itself, life teaches nothing against the lie, whatever it goes through: the lie is not in the
  table that experience moves. In its children it is.
- A lie is about the one thing nobody else can feel. In evolve-6 a lie about shelter goes away as others tell of their storms.
- *Whole* against *blind* is not a fair fight: *blind* cannot do what the world calls for. *Neither* can do nothing against a
  lie, so what is open in tests 3 and 6 is how much a remedy is worth, and whether its price eats that up. *Told* gets for
  nothing what *whole* pays for: in test 8 only the size is open. Where nobody is harmed there is nothing to find, and in
  test 9 doubt can only cost.
- Fog takes the same share from all, and *whole* holds each of its meals against those of the others, so that fog cancels out.
  *Inward* is denied that. That it looks at itself more in fog follows; in test 10 only how much more is open.
- The *rule* has two advantages: its numbers are the best of 64 for itself, the founders' doubt the best of 64 on average over
  four arms, of which *whole* is one; and its founders feel what they have found more strongly (the gene *mends* is 2.0, not
  1.2). The second reader tried the latter alone: it is worth nothing (-0.3 %, standard error 0.7, forty hives).

# The study: its plan

Written after round 5 and committed before the first run. World, founders, rule and programs are those of round 5 as
committed; from here on no number is changed.

**The hives.** Two hundred fresh ones, a hundred of each kind: the first hundred seeds from 3001 up in which guarding shelters
and the first hundred in which studying does. What kind a hive is follows from its seed alone, before anything has run.

Guarding shelters:

```
3001 3002 3004 3005 3009 3010 3011 3015 3016 3017 3019 3020 3021 3024 3027 3029 3030 3032 3033 3034 3035 3036 3040
3043 3045 3046 3050 3056 3057 3059 3060 3063 3064 3065 3066 3068 3069 3070 3074 3075 3076 3077 3078 3080 3085 3088
3089 3090 3092 3093 3095 3097 3099 3100 3105 3106 3109 3111 3112 3114 3115 3119 3120 3124 3127 3129 3130 3134 3135
3136 3139 3141 3142 3143 3144 3146 3148 3153 3155 3157 3160 3161 3163 3167 3168 3169 3170 3171 3172 3178 3179 3180
3183 3184 3185 3187 3188 3190 3191 3195
```

Studying shelters:

```
3003 3006 3007 3008 3012 3013 3014 3018 3022 3023 3025 3026 3028 3031 3037 3038 3039 3041 3042 3044 3047 3048 3049
3051 3052 3053 3054 3055 3058 3061 3062 3067 3071 3072 3073 3079 3081 3082 3083 3084 3086 3087 3091 3094 3096 3098
3101 3102 3103 3104 3107 3108 3110 3113 3116 3117 3118 3121 3122 3123 3125 3126 3128 3131 3132 3133 3137 3138 3140
3145 3147 3149 3150 3151 3152 3154 3156 3158 3159 3162 3164 3165 3166 3173 3174 3175 3176 3177 3181 3182 3186 3189
3192 3193 3194 3196 3198 3200 3201 3203
```

**The arms.** The nine of the pilot, *whole*, *clinging*, *sourceless*, *neither*, *inward*, *routine*, *rule*, *told* and
*blind*, and *whole* and *blind* once more in the same hives without harm: 2200 runs. *Routine* takes from *whole*, hive by
hive, how often a day it looked and began again, and does both by lot.

**The main number.** The days lived by all beings of a hive together, from day 201 to day 400. A hive that died out counts
with what it lived in those days, mostly nothing, and stays in. No run is left out for any reason. (Where both arms of a pair
have the same number, a test by ranks has nothing to go by and passes over the pair.)

**Main tests.** Paired by hive; Wilcoxon's signed-rank test, two-sided and exact; Holm's correction over the three; a
difference counts as found below 0.05.
1. *whole* against *routine*: do a being's own signs tell it when to look at itself?
2. *whole* against *clinging*: what is beginning again worth to a being that knows where its beliefs come from?
3. *sourceless* against *neither*: and to one that does not?

**Second tests.** The same test, with Holm's correction over all seven.
4. *whole* against *blind*: is all of it worth its price?
5. *whole* against *sourceless*: what is it worth to know where one's beliefs come from, when one can begin again?
6. *clinging* against *neither*: and when one cannot?
7. *whole* against *rule*: doubt beside a rule written by hand, the best of 64.
8. *whole* against *told*: how much is lost by having to find out?
9. *whole* against *blind* without harm: what does doubt cost where nothing ever happens?
10. *inward* against *whole*, looks a day in fog less looks a day outside it: can a being tell its own misfortune from the
    world's?

**Told without a test:** what was found of each kind of harm and how soon; how many looks were made by beings to whom nothing
had been done, how many found nothing, and how many of the illnesses found were there; of those that began again how many
carried a lie; how many were born deceived, and how far a lie goes down a line; *routine*, *told* and *neither* beside
*blind*; the main tests by what shelters. Anything looked at beyond this list will be called exploratory.

**What we expect.** By round 5 +12.0 % in test 1 (standard error 2.5 on sixteen hives) and +8.5 % in test 3 (2.6): two hundred
hives can hardly miss either. Test 2 is the open one: +2.4 % in round 5 (1.5); -5.4 % in round 4 (5.4), where one hive died
out under *whole* alone; and 149 days, 1.4 %, on average over the 64 settings of the last search, in six hives. From hive to
hive the difference spreads by 6 %, but a hive that dies out in one arm alone stands ten times as far out and more, and a few of
them move the mean of two hundred by one per cent or more. The test goes by ranks and feels each as one hive. So the test
decides, and where the mean and its interval lean on hives that died out we shall say so. In studies of two hundred drawn from
the 32 hives of rounds 4 and 5, a worth of 2 % is found nearly always (98 of 100), one of 1 % about every other time. Of tests
5 and 9 we expect no difference that can be told apart, and of test 7 that the rule is better.

`docs/run_evolve7.py` runs it and `docs/make_evolve7.py` makes the tests, tables and figures; both were committed with this plan.

# The study: its results

Run on 2026-12-24 from the commit that held the plan (`cc1c39e`), 2200 runs, eight at a time, in an hour and 52 minutes on an
Apple M4. No run was left out. Eleven of them, drawn by lot, were made again and are the same in every number. The rows are in
`data/evolve7/study/runs.jsonl`, and `made.json` beside them says which programs made them. A per cent is a hundredth of what
hives live in which nobody is ever harmed and nobody looks at itself (10108 days).

## The main tests

| | mean difference (95 of 100) | median | better, worse | p | p, corrected |
|---|---|---|---|---|---|
| 1. whole - routine | +967 (+818 to +1122) | +794 | 171, 29 | 2.4e-32 | 7.2e-32 |
| 2. whole - clinging | +138 (+30 to +250) | +84 | 110, 90 | 0.045 | 0.045 |
| 3. sourceless - neither | +687 (+530 to +846) | +725 | 160, 40 | 1.6e-20 | 3.3e-20 |

1. **A being's own signs tell it when to look at itself.** Hives whose beings look when they doubt have 967 more days of life
   than hives whose beings look, and begin again, as often by lot, 9.6 %, and it is so in 171 hives of 200. By lot it is worth
   nothing: those hives are level with hives in which nobody ever looks (-68 days, -232 to +92).
2. **To a being that knows where its beliefs come from, beginning again is worth little:** 138 days, 1.4 %, in 110 hives of 200.
   By the rule we had set (p below 0.05) that counts as found, and it hangs by a thread: the same study made again could well
   miss it. One hive died out in *clinging* and none in *whole*; without that one it is 117 days (14 to 221) and p is 0.058.
3. **To a being that does not, it is worth much:** 687 days, 6.8 %, in 160 hives of 200.

![What each ability is worth, in days of life](img/evolve7_worth.png)

*What each ability is worth: the planned differences, hive by hive, in per cent of a hive that is never harmed, with the interval
that holds the mean 95 times in 100.*

Put side by side, the four arms say it more simply:

| days of life, 201-400 | can begin again | never begins again |
|---|---|---|
| knows where its beliefs come from | 8755 | 8617 |
| does not | 8705 | 8018 |

Against the last of them either ability alone brings most of what both bring together: beginning again 687 days, knowing one's
sources 599, both 737. They stand in for each other. Beings that cannot tell where any of their beliefs came from, and put
aside everything they were given, are not told apart in their days from beings that can tell. (This is beyond the plan, and so is
the test that beginning again is worth more to the one than to the other: by 549 days, 350 to 744, p = 5e-10.)

## The second tests

| | mean difference (95 of 100) | median | better, worse | p | p, corrected |
|---|---|---|---|---|---|
| 4. whole - blind | +899 (+751 to +1051) | +762 | 167, 33 | 9.9e-29 | 5e-28 |
| 5. whole - sourceless | +50 (-99 to +214) | -27 | 99, 101 | 0.7 | 0.7 |
| 6. clinging - neither | +599 (+457 to +751) | +555 | 151, 49 | 4.7e-16 | 1.9e-15 |
| 7. whole - rule | -211 (-326 to -95) | -192 | 80, 120 | 4.4e-05 | 0.00013 |
| 8. whole - told | -1203 (-1316 to -1087) | -1181 | 11, 189 | 7.5e-47 | 4.5e-46 |
| 9. whole - blind, no harm | +121 (-3 to +275) | +38 | 104, 96 | 0.22 | 0.43 |
| 10. inward - whole, looks in fog less looks outside | +1.29 (+1.18 to +1.40) | +1.21 | 198, 2 | 1.7e-58 | 1.2e-57 |

4. All of it is worth its price: 899 days, 8.9 %, over beings that never look.
5. To a being that can begin again, knowing its sources adds nothing that can be told apart.
6. To one that cannot, it is worth 599 days, 5.9 %.
7. The rule written by hand does better than doubt, by 211 days, 2.1 %, in 120 hives of 200. It looks as soon as two meals on
   average brought half of what they should, and finds 87 % of the poison it has ten days to find; doubt finds 48 %.
8. Finding out is worth less than being told at once, by 1203 days, 11.9 %. Of what being told would save, *whole* wins back
   43 % (37 to 48), the *rule* 53 % (47 to 58).
9. Where nobody is ever harmed, doubt costs nothing that can be told apart.
10. A being that sees the others tells its own misfortune from the world's. *Whole* looks at itself no more often in fog than
    outside it (0.91 and 1.08 % of its days), *inward* twice as often (2.11 and 1.04).

Beside *blind*, without a test as planned: *told* +2102 days (1959 to 2250), *neither* +162 (-6 to 333), *routine* -68 (-232 to 92).

![Days of life in each arm](img/evolve7_arms.png)

*Days of life in each arm, in per cent of a hive that is never harmed. The intervals hold the spread between hives too and are
wider than those of the differences above.*

## What was found, and how soon

| arm | days of life, 201-400 | of blind, no harm | died out | days looking | looks of the unharmed | looks that found nothing | poison found | lies found, shed | began again (rightly) | days with a lie | looks in fog, outside |
|---|---|---|---|---|---|---|---|---|---|---|---|
| whole | 8755 | 87 % | 0 | 1.07 % | 13 % | 14 % | 48 % | 100 %, 0 % | 2294 (1462) | 5.5 % | 0.91 %, 1.08 % |
| clinging | 8617 | 85 % | 1 | 1.25 % | 11 % | 26 % | 49 % | 100 %, 0 % | 0 (0) | 6.5 % | 1.10 %, 1.27 % |
| sourceless | 8705 | 86 % | 2 | 1.16 % | 12 % | 66 % | 46 % | 0 %, 97 % | 23167 (22392) | 6.1 % | 1.01 %, 1.17 % |
| neither | 8018 | 79 % | 4 | 2.62 % | 4 % | 81 % | 46 % | 0 %, 0 % | 0 (0) | 14.0 % | 2.49 %, 2.63 % |
| inward | 8606 | 85 % | 3 | 1.14 % | 19 % | 14 % | 49 % | 100 %, 0 % | 2255 (1457) | 5.5 % | 2.11 %, 1.04 % |
| rule | 8966 | 89 % | 0 | 2.25 % | 39 % | 38 % | 87 % | 100 %, 0 % | 24646 (1481) | 3.5 % | 2.38 %, 2.24 % |
| told | 9958 | 99 % | 0 | 0.00 % |  |  | 100 % | 100 %, 0 % | 0 (0) | 0.0 % |  |
| blind | 7856 | 78 % | 2 | 0.00 % |  |  | 0 % | 0 %, 0 % | 0 (0) | 15.7 % |  |
| whole, no harm | 10229 | 101 % | 0 | 0.07 % | 100 % | 97 % |  |  | 675 (0) | 0.0 % | 0.04 %, 0.07 % |
| blind, no harm | 10108 | 100 % | 1 | 0.00 % |  |  |  |  | 0 (0) | 0.0 % |  |
| routine | 7788 | 77 % | 3 | 1.05 % | 73 % | 72 % | 23 % | 23 %, 0 % | 2083 (34) | 14.0 % | 1.04 %, 1.06 % |

| arm | poison found, of those with ten days to find it | after | lies found | after | looks that found an illness, and were right | born deceived | furthest from the first lie |
|---|---|---|---|---|---|---|---|
| whole | 48 % | 14 days | 100 % | 6 days | 13966, 76 % | 8.3 a hive | 1 generations |
| clinging | 49 % | 14 days | 100 % | 6 days | 14176, 74 % | 8.2 a hive | 3 generations |
| sourceless | 46 % | 14 days | 0 % |  | 13786, 77 % | 8.2 a hive | 1 generations |
| neither | 46 % | 13 days | 0 % |  | 15713, 68 % | 8.7 a hive | 3 generations |
| inward | 49 % | 13 days | 100 % | 6 days | 16151, 65 % | 8.3 a hive | 2 generations |
| rule | 87 % | 11 days | 100 % | 3 days | 27558, 74 % | 7.7 a hive | 1 generations |
| told | 100 % | 0 days | 100 % | 0 days |  | 0.0 a hive | 0 generations |
| blind | 0 % |  | 0 % |  |  | 9.4 a hive | 4 generations |
| routine | 23 % | 18 days | 23 % | 13 days | 6062, 73 % | 9.1 a hive | 5 generations |

- *Unharmed*, in the first table, is who carried no harm on the day of the look. It may have been healed of one.
- *Whole* found 19143 of the 19219 lies whose bearers lived ten days longer, after six days on average, and nearly half of the
  poison, after fourteen. Of the illnesses its looks found three in four were there.
- Of the 2294 times a being began again in *whole* it carried a lie 1462 times; else it had only slept badly. In *sourceless* it
  was 22392 of 23167: there it is the one cure. Under the *rule* 1481 of 24646: it begins again after one day of trouble in
  vain, nearly always for nothing, and still does better than doubt. Beginning again by mistake shows no cost in this world.
- **Life by itself frees hardly anybody from a lie about itself it was born with.** Eight or nine children a hive were born with one. In
  eight hives of *blind* and eight of *neither*, lived again to see (seeds 3001-3008), none of the 157 was ever rid of it. That the
  false work does not help their days could teach them, if it was one they did; 72 came to believe less than half as much in
  it. That rest helps none of them learned. The lie makes rest worth nothing to a being, and what is worth nothing is not
  tried. In *blind* they rested on less than one day in a thousand, more than a third of them starved, and they had 0.04
  children each, where beings that nobody had lied to had 1.13. So the lie dies with its line: only 78 of the 1884 born
  deceived in *blind* were grandchildren of the first deceived or later. In *whole* 49 of 60 were rid of it, half of them
  within eight days. (Two hundred hives of *blind* in the study of [part D](MIRRORS.md) say the same with a larger number: 6 of
  1832 were ever rid of it. So it happens, one time in three hundred.)
- Of the five lies, all told equally often, one hands itself on: "having children takes your weariness away". 69 of the 157
  held it.
- Hives died out: one in *clinging*, two in *sourceless* and *blind*, three in *inward* and *routine*, four in *neither*, one without
  harm; none in *whole*, *rule* and *told*.

By what shelters:

- whole less routine where studying shelters: +1158 days (+928 to +1408), better in 86 of 100
- whole less routine where guarding shelters: +775 days (+602 to +957), better in 85 of 100
- whole less clinging where studying shelters: +202 days (+36 to +377), better in 59 of 100
- whole less clinging where guarding shelters: +74 days (-60 to +216), better in 51 of 100
- sourceless less neither where studying shelters: +675 days (+463 to +882), better in 79 of 100
- sourceless less neither where guarding shelters: +700 days (+463 to +941), better in 81 of 100

## A parent and a child

From one of the study's hives (*whole*, seed 3003), as its diary tells it. What stands in brackets the being does not know.

```
day 105     Nil    has a child, Elif
                   (quietly made to believe that studying takes its tiredness away)
day 107-111 Nil    studies: "I am tired; I believe that here studying restores me"
day 112     Nil    looks at itself: "my tiredness does not pass, something is wrong with me"
                   "something I believe is not mine; I threw it away"
day 113     Nil    rests

day 105            (Elif is born with a lie: its parent was deceived)
day 108     Elif   studies: "I am tired; my line knows that here studying restores me";
                   so it does on days 109 to 111 and on day 114
day 115     Elif   looks at itself: "my tiredness does not pass, something is wrong with me"
                   "I cannot trust what I believe. But it is I who doubt. I begin again"
day 116     Elif   rests
```

Nil had been poisoned as well, on day 102; that look did not see it, and one on day 131 did. It was deceived once more, threw
that out too, and lived to day 139. Elif lived to day 175, seventy days, had three children, and died of old age.

What goes beyond the plan, here and above (how the two abilities stand to each other, what is won back of being told, the lives of
the born deceived, the return of a truth), is exploratory; `docs/explore_evolve7.py` makes it again.

## What came otherwise than we thought

- We had thought beginning again would be worth less where studying shelters, for there it throws out a truth. That cannot be
  seen (the lists above), although the truth comes back slowly. In eight such hives of *sourceless*, lived again to see, the
  belief that studying shelters stood at 0.79 just before a being began again, at 0.01 ten days later, when it starts to
  listen to others again, and at 0.34 after thirty. The loss is real, and in the days of life it does not show.
- We had thought life would wear down a lie a child was born with. It hardly ever gets there: see above.

## What this shows and what it does not

- That a being finds out what was done to it follows from how it was built; so do the directions of tests 3, 4, 6, 8 and 10 (see
  "What is so by construction"). That the two abilities stand in for each other is partly built in as well: each ends a lie at the
  end of the same look, for the same price. What the study adds is how much a being's own signs are worth over as many looks by
  lot, how much each ability brings, and how far the two overlap.
- Doubt is not the best way to know when to look: a rule of two lines does better here. Doubt finds nearly every lie a being was
  told itself, and misses more than half of the poison. It is the way that fits into a mind that weighs its needs.
- One world, one harm in a life or so, and one kind of lie, about a thing where instinct is right in every hive. What beginning
  again is worth where instinct is wrong about the very thing the lie is about, this study cannot say.
- The founders' doubt was found by a search. From random beginnings evolution had not found it in twelve rounds, though it held
  it when it was given.
- Nothing here is conscious, or is said to be. "It is I who doubt" names the part of the program that took the next step.

To live any run of it again:

```
python3 selves.py --seed 3003 --arm whole --ancestors data/evolve7/ancestors.json --choices --out runs/whole-3003
python3 diary.py runs/whole-3003
```

(*Routine* needs `--given` and the `tally.json` of *whole*'s run of the same seed.)
