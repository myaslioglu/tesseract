"""The gate command line (spec §8). Argument parsing and prompts only; the work happens in the modules.

Exit codes: 0 allowed or done; 20 denied; 21 quarantined; 22 the owner is needed but there is no terminal;
23 the gate is unhealthy; 2 usage.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import time

from . import __version__, alerts, clock, enroll, prompts, selfcheck
from .crypto import KeyFileError, passphrase_ok
from .errors import OwnerNeeded, Unhealthy, UsageError
from .feedfiles import FeedPathError
from .home import ConfigError, Home
from .keys import ROOT_KEY, ROOT_PUB, kid_in_file, read_wrapped, same_volume, write_new
from .log import Log, LogError
from .policy import DEFAULT_POLICY, policy_to_dict
from .schema import ParseError, canonical, parse_strict

EXIT_OK, EXIT_DENIED, EXIT_QUARANTINED, EXIT_OWNER_NEEDED, EXIT_UNHEALTHY, EXIT_USAGE = 0, 20, 21, 22, 23, 2


def need_terminal() -> None:
    if not prompts.interactive():
        raise OwnerNeeded("this needs the owner at a terminal")


def new_passphrase(prompt: str) -> str:
    first = prompts.ask_secret(prompt)
    if not passphrase_ok(first):
        raise UsageError("a passphrase needs at least 20 characters or 6 words")
    if prompts.ask_secret("Type it again: ") != first:
        raise UsageError("the two entries differ")
    return first


def confirm_fingerprint(label: str, full: str) -> None:
    print(f"{label} fingerprint: {enroll.grouped(full)}")
    typed = prompts.ask(f"Type the first 16 characters of the {label.lower()} fingerprint to confirm: ")
    if not enroll.fingerprint_ok(typed, full):
        raise UsageError("the fingerprint does not match; nothing was written")


def _check_device(path: Path, home: Home, force: bool) -> None:
    if not force and same_volume(path, home.root):
        raise UsageError(f"{path} is on the same volume as the gate's home; use a separate device (or --force)")


# --- init and enroll --------------------------------------------------------------------------------------------


def cmd_init(args, home: Home) -> int:
    root_dir = Path(args.root_dir).expanduser()
    _check_device(root_dir, home, args.force)
    if home.pin_file.exists():
        raise UsageError("this gate already has a root pinned")
    need_terminal()
    passphrase = new_passphrase("New root passphrase: ")
    kid = enroll.init_root(home, root_dir, force=True, passphrase=passphrase)
    print(f"Root fingerprint: {enroll.grouped(kid)}")
    print("Write it down.")
    return EXIT_OK


def _read_certs(path: Path) -> list:
    try:
        certs = parse_strict(Path(path).read_bytes())
    except (OSError, ParseError) as exc:
        raise UsageError(f"cannot read {path}: {exc}") from None
    if not isinstance(certs, list):
        raise UsageError(f"{path} is not a certificate file")
    return certs


def cmd_enroll(args, home: Home) -> int:
    if args.reroot:
        from . import rootcmds
        from .keys import read_pin
        if not args.root_pub:
            raise UsageError("re-rooting needs --root-pub FILE with the new root's public key")
        need_terminal()
        pub = read_pin(Path(args.root_pub).expanduser())[0]
        print(f"New root fingerprint: {enroll.grouped(pub.kid)}")
        typed = prompts.ask("Type the first 16 characters of the new root's fingerprint to confirm: ")
        rootcmds.reroot(home, Path(args.root_pub).expanduser(), typed, now=clock.now(),
                        request_out=Path(args.request_out) if args.request_out else None)
        print("Re-rooted. Have the new root certify this machine, then: gate enroll --install CERTS")
        return EXIT_OK
    if args.install:
        enroll.install_certs(home, _read_certs(Path(args.install)), clock.now())
        print("Certificates installed.")
        return EXIT_OK
    config, _ = home.load_config()
    label = args.machine or config.machine
    if not label:
        raise UsageError("name this machine with --machine LABEL (or machine = ... in config.toml)")
    for name in ("sign.key", "service.key"):
        if (home.keys / name).exists():
            raise UsageError(f"keys/{name} already exists: this machine is enrolled; enroll again only in a "
                             "fresh home")
    root_dir = Path(args.root_dir).expanduser() if args.root_dir else None
    if root_dir is not None:
        _check_device(root_dir, home, args.force)
    need_terminal()
    if not home.pin_file.exists():
        pub_file = (root_dir / ROOT_PUB) if root_dir is not None else (Path(args.root_pub) if args.root_pub else None)
        if pub_file is None:
            raise UsageError("no root is pinned here: give --root-dir or --root-pub")
        pub = enroll.pin_from_file(home, pub_file)
        confirm_fingerprint("Root", pub.kid)
        enroll.write_pin(home, pub)
    sign_passphrase = new_passphrase("New sign key passphrase: ")
    request, request_fp = enroll.make_request(home, label, sign_passphrase)
    if root_dir is None:
        if not args.request_out:
            raise UsageError("without --root-dir, give --request-out FILE and certify it where the root is")
        write_new(Path(args.request_out), canonical(request), mode=0o644)
        print(f"Request fingerprint: {enroll.grouped(request_fp)}")
        print(f"Certify it with: gate root certify {args.request_out} --root-dir DIR --out CERTS")
        return EXIT_OK
    root = read_wrapped(root_dir / ROOT_KEY, "root", prompts.ask_secret("Root passphrase: "))
    from .keys import read_pin
    if root.public.kid != read_pin(home.pin_file)[0].kid:
        raise UsageError("that root device does not hold the pinned root")
    certs = enroll.certify_request(root, request, clock.now(), DEFAULT_POLICY.cert_days)
    enroll.install_certs(home, certs, clock.now())
    enroll.log_root_signed(home, "certs", enroll.cert_ids(certs))
    print(f"Enrolled {label}.")
    return EXIT_OK


# --- gate root ... ----------------------------------------------------------------------------------------------


def cmd_root_certify(args, home: Home) -> int:
    if args.renew is not None or args.all:
        return cmd_root_renew(args, home)
    if not args.request or not args.out:
        raise UsageError("root certify needs REQUEST and --out CERTS (or --renew KID... / --all)")
    try:
        request = parse_strict(Path(args.request).read_bytes())
    except (OSError, ParseError) as exc:
        raise UsageError(f"cannot read {args.request}: {exc}") from None
    _open(home, allow=("not_enrolled",))
    need_terminal()
    confirm_fingerprint("Request", enroll.request_fingerprint(request))
    root_dir = Path(args.root_dir).expanduser()
    root = read_wrapped(root_dir / ROOT_KEY, "root", prompts.ask_secret("Root passphrase: "))
    certs = enroll.certify_request(root, request, clock.now(), DEFAULT_POLICY.cert_days)
    write_new(Path(args.out), canonical(certs), mode=0o644)
    enroll.log_root_signed(home, "certs", enroll.cert_ids(certs))
    print(f"Wrote {len(certs)} certificates to {args.out}.")
    return EXIT_OK


def cmd_root_backup(args, home: Home) -> int:
    src, dst = Path(args.root_dir).expanduser(), Path(args.to).expanduser()
    if src.resolve() == dst.resolve():
        raise UsageError("the backup must go to a different device")
    _check_device(dst, home, args.force)
    _open(home, allow=("not_enrolled",))
    need_terminal()
    src_pass = prompts.ask_secret("Root passphrase: ")
    dst_pass = new_passphrase("Passphrase for the backup copy (may be the same): ")
    kid = enroll.backup_root(src, dst, src_pass, dst_pass, force=args.force)
    enroll.log_root_signed(home, "backup", [])
    print(f"Backup written. Root fingerprint: {enroll.grouped(kid)}")
    return EXIT_OK


def cmd_root_check(args, home: Home) -> int:
    _open(home, allow=("not_enrolled",))
    need_terminal()
    kid = enroll.check_root(Path(args.root_dir).expanduser(), prompts.ask_secret("Root passphrase: "))
    enroll.log_root_signed(home, "check", [])
    print(f"Root fingerprint: {enroll.grouped(kid)}")
    return EXIT_OK


# --- status and the log -----------------------------------------------------------------------------------------


def _date(ts: int) -> str:
    return time.strftime("%Y-%m-%d", time.gmtime(ts))


def cmd_status(args, home: Home) -> int:
    from .gate import Gate
    g = Gate.open(home, clock.now())
    s = g.state
    lines = ["health: healthy" if s.healthy else f"health: UNHEALTHY ({', '.join(s.health)})",
             f"mode: {g.mode}" + (" (this release is revoked by the root: run gate update)"
                                  if g.extra.get("release_revoked") else ""),
             f"machine: {g.machine or 'not enrolled'}"]
    for role, kid in (("sign", g.sign_kid), ("service", g.service_kid)):
        if kid:
            cert = s.trust.key(kid)
            until = _date(cert.not_after) if cert else "-"
            lines.append(f"key {role} {kid[:16]}: {s.trust.standing(kid, g.now)}, certified until {until}")
    lines.append("policy: " + ", ".join(f"{k}={v}" for k, v in policy_to_dict(s.effective.policy).items()))
    if g.extra.get("feed_present"):
        age = g.extra.get("feed_age_days")
        lines.append(f"feed: {age} days old" if age is not None else "feed: no signed time yet")
        if s.feed_stale:
            lines.append(f"warning: the feed is stale (max {s.effective.policy.max_feed_age_days} days; "
                         f"stale_feed={s.effective.policy.stale_feed})")
    else:
        lines.append("feed: none")
    ignored = {adv_id for adv_id, _ in s.effective.ignored}
    for issuer, chain in sorted(g.extra.get("chains", {}).items()):
        active = [a for a in chain.advisories if a.id not in ignored and (a.expires_at is None or a.expires_at >= g.now)]
        if active:
            cert = s.trust.key(issuer)
            who = "root" if issuer in s.trust.roots else (f"{cert.machine}/{cert.role}" if cert else "unknown")
            lines.append(f"advisories {issuer[:16]} ({who}): {len(active)} active")
    if g.service_kid:
        from .advise import _automatic_today
        lines.append(f"automatic blocks today: {_automatic_today(g)}")
    lines.append(f"alerts queued: {len(alerts.pending(home))}")
    lines.append(f"quarantined files: {len(list(home.quarantine.glob('*/*/payload')))}")
    from .quarantine import list_incoming
    waiting = len(list_incoming(home))
    if waiting:
        lines.append(f"files waiting in quarantine/.incoming, not filed: {waiting} (see gate quarantine list)")
    lines.extend(f"warning: {w}" for w in g.extra.get("warnings", []))
    print("\n".join(lines))
    return EXIT_OK if s.healthy else EXIT_UNHEALTHY


def cmd_log_verify(args, home: Home) -> int:
    service = home.keys / "service.key"
    if not service.exists():
        raise UsageError("this machine is not enrolled: there is no log")
    from .feedfiles import read_objects
    from .log import entry_hash
    log = Log(home.log_dir, kid_in_file(service))
    ok, bad = log.verify()
    if not ok:
        print(f"log: broken at entry {bad}")
        return EXIT_DENIED
    hashes = {e["seq"]: entry_hash(e) for e in log.entries()}
    published = read_objects(home.feed).manifests.get(kid_in_file(service), []) if home.feed.is_dir() else []
    for m in published:
        tip = m.get("log_tip") if isinstance(m, dict) else None
        if tip and hashes.get(tip.get("seq")) != tip.get("hash"):
            print(f"log: does not match the manifest published at {m.get('issued_at')} (entry {tip.get('seq')})")
            return EXIT_DENIED
    print(f"log: intact; {len(published)} published manifest(s) agree")
    return EXIT_OK


def cmd_log_repair(args, home: Home) -> int:
    """After a crash between writing an entry and saving the tip, accept that entry as the tip (open item M7)."""
    service = home.keys / "service.key"
    if not service.exists():
        raise UsageError("this machine is not enrolled: there is no log")
    log = Log(home.log_dir, kid_in_file(service))
    gap = log.crash_gap()
    if gap is None:
        prompts.say("gate: the log is not in the state a crash leaves (one whole entry past the remembered tip), "
                    "so it may have been cut or rewritten; see gate log verify. A machine whose log cannot be "
                    "trusted is revoked, not repaired.")
        return EXIT_DENIED
    need_terminal()
    tip_seq, last_seq = gap
    last = list(log.entries())[-1]
    print(f"Entry {last_seq} was written and the tip still names entry {tip_seq}, as a crash between the two "
          f"leaves it. The chain up to entry {last_seq} is whole.")
    print(f"Entry {last_seq}: {prompts.visible(last['event'])} at {_date(last['ts'])} "
          f"{time.strftime('%H:%M:%S', time.gmtime(last['ts']))} UTC, by {prompts.visible(last['actor'])}"
          + (f", subject {prompts.visible(last['subject'])}" if last["subject"] else "")
          + (f", verdict {last['verdict']}" if last["verdict"] else ""))
    if prompts.ask(f"Type 'repair' to accept entry {last_seq} as the tip: ").strip() != "repair":
        print("nothing was changed")
        return EXIT_DENIED
    log.repair_tip()
    log.append(clock.now(), "log_repaired", actor="owner", detail={"from": tip_seq, "to": last_seq})
    print(f"repaired: the tip names entry {last_seq}, and the repair is logged")
    return EXIT_OK


# --- sign and run -----------------------------------------------------------------------------------------------


def _checks(home: Home):
    """The gate for a command whose checks decide on their own, and log, that an unhealthy gate denies."""
    from .gate import Gate
    return Gate.open(home, clock.now())


def _open(home: Home, allow: tuple[str, ...] = ()):
    """The gate for a command that acts. An unhealthy gate refuses to act, with exit 23 and an alert (spec §11):
    only status, log verify and attest work then. `allow` names problems this command may run with."""
    gate = _checks(home)
    problems = [p for p in gate.state.health if p not in allow]
    if problems:
        gate.alert("unhealthy", gate.machine or "unknown", machine=gate.machine, problems=",".join(gate.state.health))
        raise Unhealthy(f"the gate is unhealthy ({', '.join(gate.state.health)}); it will not act until gate "
                        "status shows it healthy (status, log verify, log repair and attest still work)")
    return gate


def cmd_sign(args, home: Home) -> int:
    from .adapters import files
    gate = _open(home)
    if args.bundle:
        if args.files:
            raise UsageError("give either --bundle DIR or files, not both")
        return files.sign_bundle(gate, Path(args.bundle))
    if not args.files:
        raise UsageError("name the files to sign")
    return files.sign_paths(gate, [Path(f) for f in args.files], inspect=args.inspect)


def cmd_run(args, home: Home) -> int:
    from .adapters import files
    return files.run_path(_checks(home), Path(args.file), list(args.args),
                          interpreter=[args.with_program] if args.with_program else None)


# --- incoming documents and quarantine -------------------------------------------------------------------------


def cmd_in(args, home: Home) -> int:
    from .adapters import files
    if args.watch:
        if args.files:
            raise UsageError("give either --watch or files, not both")
        config, _ = home.load_config()
        inbox = Path(args.inbox).expanduser() if args.inbox else config.inbox
        _open(home)
        prompts.say(f"watching {inbox} (Ctrl-C to stop)")
        try:
            return files.watch_inbox(lambda: _checks(home), inbox, inbox / "accepted",
                                     after_pass=lambda: _after_command(home))
        except KeyboardInterrupt:
            return EXIT_OK
    if not args.files:
        raise UsageError("name the files to check, or use --watch")
    return files.check_in(_checks(home), [Path(f) for f in args.files], as_json=args.json)


def _held(home: Home, digest: str):
    from . import quarantine
    held = quarantine.find(home, digest)
    if held is None:
        raise UsageError(f"no single quarantined file starts with {digest!r} (give at least 8 hex characters)")
    return held


def cmd_quarantine(args, home: Home) -> int:
    from . import quarantine
    if args.action == "list":
        for h in quarantine.list_held(home):
            print(f"{h.sha256[:16]}  {h.year}  {prompts.visible(h.meta.get('original_name'))}  "
                  f"{', '.join(h.meta.get('reasons', []))}")
        for waiting in quarantine.list_incoming(home):                    # taken, never filed: moved out by hand
            print(f"incoming (not filed)  {prompts.visible(waiting.name)}  {waiting.size} bytes  "
                  f"{prompts.visible(waiting.path)}")
        return EXIT_OK
    if not args.digest:
        raise UsageError(f"quarantine {args.action} needs a digest")
    held = _held(home, args.digest)
    if args.action == "show":
        for name in ("sha256", "size", "original_name", "original_path", "received_at", "boundary", "reasons",
                     "rule_ids", "advisory_ids", "log_seq"):
            print(f"{name}: {prompts.visible(held.meta.get(name))}")
        print(f"later arrivals: {len(list((held.folder / 'arrivals').glob('*.json')))}")
        return EXIT_OK
    gate = _open(home)
    if args.action == "release":
        return quarantine.release(gate, held, to=Path(args.to).expanduser() if args.to else None)
    return quarantine.purge(gate, held)


# --- outgoing files and the git hook ---------------------------------------------------------------------------


def cmd_out(args, home: Home) -> int:
    from .adapters import files
    if args.override:
        if args.files:
            raise UsageError("give either --override ID or files, not both")
        from .overrides import add_override
        return add_override(_open(home), args.override)
    if not args.files:
        raise UsageError("name the files to send")
    return files.send_out(_checks(home), [Path(f) for f in args.files],
                          to=Path(args.to).expanduser() if args.to else None, as_json=args.json)


def cmd_hook(args, home: Home) -> int:
    import sys
    from .adapters import git_hook
    if args.hook_command == "install":
        return git_hook.install_hook(Path(args.repo or ".").absolute())
    return git_hook.pre_push(_checks(home), args.remote, args.url, sys.stdin.read().splitlines(), Path.cwd())


# --- the feed ---------------------------------------------------------------------------------------------------


def _write_report(home: Home) -> None:
    """Today's report into the feed, at reports/<machine>/<YYYY-MM-DD>.md (spec §7.4), written to a temporary
    file and renamed over the day's earlier report, so the report there is always whole. A folder on the way that
    is a symbolic link is refused (FeedPathError), so the report never lands outside the feed."""
    from .feedfiles import make_folders, write_whole
    from .gate import Gate
    from .report import daily_report
    g = Gate.open(home, clock.now())
    day = _date(g.now)
    folder = home.feed / "reports" / (g.machine or "machine")
    make_folders(home.feed, folder, 0o700)
    write_whole(home.feed, folder / f"{day}.md", daily_report(g, day).encode("utf-8"), replace=True)


def cmd_feed(args, home: Home) -> int:
    from .feed import Feed
    _open(home)
    config, _ = home.load_config()
    feed = Feed(home, config.feed_remote)
    if args.feed_command == "pull":
        result = feed.pull()
    else:
        if getattr(args, "report", False):
            from .feed import FeedError
            try:
                feed.ensure_repo()
            except FeedError as exc:
                prompts.say(f"feed push refused: git:{exc}")
                return EXIT_DENIED
            _write_report(home)
        result = feed.push(f"tesseract-gate: {config.machine or 'machine'} publishes")
    if result.ok:
        print(f"feed {args.feed_command}: done")
        return EXIT_OK
    for problem in result.problems:
        prompts.say(f"feed {args.feed_command} refused: {problem}")
    return EXIT_DENIED


# --- machine advisories by hand ---------------------------------------------------------------------------------


def _advise_args(what: str, value: str) -> tuple[str, dict]:
    from .schema import is_hex64, sha256_hex
    if what == "block":
        path = Path(value).expanduser()
        if path.is_file():
            sha = sha256_hex(path.read_bytes())
        elif is_hex64(value.lower()):
            sha = value.lower()
        else:
            raise UsageError("block takes a file or a 64-character digest")
        return "block_hash", {"sha256": sha, "evidence": "manual", "claimed": None}
    if what == "name":
        return "quarantine_name", {"name": value}
    if what == "literal":
        return "quarantine_literal", {"hex": value.lower()}
    return "raise_min_suite", {"suite": value}


def cmd_advise(args, home: Home) -> int:
    from . import advise
    gate = _open(home)
    if args.renew:
        need_terminal()
        adv_id = advise.renew(gate, args.renew)
        print(f"renewed as {adv_id[:16]}")
        return EXIT_OK
    if args.what == "revoke-self":
        need_terminal()
        ids = advise.revoke_self(gate)
        print("revoked: " + ", ".join(i[:16] for i in ids))
        return EXIT_OK
    if args.what is None or args.value is None:
        raise UsageError("advise needs what to bind (block, name, literal, min-suite) and its value")
    action, adv_args = _advise_args(args.what, args.value)
    problem = advise.manual_problem(gate, action, adv_args)
    if problem:
        raise UsageError(f"a machine may not sign this ({problem})")
    need_terminal()
    days = gate.state.effective.policy.machine_advisory_days
    print(f"This binds on every gate for {days} days: {action} {adv_args}")
    reason = prompts.ask("Reason (kept in this machine's log only): ").strip()
    if not reason:
        raise UsageError("an advisory by hand needs a reason")
    try:
        adv_id = advise.issue_manual(gate, action, adv_args, reason)
    except ValueError as exc:
        raise UsageError(f"a machine may not sign this ({exc})") from None
    print(f"issued {adv_id[:16]}")
    return EXIT_OK


# --- root statements ---------------------------------------------------------------------------------------------


def _pull_first(home: Home) -> None:
    _open(home)                                          # an unhealthy gate does not pull, nor use the root
    config, _ = home.load_config()
    if config.feed_remote:
        from .feed import Feed
        result = Feed(home, config.feed_remote).pull()
        if not result.ok:
            raise UsageError("pull refused, nothing signed: " + ", ".join(result.problems))


def _root_args(args, gate) -> tuple[str, dict]:
    from . import rootcmds
    from .schema import validate_args
    value = args.value
    needs_value = {"block", "name", "glob", "literal", "min-suite", "revoke-key", "set-policy", "revoke-release"}
    if args.action in needs_value and not value:
        raise UsageError(f"root advise {args.action} needs a value")
    if args.action == "block":
        action, adv = "block_hash", {"sha256": value.lower(), "evidence": "manual", "claimed": None}
    elif args.action in ("name", "glob"):
        action, adv = "quarantine_name", {args.action: value}
    elif args.action == "literal":
        action, adv = "quarantine_literal", {"hex": value.lower()}
    elif args.action == "min-suite":
        action, adv = "raise_min_suite", {"suite": value}
    elif args.action == "revoke-key":
        proposed = rootcmds.propose_through_seq(gate, value)
        print(f"chain of {value[:16]}: {proposed} advisories")
        print(f"proposed through_seq: {proposed}")
        if args.through_seq is not None:
            through = args.through_seq
        else:
            typed = prompts.ask(f"through_seq [{proposed}] (lower it to cut off what a thief published): ").strip()
            try:
                through = proposed if typed == "" else int(typed)
            except ValueError:
                raise UsageError("through_seq is a number") from None
        if not 0 <= through <= proposed:
            raise UsageError(f"through_seq must be between 0 and {proposed}")
        action, adv = "revoke_key", {"kid": value, "through_seq": through}
    elif args.action == "cancel":
        if args.ids:
            action, adv = "cancel", {"ids": list(args.ids)}
        elif args.issuer and args.through_seq is not None:
            action, adv = "cancel", {"issuer": args.issuer, "through_seq": args.through_seq}
        else:
            raise UsageError("cancel needs --ids ID... or --issuer KID --through-seq N")
    elif args.action == "set-policy":
        try:
            policy = parse_strict(Path(value).expanduser().read_bytes())
        except (OSError, ParseError) as exc:
            raise UsageError(f"cannot read {value}: {exc}") from None
        action, adv = "set_policy", {"policy": policy}
    else:
        action, adv = "revoke_release", {"version": value}
    try:
        validate_args(action, adv)
    except ParseError as exc:
        raise UsageError(f"not a valid {action}: {exc}") from None
    return action, adv


def cmd_root_advise(args, home: Home) -> int:
    from . import rootcmds
    _pull_first(home)
    gate = _open(home)
    need_terminal()
    action, adv = _root_args(args, gate)
    adv_id = rootcmds.root_advise(gate, Path(args.root_dir).expanduser(), action, adv,
                                  expires_days=args.expires_days)
    print(f"the root signed {action} {adv_id[:16]}")
    return EXIT_OK


def cmd_root_renew(args, home: Home) -> int:
    from . import rootcmds
    if not args.all and not args.renew:
        raise UsageError("name the keys to renew with --renew KID..., or use --all")
    _pull_first(home)
    gate = _open(home)
    need_terminal()
    certs = rootcmds.renew_certs(gate, Path(args.root_dir).expanduser(), None if args.all else list(args.renew))
    rootcmds.publish(gate, "tesseract-gate: the root renews certificates")
    print(f"renewed {len(certs)} certificate(s)")
    return EXIT_OK


def cmd_root_rotate(args, home: Home) -> int:
    from . import rootcmds
    new_dir = Path(args.new_root_dir).expanduser()
    _check_device(new_dir, home, args.force)
    _pull_first(home)
    gate = _open(home)
    need_terminal()
    old = rootcmds.open_root(gate, Path(args.root_dir).expanduser())
    passphrase = new_passphrase("New root passphrase: ")
    kid = rootcmds.rotate(gate, Path(args.root_dir).expanduser(), new_dir, passphrase, old_key=old)
    print(f"Root rotated. New root fingerprint: {enroll.grouped(kid)}")
    print("Write it down, and make a new backup: gate root backup --root-dir NEWDIR --to SECOND-DEVICE")
    return EXIT_OK


def cmd_root_release(args, home: Home) -> int:
    """The root signs a release statement for a wheel, then the wheel goes up as a release of the feed repository."""
    import shlex
    import shutil
    import subprocess
    import zipfile
    from . import release, rootcmds
    from .schema import validate_args
    wheel = Path(args.wheel).expanduser()
    if not wheel.is_file():
        raise UsageError(f"{wheel}: not a file")
    try:
        claimed = release.wheel_version(wheel)
        adv = release.release_args(wheel, args.version)
        validate_args("release", adv)
    except (OSError, ValueError, ParseError, zipfile.BadZipFile) as exc:
        raise UsageError(f"{wheel.name}: not a release this gate can sign ({exc})") from None
    if claimed != args.version:
        raise UsageError(f"{wheel.name} says version {claimed}, not {args.version}")
    _pull_first(home)
    gate = _open(home)
    need_terminal()
    adv_id = rootcmds.root_advise(gate, Path(args.root_dir).expanduser(), "release", adv, expires_days=None)
    print(f"the root signed release {args.version} {adv_id[:16]}")
    repo, gh = gate.config.release_repo, shutil.which("gh")
    upload = ["release", "create", f"v{args.version}", str(wheel), "-R", repo or "OWNER/FEED-REPO",
              "--title", f"tesseract-gate {args.version}", "--notes", f"Release statement {adv_id[:16]}, signed by the root."]
    done = False
    if repo and gh:
        try:
            done = subprocess.run([gh, *upload], stdin=subprocess.DEVNULL, capture_output=True,
                                  timeout=600).returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            done = False
    if done:
        print(f"uploaded {wheel.name} to the releases of {repo}")
    else:
        print("Upload the wheel by hand: " + shlex.join(["gh", *upload[:6]]))
    return EXIT_OK


def cmd_update(args, home: Home) -> int:
    from . import release
    return release.update(_open(home))


# --- retirement --------------------------------------------------------------------------------------------------


def cmd_retire(args, home: Home) -> int:
    from .retire import export_request
    if not args.export:
        raise UsageError("retire --export FILE writes this machine's retirement request")
    request = export_request(_open(home))
    write_new(Path(args.export), canonical(request), mode=0o644)
    print(f"Wrote {args.export}: {len(request['sig_ids'])} signature(s) to keep valid.")
    print(f"Request fingerprint: {enroll.grouped(enroll.request_fingerprint(request))}")
    print(f"On the root device: gate root retire {args.export} --root-dir DIR")
    return EXIT_OK


def cmd_root_retire(args, home: Home) -> int:
    from .retire import root_retire
    from .trust import RETIRE_LIST_MAX
    try:
        request = parse_strict(Path(args.request).read_bytes(), max_bytes=RETIRE_LIST_MAX)
    except (OSError, ParseError) as exc:
        raise UsageError(f"cannot read {args.request}: {exc}") from None
    _pull_first(home)
    gate = _open(home)
    need_terminal()
    ids = root_retire(gate, Path(args.root_dir).expanduser(), request)
    print(f"the root signed {len(ids)} retirement(s)")
    return EXIT_OK


# --- attestation -------------------------------------------------------------------------------------------------


def cmd_attest(args, home: Home) -> int:
    import json as _json
    from . import attest
    gate = _checks(home)
    if args.check:
        problems = attest.compare(gate)
        for machine, problem in problems:
            print(f"{machine}: {problem}")
        if not problems:
            print("every other gate's manifest matches")
        return EXIT_DENIED if problems else EXIT_OK
    manifest = attest.make_manifest(gate)
    from .feedfiles import write_object
    try:
        write_object(home.feed, manifest)
    except ValueError as exc:
        raise UsageError(str(exc)) from None
    if (home.feed / ".git").exists():
        from .feed import Feed
        Feed(home, gate.config.feed_remote).commit(f"tesseract-gate: {gate.machine} attests")
    print(_json.dumps({k: v for k, v in manifest.items() if k not in ("sig", "cert")}, sort_keys=True, indent=1))
    return EXIT_OK


# --- the watching cell (gate sense) ------------------------------------------------------------------------------
# None of these needs an enrolled gate. `run` and `install` create the cell's folder; the reports read the record only.


def cmd_sense_run(args, home: Home) -> int:
    from .sense import observer
    return observer.run(home, once=args.once, agent=args.agent)


def _sense_error(text: object) -> str:
    """A line for `gate: ...` on stderr, folded where a terminal window of 80 columns would cut it."""
    import textwrap
    return textwrap.fill(f"gate: {text}", 80, subsequent_indent="  ").removeprefix("gate: ")


def _sense_page(make) -> int:
    """Print a page of the reports. `make(reports)` gives its text and the exit code; a record that cannot be read
    gives one line and 23. A letter that the terminal cannot show is printed as an escape."""
    import contextlib
    import sys

    from .sense import reports
    try:
        text, exit_code = make(reports)
    except reports.Unreadable as exc:
        prompts.say(f"gate: {_sense_error(exc)}")
        return EXIT_UNHEALTHY
    encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
    with contextlib.suppress(BrokenPipeError):           # the reader has seen enough, as `| head` does
        print(text.encode(encoding, "backslashreplace").decode(encoding), flush=True)
    return exit_code


def cmd_sense_status(args, home: Home) -> int:
    return _sense_page(lambda reports: (reports.status(reports.folder_of(home), clock.now()), EXIT_OK))


def cmd_sense_report(args, home: Home) -> int:
    from .sense import reports
    now = clock.now()
    day = args.day if args.day is not None else _date(now)
    try:
        reports.day_bounds(day)
    except ValueError as exc:
        raise UsageError(str(exc)) from None
    return _sense_page(lambda reports: (reports.report(reports.folder_of(home), day, now, every=args.all), EXIT_OK))


def cmd_sense_eval(args, home: Home) -> int:
    from .sense import rules
    if args.days is not None and not 1 <= args.days <= 1_000_000:
        raise UsageError("--days counts whole days, from 1 to 1000000")
    try:
        rule_set = rules.load_path(Path(args.rules))
    except ValueError as exc:
        raise UsageError(_sense_error(f"the rules file cannot be used: {prompts.visible(exc)}")) from None
    now = clock.now()
    since = now - args.days * 86_400 if args.days is not None else None

    def page(reports) -> tuple[str, int]:
        text, met = reports.evaluation(reports.folder_of(home), rule_set, since, now)
        return text, EXIT_OK if met else 1

    return _sense_page(page)


def cmd_sense_install(args, home: Home) -> int:
    import os
    import sys

    import tesseract_gate
    from .sense import install
    need_terminal()
    return install.install(home, Path.home(), Path(os.path.abspath(sys.executable)),
                           Path(os.path.abspath(tesseract_gate.__file__)).parent)


def cmd_sense_uninstall(args, home: Home) -> int:
    from .sense import install
    need_terminal()
    return install.uninstall(Path.home())


# --- the parser -------------------------------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="gate", description="tesseract-gate: guards itself first, then what "
                                                               "enters and leaves its system.")
    parser.add_argument("--json", action="store_true", help="print decisions as JSON")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("init", help="make the root key on its device and pin it here")
    p.add_argument("--root-dir", required=True)
    p.add_argument("--force", action="store_true")
    p.set_defaults(handler=cmd_init)

    p = sub.add_parser("enroll", help="make this machine's keys and get them certified")
    p.add_argument("--machine")
    p.add_argument("--root-dir")
    p.add_argument("--root-pub")
    p.add_argument("--request-out")
    p.add_argument("--install", metavar="CERTS")
    p.add_argument("--reroot", action="store_true", help="pin a new root by hand after the old one was lost")
    p.add_argument("--force", action="store_true")
    p.set_defaults(handler=cmd_enroll)

    root = sub.add_parser("root", help="commands that open the root key")
    root_sub = root.add_subparsers(dest="root_command", required=True)
    p = root_sub.add_parser("certify", help="certify a machine's request, or renew certificates")
    p.add_argument("request", nargs="?")
    p.add_argument("--root-dir", required=True)
    p.add_argument("--out")
    p.add_argument("--renew", nargs="*", metavar="KID")
    p.add_argument("--all", action="store_true", help="renew every live or lapsed key")
    p.set_defaults(handler=cmd_root_certify)
    p = root_sub.add_parser("advise", help="sign a root advisory")
    p.add_argument("action", choices=("block", "name", "glob", "literal", "min-suite", "revoke-key", "cancel",
                                      "set-policy", "revoke-release"))
    p.add_argument("value", nargs="?")
    p.add_argument("--root-dir", required=True)
    p.add_argument("--expires-days", type=int)
    p.add_argument("--through-seq", type=int)
    p.add_argument("--ids", nargs="+")
    p.add_argument("--issuer")
    p.set_defaults(handler=cmd_root_advise)
    p = root_sub.add_parser("retire", help="retire a leaving machine's keys from its request")
    p.add_argument("request")
    p.add_argument("--root-dir", required=True)
    p.set_defaults(handler=cmd_root_retire)
    p = root_sub.add_parser("rotate", help="move to a new root: the old one signs, the new one renews")
    p.add_argument("--root-dir", required=True)
    p.add_argument("--new-root-dir", required=True)
    p.add_argument("--force", action="store_true")
    p.set_defaults(handler=cmd_root_rotate)
    p = root_sub.add_parser("backup", help="copy the root onto a second device")
    p.add_argument("--root-dir", required=True)
    p.add_argument("--to", required=True)
    p.add_argument("--force", action="store_true")
    p.set_defaults(handler=cmd_root_backup)
    p = root_sub.add_parser("check", help="open a root copy and print its fingerprint")
    p.add_argument("--root-dir", required=True)
    p.set_defaults(handler=cmd_root_check)
    p = root_sub.add_parser("release", help="sign a release statement for a wheel and upload the wheel")
    p.add_argument("wheel")
    p.add_argument("--version", required=True)
    p.add_argument("--root-dir", required=True)
    p.set_defaults(handler=cmd_root_release)

    p = sub.add_parser("update", help="install the newest root-signed release, checked by this gate first")
    p.set_defaults(handler=cmd_update)

    p = sub.add_parser("sign", help="sign code with this machine's sign key")
    p.add_argument("files", nargs="*")
    p.add_argument("--bundle", metavar="DIR")
    p.add_argument("--inspect", action="store_true", help="inspect, then sign now")
    p.set_defaults(handler=cmd_sign)

    p = sub.add_parser("run", help="check code and run exactly the verified bytes")
    p.add_argument("--with", dest="with_program", metavar="PROGRAM")
    p.add_argument("file")
    p.add_argument("args", nargs=argparse.REMAINDER)
    p.set_defaults(handler=cmd_run)

    p = sub.add_parser("in", help="check incoming documents; quarantine what is suspicious")
    p.add_argument("files", nargs="*")
    p.add_argument("--watch", action="store_true", help="watch the inbox in the foreground")
    p.add_argument("--inbox", metavar="DIR")
    p.set_defaults(handler=cmd_in)

    p = sub.add_parser("out", help="scan outgoing files for secrets; sign provenance for clean ones")
    p.add_argument("files", nargs="*")
    p.add_argument("--to", metavar="DIR")
    p.add_argument("--override", metavar="ID", help="override one logged finding on this machine")
    p.set_defaults(handler=cmd_out)

    hook = sub.add_parser("hook", help="the git pre-push hook")
    hook_sub = hook.add_subparsers(dest="hook_command", required=True)
    p = hook_sub.add_parser("install", help="write the pre-push hook into a repository")
    p.add_argument("repo", nargs="?")
    p.set_defaults(handler=cmd_hook)
    p = hook_sub.add_parser("pre-push", help="run by git before a push")
    p.add_argument("remote")
    p.add_argument("url")
    p.set_defaults(handler=cmd_hook)

    p = sub.add_parser("quarantine", help="list, show, release or purge quarantined files")
    p.add_argument("action", choices=("list", "show", "release", "purge"))
    p.add_argument("digest", nargs="?")
    p.add_argument("--to", metavar="DIR")
    p.set_defaults(handler=cmd_quarantine)

    p = sub.add_parser("advise", help="publish a bounded countermeasure by hand (sign key passphrase)")
    p.add_argument("what", nargs="?", choices=("block", "name", "literal", "min-suite", "revoke-self"))
    p.add_argument("value", nargs="?")
    p.add_argument("--renew", metavar="ID")
    p.set_defaults(handler=cmd_advise)

    feed = sub.add_parser("feed", help="sync the signed feed with the owner's other machines")
    feed_sub = feed.add_subparsers(dest="feed_command", required=True)
    p = feed_sub.add_parser("pull", help="fetch, verify and apply the feed")
    p.set_defaults(handler=cmd_feed)
    p = feed_sub.add_parser("push", help="publish this machine's advisories, certificates and manifest")
    p.add_argument("--report", action="store_true", help="also write today's report")
    p.set_defaults(handler=cmd_feed)

    p = sub.add_parser("attest", help="write this machine's manifest, or check the others'")
    p.add_argument("--check", action="store_true")
    p.set_defaults(handler=cmd_attest)

    p = sub.add_parser("retire", help="export this machine's retirement request")
    p.add_argument("--export", metavar="FILE")
    p.set_defaults(handler=cmd_retire)

    p = sub.add_parser("status", help="health, keys, policy, alerts and quarantine")
    p.set_defaults(handler=cmd_status)
    log = sub.add_parser("log", help="the hash-chained log")
    log_sub = log.add_subparsers(dest="log_command", required=True)
    p = log_sub.add_parser("verify", help="recompute the whole chain")
    p.set_defaults(handler=cmd_log_verify)
    p = log_sub.add_parser("repair", help="after a crash: accept the one entry past the remembered tip")
    p.set_defaults(handler=cmd_log_repair)

    sense = sub.add_parser("sense", help="the watching cell: observes this Mac and changes nothing")
    sense_sub = sense.add_subparsers(dest="sense_command", required=True)
    p = sense_sub.add_parser("run", help="run the observer (macOS only)")
    p.add_argument("--once", action="store_true",
                   help="one look, then stop; one look can miss a program that is just starting")
    p.add_argument("--agent", action="store_true", help="started by launchd")
    p.set_defaults(handler=cmd_sense_run, mode_check=False, errands=False)
    p = sense_sub.add_parser("status", help="is the observer alive, and what has it seen")
    p.set_defaults(handler=cmd_sense_status)
    p = sense_sub.add_parser("report", help="what was new on one day, and what would have alerted")
    p.add_argument("--day", metavar="YYYY-MM-DD", help="a UTC day (default: today, UTC)")
    p.add_argument("--all", action="store_true", help="cut nothing: every item of a list, every text to its end")
    p.set_defaults(handler=cmd_sense_report)
    p = sense_sub.add_parser("eval", help="replay the record under a rule file: 0 bar met, 1 not met or not judged yet")
    p.add_argument("--rules", required=True, metavar="FILE")
    p.add_argument("--days", type=int, metavar="N",
                   help="replay from N days ago (default: from the first moment that can be judged)")
    p.set_defaults(handler=cmd_sense_eval)
    p = sense_sub.add_parser("install", help="start the cell at every login (macOS; the owner, at a terminal)")
    p.set_defaults(handler=cmd_sense_install)
    p = sense_sub.add_parser("uninstall", help="stop the cell and remove its startup item; the record is kept")
    p.set_defaults(handler=cmd_sense_uninstall)
    return parser


def _push_issued(home: Home) -> None:
    """After a command that issued an advisory, try to publish it at once (best effort, spec §7.2)."""
    from . import advise
    if not advise.issued_this_run:
        return
    advise.issued_this_run.clear()
    try:
        config, _ = home.load_config()
        if config.feed_remote:
            from .feed import Feed
            Feed(home, config.feed_remote).push(f"tesseract-gate: {config.machine or 'machine'} publishes")
    except Exception:
        pass


def _send_alerts(home: Home) -> None:
    """As every command exits, send the queued alerts as gh issues (best effort; each gh call times out at 30 s)."""
    try:
        from .alerts import send_pending
        config, _ = home.load_config()
        send_pending(home, config, None)
    except Exception:
        pass


def _after_command(home: Home) -> None:
    """What every command does as it ends, and the watcher after every pass: publish the advisories it issued, then
    send the queued alerts. Both are best effort."""
    _push_issued(home)
    _send_alerts(home)


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return EXIT_OK if exc.code in (0, None) else EXIT_USAGE
    home = Home.locate()
    # `sense run` opens nothing of a gate home before it knows that no guarded folder holds it.
    if getattr(args, "mode_check", True) and selfcheck.current_mode(home) == "dev":
        prompts.say(f"tesseract-gate: dev mode (no release statement for {__version__})")
    try:
        return args.handler(args, home)
    except OwnerNeeded as exc:
        prompts.say(f"gate: {exc}")
        return EXIT_OWNER_NEEDED
    except Unhealthy as exc:
        prompts.say(f"gate: {exc}")
        return EXIT_UNHEALTHY
    except (LogError, FeedPathError) as exc:             # refused: a log it cannot append to, a feed folder link
        prompts.say(f"gate: {exc}")
        return EXIT_DENIED
    except (UsageError, KeyFileError, ConfigError, ParseError, FileExistsError, FileNotFoundError) as exc:
        prompts.say(f"gate: {exc}")
        return EXIT_USAGE
    except Exception as exc:                             # never a traceback, and never an allow
        prompts.say(f"gate: an unexpected error stopped this command ({type(exc).__name__}); what it did before "
                    "stopping is in the log (gate status)")
        return EXIT_DENIED
    finally:
        if getattr(args, "errands", True):               # `sense run` ends at once: launchd waits for it
            _after_command(home)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
