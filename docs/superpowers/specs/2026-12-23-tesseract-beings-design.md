# Tesseract beings, stage 1: beings that choose (evolve-6)

Date: 2026-12-23. Status: approved by the owner the same day, and amended the same day after the pilot's second round:
the Amendment at the end wins over what stands above it.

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
        studies     curious: weak at the third craft, 41 % -> 49 %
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
  study of about 120 runs fits in one night on the owner's Mac.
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

A run is a colony of up to 40 beings, starting with 12 of the evolved ancestry
(see "How it is judged"), over about 400 days. Beings live for weeks, not for one step: about 40 to 80 days,
drawn at birth. A being whose energy reaches zero dies.

**Crafts and food.** There are a few crafts, each a small question-and-answer
task of its own, and each with its own food. A being has a small brain for each
craft it has begun to learn (a `pill.py` transformer, smaller than today's), so
that learning one never costs another: with one brain for everything, today's
brains lose what they knew within a few study blocks (see "What the check of
this design measured"). A craft rises by degrees over a week or two of study.
Feeding is answering questions of the craft that promises the most that day;
the income is the right answers times that food's richness, and each food's
supply is shared by all who feed on it. So learning pays through feeding,
knowing several crafts is a kind of insurance, and a colony may come to divide
the work among its members. Upkeep and metabolic efficiency follow the neural
world.

**Place and season.** The colony lives together in one hive, so there is no
walking about in this stage. The hive itself drifts slowly along the boundary
of the Mandelbrot set, Tesseract's old habitat, and the richness of each food
follows the terrain it passes: that is where lean and rich seasons, and the
turn of what is worth knowing, come from. Many hives with places of their own
belong to stage 3.

**Threat.** Calm stretches and storms. In a storm an attack may come to a being
on any day; if it gets through, it takes energy, poisons part of its memory and
breaks its seal, and an unrepaired being loses skill day after day. Guarding
lowers the chance that an attack gets through for some days.

**Tiredness.** Work tires; a tired being answers and learns worse; rest cures
it.

These three pressures move at different times, so no single habit is good
throughout a run. That is what makes a choice worth something, and the pilot
must show it before any study: beings whose choices follow their state must
live better than beings that do the same amounts of each work in an order that
ignores it (the *rota* below).

## What a being can do, one thing a day

| choice | what it does |
|---|---|
| feed | answers questions of the craft that promises most that day; earns energy by its skill and that food's richness |
| study | a block of training on one craft: the one with the most to gain, by its own recent progress; costs energy |
| guard | lowers the chance that an attack gets through for some days |
| repair | restores its seal and drops the poison; only useful when hurt |
| help | gives part of its energy to a being that has shown need |
| breed | with enough energy: one child that inherits brain, instincts and mind, all mutated, and a share of the energy |
| rest | half the upkeep; tiredness falls |

## How it chooses

**Senses.** About fifteen numbers between 0 and 1: its energy and its change,
tiredness, whether its seal holds, how long it is still on guard, its age, how
well it answers in each craft and whether it has been getting better, how rich
its food was last time, how recently it was attacked, and from the hive: how
strong the alarm is, how much need there is, how many of its kin live and how
large the colony is. It is not told the season or the storm; it must read them
from its senses.

**Drives.** Hunger, danger, hurt, curiosity, care, the urge to breed,
tiredness. Each is a simple function of the senses with a weight and a
threshold in the genome. Together they are the being's wellbeing: the lower the
unmet needs, the better it feels. **A need is met by what happens, not by the
act:** hunger falls with energy won, curiosity with a skill that really rose,
hurt with a seal that holds again, care when a being in need is relieved. A
being also feels, more faintly, how its children fare, by a weight in its
genome, so that breeding and helping can be worth something to it.

**Instinct.** Each drive speaks for its own choice, as strongly as it is felt.

**Mind.** A small learner that gives each choice a value and is trained every
evening on what followed its past choices, from a memory of its own recent days,
with the change in its wellbeing over the following days as its reward (it looks
about ten days ahead, less and less surely). It is built so that every value is
a sum of parts, one for each sense: then it can always say which sense moved it.
The mind is inherited, mutated; so are the crafts and the drives.

**Choice.** A weighted blend of instinct and mind, drawn with a little chance.
The weight of the mind is the being's trust in its own judgement: near zero at
birth, growing with the days it has lived and learned from; how fast is in its
genome.

**Reason.** For every choice the being records what really moved it: the drive
that spoke most for it when instinct weighed more, the sense that moved its
judgement most when the mind did, whether the two agreed, and by how much. A
choice that came from the little chance in the draw is told as a whim. The diary
tells only that.

## The hive

A shared board of marks. A mark says who left it, what it is (alarm, need, being
repaired, "I learned this craft") and how strong; it fades in a few days. Beings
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

Six arms, the same world and seeds. All of them start from the same ancestors:
beings whose instincts were evolved beforehand in worlds with instinct alone,
not typed in by hand, so that the opponent is as good as evolution makes it and
not as good as we wish it to be.

| arm | what it is |
|---|---|
| whole | drives, instinct and learned mind |
| instinct | the mind's weight held at zero: approach A |
| fixed | one good rule written by hand that reads the being's state (hurt: repair; alarm: guard; hungry: feed; rich: breed; else study), as strong an opponent as we can make |
| rota | the amounts of each work that *whole* does, in an order that ignores the being's state |
| lottery | a random choice among what is possible that day |
| deaf | whole, but the hive's senses come from another day at random |

- **The main question:** does a learned mind on top of instinct make a colony
  live better? *whole* against *instinct*, one number per run, two-sided. The
  number is how well the colony lives in the second half of the run (how many
  live, how long, how well fed); the plan fixes its exact form after the pilot.
- **Also asked:** *whole* against *fixed*, *rota* and *lottery*; *whole* against
  *deaf*, on how much the beings that were not attacked themselves turn to
  guarding after the first alarm; whether a being chooses better late in its
  life than early, against beings of its age in the instinct arm; how strongly
  its choice depends on its state.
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
- My calls, open to correction: separate small brains, one for each craft, in
  place of one brain that forgets; the seven kinds of work and the seven drives;
  a need met by results only, children included; instincts evolved beforehand,
  not hand-tuned; one hive that drifts along the Mandelbrot boundary, no walking
  about; marks by reflex and without forgers in this stage; long lives of weeks;
  the six arms; the diary in two languages; evolve-6 as its name; new files
  beside the neural world instead of changes to it.

## Left to the builder

All numbers (energies, chances, sizes, rates), tuned in the pilot within the
constraints above; how many crafts and which tasks, as long as each rises by
degrees within a week or two of study blocks and none takes from another; the
exact senses and drives, as long as what they mean stays as written; the mind's
learner, as long as its values are sums of parts it can name; how the ancestors
are evolved; whether threats reuse `immune.py` or a simpler stand-in; the files, as long as the world, the mind and
the diary are separate and tested on their own; the diary's look.

## Risks

- **The world does not reward choosing.** Then every arm looks the same. The
  pilot's first job is to show that it does: *fixed*, which reads the state,
  must beat its own *rota*, which does not.
- **The mind learns something odd,** such as resting for ever. Its wellbeing
  must count what living well means, and the pilot looks at what beings do, not
  only at the score.
- **Care dies out.** Selection may remove helping. That is a finding, not a bug,
  and the report says so.
- **Too slow to iterate.** Training a brain is the costly part; the study block
  per day is what sets the run's length.

## What the check of this design measured

A fresh builder read the first draft and timed it on the owner's Mac with
today's `pill.py`:

- One brain holds one depth of the k-hop task at a time: a brain at 99 to 100 %
  on one hop fell to 12 to 21 % after 20 training steps on two hops, and
  studying "the weakest depth" kept two depths at once on at most 12 of 60 days.
  Two gentler ways of training forgot as fully. A new depth comes as a cliff
  after thousands of steps, not by degrees. Hence the crafts.
- A training step takes 1.9 ms alone and 4.4 ms with eight runs at once: a night
  of 100 runs leaves a few hundred steps for a study day. Smaller brains for
  each craft make this easier, not harder.
- About 300 births in 400 days hardly move instincts by selection: hence
  ancestors evolved beforehand.
- After three births almost half of all children would live on barren ground in
  the old habitat: hence one hive that moves, not beings that must be lucky in
  where they are born.

## Amendment, 2026-12-23: every hive has ways of its own

The pilot ([EVOLVE6.md](../../EVOLVE6.md)) showed that this world rewards reading one's state, and that a learned mind
adds nothing to instinct in it: every hive lives by the same laws, and evolution has already written them into the
instincts. The owner chose to let hives differ ("Kovanlar farklı olsun"): what works in one does not in another, no
instinct can know, and a being has to learn it by living.

**What differs,** drawn from the run's seed, and told to nobody:

| way | what it may be |
|---|---|
| what shelters from a storm | standing guard, or studying (to know the attack); a day of it keeps most attacks out for three days, and nothing else does |
| how rest mends | quickly or slowly |
| how study pays | well or poorly |

The ancestors are evolved in hives of every kind, so their instincts are the best general ones.

**The mind learns differently.** The learner of values described above could not find out what shelters, not even with
every day of every being in the hive to learn from, and a mind good at feeling well stopped having children. In its
place: a being learns **which work meets which need here**. It is born believing its instincts (each work meets its own
need: feeding hunger, guarding danger), or what its parent had learned. Each day tells it something: how much a meal
filled it, how much a rest restored it, how much a study day taught it, and, when it was attacked, whether what it had
done in those days kept it safe. The value of a choice is the sum, over its needs, of how strongly it feels the need
times how well it believes the work meets it.

- It is still approach C: drives in the body say what matters, a learned mind says what helps.
- Every value is still a sum of parts the being can name, and its reason is what moved it: "I study: there is danger; I
  have learned that here studying keeps me safe."
- At birth instinct decides, and experience takes over with the days, as designed; how fast is a gene.
- A choice is called judgement when experience changed it: when the being did not do what instinct alone would have done.
- An attack may also fail by chance. A being is born knowing how often, so that luck is no merit of what it did.
- A being feels as safe as it believes in what it has done. *instinct* is the same being that never learns.
- **An alarm says what its author had done and whether it kept the attack out,** and the others learn from that as from
  their own days. One being sees some five attacks in its life; a hive sees twice as many in a day of storm.
- How well a being feels is recorded and no longer steers it, so the gene for its children's lot goes.

*deaf* hears the hive of another day, what the attacked told then included.

**Two arms more:** *told*, the fixed rule that is told what shelters in its hive: what knowing is worth. *alone*, *whole*
without what the others tell: what learning from each other is worth.

**One condition more** for the pilot: where guarding does not shelter, *told* beats *fixed* in at least five of six
hives. Then there is something to learn, and the study's main question means something.
