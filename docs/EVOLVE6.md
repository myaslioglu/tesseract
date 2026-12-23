# evolve-6: beings that choose

Stage 1 of [the design](superpowers/specs/2026-12-23-tesseract-beings-design.md): a hive of small beings that choose
each day what to do. This file tells the pilot. The study has no plan yet; it will be added below, before its runs.

The programs: `crafts.py` (what a being can learn), `mind.py` (needs, drives, a mind that learns what helps, a choice and its
reason), `beings.py` (the hive, its days and storms), `diary.py` (a run as one page to read, in Turkish and English),
`docs/evolve_ancestors.py` (the instincts the beings start from), `docs/pilot_evolve6.py` (this pilot).

## What the pilot asked

Does this world reward a being that reads its own state? If a colony that does the same amounts of each work in a
blind order lives as well, there is nothing in the world to choose about, and no study of choosing means anything. And,
since round 3: is there anything in it to learn?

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
- Food for fewer: 5 full meals of each food a day (was 10), upkeep 2.0 (1.6). Food, not the limit of 40, bounds the hive.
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
- **Care nearly dies out,** as the design feared: evolution takes the drive to help to its floor.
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
- **An alarm says what its author had done and whether it kept the attack out.** One being sees some seven attacks in
  its life; a hive sees that many in a day of storm. *alone* is the same being without this.
- **The opponents were made strong again** for this world: the ancestors are the best of 16 draws from the living of the
  last round, each tried in 12 hives; the fixed rule is the best of 64 settings, and it never stands guard. Evolution came
  to the same: the drive to heed danger fell to less than half of where it began.

## Round 3 (seeds 301-312, half of them hives where studying shelters)

| arm | main number, mean (least to most) | where guarding shelters | where studying shelters | alive at the end |
|---|---|---|---|---|
| told | 7098 (5839-7863) | 6774 | 7422 | 12 of 12 |
| alone | 6484 (5140-7688) | 6562 | 6407 | 12 of 12 |
| whole | 6466 (4455-7546) | 6258 | 6675 | 12 of 12 |
| deaf | 6308 (4565-7500) | 6288 | 6328 | 12 of 12 |
| instinct | 6096 (3227-7629) | 6521 | 5670 | 12 of 12 |
| fixed | 5223 (846-7418) | 5080 | 5365 | 11 of 12 |
| rota of whole | 3539 (0-6841) | 3608 | 3470 | 9 of 12 |
| rota of fixed | 3169 (0-6497) | 2783 | 3555 | 9 of 12 |
| lottery | 0 | 0 | 0 | 0 of 12 |

How often the unhurt were sheltered while an alarm stood, in the first third of the run and in the last:

| | where guarding shelters | where studying shelters |
|---|---|---|
| whole | 0.31, 0.40 | 0.60, 0.62 |
| alone | 0.36, 0.45 | 0.33, 0.45 |
| instinct | 0.41, 0.50 | 0.36, 0.17 |

All five conditions hold: *fixed* beat its blind rota in 11 of 12 hives and lived to the end in 11, no *lottery* hive did,
*whole* fed on 54.2 % and helped on 1.2 % of its days, a run took 60 seconds at most, and *told* beat *fixed* in all 6
hives where guarding does not shelter.

What it shows, twelve hives, not yet a study:
- **There is something to learn, and beings learn it.** Where instinct is wrong about what shelters, *whole* lived 1005
  days more than *instinct* (standard deviation between hives 803), a sixth of all its days, and was sheltered more than
  three times as often in the end. Judgement now moves 14 % of the choices.
- **Told by others, a hive knows early; alone, its lines learn slowly.** Where studying shelters, *whole* is sheltered on
  0.60 of the alarmed days in the first third of the run already; *alone* rises from 0.33 to 0.45. On the main number
  the two do not differ (-18, standard deviation 818).
- **Learning costs a little where instinct is right.** Where guarding shelters, *whole* lived 263 days less than
  *instinct* (standard deviation 500): it doubts what it need not doubt.
- **Over all hives** *whole* less *instinct* is +371 days (standard deviation 918, better in 7 of 12). That is a promise and
  not a result.
- **Knowing is worth more than what was learned:** *told* lived 632 days more than *whole*.

## For the study

- By this spread, some 50 hives would show a difference of this size four times in five, if it is there.
- Seeds already used: 1-26 for tuning, 101-106, 201-206 and 301-312 for the pilot, 10000-11115 and 20000-20011 for the
  ancestors. The study takes others.

## To see it

```
python3 beings.py --seed 309 --ancestors data/evolve6/ancestors.json --choices --out runs/whole-309
python3 diary.py runs/whole-309
```

A hive of *whole* where studying shelters, the third lowest main number of six; add `--arm instinct` for the same hive
without learning. `data/evolve6/pilot/` holds what was measured in every run of the three rounds; rounds 1 and 2 need
the programs as they were then, and their files name the versions.
