# evolve-4: open items after the build

The implementation is merged (#22). This note keeps what the build left open, so nothing is lost before the pilot and the pre-registered plan (`docs/EVOLVE4.md`).

## 1. Decisions for the user before the pilot

These rulings were made during the build. Each one is recorded in the spec, and each can still be reversed cheaply, because no study run exists yet.

- **R7: the quantum margin is `2·(b + m)`.** The approved text read `2·b + m`, with a 40-bit fixed arm.
  - Under `2·b + m`, a cassette at the required length broke with probability between 1/16 and 1/4 in the quantum era, which breaks the design's own a-priori bound of 1/16 for m = 4.
  - The fixed arm is therefore 44 bits.
  - To reverse it: change one formula in `immune.required_bits`, three expected values, and regenerate the imm-* goldens.
- **R10: decided by the user on 2026-12-16 — a trapdoor survives mutation** (R10 had made a mutant clean). Expect that in `both` a population whose every member is trapdoored can stay breached, with every forgery accepted (a toy run: 12 of 12 trapdoored, breach rate 1 to the end). This is a possible outcome of the study, not a defect; the pilot's M4 shows whether the forger is all-powerful in the study's world.
- **R11: the pilot's M2 counts honest installs** (`installs − forgeries_accepted`). Without this, forged installs alone could pass M2.
- **M2 revised by the user after the pilot (2026-12-16).** M2 now asks only whether the channel can carry a cure: an honest install from `T_Q` on in every `both` seed but at most one. The old "honest installs in ≥80% of generations" failed in every setting because `both` collapses into a poisoned channel in about half the seeds (trapdoors survive mutation), so it partly measured the outcome. The share of `both` seeds that collapse, and when, belongs in `docs/EVOLVE4.md` as a reported outcome.
- **I3: a breach can cost nothing.** A breach takes `round(λ · max(energy, 0))`, which is 0 at low energy.
  - The model is unchanged.
  - The pilot prints, for `vertical` only, the mean energy a breach took and the share of breaches that took at least 1.
  - If that share is low, decide whether a breach on positive energy should take at least 1.

## 2. For `docs/EVOLVE4.md` (the pre-registration)

- **Breach rate per run.** It is the mean of the per-generation ratios, `breaches / attacks`, over generations `T_Q` to the end.
  - A generation after an extinction counts as 1.
  - A generation without attacks is skipped.
  - This is `breach_rate` in `docs/pilot_evolve4.py`. A pooled Σbreaches/Σattacks is not defined once extinct generations count as 1.
- **A finished run versus a killed one.** A killed run leaves the same partial log as an extinction. The report file and exit code 0 are the completion marker, so the runner and the analysis must check them.
- **Meaning of the immune fields.**
  - `inherited` is the energy after the attack rounds, so round costs are already taken out.
  - `imm_cost` is the round costs plus upkeep.
  - `imm_loss` is what breaches took; Σ `imm_loss` = `sink`.
  - Forgeries by impersonated scheme, before and after `T_Q`, come from the trapdoor ledger lines.
- **Channel costs.** Report them per arm, beside `both` against `sham`. A useless payload makes `sham` recipients pay `c_r` more often.
- **Seed 7 in the golden cases.** The imm-* golden cases and some unit tests use seed 7, a study seed number, in toy worlds. These are not study runs; say so in the plan.
- **Disk.** One 30-generation world takes about 108 MB (about 3 MB a generation), so a pilot `check` takes about 2 GB per label. Delete the `net_pop` and `net_dead` folders once the logs are read.
- **README.** It does not yet mention `--immune`, or that an immune run needs four files (`pill.py`, `world_net.py`, `immune.py`, `immune_world.py`). Add this when the study is written up.

## 3. Hardening that can wait (from the reviews)

None of these is on a path the study takes.

- **Non-finite and absurd inputs.**
  - `--immune-upkeep` at about 1e306 or more raises `OverflowError` on an install.
  - A subnormal `--attack-double` records `b = Infinity`.
  - `math.isfinite` also runs on the int flags, so an absurd int (more than 1.8e308) gives a traceback, not exit 2.
  - The fixed cassette and the forger's lure are silently capped at 64 bits (for example `--gens 70`); this should warn or refuse.
- **`immune.py` before a gatekeeper reuses it.**
  - The never-raise contract of `verify` needs more committed tests.
  - `offer_valid` compares gen and round with `==` (so `3.0` and `true` pass).
  - `seal_holds` raises on a genome without a seal.
  - The field sets are written out in both producers and validators.
  - `sign` and `verify` accept different input types.
  - A "failed" forgery verifies by chance with probability about 2^−bits.
- **`immune_world.py`.**
  - `ImmuneParams` validates only `arm`, so a runner that builds it directly bypasses the CLI's range checks.
  - `rounds` reads its budget from the `gen` argument but `generation_fields` reads `self.gen`; a `gen == self.gen` guard would make them agree.
  - `installed` names both a flag and a count.
  - `bear` and `begin` change state before a check that can refuse.
  - The forger loop is O(N²) a round.
- **Tests.**
  - Some tests fold unrelated checks into the brief's names.
  - A few subtests are vacuous: the forger in `fixed` and `peace`.
  - Since R10, the ledger and trapdoor parts of `test_the_same_seed_gives_the_same_immune_history` are constant.
  - No golden run tells R10 apart from the old rule; unit tests guard it.
  - No test runs a world through the pilot (`gain --steps 1` takes about a second).
- **`make_golden.py`** rewrites two older records (clone, exact) by 1–2 ulp on an Apple M4. Restore them by hand, or skip the write when `first_difference(new, kept) is None`.
- **`docs/pilot_evolve4.py`.**
  - The projection says "on 8 workers" whatever `--workers` was.
  - `gain` hard-codes the scheme `hash`.
  - The `seeds_of` range check builds full sets.
