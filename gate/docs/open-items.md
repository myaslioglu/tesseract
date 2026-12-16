# tesseract-gate: open items after the core

The whole-branch review of the core (parts A to C, PR #28 to #30) found one
critical and eight important issues. All nine were fixed before part C was
merged, each with a test that failed first. These ten minor findings were
deferred. Each says what happens, how to see it, and the fix the review
suggested.

1. **A bundle with a listed file missing** is treated as a false signature.
   The deny is right, but the gate also raises a false-signature alert and
   publishes an automatic block of the run file's own digest, though nothing
   about that file is false. Elsewhere the block gives way to the intact
   bundle's signature: a false alarm and 30 days of noise. Fix: classify a
   genuine bundle signature with a missing file as incomplete (deny, no E1).
   Separately, `gate sign --bundle` also lists `__pycache__/*.pyc`, which
   change by themselves; skip them.
2. **`gate in` on a symlink** quarantines the link, not the file, and the
   `chmod` follows the link and sets the real file to 0400. Fix: refuse
   symlinks in `check_in`, as the watcher already does, or copy the bytes
   with `lstat`/`O_NOFOLLOW`.
3. **The pre-push hook stops with a traceback** when the remote's tip is not
   in the local repository (a forced push without a fetch). It fails closed,
   but with a traceback instead of a message. Fix: fall back to
   `rev-list LOCAL --not --remotes=REMOTE`. Also, an added line whose content
   starts with `++ ` is read as a file header and not scanned.
4. **`Gate.open` can raise** on an unreadable `config.toml`, and errors
   outside `main`'s list exit 1 with a traceback. Nothing is allowed on these
   paths. Fix: report `config_error` instead, and give `main` a last
   `except Exception` that prints one line and exits 20.
5. **A gate on a revoked release** reports itself as `dev`, healthy, and the
   other gates report `dev_mode`, not `revoked_release`. Fix: keep revoked
   statements visible to `running_mode`, and report a distinct mode or a
   health problem.
6. **Feed objects are written in place**, so a crash during the write can
   leave a half-written advisory under its final name. Every gate's chain for
   that issuer then stops there, and the issuing machine's next advisory keeps
   colliding with it. Fix: write to a temporary name and rename. Also check a
   feed file's size before reading it, as retirement lists already do.
7. **A tip that trails the log** after a crash between appending an entry and
   replacing `tip.json` leaves the gate unhealthy (`log_tip_mismatch`) for
   good; only editing the files by hand repairs it. Fix: document the repair,
   or add an owner-confirmed `gate log repair` that logs what it did.
8. **Alert bookkeeping.** Queue file names keep 16 characters of the key, so
   two keys that share a prefix merge into one alert. A git failure during a
   pull is alerted as a `rollback`. There is no cap on distinct alerts: a
   thousand junk files in the inbox become a thousand issues. Fix: hash the
   whole key for the file name, add a `feed_error` kind, and cap alerts per
   pass or per day.
9. **Quarantine bookkeeping.** The payload is filed under the decision's
   digest without hashing what was moved, so a file changed between the check
   and the move is held under the wrong digest. Holding the same bytes twice
   overwrites `meta.json` and loses the first original path. Fix: hash after
   the move, and keep one record per arrival.
10. **The README has no sample launchd or systemd unit** for
    `gate in --watch`, which the spec says are documented (never installed).
