"""The startup organ: what launchd starts at login and at boot, from the three folders it starts things from.

A plist in those folders is written by other programs, some of them hostile: it can be a link, a FIFO, huge, broken, or
point anywhere. launchd still loads a plist that is a link, so an item that cannot be read is reported, never skipped.
Names come only from `Guard.listdir`, bytes only from `Guard.read` (under `item_roots`), and a program's real path
only from `Guard.resolve`. The organ makes no file-system call of its own.

`plistlib` and the loader's own reader do not read every file alike, and the loader's reader is not safe to call (a
42-byte binary file that contains itself makes it run without end). So the organ understands only a strict subset on
which both read the same (`_xml`, `_binary`), and calls everything else "not understood", with the bytes' digest.
"""

from __future__ import annotations

import hashlib
import plistlib
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from tesseract_gate.sense import safety
from tesseract_gate.sense.model import Event
from tesseract_gate.sense.organs.executions import SCRIPT_EXTS, interpreter_family, script_argument

ORGAN = "organ:startup"
SUFFIX = ".plist"       # compared through safety.norm: Apple's last published launchctl matched it without case
NOT_A_PLIST = "not_a_plist"
_END = "</plist>"
_CONTROL = re.compile("[\x00-\x1f\x7f-\x9f\ud800-\udfff]")       # control characters and surrogates
# before <plist: an optional byte-order mark, blank space, the declaration, one DOCTYPE without < > [ inside
_PROLOG = re.compile(r"(?P<lead>\ufeff?[ \t\n]*)(?P<decl><\?xml[ \t\n][^<>]*\?>)?[ \t\n]*"
                     r"(?:<!DOCTYPE[ \t\n][^<>\[]*>)?[ \t\n]*(?=<plist[ \t\n>])")
_ENCODING = re.compile(r"""encoding[ \t\n]*=[ \t\n]*(["'])([^"'<>]*)\1""")
_ENTITY = re.compile(r"&(?!(?:amp|lt|gt|quot|apos);)")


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
    A readable item's fingerprint is `<sha256 of the bytes>:<16 hex of what it starts>`, so a re-pointed link is seen.
    `program_location` is `unknown` unless the guard found the program's file. `inline` is true for an interpreter
    without a stored script: such an item has no text to join with.
    """
    path: str
    scope: str
    fingerprint: str
    readable: bool
    label: str | None
    program: str | None
    script: str | None
    program_location: str = "unknown"
    inline: bool = False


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


class _Unique(dict):
    """A plist dictionary that refuses a duplicate key: two readers may keep different copies of it."""

    def __setitem__(self, key: object, value: object) -> None:
        if key in self:
            raise ValueError("duplicate key")
        super().__setitem__(key, value)


def _xml(data: bytes) -> object:
    """An XML plist inside the subset, or None. What follows the first `</plist>` is ignored."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return None
    if "\0" in text or "\r" in text:
        return None
    prolog = _PROLOG.match(text)
    if prolog is None:
        return None
    declaration = prolog["decl"]
    if declaration is not None and "encoding" in declaration:
        named = _ENCODING.search(declaration)
        if named is None or named[2].lower() != "utf-8":
            return None
    end = text.find(_END, prolog.end())
    if end < 0:
        return None
    document = text[prolog.end():end + len(_END)]
    if "<!" in document or "<?" in document or _ENTITY.search(document):
        return None
    body = text[prolog.end("lead"):end + len(_END)].encode("utf-8")
    return plistlib.loads(body, fmt=plistlib.FMT_XML, dict_type=_Unique)


def _binary(data: bytes) -> object:
    """A binary plist inside the subset, or None: the top level's keys are text without a control character."""
    top = plistlib.loads(data, fmt=plistlib.FMT_BINARY, dict_type=_Unique)
    if isinstance(top, dict) and not all(isinstance(key, str) and not _CONTROL.search(key) for key in top):
        return None
    return top


def _clean(value: object) -> bool:
    return isinstance(value, str) and not _CONTROL.search(value)


def _parse(data: bytes) -> tuple[str | None, str | None, list[str] | None] | None:
    """(Label, Program, ProgramArguments) when the bytes are inside the subset, else None. One parse; never raises."""
    try:
        top = _binary(data) if data.startswith(b"bplist00") else _xml(data)
    except Exception:                        # plistlib raises many kinds, and deep nesting raises RecursionError
        return None
    if not isinstance(top, dict):
        return None
    label, program, arguments = top.get("Label"), top.get("Program"), top.get("ProgramArguments")
    if label is not None and not _clean(label):
        return None
    if program is not None and not _clean(program):
        return None
    if arguments is not None and not (isinstance(arguments, list) and all(_clean(a) for a in arguments)):
        return None
    return label, program, arguments


def _stored_program(program: str, guard: safety.Guard) -> tuple[str, str]:
    """(text, location). An absolute path with links followed where the guard allows; its location only when the
    guard found the file. Else its hint, or other text as it is, with the location `unknown`."""
    if not program.startswith("/"):
        return _text(program), "unknown"
    try:
        real = _text(str(guard.resolve(Path(program), must_exist=True)))
        return real, guard.location_class(real)
    except safety.Refused as refused:
        if refused.reason != "missing":
            return _text(safety.canonical_hint(program)), "unknown"
    try:
        return _text(str(guard.resolve(Path(program)))), "unknown"
    except safety.Refused:
        return _text(safety.canonical_hint(program)), "unknown"


def _script(found: str | None, guard: safety.Guard) -> str | None:
    """A claimed script as the executions organ stores it: resolved when its file is there, its hint when it lies in
    a guarded folder and has a script extension, else None. Inline code or a token never reaches the event."""
    if found is None or not found.startswith("/") or "\0" in found \
            or len(found.encode("utf-8", "surrogatepass")) > safety.MAX_PATH:
        return None
    try:
        return _text(str(guard.resolve(Path(found), must_exist=True)))
    except safety.Refused as refused:
        if refused.reason == "guarded" and found.rsplit("/", 1)[-1].lower().endswith(SCRIPT_EXTS):
            return _text(safety.canonical_hint(found))
    return None


def _fingerprint(digest: str, program: str | None, script: str | None, location: str) -> str:
    starts = "\0".join([program or "", script or "", location]).encode("utf-8")
    return f"{digest}:{hashlib.sha256(starts).hexdigest()[:16]}"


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
    stored, location, script, inline = None, "unknown", None, False
    if raw is not None:
        stored, location = _stored_program(raw, guard)
        family = interpreter_family(raw.rsplit("/", 1)[-1]) or interpreter_family(stored.rsplit("/", 1)[-1])
        if family is not None:
            script = _script(script_argument(family, arguments or []), guard)
            inline = script is None
    return Item(text, scope, _fingerprint(digest, stored, script, location), True,
                _text(label) if label is not None else None, stored, script, location, inline)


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
            "script": item.script, "inline": item.inline})

    @staticmethod
    def _failure(now: int, scope: str, why: str) -> Event:
        return Event(now, "organ_failure", ORGAN, {"why": why, "scope": scope})

    def snapshot(self) -> dict[str, str]:
        """Plist path to fingerprint, for the store (Decision 7)."""
        return dict(self._known)
