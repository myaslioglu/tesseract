"""The startup organ: what launchd starts at login and at boot, from the three folders it starts things from.

A plist in those folders is written by other programs, some of them hostile: it can be a link, a FIFO, huge, broken, or
point anywhere. launchd still loads a plist that is a link, so an item that cannot be read is reported, never skipped.
Names come only from `Guard.listdir`, bytes only from `Guard.read` (under `item_roots`), and a program's real path
only from `Guard.resolve`. When the guard does not follow a program or a script to its end, the item says so: what it
starts is not known for certain. The organ makes no file-system call of its own.

`plistlib` and the loader's own reader do not read every file alike, and the loader's reader is not safe to call (a
42-byte binary file that contains itself makes it run without end). So the organ understands only a strict subset on
which both read the same (`_xml`, `_binary`), and calls everything else "not understood", with the bytes' digest.

The cell's organs run one after another, so one slow file would stop them all: reading an item costs time linear in its
size, whatever its bytes are.
"""

from __future__ import annotations

import hashlib
import plistlib
import re
import struct
from collections.abc import Mapping
from dataclasses import dataclass
from itertools import takewhile
from pathlib import Path

from tesseract_gate.sense import safety
from tesseract_gate.sense.model import Event
from tesseract_gate.sense.organs.executions import SCRIPT_EXTS, interpreter_family, script_argument

ORGAN = "organ:startup"
SUFFIX = ".plist"       # compared through safety.norm: Apple's last published launchctl matched it without case
NOT_A_PLIST = "not_a_plist"
_MAX_NAME = 255         # characters in a file's name: macOS takes no more
_CONTROL = re.compile("[\x00-\x1f\x7f-\x9f\ud800-\udfff]")       # control characters and surrogates
# In the expressions below nothing is given up piece by piece, so matching takes each character once: a run of one kind
# of character is possessive, any other run stands in an atomic group. (Python before 3.11.5 loses its place in a
# possessive repeat of a group.)
# A comment holds no -- < > or &: what follows <!-- runs to the first --, and that must be its end. Both readers step
# over one wherever a tag may stand. Inside an element's text plistlib joins what is around it, and the loader refuses.
_COMMENT = r"<!--(?>[^<>&]*?--)>"
_GAP = rf"(?>(?:[ \t\n]++|{_COMMENT})*)"
# Before the document: an optional byte-order mark, blank space, the declaration, one DOCTYPE without < > [ inside, and
# comments, but none before the declaration. The loader takes only a space after <?xml and only the name plist after
# <!DOCTYPE. Then the opening tag, the only tag that may carry an attribute, and only this one.
_PROLOG = re.compile(rf"(?P<lead>\ufeff?[ \t\n]*+)(?P<decl><\?xml [^<>]*+(?<=\?)>)?{_GAP}"
                     rf'(?:<!DOCTYPE plist[^<>\[]*+>{_GAP})?<plist(?: version="1\.0")?>')
_ENCODING = re.compile(r"""encoding[ \t\n]*+=[ \t\n]*+(["'])([^"'<>]*+)\1""")
_ENTITY = re.compile(r"&(?!(?:amp|lt|gt|quot|apos);)")
# Between the opening and the closing tag: blank space, comments and these elements, spelled as the tools that write
# plists spell them, and two as people do: <true /> and <false />. The names are exact, because the loader takes <dict1>
# for a <dict> and plistlib steps over it. An empty key is left out, because plistlib accepts one without a value.
_PIECE = re.compile(r"[ \t\n]++|<key>[^<]++</key>|<(string|integer|real)>[^<]*+</\1>"
                    r"|<data>[A-Za-z0-9+/= \t\n]*+</data>"
                    r"|<date>[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z</date>"
                    rf"|<(?:true|false) ?/>|<(?:string|dict|array)/>|</?(?:dict|array)>|{_COMMENT}")
# The closing tag and what may follow it: text without another tag, and comments. The loader ignores that, and plistlib
# is not given it.
_TAIL = re.compile(rf"(?P<end></plist>)(?>(?:[^<]++|{_COMMENT})*)")
# Objects of a binary file whose first byte alone says how many bytes follow: false, true, numbers, dates.
_FIXED = {0x08: 0, 0x09: 0, 0x10: 1, 0x11: 2, 0x12: 4, 0x13: 8, 0x14: 16, 0x22: 4, 0x23: 8, 0x33: 8}
# node tries these endings when no file has its script's name, and the executions organ tries them with it. bun and deno
# may try others, and there it does not follow them: that no file has the name does not say that nothing runs.
_NODE_ENDINGS = ("", ".js", ".mjs", ".cjs")
_LOOK_FURTHER = ("bun", "deno")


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
    Any other item's fingerprint is `<sha256 of the bytes>:<16 hex of what it starts>`, so a re-pointed link is seen.
    `program_location` is `unknown` unless the guard found the program's file, and also while the script that the item
    names does not exist yet: so its coming is a change. `inline` is true for an interpreter without a stored script:
    such an item has no text to join with. `followed` is false when the guard refused to follow the program or the
    script to its end, for any reason but a name that does not exist yet. A path that is guarded as text is then taken
    at its word, because the cell may not look there. For any other path `unfollowed` is the guard's reason: the item
    keeps its names and is not `readable`.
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
    followed: bool = True
    unfollowed: str | None = None


def why_of(fingerprint: str) -> str | None:
    """The reason in an `unreadable:<why>[:<sha256>]` fingerprint; None for any other fingerprint."""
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
    """A plist dictionary that refuses a duplicate key: two readers may keep different copies of it. It also refuses a
    key that is not text: a binary file can hold numbers that share one hash, and each would be compared with all."""

    def __setitem__(self, key: object, value: object) -> None:
        if not isinstance(key, str) or key in self:
            raise ValueError("a duplicate key, or one that is not text")
        super().__setitem__(key, value)


def _xml(data: bytes) -> object:
    """An XML plist inside the subset, or None."""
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
    at = prolog.end()
    while piece := _PIECE.match(text, at):       # each piece starts where the last one ended
        at = piece.end()
    tail = _TAIL.fullmatch(text, at)
    if tail is None or _ENTITY.search(text, prolog.end(), at):
        return None
    body = text[prolog.end("lead"):tail.end("end")].encode("utf-8")
    return plistlib.loads(body, fmt=plistlib.FMT_XML, dict_type=_Unique)


def _laid_out(data: bytes) -> bool:
    """Whether a binary file is laid out as the tools lay it out: its objects one after another in the table's order,
    each of a kind they write, then the table, then the trailer; and one tree (`_one_tree`). On other files the two
    readers differ: the loader takes a length of 16 bytes, which plistlib reads as 0, and drops a text's byte-order
    mark. Here no byte has two owners, so plistlib's work is linear: a loose table could name one long text a hundred
    thousand times, and it copies each."""
    head, offset_size, ref_size, count, top, table = struct.unpack(">6sBBQQQ", data[-32:])
    if any(head) or table + count * offset_size + 32 != len(data):
        return False
    widths = {0x40: 1, 0x50: 1, 0x60: 2, 0xA0: ref_size, 0xD0: 2 * ref_size}     # data, texts, lists, dictionaries
    at = 8
    holders: dict[int, range] = {}               # a list or dictionary that holds something: where its references lie
    for number, entry in enumerate(range(table, len(data) - 32, offset_size)):
        if at >= table or int.from_bytes(data[entry:entry + offset_size], "big") != at:
            return False
        first = data[at]
        kind, length, at = first & 0xF0, first & 0x0F, at + 1
        if first in _FIXED:
            at += _FIXED[first]
            continue
        if kind not in widths:
            return False
        if length == 0x0F:                       # the length follows, as a number of 1, 2, 4 or 8 bytes
            if not 0x10 <= data[at] <= 0x13:
                return False
            size = _FIXED[data[at]]
            length, at = int.from_bytes(data[at + 1:at + 1 + size], "big"), at + 1 + size
        if kind == 0x60 and data[at:at + 2] in (b"\xfe\xff", b"\xff\xfe"):
            return False
        start, at = at, at + length * widths[kind]
        if length and kind in (0xA0, 0xD0):
            holders[number] = range(start, at, ref_size)
    return at == table and _one_tree(data, top, holders, ref_size)


def _one_tree(data: bytes, top: int, holders: Mapping[int, range], ref_size: int) -> bool:
    """Whether the top object leads to every list and dictionary that holds something, to each by exactly one way.
    plistlib reads a file that holds itself; the loader's reader never comes back from it, and whether it looks at a
    list that nobody names cannot be tried safely. An object that holds nothing may be named many times or by nobody:
    plutil writes a boolean or an empty list once for each use, and names only the first."""
    reached, waiting = {top}, [top]
    while waiting:                               # each is opened once
        for at in holders.get(waiting.pop(), ()):
            named = int.from_bytes(data[at:at + ref_size], "big")
            if named in holders:
                if named in reached:
                    return False
                reached.add(named)
                waiting.append(named)
    return holders.keys() <= reached


def _binary(data: bytes) -> object:
    """A binary plist inside the subset, or None: laid out as the tools lay it out, and no control character in the top
    level's keys."""
    if not _laid_out(data):
        return None
    top = plistlib.loads(data, fmt=plistlib.FMT_BINARY, dict_type=_Unique)
    if not isinstance(top, dict) or any(_CONTROL.search(key) for key in top):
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
    if arguments is not None:
        if not isinstance(arguments, list) or not all(isinstance(a, str) for a in arguments):
            return None
        # a binary file can name one long text as a million arguments; the kernel takes a megabyte of them at most
        if sum(map(len, arguments)) > safety.MAX_READ or not all(map(_clean, arguments)):
            return None
    return label, program, arguments


def _stored_program(program: str, guard: safety.Guard) -> tuple[str, str, str | None]:
    """(text, location, refused). An absolute path with links followed where the guard allows; its location only when
    the guard found the file. Else its hint, or other text as it is, with the location `unknown`. `refused` is the
    guard's reason for leaving the path before its end; None when a name on it does not exist yet."""
    if not program.startswith("/"):
        return _text(program), "unknown", None
    try:
        real = _text(str(guard.resolve(Path(program), must_exist=True)))
        return real, guard.location_class(real), None
    except safety.Refused as refused:
        if refused.reason != "missing":
            return _text(safety.canonical_hint(program)), "unknown", refused.reason
    return _not_there(program, guard), "unknown", None


def _not_there(path: str, guard: safety.Guard) -> str:
    """The text of an absolute path that does not exist yet: with links followed as far as they lead, else its hint."""
    try:
        return _text(str(guard.resolve(Path(path))))
    except safety.Refused:
        return _text(safety.canonical_hint(path))


def _script(claim: str | None, family: str, arguments: list[str],
            guard: safety.Guard) -> tuple[str | None, str | None, bool]:
    """(text, refused, missing). A claimed script as the executions organ stores it: resolved when its file is there,
    its hint when the guard refuses it as guarded and it has a script extension. A `missing` one is stored as a program
    is, if it is the script for certain: behind a long option, which the tables may not know, it could be that option's
    value, and there it needs a script extension. Anything else is None: inline code or a token never reaches the event.
    `refused` as for a program."""
    if claim is None or not claim.startswith("/") or "\0" in claim \
            or len(claim.encode("utf-8", "surrogatepass")) > safety.MAX_PATH:
        return None, None, False
    for ending in _NODE_ENDINGS if family == "node" else ("",):
        path = claim + ending
        try:
            return _text(str(guard.resolve(Path(path), must_exist=True))), None, False
        except safety.Refused as refused:
            if refused.reason != "missing":
                named = refused.reason == "guarded" and path.lower().endswith(SCRIPT_EXTS)
                return _text(safety.canonical_hint(path)) if named else None, refused.reason, False
    before = takewhile(lambda argument: argument != claim, arguments[1:])
    certain = claim.lower().endswith(SCRIPT_EXTS) or not any(argument.startswith("--") for argument in before)
    if family in _LOOK_FURTHER or not certain:
        return None, None, False
    return _not_there(claim, guard), None, True


def _family(program: str) -> str | None:
    """The interpreter family of a program's name. `interpreter_family` costs quadratic time on a long name, so it is
    asked only for one that a file can have."""
    name = program.rsplit("/", 1)[-1]
    return interpreter_family(name) if len(name) <= _MAX_NAME else None


def _fingerprint(digest: str, program: str | None, script: str | None, location: str, *refused: str | None) -> str:
    """What the item starts is told by its names, the location, and the guard's reasons for not following the program
    and the script. An item that was followed has none, and keeps the value it had before they were covered."""
    starts = [program or "", script or "", location]
    if any(refused):
        starts += [why or "" for why in refused]
    covered = "\0".join(starts).encode("utf-8")
    return f"{digest}:{hashlib.sha256(covered).hexdigest()[:16]}"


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
    claim = program_refused = script_refused = None
    if raw is not None:
        stored, location, program_refused = _stored_program(raw, guard)
        family = _family(raw) or _family(stored)
        if family is not None:
            claim = script_argument(family, arguments or [])
            script, script_refused, missing = _script(claim, family, arguments or [], guard)
            inline = script is None
            if missing:
                location = "unknown"
    unfollowed = None                                # the first reason that is not about a path guarded as text
    for given, why in ((raw, program_refused), (claim, script_refused)):
        if why is not None and unfollowed is None and not guard.lexically_guarded(given):
            unfollowed = why
    return Item(text, scope, _fingerprint(digest, stored, script, location, program_refused, script_refused),
                unfollowed is None, _text(label) if label is not None else None, stored, script, location, inline,
                program_refused is None and script_refused is None, unfollowed)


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
        why = why_of(item.fingerprint) if item.unfollowed is None else f"unfollowed:{item.unfollowed}"
        return Event(now, "startup_item", f"startup:{item.path}", {
            "change": change, "scope": item.scope, "readable": item.readable, "why": why, "label": item.label,
            "program": item.program, "program_location": item.program_location, "script": item.script,
            "inline": item.inline, "followed": item.followed})

    @staticmethod
    def _failure(now: int, scope: str, why: str) -> Event:
        return Event(now, "organ_failure", ORGAN, {"why": why, "scope": scope})

    def snapshot(self) -> dict[str, str]:
        """Plist path to fingerprint, for the store (Decision 7)."""
        return dict(self._known)
