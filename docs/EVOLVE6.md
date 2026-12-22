# evolve-6: beings that choose

Stage 1 of [the design](superpowers/specs/2026-12-23-tesseract-beings-design.md): a hive of small beings that choose
each day what to do. This file tells the pilot. The study has no plan yet; it will be added below, before its runs.

The programs: `crafts.py` (what a being can learn), `mind.py` (needs, drives, a mind that learns, a choice and its
reason), `beings.py` (the hive, its days and storms), `diary.py` (a run as one page to read, in Turkish and English),
`docs/evolve_ancestors.py` (the instincts the beings start from), `docs/pilot_evolve6.py` (this pilot).

## What the pilot asked

Does this world reward a being that reads its own state? If a colony that does the same amounts of each work in a
blind order lives as well, there is nothing in the world to choose about, and no study of choosing means anything.

Four conditions, set before the first run:

1. *fixed*, one good rule that reads the being's state, beats the rota that does its amounts of work blindly, in at
   least 5 of 6 seeds;
2. in *whole*, no choice takes more than 60 % or less than 1 % of the days;
3. *fixed* colonies live to day 400 in at least 5 of 6 seeds, *lottery* ones not always;
4. a run takes less than ten minutes.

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
- **The mind** learns differently from the plan. The plan's learner made beings worse off than instinct alone, in every
  setting tried. Now it keeps the worth of a state apart from what a choice adds to it, moves from what it was born
  believing only as far as its days speak for it, and its judgement counts as far as it has foreseen the being's own
  days (the design: as many days as it has lived). The choice was made by the beings' own wellbeing, not by the main
  number.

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

For the study this means: asked in this world, "does a learned mind make a colony live better" would most likely
be answered "no", for a reason that lies in the world and not in minds.

## To see it

```
python3 beings.py --seed 204 --ancestors data/evolve6/ancestors.json --choices --out runs/whole-204
python3 diary.py runs/whole-204
```

This is the pilot's *whole* colony with the third lowest main number of six; add `--arm fixed` for the rule's colony on
the same seed. `data/evolve6/pilot/` holds what was measured in every run of both rounds. Round 1 needs the program as
it was before the changes; its file names the versions.
