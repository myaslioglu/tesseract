# tesseract-gate: the watching cell (self-perception, stage 1) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build `gate sense`, a user-level cell that watches one Mac and reports what is new, and changes nothing on it: running code with its kernel identity, outbound connections, startup items, sign-ins and the gate's own files, recorded locally, joined per subject, draft-scored by a rule set that can be replayed over the record.

**Architecture:**
- **Organs** (macOS only) read the host: the kernel's process and code-signing interfaces through `ctypes`, `lsof` and `last` through one guarded runner, plist files through one guarded opener.
- **The body** is platform-neutral: an event record in SQLite, an engine that turns events into facts on subjects and draft verdicts, and reports. The same engine runs live and in replay, so `gate sense eval` reproduces what the observer saw.
- **Nothing acts and nothing is sent.** There are no effectors, alerts, log entries or network calls. The code is written new; nothing is taken from the discarded `sense-a` branch.

**Tech Stack:** Python ≥ 3.11, standard library only (`ctypes`, `sqlite3`, `plistlib`, `subprocess`, `fcntl`, `resource`, `json`, `hashlib`); pytest and hypothesis; the gate's existing `cli.py`, `home.py`, `prompts.py`.

**Spec:** `docs/superpowers/specs/2026-12-18-tesseract-gate-sense-watch-design.md` (approved 2026-12-18).

## Global Constraints

**Dependencies and platforms**
- Python `>=3.11`; runtime dependencies stay exactly `cryptography` and `argon2-cffi`. Sense imports only the standard library and `tesseract_gate.home`, `tesseract_gate.prompts`, `tesseract_gate.release`.
- Organs run on macOS only. Every body module (`model`, `safety`, `store`, `evidence`, `rules`, `evaluate`, `reports`) must import and pass its tests on Linux. Off macOS, `gate sense run` and `gate sense install` exit 2 with `gate sense watches macOS only for now`.

**Nothing changes the machine (spec anti-goals)**
- No signal is ever sent: no `os.kill`, `os.killpg` or `signal.pthread_kill` anywhere in `sense/`.
- Commands start only through `safety.run_tool`, which knows three tools by absolute path: `/usr/sbin/lsof`, `/usr/bin/last`, `/bin/launchctl`. `subprocess` is imported in `safety.py` only.
- Files are read only through `safety.Guard.read`, and folders listed only through `safety.Guard.listdir`. Outside `safety.py`, `store.py`, `rules.py` and `install.py`, sense code makes no file-system call of its own: no `stat`, no `exists`, no `readlink`, no listing. Whether a path exists is asked through `Guard.resolve`. Files are written only inside the cell's folder, plus the one LaunchAgent plist that `install` writes and `uninstall` removes.
- Sense never imports `tesseract_gate.alerts`, `tesseract_gate.log`, `tesseract_gate.quarantine`, `tesseract_gate.feed` or `tesseract_gate.advise`, and opens no network connection.

**Identity (spec 5.2)**
- A program's class and identity come only from the kernel's answers for the running process. No file is hashed and no `codesign` is run to identify a program.
- Classes: `platform`, `team`, `local`, `unsigned`, `unknown`. For `local` and `unsigned` code the signing identifier is a hint; the code hash is the identity.
- An execution is `(pid, start time in microseconds, exec generation)`.

**Privacy**
- Arguments are never stored: not in an event, a log line, an exception text or a test fixture taken from a real machine.
- No guarded touch: nothing inside a folder the system guards is opened, listed or asked for its metadata. `safety.Guard.resolve` decides from the path's text before each file-system call.
- Stored events hold paths, names and addresses as hints. Nothing in this stage leaves the machine.
- Every string in an event can be stored: text from the kernel is decoded as UTF-8 with `backslashreplace`.

**Safe side (spec rule 5)**
- An organ call that fails returns `None` or an empty list and is recorded as an `organ_failure` event; it never raises into the loop.
- A missing or unreadable value never selects a permissive branch. An unknown class is `unknown`, never `platform`.
- An item that cannot be read is still reported, marked unreadable. It is never skipped.
- A failure is not an absence. When a folder cannot be listed or a tool fails, what was known stays known, and nothing is reported removed or ended because of it.
- An `organ_failure` event has `subject = "organ:<name>"`, with `<name>` a key of `INTERVALS`, and `attrs` `{"why": <a short text without paths or arguments>}`. The observer stores at most one per organ per hour.

**The record (spec 5.4)**
- Store file `sense.db` in `<gate home>/sense/`, mode 0600 in a 0700 folder.
- Busy or locked is waited for (up to 30 s) and is never treated as broken. `StoreBroken` means the record cannot be used as it is: not a database, malformed, a schema the code does not know, not the cell's record, or something that is not a regular file where the record or one of its side files should be.
- Events and verdicts are kept 30 days (`RETAIN_DAYS = 30`); entities are kept.

**Draft rules (spec 5.6)**
- Evidence window: `rules.window`, 90,000 seconds (25 hours) in the shipped rules, so that a daily job is refreshed before its evidence expires; a rule file that names none gets `sense.WINDOW = 86_400`. Baseline days `BASELINE_DAYS = 3`: the first three days of a record are shown as baseline and not counted against the bar.
- The bar: at most one "would act" a week and three "would alert" a day on the owner's record.

**Polling (spec 5.9)**
- `INTERVALS = {"executions": 2, "connections": 15, "startup": 60, "self": 300, "signins": 600}` seconds.
- Budget: 2% of one core for the process and its children together.

**Conventions**
- Commit messages and the PR carry no attribution lines of any kind.
- Tests are flat in `gate/tests/` as `test_sense_*.py`. Tests that need macOS carry `@pytest.mark.skipif(sys.platform != "darwin", reason="macOS organ")`. Run from `gate/` with `.venv/bin/python -m pytest -q`; the full suite is green at the end of every task.
- Tests may run `cc`, `codesign` and real child processes. Product code may not.
- Tests that run real organs set `HOME` to a stand-in folder under `tmp_path` first. The guard then treats everything under the real home as another user's and examines none of it.
- `tests/sense_touch.py` (Task 1) records file-system calls and reports touches inside stand-in guarded folders. Every "untouched" test uses it.

## Verified platform facts

Measured on a real Mac (macOS 26, Apple silicon) before this plan was written. Use them as given; where an implementation disagrees with one, stop and report.

**The process list and each process** (`libproc`):
- `proc_listallpids(NULL, 0)` returns a count of processes. With a buffer of `n` C ints and a size in **bytes**, it returns the **count** written, not bytes.
- `proc_pidinfo(pid, 3, 0, buf, 136)` (`PROC_PIDTBSDINFO`) returns 136 for the caller's own processes only. For another user's process it fails with `EPERM`. Little-endian fields: `pid` at offset 12, `ppid` at 16, `uid` at 20 (each `uint32`); start time seconds at 120 and microseconds at 128 (each `uint64`).
  - **Corrected on 2026-12-21.** This plan first said the call answered for every process. Task 3's probe showed otherwise, and a second probe confirmed it: 248 of 759 processes refused, all of them another user's.
- `sysctl({1, 14, 1, pid})` (`KERN_PROC_PID`, a `kinfo_proc` of 648 bytes) answers for every process: start time seconds at offset 0 (`int64`) and microseconds at 8 (`int32`); `pid` at 40 (`int32`); effective `uid` at 420 (`uint32`); `ppid` at 560 (`int32`). `kernel.proc` asks it when the first call is refused.
- `proc_pidinfo(pid, 17, 0, buf, 56)` (`PROC_PIDUNIQIDENTIFIERINFO`) returns 56 for every live process, other users' included. It fails for a zombie, which is still listed and still has a row. The exec generation is the `int32` at offset 32. When a process execs, its pid and start time stay the same and this value changes.
- `proc_pidpath(pid, buf, 4096)` works for other users' processes too. It gives nothing for pid 0, for a zombie, for a program whose file was removed, and for a path longer than 1023 bytes. It follows a file that was moved.

**Code signing** (`csops(pid, op, buf, size)` in libc; returns 0 on success):
- op 0: status flags, `uint32`. `0x1` valid, `0x4000000` platform binary, `0x20000000` signed.
- op 5: the code hash, 20 bytes.
- op 11: the signing identifier; op 14: the team identifier. Both return a blob: 8 bytes of big-endian header (type, total length), then a NUL-terminated string. Op 14 fails with `ENOENT` when there is no team.
- op 17: the validation category, `uint32`: 1 platform; 2–6 developer-team kinds (6 is Developer ID); 7 local signing; 8 Rosetta; 10 none.
- All ops work for other users' processes too. For unsigned code only op 0 answers. With pid 0, `csops` answers for the caller itself, so pid 0 is never asked.
- A signing identifier may hold any character, a newline and a colon included. One longer than 1015 bytes does not fit the read and counts as missing.
- A valid, signed process with no team reports category 10. The "ad hoc" status bit is not set for running processes.
- A binary ad hoc signed with another vendor's team identifier is killed at launch. A borrowed signing identifier alone runs, with category 10.

**The owner's processes only** (each fails for another user's process):
- arguments: `sysctl({1, 49, pid})` (`KERN_PROCARGS2`); layout `int32 argc`, the executable path, NUL padding that aligns the first argument to 8 bytes, then `argc` NUL-terminated arguments, then the environment. `argc` can be 0 and the first argument can be empty. A request above `kern.argmax + 4` bytes is refused; a buffer that is too small gets `argc` and zeros, with success, and a read that fills the whole request may be cut (the process can exec between the size query and the read), so it is not trusted. Platform code leaves its environment out of this buffer;
- working directory: `proc_pidinfo(pid, 9, 0, buf, 2352)` (`PROC_PIDVNODEPATHINFO`), the path starts at offset 152. A directory longer than 1023 bytes comes back cut from the head, with success. One folder name can be 765 bytes, so a cut result can be as short as 258 bytes: a result of 258 bytes or more is not trusted;
- responsible process: `responsibility_get_pid_responsible_for_pid(pid)` in libc, returns −1 for others.

**Arguments and working directory are the process's own word.** A process can rewrite them after it starts.

**A launchd-started process without Full Disk Access**, tested with a throwaway LaunchAgent:
- starts with working directory `/`, `PATH=/usr/bin:/bin:/usr/sbin:/sbin`, no `LANG`;
- is its own responsible process;
- can call everything above, with the same answers as from a terminal (the `kinfo_proc` call was added later and has not been tried from a LaunchAgent; the first real install shows it in the process count);
- can run `/usr/sbin/lsof -nP -i -F pcnPTt` (0.05 s) and `/usr/bin/last` (0.02 s);
- can read `~/Library/LaunchAgents`, `/Library/LaunchAgents` and `/Library/LaunchDaemons`;
- can write under the home folder.

**Tools:**
- `lsof` field output gives, per process, `p<pid>`, `c<command>`, and per socket `P<protocol>`, `n<name>`, `T<key>=<value>` lines; listening sockets appear with `TST=LISTEN`; a connected socket's name is `local->remote`; IPv6 addresses are bracketed.
- `last` prints in the caller's locale and without a year. Run it with `LC_ALL=C`.
- An interpreter's executable name is not its command name: every Python on macOS reports `Python`.

**Not tested, on purpose:** whether asking for a file's metadata inside a guarded folder shows a privacy prompt. The cell never does it.

**Paths have more than one spelling** (measured during Task 1's review):
- macOS resolves `/.vol/<device>/<inode>`, `/.nofollow/<path>` and `/.resolve/<n>/<path>` to ordinary files.
- The file system treats letter case and Unicode normalisation forms as the same name. `NFD(casefold(NFD(x)))` matched it on every pair tried; NFC followed by casefold did not.
- `os.O_NOFOLLOW_ANY` exists on macOS: the open fails with `ELOOP` when any component is a link, and with `EINVAL` when it is combined with `O_NOFOLLOW`.
- A running process whose executable was removed has no kernel path.
- The kernel reports a program's path in the file system's own letter case, whatever case it was started with.

**A terminal that holds Full Disk Access passes it to everything started from it.** A test run from such a terminal cannot show a guarded read. Only the opener's own refusal, tested directly, proves the rule.

## Decisions this plan makes

1. **One event record, one engine.** Organs emit `Event`s; the store appends them; `evidence.Engine` consumes them in the order they were stored and yields verdicts. The observer and `gate sense eval` both use the engine and both start it through `evidence.warmed`, so replay equals live by construction: the observer with `Store.tail(window, kinds)`, a replay from a date with `Store.warmup(at, window)`. `warmed` applies, for every startup item, its newest event from before the window (the item's state, without its evidence), then every stored event of the window, and drops the verdicts. `tail` cuts by the engine's own clock in stored order, so a clock that jumped or stepped back changes nothing at a start; `warmup` cuts by time. (Amended on 2026-12-22 after the observer's review.) Every `startup_item` event stands for its item's whole state, so one event per item is enough. Evidence from before a restart then adds up with evidence after it, and a level is not reported a second time. Cost if wrong: a second code path to keep in step.
2. **Class from the kernel**, in this order: `csops` status fails → `unknown`; the valid flag not set → `unsigned`, with no signer, identifier or code hash; category 1 or the platform flag → `platform`; a team identifier present → `team`; otherwise `local`. All reads of one identity belong to one execution: the exec generation is read before and after, and a change gives `unknown`. (Amended on 2026-12-21: the first order gave `team` to a process whose signature no longer held.)
3. **Subject keys** (strings):
   - `program:platform:<identifier>`
   - `program:team:<team>:<identifier>`
   - `program:code:<cdhash>` for `local`, and for `unsigned` when a code hash exists
   - `program:exec:<pid>.<start_us>.<gen>` when nothing else names it, which includes a `platform` or `team` identity that lacks its signing identifier or its team
   - `script:sha256:<hex>`, `script:path:<path>`, or `script:claim:<32 hex>` for a claim that could not be checked and does not look like a script's path (no text of it is stored)
   - `startup:<plist path>`
   - `signin:<user>@<source>`
   - `gatefile:<relative path>`
4. **Scripts are looked for only in the owner's processes**, where arguments are readable. An interpreter is recognised by its signing identifier when it is `platform` or `team` code and the table knows that identifier; otherwise, for code of any class, by its normalised name. Local code's identifier is a text the code chose itself and is never trusted. (Amended on 2026-12-21: a table of identifiers always lags behind what is installed, and an interpreter the table did not know was not looked at. Cost: a signed program that merely has an interpreter's name gets its first argument looked at.)
5. **A connection is outbound** unless the same process has a listening socket of the same protocol on its local port, on the wildcard address or on the connection's own local address (inbound), or its remote address is loopback (not reported). Only outbound connections become facts. The direction is what the listing suggests: a program can still arrange to look inbound, and the README says so.
6. **A startup item joins what it starts, in either order.** The join text of an execution is its script's path when it has one, else its kernel path. The join text of an item is the script it names when it names one, else its program. An execution that launchd (pid 1) started and an item with the same `safety.join_key` give `started_by_startup` to the script, or else to the program, when the second of the two is seen (a program that launchd starts is usually seen before its item: 2 s against 60 s). The startup map is built from the record's `startup_item` events alone, and `prune` keeps, for every item, the newest such event among those older than the cutoff. The startup organ stores the program path with links followed where the guard allows.
7. **Snapshots persist.** The startup items, the gate file hashes, the sign-in lines already seen and the open executions are kept in the store, so a change made while the observer was down is seen at the next start.
8. **Scheduling uses the monotonic clock; timestamps use the wall clock.** A wall clock that moves backward is recorded and sensing goes on.
9. **`gate sense` needs no enrolled gate.** It creates `<gate home>/sense/` (and the home, 0700) if missing and reads no key.
10. **The first days are baseline.** Verdicts are computed from the first event, and reports and `eval` label the first `BASELINE_DAYS` days.

## Amendments (2026-12-20, after Task 1's review)

Task 1's independent review broke the safety layer's guarantee and found that four later tasks relied on calls that are not safe. Task 1's text below is already rewritten. The later tasks' text was brought in line with this section before Task 2 was dispatched; the section stays as the record of why. Where a task's text and this section still differ, this section wins.

1. **One guard object.** The safety layer is `safety.Guard(home_dir)`. Organs receive a `Guard` where a task's text says `home_dir`, `opener` or `safety.open_allowed`:
   - `ExecutionOrgan(kernel, guard, my_uid, known)`; `recognise_script(identity, exe_path, argv, cwd, guard)`;
   - `StartupOrgan(guard, previous)`; `startup.read_item(path, scope, guard)`;
   - `SelfOrgan(home, guard, previous)`;
   - `observer.live_organs` builds one `Guard(Path.home())`.
2. **Reading returns bytes.** `guard.read(path, roots)` returns at most 1 MiB of bytes, or raises. Callers catch `(safety.Refused, OSError)`.
3. **Task 4, scripts.** No `os.path.isfile`: it follows links. A candidate is the script when `guard.is_guarded(candidate)` is true (taken at the process's word, unchecked), or when `guard.resolve(candidate, must_exist=True)` succeeds (checked). It is hashed only when its name ends in one of `SCRIPT_EXTS`, through `guard.read(candidate, SCRIPT_ROOTS)`, where `SCRIPT_ROOTS` is the home folder, `/private/tmp`, `/private/var/folders`, `/opt/homebrew`, `/usr/local` and `/Users/Shared`.
4. **Task 6, startup folders.** A folder is listed with `guard.listdir(folder, [folder])`. Each item is read under `startup.item_roots` (item 18 below replaced the first wording, which read under the folder alone).
5. **Decision 6, the join.** Both sides are compared as `safety.join_key(path)`. The startup organ first resolves the item's program path with `guard.resolve(program)` when that does not refuse, so a link or another letter case still joins the path the kernel reports.
6. **Task 8, locations.** `model.LOCATIONS` has `volume` (under `/Volumes`) and `unknown` (no path). The fact `user_writable_start` also holds for these two: a program whose file is gone, or that runs from a mounted image, is not quiet.
7. **Task 11, launchctl.** `safety.run_tool` allows only the cell's own label and plist; `install` uses exactly those shapes.
8. **Task 12, planted defects.** Defect 5 becomes "`Guard.read` decides from the given text only". Defect 15 becomes "a missing name makes `resolve` fall back to `os.path.realpath`". Six are added, one for each rule this review found unguarded by a test.
9. **An item that cannot be read is reported.** Task 6 no longer skips a startup item that is a link, a FIFO, too large or not a plist: launchd loads a linked plist, so skipping it would hide a real startup item. Task 7 does the same for the gate's own files.
10. **A failure is not an absence.** A startup folder or a gate folder that cannot be listed is an `organ_failure`; nothing known under it is reported removed.
11. **A guarded gate home or package.** The observer does not start when the gate's home is inside a guarded folder, and the self organ does not read a package that is inside one.
12. **Text from the kernel can always be stored** (Task 3): bytes that are not UTF-8 come back as escapes.
13. **Organs make no file-system call of their own.** The rule is in Global Constraints and Task 12 checks it over the source.

**Added on 2026-12-21, after Task 1's re-review and Task 2's review:**

14. **The walk cannot be redirected.** On macOS the guard's own `lstat` and `readlink` go through the `/.nofollow` spelling, so a folder swapped for a link during the walk is refused by the kernel. Off macOS the walk is not safe against a concurrent swap; the cell does not run there.
15. **Bounds on text.** The guard refuses path text over `safety.MAX_PATH = 1024` bytes. `Event` cuts its subject and every text value to `model.MAX_TEXT = 4096` characters.
16. **The text helpers look through `/.nofollow` and `/.resolve/<n>`.** `canonical_hint`, and so `join_key` and `location_class`, drop them; the guard still refuses to walk them. `/.vol/…` has the location `unknown`. Another user's home is `user_writable` and `/Library/Caches` is `temporary`.
17. **Task 4.** The claimed script path is given to `guard.resolve` as text joined to the working directory, with no folding: a `..` after a link is another file than the folded text. A script that could not be checked has the location `unknown`.
18. **Task 6.** A startup item's bytes are read only under `startup.item_roots`: a planted link to a file elsewhere is reported as an item that cannot be read, and is never opened.
19. **The record (Task 2).** `move_aside` returns `Path | None`; `Store.bad_rows` counts rows that could not be read; `store.drop_old_aside` removes moved-aside copies after 30 days; the record carries an `application_id`; pruned text is erased (`secure_delete`).
20. **The observer (Task 9).** It takes the run lock before it opens the record, and only the lock holder moves a record aside. It compares the wall clock with one that keeps running while the Mac sleeps: a clock set by more than a day is recorded as a `clock_set` event and the prune cuts by the corrected time; a start that sees more than a day go by waits ten minutes before its first prune; every step of the clock ends after 30 days; a clock that is put right from behind is not a clock set ahead; and the prune never removes what the next start's warm-up needs. A record damaged by a single byte is found at the start and recovered. (Amended on 2026-12-22.) It falls back to the packaged rules, visibly, when the local rule file does not parse.
21. **Connections (Task 5), after its review.** The listing is split only at newlines and the tool runs with `LC_ALL=C`: a program's name could otherwise put its connection under another process. A TCP socket with a remote end counts in every state except `LISTEN` and `CLOSED`. Loopback connections are not reported. Inbound peers are remembered by address alone. At most 50 new connections per process per poll, with one `more` event for the rest, and the memory holds at most 20,000 entries. At least half of those 50 places go to connections seen for the first time whenever there are that many, drawn at random; the rest go to the ones already waiting, in order (amended on 2026-12-22: with the waiting ones first, a program could keep its one real connection unnamed for good). Lines that cannot be read give an `organ_failure`, so a change of the tool's format cannot silence the organ.
22. **The kernel organ (Task 3), after its review.** Decision 2 checks the valid flag first, and one identity is read within one execution. `args_cwd` gives `None` for a working directory it cannot trust and never returns a byte of the environment. `list_pids` leaves out pid 0. The platform facts above carry the review's corrections.
23. **Executions (Task 4) bind every read to one execution:** after reading the row, the identity, the path and the arguments of a new execution, the key is read again; when it changed, nothing is emitted and the next poll announces the new execution.
24. **The scoring, after the engine's review.** The review showed that with the plan's first rules the headline detection rarely fired on the events the cell really produces. Changed: the join works in both orders and is rebuilt from the record (Decision 6); the engine is warmed from the record at every start and in every replay (Decision 1); a script carries its own evidence (its connections and `started_by_startup` go to the script, not to its interpreter); the cell's own execution gets no fact and its own children are not announced; the engine's clock counts forward seconds only; a class of `unknown` counts as new code.
25. **The shipped values, second cut.** `alert_at` 70 (two everyday 30-point facts no longer alert), `new_signin_source` and `gate_file_changed` 70 (each still alerts alone), `window` 90,000. They remain a draft: the owner's record decides.
27. **The guard reads exactly one file when asked to.** `Guard.read` and `Guard.listdir` take `exact=True`: no link is followed at any name (`Refused("link")`). The self organ uses it for every gate file and for the package, so that a planted link cannot lead it into the cell's own record; the executions organ uses it to hash exactly the file it checked. A regular file with more than one name (a hard link, `st_nlink > 1`) is refused the same way, before anything is opened and again on the descriptor after the open: opening the cell's record under any second name and closing it would drop the observer's locks on it. The cost, accepted: a file with a second name is unreadable to the cell wherever it reads exactly. A script is then known by its path alone (`script:path:<path>`), so a change of its content is not seen as new code; a gate file or a package file is `unreadable:link`. On macOS the common installers clone files rather than hard-link them.
28. **Startup items and sign-ins, after their review.** An item that was read and not understood has a fingerprint that holds the digest of its bytes; `StartupOrgan.programs()` is gone (Decision 6); an item's `script` is stored only when it is an absolute path. The sign-in tool runs with `TZ=UTC` and 200 lines; a listing that cannot be read, or that shares nothing with the last one, is an `organ_failure`; the marker for an empty host column is `(local)`, and a host that cannot be read is `(unreadable <8 hex of its hash>)`, a source of its own: a sign-in is never only a failure (amended on 2026-12-22). The package digest of the self organ is computed through the guard.
29. **Executions, after their review.** Claim text is stored only when it is a path (Decision 3's `script:claim:` form otherwise); options are read per interpreter family; a working directory of 258 bytes or more is not trusted.
30. **What the cell cannot read is evidence, and a path is bounded (2026-12-22).** A new or changed startup item that the organ cannot read, whose program or script it cannot follow to its end (a link the guard refuses, a path into a guarded folder reached through a link), or that runs code from inside its own file (`sh -c …`), gives its subject the fact `startup_unreadable`; an item that was not followed still joins what it starts by the text it holds (weight 30 in the shipped rules): with `startup_new` or `startup_changed` it alerts alone. Without it, one comment in an agent file hid an implant from the join and from every verdict. The organ reads comments between elements, `<true />` and `<false />`, where the system's loader reads them the same way. The guard refuses a walk that takes more than 128 names, link targets and `..` included: one agent file behind many links in a deep folder could otherwise hold a poll for seconds.
31. **What the whole-branch review added (2026-12-22).** The record keeps what cannot be added later: a `connection` event names the execution it belongs to (`exec`, the same text as in its `exec_start`), and executions are looked at in the same tick whenever connections are; `exec_start` keeps the code hash of signed programs (`cdhash`) and what local code calls itself (`claimed_identifier`, never used to recognise it); a change of the cell's own pace is an event of the kind `pace`. A look at executions asks each process for its generation first and reads a row only for a new pid or a generation that moved: at background priority the cell used 1.13% of a core over ten minutes with some 660 processes (2.14% before), and no longer slows itself down. The self organ watches the certificates of an enrolled gate one folder deeper, where the core keeps them. The engine takes a start's window event by event, so a long window in the owner's rules does not fill the memory. After a boot with a wrong clock, the time the Mac was off is said to be unwatched. Checkpoints are flushed through the disk's own memory.
26. **Left to the real record (limits of the draft rules):** a start-time fact expires one window after the start although the program still runs; a second change inside the window raises no second verdict; a program whose launches are further apart than the window alerts at each one.

## Review Focus

1. **A process that execs.** A wrapper that becomes another program keeps its pid and start time.
   - Expected: two executions, the second with the new identity.
   - Test: Task 4 `test_exec_inside_one_process_is_two_executions`.
2. **A link from an allowed root into a guarded folder.**
   - Expected: `Guard.read` follows the link in text first and refuses, though the home itself is among the roots.
   - Test: Task 1 `test_read_refuses_a_link_into_a_guarded_folder`.
3. **Two processes creating the store, a busy store, a malformed store.**
   - Expected: both creators succeed; busy is waited for; only malformed is moved aside, with its side files, and reported.
   - Test: Task 2.
4. **A secret in an argument.**
   - Expected: after a real child is observed, its argument text is nowhere in the store's files.
   - Test: Task 9 `test_arguments_never_reach_the_store`.
5. **Restart.**
   - Expected: executions that ended while the observer was down are closed, a gap is recorded, and executions still running are not announced again.
   - Test: Task 9 `test_restart_closes_what_ended_and_keeps_what_runs`.

---

## File map

New package `gate/src/tesseract_gate/sense/`:

| file | responsibility |
|---|---|
| `__init__.py` | constants from Global Constraints |
| `model.py` | `Identity`, `ExecKey`, `ScriptRef`, `Event`, the closed name sets |
| `safety.py` | `Guard` (`resolve`, `is_guarded`, `read`, `listdir`, `location_class`), the text helpers, `run_tool`, `cell_folder` |
| `store.py` | the SQLite record: creation, waiting, migrations, recovery, the run lock |
| `organs/kernel.py` | `ctypes` calls: process list, process row, exec generation, path, identity, arguments, responsible process |
| `organs/executions.py` | execution start and end events; script recognition |
| `organs/connections.py` | `lsof` parsing; direction; connection events |
| `organs/startup.py` | startup item reading and change events |
| `organs/signins.py` | `last` parsing and sign-in events |
| `organs/selfwatch.py` | the gate's file hashes and change events |
| `evidence.py` | facts from events, the window, scores, verdicts, the engine |
| `rules.py`, `rules.json` | the rule set: parsing, the default, the local override |
| `observer.py` | the loop: scheduling, recording, gaps, cost |
| `evaluate.py` | replay of the record under a rule set; summaries |
| `reports.py` | text for `status` and `report` |
| `install.py` | the LaunchAgent: checks, write, load, unload |

Modified: `gate/src/tesseract_gate/cli.py` (the `sense` command group), `gate/README.md`.

Tests: `gate/tests/test_sense_*.py`; helpers in `gate/tests/sense_helpers.py`; recorded fixtures in `gate/tests/sense_fixtures/`; `gate/tests/planted_defects.py`.

---

### Task 1: Package, model and the safety layer

**Files:**
- Create: `sense/__init__.py`, `sense/model.py`, `sense/safety.py`, `sense/organs/__init__.py`
- Test: `tests/test_sense_safety.py`, `tests/test_sense_model.py`

**Interfaces — Produces:**

*Constants and types*
- `sense.RETAIN_DAYS = 30`, `WINDOW = 86_400`, `BASELINE_DAYS = 3`, `INTERVALS` (as in Global Constraints), `BUDGET = 0.02`.
- `model.CLASSES = ("platform", "team", "local", "unsigned", "unknown")`
- `model.LOCATIONS = ("system", "applications", "package_store", "downloads", "temporary", "user_writable", "volume", "other", "unknown")`
- `model.EVENT_KINDS = ("exec_start", "exec_end", "connection", "startup_item", "signin", "gate_file", "organ_failure", "gap", "clock_back")`
- `model.FACTS = ("new_identity", "new_code", "user_writable_start", "new_destination", "startup_new", "startup_changed", "started_by_startup", "new_signin_source", "gate_file_changed")`
- `model.ExecKey(pid: int, start_us: int, gen: int)`, frozen; `str(key)` is `"<pid>.<start_us>.<gen>"`.
- `model.Identity(cls: str, signer: str | None, identifier: str | None, cdhash: str | None)`, frozen; `subject(exec_key: ExecKey) -> str` per Decision 3. `Identity.unknown()` returns the `unknown` identity.
- `model.ScriptRef(path: str, sha256: str | None, how: str)`, frozen, `how` in `("identifier", "name")`; `subject() -> str`.
- `model.Event(ts: int, kind: str, subject: str, attrs: Mapping[str, object])`, frozen. `attrs` must be a mapping whose values are `str`, `int`, `bool`, `None` or lists of `str`, and every string must encode as UTF-8; anything else raises `ValueError`.

*Text helpers (no file-system call in any of them)*
- `safety.norm(text: str) -> str`: `NFD(casefold(NFD(text)))`, the form in which names are compared.
- `safety.canonical_hint(path: str) -> str`: a claimed path made comparable with a kernel-reported one: a leading `/System/Volumes/Data` removed; `/tmp`, `/var` and `/etc` mapped to `/private/tmp`, `/private/var`, `/private/etc`; `.` and `..` segments folded. It works component by component, compares components through `norm`, and keeps the original spelling of everything it does not replace.
- `safety.join_key(path: str) -> str`: `norm(canonical_hint(path))`.

*The guard*
- `safety.Refused(Exception)` with `reason: str`, one of `"guarded"`, `"missing"`, `"outside_roots"`, `"not_regular"`, `"not_a_folder"`, `"too_large"`, `"loop"`, `"bad_path"`, `"bad_arguments"`, `"unknown_tool"`. Its text never holds a path.
- `safety.GUARDED_HOME = ("Desktop", "Documents", "Downloads", "Pictures", "Movies", "Music", ".Trash")`, `safety.MAX_READ = 1_048_576`, `safety.MAX_HOPS = 40`, `safety.MAX_LIST = 10_000`.
- `safety.Guard(home_dir: Path)`: `home_dir` must be absolute and not empty, else `ValueError`. It resolves the home once and guards both spellings, the one given and the resolved one.
- `Guard.lexically_guarded(path: str) -> bool`, decided from the text alone, through `canonical_hint` and `norm`. True when:
  - the first component is `.vol`, `.nofollow` or `.resolve`;
  - the path is under `/Volumes`;
  - the path is under the home, in one of `GUARDED_HOME` or below it;
  - the path is under the home's `Library`, except `Library/LaunchAgents` and below;
  - the path is under `/Users/<name>` for a name that is neither the home's nor `Shared`;
  - the text is not a valid path (a NUL, a lone surrogate, not absolute).
- `Guard.resolve(path: Path, *, must_exist: bool = False) -> Path`: follows symbolic links one component at a time, at most `MAX_HOPS` hops (`reason="loop"` past that).
  - Before every file-system call it checks the prefix it is about to touch with `lexically_guarded` and raises `Refused("guarded")` when it is guarded. Nothing inside a guarded folder is touched, not even for its metadata.
  - A component that does not exist: with `must_exist`, `Refused("missing")`. Otherwise the rest is appended as text, each prefix still checked; a `..` after a missing component raises `Refused("bad_path")`.
  - An `lstat` error other than "does not exist" raises `Refused("bad_path")`. It is never treated as missing.
  - It never calls `os.path.realpath`.
- `Guard.is_guarded(path: Path) -> bool`: false only when `resolve(path)` succeeds and its result is not `lexically_guarded`.
- `Guard.read(path: Path, roots: Sequence[Path]) -> bytes`:
  - `roots` given as a `str` raises `Refused("bad_arguments")`;
  - resolves with `must_exist=True`; the result must lie under a root (each root resolved the same way; a root whose resolution refuses is skipped), else `Refused("outside_roots")`;
  - the walk's last `lstat` must show a regular file before anything is opened, else `Refused("not_regular")`: a FIFO, a device or a folder is never opened;
  - opens with `O_RDONLY | O_NONBLOCK` and `os.O_NOFOLLOW_ANY` where `os` has it, else `os.O_NOFOLLOW`;
  - `fstat` must show the same device and inode as that `lstat`, and a regular file;
  - reads at most `MAX_READ + 1` bytes and raises `Refused("too_large")` when it got more than `MAX_READ`;
  - returns the bytes. No file object leaves the function.
- `Guard.listdir(folder: Path, roots: Sequence[Path]) -> list[str]`: the same resolution and root rule for a folder (`Refused("not_a_folder")` for anything else); opens it with `O_RDONLY | O_DIRECTORY` and the same no-follow flag; lists through the descriptor; more than `MAX_LIST` names raises `Refused("too_large")`, because a cut listing would hide an item behind decoys; returns the names sorted.
- `Guard.location_class(path: str | None) -> str`, one of `model.LOCATIONS`, from the text alone:
  - `None`, or text that is not a valid absolute path (relative, a NUL, a lone surrogate) → `unknown`;
  - under `/Volumes` → `volume`;
  - `/System`, `/usr` except `/usr/local`, `/bin`, `/sbin`, `/Library/Apple` → `system`;
  - `/Applications`, `~/Applications` → `applications`;
  - `/opt/homebrew`, `/usr/local`, `/nix` → `package_store`;
  - `~/Downloads` → `downloads`;
  - `/private/tmp`, `/private/var/folders`, `/private/var/tmp` (and their `/tmp`, `/var` spellings) → `temporary`;
  - anywhere else under the home, or under `/Users/Shared` → `user_writable`;
  - everything else → `other`.

*The cell's folder and the command runner*
- `safety.cell_folder(home: Home) -> Path`: `<home>/sense`, created 0700 (and the home 0700) if missing. An existing `sense` that is a link or not a folder raises `Refused("not_a_folder")`; a wider mode is narrowed to 0700.
- `safety.AGENT_LABEL = "local.tesseract-gate.sense"`.
- `safety.run_tool(name: str, args: Sequence[str], *, env: Mapping[str, str] | None = None, timeout: int = 20) -> tuple[int, bytes]`:
  - `name` must be `"lsof"` (`/usr/sbin/lsof`), `"last"` (`/usr/bin/last`) or `"launchctl"` (`/bin/launchctl`), else `Refused("unknown_tool")`;
  - `args` must be a list or tuple of `str`; a bare `str` raises `Refused("bad_arguments")`;
  - for `launchctl` only these three shapes pass, anything else raises `Refused("bad_arguments")`:
    - `["bootstrap", "gui/<digits>", <a path ending in "/Library/LaunchAgents/local.tesseract-gate.sense.plist">]`
    - `["bootout", "gui/<digits>/local.tesseract-gate.sense"]`
    - `["print", "gui/<digits>/local.tesseract-gate.sense"]`
  - every refusal happens before anything is started;
  - it runs the absolute path with no shell and `check=False`, and returns `(returncode, stdout)`; a timeout or a start failure returns `(-1, b"")`.

**Rules for the tests of this task**
- Guarded folders are built under `tmp_path` as a stand-in home. No test reads, lists or stats the real `~/Downloads`, `~/Desktop` or `~/Documents`.
- Tests decided from text alone (`lexically_guarded`, `location_class`, the text helpers) use a home outside every temporary location, `Path("/Users/tester")`, and make no file-system call. A home under `tmp_path` is for tests that need real files.
- "Not touched" is judged by inode, not by the function under test.
  - Before the calls, with the unwrapped functions, the test collects the set G of `(st_dev, st_ino)`: each stand-in guarded folder itself and everything beneath it.
  - It wraps `os.lstat`, `os.stat`, `os.readlink`, `os.open`, `os.scandir` and `os.listdir` to record the call's name and its path argument.
  - Afterwards, with the unwrapped functions, a recorded call is a touch when any of these holds:
    - the path's own identity without following a final link (`os.lstat`) is in G;
    - the call follows a final link (`stat`, `open`, `scandir`, `listdir`) and the path's identity with links followed (`os.stat`) is in G;
    - the deepest existing folder above the path's last name, links followed, is in G. This catches a name that does not exist inside a guarded folder.
  - The test fails on any touch, and also when the recorder saw no call at all on the unguarded part of the walk (a recorder that records nothing proves nothing).
- A test that could hang (a FIFO) runs under a 5-second alarm and fails when it fires.
- CI runs on Linux and on macOS. A test that needs macOS's own behaviour is skipped elsewhere with a reason: the kernel resolving `/.vol`, `/.nofollow` and `/.resolve`, names that are equal across letter case and normal form, `os.O_NOFOLLOW_ANY`. Everything decided from text runs on both.

- [ ] **Step 1: Write the failing tests**

```python
# --- resolve and the guard ---
def test_read_inside_a_root(tmp_path): ...                           # returns the bytes
def test_read_refuses_outside_roots(tmp_path): ...                   # Refused, reason "outside_roots"
def test_read_refuses_a_link_into_a_guarded_folder(tmp_path):
    home = tmp_path / "home"; (home / "Downloads").mkdir(parents=True); root = home / "Library" / "LaunchAgents"; root.mkdir(parents=True)
    (home / "Downloads" / "secret.plist").write_bytes(b"GUARDED"); (root / "a.plist").symlink_to(home / "Downloads" / "secret.plist")
    with pytest.raises(safety.Refused) as e: safety.Guard(home).read(root / "a.plist", [root, home])   # home is a root too: only the guard refuses
    assert e.value.reason == "guarded"
def test_missing_name_then_dotdot_is_refused(tmp_path): ...          # root/nope/../Downloads/secret.plist: is_guarded True, read raises, the bytes never returned
def test_a_link_hiding_dotdot_after_a_missing_name_is_refused(tmp_path): ...   # root/x.plist -> "nope/../../../Downloads/secret.plist"
def test_read_refuses_a_missing_file(tmp_path): ...                  # reason "missing"
@pytest.mark.parametrize("spelling", ["nofollow", "vol", "resolve", "ligature_system_volumes_data", "upper_case", "nfd_home", "trailing_slash", "dotdot_into_guarded"])
def test_alternate_spellings_are_guarded(spelling, tmp_path): ...    # each reaches the stand-in Downloads by another spelling: lexically_guarded or is_guarded is True, read raises
def test_a_home_reached_through_a_link_guards_both_spellings(tmp_path): ...
def test_nothing_inside_a_guarded_folder_is_touched(tmp_path, monkeypatch): ...   # the inode rule above, over: a guarded path, a link into it, a chain of two links, a relative link, both missing-name forms, every alternate spelling
def test_relative_link_targets_resolve_like_the_kernel(tmp_path): ...   # unguarded fixtures: resolve(p) == Path(os.path.realpath(p))
def test_an_lstat_error_other_than_missing_is_refused(tmp_path, monkeypatch): ...   # PermissionError on one component -> Refused "bad_path", nothing further touched
def test_resolve_never_calls_realpath(tmp_path, monkeypatch): ...    # os.path.realpath replaced by a function that fails the test
def test_a_link_loop_is_refused(tmp_path): ...                       # reason "loop"
def test_bad_text_is_refused_not_raised(tmp_path): ...               # NUL, a lone surrogate, a relative path: is_guarded True; read raises Refused "bad_path" or "guarded"
def test_guard_rejects_an_empty_or_relative_home(): ...              # ValueError
# --- read and listdir ---
@pytest.mark.skipif(not hasattr(os, "O_NOFOLLOW_ANY"), reason="needs O_NOFOLLOW_ANY")
def test_read_refuses_when_a_folder_is_swapped_for_a_link_after_resolving(tmp_path, monkeypatch): ...   # os.open wrapped: just before the real open, the parent folder becomes a link into the stand-in Downloads -> an error is raised and the guarded bytes are never returned
def test_the_no_follow_flag_is_passed_to_open(tmp_path, monkeypatch): ...   # os.O_NOFOLLOW_ANY where it exists, else os.O_NOFOLLOW
def test_read_is_bounded_even_when_the_file_grows(tmp_path, monkeypatch): ...   # os.fstat reports 10 bytes for a 3 MiB file -> Refused "too_large"; exactly MAX_READ bytes passes
def test_read_never_opens_a_fifo_a_folder_or_a_device(tmp_path, monkeypatch): ...   # under a 5 s alarm; os.open not called for them; reason "not_regular"
def test_listdir_lists_an_allowed_folder_sorted(tmp_path): ...
def test_listdir_refuses_a_guarded_folder_a_link_into_one_and_a_file(tmp_path): ...
def test_roots_given_as_a_string_are_refused(tmp_path): ...          # reason "bad_arguments"
def test_a_root_that_refuses_is_skipped(tmp_path): ...               # roots [a guarded folder, the real root]: the read succeeds; roots [a guarded folder] alone: "outside_roots"
def test_listdir_refuses_more_names_than_the_limit(tmp_path, monkeypatch): ...   # MAX_LIST set to 3, four files -> Refused "too_large"; three files -> listed
# --- lists and limits ---
def test_guarded_list_is_pinned(tmp_path):
    assert safety.GUARDED_HOME == ("Desktop", "Documents", "Downloads", "Pictures", "Movies", "Music", ".Trash")
    # and: Library/LaunchAgents/x is not guarded; Library/Mail/x, "Library/Application Support/x", .Trash/x, /Volumes/X/y and /Users/other/x are; /Users/Shared/x is not
def test_limits_are_pinned(): assert (safety.MAX_READ, safety.MAX_HOPS, safety.MAX_LIST) == (1_048_576, 40, 10_000)
# --- text helpers ---
@pytest.mark.parametrize("path,cls", [("/usr/bin/python3", "system"), ("/bin/ls", "system"), ("/sbin/ping", "system"), ("/Library/Apple/x", "system"),
    ("/usr/local/bin/x", "package_store"), ("/opt/homebrew/bin/git", "package_store"), ("/nix/store/x", "package_store"),
    ("/Applications/X.app/Contents/MacOS/X", "applications"), ("HOME/Applications/X.app/x", "applications"),
    ("/private/tmp/x", "temporary"), ("/tmp/x", "temporary"), ("/System/Volumes/Data/private/tmp/x", "temporary"), ("/TMP/x", "temporary"),
    ("/private/var/folders/ab/cd/T/x", "temporary"), ("/private/var/tmp/x", "temporary"), ("HOME/Downloads/x", "downloads"), ("HOME/downloads/x", "downloads"),
    ("HOME/src/x", "user_writable"), ("HOME/Library/Application Support/X/x", "user_writable"), ("/Users/Shared/x", "user_writable"),
    ("/Volumes/Image/x", "volume"), ("/Library/Foo/x", "other"), (None, "unknown"), ("relative/x", "unknown"), ("/a\x00b", "unknown"), ("/a\udcffb", "unknown")])
def test_location_class(path, cls, tmp_path): ...                    # "HOME" stands for the test home; no file-system call is made
def test_canonical_hint_and_join_key():
    assert safety.canonical_hint("/tmp/a/../x") == "/private/tmp/x" and safety.canonical_hint("/var/x") == "/private/var/x" and safety.canonical_hint("/etc/x") == "/private/etc/x"
    assert safety.canonical_hint("/System/Volumes/Data/Users/A/x") == "/Users/A/x"            # the rest keeps its spelling
    assert safety.canonical_hint("/Syﬆem/Volumes/Data/Users/a/x") == "/Users/a/x"       # a ligature spelling is not mis-sliced
    assert safety.join_key("/BIN/Sleep") == safety.join_key("/bin/sleep")
# --- the cell's folder and the runner ---
def test_cell_folder_is_private_and_refuses_a_link_or_file(tmp_path): ...   # 0700; a wide mode narrowed; a link or a file -> Refused "not_a_folder"
def test_run_tool_refuses_before_starting(monkeypatch):               # subprocess.run replaced by a function that fails the test
    for name, args in (("sudo", ["x"]), ("launchctl", ["kickstart", "gui/501/local.tesseract-gate.sense"]), ("launchctl", ["bootout", "system/local.tesseract-gate.sense"]),
                       ("launchctl", ["bootout", "gui/501/com.other.agent"]), ("launchctl", ["bootstrap", "gui/501", "/tmp/other.plist"]),
                       ("launchctl", ["print", "gui/501/local.tesseract-gate.sense", "extra"]), ("lsof", "-nP")):
        with pytest.raises(safety.Refused): safety.run_tool(name, args)
def test_run_tool_allows_the_three_launchctl_shapes(monkeypatch): ...  # recorder: the argv starts with /bin/launchctl
def test_run_tool_reports_a_timeout_and_a_missing_tool_as_failure(monkeypatch): ...   # (-1, b"")
# --- model ---
def test_identity_subjects():
    k = ExecKey(7, 1_700_000_000_000_000, 3)
    assert Identity("platform", "platform", "com.apple.ls", "aa").subject(k) == "program:platform:com.apple.ls"
    assert Identity("team", "ABCDE12345", "com.x.app", "bb").subject(k) == "program:team:ABCDE12345:com.x.app"
    assert Identity("local", None, "com.apple.zsh", "cc").subject(k) == "program:code:cc"       # a borrowed identifier names nothing
    assert Identity("unsigned", None, None, None).subject(k) == "program:exec:7.1700000000000000.3"
    assert Identity("platform", "platform", None, "aa").subject(k) == "program:exec:7.1700000000000000.3"   # no identifier: named by the execution
    assert Identity("team", None, "com.x.app", "bb").subject(k) == "program:exec:7.1700000000000000.3"      # no team: named by the execution
    assert Identity.unknown().subject(k) == "program:exec:7.1700000000000000.3"
def test_event_attrs_are_checked(): ...                               # ValueError for: not a mapping, a nested dict, bytes, a float, a string with a lone surrogate
```

- [ ] **Step 2: Run** `.venv/bin/python -m pytest tests/test_sense_safety.py tests/test_sense_model.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** the four files.
- [ ] **Step 4: Run** the task's tests, then the full suite. Expected: PASS.
- [ ] **Step 5: Commit** `feat(gate): sense package, model and the safety layer`

### Task 2: The record

**Files:**
- Create: `sense/store.py`
- Test: `tests/test_sense_store.py`

**Interfaces:**
- **Consumes:** `model.Event`, `sense.RETAIN_DAYS`.
- **Produces:**
  - `store.StoreBroken(Exception)`: raised for "file is not a database", "database disk image is malformed", a `user_version` above `SCHEMA` or below 0, a database that does not carry the record's `application_id`, something that is not a regular file at `sense.db` or at one of its side files (`-wal`, `-shm`, `-journal`), and side files without a main file. Never for busy or locked.
  - `store.SCHEMA = 1` and `store.MIGRATIONS: dict[int, Callable[[sqlite3.Connection], None]]`, where `MIGRATIONS[n]` upgrades version `n-1` to `n`. Opening runs every missing step inside one transaction.
  - `Store.open(folder: Path, *, wait: float = 30.0) -> Store`: takes `folder/create.lock` (`fcntl.flock`, exclusive) while it creates or migrates; sets `PRAGMA busy_timeout` to `wait` seconds; retries "database is locked" until `wait` has passed, then raises `sqlite3.OperationalError`.
  - `Store.open_readonly(folder: Path) -> Store | None`: opens an existing store with `mode=ro`; never creates, migrates or locks; `None` when there is no store.
  - `Store.close()`.
  - `Store.add_event(event: Event) -> int`; `Store.events(since: int | None = None, until: int | None = None, kinds: Sequence[str] | None = None) -> Iterator[Event]`, in the order the events were stored (by id), which is the order the live engine saw, also after the clock stepped back.
  - `Store.warmup(at: int, window: int) -> tuple[dict[str, int], list[Event], list[Event]]`: what an engine needs to start at time `at`: `entities_before(at - window)`; for every startup subject its newest event with `ts < at - window`, whatever came later; and every event with `at - window <= ts < at`, in stored order. `Store.first_ts() -> int | None` is the lowest `ts` of any stored event.
  - `Store.touch(key: str, kind: str, ts: int) -> bool`: true when the key was not seen before; keeps `first_seen`, `last_seen`, `days_seen` (distinct UTC days, never decreased by a clock moving back).
  - `Store.first_seen(key: str) -> int | None`; `Store.entities_before(ts: int) -> dict[str, int]`.
  - `Store.add_verdict(ts: int, subject: str, score: int, verdict: str, facts: Sequence[str], rules_id: str) -> None`; `Store.verdicts(since: int, until: int) -> list[sqlite3.Row]`.
  - `Store.snapshot_get(organ: str) -> dict[str, str]`; `Store.snapshot_set(organ: str, values: Mapping[str, str]) -> None` (replaces that organ's rows in one transaction).
  - `Store.meta_get(key: str) -> str | None`; `Store.meta_set(key: str, value: str) -> None`.
  - `Store.prune(now: int) -> int`: deletes events and verdicts older than `RETAIN_DAYS`; returns the number removed. For every subject, the newest `startup_item` event among those older than the cutoff is kept: the startup map is rebuilt from the record.
  - `store.move_aside(folder: Path, now: int) -> Path | None`: under the creation lock, and only when the record still fails to open, renames whichever of `sense.db`, `-wal`, `-shm` and `-journal` exist to `sense.db.broken-<now>` with the same suffixes (a taken name gets `.1`, `.2`); returns the new main path, or `None` when nothing was moved. It never overwrites and never deletes.
  - `store.drop_old_aside(folder: Path, now: int) -> int`: removes moved-aside copies whose time is more than `RETAIN_DAYS` before `now`; returns the number of files removed.
  - `Store.bad_rows: int`: the rows `events()` skipped because they could not be read as an `Event`.
  - `store.run_lock(folder: Path) -> int | None`: takes `folder/run.lock` exclusively without waiting; returns the descriptor, or `None` when another process holds it.

Tables: `meta(key, value)`, `events(id, ts, kind, subject, attrs)`, `entities(key, kind, first_seen, last_seen, days_seen, last_day)`, `verdicts(id, ts, subject, score, verdict, facts, rules_id)`, `snapshots(organ, key, value)`. `attrs` and `facts` are JSON text.

- [ ] **Step 1: Write the failing tests**

```python
def test_store_is_private(tmp_path): ...                 # folder 0700, file 0600
def test_two_processes_create_together(tmp_path):        # 8 rounds: 4 real subprocesses call Store.open at once; all exit 0
def test_busy_is_waited_for_not_broken(tmp_path):        # another connection holds BEGIN EXCLUSIVE for 1 s; open(wait=5) succeeds
def test_busy_past_the_wait_is_operational_error_not_broken(tmp_path): ...
def test_garbage_file_is_store_broken(tmp_path): ...     # b"not a database" -> StoreBroken
def test_newer_schema_is_store_broken(tmp_path): ...     # user_version = SCHEMA + 1 -> StoreBroken
def test_migration_keeps_the_data(tmp_path, monkeypatch):# add MIGRATIONS[2] adding a table; reopen; events still there, table exists
def test_move_aside_takes_the_side_files(tmp_path): ...  # -wal and -shm renamed with the main file, none deleted
def test_events_round_trip_in_order(tmp_path): ...
def test_touch_counts_distinct_days_and_ignores_a_clock_moving_back(tmp_path): ...
def test_snapshot_replaces_one_organ_only(tmp_path): ...
def test_prune_removes_old_events_and_keeps_entities(tmp_path): ...
def test_run_lock_is_exclusive(tmp_path): ...            # second call returns None while the first descriptor is open
def test_open_readonly_never_creates_or_writes(tmp_path): ...   # no folder made; an existing store's bytes unchanged; add_event raises
def test_a_link_or_fifo_in_the_stores_place_is_refused(tmp_path): ...   # StoreBroken, nothing followed, no hang
```

- [ ] **Step 2: Run** the tests. Expected: FAIL (module missing).
- [ ] **Step 3: Implement** `store.py`. Create the file with `os.open(path, O_CREAT | O_EXCL | O_WRONLY | O_NOFOLLOW, 0o600)` under the creation lock; `lstat` the folder and the file before connecting and require a real folder and a regular file.
- [ ] **Step 4: Run** the task's tests, then the full suite. Expected: PASS.
- [ ] **Step 5: Commit** `feat(gate): the sense record: creation, waiting, migration, recovery`

### Task 3: The kernel organ

**Files:**
- Create: `sense/organs/kernel.py`
- Test: `tests/test_sense_kernel.py`, `tests/sense_helpers.py`

**Interfaces:**
- **Consumes:** `model.Identity`, `model.ExecKey`; the calls in "Verified platform facts".
- **Produces** (each returns `None` or `[]` on any failure and off macOS, and never raises):
  - `kernel.list_pids() -> list[int]`
  - `kernel.ProcRow(pid: int, ppid: int, uid: int, start_us: int)`; `kernel.proc(pid: int) -> ProcRow | None`
  - `kernel.exec_gen(pid: int) -> int | None`
  - `kernel.key(pid: int) -> ExecKey | None` (reads `proc` and `exec_gen`)
  - `kernel.path(pid: int) -> str | None`
  - `kernel.identity(pid: int) -> Identity` (Decision 2; `Identity.unknown()` on failure)
  - `kernel.args_cwd(pid: int) -> tuple[tuple[str, ...], str] | None`
  - `kernel.responsible(pid: int) -> int | None` (`None` for −1)
- Text from the kernel (paths, arguments, the working directory, identifiers) is decoded as UTF-8 with `backslashreplace`, so every returned string can be stored in an event.
- `sense_helpers.compile_c(tmp_path, name, source="int main(){sleep(30);return 0;}") -> Path` builds with `cc`; `sense_helpers.wait_for(predicate, timeout=5.0)`.

- [ ] **Step 1: Write the failing tests** (all macOS-only)

```python
def test_list_pids_matches_ps():
    ours = set(kernel.list_pids()); ps = {int(x) for x in subprocess.run(["/bin/ps", "-A", "-o", "pid="], capture_output=True, text=True).stdout.split()}
    assert len(ours ^ ps) <= 25 and len(ours) > 100          # churn only
def test_this_process_and_its_ancestors_are_listed(): ...    # walk ppid from os.getpid() to 1; every pid is in list_pids() and proc() works
def test_proc_row_of_a_child(): ...                          # ppid == os.getpid(), uid == os.getuid(), start_us within 5 s of now
def test_platform_tool_identity():
    child = subprocess.Popen(["/bin/sleep", "30"]); ident = kernel.identity(child.pid)
    assert (ident.cls, ident.signer, ident.identifier) == ("platform", "platform", "com.apple.sleep") and len(ident.cdhash) == 40
def test_compiled_binary_is_local_named_by_code_hash(tmp_path): ...     # cls "local", signer None, subject starts "program:code:"
def test_borrowed_identifier_is_still_local(tmp_path):
    exe = compile_c(tmp_path, "fake"); subprocess.run(["/usr/bin/codesign", "-s", "-", "-f", "-i", "com.apple.zsh", exe], check=True)
    child = subprocess.Popen([exe]); ident = kernel.identity(child.pid)
    assert ident.cls == "local" and ident.subject(kernel.key(child.pid)).startswith("program:code:")
def test_exec_generation_changes_on_exec():
    child = subprocess.Popen(["/bin/sh", "-c", "sleep 1; exec /bin/sleep 30"]); before = kernel.key(child.pid)
    wait_for(lambda: kernel.path(child.pid) == "/bin/sleep"); after = kernel.key(child.pid)
    assert (before.pid, before.start_us) == (after.pid, after.start_us) and before.gen != after.gen
def test_args_and_cwd_of_an_own_child(tmp_path): ...         # argv ends with the marker argument; cwd == realpath(tmp_path)
def test_an_argument_that_is_not_utf8_comes_back_storable():   # a child started with the argument b"\xff\xfe": the text encodes as UTF-8 and holds "\\xff"
def test_args_of_another_users_process_are_none(): assert kernel.args_cwd(1) is None
def test_identity_of_another_users_process(): assert kernel.identity(1).cls == "platform"
def test_responsible_of_a_child_is_a_pid(): ...
@given(st.integers(min_value=-5, max_value=2**31 - 1))
def test_calls_never_raise(pid): kernel.proc(pid); kernel.exec_gen(pid); kernel.path(pid); kernel.identity(pid); kernel.args_cwd(pid); kernel.responsible(pid)
def test_every_call_is_safe_off_macos(monkeypatch): ...      # sys.platform patched: [] / None / Identity.unknown()
```

- [ ] **Step 2: Run** the tests. Expected: FAIL (module missing).
- [ ] **Step 3: Implement** with `ctypes`. Size the pid buffer from the count, with slack, and pass its size in bytes; iterate over the count returned. Read the argument buffer through a sized copy, not `.raw` of the whole maximum.
- [ ] **Step 4: Run** the task's tests on macOS, then the full suite. Expected: PASS.
- [ ] **Step 5: Commit** `feat(gate): the sense kernel organ: process list and code identity`

### Task 4: Executions and scripts

**Files:**
- Create: `sense/organs/executions.py`
- Test: `tests/test_sense_executions.py`

**Interfaces:**
- **Consumes:** `kernel` (Task 3), `safety.Guard`, `safety.canonical_hint`, `model`.
- **Produces:**
  - `executions.INTERPRETER_IDS: frozenset[str]`: signing identifiers of `platform` and `team` interpreters, starting with `com.apple.python3`, `com.apple.python2`, `com.apple.bash`, `com.apple.zsh`, `com.apple.sh`, `com.apple.dash`, `com.apple.ksh`, `com.apple.tcsh`, `com.apple.perl`, `com.apple.ruby`, `com.apple.osascript`, `node`.
  - `executions.interpreter_family(name: str) -> str | None`: lower-cased, a trailing version (`3`, `3.12`, `-3.12`) removed; returns one of `python`, `node`, `bash`, `sh`, `zsh`, `dash`, `ksh`, `tcsh`, `fish`, `perl`, `ruby`, `osascript`, `php`, `lua`, `deno`, `bun`, or `None`.
  - `executions.OPTIONS_WITH_VALUE: Mapping[str, frozenset[str]]`: per family, the options that take a separate value (`python`: `-W`, `-X`, `-Q`; `bash`, `sh`, `zsh`, `dash`, `ksh`: `-o`, `-O`; `perl`: `-I`, `-M`, `-m`, `-x`; `ruby`: `-I`, `-r`, `-C`; `node`: `-r`, `--require`, `--import`, `--loader`).
  - `executions.STOP_OPTIONS: frozenset[str] = {"-c", "-e", "-m", "-p", "--eval", "--print", "-"}`: inline code or a module; no script.
  - `executions.script_argument(family: str, argv: Sequence[str]) -> str | None`: walks `argv[1:]`, skipping options and the values of `OPTIONS_WITH_VALUE[family]`; a `STOP_OPTIONS` member ends the search with `None`; returns the first other argument. It makes no file-system call.
  - `executions.script_roots(home_dir: Path) -> list[Path]`: the home folder, `/private/tmp`, `/private/var/folders`, `/opt/homebrew`, `/usr/local`, `/Users/Shared`. Only a script under one of them is ever opened.
  - `executions.recognise_script(identity: Identity, exe_path: str | None, argv: Sequence[str], cwd: str, guard: Guard) -> tuple[ScriptRef, bool] | None`, the script and whether its file was checked:
    - the family comes from `INTERPRETER_IDS` when `identity.cls` is `platform` or `team` (`how="identifier"`), else from `interpreter_family` of the executable's name (`how="name"`);
    - the candidate comes from `script_argument`; a relative one is joined to `cwd` as text, with no folding: `guard.resolve` walks it the way the kernel does, and a `..` after a link is another file than the folded text;
    - `guard.resolve(candidate, must_exist=True)` is the only file-system work done for the candidate before hashing, and it decides:
      - it succeeds: the candidate is the script (checked: true), known by the resolved path;
      - it refuses with `missing`: there is no script (`None`);
      - it refuses for any other reason (a guarded folder, a loop, a path that cannot be examined): the candidate is taken at the process's word (checked: false), known by the claimed path (through `safety.canonical_hint`), and nothing more is asked about it; its location is `unknown`, because the text is the process's own;
    - it is hashed only when it was checked, its name ends in one of `SCRIPT_EXTS` (`.py`, `.sh`, `.bash`, `.zsh`, `.command`, `.js`, `.mjs`, `.cjs`, `.ts`, `.rb`, `.pl`, `.php`, `.lua`), and `guard.read(path, script_roots(guard.home_dir))` returns its bytes (`script:sha256:…`). On `safety.Refused` or `OSError`, and for every other candidate, it is known by path (`script:path:…`) and never opened: the path is the process's own claim, and a claim must not make the cell read an arbitrary file.
  - `executions.ExecutionOrgan(kernel, guard: Guard, my_uid: int, known: Mapping[str, str])`, where `known` maps `str(ExecKey)` to the subject, loaded from the store's `executions` snapshot.
  - `ExecutionOrgan.poll(now: int) -> list[Event]`:
    - `exec_start` for each key not known, with `subject = identity.subject(key)` and `attrs`: `exec`, `cls`, `location` (`guard.location_class(path)`, so `unknown` when the kernel gives no path), `path`, `ppid`, `parent` (the parent's subject or `None`), `own` (uid equals `my_uid`), `launchd_child` (ppid is 1), `responsible` (subject or `None`), `script` (subject or `None`), `script_how`, `script_location` (`guard.location_class` of a checked script's resolved path; `unknown` for an unchecked one), `script_checked`;
    - `exec_end` for each known key no longer present, with `attrs`: `exec`, and `while_down` true when it was known from the snapshot and never seen by this instance;
    - arguments are read once, used, and not kept in any attribute or field.
  - `ExecutionOrgan.snapshot() -> dict[str, str]`: the open executions, for the store.
  - `ExecutionOrgan.subject_of(pid: int) -> str | None`: for the connection organ: the script's subject when the execution has a script, else the program's, so that a script's connections are its own evidence.
  - `exec_start` also carries `script_path` (the path the script is known by, or `None`) and `self` (true for the cell's own process). The cell's own children, the tools it runs, are not announced.

- [ ] **Step 1: Write the failing tests** (macOS-only unless marked body; every organ is built with a guard over a stand-in home under `tmp_path`)

```python
def test_interpreter_family():                               # body
    for name, fam in [("Python", "python"), ("python3.12", "python"), ("node", "node"), ("bash", "bash"), ("ruby3.3", "ruby"), ("ls", None)]:
        assert executions.interpreter_family(name) == fam
def test_recognise_script_table(tmp_path):                   # body; the scripts are real files under the stand-in home
    # ["python3", "<home>/w/x.py"] -> x.py, checked, "script:sha256:…"; ["python3", "x.py"] with cwd <home>/w -> the same subject
    # ["bash", "-o", "errexit", "<home>/w/x.sh"] -> x.sh; ["perl", "-I", "/tmp", "<home>/w/x.pl"] -> x.pl
    # ["python3", "-c", "print(1)"] -> None; ["python3", "-m", "http.server"] -> None; ["python3"] -> None
    # a non-interpreter -> None; a first argument that names nothing -> None
    # a script outside script_roots, and a script larger than MAX_READ -> checked, known by path
    # a script reached through a link -> known by the resolved path
def test_a_real_python_child_is_recognised_with_its_script(tmp_path):
    script = tmp_path / "work.py"; script.write_text("import time; time.sleep(30)")
    child = subprocess.Popen(["/usr/bin/python3", str(script)]); events = poll_until_seen(organ, child.pid)
    start = [e for e in events if e.kind == "exec_start" and e.attrs["path"].endswith("Python")][-1]
    assert start.attrs["script"].startswith("script:sha256:") and start.attrs["script_how"] == "identifier"
def test_a_relative_script_is_resolved_against_the_childs_directory(tmp_path): ...   # cwd=tmp_path, argv ["bash", "run.sh"]
def test_an_option_with_a_value_is_skipped(tmp_path): ...    # ["bash", "-o", "errexit", script]
def test_a_script_in_a_guarded_folder_is_taken_unchecked_and_untouched(tmp_path, monkeypatch): ...   # body: "script:path:…", script_checked False; sense_touch reports no touch
def test_a_script_behind_a_link_into_a_guarded_folder_is_untouched(tmp_path, monkeypatch): ...   # body: <home>/w/run.py -> <home>/Documents/real.py: unchecked, known by the claimed path, no touch
def test_a_claimed_script_without_a_script_extension_is_never_opened(tmp_path, monkeypatch): ...   # body: ["bash", "<home>/.ssh/id_rsa"]: os.open is never called for it; "script:path:…"
def test_an_execution_without_a_path_has_location_unknown(): ...   # body, fake kernel: path None -> attrs["location"] == "unknown"
def test_dotdot_after_a_link_is_walked_the_kernels_way(tmp_path): ...   # body: <home>/src/L -> src/deep/sub; the claim <home>/src/L/../quiet/tool.py names src/deep/quiet/tool.py, and that file is the one hashed, not src/quiet/tool.py
def test_an_unchecked_script_has_location_unknown(tmp_path): ...   # body: a script in the stand-in Documents, and one written /.vol/1/2: script_location "unknown"
def test_exec_inside_one_process_is_two_executions():
    child = subprocess.Popen(["/bin/sh", "-c", "sleep 1; exec /bin/sleep 30"])
    events = poll_for(organ, 3.0); mine = [e for e in events if e.attrs.get("exec", "").startswith(f"{child.pid}.")]
    kinds = [(e.kind, e.subject) for e in mine]
    assert ("exec_start", "program:platform:com.apple.sleep") in kinds and len({e.attrs["exec"] for e in mine if e.kind == "exec_start"}) == 2
def test_an_execution_is_announced_once_and_closed_once(): ...   # 5 polls while a child runs, then it exits: 1 start, 1 end
def test_known_executions_from_the_snapshot_are_not_announced_again(): ...
def test_a_snapshot_execution_that_is_gone_ends_while_down(): ...
def test_no_argument_text_in_any_event(tmp_path):
    child = subprocess.Popen(["/bin/sleep", "30", "--token=SECRETMARKER"])
    assert all("SECRETMARKER" not in json.dumps(dict(e.attrs)) for e in poll_until_seen(organ, child.pid))
def test_another_users_process_has_no_script_and_no_responsible(): ...   # pid 1's exec_start: own False, script None, responsible None
```

- [ ] **Step 2: Run** the tests. Expected: FAIL.
- [ ] **Step 3: Implement.** One `kernel.key` call per pid per poll; `identity`, `path`, `args_cwd` and `responsible` only for a key not yet known. Parents are resolved after all new executions of a poll are identified.
- [ ] **Step 4: Run** the task's tests, then the full suite. Expected: PASS.
- [ ] **Step 5: Commit** `feat(gate): sense executions and scripts`

### Task 5: Connections

**Files:**
- Create: `sense/organs/connections.py`, `tests/sense_fixtures/lsof_sample.txt`
- Test: `tests/test_sense_connections.py`

**Interfaces:**
- **Consumes:** `safety.run_tool`, `model.Event`.
- **Produces:**
  - `connections.Socket(pid: int, proto: str, local_port: int | None, remote: tuple[str, int] | None, listening: bool)`.
  - `connections.parse_lsof(text: str) -> list[Socket]`: one per `n` line; TCP connected sockets only with `TST=ESTABLISHED`; `TST=LISTEN` gives `listening=True`; UDP only when the name has a remote end; never raises.
  - `connections.direction(sock: Socket, listening_ports: frozenset[int]) -> str`: `"loopback"` when the remote address is in `127.0.0.0/8` or `::1`; else `"in"` when `local_port` is in `listening_ports`; else `"out"`.
  - `connections.ConnectionOrgan(subject_of: Callable[[int], str | None])`; `poll(now: int) -> list[Event]`: runs `run_tool("lsof", ["-nP", "-i", "-F", "pcnPTt"])`; emits one `connection` event per `(pid, remote, direction)` not already emitted for that pid, with `subject = subject_of(pid)` and `attrs`: `remote` (`"addr:port"`), `proto`, `direction`. A pid with no known subject is skipped. A non-zero return code is an `organ_failure` event. `ConnectionOrgan.snapshot() -> dict[str, str]` returns `{}`: it keeps nothing across restarts.

- [ ] **Step 1: Write the failing tests**

```python
def test_parse_lsof_fixture():                               # body; the fixture holds IPv4, IPv6, UDP, LISTEN and garbage lines
def test_direction():                                        # body
    listen = frozenset({8080})
    assert direction(Socket(1, "TCP", 51000, ("93.184.216.34", 443), False), listen) == "out"
    assert direction(Socket(1, "TCP", 8080, ("203.0.113.9", 51000), False), listen) == "in"
    assert direction(Socket(1, "TCP", 51000, ("127.0.0.1", 8080), False), listen) == "loopback"
    assert direction(Socket(1, "TCP", 51000, ("::1", 8080), False), listen) == "loopback"
def test_a_real_client_and_server(tmp_path):                 # macOS: two children over a non-loopback interface address
    # the client's event has direction "out"; the server's accepted socket has direction "in"; skip when the host has no such address
def test_a_long_lived_connection_is_reported_once(): ...     # body, with a fake run_tool returning the same text three times
def test_lsof_failure_is_an_organ_failure_event(): ...       # body
@given(st.text(max_size=2000))
def test_parse_lsof_never_raises(text): connections.parse_lsof(text)
```

- [ ] **Step 2: Run** the tests. Expected: FAIL.
- [ ] **Step 3: Implement.** Write the fixture by hand in the format in "Verified platform facts", with documentation addresses only.
- [ ] **Step 4: Run** the task's tests, then the full suite. Expected: PASS.
- [ ] **Step 5: Commit** `feat(gate): sense connections with direction`

### Task 6: Startup items

**Files:**
- Create: `sense/organs/startup.py`
- Test: `tests/test_sense_startup.py`

**Interfaces:**
- **Consumes:** `safety.Guard`, `safety.canonical_hint`, `safety.join_key`, `executions.interpreter_family`, `executions.script_argument`, `model`.
- **Produces:**
  - `startup.FOLDERS(home_dir: Path) -> list[tuple[Path, str]]`: `~/Library/LaunchAgents` (`user-agent`), `/Library/LaunchAgents` (`system-agent`), `/Library/LaunchDaemons` (`daemon`).
  - `startup.Item(path: str, scope: str, fingerprint: str, readable: bool, label: str | None, program: str | None, script: str | None)`.
  - `startup.read_item(path: Path, scope: str, guard: Guard) -> Item`. It never raises and always returns an item: launchd loads a plist that is a link, so an item that cannot be read is still a startup item.
    - `startup.item_roots(home_dir: Path) -> list[Path]`: the three startup folders, `/Applications`, `~/Applications`, `/Library`, `/System/Library`, `/opt/homebrew` and `/usr/local`;
    - the bytes come from `guard.read(path, item_roots(guard.home_dir))`: a link to a plist in one of those places is read; a link to anywhere else is an item that cannot be read (`outside_roots`), so a planted link never makes the cell open the owner's private files;
    - readable: `fingerprint` is the SHA-256 of the bytes; `label` is `Label`; `program` is `Program` when present, else `ProgramArguments[0]`; when the program's name is an interpreter family, `script` is `script_argument(family, ProgramArguments)`, which touches no file;
    - not readable (`safety.Refused`, `OSError`, not a plist, not a dictionary, a value of the wrong type): `readable` is false, `fingerprint` is `"unreadable:<why>"` with `<why>` the refusal's reason, `"io"` or `"not_a_plist"`, and `label`, `program` and `script` are `None`;
    - a `program` that is an absolute path is stored with links followed, `str(guard.resolve(Path(program)))`, when that does not refuse, else as `safety.canonical_hint(program)`. Any other `program` text is stored as it is.
  - `startup.StartupOrgan(guard: Guard, previous: Mapping[str, str])`, where `previous` maps a plist path to its fingerprint, from the store.
  - `StartupOrgan.poll(now: int) -> list[Event]`:
    - each folder of `FOLDERS(guard.home_dir)` is listed with `guard.listdir(folder, [folder])`; every name ending in `.plist` is an item, whatever kind of file it is; other names are ignored; a name that does not encode as UTF-8 is an item that cannot be read, with its path stored through `backslashreplace`;
    - a folder that does not exist (`Refused` with reason `missing`) has no items;
    - any other failure to list a folder is one `organ_failure` event, and that folder's known items stay as they were: nothing is reported removed;
    - a `startup_item` event with `subject = "startup:<path>"` for each new, changed or removed item; `attrs`: `change` (`"new"`, `"changed"`, `"removed"`), `scope`, `readable`, `label`, `program`, `program_location` (`guard.location_class(program)` for an absolute path, else `unknown`), `script`.
  - `StartupOrgan.snapshot() -> dict[str, str]`; `StartupOrgan.programs() -> dict[str, str]`: `safety.join_key(program)` to startup subject, for every item whose `program` is an absolute path, for Decision 6.

- [ ] **Step 1: Write the failing tests** (body; a stand-in home under `tmp_path`, and `FOLDERS` patched to three folders under it)

```python
def test_program_wins_over_program_arguments(tmp_path): ...  # Program="/private/tmp/.h/implant", ProgramArguments=["/usr/bin/true"] -> program is the implant
def test_interpreter_target_reports_its_script(tmp_path): ...# ["/bin/sh", "/tmp/evil.sh"] -> program "/bin/sh", script "/tmp/evil.sh"
def test_new_changed_and_removed(tmp_path): ...              # three polls: new, changed (bytes differ), removed
def test_a_change_while_down_is_seen_at_start(tmp_path): ... # previous holds the old fingerprint -> first poll emits "changed"
def test_first_ever_poll_reports_existing_items_as_new(tmp_path): ...
def test_an_item_that_cannot_be_read_is_still_reported(tmp_path): ...   # a broken plist, a FIFO, a folder and a file over MAX_READ, each named *.plist, under a 5 s alarm: one "new" event each, readable False, program None
def test_a_link_into_a_guarded_folder_is_reported_unreadable_and_untouched(tmp_path, monkeypatch): ...   # fingerprint "unreadable:guarded"; sense_touch reports no touch
def test_a_link_to_a_plist_under_an_item_root_is_read(tmp_path): ...  # label and program come from the target
def test_a_link_to_a_file_outside_the_item_roots_is_never_opened(tmp_path, monkeypatch): ...   # a link to <home>/.ssh/key: fingerprint "unreadable:outside_roots"; os.open is never called for the target
def test_an_unreadable_item_that_becomes_readable_is_changed(tmp_path): ...
def test_names_that_do_not_end_in_plist_are_ignored(tmp_path): ...   # .DS_Store, x.plist.bak
def test_a_missing_folder_has_no_items_and_is_no_failure(tmp_path): ...
def test_a_listing_failure_is_reported_and_removes_nothing(tmp_path, monkeypatch): ...   # poll 1 lists two items; poll 2's listing refuses: one organ_failure, no "removed"; poll 3 lists again: no event
def test_programs_maps_the_join_key_to_the_subject(tmp_path): ...   # a program reached through a link, and one written in another letter case: programs() holds safety.join_key of the stored path
@given(st.binary(max_size=4096))
def test_read_item_never_raises(data): ...
```

- [ ] **Step 2–4:** run and see them fail; implement; run the task's tests and the full suite. Expected: PASS.
- [ ] **Step 5: Commit** `feat(gate): sense startup items`

### Task 7: Sign-ins and the gate's own files

**Files:**
- Create: `sense/organs/signins.py`, `sense/organs/selfwatch.py`, `tests/sense_fixtures/last_c_locale.txt`
- Test: `tests/test_sense_signins.py`, `tests/test_sense_selfwatch.py`

**Interfaces:**
- **Consumes:** `safety.run_tool`, `safety.Guard`, `tesseract_gate.release.installed_files`, `tesseract_gate.release.code_digest`, `model.Event`.
- **Produces:**
  - `signins.SignIn(user: str, tty: str, source: str, when: str)`; `source` is the host column, or `"local"` when it is empty.
  - `signins.parse_last(text: str) -> list[SignIn]`: lines of the C locale; `reboot`, `shutdown` and the trailing `wtmp begins` line are skipped; never raises.
  - `signins.SigninOrgan(previous: Mapping[str, str])`, keyed by the SHA-256 of each line already reported.
  - `SigninOrgan.poll(now: int) -> list[Event]`: runs `run_tool("last", ["-n", "50"], env={"LC_ALL": "C", "PATH": "/usr/bin:/bin"})`; a `signin` event per line not reported before, `subject = "signin:<user>@<source>"`, `attrs`: `tty`, `when`. `SigninOrgan.snapshot() -> dict[str, str]`.
  - `selfwatch.watched(home: Home, guard: Guard) -> dict[str, Path]`: relative name to path for `config.toml`, every name under `keys/`, `trust/root.json`, every name under `trust/certs/`. The two folders are listed with `guard.listdir(folder, [home.root])`; a folder that does not exist has no names. Empty when the home has no `trust/` folder, which is asked through `guard.resolve(home.trust, must_exist=True)`.
  - The installed package is one more entry, named `package`, whose value is `release.code_digest(release.installed_files())`. An upgrade is then one change, not one per file. When `guard.is_guarded(package_root)` is true, the package is not read and the value is `"unreadable:guarded"`.
  - `selfwatch.SelfOrgan(home: Home, guard: Guard, previous: Mapping[str, str], package_root: Path | None = None)`; `package_root` defaults to the folder of `tesseract_gate.release`.
  - `SelfOrgan.poll(now: int) -> list[Event]`: the value of each watched file is the SHA-256 of `guard.read(path, [home.root])`, or `"unreadable:<why>"` when that refuses or fails; it adds the `package` entry; a `gate_file` event with `subject = "gatefile:<name>"` and `attrs["change"]` in `("new", "changed", "removed")` for each difference from `previous`. The first poll with an empty `previous` records the snapshot and emits nothing. A folder that cannot be listed, for a reason other than not existing, is one `organ_failure` event, and the names known under it stay as they were. `SelfOrgan.snapshot() -> dict[str, str]`.

- [ ] **Step 1: Write the failing tests** (body)

```python
def test_parse_last_c_locale_fixture(): ...                  # remote host, local console, "still logged in", reboot and wtmp lines
def test_a_line_is_reported_once(): ...                      # two polls with the same output: events only from the first
def test_a_line_seen_before_a_restart_is_not_reported_again(): ...
def test_last_runs_in_the_c_locale(monkeypatch): ...         # the env passed to run_tool has LC_ALL=C
def test_real_last_is_the_same_under_a_day_first_locale(monkeypatch): ...   # macOS: with LANG and LC_ALL set to tr_TR.UTF-8 in os.environ, poll() yields the same records as under C
def test_last_failure_is_an_organ_failure_event(): ...
@given(st.text(max_size=2000))
def test_parse_last_never_raises(text): signins.parse_last(text)
def test_no_gate_home_means_no_events(tmp_path): ...
def test_first_poll_is_a_baseline(gate_home): ...            # no events, snapshot filled
def test_changed_new_and_removed_gate_files(gate_home): ...  # append to a cert, add a file under keys/, remove one
def test_a_package_change_is_one_event(gate_home, monkeypatch, tmp_path): ...   # package_root under tmp_path; installed_files patched to differ -> exactly one gate_file event, subject "gatefile:package"
def test_a_package_in_a_guarded_folder_is_not_read(gate_home, monkeypatch): ...   # package_root under the stand-in ~/Desktop: value "unreadable:guarded"; installed_files is never called
def test_a_gate_file_that_cannot_be_read_is_reported_not_skipped(gate_home): ...   # a FIFO at trust/root.json, under a 5 s alarm: value "unreadable:not_regular"; a file in its place is one "changed" event
def test_a_listing_failure_keeps_what_was_known(gate_home, monkeypatch): ...   # listdir refuses for keys/: one organ_failure, no "removed" event
def test_a_change_while_down_is_seen_at_start(gate_home): ...
```

- [ ] **Step 2–4:** run and see them fail; implement; run the task's tests and the full suite. Expected: PASS.
- [ ] **Step 5: Commit** `feat(gate): sense sign-ins and the gate's own files`

### Task 8: Evidence and rules

**Files:**
- Create: `sense/evidence.py`, `sense/rules.py`, `sense/rules.json`
- Test: `tests/test_sense_evidence.py`, `tests/test_sense_rules.py`

**Interfaces:**
- **Consumes:** `model.Event`, `model.FACTS`, `sense.WINDOW`, `safety.join_key`.
- **Produces:**
  - `rules.Rules(id: str, weights: Mapping[str, int], alert_at: int, act_at: int, window: int)`, frozen; `id` is the SHA-256 of the canonical JSON.
  - `rules.parse(data: bytes) -> Rules`: raises only `ValueError`, for: not a JSON object; a duplicate key; a key other than `v`, `weights`, `alert_at`, `act_at`, `window`; a `window` that is not an int from 3,600 to 2,592,000 (a file without one gets `sense.WINDOW`); `v != 1`; a weight name outside `model.FACTS`; a missing fact; a weight that is not an int from 0 to 1000; `not 0 < alert_at < act_at`.
  - `rules.load(folder: Path | None) -> Rules`: `folder/rules.json` when it exists, else the packaged file. `rules.load_path(path: Path) -> Rules` reads one rule file by its own path. Both read without following a link, a regular file only, at most 64 KiB, and raise `ValueError` for anything else.
  - `rules.json`, the first cut:

    ```json
    {"v": 1, "alert_at": 70, "act_at": 100, "window": 90000,
     "weights": {"new_identity": 10, "new_code": 20, "user_writable_start": 30, "new_destination": 30,
                 "startup_new": 40, "startup_changed": 40, "started_by_startup": 30,
                 "new_signin_source": 70, "gate_file_changed": 70}}
    ```
  - `evidence.Verdict(ts: int, subject: str, score: int, verdict: str, facts: tuple[str, ...])`; `verdict` in `("would_alert", "would_act")`.
  - `evidence.score(facts: frozenset[str], rules: Rules) -> int`: the sum of the weights.
  - `evidence.Engine(rules: Rules, seen: Mapping[str, int] | None = None)`: `seen` maps a key to the time it was first seen. The startup map is built only from `startup_item` events that are applied.
  - `evidence.warmed(rules, seen, old_startup_events, window_events) -> Engine`: builds an engine, applies the two sequences in that order and drops the verdicts (Decision 1).
  - `evidence.Applied(verdicts: tuple[Verdict, ...], keys: tuple[tuple[str, str], ...])`: `keys` are the `(key, kind)` pairs the event touched: its subject, a script subject, a destination key (`kind` `"dest"`).
  - `Engine.apply(event: Event) -> Applied`: derives facts, adds them to the subject's window, and returns a verdict for each subject whose level rose (nothing → would_alert, would_alert → would_act). A level is reported once until the subject's evidence has dropped below it.

Facts, each attached to the named subject. "New" means the key is not in `seen` and has not been applied before:

| event | condition | subject | fact |
|---|---|---|---|
| `exec_start` | `cls` is `platform` or `team`, and the subject is new | the program | `new_identity` |
| `exec_start` | `cls` is `local`, `unsigned` or `unknown`, and the subject is new | the program | `new_code` |
| `exec_start` | `cls` is `local`, `unsigned` or `unknown`, and `location` is `downloads`, `temporary`, `user_writable`, `volume` or `unknown` | the program | `user_writable_start` |
| `exec_start` | `script` is set and new | the script | `new_code` |
| `exec_start` | `script` is set and `script_location` is `downloads`, `temporary`, `user_writable`, `volume` or `unknown` | the script | `user_writable_start` |
| `exec_start` | `launchd_child` is true and the execution's join text (its `script_path`, else its `path`) matches a startup item | the script, else the program | `started_by_startup` |
| `startup_item` | `change` is not `removed`, and its join text (its `script`, else its `program`) matches an execution that launchd started within the window | that execution's script, else its program | `started_by_startup` |
| `connection` | `direction` is `out`, and the key `dest:<subject>:<remote>` is new | the program | `new_destination` |
| `startup_item` | `change` is `new` | the startup item | `startup_new` |
| `startup_item` | `change` is `changed` | the startup item | `startup_changed` |
| `signin` | the subject is new | the sign-in source | `new_signin_source` |
| `gate_file` | any | the gate file | `gate_file_changed` |

A `startup_item` event sets that item's entry in the startup map to the `safety.join_key` of its join text when that text is an absolute path, and drops the item's earlier entry; an event whose `readable` is false keeps the earlier entry; `removed` takes it out. An `exec_start` whose `self` is true gets no fact. A `connection` event's subject is the script when its execution has one. The engine's clock counts forward seconds between applied events only. A fact leaves a subject's window `rules.window` seconds after it joined.

- [ ] **Step 1: Write the failing tests** (body)

```python
def test_rules_shipped_default(): ...                        # parses; id is 64 hex; alert_at 70, act_at 100, window 90000
@pytest.mark.parametrize("change", ["duplicate_key", "unknown_fact", "missing_fact", "alert_not_below_act", "negative_weight", "extra_key", "v2"])
def test_rules_parse_rejects(change): ...
def test_local_rules_override_the_default(tmp_path): ...
@given(st.binary(max_size=4096))
def test_rules_parse_raises_only_value_error(data): ...
def test_two_observations_of_one_program_reach_what_neither_reaches_alone():
    eng = Engine(R); a = eng.apply(start(cls="local", location="downloads", subject="program:code:aa"))   # 20 + 30 = 50
    b = eng.apply(conn(subject="program:code:aa", remote="203.0.113.9:443", direction="out"))             # + 30 = 80
    assert a.verdicts == () and [(v.verdict, v.score) for v in b.verdicts] == [("would_alert", 80)]
    assert ("program:code:aa", "program") in a.keys and ("dest:program:code:aa:203.0.113.9:443", "dest") in b.keys
def test_exactly_the_threshold_alerts_and_acts(): ...        # a score equal to alert_at alerts; equal to act_at acts
def test_one_below_the_threshold_does_nothing(): ...
def test_inbound_and_loopback_connections_add_nothing(): ...
def test_a_known_destination_adds_nothing(): ...
def test_a_startup_item_joins_its_program_only_through_launchd(): ...   # same path, launchd_child False -> no fact; True -> started_by_startup
def test_a_removed_startup_item_no_longer_joins(): ...
def test_a_changed_startup_item_joins_only_its_new_program(): ...
def test_the_join_ignores_letter_case_and_the_data_volume_prefix(): ...   # item program "/Applications/X.app/Contents/MacOS/x"; path "/System/Volumes/Data/applications/x.app/Contents/MacOS/X" joins
def test_local_code_without_a_path_or_on_a_volume_is_not_quiet(): ...   # cls "local", location "unknown" and "volume": user_writable_start each time
def test_signin_and_gate_file_facts_stay_on_their_own_subjects(): ...   # a program's score is unchanged by them
def test_a_fact_leaves_the_window_after_24_hours(): ...
def test_a_level_is_reported_once_until_it_drops(): ...
def test_seen_keys_are_not_new(): ...                        # seen={"program:code:aa": 1} -> no new_code
def test_a_new_team_app_alone_stays_quiet(): ...             # new_identity only: 10
@given(events())                                             # a strategy over well-formed and malformed events
def test_engine_never_raises_and_scores_are_sums(evs): ...   # every verdict's score == score(its facts) and >= alert_at
```

- [ ] **Step 2–4:** run and see them fail; implement; run the task's tests and the full suite. Expected: PASS.
- [ ] **Step 5: Commit** `feat(gate): sense evidence on subjects and the draft rules`

### Task 9: The observer

**Files:**
- Create: `sense/observer.py`
- Test: `tests/test_sense_observer.py`

**Interfaces:**
- **Consumes:** Tasks 1–8.
- **Produces:**
  - `observer.Organs`: a mapping from organ name (the keys of `INTERVALS`) to an object with `poll(now: int) -> list[Event]` and `snapshot() -> dict[str, str]`. `observer.live_organs(home: Home, store: Store, guard: Guard) -> Organs` builds the five real organs from the store's snapshots: `ExecutionOrgan(kernel, guard, os.geteuid(), …)`, `ConnectionOrgan(<that organ's subject_of>)`, `StartupOrgan(guard, …)`, `SelfOrgan(home, guard, …)`, `SigninOrgan(…)`.
  - `observer.Clock(wall: Callable[[], float], mono: Callable[[], float])`.
  - `observer.Observer(folder: Path, store: Store, organs: Organs, rules: Rules, clock: Clock)`.
  - `Observer.tick() -> None`:
    1. runs each organ whose interval (times the stretch factor) has passed on the monotonic clock, in the order `executions`, `connections`, `startup`, `self`, `signins`;
    2. every organ call is wrapped: an organ that raises anything is recorded as an `organ_failure` event whose `why` is the exception's class name, and the tick goes on;
    3. `organ_failure` events, raised or returned by an organ, are stored at most once per hour for each organ, `why` and `scope` together, so that a standing failure of one folder does not hide the first failure of another; one poll can return events and a failure together;
    4. each event is stored and applied to the engine, in the order the organ returned it; every key in `Applied.keys` is touched in the entities with the wall time or `clock_high`, whichever is later; each verdict is stored with `rules.id`;
    5. after an organ's events are stored, its snapshot is saved: events first, the snapshot last, so that a crash between the two repeats an event instead of losing a change;
    6. meta `last_tick` (wall), `last_count` (the open executions after the executions organ ran), `stretch` and `clock_high` are updated;
    7. every time passed to the store is a whole number.
  - Gaps: at construction and in each tick, when the wall time since `last_tick` is more than 120 s, a `gap` event with `attrs` `from` and `to` is stored.
  - Clock: when the wall clock is behind `last_tick`, a `clock_back` event is stored once per occurrence, and the tick still runs every due organ. The observer keeps the highest wall time it has seen in meta `clock_high`; the time it passes to `store.touch` is never below it, so a key first seen while the clock is behind does not read as long known.
  - Cost: every 600 s it takes `resource.getrusage` for self and children; above `BUDGET` of the wall time, the stretch factor doubles (at most 4); below half of `BUDGET` for 1800 s, it halves (at least 1).
  - Pruning: once per UTC day, `store.prune` and `store.drop_old_aside`, never while an `events()` iterator of the store is open. It is skipped on the first day after the wall clock jumped ahead of `clock_high` by more than a day: a clock that ran ahead by mistake is usually corrected within minutes, and one prune under it would erase the record.
  - `observer.run(home: Home, *, once: bool = False, agent: bool = False, stop: Callable[[], bool] | None = None) -> int`:
    - off macOS: prints the message from Global Constraints, returns 2;
    - builds `guard = safety.Guard(Path.home())`; a home that cannot be walked (`ValueError`) prints why and returns 20, or 0 when `agent` is true;
    - when `guard.kernel_nofollow` is false: prints `this system does not offer what the cell needs to walk paths safely` and returns 20, or 0 when `agent` is true;
    - when `guard.is_guarded(home.root)` is true: prints `<path> is in a folder the system guards, or cannot be examined; the cell does not run there` and returns 20, or 0 when `agent` is true; nothing under the home is touched;
    - makes the cell's folder with `safety.cell_folder` (a `Refused` or an `OSError` from it prints what failed and returns 23), then takes `store.run_lock`, before the record is opened; when the lock is held: prints `another gate sense run is running` and returns 20, or 0 when `agent` is true, so that launchd does not start it again; a process without the lock never opens or moves the record;
    - opens the store; on `StoreBroken` (malformed, not the cell's record, a planted or orphaned side file, or a newer schema after a downgrade) it calls `store.move_aside(folder, <the highest wall time seen>)` and tries again, at most three rounds, then returns 23; `move_aside` returning `None` means nothing was moved, and the next round simply opens; the path it returns is not examined; after a round that moved something, meta `reset_at` is set in the new record;
    - an `OSError` or `sqlite3.OperationalError` while opening (a lock file that is not a regular file, a record busy past the wait, a full disk) prints what failed and returns 23; the record is not moved aside for these;
    - loads the rules with `rules.load(folder)`; on `ValueError` it uses the packaged rules and sets meta `rules_error` to a short text, cleared when the local file parses again;
    - warms the engine from the record: `evidence.warmed(rules, *store.warmup(at, rules.window))` (Decision 1), with `at` one second past the highest wall time seen (the later of the wall clock and meta `clock_high`), so that events stored in the last second before a restart are inside the warm-up; a `sqlite3.OperationalError` from the warm-up prints what failed and returns 23;
    - with `once`, runs one tick and returns 0; otherwise loops with a 1 s sleep until `stop()` is true or `SIGTERM` arrives, then saves the snapshots and returns 0;
    - ten consecutive ticks that raise end the loop with 23; a tick that raises `StoreBroken` ends it at once, and the next start recovers the record.

- [ ] **Step 1: Write the failing tests** (body unless marked; scripted organs replay prepared events; a test with real organs sets `HOME` to a stand-in folder first)

```python
def test_events_are_stored_touched_and_scored(tmp_path): ... # one tick with two scripted events -> 2 events, entities, 1 verdict
def test_an_organ_runs_only_when_its_interval_has_passed(tmp_path): ...
def test_a_raising_organ_is_recorded_and_the_others_still_run(tmp_path): ...
def test_organ_failure_is_recorded_once_an_hour(tmp_path): ...   # both kinds: an organ that raises every tick, and one that returns an organ_failure event every tick
def test_evidence_adds_up_across_a_restart(tmp_path): ...    # start from downloads, restart, connection out: one would_alert, as in one continuous run
def test_a_restart_does_not_report_a_level_twice(tmp_path): ...
def test_a_startup_target_seen_before_its_item_is_joined(tmp_path): ...   # scripted organs in the order the real ones deliver: the launchd start, then the item
def test_a_second_run_never_opens_or_moves_a_broken_record(tmp_path): ...   # a real subprocess holds the run lock; sense.db is garbage: the second run returns 20 and the garbage is still in place
def test_a_bad_local_rule_file_falls_back_and_is_reported(tmp_path): ...   # rules.json is "{": the tick runs with the packaged rules and meta rules_error is set; a good file clears it
def test_a_clock_that_ran_ahead_does_not_prune_at_once(tmp_path): ...   # the wall clock jumps 400 days: no event is pruned on that day; back to normal: nothing was lost
def test_a_key_first_seen_while_the_clock_is_behind_is_not_long_known(tmp_path): ...   # first_seen is not below clock_high
def test_a_gate_home_in_a_guarded_folder_is_refused_untouched(tmp_path, monkeypatch): ...   # macOS: HOME is a stand-in, the gate home under its Documents: 20, and 0 as an agent; sense_touch reports no touch; no store is made
def test_a_gap_is_recorded_after_downtime(tmp_path): ...     # last_tick 10 minutes ago -> one gap event with from/to
def test_a_clock_moving_back_is_recorded_and_sensing_goes_on(tmp_path): ...
def test_over_budget_stretches_and_under_budget_relaxes(tmp_path, monkeypatch): ...
def test_a_second_run_exits_20_and_0_as_an_agent(tmp_path): ...   # a real subprocess holds the lock
def test_a_malformed_store_is_moved_aside_and_reported(tmp_path): ...   # run(once=True) -> 0; sense.db.broken-* exists; meta reset_at set
def test_recovery_stops_after_three_rounds(tmp_path, monkeypatch): ...   # Store.open raises StoreBroken every time: 23, and move_aside was called three times
def test_a_tick_that_raises_store_broken_ends_the_loop_at_once(tmp_path, monkeypatch): ...
def test_organ_failures_are_limited_by_organ_reason_and_scope(tmp_path): ...   # two folders of one organ fail every tick: two events in the hour, not one and not hundreds
def test_a_busy_store_is_not_moved_aside(tmp_path): ...      # another connection holds it for 1 s; nothing renamed
def test_ten_failing_ticks_end_the_loop_with_23(tmp_path, monkeypatch): ...
def test_live_equals_replay(tmp_path): ...                   # the stored verdicts equal Engine over store.events() with the same seeds
def test_arguments_never_reach_the_store(tmp_path):          # macOS, real organs
    # `/bin/sleep 30 --token=…` exits at once on this macOS, so the child is a Python that keeps its arguments and dies when terminated
    child = subprocess.Popen(["/usr/bin/python3", "-c", "import time; time.sleep(30)", "--token=SECRETMARKER-7f3a"])
    assert any("SECRETMARKER-7f3a" in a for a in kernel.args_cwd(child.pid)[0])     # the kernel really holds the marker
    observer.run(home, once=True)
    blob = b"".join(p.read_bytes() for p in (home.root / "sense").iterdir() if p.is_file())   # every file: the log (-wal) holds the newest events
    assert b"SECRETMARKER-7f3a" not in blob
def test_restart_closes_what_ended_and_keeps_what_runs(tmp_path):   # macOS, real organs
    # two children; run once; kill one; run once again: exactly one exec_end (while_down true) and no second exec_start for the survivor
def test_a_real_tick_sees_most_processes(tmp_path): ...      # macOS: meta last_count within 25 of len(kernel.list_pids())
```

- [ ] **Step 2–4:** run and see them fail; implement; run the task's tests and the full suite. Expected: PASS.
- [ ] **Step 5: Commit** `feat(gate): the sense observer`

### Task 10: Evaluation, reports and the commands

**Files:**
- Create: `sense/evaluate.py`, `sense/reports.py`
- Modify: `gate/src/tesseract_gate/cli.py`
- Test: `tests/test_sense_reports.py`, `tests/test_sense_cli.py`

**Interfaces:**
- **Consumes:** `Store`, `Engine`, `rules`, `observer.run`, `kernel.list_pids`, `prompts.visible`.
- **Produces:**
  - `evaluate.replay(store: Store, rules: Rules, since: int | None = None) -> list[Verdict]`: the observer's own warm-up, `evidence.warmed(rules, *store.warmup(at, rules.window))`, at `since` (or at `store.first_ts()` when `since` is `None`), then every later event in the order it was stored; it returns the verdicts from `at` on, in order. `gate sense eval --rules FILE` reads its file with `rules.load_path`.
  - `evaluate.summary(verdicts: Sequence[Verdict], first_ts: int) -> list[DaySummary]`, where `DaySummary(day: str, baseline: bool, alerts: Mapping[str, int], acts: Mapping[str, int])` counts distinct subjects per subject kind per UTC day; `baseline` is true for the first `BASELINE_DAYS` days from `first_ts`.
  - `evaluate.meets_bar(days: Sequence[DaySummary]) -> tuple[bool, str]`: over the non-baseline days, at most 3 alerting subjects on every day and at most 1 acting subject in every 7 consecutive days; the string says which day broke it.
  - `reports.status(folder: Path, now: int) -> str` and `reports.report(folder: Path, day: str) -> str`, with the content in spec 5.7. Every name, path and address goes through `prompts.visible`. Both use `Store.open_readonly` and say so plainly when there is no store yet. A record that cannot be read (`StoreBroken`, `sqlite3.OperationalError`, `OSError`) is said plainly too, and the command exits 23; a report never moves the record aside. `status` shows `Store.bad_rows` when it is not 0 and meta `rules_error` when it is set. An `events()` iterator is always exhausted or closed.
  - What the reports must know about the record and the organs (from their reviews):
    - `open_readonly` gives `None` when there is no record or it is not set up yet; a report may leave `sense.db-shm` and an empty `sense.db-wal` beside the record;
    - events come in stored order, so a report sorts them by time for display; a whole-record replay starts at `store.first_ts()`;
    - meta keys: `last_tick`, `last_count`, `stretch`, `clock_high`, `reset_at`, `prune_hold` (the day pruning is held after a clock jump), `rules_error` (an empty text means none);
    - every text that came from outside (a path, a label, a program, a user or host name, a subject) can hold newlines, terminal escapes and direction marks: it is printed through `prompts.visible`, one line each;
    - a subject `script:claim:<hex>` is a script that could not be checked and whose text is not stored: show it as such; a `connection` event with `more` stands for that many connections left out; `(local)` is a sign-in with an empty host column;
    - standing unreadable items are listed from the snapshots (a startup fingerprint or a gate file's value that begins `unreadable:`), since an unreadable item gives one event and is then silent;
    - the day's report lists the `startup_item` and `gate_file` events themselves, not only verdicts: a second change inside the window raises no second verdict;
    - one event can give two verdicts, and a verdict's time can be lower than an earlier one's; counts are of distinct subjects.
  - Commands, added as a `sense` group in `cli.py`; each calls into `sense/` and none needs an enrolled gate:
    - `gate sense run [--once] [--agent]` → `observer.run`;
    - `gate sense status`;
    - `gate sense report [--day YYYY-MM-DD]` (default: today, UTC);
    - `gate sense eval --rules FILE [--days N]` (replay from `N` days ago; default: the whole record): prints the day table, the subjects behind each count, and the `meets_bar` line. Exit 0 when the bar is met, 1 when not, 2 for a rule file that does not parse.

- [ ] **Step 1: Write the failing tests** (body)

```python
def test_replay_with_the_default_rules_equals_the_stored_verdicts(tmp_path): ...
def test_replay_is_deterministic(tmp_path): ...              # twice, same list
def test_replay_from_a_date_treats_earlier_entities_as_known(tmp_path): ...
def test_a_stricter_rule_file_changes_the_counts(tmp_path): ...
def test_summary_marks_the_first_three_days_as_baseline(): ...
def test_meets_bar():                                        # 3 alerts a day passes; 4 fails and names the day; 2 acts in one week fails
def test_status_without_a_store_says_so(tmp_path): ...
def test_status_shows_tick_count_gaps_reset_and_stretch(tmp_path): ...
def test_report_lists_each_section(tmp_path): ...            # identities, local code by location, scripts, destinations, startup items, sign-ins, verdicts
def test_names_are_escaped(tmp_path): ...                    # a path with "\x1b[31m" appears escaped in status and report
def test_reports_do_not_write(tmp_path): ...                 # the bytes of sense.db are unchanged after status and report; only sense.db-shm and sense.db-wal may appear beside it
def test_status_of_a_record_that_cannot_be_read_says_so_and_exits_23(tmp_path): ...   # garbage at sense.db: the text says so, the garbage is still in place
def test_cli_eval_exit_codes(tmp_path): ...                  # 0, 1 and 2
def test_cli_sense_needs_no_enrolled_gate(tmp_path, monkeypatch): ...   # GATE_HOME points at an empty folder; status exits 0
def test_cli_run_off_macos_exits_2(monkeypatch): ...
```

- [ ] **Step 2–4:** run and see them fail; implement; run the task's tests and the full suite. Expected: PASS.
- [ ] **Step 5: Commit** `feat(gate): gate sense status, report and eval`

### Task 11: Installing and removing

**Files:**
- Create: `sense/install.py`
- Modify: `gate/src/tesseract_gate/cli.py`
- Test: `tests/test_sense_install.py`

**Interfaces:**
- **Consumes:** `safety.Guard`, `safety.AGENT_LABEL`, `safety.run_tool`, `prompts.interactive`, `prompts.say`.
- **Produces:**
  - `install.LABEL = safety.AGENT_LABEL`; `install.plist_path(home_dir: Path) -> Path`: `~/Library/LaunchAgents/local.tesseract-gate.sense.plist`.
  - `install.guarded_problem(home_dir: Path, python: Path, package: Path, gate_home: Path) -> str | None`: names the first of the three for which `safety.Guard(home_dir).is_guarded` is true, with the sentence `<path> is in a folder the system guards, or cannot be examined; install the gate outside it (for example with uv tool install) and try again`.
  - `install.plist(python: Path, gate_home: Path) -> bytes`: `Label`; `ProgramArguments` `[python, "-I", "-m", "tesseract_gate.cli", "sense", "run", "--agent"]`; `EnvironmentVariables` `{"GATE_HOME": gate_home}`; `RunAtLoad` true; `KeepAlive` `{"SuccessfulExit": false}`; `ProcessType` `"Background"`; `LowPriorityIO` true; `Nice` 10; `ThrottleInterval` 30; `StandardErrorPath` `<gate home>/sense/agent.err`.
  - `install.install(home: Home, home_dir: Path, python: Path, package: Path) -> int`: at a terminal only (else exit 22 with the core's `OwnerNeeded`); macOS only (exit 2); refuses on `guarded_problem` (exit 20); creates `~/Library/LaunchAgents` when it is missing; writes the plist with an exclusive, non-following create after removing an older one of its own; `run_tool("launchctl", ["bootout", f"gui/{uid}/{LABEL}"])` (failure ignored), then `["bootstrap", f"gui/{uid}", plist]`; exit 0 when bootstrap returned 0, else 20 with the plist removed again.
  - `install.uninstall(home_dir: Path) -> int`: at a terminal only; `bootout`, then removes the plist; exit 0 also when nothing was installed.
  - Commands `gate sense install` and `gate sense uninstall`.
  - `KeepAlive` restarts the agent after a non-zero exit, at most every `ThrottleInterval` seconds. The `--agent` flag (Task 9) makes a second observer exit 0.
  - What the installer must know (from the reviews of the earlier tasks):
    - the plist is written as XML by `plistlib` and holds nothing but the keys above: no `LANG`, no `LC_*` (the organs set the locale of every tool themselves), no other environment; its name is lower-case `.plist`; every path in it is absolute;
    - it is written in one step: the bytes go to a new file beside it (exclusive, non-following create, mode 0600), which is then renamed over the plist's name, so launchd never loads half a file and a link planted at the name is replaced, never followed;
    - the cell's own startup organ must understand it: `startup.read_item` on the installed file gives a readable item whose program is the interpreter and whose `inline` is true (it starts a module, not a script file);
    - `install` writes nothing else: nothing into the gate home's `keys/` or `trust/certs/`, and it does not create or open the record;
    - after a successful bootstrap, `install` computes the self organ's `package` value once (`SelfOrgan(home, guard, {}).snapshot()` or the organ's own helper, through the guard) and, when it begins `unreadable:`, says one plain line with the reason (the text up to the next colon), for example a package whose files have a second name because the installer hard-linked them: the cell runs, but cannot watch its own code. The exit code stays 0;
    - `install` then says where the record is and to look at `gate sense status` in ten minutes; `uninstall` says that the record is kept and where it is. Neither prints a path without `prompts.visible`;
    - `uninstall` always works for the owner and leaves nothing loaded: it boots the agent out even when the plist file is already gone, and removes the plist even when the bootout fails. The cell never puts itself back: nothing in `sense/` calls `install`, and `gate sense run` never writes a startup item;
    - `launchctl` is reached only through `safety.run_tool` in the shapes it already allows; tests replace `run_tool` with a recorder and never start the real tool, and every `home_dir` in a test is a stand-in under `tmp_path`: nothing is ever written into the real `~/Library/LaunchAgents`.

- [ ] **Step 1: Write the failing tests** (body, with `run_tool` replaced by a recorder)

```python
def test_plist_contents(tmp_path): ...                       # parses with plistlib; the fields above; no launcher, no extra keys
def test_install_refuses_a_package_in_a_guarded_folder(tmp_path): ...   # package under ~/Desktop -> exit 20, nothing written, nothing run
def test_install_refuses_a_guarded_interpreter_and_home(tmp_path): ...
def test_install_writes_and_loads(tmp_path): ...             # recorder saw bootout then bootstrap gui/<uid> <plist>; exit 0
def test_failed_bootstrap_removes_the_plist(tmp_path): ...
def test_install_needs_a_terminal(tmp_path, monkeypatch): ...# exit 22
def test_uninstall_unloads_and_removes(tmp_path): ...
def test_uninstall_when_nothing_is_installed_is_ok(tmp_path): ...
def test_install_never_writes_through_a_link(tmp_path): ...  # a link planted at the plist path is replaced, its target untouched
def test_plist_runs_with_the_agent_flag(tmp_path): ...
def test_plist_has_no_locale_and_only_absolute_paths(tmp_path): ...
def test_plist_is_written_in_one_step(tmp_path): ...         # no moment at which the plist's name holds half a file; the temporary name is gone afterwards
def test_the_startup_organ_understands_the_installed_plist(tmp_path): ...   # readable, program = the interpreter, inline true
def test_install_says_when_the_package_cannot_be_read(tmp_path): ...       # a package file with a second name: one line with "link", exit 0
def test_install_writes_nothing_into_the_gate_home_but_nothing(tmp_path): ...   # keys/, trust/certs/ and the record are untouched or absent
def test_uninstall_removes_the_plist_even_when_bootout_fails(tmp_path): ...
def test_uninstall_boots_out_even_when_the_plist_is_gone(tmp_path): ...
```

- [ ] **Step 2–4:** run and see them fail; implement; run the task's tests and the full suite. Expected: PASS.
- [ ] **Step 5: Commit** `feat(gate): gate sense install and uninstall`

### Task 12: The rules as tests, planted defects, and the README

**Files:**
- Create: `tests/test_sense_rules_hold.py`, `tests/planted_defects.py`, `tests/test_sense_end_to_end.py`, `tests/sense_fixtures/stream.json`
- Modify: `gate/README.md`

**Interfaces — Produces:**
- `planted_defects.DEFECTS`: a list of `(name, file, old, new, test, macos)`: a source substitution, the test node ids that must fail with it (single tests, not whole files, so that the whole list runs in a few minutes on every CI job), and whether that test needs macOS. `python tests/planted_defects.py` copies `src/` to a temporary folder, applies one defect at a time, runs the named tests with `PYTHONPATH` set to the copy, `PYTHONDONTWRITEBYTECODE=1` and `-p no:cacheprovider`, and exits 1 if any defect survives or any substitution no longer matches the source. Off macOS it skips the defects marked `macos` and says how many it skipped.
- The first defects, one for each rule the discarded code's tests let through:
  1. the process list loop uses the returned count divided by 4 (`test_sense_kernel.py`);
  2. the exec generation is left out of the execution key (`test_sense_executions.py`);
  3. `local` code is named by its signing identifier (`test_sense_kernel.py`);
  4. a failed `csops` status gives `platform` (`test_sense_kernel.py`);
  5. `Guard.read` decides from the given text only and follows no link itself (`test_sense_safety.py`);
  6. `StoreBroken` is raised for "database is locked" (`test_sense_store.py`);
  7. `move_aside` deletes the side files (`test_sense_store.py`);
  8. the alert threshold compares with `>` (`test_sense_evidence.py`);
  9. inbound connections count as outbound (`test_sense_evidence.py`);
  10. a startup item joins by path without launchd as the parent (`test_sense_evidence.py`);
  11. `Program` is read after `ProgramArguments` (`test_sense_startup.py`);
  12. `last` is run without `LC_ALL=C` (`test_sense_signins.py`);
  13. arguments are added to the event attributes (`test_sense_executions.py`);
  14. a known execution from the snapshot is announced again (`test_sense_executions.py`);
  15. a missing name makes `Guard.resolve` fall back to `os.path.realpath` (`test_sense_safety.py`);
  16. `..` after a missing name is accepted (`test_sense_safety.py`);
  17. the no-follow flag is left out of `Guard.read`'s open (`test_sense_safety.py`);
  18. an `lstat` error other than "does not exist" is treated as a missing name (`test_sense_safety.py`);
  19. `location_class` of a missing path is `other` (`test_sense_safety.py`);
  20. a startup item that cannot be read is skipped (`test_sense_startup.py`);
  21. a startup folder that cannot be listed reports its items removed (`test_sense_startup.py`);
  22. the walk's own calls leave out the `/.nofollow` spelling (`test_sense_safety.py`, macOS);
  23. `sense.db-journal` is not among the checked side files (`test_sense_store.py`);
  24. the listing is split on every Unicode line boundary (`test_sense_connections.py`);
  25. `lsof` inherits the caller's locale (`test_sense_connections.py`);
  26. a half-closed connection is not reported (`test_sense_connections.py`).
- And one for each rule the reviews of 2026-12-20 to 22 found missing or broken (the code moved since some of the first ones were written: keep each intent, adjust its `old` text):
  27. an organ is built without its snapshot (`test_sense_observer.py`);
  28. a snapshot is written before its events, or after a failing tick (`test_sense_observer.py`);
  29. the prune cuts by a clock that was set ahead (`test_sense_observer.py`);
  30. an event, its keys and its verdicts are not stored in one transaction (`test_sense_store.py`);
  31. a start warms its engine by time instead of by `Store.tail` (`test_sense_observer.py`);
  32. a record damaged past its first page is not moved aside at a start (`test_sense_observer.py`);
  33. a new or changed startup item the cell cannot read, cannot follow, or that runs inline code gives no `startup_unreadable` (`test_sense_evidence.py`, `test_sense_startup.py`);
  34. a startup event that sets no entry still joins an earlier launchd start (`test_sense_evidence.py`);
  35. an XML attribute on a plist element is accepted (`test_sense_startup.py`);
  36. a comment inside an element's text is accepted (`test_sense_startup.py`);
  37. a binary item whose program is reached by two ways is accepted (`test_sense_startup.py`);
  38. bash's one-dash long names are read letter by letter (`test_sense_executions.py`);
  39. waiting connections may take the whole cap (`test_sense_connections.py`);
  40. a sign-in whose host cannot be read is dropped (`test_sense_signins.py`);
  41. a regular file with two names is read with `exact=True` (`test_sense_safety.py`);
  42. a walk has no bound on the names it takes (`test_sense_safety.py`);
  43. a whole-record replay starts at `first_ts()` after a prune (`test_sense_reports.py`);
  44. the bar is met when no day was judged (`test_sense_reports.py`);
  45. outside text reaches the owner without the one helper that cuts and quotes it (`test_sense_reports.py`);
  46. a day the observer was down is reported without saying so (`test_sense_reports.py`);
  47. `uninstall` says removed before launchd has answered that nothing is loaded (`test_sense_install.py`);
  48. the new agent file takes its name before the earlier cell is gone (`test_sense_install.py`).

- [ ] **Step 1: Write the failing tests**

```python
def test_sense_sends_no_signal():                            # no "os.kill", "killpg", "pthread_kill", "signal.SIG" used as a call target in sense/*.py
def test_subprocess_is_imported_only_in_safety(): ...
def test_sense_imports_nothing_that_acts_or_sends():         # no alerts, log, quarantine, feed, advise, socket, urllib, http imports
def test_organs_make_no_file_system_call_of_their_own():     # over the syntax tree of sense/*.py and sense/organs/*.py except safety.py, store.py, rules.py, install.py:
    # no call to open, os.open, os.stat, os.lstat, os.readlink, os.listdir, os.scandir, os.walk, os.path.exists/isfile/isdir/islink/realpath/getsize,
    # and no Path method exists, is_file, is_dir, is_symlink, stat, lstat, read_bytes, read_text, iterdir, glob, rglob, resolve, open
def test_files_are_written_only_in_the_cell_folder_or_the_plist(): ...   # open(..., "w"/"a"/"x"), os.open with O_WRONLY/O_RDWR, write_bytes/write_text, rename, replace, unlink, remove appear only in store.py, safety.py and install.py
def test_no_stored_event_holds_arguments_or_content():       # hypothesis over ExecutionOrgan with a fake kernel whose argv holds a marker
def test_body_modules_import_off_macos(monkeypatch): ...     # model, safety, store, evidence, rules, evaluate, reports under sys.platform "linux" and "win32"
def test_recorded_stream_end_to_end(tmp_path):
    # stream.json: 10 days of events (hand-written, documentation addresses): daily tools, package installs, one team app,
    # and on day 6 new local code from downloads that connects out and becomes a startup target. The events are in the order the
    # organs deliver them: the launchd start of the new program comes before its startup item. A second case on another day is a
    # script from the downloads folder run by a platform interpreter; it alerts and does not act. Times stay off the window's edge.
    # A third case: on another day a new startup item the organ cannot read; it alerts (startup_new and startup_unreadable) and does not act.
    # Replaying gives exactly one would_act (that subject, day 6), meets_bar is True, and the report for day 6 names it.
    # The same verdicts come out of one engine over the whole stream, out of a replay from day 0, and out of a run restarted at the start
    # of every day through the real record (Store.tail). A record of 40 days with the same startup items replays to the stored verdicts
    # from its first judged moment on.
def test_planted_defects_all_fail():                         # runs planted_defects.py as a subprocess; exit 0. This is how CI runs it, on every job
```

- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement** the tests, the fixture stream, and the defect list. A defect whose substitution does not match is fixed by adjusting its `old` text, never by removing the defect.
- [ ] **Step 4: Run** the task's tests, then the full suite. Expected: PASS.
- [ ] **Step 5: README.** Add "Self-perception: the watching cell (`gate sense`)":
  - what it watches and what it never does;
  - that identity comes from the kernel;
  - the commands;
  - how to tune rules with `gate sense eval`;
  - what it cannot see, plainly and grouped (spec 5.10 and the limits found in the reviews; keep each to a line or two, and check each against the code as it is now):
    - *the cell itself:* a program running as the owner can stop it, alter or move its record, or start it again; an install whose package files are hard links shows them as unreadable and cannot see a change inside them; a planted compiled file (`__pycache__`) is not seen; an agent refused while the owner runs `gate sense run` by hand is not started again before the next login;
    - *programs:* one that starts and ends between two looks (2 s), `run --once` missing one that is just starting, the arguments of other users' processes (so their scripts), a script an interpreter reads from standard input or a pipe, a folder run as a script, a perl program that rewrites its name; an interpreter that is not in the tables is recognised by its name;
    - *startup items:* only the three launchd folders: not login items or agents an app registers from inside its own bundle, not cron, not shell profiles; an item whose file the cell does not understand (a comment around elements, CRLF line ends, other unusual writing) is watched and alerts when new or changed, but is not joined with what it starts; an item that starts an inline command, or its script through a launcher such as `/usr/bin/env`, joins nothing;
    - *connections:* shorter than the polling interval, UDP sent without `connect`, other users' sockets (root included), flows of the system's own network services, a program that arranges to look inbound; a flood of new connections delays the naming of one; the listing names whoever holds the socket, and an interpreter's scripts share their connections with it only when the script is known;
    - *sign-ins:* what the system's sign-in record holds, at most the last 200 lines at a look; the first look reads what the system still remembered, not that day's;
    - *time:* days are UTC; events are kept 30 days and a report for an older day is empty; the wall clock is trusted: one set wrong while the cell starts can prune by the wrong time after ten minutes, and one set by a day or less looks like time not watched;
    - *paths:* a volume mounted outside `/Volumes`, a hard link into a guarded folder, a slow mount behind a claimed path (the walk is not timed), and a walk that is safe against a concurrent swap on macOS only;
  - installing from a wheel outside guarded folders, what `install` and `uninstall` do and say, and a short list of what to look at after the first install (from `task-11-rereview.md`, "For the first real install"; no machine-specific details): the cell loaded, one tick within minutes, no organ failure, the cost, a second install over a running cell, uninstall, and, once the Mac has slept for more than a day, that `status` shows no change of the clock.
- [ ] **Step 6: Commit** `test(gate): the sense rules as tests, planted defects; README`

---

## After the last task

- Run the whole-branch review before the PR, on the most capable model.
- On the owner's machine, with the owner at the terminal: build the wheel, `uv tool install` it, `gate sense install`, then check `gate sense status` after ten minutes: process count close to the system's, cost under 2%, no organ failures; then the list for the first real install in the README, the second install over a running cell included (the one step no test could prove). This is the spec's cost test and the first real record. After the Mac has slept for more than a day, `status` must show no change of the clock (a night is too short to tell).
- After about a week of record: run `gate sense eval` with the default rules, tune a local rule file until the bar is met, and bring the record's lessons to the design of the next stage.
