# tesseract-gate self-perception (öz algı), stage 1: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give tesseract-gate a user-level observer, `gate sense`. For 14 days it learns each machine's normal. After that it notices departures with an innate and an adaptive layer, and acts on code by itself: it quarantines, pauses, or disables a startup item. It shares short-lived, signed countermeasures and immune memory with the owner's other machines.

**Architecture:**
- **Package.** A new package `tesseract_gate.sense` sits beside the core.
- **Sensors** poll the machine using the standard library only. They turn what they see into observations, kept in a local SQLite store.
- **Innate layer.** It scores observations against first-seen baselines and process lineage.
- **Adaptive layer.** Its detectors add alarms.
- **Decision.** A pure function turns scores and the machine's state into a verdict.
- **Fleet.** Sense advisories go in their own signed chains under `sense/` in the feed, so core chains and older gates never see them.
- **macOS launcher.** A small Swift program, built on the machine, holds the Full Disk Access grant. It serves a narrow set of file operations to the Python observer, which never holds the grant itself.

**Tech Stack:**
- Python ≥ 3.11 and its standard library: sqlite3, ctypes, plistlib, subprocess, signal, fcntl.
- The gate's existing modules: schema, crypto, trust, advisory, feed, quarantine, log, alerts.
- pytest and hypothesis for tests.
- Swift with Security.framework and CryptoKit for the launcher, built with the Command Line Tools.

**Spec:** `docs/superpowers/specs/2026-12-17-tesseract-gate-self-perception-design.md`, approved by the owner on 2026-12-17. It builds on `docs/superpowers/specs/2026-12-16-tesseract-gate-core-design.md`.

## Global Constraints

**Platform and dependencies**
- Python `>=3.11`. Runtime dependencies stay exactly `cryptography` and `argon2-cffi` (`release.REQUIRES`); sense uses the standard library only.
- macOS and Linux only. On any other platform every `gate sense` command exits 2 with `gate sense runs on macOS and Linux only`.

**What sense may act on (spec G4, §3)**
- Actions bind code only: programs, scripts, app bundles and startup items. A document is never quarantined, paused or disabled.
- Stop means pause (`SIGSTOP`), and undo resumes (`SIGCONT`). A program is ended (`SIGKILL`) only when something other than the owner's undo resumes it.

**Lifetimes and limits (spec §3, §5.5)**

| constant | value | meaning |
|---|---|---|
| `SENSE_LIFE` | `86_400` | 24 h |
| `RENEW_CEILING` | `259_200` | 72 h after the first issue |
| `LEARNING_DAYS` | `14` | |
| `CALM_WINDOW_DAYS` / `CALM_MAX` | `7` / `1` | end of learning |
| `BRAKE_UNDOS` / `BRAKE_DAYS` | `3` / `7` | self-brake |
| `KNOWN_DAYS` | `3` | |
| `KEEP_OBSERVATIONS_DAYS` | `21` | |

- Fleet budget: `policy.auto_advisories_per_day` (20) automatic sense advisories per issuer per UTC day.
- Local caps per UTC day: `LOCAL_CAPS = {"pause": 10, "quarantine": 10, "disable": 5}`.

**Never stopped (spec §5.6)**
- the gate's processes, its home and its launcher;
- code that carries the owner's accepted code signature;
- the operating system's own processes;
- the owner's shell, terminal, editor and AI agent sessions, by the name lists in `rules.json` plus config `sense_never_stop`;
- `gate sense allow` digests;
- undone digests.

**Logging and privacy**
- Decisions are logged through the core log with `boundary="sense"`, at most one entry per entity, verdict and UTC day. Observations stay in the store and are never logged.
- **Privacy (spec anti-goals):**
  - Feed `sense` objects carry digests, rule fact names, detector parameters and counts only: never a name, path, address or content.
  - Alerts put a human description only in the summary field `name`, which `alerts._issue` withholds under `redact_names`. The alert key is always a hex digest.
  - Observations, baselines and tuned weights never leave the machine. CI uses synthetic streams only.

**Safety**
- **No administrator prompt.** No `.py` file under `sense/` runs `sudo`, `sfltool`, `authopen`, `osascript`, `security`, `tccutil` or `dscl`, or runs `systemctl` without `--user`. On macOS, no `/usr/bin` developer-tool shim is run, because one can open an install dialog. Task 11 has a test that scans the source for these.
- **Never-raise.** These return a value for any input, checked with hypothesis as the core does with `json_values()`:
  - every sensor parser;
  - `innate.score`;
  - `detectors.matches`;
  - `decide.sense_decide`;
  - `fleet.fold`.

**Conventions**
- Commit messages carry no attribution lines of any kind.
- Tests live flat in `gate/tests/` as `test_sense_*.py`. Run them from `gate/` with `python -m pytest`; the full suite stays green at the end of every task.

## Decisions this plan makes

Each is a ruling where the spec is silent or leaves the choice to the builder, with its cost if wrong.

1. **Sense advisories live in their own chains:** `sense/<issuer-kid>/<seq>.json`, a new signed type `sense`.
   - Why: an unknown action in a core chain stops that issuer's whole chain on an older gate (`verify_chains` records `parse@seq`), which would also hide the issuer's E1 blocks.
   - Cost if wrong: a second chain format to keep.
2. **One SQLite store** at `~/.tesseract-gate/sense/sense.db` (0600, in a 0700 folder). It holds observations (kept 21 days), baselines, actions, tolerance, detectors and state; `gate sense status` and `gate sense list` show it.
   - Cost if wrong: a file the owner cannot read with a text editor.
3. **Polling, not event APIs.**

   | sensor | interval | source |
   |---|---|---|
   | processes | 2 s | libproc through ctypes on macOS, `/proc` on Linux |
   | network | 10 s | `lsof -i -n -P -F pcnPT`, or `/proc/net/tcp*` |
   | startup items | 30 s | |
   | watched folders | 60 s | |
   | the gate and the feed | 300 s | |
   | sign-ins | 600 s | |

   - Cost if wrong: a program that lives less than 2 s is missed. Stage 2 closes that.
4. **Program identity is the SHA-256 of the executable file**, the digest the core already blocks. For an interpreter process, the script named in its arguments is the entity when it is a readable regular file; its digest decides, and its path decides what is protected.
5. **Known code** (the receiving rule, spec §5.7) is a digest that is any of:
   - seen during learning;
   - seen on at least 3 different days without an alarm;
   - tolerated.

   Everything else is new.
6. **Learning counts active days:** 14 UTC days on which the observer ran, not 14 calendar days. A machine that sleeps for a week does not end learning untrained.
7. **Doubtful issuers are judged only from their newest manifest**: dev mode, or any `attest.compare` problem.
   - A gate never publishes sense advisories while it is unhealthy, so "unhealthy" needs no manifest field.
   - The manifest schema stays unchanged, because older gates reject unknown fields.
8. **Cancels and revocations.**
   - A root `cancel` by `ids` removes sense advisories. A `cancel` by `issuer` and `through_seq` counts core seqs and never touches sense chains.
   - A revoked or retired issuer's sense advisories issued after that statement are ignored. Earlier ones run to their 24 h expiry, as the core keeps a revoked issuer's tightenings.
   - `Effective` gains `cancelled_ids` and `stopped_at` for this.
9. **What a user-level process cannot attribute, it alerts on.**
   - A mass rewrite pauses a program only when exactly one non-protected process holds files open under the changed folder (from `lsof`). Otherwise it alerts.
   - A change in the gate's home made outside the gate alerts only.
   - Cost if wrong: a ransomware run with several helpers only alerts. Stage 2's Endpoint Security closes it.
10. **A running program is paused; a program file that is not running is quarantined.** These are never both, except when a paused program is resumed by something other than undo: it is then ended and its file quarantined.
11. **The launcher is a file broker, and Python never holds the grant.** The owner approved this on 2026-12-17 ("Dar aracı"), and the spec's 5.1 now says so.
    - The Python interpreter and its standard library are writable by the owner's account, so a check of the gate package's digest could not stop a changed interpreter from using an inherited grant.
    - So the launcher starts the observer with responsibility disclaimed, and the child does not inherit Full Disk Access.
    - Its own few operations use the grant: scan a protected folder, measure a file (digest, entropy, kind, signer), take a code file into quarantine, and put one back. No file content ever leaves it.
    - Python and gate updates leave the grant alone. Only a change to the launcher's own source needs the grant again.
    - Cost if wrong: Apple could remove the disclaim call. The observer would then inherit the grant, and `gate sense status` reports that as `grant: inherited`.
12. **Undo asks for the passphrase.** `gate sense undo ID` always undoes locally. It reads the sign key once, which the core's release needs anyway, and uses the same key to withdraw from the fleet, unless `--local` is given. A wrong or empty passphrase leaves a pause undone locally and says why.
13. **One fleet budget for sense.** All automatic sense advisories of one issuer share one daily budget of `auto_advisories_per_day` (20), kept apart from the core's E1 budget so sense noise never starves false-signature blocks.
14. **The observer pulls the feed itself every 300 s** when `feed_remote` is set. It uses the same code path as `gate feed pull`, factored into `feed.pull_and_apply(home, config)`.

## Review Focus

1. **PID reuse.** A paused process can end and its PID be reused before undo or enforcement.
   - Expected: every signal first checks the process's start time and program path, and does nothing to a different process.
   - Test: Task 8 `test_signals_refused_for_a_reused_pid`.
2. **Scripts under interpreters.** In `python3 ~/Downloads/x.py`, the interpreter is known and signed; the script is the threat.
   - Expected: the script is the entity, and the interpreter process is what gets paused.
   - Test: Task 2 `test_script_entity`, Task 11 `test_planted_after_learning[interpreter_script_connects_out]`.
3. **A huge or odd watched folder:** 100 000 files, a mount, a link loop, a file that vanishes mid-scan.
   - Expected: the scan stays within its time and file limits, never follows a link, never crosses a mount, and never raises.
   - Test: Task 4.
4. **Two observers, or a broken store.**
   - Expected: a second `gate sense run` exits 20 at once.
   - Expected: a store that cannot be opened is moved aside, and sense starts a new store in learning mode, with an alert. It never acts on a lost baseline.
   - Test: Task 9.
5. **Sleep and clock jumps.** A machine may sleep 10 days, or its clock may move back.
   - Expected: learning does not end early, and the jump neither expires, renews nor issues anything out of order.
   - Test: Task 9 `test_sleep_counts_one_active_day`, `test_clock_back_counts_nothing`; Task 15 `test_issued_at_never_goes_back`.

---

## File map

New package `gate/src/tesseract_gate/sense/`:

| file | responsibility |
|---|---|
| `__init__.py` | constants (Global Constraints), `supported()` |
| `model.py` | observation dataclasses, entity keys, feature classes |
| `rules.json`, `rules.py` | shipped scoring rules and name lists; loading and validation |
| `store.py` | the SQLite store |
| `access.py` | file operations on watched folders: `DirectAccess` (Part A), `BrokerAccess` (Part D) |
| `sensors/processes.py`, `network.py`, `startup.py`, `files.py`, `signins.py`, `selfwatch.py` | one sensor each: a pure parser and a collector |
| `innate.py` | baselines, lineage, facts and the innate score |
| `neverstop.py` | what is never stopped |
| `decide.py` | `sense_decide`, pure |
| `actions.py` | pause, resume, end, quarantine a program, disable and restore a startup item |
| `observer.py` | the loop behind `gate sense run` |
| `summary.py` | text for `gate sense status`, `gate sense list` and the daily report's Sense section |
| `detectors.py` | feature vectors, detectors, negative and clonal selection |
| `fleet.py` | publishing, folding and receiving sense advisories; withdrawal |
| `install.py` | LaunchAgent and systemd unit; building the launcher |
| `launcher/GateSenseLauncher.swift` | the launcher and broker, shipped as package data so it is readable and counted in the code digest |

Modified:
- `schema.py`: type `sense`, `SENSE_ACTIONS`.
- `advisory.py`: `verify_chains(type_name=)`, `Effective.cancelled_ids`, `Effective.stopped_at`.
- `feedfiles.py`: sense chains.
- `feed.py`: sense chain memory, `pull_and_apply`.
- `gate.py`: sense objects in `extra`; `Gate.sign_key` caches the key.
- `home.py`: `Home.sense`, `_DIRS`, config keys `sense_watch` and `sense_never_stop`.
- `quarantine.py`: `hold(..., take=)`.
- `report.py`: the Sense section.
- `release.py`: nothing for the launcher (Decision 11).
- `cli.py`: `gate sense …`.
- `gate/README.md`.

Tests are `gate/tests/test_sense_*.py`; synthetic streams live in `gate/tests/sense_streams.py`.

---

## Part A — one machine

Branch `sense-a`, cut from `master` once PR #35 (the deferred minors) has merged. Part A delivers a working observer on one machine: it learns, scores, decides and acts locally, with every owner control. Nothing is published.

### Task 1: Package, model, rules and store

**Files:**
- Create: `sense/__init__.py`, `sense/model.py`, `sense/rules.json`, `sense/rules.py`, `sense/store.py`, `sense/sensors/__init__.py`
- Modify: `home.py` (`Home.sense`, `"sense"` in `_DIRS`)
- Test: `tests/test_sense_store.py`

**Interfaces — Produces:**
- `sense.SENSE_LIFE`, `RENEW_CEILING`, `LEARNING_DAYS`, `CALM_WINDOW_DAYS`, `CALM_MAX`, `BRAKE_UNDOS`, `BRAKE_DAYS`, `KNOWN_DAYS`, `KEEP_OBSERVATIONS_DAYS`, `LOCAL_CAPS`, with the values in Global Constraints.
- `sense.supported() -> bool`: `sys.platform` is `darwin` or `linux`.
- `model` (all frozen dataclasses):
  - `Observation(ts: int, sensor: str, kind: str, entity: str, facts: frozenset[str], data: Mapping[str, object])`, where `kind` ∈ `KINDS = ("process_start", "connection", "startup_item", "file_change", "mass_change", "signin", "gate")`;
  - `ProcessInfo(pid: int, ppid: int, uid: int, start: int, path: str, argv: tuple[str, ...])`;
  - `Program(digest: str | None, path: str, signer: str, team: str | None)`, where `signer` ∈ `SIGNER_CLASSES = ("apple", "team", "adhoc", "unsigned", "owner", "unknown")`;
  - `Connection(pid: int, remote: str, port: int, proto: str)`;
  - `StartupItem(path: str, digest: str, label: str, target: str | None, scope: str)`, where `scope` ∈ `("user", "system", "login_items")`;
  - `FileChange(path: str, size: int, mtime: int, new: bool, executable: bool, entropy: float | None)`;
  - `SignIn(user: str, source: str, ts: int, method: str)`.
- `model.folder_kind(path: str, home_dir: Path, gate_home: Path) -> str` returns one of `FOLDER_KINDS = ("system", "applications", "downloads", "desktop", "documents", "temp", "cache", "home_bin", "gate", "other")`.
- `model.port_class(port: int) -> str` returns one of `PORT_CLASSES = ("none", "web", "dns", "ssh", "high", "low")`.
- `rules.Rules` (frozen): `weights: Mapping[str, int]`, `novelty: frozenset[str]`, `lineage_discount: Mapping[str, float]`, `alert_at: int`, `act_at: int`, `names: Mapping[str, frozenset[str]]`.
  - `rules.load() -> Rules` reads the package data.
  - `rules.parse(data: bytes) -> Rules` raises `ValueError` for any problem: a missing key, `alert_at >= act_at`, a non-int or negative weight, a discount outside `(0, 1]`, or an unknown name category.
- `store.Store`: `Store.open(path: Path) -> Store`, `close()`, `meta_get(key: str) -> str | None`, `meta_set(key: str, value: str) -> None`, plus the table helpers later tasks add.
- `Home.sense` returns `root / "sense"`.

`rules.json`, shipped (initial values; Task 11 checks them on synthetic streams):

```json
{"v": 1, "alert_at": 50, "act_at": 100,
 "weights": {"new_program": 20, "from_downloads": 25, "from_temp": 30, "unsigned": 25, "adhoc": 25,
   "new_signer": 15, "new_destination": 30, "new_destination_signed": 5, "new_parent_child": 10,
   "adds_startup_item": 40, "new_startup_item": 30, "startup_target_temp": 50, "startup_target_unsigned": 25,
   "mass_change": 100, "new_signin_source": 60, "gate_changed": 60, "log_gap": 60, "gate_unhealthy": 60,
   "fleet_mismatch": 60, "feed_anomaly": 60, "login_items_changed": 60, "detector": 40, "memory_cell": 100,
   "watch_hint": 30},
 "novelty": ["new_program", "new_signer", "new_parent_child", "new_startup_item"],
 "lineage_discount": {"package_manager": 0.2, "build_tool": 0.2, "agent": 0.3},
 "names": {
   "shell": ["zsh", "bash", "fish", "sh", "dash", "login"],
   "terminal": ["Terminal", "iTerm2", "kitty", "Alacritty", "WezTerm", "gnome-terminal-server", "konsole"],
   "editor": ["Code", "Cursor", "Zed", "Xcode", "vim", "nvim", "nano", "emacs"],
   "agent": ["claude", "codex", "aider"],
   "package_manager": ["uv", "uvx", "pip", "pip3", "npm", "npx", "pnpm", "yarn", "brew", "cargo", "go", "gem", "apt", "dnf"],
   "build_tool": ["make", "cmake", "ninja", "xcodebuild", "swift", "swiftc", "clang", "cc", "gcc", "ld", "rustc", "tsc", "node-gyp"],
   "interpreter": ["python3", "python", "node", "sh", "bash", "zsh", "perl", "ruby", "osascript"]}}
```

The store's tables, which later tasks consume:

```sql
CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE observations(id INTEGER PRIMARY KEY, ts INTEGER NOT NULL, sensor TEXT NOT NULL, kind TEXT NOT NULL,
  entity TEXT NOT NULL, facts TEXT NOT NULL, data TEXT NOT NULL);
CREATE TABLE entities(key TEXT PRIMARY KEY, first_seen INTEGER NOT NULL, last_seen INTEGER NOT NULL,
  days_seen INTEGER NOT NULL, last_day INTEGER NOT NULL, learned INTEGER NOT NULL, alarmed INTEGER NOT NULL DEFAULT 0);
CREATE TABLE actions(id TEXT PRIMARY KEY, ts INTEGER NOT NULL, kind TEXT NOT NULL, entity TEXT NOT NULL,
  state TEXT NOT NULL, detail TEXT NOT NULL);
CREATE TABLE tolerance(digest TEXT PRIMARY KEY, ts INTEGER NOT NULL, source TEXT NOT NULL);
CREATE TABLE detectors(id TEXT PRIMARY KEY, body TEXT NOT NULL, origin TEXT NOT NULL, source_id TEXT,
  state TEXT NOT NULL, created INTEGER NOT NULL, last_match INTEGER, confirmed INTEGER NOT NULL);
CREATE TABLE days(day INTEGER PRIMARY KEY, active INTEGER NOT NULL DEFAULT 0, would_act INTEGER NOT NULL DEFAULT 0,
  undos INTEGER NOT NULL DEFAULT 0, counts TEXT NOT NULL DEFAULT '{}');
```

**Entity keys** are local only and may hold names:

| entity | key |
|---|---|
| program | `prog:<sha256>` |
| signer | `signer:<team>` |
| parent and child | `pc:<parent sha256>:<child sha256>` |
| program and destination | `pd:<sha256>:<remote>:<port>` |
| startup item | `st:<content sha256>` |
| sign-in source | `si:<user>@<source>` |
| gate file | `gatefile:<relative path>` |

**Action IDs** are the first 8 hex characters of `sha256(f"{kind}|{entity}|{ts}")`.

- [ ] **Step 1: Write the failing tests** in `tests/test_sense_store.py`

```python
def test_store_is_private(tmp_path):
    s = Store.open(tmp_path / "sense" / "sense.db")
    assert stat.S_IMODE(os.stat(tmp_path / "sense").st_mode) == 0o700
    assert stat.S_IMODE(os.stat(tmp_path / "sense" / "sense.db").st_mode) == 0o600
    assert s.meta_get("schema") == "1"

def test_store_reopen_keeps_meta(tmp_path): ...            # meta_set, close, open, meta_get

def test_rules_load_shipped():
    r = rules.load()
    assert (r.alert_at, r.act_at) == (50, 100) and "new_program" in r.novelty and "claude" in r.names["agent"]

@pytest.mark.parametrize("change", ["no_act_at", "alert_not_below_act", "negative_weight", "discount_zero",
                                    "unknown_category"])
def test_rules_parse_rejects(change): ...                  # each raises ValueError

@pytest.mark.parametrize("path,kind", [("~/Downloads/x", "downloads"), ("/tmp/x", "temp"),
    ("/private/var/folders/ab/cd/T/x", "temp"), ("/Applications/X.app/Contents/MacOS/X", "applications"),
    ("/usr/bin/ls", "system"), ("~/Library/Caches/x", "cache"), ("~/.cache/uv/x", "cache"),
    ("~/.local/bin/x", "home_bin"), ("<gate>/sense/x", "gate"), ("~/src/x", "other")])
def test_folder_kind(path, kind, tmp_path): ...

@pytest.mark.parametrize("port,cls", [(443, "web"), (80, "web"), (53, "dns"), (22, "ssh"), (8080, "high"),
                                      (25, "low"), (0, "none")])
def test_port_class(port, cls): ...

@given(st.binary(max_size=4096))
def test_rules_parse_never_raises_other(data): ...         # returns Rules or raises ValueError only
```

- [ ] **Step 2: Run** `python -m pytest tests/test_sense_store.py -q`. Expected: FAIL with `ModuleNotFoundError: No module named 'tesseract_gate.sense'`.
- [ ] **Step 3: Implement** the files above.
  - Store: `sqlite3.connect(path, isolation_level=None)` with `PRAGMA journal_mode=WAL` and `PRAGMA user_version=1`. Make the folder with `os.mkdir(..., 0o700)` and chmod it; create the file with `os.open(path, O_CREAT|O_WRONLY|O_NOFOLLOW, 0o600)` before connecting.
  - Ship `rules.json` as package data: hatchling includes non-Python files under `packages` by default. Check with `release.wheel_files` in a test.
- [ ] **Step 4: Run** the task's tests, then `python -m pytest -q`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(gate): sense package, model, shipped rules and the local store`

### Task 2: The process sensor

**Files:** Create `sense/sensors/processes.py`. Test `tests/test_sense_processes.py`.

**Interfaces — Produces:**
- `snapshot() -> list[ProcessInfo]`. It never raises, and skips a process it cannot read.
  - macOS: libproc through `ctypes`: `proc_listallpids`, `proc_pidpath`, `proc_pidinfo(PROC_PIDTBSDINFO)` for ppid, uid and start seconds, and `sysctl(KERN_PROCARGS2)` for argv, which works for the owner's processes; otherwise `()`.
  - Linux: `/proc/<pid>/stat`, `exe`, `cmdline` and `status`.
- `parse_proc_stat(text: str, btime: int, hz: int) -> tuple[int, int] | None` returns `(ppid, start_epoch)`, with the command field read up to the *last* `)`.
- `parse_codesign(text: str) -> tuple[str, str | None]` reads `codesign -dv --verbose=2` stderr:
  - `Authority=Software Signing` gives `("apple", None)`;
  - `Authority=Developer ID Application…` with `TeamIdentifier=X` gives `("team", "X")`;
  - `Signature=adhoc` gives `("adhoc", None)`;
  - `code object is not signed at all` gives `("unsigned", None)`;
  - anything else gives `("unknown", None)`.
- `script_entity(proc: ProcessInfo, interpreters: frozenset[str]) -> str | None` returns the script path when `basename(proc.path)` is an interpreter and the first argument after options is a readable regular file. A `-c`, `-e` or `-m` before it gives `None`.
- `sense/access.py` begins here, and Task 4 completes it:
  - `Measure(sha256: str, size: int, entropy: float, magic: str, signer: str, team: str | None)`, where `magic` ∈ `("macho", "elf", "script", "other")`;
  - `DirectAccess().measure(path: Path) -> Measure | None`, which streams SHA-256, takes the entropy of the first 4096 bytes, and gets the signer from `parse_codesign` on macOS or `"unsigned"` on Linux.
- `ProgramCache(measure: Callable[[Path], Measure | None])` and `ProgramCache.program(path: str) -> Program`. It memoises by `(path, st_ino, st_size, st_mtime_ns)`.

- [ ] **Step 1: Write the failing tests**

```python
@pytest.mark.parametrize("text,expected", [
    ("Authority=Software Signing\nAuthority=Apple Code Signing Certification Authority", ("apple", None)),
    ("Authority=Developer ID Application: X (ABCDE12345)\nTeamIdentifier=ABCDE12345", ("team", "ABCDE12345")),
    ("Signature=adhoc\nTeamIdentifier=not set", ("adhoc", None)),
    ("x: code object is not signed at all", ("unsigned", None)), ("garbage", ("unknown", None))])
def test_parse_codesign(text, expected): assert parse_codesign(text) == expected

def test_parse_proc_stat_with_parens_in_name():
    line = "4242 (my (odd) prog) S 17 4242 4242 0 -1 4194560 0 0 0 0 0 0 0 0 20 0 1 0 12345 0 0"
    assert parse_proc_stat(line, btime=1_000_000, hz=100) == (17, 1_000_123)

def test_script_entity(tmp_path):
    script = tmp_path / "x.py"; script.write_text("print(1)")
    py = ProcessInfo(1, 0, 501, 0, "/opt/homebrew/bin/python3", ("python3", str(script)))
    assert script_entity(py, frozenset({"python3"})) == str(script)
    assert script_entity(replace(py, argv=("python3", "-c", "print(1)")), frozenset({"python3"})) is None
    assert script_entity(replace(py, argv=("python3", "-m", "http.server")), frozenset({"python3"})) is None
    assert script_entity(replace(py, path="/bin/ls"), frozenset({"python3"})) is None

def test_snapshot_sees_this_process():
    me = {p.pid: p for p in snapshot()}[os.getpid()]
    assert me.ppid == os.getppid() and me.uid == os.getuid() and me.start > 0

def test_program_cache_measures_once_per_change(tmp_path): ...   # counting stub access; touch → measured again

@given(st.text(max_size=500))
def test_parsers_never_raise(text): parse_codesign(text); parse_proc_stat(text, 0, 100)
```

- [ ] **Step 2: Run** the tests. Expected: FAIL (module missing).
- [ ] **Step 3: Implement.** Never run `/usr/bin/codesign` through a shell. Call it as `["/usr/bin/codesign", "-dv", "--verbose=2", path]` with a 5 s timeout. That binary is a real tool, not a developer-tool shim.
- [ ] **Step 4: Run** the task's tests and the full suite. Expected: PASS.
- [ ] **Step 5: Commit** `feat(gate): sense process sensor`

### Task 3: Network, startup and sign-in sensors

**Files:** Create `sense/sensors/network.py`, `sense/sensors/startup.py`, `sense/sensors/signins.py`. Test `tests/test_sense_sensors.py`.

**Interfaces — Produces:**
- `network.parse_lsof(text: str) -> list[Connection]` reads `lsof -i -n -P -F pcnPT` output.
  - It keeps `TCP` with `TST=ESTABLISHED`, and `UDP` with a remote.
  - `n` is `local->remote`; IPv6 remotes are bracketed, `[::1]:443`.
- `network.parse_proc_net(text: str, inode_pids: Mapping[int, int]) -> list[Connection]` reads `/proc/net/tcp` and `tcp6`: hex addresses, state `01`.
- `network.snapshot() -> list[Connection]`.
- `startup.read_launch_agents(folder: Path, scope: str) -> list[StartupItem]`.
  - It reads `*.plist` with `plistlib`; the target is `Program` or `ProgramArguments[0]`, and the digest is that of the plist bytes.
  - A malformed or unreadable file is skipped.
- `startup.read_systemd_user(folder: Path) -> list[StartupItem]` reads `*.service` (`ExecStart=` first token). `startup.read_autostart(folder: Path) -> list[StartupItem]` reads `*.desktop` (`Exec=`).
- `startup.login_items_digest() -> str | None`: on macOS, the SHA-256 of the newest readable `/private/var/db/com.apple.backgroundtaskmanagement/BackgroundItems-v*.btm`, else `None`. It is never parsed; a change yields the fact `login_items_changed`.
- `startup.snapshot(home_dir: Path) -> list[StartupItem]`.
  - macOS: `~/Library/LaunchAgents` as `user`, `/Library/LaunchAgents` as `system`.
  - Linux: `~/.config/systemd/user` and `~/.config/autostart` as `user`.
- `signins.parse_last(text: str) -> list[SignIn]`. The source is the host column, or `"local"` when there is none.
- `signins.parse_log_ndjson(text: str) -> list[SignIn]` reads sshd `Accepted <method> for <user> from <source> port …` lines.
- `signins.snapshot(now: int) -> list[SignIn]`.
  - `last -n 50` on both systems.
  - On macOS also `log show --style ndjson --last 15m --predicate 'process == "sshd" AND eventMessage CONTAINS "Accepted"'`, with a 10 s timeout.

- [ ] **Step 1: Write the failing tests.** Use fixture texts for each parser: IPv4, IPv6, UDP, a LISTEN line that is dropped, and garbage lines. Add a plist with `ProgramArguments`, one with `Program`, and a broken plist that is skipped. Add a systemd unit and a `.desktop` file, `last` output with remote and local lines, and ndjson with one `Accepted publickey` line. Add hypothesis never-raise tests for `parse_lsof`, `parse_proc_net`, `parse_last` and `parse_log_ndjson`, and for `read_launch_agents` over random file bytes.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the task's tests and the full suite. Expected: PASS.
- [ ] **Step 5: Commit** `feat(gate): sense network, startup and sign-in sensors`

### Task 4: File access and the watched-folder sensor

**Files:** Create `sense/access.py`, `sense/sensors/files.py`. Test `tests/test_sense_files.py`.

**Interfaces — Produces:**
- `access.ScanResult(entries: Mapping[str, tuple[int, int, int, bool]], truncated: bool)`. Entries map a path relative to the folder to `(size, mtime_ns, inode, executable)`.
- `access.TakeResult(sha256: str, size: int, mode: int, times: tuple[int, int])`. `Measure` comes from Task 2.
- `access.FileAccess` (Protocol):
  - `scan(folder: Path, max_files: int, max_depth: int) -> ScanResult`
  - `measure(path: Path) -> Measure | None`
  - `take(path: Path, to: Path) -> TakeResult | None`
  - `put_back(src: Path, to: Path, mode: int, times: tuple[int, int]) -> bool`
- `access.DirectAccess()` does all four in Python. `measure` is Task 2's.
  - `take` and `put_back` use the core's take and put-back (`quarantine` and `newfile` from PR #35): `O_NOFOLLOW` reads; an exclusive, non-following create; a hard-linked file is refused.
- `access.for_environment() -> FileAccess` gives `DirectAccess` now; Part D returns `BrokerAccess` when `GATE_SENSE_BROKER` is set.
- `files.LIMITS = {"max_files": 50_000, "max_depth": 8, "max_seconds": 2.0}`.
- `files.entropy(data: bytes) -> float`: Shannon entropy, bits per byte, from 0 to 8.
- `files.is_code(name: str, mode: int, head: bytes) -> bool`: any execute bit, a Mach-O or ELF magic, `#!`, or a suffix in `(".command", ".pkg", ".dmg")`.
- `files.Scanner(access: FileAccess, folders: Sequence[Path])`. `scan(prev: Mapping[str, tuple[int, int, int, bool]]) -> tuple[dict, list[FileChange], bool]` returns the new snapshot, the new or changed files, and whether the scan was truncated.
  - It never follows a link and never crosses a mount (`st_dev` differs from the folder's).
  - It stops at `max_files`, `max_depth` or `max_seconds`.
- `files.mass_change(changes: Sequence[FileChange]) -> bool`: at least 50 changes that are not new, of which at least 80% have entropy above 7.5.
- `files.default_folders(home_dir: Path, extra: Sequence[str]) -> list[Path]`: `Downloads`, `Desktop` and `Documents`, plus config `sense_watch`.

- [ ] **Step 1: Write the failing tests**

```python
def test_scan_reports_new_and_changed(tmp_path): ...
def test_scan_never_follows_links_or_loops(tmp_path):   # link to outside dir, and a loop → no entries via them
def test_scan_never_crosses_a_mount(tmp_path, monkeypatch):  # a subfolder whose st_dev differs is not entered
def test_scan_stops_at_limits(tmp_path):                 # 50 files, max_files=10 → 10 entries, truncated True
def test_vanishing_file_is_skipped(tmp_path, monkeypatch): ...
def test_entropy_bounds(): assert entropy(bytes(4096)) == 0.0 and entropy(os.urandom(4096)) > 7.5
def test_mass_change():
    rewrites = [FileChange(f"f{i}", 4096, 0, False, False, 7.9) for i in range(60)]
    assert mass_change(rewrites)
    assert not mass_change([replace(c, new=True) for c in rewrites]) and not mass_change(rewrites[:40])
@pytest.mark.parametrize("name,mode,head,code", [("a", 0o755, b"", True), ("a.pdf", 0o644, b"%PDF", False),
    ("a", 0o644, b"\xcf\xfa\xed\xfe", True), ("a", 0o644, b"\x7fELF", True), ("s", 0o644, b"#!/bin/sh", True),
    ("i.pkg", 0o644, b"xar!", True)])
def test_is_code(name, mode, head, code): assert is_code(name, mode, head) is code
def test_direct_take_refuses_links_and_hard_links(tmp_path): ...
```

- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.** Walk with `os.scandir` and `follow_symlinks=False`. Use the folder root's `st_dev` to skip mounts. Check `time.monotonic()` against `max_seconds`.
- [ ] **Step 4: Run** the task's tests and the full suite. Expected: PASS.
- [ ] **Step 5: Commit** `feat(gate): sense file access and watched-folder sensor`

### Task 5: The gate-and-fleet sensor

**Files:** Create `sense/sensors/selfwatch.py`. Test `tests/test_sense_selfwatch.py`.

**Interfaces — Produces:**
- `watched(home: Home) -> list[Path]`: `config.toml`, every file under `keys/`, `trust/root.json`, every file under `trust/certs/`, and the installed package files (`release.installed_files()`).
- `snapshot(home: Home) -> dict[str, str]` maps each path to its SHA-256.
- `changes(prev: Mapping[str, str], now_map: Mapping[str, str], explained: frozenset[str], ts: int) -> list[Observation]`.
  - A changed or removed watched file gives an `Observation(kind="gate", facts={"gate_changed"}, entity=f"gatefile:{rel}")`.
  - A change is explained, and so quiet, when a log entry since the last snapshot has an event in `EXPLAINS = ("enroll", "reroot", "root_rotated", "update", "renew", "certify")`.
- `health(gate) -> list[Observation]`. Each fact below gives one observation, kind `gate`:
  - `log_gap`: `gate.log.crash_gap()` is not `None`, or `log.verify()` fails.
  - `gate_unhealthy`: `gate.state.healthy` is false.
  - `fleet_mismatch`: `attest.compare(gate)` reports problems.
  - `feed_anomaly`: a `rollback`, `fork` or `feed_error` alert is queued since the last check.

- [ ] **Step 1: Write the failing tests** with the `gate_home` fixture:
  - `test_change_without_log_entry_is_noticed`: append bytes to a cert, giving `gate_changed`.
  - `test_change_explained_by_update_is_quiet`.
  - `test_log_gap_noticed`: truncate the tip file as in `test_open_items.py`.
  - `test_unhealthy_noticed`.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the task's tests and the full suite. Expected: PASS.
- [ ] **Step 5: Commit** `feat(gate): sense watches the gate itself and its fleet`

### Task 6: Baselines, lineage, facts and the innate score

**Files:** Create `sense/innate.py`. Test `tests/test_sense_innate.py`.

**Interfaces:**
- **Consumes:** `Store`, `Rules`, the model, `ProgramCache`.
- **Produces:**
  - `LINEAGES = ("agent", "package_manager", "build_tool", "shell", "launchd", "app", "other")`.
  - `lineage(proc: ProcessInfo, table: Mapping[int, ProcessInfo], rules: Rules) -> str`. Walk up to 32 ancestors; the nearest one whose basename is in a name list decides. The order of checks at each step is agent, package_manager, build_tool, shell. pid 1 gives `launchd`; an ancestor under `/Applications/` gives `app`; otherwise `other`.
  - `Baseline(store: Store)`.
    - `see(key: str, ts: int, learning: bool) -> bool` returns whether the key was already known, and records first and last seen, days seen and `learned`.
    - `known(key: str) -> bool` is true when the key is learned, or has `days_seen >= KNOWN_DAYS` and is not alarmed, or (for `prog:` keys) its digest is tolerated.
    - `mark_alarmed(key: str)`.
  - `Context(baseline: Baseline, rules: Rules, home_dir: Path, gate_home: Path, now: int, learning: bool)`.
  - `facts_for(obs: Observation, ctx: Context) -> frozenset[str]`, from the observation and the baseline:

    | fact | when |
    |---|---|
    | `new_program` | `prog:` key unseen |
    | `from_downloads`, `from_temp` | `folder_kind` of the program, or of its script |
    | `unsigned`, `adhoc` | the signer class |
    | `new_signer` | `signer:` key unseen, only for team-signed code |
    | `new_parent_child` | `pc:` key unseen |
    | `new_destination` | `pd:` key unseen, for a signer that is `unsigned`, `adhoc` or `unknown` |
    | `new_destination_signed` | `pd:` key unseen, for any other signer |
    | `adds_startup_item` | a program whose digest is the target of a startup item first seen within 24 h of the program's first sighting |
    | `new_startup_item`, `startup_target_temp`, `startup_target_unsigned` | startup items |

    `mass_change`, `new_signin_source`, `gate_changed`, `log_gap`, `gate_unhealthy`, `fleet_mismatch`, `feed_anomaly` and `login_items_changed` come in on the observation from its sensor.
  - `Score(points: int, facts: tuple[str, ...])`, with facts sorted.
  - `score(facts: frozenset[str], lineage: str, rules: Rules) -> Score`: the sum of the weights. A novelty fact is multiplied by `lineage_discount.get(lineage, 1.0)` and floored. A fact with no weight counts 0.

- [ ] **Step 1: Write the failing tests**

```python
def test_lineage_nearest_classified_ancestor():   # npx under claude → package_manager; python3 under zsh → shell;
                                                  # a program whose parent is pid 1 → launchd
def test_unsigned_download_connecting_out_reaches_act():
    s = score(frozenset({"new_program", "from_downloads", "adhoc", "new_destination"}), "launchd", R)
    assert s.points == 105 and s.points >= R.act_at
def test_new_launchagent_into_temp_reaches_act():
    assert score(frozenset({"new_startup_item", "startup_target_temp", "startup_target_unsigned"}), "other", R).points == 105
def test_package_manager_novelty_is_quiet_and_its_new_destination_is_noticed():
    assert score(frozenset({"new_program", "adhoc"}), "package_manager", R).points < R.alert_at          # 4 + 25
    assert score(frozenset({"new_program", "adhoc", "new_destination"}), "package_manager", R).points >= R.alert_at
def test_new_team_signed_app_is_quiet():
    assert score(frozenset({"new_program", "new_signer", "new_destination_signed"}), "launchd", R).points < R.alert_at
def test_known_after_three_days_or_learning(tmp_path): ...
def test_facts_for_a_script_use_the_script(tmp_path): ...   # python3 ~/Downloads/x.py → from_downloads
@given(st.frozensets(st.text(max_size=20)), st.text(max_size=20))
def test_score_never_raises(facts, lineage): score(facts, lineage, R)
```

- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the task's tests and the full suite. Expected: PASS.
- [ ] **Step 5: Commit** `feat(gate): sense innate layer: baselines, lineage and scores`

### Task 7: What is never stopped, and the decision

**Files:** Create `sense/neverstop.py`, `sense/decide.py`. Test `tests/test_sense_decide.py`.

**Interfaces — Produces:**
- `neverstop.Protection(home: Home, rules: Rules, extra_names: frozenset[str], allowed: frozenset[str], tolerated: frozenset[str], gate_pids: frozenset[int], owner_signed: Callable[[Path, str], bool])`.
- `Protection.reason(path: str, digest: str | None, proc: ProcessInfo | None, program: Program | None) -> str | None` returns, checked in this order:
  1. `"gate"`: `proc.pid` is in `gate_pids` or `path` is under the gate home.
  2. `"system"`: `program.signer == "apple"`, or a system path. On macOS that is a path under `/System/`, `/usr/bin/`, `/usr/sbin/`, `/bin/`, `/sbin/`, `/usr/libexec/` or `/Library/Apple/`. On Linux it is a path under `/usr/bin/`, `/usr/sbin/`, `/bin/`, `/sbin/`, `/usr/lib/` or `/lib/`.
  3. `"owner_signed"`: `owner_signed(Path(path), digest)`, which `observer` builds from `sigstore.find_signature` and `trust.classify(...).status == "accepted"` with purpose `code`.
  4. `"shell"`, `"terminal"`, `"editor"`, `"agent"`: `basename(proc.path)` is in that name list, or in `extra_names`, which counts as `"agent"`.
  5. `"allowed"`, then `"undone"`: the digest is in `allowed` or `tolerated`.

  For an interpreter-run script, the caller passes the script's path and digest, and `proc` is the interpreter's process. So a script under `/usr/bin/python3` is not protected as `"system"`.
- `decide.Inputs` (frozen):
  - `observation: Observation`
  - `score: Score`: own evidence, the innate score plus own detectors
  - `told_points: int = 0`: from adopted detectors while their source lives (Part C)
  - `hint_points: int = 0`: watch-only detectors and `sense_watch`; these can raise an alert, never an action
  - `told_block: bool = False`: a live received `sense_block` names the entity
  - `known: bool`
  - `protected: str | None`
  - `actionable: str | None`, one of `"pause"`, `"quarantine"`, `"disable"`, `None`
  - `healthy: bool`
  - `mode: str`, `"learning"` or `"acting"`
  - `paused: bool`
  - `braked: bool`
  - `caps_left: Mapping[str, int]`
  - `rules: Rules`
- `decide.SenseDecision(verdict: str, action: str | None, reasons: tuple[str, ...], facts: tuple[str, ...], points: int, own: bool, would_act: bool, publish: bool)`, where `verdict` ∈ `("nothing", "observe", "alert", "act")`.
- `decide.sense_decide(inp: Inputs) -> SenseDecision`. It is pure, and any internal error returns `SenseDecision("alert", None, ("internal_error",), …)`.
  1. `own = score.points >= alert_at`; `act_points = score.points + told_points`; `total = act_points + hint_points`.
  2. **Receiving rule.** If `told_block`:
     - code that is not known gives `act` with reason `received_block_new_code`;
     - known code gives `act` only when `score.points >= alert_at` (reason `received_block_own_evidence`), otherwise `alert` with reason `received_block_known_code`.

     The usual checks still apply: `mode`, `healthy`, `paused`, `braked`, `protected`, caps and `actionable`.
  3. If `total < alert_at`, the verdict is `nothing`.
  4. In learning mode the verdict is `observe`, with `would_act = act_points >= act_at and actionable is not None`.
  5. When the gate is not healthy, sense is paused or braked, or the entity is protected, the verdict is `alert`. The reason is `unhealthy`, `paused`, `braked` or `never_stop:<reason>`.
  6. When `act_points >= act_at` and `actionable` is set:
     - if `score.points < act_at`, the crossing needed told points, and the action needs `not known` (otherwise `alert`, reason `told_known_code`);
     - a used-up cap gives `alert` with reason `cap_reached`;
     - otherwise the verdict is `act`.
  7. Anything else is `alert`.

  `publish = verdict == "act" and score.points >= act_at and mode == "acting"`: only an own detection that crossed by itself is ever published.

- [ ] **Step 1: Write the failing tests**

```python
def test_learning_only_observes(): d = sense_decide(I(points=150, mode="learning")); assert (d.verdict, d.would_act, d.action) == ("observe", True, None)
def test_acts_above_act_at(): assert sense_decide(I(points=105, actionable="pause")).verdict == "act"
def test_alerts_between_thresholds(): assert sense_decide(I(points=70)).verdict == "alert"
@pytest.mark.parametrize("kw,reason", [({"healthy": False}, "unhealthy"), ({"paused": True}, "paused"),
                                       ({"braked": True}, "braked"), ({"protected": "agent"}, "never_stop:agent")])
def test_never_acts_when_held_back(kw, reason): ...
def test_cap_reached(): assert "cap_reached" in sense_decide(I(points=105, caps_left={"pause": 0})).reasons
def test_received_block_on_new_code_acts_on_sight(): assert sense_decide(I(points=0, told_block=True, known=False)).verdict == "act"
def test_received_block_on_known_code_only_alerts(): assert sense_decide(I(points=0, told_block=True, known=True)).verdict == "alert"
def test_received_block_on_known_code_acts_with_own_evidence(): assert sense_decide(I(points=60, told_block=True, known=True)).verdict == "act"
def test_told_points_act_only_on_new_code_and_never_publish():
    d = sense_decide(I(points=60, told_points=50, known=False)); assert d.verdict == "act" and not d.publish
    assert sense_decide(I(points=60, told_points=50, known=True)).verdict == "alert"
def test_hints_never_act(): assert sense_decide(I(points=60, hint_points=200)).verdict == "alert"
def test_nothing_actionable_never_acts(): assert sense_decide(I(points=500, actionable=None)).verdict == "alert"
def test_protection_reasons(tmp_path): ...   # gate pid, /System/x, apple signer, zsh, Terminal, Code, claude,
                                             # extra name, allowed digest, tolerated digest, owner_signed True,
                                             # and a script under /usr/bin/python3 that is not "system"
@given(inputs())                              # strategy over every Inputs field
def test_sense_decide_never_raises(inp): assert sense_decide(inp).verdict in ("nothing", "observe", "alert", "act")
```

- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the task's tests and the full suite. Expected: PASS.
- [ ] **Step 5: Commit** `feat(gate): sense never-stop list and the pure decision`

### Task 8: Actions

**Files:** Create `sense/actions.py`. Modify `quarantine.py` (`hold(..., take=)`). Test `tests/test_sense_actions.py`.

**Interfaces — Produces:**
- `ProcRef(pid: int, start: int, path: str)`; `same_process(ref: ProcRef) -> bool` compares the live start time and path, from `processes.snapshot` for that one pid.
- `pause(ref) -> bool`, `resume(ref) -> bool` and `end(ref) -> bool` send `SIGSTOP`, `SIGCONT` and `SIGKILL`. Each first checks `same_process`, returning `False` without a signal on a mismatch or `ProcessLookupError`.
- `is_paused(ref) -> bool | None`: on macOS `pbi_status == SSTOP` (4) from `PROC_PIDTBSDINFO`; on Linux the state field is `T`. `None` means the process is gone or different.
- `quarantine_program(gate, path: Path, reasons: tuple[str, ...], access: FileAccess) -> Held` calls `quarantine.hold(gate.home, path, Decision("quarantine", reasons), gate.now, "sense", take=access.take)`.
  - `quarantine.hold` gains a keyword `take: Callable[[Path, Path], TakeResult | None] | None = None`. `None` keeps the core's own take from PR #35. The core change is only that: factor the take step into a function with that signature.
- `disable_startup(gate, item: StartupItem) -> dict | None`. Only `scope == "user"` is acted on; any other scope returns `None`.
  - macOS: `run(["launchctl", "bootout", f"gui/{uid}", item.path])`. A failure because it is not loaded is ignored.
  - Linux: `run(["systemctl", "--user", "disable", "--now", unit])`. An autostart item gets no command.
  - Then `quarantine.hold` on the file. It returns undo info: `{"path", "label", "sha256", "scope"}`.
- `restore_startup(gate, info: dict) -> bool`: `quarantine.release(gate, held, to=None)`, with the core's prompts and the passphrase from the cached sign key. Then `launchctl bootstrap gui/<uid> <path>`, or `systemctl --user enable --now <unit>`.
- `run(argv: list[str], timeout: int = 10) -> int` is the only way out to a command in this module. It asserts `argv[0] in ("launchctl", "systemctl")` and, for `systemctl`, `argv[1] == "--user"`.
- **The stage-2 seam (spec 5.8).** `Enforcer` is a Protocol with two calls:
  - `may(obs: Observation) -> str | None`, asked before execution or a connection;
  - `act(decision: SenseDecision, target: object) -> bool`, after the fact.

  `UserLevelEnforcer` answers `may` with `None` (it cannot ask in advance) and implements `act` with the functions above. The observer acts only through an `Enforcer`.

- [ ] **Step 1: Write the failing tests**

```python
def test_pause_and_resume_a_real_child():
    child = subprocess.Popen(["sleep", "30"]); ref = ref_of(child.pid)
    assert pause(ref) and is_paused(ref) is True and resume(ref) and is_paused(ref) is False
    assert end(ref); child.wait(5)
def test_signals_refused_for_a_reused_pid():
    child = subprocess.Popen(["sleep", "30"]); wrong = replace(ref_of(child.pid), start=1)
    assert not pause(wrong) and is_paused(ref_of(child.pid)) is False; child.kill()
def test_quarantine_program_holds_with_boundary_sense(gate_home): ...
def test_disable_and_restore_a_user_launch_agent(gate_home, monkeypatch): ...  # fake run records argv
def test_system_and_login_items_are_never_touched(gate_home): ...
def test_only_user_level_commands(): pytest.raises(AssertionError, run, ["sudo", "x"]); pytest.raises(AssertionError, run, ["systemctl", "stop", "x"])
def test_user_level_enforcer_cannot_ask_in_advance(): assert UserLevelEnforcer(...).may(obs) is None
```

- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the task's tests and the full suite. Expected: PASS. The existing quarantine tests must not change.
- [ ] **Step 5: Commit** `feat(gate): sense actions: pause, quarantine and startup items`

### Task 9: The observer loop

**Files:** Create `sense/observer.py`. Modify `gate.py` (`Gate.sign_key` caches the key for the object's life). Test `tests/test_sense_observer.py`, plus `tests/sense_streams.py`.

**Interfaces:**
- **Consumes:** Tasks 1–8.
- **Produces:**
  - `Sensors` (Protocol):
    - `processes() -> list[ProcessInfo]`
    - `program(path: str) -> Program`
    - `connections() -> list[Connection]`
    - `startup() -> list[StartupItem]`
    - `login_items() -> str | None`
    - `scan(prev) -> tuple[dict, list[FileChange], bool]`
    - `signins(now: int) -> list[SignIn]`
    - `selfwatch(gate) -> list[Observation]`
    - `open_files_under(folder: Path) -> dict[int, int]`, from `lsof -F pn`: pid → open-file count
  - `LiveSensors(home: Home, config: Config, access: FileAccess)`.
  - `sense_streams.StreamSensors(script: Mapping[int, Events])` replays scripted events by timestamp. Task 11 fills it.
  - `Observer(home: Home, sensors: Sensors, rules: Rules, clock: Callable[[], int])`.
    - `tick() -> list[SenseDecision]` runs every sensor that is due (Decision 3 intervals).
    - `run(stop: Callable[[], bool]) -> int`.
  - **Per observation:**
    1. Store it.
    2. Compute facts and lineage. Look up `known`, protection and `actionable`:
       - a live process gives `pause`;
       - a code file that is not running gives `quarantine`;
       - a user-scope startup item gives `disable`;
       - a mass change gives `pause` only when exactly one non-protected pid holds files under the folder (Decision 9);
       - anything else gives `None`.
    3. Call `sense_decide`.
    4. Handle the verdict:

       | verdict | log event | alert | other |
       |---|---|---|---|
       | `observe` | `sense_observe` | — | the day's `would_act` += 1 if `would_act` |
       | `alert` | `sense_alert` | kind `sense_alert` | `mark_alarmed` |
       | `act` | `sense_action` | kind `sense_action` | perform it, store an `actions` row with its ID, `mark_alarmed` |

       Every log entry carries `boundary="sense"`, `subject`, `sha256`, `reasons` and `detail={"points", "facts", "id"}`. An alert's key is the entity digest; its summary is `{"machine", "id", "points", "facts", "name"}`.
  - **One instance.** `run` holds `fcntl.flock(home.sense / "run.lock", LOCK_EX | LOCK_NB)`. If the lock is held it prints `another gate sense run is running` and returns 20.
  - **Gate state.** The observer re-opens the `Gate` every 300 s, and sets `gate.now = clock()` before each tick.
  - **Mode.**
    - The first tick of a UTC day marks it active.
    - After 14 active days, if the `would_act` total over the last 7 active days is at most 1, the mode becomes `acting`. It logs `sense_mode` and alerts `sense_mode`.
    - Otherwise the mode stays `learning`; store meta `learning_note` says why.
  - **Clock jumps.**
    - If `now` < the last tick's time, nothing time-based happens: no new day, no expiry or brake change. `sense_clock` is logged once.
    - A jump forward counts as one active day.
  - **A broken store.** If `sqlite3.DatabaseError` is raised on open, the file is renamed `sense.db.broken-<ts>`, a fresh store starts in learning mode, and `sense_store_reset` is alerted.
  - **Resumed by another.**
    - Each tick checks every action whose state is `paused`.
    - When `is_paused` is `False` and no undo is recorded, the observer calls `end(ref)`, quarantines the program file, and sets the state to `ended`. It then logs and alerts `sense_resumed_by_other`.
    - When the process is gone, the state becomes `gone`.
  - **Budget.**
    - The observer averages its own CPU time (`time.process_time`) over 10 minutes.
    - Above 2% of one core it doubles every interval, up to 4×, and logs `sense_budget` once.
    - Observations older than 21 days are deleted daily.
  - **Health.** An unhealthy gate gets the same loop with `healthy=False`, so it observes and alerts only.
  - **Enrolment.** `gate sense run` on a gate with no service key exits 23: `enrol the gate first (gate enroll)`.

- [ ] **Step 1: Write the failing tests** (`StreamSensors`, `frozen_now`, `gate_home`)

```python
def test_learns_for_14_active_days_then_acts(sense_home): ...      # planted on day 5 → observe; day 16 → act
def test_not_calm_keeps_learning(sense_home): ...                 # 2 would-acts in the last 7 active days
def test_second_observer_exits(sense_home): ...                   # lock held → run() == 20
def test_broken_store_relearns(sense_home): ...                   # garbage db → moved aside, learning, alert queued
def test_sleep_counts_one_active_day(sense_home): ...             # clock +10 days → active days +1
def test_clock_back_counts_nothing(sense_home): ...
def test_resumed_by_another_is_ended_and_quarantined(sense_home): ...
def test_unhealthy_gate_observes_and_alerts_only(sense_home): ...
def test_one_log_entry_per_entity_verdict_and_day(sense_home): ...
```

- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the task's tests and the full suite. Expected: PASS.
- [ ] **Step 5: Commit** `feat(gate): the sense observer: learning, deciding and acting on one machine`

### Task 10: The owner's commands and the report

**Files:** Modify `cli.py`, `home.py` (config keys), `report.py`. Create `sense/summary.py`. Test `tests/test_sense_cli.py`.

**Interfaces — Produces:**

| command | behaviour |
|---|---|
| `gate sense run [--once]` | `--once` runs one tick and exits 0; it is for tests and checks |
| `gate sense status` | see below |
| `gate sense list` | actions: ID, UTC time, kind, name (`prompts.visible`) and state; paused programs first |
| `gate sense pause`, `resume` | set meta `paused`; log `sense_mode` with `actor="owner"` |
| `gate sense undo ID [--local]` | see below |
| `gate sense allow PATH\|DIGEST` | a PATH must be a regular file and is hashed now; adds tolerance with source `allow` |
| `gate sense start` | ends learning now (mode `acting`); logs `sense_mode` with `actor="owner"` |

- `gate sense status` prints:
  - the mode, and the learning day N/14 with the calm count and `learning_note`;
  - whether sense is paused, and any brake with its end time;
  - today's actions against the caps;
  - the local evaluation (spec §6): would-have-acted per week while learning, and undone actions per week since acting, against the bar of one a week;
  - `grant:` on macOS (Part D fills it; until then `n/a`);
  - the store's size.
- **At a terminal only:** `pause`, `resume`, `undo`, `allow` and `start` need `prompts.interactive()`; otherwise `OwnerNeeded`, exit 22.
- **`gate sense undo ID`**, by action kind:
  - pause: `resume(ref)`;
  - quarantine: `quarantine.release(gate, held, to=None)`;
  - disable: `actions.restore_startup`.

  Then it adds the digest to tolerance with source `undo` and adds 1 to the day's `undos`. With 3 or more undos in the last 7 days it sets meta `brake_until = now + 7 days`, and logs and alerts `sense_brake`. Part C adds the fleet withdrawal here.
- **Config:** `sense_watch` is a list of up to 32 absolute folder paths; `sense_never_stop` is a list of up to 64 program names. Both are validated in `Home.load_config` with `ConfigError`, as other keys are.
- **Report:** `summary.report_lines(gate, store, day) -> list[str]` feeds a `## Sense` section in `report.daily_report`. It lists:
  - the mode, or the learning day and its note;
  - would-have-acted today;
  - the actions, with kind, ID, state, and the name, or the digest under `redact_names`;
  - paused programs;
  - the alert count;
  - the budget note.
- **Platforms:** on a platform `supported()` rejects, every subcommand exits 2 with the Global Constraints message.

- [ ] **Step 1: Write the failing tests:**
  - `test_owner_commands_need_a_terminal`, parametrized over pause, resume, undo, allow and start; each exits 22;
  - `test_undo_resumes_and_teaches`: a later decision on the digest is `never_stop:undone`;
  - `test_undo_quarantine_releases_with_passphrase`: `scripted`, `SIGN_PASS`;
  - `test_three_undos_in_a_week_brake`;
  - `test_status_and_list_escape_names`: a name with `\x1b[31m` shows escaped;
  - `test_report_sense_section_respects_redact_names`;
  - `test_config_sense_keys_validated`;
  - `test_other_platforms_refused`: monkeypatch `sys.platform = "win32"`, exit 2.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the task's tests and the full suite. Expected: PASS.
- [ ] **Step 5: Commit** `feat(gate): gate sense commands and the report's Sense section`

### Task 11: Part A end to end, privacy, and the README

**Files:**
- Create: `tests/sense_streams.py` (generators), `tests/test_sense_e2e_local.py`
- Modify: `gate/README.md`

**Interfaces — Produces:**
- `normal_stream(days: int, seed: int) -> Script`, seeded and deterministic:
  - a fixed set of 40 known programs that start daily and connect to a fixed set of destinations;
  - about 20 new cache executables a day under `uv` and `npm` lineage;
  - one new team-signed app a week;
  - an agent session that runs new scripts.
- `planted(name: str, day: int) -> Script` for each case in the test below.

- [ ] **Step 1: Write the failing tests**

```python
def test_false_actions_on_normal_streams_at_most_one_a_week(sense_home):   # 14 learning + 28 acting days, 3 seeds
@pytest.mark.parametrize("case,verdict,action", [
    ("unsigned_download_connects_out", "act", "pause"), ("launchagent_into_temp", "act", "disable"),
    ("mass_rewrite_one_writer", "act", "pause"), ("mass_rewrite_two_writers", "alert", None),
    ("new_signin_source", "alert", None), ("gate_log_gap", "alert", None),
    ("agent_script_writes_gate_home", "alert", None), ("interpreter_script_connects_out", "act", "pause")])
def test_planted_after_learning(case, verdict, action, sense_home): ...    # the reason names the facts
def test_lineage_stream(sense_home): ...         # package-manager novelty quiet; same files to a new destination: alert
def test_privacy_with_redact_names(sense_home):  # no planted name, path or address in the alert queue or the report
def test_no_admin_commands_in_sense_source():
    banned = re.compile(r'["\'](?:/usr/bin/)?(sudo|sfltool|authopen|osascript|security|tccutil|dscl|xcrun)["\']')
    for path in Path(sense.__file__).parent.rglob("*.py"):
        text = path.read_text()
        assert not banned.search(text), path                  # no such program is ever named as a command
        assert not re.search(r'["\']systemctl["\']\s*,\s*["\'](?!--user)', text), path
```

(Interpreter names such as `osascript` are data in `rules.json`, which is not a `.py` file.)

- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement** the generators. If the false-action rate is over the bar, tune `rules.json` until both tests pass, and record each changed weight in the commit message.
- [ ] **Step 4: Run** the task's tests and the full suite. Expected: PASS.
- [ ] **Step 5: README.** Add a section "Self-perception: `gate sense`":
  - what it watches;
  - the 14 days of learning;
  - its actions and how to undo them;
  - the commands;
  - privacy;
  - its limits: user level, polling, attribution (Decision 9).
- [ ] **Step 6: Commit** `test(gate): sense end to end on one machine; README`

---

## Part B — the adaptive layer

Branch `sense-b`, cut from `master` after Part A merges.

### Task 12: Feature vectors, detectors and negative selection

**Files:** Create `sense/detectors.py`. Test `tests/test_sense_detectors.py`.

**Interfaces — Produces:**
- `FEATURES = ("folder", "signer", "lineage", "port", "dest", "age", "hour", "startup")` with these domains:

  | feature | domain |
  |---|---|
  | `folder` | `FOLDER_KINDS` |
  | `signer` | `SIGNER_CLASSES` |
  | `lineage` | `LINEAGES` |
  | `port` | `PORT_CLASSES` |
  | `dest` | `("none", "known", "new")` |
  | `age` | `("new", "day", "week", "old")`: under 1 h, 1 d, 7 d, or older since first seen |
  | `hour` | `("night", "morning", "afternoon", "evening")`: 00–06, 06–12, 12–18, 18–24 local time |
  | `startup` | `("no", "yes")` |

  Features are classes, never names (spec 5.4).
- `vector(obs: Observation, ctx: Context) -> tuple[int, ...]` gives one index per feature.
- `Detector(id: str, allowed: tuple[frozenset[int], ...], origin: str, source_id: str | None, state: str, confirmed: int, created: int, last_match: int | None)`.
  - `origin` ∈ `("own", "adopted")`; `state` ∈ `("active", "watch")`.
  - `id = sha256_hex(canonical([sorted(s) for s in allowed]))`.
- `matches(d: Detector, v: tuple[int, ...]) -> bool` is false for a vector of the wrong length or with an out-of-range index.
- `random_detector(rng: random.Random, now: int) -> Detector`: each feature allows between 1 and `max(1, len(domain) // 2)` random values.
- `negative_select(candidates: Iterable[Detector], self_sample: Sequence[tuple[int, ...]]) -> list[Detector]` drops every candidate that matches any self vector.
- `Population(store: Store, cap: int = 500, new_per_day: int = 50, fade_days: int = 30)`.
  - `refresh(self_sample, rng, now)` adds negatively selected random detectors up to the cap, with at most `new_per_day` new ones a day. It drops own detectors with `confirmed == 0` and no match for `fade_days`.
  - `alarms(v) -> list[Detector]`.
- The self sample is a reservoir of up to 5 000 vectors from the last 14 days of observations, rebuilt daily.

- [ ] **Step 1: Write the failing tests:**
  - `test_negative_selection_never_keeps_a_self_match`: hypothesis over self samples and candidates;
  - `test_population_is_bounded`: 500 cap, ≤ 50 new a day;
  - `test_unconfirmed_detectors_fade_after_30_days`;
  - `test_vector_indices_within_domains`;
  - `test_matches_never_raises`: hypothesis over wrong lengths and indices.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the task's tests and the full suite. Expected: PASS.
- [ ] **Step 5: Commit** `feat(gate): sense detectors and negative selection`

### Task 13: Clonal selection, confirmation, and `gate sense confirm`

**Files:** Modify `sense/detectors.py`, `sense/observer.py`, `cli.py`. Test `tests/test_sense_clonal.py`.

**Interfaces — Produces:**
- **Points from detectors.**
  - Any own active detector match adds `weights["detector"]` (40) to the own score, once per observation.
  - A match by an own memory cell (`confirmed >= 1`) adds `weights["memory_cell"]` (100) instead.
  - So a fresh detector cannot act alone, and a memory cell can (spec 5.4).
- **Confirmation.** `confirmed_by(obs, innate_points, gate) -> str | None` returns:
  - `"innate"`, when the innate score of the same observation without detector points is ≥ `alert_at`;
  - `"core"`, when `gate.state.effective.blocks` holds the digest, or the log has a `decision` with reason `false_signature` for it;
  - `"owner"`, through `gate sense confirm`;
  - `"fleet"`, added in Part C.
- `clone(d: Detector, rng, self_sample, n: int = 5) -> list[Detector]`.
  - Each clone adds or removes one value in one feature's set, never emptying a set.
  - The clones then pass negative selection and are own with `confirmed=0`.
  - The parent's `confirmed` is raised by 1.
- `gate sense confirm ID`, at a terminal:
  - It marks the action's alarms confirmed by the owner; clonal selection runs on the next tick.
  - For a program digest it also issues the core's by-hand block with `advise.issue_manual(gate, "block_hash", {"sha256": d, "evidence": "manual", "claimed": None}, reason=f"sense confirm {ID}")`, which asks for the sign key passphrase, and prints the advisory id.

- [ ] **Step 1: Write the failing tests:**
  - `test_fresh_detector_cannot_act_alone`;
  - `test_memory_cell_can_act_alone`;
  - `test_confirmed_by_innate_clones`;
  - `test_unconfirmed_alarm_does_not_clone`;
  - `test_clones_pass_negative_selection`;
  - `test_core_evidence_confirms`;
  - `test_confirm_command_issues_manual_block`: `gate_home`, `scripted`; the feed then holds a `block_hash` with evidence `manual`.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the task's tests and the full suite. Expected: PASS.
- [ ] **Step 5: Commit** `feat(gate): clonal selection, confirmation and gate sense confirm`

---

## Part C — the fleet

Branch `sense-c`, cut from `master` after Part B merges.

### Task 14: The sense chain in the core

**Files:** Modify `schema.py`, `advisory.py`, `feedfiles.py`, `feed.py`, `gate.py`. Test `tests/test_sense_chain.py`.

**Interfaces — Produces:**
- `schema.SENSE_ACTIONS = ("sense_block", "sense_memory", "sense_watch", "sense_withdraw")` and the envelope type `"sense"`.
  - Fields: `seq` (≥ 1), `prev` (HEX64), `issued_at`, `expires_at` (an int, never null), `action` (enum), `args`, and the signature fields; `cert` is optional.
  - `post` validates args with `validate_sense_args`.
- Args:

  | action | args |
  |---|---|
  | `sense_block` | `{"sha256": HEX64, "first_issued_at": int, "points": int 0..1000, "facts": list 1..16 of names matching ^[a-z_]{1,32}$}` |
  | `sense_memory` | `{"allowed": list of 8 sorted int lists, each 1..16 values in 0..15, "confirmed": int ≥ 1, "first_issued_at": int}` |
  | `sense_watch` | `{"kind": "destination" \| "signer", "sha256": HEX64, "first_issued_at": int}`: `sha256` of `f"{remote}:{port}"` or of the Team ID |
  | `sense_withdraw` | `{"ids": list 1..100 of HEX64, "sha256": nullable HEX64}` |

- `advisory.verify_chains(objects, keys, type_name: str = "advisory")`. Only the schema name changes; the return types stay `Chain` and `Advisory`.
- `advisory.Effective` gains two fields, which `fold` fills:
  - `cancelled_ids: frozenset[str] = frozenset()`: the ids named by the root's live `cancel` advisories;
  - `stopped_at: Mapping[str, int] = {}`: issuer kid → `issued_at` of the root's `revoke_key` or `retire_key` naming it, or of its own `revoke_self`; the earliest wins.
- `feedfiles`:
  - `FeedObjects.sense: dict[str, dict[int, object]]`, read from `sense/<kid>/<8-digit seq>.json` with the same rules as `advisories/`: real folders only (PR #35), regular files, `MAX_BYTES`.
  - `object_path` maps type `"sense"` to `sense/<issuer>/<seq:08d>.json`.
- `feed.py`:
  - `Feed.pull` checks sense chains for rollback and fork against `trust/sense_chains.json`, as it does core chains against `chains.json`. A problem alerts `rollback` or `fork` with the key `sense:<kid>`.
  - `pull_and_apply(home, config) -> PullResult` is factored out of `cli.cmd_feed`'s pull branch.
- `gate.load_state` puts `extra["sense_objects"]` (the raw slots) and `extra["sense_chains"]` (verified) in `extra`.

- [ ] **Step 1: Write the failing tests:**
  - `test_sense_schema_per_action`, valid and invalid, including a fact with `/` and an `allowed` of the wrong length;
  - `test_core_fold_unchanged_by_sense_objects`;
  - `test_verify_chains_type_name`;
  - `test_effective_cancels_and_stops`: root cancel ids; `revoke_self` time; root `revoke_key` time;
  - `test_feed_reads_sense_chains_safely`: a link folder and an oversize file are both skipped;
  - `test_rollback_of_a_sense_chain_is_refused`.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the task's tests and the full suite. Expected: PASS. The existing feed and advisory tests stay unchanged.
- [ ] **Step 5: Commit** `feat(gate): a separate signed chain for sense advisories`

### Task 15: Publishing and renewal

**Files:** Create `sense/fleet.py` (publishing). Modify `sense/observer.py`. Test `tests/test_sense_publish.py`.

**Interfaces — Produces:**
- `fleet.next_seq(home, kid) -> tuple[int, str]` over `sense/<kid>/`.
- `fleet.publish(gate, action: str, args: dict) -> str | None` signs with the service key: `expires_at = issued_at + SENSE_LIFE`. It writes with `write_object`, commits with `Feed.commit`, logs `sense_published`, and returns the id.
  - **Refusals.** It returns `None` and logs `sense_publish_refused` with a reason when:
    - the gate is unhealthy (`unhealthy`);
    - it is in dev mode (`dev_mode`);
    - the day's budget of 20 is used (`over_cap`), which also alerts `sense_cap_reached` once a day.
  - **Order.** `issued_at = max(gate.now, last own sense issued_at)`, so no advisory is dated before the issuer's last one.
- `fleet.block_args(gate, digest: str, obs: Observation, decision: SenseDecision) -> dict | None`:
  - with no live own block for the digest, it returns new args with `first_issued_at = now`;
  - with a live block and a fresh own detection, it returns a renewal: the observation holds a behaviour fact from `BEHAVIOUR = {"new_destination", "adds_startup_item", "startup_target_temp", "mass_change"}`, and `now - first_issued_at < RENEW_CEILING`. A start of the program alone is never a renewal;
  - at or past the ceiling it returns `None`, and alerts `sense_needs_confirm` with the action ID.
- **The observer** publishes:
  - `sense_block` after an `act` with `publish=True`;
  - `sense_memory` once for each new own memory cell, and again only on a fresh own confirmation within the ceiling;
  - `sense_watch` with `kind="destination"` after an own `act` that has `new_destination`.

- [ ] **Step 1: Write the failing tests:**
  - `test_published_block_has_no_names`: args hold only a digest, rule fact names and points;
  - `test_dev_mode_and_unhealthy_never_publish`;
  - `test_budget_is_20_a_day_and_separate_from_e1`: the 21st is refused, and an E1 block is still issued;
  - `test_renewal_needs_fresh_behaviour`;
  - `test_ceiling_72h_then_confirm_alert`;
  - `test_told_detection_never_publishes`;
  - `test_issued_at_never_goes_back`.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the task's tests and the full suite. Expected: PASS.
- [ ] **Step 5: Commit** `feat(gate): sense publishes its own detections, renews only on fresh ones`

### Task 16: Folding and receiving

**Files:** Modify `sense/fleet.py` (the fold), `sense/observer.py`, `sense/detectors.py`. Test `tests/test_sense_receive.py`.

**Interfaces — Produces:**
- `fleet.SenseEffective` (frozen):
  - `blocks: Mapping[str, tuple[str, ...]]`: digest → advisory ids;
  - `memory: tuple[Advisory, ...]`;
  - `watch: Mapping[str, tuple[str, ...]]`;
  - `withdrawn: frozenset[str]`;
  - `tolerated: frozenset[str]`;
  - `ignored: tuple[tuple[str, str], ...]`.
- `fleet.fold(sense_objects, keys, trust, core: Effective, doubtful: frozenset[str], own_kids: frozenset[str], policy: Policy, now: int) -> SenseEffective` is pure and never raises.
  - **Chains:** `verify_chains(sense_objects, keys, type_name="sense")`.
  - **Ignored, with a reason:**

    | reason | when |
    |---|---|
    | `action_not_allowed` | the role is wrong: block, memory and watch need a `service` cert; withdraw needs `sign` |
    | `expiry` | `0 < expires_at - issued_at <= SENSE_LIFE` fails for block, memory or watch, or `<= RENEW_CEILING + SENSE_LIFE` fails for withdraw |
    | `issued_in_future` | `issued_at > now + CLOCK_SKEW` |
    | `renewal_ceiling` | `first_issued_at <= issued_at < first_issued_at + RENEW_CEILING` fails |
    | `issued_outside_cert` | `trust.has_cert_at(issuer, issued_at)` fails |
    | `after_stop` | `issued_at > core.stopped_at[issuer]` |
    | `over_cap` | more than `policy.auto_advisories_per_day` service advisories by that issuer in that UTC day |
    | `doubtful_issuer` | the issuer's machine is in `doubtful` |
    | `withdraw_scope` | a withdraw names any id that is not a service-issued sense block, memory or watch; the whole withdraw is ignored |

  - **Removed silently:** expired advisories, ids in `core.cancelled_ids`, and ids that a live withdraw names.
  - A live withdraw's `sha256` goes into `tolerated`.
  - Advisories by `own_kids` are folded but never received: a machine's own countermeasure is not news to it.
- `doubtful` is built by the observer from `attest.compare(gate)`: the machines with any problem.
- **The observer** recomputes `SenseEffective` after each feed pull (Decision 14).
  - For each running process or new code file whose digest is in `blocks`, it sets `told_block=True`, and `known` from the baseline.
  - **Memory cells:** a received `sense_memory` runs through `negative_select` against this machine's self sample, and is then stored as `Detector(origin="adopted", source_id=<id>, state="active")`.
    - While its source lives, it adds `told_points`.
    - When its source has lapsed, its state becomes `watch`, and it adds `hint_points` only.
    - When its source is cancelled or withdrawn, it is deleted.
  - `tolerated` digests go into the store's tolerance table with source `fleet`.
  - **Cross-machine confirmation:** a received block on a digest that an own alarm with own points ≥ `alert_at` also flagged confirms the own detectors that matched (`confirmed_by` returns `"fleet"`).

- [ ] **Step 1: Write the failing tests:**
  - `test_fold_ignores_with_reasons`, parametrized over every reason above;
  - `test_doubtful_issuer_ignored`;
  - `test_revoked_issuer_keeps_earlier_and_ignores_later`;
  - `test_root_cancel_by_id_and_owner_withdraw`;
  - `test_withdraw_by_service_key_or_naming_a_core_advisory_is_ignored`;
  - `test_receive_new_code_acts_on_sight`;
  - `test_receive_known_code_alerts`;
  - `test_adopted_memory_selection_then_watch_then_removed`;
  - `test_received_never_renews_or_republishes`;
  - `test_own_advisories_not_received`;
  - `test_fold_never_raises`: hypothesis over junk slots.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the task's tests and the full suite. Expected: PASS.
- [ ] **Step 5: Commit** `feat(gate): sense folds and receives the fleet's countermeasures`

### Task 17: Withdrawal, and the fleet end to end

**Files:** Modify `sense/fleet.py` (withdraw), `cli.py` (`gate sense undo`'s fleet half), `gate/README.md`. Test `tests/test_sense_e2e_fleet.py`.

**Interfaces — Produces:**
- `fleet.withdraw(gate, digest: str, key: PrivateKey) -> str | None`.
  - It collects the live automatic sense advisories, from any issuer, that name `digest` (blocks) or derive from its action (memory published with it).
  - It signs `sense_withdraw {"ids": [...], "sha256": digest}` with the sign key, in `sense/<sign-kid>/`, with `expires_at = issued_at + RENEW_CEILING + SENSE_LIFE`.
  - It returns the id, or `None` when nothing is live.
- `gate sense undo ID` without `--local`, after the local undo, gets the sign key with `gate.sign_key()` (cached; it prompts at most once per command) and calls `fleet.withdraw`.
  - A `KeyFileError` prints `the passphrase did not open the sign key: undone on this machine only` and exits 0 when the local undo succeeded.
  - The withdrawal is committed and pushed with the core's feed push path.

- [ ] **Step 1: Write the failing tests** with the `fleet` fixture (laptop, desktop):
  - `test_new_code_detected_on_laptop_is_paused_on_sight_on_desktop`;
  - `test_known_code_on_desktop_only_alerts`;
  - `test_owner_withdraws_with_passphrase_from_any_machine`: undo on the desktop; after a pull the laptop's block is gone and the digest is tolerated there, with no root used;
  - `test_stolen_service_key_cannot_withdraw_or_stop_known_code`: a forged withdraw signed by the laptop's service key is ignored, and a forged block on a known program gives an alert on the desktop;
  - `test_forged_blocks_lapse_in_24_hours`;
  - `test_a_false_alarm_does_not_bounce`: the desktop acts on sight but publishes nothing, and after 24 h without fresh behaviour nothing acts anywhere.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the task's tests and the full suite. Expected: PASS.
- [ ] **Step 5: README.** Add the fleet section: what spreads, the receiving rule, withdrawal with the passphrase, and what a stolen service key can and cannot do.
- [ ] **Step 6: Commit** `feat(gate): withdraw a sense countermeasure from the fleet with the passphrase`

---

## Part D — the launcher and installing

Branch `sense-d`, cut from `master` after Part C merges.

### Task 18: The launcher as a file broker

**Files:**
- Create: `sense/launcher/GateSenseLauncher.swift` (package data), and `BrokerAccess` in `sense/access.py`
- Test: `tests/test_sense_launcher.py` (macOS with a compiler; skipped elsewhere)

**Interfaces — Produces:**
- **Behaviour of the launcher.**
  1. It is started by launchd with no arguments.
  2. It creates two pipes, and spawns the observer with `posix_spawn`, with responsibility disclaimed. The disclaim call is `responsibility_spawnattrs_setdisclaim(&attr, 1)`, declared with `@_silgen_name`.
     - The command is `<python> -I -m tesseract_gate.cli sense run`.
     - The environment is reduced to `HOME`, `PATH=/usr/bin:/bin:/usr/sbin:/sbin`, `GATE_HOME`, `LANG=C.UTF-8` and `GATE_SENSE_BROKER=3,4`.
     - The pipes are mapped to fds 3 (requests) and 4 (responses).
  3. It serves requests until the child exits, then exits with the child's status. `SIGTERM` is forwarded to the child.
  4. The python path and `GATE_HOME` come from constants generated at build (Task 19). No code digest is embedded (Decision 11).
- **Protocol.** One JSON object per line, as UTF-8. A request is `{"id": n, "op": …}`; a response is `{"id": n, "ok": true, …}` or `{"id": n, "ok": false, "error": "<code>"}`.

  | op | request | response | notes |
  |---|---|---|---|
  | `scan` | `{"folder", "max_files", "max_depth"}` | `{"entries": [[rel, size, mtime_ns, inode, is_code]], "truncated"}` | the folder must be `~/Downloads`, `~/Desktop`, `~/Documents` or below them; no links, no mounts |
  | `measure` | `{"path"}` | `{"sha256", "size", "entropy", "magic", "signer", "team"}` | |
  | `take` | `{"path", "to"}` | `{"sha256", "size", "mode", "atime_ns", "mtime_ns"}` | `to` must be under `<GATE_HOME>/quarantine/.incoming/` |
  | `put_back` | `{"from", "to", "mode", "atime_ns", "mtime_ns"}` | `{}` | |

  - `measure`: SHA-256 from CryptoKit, streamed; entropy of the first 4096 bytes. The signer comes from `SecStaticCodeCreateWithPath`, `SecCodeCopySigningInformation` and an `anchor apple` requirement.
  - `take`:
    - **Code only.** The broker refuses anything that is not code, by its own check (`is_code` rules).
    - It reads with `O_NOFOLLOW` and refuses a file with `st_nlink > 1`.
    - It creates the copy with `O_EXCL|O_NOFOLLOW`, then unlinks the source only if it still names the same inode.
  - `put_back` creates the file exclusively and never through a link.
  - **Every op refuses:**
    - a path outside the protected folders;
    - a path with a link component below them;
    - anything that is not a regular file.
  - No op returns file content.
- **Test build.** With `-D BROKER_TEST` the binary also accepts `--serve-stdio`, serving the protocol on stdin and stdout without spawning. The installed binary is never built with it.
- `access.BrokerAccess(rfd: int, wfd: int)` implements `FileAccess` over the protocol, with a 10 s timeout per request. `access.for_environment()` returns it when `GATE_SENSE_BROKER` is set; requests outside the protected folders use `DirectAccess`.

- [ ] **Step 1: Write the failing tests.** Build with `-D BROKER_TEST` into `tmp_path`, using a fixture that finds `swiftc` under `xcode-select -p` and skips when there is none.

```python
def test_measure_matches_python(broker, tmp_path): ...       # sha256 and entropy equal DirectAccess.measure
def test_take_is_code_only_and_never_through_links(broker, tmp_path): ...
def test_refuses_outside_protected_folders(broker): ...       # ~/Library/Mail, /etc → ok False
def test_scan_matches_direct_access(broker, tmp_path): ...
def test_installed_build_has_no_test_mode(tmp_path): ...      # built without the flag: --serve-stdio exits 64
def test_child_does_not_inherit(tmp_path): ...                 # a child started by the launcher reads its own
                                                               # responsible pid via the ctypes call
                                                               # responsibility_get_pid_responsible_for_pid and
                                                               # gets its own pid
```

  The protected folders are made under a fake `HOME` in `tmp_path` for the tests.
- [ ] **Step 2: Run** on macOS. Expected: FAIL.
- [ ] **Step 3: Implement.** Keep the Swift file readable and under about 400 lines. Its top comment lists every op, and says that nothing else is ever done with the grant.
- [ ] **Step 4: Run** the task's tests and the full suite on macOS and Linux. Expected: PASS on both; Linux skips the launcher tests.
- [ ] **Step 5: Commit** `feat(gate): the macOS launcher holds Full Disk Access as a narrow file broker`

### Task 19: `gate sense install`, the grant check, and the resource budget

**Files:**
- Create: `sense/install.py`
- Modify: `cli.py`, `sense/observer.py`, `sense/summary.py`, `gate/README.md`, `.github/workflows/gate.yml` (only if the macOS job needs the compiler found explicitly)
- Test: `tests/test_sense_install.py`

**Interfaces — Produces:**
- `install.find_swiftc() -> Path | None` looks under `$(xcode-select -p)/usr/bin/swiftc`, then `…/Toolchains/XcodeDefault.xctoolchain/usr/bin/swiftc`. It never uses `/usr/bin/swiftc` or `xcrun`, which can open an install dialog.
- `install.build_launcher(home: Home, python: str) -> Path`.
  - It writes `Constants.swift` (python path, gate home) into a temporary folder.
  - It compiles with `swiftc -O` into `home.sense / "gate-sense-launcher"`, and signs ad hoc with `codesign -s - --force --identifier local.tesseract-gate.sense`.
  - It refuses with `install the Command Line Tools first: xcode-select --install` when there is no compiler.
- `install.launch_agent_plist(launcher: Path, home: Home) -> bytes`:
  - `Label` `local.tesseract-gate.sense`; `ProgramArguments` `[launcher]`;
  - `RunAtLoad` true; `KeepAlive` `{"SuccessfulExit": false}`;
  - `ProcessType` `Background`; `LowPriorityIO` true; `Nice` 10;
  - `StandardErrorPath` `home.sense / "launcher.err"`.

  It is written to `~/Library/LaunchAgents/local.tesseract-gate.sense.plist`, then loaded with `launchctl bootout` (ignoring a failure because it was not loaded) followed by `launchctl bootstrap gui/<uid> <plist>`.
- `install.systemd_unit(python: str) -> str` has `ExecStart=<python> -I -m tesseract_gate.cli sense run`, `Restart=on-failure`, `Nice=10`, `IOSchedulingClass=idle` and `WantedBy=default.target`. It is written to `~/.config/systemd/user/tesseract-gate-sense.service`, followed by `systemctl --user daemon-reload` and `systemctl --user enable --now tesseract-gate-sense.service`.
- `gate sense install`:
  - It runs at a terminal, on a healthy gate (`_open`).
  - On macOS it then prints the steps for the grant: System Settings → Privacy & Security → Full Disk Access → add `<launcher path>`.
  - A rebuild prints that the grant must be given again, because the launcher's code changed.
- **The grant check.** At start the observer writes store meta `grant`, which `gate sense status` shows:
  - `granted`: under the broker, a `scan` of `~/Downloads` succeeds;
  - `missing`: it is refused. This also alerts `sense_fda_missing` once a day, and sense goes on without those folders;
  - `inherited`: the Python process can itself list `~/Downloads` while running under the launcher (Decision 11's warning);
  - `n/a` on Linux.
- **Budget test.** `test_observer_stays_under_budget` runs `LiveSensors` for 20 s with `--once` ticks at the real intervals. It asserts CPU time over wall time below 0.05 on CI, while the 2% goal is checked locally, and the maximum RSS below 150 MB (`resource.getrusage`).

- [ ] **Step 1: Write the failing tests:**
  - `test_install_writes_the_agent_and_loads_it`: a fake `run` records the `launchctl` argv;
  - `test_install_never_uses_shims`;
  - `test_systemd_unit_text`;
  - `test_rebuild_says_to_grant_again`;
  - `test_grant_states_reported`: `granted`, `missing`, `inherited`, `n/a`, with fake access;
  - `test_observer_stays_under_budget`.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the task's tests and the full suite on macOS and Linux. Expected: PASS.
- [ ] **Step 5: README.** Add an "Installing `gate sense`" section:
  - the grant steps;
  - why the grant goes to the launcher, and what the launcher can do with it;
  - re-granting after a change to the launcher's source;
  - Linux.
- [ ] **Step 6: Commit** `feat(gate): gate sense install, the grant check and the resource budget`

---

## After the last task

- Run the whole-branch review for each part's branch before its PR, as the execution skill says.
- After Part D merges, the owner runs `gate sense install` on the Mac, once the gate is enrolled (a root, a root-signed release and the feed). That is outside this plan: it needs the owner's root devices.
