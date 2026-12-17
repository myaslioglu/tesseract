"""The feed's layout on disk (spec §7.4), read and written without git. Never overwrites a published object."""

from __future__ import annotations

import os
import re
import secrets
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


def _dirs(path: Path) -> list[Path]:
    try:
        return sorted(p for p in path.iterdir() if p.is_dir() and not p.is_symlink() and is_hex64(p.name))
    except OSError:
        return []


def _files(path: Path, pattern: re.Pattern) -> list[Path]:
    try:
        return sorted(p for p in path.iterdir() if p.is_file() and not p.is_symlink() and pattern.match(p.name))
    except OSError:
        return []


def _parse(path: Path) -> object:
    """The object in a feed file, or a ParseError; a file over the size limit is refused before it is read."""
    try:
        if path.stat().st_size > MAX_BYTES:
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


def _same(path: Path, data: bytes) -> None:
    if path.read_bytes() != data:
        raise ValueError(f"{path} already holds a different object; published objects are never replaced")


def _write_once(path: Path, data: bytes) -> None:
    """Publish a whole object under its name, or nothing: write a temporary file, then link it into place (a link
    is atomic and never replaces a file that is there). A crash leaves at most a *.tmp file, which no reader
    takes and no commit includes."""
    if path.exists():
        _same(path, data)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{secrets.token_hex(8)}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    try:
        try:
            os.write(fd, data)
            os.fsync(fd)
        finally:
            os.close(fd)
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


def write_object(feed_dir: Path, obj: dict) -> Path:
    path = object_path(feed_dir, obj)
    _write_once(path, canonical(obj))
    return path


def write_retire_list(feed_dir: Path, kid: str, ids: Iterable[str]) -> str:
    data = canonical(sorted(set(ids)))
    _write_once(Path(feed_dir) / "retired" / f"{kid}.json", data)
    return sha256_hex(data)
