# evolve-8: a hive that remembers what nobody alive has seen

Stage 3 of the beings. A great hunger comes back every four months or so, when all who lived through the last one are dead. For
seven evenings before it the sky is red. Instinct says that something is coming, and not what to do. What gets one through is
different from hive to hive. Can a hive still know it when nobody in it has seen it, and by what: by birth, by stories from mouth
to mouth, by storytellers, or by a book? And what does old knowledge cost when the world has changed?

**In short,** from three hundred fresh hives and a plan fixed before the first run (all per cents are of the days that hives which
forget live over the same time): A hive can live by what nobody in it has seen. Handed on by birth alone, the palest way, it
already brings 24.8 % more days of life. Stories from mouth to mouth bring 4.8 % beside that, a few storytellers who give days of
their own to the young 5.4 %, and a book 11.5 % more than stories. But when the world has changed the more surely a hive remembers
the harder it is hit: in the sixty days from the first hunger after the change hives with a book live 23.6 % fewer days than hives
with stories and 42.9 % fewer than hives that forget. By the next hunger hives with stories mostly do the new thing; those with a
book mostly do not, and 147 of 300 have died out by day 600, of those that forget 70. That it goes in these directions follows in
good part from how the world was built; the sizes are what was found, for the numbers we set. Beyond the plan: birth, stories or a
book each alone bring most of what they bring together; and one young being that we made do what helps now, which nobody could
know, saves many a hive that lives by stories, while for a book that is not shown.

This file tells the pilot, then the plan of the study, committed before its first run, then its results. The readers it speaks of
are automated ones that had no part in what they checked, not persons.

> The programs named here, and the design that this report speaks of, are [the core of Tesseract](CORE.md) and are not in
> this repository, but for `docs/make_memory.py`, which makes the tests, tables and figures of the study from its rows. What
> was measured in every run is in [`data/evolve8/`](../data/evolve8/). Commits that are named here are those of the author's
> working repository, which is not public.

The programs: `memory.py` (on `selves.py`, which it leaves as it is), `diary.py`, `docs/pilot_memory.py`,
`docs/run_memory.py`, `docs/make_memory.py`, `docs/explore_memory.py`.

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

**Runs made again.** Sixteen runs, drawn by a lot that is fixed in the program (`docs/run_memory.py`), are made once more
after the study and must be the same.

**If it is stopped** it goes on where it was, with the same programs, founders and NumPy or not at all.

# The study: its results

Run on 25 December 2026 from the commit that held the plan (`7df9878`): 4800 runs, eight at a time, in five hours and twenty
minutes on an Apple M4, in three parts. A time limit stopped the first of them after two hours, at 1792 runs; it went on where it
was. No run was left out. Sixteen of them, drawn by the lot that was fixed beforehand, were made again and are the same in every
number. The rows are in `data/evolve8/study/runs.jsonl`. A per cent is a hundredth of what hives that forget live over the same
time in the same world: 9604 days from the second hunger to the end where the world stays; where it changes 1163 in the sixty days
from the third hunger, and 5746 from there to the end.

When the evenings turned red again nobody was alive who had lived through a hunger before, as it must be: 13023 times of 13023.

## The main tests

| | mean difference (95 of 100) | per cent | median | better, worse | p | p, corrected |
|---|---|---|---|---|---|---|
| 1. told - descent | +459 (+179 to +737) | +4.8 | +432 | 191, 91 | 1.2e-09 | 1.2e-09 |
| 2. written - told | +1108 (+886 to +1341) | +11.5 | +886 | 229, 53 | 4.6e-28 | 1.4e-27 |
| 3. written - told, it changes | -274 (-323 to -226) | -23.6 | -148 | 75, 203 | 2.9e-25 | 5.7e-25 |

1. **Stories are worth 4.8 % beside what birth hands on.** Hives in which each being hears one other every evening live 459 days
   more, 191 of the 300 do better and 91 worse.
2. **A book is worth 11.5 % more than stories,** 1108 days, in 229 hives; worse in 53. (Of what hives with stories live it is 8.9 %.)
3. **When it is out of date a book misleads more than stories do.** In the sixty days from the first hunger after the change hives
   with a book live 274 days fewer, 23.6 %, worse in 203 hives and better in 75. (Of what hives with stories live in them it is
   29.2 %.)

![How many had made themselves ready, hunger by hunger](img/memory_ready.png)

*How far the beings of all hives had made themselves ready when a hunger began, on average; five of the eight arms. Nobody had seen a
hunger before. The last point on the right is of the hives that were still there, 181 of 300 with a book and 219 with stories.*

## The second tests

| | mean difference (95 of 100) | per cent | median | better, worse | p | p, corrected |
|---|---|---|---|---|---|---|
| 4. tellers - descent | +522 (+207 to +827) | +5.4 | +554 | 199, 86 | 1.8e-10 | 8.8e-10 |
| 5. tellers - told | +63 (-246 to +372) | +0.7 | +32 | 157, 129 | 0.21 | 0.43 |
| 6. descent - forgets | +2377 (+2016 to +2746) | +24.8 | +1942 | 256, 30 | 6.5e-47 | 5.8e-46 |
| 7. both - written | +80 (-30 to +232) | +0.8 | +0 | 22, 28 | 0.63 | 0.63 |
| 8. weighed - written | -128 (-241 to -19) | -1.3 | +0 | 106, 138 | 0.012 | 0.035 |
| 9. knowing - written | +284 (+111 to +478) | +3.0 | +0 | 141, 79 | 4.5e-05 | 0.00018 |
| 10. written - forgets, it changes | -499 (-566 to -432) | -42.9 | -465 | 38, 241 | 2.6e-38 | 2.1e-37 |
| 11. weighed - written, after the change | +598 (+338 to +862) | +10.4 | +25 | 161, 75 | 1.3e-11 | 7.9e-11 |
| 12. written - told, after the change | -1924 (-2262 to -1592) | -33.5 | -1452 | 61, 217 | 1.7e-28 | 1.2e-27 |

![What each way of remembering is worth](img/memory_worth.png)

*The planned differences, with the interval that holds the mean 95 times in 100, in per cent of what hives that forget live over
the same time: 9604 days for the tests of the world that stays, 1163 for the sixty days and 5746 from the change to the end. So
lengths can be compared within each of the three, and not between them.*

- **4. The storytellers' days are well spent.** Some of the old who give days of their own to tell the young are worth 5.4 % beside
  what birth hands on.
- **5. Between a few who teach and all who chat nothing was found.** The interval leaves differences from -2.6 to +3.9 % possible.
  (Where the world has changed, which was not planned, hives with storytellers live 9.2 % fewer days in the sixty than hives in
  which all chat, -13.7 to -4.8; see "Beyond the plan".)
- **6. What parents hand on by birth is worth 24.8 % against forgetting.** That is the largest of these differences because it comes
  first: no arm has stories or a book without it, so it is not shown to be worth more than they are.
- **7.** Of stories beside a book nothing was found, as was to be expected: in 250 of the 300 hives the days are the same. The
  interval leaves differences from -0.3 to +2.4 % possible.
- **8.** To trust old pages less costs 1.3 % where they are right.
- **9.** A book lacks 3.0 % against being told by the world.
- **10. A memory that is out of date is worse than none.** In the sixty days hives with a book live 42.9 % fewer days than hives that
  forget.
- **11.** After the change it is worth 10.4 % to trust old pages less. The hives differ much: in 143 it brings more than 100 days,
  in 47 it costs more than 100, and in 94 it changes 25 or less.
- **12.** Over the first two hungers after the change a book costs 33.5 % against stories.

## What remembering brings, and what the change takes

| arm | the world stays, second hunger to the end | it changes: the sixty days from the third hunger | from there to the end | died out by day 600 |
|---|---|---|---|---|
| forgets | 9604 (100) | 1163 (100) | 5746 (100) | 70 |
| descent | 11981 (125) | 1004 (86) | 5960 (104) | 67 |
| told | 12440 (130) | 939 (81) | 5564 (97) | 84 |
| tellers | 12503 (130) | 831 (71) | 5168 (90) | 99 |
| weighed | 13420 (140) | 679 (58) | 4238 (74) | 128 |
| written | 13548 (141) | 664 (57) | 3640 (63) | 147 |
| both | 13627 (142) | 668 (57) | 3663 (64) | 148 |
| knowing | 13832 (144) | 2210 (190) | 8488 (148) | 30 |

(Days of life, and in brackets of a hundred that hives which forget live; the last column where the world changes, of 300 hives.)

What a hive loses in the first hunger after the change goes by how far its beings still did the old thing when it came. Where the
world stays, and the hive is the same until then, that is how ready they were for the third hunger: to 61 % with what birth hands
on, 70 with stories, 76 with storytellers, and 91 to 92 with a book. In that order they lose. From there to day 600 birth and
stories come to about what hives that forget live (+3.7 %, -1.8 to +9.4, and -3.2 %, -9.4 to +3.2), storytellers to 10.1 % less
(-16.5 to -3.6), a book to 36.6 % less (these differences were not planned).

## Hunger by hunger

**The world stays as it is**

| arm | days of life | of forgets | alive at the end | knew what helps, 2nd (mouths) | 3rd | 4th | right lesson from the first |
|---|---|---|---|---|---|---|---|
| forgets | 9604 | 100 % | 230 of 300 | 0 % | 0 % | 0 % | 98 % |
| descent | 11981 | 125 % | 264 of 300 | 85 % (3.1) | 80 % (3.0) | 79 % (3.0) | 98 % |
| told | 12440 | 130 % | 263 of 300 | 96 % (2.0) | 93 % (2.0) | 95 % (2.0) | 98 % |
| tellers | 12503 | 130 % | 259 of 300 | 90 % (2.6) | 90 % (2.4) | 92 % (2.4) | 98 % |
| written | 13548 | 141 % | 271 of 300 | 98 % (1.0) | 98 % (1.0) | 98 % (1.0) | 98 % |
| both | 13627 | 142 % | 272 of 300 | 98 % (1.0) | 99 % (1.0) | 98 % (1.0) | 98 % |
| weighed | 13420 | 140 % | 269 of 300 | 98 % (1.0) | 99 % (1.0) | 99 % (1.0) | 98 % |
| knowing | 13832 | 144 % | 276 of 300 | 0 % | 0 % | 0 % | 98 % |

| arm | ready, 1st | 2nd | 3rd | 4th | alive at its end, 1st | 2nd | 3rd | 4th | starved, 1st | 2nd | 3rd | 4th |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| forgets | 34 % | 32 % | 33 % | 33 % | 40 % | 37 % | 38 % | 37 % | 10 % | 12 % | 13 % | 12 % |
| descent | 34 % | 67 % | 61 % | 62 % | 40 % | 47 % | 46 % | 45 % | 10 % | 4 % | 6 % | 6 % |
| told | 34 % | 79 % | 70 % | 72 % | 40 % | 50 % | 49 % | 49 % | 10 % | 3 % | 5 % | 4 % |
| tellers | 34 % | 80 % | 76 % | 78 % | 40 % | 51 % | 50 % | 50 % | 10 % | 3 % | 4 % | 3 % |
| written | 34 % | 92 % | 92 % | 93 % | 40 % | 52 % | 54 % | 53 % | 10 % | 2 % | 1 % | 1 % |
| both | 34 % | 92 % | 92 % | 93 % | 40 % | 52 % | 54 % | 54 % | 10 % | 2 % | 2 % | 1 % |
| weighed | 34 % | 90 % | 91 % | 89 % | 40 % | 52 % | 54 % | 53 % | 10 % | 2 % | 2 % | 2 % |
| knowing | 34 % | 97 % | 96 % | 96 % | 40 % | 53 % | 55 % | 54 % | 10 % | 1 % | 1 % | 1 % |

**The world changes before the third hunger**

| arm | days of life | of forgets | alive at the end | knew what helps, 2nd (mouths) | 3rd | 4th | right lesson from the first |
|---|---|---|---|---|---|---|---|
| forgets | 1163 | 100 % | 230 of 300 | 0 % | 0 % | 0 % | 98 % |
| descent | 1004 | 86 % | 233 of 300 | 85 % (3.1) | 0 % (3.0) | 81 % (3.3) | 98 % |
| told | 939 | 81 % | 216 of 300 | 96 % (2.0) | 0 % (2.0) | 86 % (2.2) | 98 % |
| tellers | 831 | 71 % | 201 of 300 | 90 % (2.6) | 0 % (2.4) | 71 % (2.9) | 98 % |
| written | 664 | 57 % | 153 of 300 | 98 % (1.0) | 0 % (1.0) | 14 % (1.0) | 98 % |
| both | 668 | 57 % | 152 of 300 | 98 % (1.0) | 0 % (1.0) | 15 % (1.0) | 98 % |
| weighed | 679 | 58 % | 172 of 300 | 98 % (1.0) | 0 % (1.0) | 50 % (1.0) | 98 % |
| knowing | 2210 | 190 % | 270 of 300 | 0 % | 0 % | 0 % | 98 % |

| arm | ready, 1st | 2nd | 3rd | 4th | alive at its end, 1st | 2nd | 3rd | 4th | starved, 1st | 2nd | 3rd | 4th |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| forgets | 34 % | 32 % | 33 % | 32 % | 40 % | 37 % | 37 % | 37 % | 10 % | 12 % | 13 % | 13 % |
| descent | 34 % | 67 % | 19 % | 64 % | 40 % | 47 % | 30 % | 46 % | 10 % | 4 % | 20 % | 5 % |
| told | 34 % | 79 % | 14 % | 74 % | 40 % | 50 % | 27 % | 50 % | 10 % | 3 % | 24 % | 4 % |
| tellers | 34 % | 80 % | 12 % | 69 % | 40 % | 51 % | 24 % | 46 % | 10 % | 3 % | 28 % | 5 % |
| written | 34 % | 92 % | 3 % | 23 % | 40 % | 52 % | 17 % | 27 % | 10 % | 2 % | 34 % | 22 % |
| both | 34 % | 92 % | 4 % | 24 % | 40 % | 52 % | 18 % | 28 % | 10 % | 2 % | 34 % | 22 % |
| weighed | 34 % | 90 % | 4 % | 58 % | 40 % | 52 % | 18 % | 45 % | 10 % | 2 % | 34 % | 7 % |
| knowing | 34 % | 97 % | 96 % | 96 % | 40 % | 53 % | 55 % | 54 % | 10 % | 1 % | 1 % | 1 % |

- **Who has only heard it knows it as well, and follows it less.** Before the second hunger 96 % of the beings in hives with stories
  could have said what helps, and 98 % in hives with a book. But on average they had made themselves ready to 79 and to 92 %: what
  comes from another's mouth is paler, and a being follows a pale belief less surely.
- Fewer know it where there are storytellers, 90 %, and they are as ready, 80 %.
- In the first hunger after the change nearly all who have a book do what no longer helps: they are ready to 3 %, and 34 % starve.
  Those who forget are ready to 33 %, by chance, and 13 % starve.
- By the next hunger beings in hives with stories are ready to 74 % again. In hives with a book it is 23 %, less than by chance,
  and 22 % starve; among those who forget 13 %.

How often a hive drew the wrong lesson from a hunger, of the hives in which anybody was left to draw one, and in how many nobody was:

**The world stays as it is**

| arm | wrong lesson, 1st hunger | 2nd | 3rd | 4th | hives that nobody was left in, 1st to 4th | died out in all |
|---|---|---|---|---|---|---|
| forgets | 1 of 294 | 4 of 276 | 7 of 257 | 2 of 239 | 6, 10, 6, 7 | 70 |
| descent | 1 of 294 | 5 of 283 | 5 of 274 | 6 of 269 | 6, 3, 3, 1 | 36 |
| told | 1 of 294 | 3 of 283 | 3 of 273 | 1 of 263 | 6, 3, 1, 2 | 37 |
| tellers | 1 of 294 | 2 of 284 | 1 of 274 | 1 of 262 | 6, 1, 1, 1 | 41 |
| written | 1 of 294 | 1 of 282 | 0 of 276 | 0 of 273 | 6, 4, 1, 1 | 29 |
| both | 1 of 294 | 1 of 284 | 0 of 278 | 1 of 275 | 6, 2, 1, 1 | 28 |
| weighed | 1 of 294 | 1 of 283 | 0 of 276 | 1 of 271 | 6, 3, 0, 1 | 31 |
| knowing | 1 of 294 | 1 of 284 | 4 of 279 | 3 of 277 | 6, 2, 2, 0 | 24 |

**The world changes before the third hunger**

| arm | wrong lesson, 1st hunger | 2nd | 3rd | 4th | hives that nobody was left in, 1st to 4th | died out in all |
|---|---|---|---|---|---|---|
| forgets | 1 of 294 | 4 of 276 | 3 of 252 | 1 of 239 | 6, 10, 11, 7 | 70 |
| descent | 1 of 294 | 5 of 283 | 5 of 251 | 6 of 236 | 6, 3, 26, 0 | 67 |
| told | 1 of 294 | 3 of 283 | 23 of 256 | 0 of 218 | 6, 3, 18, 1 | 84 |
| tellers | 1 of 294 | 2 of 284 | 49 of 239 | 2 of 207 | 6, 1, 36, 3 | 99 |
| written | 1 of 294 | 1 of 282 | 173 of 232 | 56 of 164 | 6, 4, 45, 17 | 147 |
| both | 1 of 294 | 1 of 284 | 174 of 232 | 60 of 165 | 6, 2, 47, 17 | 148 |
| weighed | 1 of 294 | 1 of 283 | 101 of 226 | 5 of 179 | 6, 3, 50, 3 | 128 |
| knowing | 1 of 294 | 1 of 284 | 4 of 279 | 4 of 272 | 6, 2, 2, 2 | 30 |

After the third hunger, where the world had changed, 173 of 232 hives with a book went on believing in what had not helped. With
stories 23 of 256 count as wrong, but there nearly all had given up the old and had seen nothing better: 5 of the 104 beings left
in them still held that it helps, and it was believed 0.24, where who knows nothing expects 0.35. (A lesson counts by what is most
believed in, however little.) In forty of those 173 with a book 194 of 304 beings still held it, and it was believed 0.52.

Storytellers gave 36.4 days a hive to telling where the world stayed, and were heard 233.6 times; where it changed, 28.7 and 183.7.

For each being that saw the third hunger begin where the world had changed, hives lived in the sixty days: forgets 40.7, descent
31.3, told 28.9, tellers 26.5, written 19.7, both 19.8, weighed 20.9, knowing 70.4. So the third main test does not come from
hives meeting that hunger with different numbers.

## Beyond the plan

None of this was planned. `docs/explore_memory.py` made these numbers: some from the rows, some from hives lived for it.

- **What is heard is held less strongly.** Before the second hunger what a being knew lay 0.12 from knowing nothing where only birth
  hands on, 0.17 with stories, 0.22 with storytellers and 0.37 with a book. In that order they were ready, to 67, 79, 80 and 92 %.
- **A wrong lesson is paid for at the next hunger.** In the hives with a book that had gone on believing in the old after the third
  hunger beings were ready for the fourth to 11 % and 26 % starved in it, and 107 of 173 hives lived to day 600; in those that had
  learned they were ready to 54 %, 10 % starved, and 46 of 59 lived.
- **Storytellers pay more for the change than those who chat:** 9.2 % fewer days in the sixty (-13.7 to -4.8; fewer in 168 hives,
  more in 110) and 6.9 % fewer from the third hunger to the end (-13.1 to -0.8). When the change comes they still do the old thing
  further, to 76 against 70 %.
- **Gain and loss together.** From the second hunger to day 600, with one change of the world in between, hives that hand on by birth
  live 110 % of what hives that forget live, with stories 108, with storytellers 104, with a book whose old pages count less 97, and
  with a book 91.
- The three main tests point the same way whichever work shelters from storms or helps in the hunger; for the first the interval
  holds zero in some of these smaller groups.

**What one being is worth that is made to do what helps now.** In 129 of 277 hives with a book, and in 20 of 274 with stories,
nobody had done anything of what helps now before the third hunger, and there 38 and 15 % of the hives lived to day 600; where
somebody had it was 70 and 84 %. But small hives have fewer such beings, and die more easily anyway. So forty hives of the study
lived in the changed world three times more. Once all who knew something followed it. Once all but one, a young being drawn by
lot, that was made to do what helps now, which nobody could know. And once all but the same one, that was made to do the third
thing, which helps nothing. Until the red evenings the three are one hive.

| | who was made to do otherwise | right lesson from the third hunger, wrong, nobody left | beings left who hold that the new thing helps | ready at the fourth | days from the third to the end | alive on day 600 |
|---|---|---|---|---|---|---|
| stories | nobody | 20, 8, 9 | 72 of 217 | 46 % | 4305 | 21 of 37 |
| stories | one young being, what helps now | 33, 2, 2 | 283 of 289 | 70 % | 6296 | 33 of 37 |
| stories | one young being, what helps nothing | 20, 9, 8 | 70 of 227 | 50 % | 4173 | 21 of 37 |
| a book | nobody | 6, 25, 6 | 20 of 215 | 24 % | 4169 | 22 of 37 |
| a book | one young being, what helps now | 13, 23, 1 | 48 of 271 | 27 % | 5042 | 25 of 37 |
| a book | one young being, what helps nothing | 7, 26, 4 | 20 of 216 | 22 % | 4033 | 22 of 37 |

(37 of the forty met the third hunger. "Nobody" is nobody who was made to. In 17 and 15 of the 37 hives somebody did something of
what helps now all the same, by lot or for another reason: one may stand guard because there is danger.)

- **It has to be the right other thing.** With stories 13 hives live to day 600 only with the one that does what helps now and one
  only without it, and there are 1990 days more (+1260 to +2768), more in 31 hives and fewer in 5. With one that does what helps
  nothing, nothing was found (-132 days, -709 to +385): it is 3 and 3 hives, and more days in 19 and fewer in 15.
- **Often it is not that the others learn from it.** In 5 of those 13 hives nobody else who had seen the hunger begin was left at
  its end, and in 7 all who live on day 600 descend from it.
- With a book the one brings more days too, in 26 hives, fewer in 11. That more hives live is not shown: 5 only with it, 2 only
  without. And in 23 of the 36 hives in which anybody was left the lesson was still the wrong one.

**Birth, stories or a book: each alone brings most of it.** No arm of the study has stories or a book without what birth hands on.
So forty of its hives lived once more in the world that stays, with stories or a book, and children were born knowing nothing of
the hunger. Per cents are of what hives that forget live in the same forty:

| | per cent (95 of 100) | better, worse, of 40 hives |
|---|---|---|
| birth alone, against forgetting | +23.3 (+14.2 to +33.3) | 34, 4 |
| stories alone, against forgetting | +30.1 (+21.5 to +39.5) | 34, 4 |
| a book alone, against forgetting | +37.0 (+27.9 to +46.7) | 36, 2 |
| a book alone, against birth alone | +13.8 (+7.3 to +20.6) | 30, 7 |
| birth beside stories | -2.0 (-6.7 to +1.6) | 9, 13 |
| birth beside a book | +2.7 (+0.7 to +5.4) | 11, 4 |

Each way alone brings most of what they bring together. What birth adds to stories or to a book is little. A book added to birth
adds more: 16.5 % in these forty (+10.1 to +23.2), and in the study 141 against 125 of a hundred.

**After day 600** forty hives of the study went on to day 900 in the changed world:

| arm | ready, 3rd | 4th | 5th | 6th | alive on day 600 | on day 900 |
|---|---|---|---|---|---|---|
| forgets | 36 % | 34 % | 33 % | 33 % | 30 of 40 | 24 of 40 |
| told | 15 % | 73 % | 71 % | 73 % | 30 of 40 | 30 of 40 |
| written | 3 % | 22 % | 55 % | 76 % | 20 of 40 | 17 of 40 |
| weighed | 4 % | 61 % | 92 % | 92 % | 23 of 40 | 22 of 40 |

Hives with a book come right again as new pages are added, but by then more than half of them are gone. Where old pages count less
those that are left are readier than any with stories.

## From mouth to mouth

From one of these hives (*tellers*, seed 6045, in the world that changes), as its diary tells it:

```
day 91-114          the first great hunger; nobody knows what helps
day 115     Tan     "Leaving out who died of old age or in a storm, alive are 10 of 11 who stored food, 6 of 7 who studied, 11
                    of 11 who stood guard. Those who stood guard came through best. What I take from it: when the evenings
                    turn red, stand guard"
day 129     Tan     is a storyteller and gathers the young: "What I know should not die with me"
                    Su, Hazal, Su and 2 more listen
day 143     Tan     dies of old age
day 179     Su      gathers the young on its last day ("a whim"); Zuhal, Elif, İpek and 7 more listen
day 210             the evenings turn red; nobody who lived through the last hunger is alive
            İpek    "I have never lived this. I was told: stand guard"
day 241             alive are 1 of 1 who stored food, 14 of 14 who stood guard

day 335             the evenings turn red; the world has changed, and nobody knows it
            Emir    "I was told: stand guard"
            Asya    "I was told: stand guard. I will try storing food all the same"
day 366             alive are 1 of 1 who stored food, 1 of 12 who stood guard
            Asya    "What I take from it: when the evenings turn red, store food. I had been told otherwise: stand guard"
day 511             after the fourth hunger alive are 23 of 23 who stored food, none of 1 who studied, none of 1 who stood guard
```

All these counts leave out who died of old age or in a storm. Of those who saw them begin 27 of 39, 15 of 48, 2 of 20 and 23 of 52
were alive at the end of the four hungers; of the 20 these two are Asya and Emir. It was chance that made Asya try another thing:
these beings mostly set their minds on what they believe in, and not always. And it was chance that this was the right one.

## What came otherwise than we thought

- In the pilot's sixteen hives storytellers were no better than what birth hands on, and behind those who chat. In three hundred they
  are worth 5.4 % beside birth, and between them and those who chat nothing was found.
- We took the question to be whether a hive trusts its tradition or its eyes. Part of it is settled before: where all follow the
  tradition there is nothing new for the eyes to see. But most is the weight of the pages. Where somebody had done something of
  the new thing before the third hunger 87 of 137 hives with a book still drew the wrong lesson, and 19 of 248 with stories.
- In the pilot hives with stories lived a little more days from the change to the end than hives that forget, 104 %. In the study 97.

## What this shows and what it does not

- A hive of such beings can live by what nobody in it has seen, whichever way it is handed on. By birth alone, the palest way, it
  already gains 24.8 %; stories and a book add to that.
- The more surely a hive remembers the harder it is hit when the world has changed. Beyond the plan: what it needs then is
  somebody who happens to do the right other thing, and a memory that does not outweigh what that one shows.
- Much of it is built in: that things fade from mouth to mouth and not in a book, that a page counts as much as one's own eyes,
  that what a storyteller tells fades less than a word by the way. What the study adds is the sizes, for the numbers we set. They
  hang on those: in eight hives of the reader of these results (seeds 54001-54008) with half as much chance in what beings set
  their minds on hives with stories were nearly as ready for the second hunger as those with a book, to 92 and
  96 %, and with the chance of the study to 81 and 94.
- Which way of remembering is best over all depends on how often the world changes. Here it did once in four hungers or never.
- The danger announces itself, there are three answers to it, and one is right. Nobody makes a story up or lies about the hunger,
  no page is lost, and hearing, writing and reading cost nothing.
- Nothing here is conscious, or is said to be.

To make the tests, tables and figures of the study again, from `data/evolve8/study/runs.jsonl`:

```
python3 docs/make_memory.py
```
