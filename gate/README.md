# tesseract-gate

A gatekeeper for the owner's own machines. It checks its own code first, then
what enters and leaves the machine it runs on:

- **code** runs through `gate run` only if a key of the owner's fleet signed
  those exact bytes;
- **documents** that arrive go through `gate in`, which quarantines what looks
  dangerous;
- **files that leave** go through `gate out` and the git pre-push hook, which
  stop known kinds of secrets;
- **countermeasures travel**: when one machine sees a false signature on code,
  it publishes a signed block that every other machine applies; the owner can
  publish narrower ones by hand, and only the root can loosen anything;
- **the Mac itself** can be watched by `gate sense`, which writes down what
  runs, connects, starts at login and signs in, and reports what was new. It
  changes nothing.

It grew out of Tesseract's evolve-4 immune system (see the root
[README](../README.md), section 3.5). The design is
[`docs/superpowers/specs/2026-12-16-tesseract-gate-core-design.md`](../docs/superpowers/specs/2026-12-16-tesseract-gate-core-design.md);
the plan it was built from is
[`docs/superpowers/plans/2026-12-16-tesseract-gate-core.md`](../docs/superpowers/plans/2026-12-16-tesseract-gate-core.md).

## What it is made of

- **Signatures are hybrid**: Ed25519 and ML-DSA together, and both halves must
  verify. Machine keys use ML-DSA-65, the root uses ML-DSA-87. A signature
  holds while either family holds, a future quantum computer included.
- **Trust is a chain**: root → machine certificate (a year) → signed
  statement. Each machine holds two keys: a **sign key** behind a passphrase,
  for code signatures, provenance, overrides and advisories by hand, and a
  **service key** with no passphrase, which signs only automatic blocks and
  this machine's manifest.
- **Keys at rest** are wrapped with Argon2id and ChaCha20-Poly1305. The root
  lives on a removable device, with a second device as its backup.
- **The feed** is a private git repository the owner's machines share. It
  carries certificates, advisories, manifests and daily reports. Every gate
  verifies everything it pulls, and refuses a rollback, a fork or a rewritten
  history.
- **The log** is append-only and hash-chained. Its tip goes into every
  manifest, so another machine can see if a log was cut or rewritten.
- **Alerts** become issues in the feed repository, so they reach the owner's
  phone. An alert names kinds, digests and file names (only digests with
  `redact_names`), never content and never a secret. A gate opens at most 25
  issues of each kind a day, oldest first, so a flood of one kind never holds
  back another; past that, one issue a day says how many of that kind wait in
  `gate status`.

## What it does not protect against

Stated plainly:

- **Bypass.** It is a discipline tool, not enforcement. `python x.py` skips
  `gate run`, `git push --no-verify` skips the hook, and a file never given to
  `gate out` is never scanned.
- **Malware already running as you.** It can read the service key, edit the
  installed gate, or wait for you to type a passphrase. The self-check and
  the manifests catch accidents and lazy tampering, not a careful attacker.
- **Partial coverage.** `gate run` verifies the file it is given, or a signed
  bundle. It does not verify the interpreter, the libraries it imports, or
  what the program fetches later.
- **Unknown secrets and unknown threats.** The scan matches patterns; it
  misses secrets it has no pattern for, and encoded, split or encrypted ones.
  The threat lists know only what someone listed.
- **Unsafe signed code.** A signature says who vouched for the bytes, not
  what they do.
- **A weak passphrase.** Argon2id makes each guess expensive. It cannot make a
  guessable passphrase strong.
- **Young algorithms.** ML-DSA was standardised in 2024; hence the hybrid.
- **Freezing the feed.** A rollback is refused, but news that is withheld is
  noticed only by the feed's age (a warning after 7 days).
- **A stolen service key** can publish up to 20 automatic blocks a day,
  forge its machine's manifest and revoke itself. The blocks stop no signed
  code and no document: they are noise until they lapse or the root cancels
  them.
- **A stolen sign key with its passphrase** signs code that every gate
  accepts until the root revokes it, and publishes bounded tightenings for up
  to 30 days.
- **A common name or literal.** The bounds stop wildcards, not a 16-byte
  string many files share or a name like `report.pdf`. An alert reports a
  wide match; the root cancels it.
- **A tampered document does not spread by itself.** It is quarantined where
  it is seen; other machines learn of it only if you block it by hand.
- **A revoked key's earlier tightenings stay** until they expire. After a
  theft the root may have to cancel as well as revoke.
- **A forgotten renewal.** A lapsed key's signatures are refused until the
  root renews it.
- **A dishonest retirement.** Retirement trusts the leaving machine's log of
  what it signed. If that machine is in doubt, revoke it instead.
- **A stolen root, or both root devices lost.** Nothing stands above the root.

## Install

Python 3.11 or newer. Install a release wheel with uv, or with pipx:

```sh
uv tool install tesseract_gate-0.1.0-py3-none-any.whl
pipx install tesseract_gate-0.1.0-py3-none-any.whl
```

On a machine that has no gate yet, nothing can check the wheel for you:
compare its SHA-256 (`shasum -a 256 FILE`) with the release statement in the
feed, and the root fingerprint the gate prints with the one you wrote down.
After that, `gate update` checks every new release with the installed gate.

The gate keeps its state in `~/.tesseract-gate/` (or `$GATE_HOME`), mode
0700. `config.toml` there holds local facts only:

| key | meaning |
|---|---|
| `machine` | this machine's label, like `laptop` |
| `feed_remote` | the feed repository's git URL |
| `release_repo` | the feed repository as `owner/repo`, for alerts and releases; read from `feed_remote` when that is a GitHub URL |
| `inbox` | the folder `gate in --watch` watches |
| `alerts` | `false` keeps alerts on this machine (they still show in `gate status`) |
| `redact_names` | `true` puts digests instead of file names in alerts and reports |
| `installer` | `uv` (default) or `pipx`, for `gate update` |
| `[interpreters]` | e.g. `".py" = ["/usr/bin/python3"]`, for `gate run` |
| `[scan]` | size limits for the secret scan |
| `[policy]` | a stricter local value for `min_suite`, `max_feed_age_days`, `stale_feed`, `opaque_out` or `unknown_document`; never a looser one |

## The first machine

1. Make the feed repository yourself, private, and never the Tesseract
   repository:

   ```sh
   gh repo create tesseract-gate-feed --private
   ```

2. Write `~/.tesseract-gate/config.toml`:

   ```toml
   machine = "laptop"
   feed_remote = "git@github.com:OWNER/tesseract-gate-feed.git"
   ```

3. Make the root on a removable device, then copy it to a second device. Each
   asks for a passphrase of at least 20 characters or 6 words.

   ```sh
   gate init --root-dir /Volumes/ROOT-A
   gate root backup --root-dir /Volumes/ROOT-A --to /Volumes/ROOT-B
   gate root check --root-dir /Volumes/ROOT-B
   ```

   `gate init` prints the root fingerprint. **Write it down on paper**: every
   machine you enroll asks you to confirm it. The gate refuses a root folder
   on the same disk as its home unless you add `--force`.

4. Enroll this machine and publish its certificates:

   ```sh
   gate enroll --machine laptop --root-dir /Volumes/ROOT-A
   gate feed push
   gate status
   ```

## A second machine

Write its `config.toml` with its own `machine` label and the same
`feed_remote`. With the root device plugged in:

```sh
gate enroll --machine desktop --root-dir /Volumes/ROOT-A   # type the root fingerprint's first 16 characters
gate feed push
```

Without the root device at hand, make a request, certify it where the root
is, and carry the certificates back:

```sh
gate enroll --machine desktop --root-pub root.pub.json --request-out req.json   # on the new machine
gate root certify req.json --root-dir /Volumes/ROOT-A --out certs.json         # where the root is; type the request fingerprint
gate enroll --install certs.json                                               # on the new machine
```

`root.pub.json` is in the feed repository and on the root device. It is only
for reading: the anchor is the fingerprint you confirm. Then run
`gate feed pull` on the other machines.

## Daily use

| command | what it does |
|---|---|
| `gate sign FILE…` | sign code with the sign key |
| `gate sign --bundle DIR` | sign a folder as one bundle (`.bundle.gsig`) |
| `gate sign --inspect FILE` | show the file, then sign it after you type the first 8 characters of its digest |
| `gate run [--with PROGRAM] FILE [ARGS…]` | run exactly the verified bytes, from a private copy |
| `gate in FILE…` | check incoming documents; quarantine what is suspicious |
| `gate in --watch [--inbox DIR]` | the same for a folder, in the foreground; clean files move to `accepted/` |
| `gate quarantine list \| show \| release \| purge DIGEST` | look at or release what is held |
| `gate out FILE… [--to DIR]` | scan for secrets; a clean file gets a provenance signature |
| `gate out --override ID` | accept one logged finding on this machine, with a reason |
| `gate hook install [REPO]` | install the pre-push hook in a git repository |
| `gate feed pull` / `gate feed push [--report]` | sync with the other machines; `--report` also publishes today's report |
| `gate status` | health, keys and their expiry, feed age, policy, advisories, queued alerts |
| `gate log verify` | recompute the log's chain and compare it with this machine's manifests |
| `gate log repair` | after a crash: accept the one entry written past the remembered tip (see Recovery) |
| `gate attest [--check]` | write this machine's manifest, or compare the others' |

Code that is not signed asks you at a terminal (the `--inspect` flow) and
exits 22 without one. A signature beside a file is `FILE.gsig`; a code
signature there wins over a provenance one, and `gate out` keeps it (the
provenance signature then stays in the gate's store). `gate out` sends the
bytes it scanned, and refuses a file that changed after its scan.
`gate in --watch` sends alerts and publishes its blocks after every pass, and
decides a file it denied only once, until the file changes. `gate in` takes
files, not symbolic links, and quarantines only a file with one name: a file
it would quarantine that has another name (a hard link) is denied and left
where it is, because taking one name would leave the bytes under the other. A
bundle with a listed file missing is refused as `bundle_incomplete`: it is not
a false signature, so it blocks nothing elsewhere. Bundles leave out Python's
caches (`__pycache__`, `*.pyc`); sign again any bundle signed by an earlier
build that listed them.

Quarantine copies a file in, then removes it, so what it holds is exactly what
it took. If filing it then fails (a full disk, say), the file is put back where
it was; if it cannot go back (another file took its name meanwhile, say), it
stays in `quarantine/.incoming/` with a note beside it. `gate quarantine list`
shows such a file as `incoming (not filed)`, with its name and size, and
`gate status` counts them. Move it out by hand. `gate quarantine release`
writes a file back only under a free name, at its original path or in
`--to DIR`: a name held by a file, or by a symbolic link even a broken one, is
refused and the file stays held, so a release never writes through a link.

Exit codes: 0 done, 2 a usage error, 20 denied or refused, 21 quarantined, 22
the owner is needed at a terminal, 23 the gate is unhealthy. An unhealthy gate
denies every check and refuses to act; only `status`, `log verify`,
`log repair`, `attest` and `quarantine list|show` still work, and, on a machine
not enrolled yet,
`init`, `enroll` and the root device's `backup`, `check` and `certify`.

### The inbox watcher, unattended

The gate installs no service for the inbox. To keep `gate in --watch` running,
write a unit yourself; find the path of `gate` with `command -v gate`. On macOS,
save this as `~/Library/LaunchAgents/local.tesseract-gate.watch.plist`:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>local.tesseract-gate.watch</string>
  <key>ProgramArguments</key>
  <array>
    <string>/Users/YOU/.local/bin/gate</string>
    <string>in</string>
    <string>--watch</string>
  </array>
  <key>EnvironmentVariables</key>
  <dict>
    <key>PATH</key><string>/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin</string>
  </dict>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>ThrottleInterval</key><integer>60</integer>
  <key>StandardOutPath</key><string>/Users/YOU/Library/Logs/tesseract-gate-watch.log</string>
  <key>StandardErrorPath</key><string>/Users/YOU/Library/Logs/tesseract-gate-watch.log</string>
</dict>
</plist>
```

```sh
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/local.tesseract-gate.watch.plist
launchctl bootout gui/$(id -u)/local.tesseract-gate.watch      # to stop it
```

On Linux, save this as `~/.config/systemd/user/tesseract-gate-watch.service`:

```ini
[Unit]
Description=tesseract-gate inbox watcher

[Service]
ExecStart=%h/.local/bin/gate in --watch
Restart=on-failure
RestartSec=60

[Install]
WantedBy=default.target
```

```sh
systemctl --user daemon-reload
systemctl --user enable --now tesseract-gate-watch
```

`PATH` must reach `gh` and `git`, for alerts and for publishing blocks. An
unhealthy gate refuses to start watching (exit 23); the unit retries once a
minute. On Linux a user unit runs only while you are logged in, unless you run
`loginctl enable-linger $USER` once. On macOS an inbox inside Downloads,
Desktop or Documents is readable by a launchd agent only after you give `gate`
(or its Python) Full Disk Access in System Settings, Privacy & Security.

## Countermeasures

**Automatic.** When a machine sees a *false signature on code*, meaning a
fleet key's signature over other bytes or a forged one, its service key signs
a block of those bytes for 30 days and pushes it at once. Every gate then
refuses those bytes as unsigned code. Such a block never stops code that
carries a valid code signature, and never changes a verdict on a document, so
a poisoned channel cannot make the machines block one another's work. It is
renewed only when a false signature is seen again in its last 10 days; the
bytes arriving alone never renew it. A machine issues at most 20 a day, and
none for bytes it holds an accepted signature for.

**By hand**, at a terminal, with a reason (kept in this machine's log) and the
sign key's passphrase; each binds every gate for 30 days:

```sh
gate advise block FILE|SHA256
gate advise name NAME            # no wildcards
gate advise literal HEX          # 16 bytes to 4 KiB
gate advise min-suite SUITE
gate advise --renew ID           # the 16-character id it printed
gate advise revoke-self          # both of this machine's keys, after a typed confirmation
```

A machine's block by hand gives way to another machine's code signature, never
to its own. No block gives way to a provenance signature.

**By the root**, wherever a root device is plugged in:

```sh
gate root advise block SHA256 --root-dir DIR [--expires-days N]
gate root advise name|glob|literal|min-suite VALUE --root-dir DIR
gate root advise revoke-key KID --root-dir DIR
gate root advise cancel --ids ID… | --issuer KID --through-seq N --root-dir DIR
gate root advise set-policy FILE.json --root-dir DIR
gate root advise revoke-release VERSION --root-dir DIR
```

Only the root can loosen: cancel a block, release what the root holds, change
policy.

## Renewal, retirement, rotation

**Renewal.** Certificates last a year. Alerts start 30 days before the end.
Renew with either root device, and alternate the two so both are known to
work:

```sh
gate root certify --renew KID… --root-dir DIR    # or --all
gate feed pull                                   # on each machine, to install them
```

A lapsed key is suspended, not condemned: renew it and its signatures count
again.

**Retirement.** A machine that leaves exports the list of what it signed; the
root freezes that list. Its listed signatures stay valid after its
certificates end, and anything it signs later is refused:

```sh
gate retire --export req.json                  # on the leaving machine
gate root retire req.json --root-dir DIR       # where the root is; type the request fingerprint
```

If its log is lost or in doubt, revoke it instead.

**Root rotation.** **Every machine must run `gate feed push` first**, so that
its certificates are in the feed and the new root renews them. Then:

```sh
gate root rotate --root-dir OLD --new-root-dir NEW
gate root backup --root-dir NEW --to SECOND-DEVICE
```

Each machine follows the rotation on its next `gate feed pull`.

## Recovery

- **A lost root device.** Work from the backup device and make a new backup
  with `gate root backup`. If the lost device's passphrase may be known, rotate
  the root.
- **A stolen machine.** Where a root device is, revoke both of its keys:
  `gate root advise revoke-key KID --root-dir DIR`. The gate proposes
  `through_seq`, the number of advisories the key has published; lower it to
  cut off what a thief published. Cancel earlier tightenings if needed
  (`gate root advise cancel`). The machine's keys are under `certs/<kid>/` in
  the feed, and each certificate names its machine. A machine still in your
  hands that you no longer trust can revoke itself: `gate advise revoke-self`.
- **A stolen root, or both devices lost.** Nothing stands above the root.
  Make a new root on a new device from an empty home
  (`GATE_HOME=$(mktemp -d) gate init --root-dir NEW`), then re-root each
  machine by hand and certify it again:

  ```sh
  gate enroll --reroot --root-pub NEW/root.pub.json --request-out req.json
  gate root certify req.json --root-dir NEW --out certs.json   # where the new root is
  gate enroll --install certs.json
  ```
- **A crash while the log was written.** If the machine stopped between writing
  a log entry and saving its tip, the gate reports `log_tip_mismatch` and stays
  unhealthy: its log takes no entry until then, so nothing can hide the gap.
  `gate log repair` shows that one entry and accepts it as the tip after you
  type `repair`, and logs the repair. It refuses anything else (a log cut short,
  an entry rewritten): a log that cannot be trusted means revoking the machine.

## Updates

Releases are signed only by the root, on the owner's machine; CI holds no key.
The wheel goes up as a release of the private feed repository, never as a
Tesseract release, which Zenodo archives.

```sh
gate root release dist/tesseract_gate-0.2.0-py3-none-any.whl --version 0.2.0 --root-dir DIR
gate update      # on each machine: never by itself
```

`gate update` pulls the feed, takes the highest release that is not revoked,
downloads its wheel with `gh`, checks its size, digest and every file against
the root's statement with the installed gate, and reinstalls with the pinned
dependency versions. It refuses a lower version, and it refuses to run on an
unhealthy gate. A gate whose version has a release statement checks its
installed files and dependencies against it at every start; one without runs
in `dev` mode and says so.

When the root revokes a release (`gate root advise revoke-release VERSION`),
every gate running it says so in `gate status` and in an alert once a day, and
keeps working. `gate update` installs the next release as soon as the root
publishes one; until then it exits 20 and says why.

## Self-perception: the watching cell (`gate sense`)

Everything above looks at what you hand to the gate. The watching cell looks at
the Mac by itself and tells you what was new: a program that never ran here
before, an address it never talked to, something that starts at login, a
sign-in from a new place, a change of the gate's own files. It is for macOS
only, and works on a machine that has no enrolled gate. Its design is
[`docs/superpowers/specs/2026-12-18-tesseract-gate-sense-watch-design.md`](../docs/superpowers/specs/2026-12-18-tesseract-gate-sense-watch-design.md).

### What it watches

| what | how often | what it writes down |
|---|---|---|
| programs | every 2 seconds | each start and end, who signed the code, its hash and its path, what started it; for your own programs also the app behind them and, for an interpreter such as Python or a shell, the script it runs |
| connections | every 15 seconds | which of your programs or scripts reached which address and port outside this Mac, and who connected to them from outside |
| startup items | every minute | each item in `~/Library/LaunchAgents`, `/Library/LaunchAgents` and `/Library/LaunchDaemons`, and what it starts |
| the gate's own files | every 5 minutes | a change of its configuration, a key, a certificate or its installed code |
| sign-ins | every 10 minutes | who signed in, on which terminal, from where |
| itself | all the time | when nobody watched, changes of the clock, its own cost, and when it looked less often |

On a Mac with several hundred processes all of this costs about one percent of
one core, the programs that the cell starts included. It measures that every ten
minutes. When it was more than 2%, the cell looks at everything half as often,
or a quarter as often, until it has cost less than 1% for half an hour, and in
that time it misses more of the programs that live for a few seconds only.
`gate sense status` says so (`polling slowed ×2`), and the report of a day says
from when on.

### The record

The cell keeps all of it on this Mac, in `sense/` in the gate's home
(`~/.tesseract-gate/`), where only you can read it: in `sense.db` and, for the
newest rows, in `sense.db-wal` beside it.

- **Events go, what was seen stays.** Events and verdicts are deleted after
  about 30 days ("Time" below says when it can be more or less). What stays is
  the newest event of each startup item, the last change of how often the cell
  looks, and a list of every program, every script, every address that one of
  them reached, every startup item and every sign-in source that the cell has
  ever seen, with the time it was first and last seen: that is how the cell
  knows what is new. To forget all of it, run `gate sense uninstall` and delete
  the folder `~/.tesseract-gate/sense/`. Your own `rules.json` lies there too,
  if you have made one.
- **It grows with what your Mac does.** Every start and every end of a program
  is an event, and so is each new connection of one; an event takes about half a
  kilobyte. A quiet Mac makes tens of thousands of them a day. One on which
  builds and scripts start small programs all the time makes hundreds of
  thousands. So a week takes from about a hundred megabytes up to a gigabyte,
  and thirty days some four times that. `gate sense status` says how large the
  record is. The file does not shrink when events are deleted: their room is
  used again.
- **A backup takes a copy along.** Time Machine copies the record with the rest
  of your home folder, and its copy stays when the cell has long deleted the
  events. If you do not want that, leave the folder out in its settings.
- **A broken record** is moved aside, kept as `sense.db.broken-…` for about 30
  days, and a new one is begun. `status` and the reports speak of a reset then:
  from that moment everything is new again, and the three days of the baseline
  (see below) begin again too.
- **A cell that cannot use its record at all** ends. macOS starts it again every
  30 seconds, and each time it writes the reason into `agent.err` in the same
  folder. When that goes on and the disk is not full, delete the record as
  above.

### What it never does

- **It acts on nothing.** It stops no program and changes no file outside its
  own folder. The one exception is its own startup item, which `install` writes
  and `uninstall` removes. The only programs it starts are the system's own
  `lsof` and `last`, and `launchctl` for those two commands. When one of these
  does not answer in time the cell ends it; to anything else it sends no signal.
- **It sends nothing.** It opens no connection, raises no alert, and writes
  nothing into the gate's log or its reports.
- **It asks for nothing**: no password, no Full Disk Access.
- **It does not look where macOS would ask you first**, into the *guarded
  folders*: Desktop, Documents, Downloads, Pictures, Movies, Music and the
  Trash, everything in `~/Library` but `LaunchAgents`, other people's homes, and
  mounted volumes. It does not even ask for a file's size there.
- **It keeps no arguments and no contents.** What a program was started with can
  hold a password, so it is read, used to find the script, and forgotten. Of a
  script it keeps the path and, where it may read it, a hash: a fingerprint of
  its content.

### How a program is known

By what the kernel, the core of macOS, says about the code that is running,
never by its name or its place, which anyone can choose. A part of macOS and a
developer's signed app are known by their signer, and stay the same over an
update. Code that no developer signed, such as your own builds and most of
Homebrew, is known by its hash: each new build is new code. The name that such
code gives itself is written down beside the hash and never used to recognise
it. Code without a valid signature, or about which the kernel gives no answer,
is one unknown start each time.

### "Would alert" and "would act"

Each new thing is a fact with a number of points. The points of one program, one
script, one startup item or one sign-in source add up over 25 hours. At 70
points the report says that it *would alert*, at 100 that it *would act*. These
are words in a report: nothing alerts and nothing acts in this stage. In the
first three days everything is new, so they are shown as the baseline and not
counted.

| fact | what it means |
|---|---|
| `new_identity` | a signed program that never ran here before |
| `new_code` | code or a script, known by its hash or its path, that never ran here before |
| `user_writable_start` | such code ran from Downloads, a temporary folder, elsewhere in your home, a mounted volume, or a place that the cell cannot tell; `/Applications`, `~/Applications` and Homebrew's folders do not count, though you can write there too |
| `new_destination` | it connected to an address that it never used before |
| `startup_new`, `startup_changed` | a startup item appeared or changed |
| `startup_unreadable` | and the cell cannot tell for certain what that item starts |
| `started_by_startup` | launchd, the part of macOS that starts such items, started this code, and an item names it |
| `new_signin_source` | someone signed in from a place never seen before |
| `gate_file_changed` | one of the gate's own files changed |

### The commands

| command | what it does |
|---|---|
| `gate sense install` | start the cell now and at every login |
| `gate sense uninstall` | stop it and remove its startup item; the record stays |
| `gate sense status` | does it run, what did it see today, what can it not read, by which rules does it go, what does it cost |
| `gate sense report [--day YYYY-MM-DD] [--all]` | what was new on one day (today without `--day`), what would have alerted and why, and first of all when nobody watched; without `--all` a list stops at 20 and a long path or name is cut in the middle |
| `gate sense eval --rules FILE [--days N]` | replay the record under other rules (see below) |
| `gate sense run [--once]` | watch in this window instead, until Ctrl-C (a second one does not wait for the look under way); with `--once` take one look |

`status` and `report` exit 0 also when the cell does not run: read their first
lines. They exit 23 when the record cannot be read. `install` and `uninstall`
exit 0 when it is done, 20 when it is not, with one line that says why, what is
left and what to do, and 22 without a terminal. `run` exits 20 when another cell
runs or the gate's home lies in a guarded folder, and 23 when the record cannot
be used. On another system than macOS `run` and `install` exit 2.

### Tuning the rules

The rules are a first draft, and your own record is what they are tuned on. They
are one small file. These are the ones the cell comes with:

```json
{"v": 1, "alert_at": 70, "act_at": 100, "window": 90000,
 "weights": {"new_identity": 10, "new_code": 20, "user_writable_start": 30, "new_destination": 30,
             "startup_new": 40, "startup_changed": 40, "startup_unreadable": 30, "started_by_startup": 30,
             "new_signin_source": 70, "gate_file_changed": 70}}
```

1. After a week or so, save them as a file, change a weight, a level or the
   window (in seconds), and ask what these rules would have said:

   ```sh
   gate sense eval --rules my-rules.json
   ```

   It goes through the record again and lists, day by day, what would have
   alerted or acted, and for which facts. `--days N` takes the last N days only.
2. The first line says whether the **bar** is met: at most three subjects that
   would alert on any day, and at most one that would act in any seven days. The
   first three days are not counted, and a day on which the cell saw nothing at
   all, because it did not run or could read nothing, is not judged. The exit
   code says it too: **0** the bar is met; **1** it is not met, or cannot be
   judged yet, or there is no record; **2** the rule file cannot be used; **23**
   the record cannot be read.
3. When you are content, save the file as `rules.json` in the cell's folder
   (`~/.tesseract-gate/sense/`) and run `gate sense install` again: the cell
   reads it when it starts. `gate sense status` and the reports then say
   `your rules.json` and the beginning of its `id`, the one that `eval` gives
   for the file. When the cell cannot use the file, `status` says so, and the
   cell goes by `the rules that come with the gate`. A rule file names every
   fact, so an update that brings a new one needs it in your file too.

### What it cannot see

This stage is evidence, not a guard. Stated plainly:

**The cell itself**

- A program that runs as you can stop the cell, change or move its record, or
  start it again. A report shows when nobody watched for more than two minutes.
  It cannot show that a record was rewritten.
- If the installer made hard links (second names for one file) of the gate's
  files instead of copies, they show as unreadable, and a change inside them is
  not seen. A planted compiled file in `__pycache__` is never seen.
- An installed cell that finds `gate sense run` open in a window ends, and is
  not started again before the next login.

**Programs**

- One that starts and ends between two looks. `gate sense run --once` can also
  miss one that is just starting.
- What other users' programs, root's included, were started with: so not the
  scripts they run.
- A script that comes to its interpreter from another program and not from a
  file, as in `curl … | sh`.
- What a program was started with is its own word. One that changes it before
  the cell first looks can hide its script, or name another one, which then gets
  its connections.
- The cell knows the usual interpreters (the shells, Python, Node, Perl, Ruby
  and some more) by their signature, and others of the same kind by their name.
  A renamed one, or one of another kind, hides its scripts.
- A change inside a script is seen only where the cell may read it: in your home
  outside the guarded folders, in `/tmp` and your own temporary folder, in
  `/Users/Shared` and in Homebrew's folders; and only when it has a usual ending
  (`.py`, `.sh`, …), is one file with one name, and is not larger than 1 MiB.
  Any other script is known by its path alone, and one whose path cannot be told
  for certain only as `a script that could not be checked`.

**Startup items**

- Only those three folders are watched: not login items, not the agents that an
  app registers from inside its own bundle, not cron, not shell profiles.
- Sometimes the cell cannot tell for certain what an item starts:
  - its file is written in a way that the cell does not read: a setting switched
    off inside a comment, a comment inside a value, a comment with `&` or `--`
    in it, Windows line ends, and other unusual forms (plain comments between
    the settings are fine). Or the file cannot be read at all;
  - it starts an interpreter with code that the cell cannot name: a command from
    inside the item's own file (`sh -c …`), a module (`python3 -m …`), or a
    script without its full path, which the cell then does not find;
  - its program or script lies in a guarded folder or behind a link into one, or
    its path cannot be followed for another reason, such as a folder that you
    may not open. `~/Library` matters most here: many apps keep their updaters
    in it.

  Such an item alerts when it is new or changed. When it is both within 25
  hours, as with an installer that writes its file twice, it would act. In the
  third case it can still be joined with what it starts, which then gets the
  points of `started_by_startup`: with a program that it names by its own path
  and not by a link's, and with a script in a guarded folder (`.sh`, `.py`, …)
  either way.
- When nothing stands at the full path that an item gives for its program or
  script, that is as a rule one event and no alert of its own. So a script that
  deletes itself as it starts, and is put back for the next login, stays quiet.
  When the file comes later, that is a change of the item, and within 25 hours
  it alerts.
- An item that starts its program through a launcher such as `/usr/bin/env` is
  joined with the launcher alone. One that names its program without the full
  path is joined with nothing, unless that is an interpreter and its script has
  the full path. Neither alerts for that.
- Two more stay quiet. An item can name its script as standard input
  (`StandardInPath`) and let the shell read `/dev/stdin`: the report then shows
  `/dev/fd/0` as the script. And a program that renames its own file as it
  starts, or that has a second name (a hard link), can run under another name
  than the item's: then the two are not joined.
- An item whose file cannot be read at all, because it is a link to another
  place, larger than 1 MiB or not yours to read, is seen when it comes and goes,
  not when its content is exchanged. Nor does an item tell when something else
  comes to stand behind a path that the cell does not follow.
- The cell lists its own startup item like any other. Since that one starts a
  Python module, it alerts once, when you install the cell.

**Connections**

- Connections inside this Mac (`127.0.0.1`, `::1`) are not written down, nor is
  a program that only listens, until somebody connects to it from outside. So of
  a program that goes out through a proxy on this Mac, as with some VPN and
  filter apps, no address is shown at all: the addresses are the proxy's.
- One that is shorter than the 15 seconds between two looks, and UDP that a
  program sends without fixing the other end first.
- Those of other users' programs, root's included, and what the system's own
  network services carry in ways that its list of connections does not show.
- Which side began is worked out from that list. A program can arrange its
  connection so that it looks like a visitor's, which counts as nothing new.
- Of one running program at most 50 new connections are named at a look. The
  others are counted, the report says how many, and those that last are named
  later. One that looks like a visitor's and is opened anew before every look
  may never be named. And when a program opens so many that the list takes more
  than five seconds, no connection of that look is named; the report shows a
  failure then.
- A connection belongs to whoever holds it: what a script fetches with `curl` is
  `curl`'s. A script has its own connections only when the cell knows which
  script it is; all others share those of their interpreter.

**Sign-ins**

- Only what the system's own list holds (`last`), and of that the last 200 lines
  at each look. Commands and copies over ssh that open no terminal, and screen
  sharing, are not in it.
- The first look finds everything the system still remembers, so the report of
  the first day shows older sign-ins too, each with its own time.
- That list gives 22 characters of the place. A longer one, as most IPv6
  addresses are, is cut there: two addresses of one network can look like one
  place, and a sign-in from the second is then nothing new.
- A sign-in whose place cannot be read as text is shown as from
  `(unreadable 1a2b3c4d)`. The eight signs stand for that one place.

**Time**

- A day is a UTC day. The report of a day whose events are deleted says so.
- Events are kept for about 30 days. After the clock was wrong, on a Mac that is
  never on for more than a few minutes, and on a virtual one that is suspended
  for days, some stay for weeks or months more, so that none goes too early. The
  days by which the clock was set ahead do not count toward the 30, and `status`
  says so.
- The cell trusts the Mac's clock. While it runs, it notices a clock that is set
  back, or ahead by more than a day; ahead by less looks like time that nobody
  watched. A clock that is already wrong when the cell starts is believed after
  ten minutes. Then events can go before their 30 days, and all of them do when
  it is a month ahead.
- When the clock stands in 2001 for more than ten minutes, as with an empty
  battery, `status` says from then on that the record began there.
- After the clock was set by days, `gate sense eval` can say something a little
  different from what the cell said at the time.

**Paths**

- A volume that is mounted elsewhere than in `/Volumes`, and a hard link to a
  file in a guarded folder, look like ordinary places: the cell may read there.
  When a program claims to run a script on such a volume, the cell waits until
  the volume answers, however slow it is.
- That no folder can be swapped for a link while the cell looks is certain on
  macOS only; one more reason why it runs nowhere else.

### Installing and removing it

Install the gate from a wheel, as above, then the cell:

```sh
uv tool install tesseract_gate-0.1.0-py3-none-any.whl
gate sense install
```

- Do it in Terminal on the Mac itself, with no `gate sense run` open. Both
  commands work only for you yourself, **never with `sudo`**, and only with your
  account's own home folder in `HOME`: launchd reads your startup items nowhere
  else. They refuse anything else and say why.
- The gate, its Python and its home must lie outside the guarded folders, or the
  cell would have to read there just to start. A checkout in Desktop or
  Documents is refused, and so is an installation somewhere in `~/Library`.
- `install` writes one startup item,
  `~/Library/LaunchAgents/local.tesseract-gate.sense.plist`, stops a cell that
  is running, waits until it is gone, and loads the new one. It says
  `installed: …`, or what went wrong and what is left. macOS may tell you about
  a new background item; switched off in System Settings, the cell does not
  run.
- When it says that the package's files are hard links, the cell cannot watch
  its own code. Install the gate again with
  `uv tool install --reinstall --link-mode copy` and the wheel.
- A gate home of your own (`GATE_HOME`) goes into the startup item. Give the
  other commands the same one.
- After `gate update` run `gate sense install` again. Until then the old code
  goes on running. The report shows the update as a change of the gate file
  `package`.
- **To stop the cell, use `gate sense uninstall`.** A plain `kill` ends it too,
  and so can a `killall Python` that was meant for something else, but only
  until the next login: macOS starts it again at once only after an error.
  `status` says `not running` then.
- `uninstall` removes the startup item, stops the cell, and says `removed: …`
  only when launchd has answered that it is gone. The record stays in
  `~/.tesseract-gate/sense/`; delete that folder by hand. Run it before you
  remove the gate itself, because afterwards the command is gone and the item is
  not.

### After the first install

A few things only a real Mac can show. Go through them once:

1. `gate sense install; echo $?` says `installed: …` and 0 within seconds.
2. The cell is loaded: `state = running`, a `pid`, `last exit code = (never
   exited)`, and an `exit timeout` below 30, for that is how many seconds
   `install` waits for a cell to end.

   ```sh
   launchctl print gui/$(id -u)/local.tesseract-gate.sense | grep -E 'state =|pid =|exit'
   ```

3. After a quarter of an hour `gate sense status` says, among other lines:

   ```text
   observer: running, last tick noted 12 s ago (2027-03-01 08:15 UTC)
   rules: the rules that come with the gate, id e6f00258ab4a00f2
   processes at the last look: 640 (the system lists 643 now)
   cost: 1.1% of one core, measured at 08:10 UTC
   ```

   The two numbers of processes are close to each other, the cost is under 2%
   and does not say `polling slowed` (see above), and there is no line
   `organs whose newest event of the last hour is a failure: …`. The file
   `~/.tesseract-gate/sense/agent.err` is empty. macOS has not asked you whether
   something may read a folder of yours.
4. `gate sense install` once more, while the cell runs: 0 again after a few
   seconds. The command of step 2 now shows another `pid`, and
   `pgrep -fl 'tesseract_gate.cli sense run'` exactly one process. Should the
   state be `not running`, run `gate sense uninstall` and `gate sense install`.
5. `gate sense uninstall; echo $?` says `removed: …` and 0. The command of step
   2 finds nothing any more, and a second `uninstall` says `nothing was
   installed`.
6. `gate sense install`, then log out and in: steps 2 and 3 hold again.
7. After the first night `gate sense status` shows the hours of sleep as time
   that nobody watched (`gaps: …`): one line, `with 11 short looks between` when
   the Mac woke for a moment as often. No line begins with `the clock`. Look
   again when the Mac has slept for more than a day. Only then could the cell
   take sleep for a clock that was set, and this line would be wrong:
   `the clock was set 2 days 12 h ahead: …`.

## Development

```sh
cd gate
uv venv
uv pip install -e '.[test]'
.venv/bin/python -m pytest
```

The tests build a real wheel (hatchling is a test dependency), use fake `gh`,
`uv` and `pipx` scripts, and light Argon2 parameters through a test-only
hook. `tests/test_e2e_fleet.py` runs the whole fleet through the command line:
two machines, one root and one feed. `tests/test_sense_rules_hold.py` checks the
watching cell's rules over its source and in a whole cell among stand-ins. It
also runs `tests/planted_defects.py`, which breaks one rule after another in a
copy of the code, some seventy in all, and wants a test to fail each time; when
the code moves on, that list has to follow. CI
(`.github/workflows/gate.yml`) runs the suite on Ubuntu with Python 3.11 and
3.14 and on macOS with 3.14, whenever `gate/` changes.
