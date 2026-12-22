# Tesseract beings, stage 1: beings that choose (evolve-6)

Date: 2026-12-23. Status: draft for the owner's approval.

## Intent, and why

Tesseract began as small organisms that learn, breed and pass on what they
know. Its last month of work went into a security tool that grew out of one of
their skills. The owner wants the being back at the centre: a small,
intelligent living thing for which security is one task among several.

What makes it a being, in the owner's order of importance:

1. it makes its own decisions: it feeds when hungry, defends itself when
   threatened, learns when at ease, and nobody tells it to;
2. it knows itself: its state, its strengths and weaknesses, that it was
   damaged or changed;
3. it grows smarter over time, building on what earlier generations learned,
   visibly;
4. it relates to the owner: it tells what it saw and why it acted, and learns
   from them.

All four are wanted, built in that order, in four stages: (1) beings that
choose; (2) beings that know themselves; (3) a hive memory that grows across
generations, and one colony that lives on the owner's Mac without end; (4) the
relation with the owner, and a read-only view of the real world (the watching
cell's record). This document designs stage 1 only.

## What it is

A colony of beings lives day by day. Each day every being senses its own state
and the colony's, and chooses one thing to do. Choices have consequences the
being feels, and it learns from them. Nothing gives orders: what the colony
does is the sum of what its beings choose, and beings see each other's marks in
a shared place, so the colony can turn as one, the way a hive does.

What the owner would read of one being (every line chosen by the being):

```
day 41  Ada, 3rd generation   energy 12, falling   brain sound   2 kin near
        feeds       hungry; my own judgement agreed
day 42  Ada   my seal is broken: someone touched my genome
        repairs     hurt; alarm left for the others
day 43  Ada   energy 31, calm
        studies     curious: weak at two hops, 41 % -> 58 %
```

and of the colony:

```
day 42  14 beings, 2 hurt, food for 3 days, a new threat seen
        6 feed, 4 guard or repair, 3 study, 1 breeds
        four stopped feeding after the first alarm
```

## Goals

- Every being chooses for itself each day among several kinds of work, from its
  own state and what it can sense of the colony. The same being does different
  things in different states.
- A being starts with instincts and comes to trust its own learned judgement as
  it lives. Its children inherit both, mutated.
- The colony behaves as a being at its own level: it shifts its work when the
  world changes, without a chief.
- It is measured, not asserted: colonies that choose at random, follow one good
  fixed rule, use instincts only, or cannot see each other's marks are run
  beside it, and the comparison is planned before it is made.
- The owner can open any day of any being and understand why it did what it did.

## Not goals (this stage)

- Knowing itself beyond simple senses (stage 2), a hive memory that outlives
  its members (stage 3), a colony that lives on without end (stage 3), speech,
  a language model, or the real Mac's record (stage 4).
- A better security tool. Threats here are part of the world, not the point.
- Large brains. The brains stay small transformers trained in NumPy.

## Anti-goals

- A colony that looks alive because it was told what to do: any fixed schedule
  behind the choices.
- Reasons invented after the fact. A being's reason is what actually moved its
  choice.
- Calling it intelligent without the controls saying so.
- Anything that spreads, runs code from a genome, opens a connection or writes
  outside its own run folder.

## Constraints

- Python 3.10 or newer, NumPy and Pillow only, as in the rest of the project.
- New files; `world_net.py`, `immune.py` and their runs stay byte-identical.
- Beings are data, never code: the world runs them, as in the neural world.
- Every random draw comes from the run's seed; a run can be repeated exactly.
- One run of about 400 days finishes in well under an hour on one core, so a
  study of about 100 runs fits in one night on the owner's Mac.
- The project's habit holds: a pilot, then a plan with its tests, then the runs.

## Approaches considered

- **A. Drives only.** Hunger, danger, curiosity and the rest rise and fall, the
  strongest wins, their weights live in the genome and evolve. Fast and
  explainable; it behaves sensibly but never becomes wiser within a life.
- **B. A learned mind only.** A small network from senses to choices, trained on
  what follows. Real judgement; clumsy at birth, slow and unstable to train, and
  its reasons are hard to give.
- **C. Drives in the body, choice in the mind. Chosen by the owner
  (2026-12-23).** Drives are what the being feels; a small learned mind weighs
  them and picks; at birth instinct decides, with experience judgement takes
  over. It behaves from the first day, grows wiser, and can explain itself by
  its drives. More parts, and its worth must be shown against A.
- A large language model as the brain was set aside: costly, it does not evolve,
  and it would not be its own mind.

## The world

A run is a colony of up to 40 beings, starting with 12 from one founder, over
about 400 days. Beings live for weeks, not for one step: about 40 to 80 days,
drawn at birth. A being whose energy reaches zero dies.

**Food.** Feeding is answering questions at the depth the season asks (the
k-hop task of `pill.py`), at the being's place in the Mandelbrot habitat; the
income is its right answers times the fertility there, shared with others who
feed at the same place that day. So a being that can answer more eats better,
and learning pays through feeding. Upkeep and metabolic efficiency follow the
neural world. Lean and rich seasons come and go, and the depth asked rises a
few times over a run.

**Threat.** Calm stretches and storms. In a storm an attack may come to a being
on any day; if it gets through, it takes energy, poisons part of its memory and
breaks its seal, and an unrepaired being loses skill day after day. Guarding
lowers the chance that an attack gets through for some days.

**Tiredness.** Work tires; a tired being answers and learns worse; rest cures
it.

These three pressures move at different times, so no single habit is good
throughout a run. That is what makes a choice worth something, and the pilot
must show it: the best fixed rule must do clearly worse in some phases of a run
than a being that switches.

## What a being can do, one thing a day

| choice | what it does |
|---|---|
| feed | answers questions, earns energy by skill and place |
| study | a block of training on the depth it is weakest at; costs energy |
| guard | lowers the chance that an attack gets through for some days |
| repair | restores its seal and drops the poison; only useful when hurt |
| help | gives part of its energy to a being that has shown need |
| breed | with enough energy: one child that inherits brain, instincts and mind, all mutated, and a share of the energy |
| rest | half the upkeep; tiredness falls |

## How it chooses

**Senses.** About fifteen numbers between 0 and 1: its energy and its change,
tiredness, whether its seal holds, how long it is still on guard, its age, how
well it has been answering at the depth asked, whether it has been getting
better, how rich its place was last time, how recently it was attacked, and
from the hive: how strong the alarm is, how much need there is, how many kin
are near and how large the colony is. It is not told the season or the storm;
it must read them from its senses.

**Drives.** Hunger, danger, hurt, curiosity, care, the urge to breed,
tiredness. Each is a simple function of the senses with a weight and a
threshold in the genome. Together they are the being's wellbeing: the lower the
unmet needs, the better it feels.

**Instinct.** Each drive speaks for its own choice, as strongly as it is felt.

**Mind.** A small network from senses and drives to one value for each choice,
trained every evening on what followed its past choices, from a memory of its
own recent days, with the change in its wellbeing as its reward. The mind is
inherited, mutated; so are the brain and the drives.

**Choice.** A weighted blend of instinct and mind, drawn with a little chance.
The weight of the mind is the being's trust in its own judgement: near zero at
birth, growing with the days it has lived and learned from; how fast is in its
genome.

**Reason.** For every choice the being records the drive that spoke most for
it, whether its own judgement agreed or overruled its instinct, and by how much.
The diary tells only that.

## The hive

A shared board of marks. A mark says who left it, what it is (alarm, need, being
repaired, "I learned this depth") and how strong; it fades in a few days. Beings
leave marks by reflex in this stage: a being that is attacked leaves an alarm,
one that is starving leaves need. They sense the marks as part of their own
senses, and that is the only way beings affect each other's choices. The world
stamps each mark with its true author: no one forges marks yet. Forged and
signed marks come back with the hive memory in stage 3, as the evolve-4
channel taught.

The colony is a being at its own level if its work turns together: more guarding
and repair in the days after the first alarm, more feeding in a lean season,
more study in calm plenty; and if this comes from the marks, which the arm that
cannot read them tests.

## How it is judged

Five arms, the same world and seeds:

| arm | what it is |
|---|---|
| whole | drives, instinct and learned mind |
| instinct | the mind's weight held at zero: approach A |
| fixed | one fixed rule, as good as we can write it by hand |
| lottery | a random choice among what is possible that day |
| deaf | whole, but the hive's senses come from another day at random |

- **The main question:** does a learned mind on top of instinct make a colony
  live better? *whole* against *instinct*, one number per run, two-sided. The
  number is how well the colony lives in the second half of the run (how many
  live, how long, how well fed); the plan fixes its exact form after the pilot.
- **Also asked:** *whole* against *fixed* and against *lottery*; *whole* against
  *deaf*, on how the colony's work turns after the first alarm; whether a being
  chooses better late in its life than early, against beings of its age in the
  instinct arm; how strongly its choice depends on its state.
- *fixed* beating *whole* is a real possibility and an honest result. It would
  say that this world is too simple for choosing, or the mind too weak, and
  stage 2 would start from that.

## What the owner sees

Each run writes a diary, one file opened in a browser, without any network: the
colony over time (who did what each day, in colour, with alarms, storms and
seasons marked), and a page for each being with its life in sentences and the
reasons it recorded, in Turkish and in English. The study writes a short report
with figures, as the earlier steps did.

## What was decided, and by whom

- The owner: the being is the centre, security is one task; the order of the
  four wishes; both the individual and the colony are beings; first fast
  experiments, then a colony that lives on without end; approach C.
- My calls, open to correction: the seven kinds of work and the seven drives;
  marks by reflex and without forgers in this stage; long lives of weeks; the
  five arms; the diary in two languages; evolve-6 as its name; new files beside
  the neural world instead of changes to it.

## Left to the builder

All numbers (energies, chances, sizes, rates), tuned in the pilot within the
constraints above; the exact senses, drives and network, as long as what they
mean stays as written; the learning method of the mind; whether threats reuse
`immune.py` or a simpler stand-in; the files, as long as the world, the mind and
the diary are separate and tested on their own; the diary's look.

## Risks

- **The world does not reward choosing.** Then every arm looks the same. The
  pilot's first job is to show that it does, by the fixed rule failing in some
  phase.
- **The mind learns something odd,** such as resting for ever. Its wellbeing
  must count what living well means, and the pilot looks at what beings do, not
  only at the score.
- **Care dies out.** Selection may remove helping. That is a finding, not a bug,
  and the report says so.
- **Too slow to iterate.** Training a brain is the costly part; the study block
  per day is what sets the run's length.
