"""The sign-in organ: who signed in to this Mac, on which terminal, from where.

It reads `last -n 50` in the C locale through `safety.run_tool` and reports each sign-in once, across restarts
(Decision 7). A session's line changes when it ends; the sign-in's own part (user, tty, source, start time as
printed) does not, so the end of a session is not a second sign-in.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping
from dataclasses import dataclass

from tesseract_gate.sense import safety
from tesseract_gate.sense.model import Event

LAST_ARGS = ("-n", "50")
LAST_ENV = {"LC_ALL": "C", "PATH": "/usr/bin:/bin"}
ORGAN = "organ:signins"
NOT_SIGNINS = ("reboot", "shutdown")

_WHEN = re.compile(r"(?:^|\s)((?:Mon|Tue|Wed|Thu|Fri|Sat|Sun) (?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)"
                   r" [ 0-9][0-9] [0-9]{2}:[0-9]{2})(?=\s|$)", re.ASCII)


@dataclass(frozen=True)
class SignIn:
    """One sign-in as `last` prints it. `source` is the host column, or "local" when it is empty."""
    user: str
    tty: str
    source: str
    when: str


def parse_last(text: str) -> list[SignIn]:
    """The sign-ins in C-locale `last` output, in its order.

    A line is `user tty [host] start ...`; the start is found by its shape, so a user name wider than its column
    does not matter. `reboot` and `shutdown` lines, the `wtmp begins` line and lines of any other shape are passed
    over. This never raises.
    """
    found: list[SignIn] = []
    for line in text.splitlines():
        if line.startswith("wtmp begins"):
            continue
        match = _WHEN.search(line)
        if match is None:
            continue
        fields = line[:match.start(1)].split()
        if len(fields) not in (2, 3) or fields[0] in NOT_SIGNINS:
            continue
        source = fields[2] if len(fields) == 3 else "local"
        found.append(SignIn(fields[0], fields[1], source, match.group(1)))
    return found


def key(signin: SignIn) -> str:
    """The SHA-256 of the sign-in's own part: what says it was already reported."""
    text = "\0".join((signin.user, signin.tty, signin.source, signin.when))
    return hashlib.sha256(text.encode("utf-8", "backslashreplace")).hexdigest()


def _subject(signin: SignIn) -> str:
    return f"signin:{signin.user}@{signin.source}"


class SigninOrgan:
    """Reports each sign-in in `last`'s listing once. It remembers only the sign-ins of the latest listing."""

    def __init__(self, previous: Mapping[str, str]) -> None:
        self._seen = dict(previous)

    def poll(self, now: int) -> list[Event]:
        code, out = safety.run_tool("last", list(LAST_ARGS), env=dict(LAST_ENV))
        if code != 0:
            why = "last did not run" if code < 0 else f"last exited with status {code}"
            return [Event(now, "organ_failure", ORGAN, {"why": why})]
        listed: dict[str, str] = {}
        events = []
        for signin in parse_last(out.decode("utf-8", "backslashreplace")):
            k = key(signin)
            if k in listed:
                continue
            listed[k] = _subject(signin)
            if k not in self._seen:
                events.append(Event(now, "signin", listed[k], {"tty": signin.tty, "when": signin.when}))
        self._seen = listed
        return events

    def snapshot(self) -> dict[str, str]:
        return dict(self._seen)
