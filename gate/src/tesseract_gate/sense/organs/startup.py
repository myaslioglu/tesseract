"""The startup organ: what launchd starts at login and at boot, from the three folders it starts things from.

A plist in those folders is written by other programs, some of them hostile: it can be a link, a FIFO, huge, broken, or
point anywhere. launchd still loads a plist that is a link, so an item that cannot be read is reported, never skipped.
Names come only from `Guard.listdir`, bytes only from `Guard.read` (under `item_roots`), and a program's real path
only from `Guard.resolve`. The organ makes no file-system call of its own.
"""

from __future__ import annotations

import hashlib
import plistlib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from tesseract_gate.sense import safety
from tesseract_gate.sense.model import Event
from tesseract_gate.sense.organs.executions import interpreter_family, script_argument

ORGAN = "organ:startup"
SUFFIX = ".plist"                       # compared with the name through safety.norm: launchd ignores letter case
NOT_A_PLIST = "not_a_plist"
_BOM = b"\xef\xbb\xbf"
_BLANK = b" \t\r\n"
_END = b"</plist>"


def FOLDERS(home_dir: Path) -> list[tuple[Path, str]]:     # noqa: N802 - the plan's name, patched by the tests
    """The three folders launchd starts things from, each with its scope."""
    return [(home_dir / "Library/LaunchAgents", "user-agent"),
            (Path("/Library/LaunchAgents"), "system-agent"),
            (Path("/Library/LaunchDaemons"), "daemon")]


def item_roots(home_dir: Path) -> list[Path]:
    """The only places a startup item's bytes are read from, a link followed: elsewhere it is not opened."""
    return [folder for folder, _ in FOLDERS(home_dir)] + [
        Path("/Applications"), home_dir / "Applications", Path("/Library"), Path("/System/Library"),
        Path("/opt/homebrew"), Path("/usr/local")]


@dataclass(frozen=True)
class Item:
    """One startup item. When it could not be read, `fingerprint` is `unreadable:<why>` and the names are None.

    Bytes that were read but not understood are `unreadable:not_a_plist:<sha256>`, so a change behind them is seen.
    `program_location` is `unknown` unless the program is an absolute path the guard could follow.
    """
    path: str
    scope: str
    fingerprint: str
    readable: bool
    label: str | None
    program: str | None
    script: str | None
    program_location: str = "unknown"


def why_of(fingerprint: str) -> str | None:
    """The reason in an `unreadable:<why>[:<sha256>]` fingerprint; None for a readable item."""
    if not fingerprint.startswith("unreadable:"):
        return None
    return fingerprint.split(":")[1]


def _text(value: str) -> str:
    """Someone else's text, made storable: what does not encode as UTF-8 is kept as escapes."""
    return value.encode("utf-8", "backslashreplace").decode("utf-8")


def _path_text(path: Path) -> str:
    """The item's path as stored: bytes of a name that are not UTF-8 are kept as escapes."""
    raw = str(path)
    try:
        raw.encode("utf-8")
    except UnicodeEncodeError:
        try:
            return raw.encode("utf-8", "surrogateescape").decode("utf-8", "backslashreplace")
        except UnicodeEncodeError:                   # a surrogate that is not an escaped byte
            return _text(raw)
    return raw


def _unreadable(path: str, scope: str, why: str) -> Item:
    return Item(path, scope, f"unreadable:{why}", False, None, None, None)


def _loads(data: bytes) -> object:
    """plistlib, plus what the system's reader also takes in an XML plist: a byte-order mark or blank space before
    the document, and bytes after the closing tag. Anything else that plistlib refuses stays not understood."""
    try:
        return plistlib.loads(data)
    except Exception:                        # plistlib raises many kinds, and deep nesting raises RecursionError
        pass
    body = data.removeprefix(_BOM).lstrip(_BLANK)
    if not body.startswith((b"<?xml", b"<plist", b"<!DOCTYPE")):
        raise ValueError(NOT_A_PLIST)
    end = body.find(_END)
    if end >= 0:
        body = body[:end + len(_END)]
    return plistlib.loads(body)


def _parse(data: bytes) -> tuple[str | None, str | None, list[str] | None] | None:
    """(Label, Program, ProgramArguments), or None when the bytes are not a plist dictionary of the right types."""
    try:
        top = _loads(data)
    except Exception:
        return None
    if not isinstance(top, dict):
        return None
    label, program, arguments = top.get("Label"), top.get("Program"), top.get("ProgramArguments")
    if label is not None and not isinstance(label, str):
        return None
    if program is not None and not isinstance(program, str):
        return None
    if arguments is not None and not (isinstance(arguments, list) and all(isinstance(a, str) for a in arguments)):
        return None
    return label, program, arguments


def _stored_program(program: str, guard: safety.Guard) -> tuple[str, str]:
    """(text, location). An absolute path with links followed where the guard allows, with its location; else its
    hint, or other text as it is, with the location `unknown`: a claim the guard did not follow is not trusted."""
    if not program.startswith("/"):
        return _text(program), "unknown"
    try:
        real = _text(str(guard.resolve(Path(program))))
    except safety.Refused:
        return _text(safety.canonical_hint(program)), "unknown"
    return real, guard.location_class(real)


def _script(found: str | None) -> str | None:
    """Only an absolute path of at most MAX_PATH bytes: inline code or a token never reaches the event."""
    if found is None or not found.startswith("/") or "\0" in found:
        return None
    text = _text(found)
    return text if len(text.encode("utf-8")) <= safety.MAX_PATH else None


def read_item(path: Path, scope: str, guard: safety.Guard) -> Item:
    """One startup item. Never raises: an item that cannot be read is still an item."""
    text = _path_text(path)
    if text != str(path):
        return _unreadable(text, scope, "bad_path")
    try:
        data = guard.read(path, item_roots(guard.home_dir))
    except safety.Refused as refused:
        return _unreadable(text, scope, refused.reason)
    except OSError:
        return _unreadable(text, scope, "io")
    digest = hashlib.sha256(data).hexdigest()
    parsed = _parse(data)
    if parsed is None:
        return _unreadable(text, scope, f"{NOT_A_PLIST}:{digest}")
    label, program, arguments = parsed
    raw = program if program is not None else (arguments[0] if arguments else None)
    stored, location, script = None, "unknown", None
    if raw is not None:
        stored, location = _stored_program(raw, guard)
        family = interpreter_family(raw.rsplit("/", 1)[-1]) or interpreter_family(stored.rsplit("/", 1)[-1])
        if family is not None:
            script = _script(script_argument(family, arguments or []))
    return Item(text, scope, digest, True, _text(label) if label is not None else None, stored, script, location)


class StartupOrgan:
    """Reports each startup item that is new, changed or removed since the last poll or the stored snapshot."""

    def __init__(self, guard: safety.Guard, previous: Mapping[str, str]) -> None:
        self._guard = guard
        self._known: dict[str, str] = dict(previous)
        self._items: dict[str, Item] = {}

    def poll(self, now: int) -> list[Event]:
        events: list[Event] = []
        for folder, scope in FOLDERS(self._guard.home_dir):
            try:
                names = self._guard.listdir(folder, [folder])
            except safety.Refused as refused:
                if refused.reason != "missing":
                    events.append(self._failure(now, scope, f"the folder could not be listed: {refused.reason}"))
                    continue
                names = []
            except OSError:
                events.append(self._failure(now, scope, "the folder could not be listed: io"))
                continue
            listed: set[str] = set()
            for name in names:
                if not safety.norm(name).endswith(SUFFIX):
                    continue
                item = read_item(folder / name, scope, self._guard)
                listed.add(item.path)
                before = self._known.get(item.path)
                self._known[item.path] = item.fingerprint
                self._items[item.path] = item
                if before is None:
                    events.append(self._event(now, item, "new"))
                elif before != item.fingerprint:
                    events.append(self._event(now, item, "changed"))
            prefix = f"{folder}/"
            for path in [p for p in self._known if p.startswith(prefix) and "/" not in p[len(prefix):]]:
                if path in listed:
                    continue
                fingerprint = self._known.pop(path)
                item = self._items.pop(path, None) or Item(
                    path, scope, fingerprint, why_of(fingerprint) is None, None, None, None)
                events.append(self._event(now, item, "removed"))
        return events

    @staticmethod
    def _event(now: int, item: Item, change: str) -> Event:
        return Event(now, "startup_item", f"startup:{item.path}", {
            "change": change, "scope": item.scope, "readable": item.readable, "why": why_of(item.fingerprint),
            "label": item.label, "program": item.program, "program_location": item.program_location,
            "script": item.script})

    @staticmethod
    def _failure(now: int, scope: str, why: str) -> Event:
        return Event(now, "organ_failure", ORGAN, {"why": why, "scope": scope})

    def snapshot(self) -> dict[str, str]:
        """Plist path to fingerprint, for the store (Decision 7)."""
        return dict(self._known)
