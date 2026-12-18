# tesseract-gate: the watching cell (self-perception, stage 1)

Status: approved by the owner on 2026-12-18. It replaces the
superseded `2026-12-17-tesseract-gate-self-perception-design.md`. It builds on
the core (`2026-12-16-tesseract-gate-core-design.md`).

Decisions are marked by who made them: **[user]** the owner's answers,
**[our call]** a proposal the owner did not correct and may still veto,
**[spec]** what the core fixed, **[observed]** what a check on a real Mac
showed.

Terms used below:

- **cell**: one gate instance on one machine;
- **organ**: code that reads the host;
- **body**: the logic that knows nothing about any operating system;
- **subject**: something evidence attaches to (5.5).

## 1. Intent

The owner's aim has not changed: a Tesseract that notices every kind of threat
by itself, as a living unit that protects its population [user].

The first attempt at it was designed on paper and built without looking at a
real machine. An independent review found it wrong at its base: it could not
see most processes, did not recognise real programs, could never reach its own
headline detection, and its fleet mechanisms could be defeated. The owner
chose to discard that code and rewrite it, **observer first** [user]:

1. build the half that only watches;
2. run it on the real machine;
3. design the scoring, and later the acting half, from what it records.

One machine for now [user]. So this stage delivers a cell that watches and
reports, and changes nothing on the machine.

## 2. What the review taught

These are rules for this design and every later stage.

1. **Identity comes from the kernel.** A file name, a path or a tool's printed
   output never decides what a program is.
2. **Evidence accumulates on the subject.** What one program does across
   several observations is judged together.
3. **Every organ is tested against real processes** on a real machine, with
   the names and formats the kernel and the system tools really produce.
4. **Rules are tuned on recorded real data** before anything acts on them.
5. **The unreadable and the unexpected resolve to the safe side**, and are
   reported. A missing value never means "go ahead".
6. **The record is robust**: created once, shared safely, upgraded without
   loss, and never thrown away because it was merely busy.
7. **Tests assert the rules.** A defect planted in a rule must fail a test.

## 3. Goals, non-goals, anti-goals

### Goals

**G1. Observe [user]**, within what a user-level process sees with no special
permission [observed]:

- running code: every process on the machine, with its kernel identity;
- for the owner's own processes also the script each runs and the application
  responsible for it. The system does not give these for other users'
  processes;
- network connections of the owner's processes;
- startup items;
- sign-ins;
- the gate's own files, and the observer's own uptime.

**G2. Record.** Keep what was seen in a local store, with baselines: first
seen, last seen, days seen.

**G3. Join.** Attach evidence to the subject it belongs to (5.5).

**G4. Score, as a draft.** A first rule set computes "would alert" and "would
act". Nothing is ever acted on. The rule set is data, and the owner's machine
can override it locally.

**G5. Report.** Show the owner what was new, and let a candidate rule set be
replayed over the record (5.6, 5.7).

**G6. Stay cheap**: under about 2% of one core, child processes included.

**G7. Install and remove easily**: no permission grant, no administrator
prompt, no enrolment needed.

### Non-goals of this stage

Each of these is a later stage with its own design, written from this stage's
record:

- acting: pausing a program, quarantining a file, disabling a startup item;
- the adaptive layer (evolving detectors);
- the fleet: sharing between machines. There is one machine now [user];
- watching files in Downloads, Desktop and Documents, and the launcher that
  holds Full Disk Access for it;
- alerts, and any entry in the gate's log or daily report (5.7);
- organs for Linux and Windows. The body stays platform-neutral.

### Anti-goals

- **Changing anything on the machine.** No signal is sent, no file is moved or
  removed outside the cell's own folder, and no system command is run except
  to load and unload the cell's own agent when the owner installs or removes
  it.
- **Observation data leaving the machine.** The store is local, and this stage
  sends nothing anywhere.
- **Prompts.** Nothing asks for an administrator password. Nothing reads
  inside a location the system guards with a privacy prompt (5.4).
- **Keeping secrets.** Command lines can hold tokens, so arguments are never
  stored (5.3).
- **The gate spreading itself or resisting its owner** [spec].

## 4. Approaches

For the rewrite, the owner chose **observer first [user]** over rebuilding the
whole cell at once, where the scoring would again be designed without real
data. A ready-made sensor tool (osquery) was set aside: it is a large
third-party binary, its installer needs an administrator, and the gate's rule
is two dependencies and code the owner can read.

Inside the observer, identity can be taken two ways. This design takes the
first **[our call]**:

- **From the kernel.** For every running process the kernel reports whether
  its code signature is valid, who signed it, and a hash of the code loaded.
  This needs no file read and no helper process, survives renaming or deleting
  the file, and worked for every process on the test machine, other users'
  included [observed].
- **From files.** Hash the executable and parse `codesign`'s printed output,
  as the discarded design did. It needs to read files (so privacy prompts in
  Downloads), costs a process per file, and reported the attached signature
  without verifying it.

## 5. Design

### 5.1 Shape

`gate sense run` is a long-running process at the owner's user level, started
by a LaunchAgent that `gate sense install` writes. It has:

- the organs, macOS only in this stage;
- the body: the record, the join, the draft scoring and the reports;
- no effectors: this stage has nothing that acts.

It works without an enrolled gate, because it uses no key. It keeps its files
in `sense/` under the gate's home, which it creates if missing. It touches
neither the gate's alerts nor its log.

### 5.2 Identity [our call]

For each process, the execution organ asks the kernel for:

- the signature status and its validation category: whether the code is an
  Apple platform binary, signed by a developer team, or signed with no team;
- the team identifier, if any;
- the signing identifier;
- the code hash.

One class per program, taken from the validation category [observed: the
"ad hoc" status bit is not set for running processes, so it cannot be used]:

| class | meaning | what names the program |
|---|---|---|
| `platform` | an Apple platform binary | signer and signing identifier; stable across updates |
| `team` | signed by a developer team | team identifier and signing identifier; stable across updates |
| `local` | validly signed with no team: ad hoc, linker-signed or self-signed | the code hash only |
| `unsigned` | no valid signature | the code hash if there is one, else the execution |
| `unknown` | the kernel's answer could not be read | the execution |

A team identifier cannot be borrowed: the system kills such code at launch. A
signing identifier alone can be [observed]. So for `local` code the signing
identifier is a hint, never an identity.

Paths and names are kept as hints for the owner's report. They never decide a
class.

**Scripts**, for the owner's processes. When a process is an interpreter
running a script file, the script is a second subject, linked to that
execution.

- An interpreter is recognised by its signing identifier when its class is
  `platform` or `team`, and by a normalised name otherwise (case and version
  suffix ignored).
- The script path is resolved against the working directory of the process
  that runs it.
- The script gets a content hash only where the file may be opened (5.4);
  elsewhere it is known by its path. A script whose path lies in a guarded
  folder is taken at the process's word and not touched.
- The record keeps how each script was recognised, so the data shows what the
  rule misses.

The script path and the working directory are the process's own word: a
program can rewrite its arguments after it starts, and some do [observed].
The record marks them as claimed.

### 5.3 Organs (macOS)

| organ | source | records |
|---|---|---|
| executions | the kernel's process list and code-signing interface | each execution's start and end, identity and class, path hint, parent execution; for the owner's processes also the responsible application and the script |
| connections | `lsof` in field-output mode, listening sockets included | which subject connected out to which address and port; inbound and loopback connections marked as such |
| startup items | LaunchAgents of the user and the system, and LaunchDaemons | each item, and the program it really starts (`Program` before `ProgramArguments`), with the script if that program is an interpreter |
| sign-ins | `last` in the C locale | the sign-ins the system's login records hold, and their sources, since the last poll |
| self | the observer's own ticks; the gate's files when a gate home exists | observation gaps; changes to the gate's files, recorded as they are |

Rules for all organs:

- **An execution is one program in one process.** It is known by the process
  ID, the start time and the kernel's exec count for that process. A process
  that replaces itself with another program keeps its ID and start time, so
  without the exec count a wrapper would hide what it becomes [observed]. The
  exec count is checked on every poll; identity is read again only when it
  changes.
- **Once per execution.** An execution is recorded when it appears and when it
  ends, not on every poll.
- **No arguments kept.** Arguments are read in memory to find a script path
  and then dropped.
- **Failure is recorded.** An organ that fails returns nothing for that poll
  and records the failure; it never ends the loop.

Two sources are left out of this stage:

- the login-items store: whether a process without Full Disk Access may read
  it is unproven;
- the SSH server's own log [user]. The system's login records are the only
  sign-in source for now.

### 5.4 Opening files

Every file the cell opens goes through one function, which refuses any path
outside a short list of roots [our call]:

- the cell's own folder and the gate's home;
- the startup-item folders;
- for script hashes, locations the system does not guard.

So "no guarded read" holds by construction. The function decides from the path's
text before it touches the file system, so not even a file's metadata is asked
for inside a guarded folder. This matters because a test run
from a terminal cannot show a violation: where the terminal itself holds Full
Disk Access, everything started from it inherits that access [observed]. A
LaunchAgent does not, and one guarded read by the cell's Python would put a
privacy prompt on the owner's screen.

### 5.5 Subjects and evidence

Evidence attaches to a **subject**. There are five kinds:

| subject | named by |
|---|---|
| program | its identity (5.2) |
| script | its path, and its content hash where known |
| startup item | its file's path and content hash |
| sign-in source | the user and the source |
| gate file | its path under the gate's home |

- A program's facts come from its executions and its outbound connections. A
  script's facts come from the executions that run it.
- **A startup item and its program are joined when launchd is seen starting
  it**: an execution whose parent is launchd and whose kernel-reported path is
  the item's program. The path only links the two; the program's identity
  still comes from the kernel. Until then the item's facts stand on the item.
- Sign-in sources and gate files are subjects of their own. Their facts are
  scored on them and never added to a program.
- A subject's evidence is the union of its facts over a sliding window of 24
  hours. Its draft score is recomputed whenever a fact joins.

The join keys and the window are stated here so that they can be tested. They
are tuned with the record.

### 5.6 Draft rules and evaluation

The rule set is data: facts, weights and two thresholds. A default ships in
the release, and a local file in the cell's folder overrides it. So rules
tuned on the owner's machine stay on that machine.

The first facts are deliberately few:

- a `platform` or `team` identity never seen here;
- new `local` or `unsigned` code;
- code started from a location class the owner can write to;
- an outbound connection to a destination this subject never used;
- a new or changed startup item, and what it starts;
- a sign-in from a new source;
- a change to the gate's own files.

Location classes (downloads, temporary, other user-writable, applications,
system, package store) are computed by the organ from the paths the kernel
reports.

**Evaluation.** `gate sense eval --rules FILE` replays the record under a
candidate rule set and prints, per day and per subject kind, how many subjects
would have alerted and would have been acted on, and which. This is how the
rules are tuned.

The bar to reach before an acting stage is designed [our call]: on the owner's
own record, at most one "would act" a week and at most three "would alert" a
day.

### 5.7 Reports

- **`gate sense status`**: whether the observer runs; its last tick; how many
  processes it saw against the system's own count; observation gaps; whether
  the store was reset; the store's size; its measured cost.
- **`gate sense report [--day D]`**: what was new that day.
  - new `platform` and `team` identities;
  - new local and unsigned code, by location class;
  - new scripts;
  - new destinations, by subject;
  - new and changed startup items;
  - sign-ins;
  - the "would alert" and "would act" subjects with their facts.

Names are shown through the gate's terminal-safe escaping.

**Nothing is sent in this stage [our call].** There are no alerts, and no
section in the gate's daily report. The rules are untuned, and noise would
teach the owner to ignore alerts. That the observer was down, or that its
store was reset, is shown by `status` and at the top of every `report`.

### 5.8 Installing and removing

- The cell runs from an installed copy of the gate, not from a source
  checkout. `gate sense install` refuses when the package, the interpreter or
  the gate's home lies in a folder the system guards, because the agent would
  then read that folder just to start [observed].
- `gate sense install`, at a terminal, writes and loads a LaunchAgent that
  runs the installed Python with `-I -m tesseract_gate.cli sense run`. There
  is no launcher and no Full Disk Access.
- `gate sense uninstall`, at a terminal, unloads and removes it.

**A first experiment [user].** Before the organs are
built, a throwaway LaunchAgent is loaded on the owner's machine for about a
minute and then removed. Nothing else can show what a launchd-started process
without Full Disk Access may run and read: `lsof`, `last`, the kernel's
interfaces, and a start with no prompt. Its findings are recorded with the
plan.

### 5.9 Cost

The design keeps the steady state cheap:

- each poll reads the process list and each process's exec count, which costs
  well under a millisecond [observed]; identity is read only for a new
  execution;
- nothing is hashed in the steady state, and no helper is started per file;
- polling: executions every 2 s, connections every 15 s, startup items every
  60 s, the gate's files every 300 s, sign-ins every 600 s.

Cost is measured for the process and its children together. Over budget, the
observer stretches its intervals and says so in `status`.

### 5.10 What this stage cannot see

- a process that lives less than one poll;
- for other users' processes, root's included: their arguments, scripts,
  working directory and responsible application;
- the truth of an argument: the script path is the process's own claim;
- other users' network connections;
- file changes, and the content of anything in a guarded location: a script
  in Downloads is recorded by its path, with no hash;
- sign-ins the system's login records do not hold: SSH commands and file
  copies that open no terminal session, and screen sharing and remote-desktop
  tools;
- its own removal. Code running as the owner can stop or edit the observer.
  This stage is evidence, not a guard; the report shows observation gaps.

## 6. Testing

**On a real Mac (the macOS CI job and the owner's machine):**

- the execution organ's count matches the system's own process count, apart
  from processes that start or end during the comparison;
- known programs get the right class: a system tool is `platform`; a binary
  compiled in the test is `local`; a compiled binary given a borrowed signing
  identifier is still `local` and named by its code hash;
- a process that replaces itself with another program is recorded as two
  executions;
- a real interpreter child is recognised with its script: by absolute path, by
  a path relative to its working directory, and through an option that takes a
  value;
- an execution is recorded once at start and once at end;
- a real outbound socket is a connection; a listening server that accepts a
  loopback connection is not an outbound one;
- a startup item with a decoy `ProgramArguments` reports the `Program` it
  starts;
- `last` output is parsed the same under a day-first locale.

**For the body (also on the Linux CI job, on recorded fixtures):**

- the join: two observations of one subject reach a score neither reaches
  alone; a startup item joins its program only through an execution launchd
  started;
- replaying a record under a rule set is deterministic;
- the store:
  - two real processes create it together;
  - a migration keeps the data;
  - busy is retried;
  - a malformed store is moved aside with its side files and reported;
- retention removes observations and keeps baselines.

**Rules as properties:**

- nothing in this stage sends a signal, moves or removes a file outside the
  cell's folder, or runs a command outside a fixed list. This is checked both
  by scanning the source and by a guard at run time;
- the file-opening function refuses every path outside its roots, the guarded
  folders among them;
- no stored observation holds arguments or file content.

**Planted defects.** A script plants a short list of defects, one at a time,
and each must fail a test. It starts with the defects that survived the
discarded code's tests, and it runs in CI.

**Cost.** Ten minutes on the owner's machine stay under the budget, children
included.

## 7. After this stage

Not designed here. Each gets its own design round, from this stage's record
and the review's findings, which the owner keeps:

- acting;
- the adaptive layer;
- the launcher and the file organ;
- alerts and the gate's daily report;
- sign-ins from the SSH server's log;
- the fleet, when there is a second machine;
- organs for other systems.

The review also found defects in the already-merged core. They are tracked
apart from this design.

## 8. Left to the builder

- The exact calls into the kernel's interfaces, and their structures.
- The store's schema.
- The first fact list's weights, which are a starting point for tuning.
- The normalised interpreter names.
- The exact roots of the file-opening function.
- The layout of the reports.
- The test fixtures.
