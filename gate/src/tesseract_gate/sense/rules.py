"""The draft rule set: a weight per fact, the two levels and the window. The shipped default, or the owner's file."""

from __future__ import annotations

import errno
import hashlib
import json
import os
import stat
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from importlib import resources
from pathlib import Path
from types import MappingProxyType

from . import WINDOW
from .model import FACTS

MAX_BYTES = 65_536
MAX_WEIGHT = 1000
MIN_WINDOW = 3600
MAX_WINDOW = 2_592_000
KEYS = frozenset({"v", "weights", "alert_at", "act_at"})
OPTIONAL = frozenset({"window"})


@dataclass(frozen=True)
class Rules:
    """`id` is the SHA-256 of the canonical JSON of the rules after the default window is filled in (sorted keys,
    no spaces, UTF-8), so a verdict can name the rule set that made it and a file without `window` has the id of
    the same file with the default written out. `own`: they are from the owner's `rules.json`."""
    id: str
    weights: Mapping[str, int]
    alert_at: int
    act_at: int
    window: int = WINDOW
    own: bool = field(default=False, compare=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "weights", MappingProxyType(dict(self.weights)))


def _no_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
    obj: dict[str, object] = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("duplicate key")
        obj[key] = value
    return obj


def _no_constant(name: str) -> object:
    raise ValueError("NaN and Infinity are not numbers here")


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def parse(data: bytes) -> Rules:
    """Raises only `ValueError`, whatever the bytes."""
    if not isinstance(data, (bytes, bytearray)) or len(data) > MAX_BYTES:
        raise ValueError("rules must be at most 64 KiB of bytes")
    try:
        text = bytes(data).decode("utf-8")
        obj = json.loads(text, object_pairs_hook=_no_duplicates, parse_constant=_no_constant)
    except RecursionError:
        raise ValueError("rules are nested too deeply") from None
    except ValueError as exc:
        raise ValueError(f"rules are not valid JSON: {exc}") from None
    if not isinstance(obj, dict):
        raise ValueError("rules must be a JSON object")
    if not KEYS <= set(obj) <= KEYS | OPTIONAL:
        raise ValueError(f"rules must have the keys {sorted(KEYS)} and may have {sorted(OPTIONAL)}")
    if not _is_int(obj["v"]) or obj["v"] != 1:
        raise ValueError("rules version must be 1")
    weights = obj["weights"]
    if not isinstance(weights, dict):
        raise ValueError("weights must be an object")
    if set(weights) != set(FACTS):
        raise ValueError(f"weights must name exactly the facts {list(FACTS)}")
    for fact, weight in weights.items():
        if not _is_int(weight) or not 0 <= weight <= MAX_WEIGHT:
            raise ValueError(f"weight of {fact} must be an integer from 0 to {MAX_WEIGHT}")
    alert_at, act_at = obj["alert_at"], obj["act_at"]
    if not _is_int(alert_at) or not _is_int(act_at) or not 0 < alert_at < act_at:
        raise ValueError("levels must be integers with 0 < alert_at < act_at")
    window = obj.setdefault("window", WINDOW)              # a file without it and one with the default: one id
    if not _is_int(window) or not MIN_WINDOW <= window <= MAX_WINDOW:
        raise ValueError(f"window must be an integer number of seconds from {MIN_WINDOW} to {MAX_WINDOW}")
    canonical = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return Rules(hashlib.sha256(canonical).hexdigest(), weights, alert_at, act_at, window)


def _packaged() -> bytes:
    return resources.files("tesseract_gate.sense").joinpath("rules.json").read_bytes()


def _as_path(value: object) -> Path:
    """A non-empty text path. An empty one would name the working folder; anything else is a `ValueError`."""
    try:
        text = os.fspath(value)
    except Exception:
        raise ValueError("a rules location must be a path") from None
    if not isinstance(text, str) or not text:
        raise ValueError("a rules location must be a non-empty text path")
    return Path(text)


def load(folder: Path | None) -> Rules:
    """`folder/rules.json` when it exists, else the packaged default. A link, anything but a regular file, more
    than 64 KiB or content that does not parse raises `ValueError`; nothing falls back silently."""
    if folder is None:
        return parse(_packaged())
    try:
        data = _read(_as_path(folder) / "rules.json")
    except FileNotFoundError:
        return parse(_packaged())
    return replace(parse(data), own=True)


def load_path(path: Path) -> Rules:
    """One rule file by its own path, read like `load` reads `rules.json`; a missing file is a `ValueError` too."""
    try:
        data = _read(_as_path(path))
    except FileNotFoundError:
        raise ValueError("the rules file does not exist") from None
    return parse(data)


def _read(path: Path) -> bytes:
    """The last name is not followed, only a regular file is read, and at most 64 KiB + 1 bytes of it.
    `FileNotFoundError` passes through for the caller to decide; every other failure is a `ValueError`."""
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | getattr(os, "O_CLOEXEC", 0)
    try:
        fd = os.open(path, flags)
    except FileNotFoundError:
        raise
    except OSError as exc:
        if exc.errno == errno.ELOOP:
            raise ValueError("the rules file is a link") from None
        raise ValueError(f"the rules file cannot be opened: {errno.errorcode.get(exc.errno, 'error')}") from None
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise ValueError("the rules file is not a regular file")
        if info.st_size > MAX_BYTES:
            raise ValueError("the rules file is larger than 64 KiB")
        chunks = []
        size = 0
        while size <= MAX_BYTES:
            chunk = os.read(fd, MAX_BYTES + 1 - size)
            if not chunk:
                break
            chunks.append(chunk)
            size += len(chunk)
    except OSError as exc:
        raise ValueError(f"the rules file cannot be read: {errno.errorcode.get(exc.errno, 'error')}") from None
    finally:
        os.close(fd)
    return b"".join(chunks)
