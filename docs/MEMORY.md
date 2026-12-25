# evolve-8: a hive that remembers what nobody alive has seen

Stage 3 of the beings ([design](superpowers/specs/2026-12-25-tesseract-beings-that-remember-design.md)). A great hunger comes
back every four months or so, when all who lived through the last one are dead. For seven evenings before it the sky is red.
Instinct says that something is coming, and not what to do. What gets one through is different from hive to hive. Can a hive
still know it when nobody in it has seen it, and by what: by birth, by stories from mouth to mouth, by storytellers, or by a
book? And what does old knowledge cost when the world has changed?

This file tells the pilot, then the plan of the study, committed before its first run, then its results. The readers it speaks of
are automated ones that had no part in what they checked, not persons.

The programs: `memory.py` (on `selves.py`, which it leaves as it is), `diary.py`, `docs/pilot_memory.py`,
`docs/run_memory.py`, `docs/make_memory.py`.

Nothing here is conscious, or is said to be.

## The world

That of [evolve-7](EVOLVE7.md), and in it:

- **The great hunger** begins between day 90 and 120 and then every 120 to 150 days, and lasts 24. 4 % of the food is left. Lives
  last 40 to 80 days, so when it returns nobody is alive who saw the last one.
- **The sign:** on the seven evenings before, the sky is red, and every being sees it.
- **What gets one through** is one of three things, to store food, to study or to stand guard, drawn by lot for each hive. Who
  did it on four of the seven days loses 1.9 energy a day less in the hunger; on fewer days, less in proportion. The other two
  help nothing. Nobody is told which it is.
- **Setting one's mind.** On the first red evening each being chooses one of the three, the likelier the more it believes in it,
  by lot when it knows nothing. Until it has done it on four days that weighs with its hunger and its weariness in what it does.
- **The story.** On the last day of a hunger all who are alive know of everybody who was there at its beginning what they had done
  in the red evenings, whether they starved, and if not how well they came through. From that they draw what helps, by the rule
  by which these beings learn everything (ridge regression, so that luck gets its part). It can be the wrong lesson. Who died of
  old age or in a storm in those days is no lesson and is not in the story.
- **Forgetting.** A being holds to its end what it has lived through. What it was only told is three tenths nearer to knowing
  nothing each time it is handed on, by birth or by word; one tenth when a storyteller gave a day to it. A being that begins
  again (evolve-7) puts this aside with the rest.
- **The world that changes** is the same to the day until the red evenings before the third hunger. From then on another of the
  three helps. No sign tells of it.

## How a hive can remember

| arm | by birth, paler | from mouth to mouth | storytellers | a book |
|---|---|---|---|---|
| forgets | | | | |
| descent | yes | | | |
| told | yes | every evening each being hears one other, drawn by lot | | |
| tellers | yes | | one in four, from age 30 | |
| written | yes | | | read on the first red evening |
| both | yes | yes | | yes |
| weighed | yes | | | yes, an entry 80 days older counts half |
| knowing | the world tells what helps, and when it has changed | | | |

Of what it hears a being keeps what is less pale than what it holds. Who has lived through a hunger heeds no story of another.

**A storyteller** that is thirty days old or older and knows something that the young do not feels that this should not die with
it, and weighs that with its hunger, its weariness and the rest. A day of telling is a day it does not feed, rest or work. Up to
ten of those not older than twenty listen. That a day given to it hands a story on better than a word by the way was set by
hand: without it the day would buy nothing.

**The book** holds the story of every hunger, all entries as they were. Writing and reading cost nothing, and neither does
hearing.

Until the first hunger is over every arm but *knowing* lives the same days, and the arms without storytellers go on living the
same days until the evenings turn red for the second time. So what is compared between them begins where memory begins.

## What was changed while it was built

- In a first form every being did a little of all three, and nobody could tell what had helped: four hives of ten drew the right
  lesson. Since each sets its mind on one, nine of ten do.
- The story first counted everybody who had died in those days, and a good third of a hive dies of old age in 24 days whatever it
  did. Half of the hives with storytellers then drew the wrong lesson from the second hunger. Now only who starved counts as one
  who did not get through.
- A storyteller's wish to tell was first so strong that old beings told while they starved.
- Who hears whom was drawn from the same stream of chance as what a being sets its mind on, so that arms parted in the first hunger
  for no reason. Now they part where memory does. (Seen while a first run of the pilot was under way, which was stopped and not
  looked at.)

## What the pilot asked

Five conditions, set in the design, in sixteen hives, all arms, each hive in both worlds:

1. when a hunger returns nobody who lived through the last one is alive, in nine cases of ten;
2. *knowing* beats *forgets* in three hives of four, and by 15 % on average: what there is to know matters;
3. at least half of the hives that forget live to day 600;
4. seven hives of ten draw the right lesson from the first hunger;
5. a run takes less than ten minutes.

## Round 1 (seeds 2901-2916)

"Knew what helps" and "ready" count beings over all hives: how many could have said what helps when the evenings turned red, and how
far they had made themselves ready when the hunger began. In brackets, by how many mouths the story had come on average. *Knowing*
is told by the world and knows nothing of its own.

**The world stays as it is.** Days of life are those of all beings from the second hunger to day 600.

| arm | days of life | of forgets | alive at the end | knew what helps, 2nd (mouths) | 3rd | 4th | ready and starved, 1st | 2nd | 3rd | 4th | right lesson from the first |
|---|---|---|---|---|---|---|---|---|---|---|---|
| forgets | 9370 | 100 % | 12 of 16 | 0 % (0.0) | 0 % (0.0) | 0 % (0.0) | 35 %, 17 % | 33 %, 9 % | 35 %, 13 % | 33 %, 12 % | 88 % |
| descent | 11085 | 118 % | 13 of 16 | 82 % (3.1) | 73 % (2.8) | 61 % (2.7) | 35 %, 17 % | 67 %, 4 % | 58 %, 7 % | 58 %, 5 % | 88 % |
| told | 11501 | 123 % | 12 of 16 | 97 % (2.1) | 99 % (2.0) | 88 % (2.0) | 35 %, 17 % | 77 %, 4 % | 71 %, 5 % | 67 %, 5 % | 88 % |
| tellers | 10456 | 112 % | 12 of 16 | 89 % (2.5) | 84 % (2.3) | 95 % (2.4) | 35 %, 17 % | 77 %, 3 % | 75 %, 5 % | 72 %, 5 % | 88 % |
| written | 13288 | 142 % | 15 of 16 | 97 % (1.0) | 99 % (1.0) | 100 % (1.0) | 35 %, 17 % | 88 %, 2 % | 92 %, 1 % | 91 %, 2 % | 88 % |
| both | 13216 | 141 % | 15 of 16 | 97 % (1.0) | 99 % (1.0) | 99 % (1.0) | 35 %, 17 % | 88 %, 2 % | 92 %, 0 % | 93 %, 1 % | 88 % |
| weighed | 12947 | 138 % | 14 of 16 | 97 % (1.0) | 99 % (1.0) | 100 % (1.0) | 35 %, 17 % | 89 %, 3 % | 90 %, 1 % | 91 %, 0 % | 88 % |
| knowing | 15144 | 162 % | 16 of 16 | 0 % (0.0) | 0 % (0.0) | 0 % (0.0) | 95 %, 1 % | 98 %, 1 % | 96 %, 1 % | 96 %, 0 % | 100 % |

- told less descent: +4.4 % (standard error 8.3), better in 9 of 16
- written less told: +19.1 % (standard error 8.0), better in 13 of 16
- tellers less descent: -6.7 % (standard error 12.6), better in 9 of 16
- tellers less told: -11.2 % (standard error 10.2), better in 5 of 16
- descent less forgets: +18.3 % (standard error 8.0), better in 12 of 16
- weighed less written: -3.6 % (standard error 3.6), better in 5 of 16
- both less written: -0.8 % (standard error 0.5), better in 1 of 16
- knowing less written: +19.8 % (standard error 14.0), better in 10 of 16
- knowing less forgets: +61.6 % (standard error 12.3), better in 16 of 16

**The world changes before the third hunger.** Days of life are those in the sixty days from the beginning of the third.

| arm | days of life | of forgets | alive at the end | knew what helps, 2nd (mouths) | 3rd | 4th | ready and starved, 1st | 2nd | 3rd | 4th | right lesson from the first |
|---|---|---|---|---|---|---|---|---|---|---|---|
| forgets | 1189 | 100 % | 13 of 16 | 0 % (0.0) | 0 % (0.0) | 0 % (0.0) | 35 %, 17 % | 33 %, 9 % | 30 %, 11 % | 33 %, 10 % | 88 % |
| descent | 936 | 79 % | 11 of 16 | 82 % (3.1) | 0 % (2.8) | 90 % (3.4) | 35 %, 17 % | 67 %, 4 % | 19 %, 20 % | 71 %, 3 % | 88 % |
| told | 867 | 73 % | 12 of 16 | 97 % (2.1) | 0 % (2.0) | 86 % (2.4) | 35 %, 17 % | 77 %, 4 % | 12 %, 30 % | 73 %, 2 % | 88 % |
| tellers | 747 | 63 % | 10 of 16 | 89 % (2.5) | 0 % (2.3) | 91 % (3.1) | 35 %, 17 % | 77 %, 3 % | 10 %, 32 % | 77 %, 3 % | 88 % |
| written | 754 | 63 % | 7 of 16 | 97 % (1.0) | 0 % (1.0) | 21 % (1.0) | 35 %, 17 % | 88 %, 2 % | 5 %, 35 % | 29 %, 25 % | 88 % |
| both | 770 | 65 % | 6 of 16 | 97 % (1.0) | 0 % (1.0) | 22 % (1.0) | 35 %, 17 % | 88 %, 2 % | 5 %, 34 % | 28 %, 27 % | 88 % |
| weighed | 702 | 59 % | 10 of 16 | 97 % (1.0) | 0 % (1.0) | 47 % (1.0) | 35 %, 17 % | 89 %, 3 % | 3 %, 38 % | 56 %, 4 % | 88 % |
| knowing | 2492 | 210 % | 16 of 16 | 0 % (0.0) | 0 % (0.0) | 0 % (0.0) | 95 %, 1 % | 98 %, 1 % | 96 %, 1 % | 96 %, 1 % | 100 % |

- written less told: -9.6 % (standard error 9.3), better in 3 of 16
- written less forgets: -36.6 % (standard error 11.4), better in 3 of 16
- told less forgets: -27.0 % (standard error 9.9), better in 2 of 16
- descent less forgets: -21.3 % (standard error 9.1), better in 4 of 16
- tellers less told: -10.2 % (standard error 9.3), better in 7 of 16

From the third hunger to the end:

- weighed less written: +16.0 % (standard error 7.5), better in 9 of 16
- both less written: -3.8 % (standard error 5.7), better in 3 of 16
- told less written: +41.4 % (standard error 11.2), better in 12 of 16
- written less forgets: -37.5 % (standard error 11.4), better in 4 of 16

(All in per cent of what hives that forget live over the same time in the same world.)

| condition | | found |
|---|---|---|
| when a hunger returns nobody who lived through the last one is alive, in 9 cases of 10 | holds | 100 % of 677 |
| knowing beats forgets in 3 hives of 4, by 15 % of the days from the second hunger on | holds | 100 % of hives, by 61.6 % |
| half of the hives that forget live to the end | holds | 75 % |
| 7 hives of 10 draw the right lesson from the first hunger | holds | 88 % |
| a run takes less than ten minutes | holds | the longest 70 s |

**All five hold,** so there was no second round. World, arms and numbers are those of round 1 from here on.

## What is so by construction

- Nobody who saw the last hunger is ever alive at the next: from the end of one to the red evenings of the next at least 90 days
  pass, and nobody lives longer than 80.
- A book in which nothing fades keeps more than stories that do. Test 2 asks how much more, and whether that matters for life.
- Where what helps has changed, who believes in the old is worse off than who believes in nothing. Tests 3 and 10 ask how much, and
  whether a book misleads more than stories.
- Who reads the book counts every being of every entry, some twenty for each hunger, and what it had heard as one. So stories
  beside a book hardly change what a being believes: in 12 of the pilot's 16 hives *both* and *written* lived the same days. Test 7
  can hardly find anything.
- With one entry in the book *weighed* differs little from *written*. Where the world stays old and new pages say the same, so
  test 8 can hardly find much; after the change the direction of test 11 is what one would expect.
- *Knowing* gets for nothing what the others have to keep. The direction of test 9 follows.
- Writing, reading and hearing cost nothing. A storyteller pays with days of its own, and that its story loses a tenth and not three
  was set by hand: how *tellers* does against *told* depends on both.
- No arm but the ones with storytellers can live otherwise than *forgets* before the evenings turn red for the second time.
- The open questions are the first main test, the sizes of the others, and what storytellers are worth.

# The study: its plan

Written after round 1 and committed before the first run. World, arms and numbers are those of round 1 as committed; from here on no
number is changed.

**The hives.** Two hundred fresh ones, the first hundred seeds of each kind of shelter from 6001 up. What helps in the hunger falls as
it may: in 64 to store food, in 71 to study, in 65 to stand guard.

Guarding shelters from storms:

```
6002 6003 6005 6007 6009 6011 6012 6013 6015 6016 6018 6019 6022 6024 6028 6029 6032 6035 6036 6042 6044 6048 6050
6051 6052 6057 6058 6059 6060 6062 6063 6064 6066 6067 6068 6069 6073 6076 6081 6082 6083 6084 6085 6090 6091 6093
6095 6097 6098 6100 6101 6102 6103 6110 6112 6115 6116 6121 6122 6124 6125 6126 6130 6134 6136 6137 6138 6139 6140
6143 6144 6146 6150 6151 6152 6154 6158 6160 6161 6162 6163 6165 6166 6167 6169 6171 6173 6174 6175 6179 6180 6181
6183 6185 6187 6192 6195 6196 6197 6198
```

Studying shelters from storms:

```
6001 6004 6006 6008 6010 6014 6017 6020 6021 6023 6025 6026 6027 6030 6031 6033 6034 6037 6038 6039 6040 6041 6043
6045 6046 6047 6049 6053 6054 6055 6056 6061 6065 6070 6071 6072 6074 6075 6077 6078 6079 6080 6086 6087 6088 6089
6092 6094 6096 6099 6104 6105 6106 6107 6108 6109 6111 6113 6114 6117 6118 6119 6120 6123 6127 6128 6129 6131 6132
6133 6135 6141 6142 6145 6147 6148 6149 6153 6155 6156 6157 6159 6164 6168 6170 6172 6176 6177 6178 6182 6184 6186
6188 6189 6190 6191 6193 6194 6199 6200
```

**The runs.** Each hive lives 600 days in each of the eight arms, once in a world that stays as it is and once in one that changes
before the third hunger: 3200 runs. Every hive meets four hungers in that time, if it lives; four of the two hundred see a fifth
begin, which counts in the days and is not in the tables.

**The numbers.** Where the world stays, the days lived by all beings of a hive from the beginning of the second hunger to day 600.
Where it changes, the days lived in the sixty days from the beginning of the third hunger, and for test 11 those from there to day
600. For test 12, what the change does to a hive: its days in those sixty days, less those the same hive lives in them where
nothing changes. A hive that has died out lives no days.

**The main tests:**

1. *told* against *descent*, where the world stays: do stories keep what birth alone loses?
2. *written* against *told*, where it stays: does a book keep more than stories?
3. *written* against *told*, where it changes: does a book mislead more?

**The second tests:**

4. *tellers* against *descent*, where it stays: are the storytellers' days well spent?
5. *tellers* against *told*, where it stays: do a few who teach do as well as all who chat?
6. *descent* against *forgets*, where it stays: what does birth hand on?
7. *both* against *written*, where it stays: do stories add to a book?
8. *weighed* against *written*, where it stays: what does it cost to trust old pages less where they are right?
9. *knowing* against *written*, where it stays: how much does a book lack?
10. *written* against *forgets*, where it changes: is no memory better than one that is out of date?
11. *weighed* against *written*, from the change to the end: does it help to trust old pages less?
12. *written* against *told*, what the change does to a hive: test 3 with the hive itself as the measure, for a hive with a book meets
    the third hunger with some more beings.

Tests are of hives in pairs, exact, two-sided (Wilcoxon's signed ranks), corrected by Holm's method within each of the two
families. With each stands the mean difference, where it lies 95 times in 100 when the hives are drawn again, its median, and in
how many hives the arm did better and worse. Per cents are of what hives that forget live over the same time in the same world.

**Told without a test,** hunger by hunger and in both worlds: how many knew what helps, by how many mouths, how many were ready, how
many starved; how often a hive drew the wrong lesson; how many hives died out; how many days the storytellers gave. Whatever else is
looked at afterwards is called exploratory.

**Runs made again.** Sixteen runs, drawn by lot, are made once more after the study with the committed programs and must be the same.

**If it is stopped** it goes on where it was, with the same programs or not at all.
