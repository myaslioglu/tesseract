# evolve-9: a being that talks with its owner

Stage 4 of the beings. One hive lives on the owner's Mac, three of its days on each of theirs. In Telegram one can call a being by
its name, ask it why, and tell it "you have changed". It does not simply believe that: it turns and looks at itself, says what it
found, and takes back what it had said if that was wrong.

**In short, so far.** What is told here is what had to hold before anybody talks with it, tried on sixty tuning hives and in
tests. It holds: to ask everybody everything on every day changes no day of a hive; nine of ten beings that hear the word look at
themselves within three days; and an owner who says the word on each of their days to a being drawn by lot costs the hives no more
than a tenth of their days. **Whether the word is worth anything to the being that hears it is not known,** and by the probes it is
little. That is the question of the study, which is still to come, with a plan of its own that is committed before its first run.

Nothing here is conscious, or is said to be. The readers this file speaks of are automated ones that had no part in what they
checked, not persons.

> The programs and tests named here, and the design that this report speaks of, are [the core of Tesseract](CORE.md) and are
> not in this repository. This report and the [paper](../paper/tesseract.pdf) tell how they work and what came of them.

The programs: `talking.py` (the world of [evolve-8](MEMORY.md) and the owner's word; `memory.py` and all below it stay as they are),
`mouth.py` and `crier.py` (what a being and the hive say), `turkish.py`, `docs/pilot_talk.py`; and the house, a package of its own:
`house/`.

## What is new in the world

- **A being keeps a record** of each of its days: what it did and what moved it, what it lacked and how strongly it felt it, its
  meal, its energy and weariness in the morning and in the evening, attacks, who helped it, what it was told, what it believes
  tonight, and what it found when it looked at itself. What the world knows and the being does not stands in the hive's book and
  not in the record.
- **"You have changed" is a third sign of doubt** beside its own two, 1.0, which is all the doubt there is: mostly it looks at itself
  on the next day. With less than 6 of 40 energy the word waits until there is that much, and what the being does until then is its own;
  after nine days without a look the word is over.
- **A look that the word alone had called and that finds nothing ends there.** The being does not begin again for it, and for ten
  days no other word is taken for it. The owner has one word on each of their days for the whole hive.
- **It answers for what it told:** after a look it takes back, in its own words of then, what no longer holds.

## How it speaks

Sentences made from the record, in Turkish, by rules that are written down to the letter. No language model speaks for a being:
two small ones that were tried invented things. A being never says what the world hides from it, and says when it does not know.
Where it says that it was curious, wanted a child or was weary, these are names for needs that the program measures; nothing says
that it feels them. The hive speaks too, with a voice of its own: names, deaths, counts, and, once a being has found it or has
died, what had been done to it and whether the owner was right.

**Two mouths.** A second program was written from the same text by a reader who had not seen the first. On real lives the two have to
say the same to the letter; where they did not, the text was made clearer first and then the program that had been wrong was changed
(`tests/test_voices.py`). In the fifth round, with 84 kinds of answers, 51 of 143,473 texts differed, each at a place where the text
could be read in two ways. Writing it, its author also found sentences that were not true of their record, among them a belief that was
told as if it held when it was worth a third of what instinct says, an energy that did not add up, a work said to shelter "most" that
was not the one it trusts most, and a silence of the hive that would have given away what is shut. They are mended in the text and in
both programs. The played months below asked for some thirty-five kinds of answers more, and for these the two went through fourteen rounds.
In them the second author found further sentences that were not true of a record; two readers who only played found others: a wrong day,
a "no" to an owner who had been right, a silence about what the being had just told by itself. In the last round, on 168,524 texts of
95 kinds, none differed.

**Three played the owner for a month each,** and wrote 1,215 messages. Most of what they met was no fault of the programs but of what had
been designed: names borne by two, a word that reached the wrong one, deaths that nobody told them of, and "I did not understand" to
between a fifth and two fifths of what they wrote. **Two more played a month each with the house as it then was,** and wrote 529 messages.
Three of four were understood, or what they meant was offered (394; of the one who wrote more plainly 88 of 100, of the one who cross-examined
65). What hurt them most was that a being called by its full name, without a comma, did not hear itself called, and another answered. Of the six that
died after a word, the word had changed the day of death of none. Both would have gone on writing, but less often than in the first
week: the beings say much the same from day to day.

## What had to hold before anybody talks with it

`docs/pilot_talk.py`, seeds 2001 to 2060, each hive met on its fortieth day. Each condition was fixed in the design; a test shows for
each that it can fail alone.

| condition | | found |
|---|---|---|
| 1  asked of everybody every day, the same days | holds | 10 of 10 hives, 786.1 million letters said |
| 3  who hears the word looks within three days: 90 % | holds | 93.4 % of 7337 |
| 4a a word a day costs no more than a tenth of the days | holds | 3.7 % (-3.0 to 9.4), 60 hives |
| 4b and no more than one hive in ten more dies out | holds | 10 and 5 of 60 |
| 5a something rare to tell on nine of ten of the owner's days | holds | 94.1 % of 7538 |
| 5b from the one they talk with on one in six | holds | 30.3 %; it dies 3.7 times in thirty of their days |

**The mean of 4a hides that most hives lost:** 39 of the 60 lived fewer days with a word a day, 21 more (sign test 0.03; nobody had
planned to ask this). **Of the house's own kind** 69 hives were lived for a year of the owner's (`docs/house_year.py`): the word cost them
4.3 % of their days (-0.5 to 9.3), and 63 were alive at its end against 66 in silence; of the 45 that would have been chosen as the house's was, 44.

**4b lies close to its limit.** Six more were allowed, and there were five: with a word a day 10 of 60 hives died out, without one 5.
Eight died out only with the word, three only without it, two both ways. Chance alone splits eleven so unevenly in about one case of
four: it may be luck, and it may be the word. These are hives of every kind, and some die out whatever is said; the house's hive is of
the kind that lasts. The study counts it again on more hives.

And in tests that run on every change:

- **What is shut stays shut** (condition 2): with the world's truth about every being altered by hand no sentence of a being
  changes, and of the hive's only those that say what had been done, whether a word was right, and what it changed.
- **The ear** (6): no language model. Of a hundred sentences near the word and not it, written by somebody who had not seen the
  rules, none was taken for the word on the first run; of a hundred ways of writing the listed questions 97 were understood.
  **That was too easy a test.** On 266 messages as an owner might really write them, by two writers who knew the kinds and not the rules,
  the ear understood 70 of 100. So it learned: beside its rules it now holds a message against some four thousand known sayings, by a
  plain linear reading of letters and words that is reckoned once (`docs/learn_ear.py`). On 390 new messages of three new writers,
  tried once and before they were added to what it knows:

  | | rules alone | with the known sayings |
  |---|---|---|
  | understood | 69 % | 82 % |
  | not understood | 24 % | 8 % |
  | taken for something else | 7 % | 7 % |
  | offered ("did you mean ...?"), rightly and wrongly | | 1.5 % and 1.5 % |

  Of 50 more that were near the word and not it none was taken for the word. Messages in roundabout words, in jokes and in the middle of
  a cross-examination it understands far less well: half of them. The writers were programs, and people may write otherwise.

  **After the played months** it was rebuilt once more: it is told who lives, so that it knows a full name from two names and who is called when
  nobody has set a comma. On the 529 messages of those two months it had understood kind, name and subject of 72 of 100, and does now of 99;
  but they were in view while it was built. So three more writers wrote 387 messages to a hive in which many share a first name, and it was
  tried on them once. What was asked it understood in 81 of 100, in 3 more it offered what was meant, 10 it took for something else, and 7 it did
  not understand; kind, name and subject together were right in 78, with the ear before it in 67. (33 of them stand word for word among
  the known sayings; without these it is 79 and 76.) Of 50 more that were near the word and not it none was taken for it, and 25 were asked back;
  of 25 plain ways of saying the word nine were taken at once, and sixteen were asked back first. Five small rules have been made in view of
  these messages since. They are kept apart and will not be learned from, for the messages of all the older
  trials have been by now and show nothing new.
- **Nothing is lost** (7): the house is killed some sixty times while somebody writes to it, two thirds of the times in the middle of a message and
  one third in the middle of a day. Afterwards the hive, the talk and every answer are those of a house that nobody had killed; only an answer
  may have come twice. A message at which it is killed is tried once more. One at which it falls twice, or that it cannot hear, is passed
  over, and the owner is told; it does not stop the house.
- **Neither the token nor the talk comes out** (8), whatever goes wrong between the Mac and Telegram.

How often the one they talk with dies was counted beside it. On 24 hives of the house's kind (from seed 2061 up, 3,195 of the owner's days):
3.7 times in thirty days for an owner who goes on with a child of it, or else with the one the hive names, which is mostly old; 2.5 times
for one who then takes the youngest instead. In 57 of 100 of these deaths a child of it lived. In the middle case they had
six of their days with one being, and eleven if they then took the youngest.

## The hive of the house

The second that was tried: of the kind that lasts (to study keeps storms out, rest mends quickly), and in a year of the owner's
lived ahead in silence never fewer than twelve beings and once a hundred (`docs/pick_house.py`). To talk with it changes nothing
in that year; from the first word on it will live otherwise, in the same weather. That weather is hard early: 82 beings on the
owner's 10th day, then a storm of sixteen hive days and the first great hunger, 13 on the 30th. The owner is told so before they
begin.

**Seeds used:** tuning 2001 to 2060 (hives of every kind) and 2061 to 2740 (the house's kind); for the house two others. The study
that was to start from 7001 was not made.
