"""The sign-in organ: who signed in to this Mac, on which terminal, from where.

It reads `last -n 200` in the C locale and in UTC through `safety.run_tool` and reports each sign-in once, across
restarts (Decision 7). A session's line changes when it ends; the sign-in's own part (user, tty, source, start time as
printed) does not, so the end of a session is not a second sign-in. The tool prints no seconds: sign-ins that share
user, terminal, source and minute are one event.

A sign-in from a host that cannot be read is a sign-in all the same, from a source of its own: whatever text a remote
end gives for its host, the sign-in is told. Only a line whose user, terminal or start time cannot be read is not
understood: it is counted, and is an `organ_failure`.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass

from tesseract_gate.sense import safety
from tesseract_gate.sense.model import Event

LINES = 200
LAST_ARGS = ("-n", str(LINES))
LAST_ENV = {"LC_ALL": "C", "TZ": "UTC", "PATH": "/usr/bin:/bin"}
ORGAN = "organ:signins"
LOCAL = "(local)"
UNREADABLE = "(unreadable"                          # then the beginning of the SHA-256 of the host, and ")"
USER_WIDTH, TTY_WIDTH, HOST_WIDTH = 10, 8, 22        # the tool's `%-10s %-8s %-22.22s`

_WHEN = re.compile(r"(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun) (?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)"
                   r" [ 0-9][0-9] [0-9]{2}:[0-9]{2}(?= |$)", re.ASCII)
_TOKEN = re.compile(r"[^ ]+")


@dataclass(frozen=True)
class SignIn:
    """One sign-in as `last` prints it. `source` is what `_source` makes of the host column. It never holds an `@`, so
    a subject `signin:<user>@<source>` splits at its last one."""
    user: str
    tty: str
    source: str
    when: str


def _not_a_signin(line: str) -> bool:
    """Blank, `wtmp begins`, or one of the tool's `<word> time` lines (reboot, shutdown, old and new time)."""
    if not line.strip(" ") or line.startswith("wtmp begins"):
        return True
    when = _WHEN.search(line)
    if when is None:
        return False
    words = [w for w in line[:when.start()].split(" ") if w]
    return len(words) == 2 and words[1] == "time"


def _plain(text: str) -> bool:
    return bool(text) and not any(c.isspace() for c in text)


def _bytes_view(text: str) -> str:
    """One character per byte of the tool's output, as its columns count them."""
    try:
        data = text.encode("utf-8", "surrogateescape")
    except UnicodeEncodeError:
        data = text.encode("utf-8", "surrogatepass")
    return data.decode("latin-1")


def _field(view: str) -> str:
    """A field of the byte view as storable text: bytes that are not UTF-8 become escapes."""
    return view.encode("latin-1").decode("utf-8", "backslashreplace")


def _source(column: str) -> str:
    """Where a sign-in came from, by its host column in the byte view: `(local)` when that is empty, its text when it
    can be read, else `(unreadable <8 hex>)` with the beginning of the SHA-256 of its bytes. So two such hosts are two
    sources, and the same one is known when it comes again. A host cannot be read when it holds an `@`, a control
    character or white space other than a blank, when it is `(local)`, and when it begins like the other marker."""
    host = _field(column.strip(" "))
    if not host:
        return LOCAL
    if host == LOCAL or host.startswith(UNREADABLE) or any(
            c == "@" or unicodedata.category(c) == "Cc" or c.isspace() and c != " " for c in host):
        digest = hashlib.sha256(column.rstrip(" ").encode("latin-1")).hexdigest()          # without the padding
        return f"{UNREADABLE} {digest[:8]})"
    return host


def _user_and_tty(line: str) -> tuple[str, str, int] | None:
    """The first two columns of a line in the byte view, and where the host column begins. The tool pads each column to
    its width in bytes; a field wider than its column pushes the later ones right."""
    user = _TOKEN.match(line)
    if user is None:
        return None
    tty_at = max(USER_WIDTH, user.end()) + 1
    if line[user.end():tty_at] != " " * (tty_at - user.end()):
        return None
    tty = _TOKEN.match(line, tty_at)
    if tty is None:
        return None
    host_at = tty_at + max(TTY_WIDTH, len(tty.group())) + 1
    if line[tty.end():host_at] != " " * (host_at - tty.end()):
        return None
    user_text, tty_text = _field(user.group()), _field(tty.group())
    if not _plain(user_text) or not _plain(tty_text):
        return None
    return user_text, tty_text, host_at


def _signin(lines: list[str], at: int) -> tuple[SignIn | None, int]:
    """The sign-in that begins with the line at `at`, and how many lines it takes; None with one line when there is
    none. It takes more than one when its host holds a newline. The tool prints the host in exactly `HOST_WIDTH` bytes,
    whatever they are, so the halves are put together until these are there; the start time then stands in its place,
    or the line was no sign-in and the next one is read for itself."""
    line, taken = lines[at], 1
    first = _user_and_tty(line)
    if first is None:
        return None, 1
    user, tty, host_at = first
    host_end = host_at + HOST_WIDTH
    while len(line) < host_end and at + taken < len(lines):
        line += "\n" + lines[at + taken]
        taken += 1
    when = _WHEN.match(line, host_end + 1)
    if line[host_end:host_end + 1] != " " or when is None:
        return None, 1
    return SignIn(user, tty, _source(line[host_at:host_end]), when.group()), taken


def read_last(text: str) -> tuple[list[SignIn], int]:
    """The sign-ins in C-locale `last` output, in its order, and the count of lines that were not understood.

    `text` holds the tool's bytes decoded as UTF-8 with `surrogateescape`, so columns can be counted in bytes;
    each field is returned with bytes that are not UTF-8 as escapes. The listing is split at newlines only, and what a
    newline in a host split is put together again. Blank lines, `wtmp begins` and the `<word> time` lines are neither.
    This never raises.
    """
    found: list[SignIn] = []
    not_understood = 0
    lines = _bytes_view(text).split("\n")
    at = 0
    while at < len(lines):
        if _not_a_signin(lines[at]):
            at += 1
            continue
        signin, taken = _signin(lines, at)
        at += taken
        if signin is None:
            not_understood += 1
        else:
            found.append(signin)
    return found, not_understood


def parse_last(text: str) -> list[SignIn]:
    """The sign-ins in C-locale `last` output; reboot, shutdown and wtmp lines are skipped. Never raises."""
    return read_last(text)[0]


def key(signin: SignIn) -> str:
    """The SHA-256 of the sign-in's own part (the start time is UTC as printed): what says it was already reported."""
    text = "\0".join((signin.user, signin.tty, signin.source, signin.when))
    return hashlib.sha256(text.encode("utf-8", "backslashreplace")).hexdigest()


def _subject(signin: SignIn) -> str:
    return f"signin:{signin.user}@{signin.source}"


def _entry_lines(text: str) -> int:
    return sum(1 for line in text.split("\n") if line.strip() and not line.startswith("wtmp begins"))


class SigninOrgan:
    """Reports each sign-in in `last`'s listing once. It remembers only the sign-ins of the latest readable listing."""

    def __init__(self, previous: Mapping[str, str]) -> None:
        self._seen = dict(previous)

    def _failure(self, now: int, why: str) -> Event:
        return Event(now, "organ_failure", ORGAN, {"why": why})

    def poll(self, now: int) -> list[Event]:
        code, out = safety.run_tool("last", list(LAST_ARGS), env=dict(LAST_ENV))
        if code == -1 or (code == 0 and not out):
            return [self._failure(now, "last gave no answer")]
        if code < 0:
            return [self._failure(now, f"last was stopped by signal {-code}")]
        if code != 0:
            return [self._failure(now, f"last exited with status {code}")]
        text = out.decode("utf-8", "surrogateescape")
        found, not_understood = read_last(text)
        listed: dict[str, str] = {}
        events = []
        for signin in found:
            k = key(signin)
            if k in listed:
                continue
            listed[k] = _subject(signin)
            if k not in self._seen:
                events.append(Event(now, "signin", listed[k], {"tty": signin.tty, "when": signin.when}))
        if not_understood:
            events.append(self._failure(now, "last output not understood"))
        if self._seen and listed and _entry_lines(text) >= LINES and not set(listed) & set(self._seen):
            events.append(self._failure(now, "sign-ins may have been missed"))
        if listed:
            self._seen = listed
        return events

    def snapshot(self) -> dict[str, str]:
        return dict(self._seen)
