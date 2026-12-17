"""Quarantine (spec §9): payloads kept nameless and read-only, released only by the owner, never purged on its own.

A file held by a root advisory cannot be released until the root cancels it; one held only by machine advisories,
built-in rules or its .gsig can be released by the owner on this machine (spec §8). Who holds a file is always
recomputed from the current state, never read back from meta.json.
"""

from __future__ import annotations

import os
import secrets
import shutil
import time
from dataclasses import dataclass
from pathlib import Path

from . import prompts
from .checks.documents import builtin_findings, threat_findings
from .crypto import sign_object
from .decide import Decision
from .errors import OwnerNeeded, UsageError
from .home import Home
from .schema import ParseError, canonical, parse_strict, sha256_hex
from .trust import classify

EXIT_OK, EXIT_DENIED = 0, 20
_BAD_SIG = ("false", "revoked", "retired_unlisted")


@dataclass(frozen=True)
class Held:
    sha256: str
    year: str
    meta: dict
    payload: Path

    @property
    def folder(self) -> Path:
        return self.payload.parent


def _write_private(path: Path, data: bytes, mode: int = 0o600) -> None:
    tmp = path.with_name(path.name + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    try:
        os.write(fd, data)
        os.fsync(fd)
    finally:
        os.close(fd)
    os.replace(tmp, path)


def _digest(path: Path) -> tuple[str, int]:
    import hashlib
    digest, size = hashlib.sha256(), 0
    with open(path, "rb") as fh:
        while block := fh.read(1 << 20):
            digest.update(block)
            size += len(block)
    return digest.hexdigest(), size


def hold(home: Home, path: Path, decision: Decision, received_at: int, boundary: str, *,
         advisory_ids: list[str] | tuple = (), signature: object | None = None) -> Held:
    """Take the file into quarantine, then measure what was taken: it is filed under its own digest, and noted as
    changed_after_check if it is not the bytes the decision saw. The same bytes held again keep their first
    record; each later arrival is kept beside it, in arrivals/."""
    path = Path(path)
    year = time.strftime("%Y", time.gmtime(received_at))
    incoming = home.quarantine / ".incoming"
    incoming.mkdir(mode=0o700, parents=True, exist_ok=True)
    taken = incoming / f"{received_at}-{secrets.token_hex(8)}"
    shutil.move(str(path), str(taken))
    os.chmod(taken, 0o400)
    sha, size = _digest(taken)
    reasons = list(decision.reasons)
    if decision.sha256 and sha != decision.sha256:
        reasons.append("changed_after_check")
    record = {"sha256": sha, "size": size, "original_name": path.name, "original_path": str(path.absolute()),
              "received_at": received_at, "boundary": boundary, "reasons": reasons,
              "rule_ids": [f.rule for f in decision.findings], "advisory_ids": list(advisory_ids),
              "log_seq": decision.log_seq}
    existing = next(iter(sorted(home.quarantine.glob(f"[0-9]*/{sha}/payload"))), None)
    if existing is not None:                             # the same bytes are already held: keep the first record
        taken.unlink()
        folder = existing.parent
        arrivals = folder / "arrivals"
        arrivals.mkdir(mode=0o700, exist_ok=True)
        _write_private(arrivals / f"{received_at}-{secrets.token_hex(4)}.json", canonical(record))
        try:
            meta = parse_strict((folder / "meta.json").read_bytes())
        except (OSError, ParseError):
            meta = record
        return Held(sha, folder.parent.name, meta, existing)
    folder = home.quarantine / year / sha
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    payload = folder / "payload"
    os.replace(taken, payload)
    _write_private(folder / "meta.json", canonical(record))
    if signature is not None:
        try:
            _write_private(folder / "signature.json", canonical(signature))
        except ParseError:
            pass
    return Held(sha, year, record, payload)


def list_held(home: Home) -> list[Held]:
    out = []
    for meta_file in sorted(home.quarantine.glob("*/*/meta.json")):
        payload = meta_file.parent / "payload"
        if not payload.exists():
            continue
        try:
            meta = parse_strict(meta_file.read_bytes())
        except (OSError, ParseError):
            continue
        out.append(Held(meta_file.parent.name, meta_file.parent.parent.name, meta, payload))
    return out


def find(home: Home, digest_prefix: str) -> Held | None:
    prefix = (digest_prefix or "").strip().lower()
    if len(prefix) < 8 or any(c not in "0123456789abcdef" for c in prefix):
        return None
    matches = [h for h in list_held(home) if h.sha256.startswith(prefix)]
    return matches[0] if len(matches) == 1 else None


def holders(gate, held: Held) -> set[str]:
    """Who holds this file now: root, machine (advisories), builtin (rules, unknown type), gsig."""
    out: set[str] = set()
    effective = gate.state.effective
    for source in effective.blocks.get(held.sha256, frozenset()):
        out.add("root" if source.cls == "root" else "machine")
    name = held.meta.get("original_name", "")
    for f in threat_findings(name, held.payload, effective):
        out.add("root" if f.source == "root" else "machine")
    with open(held.payload, "rb") as fh:
        head = fh.read(512)
    if builtin_findings(name, head, held.payload):
        out.add("builtin")
    sig_file = held.folder / "signature.json"
    if sig_file.exists():
        try:
            sig = parse_strict(sig_file.read_bytes())
            status = classify(sig, sha256=held.sha256, size=held.payload.stat().st_size, name=name, bundle=None,
                              trust=gate.state.trust, min_suite=effective.min_suite, now=gate.now).status
            if status in _BAD_SIG:
                out.add("gsig")
        except (OSError, ParseError):
            pass
    if "unknown_document" in held.meta.get("reasons", []):
        out.add("builtin")
    return out


def _confirm_digest(held: Held, verb: str) -> bool:
    typed = prompts.ask(f"Type the whole 64-character digest to {verb} it: ")
    if typed.strip().lower() != held.sha256:
        prompts.say(f"not {verb}d: the digest does not match")
        return False
    return True


def release(gate, held: Held, *, to: Path | None) -> int:
    if "root" in holders(gate, held):
        prompts.say("only the root can cancel this block: the file stays in quarantine")
        return EXIT_DENIED
    original = Path(held.meta.get("original_path", ""))
    name = held.meta.get("original_name") or held.sha256
    target = original if (original.is_absolute() and not original.exists()) else None
    if target is None:
        if to is None:
            raise UsageError(f"{original} is taken: give --to DIR to release the file elsewhere")
        target = Path(to) / name
        if target.exists():
            raise UsageError(f"{target} already exists")
    if not prompts.interactive():
        raise OwnerNeeded("releasing needs the owner at a terminal")
    if not _confirm_digest(held, "release"):
        return EXIT_DENIED
    key = gate.sign_key()
    obj = sign_object(key, {"v": 1, "type": "local_release", "sha256": held.sha256, "created_at": gate.now})
    releases = gate.home.local / "releases"
    releases.mkdir(mode=0o700, parents=True, exist_ok=True)
    _write_private(releases / f"{held.sha256}.json", canonical(obj))
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(held.payload, target)
    os.chmod(target, 0o644)
    shutil.rmtree(held.folder)
    gate.log_event("quarantine_release", subject=name, sha256=held.sha256, size=held.meta.get("size"),
                   actor="owner", detail={"to": str(target)})
    gate.alert("quarantine_release", held.sha256, machine=gate.machine, name=name)
    print(f"released {prompts.visible(name)} to {prompts.visible(target)}")
    return EXIT_OK


def purge(gate, held: Held) -> int:
    if not prompts.interactive():
        raise OwnerNeeded("purging needs the owner at a terminal")
    if not _confirm_digest(held, "purge"):
        return EXIT_DENIED
    shutil.rmtree(held.folder)
    gate.log_event("quarantine_purge", subject=held.meta.get("original_name"), sha256=held.sha256,
                   size=held.meta.get("size"), actor="owner")
    print(f"purged {held.sha256[:16]}")
    return EXIT_OK
