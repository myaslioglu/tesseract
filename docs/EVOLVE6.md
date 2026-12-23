# evolve-6: beings that choose

Stage 1 of [the design](superpowers/specs/2026-12-23-tesseract-beings-design.md): a hive of small beings that choose
each day what to do. This file tells the pilot. The study has no plan yet; it will be added below, before its runs.

The programs: `crafts.py` (what a being can learn), `mind.py` (needs, drives, a mind that learns what helps, a choice and its
reason), `beings.py` (the hive, its days and storms), `diary.py` (a run as one page to read, in Turkish and English),
`docs/evolve_ancestors.py` (the instincts the beings start from), `docs/pilot_evolve6.py` (this pilot).

## What the pilot asked

Does this world reward a being that reads its own state? If a colony that does the same amounts of each work in a
blind order lives as well, there is nothing in the world to choose about, and no study of choosing means anything. And,
since round 3: is there anything in it to learn? It took four rounds; the last one stands, the others tell how it came.

Four conditions, set before the first run, and a fifth, set before round 3:

1. *fixed*, one good rule that reads the being's state, beats the rota that does its amounts of work blindly, in at
   least 5 of 6 seeds;
2. in *whole*, no choice takes more than 60 % or less than 1 % of the days;
3. *fixed* colonies live to day 400 in at least 5 of 6 seeds, *lottery* ones not always;
4. a run takes less than ten minutes;
5. where guarding does not shelter, *told*, the same rule told what does, beats *fixed* in at least 5 of 6 hives.

The main number is the days lived by all beings together from day 201 to day 400. At most 40 live at once, so it is
8000 at most.

## Round 1: the world as first numbered (seeds 101-106)

| arm | main number, mean (least to most) |
|---|---|
| whole | 6043 (3457-7697) |
| instinct | 7614 (6811-7869) |
| fixed | 6574 (4644-7615) |
| lottery | 0 |
| deaf | 7658 (7312-7870) |
| rota of whole | **7772** (7625-7835) |
| rota of fixed | 6083 (3948-7868) |

Conditions 1 (4 of 6) and 2 (repair 0.9 %) failed. The best arm of all was a blind rota: this world did not reward
reading one's state. Storms were so mild that guarding cost more than it saved, and evolution was unlearning it; food
was so plentiful that hunger never pressed; and the limit of 40 hid what differences there were.

## What was changed, and why

Tried on seeds 1-26, which no later round and no study uses.

**The world**
- Storms come harder and guarding helps more: an attack a day with chance 0.3 (was 0.15), through an unguarded being
  with 0.8 (0.6), a guarded one with 0.1 (0.15), at a cost of 9 (5). A day on guard now saves more than it costs in a
  storm, and is still wasted in calm.
- Food for fewer: 5 full meals of each food a day (was 10), upkeep 2.0 (1.6). Food, not the limit of 40, bounded the hive in
  round 2; in round 4 the limit does again, see there.
- A full body takes no more food, tiredness costs up to 0.8 of a meal (0.5), and a being remembers what a meal brought
  it, its share included, so that a crowd spreads over the foods.
- Need shows below 12 energy (8), and a gift is up to 6 (4).

**Made right**
- Curiosity is now met by a skill that rose, as the design says. It used to grow with it, so a being that learned felt
  worse, and minds learned not to study.
- The rota owes the work that was not possible for a while. With plain shares it bred and repaired less than its model
  and lost for that reason alone.
- The fixed rule rests before it is worn out and studies while it is ignorant; its seven thresholds are the best of 96
  settings drawn at random. It is meant to be as strong an opponent as we can make.
- The ancestors come from 12 rounds of 16 colonies of 400 days in a world that hardens over the first five rounds, not
  from 8 colonies of 3000 days: put into the full world at once, 7 of 8 colonies of random genes died out.
- **The mind** learned differently from the plan in this round: the plan's learner of values made beings worse off than
  instinct alone in every setting tried. (Round 3 replaced it altogether.)

## Round 2 (seeds 201-206)

| arm | main number, mean (least to most) | colonies alive at the end | killed by storms, % of deaths |
|---|---|---|---|
| whole | 7044 (6453-7547) | 6 of 6 | 13.5 |
| instinct | 7145 (6701-7597) | 6 of 6 | 17.6 |
| fixed | 6339 (0-7838) | 5 of 6 | 9.9 |
| lottery | 0 | 0 of 6 | |
| deaf | 6178 (4202-7497) | 6 of 6 | 34.0 |
| rota of whole | 2072 (0-5400) | 4 of 6 | |
| rota of fixed | 618 (0-3634) | 1 of 6 | |

| choices, % of the days | feed | study | guard | repair | help | breed | rest |
|---|---|---|---|---|---|---|---|
| whole | 49.9 | 5.8 | 9.2 | 1.3 | 1.8 | 3.0 | 29.1 |
| whole, in storms | 40.0 | 2.1 | 24.7 | 3.6 | 3.1 | 1.3 | 25.2 |
| whole, in calm | 52.9 | 6.9 | 4.5 | 0.6 | 1.4 | 3.4 | 30.2 |
| instinct | 51.0 | 6.3 | 8.1 | 1.3 | 1.6 | 3.0 | 28.5 |
| fixed | 41.9 | 14.4 | 12.3 | 1.7 | 0.2 | 7.9 | 21.5 |

All four conditions hold: *fixed* beat its blind rota in 5 of 6 seeds and lived to the end in 5 of 6, no *lottery*
colony did, *whole* fed on 49.9 % and repaired on 1.3 % of its days, and a run took 31 seconds at most.

What it shows, six seeds, not yet a study:
- **Reading one's state is now worth a great deal.** The same work in a blind order gives a *whole* colony less than a
  third of the days of life, and a *fixed* one a tenth.
- **The hive hears itself.** In the three days after a storm's first alarm, beings that were not attacked themselves go
  on guard on 60 % of their days (2 % in the three days before). Where beings hear the hive of another day (*deaf*),
  it is 8 % before and after, and storms cause 34 % of the deaths instead of 13.5 %.
- **Care nearly dies out,** as the design feared: evolution takes the drive to help to a third of its measure, near the least it can be.
- **The mind adds nothing that can be seen.** *whole* less *instinct* is -101 days of life (standard deviation over
  seeds 223). Judgement moved 8 % of the choices. Most beings never came to trust it (median trust after day 20: 0.09);
  3 % trusted it more than half, and it could go wrong: 33 beings starved in *whole* and 8 in *instinct*, and 8 of
  those 33 had turned from food by their own judgement on half or more of their last ten days. What minds learned was
  mostly habit, not a reading of the day: in the colony of seed 204, a standing liking (for rest, most often) moved
  1128 of the 1313 choices that judgement made.

## Why the mind adds nothing here

- One life is some 60 days, and what happens in a day is mostly chance. That is too little to do better than instincts
  that hundreds of colonies were selected for.
- More days would not help in this world: a mind of the same parts, taught by 187 000 days of many beings (seeds 1-6
  and 11-26) only equalled instinct, in days of life (6222 and 6539) and in wellbeing (-0.94, and -0.94 to -1.03 for instinct).
- So these instincts leave almost nothing to learn. Every hive lives by the same laws, and evolution has already learned
  them. Learning should pay where a being meets what its instincts cannot know: a world whose ways differ from hive to
  hive, or change within a life.

For the study this meant: asked in this world, "does a learned mind make a colony live better" would most likely
be answered "no", for a reason that lies in the world and not in minds. Shown this, the owner chose that hives should
differ.

## What was changed after round 2, and why

Tried on seeds 1-26 again.

- **Every hive has ways of its own,** drawn from its seed and told to no being: what shelters from a storm (standing
  guard, or studying), how rest mends, how study pays. Attacks come a little more often (0.4 a day in a storm) and cost
  less (5), so that a hive that does not know better can still live. Tried and dropped: four ways at once (13 of 16
  hives died out), and resting or feeding as the shelter (a rule that ignored storms lived better than one that knew,
  because sheltering cost more than the storm, and feeding happens anyway).
- **A mind learns which work meets which need here,** in place of a learner of values. The learner of values never
  found the shelter. One mind taught by every day of a whole hive did find it, and then its hives died out: taught to
  feel well, it stopped having children. Now the drives say what matters and experience says only what helps.
- **An alarm says what its author had done and whether it kept the attack out.** One being sees some five attacks in
  its life; a hive sees twice as many in a day of storm. *alone* is the same being without this.
- **The opponents were made strong again** for this world: the ancestors are the best of 16 draws from the living of the
  last round, each tried in 12 hives; the fixed rule is the best of 64 settings, and it never stands guard. Evolution came
  to the same: the drive to heed danger fell to about half of where it began.

## Round 3 (seeds 301-312), and why it did not stand

All five conditions held in these twelve hives, and the file is kept. Then an independent review ran the same pilot on 28
fresh hives, and two conditions failed: *fixed* beat its blind rota in 19 and lived to the last day in 18, where 24 were
needed. The spread between hives was more than twice what twelve had shown. Nearly every hive that died out did so in its
first hundred days, some before a single birth. The review also found that beings credited luck to whatever they had
done, passed small noise on to their children as knowledge, and that the diary told children as born and help as given
where the hive had been full and the need already met.

Changed for round 4:
- **Hives are founded by abler beings:** twelve days of study of each craft lie behind the founders, not six. In 32 hives
  each (seeds 27-58) this took the instinct hives that died out from 5 to 0 or 1, and the fixed ones from 9 to 3.
- A being is born knowing how often an attack fails by chance, a child believes exactly what its parent believed, and
  *deaf* is again *whole* that hears another day's hive (in round 3 it was *alone* that did).
- What came of a day is recorded, and the diary tells that.
- Ancestors and rule were made anew for this world.

## Round 4 (seeds 401-440)

Studying shelters in 19 of these hives, guarding in 21.

| arm | main number, mean (least to most) | where guarding shelters | where studying shelters | alive at the end |
|---|---|---|---|---|
| told | 7629 (6881-7864) | 7594 | 7668 | 40 of 40 |
| fixed | 6791 (2369-7798) | 6511 | 7100 | 39 of 40 |
| whole | 6492 (2602-7782) | 6227 | 6786 | 39 of 40 |
| instinct | 6137 (3194-7852) | 6386 | 5862 | 40 of 40 |
| deaf | 6069 (1550-7672) | 5609 | 6577 | 39 of 40 |
| alone | 5906 (0-7784) | 5828 | 5992 | 37 of 40 |
| rota of whole | 5344 (0-7523) | 4732 | 6022 | 37 of 40 |
| rota of fixed | 4463 (0-7265) | 3357 | 5684 | 30 of 40 |
| lottery | 0 | 0 | 0 | 0 of 40 |

All five conditions hold: *fixed* beat its blind rota in 40 of 40 hives and lived to the last day in 39, no *lottery* hive
did, *whole* fed on 50.8 % and helped on 1.7 % of its days, a run took 96 seconds at most, and *told* beat *fixed* in 18 of
the 19 hives where guarding does not shelter.

Differences in the same hives, in days of life, with an interval that holds the mean 95 times in 100 (bootstrap):

| | all 40 | where guarding shelters | where studying shelters |
|---|---|---|---|
| whole - instinct | +355 (+60 to +652), better in 24 | -158 (-443 to +106) | **+923** (+502 to +1354), better in 15 of 19 |
| alone - instinct | -231 (-620 to +81), better in 22 | -558 (-1196 to -95) | +130 (-225 to +444) |
| whole - alone | **+587** (+255 to +1010), better in 30 | +399 (-51 to +1064) | +793 (+404 to +1325) |
| whole - deaf | +424 (+187 to +658), better in 30 | +618 (+290 to +918) | +209 (-114 to +537) |
| whole - fixed | -298 (-490 to -122), better in 13 | -284 (-559 to -35) | -314 (-605 to -84) |
| told - fixed | +838 (+606 to +1126), better in 39 | +1082 (+683 to +1584) | +568 (+411 to +724) |

How often the unhurt were sheltered while an alarm stood, in the first third of the run and in the last:

| | where guarding shelters | where studying shelters |
|---|---|---|
| whole | 0.52, 0.50 | 0.45, 0.60 |
| alone | 0.53, 0.51 | 0.06, 0.14 |
| instinct | 0.59, 0.61 | 0.07, 0.09 |

What becomes of the beings, and how often a hive stands at its limit (39 or 40 alive, days 201-400):

| arm | died of old age | killed by storms | starved | attacks that got through | days at the limit |
|---|---|---|---|---|---|
| told | 90 % | 4 % | 7 % | 19 % | 72 % |
| fixed | 62 % | 21 % | 17 % | 71 % | 57 % |
| whole | 88 % | 11 % | 1 % | 57 % | 37 % |
| instinct | 87 % | 12 % | 1 % | 64 % | 31 % |
| alone | 86 % | 13 % | 1 % | 66 % | 29 % |

What forty hives show. They are a pilot: these comparisons were not planned before it, and the study will ask them again.
- **There is something to learn, and beings learn it from each other.** Where instinct is wrong about what shelters, a
  *whole* hive finds out within the first third of the run and keeps more beings alive for it. Beings that learn from
  their own days alone hardly come to know it.
- **Where instinct is right, learning costs a little.** *alone* has 558 days of life fewer there, *whole* 158, though that
  one may be chance. The belief a being is born with is the truth in these hives, so a learner can only do as well or
  worse. The difference over all hives is a mixture of a large gain in one half and a small loss in the other, and its
  size hangs on how many hives of each kind there are.
- **The rule written by hand keeps more alive at once and loses far more of them.** It never guards, studies twice as much
  and has children faster than its beings die, but more than a third of them are killed or starve, one in eight in
  *whole*. The main number does not see this. What the beings are missing beside it is not only the shelter.
- **The limit of 40 cuts the best hives off,** *told* most of all: every difference from it is a lower bound.

## A second reader's forty hives

A second independent check ran the same programs on 40 fresh hives (seeds 9300-9339), and added arms of its own. Its
records are not kept here; the study will run the first two of these arms itself.

| | where guarding shelters (22) | where studying shelters (18) |
|---|---|---|
| whole - instinct | -166 (-368 to +7), better in 8 | +856 (+27 to +1631), better in 16 |
| instinct born knowing that studying shelters - instinct | -432 (-931 to -89) | +1174 (+791 to +1646), better in 18 |
| instinct that answers danger with nothing - instinct | -505 (-823 to -238) | +173 (-557 to +823) |
| whole whose children inherit no belief - instinct | not run | +1070 (+602 to +1705), better in 17 |

- **The main difference repeats,** over all 40 hives +294 (-104 to +708), better in 24.
- **It is the shelter,** and not that beings who study more are abler, or that they stop guarding to no end: studying
  when the alarm stands is worth 1001 days where it shelters and 74 where it does not.
- **It is learned within lives.** Without inherited beliefs the gain is as large.
- **A hive that learns comes close to one born knowing.**
- What beings learn from each other is worth less there than in the pilot: *whole* less *alone* is +252 (-189 to +626),
  better in 27 of 40.

## What is so by construction

The hives were given ways of their own after round 2 had shown that there was nothing to learn, and the mind was rebuilt as
a table of which work meets which need. That such a mind finds out which work shelters shows that the loop closes, from
what happens to a being, to what it believes, does, and tells the others, in a world made for it. It is not a discovery
about a world found. Instinct is wrong by definition where studying shelters, and right by definition where guarding
does. The ancestors' genes were chosen among beings that cannot learn, which leans against *whole*.

## For the study

- By the 80 hives of the two samples (+325, standard deviation 1154), a test by ranks finds the difference over all hives
  seven times in ten with 60 hives and nine times in ten with 100. Where studying shelters 30 hives are enough. The number
  is 0 for a hive that dies out, so the test should go by ranks.
- What kind a hive is can be read from its seed before any run (`beings.Ways.of`), so the study can take as many of each
  kind as it wants without having seen a result.
- Seeds already used: 1-58 for tuning, 101-106, 201-206, 301-312 and 401-440 for the pilot, 9000-9200 and 9300-9339 by the
  two reviews, 10000-11115 and 20000-20011 for the ancestors. The study takes others.

## To see it

```
python3 beings.py --seed 417 --ancestors data/evolve6/ancestors.json --choices --out runs/whole-417
python3 diary.py runs/whole-417
```

A hive of *whole* where studying shelters, the middle one of nineteen by its main number (7016); with `--arm instinct` the
same hive never learns (5385). On one kind of machine a command gives the same bytes every time. On another the last
digits of the arithmetic differ, a choice may turn on them, and the hive then takes another course from the same start;
all runs told here were made on one machine (Apple M4, NumPy 2.5). `data/evolve6/pilot/` holds what was measured in every run of the four rounds.
`data/evolve6/ancestors.json` are the ancestors of round 4. The earlier rounds need the programs and the ancestors of
their time. Their files name each program by its hash (round 2 was run just before its code was committed); the
ancestors of round 1 were not kept, and it cannot be made again to the byte.
