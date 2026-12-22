"""Replay of the record under a rule set, day summaries, and the bar an acting stage must reach first.

The observer and a replay use one engine and start it through `evidence.warmed`, so replay equals live by construction
(Decision 1): the observer with `Store.tail`, a replay from a moment with `Store.warmup`, which cuts by time. A replay
begins no earlier than the first moment for which the record still holds everything the engine needs (`start`), and
from there on applies every event in the order it was stored: the rules the observer used then give the verdicts it
stored. Nothing here writes, or reads a file of its own.

A value of the record that can be no time or no number raises `ValueError`: a damaged value is not an absent one.
"""

from __future__ import annotations

import calendar
import contextlib
import re
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType

from . import BASELINE_DAYS, evidence
from .evidence import Verdict
from .rules import Rules
from .store import Store

DAY = 86_400
WEEK_DAYS = 7
MAX_ALERTS_A_DAY = 3
MAX_ACTS_A_WEEK = 1
_YEARS_1_TO_9999 = (-62_135_596_800, 253_402_300_799)
_WHOLE = re.compile(r"-?[0-9]+", re.ASCII)


# --- times and numbers of the record ---------------------------------------------------------------------------------

def utc(ts: int) -> time.struct_time:
    """A stamp as a UTC time. `ValueError` for one outside the years 1 to 9999, on every system alike."""
    first, last = _YEARS_1_TO_9999
    if not first <= ts <= last:
        raise ValueError("a stamp that fits no clock")
    return time.gmtime(ts)


def day_of(ts: int) -> str:
    at = utc(ts)
    return f"{at.tm_year:04d}-{at.tm_mon:02d}-{at.tm_mday:02d}"


def stored_number(store: Store, key: str) -> int | None:
    """The whole number in the record's meta row `key`; None when there is no such row. One that cannot be read is a
    `ValueError`, and is counted in `Store.bad_rows` as the store counts what is not UTF-8."""
    unread = store.bad_rows
    text = store.meta_get(key)
    if text is None and store.bad_rows == unread:
        return None
    with contextlib.suppress(ValueError):                  # int() refuses thousands of digits
        if text is not None and _WHOLE.fullmatch(text):
            return int(text)
    store.bad_rows = unread + 1
    raise ValueError(f"the record's {key} is no whole number")


def pruned_before(store: Store) -> int | None:
    """The last prune's cutoff: every event stamped from there on is still in the record. None before any prune."""
    return stored_number(store, "pruned_before")


# --- the baseline ----------------------------------------------------------------------------------------------------

def baseline_day(started: int, ts: int) -> int | None:
    """Which of the first BASELINE_DAYS UTC days of a record that began at `started` the time `ts` lies on, from 1; a
    time before the record began counts as the first. None after them: only such days are judged."""
    index = ts // DAY - started // DAY
    return max(index, 0) + 1 if index < BASELINE_DAYS else None


# --- replay ----------------------------------------------------------------------------------------------------------

def earliest(store: Store, rules: Rules, since: int | None = None) -> int | None:
    """The first moment from `since` on for which the record holds everything the engine needs. A prune deletes the
    events before its cutoff, and an engine needs one window of them. None for a record without an event or a prune."""
    cutoff = pruned_before(store)
    first = cutoff + rules.window if cutoff is not None else store.first_ts()
    return first if first is None or since is None else max(first, since)


def start(store: Store, rules: Rules, since: int | None = None) -> int | None:
    """Where a replay begins: at `earliest`. None when the record holds no event at or after it."""
    at = earliest(store, rules, since)
    if at is None:
        return None
    with contextlib.closing(store.events(since=at)) as events:
        return at if next(events, None) is not None else None


@dataclass(frozen=True)
class Outcome:
    """One replay: where it began, its verdicts in the order they arose, what `judged` counts, and how many rows of
    the record it had to leave out because they could not be read."""
    start: int | None
    verdicts: list[Verdict]
    judged: tuple[int, int]
    unread: int


def run(store: Store, rules: Rules, since: int | None = None) -> Outcome:
    """Replay the record under `rules` once."""
    unread = store.bad_rows
    at, started = start(store, rules, since), store.started()
    if at is None:
        return Outcome(None, [], (0, 0), store.bad_rows - unread)
    unread = store.bad_rows                                # what `start` looked at is read again
    engine = evidence.warmed(rules, *store.warmup(at, rules.window))
    verdicts: list[Verdict] = []
    days: set[int] = set()
    with contextlib.closing(store.events(since=at)) as events:
        for event in events:
            verdicts.extend(engine.apply(event).verdicts)
            if event.ts // DAY not in days:
                utc(event.ts)                              # a stamp that fits no clock is no day
                days.add(event.ts // DAY)
    counted = {day for day in days if started is not None and baseline_day(started, day * DAY) is None}
    alerted = counted & {verdict.ts // DAY for verdict in verdicts}
    return Outcome(at, verdicts, (len(counted), len(alerted)), store.bad_rows - unread)


def replay(store: Store, rules: Rules, since: int | None = None) -> list[Verdict]:
    """The verdicts `rules` give from `start` on, in the order they arise."""
    return run(store, rules, since).verdicts


def judged(store: Store, rules: Rules, since: int | None = None) -> tuple[int, int]:
    """How many UTC days after the baseline, from `start` on, hold an event, and how many of these a verdict (one that
    would act alerts too). A day the observer was down holds none: nothing can be said about it."""
    return run(store, rules, since).judged


# --- days and the bar ------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class DaySummary:
    """One UTC day: distinct subjects per subject kind that would alert (acting ones included) and would act, and the
    acting subjects themselves."""
    day: str
    baseline: bool
    alerts: Mapping[str, int]
    acts: Mapping[str, int]
    acting: frozenset[str]

    def __post_init__(self) -> None:
        object.__setattr__(self, "alerts", MappingProxyType(dict(self.alerts)))
        object.__setattr__(self, "acts", MappingProxyType(dict(self.acts)))


def subject_kind(subject: str) -> str:
    return subject.partition(":")[0] or "unknown"


def _by_kind(subjects: set[str]) -> dict[str, int]:
    kinds = [subject_kind(subject) for subject in subjects]
    return {kind: kinds.count(kind) for kind in sorted(set(kinds))}


def summary(verdicts: Sequence[Verdict], started: int) -> list[DaySummary]:
    """One entry per UTC day that has a verdict, oldest first, for a record that began at `started`. A subject counts
    once a day, however many verdicts it has; one that would act counts in both."""
    alerting: dict[int, set[str]] = {}
    acting: dict[int, set[str]] = {}
    for verdict in verdicts:
        alerting.setdefault(verdict.ts // DAY, set()).add(verdict.subject)
        if verdict.verdict == "would_act":
            acting.setdefault(verdict.ts // DAY, set()).add(verdict.subject)
    return [DaySummary(day_of(day * DAY), baseline_day(started, day * DAY) is not None, _by_kind(alerting[day]),
                       _by_kind(acting.get(day, set())), frozenset(acting.get(day, set())))
            for day in sorted(alerting)]


def _utc_day(day: str) -> int:
    return calendar.timegm(time.strptime(day, "%Y-%m-%d")) // DAY


def meets_bar(days: Sequence[DaySummary], judged: tuple[int, int]) -> tuple[bool, str]:
    """Over the days after the baseline: at most MAX_ALERTS_A_DAY alerting subjects on every day, and at most
    MAX_ACTS_A_WEEK acting subjects in every WEEK_DAYS consecutive days. `judged` is what the function of that name
    counts: without a judged day nothing is claimed. The text goes on after "the bar"."""
    total, alerted = judged
    if not total:
        return False, f"cannot be judged yet: the replay holds no event from after the record's first {BASELINE_DAYS} days"
    basis = f"{total} {'day' if total == 1 else 'days'} judged, {alerted} with verdicts"
    counted = sorted(((_utc_day(d.day), d) for d in days if not d.baseline), key=lambda pair: pair[0])
    for number, day in counted:
        alerts = sum(day.alerts.values())
        if alerts > MAX_ALERTS_A_DAY:
            return False, f"is not met: {alerts} would alert on {day.day} (at most {MAX_ALERTS_A_DAY} a day); {basis}"
        acting = frozenset().union(*(d.acting for n, d in counted if number <= n < number + WEEK_DAYS))
        if day.acting and len(acting) > MAX_ACTS_A_WEEK:
            last = day_of((number + WEEK_DAYS - 1) * DAY)
            return False, f"is not met: {len(acting)} would act from {day.day} to {last} (at most {MAX_ACTS_A_WEEK} a" \
                          f" week); {basis}"
    return True, f"is met: {basis}"
