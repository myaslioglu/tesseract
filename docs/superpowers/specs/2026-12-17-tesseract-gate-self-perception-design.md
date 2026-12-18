# tesseract-gate: self-perception as a distributed organism, stage 1

> **SUPERSEDED — do not build from this document.** An independent review on
> 2026-12-18 found serious errors in this design and in the plan made from it:
> the fleet mechanisms above all (consensus, what counts as a cell's own
> confirmation, withdrawal, the rails that rest on signer-declared times), and
> also the name-based never-act list, the scoring model and the port boundary.
> No code built from it was merged. It stays here as a record until a corrected
> design replaces it.

Status: superseded on 2026-12-18 (written 2026-12-17 as the organism-first
revision of the self-perception design). Builds on the core
(`2026-12-16-tesseract-gate-core-design.md`, "the core spec").

Decisions are marked by who made them: **[user]** the owner's answers,
**[our call]** a proposal the owner did not correct and may still veto,
**[spec]** what the core fixed.

## 1. Intent

The owner's first request was a Tesseract that "secures itself by raising its
self-awareness, can mutate and adapt, and transfers the countermeasure when
there is a threat". Reviewing the first version of this design, the owner said
it was being treated as an application glued to one machine, and corrected the
framing [user]:

> It should not be judged only as an independent lump of code tied to my Mac,
> another local computer, or Windows. In the end it is a **life-unit that
> tries to protect its population.**

So Tesseract is one **distributed organism**. Its body is not any computer; it
is the trust root, the signed feed, and the shared immune memory — pure
information that lives in the whole population, not on one host. Each machine
the owner enrols is a **cell** of that organism. A cell senses its own
surroundings, defends itself, and feeds what it learns back into the body, so
the organism's memory outlives any single cell.

This revision re-centres the design on the organism. The host — macOS, Linux,
Windows, a server, a container — stops being the subject and becomes a
replaceable pair of organs: **sense organs** that turn a substrate's reality
into substrate-neutral observations, and **effectors** that carry out
substrate-neutral actions. The body knows nothing about any operating system.

The immune research behind it is Tesseract's own evolve-4 (`docs/EVOLVE4.md`):
passing a countermeasure sideways lowered the breach rate, and the same
channel let a forger trap half the populations. So everything the body shares
is signed, bounded and short-lived, and the organism grows only as the owner
wills (section 2).

Nothing notices every threat. A careful attacker behaves like the normal, and
a departure is not proof. The aim is to notice what is new without anyone
listing it first, and to say why every time.

## 2. The organism

**The body [our call].** The body is substrate-free information and the pure
logic over it:

- the trust graph (the root, certificates, standings) and the keys;
- the signed feed: advisories, manifests, immune memory;
- each cell's learned self (baselines and detectors), kept locally;
- the detection and decision logic, which is pure Python over observations and
  reads nothing of any host.

The body runs wherever Python and the crypto run. It persists in the feed and
in every cell's copy; losing a cell loses no memory. A specific threat gains the
same durability through consensus (6.8): once a majority of the cells have met
it independently, the surviving cells carry the block even after the cell that
first raised it is gone.

**A cell [our call].** A cell is one gate instance the owner has enrolled: a
machine key certified by the root. A cell carries the body, grows sense organs
and effectors for its substrate, senses locally, scores departures, acts
within its reach, and publishes confirmed immune memory back to the body.

**Reproduction is the owner's, and only the owner's [user, spec].** A new cell
is born **only when the owner enrols a machine** — the root certifies its key.
The organism never copies or installs itself anywhere, never recruits a host
on its own. This is both the reproduction rule and the first safety line: a
self-spreading organism is one that, once hijacked, spreads against its own
population — exactly evolve-4's forger result. Owner-born cells plus signed
memory are what keep the organism from being turned on itself.

**Substrate-independence [user].** The body privileges no operating system.
Everything host-specific lives behind two ports (6.2). macOS and Linux organs
ship in stage 1; a Windows, server or container organ is a later adapter, not
a rewrite. Windows is therefore no longer a non-goal of the design — only of
stage 1's shipped organs.

**Self and non-self at two scales [our call].**

- *Cell self:* the machine's learned normal (6.4, 6.5).
- *Organism self:* the enrolled cells and their expected health. A cell that
  drops to dev mode, mismatches its manifest, or an unhealthy gate is a sick or
  foreign cell; the organism distrusts its signals, as the core's attestation
  already judges (6.8).

**Obedience to the owner [spec, user].** The organism decides and spreads on
its own, but the owner is its override: pause, undo, and withdraw at any cell
with the passphrase; the root alone births cells and alone loosens globally
(with one narrow exception, 6.8). The organism never resists its owner.

## 3. Goals, non-goals, anti-goals

### Goals

**G1. Observe [user].** Each cell senses, through its organs:

- its own behaviour: running executions, new code objects, autostart entries,
  changes in sensitive stores, sign-ins;
- what comes in and goes out: files, downloads, connections, what AI agents
  run;
- the organism: its own body files and log, the other cells' manifests,
  unusual feed activity.

**G2. Learn the normal [user].** A cell observes for 14 active days and only
reports, then decides on its own once its learning has been calm enough (6.6).
It keeps learning slowly, because the normal drifts.

**G3. Notice by two layers, approach C [user]:** an innate layer of first-seen
baselines, fast and explainable, and an adaptive layer of detectors that
evolve by negative and clonal selection. The owner chose both, as the body has
both.

**G4. Act within the cell's reach [user].** On code only [spec, see rails]:
isolate a code object (quarantine the bytes), halt a running execution (pause,
reversibly), or disable an autostart entry. What a substrate cannot do, its
effector reports as "alert only".

**G5. Spread through the body [user].** A cell publishes its confirmed
countermeasures and immune memory to the body without asking, even on weak
evidence. For this subsystem that replaces the core's "only conclusive
evidence spreads automatically". What a receiving cell does with it is in 6.8;
the owner chose this knowing a false alarm can spread too.

**G6. Say why [user].** Every autonomous action is logged and alerted with its
reason — which layer, which baseline or detector, what it saw — never content
or secrets.

### Non-goals, stage 1

- **Acting before something runs, and network blocking.** Both need deeper
  organs than the owner's user level grants: on macOS an Endpoint Security
  system extension, on Linux eBPF or fanotify, each needing system privilege.
  That is a later stage of embodiment (6.10), a separate project [user: staged].
- **Seeing or acting beyond the owner's account** on a host.
- **Antivirus-style malware signatures, and judging documents.** Known-bad
  lists stay the core's signed threat lists; documents stay with the core's
  checks at its boundaries.
- **Shipping a Windows / server / container organ.** The architecture allows
  one; stage 1 does not build it.

### Anti-goals

- **The organism reproducing itself.** Only owner enrolment births a cell; the
  gate never installs or copies itself anywhere [spec, user].
- **Resisting the owner** [spec].
- **Content or secrets leaving a cell**, beyond what the core already permits:
  alerts and reports go to the owner's private feed and may name files, with
  `redact_names` giving digests [spec]; fleet immune memory carries digests,
  detector parameters and counts only, never a name, path or address [our
  call]; observations and anything tuned on them stay on the cell [our call].
- **Breaking the owner's work** by acting on what must never be stopped (6.7).
- **An administrator-password prompt.** Nothing in stage 1 runs a command that
  asks for one [our call].

## 4. Safety rails [our call]

The owner chose full autonomy; these rails keep that choice while bounding a
wrong decision. The owner did not correct them, and set the points marked
[user].

**Reproduction.** A cell is born only by owner enrolment (section 2). Nothing
here lets the organism enrol, install or copy itself.

**Lifetime and renewal.**

- Every autonomous countermeasure, local or in the body, lives 24 hours and
  then lapses unless renewed.
- **Only a cell's own fresh detection renews or confirms.** A detection counts
  when the cell's innate layer or one of its own detectors made it on a new
  event; seeing the same code again is not a new event [spec §7.2]. Nothing a
  cell was told — a received countermeasure, an adopted detector, a hint — ever
  confirms, renews, clones or re-publishes. So one cell's false alarm cannot
  keep itself alive by bouncing through the population (evolve-4's trap).
- Automatic renewal of a body-wide countermeasure stops after 72 hours; past
  that it lives only if the owner confirms it with `gate sense confirm ID`,
  which issues the core's by-hand block with the sign key. So a single cell
  cannot keep a block alive on its own beyond 72 hours; durability past that
  comes only from the owner's confirm, or from a consensus of a majority of
  non-doubtful cells, each on its own fresh detection (6.8).

**Limits.**

- Never acted on (6.7): the owner's accepted signed code; the gate, its
  launcher and repair paths; the operating system's own processes; the owner's
  shell, terminal, editor and AI-agent sessions; a list the owner extends;
  whatever the owner has undone.
- Daily caps per cell, for each action and for body countermeasures; the
  core's 20-automatic-advisories-a-day cap applies.
- A doubtful cell's signals and countermeasures are ignored by the others
  (dev mode, manifest mismatch, unhealthy — the core's attestation).

**The owner's controls.**

- **Pause:** `gate sense pause` stops autonomous action at once; observation
  and alerts continue; `gate sense resume` restores it.
- **Undo:** `gate sense undo ID` resumes a halted execution, restores a
  disabled autostart, or releases a quarantined file. The undone code object's
  digest joins the cell's self, so it is not acted on again.
- **Withdrawal, without the root [user]:** with the machine's passphrase, undo
  also withdraws the matching body countermeasure from every cell, by a
  `sense_withdraw` signed with the sign key. It can name only this subsystem's
  automatic countermeasures, never the root's or the core's. A thief holding
  only the passphrase-less service key cannot withdraw anything.
- **Stop means pause [our call]:** a halted execution is paused, not killed, so
  undo loses nothing. If anything but the owner's undo resumes it, that is
  strong evidence: it is terminated and its code object quarantined.
- **A self-brake [our call]:** three undos within 7 days drop the cell to
  alerts only for 7 days, with a reason.

## 5. Approaches

The owner chose **organism-first [user]**, over two alternatives put to them:

- **Organism-first (chosen).** The body (population, trust, immune memory,
  decision) is the centre and is substrate-free; the host is a replaceable
  organ/effector adapter. Costs a design-and-plan revision; buys
  substrate-independence (Windows, servers, containers as future cells) and a
  body that cannot be hijacked into spreading itself.
- **Abstract the host only.** Keep stage-1 scope but isolate the host behind a
  port now, defer the re-centring. Cheaper; leaves the organism layer implicit.
- **As-is.** The host-first observer, with the fleet as a secondary layer.

Within the organism, the detection design is approach C of the earlier
conversation: innate and adaptive layers together, mapping evolve-4 onto a real
system — the cassette becomes the detector, the channel the signed feed, the
forger's lesson signatures and health checks.

## 6. Design

### 6.1 The body (substrate-free)

The body is the existing core (trust, crypto, feed, log, quarantine, decide)
plus the new detection and decision logic, all pure Python over
substrate-neutral values. It gains no host knowledge. New pieces: the innate
layer (6.4), the adaptive layer (6.5), the sense decision (6.6), and the
population immune response (6.8). Each is pure and never raises (a sensor
parser, `innate.score`, `detectors.matches`, `decide.sense_decide`,
`fleet.fold`), checked with hypothesis as the core checks its parsers.

A cell is a long-running process, `gate sense`, at the owner's user level. It
runs only while the gate is healthy; unhealthy, it observes and alerts but
takes no action. It needs an enrolled, healthy gate to take part in the body;
a dev-mode cell acts only locally and the body ignores it.

### 6.2 The two ports

The body speaks a substrate-neutral vocabulary; organs and effectors translate.

**Observations (afferent).** A sense organ turns its substrate's reality into
`Observation`s: who, what, where, when, with the content's digest and never the
content. The body's entity vocabulary:

- a **code object** — a digest, with a path hint (a program file, script, app
  bundle, autostart target);
- a **running execution** — an opaque handle a cell can re-check ("is this
  still the same execution?") and act on; on a host it is `(pid, start, path)`;
- an **autostart entry** — a handle and its target code object;
- a **channel** — `(code object, destination, port)`;
- an **identity** — a signer class and optional team;
- a **sign-in** — a principal and a source;
- a **self event** — a body-file change, a log gap, an unhealthy state, a cell
  mismatch, a feed anomaly.

**Where host knowledge lives [our call].** The organ does all the classifying.
It maps a substrate's reality into a fixed, closed vocabulary of classes — the
kind of store (downloads, temporary, applications, system, cache, …), the
signer class, the lineage, the port class, the age band — and the body scores
only those classes, plus opaque digests and handles. The body never parses or
interprets a raw path, name or address. A path survives across the port only as
a display hint for the owner's alerts and as part of the cell's own local
baseline identity; it is never a scoring input. So the body has no
operating-system knowledge, and two organs that emit the same classes drive the
same decision (the §7 determinism test). The §8 "feature schema" fixes the
classes' contents; this fixes where they are decided.

**Actions (efferent).** An effector carries out substrate-neutral verbs:

- `isolate(code_object)` — quarantine the bytes;
- `halt(running_execution)` / `resume` / `terminate`;
- `disable(autostart_entry)`.

Each effector declares what its substrate supports; an unsupported verb becomes
"alert only", never a silent failure.

**The handle's life [our call].** A running-execution handle lets the cell
re-check identity later (on a host, the pid with its start time and path). The
cell persists each live halt and isolation as an obligation in its local store,
keyed by the action ID. On restart it reconciles every obligation: the same
execution still halted is kept; a different execution now at that pid means the
original ended and the obligation closes; an execution running again that the
owner did not resume is terminated and its code object isolated (section 4). On
uninstall the cell resumes every execution it halted. `isolate` reuses the core
quarantine store under a new `sense` holder class, so undo — and the "undone
digest joins the cell's self" rule — have a holder to key on, and a resident
file the cell quarantined is released exactly as any held file.

This boundary is the whole of the host coupling. A new substrate is a new organ
and effector, nothing in the body.

### 6.3 Sense organs, stage 1

| organ | macOS source | Linux source | yields |
|---|---|---|---|
| executions | libproc via ctypes | `/proc` | code object (path, digest, signer via `codesign`/none), parent chain, start, user |
| files | FSEvents-style polling of watched stores | inotify-style polling | new/changed files, executables, mass changes |
| autostart | `~/Library/LaunchAgents`, `/Library/LaunchAgents`, login-items store (read; never a password-prompting command) | systemd user units, autostart | new/changed entries and targets |
| channels | `lsof -i -n -P` | `/proc/net/*` | code object → destination, port, first seen |
| sign-ins | `last`, unified log where readable | `last`, journal where readable | sign-ins and sources |
| the organism | its own body files, log, health, the feed, other cells' manifests | same (substrate-free) | self events |

AI-agent activity is sensed as ordinary executions: an agent session and what
it starts are executions like any other. A later agent organ can add detail,
but stage 1 needs no unapproved design for it. What an agent runs is fair game;
the agent session itself is never halted (6.7).

Measured on the development Mac: reading all ~720 executions' paths takes about
3 ms; `lsof -i -n -P` about 0.03 s (owner's connections only); a sign-in log
query about 1.7 s, so it is polled rarely.

**Lineage [our call].** Each execution carries its parent chain. Under a package
manager, a build tool or an agent session, new code is expected (about 280 new
executables in two weeks in this Mac's caches alone), so there novelty alone
scores low and only behaviour counts — a new destination, a new autostart, a
touch of the body's files, a burst of rewrites.

### 6.4 Innate layer: first-seen baselines

The cell keeps a baseline of what it has seen: code objects by digest and path,
signers, parent–child pairs, code-object–destination pairs, autostart entries,
sign-in sources, and file-change rates. After learning, a new entity or
relation is scored by context, and context raises the score — a new code object
from downloads, with no known signer, that opens a connection, or adds an
autostart entry; or a burst of rewrites with rising entropy. Scoring rules are
data shipped in the release, and every score names the facts behind it.

### 6.5 Adaptive layer: evolving detectors

A detector is a small bounded pattern over observation **feature classes** — the
kind of store, the signer class, the lineage, the port class, the age, not any
name — so a detector holds no name, path or address, and sharing one leaks
none. Detectors are data; they never execute.

- **Negative selection:** a detector that matches the cell's own normal is
  discarded; only those silent on self are kept.
- **Clonal selection:** a detector whose alarm is *confirmed* is cloned and its
  clones mutated within bounds; an unused one fades. An alarm is confirmed when
  the innate layer scores the same event high, the core's evidence agrees, the
  owner confirms it, or another healthy cell detected the same entity **on its
  own** (section 4: what a cell was told never confirms).
- **Bounds:** a fixed population size, fixed mutation bounds; the core's
  security parameters (suites, policy, keys) never mutate. A detector alone acts
  only above the innate layer's action threshold.
- **Provenance:** every detector records whether it is the cell's own or
  adopted from a named body countermeasure; an adopted one acts only while its
  source lives, becomes watch-only when the source lapses, and is removed when
  the source is cancelled or withdrawn.
- **Immune memory:** a confirmed detector becomes a memory cell, published to
  the body (6.8); other cells adopt it after their own negative selection.

### 6.6 Deciding

A pure function combines the two layers' scores, the core's evidence and the
cell's state into a verdict, logged through the core log with `boundary="sense"`.

- **Learning:** every decision is "observe", logged and reported as "would have
  acted". It ends on day 15 only if the last 7 active days held at most one
  would-act; else learning continues, with a reason, until the owner forces it
  with `gate sense start`.
- **Acting:** nothing, an alert, or an action on a code object (isolate, halt,
  disable), each with a body countermeasure, within the caps and the
  never-act list.
- A block never stops code carrying an accepted code signature [spec].

The core's `decide` stays pure and unchanged; the sense decision is a separate
pure function with the same no-raise and logging rules.

### 6.7 What is never acted on

The gate, its home and its launcher; the owner's accepted signed code; the
operating system's own processes (on macOS Apple-signed platform binaries and
the processes the system depends on); the owner's shell, terminal, editor and
AI-agent sessions — what they start is not exempt; a list the owner extends
with `gate sense allow PATH|DIGEST`; and whatever the owner has undone. A code
object on this list is never isolated either.

### 6.8 The population immune response

Body countermeasures are new signed advisory actions. They live in a separate
feed tree, `sense/<service-kid>/<seq>.json`, signed by the cell's service key
and verified as an independent chain with its own rollback and fork memory. So
they never collide with the core's `advisories/<kid>/` chain, and a gate
without the sense subsystem simply never reads the `sense/` tree — no new key,
no lost compatibility [our call]. They expire in 24 hours unless renewed by the
cell's own fresh detection (section 4), within the caps.

- **`sense_block`** — a code object's digest. Code only [spec, decision 6].
- **`sense_memory`** — a detector definition; a receiving cell runs it through
  its own negative selection, then adopts it with its provenance.
- **`sense_watch`** — the digest of a destination or signer, to score higher;
  an alert hint only.
- **`sense_withdraw`** — signed by a cell's sign key, by hand, with the
  passphrase (section 4). It is the one place a machine key loosens anything:
  the fold accepts it only against this subsystem's own automatic
  countermeasures and ignores a withdraw that names a root or core advisory. A
  stolen sign key *with* its passphrase could therefore withdraw fleet sense
  protections — an exposure already dominated by what such a key does in the
  core (it can sign code every gate trusts), so it opens no new catastrophic
  surface [our call].

**What a receiving cell does [user].**

- **Code new to it** (not in its learned self): it acts on sight — isolates the
  file, halts the execution, refuses `gate run`.
- **Code it knows as normal:** it alerts and raises the score only, and acts
  only if its own evidence agrees.

So a real threat reaching another cell is new there and is stopped at once,
while a false alarm — or a thief's forged countermeasure — cannot stop the code
a cell already runs every day. A receiving cell decides doubt for itself, from
the issuer's signed manifest, reusing the core's attestation judgment: an issuer
in dev mode, whose `code_digest` does not match the root-signed release it
claims, or whose release the root revoked, is doubtful and its countermeasures
are ignored; so is an issuer with no manifest, or one older than the feed's
staleness bound. This needs no new manifest field — the manifest is signed by
the issuer's service key and already carries the mode, the version and the
`code_digest`, and an older gate would reject an added field — it only wires
`attest.compare`'s existing judgment into the receive path, where today it only
raises an alert [our call]. A receiving cell applies a countermeasure only
outside its never-act list, and logs each one.

**A stolen service key [spec, user]** can publish up to 20 `sense_block`s a
day. They bind code only, never the owner's signed code, act on sight only on
code new to a cell, and lapse within 24 hours; the owner withdraws them with
the passphrase, without the root.

**Consensus promotion [user].** A threat several cells meet independently
becomes durable fleet memory, without the owner. The body counts, per code
object, the distinct **non-doubtful** cells whose **own fresh** detection
published a `sense_block` for it — each signed by that cell's own service key,
so a count of N means N distinct certified keys, which one stolen key can never
reach. When that count passes **half of the live non-doubtful cells, and is at
least two**, the digest is under a **consensus block**: in force for 30 days
from the latest contributing detection, held as long as a majority keeps
confirming it with their own fresh detections, lapsing when they fall below the
majority for 30 days. (A single cell therefore reaches no durable tier on its
own — 6.6's 72-hour ceiling binds it; only the owner or a majority does.) Three
things keep this from reopening evolve-4's channel:

- **Only an own fresh detection counts.** A cell acting *on sight* because it
  was told — a received `sense_block` on code new to it — never publishes and
  never counts; only a detection whose own score crossed the action threshold
  does. So one cell's false alarm cannot become another cell's confirmation,
  and the reinforcing loop never forms.
- **Independence is cryptographic.** Each confirmation is a distinct certified
  key's signature; a majority means compromising a majority of the owner's
  machines, already near-total compromise — and even then the block is code
  only, never stops the owner's signed code, and the owner withdraws it with
  the passphrase or the root cancels it.
- **It is emergent, not a new authority.** No cell signs a "promotion"; every
  cell derives the consensus block the same way from the feed's record of
  `sense_block`s, so there is no new signed action and nothing a single key can
  forge. A `gate sense allow`, an owner withdrawal, or a root cancel suppresses
  it like any block.

### 6.9 Embodiment on macOS: the launcher

A sense organ needs its substrate's senses. On macOS, seeing and moving files
in Downloads, Desktop and Documents needs Full Disk Access, which the owner
grants in System Settings. The grant goes to a small launcher, not to Python
[user]:

- its source is a short, readable Swift file in the repository;
- `gate sense install` builds it on the machine with the Command Line Tools'
  `swiftc` and points the LaunchAgent at it;
- it starts the gate as its child **without passing the grant on**, and itself
  does the few file operations that need it — scan a watched store, measure a
  file, take a code object into quarantine, put one back — returning no content.
  So the grant never reaches Python, whose interpreter and standard library the
  owner's account can change;
- Python and gate upgrades leave the grant alone; a change to the launcher's
  own source needs the grant again, and the installer says so.

This is wholly a property of the macOS organ. Linux needs nothing like it; a
future organ brings its own embodiment.

### 6.10 Stages of embodiment

The decision and the effectors sit behind an interface with two calls: "may
this happen?", before execution or a connection, and "act on this", after the
fact. Stage 1 implements only the second, through user-level effectors. A later
stage — an Endpoint Security extension, eBPF, a Windows service — answers the
first and gives the cell deeper organs, with the same body. A later agent organ
can call the same interface to refuse a tool call that touches a blocked digest.

### 6.11 Resources

A cell stays below about 2% of one core on average and under a set memory size,
polling intervals tuned to that, measured on recorded streams.

## 7. Testing

- **Recorded normal streams [our call]:** learning records the cell's normal;
  the recording and anything tuned on it stay on the cell; a local evaluation
  reports the false-action rate; public CI runs on synthetic streams only; no
  release ships anything learned from the owner. The bar is at most one false
  action a week.
- **Planted anomalies**, each noticed with a reason that names the facts: a new
  unsigned executable from downloads that connects out; a new autostart into a
  temporary store; a burst of high-entropy rewrites; a sign-in from a new
  source; a gap in the body's log; a script an agent starts that writes into
  the body's files.
- **Substrate port:** the body decides identically given the same observations,
  whichever organ produced them; an effector that cannot perform a verb yields
  "alert only".
- **The learning period:** 14 active days of observe-only; day 15 acts only if
  calm.
- **The rails:** 24-hour expiry and renewal only by own fresh detection;
  nothing told confirms, renews or re-publishes; the 72-hour ceiling and
  `confirm`; the receiving rule (on sight for new code, alert for known); the
  caps; the never-act list; pause/resume; every undo path and the withdrawal
  with the passphrase (refused for anything but this subsystem's automatic
  countermeasures, and without the passphrase); an undone digest is not acted
  on again; a halted execution resumed by another is terminated and quarantined;
  the self-brake; a doubtful issuer ignored; a memory cell through the
  receiver's own negative selection; the launcher's grant never reaching its
  child.
- **Consensus:** independent own-fresh detections by a majority of distinct
  non-doubtful cells promote a digest to a 30-day consensus block; a single
  key's many blocks never promote; an on-sight action from a received block
  never counts toward it; the block lapses after 30 days without a majority; a
  dead confirmer's share is recomputed over the survivors; a `gate sense allow`,
  an owner withdrawal and a root cancel each suppress it; a doubtful cell's
  confirmation does not count.
- **Reproduction:** nothing in sense enrols, installs or copies a cell; a cell
  joins the body only through `gate enroll` and a root certificate.
- **Privacy:** no feed object holds a name, path, address or content; alerts and
  reports follow the core's rules and `redact_names`.
- **No raise**, and **no administrator prompt** (a source scan for the banned
  commands).

## 8. Left to the builder

- The feature schema, the detector representation and the mutation operator.
- The scores, thresholds and context weights, tuned on synthetic streams and
  the owner's own learning, shipped as release data with nothing learned from
  the owner.
- Polling intervals and resource budgets per substrate.
- The exact organ and effector details per substrate, and what is readable or
  doable without system privilege.
- The exact never-act list per substrate.
- The launcher's protocol, and how it keeps the grant from its child.
- The lineage features, and which tools count as package managers and build
  tools.
- The handle a running execution and an autostart entry carry across the port.
- The format of action IDs, and how `gate sense confirm ID` is entered.
- The data structures that count consensus confirmations over the feed's record
  (the policy — a majority of live non-doubtful cells, floor two, a 30-day
  window, own-fresh and non-doubtful only — is fixed in 6.8).
