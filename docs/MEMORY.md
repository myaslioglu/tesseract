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
| knowing | from the second hunger on the world tells what helps, also when it has changed | | | |

Of what it hears a being keeps what is less pale than what it holds. Who has lived through a hunger heeds no story of another.

**A storyteller** that is thirty days old or older and knows something that the young do not feels that this should not die with
it, and weighs that with its hunger, its weariness and the rest. A day of telling is a day it does not feed, rest or work. Up to
ten of those not older than twenty listen. That a day given to it hands a story on better than a word by the way, with a tenth of
it lost and not three, was set by hand.

**The book** holds the story of every hunger, all entries as they were. Writing and reading cost nothing, and neither does
hearing.

Until the first hunger is over all arms live the same days, and all but *tellers* go on living the same days until the evenings
turn red for the second time. So what is compared between them begins where memory begins.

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

The tables of the first form are not repeated here, for a reader found faults in it that are told below; its rows are in
`data/evolve8/round-1.json`. The conditions:

| condition | | found |
|---|---|---|
| when a hunger returns nobody who lived through the last one is alive, in 9 cases of 10 | holds | 100 % of 677 |
| knowing beats forgets in 3 hives of 4, by 15 % of the days from the second hunger on | holds | 100 % of hives, by 61.6 % |
| half of the hives that forget live to the end | holds | 75 % |
| 7 hives of 10 draw the right lesson from the first hunger | holds | 88 % |
| a run takes less than ten minutes | holds | the longest 70 s |

**All five hold.**

## A reader before the study, and what was changed after it

A reader who had no part in it went through program, plan and analysis, with hives of its own (seeds 53001-53040). It found no way
by which a being could learn beforehand what helps, the arms parting on the days on which the text says they do, the statistics
right against its own, and every number of the pilot. But it advised against beginning the study:

- **One question would have been answered wrongly.** *Knowing* was told what helps before the first hunger already, when no book can
  hold anything, and so came through it better than all others. "How much does a book lack?" would have been answered with 20 % in
  the pilot; two thirds of that were one hive that the first hunger ended in every other arm. Now the world tells it from the
  second hunger on. In 27 of the reader's hives a book then lacked 1.5 % (standard error 1.9).
- **One test measured something else than it said.** What the change does to a hive, against the same hive without it, was to show
  again whether a book misleads more than stories. But a hive with a book has more to lose, for it did better before: the
  difference follows from the second main test. It was dropped.
- **The dearer cost was not asked for.** The third main test looks at the sixty days from the third hunger on. In the pilot hives
  with a book lived 62 % of what hives that forget live from there to the end, hives with stories 104 %. That is now a planned test.
- **What the weights force was not said:** see below, the third and fourth point.
- **Lessons.** The analysis told of wrong lessons only where the world stays; and a hive in which nobody was left counted as having
  drawn a wrong one. Both worlds are told now, and hives that nobody was left in apart.
- **The diary said of a hunger "alive: 8 of 9 who stored food",** and left out without a word who had died of old age or in a storm.
  Now it says so.
- The plan said nothing of what to say when ranks and means point to different sides; the mouths a story had come by were
  counted for beings, too, that held no story; and the script that makes the runs could lose rows when stopped at the wrong
  moment, went on with other founders without a word, and left its workers behind.
- With two hundred hives the first main test would have found a difference like the pilot's in seven to nine cases of ten. There
  are three hundred now.

Then it looked once more, at the changes. It found the programs mended, and in the text a rule for reading the tests that could be
read in two ways, and a sentence of ours that was not true: that readers go on believing the pages even if most of the hive had
done what helps now. We had tried that on pages we made up. In hives it is otherwise, as it now says below.

## Round 1 again, with the programs as they now are (`data/evolve8/round-1-again.json`)

"Knew what helps" counts the beings of all hives on the first red evening; in brackets, by how many mouths the story had come to
those who held one. *Knowing* is told by the world and holds nothing of its own. "Ready" is how far those who saw the hunger begin
had done what helps; who was alive at its end or starved is counted of the same, and the others died of old age or in storms.

**The world stays as it is.** Days of life are those of all beings from the second hunger to day 600.

| arm | days of life | of forgets | alive at the end | knew what helps, 2nd (mouths) | 3rd | 4th | right lesson from the first |
|---|---|---|---|---|---|---|---|
| forgets | 9370 | 100 % | 12 of 16 | 0 % | 0 % | 0 % | 88 % |
| descent | 11085 | 118 % | 13 of 16 | 82 % (3.4) | 73 % (3.1) | 61 % (3.1) | 88 % |
| told | 11501 | 123 % | 12 of 16 | 97 % (2.1) | 99 % (2.0) | 88 % (2.0) | 88 % |
| tellers | 10983 | 117 % | 13 of 16 | 89 % (2.6) | 84 % (2.4) | 86 % (2.6) | 88 % |
| written | 13288 | 142 % | 15 of 16 | 97 % (1.0) | 99 % (1.0) | 100 % (1.0) | 88 % |
| both | 13216 | 141 % | 15 of 16 | 97 % (1.0) | 99 % (1.0) | 99 % (1.0) | 88 % |
| weighed | 12947 | 138 % | 14 of 16 | 97 % (1.0) | 99 % (1.0) | 100 % (1.0) | 88 % |
| knowing | 13256 | 141 % | 15 of 16 | 0 % | 0 % | 0 % | 88 % |

| arm | ready, 1st | 2nd | 3rd | 4th | alive at its end, 1st | 2nd | 3rd | 4th | starved, 1st | 2nd | 3rd | 4th |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| forgets | 35 % | 33 % | 35 % | 33 % | 28 % | 39 % | 41 % | 37 % | 17 % | 9 % | 13 % | 12 % |
| descent | 35 % | 67 % | 58 % | 58 % | 28 % | 44 % | 47 % | 43 % | 17 % | 4 % | 7 % | 5 % |
| told | 35 % | 77 % | 71 % | 67 % | 28 % | 45 % | 51 % | 52 % | 17 % | 4 % | 5 % | 5 % |
| tellers | 35 % | 77 % | 75 % | 69 % | 28 % | 46 % | 50 % | 49 % | 17 % | 3 % | 5 % | 6 % |
| written | 35 % | 88 % | 92 % | 91 % | 28 % | 47 % | 59 % | 57 % | 17 % | 2 % | 1 % | 2 % |
| both | 35 % | 88 % | 92 % | 93 % | 28 % | 47 % | 59 % | 55 % | 17 % | 2 % | 0 % | 1 % |
| weighed | 35 % | 89 % | 90 % | 91 % | 28 % | 47 % | 59 % | 54 % | 17 % | 3 % | 1 % | 0 % |
| knowing | 35 % | 98 % | 95 % | 96 % | 28 % | 48 % | 60 % | 55 % | 17 % | 1 % | 1 % | 1 % |

- told less descent: +4.4 % (standard error 8.3), better in 9 of 16
- written less told: +19.1 % (standard error 8.0), better in 13 of 16
- tellers less descent: -1.1 % (standard error 10.8), better in 9 of 16
- tellers less told: -5.5 % (standard error 11.8), better in 6 of 16
- descent less forgets: +18.3 % (standard error 8.0), better in 12 of 16
- weighed less written: -3.6 % (standard error 3.6), better in 5 of 16
- both less written: -0.8 % (standard error 0.5), better in 1 of 16
- knowing less written: -0.3 % (standard error 2.4), better in 6 of 16
- knowing less forgets: +41.5 % (standard error 8.0), better in 14 of 16

**The world changes before the third hunger.** Days of life are those in the sixty days from the beginning of the third.

| arm | days of life | of forgets | alive at the end | knew what helps, 2nd (mouths) | 3rd | 4th | right lesson from the first |
|---|---|---|---|---|---|---|---|
| forgets | 1189 | 100 % | 13 of 16 | 0 % | 0 % | 0 % | 88 % |
| descent | 936 | 79 % | 11 of 16 | 82 % (3.4) | 0 % (3.1) | 90 % (3.5) | 88 % |
| told | 867 | 73 % | 12 of 16 | 97 % (2.1) | 0 % (2.0) | 86 % (2.4) | 88 % |
| tellers | 757 | 64 % | 11 of 16 | 89 % (2.6) | 0 % (2.4) | 77 % (3.2) | 88 % |
| written | 754 | 63 % | 7 of 16 | 97 % (1.0) | 0 % (1.0) | 21 % (1.0) | 88 % |
| both | 770 | 65 % | 6 of 16 | 97 % (1.0) | 0 % (1.0) | 22 % (1.0) | 88 % |
| weighed | 702 | 59 % | 10 of 16 | 97 % (1.0) | 0 % (1.0) | 47 % (1.0) | 88 % |
| knowing | 2225 | 187 % | 15 of 16 | 0 % | 0 % | 0 % | 88 % |

| arm | ready, 1st | 2nd | 3rd | 4th | alive at its end, 1st | 2nd | 3rd | 4th | starved, 1st | 2nd | 3rd | 4th |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| forgets | 35 % | 33 % | 30 % | 33 % | 28 % | 39 % | 43 % | 38 % | 17 % | 9 % | 11 % | 10 % |
| descent | 35 % | 67 % | 19 % | 71 % | 28 % | 44 % | 32 % | 57 % | 17 % | 4 % | 20 % | 3 % |
| told | 35 % | 77 % | 12 % | 73 % | 28 % | 45 % | 25 % | 53 % | 17 % | 4 % | 30 % | 2 % |
| tellers | 35 % | 77 % | 10 % | 71 % | 28 % | 46 % | 19 % | 56 % | 17 % | 3 % | 32 % | 3 % |
| written | 35 % | 88 % | 5 % | 29 % | 28 % | 47 % | 20 % | 33 % | 17 % | 2 % | 35 % | 25 % |
| both | 35 % | 88 % | 5 % | 28 % | 28 % | 47 % | 20 % | 28 % | 17 % | 2 % | 34 % | 27 % |
| weighed | 35 % | 89 % | 3 % | 56 % | 28 % | 47 % | 19 % | 47 % | 17 % | 3 % | 38 % | 4 % |
| knowing | 35 % | 98 % | 95 % | 97 % | 28 % | 48 % | 58 % | 58 % | 17 % | 1 % | 2 % | 0 % |

- written less told: -9.6 % (standard error 9.3), better in 3 of 16
- written less forgets: -36.6 % (standard error 11.4), better in 3 of 16
- told less forgets: -27.0 % (standard error 9.9), better in 2 of 16
- descent less forgets: -21.3 % (standard error 9.1), better in 4 of 16
- tellers less told: -9.3 % (standard error 9.4), better in 7 of 16

From the third hunger to the end:

- written less told: -41.4 % (standard error 11.2), better in 3 of 16
- weighed less written: +16.0 % (standard error 7.5), better in 9 of 16
- written less forgets: -37.5 % (standard error 11.4), better in 4 of 16
- told less forgets: +3.8 % (standard error 7.3), better in 6 of 16

(All in per cent of what hives that forget live over the same time in the same world.)

| condition | | found |
|---|---|---|
| when a hunger returns nobody who lived through the last one is alive, in 9 cases of 10 | holds | 100 % of 673 |
| knowing beats forgets in 3 hives of 4, by 15 % of the days from the second hunger on | holds | 88 % of hives, by 41.5 % |
| half of the hives that forget live to the end | holds | 75 % |
| 7 hives of 10 draw the right lesson from the first hunger | holds | 88 % |
| a run takes less than ten minutes | holds | the longest 70 s |

**All five hold.** Of what the first form had shown only *knowing* and *tellers* changed: a storyteller whose story has faded to
nothing no longer tells it. World, arms and numbers are frozen from here on.

## What is so by construction

- Nobody who saw the last hunger is ever alive at the next: from the end of one to the red evenings of the next at least 90 days
  pass, and nobody lives longer than 80.
- Until the evenings turn red for the second time *descent* and *told* are the same beings; hearing costs nothing, and only a story
  that is less pale than one's own is kept. So at the second hunger *told* never holds less than *descent*. Test 1 asks what that
  is worth in days, not whether stories keep something. In the same way a book in which nothing fades keeps more than stories that
  do; test 2 asks what that is worth.
- **A page counts as much as one's own eyes.** From what it reads a being draws its lesson as from what it sees: every being on every
  page counts one, some fifteen to twenty for a hunger. All that it was told or born with counts, for each of the three things, as
  one. So who has only heard of two hungers and then sees a third in which something else helps believes its eyes at once, and who
  has read of them mostly goes on believing the pages. Not by their weight alone: where all follow the pages hardly anybody does
  what helps now, and nobody is left to show it. In 24 hives left to themselves 3 to 7 % did, and the new way was the one most
  believed in afterwards in three; in 27 where we had some 30 % do it, in twenty (tuning hives 2031-2046 and hives of the reader).
  Whether these beings trust their tradition or their eyes was put in to that extent. What it costs is what the study asks.
- Where what helps has changed, who believes in the old is worse off than who believes in nothing, and worse the more strongly it
  believes, as readers do. The directions of tests 3 and 10 are what one would expect; their sizes are open.
- Stories beside a book hardly change what a being believes, for the same reason: in 12 of the pilot's 16 hives *both* and *written*
  lived the same days. Test 7 can hardly find anything.
- *Weighed* reads the same pages, and old ones count less: before a new hunger that of the last one some two fifths, that of the one
  before an eighth. Where the world stays all pages say the same, so test 8 can hardly find much; after the change the direction
  of test 11 is what one would expect.
- *Knowing* is told what the others have to keep. It is told more than a book can hold when the world has changed or the hive had
  drawn the wrong lesson; and it is a little surer of it than a reader, and is told in the ten days in which a being that has begun
  again reads nothing.
- Writing, reading and hearing cost nothing. A storyteller pays with days of its own, and that its story loses a tenth and not three
  was set by hand: how *tellers* does against *told* depends on both.

# The study: its plan

Written after the reader and committed before the first run. World, arms and numbers are those of the round above as committed; from
here on no number is changed.

**The hives.** Three hundred fresh ones, the first hundred and fifty seeds of each kind of shelter from 6001 up. What helps in the
hunger falls as it may: in 103 to store food, in 102 to study, in 95 to stand guard; in 108 it is the same work that shelters from
storms.

Guarding shelters from storms:

```
6002 6003 6005 6007 6009 6011 6012 6013 6015 6016 6018 6019 6022 6024 6028 6029 6032 6035 6036 6042 6044 6048 6050
6051 6052 6057 6058 6059 6060 6062 6063 6064 6066 6067 6068 6069 6073 6076 6081 6082 6083 6084 6085 6090 6091 6093
6095 6097 6098 6100 6101 6102 6103 6110 6112 6115 6116 6121 6122 6124 6125 6126 6130 6134 6136 6137 6138 6139 6140
6143 6144 6146 6150 6151 6152 6154 6158 6160 6161 6162 6163 6165 6166 6167 6169 6171 6173 6174 6175 6179 6180 6181
6183 6185 6187 6192 6195 6196 6197 6198 6201 6202 6203 6206 6208 6210 6211 6212 6213 6216 6217 6218 6220 6223 6224
6225 6226 6227 6229 6230 6232 6234 6236 6241 6245 6248 6250 6251 6252 6253 6255 6257 6260 6262 6264 6266 6267 6268
6269 6271 6274 6276 6280 6284 6285 6286 6287 6292 6293 6296
```

Studying shelters from storms:

```
6001 6004 6006 6008 6010 6014 6017 6020 6021 6023 6025 6026 6027 6030 6031 6033 6034 6037 6038 6039 6040 6041 6043
6045 6046 6047 6049 6053 6054 6055 6056 6061 6065 6070 6071 6072 6074 6075 6077 6078 6079 6080 6086 6087 6088 6089
6092 6094 6096 6099 6104 6105 6106 6107 6108 6109 6111 6113 6114 6117 6118 6119 6120 6123 6127 6128 6129 6131 6132
6133 6135 6141 6142 6145 6147 6148 6149 6153 6155 6156 6157 6159 6164 6168 6170 6172 6176 6177 6178 6182 6184 6186
6188 6189 6190 6191 6193 6194 6199 6200 6204 6205 6207 6209 6214 6215 6219 6221 6222 6228 6231 6233 6235 6237 6238
6239 6240 6242 6243 6244 6246 6247 6249 6254 6256 6258 6259 6261 6263 6265 6270 6272 6273 6275 6277 6278 6279 6281
6282 6283 6288 6289 6290 6291 6294 6295 6299 6303 6304 6306
```

**The runs.** Each hive lives 600 days in each of the eight arms, once in a world that stays as it is and once in one that changes
before the third hunger: 4800 runs. Every hive meets four hungers in that time, if it lives; five of the three hundred see a fifth
begin, which counts in the days and is not in the tables.

**The numbers.** Where the world stays, the days lived by all beings of a hive from the beginning of the second hunger to day 600.
Where it changes, the days lived in the sixty days from the beginning of the third hunger, and for tests 11 and 12 those from there
to day 600. A hive that has died out lives no days.

**The main tests:**

1. *told* against *descent*, where the world stays: what are stories worth beside what birth hands on?
2. *written* against *told*, where it stays: is a book worth more than stories?
3. *written* against *told*, where it changes, in the sixty days: does a book mislead more?

**The second tests:**

4. *tellers* against *descent*, where it stays: are the storytellers' days well spent?
5. *tellers* against *told*, where it stays: a few who teach, or all who chat?
6. *descent* against *forgets*, where it stays: what is it worth that something is handed on by birth?
7. *both* against *written*, where it stays: do stories add to a book?
8. *weighed* against *written*, where it stays: what does it cost to trust old pages less where they are right?
9. *knowing* against *written*, where it stays: how much does a book lack?
10. *written* against *forgets*, where it changes, in the sixty days: is a memory that is out of date worse than none?
11. *weighed* against *written*, from the change to the end: does it help to trust old pages less?
12. *written* against *told*, from the change to the end: what does a book cost over the first two hungers after the change?

Tests are of hives in pairs, exact, two-sided (Wilcoxon's signed ranks), corrected by Holm's method within each of the two
families. With each stands the mean difference, where it lies 95 times in 100 when the hives are drawn again, its median, and in
how many hives the arm did better and worse. Per cents are of what hives that forget live over the same time in the same world.

**How it is read.** A difference counts as found when its corrected p is below 0.05. The mean points to a side when its interval
leaves out zero. The test asks whether hives mostly do better, the mean how many days there are more, and a few hives that die out
can pull the two apart. So where a difference is found and the interval holds zero we say that hives mostly do better, or worse, and
that it stays open how many days that is worth; where the interval leaves out zero on the other side we tell both and call neither
the result. Where a test finds nothing we say that nothing was found and which differences the interval leaves possible, and not
that the two are alike.

**What it does not ask.** Which way of remembering is best over all depends on how often the world changes; here it never does or
does once. And what becomes of a hive with a book after day 600 is not asked. The reader followed twelve of its own to day 900:
six were left, and before their sixth hunger three quarters of the beings had made themselves ready again.

**Told without a test,** hunger by hunger and in both worlds: how many knew what helps, by how many mouths, how many were ready,
how many came through, how many starved; the days from the change to the end, arm by arm; how often a hive drew the wrong lesson,
and in how many nobody was left to draw one; how many hives died out; how many days the storytellers gave; and for the third main
test the days for each being that saw the third hunger begin, since hives do not all meet it with the same number. Whatever else
is looked at afterwards is called exploratory.

**Runs made again.** Sixteen runs, drawn by a lot that is fixed in the program (`docs/run_memory.py --again 16`), are made once more
after the study and must be the same.

**If it is stopped** it goes on where it was, with the same programs, founders and NumPy or not at all.
