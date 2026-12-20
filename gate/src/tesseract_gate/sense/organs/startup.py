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
SUFFIX = ".plist"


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
    """One startup item. When it could not be read, `fingerprint` is `unreadable:<why>` and the names are None."""
    path: str
    scope: str
    fingerprint: str
    readable: bool
    label: str | None
    program: str | None
    script: str | None


def _text(value: str) -> str:
    """Someone else's text, made storable: what does not encode as UTF-8 is kept as escapes."""
    return value.encode("utf-8", "backslashreplace").decode("utf-8")


def _path_text(path: Path) -> str:
    """The item's path as stored: bytes of a name that are not UTF-8 are kept as escapes."""
    raw = str(path)
    try:
        raw.encode("utf-8")
    except UnicodeEncodeError:
        return raw.encode("utf-8", "surrogateescape").decode("utf-8", "backslashreplace")
    return raw


def _unreadable(path: str, scope: str, why: str) -> Item:
    return Item(path, scope, f"unreadable:{why}", False, None, None, None)


def _parse(data: bytes) -> tuple[str | None, str | None, list[str] | None] | None:
    """(Label, Program, ProgramArguments), or None when the bytes are not a plist dictionary of the right types."""
    try:
        top = plistlib.loads(data)
    except Exception:                        # plistlib raises many kinds, and deep nesting raises RecursionError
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


def _stored_program(program: str, guard: safety.Guard) -> str:
    """An absolute path with links followed where the guard allows, else its hint; other text as it is."""
    if not program.startswith("/"):
        return _text(program)
    try:
        return _text(str(guard.resolve(Path(program))))
    except safety.Refused:
        return _text(safety.canonical_hint(program))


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
    parsed = _parse(data)
    if parsed is None:
        return _unreadable(text, scope, "not_a_plist")
    label, program, arguments = parsed
    raw = program if program is not None else (arguments[0] if arguments else None)
    stored = _stored_program(raw, guard) if raw is not None else None
    script = None
    if raw is not None:
        family = interpreter_family(raw.rsplit("/", 1)[-1]) or interpreter_family(stored.rsplit("/", 1)[-1])
        if family is not None:
            found = script_argument(family, arguments or [])
            script = _text(found) if found is not None else None
    return Item(text, scope, hashlib.sha256(data).hexdigest(), True,
                _text(label) if label is not None else None, stored, script)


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
                if not name.endswith(SUFFIX):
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
                    path, scope, fingerprint, not fingerprint.startswith("unreadable:"), None, None, None)
                events.append(self._event(now, item, "removed"))
        return events

    def _event(self, now: int, item: Item, change: str) -> Event:
        absolute = item.program is not None and item.program.startswith("/")
        return Event(now, "startup_item", f"startup:{item.path}", {
            "change": change, "scope": item.scope, "readable": item.readable, "label": item.label,
            "program": item.program,
            "program_location": self._guard.location_class(item.program) if absolute else "unknown",
            "script": item.script})

    @staticmethod
    def _failure(now: int, scope: str, why: str) -> Event:
        return Event(now, "organ_failure", ORGAN, {"why": why, "scope": scope})

    def snapshot(self) -> dict[str, str]:
        """Plist path to fingerprint, for the store (Decision 7)."""
        return dict(self._known)

    def programs(self) -> dict[str, str]:
        """`safety.join_key` of each absolute program path to its startup subject, for the join (Decision 6)."""
        return {safety.join_key(item.program): f"startup:{item.path}"
                for item in self._items.values()
                if item.program is not None and item.program.startswith("/")}
