# tesseract-gate core (sub-project 1) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build tesseract-gate's core library and `gate` CLI. That means:
- hybrid-signed trust;
- the pure decision function;
- the files & code boundary on one machine;
- the signed feed that carries countermeasures between the owner's machines.

**Architecture:**
- **The pure core** turns signed objects and measured facts into a decision. It runs `schema` → `crypto` → `trust` → `advisory` → `checks` → `decide`.
- **A thin shell** does everything else: `gate`, `log`, `home`, `feedfiles`, `feed` and the CLI adapters.
  - It measures files, loads state, and logs every decision before acting.
  - It is the only code that touches the disk, git or gh.
- **The work comes in three parts, each ending in a PR:**
  - A, the trust core: a library;
  - B, one machine: the CLI without sync;
  - C, the fleet: sync, countermeasures, retirement, attestation, alerts and releases.

**Tech Stack:**
- Python ≥ 3.11;
- `cryptography` ≥ 51 (Ed25519, ML-DSA-65/87, ChaCha20-Poly1305) and `argon2-cffi` ≥ 25.1;
- pytest + Hypothesis, built with hatchling;
- GitHub Actions on Ubuntu and macOS;
- `git` and `gh` as external programs.

**Spec:** `docs/superpowers/specs/2026-12-16-tesseract-gate-core-design.md` (at the Tesseract repository root), approved 2026-12-16. §-numbers below point into it. Before your first task, read §6–§12; read your task's sections in full.

**Where the code lives [user].** The gate is its own Python project inside the public Tesseract repository, in `gate/`. Every path in this plan is relative to `gate/`, and every command runs from `gate/`, with two exceptions that live at the repository root: the CI workflow `.github/workflows/gate.yml` and the spec and plan under `docs/superpowers/`. Tesseract's own code, tests and CI (`tests.yml`, which runs `unittest discover -s tests` at the root) are never touched.

**Branches:**
- Part A works on `gate-a`, cut from Tesseract's `master`; its PR also carries the spec and this plan into `master`.
- Parts B and C start from `master` once the previous part's PR has merged, as `gate-b` and `gate-c`.

## Global Constraints

**Python and dependencies**
- Python ≥ 3.11 (`requires-python = ">=3.11"`).
- Runtime dependencies are exactly `cryptography>=51` and `argon2-cffi>=25.1`.
- Test extras are `pytest>=8` and `hypothesis>=6`.
- Nothing else at runtime: no `packaging`, no `tomli` (use `tomllib`), no `watchdog`.
- Local test runs, from `gate/`. Homebrew Python refuses pip, so create the environment once and run every test command through it:

  ```bash
  uv venv .venv && uv pip install --python .venv/bin/python -e '.[test]'
  .venv/bin/python -m pytest ...
  ```

**Cryptography and object format (§4, §6.4)**
- No home-made cryptography. Every primitive comes from pyca/cryptography or argon2-cffi. Nothing from tesseract's `immune.py` is imported or copied.
- **Canonical bytes:** `json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")`.
  - No floats.
  - Parsed input is at most 1 MiB, except retirement lists (Task 19).
- **Signed bytes:** `b"tesseract-gate/v1/" + type.encode() + b"\n" + canonical(obj without "sig" and "cert")`.
  - Ed25519 and ML-DSA must both verify.
  - ML-DSA is called with an empty context.
- **Suites, in order:** `ed25519+mldsa65` < `ed25519+mldsa87`.
  - Machine and external keys use `mldsa65`; the root uses `mldsa87`.
  - `kid` = `sha256(canonical({"suite": suite, "pub": {"ed25519": b64, "mldsa": b64}}))`, as lowercase hex.

**Values**
- Integers are checked with `type(x) is int`, so `3.0` and `True` fail.
- Times are integer UTC seconds.
- Digests are lowercase-hex SHA-256.
- Base64 is the standard alphabet, decoded strictly: `base64.b64decode(s, validate=True)`, and re-encoding must equal the input.

**Behaviour**
- Verifiers, `classify`, `fold`, `decide` and `Gate.check` never raise:
  - a verifier returns False or None;
  - any exception inside `Gate.check` becomes `deny` with reason `internal_error`.
- Every decision is logged before it is acted on. An `allow` that cannot be logged becomes `deny` with reason `log_failed`.
- **Exit codes:**

  | code | meaning |
  |---|---|
  | 0 | allowed, or done |
  | 20 | denied |
  | 21 | quarantined |
  | 22 | the owner is needed but there is no terminal |
  | 23 | the gate is unhealthy |
  | 2 | usage error |

- Logs, alerts, reports, advisories and terminal output never contain file content or a matched secret. A finding is shown only by its rule, its location and a 16-hex keyed id.
- The gate never copies itself, never installs a service and never resists uninstall. Nothing runs unless a person starts it.
- Network access goes only through `git` and `gh`, and only to the owner's repositories.
- English everywhere.

**Keys and passphrases**
- **Argon2id profiles:**

  | key | t | m | p |
  |---|---|---|---|
  | root | 4 | 1 GiB (1048576 KiB) | 4 |
  | sign | 3 | 256 MiB (262144 KiB) | 4 |
  | floor (refused below this) | 3 | 64 MiB (65536 KiB) | — |

- Tests lower these only through the `fast_kdf` fixture (Task 3), never through config or the environment.
- A new passphrase needs at least 20 characters, or at least 6 whitespace-separated words.
- **Fingerprint confirmation:** the person types the first 16 hex characters of the shown fingerprint, which is the root `kid` or the request digest. A mismatch is a usage error (2) and writes nothing.

**Policy and bounds (§7, §12)**
- **Policy defaults:**

  | key | default |
  |---|---|
  | `min_suite` | `"ed25519+mldsa65"` |
  | `max_feed_age_days` | 7 |
  | `stale_feed` | `"warn"` |
  | `opaque_out` | `"allow"` |
  | `unknown_document` | `"allow"` |
  | `cert_days` | 365 |
  | `cert_warn_days` | 30 |
  | `machine_advisory_days` | 30 |
  | `advisory_renew_days` | 10 |
  | `auto_advisories_per_day` | 20 |

- **Bounds fixed in code, not in policy:**
  - a machine's `quarantine_name` is an exact name with no `*`, `?` or `[`;
  - a machine's `quarantine_literal` is 16–4096 bytes;
  - a machine's `raise_min_suite` is capped at the weakest live `sign` or `external` suite;
  - automatic blocks bind code only;
  - clock skew is tolerated up to 300 s.

**Commits**
- Use conventional prefixes: `feat:`, `test:`, `docs:`, `ci:`, `fix:`.
- No AI attribution and no co-author lines.

## Decisions this plan makes

The spec leaves these to the builder (§15). This plan settles them.

**Crypto and storage**
- **Private keys** are stored as seeds: Ed25519 as 32 raw bytes, ML-DSA as its 32-byte seed (`private_bytes_raw()` / `from_seed_bytes()`). The ML-DSA context is empty; the `tesseract-gate/v1/<type>\n` prefix separates domains.
- **The service key** stays a 0600 file; there is no OS keychain.
- **Certificate serials** are `secrets.token_hex(16)`.
- **No log rotation and no trust cache.** State is recomputed from signed objects on every start.
- **Retirement lists** are read with a 64 MiB limit. The digest is checked against `list_sha256` before parsing.
- **Local signed objects.** Quarantine releases and overrides are signed by the sign key and kept under `trust/local/`; editing one invalidates it.
- **Names** are normalised as `unicodedata.normalize("NFC", name).casefold()`.

**`gate run`**
- It reads the file, or every file of its bundle, exactly once and verifies those bytes.
- It writes them into a fresh private directory, `$GATE_HOME/run/<token_hex(8)>/`: the directory 0700, the files 0500, bundle paths preserved.
- It executes that copy:
  - the working directory is unchanged;
  - `GATE_RUN_ORIGINAL` is set to the original absolute path.
- A script that imports unsigned neighbours must be signed as a bundle.

**Signature files**
- A bundle signature is `DIR/.bundle.gsig` and is excluded from its own list.
- To find a signature, `gate run` looks, in order:
  1. beside the file, at `FILE.gsig`;
  2. at the nearest ancestor `.bundle.gsig` (at most 8 levels up) that lists the file;
  3. in the store, at `sigs/<sha256>/`.

**Inbox and alerts**
- The inbox is polled every 2 s. A file is taken once its size and mtime are equal on two polls.
- Alerts are queued as files under `alerts/queue/`. They are sent through `gh issue create` whenever a command ends, and merged by key (kind + digest) within 24 h.

**Root commands**
- `gate root …` commands run on the machine where the root device is plugged in, and use that machine's feed clone. They pull first and push at the end.
- **Root rotation (§6.5) is one command, `gate root rotate`.**
  - The old root signs `rotate_root`.
  - The new root renews every live certificate.
  - Both go out in the same push.
  - Afterwards, certificates signed by the old root are no longer accepted. Without trusted time, this is the only way to stop a lost old root from issuing new certificates.

**API and releases**
- `decide` takes the facts the gate measured (digest, size, findings, bundle digests) as a separate argument: `decide(request, facts, state, now)`. That keeps it pure while files stream.
- **Release versions** match `^\d+\.\d+\.\d+$` and are compared as integer tuples.
- **Wheels are published as GitHub releases of the private feed repository** (config `release_repo`, by default the feed repository named by `feed_remote`), never as releases of the Tesseract repository: Zenodo archives every published Tesseract release with a DOI (spec §10).
- **A release pins the exact dependency versions it was built with.**
  - The self-check compares installed versions with them.
  - `gate update` installs with them as constraints:
    - uv: `uv tool install --force --constraints FILE WHEEL`;
    - pipx: `pipx install --force WHEEL --pip-args="--constraint FILE"`.
- **A checkout runs in `dev` mode** whenever no release statement names its version.

## Review Focus

The spec implies these inputs but no spec test pins them. Most likely to bite first:

1. **A file changes between verification and execution** (`gate run`). The bytes run must be the bytes verified. Test: Task 13 `test_run_executes_verified_bytes`.
2. **Odd input reaching `gate in`/`gate out` and the log:**
   - non-UTF-8, newline, bidi or 1,000-character file names;
   - binary or empty files.

   Expect no crash, one JSON line per log entry, and names escaped. Tests: Task 14 `test_in_odd_names_and_binary`, Task 15 `test_out_odd_name_and_empty_file`.
3. **A feed clone holding a half-written or foreign file.** Expect: the issuer's chain stops at that file, and pull neither crashes nor accepts it. Test: Task 16 `test_partial_and_junk_files_do_not_break_pull`.
4. **Two gate processes appending to one log at once.** The chain must stay valid. Test: Task 9 `test_concurrent_appends_keep_chain`.
5. **A home or key file with wrong permissions, a foreign owner, or a symlink.** Expect the gate to report itself unhealthy and fix nothing silently. Tests: Task 10 `test_permission_problems`, Task 12 `test_unhealthy_reasons`.

## File map

| path | responsibility | task |
|---|---|---|
| `pyproject.toml`, `README.md`, `.gitignore`, `../.github/workflows/gate.yml` | packaging, CI | 1 |
| `src/tesseract_gate/schema.py` | canonical bytes, strict parsing, the one schema table | 1 |
| `src/tesseract_gate/crypto.py` | hybrid keys, signatures, Argon2id + ChaCha20-Poly1305 wrapping | 2, 3 |
| `src/tesseract_gate/trust.py` | certificates, key standing, signature classification | 4 |
| `src/tesseract_gate/policy.py`, `advisory.py` | policy, chains, bounds, the fold | 5 |
| `src/tesseract_gate/checks/{__init__,secrets,documents}.py`, `checks/bip39_english.txt` | findings, secret scan, document rules, threat lists | 6, 7 |
| `src/tesseract_gate/decide.py` | `decide()`, pure | 8 |
| `src/tesseract_gate/log.py` | the hash-chained log | 9 |
| `src/tesseract_gate/{clock,home,keys,prompts}.py` | time, home and config, key files, terminal prompts | 10 |
| `src/tesseract_gate/{cli,enroll}.py` | CLI; init, enroll, first certification, root backup and check | 11 |
| `src/tesseract_gate/{gate,selfcheck,feedfiles,alerts}.py` | load state, check and log; health; feed layout on disk; the alert queue | 12 |
| `src/tesseract_gate/{sigstore,runner}.py`, `adapters/files.py` | signatures on disk, exact-byte execution, sign and run | 13 |
| `src/tesseract_gate/quarantine.py`, `adapters/files.py` | `gate in`, the inbox, quarantine | 14 |
| `src/tesseract_gate/overrides.py`, `adapters/git_hook.py`, `adapters/files.py` | `gate out`, overrides, the pre-push hook | 15 |
| `src/tesseract_gate/feed.py` | git sync, chain memory, rollback and fork | 16 |
| `src/tesseract_gate/advise.py` | automatic and manual machine advisories | 17 |
| `src/tesseract_gate/rootcmds.py` | root advisories, renewal, rotation, re-root | 18 |
| `src/tesseract_gate/retire.py` | retirement export and lists | 19 |
| `src/tesseract_gate/attest.py` | manifests, mutual attestation | 20 |
| `src/tesseract_gate/{alerts,report}.py` | sending alerts, the daily report | 21 |
| `src/tesseract_gate/release.py` | release statements, release-mode self-check, `gate update` | 22 |
| `tests/factory.py`, `tests/conftest.py` | test builders and fixtures, grown task by task | 2–16 |

---

## Part A — the trust core

### Task 1: Project scaffold and `schema`

**Files:**
- Create:
  - `pyproject.toml`, `README.md` (two lines; Task 23 writes the rest), `.gitignore`;
  - `../.github/workflows/gate.yml` (at the repository root);
  - `src/tesseract_gate/__init__.py`, `src/tesseract_gate/schema.py`;
  - `tests/conftest.py`, `tests/test_schema.py`.

**Interfaces:**
- **Produces, in `tesseract_gate.schema`:**
  - **Errors and constants:**
    - `class ParseError(ValueError)`
    - `MAX_BYTES = 1 << 20`, `MAX_DEPTH = 32`, `PREFIX = b"tesseract-gate/v1/"`
    - `SUITES = ("ed25519+mldsa65", "ed25519+mldsa87")`
    - `ROLES = ("sign", "service", "external")`
    - `ACTIONS` (the 12 actions below)
    - `POLICY_FIELDS` (the policy table below)
    - `LABEL_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")`
  - **Functions:**
    - `canonical(obj: object) -> bytes`
    - `parse_strict(data: bytes, *, max_bytes: int = MAX_BYTES) -> object`
    - `validate(obj: object, type_name: str) -> dict`, which returns `obj` or raises `ParseError`
    - `validate_args(action: str, args: object) -> dict`
    - `signed_bytes(obj: dict) -> bytes`, `object_id(obj: dict) -> str` (the SHA-256 of the signed bytes)
    - `sha256_hex(data: bytes) -> str`, `b64e(data: bytes) -> str`, `b64d(value: object, *, length: int | None = None) -> bytes`
    - `is_int(x: object) -> bool`, `is_hex64(x: object) -> bool`
- **Produces, in `tesseract_gate/__init__.py`:** `__version__ = "0.1.0"`.

**The schema table.** This is the one place both producers and validators use.
- Every object carries `v` (== 1) and `type`.
- "kid" and "sha" mean 64-character lowercase hex.
- "int" means `type(x) is int` and ≥ 0.
- `?` marks an optional field.

| type | fields |
|---|---|
| `root_pin` | `suite` == `ed25519+mldsa87`, `pub {ed25519: b64 32 B, mldsa: b64 2592 B}`, `previous: [kid]` |
| `cert` | `serial` (32 hex), `kid`, `suite`, `pub {ed25519: b64 32 B, mldsa: b64 1952 B (mldsa65) or 2592 B (mldsa87)}`, `machine` (label), `role` ∈ ROLES, `not_before` int, `not_after` int > `not_before`, `issuer` kid, `sig` |
| `sig` | `purpose` ∈ {code, provenance}, `basis` ∈ {authored, inspected}, `subject`, `signed_at` int, `issuer` kid, `cert`?, `sig` |
| `advisory` | `seq` int ≥ 1, `prev` sha, `issued_at` int, `expires_at` int or null, `action` ∈ ACTIONS, `args`, `issuer` kid, `cert`?, `sig` |
| `manifest` | `machine`, `gate_version` (str ≤ 32), `mode` ∈ {release, dev}, `code_digest` sha, `policy_digest` sha, `trust_digest` sha, `seqs {kid: int}`, `log_tip {seq: int, hash: sha}` or null, `platform` (str ≤ 64), `issued_at` int, `issuer` kid, `cert`?, `sig` |
| `override` | `rule` (str ≤ 64), `keyed_hash` sha, `created_at` int, `issuer` kid, `cert`?, `sig` |
| `local_release` | `sha256` sha, `created_at` int, `issuer` kid, `cert`?, `sig` |
| `wrapped_key` | `marker`, `kid`, `suite`, `role` ∈ {root, sign}, `kdf {alg: "argon2id", version: 19, salt: b64 16 B, t: int, m_kib: int, p: int}`, `aead {alg: "chacha20poly1305", nonce: b64 12 B}`, `ct` b64 |
| `service_key` | `marker`, `kid`, `suite`, `role` == service, `seed {ed25519: b64 32 B, mldsa: b64 32 B}` |
| `cert_request` | `machine`, `made_at` int, `keys`: exactly two `{role, suite, pub}`, one with role sign and one with role service |
| `retire_request` | `machine`, `made_at` int, `keys`: 1–2 `{kid, role ∈ {sign, service}, through_seq: int}`, `sig_ids`: [sha], sorted and unique |

**Shared value shapes**
- **`sig` and `cert`** (as fields inside another object) are `{ed25519: b64 64 B, mldsa: b64}` and a `cert` object respectively.
- **`subject`** takes one of two forms:
  - a file: `{"kind": "file", "name": str 1–1024, "size": int, "sha256": sha}`;
  - a bundle: `{"kind": "bundle", "files": [{"path", "size", "sha256"}]}`, holding 1–10,000 files, sorted by path, with unique paths.
  - A path is relative and `/`-separated, with no empty, `.` or `..` part.

**Advisory `args`, by action.** Key sets are exact.

| action | args |
|---|---|
| `block_hash` | `{sha256: sha, evidence ∈ {false_signature, manual}, claimed: sha or null}` |
| `quarantine_name` | exactly one of `{name: str 1–255}` or `{glob: str 1–255}` |
| `quarantine_literal` | `{hex}`: lowercase hex, even length, 2–8192 characters |
| `raise_min_suite` | `{suite ∈ SUITES}` |
| `revoke_self` | `{}` |
| `revoke_key` | `{kid, through_seq: int}` |
| `retire_key` | `{kid, through_seq: int, list_sha256: sha or null}` |
| `cancel` | exactly one of `{ids: [sha] 1–1000}` or `{issuer: kid, through_seq: int}` |
| `set_policy` | `{policy: POLICY_FIELDS}` |
| `release` | `{version: matches ^\d+\.\d+\.\d+$, artifacts: [{name, size, sha256}] 1–10, files: {path: sha} 1–2000, code_digest: sha, requires: [{name, version}] 0–20}` |
| `revoke_release` | `{version}` |
| `rotate_root` | `{suite, pub, new_sig {ed25519, mldsa}}` |

**`POLICY_FIELDS`.** Every key is required.

| key | allowed values |
|---|---|
| `min_suite` | ∈ SUITES |
| `max_feed_age_days` | 1–365 |
| `stale_feed` | ∈ {warn, deny_code} |
| `opaque_out` | ∈ {allow, ask, deny} |
| `unknown_document` | ∈ {allow, quarantine} |
| `cert_days` | 1–3650 |
| `cert_warn_days` | 1–365 |
| `machine_advisory_days` | 1–365 |
| `advisory_renew_days` | 0–365 |
| `auto_advisories_per_day` | 0–1000 |

- [ ] **Step 1: Write the scaffold**

`pyproject.toml`:

```toml
[build-system]
requires = ["hatchling>=1.25"]
build-backend = "hatchling.build"

[project]
name = "tesseract-gate"
dynamic = ["version"]
description = "A gatekeeper that guards itself first, then what enters and leaves its system."
readme = "README.md"
requires-python = ">=3.11"
dependencies = ["cryptography>=51", "argon2-cffi>=25.1"]

[project.optional-dependencies]
test = ["pytest>=8", "hypothesis>=6"]

[project.scripts]
gate = "tesseract_gate.cli:main"

[tool.hatch.version]
path = "src/tesseract_gate/__init__.py"

[tool.hatch.build.targets.wheel]
packages = ["src/tesseract_gate"]

[tool.pytest.ini_options]
testpaths = ["tests"]
addopts = "-q"
```

`../.github/workflows/gate.yml`:

```yaml
name: gate
on:
  push:
    branches: [master]
    paths: ["gate/**", ".github/workflows/gate.yml"]
  pull_request:
    paths: ["gate/**", ".github/workflows/gate.yml"]
permissions:
  contents: read
jobs:
  test:
    defaults:
      run:
        working-directory: gate
    strategy:
      fail-fast: false
      matrix:
        include:
          - {os: ubuntu-latest, python: "3.11"}
          - {os: ubuntu-latest, python: "3.14"}
          - {os: macos-latest, python: "3.14"}
    runs-on: ${{ matrix.os }}
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: ${{ matrix.python }}
      - run: python -m pip install -e '.[test]'
      - run: python -m pytest
```

`.gitignore` (in `gate/`) covers: `.venv/`, `__pycache__/`, `*.pyc`, `dist/`, `build/`, `.pytest_cache/`, `.hypothesis/`. Tesseract's root `.gitignore` ignores `*.jsonl`, `report.md`, `runs/` and `output/` everywhere: no file this plan commits may have those names.

- [ ] **Step 2: Write the failing tests** in `tests/test_schema.py`

```python
H = "ab" * 32

def test_canonical_is_sorted_compact_ascii():
    assert canonical({"b": 1, "a": "é", "c": [True, None]}) == b'{"a":"\\u00e9","b":1,"c":[true,null]}'

def test_canonical_refuses_floats():
    with pytest.raises(ParseError):
        canonical({"x": 1.0})

@pytest.mark.parametrize("raw", [b'{"a":1,"a":2}', b'{"a":1.0}', b'{"a":1e3}', b'{"a":NaN}',
                                 b'{"a":Infinity}', b'"\xff"', b'{"a":1} x', b''])
def test_parse_refuses(raw):
    with pytest.raises(ParseError):
        parse_strict(raw)

def test_parse_size_limit():
    ok = b'"' + b"a" * (MAX_BYTES - 2) + b'"'
    assert parse_strict(ok) == "a" * (MAX_BYTES - 2)
    with pytest.raises(ParseError):
        parse_strict(ok + b" ")

def test_parse_depth_limit():
    parse_strict(b"[" * 32 + b"]" * 32)
    for depth in (33, 100_000):
        with pytest.raises(ParseError):
            parse_strict(b"[" * depth + b"]" * depth)

def test_is_int():
    assert is_int(3) and not is_int(3.0) and not is_int(True) and not is_int("3")

def test_b64d_strict():
    assert b64d("AAEC") == b"\x00\x01\x02"
    for bad in ["AAEC\n", "AA=C", "AB==", "A", 5, None]:
        with pytest.raises(ParseError):
            b64d(bad)
    with pytest.raises(ParseError):
        b64d("AAEC", length=4)

def test_signed_bytes_and_id():
    obj = {"v": 1, "type": "sig", "z": 1, "sig": {"a": 1}, "cert": {"b": 2}}
    assert signed_bytes(obj) == b'tesseract-gate/v1/sig\n{"type":"sig","v":1,"z":1}'
    assert object_id(obj) == sha256_hex(signed_bytes(obj))

def test_validate_cert_exact_fields(valid_cert):            # fixture in conftest: lengths right, contents fake
    assert validate(valid_cert, "cert") is valid_cert
    for broken in (dict(valid_cert, extra=1), {k: v for k, v in valid_cert.items() if k != "role"},
                   dict(valid_cert, v=2), dict(valid_cert, serial=valid_cert["serial"].upper()),
                   dict(valid_cert, not_after=valid_cert["not_before"]), dict(valid_cert, role="root"),
                   dict(valid_cert, machine="Laptop_1")):
        with pytest.raises(ParseError):
            validate(broken, "cert")

@pytest.mark.parametrize("bad", [1.0, True, -1, "1"])
def test_advisory_seq_must_be_int(valid_advisory, bad):
    with pytest.raises(ParseError):
        validate(dict(valid_advisory, seq=bad), "advisory")

@pytest.mark.parametrize("path", ["../x", "/abs", "a//b", "./a", "a/./b", "a/../b", ""])
def test_bundle_paths_refused(valid_sig, path):
    subj = {"kind": "bundle", "files": [{"path": path, "size": 1, "sha256": H}]}
    with pytest.raises(ParseError):
        validate(dict(valid_sig, subject=subj), "sig")

def test_bundle_files_sorted_and_unique(valid_sig):
    f = lambda p: {"path": p, "size": 1, "sha256": H}
    for files in ([f("b"), f("a")], [f("a"), f("a")]):
        with pytest.raises(ParseError):
            validate(dict(valid_sig, subject={"kind": "bundle", "files": files}), "sig")

@pytest.mark.parametrize("action,args", [
    ("block_hash", {"sha256": H, "evidence": "manual", "claimed": None, "x": 1}),
    ("block_hash", {"sha256": H, "evidence": "guess", "claimed": None}),
    ("quarantine_name", {"name": "a", "glob": "*"}),
    ("quarantine_literal", {"hex": "ABCD"}), ("quarantine_literal", {"hex": "abc"}),
    ("quarantine_literal", {"hex": "00" * 4097}),
    ("cancel", {"ids": [H], "issuer": H, "through_seq": 1}),
    ("revoke_self", {"x": 1}), ("release", {"version": "1.0"}),
])
def test_validate_args_refuses(action, args):
    with pytest.raises(ParseError):
        validate_args(action, args)

@settings(max_examples=300, deadline=None)
@given(json_values())                                          # strategy in conftest: JSON without floats
def test_validate_raises_only_parse_error(x):
    for t in ("cert", "sig", "advisory", "manifest", "wrapped_key", "cert_request", "retire_request"):
        try:
            validate(x, t)
        except ParseError:
            pass
```

`tests/conftest.py` gets:
- the `valid_cert`, `valid_sig`, `valid_advisory`, `valid_manifest`, `valid_override` and `valid_local_release` fixtures: structurally valid dicts with b64 strings of the right lengths, plus `SIGNED_TYPES = ("cert", "sig", "advisory", "manifest", "override", "local_release")`;
- `json_values()`: a recursive Hypothesis strategy of `None`, bools, ints, short text, and lists and dicts of those.

- [ ] **Step 3: Run to verify they fail**

Run: `.venv/bin/python -m pytest tests/test_schema.py -v`
Expected: collection errors (`ModuleNotFoundError: tesseract_gate.schema`).

- [ ] **Step 4: Implement `schema.py`.** Use these mechanisms:
  - **Duplicate keys:** `json.loads` with `object_pairs_hook` raising on a repeated key.
  - **Floats:** `parse_float` and `parse_constant` that raise.
  - **Depth:** an iterative walk after parsing checks it, and `RecursionError` is caught and turned into `ParseError`.
  - **Validators:** a small set of validator callables (hex64, b64 of length n, int ranges, enums, nested tables, lists).

- [ ] **Step 5: Run to verify they pass**

Run: `.venv/bin/python -m pytest -v`
Expected: all of `test_schema.py` PASS.

- [ ] **Step 6: Commit**

```bash
git add pyproject.toml README.md .gitignore src tests ../.github/workflows/gate.yml
git commit -m "feat(schema): canonical bytes, strict parsing and the schema table"
```

### Task 2: `crypto` — hybrid keys and signatures

**Files:**
- Create: `src/tesseract_gate/crypto.py`, `tests/test_crypto.py`, `tests/vectors/acvp_mldsa_sigver.json`.

**Interfaces:**
- **Consumes:** `schema.canonical`, `signed_bytes`, `b64e`, `b64d`, `sha256_hex`, `ParseError`, `SUITES`.
- **Produces:**
  - **Suite helpers:**
    - `suite_rank(suite: str) -> int`: 0 for mldsa65, 1 for mldsa87, `ParseError` otherwise.
    - `mldsa_available() -> bool`
    - `mldsa_verify(suite: str, pub: bytes, sig: bytes, msg: bytes, context: bytes = b"") -> bool`: never raises.
  - **`PublicKey`:** `@dataclass(frozen=True) class PublicKey: suite: str; ed25519: bytes; mldsa: bytes`.
    - Property `kid -> str`.
    - `to_json() -> dict`, returning `{"ed25519": b64, "mldsa": b64}`.
    - `@staticmethod from_json(suite: str, pub: object) -> PublicKey`, which raises `ParseError` on wrong lengths.
  - **`PrivateKey`:** has `.suite` and `.public: PublicKey`.
    - `@classmethod generate(suite)`, `@classmethod from_seeds(suite, ed25519_seed: bytes, mldsa_seed: bytes)`.
    - `seeds() -> tuple[bytes, bytes]`.
    - `sign(message: bytes) -> dict`, returning `{"ed25519": b64, "mldsa": b64}`.
  - **Signing and verifying:**
    - `verify(pub: PublicKey, message: bytes, sig: object) -> bool`: never raises, and needs `sig` to be exactly the two string fields.
    - `sign_object(key: PrivateKey, obj: dict) -> dict`: sets `issuer` to `key.public.kid` (raising if a different issuer is present) and returns a copy with `sig`.
    - `verify_object(pub: PublicKey, obj: object) -> bool`: never raises, and requires `obj["issuer"] == pub.kid`.

- [ ] **Step 1: Vendor the ACVP vectors.** Take the first case of each failure reason from ACVP groups 3 (ML-DSA-65) and 5 (ML-DSA-87), both external interface and pure:

```bash
mkdir -p tests/vectors /tmp/acvp
curl -sSfL -o /tmp/acvp/ip.json https://raw.githubusercontent.com/usnistgov/ACVP-Server/master/gen-val/json-files/ML-DSA-sigVer-FIPS204/internalProjection.json
.venv/bin/python -I - /tmp/acvp/ip.json tests/vectors/acvp_mldsa_sigver.json <<'EOF'
import json, sys
src = json.load(open(sys.argv[1])); seen, cases = set(), []
for g in src["testGroups"]:
    if g["tgId"] not in (3, 5):
        continue
    for t in g["tests"]:
        if (g["parameterSet"], t["reason"]) in seen:
            continue
        seen.add((g["parameterSet"], t["reason"]))
        cases.append({k: t[k] for k in ("tcId", "pk", "message", "context", "signature", "testPassed", "reason")}
                     | {"parameterSet": g["parameterSet"]})
json.dump({"source": "usnistgov/ACVP-Server gen-val/json-files/ML-DSA-sigVer-FIPS204/internalProjection.json, "
                     "testGroups 3 and 5, first case per reason", "cases": cases}, open(sys.argv[2], "w"), indent=1)
print(len(cases))
EOF
```

Expected output: `10`.

- [ ] **Step 2: Write the failing tests** in `tests/test_crypto.py`

```python
CASES = json.loads((Path(__file__).parent / "vectors/acvp_mldsa_sigver.json").read_text())["cases"]
PSET = {"ML-DSA-65": "ed25519+mldsa65", "ML-DSA-87": "ed25519+mldsa87"}

@pytest.mark.parametrize("c", CASES, ids=lambda c: f'{c["parameterSet"]}-{c["tcId"]}')
def test_acvp_mldsa_sigver(c):
    assert mldsa_verify(PSET[c["parameterSet"]], bytes.fromhex(c["pk"]), bytes.fromhex(c["signature"]),
                        bytes.fromhex(c["message"]), bytes.fromhex(c["context"])) is c["testPassed"]

def test_acvp_vectors_cover_both_outcomes():
    assert len(CASES) == 10 and sum(c["testPassed"] for c in CASES) == 2

def test_rfc8032_test_1():
    k = PrivateKey.from_seeds("ed25519+mldsa65",
        bytes.fromhex("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60"), bytes(32))
    assert k.public.ed25519.hex() == "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a"
    assert b64d(k.sign(b"")["ed25519"]).hex() == ("e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e0652249015"
        "55fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b")

@pytest.mark.parametrize("suite", SUITES)
def test_roundtrip(suite):
    k = PrivateKey.generate(suite)
    assert verify(k.public, b"m", k.sign(b"m")) and not verify(k.public, b"n", k.sign(b"m"))

def test_each_half_matters():
    k = PrivateKey.generate(SUITES[0]); s = k.sign(b"m")
    for half in ("ed25519", "mldsa"):
        raw = bytearray(b64d(s[half])); raw[0] ^= 1
        assert not verify(k.public, b"m", dict(s, **{half: b64e(bytes(raw))}))
    assert not verify(k.public, b"m", {"ed25519": s["ed25519"]})
    assert not verify(k.public, b"m", dict(s, extra="x"))
    assert not verify(k.public, b"m", {"ed25519": s["mldsa"], "mldsa": s["ed25519"]})
    other = PrivateKey.generate(SUITES[0]).sign(b"m")
    assert not verify(k.public, b"m", {"ed25519": s["ed25519"], "mldsa": other["mldsa"]})

def test_kid():
    k = PrivateKey.generate(SUITES[1])
    assert k.public.kid == sha256_hex(canonical({"suite": SUITES[1], "pub": k.public.to_json()}))

def test_public_from_json_checks_lengths():
    k = PrivateKey.generate(SUITES[0]); j = k.public.to_json()
    with pytest.raises(ParseError):
        PublicKey.from_json(SUITES[1], j)            # mldsa65 key bytes under the mldsa87 suite
    with pytest.raises(ParseError):
        PublicKey.from_json(SUITES[0], dict(j, ed25519=b64e(bytes(31))))

def test_sign_object_binds_every_field(valid_sig):
    k = PrivateKey.generate(SUITES[0])
    obj = sign_object(k, {key: v for key, v in valid_sig.items() if key not in ("sig", "issuer")})
    assert obj["issuer"] == k.public.kid and verify_object(k.public, obj)
    assert verify_object(k.public, dict(obj, cert={"any": 1}))   # cert is outside the signed bytes
    for key in obj:
        if key not in ("sig", "cert"):
            assert not verify_object(k.public, dict(obj, **{key: "tampered"}))

def _leaves(obj, path=()):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from _leaves(v, path + (k,))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from _leaves(v, path + (i,))
    else:
        yield path

@pytest.mark.parametrize("type_name", SIGNED_TYPES)
def test_tamper_every_signed_field(request, type_name):        # §14: generated from the schema table
    k = PrivateKey.generate(SUITES[0])
    base = request.getfixturevalue(f"valid_{type_name}")
    obj = sign_object(k, {key: v for key, v in base.items() if key not in ("sig", "issuer", "cert")})
    for path in _leaves({key: v for key, v in obj.items() if key not in ("sig", "cert")}):
        bad = copy.deepcopy(obj); ref = bad
        for p in path[:-1]:
            ref = ref[p]
        old = ref[path[-1]]
        ref[path[-1]] = (old + 1) if is_int(old) else (not old) if isinstance(old, bool) else "x" if old != "x" else "y"
        assert not verify_object(k.public, bad), path

def test_mldsa_half_uses_empty_context():
    from cryptography.hazmat.primitives.asymmetric import mldsa
    k = PrivateKey.generate(SUITES[0]); s = k.sign(b"m")
    mldsa.MLDSA65PublicKey.from_public_bytes(k.public.mldsa).verify(b64d(s["mldsa"]), b"m")

@settings(max_examples=200, deadline=None)
@given(json_values(), st.binary(max_size=64))
def test_verify_never_raises(sig, msg):
    assert verify(PUB, msg, sig) in (True, False)                # PUB: a module-level generated key
```

- [ ] **Step 3: Run them to watch them fail**

Run: `.venv/bin/python -m pytest tests/test_crypto.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 4: Implement `crypto.py`.**
  - **Ed25519:** `Ed25519PrivateKey.from_private_bytes(seed)`.
  - **ML-DSA:** `MLDSA65PrivateKey` / `MLDSA87PrivateKey`, with `from_seed_bytes`, `sign(data)` and `verify(sig, data)`.
  - **Public bytes:** `public_bytes_raw()`.
  - **Never raise:** every verify path catches `Exception` and returns False.

- [ ] **Step 5: Run them to see them pass**

Run: `.venv/bin/python -m pytest -v`
Expected: all PASS.

- [ ] **Step 6: Commit**

```bash
git add src/tesseract_gate/crypto.py tests/test_crypto.py tests/vectors
git commit -m "feat(crypto): hybrid Ed25519 + ML-DSA keys and signatures"
```

### Task 3: `crypto` — key wrapping

**Files:**
- Modify: `src/tesseract_gate/crypto.py`, `tests/conftest.py`.
- Create: `tests/test_wrap.py`.

**Interfaces:**
- **Produces:**
  - **KDF parameters:**
    - `@dataclass(frozen=True) class KdfParams: t: int; m_kib: int; p: int`
    - `KDF_PROFILES = {"root": KdfParams(4, 1048576, 4), "sign": KdfParams(3, 262144, 4)}`
    - `KDF_FLOOR = KdfParams(3, 65536, 1)`
  - **Markers:** `MARKERS = {"root": "TESSERACT-GATE-KEY-ROOT", "sign": "TESSERACT-GATE-KEY-SIGN", "service": "TESSERACT-GATE-KEY-SERVICE"}`
  - **Errors:** `class KeyFileError(Exception)`, with subclasses `WrongPassphrase` and `WeakKdf`.
  - **Primitives:**
    - `passphrase_ok(passphrase: str) -> bool`
    - `derive(passphrase: bytes, salt: bytes, params: KdfParams) -> bytes`: Argon2id version 19, 32 bytes, through `argon2.low_level.hash_secret_raw`.
    - `aead_seal(key: bytes, nonce: bytes, aad: bytes, plaintext: bytes) -> bytes` and `aead_open(...) -> bytes`.
  - **Key files:**
    - `wrap_key(key: PrivateKey, role: str, passphrase: str) -> dict`, which returns a `wrapped_key` object.
    - `unwrap_key(wrapped: object, passphrase: str) -> PrivateKey`
    - `service_key_json(key: PrivateKey) -> dict` and `load_service_key(obj: object) -> PrivateKey`
- **Fixture `fast_kdf`** (in `conftest.py`) monkeypatches both `crypto.KDF_PROFILES` and `crypto.KDF_FLOOR` to `KdfParams(1, 8, 1)`.

**Wrapping rules:**
- **Plaintext:** `canonical({"ed25519": b64(seed), "mldsa": b64(seed)})`.
- **AAD:** `canonical(wrapped without "ct")`.
- **Passphrase bytes:** NFC-normalised UTF-8.
- **Fresh randomness:** a 16-byte salt and a 12-byte nonce from `os.urandom` each time.
- **`unwrap_key` checks, in this order:**
  1. the schema;
  2. the marker matches the role;
  3. the parameters are at or above `KDF_FLOOR`, and `WeakKdf` is raised before anything is derived;
  4. the AEAD opens, and `WrongPassphrase` is raised if it does not;
  5. the decoded key's kid equals `kid`, and `KeyFileError` is raised if it does not.

- [ ] **Step 1: Write the failing tests** in `tests/test_wrap.py`

```python
PASS = "correct horse battery staple of the gate"
RFC8439_CT = bytes.fromhex(
    "d31a8d34648e60db7b86afbc53ef7ec2a4aded51296e08fea9e2b5a736ee62d63dbea45e8ca9671282fafb69da92728b1a71de0a9e060b"
    "2905d6a5b67ecd3b3692ddbd7f2d778b8c9803aee328091b58fab324e4fad675945585808b4831d7bc3ff4def08e4b7a9de576d26586ce"
    "c64b61161ae10b594f09e26a7e902ecbd0600691")

def test_profiles_and_floor_are_the_spec_values():
    assert crypto.KDF_PROFILES == {"root": KdfParams(4, 1048576, 4), "sign": KdfParams(3, 262144, 4)}
    assert crypto.KDF_FLOOR == KdfParams(3, 65536, 1)

def test_argon2id_reference_vector():                 # phc-winner-argon2 test.c, Argon2id v19
    assert derive(b"password", b"somesalt", KdfParams(2, 65536, 1)).hex() == \
        "09316115d5cf24ed5a15a31a3ba326e5cf32edc24702987c02b6566f61913cf7"

def test_chacha20poly1305_rfc8439_2_8_2():
    pt = (b"Ladies and Gentlemen of the class of '99: If I could offer you only one tip for the future, "
          b"sunscreen would be it.")
    assert aead_seal(bytes(range(0x80, 0xA0)), bytes.fromhex("070000004041424344454647"),
                     bytes.fromhex("50515253c0c1c2c3c4c5c6c7"), pt) == RFC8439_CT

def test_roundtrip(fast_kdf):
    k = PrivateKey.generate(SUITES[0]); w = wrap_key(k, "sign", PASS)
    assert w["marker"] == "TESSERACT-GATE-KEY-SIGN" and unwrap_key(w, PASS).public.kid == k.public.kid

def test_wrong_passphrase(fast_kdf):
    with pytest.raises(WrongPassphrase):
        unwrap_key(wrap_key(PrivateKey.generate(SUITES[0]), "sign", PASS), PASS + "x")

@pytest.mark.parametrize("path", [("kid",), ("role",), ("suite",), ("kdf", "salt"), ("aead", "nonce"), ("marker",)])
def test_header_is_bound(fast_kdf, path):
    w = wrap_key(PrivateKey.generate(SUITES[0]), "sign", PASS)
    other = wrap_key(PrivateKey.generate(SUITES[1]), "root", PASS)
    tampered = copy.deepcopy(w); ref, src = tampered, other
    for p in path[:-1]:
        ref, src = ref[p], src[p]
    ref[path[-1]] = src[path[-1]]
    with pytest.raises(KeyFileError):
        unwrap_key(tampered, PASS)

def test_floor_is_checked_before_deriving(monkeypatch):
    w = {...}                       # a structurally valid wrapped_key with kdf.t = 2 and m_kib = 262144, built by hand
    monkeypatch.setattr(crypto, "derive", lambda *a: pytest.fail("derived below the floor"))
    with pytest.raises(WeakKdf):
        unwrap_key(w, PASS)

def test_fresh_salt_and_nonce(fast_kdf):
    k = PrivateKey.generate(SUITES[0]); a, b = wrap_key(k, "sign", PASS), wrap_key(k, "sign", PASS)
    assert a["kdf"]["salt"] != b["kdf"]["salt"] and a["aead"]["nonce"] != b["aead"]["nonce"]

@pytest.mark.parametrize("p,ok", [("a" * 19, False), ("a" * 20, True), ("one two three four five six", True),
                                  ("one two three four five", False)])
def test_passphrase_rule(p, ok):
    assert passphrase_ok(p) is ok

def test_service_key_roundtrip():
    k = PrivateKey.generate(SUITES[0]); j = service_key_json(k)
    assert j["marker"] == "TESSERACT-GATE-KEY-SERVICE" and load_service_key(j).public.kid == k.public.kid
```

- [ ] **Step 2: Run them to watch them fail.** Run `.venv/bin/python -m pytest tests/test_wrap.py -v`; expect FAIL on an ImportError.

- [ ] **Step 3: Implement the interfaces above in `crypto.py`.**

- [ ] **Step 4: Run them to see them pass.** Run `.venv/bin/python -m pytest -v`; expect all PASS.

- [ ] **Step 5: Commit**

```bash
git add src/tesseract_gate/crypto.py tests/test_wrap.py tests/conftest.py
git commit -m "feat(crypto): Argon2id + ChaCha20-Poly1305 key wrapping"
```

### Task 4: `trust` — certificates, standing and signature classes

**Files:**
- Create: `src/tesseract_gate/trust.py`, `tests/factory.py`, `tests/test_trust.py`.

**Interfaces:**
- **Consumes:** `crypto.PublicKey`, `crypto.verify_object`, `crypto.suite_rank`, `schema.validate`, `schema.object_id`.
- **Produces:**
  - **Certificates:**
    - `@dataclass(frozen=True) class Cert: serial: str; kid: str; pub: PublicKey; machine: str; role: str; not_before: int; not_after: int; issuer: str; obj: dict`
    - `cert_from_object(obj: object, roots: Mapping[str, PublicKey]) -> Cert | None`. It returns `None` unless all of these hold:
      - the schema is valid;
      - `issuer` is in `roots`;
      - the root's signature verifies;
      - `kid` matches `pub`.
  - **Retirements:** `@dataclass(frozen=True) class Retirement: through_seq: int; sig_ids: frozenset[str] | None`, where `None` means the list is missing or does not match its digest.
  - **`TrustState`:** `@dataclass class TrustState`, with:
    - fields `roots: dict[str, PublicKey]`, `certs: dict[str, list[Cert]]`, `revoked: dict[str, int]` and `retired: dict[str, Retirement]`;
    - `standing(kid: str, now: int) -> str`, one of `live`, `lapsed`, `retired`, `revoked` or `unknown`. Revoked beats retired, retired beats live, and lapsed means certificates exist but none covers `now`.
    - `key(kid: str) -> Cert | None`: any certificate of the key.
    - `live_suites(now: int) -> list[str]`: the suites of live `sign` and `external` keys.
    - `has_cert_at(kid: str, t: int) -> bool`
  - **Building it:** `build_trust(roots, cert_objects: Iterable[object], revoked: Mapping[str, int], retired: Mapping[str, Retirement]) -> TrustState`. Certificates are deduplicated by serial.
  - **`SigCheck`:** `@dataclass(frozen=True) class SigCheck: status: str; kid: str | None = None; purpose: str | None = None; sig_id: str | None = None; claimed: str | None = None; machine: str | None = None`
  - **Classifying:** `classify(sig_obj: object, *, sha256: str, size: int, name: str, bundle: Mapping[str, tuple[int, str]] | None, trust: TrustState, min_suite: str, now: int) -> SigCheck`. It never raises.
  - **Retirement lists:**
    - `RETIRE_LIST_MAX = 64 << 20`
    - `retire_list_from_bytes(data: bytes, list_sha256: str) -> frozenset[str] | None`
- **Test factory** (`tests/factory.py`), which later tasks extend:
  - **Constants:** `T0 = 1_800_000_000`, `DAY = 86_400`, `S65`, `S87`.
  - **Keys:** `root_key()` (an mldsa87 key), `key(suite=S65)`, `roots(*root_keys) -> dict`.
  - **Certificates:** `cert(root, k, *, machine="laptop", role="sign", nb=T0 - DAY, na=T0 + 365 * DAY, serial=None) -> dict`.
  - **Signatures:**
    - `file_sig(k, data, *, cert=None, name="tool.py", purpose="code", basis="authored", signed_at=T0) -> dict`
    - `bundle_sig(k, files: dict[str, bytes], *, cert=None, purpose="code", signed_at=T0) -> dict`
  - **Trust:** `trust_of(root, *cert_objs, revoked=None, retired=None) -> TrustState`.

**`classify`, in order.** For each step the result is given by the key's standing (shown as columns where it varies).

1. **No signature object** → `none`.
2. **The object fails the `sig` schema** → `untrusted`.
3. **The issuer is a root key and the root signature verifies** → `false`. A root never signs a file.
4. **The key's standing is `unknown`** → `untrusted`.
5. **The key's standing is `revoked`** → `revoked`.
6. **The certificate's role is neither `sign` nor `external`, and the key is live** → `false`.
7. **The hybrid signature fails, or the subject does not match:**

   | live | lapsed | retired |
   |---|---|---|
   | `false` | `untrusted` | `retired_unlisted` |

   The subject does not match when any of these hold:
   - a file subject's `sha256` or `size` differs from the measured file;
   - a bundle does not list `name`;
   - any file the bundle lists differs from what was measured, or is missing.
8. **The signature verifies and the subject matches:**

   | live | lapsed | retired |
   |---|---|---|
   | `accepted` | `untrusted` | `accepted` if `sig_id` is on the list, else `retired_unlisted` |

   Whatever the standing, the result becomes `weak` if the key's suite ranks below `min_suite`.

How the other fields are set:
- `claimed` is the subject's `sha256` for a file subject. For a bundle, it is the digest the bundle lists for `name`, or `None`.
- `machine` is the certificate's `machine`.
- `sig_id` is `object_id(sig_obj)` whenever the schema is valid.

- [ ] **Step 1: Write the failing tests** in `tests/test_trust.py`

```python
def test_live_lapsed_and_renewal():
    r, k = root_key(), key()
    old = cert(r, k, nb=T0 - 400 * DAY, na=T0 - DAY)
    assert trust_of(r, old).standing(k.public.kid, T0) == "lapsed"
    assert trust_of(r, old, cert(r, k, nb=T0 - DAY, na=T0 + 300 * DAY)).standing(k.public.kid, T0) == "live"

def test_cert_rules():
    r, other, k = root_key(), root_key(), key()
    assert cert_from_object(cert(other, k), roots(r)) is None
    c = cert(r, k); assert cert_from_object(dict(c, machine="desk"), roots(r)) is None
    assert cert_from_object(dict(c, kid=key().public.kid), roots(r)) is None

def test_revoked_beats_everything_and_retired_standing():
    r, k = root_key(), key(); c = cert(r, k)
    assert trust_of(r, c, revoked={k.public.kid: 0}).standing(k.public.kid, T0) == "revoked"
    assert trust_of(r, c, retired={k.public.kid: Retirement(0, frozenset())}).standing(k.public.kid, T0) == "retired"

def cls(t, sig, data, **kw):
    return classify(sig, sha256=sha256_hex(data), size=len(data), name=kw.pop("name", "tool.py"),
                    bundle=kw.pop("bundle", None), trust=t, min_suite=kw.pop("min_suite", S65), now=kw.pop("now", T0))

def test_accepted_and_none_and_untrusted():
    r, k = root_key(), key(); c = cert(r, k); t = trust_of(r, c)
    s = file_sig(k, b"print(1)", cert=c)
    got = cls(t, s, b"print(1)")
    assert got.status == "accepted" and got.kid == k.public.kid and got.sig_id == object_id(s) and got.machine == "laptop"
    assert cls(t, None, b"x").status == "none"
    assert cls(t, {"junk": 1}, b"x").status == "untrusted"
    assert cls(t, file_sig(key(), b"x"), b"x").status == "untrusted"             # unknown key

def test_false_forged_and_false_other_bytes():
    r, k = root_key(), key(); c = cert(r, k); t = trust_of(r, c)
    s = file_sig(k, b"good", cert=c)
    forged = dict(s, sig={"ed25519": s["sig"]["ed25519"], "mldsa": b64e(bytes(3309))})
    assert cls(t, forged, b"good").status == "false"
    got = cls(t, s, b"evil")
    assert got.status == "false" and got.claimed == sha256_hex(b"good")

def test_false_for_service_and_root_signers():
    r, sv = root_key(), key(); t = trust_of(r, cert(r, sv, role="service"))
    assert cls(t, file_sig(sv, b"x"), b"x").status == "false"
    assert cls(t, file_sig(r, b"x"), b"x").status == "false"

def test_external_may_sign_provenance():
    r, e = root_key(), key(); t = trust_of(r, cert(r, e, role="external", machine="partner"))
    assert cls(t, file_sig(e, b"doc", purpose="provenance", name="a.pdf"), b"doc", name="a.pdf").status == "accepted"

def test_weak_below_min_suite():
    r, k = root_key(), key(); t = trust_of(r, cert(r, k))
    assert cls(t, file_sig(k, b"x"), b"x", min_suite=S87).status == "weak"

def test_lapsed_is_untrusted_until_renewed_and_backdating_changes_nothing():
    r, k = root_key(), key(); old = cert(r, k, nb=T0 - 400 * DAY, na=T0 - DAY)
    s = file_sig(k, b"x", signed_at=T0 - 200 * DAY)
    assert cls(trust_of(r, old), s, b"x").status == "untrusted"
    assert cls(trust_of(r, old, cert(r, k)), s, b"x").status == "accepted"

def test_retired_list():
    r, k = root_key(), key(); c = cert(r, k, na=T0 - DAY)           # expired: retirement ignores dates
    s1, s2 = file_sig(k, b"a"), file_sig(k, b"b")
    t = trust_of(r, c, retired={k.public.kid: Retirement(0, frozenset({object_id(s1)}))})
    assert cls(t, s1, b"a").status == "accepted"
    assert cls(t, s2, b"b").status == "retired_unlisted"
    t2 = trust_of(r, c, retired={k.public.kid: Retirement(0, None)})
    assert cls(t2, s1, b"a").status == "retired_unlisted"
    t3 = trust_of(r, c, revoked={k.public.kid: 0}, retired={k.public.kid: Retirement(0, frozenset({object_id(s1)}))})
    assert cls(t3, s1, b"a").status == "revoked"

def test_retire_list_digest():
    data = canonical([H1, H2])
    assert retire_list_from_bytes(data, sha256_hex(data)) == frozenset({H1, H2})
    assert retire_list_from_bytes(data, "00" * 32) is None
    assert retire_list_from_bytes(canonical([H2, H1]), sha256_hex(canonical([H2, H1]))) is None   # not sorted

def test_bundle_rules():
    r, k = root_key(), key(); c = cert(r, k); t = trust_of(r, c)
    files = {"main.py": b"import helper", "helper.py": b"X = 1"}
    s = bundle_sig(k, files, cert=c)
    measured = {p: (len(b), sha256_hex(b)) for p, b in files.items()}
    assert cls(t, s, files["main.py"], name="main.py", bundle=measured).status == "accepted"
    assert cls(t, s, b"x", name="other.py", bundle=dict(measured, **{"other.py": (1, sha256_hex(b"x"))})).status == "false"
    changed = dict(measured, **{"helper.py": (5, sha256_hex(b"X = 2"))})
    assert cls(t, s, files["main.py"], name="main.py", bundle=changed).status == "false"

@settings(max_examples=200, deadline=None)
@given(json_values())
def test_classify_never_raises(junk):
    assert cls(TRUST, junk, b"x").status in {"none", "untrusted", "false", "accepted", "weak", "revoked", "retired_unlisted"}
```

(`H1` and `H2` are two sorted hex64 constants, and `TRUST` is a module-level `trust_of(...)`.)

- [ ] **Step 2: Run them to watch them fail.** Run `.venv/bin/python -m pytest tests/test_trust.py -v`; expect FAIL.

- [ ] **Step 3: Implement `trust.py` and `tests/factory.py`.**

- [ ] **Step 4: Run them to see them pass.** Run `.venv/bin/python -m pytest -v`; expect all PASS.

- [ ] **Step 5: Commit**

```bash
git add src/tesseract_gate/trust.py tests/factory.py tests/test_trust.py
git commit -m "feat(trust): certificates, key standing and signature classes"
```

### Task 5: `policy` and `advisory` — chains, bounds and the fold

**Files:**
- Create: `src/tesseract_gate/policy.py`, `src/tesseract_gate/advisory.py`, `tests/test_advisory.py`.
- Modify: `tests/factory.py`.

**Interfaces:**
- **Consumes:** Task 4's `TrustState` and `Cert`; `crypto.verify_object`, `crypto.sign_object`, `crypto.suite_rank`; `schema.validate`, `validate_args`, `object_id`.
- **Produces, in `policy`:**
  - The policy type: `@dataclass(frozen=True) class Policy`, with the ten fields and defaults from Global Constraints, and `DEFAULT_POLICY = Policy()`.
  - `policy_from_dict(d: object) -> Policy`, which raises `ParseError`.
  - `policy_to_dict(p: Policy) -> dict`.
  - `apply_local(p: Policy, local: Mapping[str, object]) -> tuple[Policy, list[str]]`.
    - It takes only stricter values of `min_suite`, `max_feed_age_days` (a lower one), `stale_feed`, `opaque_out` and `unknown_document`.
    - Every other key, and every looser value, produces a warning string and is ignored.
  - `STRICT_ORDER = {"stale_feed": ("warn", "deny_code"), "opaque_out": ("allow", "ask", "deny"), "unknown_document": ("allow", "quarantine")}`
  - `CLOCK_SKEW = 300`
- **Produces, in `advisory`:**
  - **The two record types:**
    - `@dataclass(frozen=True) class Advisory: id: str; issuer: str; seq: int; issued_at: int; expires_at: int | None; action: str; args: dict; obj: dict`
    - `@dataclass(frozen=True) class Chain: issuer: str; advisories: tuple[Advisory, ...]; stopped: str | None`. `stopped` is a code such as `gap@5`, `bad_signature@3`, `bad_prev@2` or `parse@4`.
  - **Making and verifying chains:**
    - `make_advisory(key, *, seq, prev, action, args, issued_at, expires_at, cert=None) -> dict`
    - `verify_chains(objects: Mapping[str, Mapping[int, object]], keys: Callable[[str], PublicKey | None]) -> dict[str, Chain]`.
      - A chain starts at seq 1, whose `prev` is the issuer's kid.
      - Each next `prev` is the previous advisory's `id`.
      - It stops at the first gap, bad `prev`, bad signature or object that cannot be parsed.
      - An object that cannot be parsed sits in its slot as a `ParseError` instance.
    - `trust_statements(chains, roots: Mapping[str, PublicKey]) -> tuple[dict[str, int], dict[str, tuple[int, str | None]]]` returns revocations `{kid: through_seq}` and retirements `{kid: (through_seq, list_sha256)}`.
      - It reads root `revoke_key` and `retire_key`, and a machine's `revoke_self` (as `{issuer: its seq}`).
      - With several statements for one key, the minimum `through_seq` wins.
  - **Bounds:** `bounds_problem(adv: Advisory, role: str, trust: TrustState, now: int, policy: Policy) -> str | None`. `role` is one of `root`, `sign` or `service`.
  - **The fold:**
    - `@dataclass(frozen=True) class BlockSource: cls: str; issuer: str; machine: str | None`, with `cls` one of `root`, `manual` or `auto`.
    - `@dataclass(frozen=True) class Effective`. Every field has a default:
      - `policy=DEFAULT_POLICY`
      - `blocks: Mapping[str, frozenset[BlockSource]] = {}`
      - `names: Mapping[str, str] = {}`, mapping a normalised name to its source (`root` or `machine`)
      - `globs: tuple[str, ...] = ()`
      - `literals: tuple[tuple[bytes, str], ...] = ()`
      - `min_suite: str = S65`
      - `releases: Mapping[str, dict] = {}`
      - `ignored: tuple[tuple[str, str], ...] = ()`, pairs of advisory id and reason
      - `newest_signed_at: int | None = None`
    - `fold(chains: Mapping[str, Chain], trust: TrustState, now: int) -> Effective`
  - `normalize_name(name: str) -> str`
- **Factory additions:**
  - `adv(k, seq, action, args, *, prev=None, issued_at=T0, expires_at=T0 + 30 * DAY, cert=None) -> dict`. When `prev` is `None`, it is the issuer's kid for seq 1.
  - `chain_objs(k, items: list[tuple[str, dict]], **kw) -> dict[int, dict]`, which chains seq 1..n.
  - `fold_of(trust, *issuer_objs: tuple[PrivateKey, dict[int, dict]]) -> Effective`

**`bounds_problem`.** It returns one of these codes, or `None`.

- **`issued_in_future`:** for every role, `issued_at` > `now` + 300.
- **Root:**
  - `revoke_self` → `action_not_allowed`.
  - `revoke_key`, `retire_key`, `cancel`, `set_policy`, `release`, `revoke_release` and `rotate_root` must have `expires_at` null; otherwise → `expiry`.
- **A sign key may sign:**
  - `block_hash`, but only with `evidence: "manual"` and `claimed: null` (else → `evidence`);
  - `quarantine_name` by `name` only. A glob → `glob_from_machine`; a name containing `*`, `?` or `[` → `wildcard_in_name`;
  - `quarantine_literal` of 16–4096 bytes (else → `literal_size`);
  - `raise_min_suite` and `revoke_self`.
  - Anything else → `action_not_allowed`.
- **A service key may sign:**
  - `block_hash`, but only with `evidence: "false_signature"` (else → `evidence`);
  - `revoke_self`.
  - Anything else → `action_not_allowed`.
- **Every machine key:**
  - `revoke_self` must have `expires_at` null.
  - Every other action needs `0 < expires_at - issued_at <= machine_advisory_days * 86400` (else → `expiry`).
  - `trust.has_cert_at(issuer, issued_at)` must hold (else → `issued_outside_cert`).

**`fold`, step by step**

**Pass 1: root chains.** These are the chains whose issuer is in `trust.roots`.
- Collect:
  - the active cancellations: ids, and `(issuer, through_seq)` pairs;
  - the policy from the highest-seq active `set_policy` (default `DEFAULT_POLICY`);
  - the releases (minus those named by `revoke_release`).
- Root `raise_min_suite` values raise the root minimum.

**Pass 2: every chain.**
- The role comes from the issuer: a root key, or its certificate's `sign` or `service` role. An `external` or unknown issuer → every one of its advisories is ignored as `issuer_role`.
- For each advisory, in this order:
  - seq above the issuer's revocation or retirement `through_seq` → ignored as `past_through_seq`;
  - `bounds_problem` → ignored with that code;
  - expired (`expires_at < now`) → inactive;
  - cancelled → inactive;
  - for a service issuer, past the first `auto_advisories_per_day` within the same UTC day of `issued_at` → ignored as `over_cap`.
- **The effects of an active advisory:**
  - `block_hash` adds `BlockSource(root | manual | auto, issuer, machine)` to `blocks[sha256]`;
  - a name goes to `names`, a root glob to `globs`, a literal to `literals`;
  - a machine's `raise_min_suite` raises the machine maximum.

**The minimum suite** = max(`policy.min_suite`, the root's raises, min(the machines' maximum raise, the weakest suite in `trust.live_suites(now)`)). With no live signing key, machine raises have no effect.

**`newest_signed_at`** = the maximum `issued_at` of the verified advisories.

The result does not depend on the order of the input.

- [ ] **Step 1: Write the failing tests** in `tests/test_advisory.py`

```python
def test_chain_rules():
    r = root_key(); objs = chain_objs(r, [("raise_min_suite", {"suite": S87})] * 3, expires_at=None)
    assert [a.seq for a in verify_chains({r.public.kid: objs}, KEYS).get(r.public.kid).advisories] == [1, 2, 3]
    assert objs[1]["prev"] == r.public.kid
    gap = {1: objs[1], 3: objs[3]}
    c = verify_chains({r.public.kid: gap}, KEYS)[r.public.kid]
    assert len(c.advisories) == 1 and c.stopped == "gap@2"
    bad = dict(objs, **{2: dict(objs[2], prev="00" * 32)})
    assert verify_chains({r.public.kid: bad}, KEYS)[r.public.kid].stopped == "bad_prev@2"
    unparsable = dict(objs, **{2: ParseError("x")})
    assert verify_chains({r.public.kid: unparsable}, KEYS)[r.public.kid].stopped == "parse@2"

BOUNDS = [
    ("service", "block_hash", {"sha256": H, "evidence": "false_signature", "claimed": H2}, 30, None),
    ("service", "block_hash", {"sha256": H, "evidence": "manual", "claimed": None}, 30, "evidence"),
    ("service", "quarantine_name", {"name": "x.pdf"}, 30, "action_not_allowed"),
    ("service", "quarantine_literal", {"hex": "00" * 16}, 30, "action_not_allowed"),
    ("service", "raise_min_suite", {"suite": S87}, 30, "action_not_allowed"),
    ("service", "revoke_self", {}, None, None),
    ("sign", "block_hash", {"sha256": H, "evidence": "manual", "claimed": None}, 30, None),
    ("sign", "block_hash", {"sha256": H, "evidence": "false_signature", "claimed": H2}, 30, "evidence"),
    ("sign", "quarantine_name", {"name": "invoice.pdf.exe"}, 30, None),
    ("sign", "quarantine_name", {"glob": "*.exe"}, 30, "glob_from_machine"),
    ("sign", "quarantine_name", {"name": "a*.exe"}, 30, "wildcard_in_name"),
    ("sign", "quarantine_literal", {"hex": "00" * 15}, 30, "literal_size"),
    ("sign", "quarantine_literal", {"hex": "00" * 16}, 30, None),
    ("sign", "quarantine_literal", {"hex": "00" * 4096}, 30, None),
    ("sign", "raise_min_suite", {"suite": S87}, 30, None),
    ("sign", "quarantine_name", {"name": "x"}, 31, "expiry"),
    ("sign", "quarantine_name", {"name": "x"}, None, "expiry"),
    ("sign", "revoke_key", {"kid": H, "through_seq": 0}, 30, "action_not_allowed"),
    ("sign", "cancel", {"ids": [H]}, 30, "action_not_allowed"),
    ("sign", "set_policy", {"policy": policy_to_dict(DEFAULT_POLICY)}, 30, "action_not_allowed"),
    ("root", "quarantine_name", {"glob": "*.scr"}, None, None),
    ("root", "revoke_key", {"kid": H, "through_seq": 0}, 30, "expiry"),
    ("root", "revoke_self", {}, None, "action_not_allowed"),
]
@pytest.mark.parametrize("role,action,args,days,expected", BOUNDS)
def test_bounds(role, action, args, days, expected):
    ...  # build a one-advisory chain for a key of that role (live cert), expires_at = T0 + days*DAY or None
    assert bounds_problem(a, role, trust, T0, DEFAULT_POLICY) == expected

def test_dates():   # issued_at outside every cert → "issued_outside_cert"; issued_at = T0 + 301 → "issued_in_future"

@settings(max_examples=50, deadline=None)
@given(st.permutations(range(6)))
def test_fold_is_order_independent(order):      # six chains (root, two machines, mixed actions) fed in `order`
    assert fold(dict(CHAIN_ITEMS[i] for i in order), TRUST6, T0) == fold(dict(CHAIN_ITEMS), TRUST6, T0)

def test_revoked_or_retired_issuer_keeps_through_seq():   # machine chain of 4 blocks, root revoke_key through_seq 2
    assert set(eff.blocks) == {H_1, H_2} and (ID_3, "past_through_seq") in eff.ignored
    # same with retire_key; and revoke_self at seq 3 keeps seqs 1..3 (3 is the revoke itself)

def test_cancel_by_id_and_by_issuer():          # sign key A blocks H_1, H_2, H_3 (seqs 1-3)
    # root cancel {ids: [id of A's seq 1]}            → set(eff.blocks) == {H_2, H_3}
    # root cancel {issuer: A, through_seq: 2} instead → set(eff.blocks) == {H_3}
def test_expired_is_inactive():                 # expires_at = T0 - 1 → H not in eff.blocks and not in eff.ignored
def test_daily_cap_at_receiver():               # 21 automatic blocks same UTC day → 20 in blocks, 1 ignored "over_cap";
                                                # 25 manual blocks the same day → all 25 active
def test_min_suite_cap():                        # sign-key raise to S87 with only S65 live keys → eff.min_suite == S65;
                                                # root raise to S87 → S87
def test_policy_latest_set_policy_wins_and_defaults():
    assert fold({}, TRUST, T0).policy == DEFAULT_POLICY == Policy(
        "ed25519+mldsa65", 7, "warn", "allow", "allow", 365, 30, 30, 10, 20)
def test_apply_local_only_stricter():
    p, warn = apply_local(DEFAULT_POLICY, {"stale_feed": "deny_code", "opaque_out": "allow", "cert_days": 1})
    assert p.stale_feed == "deny_code" and p.opaque_out == "allow" and p.cert_days == 365 and len(warn) == 1
    p2, warn2 = apply_local(replace(DEFAULT_POLICY, opaque_out="ask"), {"opaque_out": "allow"})
    assert p2.opaque_out == "ask" and warn2
def test_block_classes():   # eff.blocks[H] == {BlockSource("root", root_kid, None),
                            #   BlockSource("manual", sign_kid, "laptop"), BlockSource("auto", service_kid, "laptop")}
def test_names_normalized():
    assert normalize_name("INVOICE.PDF") == normalize_name("invoice.pdf")
    assert normalize_name("e\u0301.txt") == normalize_name("\u00e9.txt")
def test_releases_and_revoke_release():   # root release 1.0.0 and 1.1.0, then revoke_release 1.0.0
                                          #   → set(eff.releases) == {"1.1.0"}
def test_lapsed_issuer_runs_to_expiry():  # cert na = T0 - DAY; block issued T0 - 2*DAY, expires T0 + 20*DAY
                                          #   → H in eff.blocks at T0, gone at T0 + 21*DAY
```

Every test whose body is a comment states its setup and its expected result. Write each one exactly as stated.

- [ ] **Step 2: Run them to watch them fail.** Run `.venv/bin/python -m pytest tests/test_advisory.py -v`; expect FAIL.

- [ ] **Step 3: Implement `policy.py` and `advisory.py` as specified.**

- [ ] **Step 4: Run them to see them pass.** Run `.venv/bin/python -m pytest -v`; expect all PASS.

- [ ] **Step 5: Commit**

```bash
git add src/tesseract_gate/policy.py src/tesseract_gate/advisory.py tests
git commit -m "feat(advisory): chains, machine bounds and the order-independent fold"
```

### Task 6: `checks` — findings and the secret scan

**Files:**
- Create:
  - `src/tesseract_gate/checks/__init__.py`, `src/tesseract_gate/checks/secrets.py`;
  - `src/tesseract_gate/checks/bip39_english.txt`;
  - `tests/test_secrets.py`.

**Interfaces:**
- **Produces, in `checks/__init__.py`:**
  - `@dataclass(frozen=True) class Finding: rule: str; severity: str; location: str; source: str; keyed: str | None = None; overridable: bool = True`
    - `severity` is one of `stop`, `warn`, `opaque` or `threat`.
    - `source` is one of `secret`, `builtin`, `root` or `machine`.
  - Property `display_id -> str | None`, which is `keyed[:16]`.
- **Produces, in `checks/secrets.py`:**
  - `@dataclass(frozen=True) class ScanLimits: max_bytes: int = 64 << 20; archive_members: int = 1000; archive_total: int = 64 << 20; member_bytes: int = 16 << 20`
  - `STOP_RULES` and `WARN_RULES`, each a tuple of rule ids.
  - `keyed_hash(key: bytes, rule: str, matched: bytes) -> str`, which is `hmac(key, rule.encode() + b"\0" + matched, sha256).hexdigest()`.
  - `scan_bytes(data: bytes, *, name: str, key: bytes, where: str = "") -> tuple[Finding, ...]`
  - `scan_path(path: Path, *, name: str, key: bytes, limits: ScanLimits) -> tuple[Finding, ...]`

**Rules (§9).** Content rules run over bytes with `re` byte patterns.

`stop` rules:

| rule | matches |
|---|---|
| `private-key-block` | PEM/OpenSSH/PGP private-key headers |
| `gate-root-key` | the root key marker; **not overridable** |
| `gate-key` | the sign and service key markers |
| `aws-access-key-id` | `AKIA` or `ASIA` + 16 of `[0-9A-Z]` |
| `github-token` | `gh[pousr]_` + 36 alphanumerics, or `github_pat_` + 82 |
| `google-api-key` | `AIza` + 35 of `[0-9A-Za-z_-]` |
| `slack-token` | `xox[baprs]-` + ≥ 10 of `[0-9A-Za-z-]` |
| `stripe-live-key` | `(sk\|rk)_live_` + ≥ 24 |
| `anthropic-key` | `sk-ant-` + ≥ 20 |
| `openai-key` | `sk-` (or `sk-proj-`) + ≥ 20; **never** when it starts `sk-ant-` |
| `service-account-json` | `"type": "service_account"` together with `"private_key"` |
| `url-credentials` | `scheme://user:pass@` |
| `wallet-private-key` | `priv(ate)?[_ ]?key` or `secret` near 64 hex characters (optional `0x`) |
| `seed-phrase` | ≥ 12 consecutive words from the vendored BIP-39 list |
| `key-file-name` | the file name is one of `id_rsa`, `id_ed25519`, `id_ecdsa`, `id_dsa`, `.env`, `.netrc`, or ends `.pem`, `.p12`, `.pfx` |

`warn` rules:

| rule | matches |
|---|---|
| `password-assignment` | `(password\|passwd\|pwd\|secret\|token\|api[_-]?key)\s*[:=]\s*` followed by a value of ≥ 6 characters |
| `jwt` | a JSON web token |
| `high-entropy` | a run of ≥ 32 characters from `[A-Za-z0-9+/_-]` with Shannon entropy ≥ 4.7 bits per character |

**Files and archives.**
- **Opaque:** a PDF (`%PDF-` magic), a file over `max_bytes`, a nested archive, an encrypted ZIP member, or an archive past its member or size limits each give one `opaque` finding with `keyed=None`.
- **Archives:** ZIP-family and tar files are read in memory, one level deep.

**Locations:**
- `line N` (1-based);
- `name`, for the file-name rule;
- `member PATH line N`, inside an archive.

**Keyed ids:** `keyed = keyed_hash(key, rule, matched_bytes)`. The matched text appears nowhere in a `Finding`.

**The BIP-39 list:**
- source: `curl -sSfL https://raw.githubusercontent.com/bitcoin/bips/master/bip-0039/english.txt`;
- expect 2048 lines, `abandon` first and `zoo` last;
- ship it as package data.

- [ ] **Step 1: Write the failing tests** in `tests/test_secrets.py`

```python
KEY = b"k" * 32
STOP = {
    "private-key-block": ([b"-----BEGIN OPENSSH PRIVATE KEY-----", b"-----BEGIN RSA PRIVATE KEY-----",
                           b"-----BEGIN PRIVATE KEY-----", b"-----BEGIN PGP PRIVATE KEY BLOCK-----"],
                          [b"-----BEGIN PUBLIC KEY-----", b"-----BEGIN CERTIFICATE-----"]),
    "gate-root-key": ([b'"marker":"TESSERACT-GATE-KEY-ROOT"'], [b"TESSERACT-GATE"]),
    "gate-key": ([b"TESSERACT-GATE-KEY-SIGN", b"TESSERACT-GATE-KEY-SERVICE"], [b"TESSERACT-GATE-KEY-"]),
    "aws-access-key-id": ([b"AKIAIOSFODNN7EXAMPLE", b"ASIA" + b"Z" * 16], [b"AKIAIOSFODNN7EXAMPL", b"AKIA" + b"z" * 16]),
    "github-token": ([b"ghp_" + b"a" * 36, b"github_pat_" + b"B" * 82], [b"ghp_" + b"a" * 35]),
    "google-api-key": ([b"AIza" + b"B" * 35], [b"AIza" + b"B" * 34]),
    "slack-token": ([b"xoxb-1234567890-abcdefghij"], [b"xoxz-1234567890-abcdefghij"]),
    "stripe-live-key": ([b"sk_live_" + b"a" * 24], [b"sk_test_" + b"a" * 24]),
    "anthropic-key": ([b"sk-ant-api03-" + b"x" * 40], [b"sk-ant-"]),
    "openai-key": ([b"sk-proj-" + b"y" * 40, b"sk-" + b"Z" * 48], [b"sk-short", b"sk-ant-api03-" + b"x" * 40]),
    "service-account-json": ([b'{"type": "service_account", "private_key": "x"}'], [b'{"type": "authorized_user"}']),
    "url-credentials": ([b"https://user:pa55word@example.com/x"], [b"https://example.com/user@x", b"mailto:a@b.c"]),
    "wallet-private-key": ([b"private_key = 0x" + b"ab" * 32], [b"sha256: " + b"ab" * 32]),
    "seed-phrase": ([b"abandon " * 11 + b"about"], [b"abandon " * 10 + b"about"]),
}
WARN = {
    "password-assignment": ([b'password = "hunter2hunter2"'], [b'password = ""']),
    "jwt": ([b"eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U"],
            [b"eyJhbGciOiJIUzI1NiJ9"]),
    "high-entropy": ([b"yvaDjPEHSpFV7kllcLPBuKWMZoP+T5pwsaaSIfKZ1pA"],
                     [b"a" * 40, b"abcdefghijklmnopqrstuvwxyzabcdefghijklmn"]),
}

@pytest.mark.parametrize("rule,hit,miss", [(r, h, m) for r, (h, m) in (STOP | WARN).items()])
def test_rule_vectors(rule, hit, miss):
    for text in hit:
        found = scan_bytes(b"x = 1\n" + text + b"\n", name="a.txt", key=KEY)
        f = [x for x in found if x.rule == rule]
        assert f and f[0].location == "line 2" and f[0].severity == ("stop" if rule in STOP else "warn")
        assert text not in repr(found).encode()
    for text in miss:
        assert rule not in {x.rule for x in scan_bytes(text, name="a.txt", key=KEY)}

def test_anthropic_key_is_not_also_openai():
    assert {f.rule for f in scan_bytes(b"sk-ant-api03-" + b"x" * 40, name="a", key=KEY)} & {"openai-key"} == set()

@pytest.mark.parametrize("name,hit", [("id_ed25519", True), ("id_rsa", True), (".env", True), ("server.pem", True),
    ("cert.p12", True), ("b.pfx", True), (".netrc", True), ("id_ed25519.pub", False), ("env.txt", False), ("talk.key", False)])
def test_key_file_names(name, hit):
    assert ("key-file-name" in {f.rule for f in scan_bytes(b"", name=name, key=KEY)}) is hit

def test_root_key_not_overridable():
    f = [x for x in scan_bytes(b"TESSERACT-GATE-KEY-ROOT", name="a", key=KEY) if x.rule == "gate-root-key"][0]
    assert f.overridable is False

def test_keyed_ids():
    a = scan_bytes(b"AKIAIOSFODNN7EXAMPLE", name="a", key=KEY)[0]
    b = scan_bytes(b"AKIAIOSFODNN7EXAMPLE", name="a", key=b"j" * 32)[0]
    assert a.keyed == keyed_hash(KEY, "aws-access-key-id", b"AKIAIOSFODNN7EXAMPLE") != b.keyed
    assert a.display_id == a.keyed[:16]

def test_archives(tmp_path):    # zip member a.txt with the AWS id on line 2 → location "member a.txt line 2"; same for tar
def test_opaque_cases(tmp_path):  # %PDF- file; > max_bytes; nested zip inside zip; encrypted member (flag_bits |= 1);
                                  # members > archive_members → each yields exactly one severity "opaque", keyed None
```

- [ ] **Step 2: Run them to watch them fail.**

- [ ] **Step 3: Implement it, vendor the word list, and add the package data:**

```toml
[tool.hatch.build.targets.wheel.force-include]
"src/tesseract_gate/checks/bip39_english.txt" = "tesseract_gate/checks/bip39_english.txt"
```

Hatchling includes non-Python files inside `packages` anyway. Keep the line only if `python -m build` leaves the file out.

- [ ] **Step 4: Run them to see them pass.** Run `.venv/bin/python -m pytest -v`; expect all PASS.

- [ ] **Step 5: Commit**

```bash
git add src/tesseract_gate/checks tests/test_secrets.py pyproject.toml
git commit -m "feat(checks): secret scan with keyed findings and archive limits"
```

### Task 7: `checks.documents` — built-in rules and threat lists

**Files:**
- Create: `src/tesseract_gate/checks/documents.py`, `tests/test_documents.py`.

**Interfaces:**
- **Consumes:** `Finding`; `advisory.Effective` and `advisory.normalize_name`.
- **Produces:**
  - **The extension and character sets:**
    - `DOC_EXTS = {".pdf",".doc",".docx",".xls",".xlsx",".ppt",".pptx",".odt",".ods",".odp",".rtf",".txt",".csv",".md",".jpg",".jpeg",".png",".gif",".heic",".mp3",".mp4",".mov",".zip"}`
    - `EXEC_EXTS = {".exe",".scr",".bat",".cmd",".com",".pif",".js",".jse",".vbs",".vbe",".wsf",".ps1",".sh",".command",".app",".jar",".msi",".lnk",".hta",".py"}`
    - `MACRO_EXTS = {".docm",".dotm",".xlsm",".xltm",".xlam",".pptm",".potm",".ppam",".sldm"}`
    - `BIDI = {"\u200e","\u200f","\u202a","\u202b","\u202c","\u202d","\u202e","\u2066","\u2067","\u2068","\u2069"}`
  - `EXEC_MAGIC = (b"\x7fELF", b"MZ", b"\xfe\xed\xfa\xce", b"\xfe\xed\xfa\xcf", b"\xce\xfa\xed\xfe", b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe", b"#!")`
  - `builtin_findings(name: str, head: bytes, path: Path | None) -> tuple[Finding, ...]`. Every finding has severity `threat` and source `builtin`. The rules:
    - `exec-as-document`: a document extension over executable magic;
    - `double-extension`: the last extension is in `EXEC_EXTS` and the one before it is in `DOC_EXTS`;
    - `macro-office`: a `MACRO_EXTS` file, or a ZIP holding a `*/vbaProject.bin` member;
    - `bidi-name`: the name contains a `BIDI` character.
  - `is_known_document(name: str, head: bytes) -> bool`. It is true for a `DOC_EXTS` extension, or for known magic: `%PDF-`, `PK\x03\x04`, `\xff\xd8\xff`, `\x89PNG`, or text that decodes as UTF-8.
  - `threat_findings(name: str, path: Path, effective: Effective, chunk: int = 1 << 20) -> tuple[Finding, ...]`. Every finding has severity `threat`, and its source is the advisory's source. The rules:
    - `threat-name`: an exact normalised name;
    - `threat-glob`: `fnmatch.fnmatchcase` on the normalised name (root globs only);
    - `threat-literal`: the file is streamed in chunks overlapping by `max_literal_len - 1`, and the location is `offset N`.

- [ ] **Step 1: Write the failing tests** in `tests/test_documents.py`

```python
@pytest.mark.parametrize("name,head,rule", [
    ("report.pdf", b"\x7fELF\x02", "exec-as-document"), ("report.pdf", b"MZ\x90\x00", "exec-as-document"),
    ("notes.txt", b"#!/bin/sh\n", "exec-as-document"), ("invoice.pdf.exe", b"MZ", "double-extension"),
    ("photo.jpg.js", b"var a", "double-extension"), ("budget.xlsm", b"PK\x03\x04", "macro-office"),
    ("cod\u202egnp.exe", b"MZ", "bidi-name")])
def test_builtin_flags(name, head, rule):
    assert rule in {f.rule for f in builtin_findings(name, head, None)}

@pytest.mark.parametrize("name,head", [("report.pdf", b"%PDF-1.7"), ("archive.tar.gz", b"\x1f\x8b"), ("notes.txt", b"hi")])
def test_builtin_clean(name, head):
    assert builtin_findings(name, head, None) == ()

def test_docx_with_vba_project(tmp_path):   # zip with word/vbaProject.bin → macro-office; plain docx zip → ()
def test_threat_name_and_glob(tmp_path):
    eff = Effective(names={"invoice.pdf": "machine"}, globs=("*.scr",))
    assert {(f.rule, f.source) for f in threat_findings("INVOICE.PDF", p, eff)} == {("threat-name", "machine")}
    assert {(f.rule, f.source) for f in threat_findings("x.scr", p, eff)} == {("threat-glob", "root")}
def test_literal_across_chunk_boundary(tmp_path):
    lit = b"EVIL-PAYLOAD-0123456789"; data = b"a" * (1024 - 5) + lit + b"b" * 100
    (tmp_path / "f").write_bytes(data); eff = Effective(literals=((lit, "machine"),))
    got = threat_findings("f", tmp_path / "f", eff, chunk=1024)
    assert [(f.rule, f.location) for f in got] == [("threat-literal", f"offset {1024 - 5}")]
```

- [ ] **Step 2: Run them to watch them fail.** **Step 3: Implement it.** **Step 4: Run `.venv/bin/python -m pytest -v` and see all PASS.**

- [ ] **Step 5: Commit**

```bash
git add src/tesseract_gate/checks/documents.py tests/test_documents.py
git commit -m "feat(checks): built-in document rules and threat-list matching"
```

### Task 8: `decide` — the pure decision

**Files:**
- Create: `src/tesseract_gate/decide.py`, `tests/test_decide.py`.
- Modify: `tests/factory.py`.

**Interfaces:**
- **Consumes:** `trust.classify`, `TrustState`; `advisory.Effective`, `BlockSource`; `checks.Finding`.
- **Produces:**
  - **The four record types:**
    - `@dataclass(frozen=True) class Request: boundary: str; direction: str; kind: str; subject: str; content: bytes | Path; signature: object | None; context: Mapping[str, object] = field(default_factory=dict)`
    - `@dataclass(frozen=True) class Facts: sha256: str | None; size: int | None; findings: tuple[Finding, ...] = (); bundle: Mapping[str, tuple[int, str]] | None = None; unreadable: str | None = None; known_document: bool = True`
    - `@dataclass(frozen=True) class State: healthy: bool; trust: TrustState; effective: Effective; local_releases: frozenset[str] = frozenset(); overrides: frozenset[str] = frozenset(); feed_stale: bool = False; health: tuple[str, ...] = ()`
    - `@dataclass(frozen=True) class Decision: verdict: str; reasons: tuple[str, ...]; findings: tuple[Finding, ...] = (); sha256: str | None = None; signer: str | None = None; log_seq: int | None = None; sig_id: str | None = None; evidence: str | None = None; claimed: str | None = None; sig_status: str | None = None`
  - `KINDS = frozenset({("in", "code"), ("in", "document"), ("out", "document"), ("out", "commits")})`, keyed by `(direction, kind)`. `decide` never branches on `boundary` (§13: it "knows no boundary by name"). Sub-projects 2 and 3 add kinds here, and they get the rules of their direction.
  - `decide(request: Request, facts: Facts, state: State, now: int) -> Decision`
- **Factory additions:** `state(trust, effective=Effective(), **kw) -> State` and `req(kind, direction="in", signature=None, subject="tool.py") -> Request`.

**The rules, in order (§6.3).** Reason codes are fixed.

1. **Health and shape.**
   - Not healthy → `deny` with `("unhealthy",)`.
   - `boundary` not a non-empty string, or `(direction, kind)` not in `KINDS` → `deny` with `("malformed",)`.
   - `facts.unreadable` → `deny` with `("unreadable",)`.
2. **Stale feed.** `state.feed_stale` and `policy.stale_feed == "deny_code"` and kind is code → `deny` with `("stale_feed",)`.
3. **Classify the signature.** `sig = classify(request.signature, sha256=facts.sha256, size=facts.size, name=request.subject, bundle=facts.bundle, ...)` with `min_suite = effective.min_suite`.
   - It is a **code signature** when `sig.status == "accepted"` and `sig.purpose == "code"`.
   - It is **E1 evidence** when `sig.status == "false"` and either:
     - kind is code, or
     - kind is document and the purpose is code.

     Then set `evidence="false_signature"` and `claimed=sig.claimed`.
4. **Blocks.** Look at `blocks.get(facts.sha256)`.
   - **Any `root` source** → stop. Incoming document → `quarantine`; otherwise `deny`. Reason `blocked_root`.
   - **`manual` sources.** A source is lifted when either:
     - a code signature exists whose `sig.machine` differs from the source's machine; or
     - `facts.sha256 in state.local_releases`.

     If any source stays unlifted → incoming document `quarantine`, otherwise `deny`, with `blocked_manual`.
   - **`auto` sources.**
     - For kind code without a code signature → `deny` with `blocked_auto`.
     - For other kinds, add `auto_block_noted` to the reasons and continue.
   - **A provenance signature never lifts a block.**
5. **Incoming code.** The result follows `sig.status`; a code signature allows.

   | `sig.status` | verdict | reason |
   |---|---|---|
   | code signature (`accepted`, purpose code) | `allow` | `signed` |
   | `none` | `ask` | `unsigned` |
   | `accepted` with purpose provenance | `ask` | `provenance_only` |
   | `untrusted` | `ask` | `untrusted_signature` |
   | `weak` | `ask` | `weak_signature` |
   | `false` | `deny` | `false_signature` |
   | `revoked` | `deny` | `revoked_signature` |
   | `retired_unlisted` | `deny` | `retired_unlisted` |
6. **Incoming, any kind other than code** (today: document).
   - **Quarantine on any of these:**
     - a `threat` finding with source `root` → `threat_root`. A local release does not lift it.
     - another `threat` finding (`machine` or `builtin`) → `threat`, unless `sha256 in local_releases`;
     - a `.gsig` whose status is `false`, `revoked` or `retired_unlisted` → that status as the reason, unless it was released locally;
     - `policy.unknown_document == "quarantine"` and `not facts.known_document` → `unknown_document`, unless it was released locally.
   - Otherwise `allow`, with reason `clean` or `released_locally`.
7. **Outgoing, any kind.**
   - **A `stop` finding:**
     - overridable, with its `keyed` in `state.overrides` → `overridden`;
     - otherwise → `ask` with `secret_stop`. A `gate-root-key` finding can never be overridden.
   - **An `opaque` finding** → `opaque_out`:
     - `allow` → allow, adding `opaque`;
     - `ask` → `ask` with `opaque`;
     - `deny` → `deny` with `opaque`.
   - Otherwise `allow`, with `clean` and `warn` when warnings exist.
8. **Anything else** → `deny` with `("malformed",)`.

`Decision.signer` is `sig.kid`, and `Decision.sig_id` is `sig.sig_id`. Every finding is copied into `Decision.findings`.

- [ ] **Step 1: Write the failing tests** in `tests/test_decide.py`. These must cover:

```python
def test_unhealthy_denies_everything()                 # verdict deny, reasons ("unhealthy",) for every KINDS combo
def test_malformed_and_unreadable()                    # ("in","commits"), boundary "" → malformed; facts.unreadable → unreadable
def test_decide_ignores_boundary_name()                # the same request with boundary "file" or "x-new" → the same Decision
def test_stale_feed_deny_code_only_for_code()
def test_root_block_denies_signed_code_and_quarantines_documents()
def test_manual_block_lifted_by_other_machine_code_signature()
def test_manual_block_holds_against_own_machine_signature()
def test_manual_block_holds_against_provenance_signature()
def test_manual_block_lifted_by_local_release_but_root_never()
def test_auto_block_denies_unsigned_code_with_blocked_auto()
def test_auto_block_lifted_by_any_accepted_code_signature()
def test_auto_block_ignores_documents()                # verdict allow, "auto_block_noted" in reasons
@pytest.mark.parametrize("status,verdict,reason", [("accepted", "allow", "signed"), ("none", "ask", "unsigned"),
    ("untrusted", "ask", "untrusted_signature"), ("weak", "ask", "weak_signature"), ("false", "deny", "false_signature"),
    ("revoked", "deny", "revoked_signature"), ("retired_unlisted", "deny", "retired_unlisted")])
def test_incoming_code(status, verdict, reason)       # build each status with factory keys and certs
def test_code_false_signature_carries_evidence_and_claimed()
def test_document_code_gsig_false_is_evidence_but_provenance_false_is_not()
def test_document_threats_and_releases()               # root threat ignores release; machine/builtin lifted by release
def test_document_unknown_type_policy()
def test_out_secret_override_and_root_key()
@pytest.mark.parametrize("mode,verdict", [("allow", "allow"), ("ask", "ask"), ("deny", "deny")])
def test_out_opaque_policy(mode, verdict)
@settings(max_examples=300, deadline=None)
@given(requests(), facts(), signatures())               # strategies: KINDS and invalid combos, junk signatures
def test_decide_never_raises(r, f, s):
    assert decide(replace(r, signature=s), f, STATE, T0).verdict in {"allow", "deny", "quarantine", "ask"}
```

- [ ] **Step 2: Run them to watch them fail.** **Step 3: Implement `decide.py`.** **Step 4: Run `.venv/bin/python -m pytest -v` and see all PASS.**

- [ ] **Step 5: Commit**

```bash
git add src/tesseract_gate/decide.py tests
git commit -m "feat(decide): the pure decision rules, blocks by class and E1 evidence"
```

### Task 9: `log` — the hash-chained log

**Files:**
- Create: `src/tesseract_gate/log.py`, `tests/test_log.py`.

**Interfaces:**
- **Produces:**
  - `FIELDS = ("seq", "ts", "prev", "event", "boundary", "direction", "kind", "subject", "sha256", "size", "verdict", "reasons", "actor", "sig_id", "detail")`
  - `class LogError(Exception)`
  - `entry_hash(entry: dict) -> str`, which is `sha256(canonical(entry))`.
  - `class Log`, constructed as `Log(directory: Path, genesis: str)`. Its files are `log.jsonl`, `tip.json` and `lock`.
    - `append(ts: int, event: str, **fields) -> int`:
      - missing fields become `None`;
      - `subject` is cut to 1024 characters;
      - `detail` is a dict whose values are JSON scalars or lists of them;
      - it takes an exclusive `fcntl.flock`, appends one canonical line, fsyncs, and writes `tip.json` through a temp file and `os.replace`;
      - it returns the seq.
    - `tip() -> tuple[int, str] | None` and `remembered_tip() -> tuple[int, str] | None`
    - `entries() -> Iterator[dict]`
    - `verify() -> tuple[bool, int | None]`, returning OK and the first bad seq.

**How the chain works.**
- Seq numbers run 1, 2, 3, ….
- The first entry's `prev` is `genesis`, the service kid. Each later `prev` is `entry_hash` of the entry before it.
- `verify` also fails when the last entry differs from `remembered_tip()`.

- [ ] **Step 1: Write the failing tests** in `tests/test_log.py`

```python
def test_chain(tmp_path):
    log = Log(tmp_path, genesis="g" * 64)
    assert log.append(T0, "enroll") == 1 and log.append(T0, "decision", verdict="allow") == 2
    e1, e2 = list(log.entries())
    assert e1["prev"] == "g" * 64 and e2["prev"] == entry_hash(e1) and set(e2) == set(FIELDS)
    assert log.verify() == (True, None) and log.tip() == log.remembered_tip() == (2, entry_hash(e2))

@pytest.mark.parametrize("damage", ["edit", "delete_middle", "reorder", "truncate_last"])
def test_verify_detects(tmp_path, damage):   # 3 entries, damage the file accordingly → verify() == (False, <seq>)

def test_subject_cut_and_one_line_per_entry(tmp_path):
    log = Log(tmp_path, "g" * 64); log.append(T0, "decision", subject="a\nb" + "x" * 2000)
    (e,) = log.entries(); assert len(e["subject"]) == 1024
    assert (tmp_path / "log.jsonl").read_bytes().count(b"\n") == 1

def test_surrogate_name(tmp_path):
    log = Log(tmp_path, "g" * 64); log.append(T0, "decision", subject=os.fsdecode(b"bad\xffname"))
    assert log.verify() == (True, None)

def _worker(d):
    log = Log(Path(d), "g" * 64)
    for _ in range(50):
        log.append(T0, "decision")

def test_concurrent_appends_keep_chain(tmp_path):            # Review Focus 4
    ctx = multiprocessing.get_context("spawn")
    ps = [ctx.Process(target=_worker, args=(str(tmp_path),)) for _ in range(2)]
    [p.start() for p in ps]; [p.join() for p in ps]
    log = Log(tmp_path, "g" * 64)
    assert [e["seq"] for e in log.entries()] == list(range(1, 101)) and log.verify() == (True, None)
```

- [ ] **Step 2: Run them to watch them fail.** **Step 3: Implement `log.py`.** **Step 4: Run `.venv/bin/python -m pytest -v` and see all PASS.**

- [ ] **Step 5: Commit**

```bash
git add src/tesseract_gate/log.py tests/test_log.py
git commit -m "feat(log): append-only hash-chained log with a remembered tip"
```

**Part A checkpoint.**
1. Push `gate-a`.
2. Open a PR to `master` titled "tesseract-gate part A: the trust core". It carries the spec, this plan and Tasks 1–9.
3. Wait for CI on Ubuntu and macOS.

---

## Part B — one machine

### Task 10: `clock`, `home`, `keys`, `prompts`

**Files:**
- Create: `src/tesseract_gate/{clock,home,keys,prompts}.py`, `tests/test_home.py`.
- Modify: `tests/conftest.py`.

**Interfaces:**
- **Produces:**
  - **`clock.now() -> int`**: `int(time.time())`. Tests monkeypatch it through the `frozen_now` fixture, which sets T0 and returns a setter.
  - **`home.Config`:**
    - `@dataclass(frozen=True) class Config: machine: str | None; feed_remote: str | None; inbox: Path; interpreters: Mapping[str, tuple[str, ...]]; scan: ScanLimits; alerts: bool; redact_names: bool; release_repo: str | None; installer: str; local_policy: Mapping[str, object]`
    - `class ConfigError(Exception)`
  - **`home.Home`:** `@dataclass(frozen=True) class Home: root: Path`.
    - `@classmethod locate(cls, environ: Mapping[str, str] = os.environ) -> Home`: `$GATE_HOME`, else `~/.tesseract-gate`.
    - **Path properties:**

      | property | path |
      |---|---|
      | `config_file` | `config.toml` |
      | `trust` | `trust/` |
      | `certs` | `trust/certs/` |
      | `local` | `trust/local/` |
      | `pin_file` | `trust/root.json` |
      | `keys` | `keys/` |
      | `feed` | `feed/` |
      | `log_dir` | `log/` |
      | `quarantine` | `quarantine/` |
      | `inbox` | `inbox/` |
      | `accepted` | `inbox/accepted/` |
      | `sigs` | `sigs/` |
      | `alerts` | `alerts/` |
      | `run` | `run/` |

    - `ensure() -> None`: creates every directory, mode 0700.
    - `permission_problems() -> list[str]`. The codes:
      - `home_mode`: the home is not 0700;
      - `home_owner`: not owned by `os.getuid()`;
      - `symlink:<name>`: a symlink among the home, `keys`, `trust` or `log`;
      - `mode:keys/<file>`: a key file that is not 0600.
    - `load_config() -> tuple[Config, list[str]]`: `tomllib`. Unknown keys produce warnings; a wrong type raises `ConfigError`.
  - **`DEFAULT_INTERPRETERS`:** `{".py": ("python3",), ".sh": ("/bin/sh",), ".bash": ("bash",), ".zsh": ("zsh",)}`
  - **`keys`:**
    - **File names:**
      - `SIGN_FILE = "sign.key"`, `SERVICE_FILE = "service.key"`, `OVERRIDE_FILE = "override.key"`
      - `ROOT_KEY = "tesseract-gate-root.key"`, `ROOT_PUB = "tesseract-gate-root.pub.json"`
    - **Writing and reading:**
      - `write_new(path: Path, data: bytes, mode: int = 0o600) -> None`: `O_CREAT | O_EXCL`, then fsync.
      - `write_wrapped(path, key, role, passphrase)` and `read_wrapped(path, role, passphrase) -> PrivateKey`
      - `write_service(path, key)` and `read_service(path) -> PrivateKey`
      - `new_override_key(path) -> bytes`, 32 random bytes; `read_override_key(path) -> bytes`
      - `kid_in_file(path) -> str`: reads the `kid` field without a passphrase.
    - `same_volume(a: Path, b: Path) -> bool`: compares the `st_dev` of the nearest existing ancestors.
  - **`prompts`:** `interactive() -> bool` (stdin and stdout are both TTYs), `ask(prompt: str) -> str`, `ask_secret(prompt: str) -> str` (getpass), `say(text: str) -> None` (stderr).
- **Fixture `scripted`** (in conftest) monkeypatches `prompts.interactive`, `prompts.ask` and `prompts.ask_secret`.
  - It returns an object with `.tty: bool = True` and `.answers: list[str]`, consumed in order.
  - It fails the test if an answer is missing.

**The config file.** Every key is optional; the defaults are shown.

```toml
machine = "laptop"                 # else --machine at enroll
feed_remote = "git@github.com:OWNER/tesseract-gate-feed.git"
inbox = "~/.tesseract-gate/inbox"
alerts = true
redact_names = false
release_repo = "OWNER/tesseract-gate-feed"   # default: the repository of feed_remote
installer = "uv"                   # or "pipx"
[interpreters]                     # extension → argv prefix; merged over DEFAULT_INTERPRETERS
".py" = ["python3"]
[scan]                             # ScanLimits fields
[policy]                           # only stricter values (policy.apply_local)
```

- [ ] **Step 1: Write the failing tests** in `tests/test_home.py`:
  - `test_locate_env_and_default`;
  - `test_ensure_makes_0700_dirs`;
  - `test_permission_problems` [Review Focus 5]:
    - home 0755 → `"home_mode"`;
    - `keys/sign.key` 0644 → `"mode:keys/sign.key"`;
    - `keys` replaced by a symlink → `"symlink:keys"`;
  - `test_config_defaults_types_and_unknown_keys`;
  - `test_config_local_policy_passed_through`, with stricter filtering left to `apply_local`;
  - `test_wrapped_and_service_key_files`, with `fast_kdf`: modes are 0600, markers present, and `kid_in_file` reads without a passphrase;
  - `test_write_new_refuses_existing`;
  - `test_same_volume`: `tmp_path` and `tmp_path/"x"` → True;
  - `test_scripted_prompts`.

- [ ] **Step 2: Run them to watch them fail.** **Step 3: Implement the four modules.** **Step 4: Run `.venv/bin/python -m pytest -v` and see all PASS.**

- [ ] **Step 5: Commit**

```bash
git add src/tesseract_gate tests
git commit -m "feat(home): home layout, config, key files and prompts"
```

### Task 11: CLI skeleton, `gate init`, `gate enroll`, `gate root certify | backup | check`

**Files:**
- Create: `src/tesseract_gate/cli.py`, `src/tesseract_gate/enroll.py`, `tests/test_cli_enroll.py`.
- Modify: `tests/conftest.py`.

**Interfaces:**
- **Consumes:** Task 10 (`Home`, `keys`, `prompts`, `clock`); `crypto.wrap_key` and `crypto.unwrap_key`; `trust.cert_from_object`; `log.Log`.
- **Produces:**
  - **`cli`:**
    - `main(argv: list[str] | None = None) -> int`
    - Exit constants: `EXIT_OK = 0`, `EXIT_DENIED = 20`, `EXIT_QUARANTINED = 21`, `EXIT_OWNER_NEEDED = 22`, `EXIT_UNHEALTHY = 23`, `EXIT_USAGE = 2`.
    - A global `--json` flag.
  - **`enroll`:**
    - `fingerprint_ok(typed: str, full: str) -> bool`: the 16 typed hex characters equal `full[:16]`, after stripping and lowercasing.
    - `init_root(home: Home, root_dir: Path, *, force: bool, passphrase: str) -> str`. It writes:
      - `ROOT_KEY` (wrapped, role root) and `ROOT_PUB` (a `root_pin` with `previous: []`) in `root_dir`;
      - the pin at `home.pin_file`.

      It returns the root kid.
    - `make_request(home: Home, machine: str, sign_passphrase: str) -> tuple[dict, str]`. It creates:
      - `keys/sign.key`, wrapped;
      - `keys/service.key`;
      - `keys/override.key`.

      It returns the `cert_request` and its fingerprint, which is `sha256(canonical(request))`.
    - `certify_request(root: PrivateKey, request: dict, now: int, days: int) -> list[dict]`. It makes two certs: `not_before = now`, `not_after = now + days * 86400`, a fresh serial each.
    - `install_certs(home: Home, certs: list[dict], now: int) -> None`. It checks that:
      - each cert chains to the pin;
      - the kids match `keys/sign.key` and `keys/service.key`.

      Then it writes `trust/certs/<kid>/<serial>.json`, creates the log with genesis = the service kid, and appends `event="enroll"` with `detail={"root": pin_kid, "machine": label}`.
    - `backup_root(src_dir: Path, dst_dir: Path, src_passphrase: str, dst_passphrase: str, *, force: bool) -> str`. It re-wraps the key with a fresh salt, then reads it back and checks the kid.
    - `check_root(root_dir: Path, passphrase: str) -> str`
- **Fixtures (conftest):**
  - `root_dir`: a `tmp_path / "rootdev"`.
  - `gate_home`. It sets `GATE_HOME`, uses `fast_kdf` and `frozen_now`, and runs `init --force` then `enroll --machine laptop --root-dir R --force` with scripted passphrases. It returns `SimpleNamespace(home, root_dir, root_pass, sign_pass, scripted)`.

**Commands (§8):**
- **`gate init --root-dir DIR [--force]`**
  - It refuses (exit 2) when:
    - `same_volume(DIR, home)` without `--force`;
    - a pin already exists;
    - the passphrase is weak or the two entries differ.
  - It prints `Root fingerprint: <kid in groups of 4>` and `Write it down.`
- **`gate enroll --machine LABEL [--root-dir DIR] [--root-pub FILE] [--force] [--request-out FILE]`**
  - It needs a pin. If there is none, it reads `ROOT_PUB` from `--root-dir` or `--root-pub`, shows the fingerprint, asks for the first 16 characters, then pins.
  - With `--root-dir`, it asks for the root passphrase and installs straight away.
  - Otherwise it writes the request to `--request-out` and prints its fingerprint.
  - It refuses (exit 2) when `keys/sign.key` or `keys/service.key` already exists. Rotating a machine's keys after a compromise (§6.5) is not a command of its own: the root revokes the old keys (`gate root advise revoke-key`, Task 18), and the machine enrolls again in a fresh home. Keys and logs never migrate.
- **`gate enroll --install CERTS`** installs a certificate file made by `gate root certify`.
- **`gate root certify REQUEST --root-dir DIR --out CERTS`**
  - It shows the request fingerprint, asks for the first 16 characters and the root passphrase.
  - It writes a JSON list of two certs.
- **`gate root backup --root-dir DIR --to DIR2 [--force]`**
  - It refuses when `DIR2 == DIR`, or when DIR2 is on the home volume without `--force`.
- **`gate root check --root-dir DIR`** prints the fingerprint and signs nothing.

**Logging.** Every `gate root …` command appends `event="root_signed"` (with `detail.what` and `detail.ids`) when the machine is enrolled.

- [ ] **Step 1: Write the failing tests** in `tests/test_cli_enroll.py`:
  - `test_init_creates_root_and_pin`: the key file is 0600 and contains `TESSERACT-GATE-KEY-ROOT`; the pin kid equals the printed fingerprint.
  - `test_init_refusals`, each returning 2: same volume without `--force`; a second init; a 19-character passphrase; mismatched entries.
  - `test_enroll_with_root_dir`:
    - two certs, with roles `sign` and `service`;
    - `not_after - not_before == 365 * 86400`;
    - the log's first entry has `prev` = the service kid and event `enroll`;
    - `keys/sign.key` holds `TESSERACT-GATE-KEY-SIGN`.
  - `test_enroll_by_request_then_certify_then_install`: the request carries no private material (`"seed"` does not appear in it).
  - `test_enroll_wrong_fingerprint_writes_nothing`.
  - `test_root_backup_and_check`:
    - the backup unwraps with its own passphrase and has the same kid;
    - `check` on either device prints the same fingerprint;
    - backing up to the same directory → 2.
  - `test_root_commands_log_root_signed`.

- [ ] **Step 2: Run them to watch them fail.** **Step 3: Implement it.** **Step 4: Run `.venv/bin/python -m pytest -v` and see all PASS.**

- [ ] **Step 5: Commit**

```bash
git add src/tesseract_gate/cli.py src/tesseract_gate/enroll.py tests
git commit -m "feat(cli): init, enroll and the root device commands"
```

### Task 12: `Gate`, state loading, self-check, alert queue, `gate status`, `gate log verify`

**Files:**
- Create: `src/tesseract_gate/{gate,selfcheck,feedfiles,alerts}.py`, `tests/test_gate.py`.
- Modify: `src/tesseract_gate/cli.py`, `tests/factory.py`.

**Interfaces:**
- **Consumes:** Tasks 4–11.
- **Produces:**
  - **`feedfiles`:**
    - `@dataclass class FeedObjects`, with these fields:
      - `certs: list[object]`
      - `advisories: dict[str, dict[int, object]]`
      - `retire_lists: dict[str, bytes]`
      - `manifests: dict[str, list[object]]`
    - `read_objects(feed_dir: Path) -> FeedObjects`. It reads:
      - `certs/<kid>/<serial>.json`;
      - `advisories/<kid>/<NNNNNNNN>.json`. A parse failure is stored as a `ParseError` instance in its slot;
      - `retired/<kid>.json`;
      - `manifests/<kid>/<issued_at>.json`.

      Unknown paths are ignored.
    - `write_object(feed_dir: Path, obj: dict) -> Path`, which picks the path from the type.
    - `write_retire_list(feed_dir: Path, kid: str, ids: Iterable[str]) -> str`, which returns the `list_sha256`.
  - **`alerts`:**
    - `queue_alert(home: Home, kind: str, key: str, summary: Mapping[str, object]) -> None`. It writes or updates `alerts/queue/<kind>-<key[:16]>.json`, holding the count, `first_at` and `last_at`. Values are scalars only.
    - `pending(home) -> list[dict]`
  - **`gate.load_state(home: Home, config: Config, now: int) -> tuple[State, dict]`.** It works through these steps:
    1. the pin gives the roots;
    2. it gathers certs from `trust/certs` and `feed/certs`;
    3. it builds a preliminary trust;
    4. it runs `verify_chains` on the feed advisories;
    5. it takes `trust_statements` and the retire lists;
    6. it builds the final trust and runs `fold`;
    7. it applies `apply_local`;
    8. it loads the local objects, `trust/local/overrides/*.json` and `trust/local/releases/*.json`, keeping only those signed by this machine's own sign kid under a valid certificate.

    The returned `dict` holds `chains`, `objects` and `warnings`.
  - **`selfcheck.health(home: Home, config: Config, now: int, log: Log | None, pin_kid: str | None) -> tuple[list[str], str]`**, returning the problems and the mode.
    - The problem codes:
      - `mldsa_missing`;
      - the `permission_problems` codes;
      - `not_enrolled` and `pin_missing`;
      - `pin_mismatch`: the pin's kid differs from the root in the latest `enroll`, `reroot` or `root_rotated` log entry;
      - `log_broken` and `log_tip_mismatch`;
      - `clock_behind`: the last entry's `ts` exceeds `now + 300`.
    - The mode is always `"dev"` until Task 22.
  - **`gate.Gate`:**
    - Attributes: `home`, `config`, `now`, `state: State`, `log: Log | None`, `machine: str | None`, `sign_kid`, `service_kid`, `mode: str`.
    - `@classmethod open(cls, home: Home, now: int) -> Gate`. It never raises. Any exception gives an unhealthy state with `health=("internal_error",)`.
    - `measure(request: Request) -> Facts`. It does the I/O:
      - it streams the SHA-256 and size (for `bytes` content it hashes the bytes);
      - for code it hashes `request.context["bundle_files"]` (a `dict[str, bytes]` the adapter read once) into `Facts.bundle` when present; it never reads a bundle file again;
      - the findings come from the checker registered for `(direction, kind)` in `CHECKERS`.

      It never raises; a failure fills `unreadable`.
    - `CHECKERS: dict[tuple[str, str], Callable[[Gate, Request, Path | bytes], tuple[tuple[Finding, ...], bool]]]` returns the findings and `known_document`. It is the §13 extension point: sub-projects 2 and 3 register their kinds here.
      - `("in", "document")` → `builtin_findings` + `threat_findings` + `is_known_document`;
      - `("out", "document")` → `scan_path` with the override key;
      - `("in", "code")` → no findings: code is judged by its signature;
      - `("out", "commits")` → no checker: the git adapter passes its own `facts`.
    - `check(request: Request, *, facts: Facts | None = None, actor: str = "owner") -> Decision`. It runs `measure`, then `decide`, then logs with `event="decision"`, `detail={"findings": [...], "evidence": …}`.
      - When logging fails, an `allow` becomes `deny` with `("log_failed",)`.
      - Any exception gives `deny` with `("internal_error",)`.
      - Alerts are queued for:
        - `false_signature`, `revoked_signature`, `retired_unlisted`;
        - `quarantine`;
        - an `unhealthy` verdict.
    - `sign_key(prompt: str = "Sign key passphrase: ") -> PrivateKey`, `service_key() -> PrivateKey`, `override_key() -> bytes`.
    - `log_event(event: str, **fields) -> int | None` and `alert(kind: str, key: str, **summary) -> None`.
  - **`cli`:**
    - `gate status` prints health, mode, machine, each own key's standing and `not_after`, the policy, the alerts in the queue and the number of files in quarantine. It exits 23 when unhealthy.
    - In `dev` mode every command prints `tesseract-gate: dev mode (no release statement for <version>)` on stderr, once (§11: it "says so everywhere").
    - `gate log verify` exits 0 when the log is intact. Otherwise it exits 20 and prints the first bad seq.
- **Factory addition:** `put_feed(home, *objs)`, which writes objects into `home.feed` through `feedfiles.write_object`.

- [ ] **Step 1: Write the failing tests** in `tests/test_gate.py`:
  - `test_open_healthy_after_enroll(gate_home)`.
  - `test_unhealthy_reasons(gate_home, damage)`, parametrized [Review Focus 5]. Each damage gives `Gate.open(...).state.healthy is False`, the code in `health`, and `main(["status"]) == 23`. The damages:

    | damage | expected code |
    |---|---|
    | keys 0644 | `mode:keys/sign.key` |
    | home 0755 | `home_mode` |
    | `keys` is a symlink | `symlink:keys` |
    | pin replaced with another root | `pin_mismatch` |
    | `tip.json` edited | `log_tip_mismatch` |
    | `now` set 1,000 s before the last entry | `clock_behind` |
    | `crypto.mldsa_available` monkeypatched to False | `mldsa_missing` |

  - `test_check_logs_every_decision(gate_home)`: unsigned code from a script with no terminal → `ask`, and the log's last entry has `event == "decision"` and `verdict == "ask"`.
  - `test_allow_becomes_deny_when_log_fails(gate_home, monkeypatch)`: with `Log.append` raising `OSError`, signed code gives verdict `deny` and reasons `("log_failed",)`.
  - `test_check_never_raises(gate_home, monkeypatch)`: with `gate.decide` raising, the result is `deny` with `("internal_error",)`.
  - `test_check_never_raises_property(gate_home)`: Hypothesis, `max_examples=100`, with arbitrary `json_values()` as the signature of a code request over arbitrary bytes → the verdict is in `{"allow", "deny", "quarantine", "ask"}` and the log stays verifiable.
  - `test_dev_mode_notice_on_stderr(gate_home, capsys)`.
  - `test_measure_unreadable(gate_home)`: a vanished path → `deny` with `("unreadable",)`.
  - `test_local_objects_need_own_sign_key(gate_home)`: a `local_release` signed by another key is ignored; one signed by the own key is honoured.
  - `test_state_reads_feed_files(gate_home)`: a root `block_hash` written with `put_feed` appears in `state.effective.blocks`.
  - `test_status_and_log_verify_cli(gate_home)`: a damaged log gives `log verify` exit 20 and prints the seq.

- [ ] **Step 2: Run them to watch them fail.** **Step 3: Implement it.** **Step 4: Run `.venv/bin/python -m pytest -v` and see all PASS.**

- [ ] **Step 5: Commit**

```bash
git add src/tesseract_gate tests
git commit -m "feat(gate): state from signed objects, health, logged checks, status"
```

### Task 13: `gate sign` and `gate run`

**Files:**
- Create: `src/tesseract_gate/sigstore.py`, `src/tesseract_gate/runner.py`, `src/tesseract_gate/adapters/__init__.py`, `src/tesseract_gate/adapters/files.py`, `tests/test_sign_run.py`.
- Modify: `cli.py`.

**Interfaces:**
- **Consumes:** `Gate`, `Request`, `Decision`, `trust.classify`, `crypto.sign_object`, `checks.documents.threat_findings`.
- **Produces:**
  - **`sigstore`:**
    - `gsig_path(path: Path) -> Path` and `BUNDLE_SIG = ".bundle.gsig"`.
    - `find_signature(home: Home, path: Path, data: bytes) -> tuple[object | None, dict[str, bytes] | None, str]`. It returns the signature, the bundle files it read (`None` for a single file) and the name to classify with. It searches in order:
      1. beside the file, at `FILE.gsig`;
      2. the nearest ancestor `.bundle.gsig` listing the file, at most 8 levels up. Every listed file is read once and the name is its relative path;
      3. the store, at `sigs/<sha256>/*.json`, newest first.
    - `store(home: Home, sig: dict) -> Path`. A file subject goes to `sigs/<sha256>/<sig_id>.json`; a bundle to `sigs/bundles/<sig_id>.json`.
    - `stored_for(home: Home, sha256: str) -> list[object]`
  - **`runner`:**
    - `materialize(home: Home, files: Mapping[str, bytes]) -> Path` writes `run/<token_hex(8)>/`, with the directory 0700 and the files 0500.
    - `before_exec(original: Path) -> None` is a no-op hook for tests.
    - `interpreter_for(path: Path, config: Config, override: list[str] | None, data: bytes) -> list[str] | None`. It takes the first of these that applies:
      - `override`;
      - `config.interpreters[suffix]`;
      - `[]` when the data starts with `#!`, meaning the copy is executed directly;
      - `None`, which is a usage error.
    - `execute(argv: list[str], env_extra: Mapping[str, str]) -> int` returns the child's exit code; a signal N gives 128 + N.
  - **`adapters.files`:**
    - `sign_paths(gate: Gate, paths: list[Path], *, inspect: bool) -> int`
    - `sign_bundle(gate: Gate, directory: Path) -> int`
    - `inspect_and_sign(gate: Gate, path: Path, data: bytes) -> bool`
    - `run_path(gate: Gate, path: Path, args: list[str], *, interpreter: list[str] | None) -> int`

**Signing**
- **`gate sign FILE…`**
  - It asks for the sign passphrase once.
  - It writes `FILE.gsig` (purpose code, basis authored) and stores a copy.
  - It logs `event="sign"` with `sig_id`.
- **`gate sign --bundle DIR`** lists every regular file under DIR except `.bundle.gsig` and dotfiles, skipping symlinks. It refuses more than 10,000 files.
- **Blocked bytes:**
  - Bytes under a root block are refused (exit 20).
  - Bytes under a machine block: it first shows the evidence code, the issuing machine and the date, then asks for the whole 64-character digest.
- **`gate sign --inspect FILE`** works only at a terminal (otherwise exit 22).
  1. It shows the digest, the size, the type (`file` magic: text, or the first 16 bytes in hex) and the threat-list result.
  2. It pages a text file through `say`, 40 lines at a time, and only describes a binary file.
  3. It asks for the first 8 digest characters, then the sign passphrase.
  4. It signs with basis `inspected` and logs `event="sign"` with `detail.basis="inspected"`.

**Running (`gate run [--with ARGV…] FILE [ARGS…]`)**
1. Read the bytes and find the signature.
2. Call `gate.check(Request("file", "in", "code", name, data, sig, {"bundle_files": files}))`, where `files` is the dict `find_signature` returned (omitted for a single file). These same bytes are the ones materialized in step 3.
3. On `allow`: materialize, call `before_exec(original)`, then execute `interp + [copy] + ARGS`. The exit code is the child's.
4. On `ask`:
   - at a terminal → `inspect_and_sign`, then check again;
   - otherwise → 22.
5. On `deny` → 20, printing the reasons. Blocked bytes also print the way forward:
   - `blocked_manual` / `blocked_auto`: "sign it after inspection: gate sign --inspect FILE";
   - `blocked_root`: "only the root can cancel this block".

- [ ] **Step 1: Write the failing tests** in `tests/test_sign_run.py` (each runs in-process through `main`, using `gate_home`):
  - `test_sign_writes_gsig_store_and_log`.
  - `test_run_signed_returns_child_exit_code`: a script that prints `GOOD` and exits 3 → `main(["run", "--with", sys.executable, f]) == 3`, and the output contains `GOOD`.
  - `test_run_unsigned_without_terminal_is_22`.
  - `test_run_unsigned_inspect_flow`: scripted with 8 digest characters and the passphrase → it runs, and the `.gsig` has `basis == "inspected"`.
  - `test_run_tampered_is_20_false_signature`: the content changes after signing → 20, reason `false_signature`, and an alert is queued.
  - `test_run_revoked_signer_is_20`: a root `revoke_key` written with `put_feed`.
  - `test_run_executes_verified_bytes` [Review Focus 1]: monkeypatch `runner.before_exec` to overwrite the original with `print('EVIL')`; the output is `GOOD`.
  - `test_run_bundle_from_private_copy`: a signed bundle with `main.py` importing `helper.py` prints 42. An unlisted file in the directory → `none` (ask → 22). A listed file that changed → 20.
  - `test_interpreter_selection`: `--with`; the config `.py` entry; a `#!` file runs directly; an unknown extension with no `#!` → 2.
  - `test_sign_refuses_root_blocked_and_confirms_machine_blocked`.
  - `test_run_blocked_prints_way_forward`.

- [ ] **Step 2: Run them to watch them fail.** **Step 3: Implement it.** **Step 4: Run `.venv/bin/python -m pytest -v` and see all PASS.**

- [ ] **Step 5: Commit**

```bash
git add src/tesseract_gate tests
git commit -m "feat(run): signing, inspect-then-sign and exact-byte execution"
```

### Task 14: `gate in`, the inbox, and quarantine

**Files:**
- Create: `src/tesseract_gate/quarantine.py`, `tests/test_in_quarantine.py`.
- Modify: `adapters/files.py`, `cli.py`.

**Interfaces:**
- **Consumes:** `Gate`, `Decision`, `sigstore.gsig_path`, `crypto.sign_object`.
- **Produces:**
  - **`quarantine`:**
    - `@dataclass(frozen=True) class Held: sha256: str; year: str; meta: dict; payload: Path`
    - `hold(home: Home, path: Path, decision: Decision, received_at: int, boundary: str) -> Held`. It moves the file to `quarantine/<YYYY>/<sha256>/payload`, mode 0400, and writes `meta.json` with these fields:
      - `sha256`, `size`;
      - `original_name`, `original_path`;
      - `received_at`, `boundary`;
      - `reasons`, `rule_ids`;
      - `advisory_ids`: the ids of the advisories that hold it;
      - `log_seq`.
    - `list_held(home) -> list[Held]` and `find(home, digest_prefix: str) -> Held | None` (at least 8 hex characters).
    - `holders(gate: Gate, held: Held) -> set[str]` returns a subset of `{"root", "machine", "builtin", "gsig"}`. It is recomputed from the current state; the meta is not trusted.
    - `release(gate: Gate, held: Held, *, to: Path | None) -> int`.
      - If `"root" in holders` → 20, with "only the root can cancel this block".
      - Otherwise it asks for the whole digest and the sign passphrase. Then it:
        - writes a `local_release` to `trust/local/releases/<sha256>.json`;
        - restores the file to its `original_path` if that is free, else to `to` (otherwise 2);
        - logs `event="quarantine_release"`;
        - queues an alert.
    - `purge(gate: Gate, held: Held) -> int` asks for the whole digest, then deletes the file and logs it. Nothing ever purges automatically.
  - **`adapters.files`:**
    - `check_in(gate: Gate, paths: list[Path], *, actor: str = "owner") -> int`. It returns 0 when every file was allowed, 21 when any was quarantined, and 20 when any was denied.
    - `watch_inbox(open_gate: Callable[[], Gate], inbox: Path, accepted: Path, *, interval: float = 2.0, stop: Callable[[], bool]) -> int`.
      - A file is taken once its size and mtime are equal on two polls.
      - A fresh `Gate` is opened every cycle.
      - A clean file moves to `accepted/`; a suspicious one goes to quarantine.

**Commands**
- **`gate in FILE…`.** An incoming `.gsig` is passed as `Request.signature`; the gate classifies it.
- **`gate in --watch [--inbox DIR]`.**
- **`gate quarantine list | show DIGEST | release DIGEST [--to DIR] | purge DIGEST`.**

- [ ] **Step 1: Write the failing tests** in `tests/test_in_quarantine.py`:
  - `test_in_clean_allowed_and_logged`.
  - `test_in_builtin_rule_quarantines`: `invoice.pdf.exe` → 21; the original is gone; the payload is 0400; `meta.json` holds every field above.
  - `test_in_root_threat_name_quarantines`.
  - `test_in_gsig_cases`:

    | `.gsig` | result |
    |---|---|
    | valid | 0, signer logged |
    | false, purpose code | 21, and the decision carries `evidence == "false_signature"` |
    | false, provenance | 21, no evidence |
    | revoked key | 21 |
    | unknown key | 0, logged as untrusted |

  - `test_in_odd_names_and_binary` [Review Focus 2]:
    - names with a newline, `\u202e`, 1,000 characters, or the bytes `b"bad\xffname"` (through `os.fsdecode`);
    - an empty file and 1 MiB of random bytes.

    None crashes; every log line parses; `Log.verify()` is OK.
  - `test_watch_moves_clean_and_quarantines_bad`: `stop` becomes true after two cycles, with `interval=0.01`.
  - `test_release_machine_held`: scripted digest and passphrase → restored; the `local_release` exists; a second `gate in` of the same bytes is allowed with `released_locally`.
  - `test_release_root_held_refused`.
  - `test_release_object_edit_is_ignored`: change one character of the `local_release` file → the next `gate in` quarantines again.
  - `test_purge_needs_typed_digest`.

- [ ] **Step 2: Run them to watch them fail.** **Step 3: Implement it.** **Step 4: Run `.venv/bin/python -m pytest -v` and see all PASS.**

- [ ] **Step 5: Commit**

```bash
git add src/tesseract_gate tests
git commit -m "feat(in): incoming documents, the inbox watcher and quarantine"
```

### Task 15: `gate out`, overrides, and the pre-push hook

**Files:**
- Create: `src/tesseract_gate/overrides.py`, `src/tesseract_gate/adapters/git_hook.py`, `tests/test_out_hook.py`.
- Modify: `adapters/files.py`, `cli.py`.

**Interfaces:**
- **Consumes:** `Gate`, `checks.secrets.scan_path`, `scan_bytes`, `crypto.sign_object`, `log.Log.entries`.
- **Produces:**
  - **`adapters.files.send_out(gate: Gate, paths: list[Path], *, to: Path | None) -> int`.**
    - On `allow`, it signs provenance with the sign key (one passphrase prompt for all the files) to `FILE.gsig`, or copies the file and its `.gsig` into `to`. It prints `opaque: not scanned` for opaque files and never prints "no secrets".
    - On `ask` because of a stop finding, it exits 20. It prints each finding as `<rule> at <location> [id <display_id>]` and the command `gate out --override <display_id>`.
  - **`overrides.add_override(gate: Gate, display_id: str) -> int`.**
    - It looks for the most recent log entry whose `detail.findings` holds that `display_id`; none → 2.
    - A `gate-root-key` finding → 20.
    - At a terminal it asks for a typed reason and the sign passphrase. Without a terminal → 22.
    - It writes an `override` object (`rule`, `keyed_hash`, `created_at`, signed by the sign key) to `trust/local/overrides/<keyed_hash>.json`.
    - It logs `event="override"` with `detail.reason` and queues an alert.
  - **`git_hook`:**
    - `HOOK_MARK = "# tesseract-gate pre-push hook v1"`
    - `install_hook(repo: Path) -> int` writes `.git/hooks/pre-push` (0755) containing `#!/bin/sh`, `HOOK_MARK` and `exec gate hook pre-push "$@"`. It refuses (exit 2) to replace a hook that does not carry `HOOK_MARK`.
    - `pre_push(gate: Gate, remote: str, url: str, lines: Iterable[str], repo: Path) -> int`. For each `<local_ref> <local_sha> <remote_ref> <remote_sha>`:
      1. A local sha of all zeros (a deletion) passes.
      2. The commits come from:
         - `git rev-list <local_sha> --not --remotes=<remote>` when the remote sha is zero;
         - `<remote_sha>..<local_sha>` otherwise.
      3. For each commit:
         - the added lines, from `git diff-tree -r -p --unified=0 --no-color --root <c>` (lines starting with `+`, not `+++`), are scanned with `scan_bytes`;
         - the added file names, from `git diff-tree -r --name-only --diff-filter=A --root <c>`, are checked by the name rules;
         - the location is `commit <sha7> <path> line N`.
      4. One `Gate.check` per push: `Request("git", "out", "commits", f"{remote} {refs}", b"", None)` with `facts=Facts(None, None, findings)`. That writes one log entry per push.
      5. An unhealthy gate blocks with exit 23.
- **The CLI:** `gate out FILE… [--to DIR]`, `gate out --override ID`, `gate hook install [REPO]`, and `gate hook pre-push REMOTE URL`, which reads stdin.

- [ ] **Step 1: Write the failing tests** in `tests/test_out_hook.py`:
  - `test_out_clean_signs_provenance`, with and without `--to`.
  - `test_out_secret_is_20_names_rule_and_line_not_secret`: the output contains `aws-access-key-id` and `line 3`, and does not contain `AKIA`.
  - `test_override_flow`: an override then lets the same file through with `overridden`. No file under the home contains the secret's bytes (scan every file under `home.root`).
  - `test_root_key_cannot_be_overridden`.
  - `test_out_opaque_reports_not_scanned`.
  - `test_out_odd_name_and_empty_file` [Review Focus 2].
  - `test_hook_install_and_foreign_hook`.
  - Pre-push tests, using a temporary repo and a bare remote with `-c user.name=t -c user.email=t@invalid`:
    - `test_pre_push_clean_passes`;
    - `test_pre_push_secret_blocks_and_prints_override`;
    - `test_pre_push_secret_added_then_removed_still_blocks`;
    - `test_pre_push_deleted_branch_passes`;
    - `test_pre_push_unhealthy_blocks`;
    - `test_pre_push_one_log_entry_per_push`.

- [ ] **Step 2: Run them to watch them fail.** **Step 3: Implement it.** **Step 4: Run `.venv/bin/python -m pytest -v` and see all PASS.**

- [ ] **Step 5: Commit**

```bash
git add src/tesseract_gate tests
git commit -m "feat(out): secret-stopping exits, provenance, overrides and the pre-push hook"
```

**Part B checkpoint.**
1. Push `gate-b`.
2. Open a PR to `master`: "tesseract-gate part B: one machine".

---

## Part C — the fleet

### Task 16: `feed` — git sync, chain memory, rollback and fork

**Files:**
- Create: `src/tesseract_gate/feed.py`, `tests/test_feed.py`.
- Modify: `gate.py`, `cli.py`, `tests/conftest.py`.

**Interfaces:**
- **Consumes:** `feedfiles`, `advisory.verify_chains`, `Gate`, `alerts.queue_alert`.
- **Produces:**
  - `@dataclass(frozen=True) class PullResult: ok: bool; problems: tuple[str, ...]`. The problems:
    - `rollback:<kid>`, `fork:<kid>`;
    - `not_fast_forward`;
    - `git:<short message>`.
  - **`class Feed`**, constructed as `Feed(home: Home, remote: str | None)`.
    - `git(*args, check=True) -> str` runs `git -C feed -c user.name=tesseract-gate -c user.email=gate@invalid …`, with `GIT_TERMINAL_PROMPT=0` and a 120 s timeout.
    - `ensure_repo() -> None`.
      - Without `feed/.git`: `git init -b main`, add `origin`, fetch. If `origin/main` exists, check it out; a clash with a local file → problem `git:clash`.
    - `pull() -> PullResult`:
      1. Fetch, then `git merge --ff-only origin/main`, or `git rebase origin/main` when local commits exist.
      2. Compute the chains and compare them with the remembered ones:
         - a chain shorter than remembered → `rollback`;
         - a different `id` at a remembered seq → `fork`.
      3. On a problem: `git reset --hard <accepted head>`, queue an alert, return `ok=False`.
      4. Otherwise: remember the chains and the head.
    - `commit(message: str) -> bool`.
    - `push() -> bool`: `pull()`, then `git push origin main`, with one retry after another pull.
  - **The remembered state:**
    - `remembered(home) -> dict[str, tuple[int, str]]` reads `trust/chains.json`, as `{issuer: [seq, id]}`.
    - `accepted_head(home) -> str | None` reads `trust/feed_head`.
  - **Staleness, in `gate.load_state`:**
    - `newest = max(effective.newest_signed_at, every manifest's issued_at)`.
    - `feed_stale = feed present and now - newest > max_feed_age_days * 86400`.
    - `gate status` warns, and a `stale_feed` alert is queued.
    - `gate status` also prints the feed's age in days (or `no feed`).
  - **Certificate publishing.** `gate feed push` copies this machine's own certs from `trust/certs` into `feed/certs` when they are missing, and the root commands write certs straight into the feed. `gate feed push` also writes `root.pub.json` (the pin, §7.4: for reading only; the trust anchor stays the local pin) when it is missing.
  - **Ignored advisories.** After every successful pull, each entry of `effective.ignored` that was not there before (out of bounds, past `through_seq`, over the cap, after a rotation) queues an `advisory_ignored` alert keyed by the advisory id (§11).
  - **The CLI:**
    - `gate feed pull` → 0 when ok; otherwise 20 with the problems printed.
    - `gate feed push [--report]` (the report comes in Task 21).
- **Fixture `fleet`** (in conftest):
  - a bare repo, `tmp/remote.git`;
  - a root directory;
  - two enrolled homes, `laptop` and `desktop`, with the same root, `feed_remote` set to the bare repo, and the feed pushed once by the laptop.

  It returns `SimpleNamespace(laptop, desktop, root_dir, remote, use(home))`, where `use()` switches `GATE_HOME`.

- [ ] **Step 1: Write the failing tests** in `tests/test_feed.py`:
  - `test_push_pull_carries_certs_and_root_statements`: on the laptop, a root `set_policy` (`stale_feed=deny_code`), written with the root key through the factory and `put_feed`, then pushed → after `gate feed pull` on the desktop, `Gate.open(...).state.effective.policy.stale_feed == "deny_code"`.
  - `test_rollback_refused_state_kept`:
    1. The desktop applies a chain of length 2.
    2. The remote is force-reset to the length-1 commit.
    3. The desktop pull → 20, with `not_fast_forward` or `rollback:<kid>`.
    4. The state still holds 2, and an alert is queued.
  - `test_fork_refused`: a different seq 2 is pushed under the same issuer.
  - `test_gap_stops_chain_and_replay_is_noop`.
  - `test_partial_and_junk_files_do_not_break_pull` [Review Focus 3]: a truncated advisory JSON at seq 3, plus an unrelated `notes/x.txt` → the pull succeeds, the chain stops at 2, nothing crashes.
  - `test_two_machines_push_without_conflict`.
  - `test_stale_feed_warns_and_deny_code_option`.
  - `test_feed_pull_installs_renewed_certs`.
  - `test_ignored_advisory_alerts_once`: a sign key's `quarantine_name {glob: "*.exe"}` reaches the desktop → after a pull, exactly one `advisory_ignored` alert keyed by its id is queued; a second pull adds none, and `*.exe` files are not quarantined.
  - `test_push_writes_root_pub`: after the first push, `root.pub.json` in the feed equals the pin, and changing it in the feed changes nothing on the desktop.

- [ ] **Step 2: Run them to watch them fail.** **Step 3: Implement it.** **Step 4: Run `.venv/bin/python -m pytest -v` and see all PASS.**

- [ ] **Step 5: Commit**

```bash
git add src/tesseract_gate tests
git commit -m "feat(feed): git sync with rollback and fork refusal"
```

### Task 17: Machine countermeasures — automatic E1 blocks and `gate advise`

**Files:**
- Create: `src/tesseract_gate/advise.py`, `tests/test_advise.py`.
- Modify: `gate.py`, `adapters/files.py`, `cli.py`.

**Interfaces:**
- **Consumes:** `Decision.evidence` and `Decision.claimed`; `advisory.make_advisory` and `bounds_problem`; `Feed`; `sigstore.stored_for`; `trust.classify`.
- **Produces:**
  - `next_seq(home: Home, kid: str) -> tuple[int, str]` reads the issuer's own chain in `feed/`, including local commits that are not yet pushed.
  - **`issue_auto_block(gate: Gate, decision: Decision) -> str | None`.** It returns the advisory id, or `None` when one of these holds:
    - the decision carries no evidence;
    - a stored signature for these bytes classifies as `accepted`;
    - `sha256 in local_releases`;
    - an active block of the same digest, from any issuer, has more than `advisory_renew_days` left;
    - today's (UTC) count of this service key's automatic blocks has reached `auto_advisories_per_day`. A `cap_reached` alert is queued once per day.

    Otherwise it signs `block_hash {sha256, evidence: "false_signature", claimed}` with the service key, setting `expires_at = now + machine_advisory_days * 86400`. Then it:
    - writes it to the feed and commits;
    - logs `event="advisory_issued"` with `actor="gate"`;
    - queues an alert.
  - **`issue_manual(gate: Gate, action: str, args: dict, reason: str) -> str`.**
    - It uses the sign key.
    - A non-`None` `bounds_problem` → `ValueError(code)`, which becomes exit 2.
    - The reason goes only into the local log (`detail.reason`).
  - `renew(gate: Gate, advisory_id: str) -> str` issues the same action and arguments again, by hand.
  - `revoke_self(gate: Gate) -> list[str]` needs the typed confirmation `revoke <machine>`. It signs `revoke_self` with both keys, each in its own chain.

**Hooks**
- After a check whose decision carries `evidence`, `Gate.check` calls `issue_auto_block`. Any error in it is logged and swallowed.
- After every command that issued an advisory, `cli` tries `Feed.push()` as a best effort.

**`gate advise` subcommands:**
- `gate advise block FILE|SHA256`;
- `gate advise name NAME`;
- `gate advise literal HEX`;
- `gate advise min-suite SUITE`;
- `gate advise --renew ID`;
- `gate advise revoke-self`.

Each needs a terminal (otherwise 22), the passphrase and a reason. Each first prints what it will bind.

**`gate status`** now also shows the active advisories by issuer and today's automatic count.

- [ ] **Step 1: Write the failing tests** in `tests/test_advise.py`, using `fleet`:
  - `test_e1_at_run_issues_block`:
    - in the feed: `advisories/<service-kid>/00000001.json`;
    - `args == {"sha256": sha(tampered), "evidence": "false_signature", "claimed": sha(original)}`;
    - `expires_at - issued_at == 30 * 86400`.
  - `test_e1_bundle_each_mismatching_file`.
  - `test_e1_at_in_only_for_code_purpose_gsig`.
  - `test_no_issue_when_accepted_signature_stored`, `test_no_issue_when_released_locally`.
  - `test_renewal_window`:
    - while a block has 20 days left, no new one;
    - at 9 days left with the same evidence, a new one.
  - `test_arrival_without_false_signature_never_renews` (poisoning).
  - `test_daily_cap_then_alert`: 21 false-signature arrivals → 20 advisories and one `cap_reached` alert.
  - `test_no_advisory_from_guesses`:
    - a built-in rule, a threat-list match, a secret finding, or a document's false provenance `.gsig` → no file under `advisories/<service-kid>/`.
  - `test_manual_bounds`:
    - `name "a*.exe"` → 2 and `literal` of 15 bytes → 2;
    - a valid name → one advisory from the sign kid, with no reason text anywhere in the feed.
  - `test_manual_needs_terminal_and_passphrase`.
  - `test_renew_and_revoke_self`.
  - `test_paired_signature_poisoning`:
    1. The desktop sees script S presented with the signature of T, which is E1, and issues `block(S)`.
    2. The laptop holds S's own signature.
    3. After a pull, `gate run S` on the laptop → 0.

- [ ] **Step 2: Run them to watch them fail.** **Step 3: Implement it.** **Step 4: Run `.venv/bin/python -m pytest -v` and see all PASS.**

- [ ] **Step 5: Commit**

```bash
git add src/tesseract_gate tests
git commit -m "feat(advise): automatic E1 blocks and bounded manual advisories"
```

### Task 18: Root statements — advise, revoke, cancel, policy, renewal, rotation, re-root

**Files:**
- Create: `src/tesseract_gate/rootcmds.py`, `tests/test_rootcmds.py`.
- Modify: `trust.py` (roots from rotation), `advisory.py` (`after_rotation`), `gate.py`, `cli.py`.

**Interfaces:**
- **Produces:**
  - `root_advise(gate: Gate, root_dir: Path, action: str, args: dict, *, expires_days: int | None) -> str`. It pulls first, signs the root's next seq, writes, commits and pushes.
  - `propose_through_seq(gate: Gate, kid: str) -> int`: the last seq of that issuer's chain in the feed.
  - `renew_certs(gate: Gate, root_dir: Path, kids: list[str] | None) -> list[dict]`. `None` means every live or lapsed key that is neither revoked nor retired. Each cert gets a new serial, `not_before = now` and `not_after = now + cert_days * 86400`, with the same kid, role and machine.
  - `rotate(gate: Gate, old_dir: Path, new_dir: Path) -> str`.
    1. The new root is created in `new_dir` with `init_root` semantics.
    2. The old root signs `rotate_root {suite, pub, new_sig}`, where `new_sig` is the new root's signature over `PREFIX + b"rotate_root\n" + canonical({"old": old_kid, "suite": suite, "pub": pub})`.
    3. The new root renews every live cert.
    4. Everything goes out in one commit and one push.
  - `reroot(home: Home, root_pub_file: Path, typed: str) -> None`. It replaces the pin, deletes `trust/certs/*`, and logs `event="reroot"`. The machine must then enroll again.
  - **`trust.roots_from(pin: dict, root_chains: Mapping[str, Chain]) -> tuple[dict[str, PublicKey], dict | None]`** returns the current roots and a pin update, if any.
    - It follows valid `rotate_root` statements from the pinned root.
    - Only the newest root's certs are accepted.
    - The old root's statements up to its `rotate_root` seq stay valid; later ones are ignored as `after_rotation`.
    - On pull, `gate` writes the new pin, with `previous` extended, and logs `event="root_rotated"`.
- **The CLI:**
  - **`gate root advise`**, with one subcommand per action:
    - `block SHA`, `name NAME`, `glob GLOB`, `literal HEX`, `min-suite SUITE`;
    - `revoke-key KID [--through-seq N]`;
    - `cancel (--ids ID… | --issuer KID --through-seq N)`;
    - `set-policy FILE.json`;
    - `revoke-release VERSION`.

    Each takes `[--expires-days N]`. `revoke-key` shows the issuer's chain and proposes `through_seq`, which the owner may lower.
  - **`gate root certify --renew (KID… | --all)`.**
  - **`gate root rotate --new-root-dir DIR`.**
  - **`gate enroll --reroot --root-pub FILE`.**

- [ ] **Step 1: Write the failing tests** in `tests/test_rootcmds.py`, using `fleet`:
  - `test_root_advise_any_action_with_and_without_expiry`.
  - `test_revoke_key_proposes_through_seq_and_cuts_chain`.
  - `test_cancel_by_ids_and_by_issuer`.
  - `test_set_policy_applies_after_pull`.
  - `test_renew_keeps_signatures_and_refuses_revoked_retired`. A signature made before renewal is still accepted after the old cert's `not_after`.
  - `test_rotate_root`. After the desktop pulls:
    - its pin is the new kid, with the old one in `previous`;
    - a cert signed by the old root (not renewed) is ignored;
    - signatures are still accepted through the renewed certs;
    - an old-root statement after the rotation is ignored as `after_rotation`.
  - `test_enroll_reroot_needs_typed_fingerprint`.

- [ ] **Step 2: Run them to watch them fail.** **Step 3: Implement it.** **Step 4: Run `.venv/bin/python -m pytest -v` and see all PASS.**

- [ ] **Step 5: Commit**

```bash
git add src/tesseract_gate tests
git commit -m "feat(root): root statements, renewal, rotation and re-rooting"
```

### Task 19: Retirement

**Files:**
- Create: `src/tesseract_gate/retire.py`, `tests/test_retire.py`.
- Modify: `gate.load_state` (retire lists from the feed), `cli.py`.

**Interfaces:**
- **Produces:**
  - **`export_request(gate: Gate) -> dict`.**
    - It refuses (`LogError`, exit 20) if `Log.verify()` fails.
    - `sig_ids` = the `sig_id` of every log entry with `event == "sign"`, plus every `gate out` provenance signature (`event == "decision"`, outgoing, `allow`, with `sig_id` set), sorted and unique.
    - `keys` = the sign key and the service key, each with `through_seq` = the last seq of its own chain.
  - **`root_retire(gate: Gate, root_dir: Path, request: dict) -> list[str]`.**
    - It shows the request fingerprint and counts, and asks for the first 16 characters.
    - It writes `retired/<sign kid>.json`, the canonical sorted list.
    - It signs `retire_key {kid, through_seq, list_sha256}` for the sign key and `retire_key {kid, through_seq, list_sha256: null}` for the service key.
    - It refuses keys whose role is `external` (exit 2).
- **The CLI:** `gate retire --export FILE` and `gate root retire REQUEST --root-dir DIR`.

- [ ] **Step 1: Write the failing tests** in `tests/test_retire.py`, using `fleet`:
  - `test_export_lists_signatures_and_seqs`.
  - `test_export_refuses_broken_log`.
  - `test_retired_listed_signature_works_elsewhere_after_expiry`. On the desktop, after `frozen_now` moves past the laptop's cert:
    - a file signed by the laptop before retirement → 0;
    - one signed after retirement with the laptop's key (made through the factory) → 20, `retired_unlisted`.
  - `test_service_key_retired_without_list_and_chain_cut`.
  - `test_external_cannot_be_retired`.
  - `test_list_over_1mib_reads_and_mismatch_refused`. A list of 20,000 ids is read; a list that does not match `list_sha256` makes every signature `retired_unlisted`.

- [ ] **Step 2: Run them to watch them fail.** **Step 3: Implement it.** **Step 4: Run `.venv/bin/python -m pytest -v` and see all PASS.**

- [ ] **Step 5: Commit**

```bash
git add src/tesseract_gate tests
git commit -m "feat(retire): retirement lists from the leaving machine's log"
```

### Task 20: Manifests and mutual attestation

**Files:**
- Create: `src/tesseract_gate/attest.py`, `tests/test_attest.py`.
- Modify: `cli.py` (`gate attest`, `gate log verify`), `feed.py` (compare on pull).

**Interfaces:**
- **Produces:**
  - **`make_manifest(gate: Gate) -> dict`**, signed by the service key:
    - `machine`, `gate_version = __version__`, `mode = gate.mode`;
    - `code_digest = release.code_digest(release.installed_files())`. This needs the minimal `release.installed_files` and `code_digest` from Task 22; implement those two functions here, and Task 22 extends `release.py`.
    - `policy_digest = sha256(canonical(policy_to_dict(effective.policy)))`;
    - `trust_digest = sha256(canonical(sorted([kid, standing] for every known kid))))`;
    - `seqs = {issuer: last active seq}`;
    - `log_tip`, `platform = f"{sys.platform}-{platform.machine()}"`, `issued_at = now`.
  - **`compare(gate: Gate) -> list[tuple[str, str]]`** returns `(machine, problem)` pairs from each other machine's newest manifest. The problems:
    - `dev_mode`;
    - `code_digest`: no non-revoked release for its `gate_version` has its `code_digest`;
    - `revoked_release`;
    - `policy_mismatch`: equal `seqs` but a different `policy_digest`.
- **The CLI:**
  - `gate attest` writes `manifests/<service-kid>/<issued_at>.json`, commits and prints it.
  - `gate attest --check` prints `compare`. Each problem is also queued as an `attestation_mismatch` alert on every `gate feed pull`.
  - `gate log verify` now also checks every manifest this machine published: its `log_tip.hash` must equal `entry_hash` of the log entry at `log_tip.seq`. A mismatch → 20.

- [ ] **Step 1: Write the failing tests** in `tests/test_attest.py`, using `fleet`:
  - `test_manifest_fields_and_signature`;
  - `test_check_flags_dev_and_policy_mismatch`;
  - `test_log_truncation_visible_against_published_manifest`.

- [ ] **Step 2: Run them to watch them fail.** **Step 3: Implement it.** **Step 4: Run `.venv/bin/python -m pytest -v` and see all PASS.**

- [ ] **Step 5: Commit**

```bash
git add src/tesseract_gate tests
git commit -m "feat(attest): manifests and mutual attestation"
```

### Task 21: Sending alerts and the daily report

**Files:**
- Create: `src/tesseract_gate/report.py`, `tests/test_alerts_report.py`.
- Modify: `alerts.py`, `cli.py`, `tests/conftest.py` (the `fake_gh` fixture).

**Interfaces:**
- **Produces:**
  - **`alerts.send_pending(home: Home, config: Config, repo: str | None) -> int`** returns the number sent.
    - It takes `owner/repo` from `feed_remote`, matching SSH or HTTPS GitHub URLs.
    - For each queued alert it runs `gh issue create -R <repo> --title "[gate] <machine>: <kind> <key[:12]>" --body <body>`.
      - The body has one `field: value` line per summary item.
      - With `redact_names`, a `name` field becomes the digest.
    - Merging and success:
      - A key already sent within 24 h is not sent again; its count goes up in `alerts/sent.json`.
      - On success the queue file is deleted. Without `gh` or a repo, the alert stays queued.
  - **`report.daily_report(gate: Gate, day: str) -> str`.** It builds Markdown from the log entries of that UTC day:
    - the count of each verdict;
    - every inspected signature, override, quarantine release and advisory issued;
    - the feed's age;
    - each own key's expiry.

    It shows names, or digests when `redact_names` is set. It never includes content.
  - **New alerts:**
    - `wide_match`: an advisory that quarantined more than 10 different digests in one UTC day on this machine, counted from the log;
    - `cert_expiring`: an own cert within `cert_warn_days`, at most once a day;
    - `key_lapsed`.
- **The CLI:**
  - Every command, as it exits, calls `send_pending` as a best effort (30 s timeout per call).
  - `gate feed push --report` writes `reports/<machine>/<YYYY-MM-DD>.md`.
- **Fixture `fake_gh`:** a `gh` script on `PATH` that appends its argv as JSON lines to a file and exits 0. The fixture returns the path of that file.

- [ ] **Step 1: Write the failing tests** in `tests/test_alerts_report.py`:
  - `test_queued_without_gh`;
  - `test_sent_with_fake_gh_and_merged_within_24h`;
  - `test_alerts_never_carry_content_or_secret`: plant the secret and content, trigger a quarantine and a stop, then search every gh argv and every queue and sent file;
  - `test_redact_names`;
  - `test_daily_report_sections`;
  - `test_wide_match_after_10_files`;
  - `test_cert_expiring_once_a_day`.

- [ ] **Step 2: Run them to watch them fail.** **Step 3: Implement it.** **Step 4: Run `.venv/bin/python -m pytest -v` and see all PASS.**

- [ ] **Step 5: Commit**

```bash
git add src/tesseract_gate tests
git commit -m "feat(alerts): gh issue alerts with merging, and the daily report"
```

### Task 22: Releases, release-mode self-check, `gate update`

**Files:**
- Modify: `src/tesseract_gate/release.py` (created minimal in Task 20), `selfcheck.py`, `rootcmds.py`, `cli.py`.
- Create: `tests/test_release.py`.

**Interfaces:**
- **Produces:**
  - **Digests of the code:**
    - `installed_files() -> dict[str, str]` maps `tesseract_gate/<relpath>` to its SHA-256, for every file under the package directory except `__pycache__/` and `*.pyc`.
    - `code_digest(files: Mapping[str, str]) -> str` is `sha256(canonical(dict(sorted(files.items()))))`.
    - `wheel_files(wheel: Path) -> dict[str, str]` covers the same files, read from the wheel's zip, under `tesseract_gate/`, excluding `*.dist-info/`.
  - **Release statements:**
    - `release_args(wheel: Path, version: str) -> dict` builds:
      - `artifacts = [{"name": wheel.name, "size", "sha256"}]`;
      - `files = wheel_files(wheel)`;
      - `code_digest`;
      - `requires = [{"name": "cryptography", "version": <installed>}, {"name": "argon2-cffi", "version": <installed>}]` from `importlib.metadata.version`.
    - `parse_version(v: str) -> tuple[int, int, int]`
  - **`running_mode(effective: Effective, version: str) -> tuple[str, list[str]]`.**
    - Return `("release", [])` when a non-revoked release for `version` exists, every installed file matches its `files`, and every pinned dependency version matches.
    - Return `("release", ["file_mismatch:<path>", "dependency:<name>"…])` when that release exists but something differs.
    - Return `("dev", [])` when no release names `version`.
    - `selfcheck.health` makes the gate unhealthy on release-mode problems.
  - **`update(gate: Gate) -> int`.**
    1. Pull the feed and take the highest non-revoked release. A version not greater than the installed one → "up to date" (0).
    2. Run `gh release download v<version> -R <release_repo> -p <artifact name> -D <tmpdir>`.
    3. Check the artifact's size and sha256 against the statement, and that `code_digest(wheel_files(wheel))` equals its `code_digest`. A mismatch → 20.
    4. Write a constraints file from `requires`.
    5. Run the installer:
       - uv: `uv tool install --force --constraints <file> <wheel>`;
       - pipx: `pipx install --force <wheel> --pip-args="--constraint <file>"`.

    Nothing calls `update` except the `gate update` command.
- **The CLI:** `gate root release WHEEL --version V --root-dir DIR` and `gate update`.

- [ ] **Step 1: Write the failing tests** in `tests/test_release.py`, building a real wheel with `python -m pip wheel . -w dist --no-deps`, or with `hatchling.build`:
  - `test_code_digest_matches_between_wheel_and_checkout`;
  - `test_release_statement_and_release_mode`;
  - `test_changed_file_makes_release_mode_unhealthy`;
  - `test_dev_mode_without_statement`;
  - `test_update_takes_highest_unrevoked_and_refuses_lower`, using fake `gh` and `uv` scripts;
  - `test_update_refuses_tampered_wheel`;
  - `test_update_never_runs_by_itself`: grep the package source; `update(` appears only in `release.py` and the CLI handler.

- [ ] **Step 2: Run them to watch them fail.** **Step 3: Implement it.** **Step 4: Run `.venv/bin/python -m pytest -v` and see all PASS.**

- [ ] **Step 5: Commit**

```bash
git add src/tesseract_gate tests
git commit -m "feat(release): root-signed releases, release-mode self-check and gate update"
```

### Task 23: The fleet end to end, and the README

**Files:**
- Create: `tests/test_e2e_fleet.py`.
- Modify: `README.md`.

**Interfaces:**
- **Consumes:** everything; tests go only through `cli.main` with the `fleet` and `fake_gh` fixtures.

- [ ] **Step 1: Write the scenario test.** It works through every case of §14's end-to-end and poisoning lists, across two machines and one feed, in this order:
  1. **Setup:** init, enroll both machines, sign on the laptop, push and pull.
  2. **`run` on the desktop:**
     - signed → 0;
     - unsigned → 22;
     - tampered → 20, with E1 → `block` → pushed;
     - revoked signer → 20;
     - blocked → 20.
  3. **`in`:** clean → 0; blocked → 21; suspicious → 21; then each `.gsig` case.
  4. **`out`:** clean → 0; secret → 20; override → 0.
  5. **Advisories:** `advise name` then `--renew`.
  6. **Quarantine release:** machine-held → 0; root-held → 20.
  7. **Retire the laptop.** Its listed signatures still run on the desktop.
  8. **Certificate renewal.**
  9. **Root backup and check:** the backup device signs the next renewal.
  10. **Pre-push:** clean; secret; secret added then removed; deleted branch.
  11. **Poisoning:**
      - a signed script paired with another file's signature still runs on the laptop;
      - a copy of an unsigned document sent under a false signature is blocked nowhere else;
      - the bytes arriving alone never renew a block;
      - an automatic block changes no document verdict;
      - a manual block gives way to another machine's code signature and not to its own;
      - no block gives way to a provenance signature.
  12. **Finally:** `gate log verify` → 0 on both machines; the alerts sent through `fake_gh` contain no secret and no content.

- [ ] **Step 2: Run it.**

Run: `.venv/bin/python -m pytest tests/test_e2e_fleet.py -v`
Expected: PASS. If a case fails, fix it in the task that owns that code and leave the scenario as written.

- [ ] **Step 3: Write the README** (`gate/README.md`), and add a short "evolve-5: tesseract-gate" section to Tesseract's root `README.md` that says how the gate grew out of evolve-4 and points to `gate/`. The gate README needs these sections:
  - what the gate is, and its limits, taken from §3 "does not protect against";
  - **install:** `uv tool install`, or pipx;
  - **the first machine:**
    - make the private feed repo yourself (`gh repo create tesseract-gate-feed --private`);
    - `gate init` on the root device, then `gate root backup` to the second device;
    - `gate enroll`;
  - a second machine;
  - daily use: `gate run`, `gate sign`, `gate in`, `gate out`, `gate hook install`, `gate feed pull|push`;
  - countermeasures: automatic and by hand;
  - renewal and retirement;
  - recovery: a lost root device, a stolen machine key, a stolen root;
  - development: `uv venv`, tests, CI.

- [ ] **Step 4: Run the whole suite.**

Run: `.venv/bin/python -m pytest`
Expected: everything passes.

- [ ] **Step 5: Commit**

```bash
git add tests/test_e2e_fleet.py README.md ../README.md
git commit -m "test: the fleet end to end; docs: README for install, use and recovery"
```

**Part C checkpoint.**
1. Push `gate-c`.
2. Open a PR to `master`: "tesseract-gate part C: the fleet".
