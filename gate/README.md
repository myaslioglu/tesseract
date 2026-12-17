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
  publish narrower ones by hand, and only the root can loosen anything.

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

The gate installs no service. To keep `gate in --watch` running, write a unit
yourself; find the path of `gate` with `command -v gate`. On macOS, save this as
`~/Library/LaunchAgents/local.tesseract-gate.watch.plist`:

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
two machines, one root and one feed. CI
(`.github/workflows/gate.yml`) runs the suite on Ubuntu with Python 3.11 and
3.14 and on macOS with 3.14, whenever `gate/` changes.
