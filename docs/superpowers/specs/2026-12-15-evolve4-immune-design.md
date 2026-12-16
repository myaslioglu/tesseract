# evolve-4: an immune system that transfers its countermeasure

Design document, 2026-12-15. Branch `evolve-4`, built on master (f4bda1e).
Status: approved by the user on 2026-12-15, after one revision that followed
an independent builder check. Built on branch `evolve-4-immune`, where
rulings R7, R8, R10 and R11 revised it in place (each is marked where it
applies). Not yet run: no pilot or study run exists.

Every decision below is marked by who made it: **[user]**, **[our call]** (made
by the designers, open to the user's veto), or **[builder]** (left open on
purpose).

## 1. Intent

The user's request, in their terms: Tesseract should secure itself by becoming
more self-aware; it should take post-quantum measures against password and
cipher cracking; it should mutate and adapt; since it can already transfer
knowledge (a child inherits its parent's trained weights and memory, and a hunt
moves a whole brain), it should transfer the *countermeasure*
too when a threat appears; and later this structure should serve as a
gatekeeper.

- **[user]** This is research: evolve-4, the paper's next step, not a security
  product.
- **[user]** Primary question: countermeasure transfer. Does a population that
  passes a defence horizontally (to neighbours) fare differently from one that
  passes it only vertically (to children), or not at all, under attack waves?
- **[user]** Approach A, the "signed plasmid" (section 4), plus a growing
  attacker whose budget rises every generation, so that any fixed key length
  eventually falls.

### Goals

1. Answer the primary question with a pre-registered study of 140 runs.
2. Secondary: does a costly defence evolve at all; does adapting beat a fixed
   best defence.
3. An `immune.py` that the later gatekeeper and `spore.py` can reuse unchanged.

### Non-goals

- The gatekeeper itself (the next step). **[our call]**
- Real cryptographic security. Strength is modelled at toy sizes. **[our call]**
- A learned, neural self-model (approach C). **[user, by choosing A]**
- An attacker that evolves its own strains (approach B). **[user, by choosing A]**
- A two-hop world. **[user]** evolve-4 runs at one hop; two hops is a
  separate, later study on the tension between knowledge and defence. It needs
  a new flag: `eras_of` refuses a zero-length era, so today the first era is
  always one hop.

### Anti-goals: failures even if they "work"

- Anything that lets an organism resist, delay, detect or respond to the
  operator, the world runner, deletion or the kill switch.
- Any transferred item that is executed or evaluated as code.
- Any organism access to the network, to files outside its population
  directory, or to key material.
- A defence aimed at anything but simulated attackers inside the run.

The README promises "Not malware". Code that replicates, mutates and protects
itself is a worm recipe unless these hold; a design that breaks one is rejected.

## 2. Constraints

- With the new flags off, every run is byte-identical to master. The golden
  tests allow a log to gain a field but not to lose a record
  (`tests/test_golden.py`); even so, add no field, config key or genome key
  when the flags are off. **[our call]**
- All immune randomness comes from a second generator, built only when the
  flag is on (e.g. `np.random.default_rng([seed, 0x1AA])`). The main stream
  (`world_net.py:512`) sees the same draws in every arm. **[our call]**
- Python 3.10+, NumPy only, no new dependencies. `spore.py` stays stdlib-only.
- `immune.py` imports neither NumPy nor `world_net`; `hashlib`, `json`,
  `struct` and the like only. Random bytes are passed in by the caller.
  **[our call]**
- Compute: about 2 h for 140 runs on the M4 with 8 workers. The builder check
  measured 8–12 s per generation in the study's world over two 3-generation
  scratch runs; the pilot confirms it over full 30-generation runs (5.5).
- Master no longer has the docker cage, `--reserve` or `--frontier` (#13–#15,
  removed by a deliberate force-push on 2026-11-06; they live on
  `experiments/survival`). evolve-4 does not depend on them. **[our call]**

## 3. Approaches considered

| | what is transferred | strength | weakness |
|---|---|---|---|
| **A. Signed plasmid** | the defence itself: a cassette {scheme, bits} | crypto strength and the quantum era sit in the model's centre; few parameters; shortest path to a gatekeeper | self-awareness is a rule, not learned |
| **B. CRISPR spacers / alarm** | threat fingerprints; attacker strains mutate | closest to immunology and to a threat-intel gatekeeper | a second evolving system, many parameters; post-quantum only at the edge; a fixed-best control becomes a strawman |
| **C. Neural immunity** | detector weights or labelled poison | self-awareness is learned | competes with the task for capacity; brain transfer already exists; noisy at 20 seeds; more compute |

**[user]** chose A, extended with a growing attacker. B remains a candidate
for evolve-5; C is postponed.

## 4. Design: A with a growing attacker

### 4.1 Genome

One new key, present only when `--immune` is given:

```
"immune": {
  "scheme": "none" | "classical" | "hash",
  "bits":   k,            # 0..64 in steps of 4
  "tag":    16 hex chars, # identity of this cassette design; new on mutation
  "pub":    organism public key,
  "cert":   birth certificate from the notary,
  "seal":   SHA-256 of the canonical state, signed
}
```

`scheme`, `bits` and `tag` are the **cassette**: the only thing ever
transferred. No private key and no signature state is in the genome
(section 4.6). **[our call]**

Founders carry `classical` at `bits = b0 + m` (12 with the values of 5.5): a
population adapted to the present. **[our call]**

At birth the cassette mutates on the immune stream: `bits` changes by −4, 0 or
+4; with a small probability `scheme` changes. Step and rates are the same in
every arm. **[our call; rates from the pilot]**

### 4.2 Self-awareness, operationally

The seal covers weights, architecture, memory and cassette. The runner reseals
after every legitimate change: birth, a hunt (`world_net.py:581`), an install,
and a life (`live()`).

Every round has three steps, in this order: attack, self-check, offers
(4.3–4.5). In the self-check each organism recomputes its seal. A mismatch
means "I was tampered with". It then:

1. drops the poisoned memory exemplars, keeps the rest, and is resealed;
2. if it holds a cassette installed horizontally this generation, reverts to
   the cassette it was born with;
3. becomes **competent**: open to a cassette until it installs one. A later
   breach makes it competent again.

**[our call] No latent infection.** Because the check follows every attack
step, round `R`'s included, no poison reaches `live()` or a child in any
immune arm. A breach costs `λ` energy and the exemplars the poison displaced,
nothing more. The first draft checked at the start of a round, which let the
last round's poison through and sealed it in: an accident of round order, not
a design. A latent-infection variant would need its own arm to mean anything
and is left out.

**What the paper may claim.** The check is rule-based and, in this simulation,
certain to detect; every immune arm has it and none lacks it. So the study
shows what a population does *given* detection (uptake under threat). It does
not show that self-monitoring improves survival, and it is not learned
self-awareness. The check only reports to the organism's own rules; it never
blocks, hides from or reacts to the runner or operator. **[our call]**

### 4.3 The cracker

A function in the world runner, not an organism. It runs after predation and
before `live()`, in `R = 3` rounds per generation. **[our call, fixed]**

Rounds are needed because an organism lives one generation: with one wave, a
cassette received after it would protect nothing. With three, an organism
breached in round 1 can be protected in rounds 2 and 3.

**Budget.** `B(t) = 2^b(t)`, `b(t) = b0 + t / N`: the budget doubles every `N`
generations. **[user: growth; our call: form and values]** Fixed a priori:
`b0 = 8`, `N = 3`, so `b` runs from 8 to 17.7 over 30 generations.

**Break probability** for one attack on a cassette of `k` bits:

```
p = min(1, 2^(b(t) − k_eff))

classical era:  k_eff = k      for classical and hash
quantum era:    k_eff = k / 2  for hash        (Grover: 2^(k/2) work)
                k_eff = 0      for classical   (Shor: falls outright)
any era:        k_eff = 0      for none, and for a trapdoored tag (4.5)
```

So a cassette holds with margin `m` when `k ≥ b(t) + m` before the quantum
era and, hash-based only, `k ≥ 2·(b(t) + m)` after it: Grover halves the margin
as well as the bits, so the margin is doubled with them. Either way a cassette
at the required length breaks with probability at most `2^−m` per attack. The
required length grows by 1/N bit per generation before and 2/N after.
**[our call]** (Revised during implementation, ruling R7. The first version read
`2·b(t) + m`, which put the quantum-era break probability between 1/16 and 1/4
and broke the bound that 5.5 fixes for `m = 4`.)

The formula is closed-form; no real search runs. A unit test brute-forces a
truncated hash at 8–16 bits to check the formula against a real attack.
**[our call]**

**Each round** every organism is attacked with probability `a`. A breach:

- removes a fraction `λ` of its energy into a sink (no organism gains it);
- inserts `m_p = 2` wrong-labelled exemplars into its memory without
  resealing, evicting the oldest if the memory is full. So every breach leaves
  a detectable trace, even on an empty memory (all of generation 0).
  **[our call]**

An unbreached, attacked organism is a **resister** of that round.

**Quantum era.** Begins at generation `T_Q`, pre-set, the same in every arm.
`--quantum-ramp r` lets the share of quantum attacks rise linearly over `r`
generations; `r = 0` is a cliff. The pilot chooses, because a cliff may breach
every arm for several generations and leave nothing to compare. **[our call]**

### 4.4 Transfer

In each round's offer step, in arms with the channel open:

1. Each resister picks one **non-kin** organism (`kin()`,
   `world_net.py:274`) at random from the immune stream. **[our call: non-kin
   only, so horizontal is cleanly not vertical]**
2. It sends `{cassette, donor id, recipient id, gen, round}`, signed with its
   own key, with its birth certificate.
3. The recipient verifies the chain (4.6). If it is competent and the offer's
   `tag` differs from its own, it installs the cassette: at most one per
   round, the first valid offer in an order drawn from the immune stream,
   honest and forged offers mixed.

**[our call] Evidence, not declared strength.** The first draft installed a
cassette that "declares more strength". That needed the organism to know the
era, and a child born with a high-declaring trapdoor could never install an
honest one. Now the rule is: mine just failed, the donor's just held.

Nothing but the cassette moves: no weights, no memory, no energy. The donor
pays `c_d` energy per offer, the recipient `c_r` per install (4.7). If a
resister has no non-kin to offer to, the event is logged as **starved**.

### 4.5 The forger

Also a runner function; active only where the channel is open. In each
round's offer step, each competent organism receives a forged offer with
probability `f = a`: one adversary, two attacks at the same intensity. `f` can
decide the sign of the primary contrast, so it is fixed here and never tuned.
**[our call]**

- The offer declares `hash` at exactly what a careful defender wants now:
  `b(t) + m` bits before `T_Q`, `2·(b(t) + m)` from `T_Q` on, rounded up to the
  4-bit step. Its holder pays that upkeep. **[our call]**
- Its `tag` is entered in the runner's trapdoor ledger (a file outside the
  population directory; organisms cannot read it). A trapdoored cassette has
  `k_eff = 0`.
- The forger impersonates a random member `M`. The forgery succeeds with the
  break probability of `M`'s cassette, from 4.3. On success the runner signs
  with `M`'s key (a break is modelled as the attacker holding the key); on
  failure it sends an invalid signature. The recipient runs the same real
  verification either way.

This is where the post-quantum signature matters. After `T_Q`, any member
still on a classical cassette can be impersonated at will, so the channel that
spreads the cure also spreads the trapdoor. Horizontal transfer is two-edged;
its victory is not built in. **[our call]**

A trapdoored cassette is inherited like any other. Honest donors never spread
it, because its holder cannot resist an attack; a holder that is attacked is
breached, becomes competent and can replace it. In `sham` every payload,
forged ones included, is ignored.

**[user]** A trapdoor survives mutation, as a backdoor survives a new
release: a cassette inherited unchanged keeps its tag and its trapdoor, and a
mutant's new tag is entered among the trapdoors too. (Ruling R10 had made a
mutant clean, as a new design; the user reversed it on 2026-12-16, knowing
that in `both` a population whose every member is trapdoored can then stay
breached, with every forgery accepted: a poisoned-channel collapse is a
possible outcome, not a defect. The ledger keeps forgeries only; a trapdoor's
descent shows in `imm_trapdoor`.)

### 4.6 Trust chain and keys

```
operator root key  →  notary key (one per generation)  →  organism key (one per birth)
```

- **Root**: a many-time hash-based key (Merkle tree over Winternitz one-time
  keys, full SHA-256). It stays outside the population directory, signs
  notary keys only, and is the root of trust. The kill switch and deletion
  need no signature and can never be refused. **[our call]**
- **Notary**: held by the runner, signs a certificate for each birth:
  `{id, gen, pub, cassette}`. Its leaf counter lives only in the runner.
- **Organism key**: generated fresh at every birth and at every install, at
  the cassette's own strength (hash truncated to `bits`, at least 8),
  few-time (one leaf per round). The private key lives in the runner's memory
  for that generation and is then discarded. It is never written and never
  copied. **[our call]**

Every organism signature is a real hash-based signature, whatever the
cassette's `scheme`. No classical scheme is implemented (the standard library
has none). The label `classical` or `none` changes only the modelled break
probability (4.3) and the cost (4.7). **[our call]**

This removes the one-time-key reuse risk: `write_child` copies the genome, but
no key state is in it.

Said plainly: inside the simulation these signatures protect no one, because
the runner can do anything. Their value is an honest cost model (real
signature sizes) and code that can be lifted out as a gatekeeper. **[our call]**

### 4.7 Costs

- **Upkeep** per life: `c_u × sig_bytes(scheme, bits)`. For `hash`,
  `sig_bytes` is measured from the real implementation (roughly `bits²`). For
  `classical` it is a modelled figure, `bits / 2` (linear), not a measurement.
  `none` costs 0. Charged where upkeep is charged (`world_net.py:599`), never
  at birth.
- **`c_u` by rule**: the `fixed` arm's cassette (44 bits, 5.1) costs 25% of
  the median gain of a life in the pilot's `peace` runs. If `fixed` then dies
  out in any pilot seed, step to 20, 15, 10% and take the first that holds.
- **`c_d` = 1**, the smallest cost that survives rounding. **`c_r`** = one
  life's upkeep of the installed cassette, rounded up, at least 1.
- Self-check: free; every immune arm has it.

All costs are whole energy units after rounding; a cost below 0.5 vanishes.
None of them is chosen by looking at an outcome. **[our call]**

### 4.8 Work factor / memory-hard KDF: out of scope

**[our call]** "Şifre kırma" also means password cracking, where the defence
is a work factor. In this model a work factor `w` only adds `log2 w` to
`k_eff` at a different cost curve: a second gene doing the same job, which
blurs the primary comparison. The formula keeps the slot (`w = 1`); a
`work` gene is a natural evolve-5 addition, with the gatekeeper.

### 4.9 Flags

| flag | meaning |
|---|---|
| `--immune ARM` | `none`, `vertical`, `horizontal`, `both`, `sham`, `fixed`, `peace`; absent = master |
| `--attack-rate a`, `--attack-rounds R` (3; it runs from 3 to 16: fewer is refused, and more would spend the 16 leaves of an organism key, which signs one offer a round; ruling R8) | cracker |
| `--attack-b0 b0`, `--attack-double N` | budget and its doubling time |
| `--quantum-gen T_Q`, `--quantum-ramp r` | the quantum era |
| `--forge-rate f` | forger |
| `--breach-loss λ`, `--breach-poison m_p` | what a breach does |
| `--immune-upkeep c_u`, `--immune-offer c_d` | costs; `c_r` is set by rule (4.7), so it has no flag |
| `--bits-mu`, `--scheme-mu` | the cassette's mutation rates (4.1), which the pilot tunes |

Names are **[our call]**; the builder may adjust them but must keep one
switch per arm and reject parameter flags given without `--immune`.

### 4.10 Logging (only with `--immune`)

Per organism: `imm_scheme`, `imm_bits`, `imm_tag`, `imm_trapdoor`,
`attacked`, `breached`, `detected`, `offered`, `received`, `installed`,
`forged_in`, `forged_installed`, `imm_cost`, `imm_loss`. `forged_installed`
counts the forged cassettes it installed (0 in `sham`, where nothing is
installed); `imm_loss` is the energy its breaches took.

Per generation: `b`, `quantum_share`, `attacks`, `breaches`,
`free_breaches`, `detected`, `offers`, `starved`, `competent`, `accepted`,
`installs`, `reverts`, `forgeries`, `forgeries_accepted`, `sink`,
`imm_costs`, `mean_bits`, `scheme_hist`, `trapdoored`. `free_breaches`
counts the breaches that took no energy. Σ `imm_loss` = `sink`, and outside
`sham` Σ `forged_installed` = `forgeries_accepted`.

The trapdoor ledger, outside the population directory, holds one JSON line
for each forged offer, written once its delivery is settled: `gen`, `round`,
`tag`, `recipient`, `impersonated`, `impersonated_scheme`,
`impersonated_bits` (the impersonated member's cassette at that moment),
`impersonated_trapdoored` (whether that cassette's tag was a trapdoor at that
moment: a forgery in the name of a trapdoored member succeeds through the
trapdoor, whatever its scheme), `broke` (the forger broke that member's key,
so the signature is valid) and `accepted` (installed, or paid for in `sham`).
5.3's "forgeries accepted before and after `T_Q` by scheme" is read from it.

(Added in building: `imm_trapdoor`, `detected`, `accepted` and `imm_costs` by
the plan; `forged_installed`, `imm_loss`, `free_breaches` and the ledger's
fields by the final review, so that 5.3's analysis and a breach's cost can be
read without changing the code after pre-registration. `impersonated_trapdoored`
was added after the pilot and before `docs/EVOLVE4.md` was committed, at the
user's choice **[user]**; it takes no draw from the immune stream and changes
nothing a run does, and the golden records, which do not hold the ledger, are
unchanged.)

The config file records every immune parameter; `code_version()` also records
`immune.py`.

## 5. Study skeleton

The formal plan is its own file, `docs/EVOLVE4.md`, written and committed
after the pilot and before the first study run, as `RANKING_STUDY.md` was.

### 5.1 Arms: 7 × 20 seeds (7 to 26) = 140 runs

| arm | child inherits cassette | channel | cassette mutates | attacks |
|---|---|---|---|---|
| `none` | no (born with the founder's) | off | yes | on |
| `vertical` | yes | off | yes | on |
| `horizontal` | no | on | yes | on |
| `both` | yes | on | yes | on |
| `sham` | yes | on, payload ignored, costs paid | yes | on |
| `fixed` | yes | off | no | on |
| `peace` | yes | off | yes | off |

**The world.**

- **[user]** One hop for the whole run. Two hops is a later study (non-goals).
- **[our call]** The hop task with evolve-3's settings, not the paper's
  original task: `--eras 30 --steps 800 --momentum 0.9 --arch-mu 0.3
  --max-layers 6 --rank score`, 30 generations, K = 12, no `--net`. The
  follow-up then differs in one thing only, the depth, and this is the world
  the builder check timed. `--rank score` is evolve-3's rule; the ranking
  study did not separate the alternatives (p = 0.50).
- **What this world is like** (builder check): most brains score 24 points in
  generation 0 and 28 after. Under `--rank score` the ties fall to energy, so
  habitat, immune costs, `λ` and the retention point decide survival. The
  study is sensitive to the immune question, and the brain is close to a
  constant; the paper must say so.
- **[our call]** One risk: with `--arch-mu 0.3` and nothing rewarding depth,
  layers may drift up and slow late generations. These settings change only by
  the compute criterion of 5.5, for every arm, never by an outcome.

**The fixed arm.** **[our call]** Every organism is born hash-based with the
bits that resist the *last* generation's quantum attacker,
`k = 2·(b(G−1) + m)`, rounded up: 44 bits. It never changes. The cost rule of
4.7 exists so that this arm can afford itself; if it starved, it would score
as fully breached and secondary test 4 would mean nothing. This is the strongest fixed competitor,
the analogue of evolve-3's brain born with the right depth. A cassette sized
only for `T_Q` would fall by construction as `B` grows and prove nothing. What
the arm can show: whether adapting just in time is cheaper than paying for the
final defence from the start. What it cannot show: that adaptation is *safer*;
the fixed arm is safe by design (at most 1/16 per attack; 0.05 at the last
generation), and it knows the horizon, which no real
defender does.

**A warning about `none` and `horizontal`.** Without inheritance a defence
cannot accumulate across generations, and the attacker grows. Both arms are
expected near the floor. They are sanity arms; the informative contrast is
`both` against `vertical`.

### 5.2 Primary test

**Outcome per run**: the breach rate from generation `T_Q` to the end,
successful breaches divided by attacks. Generations after an extinction count
as breach rate 1.

**Test**: `both` against `vertical`, two-sided permutation test on the
difference in means, α = 0.05. Two-sided because the forger makes harm from
the channel a live possibility.

**[our call] Why continuous, not binary.** A one-sided Fisher test at 20
against 20 needs roughly 20% against 65% to reach 80% power, and the
threshold of a binary outcome would be one more free parameter. With a
continuous outcome, 20 runs per arm detect a standardized difference of about
0.9 at 80% power. That is still a large effect; a smaller one will be reported
as not separated, not as absent. A binary "protected at the end" count is
reported descriptively.

### 5.3 Secondary tests, Holm-corrected together

1. `both` against `sham`: is it the cassette, or the channel's costs?
2. `vertical` against `none`; 3. `horizontal` against `none`.
4. `both` against `fixed`, on breach rate and on mean energy.
5. `vertical` against `peace`, on final mean effective strength: does a costly
   defence evolve, and does it decay without attack?

Descriptive: forgeries accepted before and after `T_Q` by scheme; starved
offers; accuracy; extinctions.

### 5.4 Confounds and their controls

| confound | control |
|---|---|
| transfer moves energy | breach losses go to a sink; a transfer carries none |
| transfer moves other information | cassette only; `sham` pays the channel without the payload |
| unequal mutation supply | same cassette mutation in every arm but `fixed` |
| unequal attack schedules | `b(t)`, `T_Q`, rates fixed; immune stream separate from the main one |
| predation | untouched and blind to cassettes; hunts logged as a covariate |
| extinction | kept as a run, scored as fully breached; a run that errors is rerun with the same seed |
| floor or ceiling | pilot criterion M1 (5.5) |
| tuning toward the result | the pilot is blind to every contrast; `f`, `R` and the costs are fixed by rule (5.5) |

### 5.5 Pilot

Six seeds outside 7–26 (101–106), in the study's world. Low `--steps` may be
used to explore, but every value is confirmed at full steps.

**[our call] The pilot is blind.** It never computes or looks at
`both − vertical` or any other tested difference. Its script prints only the
criteria below; the breach rate of no arm but `vertical` is computed. Beside
them it prints, for `vertical` alone, what a breach cost (the mean energy a
breach took, and the share of breaches that took at least 1): a diagnostic,
not a criterion. Its report names the rule or criterion that fixed each
value.

**Fixed a priori, not touched by the pilot:** `R = 3`, `f = a`, `m_p = 2`,
margin `m = 4` (break probability at most 1/16 per attack), `b0 = 8`, `N = 3`,
`T_Q = 15`, `c_d = 1`, the rules for `c_r` and `c_u`.

**Tuned, each against a named criterion:** `a` and `λ` (M1); the cassette's
mutation rates and the ramp `r` (M1, then M2 and M4).

**Mechanism criteria**, pooled over the six seeds, generations `T_Q` to end:

- **M1** `vertical`: mean breach rate between 0.2 and 0.8; at most one seed
  extinct.
- **M2** `both`: in every seed but at most one, an honest install, one that
  was not forged (`installs − forgeries_accepted`), in some generation from
  `T_Q` on: the channel can carry a cure. (Ruling R11: forged uptake is M4's
  business. **[user]** Revised after the pilot, 2026-12-16. It had asked for
  an honest install in 80% or more of the generations. With a trapdoor that
  survives mutation, `both` can collapse into a poisoned channel, and in the
  pilot three of six seeds did, so that version partly measured `both`'s
  outcome, and tuning for it would have tuned toward the primary contrast.
  Whether the channel goes on carrying cures is now reported as an outcome,
  not tuned for. The pilot prints the honest-install count beside it.)
- **M3** `both`: starved offers below 25% of offers. If it fails, the non-kin
  rule is reported as unworkable and the user decides; it is not quietly
  dropped.
- **M4** `both`: between 5% and 95% of forged offers are accepted: the forger
  is live and not all-powerful.
- **M5** `fixed`: alive at the last generation in every seed (after the
  step-down of 4.7).

**Compute criterion.** If full 30-generation pilot runs project more than 4 h
for the 140, lower `--max-layers` to 4 in every arm and time again; if still
over, the user is asked.

If no setting meets M1–M5, the design is revised and the user is told; the
study does not start. No study seed is run before `docs/EVOLVE4.md` is
committed.

## 6. Constraints in the code (`world_net.py`)

- **L512** one generator feeds everything; any extra draw shifts every later
  one. Hence the separate stream.
- **L79** `SEED`, the config and the logs gain nothing with the flag off.
- **L291** `write_child` copies lists but shares dicts by reference, and
  `mutate` (L232) edits in place: without a deep copy of `immune`, one
  child's mutation leaks into its siblings (`arch` escapes this at L235).
- **L557–585** predation replaces the hunter's weights and architecture
  (L581–582): reseal afterwards or the self-check raises a false alarm.
  Predation does not move `immune`; keep it so.
- **L558–601** the attack block goes after predation and before `live()`;
  energy losses go into `energy[f]`, which the rows read at L601.
- **L269, L393, L424–425** memory holds 32 exemplars, leaks 8% at birth, gains
  8 per life and is at most half of a training batch. With the check after
  every attack step no poison reaches L393; what a breach costs the memory is
  the exemplars it evicted, and with fewer than 4 left the retention point is
  0 (L413). Reseal after each life and each mutation.
- **L54, L616, L641** the energy floor is 5 and a child may be born with 2:
  charge upkeep from the life's gain (L599), never at birth.
- **L607** 3 to 12 survivors: shares are coarse, so the outcome is a rate over
  many attacks, not a share of organisms.
- **L552** there is no space and no "neighbour"; section 4.4 defines one.
- **L71** single-brain controls are never hunted; `--immune` with `--control`
  is refused.
- **L350** `code_version()` lists two files; add `immune.py`.
- **`spore.py:362`** one `_G` line holds the genome; the spore is not changed
  in evolve-4, but `immune.py` must be importable by it.

## 7. Left to the builder

- The Winternitz parameter, tree heights, encoding of keys and certificates.
- Whether the notary is one tree per generation or one for the run.
- Canonical serialisation for the seal.
- The exact flag names and help texts; the report columns.
- Test plan: golden runs unchanged; unit tests for sign/verify, forged and
  replayed messages rejected, seal detects every tampered field, the sibling
  leak of L291 absent, no private key in any written file, the brute-force
  check of 4.3; new golden records for each immune arm.
- The runner script for 140 runs, after `tests/` and the ranking study's.
