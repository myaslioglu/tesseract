# evolve-4: does passing the countermeasure sideways help a population that already inherits it?

This is the plan. It, the analysis script `docs/make_evolve4.py`, the script
that starts the runs (`docs/run_evolve4.py`) and the four programs the runs
run are committed before any run of the study starts. Results will be added
below the plan, unchanged above them.

Decisions are marked by who made them: **[user]** for the author's, **[spec]**
for the design document's
([the design](superpowers/specs/2026-12-15-evolve4-immune-design.md), approved
by the user on 2026-12-15), **[pilot]** for a value the pilot fixed against a
named criterion, and **[plan]** for what this plan fixes because nothing
before it had.

## Why

Tesseract already passes knowledge on: a child inherits its parent's trained
weights and memory, and a hunt moves a whole brain. The user asked that it
pass on the *countermeasure* too when a threat appears, that the threat grow,
and that it include a quantum era. **[user]** The question of this study, in
those terms:

> Does a population that passes its defence horizontally, to organisms that
> are not its kin, on top of passing it to its children, fare differently
> against a cracker whose budget keeps growing and a quantum era, when a
> forger can poison the same channel?

No direction is assumed. The channel that spreads a cassette that just held
also carries the forger's trapdoored one, and since a trapdoor survives
mutation **[user]**, a population can end with every member trapdoored and
every forgery accepted. Help and harm are both live, which is why every test
below is two-sided.

Two further questions ride along (secondary): does a costly defence evolve at
all, and decay without attack; and is adapting in time cheaper than carrying
the final defence from the first generation.

## What was added

Everything is off unless `--immune ARM` is given; without it a run is
byte-identical to master. The design document describes it in full; the code
is `immune.py` (the cryptography and the strength model), `immune_world.py`
(keys, births, the rounds) and the hooks in `world_net.py`. In short:

- **A cassette** in each genome: a scheme (`none`, `classical`, `hash`), bits
  (0 to 64 in steps of 4) and a tag. Founders carry `classical` at 12 bits. At
  birth the bits move 4 either way with chance `--bits-mu` and the scheme
  changes with chance `--scheme-mu`. A life pays upkeep `round(c_u ×
  sig_bytes)`: a measured signature size for `hash` (16 bytes at 12 bits, 96
  at 44), a modelled `bits / 2` for `classical`.
- **A cracker** in the runner. Its budget is `b(t) = b0 + t / N` bits. After
  predation and before any life it makes R rounds; in each, every organism is
  attacked with chance `a`, and the attack breaks the cassette with
  probability `min(1, 2^(b(t) − k_eff))`. `k_eff` is the bits against a
  classical attack; against a quantum one it is half the bits for `hash` and 0
  for `classical`; it is 0 for `none` and for a trapdoored tag. From
  generation `T_Q` a share of the attacks is quantum, rising by `1/r` a
  generation. A breach moves `round(λ · max(energy, 0))` into a sink and
  slips `m_p` wrong exemplars into memory.
- **A self-check** after every attack step, in every arm: a breached organism
  finds the breach by its seal, drops the poison, goes back to the cassette it
  was born with if it holds one installed this generation, and becomes
  *competent*, open to another's cassette.
- **A channel**, in three arms. An attacked organism that was not breached (a
  *resister*) offers its cassette, signed, to one organism not its kin and
  pays `c_d`. A competent organism takes the first valid offer whose tag is
  not its own, pays `c_r` (one life's upkeep of that cassette, rounded up, at
  least 1) and installs it.
- **A forger**, where the channel is open: to each competent organism, with
  chance `f = a`, an offer in the name of a random member, declaring `hash` at
  the bits a careful defender carries now, under a tag the runner enters among
  the trapdoors. Its signature is valid only if an attack on the impersonated
  member's cassette breaks it. A trapdoored cassette is inherited, and a
  mutant of one is trapdoored too. **[user]**

## Design

### The world

Every run is

```
python3 world_net.py --gens 30 --K 12 --steps 800 --eras 30 --momentum 0.9
    --arch-mu 0.3 --max-layers 6 --rank score
    --attack-rate 0.9 --breach-loss 0.4 --bits-mu 0.5 --scheme-mu 0.2
    --quantum-ramp 15 --immune-upkeep 0.0494792
    --immune ARM --seed SEED --out runs/evolve4/ARM-sSEED
```

with one BLAS thread. Seven arms, seeds 7 to 26 (20 an arm), 140 runs.

- One hop for all thirty generations. **[user]** Two hops is a later study.
- The rest of the first line is evolve-3's world. **[spec]** `--max-layers 6`
  was kept by the user after the compute criterion (the pilot, below).
  **[user]**
- Fixed a priori and left at the code's defaults, never tuned **[spec]**:
  R = 3 rounds; `f = a`; `m_p = 2`; the margin `m = 4` (a cassette at the
  careful defender's length breaks with probability at most 1/16 per attack);
  `b0 = 8` and `N = 3`, so `b` runs from 8 to 17.67; `T_Q = 15`; `c_d = 1`;
  `c_r` by its rule.
- Fixed by the pilot **[pilot]**: `a = 0.9` and `λ = 0.4` (M1);
  `--bits-mu 0.5`, `--scheme-mu 0.2` and the ramp `r = 15` (M1, then M2 and
  M4); `c_u = 0.0494792` by rule (25% of the median gain of a life in
  `peace`).

What these values mean in the run. With `a = 0.9` an organism escapes all
three rounds of a generation with probability 0.001. With `r = 15` the quantum
share is 1/15 at generation 15 and reaches 1 at generation 29, the last. The
careful defender's length is 12 bits at generation 0, 20 at generation 14, 36
(hash) at generation 15 and 44 (hash) at generation 29. With this `c_u` the
founders' cassette costs nothing after rounding (0.30), hash at 36 bits costs
3 a life and the fixed arm's 44 bits cost 5, against a median gain of 19.

### Arms

| arm | a child starts from | channel | cassette mutates | attacked |
|---|---|---|---|---|
| `none` | the founder's cassette | off | yes | yes |
| `vertical` | its parent's current cassette | off | yes | yes |
| `horizontal` | the founder's cassette | on | yes | yes |
| `both` | its parent's current cassette | on | yes | yes |
| `sham` | its parent's current cassette | on; an offer taken is paid for and ignored | yes | yes |
| `fixed` | its parent's: `hash` at 44 bits, for every organism | off | no | yes |
| `peace` | its parent's current cassette | off | yes | no |

- **`both` against `vertical`** is the informative contrast: the two differ
  in the channel and the forger that comes with it, and in nothing else.
- **`none` and `horizontal` are sanity arms.** Without inheritance every
  child starts one mutation from the founder's 12 classical bits while the
  attacker grows; in `horizontal` a cassette taken from a neighbour lasts one
  generation. Both are expected near the floor (a breach rate near 1).
- **`sham`** pays the channel without its payload: offers cost `c_d`, an
  offer taken costs `c_r`, nothing is installed. It is not cost-identical to
  `both`: an organism that took a useless offer is breached again and pays
  again, so `sham` can pay `c_r` more often. The costs are reported side by
  side.
- **`fixed`** carries from generation 0 the cassette a careful defender needs
  at generation 29, `2·(b(29) + m)` rounded up: 44 bits (ruling R7). It can
  show whether adapting in time is cheaper than paying for the final defence
  from the start. It cannot show that adapting is safer: the arm is safe by
  construction (at most 1/16 per attack; 0.05 at the last generation) and it
  knows the horizon, which no real defender does.
- **`peace`** is the reference for the defence's cost: the same world with no
  attacker.

### Outcomes

All are read from a run's generation log (`net_world-immune-ARM.jsonl`, one
record a generation) and its organism log (`net_organisms-immune-ARM.jsonl`,
one record for every organism of every generation). A run is *extinct* if its
generation log holds no record of generation 29.

**Breach rate of a run.** For each generation t from 15 to 29: `breaches /
attacks` of its record; 1 if the log has no record of t (after an
extinction); left out if the record has `attacks == 0`. The run's breach rate
is the plain mean of what is left. This is `breach_rate` of
`docs/pilot_evolve4.py`, with `quantum_gen = 15` and `total = 30`, and the
analysis uses that function unchanged. It is a mean of per-generation ratios
and not a pooled ratio, which is undefined once extinct generations count
as 1. A run of a tested arm in which nothing is left stops the analysis; it
would be reported as a deviation.

**Mean energy of a run. [plan]** For each generation t from 0 to 29: the mean
of `energy` over the organism records of t (every organism that lived that
generation, survivor or not; `energy` is what it ended its life with, after
breach losses, channel costs, the life's gain and the cassette's upkeep); 0
if there is no record of t. The run's mean energy is the mean of the thirty.
The whole run and not the quantum era alone, because the fixed arm pays from
generation 0 and that is the cost the test asks about.

**Final mean effective strength of a run. [plan]** Over the organism records
of generation 29: the mean of `imm_bits / 2` where `imm_scheme` is `hash` and
`imm_trapdoor` is false, and 0 otherwise. These are the bits that stand
against the attacker of the last generation, whose attacks are all quantum
(the quantum share is 1 at generation 29); a classical or absent cassette
stands with none, and so does a trapdoored one (there is none in `vertical`
or `peace`, where no forger writes). An extinct run counts as 0.

### Primary test

**`both` against `vertical`, breach rate**, two-sided permutation test on the
difference in means: 100,000 random splits of the forty values, drawn from
`np.random.default_rng(0)`; p = (splits with an absolute difference at least
the observed one, less 1e-12, plus 1) / 100,001. α = 0.05. **[spec; the count
and the seed by this plan]**

What each outcome would mean. `both` significantly below `vertical`: passing
the cassette sideways, on top of inheritance, protects in this world although
a forger shares the channel. Significantly above: the channel does more harm
than good here; the descriptive results say how much of it is the poisoned
channel. Neither: not separated, which is not "no effect" (Power). One case
is named in advance: if `both` splits into seeds that keep a healthy channel
and seeds that collapse, the two may cancel in the mean. The collapse counts
below are then the result to read, and no test is made on them.

### Secondary tests

Two-sided permutation tests as above (100,000 splits, generator seeded 0 anew
for each), Holm's correction over the six **[spec; six because test 4 of the
spec has two outcomes]**:

1. `both` against `sham`, breach rate: the cassette, or the channel's costs?
2. `vertical` against `none`, breach rate: what inheritance does.
3. `horizontal` against `none`, breach rate: what the channel does alone.
4. `both` against `fixed`, breach rate.
5. `both` against `fixed`, mean energy.
6. `vertical` against `peace`, final mean effective strength: does a costly
   defence evolve under attack, and decay without it?

### Descriptive, no test

Defined here so that nothing is chosen after the data.

- **An honest install** is an install that was not forged: `installs −
  forgeries_accepted` of a generation record (ruling R11). In `sham`, where
  nothing is installed, the honest offers taken are `accepted −
  forgeries_accepted`.
- **The poisoned-channel collapse. [plan]** A run *collapses at generation g*
  if g is the first generation such that every record from g to the run's
  last has `trapdoored == pop`: after the rounds, every organism holds a
  trapdoored cassette, and it stays so to the end. A run whose last record
  has `trapdoored < pop` has not collapsed. By the rules the state cannot be
  left in `both` (a trapdoored holder never resists, so no honest offer is
  made, and every child inherits a trapdoor), but the definition does not
  lean on that. Reported for `both` and `horizontal`: how many of the 20
  seeds collapse, the generation of each, how many before `T_Q`, and whether
  the run went extinct. Beside it, for `both`, `horizontal` and `sham`: the
  last generation with an honest install (or offer taken), and the share of
  recorded generations from 15 on with at least one (the quantity the old M2
  asked for). The breach rates of the collapsed and the other seeds of `both`
  are given side by side; the split is made by an outcome, so it is a
  description and no comparison.
- **Forgeries by the impersonated member's scheme**, from the trapdoor ledger
  (`net_trapdoors-immune-ARM.jsonl`, one line a forged offer): for each
  channel arm, before `T_Q` (`gen < 15`) and from it, by
  `impersonated_scheme`: forged offers, those whose key was broken (`broke`),
  those accepted, and those accepted though not broken; and the same split
  by `impersonated_trapdoored`, whether the impersonated member's own
  cassette was trapdoored when the forgery was made (a forgery in the name of
  a trapdoored `hash` member succeeds through the trapdoor, not through a
  weakness of `hash`). **[user]**
- **Channel volumes and costs** per channel arm, over all generations and
  from 15 on: `offers`, `starved`, `forgeries`, `accepted`, `installs`,
  `forgeries_accepted`, `reverts`, `competent`. Starved offers as `starved /
  (offers + starved)`. Per organism record, in every arm: the cassette's
  upkeep `inherited + gain − energy`; the channel's costs `imm_cost` less that
  upkeep (`c_d` for each offer made, `c_r` for each offer taken); and what
  breaches took, `imm_loss`. Their means per life by arm, and `imm_costs` and
  `sink` per run.
- **What a breach took**, per attacked arm from 15 on: `Σ sink / Σ breaches`
  and `1 − Σ free_breaches / Σ breaches` (ruling I3).
- **The cassettes** by arm and generation: `mean_bits`, the share of `hash`
  in `scheme_hist`, the share trapdoored (`trapdoored / pop`); and the breach
  rate of each generation (the mean over seeds of `breaches / attacks`, an
  extinct seed counting 1, and a seed whose record has no attack left out).
- **Protected at the end. [plan]** The share of a run's organisms of
  generation 29 that hold the careful defender's cassette: `hash`, not
  trapdoored, at 44 bits or more; 0 for an extinct run. Its mean by arm, and
  the number of runs in which it is at least a half.
- **The world beside it**, by arm: extinctions and the last recorded
  generation of each; mean energy over generations 0 to 14 and 15 to 29;
  `mean_acc` and `mean_ret` averaged over generations 15 to 29; `mean_layers`
  at generations 0, 14 and 29 (the drift of depth); `pop` and `hunts` per
  generation.

### Power

The only spread of the primary outcome there is comes from `vertical` in
check-2, the arm the pilot reads: its six seeds' breach rates were 0.605,
0.785, 0.890, 0.652, 0.775 and 0.663, a standard deviation of 0.107 (computed
for this plan from the pilot's logs; no breach rate of `both` was computed).
The power is therefore stated in standard deviations. With 20 runs
an arm, values drawn from a normal distribution, the primary test detects a
difference of 0.65 standard deviations with probability about 0.5, 0.8 with
about 0.7, 0.9 with about 0.8 and 1.1 with about 0.9 (1,000 trials a
difference, permutation test with 2,000 splits; `python3
docs/make_evolve4.py --power` prints them). That is a large effect. At
`vertical`'s spread in the pilot, 0.107, the test sees a difference of about
0.10 in the breach rate four times in five; if the spread is 0.2, 0.18; if
0.3, 0.27. The
outcome is bounded by 0 and 1 and may be two-valued in `both`, which this
simulation does not model. A smaller difference will be reported as not
separated, not as absent, with the observed standard deviations and what
they make of these figures. No seeds will be added to a test after the fact.

### Confounds and their controls

| confound | control, as the code has it |
|---|---|
| transfer moves energy | a breach's loss goes to a sink no organism gains from; an offer moves no energy, and its costs (`c_d`, `c_r`) are paid in `sham` too |
| transfer moves other information | only `{scheme, bits, tag}` moves; no weights, memory or energy. `sham` runs the channel without the payload |
| unequal mutation supply | the same `--bits-mu` and `--scheme-mu` in every arm but `fixed`, which never mutates |
| unequal attack schedules | `b(t)`, `T_Q`, `r`, `a` and R are the same in every attacked arm. All immune randomness comes from a generator of its own (`[seed, 0x1AA]`), so the immune system never takes a draw from the world's stream; a seed's seven runs start from the same founders and part only through what the immune system does |
| horizontal is partly vertical | offers go to non-kin only (`kin()`); a resister with only kin around is counted as starved |
| latent poison | the self-check follows every attack step, so no poison reaches a life or a child; a breach costs energy and the exemplars the poison displaced |
| predation | untouched and blind to cassettes; a hunt moves weights and architecture and never a cassette; hunts are reported |
| extinction | kept as a run; its later generations count as breach rate 1, energy 0, strength 0 |
| a killed run looks like an extinction | a run counts only if it exited 0 and wrote its report file (Procedure) |
| floor or ceiling | pilot criterion M1: `vertical` between 0.2 and 0.8 |
| tuning toward the result | the pilot was blind to every tested difference (one look is declared below); `f`, R, the margin, `T_Q` and the cost rules were fixed before it |

## The pilot

Made on seeds 101 to 106, outside the study's, with `docs/pilot_evolve4.py`,
on the code of commit 37b4114. Three of the world's four programs have not
changed since; `immune_world.py` has gained the ledger field
`impersonated_trapdoored`, which changes nothing a run does. Its runs are in
`runs/pilot4/`, which git does not keep; this section
carries its record. The script prints the criteria M1 to M5, a diagnostic for
`vertical`, and a compute projection; it computes a breach rate for
`vertical` alone.

The criteria, pooled over the six seeds, generations 15 to 29: **M1**
`vertical`'s mean breach rate from 0.2 to 0.8, at most one seed extinct;
**M2** `both` (as revised, below): an honest install from `T_Q` on in every
seed but at most one; **M3** `both`: under 25% of offers starved; **M4**
`both`: 5% to 95% of forged offers accepted; **M5** `fixed`: alive at the last
generation in every seed. Compute criterion: at most 4 h projected for the
140 runs, or `--max-layers 4` in every arm; if still over, the user is asked.

What was run, in order:

1. **gain** (`peace`, no upkeep, steps 800, max-layers 6). Median gain of a
   life 19, over 2049 lives; `c_u` at 25% = 0.0494792. Runs took 795 to
   1136 s (mean 940 s, six at a time): 4.57 h for the 140 on 8 workers, over
   4 h. Mean layers drift from 2 to between 2 and 5 by generation 29: nothing
   rewards depth at one hop.
2. **gain at max-layers 4**, as the compute criterion says. Median gain 20
   (`c_u` 0.0520833); 920 s a run, 4.47 h: still over. **The user was asked
   and chose (2026-12-16) to return to `--max-layers 6`**, evolve-3's world,
   and to accept the time. Lowering the cap bought nothing: the slowness is
   concurrency (11.5 s a generation alone, about 31 s with six at a time),
   not depth. So `c_u` is the max-layers-6 value, 0.0494792.
3. **check-1** (steps 800; `a` 0.3, `λ` 0.2, bits-mu 0.2, scheme-mu 0.05,
   ramp 0, the code's defaults). M1 FAIL (breach rate 1.000, 0 of 6
   extinct); M2 FAIL (0 honest installs); M3 nothing to count; M4 FAIL (100%
   of forged offers accepted); M5 PASS (6 of 6). Diagnostic: a breach took
   1.81 on average and 98.5% took at least 1, so ruling I3 needs no change.
   Compute: 1228 s a world with 8 at a time, 5.97 h. Reading: with a cliff
   every cassette falls at `T_Q`; founders are classical at 12 bits, hash
   needs about 36, and with bits-mu 0.2 nothing gets there.
4. **Explorations at `--steps 100`** (the design allows them; every value is
   confirmed at 800). M5 is not judged at low steps. An empty cell is a value
   the notes do not hold.

   | | ramp | bits-mu | scheme-mu | a | λ | M1 | M2 (old: % of generations) | M3 | M4 | M5 |
   |---|---|---|---|---|---|---|---|---|---|---|
   | E1 | 10 | 0.5 | 0.1 | 0.3 | 0.2 | 0.919 | 15.6% | 0% | 90.8% | 5/6 |
   | E2 | 10 | 0.5 | 0.1 | 0.5 | 0.3 | 0.873 | 60.0% | 0% | 70.9% | 5/6 |
   | E3 | 15 | 0.5 | 0.1 | 0.3 | 0.2 | 0.857 | 25.6% | 0% | 84.3% | 5/6 |
   | E4 | 15 | 0.5 | 0.2 | 0.5 | 0.3 | 0.785 pass | 46.7% | pass | 81.7% | 5/6 |
   | E5 | 15 | 0.8 | 0.2 | 0.5 | 0.3 | 0.812 | 26.7% | pass | 90.2% | 5/6 |
   | E6 | 15 | 0.8 | 0.2 | 0.7 | 0.4 | 0.776 pass | 63.3% | pass | 66.7% | 5/6 |
   | E7 | 15 | 0.5 | 0.3 | 0.7 | 0.4 | 0.855 | 58.9% | | 69.5% | |
   | E8 | 15 | 0.5 | 0.2 | 0.9 | 0.4 | 0.748 pass | 45.6% | 0.2% | 62.5% | |
   | E9 | 15 | 0.5 | 0.3 | 0.9 | 0.5 | 0.841 | 42.2% | | 59.6% | |

   Trends: stronger selection (`a`, `λ`), a longer ramp and more mutation
   lower M1 and raise M2; bits-mu 0.8 is worse than 0.5; a higher scheme-mu
   hurts M1. The old M2 (an honest install in 80% of the generations) was the
   binding criterion and no setting met it.
5. **One look beyond the criteria, declared.** To find out why M2 failed, the
   honest installs and the `trapdoored` count of E6's `both` runs were read
   generation by generation; no breach count was read. Two seeds kept a
   healthy channel; three collapsed into a poisoned one (the trapdoor spread
   to the whole population, then no honest install for the last five or six
   generations); one was extinct before `T_Q` at steps 100. This is a
   deviation from the design's "its script prints only the criteria". It
   read mechanism counts of an arm of the primary test, at steps 100, and it
   is why the collapse is defined and reported above.
6. **The M2 revision. [user]** With a trapdoor that survives mutation,
   collapse is part of `both`'s outcome. The old M2 then partly measured that
   outcome, and tuning to pass it would have tuned toward the primary
   contrast. On 2026-12-16 the user revised M2 to ask only whether the
   channel *can* carry a cure (PR #25). Whether it goes on carrying one is
   reported as an outcome, and nothing was tuned for it.
7. **check-2**, the confirmation of E8 at steps 800: ramp 15, bits-mu 0.5,
   scheme-mu 0.2, `a` 0.9, `λ` 0.4, `c_u` 0.0494792. M1 PASS 0.728 (0 of 6
   extinct); M2 (revised) PASS, 6 of 6 seeds with an honest install from
   `T_Q`, 278 honest installs; M3 PASS 0.0%; M4 PASS 65.6%; M5 PASS 6 of 6,
   so `c_u` stays at 25%. Under the old M2 the same run printed FAIL at
   65.6% of generations: the revision came between the run and its judging.
   Diagnostic: a breach took 2.27 on average and 94.0% took at least 1.
   Compute: 1251 s a world with 8 at a time, about 6.1 h for the 140,
   accepted by the user.

What the pilot did not see: it never computed a breach rate of `both` or
`fixed`, and no difference between arms. The pilot's logs of `both` and
`fixed` hold their breaches, as every log does; the notes record no reading
of them beyond the criteria and the look of step 5. E4, E6 and E8 all passed
M1 at steps 100; E8 was the one confirmed because of the three it had the
lowest M1, the most room under the band's ceiling of 0.8, with M4 inside its
band. The old M2 failed in all three and did not decide. M1's value in check-2, 0.728, is near the upper
end of its band, so arms that do worse than `vertical` have little room above
it.

Also seen before this plan:

- Tiny runs for the tests: the golden cases `tests/golden/imm-*` and some
  unit tests use seed 7, a study seed number, in toy worlds (a few
  generations, a few SGD steps a life). They are not runs of the study's
  world and carry no information about it.
- A toy run of `both` after the user's ruling on R10, noted in
  [the open items](superpowers/notes/2026-12-16-evolve4-open-items.md): 12 of
  12 trapdoored and a breach rate of 1 to the end. It showed that a collapse
  is possible and is why the user was asked.
- The builder check's two scratch runs of three generations, made at the
  design stage, before the immune system existed: the plain world with
  evolve-3's settings at one hop, for timing (8 to 12 s a generation) and for
  what the world is like (most brains score 24 points in generation 0 and 28
  after, so under `--rank score` ties fall to energy). Their seed was not
  recorded. They had no immune system and are not runs of the study's world.
- Not run at the study's settings before this plan: `none`, `horizontal` and
  `sham` at all, and any seed from 7 to 26 in any arm.

## Decisions and deviations recorded so far

- **R7.** The careful defender's quantum length is `2·(b + m)`, not the
  approved text's `2·b + m`, which broke its own bound of 1/16. The fixed arm
  is 44 bits, not 40.
- **R8.** `--attack-rounds` runs from 3 to 16: an organism key has 16 leaves
  and signs one offer a round. The study uses 3.
- **R10, reversed. [user]** The build had made a mutant of a trapdoored
  cassette clean. The user reversed it on 2026-12-16: a trapdoor survives
  mutation, as a backdoor survives a new release, knowing that `both` can
  then collapse.
- **R11.** M2 counts honest installs, `installs − forgeries_accepted`;
  forged uptake is M4's.
- **Logging (final review).** `forged_installed`, `imm_loss`, `free_breaches`
  and the ledger's fields were added before the pilot, so that this plan's
  analysis needs no change to the programs after it is committed. One more
  ledger field, `impersonated_trapdoored`, was added after the pilot and
  before this plan was committed, at the user's choice **[user]**; it records
  a fact the pilot's checks never read and changes nothing a run does.
- **I3.** A breach takes `round(λ · max(energy, 0))`, which can be 0. The
  model was left as it is; the pilot's diagnostic found 94.0% of breaches
  taking at least 1.
- **M2, revised after the pilot. [user]** The pilot, step 6.
- **`--max-layers 6` and about 6 h. [user]** The pilot, step 2. The design's
  compute criterion (4 h) is not met and the user accepted it.
- **The look at E6. [plan]** The pilot, step 5.
- **This plan's own choices [plan]:** the definitions of mean energy, final
  mean effective strength, collapse and "protected at the end"; 100,000
  splits and generator seed 0; Holm over six; which files are kept and how a
  run is counted as complete.

Anything this plan does not cover will be decided after the data and
reported as a deviation, with the reason.

## Procedure

`python3 docs/run_evolve4.py --backup` makes the 140 runs, modelled on
`docs/run_ranking.py`:

- **It refuses to start** unless `pill.py`, `world_net.py`, `immune.py`,
  `immune_world.py`, `docs/EVOLVE4.md`, `docs/make_evolve4.py` and itself are
  in git and unchanged (`git status --porcelain` empty for them, `git
  ls-files --error-unmatch` passing). Every run's config file records the
  commit and the four programs' hashes.
- **Eight runs at a time** (`EVOLVE4_WORKERS` sets another number; a run does
  not depend on how many others are going), queued by seed so that the seven
  arms advance together. Each run has one thread: `OMP_NUM_THREADS`,
  `OPENBLAS_NUM_THREADS`, `MKL_NUM_THREADS` and `VECLIB_MAXIMUM_THREADS` are
  set to 1. About 49 core-hours and 6.1 hours by the pilot's timing.
- **The machine must not sleep.** On macOS the script starts `caffeinate -i
  -w` on its own process id. Each time it starts it notes the commit, the
  number of workers, the processor (`platform`, and `sysctl -n
  machdep.cpu.brand_string` on macOS), Python and numpy, in
  `runs/evolve4/status.jsonl`.
- **A run is complete** when it exits 0 and its report file
  (`net_report-immune-ARM.md`) exists, with exactly one each of its config,
  organism log, trapdoor ledger and generation log. The world writes the
  report last, also after an extinction, so a killed run has none. A killed
  run is not an extinction and is never kept.
- **Kept, unopened.** A complete run's five files are copied to
  `data/evolve4/` as `ARM-sSEED.config.json`, `.organisms.jsonl`,
  `.trapdoors.jsonl`, `.report.md` and `.jsonl`, each through a `.part` file
  and a rename, the generation log last: a run whose generation log is there
  is a run kept whole. Its `net_pop` and `net_dead` folders (about 108 MB a
  run) are then deleted; the logs stay in the run folder.
- **Errors.** Only exit statuses and the existence of files are read, and
  noted in the status file. A run that is not complete is made again from
  scratch with the same seed, three attempts in all. A run that fails three
  times stops the study: runs already under way finish and nothing new
  starts, the batch ends without its `batch.done` mark, nothing is
  analysed, and what is done is reported as a deviation.
- **Backup.** With `--backup` each kept run is committed at once, logs only,
  the message marked `[skip ci]`; commits are pushed when fifteen minutes
  have passed since the last push, when the script starts and when it ends.
  At the end one more commit takes whatever in `data/evolve4/` no commit
  holds yet. `batch.done` is then also withheld when every run is kept but
  the last push failed, or when `data/evolve4/` still holds files that are
  not committed.
- **Starting again.** A run whose generation log is in `data/evolve4/` is
  skipped; the others start from scratch with the same seed.
- **Guards while it runs.**
  - Before every launch it checks again that the seven files are committed
    and unchanged, and that the branch is the one it started on. Its own
    backup commits move HEAD, so it accepts a later HEAD only if everything
    changed since the start lies under `data/evolve4/`; anything else stops
    the batch, and nothing new starts.
  - One runner works at a time: a lock file in `runs/evolve4/`, and a
    refusal to start while world processes of an earlier batch are alive. A
    lock left by a runner whose process is no longer alive is stale: it is
    noted and cleared.
  - Git commands run without a terminal prompt and with a timeout. A push is
    made outside the runner's internal lock, and a failed or timed-out push
    is retried at the next fifteen-minute mark.
  - With `--backup`, at the end, files kept but not committed get one sweep
    commit, and `batch.done` is withheld while any remain.
  - It prints one line when the batch starts, one per kept run, one per git
    failure, one for whatever stops the batch and one at the end, and never
    a result.

The analysis script runs once, after all 140 runs are kept. Before that, two
checks that read no result: every kept file is compared, byte for byte, with
the file in its run folder (`python3 docs/run_evolve4.py --verify`, which
reads no record's content and prints only which files match); and the script
is tried from its first line to
its figure with `--try DIR` on made-up records written for the purpose. No
log of the pilot's `both` or `fixed` runs is used for that.

## The analysis script

`~/.venvs/tesseract-analysis/bin/python docs/make_evolve4.py` reads
`data/evolve4/` and prints the following, in this order. That interpreter is
the analysis's: Python 3.15.2, numpy 2.5.4, matplotlib 3.11.2 (Homebrew's
`python3` has no matplotlib). Constants: G = 30, T_Q = 15, seeds 7 to 26, the
seven arms, 100,000 splits. It imports numpy, and matplotlib only for the
figure, but before it reads anything, so that without matplotlib it stops
before any result is computed. `--power` prints the power figures and exits;
it needs no matplotlib. `--try DIR` runs the same code on whatever runs DIR
holds, skips the checks of output 0, and prints first that nothing below is
a result. It refuses the study's data folder, `data/evolve4/`, by identity
whatever its spelling, and a DIR whose figure would be the study's,
`docs/img/evolve4.png`; it writes its figure to `DIR/evolve4.png`; and with
arms missing, Holm's correction runs over the tests that can be made.

Functions, each as defined under Outcomes and Descriptive:

- `breach_rate(gens, 15, 30)`: the pilot script's function, copied
  unchanged; a test compares the two on the same records.
- `mean_energy(orgs)`, `final_strength(orgs)`, `protected(orgs)`,
  `extinct(gens)`, `collapse(gens)` (a generation or None).
- `perm_two_sided(x, y, reps=100_000, seed=0)`: `rng =
  np.random.default_rng(seed)`; `obs = |mean(x) − mean(y)|`; for each of
  `reps` permutations of the pooled values, a hit when the absolute
  difference of the means of the first `len(x)` and the rest is at least
  `obs − 1e-12`; returns `(hits + 1) / (reps + 1)`. As in
  `docs/make_ranking.py`.
- Holm: the p-values sorted upward, the i-th (from 0) times `6 − i`, capped
  at 1, each no smaller than the one before.

Outputs:

0. **Checks**, before anything is computed; any failure stops the script.
   All 140 runs have their five files. Each config has its arm, its seed and
   the settings of Design: the world's line (gens 30, K 12, steps 800, eras
   [30], momentum 0.9, arch_mu 0.3, max_layers 6, rank score) and the
   defaults it leaves as they are (control None, questions 128,
   founder_layers 2, kin 2, foreign 0.1, net false); in `immune`:
   attack_rate 0.9, rounds 3, b0 8, double_every 3, quantum_gen 15,
   quantum_ramp 15, forge_rate 0.9, breach_loss 0.4, breach_poison 2, upkeep
   0.0494792, offer_cost 1, bits_mu 0.5, scheme_mu 0.2. Each was made with
   committed code, and names the same four programs as every other. A
   generation log is not empty; its records run from generation 0 to its
   last, each once and in order, without gaps or repeats; and one that ends
   before generation 29 ends with `born == 0`. No organism record or ledger
   line belongs to a generation without a generation record. In every
   generation the organism records number its `pop` and add up to the
   generation's: `attacked` to `attacks`, `breached` to `breaches`,
   `imm_loss` to `sink`, `imm_cost` to `imm_costs`, and outside `sham`
   `forged_installed` to `forgeries_accepted`; the ledger's lines of a
   generation number its `forgeries`, and those accepted its
   `forgeries_accepted`. Arms without a channel have no offer, install or
   forgery and an empty ledger, and no channel cost in any organism record;
   `peace` has no attack; every organism of `fixed` holds `hash` at 44 bits.
1. Runs per arm, and extinct runs with the last recorded generation of each.
2. Every run: arm, seed, breach rate, mean energy, final mean effective
   strength, protected share, collapse generation, extinct or not.
3. By arm: mean, standard deviation (n − 1), least and greatest of the breach
   rate (none for `peace`), of mean energy and of final strength.
4. **PRIMARY**: the two means, their difference, p to five places; beside
   it, descriptively, the difference in units of the pooled standard
   deviation and a 95% percentile bootstrap interval of the difference
   (10,000 resamples within each arm, `default_rng(0)`).
5. **SECONDARY**: for each of the six, the two means, p and Holm's p.
6. By arm and generation: breach rate, `mean_bits`, share of `hash`, share
   trapdoored, `pop`, each a mean over seeds with a record (the breach rate
   over all 20, an extinct seed counting 1, and a seed whose record of that
   generation has no attack left out of that generation's mean).
7. Forgeries from the ledger, by channel arm, before and from `T_Q`, in a
   table of impersonated scheme by `impersonated_trapdoored`: for each cell,
   forged offers, keys broken, accepted, and accepted though not broken.
8. Collapse, for `both` and `horizontal`: seeds collapsed of 20, each one's
   generation, how many before `T_Q`; for the three channel arms the last
   generation with an honest install or offer taken and the share of
   generations from 15 on with one; the breach rates of `both`'s collapsed
   and other seeds.
9. Channel volumes, starved share, and costs per life (upkeep, channel,
   breach loss) by arm; `imm_costs` and `sink` per run by arm.
10. What a breach took, by attacked arm.
11. Protected at the end: mean share by arm, runs at a half or more.
12. The world beside it: mean energy in the two halves, `mean_acc`,
    `mean_ret`, `mean_layers` at generations 0, 14 and 29, hunts.
13. The figure `docs/img/evolve4.png`: the breach rate by generation, as in
    output 6 (mean over seeds, an extinct seed counting 1, a seed without an
    attack in that generation left out; `T_Q` marked), drawn for the six arms
    attacked, with `peace` in the legend as "peace: no attacker"; and below
    it the share of the population trapdoored in the channel arms.

`--power`: with `rng = np.random.default_rng(0)`, for each difference d in
0.5, 0.65, 0.8, 0.9, 1.0, 1.1: 1,000 trials, each drawing 20 values from
N(0, 1), then 20 from N(d, 1), then 2,000 permutations from the same
generator; the share of trials with p ≤ 0.05.

## Limits known in advance

- One hop, where the brain is close to a constant: the study is about the
  immune question and says little about learning.
- Strength is modelled at toy sizes and the cracker is a formula, not a
  search. The signatures are real but protect no one inside a simulation
  whose runner holds every key.
- Detection is rule-based and certain, in every arm. The study shows what a
  population does given detection, not that self-monitoring helps.
- `f = a` is fixed and can decide the sign of the primary contrast. One
  forger intensity is run; another could give another answer.
- `a`, `λ`, the mutation rates and the ramp were tuned on six pilot seeds to
  put `vertical` in the middle of the scale. The results hold for these
  values.
- Twenty seeds an arm see large effects only (Power).
- `sham` is not cost-identical to `both`; `fixed` knows the horizon.
- A seed fixes a run on one kind of processor. The machine is noted; if it
  changes while the study runs, that is reported with the runs made on each.
- The plan, the scripts and the code are to be reviewed before the runs; if
  they are not, the Results say so.

## Results

To be added after the runs. Everything above this heading is the plan as it
was committed before the first run, unchanged.
