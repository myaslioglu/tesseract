# Tesseract beings, stage 2: beings that know themselves (evolve-7)

Date: 2026-12-24. Status: approved by the owner the same day. Rewritten once before that, after
a first reader found that the first draft could not work and a prototype was run
(see the last section).
Stage 1 is [beings that choose](2026-12-23-tesseract-beings-design.md) (evolve-6, version 2.2.0).

## Intent, and why

The owner's second mark of a being: "it knows itself: its state, its strengths
and weaknesses, that it was damaged or changed". Asked what would make them say
"yes, this one knows itself", the owner chose the being that says *something
has happened to me* although nobody told it.

Today nobody has to know anything. The world tells a being that its seal is
broken, and it repairs itself. It cannot be wrong about itself, so it does not
know itself; it is informed.

To this the owner added Descartes: *I think, therefore I am*, and chose what it
should mean here: when a being can trust neither what it believes nor its own
record of how it came to believe it, it puts all of that aside, keeps the one
thing that is left, itself, and begins again from what it lives.

**The thought the stage rests on.** In stage 1 a hive corrects what its members
believe about the world: a lie about what shelters is outvoted by the tales of
the next storm. What a being believes *about itself* nobody can correct for it,
because nobody else feels its weariness. Knowing itself is the work no other can
do for it.

## What the owner would read

```
day 41  Ada     feeds       14 of 16 right
day 44  Ada     feeds        9 of 16; the others at the same food did as always
                "The world has not changed. Something is wrong with me."
day 45  Ada     looks at itself: all it knows is fading. Something eats at it.
day 46  Ada     repairs itself

day 60  Umut    weary for five days, and stands guard against it
day 61  Umut    looks at itself: it believes that guarding takes weariness
                away and rest does not, and nothing it lived or heard says so
                "This is not mine." It throws the belief away, and rests.

day 90  Deniz   weary, and stands guard against it, as its parent did
day 91  Deniz   looks at itself and finds nothing: the belief came from its
                parent, its record says so. And still it is weary.
                "I cannot trust what I believe. But it is I who doubt."
                It puts aside all it was given and begins again.
day 92  Deniz   rests

day 95  fog     everybody answers badly. Nobody doubts itself.
```

Umut is Deniz's parent. Umut was deceived; Deniz was born deceived.

## Goals

- A being finds out from its own life that it was damaged or deceived. Nothing
  in the world tells it, not even by the back door.
- It can tell "it is me" from "it is the world".
- It knows where each of its beliefs came from, and can begin again when even
  that does not help. The study says what this is worth.
- Doubt has a price, so that doubting always does not pay, and evolution finds
  how much of it is good.
- Every step is told in a sentence that is true.

## Not goals (this stage)

- Others who tell a being that it has changed. The owner wants this as the
  second step (part D below), after the first stands.
- Tales that are false, or beings that lie: harm works on one mind.
- New crafts, a new body, language, the owner's real machine.
- Any claim of consciousness. "It is I who doubt" says which part of the program
  caused the next step. The diary, the report and the paper say so.

## Anti-goals

- A being that is told after all: a work offered only to the ill, an energy that
  drops with the harm, a number that differs. See "No leak".
- The sentence of doubt as decoration. It is told only when a being did what the
  sentence says.
- A world in which doubting pays always, or never.

## Constraints

- Everything stage 1 published stays as it is: the same commands still give the
  same bytes. The new world is built on `beings.py` and `mind.py`, not in them;
  a change there is allowed only if a run without it draws the same numbers.
- Python and NumPy, a run in minutes on one core, all of a study in about two
  hours on the owner's Mac. CI's quick job must stay well under its 15 minutes.
- Public repository: English, no private details, no attribution lines.

## Approaches considered

1. **Doubt is a drive** (chosen by the owner, 2026-12-24, with 3 as a later
   step). An eighth need, doubt, and an eighth work, looking at itself. Fits the
   table of needs and works of stage 1; the dose of doubt is in the genes; every
   step can be told. What a being watches in itself is chosen by us.
2. **A small model of itself**, learned, that predicts its next day and doubts
   when surprised. Could notice what nobody thought of. A life of sixty days is
   short for it: stage 1's learner of values made beings worse than instinct.
3. **Others as a mirror**: the hive tells a being that it has changed. Cheap and
   quick, but then it knows itself through others' eyes.

## The world

evolve-6's last one, storms and their open attacks included, with three changes.

**An attack that gets through costs energy and nothing else.** Seals and the
poison of storms are gone; harm comes separately.

**Harm comes quietly.** Each day each being meets it with a small chance, about
once in a life, and nothing it can sense marks the moment. Two kinds, equally
often:

- **Poison.** Every evening all its crafts get a little worse, until it is
  repaired. Its children get the brains as they are that day.
- **A lie about itself.** From now on it believes that rest does nothing for its
  weariness and that some other work, drawn by lot, does. What it has lived and
  heard is left untouched, so this belief no longer follows from its record. It
  stays until it is thrown out. A child is born believing what its parent
  believes that day, as in stage 1, and its own record says, truly, "from my
  parent"; in the child it is a belief like any other, which life may move.

**Fog.** Some days, a tenth of them in spells of a few, everybody's answers are
worse. No sense says "fog". It is there so that a being has to tell its own
misfortune from the world's.

The world keeps the truth (who was harmed, when, how, and which belief descends
from a lie) for the reports and for the diary's reader. No being senses it.

## How it finds out

**Its record.** For each craft, how well it usually answers: a slow average of
its own meals. For each belief, how much of it comes from birth, from its own
days and from what others told. Hunger and weariness it feels directly, as a
body does.

**Doubt, the eighth need,** gathers from two signs and fades by itself:

- *My answers have fallen.* A meal below what it expects of itself adds to
  doubt, by how unlikely that is; one as good as expected takes away. It sees how
  the others at the same food did that day, and only what they do not share
  counts.
- *My trouble does not pass.* It has been very weary for several days running:
  whatever it does about it does not help. Only weariness counts. Hunger comes to
  all in lean times and would make the healthy doubt.

How fast doubt gathers from each sign, from what size on it is felt, and how
slowly it fades are genes.

**Looking at itself, the eighth work,** takes the day and some energy. It answers
a long row of questions of every craft, compares with its record (and with how
the hive did that day), and goes through its beliefs and asks of each whether it
follows from what it was born with, lived and heard. The questions are a sample,
so what it finds can be wrong. After a look its record of its crafts is what it
has just seen: it knows itself anew, and an old strength it has lost is no
reason to go on doubting. What it found becomes its *hurt*, the need the world
used to fill in for it, and it can repair:

- poison stops, and what was lost has to be learned again;
- a belief that is not its own is put back to what its record says.

Repair is offered to every being on every day. Where nothing is wrong it costs
the day and does nothing.

**Beginning again.** A look that was called by trouble that does not pass, and
that finds nothing, leaves one conclusion: the record cannot be trusted either.
At the end of that look the being puts aside everything it was given: the
beliefs it was born with and all it heard. It keeps its drives, its crafts, and
what its body says by instinct: food against hunger, rest against weariness,
guarding against danger. For some days it takes nothing from others, only from
what it lives. This throws out the true with the false: where studying shelters,
it forgets that too. A look called by fallen answers never ends so.

## No leak

Two hives that are the same in everything but the world's private truth must
live the same days. The tests hold the program to it:

- marks of harm changed by hand, with brains and beliefs untouched, change no
  choice, no random draw and no number a being can sense;
- every work is offered to the healthy and to the harmed alike;
- where harm is drawn but does nothing, all is as in a run without it.

## How it is judged

The main number is stage 1's: days lived by all beings of a hive from day 201 to
day 400. Arms, with the same ancestors, the same harm and the same fog on the
same days:

| arm | what it is |
|---|---|
| whole | doubts, looks at itself, knows its sources, can begin again |
| routine | looks at itself, and begins again after a look that found nothing, as often as *whole* did in that hive, but on days and by beings drawn by lot |
| clinging | *whole* that never begins again |
| sourceless | *whole* that does not know where its beliefs come from: looking finds poison only, and it never begins again either |
| inward | *whole* that does not see how the others did |
| rule | looks by a rule written by hand, the best of 64 settings; the rest as *whole* |
| told | the world tells it at once what was done, as in stage 1 |
| blind | never looks |

Two main tests, over all hives, corrected over the two:

1. *whole* against *routine*: do its own signs tell it when to look? If not, it
   does not know itself; it has regular check-ups.
2. *whole* against *clinging*: what is beginning again worth?

Second tests: *whole* against *blind* (is all of it worth its price?), against
*sourceless*, *rule* and *told*; the price of doubt where nothing ever happens,
*whole* against *blind* in hives without harm; and "me or the world": looks per
day in fog and outside it, *whole* against *inward*.

Told without a test, against the world's truth: how many harms were found and
after how many days, how many looks were for nothing, of those who began again
how many carried something false, for how many generations a lie lives in a line,
and the main tests by what shelters in the hive.

**Ancestors.** Those of stage 1 with genes for doubt drawn at random. Only the
genes for doubt evolve, some twelve rounds, in hives with harm, and separately
for each arm that doubts (*whole*, *clinging*, *sourceless*, *inward*) with the
same effort, so that no arm doubts by a measure that was bred for another.

**Pilot,** at most five rounds of at least sixteen hives, on seeds no study used.
It may change how often and how strongly harm and fog come, and every size of
doubt and looking, never an arm's rule. Conditions, set now: *told* beats *blind*
in three hives of four and by at least 5 % on average; *whole* finds at least half
of the harms done to beings that live ten days longer; at least a third of its
looks find something true; looking takes between 0.5 % and 10 % of the days and
no work more than 65 %; hives live to day 400 in five of six; a run takes less
than ten minutes. If five rounds do not get there, the owner decides.

## In what order

- **A.** Poison, fog, doubt from answers, looking, repairing. The leak tests.
- **B.** The lie, doubt from trouble that does not pass, sources, beginning
  again. The diary's new sentences.
- **C.** Ancestors, pilot, then the study with its plan committed first (a
  hundred fresh hives as in stage 1), and a check by a reader who had no part in
  it and is asked to look for leaks.
- **D.** The mirror, as its own small plan: *whole* with others who tell it that
  it has changed, against *whole*. What does it add, and what if those who tell
  are deceived themselves?

## What the owner sees

The diary page of a hive, as in stage 1, with: doubt among a being's drives, the
days it looked at itself and what it found, whether it was right (marked as the
world's truth, which the being does not know), and how a lie passes down a line.
The report in `docs/EVOLVE7.md`.

## What was decided, and by whom

By the owner, 2026-12-23 and 24: the heart is "something has happened to me";
both harms, damage first, then deceit; *I think, therefore I am* means beginning
again from doubt; doubt as a drive first, the mirror after it.

By the designer, open to correction: the lie is about the being itself and not
about the world; harm comes quietly and not through storms; fog; a deceived
being's children are born deceived, and that is where beginning again belongs;
the two signs; a look takes a whole day; the arms and the two main tests;
"evolve-7" as the name.

## Left to the builder

The exact sizes, within the pilot; file and function names; how the page shows a
doubt.

## Risks

- Beginning again is worth little: 2 % in the prototype, and nothing when it came
  late. A hundred hives can see 2 %, not 1 %. If *clinging* does as well, we say
  so.
- *Whole* beats *routine* partly because a look at the wrong time is a day lost,
  and not only because one at the right time is a day won. The report shows both:
  *routine* against *blind* is told beside it.
- Too much at once. Parts A and B each stand alone; if B does not work, A is
  still a being that notices when what it knows is fading.
- A leak nobody thought of. The leak tests come first.

## What the check of this design measured

Scratch runs, 2026-12-24; not a study, and none of the seeds may be used by one.

**The first draft could not work.** Its reader showed, with runs of their own:
a lie about what shelters gives no sign, since who believes in it feels safe, and
goes away by itself (220 of 299 within a life, half of them in a week) as others
tell of their storms; hunger lasts a week or more in 82 % of healthy lives, so it
cannot be a sign; the drift of facts is too small to test "me or the world";
poison in one craft of three is noticed late, as a being eats by it one day in
four; and a repaired being went on doubting, for its record remembered better
days. The design above answers each of these.

**With stage 1's poison there is nothing to notice.** At 0.03 a craft falls from
1.00 to 0.97 in twenty days. At 0.10 it falls to 0.85 in five, 0.64 in ten and
0.29 in twenty.

**A prototype of the arms,** sixteen hives (seeds 1-16), sizes set by hand and
the same for all arms, one harm in about 60 days, a look costing the day and one
energy, *whole* beginning again only at the second empty look within 25 days:

| arm | days of life, of a hive without harm | days spent looking | looks for nothing | harms found | after |
|---|---|---|---|---|---|
| told | 94 % | | | all | at once |
| clinging | 87 % | 1.6 % | 27 % | 64 % | 9 days |
| whole | 85 % | 1.6 % | 24 % | 65 % | 9 days |
| inward | 84 % | 1.8 % | 35 % | 64 % | 10 days |
| blind | 82 % | | | none | |
| sourceless | 80 % | 2.3 % | 17 % | 39 % | 9 days |
| routine | 77 % | 1.5 % | 75 % | 22 % | 14 days |

*Whole* had 8.0 % more than *routine* (standard error 1.5, better in 14 of 16
hives) and 3.2 % more than *blind* (1.2; 12 of 16). In fog *inward* looked at
itself on 4.0 % of days, *whole* on 1.2 %.

**Beginning again** came too late in that form: -2.0 % against *clinging*
(standard error 1.3), though all 76 who did it had been deceived. At the first
empty look, and with doubt after three weary days instead of five, it was worth
+2.1 % (1.1; better in 11 of 16), and with twice as many lies +2.5 % (1.1; 12 of
16); of those who then began again, three in four carried a lie.

## Amendment, 2026-12-24, after four rounds of the pilot and a review

Building it, the pilot and an independent review before the study changed what follows. The heart, and the question what
beginning again is worth, are as approved. The rounds and the review are told in [EVOLVE7.md](../../EVOLVE7.md).

**Two by two.** The approved arm *sourceless* neither knew where its beliefs come from nor could begin again: against a
lie it could do nothing, and beside *whole* it would have shown the price of having no remedy and been read as the worth
of knowing one's sources. Now the two abilities are taken apart:

| | can begin again | never begins again |
|---|---|---|
| knows where its beliefs come from | whole | clinging |
| does not | sourceless | neither |

So the question about beginning again is asked twice: of a being that knows its sources (*whole* against *clinging*, as
approved) and of one that does not (*sourceless* against *neither*). There are three main tests.

**Some nights rest does not come,** one in four. Without that a healthy being could never feel a trouble that does not
pass, and doubt was never wrong, against this design's own rule that doubting must not always pay. It is a fourth change
to evolve-6's world.

**Doubt is searched for, not bred, and is the same for all who doubt.** The design let evolution find how much doubt is
good. From random beginnings twelve rounds of it left a doubt so weak that hunger and weariness always outweighed it.
Begun from good founders evolution kept a strong doubt: it can hold it, but had not found it in that time. So the
founders' genes for doubt are the best of 64 settings, as the numbers of the hand-written rule are; from the founders on
they are inherited and mutate as every gene does. All doubting arms begin with one setting, the best on average over the
four above: with one for each arm the luck of the search was as large as the differences asked about.

**Trouble counts only when something was done about it.** The design says "whatever it does about it does not help".
Built first as "it has been weary for days", the sign made beings doubt that had only been too hungry to rest: in the
first round 22 of 80 that began again had never been deceived.

**Life teaches against a lie one was born with.** The design says that in a child the false belief is one like any other,
"which life may move". As first built nothing could: only days of rest taught anything about weariness. Now every day of work
that leaves a being as weary as it was teaches it that this work does not help.

**A belief that is not its own is thrown out at the look,** as in the story of Umut above, and not on a day of repair, as the
section on finding out has it. Otherwise who knows its sources pays a day more for getting rid of a lie than who does not and
begins again at the end of its look. Stopping what fades still takes a day.

**Two genes were missing.** How strongly a being feels what it has found: stage 1 left beings that hardly feel hurt, and
they died of harm they had found. And doubt may weigh twice as much as any other need, as a belief may; else a weary
being that is sure of its false remedy never comes to look. A record also knows on how many questions it rests.

**The study takes two hundred hives.** What beginning again is worth to a being that knows its sources is small.
