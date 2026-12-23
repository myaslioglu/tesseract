# evolve-6: beings that choose

Stage 1 of [the design](superpowers/specs/2026-12-23-tesseract-beings-design.md): a hive of small beings that choose
each day what to do. This file tells the pilot, and then the plan of the study. The plan was committed before the study's
first run; its results stand below it. The reviewers and readers it speaks of are automated ones that had no part in what they
checked, not persons.

The programs: `crafts.py` (what a being can learn), `mind.py` (needs, drives, a mind that learns what helps, a choice and its
reason), `beings.py` (the hive, its days and storms), `diary.py` (a run as one page to read, in Turkish and English),
`docs/evolve_ancestors.py` (the instincts the beings start from), `docs/search_rule.py` (the numbers of the hand-written
rule), `docs/pilot_evolve6.py` (this pilot).

## What the pilot asked

Does this world reward a being that reads its own state? If a colony that does the same amounts of each work in a
blind order lives as well, there is nothing in the world to choose about, and no study of choosing means anything. And,
since round 3: is there anything in it to learn? It took five rounds; the last one stands, the others tell how it came.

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
  round 2; in round 4 the limit did again, and in round 5 it is gone.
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
- **Care nearly dies out,** as the design feared: evolution takes the drive to help to a third of its measure, near the least
  it can be.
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
- So these instincts leave almost nothing to learn. Every hive lives by the same laws: which work meets which need is written
  into the instincts by hand, and evolution has fitted to these laws how strongly each need is felt. Learning should pay
  where a being meets what its instincts cannot know: a world whose ways differ from hive to hive, or change within a life.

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
- **It is learned within lives.** Without inherited beliefs the gain was as large, in these 18 hives of round 4's world. In
  the study's world it is not: see "A third reader's eighty hives".
- **A hive that learns comes close to one born knowing.**
- What beings learn from each other is worth less there than in the pilot: *whole* less *alone* is +252 (-189 to +626),
  better in 27 of 40.

## What is so by construction

The hives were given ways of their own after round 2 had shown that there was nothing to learn, and the mind was rebuilt as
a table of which work meets which need. That such a mind finds out which work shelters shows that the loop closes, from
what happens to a being, to what it believes, does, and tells the others, in a world made for it. It is not a discovery
about a world found. Instinct is wrong by definition where studying shelters, and right by definition where guarding
does. The ancestors' genes were chosen among beings that cannot learn, which leans against *whole*.

## Round 5 (seeds 501-540): no limit

Told that the limit of 40 cut the best hives off, the owner chose to take it away. Changed for this round:
- **No number bounds a hive** (`most` is 400, and no hive came near); food does. With the seasons as they were, hives then
  grew to 90 or more in rich times and crashed in lean ones, so food now swings less, from 0.5 to 1.3 and not from 0.2 to 1.6.
- **A being that nothing presses rests.** It used to act by lot. **Luck is never less than nothing:** when guarding failed, a
  being used to put half of the blame on bad luck.
- Ancestors and rule were made anew for this world; what the search for the rule tried and found is in
  `data/evolve6/rule_search.json`. The rule still never stands guard.

Studying shelters in 24 of these hives, guarding in 16. The main number has no upper end now.

| arm | main number, mean (least to most) | where guarding shelters | where studying shelters | alive at the end | killed or starved |
|---|---|---|---|---|---|
| told | 11199 (8284-14077) | 10643 | 11570 | 40 of 40 | 14 % |
| whole | 10037 (6954-14250) | 9660 | 10288 | 40 of 40 | 24 % |
| fixed | 9541 (0-14492) | 8334 | 10346 | 37 of 40 | 44 % |
| alone | 9016 (5135-13651) | 9267 | 8848 | 40 of 40 | 29 % |
| deaf | 8753 (471-13801) | 8049 | 9223 | 39 of 40 | 30 % |
| instinct | 8487 (4199-12172) | 8999 | 8145 | 40 of 40 | 30 % |
| rota of fixed | 5643 (0-11944) | 3240 | 7245 | 31 of 40 | |
| rota of whole | 5210 (0-10078) | 3853 | 6116 | 36 of 40 | |
| lottery | 0 | 0 | 0 | 0 of 40 | |

| | all 40 | where guarding shelters | where studying shelters |
|---|---|---|---|
| whole - instinct | +1550 (+1166 to +1917), better in 36 | +661 (+77 to +1238), better in 12 of 16 | +2143 (+1808 to +2464), better in 24 of 24 |
| alone - instinct | +529 (+243 to +824), better in 28 | +268 (-146 to +718) | +703 (+320 to +1091) |
| whole - alone | +1021 (+715 to +1331), better in 33 | +393 (-44 to +839) | +1440 (+1104 to +1778) |
| whole - fixed | +495 (-24 to +1137), better in 24 | +1326 (+217 to +2699) | -58 (-416 to +303) |

**Four of the five conditions hold, and one does not.** *fixed* beat its blind rota in 39 of 40 hives and lived to the last
day in 37; a run took 124 seconds at most; *told* beat *fixed* in 23 of the 24 hives where guarding does not shelter. But
*whole* fed on 60.1 % of its days, where the second condition allows 60 (it helped on 1.0 %). The plan gave the pilot five
rounds, so this went to the owner, who took it as it is (2026-12-23): the condition was there to catch beings that do one
thing for ever, and these do not; a hive that only food bounds has to eat more.

Without the limit the differences stand out more, and learning is no longer seen to cost anything where instinct is right.

# The study: its plan

Written after round 5 and committed before the first run. World, ancestors, rule and programs are those of round 5 as
committed; from here on no number is changed.

**The hives.** A hundred fresh ones, fifty of each kind: the first fifty seeds from 1001 up in which guarding shelters and
the first fifty in which studying does. What kind a hive is follows from its seed alone, before anything has run.

Guarding shelters:

```
1003 1004 1005 1006 1012 1015 1016 1019 1020 1024 1025 1026 1027 1028 1031 1034 1038 1039 1040 1042 1046 1051
1052 1053 1055 1056 1058 1060 1061 1062 1063 1066 1071 1073 1074 1076 1077 1079 1080 1083 1084 1085 1086 1092
1094 1099 1100 1103 1104 1105
```

Studying shelters:

```
1001 1002 1007 1008 1009 1010 1011 1013 1014 1017 1018 1021 1022 1023 1029 1030 1032 1033 1035 1036 1037 1041
1043 1044 1045 1047 1048 1049 1050 1054 1057 1059 1064 1065 1067 1068 1069 1070 1072 1075 1078 1081 1082 1087
1088 1089 1090 1091 1093 1095
```

**The arms.** Eleven: *whole*, *alone*, *instinct*, *fixed*, *told*, *deaf*, *lottery*, the rotas of *whole* and of *fixed*, and
two that a second reader proposed, neither of which ever learns: *knowing*, instinct born knowing what shelters in its hive,
and *careless*, instinct that answers danger with nothing.

**The main number.** The days lived by all beings of a hive together, from day 201 to day 400. A hive that died out counts
with what it lived in those days, mostly nothing, and stays in. No run is left out for any reason.

**Main tests.** Paired by hive; Wilcoxon's signed-rank test, two-sided and exact; Holm's correction over the two; a
difference counts as found below 0.05.
1. *whole* against *instinct* where studying shelters: does learning pay where instinct is wrong?
2. *whole* against *instinct* where guarding shelters: does learning pay or cost where instinct is right?

**Second tests.** The same test, with Holm's correction over all seven.
3. *whole* against *alone*, all hives: what is learning from each other worth?
4. *whole* against *deaf*, all hives: what is it worth to hear one's own day and not another's?
5. *knowing* against *instinct*, where studying shelters: what is there to know?
6. *whole* against *knowing*, where studying shelters: how much of it do beings learn?
7. *careless* against *instinct*, where studying shelters: is it only that useless guarding stops?
8. *whole* against *fixed*, all hives: the beings beside the rule written by hand.
9. *told* against *fixed*, all hives: what does knowing give a rule?

**Told without a test:** *whole* less *instinct* over all hives (a mixture of the two kinds); how the beings of each arm died;
attacks that got through; how many choices judgement moved; how often the unhurt are sheltered early and late in a run and in
a life; the pilot's conditions. Anything looked at beyond this list will be called exploratory.

**What we expect.** By round 5, +2100 days in test 1, which these hives can hardly miss, and +660 in test 2, which they find
nine times in ten if it is as large as that. The pilot's seeds, and 1-58, 9000-9200 and 9300-9339 (tuning and reviews), are
not used again.

`docs/run_evolve6.py` runs it and `docs/make_evolve6.py` makes the tests, tables and figures; both were committed with this
plan.

# The study: its results

Run on 2026-12-23, after its plan was committed: 1100 runs, all of them there. Ten of them, one of each arm but *lottery*,
were made again from their command lines and gave the same bytes.

## The planned tests

| | hives | mean difference (95 of 100) | better, worse | p | p, corrected |
|---|---|---|---|---|---|
| whole - instinct, where studying shelters | 50 | +2471 (+2120 to +2834) | 49, 1 | 5.3e-15 | 1.1e-14 |
| whole - instinct, where guarding shelters | 50 | +440 (+266 to +615) | 38, 11 | 2.2e-05 | 2.2e-05 |
| whole - alone | 100 | +823 (+493 to +1118) | 75, 25 | 5.9e-10 | 2.3e-09 |
| whole - deaf | 100 | +1034 (+756 to +1281) | 91, 9 | 1.6e-19 | 9.6e-19 |
| knowing - instinct, where studying shelters | 50 | +2569 (+2218 to +2936) | 50, 0 | 1.8e-15 | 8.9e-15 |
| whole - knowing, where studying shelters | 50 | -98 (-306 to +105) | 19, 31 | 0.33 | 0.65 |
| careless - instinct, where studying shelters | 50 | +200 (-55 to +463) | 28, 22 | 0.16 | 0.49 |
| whole - fixed | 100 | +398 (+37 to +836) | 49, 50 | 0.45 | 0.65 |
| told - fixed | 100 | +1597 (+1213 to +2057) | 92, 8 | 8.1e-26 | 5.6e-25 |

The first two are the main tests, corrected over the two; the others are corrected over the seven. Not a test:
over all hives *whole* less *instinct* is +1455 (+1182 to +1745), better in 87 and worse in 12.

![Days of life, whole less instinct, hive by hive](img/evolve6_whole_instinct.png)

*Every bar is a hive: the days of life of* whole *less those of* instinct*. The line is the mean, the band where it lies 95
times in 100.*

1. **Where instinct is wrong about what shelters, learning pays:** 2471 days of life more, 29 % of what *instinct* has there,
   in 49 of 50 hives.
2. **Where instinct is right about it, learning pays too, though less:** 440 days, 5 %, in 38 of 50 hives. This cannot be the
   shelter, which instinct knows. A being also learns how well a meal, a rest and a day of study serve it in its hive; no
   planned arm takes that apart.
3. **What shelters, beings learn mostly from each other:** without what the attacked tell, a hive has 823 days fewer. Where
   studying shelters, *alone* has three tenths of the gain of *whole*, and seven come from the others.
4. **The alarm has to be their own day's:** beings that hear another day's hive have 1034 days fewer. What they hear still
   teaches them what shelters, but they take shelter on the wrong days.
5. **What there is to know about shelter is worth 2569 days,** in 50 of 50 hives.
6. **A hive that learns ends close to one born knowing.** The two are not told apart in days 201 to 400 (-98, -306 to +105).
   That does not say that nothing is missed: *whole* also learns what a meal, a rest and a study day bring, which *knowing*
   never does, and it needs time to find the shelter.
7. **It is not only that beings stop guarding for nothing:** where studying
   shelters, minding no danger at all brought 200 days more than instinct (-55 to +463), not told apart from none and far
   from 2471.
8. **The beings and the rule written by hand are not told apart.** One is ahead in 49 hives, the other in 50. The mean
   favours the beings by 398 days, nearly all of it from three hives in which only the rule's died out; without them it is
   87. They differ in how they live, see below.
9. **Knowing its hive gives the rule 1597 days,** and makes it the best of all arms: 1199 days ahead of *whole*, in 87 of 100
   hives.

**What the number leaves out** (looked at afterwards, not planned; these numbers and those of the next paragraph come from
`docs/explore_evolve6.py`). It counts the second half of a run. Over all 400 days *whole* has 20 % more days than
*instinct* where studying shelters (+3485) and 3.7 % more where guarding does (+658). *whole* then has 333 days fewer than
*knowing* (-638 to -32), the price of finding out, and 868 more than *fixed* (+413 to +1424), better in 67 of 100 hives.

**Beliefs are inherited.** A child is born believing what its parent believed. In the second half of a run nearly every being
that studies because of danger was born with that belief (99.8 % of such days, where studying shelters): its line learned it,
and it had only to go on.

![How often the unhurt are sheltered while an alarm stands](img/evolve6_shelter.png)

*How often a being that is not hurt is sheltered while an alarm stands, in eight parts of a run. Where studying shelters, a
hive that learns begins like instinct and ends near those born knowing. Where guarding shelters,* knowing *is* instinct*. The
lines of beings that never learn rise too: those that heed danger leave more children, so instinct goes on evolving.*

## What else the runs tell

| arm | main number, mean (least to most) | where guarding shelters | where studying shelters | alive at the end |
|---|---|---|---|---|
| told | 11329 (5382-15206) | 10537 | 12122 | 99 of 100 |
| whole | 10131 (0-15717) | 9202 | 11059 | 97 of 100 |
| knowing | 9960 (0-15259) | 8762 | 11158 | 99 of 100 |
| fixed | 9732 (0-15189) | 8677 | 10788 | 94 of 100 |
| alone | 9308 (4189-15141) | 9271 | 9345 | 100 of 100 |
| deaf | 9096 (3061-15314) | 8338 | 9855 | 98 of 100 |
| instinct | 8675 (0-14186) | 8762 | 8589 | 98 of 100 |
| careless | 8374 (0-15212) | 7959 | 8789 | 99 of 100 |
| rota of fixed | 5793 (0-11199) | 4412 | 7174 | 83 of 100 |
| rota of whole | 5249 (0-10044) | 4480 | 6018 | 93 of 100 |
| lottery | 0 (0-0) | 0 | 0 | 0 of 100 |

| arm | died of old age | killed by storms | starved | attacks that got through | choices by judgement |
|---|---|---|---|---|---|
| told | 85 % | 5 % | 10 % | 20 % | 0 % |
| whole | 76 % | 19 % | 5 % | 56 % | 15 % |
| knowing | 77 % | 20 % | 3 % | 55 % | 4 % |
| fixed | 55 % | 25 % | 20 % | 71 % | 0 % |
| alone | 72 % | 24 % | 5 % | 67 % | 13 % |
| deaf | 70 % | 25 % | 4 % | 72 % | 15 % |
| instinct | 72 % | 25 % | 3 % | 68 % | 0 % |
| careless | 68 % | 29 % | 3 % | 79 % | 5 % |
| rota of fixed | 57 % | 24 % | 19 % | 69 % | 0 % |
| rota of whole | 76 % | 20 % | 4 % | 71 % | 0 % |
| lottery | 16 % | 28 % | 56 % | 46 % | 0 % |

*knowing* and *careless* never learn; their "judgement" is what they were born believing. A hive of the rule and a hive of
*whole* have about as many days of life, but nearly half of the rule's beings are killed or starve, a quarter of *whole*'s.
The rule has children faster and loses them faster: 215 births and 220 deaths a hive in days 201 to 400, against 188 and 191.

| sheltered while an alarm stands | where guarding shelters: first third, last third; young, older | where studying shelters: first third, last third; young, older |
|---|---|---|
| told | 1.00, 1.00; 1.00, 1.00 | 1.00, 1.00; 1.00, 1.00 |
| whole | 0.49, 0.61; 0.42, 0.63 | 0.27, 0.64; 0.37, 0.59 |
| knowing | 0.45, 0.57; 0.42, 0.60 | 0.53, 0.73; 0.54, 0.71 |
| fixed | 0.00, 0.00; 0.00, 0.00 | 0.28, 0.27; 0.09, 0.36 |
| alone | 0.47, 0.52; 0.36, 0.58 | 0.03, 0.13; 0.05, 0.07 |
| deaf | 0.25, 0.12; 0.10, 0.23 | 0.11, 0.31; 0.17, 0.28 |
| instinct | 0.45, 0.57; 0.42, 0.60 | 0.02, 0.06; 0.03, 0.04 |
| careless | 0.00, 0.00; 0.00, 0.00 | 0.03, 0.06; 0.03, 0.04 |
| rota of fixed | 0.00, 0.00; 0.00, 0.00 | 0.31, 0.30; 0.31, 0.31 |
| rota of whole | 0.13, 0.13; 0.12, 0.14 | 0.15, 0.15; 0.15, 0.15 |
| lottery | 0.50, -; 0.42, 0.50 | 0.54, -; 0.51, 0.54 |

"Young" is the first 15 days of a life, "older" is after its 30th. *deaf* is counted by the alarm it hears, which is another
day's. By the alarm that really stands it is 0.19, 0.11; 0.08, 0.19 where guarding shelters and 0.07, 0.24; 0.10, 0.19 where
studying does.

Of the pilot's conditions, in these hives: *fixed* beat its blind rota in 96 of 100 and lived to the last day in 94; *told*
beat *fixed* in 45 of the 50 hives where guarding does not shelter; the longest run took 114 seconds; and *whole* fed on
60.2 % of its days, again just above the 60 that the second condition allows.

Looked at afterwards, not planned: the gain from what others tell lies where studying shelters (+1714 days, *whole* less
*alone*, better in 48 of 50 hives) and not where guarding does (-69, better in 27 of 50). *whole* died out in three hives,
all where guarding shelters, *alone* in none; with so few, chance can do that.

## A third reader's eighty hives

The reader who checked this report against the records also ran arms of their own, in forty more hives of each kind (seeds
9600-9689). None of this was planned. The arms are in `docs/extra_evolve6.py`, the rows in `data/evolve6/study/extra.jsonl`.
Differences from *instinct*, days 201 to 400:

| | where guarding shelters | where studying shelters |
|---|---|---|
| whole | +361 (-18 to +707) | +2499 (+2130 to +2900) |
| learns only what keeps it safe | -30 (-318 to +249) | +2104 (+1728 to +2506) |
| learns only what a meal, a rest and a study day bring | **+597** (+351 to +862) | +841 (+538 to +1167) |
| whole whose children are born believing instinct | +238 (-80 to +546) | +1563 (+1254 to +1887) |
| whole that hears the alarm of its own day and the tales of another | +419 (+36 to +758) | +2155 (+1843 to +2492) |

- **The main results repeat,** the second less surely.
- **Where instinct is right about the shelter, the gain seems to be what beings learn of meals, rest and study.** Learning
  about danger was not seen to add anything there. Where studying shelters, that kind of lesson is a part of the gain too.
- **What a line hands down is worth 936 days** where studying shelters (+664 to +1210, *whole* less *whole* without
  inheritance, better in 35 of 40). Learning within a life pays without it as well, by 1563.
- **Finding out has its price:** *whole* born knowing the shelter has 324 days more than *whole* (+77 to +598), and 968 more
  over the whole run.

## What it does not show

- The world was made so that there is something to learn, and the mind so that it can learn that kind of thing: a table of 49
  beliefs about which work meets which need, of which ten can move: how safe each of the seven works keeps a being, and how
  well a meal, a rest and a day of study meet hunger, weariness and curiosity. See "What is so by construction" above. What
  the study adds is how much it is worth and where it comes from.
- Nothing here invents a new kind of work, a new need or a new thought. The needs, the works and the way they are weighed are
  given; what a being makes of its days are the beliefs.
- The study itself has no arm without inheritance, and none that takes the second main result apart; the third reader's arms
  do, unplanned.
- One machine, one set of ancestors, one size of food. Another world may answer otherwise.

After the runs only the drawing of the second figure and the wording of the tables were changed in `docs/make_evolve6.py`; the
tests and their results are as the plan's version of it gives them.

# To see a hive

```
python3 beings.py --seed 1001 --ancestors data/evolve6/ancestors.json --choices --out runs/whole-1001
python3 diary.py runs/whole-1001
```

With `--arm instinct` the same hive never learns. On one kind of machine a command gives the same bytes every time. On
another the last digits of the arithmetic differ, a choice may turn on them, and the hive then takes another course from
the same start; all runs told here were made on one machine (Apple M4, NumPy 2.5).

`data/evolve6/pilot/` holds what was measured in every run of the five rounds, `data/evolve6/ancestors.json` the ancestors
of round 5 and of the study. The earlier rounds need the programs and the ancestors of their time. Their files name each
program by its hash (round 2 was run just before its code was committed); the ancestors of round 1 were not kept, and it
cannot be made again to the byte.
