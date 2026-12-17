"""The feed's layout on disk (spec §7.4), read and written without git. Never overwrites a published object,
writes every file whole, and neither writes nor reads through a folder that is a symbolic link."""

from __future__ import annotations

import os
import re
import secrets
import stat
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

from .schema import MAX_BYTES, ParseError, canonical, is_hex64, parse_strict, sha256_hex
from .trust import RETIRE_LIST_MAX

_SEQ_FILE = re.compile(r"^[0-9]{8}\.json$")
_TIME_FILE = re.compile(r"^[0-9]{1,20}\.json$")


@dataclass
class FeedObjects:
    certs: list = field(default_factory=list)
    advisories: dict = field(default_factory=dict)
    retire_lists: dict = field(default_factory=dict)
    manifests: dict = field(default_factory=dict)


class FeedPathError(Exception):
    """A folder between the feed's root and a file to write is a symbolic link, or not a folder: nothing is written
    through it, so no write lands outside the feed."""


def _real_dir(path: Path) -> bool:
    """A folder itself, not a symbolic link to one."""
    try:
        return stat.S_ISDIR(os.lstat(path).st_mode)
    except OSError:
        return False


def real_folders(root: Path, folder: Path) -> bool:
    """True if every folder from the feed's root down to `folder` is there as a real folder. Readers take nothing
    from under a symbolic link, as writers write nothing there (make_folders)."""
    current = Path(root)
    for part in Path(folder).relative_to(root).parts:
        current = current / part
        if not _real_dir(current):
            return False
    return True


def make_folders(root: Path, folder: Path, mode: int = 0o777) -> None:
    """Make the folders from the feed's root down to `folder` that are missing, one at a time; each one already
    there must be a real folder. A symbolic link, live or broken, or anything else on the way raises
    FeedPathError."""
    current = Path(root)
    for part in Path(folder).relative_to(root).parts:
        current = current / part
        try:
            os.mkdir(current, mode)
        except FileExistsError:
            if not _real_dir(current):
                raise FeedPathError(f"{current.relative_to(root)} in the feed is a symbolic link or not a folder; "
                                    "nothing is written through it") from None


def _dirs(path: Path) -> list[Path]:
    if not _real_dir(path):
        return []
    try:
        return sorted(p for p in path.iterdir() if p.is_dir() and not p.is_symlink() and is_hex64(p.name))
    except OSError:
        return []


def _files(path: Path, pattern: re.Pattern) -> list[Path]:
    if not _real_dir(path):
        return []
    try:
        return sorted(p for p in path.iterdir() if p.is_file() and not p.is_symlink() and pattern.match(p.name))
    except OSError:
        return []


def _parse(path: Path) -> object:
    """The object in a feed file, or a ParseError. Only a regular file within the size limit is read: a symbolic
    link (whose target's size says nothing, as /dev/zero's does not), anything else that is not a regular file and
    a file over the limit are refused unread."""
    try:
        st = path.lstat()
        if not stat.S_ISREG(st.st_mode):
            return ParseError(f"{path.name} is not a regular file")
        if st.st_size > MAX_BYTES:
            return ParseError(f"{path.name} is over {MAX_BYTES} bytes")
        return parse_strict(path.read_bytes())
    except (OSError, ParseError) as exc:
        return exc if isinstance(exc, ParseError) else ParseError(str(exc))


def read_objects(feed_dir: Path) -> FeedObjects:
    feed_dir = Path(feed_dir)
    out = FeedObjects()
    for kid_dir in _dirs(feed_dir / "certs"):
        for path in _files(kid_dir, re.compile(r"^[0-9a-f]{32}\.json$")):
            obj = _parse(path)
            if not isinstance(obj, ParseError):
                out.certs.append(obj)
    for kid_dir in _dirs(feed_dir / "advisories"):
        slots = {int(p.name[:8]): _parse(p) for p in _files(kid_dir, _SEQ_FILE) if int(p.name[:8]) >= 1}
        if slots:
            out.advisories[kid_dir.name] = slots
    retired = feed_dir / "retired"
    for path in _files(retired, re.compile(r"^[0-9a-f]{64}\.json$")):
        try:
            if path.stat().st_size <= RETIRE_LIST_MAX:
                out.retire_lists[path.name[:64]] = path.read_bytes()
        except OSError:
            continue
    for kid_dir in _dirs(feed_dir / "manifests"):
        manifests = [m for m in (_parse(p) for p in _files(kid_dir, _TIME_FILE)) if not isinstance(m, ParseError)]
        if manifests:
            out.manifests[kid_dir.name] = manifests
    return out


def object_path(feed_dir: Path, obj: dict) -> Path:
    kind = obj.get("type")
    if kind == "cert":
        return Path(feed_dir) / "certs" / obj["kid"] / f"{obj['serial']}.json"
    if kind == "advisory":
        return Path(feed_dir) / "advisories" / obj["issuer"] / f"{obj['seq']:08d}.json"
    if kind == "manifest":
        return Path(feed_dir) / "manifests" / obj["issuer"] / f"{obj['issued_at']}.json"
    raise ValueError(f"{kind!r} objects do not go in the feed")


def _holds(path: Path, data: bytes) -> bool:
    """True if path is a regular file of exactly these bytes. Nothing else is read: a file of another size cannot
    hold them, however large it is."""
    st = path.lstat()
    return stat.S_ISREG(st.st_mode) and st.st_size == len(data) and path.read_bytes() == data


def _same(path: Path, data: bytes) -> None:
    if not _holds(path, data):
        raise ValueError(f"{path} already holds a different object; published objects are never replaced")


def _write_all(fd: int, data: bytes) -> None:
    view = memoryview(data)
    while view:
        view = view[os.write(fd, view):]


def _put(path: Path, data: bytes, *, replace: bool = False) -> None:
    """Write a whole file under its name, or nothing: a temporary file, synced, then linked into place (a link is
    atomic and never replaces a file that is there, which must then hold these bytes already), or, with `replace`,
    renamed over what is there. A crash leaves at most a *.tmp file, which no reader takes and no commit includes.
    The folder is checked already (make_folders)."""
    tmp = path.with_name(f".{path.name}.{secrets.token_hex(8)}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    try:
        try:
            _write_all(fd, data)
            os.fsync(fd)
        finally:
            os.close(fd)
        if replace:
            os.replace(tmp, path)
            return
        try:
            os.link(tmp, path)
        except FileExistsError:
            _same(path, data)
        except OSError:                                  # a volume without hard links (exFAT, some network mounts)
            if path.exists():
                _same(path, data)
            else:
                os.replace(tmp, path)                    # still whole or absent, though not exclusive
    finally:
        tmp.unlink(missing_ok=True)


def write_whole(root: Path, path: Path, data: bytes, *, replace: bool = False) -> None:
    """Write a whole file at path in the feed whose root is `root`, or nothing: its folders are made, or refused
    when one is a link (make_folders), and the file goes through a temporary file (_put)."""
    make_folders(root, path.parent)
    _put(path, data, replace=replace)


def _write_once(root: Path, path: Path, data: bytes) -> None:
    """Publish a whole object under its name, or nothing; one already there must be these very bytes."""
    make_folders(root, path.parent)
    if os.path.lexists(path):
        _same(path, data)
        return
    _put(path, data)


def write_copy(root: Path, path: Path, data: bytes) -> None:
    """Put a copy of one of this machine's own files in the feed (Feed.publish_own), whole. A file already there
    with other bytes is rewritten only if it does not parse, as a copy that a crash cut short does not; one that
    parses is left alone."""
    make_folders(root, path.parent)
    if not os.path.lexists(path):
        _put(path, data)
    elif not _holds(path, data) and isinstance(_parse(path), ParseError):
        _put(path, data, replace=True)


def write_object(feed_dir: Path, obj: dict) -> Path:
    path = object_path(feed_dir, obj)
    _write_once(Path(feed_dir), path, canonical(obj))
    return path


def write_retire_list(feed_dir: Path, kid: str, ids: Iterable[str]) -> str:
    data = canonical(sorted(set(ids)))
    _write_once(Path(feed_dir), Path(feed_dir) / "retired" / f"{kid}.json", data)
    return sha256_hex(data)
