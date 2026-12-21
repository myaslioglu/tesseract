"""Replay of the record under a rule set, day summaries, and the bar an acting stage must reach first.

Replay starts the engine exactly as the observer does (Decision 1): `evidence.warmed` on what `store.warmup` gives
at the replay's start, then every later event in the order it was stored. So the default rules replayed over the
whole record give the verdicts the observer stored. Nothing here writes or reads a file of its own.
"""

from __future__ import annotations

import calendar
import contextlib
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


@dataclass(frozen=True)
class DaySummary:
    """One UTC day: distinct subjects per subject kind that would alert (acting ones included) and would act."""
    day: str
    baseline: bool
    alerts: Mapping[str, int]
    acts: Mapping[str, int]

    def __post_init__(self) -> None:
        object.__setattr__(self, "alerts", MappingProxyType(dict(self.alerts)))
        object.__setattr__(self, "acts", MappingProxyType(dict(self.acts)))


def day_of(ts: int) -> str:
    return time.strftime("%Y-%m-%d", time.gmtime(ts))


def subject_kind(subject: str) -> str:
    return subject.partition(":")[0] or "unknown"


def replay(store: Store, rules: Rules, since: int | None = None) -> list[Verdict]:
    """The verdicts `rules` give from `since` (default: the record's first event) on, in the order they arise."""
    at = since if since is not None else store.first_ts()
    if at is None:
        return []
    engine = evidence.warmed(rules, *store.warmup(at, rules.window))
    verdicts: list[Verdict] = []
    with contextlib.closing(store.events(since=at)) as events:
        for event in events:
            verdicts.extend(engine.apply(event).verdicts)
    return verdicts


def summary(verdicts: Sequence[Verdict], first_ts: int) -> list[DaySummary]:
    """One entry per UTC day that has a verdict, oldest first. The first BASELINE_DAYS days, counted from the day of
    `first_ts`, are baseline. A subject counts once a day, however many verdicts it has; one that would act counts
    in both."""
    first_day = first_ts // DAY
    alerting: dict[int, dict[str, set[str]]] = {}
    acting: dict[int, dict[str, set[str]]] = {}
    for verdict in verdicts:
        number = verdict.ts // DAY
        kind = subject_kind(verdict.subject)
        alerting.setdefault(number, {}).setdefault(kind, set()).add(verdict.subject)
        if verdict.verdict == "would_act":
            acting.setdefault(number, {}).setdefault(kind, set()).add(verdict.subject)
    return [DaySummary(day_of(number * DAY), number - first_day < BASELINE_DAYS,
                       {kind: len(subjects) for kind, subjects in sorted(alerting[number].items())},
                       {kind: len(subjects) for kind, subjects in sorted(acting.get(number, {}).items())})
            for number in sorted(alerting)]


def _utc_day(day: str) -> int:
    return calendar.timegm(time.strptime(day, "%Y-%m-%d")) // DAY


def meets_bar(days: Sequence[DaySummary]) -> tuple[bool, str]:
    """Over the days after the baseline: at most MAX_ALERTS_A_DAY alerting subjects on every day, and at most
    MAX_ACTS_A_WEEK acting subjects in every WEEK_DAYS consecutive days. The text names the first day that broke it."""
    counted = sorted(((_utc_day(d.day), d) for d in days if not d.baseline), key=lambda pair: pair[0])
    for number, day in counted:
        alerts = sum(day.alerts.values())
        if alerts > MAX_ALERTS_A_DAY:
            return False, f"the bar is not met: {day.day} has {alerts} alerting subjects (at most " \
                          f"{MAX_ALERTS_A_DAY} a day)"
        acts = sum(sum(other.acts.values()) for n, other in counted if number <= n < number + WEEK_DAYS)
        if day.acts and acts > MAX_ACTS_A_WEEK:
            last = day_of((number + WEEK_DAYS - 1) * DAY)
            return False, f"the bar is not met: the week from {day.day} to {last} has {acts} acting subjects " \
                          f"(at most {MAX_ACTS_A_WEEK} a week)"
    if not counted:
        return True, "the bar is met: no day after the baseline has a verdict"
    return True, f"the bar is met: {len(counted)} day(s) after the baseline with verdicts, none over the bar"
