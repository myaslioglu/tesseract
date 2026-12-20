"""Evidence on subjects: facts drawn from events, a window per subject, scores and draft verdicts.

The engine is pure. Its only clock is the events' own `ts`; it reads no file and no system clock, so the observer
and a replay of the record (`gate sense eval`) give the same verdicts for the same events. Facts of one subject are
a set: two weak observations of the same program add up, and the same fact seen twice counts once.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from . import WINDOW
from .model import CLASSES, LOCATIONS, Event
from .rules import Rules
from .safety import join_key

VERDICTS = ("would_alert", "would_act")
SWEEP_EVERY = 3600
EXEC_PREFIX = "program:exec:"
QUIET_CLASSES = ("platform", "team")
NEW_CODE_CLASSES = ("local", "unsigned")
LOUD_LOCATIONS = ("downloads", "temporary", "user_writable", "volume", "unknown")
SUBJECT_KIND = {"exec_start": "program", "connection": "program", "startup_item": "startup", "signin": "signin",
                "gate_file": "gatefile"}


@dataclass(frozen=True)
class Verdict:
    ts: int
    subject: str
    score: int
    verdict: str
    facts: tuple[str, ...]


@dataclass(frozen=True)
class Applied:
    """The verdicts an event raised, and the `(key, kind)` pairs it touched: subject, script, destination."""
    verdicts: tuple[Verdict, ...]
    keys: tuple[tuple[str, str], ...]


NOTHING = Applied((), ())


def score(facts: frozenset[str], rules: Rules) -> int:
    return sum(rules.weights.get(fact, 0) for fact in facts)


def _subject_ok(subject: object, kind: str) -> bool:
    if not isinstance(subject, str):
        return False
    prefix, sep, rest = subject.partition(":")
    return bool(sep) and prefix == kind and bool(rest)


def _choice(value: object, allowed: tuple[str, ...]) -> str:
    """A closed-set attribute; anything missing, mistyped or unrecognised is `unknown`, never a quiet value."""
    return value if isinstance(value, str) and value in allowed else "unknown"


class Engine:
    """Turns events, in time order, into facts on subjects and verdicts when a subject's level rises."""

    def __init__(self, rules: Rules, seen: Mapping[str, int] | None = None,
                 programs: Mapping[str, str] | None = None) -> None:
        self._rules = rules
        self._known = frozenset(seen or ())
        self._applied: set[str] = set()
        self._windows: dict[str, dict[str, int]] = {}      # subject -> fact -> time it (last) joined
        self._levels: dict[str, int] = {}                  # subject -> level last reported (1 alert, 2 act)
        self._item_program: dict[str, str] = {}            # startup subject -> join key of its program
        self._program_items: dict[str, set[str]] = {}      # join key -> startup subjects
        self._now: int | None = None
        self._swept: int | None = None
        for key, item in (programs or {}).items():
            if isinstance(key, str) and isinstance(item, str):
                self._join(item, join_key(key))

    # --- newness -------------------------------------------------------------------------------------------------

    def _is_new(self, key: str) -> bool:
        return key.startswith(EXEC_PREFIX) or key.startswith("dest:" + EXEC_PREFIX) or (
            key not in self._known and key not in self._applied)

    def _touch(self, keys: list[tuple[str, str]], key: str, kind: str) -> None:
        if key.startswith(EXEC_PREFIX) or key.startswith("dest:" + EXEC_PREFIX):
            return                                         # one execution: never seen again, never remembered
        self._applied.add(key)
        if (key, kind) not in keys:
            keys.append((key, kind))

    # --- the startup-program map ---------------------------------------------------------------------------------

    def _unjoin(self, item: str) -> None:
        old = self._item_program.pop(item, None)
        if old is not None:
            items = self._program_items.get(old)
            if items is not None:
                items.discard(item)
                if not items:
                    del self._program_items[old]

    def _join(self, item: str, key: str) -> None:
        self._unjoin(item)
        self._item_program[item] = key
        self._program_items.setdefault(key, set()).add(item)

    # --- the window ----------------------------------------------------------------------------------------------

    def _live(self, subject: str) -> dict[str, int]:
        window = self._windows.get(subject, {})
        for fact in [f for f, joined in window.items() if self._now - joined >= WINDOW]:
            del window[fact]
        return window

    def _level(self, value: int) -> int:
        return 2 if value >= self._rules.act_at else 1 if value >= self._rules.alert_at else 0

    def _sweep(self) -> None:
        if self._swept is not None and self._now - self._swept < SWEEP_EVERY:
            return
        self._swept = self._now
        for subject in list(self._windows):
            if not self._live(subject):
                del self._windows[subject]
                self._levels.pop(subject, None)

    # --- facts ---------------------------------------------------------------------------------------------------

    def _facts(self, kind: str, subject: str, attrs: Mapping[str, object],
               keys: list[tuple[str, str]]) -> list[tuple[str, str]]:
        """The `(subject, fact)` pairs the event gives, in the order of the facts table."""
        facts: list[tuple[str, str]] = []
        new = self._is_new(subject)
        if kind == "exec_start":
            cls = _choice(attrs.get("cls"), CLASSES)
            location = _choice(attrs.get("location"), LOCATIONS)
            if new and cls in QUIET_CLASSES:
                facts.append((subject, "new_identity"))
            if new and cls in NEW_CODE_CLASSES:
                facts.append((subject, "new_code"))
            if cls in NEW_CODE_CLASSES + ("unknown",) and location in LOUD_LOCATIONS:
                facts.append((subject, "user_writable_start"))
            self._touch(keys, subject, "program")
            script = attrs.get("script")
            if _subject_ok(script, "script"):
                if self._is_new(script):
                    facts.append((script, "new_code"))
                if _choice(attrs.get("script_location"), LOCATIONS) in LOUD_LOCATIONS:
                    facts.append((script, "user_writable_start"))
                self._touch(keys, script, "script")
            path = attrs.get("path")
            if attrs.get("launchd_child") is not False and isinstance(path, str) and path \
                    and join_key(path) in self._program_items:
                facts.append((subject, "started_by_startup"))
        elif kind == "connection":
            self._touch(keys, subject, "program")
            if attrs.get("direction") not in ("in", "loopback"):
                remote = attrs.get("remote")
                if isinstance(remote, str):
                    dest = f"dest:{subject}:{remote}"
                    if self._is_new(dest):
                        facts.append((subject, "new_destination"))
                    self._touch(keys, dest, "dest")
                else:                                      # no address to remember: counted, not remembered
                    facts.append((subject, "new_destination"))
        elif kind == "startup_item":
            change = attrs.get("change")
            if change == "removed":
                self._unjoin(subject)
            else:
                facts.append((subject, "startup_new" if change == "new" else "startup_changed"))
                program = attrs.get("program")
                if isinstance(program, str) and program.startswith("/"):
                    self._join(subject, join_key(program))
                else:
                    self._unjoin(subject)
            self._touch(keys, subject, "startup")
        elif kind == "signin":
            if new:
                facts.append((subject, "new_signin_source"))
            self._touch(keys, subject, "signin")
        elif kind == "gate_file":
            facts.append((subject, "gate_file_changed"))
            self._touch(keys, subject, "gatefile")
        return facts

    # --- applying ------------------------------------------------------------------------------------------------

    def apply(self, event: Event) -> Applied:
        ts = getattr(event, "ts", None)
        kind = getattr(event, "kind", None)
        subject = getattr(event, "subject", None)
        attrs = getattr(event, "attrs", None)
        if not isinstance(ts, int) or isinstance(ts, bool) or not isinstance(attrs, Mapping):
            return NOTHING
        expected = SUBJECT_KIND.get(kind) if isinstance(kind, str) else None
        if expected is None or not _subject_ok(subject, expected):
            return NOTHING
        # The window's clock never runs backward: an earlier ts expires nothing and shortens no window.
        self._now = ts if self._now is None else max(self._now, ts)
        keys: list[tuple[str, str]] = []
        facts = self._facts(kind, subject, attrs, keys)
        verdicts: list[Verdict] = []
        for target in dict.fromkeys(s for s, _ in facts):
            window = self._live(target)
            reported = min(self._levels.get(target, 0), self._level(score(frozenset(window), self._rules)))
            for s, fact in facts:
                if s == target:
                    window[fact] = self._now
            self._windows[target] = window
            current = frozenset(window)
            value = score(current, self._rules)
            level = self._level(value)
            if level > reported:
                verdicts.append(Verdict(ts, target, value, VERDICTS[level - 1], tuple(sorted(current))))
                reported = level
            if reported:
                self._levels[target] = reported
            else:
                self._levels.pop(target, None)
        self._sweep()
        return Applied(tuple(verdicts), tuple(keys))
