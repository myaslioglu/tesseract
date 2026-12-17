"""Quarantine (spec §9): payloads kept nameless and read-only, released only by the owner, never purged on its own.

A file held by a root advisory cannot be released until the root cancels it; one held only by machine advisories,
built-in rules or its .gsig can be released by the owner on this machine (spec §8). Who holds a file is always
recomputed from the current state, never read back from meta.json.
"""

from __future__ import annotations

import hashlib
import os
import re
import secrets
import shutil
import stat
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
CHUNK = 1 << 20
_COPY_NAME = re.compile(r"[0-9]+-[0-9a-f]{16}")          # a copy in .incoming/; a record beside it adds .json


class NotTaken(Exception):
    """hold() filed nothing. The message says why, and where the file is now; it holds no content."""


@dataclass(frozen=True)
class Held:
    sha256: str
    year: str
    meta: dict
    payload: Path

    @property
    def folder(self) -> Path:
        return self.payload.parent


@dataclass(frozen=True)
class Incoming:
    """A file taken into quarantine/.incoming/ and never filed; its original name, when a record beside it says."""
    path: Path
    size: int
    name: str


def _write_all(fd: int, data: bytes) -> None:
    view = memoryview(data)
    while view:
        view = view[os.write(fd, view):]


def _write_private(path: Path, data: bytes, mode: int = 0o600) -> None:
    tmp = path.with_name(path.name + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    try:
        try:
            _write_all(fd, data)
            os.fsync(fd)
        finally:
            os.close(fd)
        os.replace(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def _why(exc: BaseException) -> str:
    """A failure in a few words: the system's message for an OSError, else the exception's type."""
    if isinstance(exc, OSError) and exc.strerror:
        return exc.strerror
    return type(exc).__name__


# --- taking a file: a copy through a descriptor, then the name removed -------------------------------------------


def _open_source(path: Path) -> tuple[int, os.stat_result]:
    """The file at path, opened for reading without following a symbolic link or waiting on a FIFO. It must be a
    regular file with one name: anything else raises NotTaken and is left as it is."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError as exc:
        if os.path.islink(path):
            raise NotTaken("it is a symbolic link; it is left where it was") from None
        raise NotTaken(f"it cannot be opened ({_why(exc)}); it is left where it was") from None
    try:
        st = os.fstat(fd)
    except OSError as exc:
        os.close(fd)
        raise NotTaken(f"it cannot be read ({_why(exc)}); it is left where it was") from None
    problem = None
    if not stat.S_ISREG(st.st_mode):
        problem = "it is not a regular file"
    elif st.st_nlink > 1:
        problem = "it has another name (a hard link), so taking this one would not take it"
    if problem:
        os.close(fd)
        raise NotTaken(f"{problem}; it is left where it was")
    return fd, st


def _copy(src: int, copy: Path) -> tuple[str, int]:
    """Copy the open file into a new file at `copy`, hashing what is copied. The copy is synced, and made read-only
    through its descriptor, never through a path; one that cannot be finished is removed."""
    out = os.open(copy, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    digest, size = hashlib.sha256(), 0
    try:
        try:
            while block := os.read(src, CHUNK):
                digest.update(block)
                _write_all(out, block)
                size += len(block)
            os.fsync(out)
            os.fchmod(out, 0o400)
        finally:
            os.close(out)
    except BaseException:
        copy.unlink(missing_ok=True)
        raise
    return digest.hexdigest(), size


def _unlink_if_same(path: Path, st: os.stat_result) -> None:
    """Remove the name, if it still names the file that was opened."""
    try:
        now = os.lstat(path)
    except OSError:
        now = None
    if now is None or (now.st_dev, now.st_ino) != (st.st_dev, st.st_ino):
        raise NotTaken("it was moved or replaced while it was copied; nothing was taken")
    try:
        os.unlink(path)
    except OSError as exc:
        raise NotTaken(f"it cannot be removed from its folder ({_why(exc)}); it is left where it was") from None


def _take(path: Path, copy: Path) -> tuple[str, int, os.stat_result]:
    """Copy the file at path to `copy`, then remove it at path: from then on the copy is its only copy. Whatever
    stops the take (NotTaken) leaves the file where it was, and no copy behind. Returns the copy's digest and size,
    and the file's stat."""
    src, st = _open_source(path)
    try:
        try:
            sha, size = _copy(src, copy)
        except OSError as exc:
            raise NotTaken(f"it cannot be copied into quarantine ({_why(exc)}); it is left where it was") from None
        try:
            _unlink_if_same(path, st)
        except BaseException:
            copy.unlink(missing_ok=True)
            raise
    finally:
        os.close(src)
    return sha, size, st


# --- filing what was taken, or putting it back --------------------------------------------------------------------


def _arrival(record: dict, signature: object | None) -> bytes:
    """A later arrival's record: meta.json's fields, and the signature that came with it, if any."""
    if signature is not None:
        try:
            return canonical(dict(record, signature=signature))
        except ParseError:
            pass
    return canonical(record)


def _file(home: Home, copy: Path, record: dict, signature: object | None, year: str) -> Held:
    """File the copy under its digest: a new record, or, for bytes already held, one more arrival beside the first
    record. If a step fails, what this wrote is removed again, and the copy is still in .incoming/."""
    sha = record["sha256"]
    written: list[Path] = []
    new_folder = None
    try:
        existing = next(iter(sorted(home.quarantine.glob(f"[0-9]*/{sha}/payload"))), None)
        if existing is not None:                         # the same bytes are already held: keep the first record
            folder = existing.parent
            arrivals = folder / "arrivals"
            arrivals.mkdir(mode=0o700, exist_ok=True)
            arrival = arrivals / f"{record['received_at']}-{secrets.token_hex(4)}.json"
            _write_private(arrival, _arrival(record, signature))
            written.append(arrival)
            copy.unlink()
            try:
                meta = parse_strict((folder / "meta.json").read_bytes())
            except (OSError, ParseError):
                meta = record
            return Held(sha, folder.parent.name, meta, existing)
        new_folder = home.quarantine / year / sha
        new_folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        written.append(new_folder / "meta.json")
        _write_private(new_folder / "meta.json", canonical(record))
        if signature is not None:
            try:
                data = canonical(signature)
            except ParseError:
                data = None
            if data is not None:
                written.append(new_folder / "signature.json")
                _write_private(new_folder / "signature.json", data)
        payload = new_folder / "payload"
        os.replace(copy, payload)                        # last: a folder holds a payload only once it is filed
        return Held(sha, year, record, payload)
    except BaseException:
        for done in written:
            try:
                done.unlink(missing_ok=True)
            except OSError:
                pass
        for empty in ((new_folder, new_folder.parent) if new_folder is not None else ()):
            try:
                empty.rmdir()
            except OSError:
                break
        raise


def _write_new(source: Path, target: Path, mode: int, times: tuple[int, int] | None = None) -> None:
    """Copy source into a new file at target, never through a link: the name is created exclusively and without
    following a link, so a file or a link already there, live or broken, raises FileExistsError. The mode, and the
    times if given, are set through the descriptor. A copy that cannot be finished is removed."""
    out = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        try:
            with open(source, "rb") as fh:
                while block := fh.read(CHUNK):
                    _write_all(out, block)
            os.fchmod(out, mode)
            if times is not None and os.utime in os.supports_fd:
                os.utime(out, ns=times)
            os.fsync(out)
        finally:
            os.close(out)
    except BaseException:
        target.unlink(missing_ok=True)
        raise


def _put_back(copy: Path, path: Path, st: os.stat_result) -> bool:
    """Write the copy's bytes back at path, with the file's mode and times, unless another file has taken the name.
    True if the file is back."""
    try:
        _write_new(copy, path, stat.S_IMODE(st.st_mode) & 0o777, (st.st_atime_ns, st.st_mtime_ns))
    except OSError:
        return False
    copy.unlink(missing_ok=True)
    return True


def _recover(copy: Path, path: Path, st: os.stat_result, record: dict) -> str:
    """After a failure past the take: the file back where it was, or, if it cannot go back, left in .incoming/
    with a record beside it. Says which."""
    if _put_back(copy, path, st):
        return "it was put back where it was"
    try:
        _write_private(copy.with_name(copy.name + ".json"), canonical(record))
    except (OSError, ParseError):
        pass
    return f"it could not be put back, so it waits in {copy.parent} (see gate quarantine list)"


def hold(home: Home, path: Path, decision: Decision, received_at: int, boundary: str, *,
         advisory_ids: list[str] | tuple = (), signature: object | None = None) -> Held:
    """Take the file into quarantine, then file what was taken under its own digest, noted as changed_after_check
    if it is not the bytes the decision saw. The same bytes held again keep their first record; each later arrival
    is kept beside it, in arrivals/, with the signature it came with.

    The take copies the file through a descriptor opened without following a link into a new file in .incoming/,
    hashing it on the way, then removes its name: what was copied is what is filed, whatever a link, another name
    or a writer holding the file open does at the path. NotTaken means nothing was filed: a file that cannot be
    taken (a symbolic link, one with another name, not a regular file) is left as it is, and one taken and then not
    filed is put back where it was or, if it cannot go back, left in .incoming/ with a record beside it, where
    quarantine list and status show it."""
    path = Path(path)
    year = time.strftime("%Y", time.gmtime(received_at))
    original_path = str(path.absolute())
    incoming = home.quarantine / ".incoming"
    try:
        incoming.mkdir(mode=0o700, parents=True, exist_ok=True)
    except OSError as exc:
        raise NotTaken(f"the quarantine cannot take it ({_why(exc)}); it is left where it was") from None
    copy = incoming / f"{received_at}-{secrets.token_hex(8)}"
    sha, size, st = _take(path, copy)
    reasons = list(decision.reasons)
    if decision.sha256 and sha != decision.sha256:
        reasons.append("changed_after_check")
    record = {"sha256": sha, "size": size, "original_name": path.name, "original_path": original_path,
              "received_at": received_at, "boundary": boundary, "reasons": reasons,
              "rule_ids": [f.rule for f in decision.findings], "advisory_ids": list(advisory_ids),
              "log_seq": decision.log_seq}
    try:
        return _file(home, copy, record, signature, year)
    except BaseException as exc:
        where = _recover(copy, path, st, dict(record, error=_why(exc)))
        if isinstance(exc, Exception):
            raise NotTaken(f"it could not be filed ({_why(exc)}); {where}") from None
        raise


def list_incoming(home: Home) -> list[Incoming]:
    """Files taken into quarantine/.incoming/ and never filed: a failure that could not put them back, or a crash,
    left them there. The owner moves them out by hand."""
    try:
        entries = sorted((home.quarantine / ".incoming").iterdir())
    except OSError:
        return []
    out = []
    for entry in entries:
        if not _COPY_NAME.fullmatch(entry.name):
            continue
        try:
            st = entry.lstat()
        except OSError:
            continue
        if not stat.S_ISREG(st.st_mode):
            continue
        name = entry.name
        try:
            record = parse_strict(entry.with_name(entry.name + ".json").read_bytes())
            if isinstance(record, dict) and isinstance(record.get("original_name"), str):
                name = record["original_name"]
        except (OSError, ParseError):
            pass
        out.append(Incoming(entry, st.st_size, name))
    return out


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


def _occupant(path: Path) -> str | None:
    """What holds the name at path, in a few words, or None if it is free. A symbolic link holds it, live or
    broken: nothing is ever written through one."""
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return None
    except OSError as exc:
        return f"it cannot be checked: {_why(exc)}"
    if stat.S_ISLNK(st.st_mode):
        return "a symbolic link"
    return "a folder" if stat.S_ISDIR(st.st_mode) else "a file"


def release(gate, held: Held, *, to: Path | None) -> int:
    """Give a held file back: at its original path if that name is free, else at --to DIR. The file is created
    there exclusively and never through a link (_write_new): a name taken by a file, or by a link live or broken,
    is refused and the file stays in quarantine. The local release is written only once the file is back."""
    if "root" in holders(gate, held):
        prompts.say("only the root can cancel this block: the file stays in quarantine")
        return EXIT_DENIED
    original = Path(held.meta.get("original_path", ""))
    name = held.meta.get("original_name") or held.sha256
    there = _occupant(original) if original.is_absolute() else "not a full path"
    target = original
    if there is not None:
        if to is None:
            raise UsageError(f"{prompts.visible(original)} is taken ({there}): give --to DIR to release the file "
                             "elsewhere")
        target = Path(to) / name
        there = _occupant(target)
        if there is not None:
            raise UsageError(f"{prompts.visible(target)} is taken ({there}); the file stays in quarantine")
    if not prompts.interactive():
        raise OwnerNeeded("releasing needs the owner at a terminal")
    if not _confirm_digest(held, "release"):
        return EXIT_DENIED
    key = gate.sign_key()
    obj = sign_object(key, {"v": 1, "type": "local_release", "sha256": held.sha256, "created_at": gate.now})
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise UsageError(f"cannot make {prompts.visible(target.parent)} ({_why(exc)}); the file stays in "
                         "quarantine") from None
    try:
        _write_new(held.payload, target, 0o644)
    except FileExistsError:
        raise UsageError(f"{prompts.visible(target)} was taken meanwhile; the file stays in quarantine") from None
    except OSError as exc:
        raise UsageError(f"cannot write {prompts.visible(target)} ({_why(exc)}); the file stays in "
                         "quarantine") from None
    try:
        releases = gate.home.local / "releases"
        releases.mkdir(mode=0o700, parents=True, exist_ok=True)
        _write_private(releases / f"{held.sha256}.json", canonical(obj))
    except BaseException:
        target.unlink(missing_ok=True)                   # not released after all: the payload is still held
        raise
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
