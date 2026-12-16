# evolve-4 Immune System Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a flag-gated immune system to the neural world, consisting of:
- signed defence cassettes;
- a cracker whose budget grows, and a quantum era;
- a self-check;
- horizontal transfer, with a forger working the same channel;
- golden records and a blind pilot script.

None of it may change a run made with the flags off.

**Architecture:** The code is split across three files.
- `immune.py` (standard library only) holds what an organism carries and checks: hash-based signatures, the strength model, the seal, certificates and offers.
- `immune_world.py` (NumPy) holds what the world does to organisms: keys and notaries, births per arm, attack rounds, the self-check, the channel and the forger. All of its randomness comes from a second generator.
- `world_net.py` imports `immune_world` only when `--immune` is given and calls it from a few hooks. Nothing else in `world_net.py` changes.

**Tech Stack:** Python 3.10+, NumPy, stdlib `hashlib`, `hmac` and `json`; `unittest`.

**Spec:** `docs/superpowers/specs/2026-12-15-evolve4-immune-design.md`. Read it first; this plan argues from it.

## Global Constraints

- With the new flags off, every run is byte-identical to master. The golden tests allow a log to gain a field but not to lose a record. Even so, add no field, config key or genome key when the flags are off.
- All immune randomness comes from a second generator, built only when the flag is on: `np.random.default_rng([seed, 0x1AA])`. The main stream (`world_net.py:512`) sees the same draws in every arm.
- Python 3.10+, NumPy only, no new dependencies. `spore.py` stays stdlib-only and is not changed.
- `immune.py` imports neither NumPy nor `world_net`; it uses `hashlib`, `hmac`, `json` and `math` only. Random bytes are passed in by the caller.
- No private key and no signature state may appear in any genome or written file. Keys live in the runner's memory for one generation.
- Anti-goals (spec §1). Nothing may let an organism:
  - resist, delay, detect or respond to the operator, the runner, deletion or the kill switch;
  - receive a transferred item that is executed or evaluated as code;
  - reach the network, files outside its population directory, or key material.
- Flag defaults are the values fixed a priori (spec §5.5): `R = 3`, `f = a`, `m_p = 2`, `m = 4`, `b0 = 8`, `N = 3`, `T_Q = 15`, `c_d = 1`.
- Tests use `unittest`, with names written as sentences in the style of `tests/test_world_net.py`. Run one file with `python3 -m unittest discover -s tests -p "test_immune.py" -v` and the whole suite with `python3 -m unittest discover -s tests -v`.
- Commit messages follow the repository's style ("world_net: --reserve, a survival instinct") and carry no AI-attribution or co-author lines.

## Decisions this plan makes where the spec leaves room

1. **The seal is an HMAC-SHA256 under a per-run sealing key held by the runner**, not a notary signature.
   - Seals are made about five times as often as certificates: at birth, after a hunt, an install, a revert, a detection and a life. Signing them would multiply the notary's leaves.
   - The same runner both seals and checks, so a symmetric seal is the standard tool, and it changes nothing in the model.
2. **There is no `--immune-install` flag.** `c_r` follows its rule (spec §4.7), so it cannot be tuned.
3. **Two flags the spec implies but does not name:** `--bits-mu` and `--scheme-mu`, the cassette's mutation rates, which the pilot tunes.
4. **An `accepted` counter** counts valid offers taken up. In `sham` these are paid for but change nothing, so `installs` stays 0 there.
5. **Organism records also carry `imm_trapdoor`**, taken from the runner's ledger. Organisms never see it.
6. **`offer_valid` does not compare the offered cassette with the donor's certified one.** The forger's power is a broken donor key (spec §4.5), so a donor's key can vouch for any cassette.
7. **The attacker's copy of a key.** When the forger succeeds, it signs with `MerkleKey.copy()`, an independent copy of the broken key. Its forgeries therefore never use up the honest owner's leaves.

## Review Focus

1. **A population that dies out under attack.** The run ends with exit 0 and writes its report; the pilot counts the missing generations as breach rate 1. (Task 7, Task 9)
2. **Every possible recipient is kin**, as in all of generation 0 under `--kin 2`. The offers are logged as starved, nobody pays, and nothing fails. (Task 6)
3. **The busiest generation**: brood 3 everywhere, breaches, installs and reverts in every round. The notary never runs out of leaves. (Task 4)
4. **Energy at or below zero when an organism is breached or charged.** A breach takes `λ · max(energy, 0)`; costs may push energy below zero; the energy floor decides reproduction as before. (Task 5)
5. **A quantum era after the last generation, or a ramp longer than the run.** The world runs; the pilot reports an empty window instead of dividing by zero. (Task 7, Task 9)

---

### Task 1: Hash-based signatures (`immune.py`)

**Files:**
- Create: `immune.py`
- Test: `tests/test_immune.py`

**Interfaces:**
- Produces:
  - `W = 16` and `MIN_KEY_BITS = 8`.
  - `digest_bits(data: bytes, bits: int) -> int`: the top `bits` bits of SHA-256(`data`).
  - `class KeyExhausted(Exception)`.
  - `class MerkleKey(seed: bytes, bits: int, height: int)`:
    - `seed` is at least 32 bytes: bytes 0–15 are the public seed, the rest the secret seed;
    - `bits` is between 8 and 256;
    - attributes: `bits`, `height`, `leaves` (= `2**height`), `used`, and `public: bytes`;
    - `sign(message: bytes) -> bytes` uses the next leaf and raises `KeyExhausted` after `leaves` signatures;
    - `copy() -> MerkleKey` returns an independent copy with its counter at 0: what an attacker who broke the key holds.
  - `verify(public: bytes, message: bytes, signature: bytes, bits: int, height: int) -> bool`. It returns False on any malformed input and never raises.
  - `signature_length(bits: int, height: int) -> int`.

The construction is pinned here because signature sizes feed the cost model:
- **Hashing.** Every hash is `digest_bits(domain + pub_seed + parts, bits)`. Every integer inside a hash input is encoded as 4 bytes, big-endian.
- **WOTS, w = 16.** The message digest is `digest_bits(b"m" + pub_seed + leaf + message, bits)`. It is split into `l1 = ceil(bits/4)` base-16 digits, followed by the checksum Σ(15 − d) in `l2 = floor(log2(15·l1)/4) + 1` base-16 digits.
  - chain start: `b"s" + secret_seed + leaf + i`;
  - chain step: `b"c" + pub_seed + leaf + i + step + value`.
- **Leaf and tree.** A leaf is `b"l" + pub_seed + leaf + all chain ends`; a tree node is `b"n" + pub_seed + level + index + left + right`.
- **Public key.** `pub_seed` (16 bytes) followed by the root in `ceil(bits/8)` bytes.
- **Signature.** The leaf index in 2 bytes, then the `l1 + l2` chain values and the `height` path nodes, bit-packed at `bits` bits each and padded to a whole byte. So `signature_length(bits, height) = 2 + ceil((l1 + l2 + height) * bits / 8)`.

- [ ] **Step 1: Write the failing tests** in `tests/test_immune.py`. Use the import pattern of `tests/test_world_net.py` (`sys.path.insert(0, str(REPO))`):

```python
class Signatures(unittest.TestCase):
    def test_a_signature_verifies_at_every_strength(self):
        for bits in (8, 12, 40, 64, 256):
            key = immune.MerkleKey(bytes(range(32)), bits, 2)
            self.assertTrue(immune.verify(key.public, b"offer", key.sign(b"offer"), bits, 2))

    def test_a_changed_message_signature_or_key_is_refused(self):
        key, other = immune.MerkleKey(bytes(32), 40, 2), immune.MerkleKey(bytes(range(32)), 40, 2)
        sig = key.sign(b"offer")
        bad = sig[:-1] + bytes([sig[-1] ^ 1])
        for args in ((key.public, b"offeR", sig), (key.public, b"offer", bad), (other.public, b"offer", sig),
                     (key.public, b"offer", sig[:5]), (b"", b"offer", sig)):
            self.assertFalse(immune.verify(*args, 40, 2))
        self.assertFalse(immune.verify(key.public, b"offer", sig, 44, 2))

    def test_a_key_signs_each_leaf_once_then_refuses(self):
        key = immune.MerkleKey(bytes(32), 12, 2)
        self.assertEqual(len({key.sign(b"x%d" % i)[:2] for i in range(4)}), 4)
        with self.assertRaises(immune.KeyExhausted):
            key.sign(b"x4")

    def test_an_attackers_copy_signs_without_using_the_owners_leaves(self):
        key = immune.MerkleKey(bytes(32), 12, 1)
        key.sign(b"a"); stolen = key.copy()
        self.assertTrue(immune.verify(key.public, b"b", stolen.sign(b"b"), 12, 1))
        key.sign(b"c")                                  # the owner's second leaf is still there

    def test_the_same_seed_makes_the_same_key(self):
        self.assertEqual(immune.MerkleKey(bytes(32), 40, 2).public, immune.MerkleKey(bytes(32), 40, 2).public)
        self.assertNotEqual(immune.MerkleKey(bytes(32), 40, 2).public, immune.MerkleKey(bytes(range(32)), 40, 2).public)

    def test_signature_length_is_the_length_of_a_real_signature(self):
        for bits in range(8, 68, 4):
            for height in (2, 4):
                self.assertEqual(len(immune.MerkleKey(bytes(32), bits, height).sign(b"m")),
                                 immune.signature_length(bits, height))

    def test_longer_keys_cost_more_and_more(self):
        L = lambda b: immune.signature_length(b, 4)
        self.assertTrue(all(L(b + 4) > L(b) for b in range(8, 64, 4)))
        self.assertGreater(L(64) - L(60), L(12) - L(8))
        self.assertEqual((L(8), L(12), L(40), L(64)), (10, 16, 82, 178))

    def test_neither_public_key_nor_signature_carries_the_secret_seed(self):
        seed = bytes(range(100, 132))
        key = immune.MerkleKey(seed, 64, 2)
        for blob in (key.public, key.sign(b"m")):
            self.assertNotIn(seed[16:24], blob)

    def test_immune_imports_only_the_standard_library(self):
        code = "import sys; sys.modules['numpy'] = None; sys.path.insert(0, %r); import immune" % str(REPO)
        done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
```

- [ ] **Step 2: Run them to see them fail.** Run `python3 -m unittest discover -s tests -p "test_immune.py" -v`. Expected: an error, `No module named 'immune'`.
- [ ] **Step 3: Implement the interfaces above in `immune.py`.** Add a module docstring in the repository's voice: what the file is, that it is stdlib-only so `spore.py` and a later gatekeeper can import it, and the sentence "inside the simulation these signatures protect no one; they price the defence honestly".
- [ ] **Step 4: Run the tests again.** Expected: 9 tests, OK.
- [ ] **Step 5: Commit** `immune.py` and `tests/test_immune.py` with the message "immune: hash-based signatures (Winternitz leaves under a Merkle root), stdlib only".

### Task 2: The strength model (`immune.py`)

**Files:**
- Modify: `immune.py`
- Test: `tests/test_immune.py`

**Interfaces:**
- Consumes: `digest_bits`, `signature_length` and `MIN_KEY_BITS` from Task 1.
- Produces:
  - Constants: `STEP = 4`, `MAX_BITS = 64`, `MARGIN = 4`, `ORG_HEIGHT = 4`, `SCHEMES = ("none", "classical", "hash")`.
  - `budget_bits(gen: int, b0: float, double_every: float) -> float`: `b0 + gen / double_every`.
  - `quantum_share(gen: int, quantum_gen: int, ramp: int) -> float`:
    - 0 before `quantum_gen`;
    - with `ramp == 0`, 1 from `quantum_gen` on;
    - otherwise `min(1, (gen − quantum_gen + 1) / ramp)`.
  - `effective_bits(scheme: str, bits: int, quantum: bool, trapdoored: bool = False) -> float`, following the spec §4.3 table.
  - `break_probability(budget: float, k_eff: float) -> float`: `min(1.0, 2 ** (budget − k_eff))`.
  - `required_bits(budget: float, quantum: bool, margin: int = MARGIN) -> int`: `budget + margin`, or `2·(budget + margin)` in the quantum era (ruling R7: Grover halves the margin too, so the break probability at the required bits is at most `2^-margin` in both eras), rounded up to a multiple of `STEP` and capped at `MAX_BITS`.
  - `sig_bytes(scheme: str, bits: int) -> int`:
    - `"none"` → 0;
    - `"classical"` → `bits // 2`, a modelled figure;
    - `"hash"` → `signature_length(max(bits, MIN_KEY_BITS), ORG_HEIGHT)`, a measured figure.
  - `cassette(scheme: str, bits: int, tag: str) -> dict` returns `{"scheme", "bits", "tag"}`. It raises `ValueError` unless:
    - `scheme` is in `SCHEMES`;
    - `0 <= bits <= 64` and `bits % 4 == 0`;
    - `tag` is 16 lowercase hex characters.

- [ ] **Step 1: Write the failing tests:**

```python
class Model(unittest.TestCase):
    def test_the_budget_doubles_every_n_generations(self):
        self.assertEqual([immune.budget_bits(g, 8, 3) for g in (0, 3, 6)], [8.0, 9.0, 10.0])
        self.assertAlmostEqual(immune.budget_bits(29, 8, 3), 17.6667, places=4)

    def test_the_quantum_era_is_a_cliff_or_a_ramp(self):
        self.assertEqual([immune.quantum_share(g, 15, 0) for g in (14, 15, 29)], [0.0, 1.0, 1.0])
        self.assertEqual([round(immune.quantum_share(g, 15, 3), 4) for g in (14, 15, 16, 17, 20)],
                         [0.0, 0.3333, 0.6667, 1.0, 1.0])

    def test_effective_bits_by_era_and_scheme(self):
        e = immune.effective_bits
        self.assertEqual([e("hash", 40, False), e("hash", 40, True), e("classical", 12, False),
                          e("classical", 40, True), e("none", 64, False), e("hash", 40, False, True)],
                         [40, 20, 12, 0, 0, 0])

    def test_break_probability_is_two_to_the_shortfall(self):
        self.assertEqual([immune.break_probability(8, 12), immune.break_probability(8, 8),
                          immune.break_probability(8, 0)], [0.0625, 1.0, 1.0])

    def test_required_bits_round_up_to_the_step(self):
        self.assertEqual([immune.required_bits(8, False), immune.required_bits(9, False),
                          immune.required_bits(immune.budget_bits(29, 8, 3), True),
                          immune.required_bits(40, True)], [12, 16, 44, 64])

    def test_upkeep_bytes_by_scheme(self):
        self.assertEqual([immune.sig_bytes("none", 40), immune.sig_bytes("classical", 12),
                          immune.sig_bytes("hash", 40), immune.sig_bytes("hash", 0)], [0, 6, 82, 10])

    def test_a_brute_force_attack_matches_the_formula(self):
        rng = random.Random(7)
        for k in (12, 16):
            tries = 2 ** (k - 4)
            reached = {immune.digest_bits(i.to_bytes(4, "big"), k) for i in range(tries)}
            hits = sum(rng.getrandbits(k) in reached for _ in range(400))
            self.assertTrue(10 <= hits <= 39, (k, hits))     # 400 targets, p = 0.0606, three sd either side
        self.assertLess(abs(immune.break_probability(8, 12) - (1 - (1 - 2 ** -12) ** 256)), 0.005)

    def test_a_cassette_is_checked(self):
        self.assertEqual(immune.cassette("hash", 40, "0" * 16), {"scheme": "hash", "bits": 40, "tag": "0" * 16})
        for bad in (("rsa", 40, "0" * 16), ("hash", 42, "0" * 16), ("hash", 68, "0" * 16), ("hash", 40, "xyz")):
            with self.assertRaises(ValueError):
                immune.cassette(*bad)
```

- [ ] **Step 2: Run them to see them fail.** Run `python3 -m unittest discover -s tests -p "test_immune.py" -v`. Expected: the 8 new tests fail with `AttributeError`.
- [ ] **Step 3: Implement the interfaces above in `immune.py`.**
- [ ] **Step 4: Run the tests again.** Expected: 17 tests, OK.
- [ ] **Step 5: Commit** with the message "immune: the strength model — a budget that doubles, a quantum era, two to the shortfall".

### Task 3: Seal, certificates and offers (`immune.py`)

**Files:**
- Modify: `immune.py`
- Test: `tests/test_immune.py`

**Interfaces:**
- Consumes: `MerkleKey`, `verify`, `cassette` and `MIN_KEY_BITS` from Tasks 1 and 2.
- Produces:
  - `canonical(obj) -> bytes`: `json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()`.
  - `state_digest(genome: dict) -> bytes`: the SHA-256 of `canonical` over `{"weights", "arch", "memory", "cassette"}`, where `cassette` holds the `scheme`, `bits` and `tag` of `genome["immune"]`. Energy, id and lineage are not covered.
  - `seal(genome: dict, key: bytes) -> str`: the hex HMAC-SHA256 of `state_digest(genome)`.
  - `seal_holds(genome: dict, key: bytes) -> bool`: compares with `hmac.compare_digest`.
  - `notary_certificate(root: MerkleKey, gen: int, public: bytes, height: int) -> dict` returns `{"gen", "pub" (hex), "height", "sig" (hex)}`.
  - `register_notary(registry: dict, cert: dict, root_public: bytes, root_height: int) -> bool`. On success it sets `registry[gen] = (public, height)`.
  - `birth_certificate(notary: MerkleKey, notary_gen: int, org_id: str, public: bytes, cas: dict) -> dict` returns `{"id", "gen", "pub", "cassette", "sig"}`.
  - `make_offer(key: MerkleKey, cert: dict, cas: dict, recipient: str, gen: int, rnd: int) -> dict` returns `{"cassette", "donor", "recipient", "gen", "round", "cert", "sig"}`. It signs `canonical` of everything but `cert` and `sig`.
  - `offer_valid(offer: dict, registry: dict, recipient: str, gen: int, rnd: int) -> bool`. It never raises. It checks that:
    - recipient, generation and round match;
    - the certificate's notary is registered and its signature verifies (256 bits, the registered height);
    - `donor == cert["id"]`;
    - the offer's signature verifies under `cert["pub"]` at `max(cert["cassette"]["bits"], MIN_KEY_BITS)` bits and height `ORG_HEIGHT`;
    - the offered cassette passes `cassette()`.

  `offer_valid` does **not** compare `offer["cassette"]` with `cert["cassette"]` (decision 6).

- [ ] **Step 1: Write the failing tests.** Fixture: a genome with `weights`, `arch`, two `memory` exemplars and an `immune` record. The root key is `MerkleKey(bytes(32), 256, 1)`; the notary is `MerkleKey(bytes(range(32)), 256, 2)`. Tests:
  - `test_the_seal_holds_on_an_untouched_genome`
  - `test_the_seal_breaks_when_any_sealed_part_changes`: subTests for weights, arch `lr`, a memory exemplar appended, a memory label changed, and the cassette's scheme, bits and tag. Each asserts `seal_holds(...) is False`.
  - `test_the_seal_ignores_what_it_does_not_cover`: changing energy, lineage or id leaves it holding.
  - `test_a_seal_under_another_key_does_not_hold`
  - `test_an_honest_offer_is_valid`
  - `test_a_replayed_offer_is_refused`: another recipient, round or generation each gives False.
  - `test_an_offer_signed_by_another_key_is_refused`
  - `test_a_certificate_from_an_unregistered_notary_is_refused`
  - `test_a_notary_certificate_not_signed_by_the_root_is_not_registered`
  - `test_a_donors_key_can_vouch_for_any_cassette`: an offer whose cassette differs from `cert["cassette"]`, signed with the donor's key, is valid (decision 6).
  - `test_a_malformed_cassette_in_an_offer_is_refused`: a broken offer returns False and does not raise.
- [ ] **Step 2: Run them to see them fail** with `AttributeError`.
- [ ] **Step 3: Implement the interfaces above in `immune.py`.**
- [ ] **Step 4: Run the tests again.** Expected: 28 tests, OK.
- [ ] **Step 5: Commit** with the message "immune: the seal, birth certificates under a root-certified notary, signed offers".

### Task 4: The immune world: keys, founders and births (`immune_world.py`)

**Files:**
- Create: `immune_world.py`
- Test: `tests/test_immune_world.py`

**Interfaces:**
- Consumes: everything that Tasks 1–3 export.
- Produces:
  - `ARMS = ("none", "vertical", "horizontal", "both", "sham", "fixed", "peace")`.
  - `INHERITS = {"vertical", "both", "sham", "fixed", "peace"}`.
  - `CHANNEL = {"horizontal", "both", "sham"}`.
  - `ATTACKED = set(ARMS) - {"peace"}`.
  - `MEMORY_CAP = 32`.
  - `root_height(gens: int) -> int`: `max(1, gens.bit_length())`.
  - `notary_height(K: int, rounds: int) -> int`: `ceil(log2((1 + 2*rounds) * max(10, 3*max(3, K)))) + 1`. A generation's certificates are at most one per birth plus two per round per organism; the `+ 1` is one level of headroom.
  - `@dataclass(frozen=True) class ImmuneParams`, with these fields and defaults: `arm: str`, `attack_rate=0.3`, `rounds=3`, `b0=8.0`, `double_every=3.0`, `quantum_gen=15`, `quantum_ramp=0`, `forge_rate: float | None = None` (None means equal to `attack_rate`), `breach_loss=0.2`, `breach_poison=2`, `upkeep=0.05`, `offer_cost=1`, `bits_mu=0.2`, `scheme_mu=0.05`, `gens=30`, `K=12`.
  - `class ImmuneWorld(params: ImmuneParams, seed: int, vocab: int, kin: Callable[[dict, dict], bool], ledger: Path)`:
    - Construction:
      - `rng = np.random.default_rng([seed, 0x1AA])`;
      - `sealing_key = rng.bytes(32)`;
      - `root = MerkleKey(rng.bytes(32), 256, root_height(gens))`;
      - `founder` = classical at `required_bits(budget_bits(0, ...), False)` (12 with the defaults);
      - `fixed_cassette` = hash at `required_bits(budget_bits(gens − 1, ...), True)` (44 with the defaults);
      - both tags come from `rng.bytes(8).hex()`;
      - `trapdoors: set[str]`.
    - `begin(gen: int) -> None`:
      - if generation `gen` has no notary yet, makes `MerkleKey(rng.bytes(32), 256, notary_height(K, rounds))` and registers its root-signed certificate;
      - always resets the per-generation tallies.
    - `found(genome: dict) -> dict`: gives the root founder its `immune` record: the `founder` cassette, or `fixed_cassette` in `fixed`.
    - `bear(parent: dict, child: dict, gen: int) -> dict`:
      - the cassette comes from the parent's current cassette in `INHERITS` arms, and from `founder` otherwise;
      - it then mutates, except in `fixed`. Draw `u = rng.random(2)`:
        - if `u[0] < bits_mu`, bits change by `rng.choice([-4, 4])`, clipped to [0, 64];
        - if `u[1] < scheme_mu`, the scheme becomes `rng.choice(<the other two>)`;
        - any change draws a new tag;
      - a trapdoored source passes its trapdoor to the mutated tag: add the tag to `trapdoors` and append `{"gen", "tag", "from"}` to the ledger;
        - Ruling R10 (final review) made a mutant clean; the user reversed it on 2026-12-16, so the trapdoor follows its cassette through mutation again. Since the final-review fixes the ledger keeps forgeries only, so the mutant's tag is entered among the `trapdoors` and nothing is written to the ledger;
      - the child gets a fresh key, `MerkleKey(rng.bytes(32), max(bits, 8), ORG_HEIGHT)`, kept in `keys[child["id"]]`, a birth certificate from notary `gen`, and a seal;
      - it sets a **new** dict, `child["immune"] = {scheme, bits, tag, pub (hex), cert, seal}`, and never mutates `parent["immune"]`.
    - `reseal(genome: dict) -> None`: renews the seal and remembers the memory as sealed (used in Task 5).
    - `upkeep(genome: dict) -> int`: `round(upkeep * sig_bytes(scheme, bits))`, added to the tallies.
    - `config() -> dict`: every parameter, with `forge_rate` resolved, plus `founder`, `fixed_cassette`, `root_public` (hex), `notary_height`, `org_height` and `"seal": "hmac-sha256"`.

- [ ] **Step 1: Write the failing tests.** Fixture:

```python
def world(arm="both", **kw):
    params = immune_world.ImmuneParams(arm=arm, gens=kw.pop("gens", 30), K=kw.pop("K", 6), **kw)
    w = immune_world.ImmuneWorld(params, seed=1, vocab=12, kin=lambda a, b: False,
                                 ledger=Path(tempfile.mkdtemp()) / "trapdoors.jsonl")
    w.begin(0)
    return w

def genome(i):
    return {"id": "000-%04x" % i, "gen": 0, "weights": "QUJD", "arch": {"d": 32, "mlp": 2, "layers": 2, "lr": 0.05},
            "memory": [], "lineage": ["n000-root", "000-%04x" % i], "energy": 12}

def shallow_child(parent, i):          # what write_child does: lists copied, dicts shared
    child = {k: (v if not isinstance(v, list) else list(v)) for k, v in parent.items()}
    child.update(id="001-%04x" % i)
    return child
```

  Tests (assertions in brief):
  - `test_founders_carry_a_twelve_bit_classical_cassette`, and in `fixed` a 44-bit hash cassette.
  - `test_a_child_inherits_its_parents_current_cassette_where_the_arm_inherits`: in `vertical`, `both`, `sham` and `peace`, with `bits_mu=scheme_mu=0`, the child's cassette equals the parent's current cassette after the test changes it and reseals.
  - `test_a_child_starts_from_the_founders_cassette_in_none_and_horizontal`.
  - `test_a_mutation_moves_bits_by_four_and_draws_a_new_tag`: with `bits_mu=1`, `abs(child bits − parent bits) == 4` and the tags differ.
  - `test_a_mutated_scheme_is_one_of_the_other_two`: with `scheme_mu=1`.
  - `test_the_fixed_cassette_never_mutates`: with `bits_mu=scheme_mu=1`, still hash at 44.
  - `test_bits_stay_between_zero_and_sixty_four`: 200 births from a parent at 0 and from one at 64.
  - `test_siblings_never_share_an_immune_record`: two `bear(parent, shallow_child(parent, i), 0)`. The children's `immune` dicts are distinct objects, and the parent's dict is unchanged.
  - `test_a_trapdoor_follows_its_cassette_through_mutation`: the parent's tag is in `trapdoors`, `bits_mu=1`. The child's new tag is in `trapdoors` and the ledger has one line. (It is back, after the user reversed ruling R10, beside `test_a_trapdoor_is_inherited_with_an_unmutated_cassette`; the ledger now stays empty, since it keeps forgeries only.)
  - `test_a_child_is_certified_and_sealed`: `seal_holds` holds; `cert["cassette"]` equals the child's cassette; the certificate verifies through `offer_valid` on an offer the child signs.
  - `test_no_private_key_reaches_a_genome`: `set(child["immune"]) == {"scheme", "bits", "tag", "pub", "cert", "seal"}`, and the 16-byte secret part of the key seed is not in `json.dumps(child)`. Capture the seed by wrapping `w.rng.bytes`.
  - `test_the_same_seed_gives_the_same_immune_history`: two worlds, same births, equal genomes.
  - `test_a_notary_covers_the_busiest_generation` (Review Focus 3):
    - for `K` in (1, 6, 12, 40) and `rounds` in (3, 5), `2 ** notary_height(K, rounds) >= (1 + 2*rounds) * max(10, 3*max(3, K))`;
    - and with `K=4`, signing that many birth certificates in one generation raises no `KeyExhausted`.
  - `test_upkeep_is_whole_energy`: with `upkeep=0.05`, a 40-bit hash cassette costs `round(0.05*82)` = 4; classical at 12 costs `round(0.3)` = 0.
- [ ] **Step 2: Run them to see them fail.** Run `python3 -m unittest discover -s tests -p "test_immune_world.py" -v`. Expected: an error, `No module named 'immune_world'`.
- [ ] **Step 3: Implement the interfaces above in `immune_world.py`.** It may import NumPy and `immune`, never `world_net` (the caller passes `kin`).
- [ ] **Step 4: Run the tests again.** Expected: 14 tests, OK.
- [ ] **Step 5: Commit** with the message "immune_world: keys, a notary a generation, founders and births by arm".

### Task 5: The cracker and the self-check (`immune_world.py`)

**Files:**
- Modify: `immune_world.py`
- Test: `tests/test_immune_world.py`

**Interfaces:**
- Consumes: Task 4.
- Produces:
  - `ImmuneWorld.rounds(gen: int, files: list, gmap: dict, energy: dict, exemplars: Callable[[int, np.random.Generator], list]) -> None`:
    - `exemplars(n, rng)` returns `n` memory items `[sequence: list[int], answer: int]`;
    - `rounds` changes `gmap` genomes and the `energy` values in place.
  - `ImmuneWorld.organism_fields(genome: dict) -> dict` with the keys `imm_scheme`, `imm_bits`, `imm_tag`, `imm_trapdoor`, `attacked`, `breached`, `detected`, `offered`, `received`, `installed`, `forged_in`, `forged_installed`, `imm_cost` and `imm_loss`.
  - `ImmuneWorld.generation_fields() -> dict` with the keys `b`, `quantum_share`, `attacks`, `breaches`, `free_breaches`, `detected`, `offers`, `starved`, `competent`, `accepted`, `installs`, `reverts`, `forgeries`, `forgeries_accepted`, `sink`, `imm_costs`, `mean_bits`, `scheme_hist` and `trapdoored`.
    - the final review added `forged_installed` (forged cassettes installed, 0 in `sham`), `imm_loss` (the energy breaches took) and `free_breaches` (breaches that took none); Σ `imm_loss` = `sink`, and outside `sham` Σ `forged_installed` = `forgeries_accepted`;
    - `b` is rounded to 4 places;
    - `mean_bits`, `scheme_hist` and `trapdoored` describe the cassettes after the last round;
    - `competent` counts organisms that were competent at least once.

How `rounds` works (spec §4.2–4.3):
- **Set-up.** For each organism, `rounds` records its birth cassette, `competent = False` and `installed = False`, and drops the keys of ids that are no longer present.
- Then come `R` rounds of three steps each:
  1. **Attack** (in `ATTACKED` arms only). For each file in the given order:
     - it is attacked with probability `a`;
     - the attack is quantum with probability `quantum_share(gen)`;
     - it is breached with probability `break_probability(budget_bits(gen), effective_bits(..., trapdoored=tag in trapdoors))`.
     - A breach moves `round(λ · max(energy, 0))` into the sink, then appends `m_p` exemplars whose labels are replaced by `(y + 1 + rng.integers(vocab − 1)) % vocab`, keeping `memory[-MEMORY_CAP:]`. It does not reseal.
     - An organism that is attacked and not breached is a resister in this round.
  2. **Self-check.** For each organism whose `seal_holds` fails:
     - drop every exemplar that is not in its memory as last sealed (a multiset match);
     - if it installed a cassette this generation, revert to its birth cassette, with a new key and certificate;
     - set `competent = True`;
     - reseal.
  3. **Offers** (in `CHANNEL` arms only): call `self._offer_step(gen, rnd, resisters, files, gmap, energy)`. Task 6 defines it; in this task it returns at once.

- [ ] **Step 1: Write the failing tests.** Fixture: `world(...)` from Task 4, five organisms born from a founder, each holding 32 distinct exemplars, `energy = {f: 20}`, and `exemplars = lambda n, r: [[[1]*9, int(r.integers(12))] for _ in range(n)]`. Force outcomes through the era: `quantum_gen=0` makes every classical cassette fall, and a hash-64 cassette set by the test and resealed never falls. Tests:
  - `test_everyone_is_attacked_at_rate_one_and_no_one_at_rate_zero`
  - `test_peace_attacks_no_one`
  - `test_a_breach_moves_energy_into_the_sink`: with `λ=0.5`, a classical organism in the quantum era goes 20 → 10, `sink == 10`.
  - `test_the_self_check_drops_only_the_poison`: after a breach the memory equals `old[2:]` (the two oldest were displaced), and `detected == 1`.
  - `test_a_breach_on_an_empty_memory_is_still_detected`
  - `test_a_resister_is_attacked_and_untouched`: hash 64, energy and memory unchanged, `breached == 0`.
  - `test_energy_at_or_below_zero_loses_nothing_to_a_breach` (Review Focus 4): energy 0 stays 0 and energy −3 stays −3, `sink == 0`.
  - `test_a_breach_makes_an_organism_competent`
  - `test_no_poison_survives_the_rounds`: after `rounds()`, `seal_holds` is true for every organism. This is the spec's "no latent infection".
  - `test_the_counts_add_up`: `attacks == Σ attacked`, `breaches == Σ breached == detected`.
- [ ] **Step 2: Run them to see them fail** with `AttributeError: 'ImmuneWorld' object has no attribute 'rounds'`.
- [ ] **Step 3: Implement `rounds`, `organism_fields`, `generation_fields` and the empty `_offer_step` in `immune_world.py`.**
- [ ] **Step 4: Run the tests again.** Expected: 24 tests, OK.
- [ ] **Step 5: Commit** with the message "immune_world: the cracker, a breach's cost, and a self-check after every attack".

### Task 6: The channel and the forger (`immune_world.py`)

**Files:**
- Modify: `immune_world.py` (replace the empty `_offer_step`)
- Test: `tests/test_immune_world.py`

**Interfaces:**
- Consumes: Tasks 3–5. `self.kin(a, b)` is the kin rule the caller passed in.
- Produces: `_offer_step(gen: int, rnd: int, resisters: list, files: list, gmap: dict, energy: dict) -> None`, and the counters it fills, already listed in Task 5.

How the offer step works (spec §4.4–4.5):
1. **Honest offers.** For each resister, in file order:
   - the candidates are `[x for x in files if x != d and not kin(gmap[d], gmap[x])]`;
   - with no candidate, count one `starved` and charge nothing;
   - otherwise pick `x = candidates[rng.integers(len)]`, make an offer of the resister's own cassette with its own key and certificate, charge the donor `offer_cost`, and put the offer in `x`'s inbox.
2. **Forged offers.** For each competent organism `c`, in file order, with probability `forge_rate`:
   - draw `M` uniformly from `files` other than `c`;
   - the attack is quantum with probability `quantum_share(gen)`;
   - the forger succeeds with probability `break_probability(budget, effective_bits(M's cassette, quantum, M trapdoored))`;
   - the offered cassette is hash at `required_bits(budget, gen >= quantum_gen)` with a new tag, which goes into `trapdoors` and the ledger;
     - since the final review the ledger line is written once the offer's delivery is settled, one line per forgery: `gen`, `round`, `tag`, `recipient`, `impersonated`, `impersonated_scheme`, `impersonated_bits`, `impersonated_trapdoored` (added after the pilot: whether that member's tag was a trapdoor then), `broke` and `accepted` (spec §4.10);
   - on success it is signed with `keys[M].copy()`; on failure with a throwaway `MerkleKey(rng.bytes(32), same bits, ORG_HEIGHT)`. Either way it carries `M`'s certificate;
   - it goes into `c`'s inbox. Count `forgeries` and the recipient's `forged_in`.
3. **Delivery.** Every offer that arrives adds 1 to the recipient's `received`. Only a competent recipient acts:
   - it walks its inbox in the order `rng.permutation(len(inbox))`;
   - it takes the first offer that is `offer_valid` and whose tag differs from its own;
   - taking it costs `max(1, ceil(upkeep * sig_bytes(offered)))`, and counts `accepted` (plus `forgeries_accepted` if forged);
   - outside `sham`, it installs the cassette: a new key and certificate, a reseal, `installed = True`, and `installs += 1`;
   - in every arm it then sets `competent = False`. At most one offer is taken per round.

- [ ] **Step 1: Write the failing tests.** Fixture: as in Task 5, `arm="both"`, `attack_rate=1`, `forge_rate` as named in each test. Tests:
  - `test_a_resister_offers_its_cassette_to_a_non_kin_organism`: with `kin` making organisms 0 and 1 kin, an offer from 0 never goes to 1, and the donor pays 1 per offer.
  - `test_with_only_kin_around_an_offer_is_starved_and_free` (Review Focus 2): `kin=lambda a, b: True`, so `offers == 0`, `starved > 0`, and no donor's energy changes.
  - `test_a_competent_organism_installs_the_first_valid_offer_with_another_tag`: classical recipients in the quantum era, hash-64 donors, `forge_rate=0`. Each recipient ends with a donor's cassette, and `installs == accepted`.
  - `test_an_organism_that_is_not_competent_ignores_offers`
  - `test_at_most_one_install_per_round`
  - `test_an_install_costs_one_lifes_upkeep_and_brings_a_new_key`: the cost is `max(1, ceil(0.05*sig_bytes("hash", 64)))` = 9; the certificate's `pub` changes; the seal holds.
  - `test_a_failed_forgery_is_refused`: a classical recipient, all other members hash 64, `forge_rate=1`. Then `forgeries > 0`, `forgeries_accepted == 0`, and no installed tag is in `trapdoors`.
  - `test_an_accepted_forgery_is_trapdoored_and_breaks_at_the_next_attack`: all members classical in the quantum era, `forge_rate=1`. Then `forgeries_accepted > 0`, the installed tag is in `trapdoors`, and the ledger has a line for it.
  - `test_a_breach_after_an_install_reverts_to_the_birth_cassette`: the same set-up, three rounds, so `reverts > 0`.
  - `test_the_forger_works_only_where_the_channel_is_open`: in `vertical` with `forge_rate=1`, `forgeries == 0`.
  - `test_sham_pays_the_channel_and_changes_nothing`: the install set-up in `sham` gives `accepted > 0`, `installs == 0`, cassettes as born, and the recipients paid.
- [ ] **Step 2: Run them to see them fail.** Expected: the assertions on `offers`, `installs` and `forgeries` fail.
- [ ] **Step 3: Implement `_offer_step` in `immune_world.py`.**
- [ ] **Step 4: Run the tests again.** Expected: 35 tests, OK.
- [ ] **Step 5: Commit** with the message "immune_world: the channel — offers to non-kin, uptake on evidence, a forger with a stolen key, sham".

### Task 7: Wiring into the neural world (`world_net.py`)

**Files:**
- Modify: `world_net.py`: `write_child` (L290–305), `code_version` (L345–371), `options` (L446–486), `main` (L488–707)
- Modify: `tests/helpers.py:46`: `neural_run` also copies `immune.py` and `immune_world.py`
- Test: `tests/test_world_net.py` (new tests in class `Program`)

**Interfaces:**
- Consumes: `immune_world.ImmuneWorld`, `ImmuneParams` and `ARMS` from Tasks 4–6. Import them **inside `main()`, only when `--immune` is given**, so the two-file reproduction of every older run keeps working.
- Produces:
  - `IMMUNE_ARMS` in `world_net.py`, equal to `immune_world.ARMS`;
  - `write_child(parent, energy, outdir, rng, mutant=True, immune=None, gen=0)`, which calls `immune.bear(parent, child, gen)` after the lineage is set and before the file is written;
  - `code_version(names=("pill.py", "world_net.py"))`;
  - `exemplars_for(text, hops)`, which returns `lambda n, r: [[x.tolist(), int(y)] for x, y in zip(*task(text, n, r, hops)[:2])]`.

The flags (spec §4.9; all default to `None`, so it shows whether they were given):
- `--immune {none,vertical,horizontal,both,sham,fixed,peace}`;
- `--attack-rate`, `--attack-rounds`, `--attack-b0`, `--attack-double`;
- `--quantum-gen`, `--quantum-ramp`;
- `--forge-rate`;
- `--breach-loss`, `--breach-poison`;
- `--immune-upkeep`, `--immune-offer`;
- `--bits-mu`, `--scheme-mu`.

After parsing, `options()` stops the run with `p.error` when:
- any of these flags is given without `--immune` (the message ends "needs --immune");
- `--immune` is given with `--control`;
- `--attack-rounds` is below 3;
- a rate, `--breach-loss`, `--bits-mu` or `--scheme-mu` is outside [0, 1];
- `--breach-poison` is below 1;
- `--attack-b0` or `--attack-double` is not above 0;
- `--quantum-gen`, `--quantum-ramp`, `--immune-upkeep` or `--immune-offer` is below 0.

Each flag maps to an `ImmuneParams` field. Pass only the flags that were given, so the dataclass keeps its defaults:

| flag | field |
|---|---|
| `--attack-rate` | `attack_rate` |
| `--attack-rounds` | `rounds` |
| `--attack-b0` | `b0` |
| `--attack-double` | `double_every` |
| `--quantum-gen` | `quantum_gen` |
| `--quantum-ramp` | `quantum_ramp` |
| `--forge-rate` | `forge_rate` |
| `--breach-loss` | `breach_loss` |
| `--breach-poison` | `breach_poison` |
| `--immune-upkeep` | `upkeep` |
| `--immune-offer` | `offer_cost` |
| `--bits-mu` | `bits_mu` |
| `--scheme-mu` | `scheme_mu` |

`gens` and `K` come from `--gens` and `--K`. The integer flags are `--attack-rounds`, `--breach-poison`, `--quantum-gen`, `--quantum-ramp` and `--immune-offer`; all others are floats.

The hooks in `main()`, and nothing else, when `immune` is not None:
- **Output names.** Files use `tag = "-immune-" + arm`. The trapdoor ledger is `out / "net_trapdoors" + tag + ".jsonl"`, beside the population folder and never inside it.
- **Founders.** Build `ImmuneWorld(params, seed, vocab, kin, ledger)` once `vocab` is set (L522), and call `begin(0)`. Call `found(root)` before `root` is written (L526); pass `immune=immune, gen=0` to the founders' `write_child`.
- **Each generation.** Call `begin(gen)` at the top of the generation loop.
- **After predation.** Reseal every hunter (`sorted(hunted)`), then call `rounds(gen, files, gmap, energy, exemplars_for(text, hops))`.
- **After each life.** Call `reseal(g)` after `live()`.
- **Energy.** The energy at L601 subtracts `immune.upkeep(g)`. The `gain` field is unchanged: it never includes immune costs.
- **Records.** Organism records add `**immune.organism_fields(g)`. Births pass `immune=immune, gen=gen`. Generation records add `generation_fields()`, and `"arm"` becomes `"immune-" + arm`.
- **Config.** It gains `"immune": immune.config()`, and its code is `code_version(("pill.py", "world_net.py", "immune.py", "immune_world.py"))`.
- **Console and report.** The console line adds `| att %d br %d inst %d forg %d/%d`. The report adds a table, `## Immune`, with columns gen, b, quantum, attacks, breaches, installs, forged accepted/all, mean bits and schemes.

- [ ] **Step 1: Write the failing tests** in `tests/test_world_net.py` class `Program`, starting the program as the existing tests there do:
  - `test_an_immune_flag_without_immune_stops_the_run`: each parameter flag on its own exits with 2 and prints "needs --immune".
  - `test_immune_does_not_run_a_control_arm`
  - `test_fewer_than_three_attack_rounds_stop_the_run`
  - `test_immune_values_out_of_range_stop_the_run`: `--attack-rate 1.5`, `--breach-loss -0.1`, `--breach-poison 0`, `--attack-double 0`.
  - `test_the_program_offers_exactly_the_arms_the_immune_world_knows`: `world_net.IMMUNE_ARMS == immune_world.ARMS`.
  - `test_an_immune_run_records_what_happened`, with `--gens 2 --K 6 --steps 2 --eras 2 --immune both --attack-rate 1 --kin 0`:
    - every generation record has the 18 keys of `generation_fields`, and every organism record the 12 of `organism_fields` (19 and 14 since the final review's fields);
    - `config["immune"]["arm"] == "both"` and `config["immune"]["forge_rate"] == 1.0` (it defaults to the attack rate);
    - `config["code"]` names all four files;
    - `net_trapdoors-immune-both.jsonl` exists, and no file under `net_pop-immune-both/` contains the word "trapdoor".
  - `test_a_run_without_immune_leaves_no_trace_of_it`: with the default flags, no record key starts with `imm_` or equals `attacks`; the config has no `immune` key; `config["code"]` names exactly the two programs.
  - `test_an_immune_run_that_dies_out_ends_cleanly` (Review Focus 1): `--immune none --attack-rate 1 --breach-loss 1 --quantum-gen 0 --gens 4` exits 0, prints "EXTINCTION", and writes its report.
  - `test_a_quantum_era_after_the_last_generation_is_no_error` (Review Focus 5): `--quantum-gen 99` exits 0 and every `quantum_share` is 0.
- [ ] **Step 2: Run them to see them fail.** Run `python3 -m unittest discover -s tests -p "test_world_net.py" -v`. Expected: the new tests fail with "unrecognized arguments: --immune".
- [ ] **Step 3: Implement the flags, the checks and the hooks above.** Change `tests/helpers.py` so `neural_run` copies the two new files.
- [ ] **Step 4: Run the new tests and the unchanged world.** Run `python3 -m unittest discover -s tests -p "test_world_net.py" -v`, then `python3 -m unittest discover -s tests -p "test_golden.py" -v`. Expected: every test OK, and every golden run reproduced. That is the byte-identity check for flags off.
- [ ] **Step 5: Commit** with the message "world_net: --immune, seven arms; the immune world is called only behind the flag".

### Task 8: Golden records for the seven arms

**Files:**
- Modify: `tests/golden/cases.json` (add `imm-none`, `imm-vertical`, `imm-horizontal`, `imm-both`, `imm-sham`, `imm-fixed` and `imm-peace`)
- Create: `tests/golden/imm-*.jsonl` and `tests/golden/imm-*.organisms.jsonl` (written by the script)
- Modify: `tests/make_golden.py` (docstring: the `imm-*` records were made when evolve-4's immune system was added)
- Test: `tests/test_golden.py` (new class `ImmuneCoverage`)

**Interfaces:**
- Consumes: Task 7's program.
- Produces: the records that hold the immune system to its word.

Start every case from these flags and change only what coverage needs:

```
--gens 6 --K 8 --steps 6 --seed 7 --eras 6 --momentum 0.9 --arch-mu 0.3 --max-layers 6 --rank score
--immune ARM --attack-rate 0.7 --attack-b0 11 --attack-double 1 --quantum-gen 3
--bits-mu 0.5 --scheme-mu 0.3 --immune-upkeep 0.02
```

Use `--kin 0` in `imm-both` and `imm-sham`, so offers flow, and the default kin rule in `imm-horizontal`, so offers starve.

- [ ] **Step 1: Write the failing coverage test.** It reads `tests/golden/imm-*.jsonl` and does not run anything:

```python
class ImmuneCoverage(unittest.TestCase):
    def total(self, name, key):
        return sum(r[key] for r in jsonl(GOLDEN / (name + ".jsonl")))

    def test_the_immune_records_exercise_every_event(self):
        both = lambda k: self.total("imm-both", k)
        for key in ("breaches", "detected", "offers", "installs", "reverts", "forgeries", "forgeries_accepted", "trapdoored"):
            self.assertGreater(both(key), 0, key)
        self.assertGreater(both("forgeries"), both("forgeries_accepted"))
        self.assertGreater(self.total("imm-horizontal", "starved"), 0)
        self.assertGreater(self.total("imm-sham", "accepted"), 0)
        self.assertEqual(self.total("imm-sham", "installs"), 0)
        self.assertEqual(self.total("imm-peace", "attacks"), 0)
        self.assertEqual(self.total("imm-vertical", "forgeries"), 0)

    def test_the_fixed_arm_carries_one_cassette_throughout(self):
        flags = CASES["imm-fixed"]
        value = lambda flag: float(flags[flags.index(flag) + 1])
        bits = immune.required_bits(immune.budget_bits(int(value("--gens")) - 1, value("--attack-b0"),
                                                       value("--attack-double")), True)
        orgs = jsonl(GOLDEN / "imm-fixed.organisms.jsonl")
        self.assertEqual({(o["imm_scheme"], o["imm_bits"]) for o in orgs}, {("hash", bits)})
```

  `tests/test_golden.py` needs `sys.path.insert(0, str(REPO))` and `import immune` at the top, as `tests/test_world_net.py` has. The expected bits are computed from the case's own flags, not hard-coded.
- [ ] **Step 2: Run it to see it fail.** Run `python3 -m unittest discover -s tests -p "test_golden.py" -v`. Expected: `FileNotFoundError` for `imm-both.jsonl`.
- [ ] **Step 3: Add the seven cases and run `python3 tests/make_golden.py`.** Then run `git status --porcelain tests/golden`. It must list `cases.json` and the 14 new files, and **no** older record; any other change means the flags-off world moved. If coverage fails, change only the failing case's flags (seed, attack rate, quantum generation, kin) and record the final flags in `cases.json`.
- [ ] **Step 4: Run the golden tests again.** Expected: every test OK, now including 20 golden runs.
- [ ] **Step 5: Commit** with the message "tests: golden records for the seven immune arms, and a check that they exercise every event".

### Task 9: The blind pilot script

**Files:**
- Create: `docs/pilot_evolve4.py`
- Test: `tests/test_pilot4.py` (it imports the script with `importlib.util.spec_from_file_location`, as `tests/test_analysis.py` does)

**Interfaces:**
- Consumes: the program from Task 7 and `immune.sig_bytes`.
- Produces:
  - `SHARED = ["--gens", "30", "--K", "12", "--eras", "30", "--momentum", "0.9", "--arch-mu", "0.3", "--rank", "score"]`;
  - `FIXED_FLAGS = {"--attack-rounds", "--forge-rate", "--breach-poison", "--attack-b0", "--attack-double", "--quantum-gen", "--immune-offer", "--immune", "--gens", "--K", "--eras", "--seed", "--rank"}`;
  - `breach_rate(gens: list[dict], quantum_gen: int, total: int) -> float | None`: the mean over generations `quantum_gen..total−1` of `breaches / attacks`.
    - a generation with no record (after an extinction) counts as 1;
    - a generation with 0 attacks is skipped;
    - an empty window gives `None`;
  - `criteria(logs: dict[str, list[list[dict]]], quantum_gen: int, total: int) -> dict`:
    - `logs[arm]` holds one generation log per seed;
    - it returns `{"M1".."M5": {"value": ..., "pass": bool}}`, with the thresholds of spec §5.5;
    - it reads `breaches` and `attacks` **only** from `logs["vertical"]`;
  - `cu_for(median_gain: float, share: float, fixed_bits: int = 44) -> float`: `share * median_gain / sig_bytes("hash", fixed_bits)`;
  - `projection_hours(seconds: list[float], runs: int = 140, workers: int = 8) -> float`.

Command line:
- `python3 docs/pilot_evolve4.py gain [--steps N] [--seeds 101-106] [--workers 8] [--label NAME]`
  - Runs `peace` with `--immune-upkeep 0`.
  - Prints the median `gain` of a life over every organism record, and `c_u` for the shares 0.25, 0.20, 0.15 and 0.10.
- `python3 docs/pilot_evolve4.py check --immune-upkeep CU [--attack-rate A] [--breach-loss L] [--bits-mu P] [--scheme-mu Q] [--quantum-ramp R] [--max-layers 6|4] [--steps N] [--seeds ...] [--workers 8] [--label NAME]`
  - Runs `vertical`, `both` and `fixed`.
  - Prints M1–M5 as `PASS` or `FAIL` with their values, and the projected hours for 140 runs on 8 workers, flagged when above 4.
  - It never prints a breach rate of `both` or `fixed`.
- Both commands:
  - refuse any flag in `FIXED_FLAGS` (exit 2);
  - run each world in `runs/pilot4/<label>/<arm>-s<seed>/` with one BLAS thread, as `docs/run_ranking.py` does;
  - time each run.

- [ ] **Step 1: Write the failing tests:**
  - `test_breach_rate_counts_missing_generations_as_one` (Review Focus 1): rates of 0.5 at generations 15 and 16, then extinction, with total 18, give 2/3.
  - `test_breach_rate_skips_a_generation_without_attacks`
  - `test_breach_rate_is_none_without_a_quantum_window` (Review Focus 5): `quantum_gen=99`.
  - `test_criteria_never_read_the_breaches_of_both_or_fixed`: change every `breaches` and `attacks` in `both` and `fixed`, and `criteria` returns the same dict.
  - `test_each_criterion_passes_and_fails_at_its_threshold`: M1 at 0.2 and 0.8 inclusive, and with two seeds extinct; M2 at 80%; M3 at 25%; M4 at 5% and 95%; M5 with one seed extinct.
  - `test_the_upkeep_rule`: `cu_for(80, 0.25) == 0.25 * 80 / 96` (`sig_bytes("hash", 44)` = 96).
  - `test_the_projection`: 300 s a run gives `300 * 140 / 8 / 3600` = 1.458 h.
  - `test_the_pilot_refuses_values_fixed_in_advance`: `check --immune-upkeep 0.05 --forge-rate 0.5` exits 2 before anything runs.
- [ ] **Step 2: Run them to see them fail.** Run `python3 -m unittest discover -s tests -p "test_pilot4.py" -v`. Expected: an error, the script is missing.
- [ ] **Step 3: Implement `docs/pilot_evolve4.py`.** Its docstring states the blindness rule, the a-priori values, which criterion fixes which value (spec §5.5), and that the study seeds 7–26 are never run here.
- [ ] **Step 4: Run the tests again.** Expected: 8 tests, OK.
- [ ] **Step 5: Commit** with the message "docs: the evolve-4 pilot, blind to every contrast — it prints its five criteria and nothing else".

## After the last task

- [ ] Run the whole suite: `python3 -m unittest discover -s tests -v`. Expected: every test OK. The archive tests behave as on master.
- [ ] Run a timing smoke test of the real world for one seed and one arm: `python3 world_net.py --gens 3 --K 12 --steps 800 --eras 3 --momentum 0.9 --arch-mu 0.3 --max-layers 6 --rank score --immune both --seed 101 --out runs/smoke` (a pilot seed: no study seed, 7–26, runs before `docs/EVOLVE4.md` is committed). Note the seconds per generation, against 8–12 s without the immune system. The notary's keys should add well under a second.

What comes next is not part of this plan. It is a study step taken with the user:
1. Run the pilot (`gain`, then `check` until M1–M5 pass, or the user is told).
2. Write `docs/EVOLVE4.md` (the pre-registered plan), `docs/make_evolve4.py` (the planned analysis) and `docs/run_evolve4.py` (the runner, after `docs/run_ranking.py`), and commit them.
3. Only then run the 140 study runs.
