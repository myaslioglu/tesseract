# tesseract-gate: self-perception (öz algı), stage 1 at user level

Status: design, for the owner's approval. Date: 2026-12-17. Builds on the core
(`2026-12-16-tesseract-gate-core-design.md`, "the core spec"). It takes in the
agent-boundary design (`2026-12-17-tesseract-gate-agent-boundary-design.md`,
not yet approved) as one of its sensors and enforcers.

Decisions are marked by who made them: **[user]** for the owner's answers in
the design conversation, **[our call]** for a proposal the owner did not
correct and may still veto, **[spec]** for what the core spec fixed.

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
reports what it notices. After that it decides on its own. It keeps learning
slowly, because the normal drifts.

**G3. Notice by two layers, approach C [user]:**

- an innate layer, first-seen baselines that are fast and explainable;
- an adaptive layer, detectors that evolve by negative and clonal selection.

The owner picked these together, as the body has both.

**G4. Decide and act on its own [user].** Three actions:

- move a suspicious file to quarantine;
- stop a suspicious program running under the owner's account;
- disable a newly added startup item by moving it to quarantine.

**G5. Spread on its own [user].** A machine publishes its countermeasures and
its immune memory to the fleet without asking. This holds even on weak
evidence, a departure from the normal. For this subsystem it replaces the
core's rule that only conclusive evidence spreads automatically. The owner
chose this knowing that a false alarm can spread too.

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
- Antivirus-style malware signatures. Known-bad lists stay the core's signed
  threat lists.
- Windows.

### Anti-goals

- **Observation data leaving the machine:** program names, paths, addresses.
  Only kinds, digests and counts ever reach alerts, reports or the feed, as
  in the core [our call].
- **The gate spreading itself as software.** Countermeasures travel inside
  the owner's fleet; the gate never installs itself anywhere [spec].
- **The gate resisting its owner.** The owner can always pause it, undo any
  action, and cancel any countermeasure.
- **Breaking the owner's work by stopping what must not be stopped** (5.6).

## 3. Safety rails [our call]

The owner chose full autonomy, and these rails keep that choice while limiting
the damage of a wrong decision. The owner did not correct them when they were
proposed.

- **Countermeasures are short-lived.** Every autonomous countermeasure,
  local or fleet-wide, lives 24 hours. It is renewed only when the detection
  recurs, and otherwise lapses by itself.
- **Some things are never stopped** (5.6):
  - code that carries the owner's accepted code signature;
  - the gate and its repair paths;
  - the operating system's own processes;
  - a short list the owner can extend.
- **Daily caps per machine**, for each action and for fleet countermeasures.
  The core's cap of 20 automatic advisories a day applies, and local actions
  get their own caps.
- **A doubtful machine is not trusted.** Countermeasures and memory from a
  machine whose last manifest is in dev mode, mismatched, or from an unhealthy
  gate are ignored by the others, as the core's attestation already judges
  them.
- **The owner's pause.** `gate sense pause` at a terminal stops autonomous
  action at once. Observation and alerts go on, and `gate sense resume` turns
  it back on.
- **Undo.**
  - A quarantined file is released with the core's `gate quarantine release`.
  - A disabled startup item is restored with `gate sense restore`.
  - A fleet countermeasure is cancelled by the root, or lapses.
  - A stopped program is simply started again.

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
- **macOS privacy prompts.** On macOS, watching Downloads, Desktop or
  Documents needs Full Disk Access for the observer, and the installer says so.

### 5.2 Sensors (G1)

Each sensor turns what it sees into an observation: who, what, where, when.
The observation keeps the content's digest and never the content itself.

| sensor | stage 1 source (user level) | sees |
|---|---|---|
| processes | polling the process table (`ps` / libproc on macOS, `/proc` on Linux) | program path and digest, signing identity (`codesign`), parent, start time, user |
| files | file events (FSEvents / inotify) on watched folders | new and changed files, executables, mass changes |
| startup items | `~/Library/LaunchAgents`, `/Library/LaunchAgents` (read), login items where readable; systemd user units, autostart | new and changed startup items |
| network | the owner's processes' sockets (`lsof -i` / `/proc/net`) | which program connects to which address and port, first seen |
| sign-ins | `last`, and the unified log where readable | sign-ins and their sources |
| agents | the agent boundary's hook events, when installed | tool calls and results by kind |
| the gate and its fleet | its log, health, manifests, the feed | log gaps, unhealthy states, unusual feed activity, other machines' anomalies |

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

**Negative selection.** In the learning period and afterwards, a detector
that matches the normal is discarded. Only detectors that stay silent on the
machine's self are kept.

**Clonal selection.** A detector whose alarm is **confirmed** is cloned, and
its clones are mutated within bounds to sharpen it. One that stays unused
fades. An alarm counts as confirmed when one of these agrees with it:

- the innate layer scores the same event above its threshold;
- another healthy machine saw the same entity;
- the core's evidence agrees (a signed threat-list match, a false signature);
- the owner marks it so.

**Bounds.** The population has a fixed maximum size, mutation has fixed
bounds, and the core's security parameters (suites, policy, keys) are never
mutated. A detector's alarm alone can act only above the score the innate
layer would need.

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
- **After the learning period** a decision can be:
  - nothing;
  - an alert only;
  - or an action: quarantine the file, stop the program, disable the startup
    item.

  Actions come with a fleet countermeasure, within the caps and the
  never-stop list.

**One rule from the core spec still holds:** a block never stops code that
carries an accepted code signature [spec].

The core's `decide` stays pure, and the new decisions are a separate pure
function with the same no-raise and logging rules [our call].

### 5.6 What is never stopped

- the gate itself and its home;
- the owner's accepted signed code;
- the operating system's own processes: on macOS, Apple-signed platform
  binaries and the processes the system depends on;
- the owner's shell, terminal and editor;
- a list the owner extends with `gate sense allow PATH|DIGEST`, at a
  terminal.

A file under the never-stop list is not quarantined either.

### 5.7 Spreading (G5)

The fleet countermeasures are new advisory actions. Machines sign them with
their service key, as automatic advisories, within the caps. They expire in
24 hours unless renewed by recurrence. Adding them extends the core's closed
evidence list, through a root-signed release [spec §7.2].

- **`sense_block`:** other machines quarantine the digest on sight. `gate run`
  refuses it unless it carries the owner's accepted code signature.
- **`sense_memory`:** a detector definition. Other machines run it through
  their own negative selection, then add it.
- **`sense_watch`:** an entity to score higher, such as a destination or a
  signing identity. It is an alert hint only.

A receiving machine:
- ignores them when they come from a doubtful issuer (section 3);
- applies them only within its own never-stop list;
- logs every one it applies.

### 5.8 The stage-2 seam

The decision function and the actions sit behind an interface: one call for
"may this happen?" before execution and before a connection, and one for "act
on this" after the fact. Stage 1 implements only the second, through user-level
actions. A future system-level enforcer can answer the first: an Endpoint
Security extension, or eBPF.

### 5.9 Resources

The observer is meant to stay below about 2% of one core on average, and under
a set memory size, with polling intervals tuned to that. It is measured in
tests on recorded event streams.

## 6. Testing

- **Recorded normal streams.** On streams of a machine's normal activity
  (processes, files, startup items, connections), the false-alarm rate after
  learning is reported, and kept under a threshold set when planning.
- **Planted anomalies.** Each of these is noticed:
  - a new unsigned executable from Downloads that connects out;
  - a new LaunchAgent pointing into a temporary folder;
  - a burst of high-entropy file rewrites;
  - a sign-in from a new source;
  - a gap in the gate's own log.

  The action and the countermeasure follow, with a reason that names the
  facts.
- **The learning period.** For 14 days the observer acts on nothing and
  reports "would have acted". On day 15 it acts.
- **The rails:**
  - expiry and renewal;
  - the caps;
  - the never-stop list (signed code, system processes, the gate);
  - pause and resume;
  - every undo path;
  - an issuer in dev mode or unhealthy is ignored;
  - a memory cell goes through the receiver's own negative selection.
- **Privacy.** No alert, report, manifest or feed object holds a path, name,
  address or content beyond the core's rules.
- **No raise.** Never-raise properties hold for every sensor parser and for
  the decision function.

## 7. Left to the builder

- The feature schema, the detector representation and the mutation operator.
- The scores, thresholds and context weights, tuned on recorded streams and
  shipped as data in the release.
- Polling intervals and resource budgets per platform.
- The platform details of each sensor, and what is readable without root.
- The exact never-stop list per platform.
- How "the owner marks it so" is entered (`gate sense confirm ID`, at a
  terminal).
