"""The files & code boundary: sign, run (Task 13), in (Task 14), out (Task 15)."""

from __future__ import annotations

import os
import time
from pathlib import Path

from .. import prompts, runner, sigstore
from ..checks.documents import builtin_findings, threat_findings
from ..crypto import sign_object
from ..decide import Decision, Request
from ..errors import OwnerNeeded, UsageError
from ..gate import Gate
from ..schema import canonical, object_id, sha256_hex

EXIT_OK, EXIT_DENIED, EXIT_QUARANTINED, EXIT_OWNER_NEEDED, EXIT_UNHEALTHY = 0, 20, 21, 22, 23
PAGE = 40
MAX_BUNDLE_FILES = 10_000


def _read(path: Path) -> bytes:
    try:
        return Path(path).read_bytes()
    except OSError as exc:
        raise UsageError(f"cannot read {path}: {exc.strerror or exc}") from None


def _date(ts: int) -> str:
    return time.strftime("%Y-%m-%d", time.gmtime(ts))


def _show(value: object) -> str:
    return prompts.visible(value)


def _unhealthy(gate: Gate, decision: Decision) -> bool:
    """An unhealthy gate's deny: said once, and the command exits 23 (spec §11)."""
    if "unhealthy" not in decision.reasons:
        return False
    prompts.say("denied: the gate is unhealthy (" + ", ".join(gate.state.health) + "); see gate status")
    return True


def _block_advisories(gate: Gate, sha: str) -> list:
    chains = gate.extra.get("chains", {})
    return [a for chain in chains.values() for a in chain.advisories
            if a.action == "block_hash" and a.args.get("sha256") == sha]


def blocks_allow_signing(gate: Gate, sha: str) -> bool:
    """A root block refuses signing; a machine's block needs the whole digest typed after its evidence is shown."""
    sources = gate.state.effective.blocks.get(sha, frozenset())
    if not sources:
        return True
    if any(s.cls == "root" for s in sources):
        prompts.say("refused: the root has blocked these bytes; only the root can cancel this block")
        return False
    for a in _block_advisories(gate, sha):
        cert = gate.state.trust.key(a.issuer)
        machine = cert.machine if cert else "?"
        prompts.say(f"blocked by {machine} on {_date(a.issued_at)}: evidence {a.args.get('evidence')}")
    typed = prompts.ask("Type the whole 64-character digest to sign these bytes anyway: ")
    if typed.strip().lower() != sha:
        prompts.say("not signed: the digest does not match")
        return False
    return True


def _own_cert(gate: Gate) -> dict | None:
    cert = gate.state.trust.key(gate.sign_kid) if gate.sign_kid else None
    return cert.obj if cert else None


def _code_signature_beside(path: Path, sha: str) -> bool:
    """True if a code signature for these very bytes already sits beside the file."""
    from ..schema import ParseError, parse_strict
    try:
        existing = parse_strict(sigstore.gsig_path(path).read_bytes())
        return (existing.get("purpose") == "code" and existing["subject"].get("kind") == "file"
                and existing["subject"].get("sha256") == sha)
    except (OSError, ParseError, AttributeError, KeyError, TypeError):
        return False


def _write_signature(path: Path, sig: dict) -> None:
    """Write the signature beside its file, through a new file under a random name renamed onto it, so a link
    planted beside the file is never written through (newfile.replace_whole); if the name cannot take '.gsig',
    the store copy is enough."""
    from ..newfile import replace_whole
    target = sigstore.gsig_path(path) if sig["subject"]["kind"] == "file" else path / sigstore.BUNDLE_SIG
    try:
        replace_whole(target, canonical(sig), 0o644, umask=True)
    except OSError as exc:
        prompts.say(f"note: cannot write {_show(target.name[:40])}... beside the file ({exc.strerror}); "
                    "the signature is kept in the gate's store")


def _sign(gate: Gate, key, subject: dict, basis: str, where: Path, display: str, size: int) -> dict:
    body = {"v": 1, "type": "sig", "purpose": "code", "basis": basis, "subject": subject, "signed_at": gate.now}
    cert = _own_cert(gate)
    if cert is not None:
        body["cert"] = cert
    sig = sign_object(key, body)
    sigstore.store(gate.home, sig)
    _write_signature(where, sig)
    gate.log_event("sign", subject=display, sha256=subject.get("sha256"), size=size, actor="owner",
                   sig_id=object_id(sig), detail={"basis": basis, "purpose": "code", "kind": subject["kind"]})
    return sig


def _file_subject(path: Path, data: bytes) -> dict:
    return {"kind": "file", "name": Path(path).name, "size": len(data), "sha256": sha256_hex(data)}


def sign_paths(gate: Gate, paths: list[Path], *, inspect: bool) -> int:
    if not prompts.interactive():
        raise OwnerNeeded("signing needs the owner at a terminal")
    files = [(Path(p), _read(Path(p))) for p in paths]
    if inspect:
        for path, data in files:
            if not inspect_and_sign(gate, path, data):
                return EXIT_DENIED
        return EXIT_OK
    for path, data in files:
        if not blocks_allow_signing(gate, sha256_hex(data)):
            return EXIT_DENIED
    key = gate.sign_key()
    for path, data in files:
        _sign(gate, key, _file_subject(path, data), "authored", path, path.name, len(data))
        print(f"signed {_show(path)}")
    return EXIT_OK


def sign_bundle(gate: Gate, directory: Path) -> int:
    if not prompts.interactive():
        raise OwnerNeeded("signing needs the owner at a terminal")
    directory = Path(directory)
    if not directory.is_dir():
        raise UsageError(f"{_show(directory)} is not a directory")
    entries = []
    for path in sorted(directory.rglob("*")):
        rel = path.relative_to(directory)
        if path.is_symlink() or not path.is_file() or any(part.startswith(".") for part in rel.parts):
            continue
        if "__pycache__" in rel.parts or path.suffix == ".pyc":
            continue                                       # Python's caches change by themselves
        entries.append((rel.as_posix(), _read(path)))
        if len(entries) > MAX_BUNDLE_FILES:
            raise UsageError(f"a bundle holds at most {MAX_BUNDLE_FILES} files")
    if not entries:
        raise UsageError(f"{_show(directory)} holds no files to sign")
    entries.sort(key=lambda e: e[0])
    for _, data in entries:
        if not blocks_allow_signing(gate, sha256_hex(data)):
            return EXIT_DENIED
    subject = {"kind": "bundle", "files": [{"path": rel, "size": len(data), "sha256": sha256_hex(data)}
                                           for rel, data in entries]}
    key = gate.sign_key()
    _sign(gate, key, subject, "authored", directory, directory.name, sum(len(d) for _, d in entries))
    print(f"signed {len(entries)} files in {_show(directory)}")
    return EXIT_OK


def _describe(data: bytes) -> tuple[str, list[str] | None]:
    """The type, and the lines as they are (split on newlines only, a CRLF's CR dropped), for a text file."""
    try:
        text = data.decode("utf-8")
        if "\x00" not in text:
            lines = text.split("\n")
            if lines and lines[-1] == "":
                lines.pop()
            return "text", [line[:-1] if line.endswith("\r") else line for line in lines]
    except UnicodeDecodeError:
        pass
    return f"binary, starts with {data[:16].hex()}", None


def inspect_and_sign(gate: Gate, path: Path, data: bytes) -> bool:
    """The "inspect, then sign now" path (spec §8): show, page, type 8 digest characters, passphrase."""
    if not prompts.interactive():
        raise OwnerNeeded("inspecting needs the owner at a terminal")
    sha = sha256_hex(data)
    if not blocks_allow_signing(gate, sha):
        return False
    kind, lines = _describe(data)
    threats = [f.rule for f in builtin_findings(path.name, data[:512], None)]
    threats += [f.rule for f in threat_findings(path.name, path, gate.state.effective)]
    prompts.say(f"file: {_show(path)}")
    prompts.say(f"sha256: {sha}")
    prompts.say(f"size: {len(data)} bytes")
    prompts.say(f"type: {kind}")
    prompts.say("threat lists: " + (", ".join(threats) if threats else "nothing matched"))
    if lines is not None:
        shown = [_show(line) for line in lines]
        if shown != lines:
            prompts.say("note: this file contains control characters; they are shown escaped, like \\x1b")
        for start in range(0, len(shown), PAGE):
            for line in shown[start:start + PAGE]:
                prompts.say(f"  {line}")
            if start + PAGE < len(lines):
                if prompts.ask("-- more (Enter), or q to stop reading: ").strip().lower() == "q":
                    break
    typed = prompts.ask("Type the first 8 characters of the digest to sign it: ")
    if typed.strip().lower() != sha[:8]:
        prompts.say("not signed: the digest does not match")
        return False
    key = gate.sign_key()
    _sign(gate, key, _file_subject(path, data), "inspected", path, path.name, len(data))
    prompts.say(f"signed {_show(path)} after inspection")
    return True


def _way_forward(decision: Decision, path: Path) -> None:
    prompts.say("denied: " + ", ".join(decision.reasons))
    if "blocked_root" in decision.reasons:
        prompts.say("only the root can cancel this block")
    elif "blocked_manual" in decision.reasons or "blocked_auto" in decision.reasons:
        prompts.say(f"sign it after inspection: gate sign --inspect {_show(path)}")


def run_path(gate: Gate, path: Path, args: list[str], *, interpreter: list[str] | None) -> int:
    path = Path(path)
    data = _read(path)
    argv = runner.interpreter_for(path, gate.config, interpreter, data)
    if argv is None:
        raise UsageError(f"no interpreter for {_show(path.name)}: use --with PROGRAM, or add one in config.toml")
    sig, files, name = sigstore.find_signature(gate.home, path, data)
    context = {"bundle_files": files} if files else {}
    decision = gate.check(Request("file", "in", "code", name, data, sig, context))
    if decision.verdict == "ask":
        if not prompts.interactive():
            prompts.say("not signed: run it at a terminal to inspect and sign it, or sign it with gate sign")
            return EXIT_OWNER_NEEDED
        if not inspect_and_sign(gate, path, data):
            return EXIT_DENIED
        sig, files, name = sigstore.find_signature(gate.home, path, data)
        context = {"bundle_files": files} if files else {}
        decision = gate.check(Request("file", "in", "code", name, data, sig, context))
    if decision.verdict != "allow":
        if _unhealthy(gate, decision):
            return EXIT_UNHEALTHY
        _way_forward(decision, path)
        return EXIT_DENIED
    copy_root = runner.materialize(gate.home, files if files else {path.name: data})
    try:
        copy = copy_root.joinpath(*Path(name).parts) if files else copy_root / path.name
        runner.before_exec(path)
        return runner.execute(argv + [str(copy)] + list(args), {"GATE_RUN_ORIGINAL": str(path.absolute())})
    finally:
        runner.remove(copy_root)


# --- incoming documents (Task 14) -------------------------------------------------------------------------------


def _companion_signature(path: Path) -> object | None:
    from ..schema import ParseError, parse_strict
    companion = sigstore.gsig_path(path)
    if not sigstore.is_file(companion):
        return None
    try:
        return parse_strict(companion.read_bytes())
    except (OSError, ParseError):
        return None


def check_in(gate: Gate, paths: list[Path], *, actor: str = "owner", as_json: bool = False) -> int:
    """gate in: each file is an incoming document; a suspicious one moves to quarantine."""
    from .. import quarantine
    denied = quarantined = unhealthy = False
    for path in map(Path, paths):
        if path.is_symlink():
            prompts.say(f"{_show(path)}: a symbolic link; give the file itself")
            denied = True
            continue
        if not path.is_file():
            prompts.say(f"{_show(path)}: not a file")
            denied = True
            continue
        signature = _companion_signature(path)
        decision = gate.check(Request("file", "in", "document", path.name, path, signature), actor=actor)
        if as_json:
            print_decision(decision)
        if decision.verdict == "quarantine":
            ids = [a.id for a in _block_advisories(gate, decision.sha256)] if decision.sha256 else []
            try:
                quarantine.hold(gate.home, path, decision, gate.now, "file", advisory_ids=ids, signature=signature)
            except quarantine.NotTaken as exc:                 # nothing was filed: the log and the owner hear why
                gate.log_event("quarantine_failed", subject=path.name, sha256=decision.sha256, actor=actor,
                               detail={"problem": str(exc)})
                prompts.say(f"denied {_show(path.name)}: {', '.join(decision.reasons)}; not quarantined: "
                            f"{_show(exc)}")
                denied = True
                continue
            companion = sigstore.gsig_path(path)
            if sigstore.exists(companion):
                companion.unlink()
            prompts.say(f"quarantined {_show(path.name)}: {', '.join(decision.reasons)}")
            quarantined = True
        elif decision.verdict == "allow":
            print(f"accepted {_show(path.name)}")
        elif _unhealthy(gate, decision):
            unhealthy = True
        else:
            prompts.say(f"denied {_show(path.name)}: {', '.join(decision.reasons)}")
            denied = True
    if unhealthy:
        return EXIT_UNHEALTHY
    return EXIT_DENIED if denied else (EXIT_QUARANTINED if quarantined else EXIT_OK)


def _free_name(folder: Path, name: str) -> Path:
    target = folder / name
    n = 1
    while sigstore.exists(target) or len(target.name.encode("utf-8", "surrogateescape")) > 255:
        stem = name[: max(1, 240 - len(str(n)))]
        target = folder / f"{stem}.{n}"
        n += 1
    return target


def watch_inbox(open_gate, inbox: Path, accepted: Path, *, interval: float = 2.0, stop=lambda: False,
                after_pass=lambda: None) -> int:
    """Poll the inbox; take a file once its size and mtime are equal on two polls (spec §8, foreground only).

    After every pass that took a file, `after_pass` runs what a command does as it ends: publish the advisories it
    issued and send the queued alerts. A file that was denied, or could not be checked, is decided once and left
    alone until it changes; one file's error never ends the watch.
    """
    inbox, accepted = Path(inbox), Path(accepted)
    accepted.mkdir(mode=0o700, parents=True, exist_ok=True)
    seen: dict[Path, tuple[int, int]] = {}
    settled: dict[Path, tuple[int, int]] = {}
    while not stop():
        gate = open_gate()
        current: dict[Path, tuple[int, int]] = {}
        for entry in sorted(inbox.iterdir()):
            if entry.is_symlink() or not entry.is_file() or entry.name.endswith(".gsig") or entry.name.endswith(".tmp"):
                continue
            st = entry.stat()
            current[entry] = (st.st_size, st.st_mtime_ns)
        took = False
        for entry, mark in current.items():
            if seen.get(entry) != mark or settled.get(entry) == mark:
                continue
            took = True
            try:
                if check_in(gate, [entry], actor="watch") == EXIT_OK and entry.exists():
                    companion = sigstore.gsig_path(entry)
                    target = _free_name(accepted, entry.name)
                    os.replace(entry, target)
                    if sigstore.exists(companion):
                        os.replace(companion, target.with_name(target.name + ".gsig"))
                elif entry.exists():
                    settled[entry] = mark
            except Exception as exc:
                prompts.say(f"could not check {_show(entry.name)}: {type(exc).__name__}")
                settled[entry] = mark
        seen = {p: m for p, m in current.items() if p.exists()}
        settled = {p: m for p, m in settled.items() if p in seen}
        if took:
            try:
                after_pass()
            except Exception:
                pass
        time.sleep(interval)
    return EXIT_OK


def print_decision(decision: Decision) -> None:
    import json
    print(json.dumps({"verdict": decision.verdict, "reasons": list(decision.reasons), "sha256": decision.sha256,
                      "signer": decision.signer, "log_seq": decision.log_seq, "sig_status": decision.sig_status,
                      "findings": [{"rule": f.rule, "severity": f.severity, "location": f.location,
                                    "id": f.display_id} for f in decision.findings]}, sort_keys=True))


# --- outgoing files (Task 15) -----------------------------------------------------------------------------------


def _report_stops(decision: Decision) -> None:
    for f in decision.findings:
        if f.severity == "stop":
            prompts.say(f"{f.rule} at {_show(f.location)} [id {f.display_id}]")
            if f.overridable:
                prompts.say(f"  if it is not a secret: gate out --override {f.display_id}")
            else:
                prompts.say("  this finding cannot be overridden")


def send_out(gate: Gate, paths: list[Path], *, to: Path | None = None, as_json: bool = False) -> int:
    """gate out: scan each file; stop secrets; sign provenance for the clean ones (spec §8).

    A file within the scan limit is read once: those bytes are scanned, signed and, with --to, written out, so what
    leaves is what was scanned. In place, a file that changed after its scan is not signed.
    """
    stopped = unhealthy = False
    clean: list[tuple[Path, bytes | None, Decision]] = []
    limit = gate.config.scan.max_bytes
    for path in map(Path, paths):
        if not path.is_file():
            prompts.say(f"{_show(path)}: not a file")
            stopped = True
            continue
        try:
            data = _read(path) if path.stat().st_size <= limit else None
        except OSError as exc:
            raise UsageError(f"cannot read {_show(path)}: {exc.strerror or exc}") from None
        decision = gate.check(Request("file", "out", "document", path.name, data if data is not None else path, None))
        if as_json:
            print_decision(decision)
        if decision.verdict == "ask" and "secret_stop" in decision.reasons:
            prompts.say(f"stopped {_show(path.name)}:")
            _report_stops(decision)
            stopped = True
        elif decision.verdict == "ask":
            if not prompts.interactive():
                raise OwnerNeeded(f"{_show(path.name)} cannot be scanned; sending it needs the owner at a terminal")
            if prompts.ask(f"{_show(path.name)} cannot be scanned. Type yes to send it anyway: ").strip() != "yes":
                stopped = True
                continue
            clean.append((path, data, decision))
        elif decision.verdict == "allow":
            clean.append((path, data, decision))
        elif _unhealthy(gate, decision):
            unhealthy = True
        else:
            prompts.say(f"denied {_show(path.name)}: {', '.join(decision.reasons)}")
            stopped = True
    if unhealthy:
        return EXIT_UNHEALTHY
    if clean:
        if not prompts.interactive():
            raise OwnerNeeded("signing provenance needs the owner at a terminal")
        key = gate.sign_key()
        for path, data, decision in clean:
            if not _send_one(gate, key, path, data, decision, to):
                stopped = True
    return EXIT_DENIED if stopped else EXIT_OK


def _send_one(gate: Gate, key, path: Path, data: bytes | None, decision: Decision, to: Path | None) -> bool:
    from ..gate import _hash_file
    from ..newfile import write_new
    where = path
    if to is not None:
        Path(to).mkdir(parents=True, exist_ok=True)
        where = Path(to) / path.name
        if where.exists():
            raise UsageError(f"{_show(where)} already exists")
    try:
        if to is not None:                     # a new file, never through a link, at any size: 0644 less the umask
            write_new(where, 0o644, data=data, source=path if data is None else None, umask=True)
        if data is not None and to is not None:
            sha, size = sha256_hex(data), len(data)
        else:
            sha, size = _hash_file(where)
    except FileExistsError:                              # a file or a link, live or broken, holds the name
        raise UsageError(f"{_show(where)} already exists") from None
    except OSError as exc:
        raise UsageError(f"cannot write {_show(where)}: {exc.strerror or exc}") from None
    if sha != decision.sha256:
        if to is not None and data is None:
            where.unlink(missing_ok=True)
        prompts.say(f"not sent: {_show(path.name)} changed after it was scanned; run gate out again")
        return False
    body = {"v": 1, "type": "sig", "purpose": "provenance", "basis": "authored",
            "subject": {"kind": "file", "name": path.name, "size": size, "sha256": sha}, "signed_at": gate.now}
    cert = _own_cert(gate)
    if cert is not None:
        body["cert"] = cert
    sig = sign_object(key, body)
    sigstore.store(gate.home, sig)
    if _code_signature_beside(where, sha):
        prompts.say(f"kept the code signature beside {_show(where.name)}; the provenance signature is in the "
                    "gate's store")
    else:
        _write_signature(where, sig)
    gate.log_event("sign", subject=path.name, sha256=sha, size=size, actor="owner", sig_id=object_id(sig),
                   detail={"basis": "authored", "purpose": "provenance", "kind": "file"})
    if any(f.severity == "opaque" for f in decision.findings):
        print(f"{_show(path.name)}: opaque: not scanned")
    for f in decision.findings:
        if f.severity == "warn":
            print(f"{_show(path.name)}: warning: {f.rule} at {_show(f.location)} [id {f.display_id}]")
    print(f"signed provenance for {_show(where)}")
    return True
