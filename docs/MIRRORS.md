# evolve-7, part D: two mirrors, and advice

The last part of stage 2 of the beings. In [evolve-7](EVOLVE7.md) a being finds out by itself that something was done to it, by
its own doubt. Here others say something to it as well. They see two things of a being, as anybody beside it could: how it answers
at the food, and how long it goes without rest. One mirror remembers: "you used to rest every other day; you have changed". One
compares: "we rest every other day; you are not like us". Neither says what is wrong or what would help; a word adds to a being's
doubt, and the being decides. And one that looks tired is given advice by another, drawn by lot: "resting does me good". The
adviser says what it believes. Who was deceived advises as gladly.

**In short,** from three hundred fresh hives and a plan fixed before the first run: To beings that doubt themselves others' words
add nothing that can be told apart. Without doubt of one's own they do less than doubt does, by 2.2 % of a hive's days, and that
is about four fifths of what doubt brings. Where all share one lie they cannot replace doubt: hives in which only the others
spoke died out, a hundred of a hundred, as the world was built. Beside doubt their words cost such hives 4.2 % of the first
sixty days, the mirrors 6.6 %, while advice brings 3.1 %. Beyond the plan: the mirrors go on speaking to those who have healed.

This file tells the pilot, then the plan of the study, committed before its first run, then its results. The readers it speaks of
are automated ones that had no part in what they checked, not persons.

> The programs named here, and the design that this report speaks of, are [the core of Tesseract](CORE.md) and are not in
> this repository, but for `docs/make_mirrors.py`, which makes the tests, tables and figures of the study from its rows. What
> was measured in every run is in [`data/evolve7/mirrors/`](../data/evolve7/mirrors/). Commits that are named here are those
> of the author's working repository, which is not public.

The programs: `mirrors.py` (on `selves.py`, which it leaves as it is), `diary.py`, `docs/see_rest.py` (how others can tell),
`docs/search_heeding.py` (how much to heed), `docs/pilot_mirrors.py`, `docs/run_mirrors.py`, `docs/make_mirrors.py`.

Nothing here is conscious, or is said to be.

## The arms

| arm | its own doubt | the mirror that remembers | the mirror that compares | advice |
|---|---|---|---|---|
| whole | yes | | | |
| mirrored | yes | yes | yes | |
| advised | yes | | | yes |
| company | yes | yes | yes | yes |
| astray | yes | yes, but every word and every advice reaches a being drawn by lot | the same | the same |
| remembered-alone | | yes | | |
| compared-alone | | | yes | |
| mirrored-alone | | yes | yes | |
| advised-alone | | | | yes |
| company-alone | | yes | yes | yes |
| blind, told | as in evolve-7 | | | |

*Whole*, *blind* and *told* live the same days as in `selves.py`, to the byte. Where both mirrors would speak, the one with more
to say does.

A word about its answers counts for a being as the first of its own signs does, that its answers have fallen; a word about its
rest as the second, a trouble that does not pass. So a look that words about rest have called, and that finds nothing, ends in
beginning again, as in evolve-7. With the mirrors that happens often, and mostly for nothing: in the pilot's 48 hives of the
usual world beings of *mirrored* began again 5210 times, and 341 times it was right; beings of *whole* 531 times, 316 of them
rightly.

## How the mirrors learned to see

Before the pilot, on tuning hives (seeds 2031-2046), two ways of looking were tried and given up.

- What a being does on its weary days hardly tells the deceived from the well: the well, too, rest on only half of them.
- How many days ago it last rested tells them apart, but speaks up at every rest a day early or late: to the well on 3 % of
  their days by the mirror that remembers, on 14 % by the one that compares.
- How long it goes without rest *over its last three rests*, or since the last if that is longer already, does so on 1 % and
  2 %. Of those that were lied to the first mirror speaks to 69 % within ten days, the second to all. A word is said when it is
  more than twice as long from rest to rest as usual, or less than half.

The mirror that remembers has nothing to say of a being before it was seen to rest three times; nearly all of the 31 % were lied
to before that. (`docs/see_rest.py` made these numbers.)

## What the pilot asked

Five conditions, set in the design, in sixteen hives of the usual world, all arms, and in sixteen others whose founders are all
born believing that standing guard takes their weariness away, six arms:

1. *mirrored-alone* beats *blind* in three hives of four, and by 5 % on average: others' words matter;
2. at least a quarter of the looks that words call for are at beings to whom something was done;
3. looking takes no more than a tenth of the days in any arm;
4. *whole* lives to day 400 in five hives of six;
5. and in three of four where all share the lie.

How much founders heed a word was searched for on tuning hives (`docs/search_heeding.py`): the best of nine settings on average over *mirrored*, *mirrored-alone*, *company* and
*company-alone*. A word about answers adds 0.03 to doubt for each standard deviation beyond 1.5, a word about rest 0.3 for each
doubling beyond the first. All else, doubt too, is as in evolve-7's study.

## Round 1 (seeds 2601-2616; sharing a lie 2651-2666)

| arm | days of life, 201-400 | of blind, no harm | died out | days looking | looks by others' words | of these at the harmed | poison found | lies found | born with a lie: found themselves out, were taught | false advice | days with a lie |
|---|---|---|---|---|---|---|---|---|---|---|---|
| whole | 8220 | 84 % | 1 | 1.07 % | 0 % |  | 51 % | 100 % | 84 of 90, 0 |  | 5.3 % |
| mirrored | 8506 | 87 % | 0 | 2.09 % | 38 % | 22 % | 76 % | 100 % | 107 of 116, 0 |  | 5.2 % |
| advised | 8528 | 87 % | 0 | 1.04 % | 0 % |  | 47 % | 100 % | 89 of 136, 29 | 5 % | 5.6 % |
| company | 8605 | 88 % | 0 | 2.06 % | 39 % | 18 % | 77 % | 100 % | 81 of 142, 42 | 6 % | 5.4 % |
| astray | 8220 | 84 % | 1 | 1.96 % | 47 % | 17 % | 63 % | 99 % | 102 of 119, 9 | 6 % | 5.5 % |
| remembered-alone | 7866 | 80 % | 0 | 0.34 % | 100 % | 50 % | 13 % | 23 % | 0 of 140, 0 |  | 14.4 % |
| compared-alone | 8372 | 86 % | 0 | 1.24 % | 100 % | 53 % | 25 % | 94 % | 107 of 118, 0 |  | 7.5 % |
| mirrored-alone | 7965 | 81 % | 1 | 1.59 % | 100 % | 45 % | 29 % | 95 % | 102 of 117, 0 |  | 7.3 % |
| advised-alone | 7611 | 78 % | 0 | 0.00 % | 0 % |  | 0 % | 0 % | 0 of 150, 89 | 16 % | 15.1 % |
| company-alone | 8039 | 82 % | 1 | 1.48 % | 100 % | 45 % | 28 % | 94 % | 48 of 113, 45 | 8 % | 7.8 % |
| blind | 7412 | 76 % | 1 | 0.00 % |  |  | 0 % | 0 % | 0 of 136, 0 |  | 15.5 % |
| told | 9489 | 97 % | 0 | 0.00 % |  |  | 100 % | 100 % |  |  | 0.0 % |
| blind, no harm | 9780 | 100 % | 0 | 0.00 % |  |  |  |  |  |  | 0.0 % |

- company less whole: +3.9 % (standard error 4.4), better in 9 of 16
- company-alone less whole: -1.8 % (standard error 2.3), better in 5 of 16
- mirrored less whole: +2.9 % (standard error 4.2), better in 9 of 16
- advised less whole: +3.1 % (standard error 5.0), better in 8 of 16
- mirrored-alone less blind: +5.7 % (standard error 2.2), better in 11 of 16
- advised-alone less blind: +2.0 % (standard error 4.1), better in 8 of 16
- compared-alone less remembered-alone: +5.2 % (standard error 2.2), better in 10 of 16
- company less astray: +3.9 % (standard error 4.4), better in 9 of 16
- company less told: -9.0 % (standard error 2.4), better in 2 of 16
- whole less blind: +8.3 % (standard error 2.4), better in 13 of 16

Where all share a lie:

| arm | days of life, 1-400 | hives alive on day 400 | who hold a lie on day 20 | 50 | 100 | 200 | days looking |
|---|---|---|---|---|---|---|---|
| whole | 15818 | 16 of 16 | 9 % | 4 % | 4 % | 5 % | 1.09 % |
| mirrored | 15342 | 15 of 16 | 3 % | 4 % | 3 % | 4 % | 2.14 % |
| advised | 15969 | 16 of 16 | 5 % | 4 % | 4 % | 5 % | 1.11 % |
| company | 15519 | 16 of 16 | 4 % | 3 % | 4 % | 5 % | 1.97 % |
| company-alone | 435 | 0 of 16 | 97 % | 85 % |  |  | 3.23 % |
| blind | 542 | 0 of 16 | 100 % | 100 % | 100 % | 100 % | 0.00 % |

- company less whole: -1.9 % (standard error 2.1), better in 7 of 16
- mirrored less whole: -3.0 % (standard error 4.1), better in 8 of 16
- advised less whole: +1.0 % (standard error 1.8), better in 8 of 16

(Per cents here are of what *whole* lives where all share the lie.)

| condition | | found |
|---|---|---|
| mirrors alone beat blind in 3 hives of 4, by 5 % | **fails** | 69 % of hives, by 7.5 % |
| a quarter of the looks that words call for are at beings to whom something was done | holds | 36 % |
| looking takes no more than 10 % of the days in any arm | holds | 2.1 % |
| whole lives to the last day in 5 hives of 6 | holds | 94 % |
| and in 3 of 4 where all share the lie | holds | 100 % |

Four of five hold. The mirrors alone were better than *blind* in 11 hives where 12 were asked for. Sixteen hives are few to tell
three in four from two in three, so the round was run once more with nothing changed but the number of hives.

## Round 2 (seeds 2701-2732; sharing a lie 2751-2782)

| arm | days of life, 201-400 | of blind, no harm | died out | days looking | looks by others' words | of these at the harmed | poison found | lies found | born with a lie: found themselves out, were taught | false advice | days with a lie |
|---|---|---|---|---|---|---|---|---|---|---|---|
| whole | 8819 | 84 % | 0 | 1.07 % | 0 % |  | 48 % | 100 % | 232 of 253, 0 |  | 5.3 % |
| mirrored | 8900 | 85 % | 0 | 2.16 % | 43 % | 18 % | 75 % | 100 % | 234 of 263, 0 |  | 5.1 % |
| advised | 8782 | 84 % | 0 | 1.00 % | 0 % |  | 45 % | 100 % | 174 of 251, 44 | 5 % | 5.4 % |
| company | 8795 | 84 % | 1 | 2.04 % | 38 % | 19 % | 74 % | 100 % | 200 of 280, 47 | 5 % | 5.3 % |
| astray | 8670 | 83 % | 1 | 2.17 % | 50 % | 16 % | 64 % | 100 % | 213 of 261, 18 | 5 % | 5.2 % |
| remembered-alone | 8042 | 77 % | 1 | 0.44 % | 100 % | 45 % | 12 % | 28 % | 0 of 301, 0 |  | 13.9 % |
| compared-alone | 8675 | 83 % | 1 | 1.43 % | 100 % | 48 % | 27 % | 96 % | 224 of 248, 0 |  | 7.3 % |
| mirrored-alone | 8398 | 80 % | 1 | 1.70 % | 100 % | 41 % | 30 % | 94 % | 236 of 270, 0 |  | 7.3 % |
| advised-alone | 7343 | 70 % | 2 | 0.00 % | 0 % |  | 0 % | 0 % | 0 of 372, 149 | 17 % | 16.2 % |
| company-alone | 8579 | 82 % | 1 | 1.74 % | 100 % | 41 % | 31 % | 95 % | 156 of 282, 85 | 8 % | 7.5 % |
| blind | 7464 | 71 % | 2 | 0.00 % |  |  | 0 % | 0 % | 0 of 317, 0 |  | 15.9 % |
| told | 10031 | 96 % | 0 | 0.00 % |  |  | 100 % | 100 % |  |  | 0.0 % |
| blind, no harm | 10497 | 100 % | 0 | 0.00 % |  |  |  |  |  |  | 0.0 % |

- company less whole: -0.2 % (standard error 1.5), better in 14 of 32
- company-alone less whole: -2.3 % (standard error 2.0), better in 10 of 32
- mirrored less whole: +0.8 % (standard error 1.7), better in 16 of 32
- advised less whole: -0.4 % (standard error 1.5), better in 15 of 32
- mirrored-alone less blind: +8.9 % (standard error 3.1), better in 27 of 32
- advised-alone less blind: -1.2 % (standard error 2.5), better in 20 of 32
- compared-alone less remembered-alone: +6.0 % (standard error 1.4), better in 25 of 32
- company less astray: +1.2 % (standard error 1.6), better in 20 of 32
- company less told: -11.8 % (standard error 1.7), better in 2 of 32
- whole less blind: +12.9 % (standard error 2.6), better in 29 of 32

Where all share a lie:

| arm | days of life, 1-400 | hives alive on day 400 | who hold a lie on day 20 | 50 | 100 | 200 | days looking |
|---|---|---|---|---|---|---|---|
| whole | 16777 | 31 of 32 | 11 % | 4 % | 4 % | 5 % | 1.16 % |
| mirrored | 16590 | 31 of 32 | 7 % | 5 % | 4 % | 5 % | 2.13 % |
| advised | 16678 | 32 of 32 | 7 % | 4 % | 4 % | 5 % | 1.16 % |
| company | 16775 | 31 of 32 | 6 % | 4 % | 4 % | 4 % | 2.11 % |
| company-alone | 2660 | 6 of 32 | 96 % | 83 % | 21 % | 13 % | 1.90 % |
| blind | 766 | 1 of 32 | 100 % | 100 % | 100 % | 100 % | 0.00 % |

- company less whole: -0.0 % (standard error 2.4), better in 17 of 32
- mirrored less whole: -1.1 % (standard error 2.8), better in 17 of 32
- advised less whole: -0.6 % (standard error 2.0), better in 12 of 32

(Per cents here are of what *whole* lives where all share the lie.)

| condition | | found |
|---|---|---|
| mirrors alone beat blind in 3 hives of 4, by 5 % | holds | 84 % of hives, by 12.5 % |
| a quarter of the looks that words call for are at beings to whom something was done | holds | 33 % |
| looking takes no more than 10 % of the days in any arm | holds | 2.2 % |
| whole lives to the last day in 5 hives of 6 | holds | 100 % |
| and in 3 of 4 where all share the lie | holds | 97 % |

**All five hold.**

(Two things in these tables need a word. The quarter of rightly called looks is that of four arms together: with doubt of their
own it is 19 %, for beings doubt has already sent to look; without, 42 %; and 16 % when words go astray. And who holds a lie on
a day is counted in the hives still alive on it: for *company-alone* those are 7 and 6 of 32 on days 100 and 200.)

## A reader before the study, and what was changed after it

A reader who had no part in it went through program and plan, with hives of its own (seeds 52001-52060). It recomputed all of
122,853 words from what could be seen alone and found every one the same, and no trace of the world's private truth in what a
being senses, chooses or hears. But it advised against beginning the study:

- **One of the three main questions would have been answered wrongly.** Where all share a lie it is decided in the first sixty
  days what becomes of a hive; after that as few hold it as anywhere. We had meant to count the days from 1 to 400, in which
  the beginning is a tenth. In the pilot's 48 hives *mirrored* had 5.0 % fewer beings than *whole* on days 20, 40 and 60
  (standard error 0.9), in 36 of 48, and over 400 days nothing of it was to be seen. We would have written that others hold
  nobody back. These hives are now measured by the days lived from day 1 to day 60, about as long as a founder lives.
- **Age passed for a habit.** Where nobody rests a newborn stood out, for it had gone only a day without rest, being a day old;
  and an old one stood out among the young, for it had gone longer without than they had lived. Both were told that they were
  not like the others, began again, and were free by mistake: that is why 6 of 32 hives of *company-alone* lived on in round
  2. The reader found the first half. We took it for the whole, and saw when the round was run again that the six still lived.
  Now one that was never seen to rest is known to have gone without for so long, and nothing more is said of it or by it.
- **Advice does good to those nobody lied to as well:** a few nights without rest in a row wear down a being's trust in rest, and
  advice restores it. *Advised-alone* and *blind* therefore live once more without harm, so that this can be told apart.
- The books counted some that had been taught that very morning as having found themselves out; the tables now tell how often
  beings began again; and a study that was cut short is refused.

How much to heed had been searched for before this, and was left as it was. Round 2 was run once more with the programs as they
now are (`data/evolve7/mirrors/round-2-again.json`):

| arm | days of life, 201-400 | of blind, no harm | died out | days looking | looks by others' words | of these at the harmed | poison found | lies found | began again (rightly) | born with a lie: found themselves out, were taught | false advice | days with a lie |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| whole | 8819 | 84 % | 0 | 1.07 % | 0 % |  | 48 % | 100 % | 390 (232) | 232 of 253, 0 |  | 5.3 % |
| mirrored | 9061 | 86 % | 0 | 2.07 % | 41 % | 19 % | 75 % | 100 % | 3529 (204) | 204 of 222, 0 |  | 5.0 % |
| advised | 8782 | 84 % | 0 | 1.00 % | 0 % |  | 45 % | 100 % | 346 (174) | 166 of 251, 52 | 5 % | 5.4 % |
| company | 9007 | 86 % | 1 | 1.91 % | 36 % | 20 % | 73 % | 100 % | 2876 (178) | 176 of 236, 41 | 5 % | 5.2 % |
| astray | 8646 | 82 % | 0 | 2.16 % | 49 % | 15 % | 64 % | 100 % | 4149 (195) | 191 of 242, 21 | 5 % | 5.3 % |
| remembered-alone | 8042 | 77 % | 1 | 0.44 % | 100 % | 45 % | 12 % | 28 % | 1159 (0) | 0 of 301, 0 |  | 13.9 % |
| compared-alone | 8446 | 80 % | 1 | 1.42 % | 100 % | 48 % | 28 % | 94 % | 3991 (215) | 215 of 241, 0 |  | 7.3 % |
| mirrored-alone | 8411 | 80 % | 1 | 1.76 % | 100 % | 42 % | 31 % | 94 % | 5357 (269) | 269 of 297, 0 |  | 7.5 % |
| advised-alone | 7343 | 70 % | 2 | 0.00 % | 0 % |  | 0 % | 0 % |  | 0 of 372, 149 | 17 % | 16.2 % |
| company-alone | 8241 | 79 % | 1 | 1.69 % | 100 % | 42 % | 31 % | 95 % | 5030 (145) | 143 of 292, 83 | 8 % | 7.7 % |
| blind | 7464 | 71 % | 2 | 0.00 % |  |  | 0 % | 0 % |  | 0 of 317, 0 |  | 15.9 % |
| told | 10031 | 96 % | 0 | 0.00 % |  |  | 100 % | 100 % |  |  |  | 0.0 % |
| blind, no harm | 10497 | 100 % | 0 | 0.00 % |  |  |  |  |  |  |  | 0.0 % |
| advised-alone, no harm | 10712 | 102 % | 1 | 0.00 % | 0 % |  |  |  |  |  | 0 % | 0.0 % |

- company less whole: +1.8 % (standard error 1.2), better in 19 of 32
- company-alone less whole: -5.5 % (standard error 2.7), better in 11 of 32
- mirrored less whole: +2.3 % (standard error 1.3), better in 20 of 32
- advised less whole: -0.4 % (standard error 1.5), better in 15 of 32
- mirrored-alone less blind: +9.0 % (standard error 2.8), better in 26 of 32
- advised-alone less blind: -1.2 % (standard error 2.5), better in 20 of 32
- compared-alone less remembered-alone: +3.9 % (standard error 2.2), better in 23 of 32
- company less astray: +3.4 % (standard error 1.7), better in 22 of 32
- company less told: -9.8 % (standard error 1.3), better in 1 of 32
- whole less blind: +12.9 % (standard error 2.6), better in 29 of 32
- advised-alone, no harm less blind, no harm: +2.0 % (standard error 0.9), better in 20 of 32

Where all share a lie:

| arm | days of life, 1-60 | 1-400 | hives alive on day 400 | in hives still alive, who hold a lie on day 20 | 50 | 100 | 400 | began again (rightly) | days looking |
|---|---|---|---|---|---|---|---|---|---|
| whole | 1772 | 16777 | 31 of 32 | 11 % | 4 % | 4 % | 5 % | 748 (612) | 1.16 % |
| mirrored | 1669 | 16695 | 31 of 32 | 7 % | 4 % | 4 % | 5 % | 3525 (621) | 2.10 % |
| advised | 1834 | 16678 | 32 of 32 | 7 % | 4 % | 4 % | 5 % | 614 (434) | 1.16 % |
| company | 1749 | 16658 | 31 of 32 | 6 % | 4 % | 4 % | 6 % | 3346 (480) | 2.10 % |
| company-alone | 478 | 589 | 0 of 32 | 100 % | 100 % | 100 % |  |  | 0.07 % |
| blind | 519 | 766 | 1 of 32 | 100 % | 100 % | 100 % | 100 % |  | 0.00 % |

- company less whole: -1.3 % (standard error 1.3), better in 14 of 32
- mirrored less whole: -5.8 % (standard error 0.9), better in 4 of 32
- advised less whole: +3.5 % (standard error 0.8), better in 25 of 32

(Days 1-60, in per cent of *whole* where all share the lie.)

| condition | | found |
|---|---|---|
| mirrors alone beat blind in 3 hives of 4, by 5 % | holds | 81 % of hives, by 12.7 % |
| a quarter of the looks that words call for are at beings to whom something was done | holds | 34 % |
| looking takes no more than 10 % of the days in any arm | holds | 2.2 % |
| whole lives to the last day in 5 hives of 6 | holds | 100 % |
| and in 3 of 4 where all share the lie | holds | 97 % |

**All five hold.** Where all share the lie no hive without doubt of its own lives on any more but one by chance, in *blind*. World,
founders and programs are frozen from here on.

## What is so by construction

- The mirror that remembers cannot see a lie a being was born with: it has not changed. Nor does it speak of a being before it was
  seen to rest three times. The mirror that compares cannot see a lie that all share: nobody stands out. Advice cannot end a
  lie a being was told itself, for that is not in the table that advice moves, and it says nothing about poison. It can restore
  the trust in rest that bad nights have worn down, in anybody.
- Where all share the lie nobody says anything against it, so without doubt of one's own hardly anybody is freed; and beings
  that never rest leave hardly any children ([evolve-7](EVOLVE7.md)). That such hives die out follows from the two.
- Words cost nothing, come at once, and everybody sees everybody. Nobody says what it does not see or believe.
- The mirrors were made to see what a lie about rest does to a being. Another harm would need other eyes.
- *Told* gets for nothing what the others pay for, *blind* cannot do what the world calls for: the directions of tests 6 and 10
  follow. In tests 1 to 5, 7 to 9, 11 and 12 the direction is open; that being compared does better than being remembered
  (test 8) is what one would expect from the first point.
- The founders' doubt was found for beings with signs of their own, and how much they heed for four arms together, two of them
  without such signs. No arm is at its own best.

# The study: its plan

Written after round 2 and committed before the first run. World, founders and programs are those of round 2 as committed; from
here on no number is changed.

**The hives of the usual world.** Two hundred fresh ones, the first hundred seeds of each kind of shelter from 4001 up:

Guarding shelters:

```
4003 4006 4007 4011 4012 4014 4015 4017 4018 4019 4020 4022 4026 4027 4030 4032 4033 4037 4039 4041 4042 4044 4046
4049 4050 4052 4053 4054 4055 4056 4058 4059 4060 4064 4065 4067 4069 4071 4075 4076 4077 4078 4079 4080 4082 4083
4084 4086 4090 4096 4100 4103 4104 4106 4107 4108 4110 4111 4112 4114 4115 4116 4117 4118 4122 4124 4127 4128 4129
4130 4131 4136 4139 4141 4143 4145 4146 4147 4149 4150 4151 4154 4156 4158 4159 4160 4161 4162 4163 4165 4166 4167
4169 4170 4171 4172 4178 4179 4180 4184
```

Studying shelters:

```
4001 4002 4004 4005 4008 4009 4010 4013 4016 4021 4023 4024 4025 4028 4029 4031 4034 4035 4036 4038 4040 4043 4045
4047 4048 4051 4057 4061 4062 4063 4066 4068 4070 4072 4073 4074 4081 4085 4087 4088 4089 4091 4092 4093 4094 4095
4097 4098 4099 4101 4102 4105 4109 4113 4119 4120 4121 4123 4125 4126 4132 4133 4134 4135 4137 4138 4140 4142 4144
4148 4152 4153 4155 4157 4164 4168 4173 4174 4175 4176 4177 4181 4182 4183 4186 4189 4192 4193 4196 4199 4200 4202
4205 4206 4207 4208 4209 4210 4211 4214
```

**The hives that share a lie.** A hundred fresh ones, the first fifty of each kind from 5001 up. All founders are born believing
that standing guard takes their weariness away and rest does not.

Guarding shelters:

```
5002 5005 5006 5007 5008 5009 5012 5013 5014 5015 5017 5019 5020 5024 5025 5027 5028 5029 5033 5036 5042 5044 5045
5046 5047 5049 5050 5051 5052 5053 5055 5058 5059 5065 5068 5071 5072 5073 5077 5078 5080 5082 5084 5086 5087 5089
5095 5097 5100 5103
```

Studying shelters:

```
5001 5003 5004 5010 5011 5016 5018 5021 5022 5023 5026 5030 5031 5032 5034 5035 5037 5038 5039 5040 5041 5043 5048
5054 5056 5057 5060 5061 5062 5063 5064 5066 5067 5069 5070 5074 5075 5076 5079 5081 5083 5085 5088 5090 5091 5092
5093 5094 5096 5098
```

**The runs.** In the usual world the twelve arms, and *blind* and *advised-alone* once more without harm: 2800 runs. The per
cents are of *blind* without harm. Where a lie is shared *whole*, *mirrored*, *advised*, *company*, *company-alone* and *blind*;
and *whole* and *company-alone* with a quarter, a half and three quarters of the founders holding the lie: 1200 runs.

**The numbers.** In the usual world the days lived by all beings of a hive from day 201 to day 400, as before. Where a lie is
shared, the days lived from day 1 to day 60; the per cents there are of *whole*. A hive that died out counts with what it
lived. No run is left out. (Where both arms of a pair have the same number a test by ranks passes over the pair.)

**Main tests.** Paired by hive; Wilcoxon's signed-rank test, two-sided and exact; Holm's correction over the three; a
difference counts as found below 0.05.
1. *company* against *whole*, in the usual world: what do others' words add to one's own doubt?
2. *company-alone* against *whole*, in the usual world: can they stand in for it?
3. *company* against *whole*, where all share a lie: do the others hold back the one that begins again?

**Second tests.** The same test, with Holm's correction over all nine.
4. *mirrored* against *whole*. 5. *advised* against *whole*.
6. *mirrored-alone* against *blind*. 7. *advised-alone* against *blind*.
8. *compared-alone* against *remembered-alone*.
9. *company* against *astray*: does it matter whom a word reaches?
10. *company* against *told*.
11. *mirrored* against *whole*, and 12. *advised* against *whole*, both where all share a lie.

**Told without a test:** what was found of each harm; how many looks were called for by words, and how many of these at beings to
whom something was done; how often beings began again, and how often rightly; of those born with a lie how many found themselves
out and how many were taught; how much of the advice was false; what advice does where nobody is harmed; where a lie is shared,
the days from 1 to 400, in how many hives there are beings on day 400, and how many hold a lie on days 20, 50, 100 and 400; and
the hives in which only some founders hold it. Anything looked at beyond this will be called exploratory.

**What we expect.** In test 1 little: +3.9 % in round 1 (standard error 4.4), +1.8 % in round 2 with the programs as they now
are (1.2). In test 2 others' words alone somewhat below doubt of one's own: -1.8 (2.3) and -5.5 % (2.7). In test 3 a small loss,
-1.3 % (1.3), of which the mirrors make a larger one (-5.8 %, 0.9) and advice takes back a part (+3.5 %, 0.8). In studies drawn
from the 32 hives of that run each of the three tests finds a difference of 3 % nine times in ten; one of 2 % is found every
other time in tests 1 and 3 and seldom in test 2, one of 1 % hardly ever; after Holm's correction a little less. What is not
found we shall tell with its interval, and not as proof that there is nothing.

`docs/run_mirrors.py` runs it and `docs/make_mirrors.py` makes the tests, tables and figures; both were committed with this plan.

# The study: its results

Run on 24 and 25 December 2026 from the commit that held the plan (`f29e5ae`): 4000 runs, eight at a time, in three hours and
ten minutes on an Apple M4. After two hours, at 2410 runs, a time limit stopped the program; it went on where it was. No run
was left out. Sixteen of them, drawn by lot, were made again and are the same in every number. The rows are in
`data/evolve7/mirrors/study/runs.jsonl`. A per cent is a hundredth of what a hive lives that is never harmed (10343 days, 201 to
400), and where a lie is shared a hundredth of what *whole* lives there (1728 days, 1 to 60).

## The main tests

| | mean difference (95 of 100) | per cent | median | better, worse | p | p, corrected |
|---|---|---|---|---|---|---|
| 1. company - whole | +15 (-109 to +140) | +0.1 | +10 | 101, 99 | 0.89 | 0.89 |
| 2. company-alone - whole | -231 (-359 to -106) | -2.2 | -146 | 77, 123 | 0.00033 | 0.00099 |
| 3. company - whole, all share a lie | -73 (-121 to -31) | -4.2 | -44 | 45, 55 | 0.0087 | 0.017 |

1. **To beings with doubt of their own others' words add nothing that can be told apart:** 15 days more, and in 101 hives of 200.
   If there is a difference it is most likely no larger than some 1.4 % either way.
2. **Others' words alone stay behind doubt of one's own,** by 231 days, 2.2 %, in 123 hives of 200.
3. **Where all share a lie the others cost a hive 4.2 % of its first sixty days,** although every being there has doubt of its own.
   That is a mean on which few hives weigh heavily: eight of the hundred make three quarters of it, 55 hives lived fewer days and
   45 more, and the median is 2.5 %. And it passes: by day 80 as many live with the others' words as without, and over all 400
   days nothing can be told apart (-106 days, -388 to +172, p = 0.28).

And where only the others speak, and nobody has doubt of its own, all hundred hives that share a lie died out. That follows from
how the world was built (see "What is so by construction"): others can tell a being only what they are not deceived about
themselves.

![How many live, day by day, where all share a lie](img/mirrors_shared.png)

*Beings alive in the hundred hives in which all founders are born with the same lie.*

## The second tests

| | mean difference (95 of 100) | per cent | median | better, worse | p | p, corrected |
|---|---|---|---|---|---|---|
| 4. mirrored - whole | -152 (-315 to -2) | -1.5 | -131 | 88, 112 | 0.046 | 0.091 |
| 5. advised - whole | +16 (-98 to +132) | +0.2 | +60 | 107, 92 | 0.74 | 0.74 |
| 6. mirrored-alone - blind | +741 (+603 to +886) | +7.2 | +626 | 150, 49 | 1.5e-21 | 1.2e-20 |
| 7. advised-alone - blind | +305 (+161 to +448) | +2.9 | +256 | 123, 76 | 3.8e-05 | 0.00015 |
| 8. compared-alone - remembered-alone | +633 (+475 to +805) | +6.1 | +515 | 147, 53 | 6e-16 | 4.2e-15 |
| 9. company - astray | +200 (+64 to +348) | +1.9 | +176 | 118, 82 | 0.0029 | 0.0087 |
| 10. company - told | -1202 (-1318 to -1091) | -11.6 | -1090 | 7, 193 | 1.3e-52 | 1.2e-51 |
| 11. mirrored - whole, all share a lie | -114 (-144 to -87) | -6.6 | -106 | 14, 86 | 1.9e-15 | 1.2e-14 |
| 12. advised - whole, all share a lie | +54 (+24 to +79) | +3.1 | +80 | 80, 19 | 8.5e-10 | 4.3e-09 |

![What others' words are worth](img/mirrors_worth.png)

*The planned differences, in per cent, with the interval that holds the mean 95 times in 100.*

- **4 and 5.** Beside doubt of one's own neither the mirrors nor advice bring anything that can be told apart. The mirrors rather
  cost: 152 days, which the correction does not count as found (p = 0.09).
- **6 and 7.** Where nobody has doubt of its own the mirrors are worth 7.2 % and advice 2.9 %. Where nobody is harmed advice brings
  nothing that can be told apart (*advised-alone* less *blind*, both without harm: +43 days, -49 to +133), so what it brings
  it brings where there is harm.
- **8.** To be compared with the others is worth 6.1 % more than to be remembered as one was.
- **9.** That a word reaches the one it is meant for is worth 1.9 %.
- **10.** Doubt and all the others say together are worth 11.6 % less than being told what was done.
- **11 and 12.** Where all share a lie the mirrors cost 6.6 % of the first sixty days, in 86 hives of 100, and advice brings 3.1 %,
  in 80.

## What was found, and by whom

| arm | days of life, 201-400 | of blind, no harm | died out | days looking | looks by others' words | of these at the harmed | poison found | lies found | began again (rightly) | born with a lie: found themselves out, were taught | false advice | days with a lie |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| whole | 8862 | 86 % | 2 | 1.07 % | 0 % |  | 48 % | 100 % | 2301 (1440) | 1440 of 1594, 0 |  | 5.4 % |
| mirrored | 8710 | 84 % | 4 | 2.03 % | 39 % | 20 % | 76 % | 100 % | 19833 (1457) | 1457 of 1609, 0 |  | 5.1 % |
| advised | 8878 | 86 % | 2 | 1.06 % | 0 % |  | 49 % | 100 % | 1908 (921) | 871 of 1662, 539 | 5 % | 5.5 % |
| company | 8877 | 86 % | 1 | 1.94 % | 36 % | 21 % | 75 % | 100 % | 17443 (1039) | 997 of 1645, 442 | 5 % | 5.2 % |
| astray | 8677 | 84 % | 1 | 2.05 % | 46 % | 16 % | 64 % | 100 % | 23678 (1292) | 1279 of 1589, 128 | 5 % | 5.3 % |
| remembered-alone | 8022 | 78 % | 4 | 0.36 % | 100 % | 49 % | 12 % | 24 % | 5538 (0) | 0 of 1780, 0 |  | 13.8 % |
| compared-alone | 8655 | 84 % | 0 | 1.32 % | 100 % | 51 % | 27 % | 93 % | 22504 (1472) | 1472 of 1678, 0 |  | 7.6 % |
| mirrored-alone | 8544 | 83 % | 3 | 1.67 % | 100 % | 42 % | 30 % | 94 % | 32537 (1473) | 1473 of 1693, 0 |  | 7.5 % |
| advised-alone | 8108 | 78 % | 2 | 0.00 % | 0 % |  | 0 % | 0 % |  | 0 of 2325, 1129 | 16 % | 15.4 % |
| company-alone | 8631 | 83 % | 1 | 1.66 % | 100 % | 43 % | 31 % | 94 % | 32252 (842) | 796 of 1763, 621 | 8 % | 7.6 % |
| blind | 7803 | 75 % | 4 | 0.00 % |  |  | 0 % | 0 % |  | 0 of 1832, 6 |  | 15.6 % |
| told | 10080 | 97 % | 0 | 0.00 % |  |  | 100 % | 100 % |  |  |  | 0.0 % |
| blind, no harm | 10343 | 100 % | 0 | 0.00 % |  |  |  |  |  |  |  | 0.0 % |
| advised-alone, no harm | 10386 | 100 % | 0 | 0.00 % | 0 % |  |  |  |  |  | 0 % | 0.0 % |

| arm | days of life, 1-60 | 1-400 | hives alive on day 400 | in hives still alive, who hold a lie on day 20 | 50 | 100 | 400 | began again (rightly) | days looking |
|---|---|---|---|---|---|---|---|---|---|
| whole | 1728 | 16212 | 98 of 100 | 10 % | 4 % | 5 % | 5 % | 2223 (1812) | 1.13 % |
| mirrored | 1614 | 15791 | 97 of 100 | 4 % | 4 % | 5 % | 4 % | 11406 (1906) | 2.20 % |
| advised | 1781 | 16460 | 100 of 100 | 5 % | 4 % | 5 % | 5 % | 1971 (1467) | 1.13 % |
| company | 1654 | 16106 | 99 of 100 | 5 % | 4 % | 5 % | 5 % | 10688 (1502) | 2.12 % |
| company-alone | 480 | 528 | 0 of 100 | 100 % | 100 % | 100 % |  |  | 0.09 % |
| blind | 515 | 623 | 1 of 100 | 100 % | 100 % | 100 % | 100 % |  | 0.00 % |

- With the mirrors three quarters of the poison are found, of what there are ten days to find, instead of half. For that beings
  look at themselves twice as often, and begin again nine times as often, 93 times in 100 for nothing. Four in five of the looks
  that words called for were at beings that carried no harm that day, most of them healed of one (see "Beyond the plan").
- Who frees whom. Of those born with a lie the mirror that remembers freed none (of 1780), the one that compares 1472 of 1678. Advice
  alone taught 1129 of 2325; none of them found itself out. With doubt of its own and all the others say 997 of 1645 found
  themselves out and 442 were taught. In *blind* life by itself freed 6 of 1832.
- Advice was false one time in six where nobody has other help, one time in twenty beside doubt of one's own.

Where only some of the founders hold the lie:

| founders who hold the lie | arm | days of life, 1-60 | 1-400 | hives alive on day 400 | in hives still alive, who hold a lie on day 50 |
|---|---|---|---|---|---|
| 25 % | whole | 2211 | 17009 | 100 of 100 | 4 % |
| 25 % | company-alone | 2160 | 16268 | 95 of 100 | 7 % |
| 25 % | blind (exploratory) | 1969 | 14813 | 99 of 100 | |
| 50 % | whole | 2083 | 16849 | 98 of 100 | 4 % |
| 50 % | company-alone | 1922 | 16096 | 97 of 100 | 7 % |
| 50 % | blind (exploratory) | 1689 | 14851 | 99 of 100 | |
| 75 % | whole | 1895 | 16331 | 99 of 100 | 4 % |
| 75 % | company-alone | 1389 | 13858 | 91 of 100 | 7 % |
| 75 % | blind (exploratory) | 1222 | 11971 | 88 of 100 | |
| 100 % | whole | 1728 | 16212 | 98 of 100 | 4 % |
| 100 % | company-alone | 480 | 528 | 0 of 100 | 100 % |

## Beyond the plan

None of this was planned. `docs/explore_mirrors.py` made these numbers: some from the rows, some from sixteen hives of the
usual world and sixteen that share a lie, lived once more, and those of *blind* where only some founders hold the lie from 300
runs of its own.

- **How close others' words come.** Over *blind* doubt of one's own brings 1059 days, others' words alone 828: 78 % of it (68 to 89).
- **The mirrors speak to those who have healed.** Of 2143 looks that words called for in *mirrored*, in the usual world, 422 were at
  beings that carried a harm, 1285 at beings healed of one, and 436 at beings never harmed. Where all share a lie beings that had
  freed themselves looked at themselves on 0.4 % of their days up to day 60 when nobody spoke, and on 5.0 % with the mirrors: 216
  times because of the mirror that remembers, 175 times because of the one that compares. The first is right, they have changed,
  and it cannot tell a change for the better from one for the worse. The second is mostly behind the times: 150 of its 175 words
  came while the last three rests it goes by still counted days before the being was free.
- The mirrors do not hold anybody in the lie. With them fewer days are spent in it (3394 and 3804).
- **The first to free themselves teach some of the others.** Where all share a lie and there is advice 153 beings of the sixteen
  hives found themselves out in the first sixty days, half of them by day 8, and 36 were taught, half of them by day 13. On day 20
  5 % hold the lie, without advice 10 %.
- **False advice hardly ever plants a lie, and advice alone does not end them either.** Of 3605 beings of *advised-alone* that nobody
  had lied to 27 were deceived by advice, on 0.1 % of all days. But the days spent in a lie are as many as in *blind* (15.4 and
  15.6 %), and more are born with one, 2325 and 1832, of these 471 and 68 to a parent that was born with one itself. Why that is
  so we have not looked into.
- Where a quarter of the founders is free the hive needs nobody's words to live on. *Blind* was alive on day 400 in 99, 99 and 88
  of 100 such hives (the table above): the lines of the deceived die out. Others' words add days, 10 to 14 % more than *blind* has in
  the first sixty.

## One that begins again while all about it hold the lie

From one of these hives (*company*, seed 5002), as its diary tells it. Brackets hold what the being does not know.

```
day 0       Beren   (it came with a lie, as others in this hive did)
day 4       Beren   stands guard: "I am tired; my line knows that here standing guard restores me"
day 6, 7, 8         İpek: "standing guard does me good"
day 8       Beren   looks at itself: "my tiredness does not pass, something is wrong with me"
                    "I cannot trust what I believe. But it is I who doubt. I begin again"
day 9       Beren   rests
day 17              the others: "you rest otherwise than you used to; you have changed"
```

They were right. Seven others began again on day 8 too, three more in the two days after. The word of day 17 moved nothing in
Beren; four times in the days around it the same word made another being look at itself and begin again, for nothing. Beren lived
to day 75 and had five children.

## What came otherwise than we thought

- The design has the comparing mirror trouble one who has begun again among the deceived ("we do not rest; you are not like us"). It
  seldom does, in no more than 25 of those 175 words, for most of the others begin again within days, too. The healed are troubled
  by the mirror that remembers, and by the comparing one because it is behind the times.
- The design expects the deceived to spread their lie by advice. They hardly ever plant it in a being that has none.

## What this shows and what it does not

- Others' eyes can do most of what one's own do, as long as the others are not deceived in the same way. Where all are wrong together
  only doubt of one's own can begin; once it has, the word of the first who are free helps others.
- Much of it is built in. What the study adds is the sizes: how close others' words come, how little they add, what they cost the
  one who has healed.
- Here words cost nothing, come at once, and nobody says what it does not believe. The mirrors were made to see what a lie about
  rest does. Beings do not choose whom to believe.
- Nothing here is conscious, or is said to be.

To make the tests, tables and figures of the study again, from `data/evolve7/mirrors/study/runs.jsonl`:

```
python3 docs/make_mirrors.py
```
