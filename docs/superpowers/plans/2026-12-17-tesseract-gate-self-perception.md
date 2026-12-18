# tesseract-gate self-perception (öz algı), stage 1 — organism-first: Implementation Plan

> **SUPERSEDED — do not execute this plan.** An independent review on 2026-12-18 found serious errors in this plan and in its design: tasks that cannot work as written against the real code, rules that an attacker or plain bad luck defeats, and tests that pass with the logic broken. The code written from Tasks 1–10 was discarded and never merged. This file stays as a record until a corrected design and plan replace it.

> ~~**For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task.~~ Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give tesseract-gate a distributed-organism self-perception: a substrate-free **body** (detection, decision, immune memory) that runs as a cell on any machine the owner enrols, with the host isolated behind two ports — **sense organs** (observations in) and **effectors** (actions out). A cell learns its machine's normal for 14 days, then notices departures with an innate and an adaptive layer, acts on code by itself (isolate, halt, disable), and shares short-lived signed countermeasures that a majority of cells can promote to durable consensus memory.

**Architecture:**
- **The body** is pure Python over substrate-neutral values: the model, the shipped rules, the local store, the innate layer, the adaptive detectors, the pure decision, and the population immune response (publish / fold / receive / consensus / withdraw). It knows nothing of any operating system.
- **The ports** (`sense/ports.py`) carry a closed, substrate-neutral vocabulary. An **organ** turns a substrate's reality into `Observation`s of that vocabulary; an **effector** carries out neutral verbs. All host knowledge lives organ- and effector-side.
- **Organs and effectors** ship for macOS and Linux in stage 1; a Windows, server or container cell is a later adapter, not a rewrite.
- **The fleet** is the body's population immune response: sense advisories in their own signed feed tree, with consensus promotion as the durable memory tier.
- **The macOS launcher** is a small Swift file broker that holds Full Disk Access and never passes the grant to Python.

**Tech Stack:** Python ≥ 3.11, standard library only (sqlite3, ctypes, plistlib, subprocess, signal, fcntl, resource); the gate's existing modules (schema, crypto, trust, advisory, feed, quarantine, log, alerts, attest); pytest and hypothesis; Swift with Security.framework and CryptoKit for the launcher, built with the Command Line Tools.

**Spec:** `docs/superpowers/specs/2026-12-17-tesseract-gate-self-perception-design.md` (organism-first, approved 2026-12-17).

## Global Constraints

**Platform and dependencies**
- Python `>=3.11`. Runtime dependencies stay exactly `cryptography` and `argon2-cffi` (`release.REQUIRES`); sense uses the standard library only.
- macOS and Linux organs/effectors ship in stage 1. On any other platform every `gate sense` command exits 2 with `gate sense runs on macOS and Linux only`. The body itself is substrate-free and must import and run on any platform (tested by importing it under a faked `sys.platform`).

**The port boundary (spec 6.2)**
- The body scores only the closed class vocabulary (`model`'s `FOLDER_KINDS`, `SIGNER_CLASSES`, `LINEAGES`, `PORT_CLASSES`, age bands), plus opaque digests and handles. The body never parses or interprets a raw path, name or address for a decision. A path crosses the port only as a display hint (alerts) and as part of the cell's own local baseline identity.
- An effector verb a substrate cannot perform returns "unsupported → alert only", never a silent failure.

**What sense may act on (spec G4, §4)**
- Effectors bind code only: programs, scripts, app bundles, startup targets. A document is never isolated, halted or disabled.
- `halt` means pause (`SIGSTOP`); `resume` is `SIGCONT`; `terminate` (`SIGKILL`) is used only when a halted execution is resumed by something other than the owner's undo.

**Lifetimes, limits and consensus (spec §4, §6.6, §6.8)**

| constant | value | meaning |
|---|---|---|
| `SENSE_LIFE` | `86_400` | 24 h, a single countermeasure's life |
| `RENEW_CEILING` | `259_200` | 72 h; a lone cell renews its own block only this long before owner-confirm is needed |
| `CONSENSUS_LIFE` | `2_592_000` | 30 days, a consensus block's life |
| `LEARNING_DAYS` | `14` | active days |
| `CALM_WINDOW_DAYS` / `CALM_MAX` | `7` / `1` | end of learning |
| `BRAKE_UNDOS` / `BRAKE_DAYS` | `3` / `7` | self-brake |
| `KNOWN_DAYS` | `3` | days-seen for "known code" |
| `KEEP_OBSERVATIONS_DAYS` | `21` | |

- **Consensus:** a digest is under a consensus block when more than half of the live non-doubtful cells — and at least two — have each published an **own-fresh** `sense_block` for it within `CONSENSUS_LIFE`. It is emergent (a fold rule, no new signed action). An on-sight action from a received block never counts (§6.8).
- Fleet budget: `policy.auto_advisories_per_day` (20) automatic sense advisories per issuer per UTC day, counted separately from the core's E1 budget.
- Local caps per UTC day: `LOCAL_CAPS = {"halt": 10, "isolate": 10, "disable": 5}`.

**Never acted on (spec §6.7)**
- the gate's processes, its home and its launcher; the owner's accepted signed code; the operating system's own processes; the owner's shell, terminal, editor and AI-agent sessions (the name lists in `rules.json` plus config `sense_never_stop`); `gate sense allow` digests; undone digests.

**Logging and privacy**
- Decisions log through the core log with `boundary="sense"`, at most one entry per entity, verdict and UTC day. Observations stay in the store and are never logged.
- Feed `sense` objects carry digests, rule-fact names, detector parameters and counts only — never a name, path or address.
- Alerts put a human description only in the summary field `name`, which `alerts._issue` withholds under `redact_names`; the alert key is always a hex digest.
- Observations, baselines and tuned weights never leave the machine; public CI uses synthetic streams only.

**Safety**
- **No administrator prompt.** No `.py` file under `sense/` names, as a command, any of `sudo`, `sfltool`, `authopen`, `osascript`, `security`, `tccutil`, `dscl`, `xcrun`, nor runs `systemctl` without `--user`. Task 12 scans the source for this.
- **Never-raise** (hypothesis, as the core checks its parsers): every organ parser, `innate.score`, `detectors.matches`, `decide.sense_decide`, `fleet.fold`.

**Conventions**
- Commit messages and the PR carry no attribution lines of any kind.
- Tests are flat in `gate/tests/` as `test_sense_*.py`; synthetic streams in `gate/tests/sense_streams.py`. Run from `gate/` with `.venv/bin/python -m pytest -q`; the full suite stays green at the end of every task.

## Decisions this plan makes

Rulings where the spec is silent or leaves the choice open, with the cost if wrong.

1. **Classification is organ-side (spec 6.2).** An organ emits only the closed vocabulary; the body never reads a raw path for a score. `model.folder_kind`, `port_class`, the signer class and the lineage are computed from organ-provided facts, and a path rides along only as a display/identity hint. Cost if wrong: the body re-couples to the OS and cross-organ determinism becomes untestable.
2. **The code layout keeps Task 1's shape.** The body is flat under `sense/`; the afferent organs are `sense/sensors/` (the sense organs); the effectors are `sense/actions.py`; the port Protocols and vocabulary are `sense/ports.py`. "Organ" and "effector" are the design's words for these. Cost if wrong: a rename, cheap.
3. **Sense advisories live in their own feed tree** `sense/<service-kid>/<seq:08d>.json`, a new signed type `sense`, verified as an independent chain. A gate without sense never reads `sense/`. No new key; the service key signs them. Cost if wrong: a second chain format.
4. **One SQLite store** at `~/.tesseract-gate/sense/sense.db` (0600 in a 0700 folder), holding observations (21 days), baselines, actions, obligations, tolerance, detectors, days and consensus bookkeeping. (Task 1 built the base; later tasks add tables.)
5. **Polling intervals:** processes 2 s, network 10 s, startup 30 s, watched folders 60 s, the gate and feed 300 s, sign-ins 600 s. A sub-2-s execution is missed; stage 2 closes that.
6. **Program identity is the SHA-256 of the executable**, the digest the core blocks. For an interpreter process, the script in its arguments is the entity when it is a readable regular file.
7. **Known code** is a digest seen during learning, or on ≥ 3 different days without an alarm, or tolerated.
8. **Learning counts active days** (UTC days the observer ran), not calendar days.
9. **A doubtful cell is judged by the receiver** from the issuer's signed manifest, reusing `attest.compare`'s judgment (dev mode; `code_digest` ≠ the root-signed release; revoked release); no manifest / stale manifest ⇒ doubtful. No manifest schema change (older gates reject unknown fields). Cost if wrong: a receiver trusts a sick cell, or the core schema needs a change older gates break on.
10. **The running-execution handle** is `(pid, start, path)` on a host. The cell persists each live halt/isolation as an obligation in the store keyed by the action ID, reconciles on restart, resumes all on uninstall, and — a halt resumed by anything but the owner's undo — terminates and isolates. Cost if wrong: a paused program is stranded, or an external resume goes unnoticed.
11. **`isolate` uses a new `sense` quarantine holder class** so `quarantine.holders`/`release`/undo have a holder to key on for a resident file the cell quarantined.
12. **A user-level cell attributes a mass rewrite** to exactly one non-protected process holding files open under the folder (from `lsof`); otherwise it alerts only. Stage 2 closes multi-writer ransomware.
13. **A running program is halted; a program file not running is isolated** — never both, except a halt resumed by another ⇒ terminate + isolate.
14. **The launcher is a file broker; Python never holds the grant** (owner's choice "Dar aracı", spec 6.9).
15. **Undo asks for the passphrase.** `gate sense undo ID` always undoes locally and, without `--local`, withdraws from the fleet with the sign key (cached, one prompt). A wrong passphrase leaves the local undo done and says so.
16. **The observer pulls the feed every 300 s** via `feed.pull_and_apply(home, config)`, factored out of `cmd_feed`.
17. **Consensus policy (spec 6.8, owner's choice):** more than half of the live non-doubtful cells, floor two, each by an own-fresh `sense_block` within `CONSENSUS_LIFE`; emergent; an on-sight action never counts.

## Review Focus

1. **PID reuse.** A halted process ends and its PID is reused before undo or enforcement.
   - Expected: every signal and every obligation re-check first compares the live start time and path, and touches nothing on a mismatch.
   - Test: Task 9 `test_signals_refused_for_a_reused_pid`; Task 10 `test_reused_pid_closes_the_obligation`.
2. **Scripts under interpreters.** In `python3 ~/Downloads/x.py`, the interpreter is known and signed; the script is the threat.
   - Expected: the script is the entity; the interpreter process is what is halted.
   - Test: Task 3 `test_script_entity`; Task 12 `test_planted_after_learning[interpreter_script_connects_out]`.
3. **A huge or odd watched folder** (100 000 files, a mount, a link loop, a vanishing file).
   - Expected: within the time and file limits, never following a link, never crossing a mount, never raising.
   - Test: Task 5.
4. **Two observers, or a broken store.**
   - Expected: a second `gate sense run` exits 20; a store that will not open is moved aside and a fresh one starts in learning mode, with an alert.
   - Test: Task 10.
5. **Sleep and clock jumps.**
   - Expected: learning does not end early; a backward jump neither expires, renews nor issues anything.
   - Test: Task 10 `test_sleep_counts_one_active_day`, `test_clock_back_counts_nothing`; Task 16 `test_issued_at_never_goes_back`.
6. **Consensus independence and the echo loop.**
   - Expected: a single key's many blocks never promote; an on-sight action from a received block never counts; a doubtful cell's confirmation never counts.
   - Test: Task 18 `test_one_key_never_promotes`, `test_on_sight_action_never_counts`, `test_doubtful_confirmation_ignored`.

---

## File map

New package `gate/src/tesseract_gate/sense/`:

| file | side | responsibility |
|---|---|---|
| `__init__.py` | body | constants, `supported()` |
| `model.py` | body | observation dataclasses, entity keys, the closed class functions (`folder_kind`, `port_class`) |
| `ports.py` | ports | `SenseOrgan` and `Effector` Protocols; the class vocabulary; the determinism contract |
| `rules.json`, `rules.py` | body | shipped scoring rules and name lists |
| `store.py` | body | the SQLite store |
| `sensors/processes.py`, `network.py`, `startup.py`, `files.py`, `signins.py`, `selfwatch.py` | organs | one afferent organ each (a pure parser + a collector) |
| `access.py` | organs | file operations on watched folders: `DirectAccess` (A), `BrokerAccess` (D) |
| `innate.py` | body | baselines, lineage, facts, the innate score |
| `detectors.py` | body | feature vectors, detectors, negative and clonal selection |
| `neverstop.py` | body | what is never acted on |
| `decide.py` | body | `sense_decide`, pure |
| `actions.py` | effectors | pause/resume/terminate, isolate, disable/restore |
| `fleet.py` | body | publish, fold, receive, consensus, withdraw |
| `observer.py` | cell | the loop behind `gate sense run` |
| `summary.py` | body | text for status, list and the report's Sense section |
| `install.py` | D | LaunchAgent / systemd unit; building the launcher |
| `launcher/GateSenseLauncher.swift` | D | the macOS launcher and broker (package data) |

Modified: `schema.py` (type `sense`, `SENSE_ACTIONS`), `advisory.py` (`verify_chains(type_name=)`, `Effective.cancelled_ids`, `Effective.stopped_at`), `feedfiles.py` (sense tree), `feed.py` (sense chain memory, `pull_and_apply`), `gate.py` (sense objects in `extra`; `Gate.sign_key` caches), `home.py` (`Home.sense`, `_DIRS`, config keys — done in Task 1), `quarantine.py` (`hold(..., take=)`, the `sense` holder), `report.py` (Sense section), `cli.py` (`gate sense …`), `gate/README.md`.

---

## Part A — the cell on one machine

Branch `sense-a`. It already carries **Task 1** (commit `c2a186c`, done but not yet task-reviewed); rebase it onto the approved `sense-design` tip before continuing, review Task 1 against its brief first, then Tasks 2–12. Part A delivers a cell that learns, decides and acts locally on macOS and Linux, with every owner control; it publishes nothing.

### Task 1: Package, model, rules, store and config — DONE (`c2a186c`), review then continue

**Files:** `sense/__init__.py`, `sense/model.py`, `sense/rules.json`, `sense/rules.py`, `sense/store.py`, `sense/sensors/__init__.py`; `home.py` (`Home.sense`, `_DIRS`, config keys `sense_watch` ≤ 32 absolute folders and `sense_never_stop` ≤ 64 names). Test: `tests/test_sense_store.py`.

**Interfaces — Produces:**
- the constants in Global Constraints; `sense.supported()`.
- `model`: `Observation(ts, sensor, kind, entity, facts: frozenset[str], data: Mapping)`, `KINDS = ("process_start","connection","startup_item","file_change","mass_change","signin","gate")`; `ProcessInfo`, `Program(digest, path, signer, team)` with `SIGNER_CLASSES = ("apple","team","adhoc","unsigned","owner","unknown")`; `Connection`, `StartupItem`, `FileChange`, `SignIn`; `folder_kind(path, home_dir, gate_home) -> FOLDER_KINDS`, `port_class(port) -> PORT_CLASSES`; the entity-key builders and `action_id`.
- `rules.Rules` with `load()` and `parse(bytes)` (raises only `ValueError`); the shipped `rules.json`.
- `store.Store.open(path)`, `meta_get`/`meta_set`, and the base tables.

This task is implemented. Its review (per subagent-driven-development) is the first step of this run. Known note (ruling R7): Task 7 asserts the shipped weights, not `== 105`.

- [ ] **Step 1: Rebase `sense-a` onto the approved `sense-design` tip** (design + this plan). Keep `c2a186c`.
- [ ] **Step 2: Review `c2a186c`** against this brief and Global Constraints (spec compliance + quality). Fix any Critical/Important finding RED→GREEN.
- [ ] **Step 3: Full suite green.** Run `.venv/bin/python -m pytest -q`.

### Task 2: The ports — organ and effector contracts, the class vocabulary

**Files:** Create `sense/ports.py`. Test `tests/test_sense_ports.py`.

**Interfaces:**
- **Consumes:** `model` (Task 1).
- **Produces:**
  - `CLASSES: Mapping[str, tuple[str, ...]]` — the authoritative closed domains: `folder` = `FOLDER_KINDS`, `signer` = `SIGNER_CLASSES`, `lineage` = `LINEAGES` (defined here: `("agent","package_manager","build_tool","shell","launchd","app","other")`), `port` = `PORT_CLASSES`, `dest` = `("none","known","new")`, `age` = `("new","day","week","old")`, `hour` = `("night","morning","afternoon","evening")`, `startup` = `("no","yes")`.
  - `SenseOrgan` (Protocol): `name: str`; `supported() -> bool`; `collect(now: int) -> list[Observation]`. Every `Observation` an organ emits carries only closed-vocabulary facts and `data` values that are digests, class strings, counts, or a path/name used solely as a display hint.
  - `Effector` (Protocol): `supports(verb: str) -> bool`; `isolate(code_object)`, `halt(handle)`, `resume(handle)`, `terminate(handle)`, `disable(entry)` — each returning a result or raising `Unsupported`.
  - `Unsupported` (exception) and `ALERT_ONLY` sentinel.
  - `assert_neutral(obs: Observation) -> None` raises `ValueError` if an observation's facts fall outside the vocabulary (used in tests and as a body-side guard).
  - `Measure(sha256, size, entropy, magic ∈ {"macho","elf","script","other"}, signer, team)` — the neutral result of measuring a code object, shared by the execution organ (Task 3) and file access (Task 5).

- [ ] **Step 1: Write the failing tests:** `test_classes_are_closed_and_match_model` (every `folder` class equals a `folder_kind` output, etc.); `test_assert_neutral_rejects_an_unknown_fact`; `test_assert_neutral_accepts_a_real_observation`; `test_protocols_are_runtime_checkable`.
- [ ] **Step 2: Run** `pytest tests/test_sense_ports.py -q`. Expected: FAIL (module missing).
- [ ] **Step 3: Implement** `sense/ports.py` with `typing.Protocol` (`@runtime_checkable`).
- [ ] **Step 4: Run** the task's tests and the full suite. Expected: PASS.
- [ ] **Step 5: Commit** `feat(gate): the sense port vocabulary and organ/effector contracts`

### Task 3: The execution organ

**Files:** Create `sense/sensors/processes.py`. Test `tests/test_sense_processes.py`.

**Interfaces — Produces:**
- `snapshot() -> list[ProcessInfo]`, never raising; macOS libproc via ctypes (`proc_listallpids`, `proc_pidpath`, `proc_pidinfo(PROC_PIDTBSDINFO)`, `KERN_PROCARGS2` for argv where readable); Linux `/proc/<pid>/{stat,exe,cmdline,status}`.
- `parse_proc_stat(text, btime, hz) -> tuple[int,int] | None` → `(ppid, start_epoch)`, reading the command to the *last* `)`.
- `parse_codesign(text) -> tuple[str, str|None]` → the signer class and team, from `codesign -dv --verbose=2` stderr.
- `script_entity(proc, interpreters: frozenset[str]) -> str|None` → the script path when the process is an interpreter and the first non-option argument is a readable regular file; `-c`/`-e`/`-m` give `None`.
- `ProgramCache(measure: Callable[[Path], ports.Measure|None])`, `program(path) -> Program`, memoised by `(path, st_ino, st_size, st_mtime_ns)`.

- [ ] **Step 1: Write the failing tests:** `test_parse_codesign` (apple / team+TeamIdentifier / adhoc / unsigned / garbage); `test_parse_proc_stat_with_parens_in_name`; `test_script_entity` (script; `-c`; `-m`; non-interpreter → None); `test_snapshot_sees_this_process` (pid/ppid/uid/start); `test_program_cache_measures_once_per_change`; `test_parsers_never_raise` (hypothesis).
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.** Call `/usr/bin/codesign` as an argv list with a 5 s timeout, never via a shell (it is a real tool, not a developer-tool shim).
- [ ] **Step 4: Run** the task's tests and the full suite. Expected: PASS.
- [ ] **Step 5: Commit** `feat(gate): sense execution organ`

### Task 4: Network, startup and sign-in organs

**Files:** Create `sense/sensors/network.py`, `startup.py`, `signins.py`. Test `tests/test_sense_organs.py`.

**Interfaces — Produces:**
- `network.parse_lsof(text) -> list[Connection]` (TCP ESTABLISHED, UDP with a remote; IPv6 bracketed); `network.parse_proc_net(text, inode_pids) -> list[Connection]`; `network.snapshot()`.
- `startup.read_launch_agents(folder, scope)`, `read_systemd_user(folder)`, `read_autostart(folder)`, `login_items_digest() -> str|None` (macOS, the newest readable BTM file's digest, never parsed, never a password-prompting command), `snapshot(home_dir)`.
- `signins.parse_last(text)`, `parse_log_ndjson(text)` (sshd `Accepted …`), `snapshot(now)` (`last -n 50`; on macOS a 10 s `log show` for sshd `Accepted`).

- [ ] **Step 1: Write the failing tests** with fixture texts: IPv4/IPv6/UDP/LISTEN-dropped/garbage for lsof and `/proc/net`; a `ProgramArguments` plist, a `Program` plist, a broken plist skipped; a systemd unit and a `.desktop`; `last` remote+local; one `Accepted publickey` ndjson line; hypothesis never-raise for each parser and for `read_launch_agents` over random bytes.
- [ ] **Step 2–4:** fail, implement, pass (task tests + full suite).
- [ ] **Step 5: Commit** `feat(gate): sense network, startup and sign-in organs`

### Task 5: File access and the watched-folder organ

**Files:** Create `sense/access.py`, `sense/sensors/files.py`. Test `tests/test_sense_files.py`.

**Interfaces — Produces:**
- `access.ScanResult(entries: Mapping[str, tuple[int,int,int,bool]], truncated: bool)`; `access.TakeResult(sha256, size, mode, times)`; the measurement value is `ports.Measure` (Task 2).
- `access.FileAccess` (Protocol): `scan(folder, max_files, max_depth) -> ScanResult`; `measure(path) -> Measure|None`; `take(path, to) -> TakeResult|None`; `put_back(src, to, mode, times) -> bool`.
- `access.DirectAccess()` — Python; `measure` streams SHA-256 and takes the first-4096-byte entropy and (macOS) the `parse_codesign` signer else `"unsigned"`; `take`/`put_back` reuse the core take and `newfile` (O_NOFOLLOW, exclusive create, hard-link refused).
- `access.for_environment() -> FileAccess` — `DirectAccess` now; `BrokerAccess` when `GATE_SENSE_BROKER` is set (Task 20).
- `files.LIMITS = {"max_files": 50_000, "max_depth": 8, "max_seconds": 2.0}`; `entropy(bytes) -> float`; `is_code(name, mode, head) -> bool`; `Scanner(access, folders).scan(prev) -> tuple[dict, list[FileChange], bool]` (never follows a link, never crosses a mount via `st_dev`, stops at the limits); `mass_change(changes) -> bool` (≥ 50 non-new changes, ≥ 80 % entropy > 7.5); `default_folders(home_dir, extra)`.

- [ ] **Step 1: Write the failing tests:** `test_scan_reports_new_and_changed`; `test_scan_never_follows_links_or_loops`; `test_scan_never_crosses_a_mount`; `test_scan_stops_at_limits`; `test_vanishing_file_is_skipped`; `test_entropy_bounds`; `test_mass_change`; `test_is_code` (exec bit / `%PDF` no / macho / elf / `#!` / `.pkg`); `test_direct_take_refuses_links_and_hard_links`.
- [ ] **Step 2–4:** fail, implement (`os.scandir(follow_symlinks=False)`, mount via the root's `st_dev`, `time.monotonic()` budget), pass.
- [ ] **Step 5: Commit** `feat(gate): sense file access and watched-folder organ`

### Task 6: The gate-and-fleet organ

**Files:** Create `sense/sensors/selfwatch.py`. Test `tests/test_sense_selfwatch.py`.

**Interfaces — Produces:**
- `watched(home) -> list[Path]`: `config.toml`, every file under `keys/`, `trust/root.json`, `trust/certs/*`, and `release.installed_files()`.
- `snapshot(home) -> dict[str,str]`; `changes(prev, now_map, explained, ts) -> list[Observation]` (`gate_changed`; a change is explained when a log entry since the last snapshot has an event in `EXPLAINS = ("enroll","reroot","root_rotated","update")`, or a new/changed file under `trust/certs/` that parses and chains to the pinned root — renewals are not logged, ruling R6).
- `health(gate) -> list[Observation]`: `log_gap` (`crash_gap` or failed `verify`), `gate_unhealthy`, `fleet_mismatch` (`attest.compare`), `feed_anomaly` (a `rollback`/`fork`/`feed_error` alert queued since the last check).

- [ ] **Step 1: Write the failing tests** (`gate_home`): `test_change_without_log_entry_is_noticed`; `test_change_explained_by_update_is_quiet`; `test_cert_renewal_is_quiet`; `test_log_gap_noticed`; `test_unhealthy_noticed`.
- [ ] **Step 2–4:** fail, implement, pass.
- [ ] **Step 5: Commit** `feat(gate): sense watches the gate itself and its fleet`

### Task 7: Innate layer

**Files:** Create `sense/innate.py`. Test `tests/test_sense_innate.py`.

**Interfaces — Produces:**
- `lineage(proc, table, rules) -> LINEAGES` (nearest classified ancestor, up to 32; order agent, package_manager, build_tool, shell; pid 1 → launchd; under `/Applications/` → app; else other).
- `Baseline(store)`: `see(key, ts, learning) -> bool`; `known(key) -> bool` (learned, or `days_seen >= KNOWN_DAYS` and not alarmed, or a tolerated `prog:` digest); `mark_alarmed(key)`.
- `Context(baseline, rules, home_dir, gate_home, now, learning)`.
- `facts_for(obs, ctx) -> frozenset[str]` (the fact table: `new_program`, `from_downloads`/`from_temp`, `unsigned`/`adhoc`, `new_signer` (team only), `new_parent_child`, `new_destination`/`new_destination_signed`, `adds_startup_item`, `new_startup_item`/`startup_target_temp`/`startup_target_unsigned`; sensor-borne facts pass through).
- `Score(points: int, facts: tuple[str, ...])`; `score(facts, lineage, rules) -> Score` (sum of weights; a novelty fact × `lineage_discount.get(lineage, 1.0)`, floored; an unweighted fact counts 0).

- [ ] **Step 1: Write the failing tests:** `test_lineage_nearest_classified_ancestor`; `test_unsigned_download_connecting_out_reaches_act` → `points == 100` **and** `>= R.act_at` (ruling R7); `test_new_launchagent_into_temp_reaches_act`; `test_package_manager_novelty_is_quiet_and_its_new_destination_is_noticed`; `test_new_team_signed_app_is_quiet`; `test_known_after_three_days_or_learning`; `test_facts_for_a_script_use_the_script`; `test_score_never_raises` (hypothesis).
- [ ] **Step 2–4:** fail, implement, pass.
- [ ] **Step 5: Commit** `feat(gate): sense innate layer`

### Task 8: Never-act list and the decision

**Files:** Create `sense/neverstop.py`, `sense/decide.py`. Test `tests/test_sense_decide.py`.

**Interfaces — Produces:**
- `neverstop.Protection(home, rules, extra_names, allowed, tolerated, gate_pids, owner_signed)`; `reason(path, digest, proc, program) -> str|None` checked in order: `gate`, `system`, `owner_signed`, `shell`/`terminal`/`editor`/`agent`, `allowed`, `undone`. For a script run under an interpreter, the caller passes the script's path and digest with the interpreter's `proc`, so a script under `/usr/bin/python3` is not `system`.
- `decide.Inputs` (frozen): `observation`, `score`, `told_points=0`, `hint_points=0`, `told_block=False`, `known`, `protected`, `actionable ∈ {"halt","isolate","disable",None}`, `healthy`, `mode ∈ {"learning","acting"}`, `paused`, `braked`, `caps_left`, `rules`.
- `decide.SenseDecision(verdict ∈ {"nothing","observe","alert","act"}, action, reasons, facts, points, own, would_act, publish)`.
- `decide.sense_decide(inp) -> SenseDecision`, pure, any internal error → `("alert", None, ("internal_error",), …)`. Logic as the spec: receiving rule (told_block → act on new code, alert on known unless own ≥ alert_at); learning → observe; held-back (unhealthy/paused/braked/protected) → alert; act when `score.points + told_points >= act_at` and `actionable` and (if the crossing needed told points) `not known`, caps permitting; `publish = verdict=="act" and score.points >= act_at and mode=="acting"`.

- [ ] **Step 1: Write the failing tests:** `test_learning_only_observes`; `test_acts_above_act_at`; `test_alerts_between_thresholds`; `test_never_acts_when_held_back` (unhealthy/paused/braked/protected); `test_cap_reached`; `test_received_block_on_new_code_acts_on_sight`; `test_received_block_on_known_code_only_alerts`; `test_received_block_on_known_code_acts_with_own_evidence`; `test_told_points_act_only_on_new_code_and_never_publish`; `test_hints_never_act`; `test_nothing_actionable_never_acts`; `test_protection_reasons`; `test_sense_decide_never_raises` (hypothesis).
- [ ] **Step 2–4:** fail, implement, pass.
- [ ] **Step 5: Commit** `feat(gate): sense never-act list and the pure decision`

### Task 9: Effectors

**Files:** Create `sense/actions.py`. Modify `quarantine.py` (`hold(..., take=)` and the `sense` holder class). Test `tests/test_sense_actions.py`.

**Interfaces — Produces:**
- `ProcRef(pid, start, path)`; `same_process(ref) -> bool` (live start+path for that one pid).
- `halt(ref)`/`resume(ref)`/`terminate(ref)` → `SIGSTOP`/`SIGCONT`/`SIGKILL`, each first checking `same_process` and doing nothing on a mismatch or `ProcessLookupError`; `is_paused(ref) -> bool|None` (macOS `pbi_status == SSTOP`; Linux state `T`).
- `isolate(gate, path, reasons, access) -> Held` via `quarantine.hold(gate.home, path, Decision("quarantine", reasons), gate.now, "sense", take=access.take)`. `quarantine.hold` gains `take: Callable[[Path,Path], TakeResult|None]|None = None` (None = the core's take). A sense-isolated resident file is held under a new `"sense"` holder, which `quarantine.holders` reports and `release` honours.
- `disable_startup(gate, item) -> dict|None` (only `scope=="user"`; macOS `launchctl bootout gui/<uid> <path>`, Linux `systemctl --user disable --now <unit>`, autostart = file only; then `hold`); `restore_startup(gate, info) -> bool`.
- `run(argv, timeout=10) -> int` asserts `argv[0] in ("launchctl","systemctl")` and, for systemd, `argv[1]=="--user"`.
- `Enforcer` (Protocol) `may(obs) -> str|None`, `act(decision, target) -> bool`; `UserLevelEnforcer` (`may` → None; `act` via the above). The observer acts only through an `Enforcer` (the stage-2 seam).

- [ ] **Step 1: Write the failing tests:** `test_pause_and_resume_a_real_child`; `test_signals_refused_for_a_reused_pid`; `test_isolate_holds_with_boundary_sense_and_a_sense_holder`; `test_release_of_a_sense_isolated_file`; `test_disable_and_restore_a_user_launch_agent`; `test_system_and_login_items_never_touched`; `test_only_user_level_commands`; `test_user_level_enforcer_cannot_ask_in_advance`.
- [ ] **Step 2–4:** fail, implement, pass. The existing quarantine tests must not change.
- [ ] **Step 5: Commit** `feat(gate): sense effectors and the sense quarantine holder`

### Task 10: The observer loop

**Files:** Create `sense/observer.py`. Modify `gate.py` (`Gate.sign_key` caches the key for the object's life). Test `tests/test_sense_observer.py`, `tests/sense_streams.py`.

**Interfaces — Produces:**
- `Sensors` (Protocol) wrapping the organs; `LiveSensors(home, config, access)`; `sense_streams.StreamSensors(script)` replaying scripted events by timestamp.
- `Observer(home, sensors, rules, clock)`: `tick() -> list[SenseDecision]` (each organ run at its due interval), `run(stop) -> int`.
- Per observation: store it; compute facts/lineage/`known`/protection/`actionable` (a live process → `halt`; a code file not running → `isolate`; a user-scope startup item → `disable`; a mass change → `halt` only if exactly one non-protected pid holds files under the folder, ruling 12; else `None`); call `sense_decide`; handle the verdict (log `sense_observe`/`sense_alert`/`sense_action`, `boundary="sense"`; perform through the `Enforcer`; persist an obligation for a halt/isolate; `mark_alarmed`).
- One instance: `fcntl.flock(home.sense/"run.lock", LOCK_EX|LOCK_NB)` else print `another gate sense run is running` and exit 20.
- Mode: first tick of a UTC day marks it active; after 14 active days, if `would_act` over the last 7 active days ≤ 1 → `acting` (log/alert `sense_mode`), else keep learning with a note.
- Clock jumps: `now` < last tick ⇒ nothing time-based, `sense_clock` logged once; a forward jump counts one active day.
- Broken store: `sqlite3.DatabaseError` on open ⇒ rename `sense.db.broken-<ts>`, fresh store in learning, alert `sense_store_reset`.
- Obligations (ruling 10): each tick reconciles halts/isolations — `is_paused False` and no undo ⇒ `terminate` + `isolate`, state `ended`, log/alert `sense_resumed_by_other`; a reused pid ⇒ state `gone`; on uninstall, resume all.
- Budget: average own CPU (`time.process_time`) over 10 min; above 2 % of a core, double intervals up to 4×, log `sense_budget` once; delete observations older than 21 days daily.
- Unhealthy gate: the same loop with `healthy=False` (observe and alert only). No service key: exit 23 `enrol the gate first (gate enroll)`.

- [ ] **Step 1: Write the failing tests:** `test_learns_for_14_active_days_then_acts`; `test_not_calm_keeps_learning`; `test_second_observer_exits`; `test_broken_store_relearns`; `test_sleep_counts_one_active_day`; `test_clock_back_counts_nothing`; `test_reused_pid_closes_the_obligation`; `test_resumed_by_another_is_ended_and_quarantined`; `test_unhealthy_gate_observes_and_alerts_only`; `test_one_log_entry_per_entity_verdict_and_day`.
- [ ] **Step 2–4:** fail, implement, pass.
- [ ] **Step 5: Commit** `feat(gate): the sense observer on one machine`

### Task 11: Owner commands and the report

**Files:** Modify `cli.py`, `report.py`. Create `sense/summary.py`. Test `tests/test_sense_cli.py`.

**Interfaces — Produces:**
- `gate sense run [--once]`; `status`; `list`; `pause`/`resume`; `undo ID [--local]` (local undo always; the fleet half is Task 19); `allow PATH|DIGEST`; `start`. `pause`, `resume`, `undo`, `allow`, `start` need a terminal (`OwnerNeeded`, exit 22).
- `status` prints the mode and learning day N/14 with the note; pause/brake; today's actions vs caps; the local evaluation (would-act per week while learning, undos per week since acting, vs the one-a-week bar); `grant:` (`n/a` until Task 21); the store size.
- `undo`: halt → `resume`; isolate → `quarantine.release`; disable → `restore_startup`; then tolerate the digest (source `undo`) and add to the day's undos; three in 7 days ⇒ `brake_until`, log/alert `sense_brake`.
- `summary.report_lines(gate, store, day)` → a `## Sense` section (mode or learning note; would-act today; actions with kind/ID/state and the name or digest under `redact_names`; paused programs; alert count; budget note).
- Names shown through `prompts.visible`.

- [ ] **Step 1: Write the failing tests:** `test_owner_commands_need_a_terminal`; `test_undo_resumes_and_teaches` (a later decision on the digest is `never_stop:undone`); `test_undo_quarantine_releases_with_passphrase`; `test_three_undos_in_a_week_brake`; `test_status_and_list_escape_names`; `test_report_sense_section_respects_redact_names`; `test_other_platforms_refused`.
- [ ] **Step 2–4:** fail, implement, pass.
- [ ] **Step 5: Commit** `feat(gate): gate sense commands and the report section`

### Task 12: Part A end to end, privacy, and the README

**Files:** Create `tests/test_sense_e2e_local.py`; extend `tests/sense_streams.py`; modify `gate/README.md`.

**Interfaces — Produces:** `normal_stream(days, seed)` (40 known programs, ~20 new cache executables a day under package-manager lineage, a weekly team-signed app, an agent running new scripts) and `planted(name, day)` for each case below.

- [ ] **Step 1: Write the failing tests:** `test_false_actions_on_normal_streams_at_most_one_a_week` (14 learning + 28 acting days, 3 seeds); `test_planted_after_learning` over `unsigned_download_connects_out → act/halt`, `launchagent_into_temp → act/disable`, `mass_rewrite_one_writer → act/halt`, `mass_rewrite_two_writers → alert`, `new_signin_source → alert`, `gate_log_gap → alert`, `agent_script_writes_gate_home → alert`, `interpreter_script_connects_out → act/halt`; `test_lineage_stream`; `test_privacy_with_redact_names`; `test_body_is_substrate_free` (import `sense.decide`, `sense.innate`, `sense.fleet` under a faked `sys.platform="win32"`); `test_no_admin_commands_in_sense_source` (the banned-command regex scan).
- [ ] **Step 2–3:** fail; implement the generators; if the false-action rate is over the bar, tune `rules.json` and record each changed weight in the commit message.
- [ ] **Step 4: Run** the task's tests and the full suite. Expected: PASS.
- [ ] **Step 5: README** — "Self-perception: the cell (`gate sense`)": the body/organ/effector split, what it watches, 14 days of learning, the actions and undo, the commands, privacy, and the limits (user level, polling, attribution, ruling 12).
- [ ] **Step 6: Commit** `test(gate): sense end to end on one machine; README`

---

## Part B — the adaptive layer

Branch `sense-b`, cut from `master` after Part A merges.

### Task 13: Feature vectors, detectors and negative selection

**Files:** Create `sense/detectors.py`. Test `tests/test_sense_detectors.py`.

**Interfaces — Produces:** `FEATURES = ("folder","signer","lineage","port","dest","age","hour","startup")` over the `ports.CLASSES` domains; `vector(obs, ctx) -> tuple[int,...]`; `Detector(id, allowed: tuple[frozenset[int],...], origin ∈ {"own","adopted"}, source_id, state ∈ {"active","watch"}, confirmed, created, last_match)` with `id = sha256_hex(canonical([sorted(s) for s in allowed]))`; `matches(d, v) -> bool` (false for a wrong length or out-of-range index); `random_detector(rng, now)`; `negative_select(candidates, self_sample)`; `Population(store, cap=500, new_per_day=50, fade_days=30)` with `refresh(self_sample, rng, now)` and `alarms(v)`. The self sample is a reservoir of ≤ 5 000 vectors from the last 14 days, rebuilt daily.

- [ ] **Step 1: Write the failing tests:** `test_negative_selection_never_keeps_a_self_match` (hypothesis); `test_population_is_bounded`; `test_unconfirmed_detectors_fade_after_30_days`; `test_vector_indices_within_domains`; `test_matches_never_raises`.
- [ ] **Step 2–4:** fail, implement, pass.
- [ ] **Step 5: Commit** `feat(gate): sense detectors and negative selection`

### Task 14: Clonal selection, confirmation, and `gate sense confirm`

**Files:** Modify `sense/detectors.py`, `sense/observer.py`, `cli.py`. Test `tests/test_sense_clonal.py`.

**Interfaces — Produces:** an own active detector match adds `weights["detector"]` (40) once per observation; a memory cell (`confirmed >= 1`) adds `weights["memory_cell"]` (100). `confirmed_by(obs, innate_points, gate) -> str|None` (`innate` when the innate-only score ≥ `alert_at`; `core` when the digest is in `effective.blocks` or a `decision` log reason `false_signature`; `owner` via confirm; `fleet` in Part C). `clone(d, rng, self_sample, n=5)` (±1 value in one feature set, never emptied; clones pass negative selection, own, `confirmed=0`; the parent's `confirmed` += 1). `gate sense confirm ID` (marks the action's alarms owner-confirmed; for a program digest also `advise.issue_manual(gate, "block_hash", {"sha256": d, "evidence": "manual", "claimed": None}, reason=f"sense confirm {ID}")`).

- [ ] **Step 1: Write the failing tests:** `test_fresh_detector_cannot_act_alone`; `test_memory_cell_can_act_alone`; `test_confirmed_by_innate_clones`; `test_unconfirmed_alarm_does_not_clone`; `test_clones_pass_negative_selection`; `test_core_evidence_confirms`; `test_confirm_command_issues_manual_block`.
- [ ] **Step 2–4:** fail, implement, pass.
- [ ] **Step 5: Commit** `feat(gate): clonal selection, confirmation and gate sense confirm`

---

## Part C — the population immune response

Branch `sense-c`, cut from `master` after Part B merges.

### Task 15: The sense chain in the core

**Files:** Modify `schema.py`, `advisory.py`, `feedfiles.py`, `feed.py`, `gate.py`. Test `tests/test_sense_chain.py`.

**Interfaces — Produces:**
- `schema.SENSE_ACTIONS = ("sense_block","sense_memory","sense_watch","sense_withdraw")`, the `"sense"` envelope (fields `seq` ≥ 1, `prev` HEX64, `issued_at`, `expires_at` int never null, `action` enum, `args`, signature; optional `cert`; `post` = `validate_sense_args`). Args: `sense_block {sha256: HEX64, first_issued_at: int, points: int 0..1000, facts: list 1..16 of ^[a-z_]{1,32}$}`; `sense_memory {allowed: 8 sorted int lists each 1..16 of 0..15, confirmed ≥ 1, first_issued_at}`; `sense_watch {kind ∈ {"destination","signer"}, sha256, first_issued_at}`; `sense_withdraw {ids: 1..100 HEX64, sha256: nullable HEX64}`.
- `advisory.verify_chains(objects, keys, type_name="advisory")` (schema name only; same return types); `Effective.cancelled_ids: frozenset[str]` and `Effective.stopped_at: Mapping[str,int]` (issuer kid → the `issued_at` of the earliest of its `revoke_key`/`retire_key`/`revoke_self`), filled by `fold`.
- `feedfiles.FeedObjects.sense: dict[str, dict[int, object]]` read from `sense/<kid>/<seq:08d>.json` with the same safety as `advisories/` (real folders only, regular files, `MAX_BYTES`); `object_path` maps `"sense"` → `sense/<issuer>/<seq:08d>.json`.
- `feed.Feed.pull` checks sense chains for rollback/fork against `trust/sense_chains.json` (alert key `sense:<kid>`); `feed.pull_and_apply(home, config) -> PullResult` factored out of `cmd_feed`.
- `gate.load_state` adds `extra["sense_objects"]` and `extra["sense_chains"]`.

- [ ] **Step 1: Write the failing tests:** `test_sense_schema_per_action` (valid/invalid, incl. a `/` fact and a wrong-length `allowed`); `test_core_fold_unchanged_by_sense_objects`; `test_verify_chains_type_name`; `test_effective_cancels_and_stops`; `test_feed_reads_sense_chains_safely` (link folder + oversize skipped); `test_rollback_of_a_sense_chain_is_refused`.
- [ ] **Step 2–4:** fail, implement, pass. Existing feed/advisory tests unchanged.
- [ ] **Step 5: Commit** `feat(gate): a separate signed chain for sense advisories`

### Task 16: Publishing and renewal

**Files:** Create `sense/fleet.py` (publishing). Modify `sense/observer.py`. Test `tests/test_sense_publish.py`.

**Interfaces — Produces:** `fleet.next_seq(home, kid)` over `sense/<kid>/`; `fleet.publish(gate, action, args) -> str|None` (service key, `expires_at = issued_at + SENSE_LIFE`, `write_object` + `Feed.commit`, log `sense_published`; refuses unhealthy/dev/over-cap with `sense_publish_refused`, `sense_cap_reached` once a day; `issued_at = max(now, last own sense issued_at)`). `fleet.block_args(gate, digest, obs, decision) -> dict|None` (new with `first_issued_at=now`; a renewal needs a live block, a `BEHAVIOUR = {"new_destination","adds_startup_item","startup_target_temp","mass_change"}` fact, and `now - first_issued_at < RENEW_CEILING`; at the ceiling → None + `sense_needs_confirm`). The observer publishes `sense_block` after an `act` with `publish=True`, `sense_memory` for each new own memory cell, and `sense_watch` after an own `act` with `new_destination`.

- [ ] **Step 1: Write the failing tests:** `test_published_block_has_no_names`; `test_dev_mode_and_unhealthy_never_publish`; `test_budget_is_20_a_day_and_separate_from_e1`; `test_renewal_needs_fresh_behaviour`; `test_ceiling_72h_then_confirm_alert`; `test_told_detection_never_publishes`; `test_issued_at_never_goes_back`.
- [ ] **Step 2–4:** fail, implement, pass.
- [ ] **Step 5: Commit** `feat(gate): sense publishes its own detections`

### Task 17: Folding and receiving

**Files:** Modify `sense/fleet.py` (the fold), `sense/observer.py`, `sense/detectors.py`. Test `tests/test_sense_receive.py`.

**Interfaces — Produces:** `fleet.SenseEffective(blocks: Mapping[str, tuple[str,...]], memory: tuple[Advisory,...], watch, withdrawn, tolerated, ignored)`; `fleet.fold(sense_objects, keys, trust, core: Effective, doubtful: frozenset[str], own_kids: frozenset[str], policy, now) -> SenseEffective`, pure, never raising. Ignored-with-a-reason: `action_not_allowed` (block/memory/watch need a `service` cert, withdraw a `sign` cert), `expiry`, `issued_in_future`, `renewal_ceiling`, `issued_outside_cert`, `after_stop` (`core.stopped_at`), `over_cap`, `doubtful_issuer`, `withdraw_scope` (a withdraw naming anything but this subsystem's automatic sense advisories). Removed silently: expired, `core.cancelled_ids`, ids a live withdraw names; a withdraw's `sha256` → `tolerated`. `own_kids` advisories are folded but never received. `doubtful` is built by the observer from `attest.compare`. The observer recomputes `SenseEffective` after each pull; `told_block` set for a running/new-code digest in `blocks`; a `sense_memory` runs through `negative_select` then is stored `origin="adopted"`, `active` while its source lives, `watch` when it lapses, removed when cancelled/withdrawn; `tolerated` → the tolerance table (source `fleet`); a received block on a digest an own alarm (own ≥ alert_at) also flagged confirms (`confirmed_by` → `"fleet"`).

- [ ] **Step 1: Write the failing tests:** `test_fold_ignores_with_reasons` (each reason); `test_doubtful_issuer_ignored`; `test_revoked_issuer_keeps_earlier_and_ignores_later`; `test_root_cancel_by_id_and_owner_withdraw`; `test_withdraw_by_service_key_or_naming_a_core_advisory_is_ignored`; `test_receive_new_code_acts_on_sight`; `test_receive_known_code_alerts`; `test_adopted_memory_selection_then_watch_then_removed`; `test_received_never_renews_or_republishes`; `test_own_advisories_not_received`; `test_fold_never_raises`.
- [ ] **Step 2–4:** fail, implement, pass.
- [ ] **Step 5: Commit** `feat(gate): sense folds and receives the fleet's countermeasures`

### Task 18: Consensus promotion

**Files:** Modify `sense/fleet.py`, `sense/observer.py`, `sense/summary.py`. Test `tests/test_sense_consensus.py`.

**Interfaces — Produces:**
- `fleet.live_cells(trust, manifests, doubtful, now) -> frozenset[str]`: the service kids with a live cert and a non-doubtful recent manifest.
- `fleet.consensus(sense_objects, keys, trust, manifests, doubtful, now) -> frozenset[str]`: the digests under a consensus block — those whose distinct non-doubtful issuer kids with a `sense_block` within `CONSENSUS_LIFE` number **more than half of `live_cells`, and at least two**.
  - **Invariant (ruling 17):** every `sense_block` in the feed is by construction an own-fresh detection, because the observer publishes a `sense_block` only when `decide.publish` is true (own score ≥ `act_at`), and an on-sight action from a received block has `publish=False`. So the fold needs no "own_fresh" flag in the args; it counts distinct issuer kids directly. State this in the module docstring and assert it with `test_on_sight_action_never_counts`.
- `SenseEffective` gains `consensus: frozenset[str]`; a consensus digest acts as a block with `CONSENSUS_LIFE` effect regardless of the individual 24 h expiries, and is suppressed by `tolerated`, `cancelled_ids` and the never-act list.
- `summary` shows consensus blocks in status and the report.

- [ ] **Step 1: Write the failing tests:** `test_majority_of_distinct_cells_promotes` (3-cell: 2 distinct promote, 1 does not); `test_one_key_never_promotes`; `test_floor_two_in_a_two_cell_fleet`; `test_on_sight_action_never_counts`; `test_doubtful_confirmation_ignored`; `test_consensus_outlives_individual_expiry`; `test_consensus_lapses_without_majority`; `test_dead_confirmer_recomputed_over_survivors`; `test_allow_withdraw_and_cancel_suppress_consensus`; `test_consensus_never_raises`.
- [ ] **Step 2–4:** fail, implement, pass.
- [ ] **Step 5: Commit** `feat(gate): consensus promotion, the durable fleet-memory tier`

### Task 19: Withdrawal, and the fleet end to end

**Files:** Modify `sense/fleet.py` (withdraw), `cli.py` (undo's fleet half), `gate/README.md`. Test `tests/test_sense_e2e_fleet.py`.

**Interfaces — Produces:** `fleet.withdraw(gate, digest, key) -> str|None` (the live automatic sense advisories, any issuer, naming the digest or derived from it; signs `sense_withdraw {ids, sha256}` with the sign key in `sense/<sign-kid>/`, `expires_at = issued_at + RENEW_CEILING + SENSE_LIFE`). `gate sense undo ID` without `--local` gets the sign key (cached) and calls `withdraw`; a `KeyFileError` prints `the passphrase did not open the sign key: undone on this machine only` and exits 0 when the local undo succeeded; the withdrawal is pushed with the core feed-push path.

- [ ] **Step 1: Write the failing tests** (`fleet` fixture): `test_new_code_detected_on_laptop_is_halted_on_sight_on_desktop`; `test_known_code_on_desktop_only_alerts`; `test_owner_withdraws_with_passphrase_from_any_machine`; `test_stolen_service_key_cannot_withdraw_or_stop_known_code`; `test_forged_blocks_lapse_in_24_hours`; `test_a_false_alarm_does_not_bounce`; `test_two_cells_promote_then_one_dies_and_consensus_holds`.
- [ ] **Step 2–4:** fail, implement, pass.
- [ ] **Step 5: README** — the fleet section: what spreads, the receiving rule, consensus promotion, withdrawal with the passphrase, a stolen service key's reach.
- [ ] **Step 6: Commit** `feat(gate): withdraw a sense countermeasure from the fleet`

---

## Part D — the macOS launcher and installing

Branch `sense-d`, cut from `master` after Part C merges.

### Task 20: The launcher as a file broker

**Files:** Create `sense/launcher/GateSenseLauncher.swift` (package data), `BrokerAccess` in `sense/access.py`. Test `tests/test_sense_launcher.py` (macOS with a compiler; skipped elsewhere).

**Interfaces — Produces:** the launcher — started by launchd with no arguments, it spawns the observer (`<python> -I -m tesseract_gate.cli sense run`) with **responsibility disclaimed** (`responsibility_spawnattrs_setdisclaim(&attr, 1)` via `@_silgen_name`), a reduced environment (`HOME`, `PATH=/usr/bin:/bin:/usr/sbin:/sbin`, `GATE_HOME`, `LANG=C.UTF-8`, `GATE_SENSE_BROKER=3,4`), and serves one JSON object per line on fds 3/4: `scan`, `measure`, `take` (code only, `O_NOFOLLOW`, hard-link refused, `to` under `quarantine/.incoming/`), `put_back`. Every op refuses a path outside `~/Downloads`, `~/Desktop`, `~/Documents` or below, a link component, or a non-regular file, and returns no content. A `-D BROKER_TEST` build also serves `--serve-stdio`; the installed build never has it. `access.BrokerAccess(rfd, wfd)` implements `FileAccess` over the protocol (10 s per request); `for_environment()` returns it when `GATE_SENSE_BROKER` is set, falling back to `DirectAccess` outside the protected folders.

- [ ] **Step 1: Write the failing tests** (`swiftc` found via `xcode-select -p`, else skip; a fake `HOME` with the protected folders): `test_measure_matches_python`; `test_take_is_code_only_and_never_through_links`; `test_refuses_outside_protected_folders`; `test_scan_matches_direct_access`; `test_installed_build_has_no_test_mode`; `test_child_does_not_inherit` (the spawned child reads its own responsible pid via `responsibility_get_pid_responsible_for_pid` and gets its own pid).
- [ ] **Step 2–4:** fail; implement (Swift file readable, ≤ ~400 lines, its top comment listing every op and that nothing else is ever done with the grant); pass on macOS and Linux (Linux skips the launcher tests).
- [ ] **Step 5: Commit** `feat(gate): the macOS launcher holds Full Disk Access as a narrow file broker`

### Task 21: `gate sense install`, the grant check, and the budget

**Files:** Create `sense/install.py`. Modify `cli.py`, `sense/observer.py`, `sense/summary.py`, `gate/README.md`. Test `tests/test_sense_install.py`.

**Interfaces — Produces:** `install.find_swiftc()` (under `xcode-select -p`, never `/usr/bin/swiftc` or `xcrun`); `install.build_launcher(home, python)` (writes `Constants.swift`, compiles `-O` into `home.sense/"gate-sense-launcher"`, ad-hoc `codesign -s -`; refuses with `install the Command Line Tools first: xcode-select --install` when absent); `install.launch_agent_plist(launcher, home)` (`local.tesseract-gate.sense`, `RunAtLoad`, `KeepAlive {SuccessfulExit: false}`, `ProcessType Background`, `LowPriorityIO`, `Nice 10`); `install.systemd_unit(python)` (`ExecStart=<python> -I -m tesseract_gate.cli sense run`, `Restart=on-failure`, `Nice=10`, `IOSchedulingClass=idle`, `WantedBy=default.target`). `gate sense install` runs at a terminal on a healthy gate, loads the unit (`launchctl bootstrap gui/<uid>` / `systemctl --user enable --now`), and prints the Full Disk Access steps (adding the launcher path) and, on a rebuild, that the grant must be given again. The grant check writes meta `grant` shown by `status`: `granted` (a broker `scan` of `~/Downloads` succeeds), `missing` (refused → alert `sense_fda_missing` once a day, go on without those folders), `inherited` (the Python process can itself list `~/Downloads` under the launcher — ruling 14's warning), `n/a` on Linux. Budget test `test_observer_stays_under_budget` (20 s of `--once` ticks; CPU/wall < 0.05 on CI, RSS < 150 MB via `resource.getrusage`).

- [ ] **Step 1: Write the failing tests:** `test_install_writes_the_agent_and_loads_it` (a fake `run` records argv); `test_install_never_uses_shims`; `test_systemd_unit_text`; `test_rebuild_says_to_grant_again`; `test_grant_states_reported`; `test_observer_stays_under_budget`.
- [ ] **Step 2–4:** fail, implement, pass on macOS and Linux.
- [ ] **Step 5: README** — "Installing the cell (`gate sense`)": the grant steps, why the grant goes to the launcher and what it can do, re-granting after a launcher change, Linux.
- [ ] **Step 6: Commit** `feat(gate): gate sense install, the grant check and the budget`

---

## After the last task

- Run the whole-branch review for each part's branch before its PR (the final review on the most capable model).
- After Part D merges, the owner runs `gate sense install` on an enrolled, healthy cell. That needs the owner's root devices and is outside this plan.
