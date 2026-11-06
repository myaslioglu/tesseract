# Survival drives: `--reserve` and `--frontier`

Two opt-in axes added after version 2, each a survival drive expressed inside
the world's rules. Both default off: with neither flag the world is
byte-identical to version 2, and seed 7 reproduces the paper's run exactly.
Neither is part of the published results; they are new things to study.

Neither has anything to do with the technical containment (the AST whitelist,
the subprocess limits, the optional Docker cage of [docker/](../docker/)). A
"frontier" here is a resource boundary *inside the simulated habitat*, not the
sandbox; crossing it only changes an in-world fertility number.

## `--reserve`: hold back energy, persist yourself

A survivor normally spends all of its energy on children and then dies. With
`--reserve` a new gene `hold` ∈ [0, 0.9] lets it keep a fraction back:

- it holds `R = round(hold · energy)`;
- if `R ≥ 5` (the cost of reproduction) it re-enters the next generation
  **unmutated — the same individual living on** — with energy `R`, and its
  children split `energy − R`;
- the persisted self is ranked and trains again like everyone else, so it still
  has to earn its place.

Survival against search: a lineage can keep a proven brain alive across a hard
era instead of gambling everything on mutated offspring. The question is whether
thrift is selected, and whether it softens the hard-era extinctions evolve-3 saw
(4 of 40 evolving populations died out at the step to three hops) — the setting
of evolutionary rescue.

Logged: `hold` per organism; `mean_hold` and `renewed` (self-renewals) per
generation.

```bash
python3 world_net.py --gens 30 --eras 3,12,15 --momentum 0.9 --arch-mu 0.3 \
  --max-layers 6 --rank score --reserve
```

It engages only when there is enough to hold: in a run where accuracy climbs to
1.00 and survivor energy reaches ~32, self-renewals begin and persist; while
accuracy and energy are low it stays dormant.

## `--frontier`: a capability-gated frontier

Organisms start "inside" a confined region of scarce ground. With `--frontier`
a new gene `push` ∈ [0, 1] is the per-generation chance an inside organism tries
to cross to the "outside", where the ground is rich. Crossing is gated by
ability and costs energy:

- inside, fertility is capped at `FR_CAP = 1.0` (scarce); outside it is
  multiplied by `FR_BONUS = 1.6` (rich);
- an inside organism that tries crosses only if it is **smart enough** —
  held-out accuracy ≥ `FR_GATE = 0.80` — and can pay the toll `FR_TOLL = 4`;
- a failed attempt still costs `FR_TRY = 1`, so `push` is not free;
- a crosser's `side` becomes 1, inherited by its children; the richer ground
  pays from its next scoring on.

The story is "everyone presses against the boundary, but only a brain that gets
smart enough finds the way through, and is rewarded with richer ground." It asks
whether `push` is selected, whether crossing really is gated by capability, and
whether the lineages that get out come to dominate. The constants are near the
top of `world_net.py`.

Logged: `push` and `side` per organism; `mean_push`, `outside` (how many are
out) and `crossed` (how many crossed this generation) per generation.

```bash
python3 world_net.py --gens 30 --eras 3,12,15 --momentum 0.9 --arch-mu 0.3 \
  --max-layers 6 --rank score --frontier
```

## Both at once

The flags are independent and compose: `--reserve --frontier` gives a world
where an organism can both hoard a reserve to persist itself and disperse to
richer ground once it is capable.

## Parity

With a flag off there is no new gene key, no extra random draw, and the logs are
byte-identical to before. Checked for seed 7 against the committed baseline, in
the plain world and in an eras world, for both `net_world.jsonl` and
`net_organisms.jsonl`.
