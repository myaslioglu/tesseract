"""Evidence on subjects: facts drawn from events, a window per subject, scores and draft verdicts.

The engine is pure. Its only clock is the events' own `ts`; it reads no file and no system clock, so the observer
and a replay of the record (`gate sense eval`) give the same verdicts for the same events. Facts of one subject are
a set: two weak observations of the same program add up, and the same fact seen twice counts once.

The engine's time moves by the forward steps between applied events. An event stamped earlier moves nothing and
expires nothing; one stamped ahead moves time once, and time goes on from the next event's own step.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from .model import CLASSES, LOCATIONS, Event
from .rules import Rules
from .safety import join_key

VERDICTS = ("would_alert", "would_act")
SWEEP_EVERY = 3600
EXEC_PREFIX = "program:exec:"
QUIET_CLASSES = ("platform", "team")
NEW_CODE_CLASSES = ("local", "unsigned", "unknown")
LOUD_LOCATIONS = ("downloads", "temporary", "user_writable", "volume", "unknown")
SUBJECT_KINDS = {"exec_start": ("program",), "connection": ("program", "script"), "startup_item": ("startup",),
                 "signin": ("signin",), "gate_file": ("gatefile",)}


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


def _subject_kind(subject: object, kinds: tuple[str, ...]) -> str | None:
    """The subject's kind (the text before its first colon) when it is one of `kinds` and names something."""
    if not isinstance(subject, str):
        return None
    prefix, sep, rest = subject.partition(":")
    return prefix if sep and rest and prefix in kinds else None


def _choice(value: object, allowed: tuple[str, ...]) -> str:
    """A closed-set attribute; anything missing, mistyped or unrecognised is `unknown`, never a quiet value."""
    return value if isinstance(value, str) and value in allowed else "unknown"


def _text(value: object) -> str | None:
    return value if isinstance(value, str) and value else None


def _one_execution(key: str) -> bool:
    return key.startswith(EXEC_PREFIX) or key.startswith("dest:" + EXEC_PREFIX)


class Engine:
    """Turns events, in the order they are stored, into facts on subjects and verdicts when a level rises.

    It starts with nothing but the keys already seen. The startup map and the windows are built from applied
    events only: `warmed` builds an engine that has applied the older startup events and the last window.
    """

    def __init__(self, rules: Rules, seen: Mapping[str, int] | None = None) -> None:
        self._rules = rules
        self._known = frozenset(seen or ())
        self._applied: set[str] = set()                    # keys first touched by this engine
        self._windows: dict[str, dict[str, int]] = {}      # subject -> fact -> time it (last) joined
        self._item_program: dict[str, str] = {}            # startup subject -> join key of what it starts
        self._program_items: dict[str, set[str]] = {}      # join key -> startup subjects
        self._launchd: dict[str, dict[str, int]] = {}      # join key -> subject -> time launchd last started it
        self._now = 0
        self._last: int | None = None
        self._swept: int | None = None

    # --- newness -------------------------------------------------------------------------------------------------

    def _is_new(self, key: str) -> bool:
        return _one_execution(key) or (key not in self._known and key not in self._applied)

    def _touch(self, keys: list[tuple[str, str]], key: str, kind: str) -> None:
        if _one_execution(key):
            return                                         # one execution: never seen again, never remembered
        if key not in self._known:
            self._applied.add(key)
        if (key, kind) not in keys:
            keys.append((key, kind))

    # --- the startup map -----------------------------------------------------------------------------------------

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

    def _fresh(self, joined: int) -> bool:
        return self._now - joined < self._rules.window

    def _live(self, subject: str) -> dict[str, int]:
        window = self._windows.get(subject, {})
        for fact in [f for f, joined in window.items() if not self._fresh(joined)]:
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
        for key in list(self._launchd):
            starts = {s: t for s, t in self._launchd[key].items() if self._fresh(t)}
            if starts:
                self._launchd[key] = starts
            else:
                del self._launchd[key]

    # --- facts ---------------------------------------------------------------------------------------------------

    def _exec_start(self, subject: str, attrs: Mapping[str, object], facts: list, keys: list) -> None:
        exempt = attrs.get("self") is True                 # the cell's own execution: keys, never facts
        cls = _choice(attrs.get("cls"), CLASSES)
        location = _choice(attrs.get("location"), LOCATIONS)
        new = self._is_new(subject)
        if not exempt:
            if new and cls in QUIET_CLASSES:
                facts.append((subject, "new_identity", self._now))
            if new and cls in NEW_CODE_CLASSES:
                facts.append((subject, "new_code", self._now))
            if cls in NEW_CODE_CLASSES and location in LOUD_LOCATIONS:
                facts.append((subject, "user_writable_start", self._now))
        self._touch(keys, subject, "program")
        script = attrs.get("script")
        script = script if _subject_kind(script, ("script",)) else None
        if script is not None:
            if not exempt and self._is_new(script):
                facts.append((script, "new_code", self._now))
            if not exempt and _choice(attrs.get("script_location"), LOCATIONS) in LOUD_LOCATIONS:
                facts.append((script, "user_writable_start", self._now))
            self._touch(keys, script, "script")
        text = _text(attrs.get("script_path")) or _text(attrs.get("path"))
        if not exempt and attrs.get("launchd_child") is not False and text is not None:
            key, target = join_key(text), script or subject
            if key in self._program_items:
                facts.append((target, "started_by_startup", self._now))
            # The startup organ polls slower than the executions organ: its item may come later.
            self._launchd.setdefault(key, {})[target] = self._now

    def _connection(self, subject: str, kind: str, attrs: Mapping[str, object], facts: list, keys: list) -> None:
        self._touch(keys, subject, kind)
        if attrs.get("direction") in ("in", "loopback"):
            return
        remote = attrs.get("remote")
        if isinstance(remote, str):
            dest = f"dest:{subject}:{remote}"
            if self._is_new(dest):
                facts.append((subject, "new_destination", self._now))
            self._touch(keys, dest, "dest")
        else:                                              # no address to remember: counted, not remembered
            facts.append((subject, "new_destination", self._now))

    def _startup_item(self, subject: str, attrs: Mapping[str, object], facts: list, keys: list) -> None:
        change = attrs.get("change")
        if change == "removed":
            self._unjoin(subject)
        else:
            facts.append((subject, "startup_new" if change == "new" else "startup_changed", self._now))
            # An item that was not read or that runs code from inside its own file joins nothing, and one whose path was
            # not followed to its end may start something else than what it joins: that must count.
            if attrs.get("readable") is not True or attrs.get("inline") is True or attrs.get("followed") is False:
                facts.append((subject, "startup_unreadable", self._now))
            # Each event stands for the item's whole state: nothing is carried over from an earlier one, so a
            # warm-up that hands over only the item's newest event gives what one long-running engine has.
            text = _text(attrs.get("script")) or attrs.get("program")
            # Its names are known also when they were not followed. The start of a script is told by the same text, and
            # a program behind a link starts under a path of its own: there nothing joins.
            understood = attrs.get("readable") is True or attrs.get("followed") is False
            if understood and attrs.get("inline") is not True and isinstance(text, str) and text.startswith("/"):
                self._join(subject, join_key(text))
            else:                                          # not read, inline or naming no absolute path
                self._unjoin(subject)
            key = self._item_program.get(subject)
            if key is not None:
                for started, when in self._launchd.get(key, {}).items():
                    if self._fresh(when):                  # the fact dates from the start, not from the item
                        facts.append((started, "started_by_startup", when))
        self._touch(keys, subject, "startup")

    # --- applying ------------------------------------------------------------------------------------------------

    def apply(self, event: Event) -> Applied:
        ts = getattr(event, "ts", None)
        kind = getattr(event, "kind", None)
        subject = getattr(event, "subject", None)
        attrs = getattr(event, "attrs", None)
        if not isinstance(ts, int) or isinstance(ts, bool) or not isinstance(attrs, Mapping):
            return NOTHING
        kinds = SUBJECT_KINDS.get(kind) if isinstance(kind, str) else None
        subject_kind = _subject_kind(subject, kinds) if kinds else None
        if subject_kind is None:
            return NOTHING
        if self._last is not None:
            self._now += max(0, ts - self._last)
        self._last = ts
        facts: list[tuple[str, str, int]] = []
        keys: list[tuple[str, str]] = []
        if kind == "exec_start":
            self._exec_start(subject, attrs, facts, keys)
        elif kind == "connection":
            self._connection(subject, subject_kind, attrs, facts, keys)
        elif kind == "startup_item":
            self._startup_item(subject, attrs, facts, keys)
        elif kind == "signin":
            if self._is_new(subject):
                facts.append((subject, "new_signin_source", self._now))
            self._touch(keys, subject, "signin")
        else:
            facts.append((subject, "gate_file_changed", self._now))
            self._touch(keys, subject, "gatefile")
        by_subject: dict[str, list[tuple[str, int]]] = {}
        for target, fact, joined in facts:
            by_subject.setdefault(target, []).append((fact, joined))
        verdicts: list[Verdict] = []
        for target in sorted(by_subject):
            window = self._live(target)
            # Between two events a score can only fall, so the level last reported, lowered to what is left,
            # is the level of what is left.
            reported = self._level(score(frozenset(window), self._rules))
            for fact, joined in by_subject[target]:
                window[fact] = max(window.get(fact, joined), joined)
            self._windows[target] = window
            current = frozenset(window)
            value = score(current, self._rules)
            level = self._level(value)
            if level > reported:
                verdicts.append(Verdict(ts, target, value, VERDICTS[level - 1], tuple(sorted(current))))
        self._sweep()
        return Applied(tuple(verdicts), tuple(keys))


def warmed(rules: Rules, seen: Mapping[str, int] | None, old_startup_events: Iterable[Event],
           window_events: Iterable[Event]) -> Engine:
    """An engine that goes on where one engine fed everything would stand, given what the record's `warmup(at, window)`
    or `tail(window, kinds)` gives: `seen`, the keys first seen before the last window; `old_startup_events`, for each
    startup subject its newest event before it; `window_events`, the window's events in stored order. It applies the
    two sequences in that order and drops their verdicts. Of the older startup events it keeps the state and not the
    evidence, which is older than a window even where a clock that stepped back makes it look fresh. Fed the later
    events, it returns what one engine fed everything returns; the observer and replay both start here, so replay
    equals live. It asks for one event at a time and keeps none. No file is read."""
    engine = Engine(rules, seen)
    for event in old_startup_events:
        engine.apply(event)
    engine._windows.clear()                                # their state only
    for event in window_events:
        engine.apply(event)
    return engine
