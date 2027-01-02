# evolve-14: a hive that knows its machine

Stage 8 of the beings. What for: the hive gets eyes for the machine it lives on, and uses them for two things: to do its own work where it disturbs least,
and to tell its owner the few things about the machine that are worth a message. It is not the stage that makes it cleverer, and the trial before it said
so.

**In short.** The house reads five numbers of the machine a minute, and that costs a millionth of one core. Every hour, beforehand, simple rules and programs
that the hive has bred say what each number will be. On 31 recorded series of eight servers the forecast in use was wrong by 2.8 % less than the simple
rules alone, on the average of the series, and by more than 5 % worse on none: the programs of its own stay. Its work fell into the quietest third of the
hours of a day in 85 of 100 hours, where fixed nights came to 75. The day on which a disk is full it says two weeks ahead to within three days on 7 disks
of 10, where 8 were asked for: **that condition does not hold**, and one who knew what the disk loses a day over its whole life does no better; it warned for nothing not once
in 68 years of machines. Its own weight cannot be judged before it has lived a week of nights on a machine. With a machine beside it and without, a hive
lived the same days, on each of 366; and of a thousand messages none holds an hour, a name or an address.

Nothing here is conscious, or is said to be. The owner that this file speaks of in the played years is a program, not a person.

> The programs and tests named here, the design that this report speaks of and the programs that the hives have bred are [the core of
> Tesseract](CORE.md) and are not in this repository. What was measured stands in this report and in the [paper](../paper/tesseract.pdf).

The programs, all in the house: `eyes.py` (the five numbers, read and nothing else), `foresight.py` (rules, programs of its
own, the one in use; the disk's course), `machine.py` (what is kept, when the hive works, what it tells), `seen.py` (the lines); and `docs/judge_machine.py`,
which printed every number below. The language is that of stage 7, unchanged ([docs/CODE.md](CODE.md)).

## What it reads

How busy the machine is (of all that its cores could do), how much of its memory is in use, how much disk is free where the hive's file lies, for how long
the machine has been on, and the hive's own share of the work: the seconds of the house and of the programs that live its copies, which it knows by their
numbers. On macOS these are asked of the system by calls that every program may make; on Linux they are read from `/proc/stat`, `/proc/meminfo` and, for its
own programs, `/proc/<number>/stat`. No program is started for it and no rights are asked for. It knows no name of a program, a file, a window, a person or
an address, and cannot hand one on: a reading is nine numbers.

Their means of five minutes are kept beside the hive, in its own file, for eight weeks: six whole numbers a row, the five and the count of its own programs
that were at work. The file refuses anything else in that place.

## How an hour is said

Each number is kept as a whole number between 0 and 999 for every hour that was lived; how busy the machine is, without the hive's own share. Seven simple
rules say the next hour ("as the last hour", "as yesterday at this hour", the mean and the middle of this hour on the last eight days, and three made of
these). At night, when it is a number's turn (one number a night), a piece of the crew's work behind the wall breeds programs for it from its own past, as
riddles are hunted in stage 7; a program reads one row (the last twelve hours; this hour on the last eight days; yesterday around this hour; or some of
each), and the first number of what it makes of it is what it says. What is brought has to be better than the best rule on the last quarter of the past,
which no search has seen. Every hour all of them say what will come, and are held against what came. The one in use is the one that was least wrong on the
last fourteen days that were lived; a program of its own has to have spoken on seven of them, and to be better than the best rule on those very days by a
hundredth for each of its commands.

## When it works

Within what the owner has set (at night only, as it was; or whenever the machine is idle, and then never more hours in a day than the night is long), it
works in the hours in which the forecast in use says that the machine will be calm: not above its calm level and a tenth of the machine. For a house that
works at night only, calm is what this machine's nights are like: the level under which the quietest third of the night's hours lies. So a machine that is
busy every night is worked on every night. For one that may work whenever the machine is idle it is the quietest third of all hours.

**Half of a night is worked in any case,** the calmer half, by what each hour of the night was on its last eight days; which half that is, is settled once
for a night. Neither what is expected nor what the machine does at the moment takes more than half of a night away. **While the owner waits for something,**
a sentence or a riddle of theirs or a craft on the scale, no hour of the night is left out for what is expected, and no night is drawn by lot: the night is
worked as before this stage.

What the machine does at the moment overrules what was expected within a minute: when it is busy the hive waits, and goes on after three calm minutes. It
sees how busy the machine is, and not who sits at it. (Beside its own work, a quarter of its own share is not counted as others': some of what it causes
the system does for it.)

It works with one to four programs by the memory that is expected free, never more than the owner lets it; what its own programs hold is added back before
that is reckoned, or it would send one home for the room that the others take, and call it back. Whoever lives a copy takes minutes over it and is lost when
the crew is stopped: so the count follows no single reading. It may fall in the middle of a piece of work, it rises only when a new piece begins, and it
changes at most once in ten minutes; what has been answered by then is taken first.

One night in four is drawn by lot, and in it none to three programs work, so that it can be read from the machine what the hive's work weighs.

**What was worked out by day is told on the next morning,** with what the night brought. Else the minute of a message would say when the machine was idle.

## What was asked of it, and what came out

The design names seven conditions. Six can be judged by a program; the seventh is a fresh reader's.

| | asked | came out | |
|---|---|---|---|
| 1 | reading costs less than a thousandth of one core, on macOS and on Linux; the store holds whole numbers and nothing else | a reading takes 9 millionths of a second of one core; with twelve rows an hour and the reckoning of every hour, 0.005 seconds in an hour: 1.4 millionths of a core, on macOS. The same reading from files as Linux has them, made up and read on a Mac: 90 millionths of a second. The store: seven columns of whole numbers; a word, an address, a fraction and nothing were tried, and all four refused | holds on macOS, and on a real Linux, measured since by the test that installs the house on one, in CI: 3.0 millionths of a core on an Intel and 3.6 on an ARM machine |
| 2 | on the recorded servers the forecast in use has less error than the best simple rule alone, on average, and is worse by more than 5 % on none of them after the first two weeks | 31 series: 0.972 of the error of the simple rules on the average of the series (all hours together: 0.991); better on 5, worse on 1 (by 0.3 %), by more than 5 % on none | holds against the rule that was best on the last fourteen days, not against the one that is best in hindsight (below); the programs of its own stay |
| 3 | on a machine that is busy by day the hive's work falls into the quietest third of the hours, and it does as much of it as in fixed nights | eight servers: 85 of 100 of its hours lie in the quietest third of their own day (69 to 95; fixed nights from one to seven: 75), and it works 5.99 hours a day where fixed nights have 6 (on one server 5.9) | holds in the main, not to the letter |
| 4 | its own weight, on the owner's machine, a week of nights by lot: what it says of its cost agrees with what is measured apart to within a fifth | | **cannot be judged now**: it needs a week of nights on a machine |
| 5 | disk: the day said two weeks ahead is within three days in eight of ten; not more than one false warning in a year of a machine | 78 disks that fill: within three days on 54, 6.9 of 10 (29 of 38 that fill steadily, 25 of 40 that fill as recorded disks were written to); 6 were never told of. Warnings for nothing: none in 68.5 years of machines | the first half **does not hold**; the second does |
| 6 | no message of a thousand holds an hour, a name or an address; the living hive's days are the same on 366 days | 1069 messages, 1000 about machines drawn by lot and the 69 that a played house said of its machine in a year: none holds an hour, a time of day, a date, a name or an address. The hive's mark, taken at the end of each of 366 days of a played owner (1182 of the hive's), was the same with a machine beside it and without | holds |
| 7 | a fresh reader tries to break it | it broke in six places, and each is mended, with a test that failed first: see below | done once |

### 2: the forecast in use, on recorded servers

Eight servers of a public record (five weeks, a row a minute, 38 measures between 0 and 1), four measures of each (numbers 0, 1, 5 and 18, those of the
trial before the design): 32 series, of which one hardly moves and is left out. Each is lived hour by hour as a house would: every hour is said before it
comes; every fifth night programs are bred from the series' past (it would be this number's turn, of five); the one in use is chosen as in the house. Beside it
the same without any breeding: the simple rules, chosen by the same fourteen days. The table has the error of the first over the error of the second, from
the fifteenth day on, and in brackets on how many days a program of its own was in use.

| server | 0 | 1 | 5 | 18 |
|---|---|---|---|---|
| 1-1 | 1.000 | 1.000 | 1.000 | 1.000 |
| 1-3 | 1.000 | 0.907 (14) | 0.939 (18) | 1.000 |
| 1-6 | 1.000 | 1.000 | 1.000 | 1.000 |
| 2-1 | 1.000 | 1.000 | 1.000 | 1.000 |
| 2-5 | 0.906 (8) | hardly moves | 1.000 | 0.655 (8) |
| 2-9 | 1.000 | 1.000 | 0.722 (30) | 1.003 (1) |
| 3-1 | 1.000 | 1.000 | 1.000 | 1.000 |
| 3-7 | 1.000 | 1.000 | 1.000 | 1.000 |

On 25 of 31 no program ever came into use, and there the two are the same to the digit. That is the likeliest failure the design names, and it is honest:
for most numbers of a machine a simple rule is what there is. The programs that were in use: on one series the hour of a week ago, which no simple rule
looks at; on two the last hour and four more; on two a longer one that picks among
this hour on the last eight days; and on one, for a single day, one that did a little worse
than the rules.

The condition can also be read against the one simple rule that turns out best on a series, which nobody knows beforehand. Against that the forecast in
use is even on the whole (1.0005 of its error, all hours together), and worse by more than 5 % on 2 of the 31 series (1.063 and 1.072); the simple rules
chosen day by day are worse than it by more than 5 % on 4 (up to 1.175). The loss lies in choosing among rules, not in the programs: on one of the two no
program was ever in use, and on the other the programs took the rules' 1.175 down to 1.063.

The trial before the design had found 0.93 with a language of several rows. The house's language has one row, and was not changed for this stage: a
program reads one of four kinds of row. That costs some of the gain.

### 3: where its work falls

The same eight servers, the first of their measures, hour by hour: the hive is asked whether it works, with the reach "whenever the machine is idle" and a
night of six hours, from the fourth day on; nights by lot are left out here. Beside it fixed nights from one to seven by the record's own clock.

| server | hours a day | of them in the quietest third of their day | fixed nights | busy while it works | in fixed nights | on the whole |
|---|---|---|---|---|---|---|
| 1-1 | 6.00 | 0.82 | 0.77 | 72 | 83 | 111 |
| 1-3 | 6.00 | 0.90 | 0.74 | 50 | 65 | 141 |
| 1-6 | 5.90 | 0.95 | 0.79 | 113 | 152 | 210 |
| 2-1 | 6.00 | 0.83 | 0.67 | 79 | 107 | 149 |
| 2-5 | 6.00 | 0.69 | 0.56 | 59 | 83 | 80 |
| 2-9 | 6.00 | 0.81 | 0.78 | 18 | 20 | 38 |
| 3-1 | 6.00 | 0.91 | 0.82 | 107 | 136 | 221 |
| 3-7 | 6.00 | 0.88 | 0.87 | 97 | 110 | 357 |

Busy is of a thousand. These numbers are with the half of the night that is worked in any case; before it was kept, 87 of 100 hours lay in the quietest
third and it worked 5.96 hours. With the reach "at night only", as a house is set up, it works 5.1 of the six hours of the night (4.2 to 5.9): it leaves out
hours that it expects to be busier than its nights are, never more than three, and 84 of 100 of its hours lie in the quietest third. One night in four is
drawn by lot besides, and in about one of sixteen it does not work at all: that is the price of knowing its own weight.

### 5: the day on which a disk is full

No public record at hand holds a disk that fills over months. So the disks are made up, a year each: 40 that fill steadily, with days that differ (and half
of them with the days of a week in it), 40 whose megabytes of a day are drawn from the days of two recorded disks (29 days; a day there differs from the
mean by as much as the mean), and 40 that never fill (steady, filling and emptied, one large thing now and then, wandering, emptied in time). The house's
own reckoning is asked every day. It tells only if the last three forecasts that could be held against what came a week later have held.

| | disks | the day said within three days | one who knew, at the warning, what it loses a day over its whole life | never told of |
|---|---|---|---|---|
| fill steadily | 38 | 29 | 30 | 1 |
| fill as recorded disks were written to | 40 | 25 | 23 | 5 |

Eight of ten were asked for, and it is seven. The column beside it says why: one who knew, at the moment of the warning, what the disk loses a day over its
whole life would be within three days on 53 of the 78, no more than the house (54); the six never told of are missed by both. A disk does not fill evenly, and two weeks of uneven days are worth more
than three days. What could be had was had by measuring, on these same disks: a course drawn by the last two weeks and not by one (41 of 78 became 48), and the day told by the
course of four weeks (54), for the moment of telling picks out the days on which the disk fell fastest. Where it is wrong it mostly says a day that is too
early. A disk that turns from steady to full within some sixteen days is never told of: nothing that was said of it could have held yet. That is the
design's caution, and it has this price.

### 6: what is said, and the hive's days

A thousand messages about machines that are drawn by lot (what it knows, the line of a month, the two lines of the disk, the line of memory) were looked
through for an hour, a time of day, a date, a day of the week, the name of a program or of a file, and an address: none has one. For how long the machine
has been on is said in whole days. What is read at the Mac itself, by the owner's own commands, holds the hours of the night that the owner has set.

Then a year. A hive of the house lives 1182 of its own days: 366 days of an owner who is a program and is played by lot, and who sometimes comes back half
a day late, so that it is 394 days by the calendar. They ask, they say the word, and once a week they write "Makine". They bring no sentence and answer no
question, for a yes of theirs changes a hive's days and is meant to. Once a machine stands beside the hive, made up: busy by day, with a disk that fills in
five months and is emptied, memory that is tight for some days in the autumn, and the hive's own work at night; every hour is said beforehand, lots are
drawn for its nights, and what there is to tell is told. Once there is none. The mark of the hive, a print of all that it is, was taken at the end of each
of the owner's 366 days, and was the same each time.

With the machine 69 lines more were said: 52 answers to "Makine", 12 lines of a month, 2 that the disk will be full within two weeks and 2 that three days
are left, and 1 of memory. Nothing else was said that the other house did not say. The house without eyes said one line that the other did not: it had a
question open when "Makine" was written, and put it once more.

After what the fresh reader had found was mended, both years were lived once more, and the thousand messages drawn again: the same days on each of the
366, the same 69 lines, and no hour in any.

In the tests the same is held for the nights themselves, with programs bred for the machine's numbers and nights drawn by lot, over three nights and nine
of the hive's days; and for a week of the whole house with an owner who talks.

### 7: what a fresh reader broke

A reader that had not seen the work (automated, like all readers here) found these. Each is mended, each with a test that failed first.

- **The count of programs and the memory swung against each other.** With four at work there was room for three, with three for four; the crew was stopped
  about once a minute, and whoever was at a life lost it. The scale never came to an end on a machine short of memory. Now what its own programs hold is not
  held against the next count, and the count changes seldom, as stands above.
- **A machine that is busy every night got no night at all,** for ever, and nobody was told: calm had been the quietest third of all hours, and its nights
  were never among them. Now calm is what its nights are like, half of a night is worked in any case, and all of it while the owner waits.
- **One wrong reading of the clock erased all that was kept,** for what was old was counted back from the clock. Now it is counted from the newest row; in a
  turn in which the clock has leapt by more than a day nothing is forgotten; and while the house's clock is not known to be right no row is written.
- **"Makine" said what was not yet true:** that it worked where the machine was expected calm, while it still worked as before. Both go by one measure now.
- **The owner was told that it waits while they are at the machine.** It sees how busy the machine is, and that is what is said now.
- **What was worked out by day was told at once,** and so the minute of a message said when the machine had been idle. It is told on the next morning.

Lesser ones: no night is drawn by lot while the owner waits; "three days running" are days one after the other; and the half that is kept for the night
is settled once for a night and stays inside the owner's limit of hours (found when the hours were judged again).

## What the owner is told

Before a house is set up, as the fourteenth thing to know: that it reads five numbers of the machine once a minute and which, that it reads no name, that
the numbers stay in its file, and the word that stops it. Whoever takes these programs into a house that lives is told the same once, at the Mac. In the
chat it tells of the machine only what stands above, and what it knows when it is asked; every line stands in
a text of its own.

## What it does not do

- It names nothing and nobody. What it keeps is six whole numbers for five minutes; the file takes nothing else in that place.
- Beside those rows it keeps what it knows, in the same file: since when it has looked, the hour that it has said last and the hours of this night in
  which it worked, what each rule and program was wrong by, its programs, and what it has told. That holds times. It stays in the hive's file, is in
  no grain and in no message, and never leaves the machine.
- It changes nothing on the machine but its own work, asks for no rights, starts no program to read, and opens no connection.
- It cannot raise the owner's limits: the hours of the night, the count of programs, the memory.
- It does not keep the machine awake and does not wake it: it reads when the house comes by, and a machine that sleeps is not read.
- The grain carries nothing of it. On a machine that it has never seen it begins with the simple rules, and works as before until it knows three days of it.

## What is not shown

- **Condition 5 does not hold in its first half:** the day of a full disk is said to within three days on 6.9 disks of 10, where 8 were asked for.
- **Its own weight** (condition 4): still open. The measure is built and tested on made-up machines: its share by its own seconds, and beside it how much busier the
  machine is in the hours of the night in which it works than in those in which it does not. Whether the two agree to within a fifth a week of nights on a
  real machine has to say.
- **Linux, for true:** shown since. The reading from `/proc` is tested on made-up files, and by the test that installs the house on a real Linux, where its cost is
  what stands under condition 1.
- **A real disk.** The disks are made up, as is said above.
- **The owner's machine.** The servers of the record are busy by day in their own way. A machine on a desk may have no day that is like the last, and then
  the hive works by the level of calm alone and waits while the machine is busy.
- That a program of its own is ever in use on the owner's machine. On 25 of 31 recorded series none was.
- **The nights of a whole year.** In the played year the owner brings nothing to be weighed and the house has no lessons, so the crew has no work: that
  year shows reading, saying beforehand and telling beside a hive that lives. What the nights do with a machine beside them, resting, the count of
  programs, the piece that breeds, nights by lot, is held by the tests over three nights.
- Whether a second reader would break it again (condition 7 was done once).

## The records

The eight servers are those of the Server Machine Dataset (`train-1-1.txt`, `test-1-1.txt`, ...), the two recorded disks the Numenta Anomaly Benchmark's
`ec2_disk_write_bytes_*.csv`. Neither is part of this repository.
