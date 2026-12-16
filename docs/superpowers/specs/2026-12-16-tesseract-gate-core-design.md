# tesseract-gate, sub-project 1: the core, and the files & code boundary

Status: design, approved by the user on 2026-12-16, after the builder check.
Nothing is built.
Date: 2026-12-16. Lives in the Tesseract repository (`myaslioglu/tesseract`,
public) as its own Python project under `gate/` **[user]**; its code is
public, while every key and the advisory feed stay private (§6.5, §7.4).

Every decision is marked by who made it: **[user]** decided by the user;
**[our call]** decided in this design and open to the user's veto;
**[builder]** left to whoever builds it. §17 lists the user's latest decisions
and our remaining calls in order of weight.

## 1. Intent

Tesseract's organisms pass a countermeasure to one another when a threat
appears. evolve-4 measured that channel (`tesseract/docs/EVOLVE4.md`): a
population that passed its defence sideways as well as down was breached less
(0.515 against 0.791, p = 0.00003), and the same channel poisoned half of
those populations. Ten of twenty seeds ended with every member carrying the
forger's trapdoored cassette, a state with no way out. No forgery was accepted
without a broken key. The lesson: the channel is worth having, and it is worth
exactly as much as its authentication. In that world one stolen donor key
could vouch for anything, and what it vouched for looked like a strengthening.

The user wants that immune system made real **[user]**: a tool that guards
"first of all itself, then the entries and exits of the system it is installed
on". tesseract-gate is that tool. It keeps the logic of `tesseract/immune.py`
(a chain of trust, refusal by default, verifiers that never raise) and
replaces its toy cryptography with vetted, post-quantum-ready primitives. It
answers the evolve-4 lesson with one rule **[user]**: a daily key can only
make the gate stricter; anything that opens it needs the root.

"Stricter" is not enough by itself: in evolve-4 the poison looked like a
strengthening. So what a machine's key may tighten is bounded to specific
things **[user]**, and what a gate publishes unattended is limited to a
statement that costs the owner at most one extra confirmation when it is
false **[user]** (§7.2).

## 2. Goals, non-goals, anti-goals

**Goals**

- G1. A real library and CLI that a system calls at its own entry and exit
  points. **[user]**
- G2. Entry: code runs through the gate only if signed by the owner's key or
  an allowed key. Unsigned code is refused, with an "inspect, then sign now"
  path that needs the owner's approval and is logged. Documents enter, are
  logged, are checked against the threat lists, and are quarantined if
  suspicious. **[user]**
- G3. Exit: outgoing files are signed (provenance), and files containing
  secrets are stopped. **[user]**
- G4. Portable: macOS and Linux, on any machine the owner installs it on.
  **[user]**
- G5. A core that sub-projects 2 (AI-agent inputs and outputs) and 3 (a local
  network proxy) join later as thin adapters. **[user]**
- G6. A countermeasure channel between the owner's machines whose
  authentication holds when one machine's daily key is stolen **[user]**, and
  which an outsider cannot turn against the owner's own files
  **[our call]**.

**Non-goals**

- An OS-wide interceptor, kernel extension, sandbox or antivirus. **[user]**
- Sub-projects 2 and 3, and the pure-Python "spore verifier" (§16). **[user]**
- Other signature formats (GPG, minisign, Sigstore), public threat feeds,
  Windows. **[our call]**

**Anti-goals** — any of these makes it a failure even if it works
**[our call]**:

- It copies itself to another machine. A person installs or moves it.
- It resists its owner: hides, blocks its own removal, or persists without
  being asked. `uv tool uninstall` and deleting its home remove it entirely.
- It adapts by random mutation. Every change of behaviour is a signed,
  logged policy statement.
- It claims more than it does: "signed" shown as "safe", or a clean scan as
  "no secrets".
- It can be opened by a daily key, or its feed can install code or a new
  algorithm.
- An advisory that nobody typed a passphrase for changes what happens to a
  signed file or to a document.
- It raises instead of deciding, or allows when it could not decide.
- It leaks what it guards: a secret, or a file's content, in a log, a report
  or an alert.

## 3. Threat model

**Protects:** the owner's machines from running code the owner did not
approve *through the gate*; the owner from sending secrets out *through the
gate*; the advisory channel from forgery, rollback and poisoning; its own
history from silent rewriting.

**Against:** files of unknown origin; an honest mistake (a token in a commit);
a thief holding one machine's keys; someone who can write to the feed repo or
serve an old copy of it; someone who sends files built to make the gates
block one another's work; a cryptanalytic break of either signature family
alone, a future quantum computer included.

**Does not protect against, stated plainly:**

- **Bypass.** It is a discipline tool, not enforcement. `python x.py` skips
  `gate run`; `git push --no-verify` skips the hook; a file never passed to
  `gate out` is never scanned.
- **Malware already running as the user.** It can read the unattended service
  key, edit the installed gate, or wait for a passphrase to be typed. The
  self-check and attestation catch accidents and lazy tampering, not a
  careful attacker.
- **Partial coverage.** `gate run` verifies the file it is given, or a signed
  bundle. It does not verify the interpreter, the libraries it imports, or
  what the program fetches later.
- **Unknown secrets.** The scan is pattern-based: it misses secrets it has no
  pattern for, and encoded, split or encrypted ones.
- **Unknown threats.** The threat lists know only what someone listed.
- **Unsafe signed code.** A signature means provenance: who vouched for these
  bytes. It says nothing about what they do.
- **A weak passphrase.** Argon2id makes each guess expensive; it cannot make
  a guessable passphrase strong.
- **Young algorithms.** ML-DSA was standardised in 2024. Hence the hybrid: a
  signature holds while either family holds.
- **Freezing the feed.** Rollback is refused; withholding news is noticed
  only by its age (§7.6).
- **A stolen service key** publishes up to 20 automatic blocks a day, forges
  its machine's manifest, and revokes itself. The blocks stop nothing signed
  and no document (§7.2): noise until they lapse or the root cancels them.
- **A stolen sign key with its passphrase** signs code that every gate
  accepts until the root revokes it, and publishes bounded tightenings to
  every gate for up to 30 days.
- **A common name or literal.** The bounds stop wildcards, not a 16-byte
  string many files share or a name like `report.pdf`. It needs the
  passphrase; an alert reports a wide match; the root cancels it.
- **A tampered document does not spread by itself.** It is quarantined where
  it is seen; other machines learn of it only if the owner blocks it by hand.
- **A revoked key's earlier tightenings stay** until they expire. After a
  theft the root may have to cancel as well as revoke.
- **A forgotten renewal.** A lapsed key's signatures are refused until the
  root renews it.
- **A dishonest retirement.** Retirement trusts the leaving machine's log of
  what it signed. If that machine is in doubt, revoke instead.
- **A stolen root, or both root devices lost.** Nothing stands above the
  root (§6.5), and two devices are two places to steal from.

## 4. Constraints

- Python ≥ 3.11 **[our call]**. Runtime dependencies: `cryptography` ≥ 51
  (ML-DSA; verified 51.0.1 on the user's Mac) and `argon2-cffi` ≥ 25.1, and
  nothing else. `git` and `gh` are external programs.
- Homebrew Python refuses `pip install` (PEP 668): the tool installs with
  `uv tool` or `pipx` into its own environment.
- No home-made cryptography. Nothing from `immune.py`'s `MerkleKey`,
  truncated hashes or HMAC seal is reused; only its logic.
- If the installed `cryptography` lacks ML-DSA, the gate refuses to start.
- English throughout. No network access except `git` and `gh` to the owner's
  own repositories.

## 5. Approaches

- **A. "Spore": pure Python, standard library only.** SLH-DSA (FIPS 205)
  written by hand and checked against NIST's known-answer tests; `hashlib.scrypt`
  for the passphrase (Argon2id is not in the standard library). Gains: zero
  dependencies, the most portable, copied to any machine with Python like a
  Tesseract spore, every line readable by the owner. Costs: we would have
  written the cryptography ourselves — passing the test vectors shows it is
  correct, not that it is secure, and no one has audited it; signing in pure
  Python takes seconds to minutes, heavy for every exit; a hybrid with
  ML-DSA and a classical signature is impractical; all maintenance is ours.
  Not chosen: a gate built on its author's own primitives repeats evolve-4's
  weak point. Its portability survives as the later verify-only spore
  verifier (§16).
- **B. Python plus vetted cryptography — chosen. [user]** pyca/cryptography
  for hybrid Ed25519 + ML-DSA signatures (both must verify), Argon2id for
  keys at rest. Gains: audited primitives, stateless keys, standard test
  vectors, one language shared with Tesseract. Costs: two compiled
  dependencies, so it runs only where their wheels exist; a pure-Python
  verifier for a bare machine comes later (§16).
- **C. "One body": a compiled single binary in Go, with Cloudflare CIRCL.**
  ML-DSA and SLH-DSA from CIRCL, Go's own Argon2id; one executable each for
  macOS and Linux, no Python needed. Gains: the strongest self-protection
  (one file, one digest, no interpreter import path to hijack), fast, no
  dependency trouble. Costs: outside the owner's language, so the owner
  cannot read or change it; a bridge to Tesseract's Python spores and to the
  Claude Code hooks of sub-project 2; every release built and signed for two
  platforms. Not chosen: worth it only if self-protection outweighed
  everything else.

## 6. Design: the core

### 6.1 What is lifted from `immune.py`

| in `immune.py` | here |
|---|---|
| root → notary → organism | root → machine certificate → statement |
| `offer_valid` returns False, never raises | every verifier and `Gate.check` |
| exact field sets (`set(x) == {...}`) | one schema table, used by producers and validators |
| the signed body is rebuilt from checked values | the same; the bytes that arrived are never re-serialised |
| strength comes from the certificate, not the offer | the suite comes from the certificate, never from the signature |
| an offer names recipient, generation, round | every statement names its type, issuer and sequence or digest |

The open items the note lists for `immune.py` are requirements here: integers
are checked with `type(x) is int` (so `3.0` and `True` fail); field sets live
in one place; an object without its signature is refused, not an error; never-
raise is tested as a property (§14).

### 6.2 Modules

Package `tesseract_gate`, CLI `gate`. **[our call]**

| module | holds | may import |
|---|---|---|
| `schema` | field sets and types of every object; canonical bytes; strict parsing | stdlib |
| `crypto` | the only user of pyca and argon2: hybrid keys, sign, verify, wrap, hash | `schema` |
| `trust` | certificates, the chain, each key's standing, the trust state | `schema`, `crypto` |
| `advisory` | advisory chains, the bounds, the fold into policy | `trust` |
| `checks` | threat-list and secret-scan checkers | `schema` |
| `decide` | `decide()`: pure, no I/O | `trust`, `advisory`, `checks` |
| `log` | the hash-chained log | `schema`, `crypto` |
| `gate` | `Gate.check()`: loads state, decides, logs | all of the above |
| `feed`, `attest`, `alerts`, `selfcheck`, `quarantine`, `release`, `retire` | one concern each | `gate` |
| `adapters/files`, `adapters/git_hook` | this sub-project's boundaries | `gate` |
| `cli` | argument parsing and prompts only | adapters |

### 6.3 The decision API

```python
@dataclass(frozen=True)
class Request:
    boundary: str    # "file", "git"; later "agent", "net"
    direction: str   # "in" or "out"
    kind: str        # "code", "document", "commits"
    subject: str     # a display name; never trusted, at most 1024 characters
    content: bytes | Path
    signature: object | None   # parsed JSON exactly as it arrived
    context: Mapping[str, object]   # adapter facts: interactive, remote, origin

@dataclass(frozen=True)
class Decision:
    verdict: str     # "allow", "deny", "quarantine", "ask"
    reasons: tuple[str, ...]      # stable reason codes
    findings: tuple[Finding, ...] # rule id, location, redacted fingerprint
    sha256: str | None
    signer: str | None            # key id
    log_seq: int | None
```

- `decide(request, state, now) -> Decision` is pure: no clock, file or
  network access. `Gate.check(request) -> Decision` wraps it.
- **Never raises.** Any exception becomes `deny` with `internal_error`.
- **Deny by default.** `allow` is returned only by an explicit rule. §6.5
  defines an *accepted* and a *false* signature and a key's standing.
  1. The gate is unhealthy (§11), or the request is malformed → `deny`.
  2. The digest is blocked (§7.1) **[our call]**:
     - by the root → `deny` (incoming: `quarantine`). Nothing outranks it;
     - by hand, from a machine's sign key → the same, unless the bytes carry
       an accepted code signature from a key other than that machine's own,
       or the owner released them on this machine (§8);
     - automatically, from a service key → `deny` for code only, unless the
       bytes carry an accepted code signature. Other kinds pass on to rule 4
       or 5 with the block noted in the log.

     A provenance signature never lifts a block: it says who sent the bytes,
     not that they may pass.
  3. Incoming code → `allow` only with an accepted code signature over these
     bytes. No signature → `ask`. A false signature → `deny`, an alert, and
     evidence for §7.2. A signature from an unknown or lapsed key counts as
     none (`ask`); it is logged as untrusted, with no alert. From a revoked
     key, or from a retired key and not on its list → `deny` and an alert.
  4. Incoming document → `quarantine` on a threat-list match, or on a
     `.gsig` that is false or comes from a revoked key (or a retired one,
     unlisted), unless the owner released these bytes on this machine and
     no root advisory holds them; else `allow`.
  5. Outgoing → `ask` on a stopping secret finding that has no override,
     else `allow`.
  6. Anything else → `deny`.
- `ask` means "the owner may decide". Only an interactive adapter may act on
  it, by producing a new signed object or a logged override and checking
  again. Without a terminal, `ask` is `deny`.
- Every decision is logged. **An `allow` that cannot be logged becomes a
  `deny`.** **[our call]**

### 6.4 Canonical form and signatures

- Canonical bytes: JSON with sorted keys, no spaces, ASCII-escaped. Values
  are strings, integers, booleans, null, lists and objects; no floats. A
  parser refuses duplicate keys, unknown or missing fields, and input over
  1 MiB.
- Digests are SHA-256, lowercase hex. Keys and signatures are standard
  base64, decoded strictly. Times are integer UTC seconds.
- A signed object is `{"v": 1, "type": T, …, "issuer": KID, "sig":
  {"ed25519": …, "mldsa": …}}`. Both signatures are made over
  `b"tesseract-gate/v1/" + T + b"\n" + canonical(object without "sig" and
  "cert")`. **Both must verify**; one alone is a refusal.
- **The id** of a signed object is the SHA-256 of those signed bytes. It
  names a signature in a retirement list and an advisory in `cancel` and
  `--renew`. **[our call]**
- Suites: `ed25519+mldsa65` for machine and external keys, `ed25519+mldsa87`
  for the root. A key id (`kid`) is the SHA-256 of the canonical
  `{"suite", "pub"}`, so it survives a renewed certificate.

### 6.5 Keys

**The root's algorithm [our call]: Ed25519 + ML-DSA-87, through
pyca/cryptography; not SLH-DSA through the OpenSSL CLI.** Every gate verifies
root signatures at every start. An SLH-DSA root would make every machine
depend on an OpenSSL ≥ 3.5 binary (macOS ships LibreSSL as `/usr/bin/openssl`;
Linux distributions vary), would add a second, untested verification path, and
would pass private key material through a subprocess. The cost: the root's
post-quantum half rests on lattices, with no hash-based fallback. The `suite`
field lets a later root rotation move to SLH-DSA once pyca ships it.

| key | suite | where | at rest | signs |
|---|---|---|---|---|
| root | ed25519+mldsa87 | two separate devices, never a machine **[user]** | passphrase + Argon2id **[user]** | certificates and renewals; revocations, retirements, cancellations; policy; releases; any advisory, with or without expiry |
| machine `sign` | ed25519+mldsa65 | the machine | passphrase + Argon2id | code and provenance signatures; overrides and quarantine releases; advisories by hand, within bounds (§7.1); `revoke_self` |
| machine `service` | ed25519+mldsa65 | the machine | file, mode 0600 | automatic blocks (§7.2); manifests; `revoke_self` |
| `external` | ed25519+mldsa65 | its owner | — | code and provenance signatures; nothing else |

Two keys per machine **[our call]**: unattended work (the inbox, the feed)
needs a key without a prompt, and that key must not sign code or anything
the owner publishes by hand. An "allowed key" is a root-issued certificate
with role `external`.

**A key's standing [our call]** is computed from signed objects:

- *live*: a certificate of it chains to the root and its dates include now,
  and the key is neither retired nor revoked;
- *lapsed*: all its certificates have expired;
- *retired*: the root signed a `retire_key` for it;
- *revoked*: the root signed a `revoke_key` for it, or it signed
  `revoke_self`. Revocation is final and overrides the rest.

A signature is **accepted** when both halves verify, its subject is these
bytes, its key's role is `sign` or `external`, its suite meets the minimum,
and its key is live, or retired with this signature's id on its list. It is
**false** when it names a live key and does not verify, verifies and names
other bytes, or was made by a key of any other role (a service or root key
never signs a file, so such a signature means misuse). Dates are checked
against now, never against `signed_at`, which the signer could backdate.

- **Creation.** `gate init` makes the root on the first device; `gate enroll`
  makes the machine's two keys. A machine's private keys never leave it.
- **Wrapping.** Argon2id (root: 1 GiB, t = 4, p = 4; sign: 256 MiB, t = 3,
  p = 4) derives a ChaCha20-Poly1305 key; the file's header is the associated
  data. A file whose parameters are below 64 MiB or below t = 3 is refused. A
  new passphrase needs 20 characters or 6 words. **[our call]**
- **Certification.** The root signs a certificate for each key, valid for
  `cert_days` (one year). **[our call]** Either the device is plugged into
  the machine, or the request file travels to the device and the certificate
  back; both work.
- **Renewal [user].** Every year the root signs a new certificate for the
  same key: a new serial and dates, the same `kid`. It needs nothing from
  the machine: the root reads the old certificate from the feed, and the
  machine receives the new one on `gate feed pull`. A signature is checked
  with any certificate of its key that the gate holds, so renewal leaves
  every signature working. Warnings start 30 days before expiry.
  **[our call]**
- **Lapse [our call].** A lapsed key's signatures are refused as untrusted,
  not as forged. When the root renews the key they work again.
- **Retirement [user]:** for a machine that is replaced or leaves. Its keys
  sign nothing new, and what the sign key signed stays valid. Time cannot
  tell old signatures from new ones, so retirement freezes a list
  **[our call]**:
  1. `gate retire --export` on the leaving machine verifies its log and
     writes the id of every signature the log says it made, and the last
     `seq` of each key's advisory chain;
  2. the root signs `retire_key {kid, through_seq, list_sha256}` for each
     key (the service key has no list);
  3. the list goes into the feed as `retired/<kid>.json`.

  Afterwards a signature by that key is accepted only if its id is on the
  list, and the certificate's dates no longer matter for it: the root
  vouches for the list and the key can add nothing to it. A machine whose
  log is lost cannot be retired; its keys are revoked and what is still
  needed is signed again. External keys are renewed, left to lapse or
  revoked; the owner has no log of what they signed.
- **Rotation.** Only after a compromise, or to change suite **[user]**: new
  keys, and the old ones revoked. A machine that moves gets new keys and its
  old ones are retired; keys and logs do not migrate.
- **Revocation.** A root advisory `revoke_key`. **Only revocation kills
  signatures [user]**: a revoked key's signatures are refused whatever date
  they carry and whatever list they are on. There is no un-revoking.
- **Root backup [user].** `gate root backup` re-wraps the root onto a second
  device, kept elsewhere, with a fresh salt and a passphrase typed for it.
  Either device serves every `gate root` command. They take turns at the
  yearly renewal, so a dead copy is noticed within a year. **[our call]**
- **Root rotation.** A `rotate_root` advisory signed by the old root, with
  the new root's signature inside it; then a new backup.
- **Loss or theft of the root.** One device lost: make a new backup from the
  other, and rotate the root if the lost one's passphrase may be known.
  **[our call]** Both lost, or one stolen with its passphrase: no statement
  can replace the root, since that would be the open door. A person re-roots
  each machine by hand (`gate enroll --reroot`, at a terminal, typing the
  new root's fingerprint).

### 6.6 Formats

All carry `v`, `type`, `issuer`, `sig`; objects from machine keys also carry
`cert`, any current certificate of the issuer.

| type | fields |
|---|---|
| `cert` | `serial`, `kid`, `suite`, `pub {ed25519, mldsa}`, `machine`, `role`, `not_before`, `not_after` |
| `sig` | `purpose` (`code`, `provenance`), `basis` (`authored`, `inspected`), `subject`, `signed_at` |
| `advisory` | `seq`, `prev`, `issued_at`, `expires_at` (null only from the root), `action`, `args` |
| `manifest` | `machine`, `gate_version`, `mode` (`release`, `dev`), `code_digest`, `policy_digest`, `trust_digest`, `seqs {kid: seq}`, `log_tip {seq, hash}`, `platform`, `issued_at` |
| `wrapped-key` (not signed) | `kid`, `suite`, `role`, `kdf {alg, version, salt, t, m_kib, p}`, `aead {alg, nonce}`, `ct` |

- A renewed `cert` repeats `kid`, `suite`, `pub`, `machine` and `role` and
  changes only `serial` and the dates.
- A `sig` subject is `{"kind": "file", "name", "size", "sha256"}` or
  `{"kind": "bundle", "files": [{"path", "size", "sha256"}]}`. A signature
  lives beside its file as `<name>.gsig`, or in the gate's store under its
  digest.
- A retirement list, `retired/<kid>.json`, is a sorted list of signature
  ids; `list_sha256` in the root's `retire_key` is the digest of the file.
- A log entry: `seq`, `ts`, `prev`, `event`, `boundary`, `direction`, `kind`,
  `subject`, `sha256`, `size`, `verdict`, `reasons`, `actor`, `sig_id`,
  `detail`. `sig_id` is set for every signature made or checked;
  retirement lists are built from it. `prev` is the SHA-256 of the previous
  entry's canonical bytes; the first entry's is the service key's `kid`.

## 7. Advisories and the feed

### 7.1 Who may sign what

The rule is the user's: a daily key only tightens, and within bounds
**[user]**. A machine's advisory names one specific thing, never a class.

| action | args | root | sign key, by hand | service key, automatic |
|---|---|---|---|---|
| `block_hash` | `sha256`, `evidence`, `claimed` | yes | yes | only on evidence E1 (§7.2); binds code only |
| `quarantine_name` | `name` or `glob` | either | `name` only: an exact file name with no `*`, `?` or `[`, compared case-insensitively after NFC normalisation | no |
| `quarantine_literal` | `hex` (bytes to find in content) | yes | 16 bytes to 4 KiB | no |
| `raise_min_suite` | `suite`, from the list shipped in the code | yes | capped in the fold (§7.3) | no |
| `revoke_self` | — | — | yes | yes |
| `revoke_key` | `kid`, `through_seq` | yes | no | no |
| `retire_key` | `kid`, `through_seq`, `list_sha256` | yes | no | no |
| `cancel` | `ids`, or `issuer` and `through_seq` | yes | no | no |
| `set_policy` | the whole policy (§12) | yes | no | no |
| `release`, `revoke_release` | §10 | yes | no | no |
| `rotate_root` | new public key, its signature | yes | no | no |

Everything that opens the gate needs the root **[user]**. The details
around that rule are **[our call]**:

- **The service key signs only what the gate signs unattended.** The user
  chose bounded tightening for the daily key. We give the bounded set to the
  sign key, whose passphrase the user asked for on advisories made by hand.
  Nothing unattended ever produces a name, a literal or a suite raise, so
  that authority on the passphrase-less key would serve only a thief. This
  narrows the wording of the user's answer, and the user confirmed it at
  approval **[user]**.
- **A machine's block never outranks another key's accepted code
  signature** (rule 2). Only the root stops signed code. A sign key may
  block what its own machine signed: that withdraws its own word.
- **A key revokes only itself.** Otherwise one stolen key could revoke every
  other and stop all work until the root came.
- **A machine's advisory lives at most 30 days**: `expires_at` is at most
  `machine_advisory_days` after `issued_at`, which must lie inside one of
  the issuer's certificates and not in the future. The owner renews by hand;
  an automatic block is issued again when its evidence recurs; only the root
  makes one permanent.
- **`tighten_policy` is removed.** No policy key has a direction a machine
  can safely tighten for the whole fleet: shorter lifetimes loosen as much
  as they tighten, a stricter stale-feed rule halts offline machines, and
  the rest act on whole classes of files. Policy changes only by the root's
  `set_policy`; a machine may be stricter for itself in `config.toml` (§12).
- **`raise_min_suite` from a machine has no effect in this version**: every
  machine and external key is `mldsa65`, the floor. The rule waits for the
  day a weaker suite is being retired.
- **Advisories carry data from closed lists, never code, regular
  expressions, free text or new algorithms.** `evidence` is a code
  (`false_signature`, `manual`); `claimed` is the digest a false signature
  named, or null. The owner's typed reason stays in the local log.

### 7.2 What creates a machine's advisory [user]

The user's answer: automatically only on conclusive evidence, and by hand
with the passphrase key. Guesses do not spread.

**Automatic.** One kind of evidence, fixed in the code **[our call]**; its
blocks bind code only, as the user confirmed at approval **[user]**:

- **E1, a false code signature.** Bytes arrive with a false signature (§6.5)
  that is used or presented as a code signature: at `gate run`, or as a
  `.gsig` with purpose `code` at `gate in` or the inbox. For a bundle, E1
  covers each file that does not match.
- **The response:** the service key signs `block_hash` of the arriving bytes
  for 30 days. It binds code only (rule 2): those bytes are denied at
  `gate run` on every gate, and `gate sign` shows the block first.
- **Not issued** when this gate holds an accepted signature for the bytes or
  a local release of them, or while a block of the same digest, from any
  issuer, has more than 10 days left. So a block lives while its evidence
  keeps arriving, not while the bytes do.
- **Capped** at 20 per machine per UTC day. The issuing gate stops there and
  alerts; every other gate ignores an issuer's advisories past the first 20
  with the same `issued_at` day.
- **Nothing else creates one:** no built-in document rule, threat-list
  match, secret finding, self-check failure or feed rollback, and no false
  signature on a document. Those quarantine or alert where they happen.

**Why so narrow.** E1 proves that a claim about some bytes is false, not
that the bytes are hostile, and the sender chooses both the bytes and the
signature. Anyone holding one genuine signature of the owner's can attach it
to a copy of any file. If the response could quarantine documents or stop
signed code, that person could block the owner's own files on every machine,
and their arrival would keep the block alive: the evolve-4 trap. So an
automatic block changes only what was already closed. Unsigned code does not
run without the owner, signed code outranks the block, and documents are
untouched. A false one costs the owner one extra confirmation and never
needs the root. The gain is small and real: bytes once seen under a false
signature are refused at the door everywhere and marked when inspected.

**By hand [user].** `gate advise` (§8), with the sign key's passphrase. This
is how a hostile document, a name or a literal reaches the other machines.

### 7.3 The fold

The effective policy is a fold over the active advisories. An advisory is
active when all of these hold **[our call]**:

1. both signatures verify under a certificate of its issuer that chains to
   the root, and its chain is unbroken up to it (§7.5);
2. its action and arguments are within the bounds of its issuer's role
   (§7.1), including the dates and the daily cap;
3. it has not expired;
4. no root `cancel` names its id, or its issuer with a `through_seq` at or
   above its `seq`;
5. if its issuer is revoked or retired, its `seq` is at or below that
   statement's `through_seq`.

**A revoked or retired issuer's tightenings stay in force until they
expire.** Revocation and retirement stop a chain at `through_seq`; they do
not erase it. So a thief cannot withdraw a machine's countermeasures by
revoking its key, and retiring a machine removes nothing. The root command
fills in `through_seq` from the feed, and the owner may lower it to cut off
what a thief published; `revoke_self` ends its chain at its own `seq`. The
root removes what remains with `cancel`. A lapsed issuer's advisories run to
their own expiry.

The result does not depend on order. Blocks, names and literals are unions.
The minimum suite is the higher of the root's value and the machines'
highest raise, the latter capped at the weakest suite among live `sign` and
`external` certificates, so no live key is locked out. An advisory that
fails 2 or 5 is ignored with an alert and keeps its place in the chain.

### 7.4 The feed repo [our call]

A separate private repo, `tesseract-gate-feed`, cloned into the gate's home:

```
root.pub.json                      # for reading; the trust anchor is the local pin
certs/<kid>/<serial>.json
advisories/<issuer-kid>/<seq>.json # seq as 8 digits
retired/<kid>.json
manifests/<service-kid>/<issued_at>.json
reports/<machine>/<YYYY-MM-DD>.md
```

Each issuer writes only its own directories, so pushes merge without
conflict. `certs/` and `retired/` are written where the root is used.

### 7.5 Sequence, replay, rollback

Each issuer's advisories form a chain: `seq` rises by one and `prev` is the
digest of the one before. A gate remembers, per issuer, the highest `seq` it
applied and its digest. On `gate feed pull` it refuses, keeps its state and
alerts when a chain is shorter than remembered (rollback) or differs at a
known `seq` (fork). A gap stops that issuer's chain at the gap. An advisory
seen twice changes nothing.

### 7.6 Staleness

If the newest validly signed time in the feed is older than
`max_feed_age_days` (default 7), `gate status` warns and an alert is queued.
The gate does not deny for it by default, since a moved or offline machine
must still work; the root can set `stale_feed` to `deny_code`. **[our call]**

## 8. Commands

Exit codes: 0 allowed or done; 20 denied; 21 quarantined; 22 the owner is
needed but there is no terminal; 23 the gate is unhealthy; 2 usage. `--json`
prints the decision. Commands beyond the user's list are **[our call]**:
`gate root …`, `gate advise`, `gate retire`, `gate quarantine …`,
`gate hook install`, `gate update`.

- **`gate init --root-dir DIR`** makes the root key on the device and prints
  its fingerprint to write down. It refuses a `DIR` on the same volume as the
  home directory unless forced. It pins the root's public key in the gate's
  home.
- **`gate enroll`** makes the machine's two keys and a certification request.
  With `--root-dir` it certifies at once; otherwise `gate root certify
  REQUEST` runs where the root is and `gate enroll --install CERTS` finishes.
  The person confirms the root fingerprint at a terminal.
- **`gate root …`** are the only commands that open the root key. Each takes
  `--root-dir`, asks for the passphrase and logs what it signed.
  - `certify REQUEST` signs first certificates; `certify --renew [KID… |
    --all]` renews from the feed and refuses a revoked or retired key.
  - `advise` signs any advisory, with or without expiry. For `revoke_key`
    it shows the key's chain and proposes `through_seq`.
  - `retire REQUEST` takes the file from `gate retire --export`, signs the
    `retire_key` statements and writes the list.
  - `release` (§10).
  - `backup --to DIR2` re-wraps the root onto the second device, reads it
    back and checks its `kid`. A `DIR2` on the home volume is refused.
  - `check` unwraps a copy and confirms its fingerprint; it signs nothing.
- **`gate run [--with INTERPRETER] FILE [ARGS…]`** checks `FILE` as incoming
  code and runs it on `allow`, with the child's exit code. With a bundle
  signature, every listed file must match and `FILE` must be listed. The
  bytes run must be the bytes verified; how is **[builder]**. Unsigned, at a
  terminal, it offers the inspect flow; otherwise it exits 22. Blocked bytes
  are denied, with the way forward printed.
- **`gate sign FILE… | --bundle DIR`** signs code with the sign key
  (`basis: authored`). **`gate sign --inspect FILE`** is the "inspect, then
  sign now" path **[user]**: it shows the digest, size, type and threat-list
  result, pages the content (a binary is described, not shown), then asks the
  owner to type the first 8 characters of the digest and the sign key's
  passphrase. The signature carries `basis: inspected`; the log and the daily
  report list every one. It never runs without a terminal. Both forms
  refuse bytes the root has blocked; for bytes under a machine's block they
  show the evidence, the issuing machine and the date, and ask for the whole
  digest. **[our call]**
- **`gate in FILE…`** checks each file as an incoming document: digest, log,
  threat lists; a suspicious file moves to quarantine. Incoming code is
  accepted as data and still needs a signature to run. A `.gsig` beside a
  file is checked and its signer logged. A false one is suspicious, and E1
  if it claims code. One from a revoked key, or from a retired key and not
  on its list, is suspicious. One from an unknown or lapsed key is logged as
  untrusted and the file is treated as unsigned.
  **`gate in --watch`** does the same for a watched inbox directory, moving
  clean files to `accepted/`. It runs in the foreground; sample launchd and
  systemd units are documented, never installed by the gate. **[our call]**
- **`gate out FILE… [--to DIR]`** scans each file for secrets (§9). A
  stopping finding ends with exit 20 and names the rule and line, never the
  secret. A clean file gets a provenance signature beside it.
- **`gate advise block FILE|SHA256 | name NAME | literal HEX | min-suite
  SUITE`** publishes one bounded advisory by hand (§7.1): at a terminal,
  with a typed reason and the sign key's passphrase, after printing what it
  will bind. `--renew ID` issues one of this machine's advisories again for
  30 days; it is signed by hand, so a renewed automatic block binds as a
  manual one. `revoke-self` signs `revoke_self` with both of the machine's
  keys, after a typed confirmation.
- **`gate retire --export FILE`** verifies the log and writes the retirement
  request (§6.5). It changes nothing by itself.
- **`gate feed pull`** fetches the feed, verifies it (§7.5), applies
  advisories and root statements, installs renewed certificates, and
  compares manifests (§11). **`gate feed push`** publishes this machine's new
  advisories, its manifest and, with `--report`, the daily report.
- **`gate attest`** writes and prints this machine's manifest; `--check`
  compares the others'.
- **`gate status`** shows health, each key's standing and expiry, feed age,
  policy, active advisories by issuer, today's automatic count, queued
  alerts, quarantine count, and whether the gate runs from a release.
- **`gate log verify`** recomputes the chain and compares it with every
  manifest this machine has published.
- **`gate quarantine list | show | release | purge`**. A file held by a root
  advisory cannot be released until the root cancels it. A file held by a
  machine's advisory, a built-in rule or its `.gsig` can be released by
  the owner on this machine, with the sign key's passphrase and the typed
  digest. The release is logged and alerted, and holds for that digest on
  this machine only. So no release needs the root unless the root made the
  block. Nothing is purged automatically. **[our call]**
- **`gate hook install [REPO]`** writes a `pre-push` hook that calls
  `gate hook pre-push`; it refuses to overwrite a hook it did not write.
- **`gate update`** (§10).

**The pre-push hook [our call]** reads the refs git gives it, lists the
commits the remote does not have, and scans the lines each commit adds and
the names of the files it adds, so a secret added and removed again is still
found. A stopping finding blocks the push and prints the override command. A
deleted branch passes. An unhealthy gate blocks. It signs nothing: commits
are already made. One log entry is written per push.

## 9. Checks

**Secret scan.** Rules ship in the code, so they are covered by the release
signature. Each has an id, a severity (`stop` or `warn`) and test vectors.

- `stop`: private key blocks (PEM, OpenSSH, PGP); the gate's own key files;
  cloud and service tokens with a fixed shape (AWS, GitHub, Google, Slack,
  Stripe, Anthropic, OpenAI); service-account JSON; credentials in a URL;
  wallet private keys and seed phrases; key-file names (`id_ed25519`, `.env`,
  `*.pem`, `*.p12`, `.netrc`).
- `warn`: `password = …` style assignments, JSON web tokens, long
  high-entropy strings.
- Zip-family and tar files are read in memory one level deep, with size and
  count limits. Anything else that cannot be read (PDF, encrypted archives,
  files over the limit) is reported as `opaque`.
- **False positives.** No inline "allow" markers: whoever writes the secret
  could write the marker. The owner overrides one finding with
  `gate out --override FINDING`, at a terminal, with a typed reason and the
  sign key's passphrase. The override is logged and stored as a keyed hash of
  the rule and the matched text, valid on that machine only. A finding of the
  root key cannot be overridden. **[our call]**

**Threat lists.** Blocked digests, names, globs and content literals come
from advisories. Built-in rules flag what a document should not be: an
executable or script under a document's name, a double extension,
macro-enabled office files, direction-override characters in a name. No
public feeds in this version. **[our call]**

**Quarantine.** `quarantine/<year>/<sha256>/payload` (mode 0400, no name or
extension, so nothing opens it by accident) and `meta.json`: `sha256`,
`size`, `original_name`, `original_path`, `received_at`, `boundary`,
`reasons`, `rule_ids`, `advisory_ids`, `log_seq`.

## 10. Install and update

- **Install:** `uv tool install WHEEL` or `pipx install WHEEL`, by a person.
- **A release** is a root advisory `release`: `version`, `artifacts [{name,
  size, sha256}]`, `files {path: sha256}`, `code_digest`, `requires [{name,
  version}]`. Releasing is the strongest loosening there is, so only the root
  signs it, on the owner's machine; CI holds no key. **[our call]**
- **Where wheels live.** A release's wheel is published as a GitHub release
  of the private feed repository, never as a release of the Tesseract
  repository: Zenodo archives every published Tesseract release with a DOI,
  and a gate release must not become a version of the research record.
  **[our call]**
- **`gate update`** pulls the feed, takes the highest release that is not
  revoked, downloads the wheel with `gh release download`, checks it against
  the release statement using the *installed* gate, and reinstalls. It never
  runs by itself, and it refuses a lower version.
- **First install on a new machine** has no gate to check with: the person
  compares the wheel's digest with the release statement and the root
  fingerprint with the one written down. The spore verifier (§16) is meant to
  close this gap.

## 11. Guarding itself

**At every start** the gate checks: its installed files against the release
statement for its version; its dependencies' versions; that ML-DSA is
available; that its home is mode 0700, its keys 0600 and owned by the user;
that the pinned root matches; that the log's last entry matches its
remembered tip; that the clock is not behind the last entry. On failure it is
*unhealthy*: every check denies (exit 23) and an alert is queued; `status`,
`log verify` and `attest` still work. The trust state is always recomputed
from signed objects, so editing a cache changes nothing. A checkout without a
release statement runs in `dev` mode, says so everywhere, and attests as
`dev`.

**The log** is append-only and hash-chained; its tip is in every manifest
pushed to the feed, so truncation or rewriting on one machine is visible from
the others. **[our call]**

**Mutual attestation [our call].** On `gate feed pull`, each gate compares
the others' manifests with the root-signed releases. A wrong `code_digest`, a
revoked release, `dev` mode, or a different policy at equal sequence numbers
opens an issue. A gate can lie about itself, so this catches drift and
accidents, not a careful attacker.

**Alerts [our call].** `gh issue create` in the feed repo, so they reach the
owner's phone:

- a quarantine, a quarantine release, an override;
- a false signature; a signature from a revoked key, or from a retired key
  and not on its list;
- every advisory this machine issues, automatic or by hand; the daily cap
  reached;
- an advisory in the feed that is out of bounds or past its issuer's
  `through_seq`; a machine's advisory that matched more than 10 different
  files in a day;
- a certificate within 30 days of expiry; a lapsed key;
- a rollback or fork, an unhealthy gate, an attestation mismatch.

An alert never carries content or a secret; repeats are merged; with no `gh`,
alerts wait in the home and show in `gate status`. Issues inform people. No
gate ever acts on one. The daily report (`reports/<machine>/<date>.md`) lists
decisions by verdict, every inspected signature, override, release and
advisory issued, the feed's age and key expiries. Reports and alerts name
files, never content; with `redact_names` they give digests instead of names.

## 12. Configuration

One home, `~/.tesseract-gate/` or `$GATE_HOME`: `config.toml`, `trust/`,
`keys/`, `feed/`, `log/`, `quarantine/`, `inbox/`, `sigs/`. **[our call]**

- `config.toml` holds local facts only: the machine's label, the feed's
  remote, inbox and quarantine paths, interpreters for `gate run`, scan size
  limits, whether alerts are sent, and `redact_names`. It can make this gate
  stricter, never looser: it may set a stricter local value for `min_suite`,
  `max_feed_age_days`, `stale_feed`, `opaque_out` and `unknown_document`
  (the keys with a strict direction), and it may set `redact_names`, which
  only hides.
- Security policy comes from the root's `set_policy`: `min_suite`,
  `max_feed_age_days` (7), `stale_feed` (`warn`), `opaque_out`,
  `unknown_document`, `cert_days` (365), `cert_warn_days` (30),
  `machine_advisory_days` (30), `advisory_renew_days` (10),
  `auto_advisories_per_day` (20). Defaults ship in the code. No machine
  advisory changes a policy key.
- The bounds on machine advisories (no wildcard, 16 bytes to 4 KiB, the
  suite cap, code-only automatic blocks) are in the code, not in policy.

## 13. Sub-projects 2 and 3

An adapter turns an event at its boundary into a `Request`, calls
`Gate.check`, and acts on the `Decision`. It adds:

- a `boundary` name and its `kind`s (`agent`: `prompt`, `tool_call`,
  `tool_result`; `net`: `http_request`, `http_response`);
- checkers: `check(request, state) -> tuple[Finding, ...]`, registered per
  kind and shipped in the release;
- the action it takes on each verdict (a Claude Code hook's exit code; a
  proxy's 403).

An adapter cannot add a verdict, skip the log, or return `allow` by itself.
The core must not need to change for them: `decide` knows no boundary by
name. A new kind of evidence for automatic advisories is a change to the
closed list in §7.2 and ships in a root-signed release. Streamed content for
the proxy is left to sub-project 3.

## 14. Testing

- **Standard vectors through the library**: ACVP ML-DSA-65 and -87 signature
  verification, RFC 8032 (Ed25519), RFC 9106 (Argon2id), RFC 8439
  (ChaCha20-Poly1305). They test that the wrapper calls the library
  correctly.
- **Hybrid**: a signature with either half wrong, missing or swapped fails.
- **Never-raise properties** (Hypothesis): arbitrary bytes and JSON into
  every parser, every verifier, `decide` and `Gate.check`. Named cases:
  `3.0` and `True` where an integer is due, a missing signature, an extra
  field, a duplicate key, deep nesting, oversized input.
- **A tamper test for every signed field**, generated from the schema table:
  change one field of one object, and verification must fail.
- **Key standing**: a signature verifies after its key is renewed; a lapsed
  key is refused as untrusted and works again once renewed; a backdated
  `signed_at` changes nothing; a retired key's listed signature is accepted
  after its certificate expires and an unlisted one is not; a list that does
  not match `list_sha256` is refused; a revoked key fails even when listed.
- **Who may sign what**, one test per cell of the §7.1 table: a service key
  signing a name, a literal or a suite raise; a service or root key signing
  code (false, and E1); a sign key signing a glob, a
  15-byte literal, a 31-day advisory, a null expiry or a root-only action;
  any key revoking another.
- **Automatic advisories**: E1 from a forged signature, from a genuine
  signature on other bytes, and from one bundle file; none for a document's
  false signature, a name rule, a threat-list match or a secret; none when
  an accepted signature or a local release exists; none while a block has
  more than 10 days left; the cap at the issuer and at the receiver.
- **Poisoning**: a signed script paired with another file's signature still
  runs on every gate; a copy of an unsigned document sent under a false
  signature is blocked nowhere else; the bytes' arrival alone never renews
  a block; an automatic block changes no document verdict; a manual block
  gives way to another machine's code signature and not to its own; no
  block gives way to a provenance signature.
- **The fold**: order independence as a property; a revoked issuer's
  advisories stay up to `through_seq` and are refused above it; the same for
  retirement and `revoke_self`; `cancel` by id and by issuer; an advisory
  dated outside its issuer's certificates; the suite cap.
- **The feed**: replay, an expired advisory, rollback to an older commit, a
  fork, a gap, a loosening signed by a machine key.
- **End to end** in a temporary home and repository: init, enroll, sign,
  `run` (signed, unsigned, tampered, revoked, blocked), `in` (clean, blocked,
  suspicious, each `.gsig` case), `out` (clean, secret, override), `advise`
  and `--renew`, quarantine release (machine-held, root-held), retire,
  certificate renewal, root backup and check, pre-push (a clean push, a
  secret, a secret added then removed, a deleted branch).
- **Secret rules**: each rule's must-match and must-not-match vectors.
- **Self-check**: a changed file, wrong permissions, a truncated log.
- **Reports and alerts**: no content in any; `redact_names` leaves no name.
- CI on macOS and Linux. Test keys use light Argon2 parameters through a
  test-only hook, not through configuration.

## 15. Left to the builder [builder]

- pyca's exact ML-DSA calls, the private key's serialisation, and whether to
  use ML-DSA's context string in addition to the prefix.
- How `gate run` runs exactly the bytes it verified, on each OS.
- Polling or OS file events for the inbox; log rotation; the cache.
- Calibrating Argon2id above the floors; the secret rules' exact expressions
  and limits; reason codes; output wording.
- Whether the service key can live in the OS keychain.
- The certificate serial scheme; the tolerance for a clock that runs ahead.
- The size limit and reading of a retirement list, which may pass 1 MiB.
- How a local quarantine release is stored (as overrides are, or otherwise).
- The exact NFC and case-folding calls for names; how alerts are merged.
- How `gate root` reaches the feed from wherever the root device is plugged.
- The order of the work and its milestones.

## 16. Later: the spore verifier [user]

A single-file, pure-Python, verify-only program: it checks a release or an
advisory with no dependency, so a bare machine can verify the gate before
installing it. It is outside this document's build. The formats above are
kept simple enough for it: canonical JSON, two signatures, one fixed prefix.

## 17. Decisions

### Decided by the user after the builder check [user]

1. **What creates an advisory: strong evidence, and by hand.** Here: one
   automatic trigger, a false code signature, and `gate advise` with the
   sign key's passphrase. Name rules and other guesses never spread (§7.2).
2. **The daily key tightens within bounds.** Here: no wildcards, literals of
   16 bytes to 4 KiB, a suite raise capped at the weakest live key, 30 days
   at most (§7.1).
3. **Yearly renewal.** Here: the root re-certifies the same key each year;
   keys change only after a compromise; a replaced machine's keys are
   retired and their earlier signatures stay valid; only revocation kills
   signatures (§6.5).
4. **A root backup on a second device.** Here: `gate root backup` and
   `gate root check`; either device serves (§6.5).

### Confirmed by the user at approval [user]

5. **The passphrase-less service key signs only automatic blocks; the
   bounded tightenings need the sign key's passphrase.** This reads answer 2
   more narrowly than its wording: the machine keeps every bounded power,
   and a thief of the unattended key gets none of them (§7.1).
6. **Automatic blocks cover code only.** The trigger is a false code
   signature; the block stops those bytes from running unsigned and nothing
   else. A tampered document reaches the other machines only by hand, so no
   one can get a copy of the owner's unsigned document quarantined
   everywhere (§7.2).
7. **Where it lives.** After approval the user moved the gate into the
   Tesseract repository as its own project under `gate/`: the code is
   public, the keys and the advisory feed stay private.

### Our calls, open to the user's veto [our call]

Most important first.

1. **A machine's block gives way to another key's valid code signature**,
   never to a provenance signature, and a file held only by machines'
   advisories is released locally with the passphrase. Only the root stops
   signed code (§6.3, §8).
2. **A revoked or retired key's tightenings stay until they expire**, cut at
   `through_seq`; the root cancels the rest (§7.3).
3. **`tighten_policy` is removed**; policy changes only by the root (§7.1).
4. **Retirement freezes a list** from the leaving machine's log; a listed
   signature outlives its certificate; a lost log means revocation; external
   keys cannot be retired (§6.5).
5. **A lapsed key is suspended**, not condemned, and a machine's advisory
   must be dated inside its issuer's certificate (§6.5, §7.1).
6. **The numbers**: 20 automatic advisories a day, the 10-day renewal
   window, the 30-day expiry warning, the wide-match alert at 10 files.
7. **Root backup details**: the devices alternate at renewal; a lost device
   whose passphrase may be known means rotating the root (§6.5).
8. **Two keys per machine**: a passphrase at every `gate sign`, `gate out`,
   override, quarantine release and `gate advise`.
9. **The root's algorithm**: Ed25519 + ML-DSA-87 through pyca (§6.5).
10. **Releases signed only by the root**: every update needs a device.
11. **A stale feed warns** after 7 days and does not deny (§7.6).
12. **Reports and alerts name files**, never content; `redact_names` gives
    digests instead (§11, §12).
13. **Gate wheels are released on the private feed repository**, never as
    Tesseract releases, which Zenodo archives (§10).
