# tesseract-gate: self-perception (öz algı), stage 1 at user level

Status: approved by the owner on 2026-12-17. Builds on the core
(`2026-12-16-tesseract-gate-core-design.md`, "the core spec"). It does not
need the agent-boundary design (`2026-12-17-tesseract-gate-agent-boundary-design.md`,
on branch `agent-design`, not yet approved). Stage 1 sees AI agents as
programs like any other (5.2), and a later agent boundary can enforce this
design's decisions (5.8).

Decisions are marked by who made them:

- **[user]** for the owner's answers in the design conversation;
- **[our call]** for a proposal the owner did not correct and may still veto;
- **[spec]** for what the core spec fixed.

## 1. Intent

The owner's first request was a Tesseract that "secures itself by raising its
self-awareness, can mutate and adapt, and transfers the countermeasure when
there is a threat". The core built the trust machinery: hybrid post-quantum
signatures, a signed feed, countermeasures that travel. What it recognises,
though, is only what someone listed: signed threat lists, secret patterns,
false signatures. The owner asked why the work had narrowed to AI agents, and
said that **Tesseract should notice every kind of threat by itself** [user].

This design gives the gate that ability, the way an immune system has it.

- **Self:** it learns each machine's normal.
- **Non-self:** it notices what departs from that normal, listed or not.
- **Its own decisions:** it decides on its own, within limits.
- **Memory that spreads:** what it learns spreads to the owner's other
  machines as signed immune memory.

The research behind it is Tesseract's own evolve-4 (`docs/EVOLVE4.md`).
Passing a countermeasure sideways lowered the breach rate, and the same
channel let a forger trap half the populations. So everything shared here is
signed, bounded and short-lived.

Nothing can notice every threat. A careful attacker can behave like the
normal, and a departure from the normal is not proof. The aim is to notice
what is new without anyone listing it first, and to say why every time.

## 2. Goals, non-goals, anti-goals

### Goals

**G1. Observe [user].** Three things:

- the machine's behaviour: running programs, new executables, startup items,
  changes in sensitive folders, sign-ins;
- what comes in and goes out: files, downloads, network connections, AI
  agents' actions;
- the gate itself and its fleet: its own files and log, the other machines'
  manifests, unusual things in the feed.

**G2. Learn the normal [user].** Each machine observes for 14 days and only
reports what it notices. After that it decides on its own, once its learning
has been calm enough (5.5). It keeps learning slowly, because the normal
drifts.

**G3. Notice by two layers, approach C [user]:**

- an innate layer, first-seen baselines that are fast and explainable;
- an adaptive layer, detectors that evolve by negative and clonal selection.

The owner picked these together, as the body has both.

**G4. Decide and act on its own [user].** Three actions:

- move a suspicious program file to quarantine;
- stop a suspicious program running under the owner's account;
- disable a newly added startup item by moving it to quarantine.

Two limits apply:

- **Code only.** Actions bind code: programs, scripts, app bundles and
  startup items, never a document. The core fixed this line for automatic
  blocks, so that no one can get the owner's document quarantined everywhere
  [spec, decision 6]. This subsystem keeps it for local actions too [our
  call], and documents stay the core's concern at its boundaries.
- **Stop means pause.** The program is paused, not ended, so nothing is lost
  and undo resumes it (section 3) [our call].

**G5. Spread on its own [user].** A machine publishes its countermeasures and
its immune memory to the fleet without asking. This holds even on weak
evidence, a departure from the normal. For this subsystem it replaces the
core's rule that only conclusive evidence spreads automatically. The owner
chose this knowing that a false alarm can spread too. What a receiving
machine does with a countermeasure is in 5.7 [user].

**G6. Say why.** Every autonomous action is logged and alerted with its
reason: which layer, which baseline or detector, and what it saw. Content
and secrets are never included.

### Non-goals, stage 1

- **Blocking before something runs**, and network blocking. Both need system
  privileges: on macOS a root service and an Endpoint Security system
  extension, which need Apple's approval; on Linux, root with eBPF or
  fanotify. That is stage 2, a separate project. This stage prepares its
  interface (5.8) [user: staged].
- Seeing or acting on other users' and the system's processes beyond what the
  owner's account can see.
- Antivirus-style malware signatures, and judging documents. Known-bad lists
  stay the core's signed threat lists, and documents stay with the core's
  checks.
- Windows.

### Anti-goals

- **Content or secrets leaving the machine.** Observation data leaves only as
  far as the core already lets names go:
  - Alerts and reports follow the core's rule. They go to the owner's private
    feed repository and may name programs, files and destinations. With
    `redact_names` they give digests instead [spec, our call 12].
  - Fleet advisories carry digests and detector parameters only, never a
    name, path or address in the clear [our call].
  - The observations themselves, the baselines and anything tuned on them
    stay on the machine [our call].
- **The gate spreading itself as software.** Countermeasures travel inside
  the owner's fleet; the gate never installs itself anywhere [spec].
- **The gate resisting its owner.** The owner can always pause it, undo any
  action, and withdraw any of its countermeasures (section 3).
- **Breaking the owner's work by stopping what must not be stopped** (5.6).
- **An administrator password prompt.** Nothing in stage 1 runs a command
  that asks for one [our call].

## 3. Safety rails [our call]

The owner chose full autonomy, and these rails keep that choice while limiting
the damage of a wrong decision. The owner did not correct them when they were
proposed. The builder check sharpened them, and the owner decided the points
marked [user].

### Lifetime and renewal

- **Countermeasures are short-lived.** Every autonomous countermeasure, local
  or fleet-wide, lives 24 hours and then lapses unless it is renewed.
- **Only a machine's own, fresh detection renews or confirms.**
  - A detection counts when the machine's innate layer or one of its own
    detectors made it, on a new event.
  - Seeing the same program again is not a new event. This matches the core,
    where the bytes arriving again never renew a block [spec §7.2].
  - Nothing a machine was told counts as its own detection: not a received
    countermeasure, not an adopted detector, not a score that a hint raised.

  So what a machine was told never confirms, renews, clones or re-publishes
  anything. One machine's false alarm cannot keep itself alive by bouncing
  between machines, which is the trap evolve-4 found.
- **Automatic renewal of a fleet countermeasure stops after 72 hours.**
  After that it lives on only if the owner confirms it with `gate sense
  confirm ID` at a terminal. Confirming issues the core's by-hand block with
  the sign key, within its bounds. On the machine itself, each fresh
  detection still acts again.

### Limits

- **Some things are never stopped** (5.6):
  - code that carries the owner's accepted code signature;
  - the gate, its launcher and its repair paths;
  - the operating system's own processes;
  - the owner's shell, terminal, editor and AI agent sessions;
  - a short list the owner can extend.
- **Daily caps per machine**, for each action and for fleet countermeasures.
  The core's cap of 20 automatic advisories a day applies, and local actions
  get their own caps.
- **A doubtful machine is not trusted.** Countermeasures and memory from a
  machine whose last manifest is in dev mode, mismatched, or from an unhealthy
  gate are ignored by the others, as the core's attestation already judges
  them.

### The owner's controls

- **Pause.** `gate sense pause` at a terminal stops autonomous action at
  once. Observation and alerts go on, and `gate sense resume` turns action
  back on.
- **Undo.** One command, `gate sense undo ID` at a terminal, undoes any
  action:
  - a paused program is resumed;
  - a disabled startup item is put back;
  - a quarantined file is released, through the core's release.
- **Withdrawal, without the root [user].** With the machine's passphrase,
  undo also withdraws the fleet countermeasure that went with the action,
  from every machine.
  - It does so with a new advisory, `sense_withdraw`, signed by the sign key
    (5.7).
  - It can name only this subsystem's automatic countermeasures. It can never
    name the root's advisories, a by-hand advisory or the core's automatic
    blocks.
  - A thief who holds only the passphrase-less service key cannot withdraw
    anything.
- **Undo teaches [our call].** The undone program's exact digest becomes part
  of the machine's self, so it is not acted on again, and a withdrawal
  carries that to every machine. A changed program has a new digest and is
  new again.
- **A paused program stays paused [our call]** until the owner resumes it
  with undo, or ends it as any program is ended. The daily report lists
  paused programs. If anything other than the owner's undo resumes one, that
  is strong evidence: the program is ended and its file quarantined.
- **A self-brake [our call].** If the owner undoes 3 actions within 7 days,
  the machine drops to alerts only for 7 days and says why.

## 4. Approaches

The owner picked **C, both layers together [user]**.

- **A. First-seen baselines only.** Explainable and calm, but it does not
  evolve, and it misses an attacker who stays inside the normal.
- **B. An artificial immune system only.** Evolving detectors adapt the most,
  but they are hard to explain and noisy at first.
- **C. Both, as in the body.** The innate layer (A) filters first and gives
  every alarm a reason. The adaptive layer (B) looks for what A misses.
  Confirmed threats become immune memory that spreads. It also maps evolve-4's
  simulation onto a real system:
  - the cassette becomes the detector;
  - the channel becomes the signed feed;
  - the forger's lesson becomes signatures and health checks.

## 5. Design

### 5.1 The observer

`gate sense` is a long-running process at the owner's user level.

- **Installing.** The owner installs it with `gate sense install`, which
  needs a terminal. That command writes a LaunchAgent on macOS, or a systemd
  user unit on Linux. The gate never installs it by itself [spec].
- **Health.** It runs only while the gate is healthy. When the gate is
  unhealthy it observes and alerts, but takes no action.
- **Enrolment first [spec].** Fleet behaviour needs an installed, enrolled
  gate: a root, a root-signed release and the feed. On a gate in dev mode,
  sense acts only locally, and the fleet ignores its countermeasures, as
  attestation already judges. The development Mac has no installed gate yet.

**The launcher holds the macOS grant [user].** On macOS, seeing and moving
files in Downloads, Desktop and Documents needs Full Disk Access, which the
owner grants in System Settings. The grant goes to a small launcher, not to
Python:

- its source is a short Swift file in the repository, readable like the rest;
- `gate sense install` builds it on the machine with the Command Line Tools'
  `swiftc` (installed on the development Mac) and points the LaunchAgent at
  it;
- it starts the gate as its child without passing the grant on, and does
  itself the few file operations that need the grant: scanning a protected
  folder, measuring a file (digest, entropy, kind, signer), taking a code
  file into quarantine and putting one back. No file content leaves it, so
  the grant never reaches Python, whose interpreter and standard library the
  owner's account can change [user, after the plan's builder check];
- Python and gate upgrades leave the grant alone. A release that changes the
  launcher's source needs the grant once more, and the installer says so.

Granting it to the Python interpreter was rejected. Every Python upgrade would
drop it silently, and any background job using the same Python would inherit
it. Linux needs nothing like it.

### 5.2 Sensors (G1)

Each sensor turns what it sees into an observation: who, what, where, when.
The observation keeps the content's digest and never the content itself.

| sensor | stage 1 source (user level) | sees |
|---|---|---|
| processes | polling the process table (`ps` / libproc on macOS, `/proc` on Linux) | program path and digest, signing identity (`codesign`), parent chain, start time, user |
| files | file events (FSEvents / inotify) on watched folders | new and changed files, executables, mass changes |
| startup items | `~/Library/LaunchAgents`, `/Library/LaunchAgents` (read); login items, from the system's store where readable, never through a command that asks for an administrator password; systemd user units, autostart | new and changed startup items |
| network | the owner's processes' sockets (`lsof -i` / `/proc/net`) | which program connects to which address and port, first seen |
| sign-ins | `last`, and the unified log where readable | sign-ins and their sources |
| AI agents | as programs: an agent session and what it starts are processes like any other; the agent boundary's log events add detail once it exists | what agents run, by lineage |
| the gate and its fleet | its log, health, manifests, the feed | log gaps, unhealthy states, unusual feed activity, other machines' anomalies |

Measured on the development Mac by the builder check:

- a user process reads the program paths of all processes (about 720) in
  about 3 ms;
- `lsof -i -n -P` takes about 0.03 s but shows only the owner's connections;
- one unified-log query for sign-ins takes about 1.7 s, so it is polled
  rarely.

**Lineage [our call].** Each process carries its parent chain. Under a
package manager, a build tool or an AI agent session, novelty is expected:
new executables appear there all the time. About 280 changed in two weeks in
this Mac's uv and npm caches alone. So under them a new file alone scores
low, and departures in behaviour count:

- connecting to a new destination;
- adding a startup item;
- touching the gate's home;
- a burst of rewrites.

What an agent runs is fair game, while the agent itself is never paused
(5.6).

### 5.3 Innate layer: first-seen baselines (G3)

The innate layer keeps a baseline of entities and relations seen on this
machine:

- executables, by digest and path;
- signing identities;
- parent and child pairs;
- program and destination pairs;
- startup items;
- sign-in sources;
- the rates of file changes.

After the learning period, a new entity or relation is scored by its context,
and context raises the score. For example:

- a new executable from Downloads;
- with no known signer;
- that opens a network connection;
- or that adds a startup item.

So is a burst of changes to many files with rising entropy. The scoring rules
are data shipped in the release, and every score names the facts it came from.

### 5.4 Adaptive layer: evolving detectors (G3)

**Representation.** A detector is a small, bounded pattern over observation
features, such as a region in a feature space that has a fixed schema.
Detectors are data: they never execute.

The features are classes, not names: the kind of folder (downloads, temporary,
applications), the signer's class, the port, the parent's kind. So a
detector holds no name, path or address, and sharing one leaks none [our
call].

**Negative selection.** In the learning period and afterwards, a detector
that matches the normal is discarded. Only detectors that stay silent on the
machine's self are kept.

**Clonal selection.** A detector whose alarm is **confirmed** is cloned, and
its clones are mutated within bounds to sharpen it. One that stays unused
fades. An alarm counts as confirmed when one of these agrees with it:

- the innate layer scores the same event above its threshold;
- another healthy machine detected the same entity on its own (section 3:
  what it was told does not count);
- the core's evidence agrees (a signed threat-list match, a false signature);
- the owner confirms it with `gate sense confirm ID`.

**Bounds.** The population has a fixed maximum size, mutation has fixed
bounds, and the core's security parameters (suites, policy, keys) are never
mutated. A detector's alarm alone can act only above the score the innate
layer would need.

**Provenance [our call].** Every detector and every alarm records where it
came from: this machine's own, or adopted from a named advisory.

- **While its source advisory lives,** an adopted detector raises scores and
  acts like the machine's own. It never confirms, clones, renews or
  re-publishes anything (section 3).
- **When its source lapses,** it stays as a watch-only detector: it raises a
  score and alerts, but never acts.
- **When its source is cancelled** by the root or withdrawn by the owner, it
  is removed.

**Immune memory.** A confirmed detector becomes a memory cell. It is
published to the fleet as a signed, short-lived advisory (5.7), and other
machines add it to their populations after their own negative selection
against their own self.

### 5.5 Deciding (G4)

The two layers' scores, the core's evidence and the machine's state are
combined into a decision. The decision is logged through the core's log, with
boundary `sense`.

- **In the learning period**, every decision is "observe": it is logged and
  reported as "would have acted".
- **The end of learning [our call].** On day 15 the machine starts acting
  only if, in the last 7 days of learning, it would have acted at most once.
  Otherwise it keeps learning and says why in the daily report. The owner can
  start it anyway with `gate sense start` at a terminal.
- **After the learning period** a decision can be:
  - nothing;
  - an alert only;
  - or an action on code: quarantine the program file, pause the program,
    disable the startup item.

  Actions come with a fleet countermeasure, within the caps and the
  never-stop list.

**One rule from the core spec still holds:** a block never stops code that
carries an accepted code signature [spec].

The core's `decide` stays pure, and the new decisions are a separate pure
function with the same no-raise and logging rules [our call].

### 5.6 What is never stopped

- the gate itself, its home and its launcher;
- the owner's accepted signed code;
- the operating system's own processes: on macOS, Apple-signed platform
  binaries and the processes the system depends on;
- the owner's shell, terminal and editor, and the AI agent sessions the owner
  runs, such as Claude Code. What they start is not exempt [our call];
- a list the owner extends with `gate sense allow PATH|DIGEST`, at a
  terminal;
- what the owner has undone (section 3).

A file under the never-stop list is not quarantined either.

### 5.7 Spreading (G5)

The fleet countermeasures are new advisory actions. Machines sign them with
their service key, as automatic advisories, within the caps. They expire in
24 hours unless they are renewed (section 3). Adding them extends the core's
closed evidence list, through a root-signed release [spec §7.2].

- **`sense_block`:** a program's digest. Code only [spec, decision 6].
- **`sense_memory`:** a detector definition. Other machines run it through
  their own negative selection, then add it with its provenance (5.4).
- **`sense_watch`:** the digest of a destination or a signing identity, to
  score higher. It is an alert hint only. A plain digest of an address can
  be guessed by trying addresses. That is accepted, because the feed is the
  owner's private repository and its reports already name files [our call].
- **`sense_withdraw`:** signed by a machine's sign key, by hand, with the
  passphrase (section 3) [user].
  - It names automatic sense advisories only.
  - It adds the undone digest to every machine's self.
  - It is the one place a machine key loosens anything. The owner's rule that
    only the root loosens gets this narrow exception, for this subsystem's
    own countermeasures.

**What a receiving machine does [user].** It looks at whether the program is
new to it:

- **Code new to it,** not part of its learned self: it acts on sight. It
  quarantines the file, pauses the program and refuses `gate run`.
- **Code it knows as normal:** it alerts and raises the score only, and acts
  only if its own evidence agrees.

A real threat that reaches another machine is new there, so it is stopped at
once. A false alarm, or a thief's forged countermeasure, cannot stop the
programs a machine already runs every day.

A receiving machine also:

- ignores countermeasures from a doubtful issuer (section 3);
- applies them only outside its never-stop list;
- logs every one it applies.

**A stolen service key [spec, user].** A thief can publish up to 20
`sense_block`s a day. They bind code only and never the owner's signed code.
They act on sight only where the program is new, and they lapse within 24
hours. The owner withdraws them with the passphrase, without the root.

### 5.8 The stage-2 seam

The decision function and the actions sit behind an interface with two
calls:

- "may this happen?", before execution and before a connection;
- "act on this", after the fact.

Stage 1 implements only the second, through user-level actions. A future
system-level enforcer can answer the first: an Endpoint Security extension,
or eBPF. A later agent boundary can call the same interface, and refuse a
tool call that touches a blocked digest.

### 5.9 Resources

The observer is meant to stay below about 2% of one core on average, and under
a set memory size, with polling intervals tuned to that. It is measured in
tests on recorded event streams.

## 6. Testing

- **Recorded normal streams [our call].**
  - The learning period records the machine's normal. The recording, and
    anything tuned on it, stays on that machine.
  - A local evaluation there reports the false-action rate.
  - Public CI runs on synthetic streams only, and no release ships anything
    learned from the owner.
  - The target is at most one false action a week, the same bar as the end
    of learning (5.5).
- **Planted anomalies.** Each of these is noticed:
  - a new unsigned executable from Downloads that connects out;
  - a new LaunchAgent pointing into a temporary folder;
  - a burst of high-entropy file rewrites;
  - a sign-in from a new source;
  - a gap in the gate's own log;
  - a script an agent session starts that writes into the gate's home.

  The action and the countermeasure follow, with a reason that names the
  facts.
- **Lineage.** On a stream with a package manager installing new
  executables, nothing is acted on; the same executables connecting to a new
  destination are noticed.
- **The learning period.** For 14 days the observer acts on nothing and
  reports "would have acted". On day 15 it acts if its last week was calm
  enough, and otherwise keeps learning.
- **The rails:**
  - expiry, and renewal only by the machine's own fresh detection;
  - nothing a machine was told confirms, renews, clones or re-publishes;
  - the 72-hour ceiling, and `gate sense confirm`;
  - the receiving rule: on sight for new code, an alert for known code;
  - the caps;
  - the never-stop list (signed code, system processes, the gate, the
    launcher, the shell and agent sessions);
  - pause and resume;
  - every undo path, and the withdrawal with the passphrase. The withdrawal
    is refused for any advisory other than this subsystem's automatic ones,
    and without the passphrase;
  - an undone digest is not acted on again;
  - a paused program resumed by anything but undo is ended and its file
    quarantined;
  - the self-brake;
  - an issuer in dev mode or unhealthy is ignored;
  - a memory cell goes through the receiver's own negative selection, turns
    watch-only when its source lapses, and is removed when it is withdrawn;
  - the launcher's grant never reaches its child, and the launcher does
    nothing but its four file operations.
- **Privacy.** No feed object holds a name, path, address or content.
  Alerts and reports follow the core's rules and `redact_names`.
- **No raise.** Never-raise properties hold for every sensor parser and for
  the decision function.
- **No administrator prompt.** Nothing in sense runs a command that asks for
  one.

## 7. Left to the builder

- The feature schema, the detector representation and the mutation operator.
- The scores, thresholds and context weights, tuned on synthetic streams and
  the owner's own learning, and shipped as data in the release without
  anything learned from the owner.
- Polling intervals and resource budgets per platform.
- The platform details of each sensor, and what is readable without root.
- The exact never-stop list per platform.
- The launcher's protocol, and how it keeps the grant from its child.
- The lineage features, and which tools count as package managers and build
  tools.
- The format of action IDs.
