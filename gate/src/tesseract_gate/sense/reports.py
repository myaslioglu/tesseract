"""The text of `gate sense status`, `gate sense report` and `gate sense eval`: what the owner reads.

Every plain statement must be true. Time that nobody watched is never shown as quiet, what cannot be read is said and
never taken for absent, and a count counts the items of the list under it.

Every report opens the record with `Store.open_readonly`: it never creates, writes or moves anything, and makes no
file-system call of its own. A record that cannot be read raises `Unreadable` with one plain line.

How a line is written, folded and listed is `page`'s. A text from outside (a path, a name, an address, a reason) reaches
a page only through `page.quoted`; without quotes go only a name and a hash that `page.word` and `page.digest` let
through, and the time of a sign-in (`_signed_in`). Days and times are UTC.
"""

from __future__ import annotations

import calendar
import contextlib
import errno
import json
import re
import sqlite3
import time
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from tesseract_gate.home import Home

from . import BASELINE_DAYS, BUDGET, INTERVALS, RETAIN_DAYS, evaluate, page
from .evidence import EXEC_PREFIX, QUIET_CLASSES, VERDICTS, Verdict
from .model import Event
from .observer import GAP, PACES
from .organs import kernel
from .rules import Rules
from .safety import MAX_PATH
from .store import Store, StoreBroken

HOUR, DAY = 3600, 86_400
SHORT_LOOK = 600                                              # seconds: two gaps with less between them are told as one
UNREADABLE = "unreadable:"
FIRST_EVENT = "the record's first event"
_EVER = 2 ** 62                                                # later than any stamp
_DAY_TEXT = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", re.ASCII)
_WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
_SIGNED_IN = re.compile(rf"(?:{'|'.join(_WEEKDAYS)}) ({'|'.join(_MONTHS)}) ([ 0-9][0-9]) ([0-9][0-9]):([0-9][0-9])",
                        re.ASCII)
_Paths = dict[str, list[tuple[int, str]]]                     # subject -> where it was, from when on
_Gap = tuple[int | None, int]                                  # start and end; no start where it cannot be read
_FILES = ("program:", "script:sha256:")                       # subjects that stand for a file and do not name it
_NAMELESS = ("program:code:", EXEC_PREFIX, "script:sha256:")  # and those whose words tell nobody which one it is
_ORGAN_OF = {"exec_start": "executions", "exec_end": "executions", "connection": "connections",
             "startup_item": "startup", "gate_file": "self", "signin": "signins"}
_CLOCK = ("clock_back", "clock_set")
_OWN = ("gap", *_CLOCK)                                        # when nobody watched, as the observer tells it
_ITSELF = (*_OWN, "pace")                                      # and all else that it says of itself
_WHOSE_RULES = {"own": "your rules.json", "packaged": "the rules that come with the gate"}
# Why the guard did not follow a path to its end, for a path that is not in a guarded folder as it is written.
_UNFOLLOWED = {"guarded": "a link into a folder the cell does not look into", "link": "a link the cell does not follow",
               "loop": "links that lead in a circle, or too many of them",
               "bad_path": "a path the cell cannot walk to its end"}


class Unreadable(Exception):
    """The record is there but cannot be read; the text says so plainly, without paths."""


def folder_of(home: Home) -> Path:
    """`<gate home>/sense`, the folder `safety.cell_folder` creates; found here without creating anything."""
    return home.root / "sense"


def _system_count() -> int | None:
    """How many processes the kernel lists now; None where it cannot be asked (off macOS, or on failure)."""
    return len(kernel.list_pids()) or None


# --- opening ---------------------------------------------------------------------------------------------------------

def _plain(error: Exception) -> str:
    if isinstance(error, StoreBroken):
        if "newer than this code" in str(error):           # the store tells this case apart by its words only
            return "the record was written by a newer version of the gate; this version's run moves it aside"
        return "the record cannot be read as the cell's: gate sense run moves it aside and starts a new one"
    if isinstance(error, sqlite3.Error):
        return f"the record cannot be read now ({getattr(error, 'sqlite_errorname', None) or type(error).__name__})"
    if isinstance(error, OSError):
        return f"the record cannot be read: the system refused ({errno.errorcode.get(error.errno, 'error')})"
    return "the record cannot be read: a value in it is damaged"


@contextlib.contextmanager
def _opened(folder: Path) -> Iterator[Store | None]:
    """The record, read only, or None when there is none yet. What cannot be read or understood becomes `Unreadable`."""
    try:
        st = Store.open_readonly(folder)
        try:
            yield st
        finally:
            if st is not None:
                st.close()
    except (StoreBroken, sqlite3.Error, OSError, OverflowError, ValueError, TypeError, RecursionError) as error:
        raise Unreadable(_plain(error)) from None


def _no_record(folder: Path) -> list[str]:
    return ["no record yet: gate sense has not run here", f"  {page.quoted(folder)}"]


def _events(st: Store, since: int | None, until: int | None = None, kinds: Sequence[str] | None = None) -> list[Event]:
    with contextlib.closing(st.events(since, until, kinds)) as events:
        return list(events)


# --- values of the record -------------------------------------------------------------------------------------------

def _number(st: Store, key: str) -> int | None:
    """A number the observer noted, for a line that only informs: one that cannot be read is counted with the rows
    that could not be read, and nothing is said in its place."""
    with contextlib.suppress(ValueError):
        return evaluate.stored_number(st, key)
    return None


def _whole(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _text(value: object) -> str | None:
    return value if isinstance(value, str) and value else None


# --- subjects and verdicts -------------------------------------------------------------------------------------------

def describe(subject: str) -> str:
    """A subject in words."""
    kind, _, rest = subject.partition(":")
    how, _, name = rest.partition(":")
    if kind == "program" and how == "platform":
        return f"platform program {page.quoted(name)}"
    if kind == "program" and how == "team":
        team, _, name = name.partition(":")
        return f"program {page.quoted(name)} (team {page.quoted(team)})"
    if kind == "program" and how == "code":
        return f"code {page.digest(name)}"
    if kind == "program" and how == "exec":
        return f"one execution {page.quoted(name)}"
    if kind == "script" and how == "sha256":
        return f"script {page.digest(name)}"
    if kind == "script" and how == "path":
        return f"script {page.quoted(name)} (not hashed)"
    if kind == "script" and how == "claim":
        return "a script that could not be checked (its text is not stored)"
    if kind == "startup":
        return f"startup item {page.quoted(rest)}"
    if kind == "gatefile":
        return f"gate file {page.quoted(rest)}"
    if kind == "signin":
        user, separator, source = rest.rpartition("@")
        if not separator:
            return f"sign-in {page.quoted(rest)}"
        if source == "(local)" and "@" not in user:                    # the marker of an empty host column, and only it
            return f"local sign-in of {page.quoted(user)}"
        return f"sign-in of {page.quoted(user)} from {page.quoted(source)}"
    return page.quoted(subject)


def _stored_verdicts(st: Store, since: int, until: int) -> list[tuple[Verdict, str]]:
    """The verdicts the observer stored, each with the id of the rule set that made it."""
    stored = []
    for row in st.verdicts(since, until):
        facts = json.loads(row["facts"])
        verdict = Verdict(row["ts"], row["subject"], row["score"], row["verdict"], tuple(facts))
        if verdict.verdict not in VERDICTS or not _whole(verdict.ts) or not _whole(verdict.score) or \
                not all(isinstance(text, str) for text in (verdict.subject, row["rules_id"], *facts)):
            raise ValueError("a damaged verdict")
        stored.append((verdict, row["rules_id"]))
    return stored


def _acts(verdict: Verdict) -> bool:
    return verdict.verdict == "would_act"


def _strongest(verdicts: Iterable[Verdict]) -> list[Verdict]:
    """For every subject its highest verdict (acting over alerting, then by score): the acting ones first, then by
    time."""
    best: dict[str, Verdict] = {}
    for verdict in verdicts:
        old = best.get(verdict.subject)
        if old is None or (_acts(verdict), verdict.score) > (_acts(old), old.score):
            best[verdict.subject] = verdict
    return sorted(best.values(), key=lambda v: (not _acts(v), v.ts, v.subject))


def _counts(strongest: Sequence[Verdict]) -> str:
    return f"{len(strongest)} would alert, {sum(map(_acts, strongest))} of them would act"


def _paths(st: Store, subjects: Iterable[str]) -> _Paths:
    """Where each of these programs and scripts was: every path stored with a start of it, in stored order, with the
    time of that start; the same path again only lowers its time. A subject whose starts were stored without a path has
    an empty list, and one without a start in the record is not in it."""
    wanted = {subject for subject in subjects if subject.startswith(_FILES)}
    found: _Paths = {}
    if not wanted:
        return found
    with contextlib.closing(st.events(kinds=("exec_start",))) as starts:
        for start in starts:
            for subject, key in ((start.subject, "path"), (_text(start.attrs.get("script")), "script_path")):
                if subject not in wanted:
                    continue
                places, path = found.setdefault(subject, []), _text(start.attrs.get(key))
                if path is not None and places and places[-1][1] == path:
                    places[-1] = min(start.ts, places[-1][0]), path
                elif path is not None:
                    places.append((start.ts, path))
    return found


def _at(path: object) -> str:
    return f" at {page.quoted(path)}" if path else " (no path was recorded)"


def _located(subject: str, paths: _Paths, ts: int) -> str:
    """A subject in words and, for a program or a script, where its file was at that time: by the newest start stored
    that is not later, else by the oldest one known. A later place would give an earlier line another meaning."""
    if not subject.startswith(_FILES):
        return describe(subject)
    if subject not in paths:
        return f"{describe(subject)} (its path is no longer in the record)"
    places = paths[subject]
    known = [path for since, path in places if since <= ts] or [path for _, path in places[:1]]
    return describe(subject) + _at(known[-1] if known else None)


def _alerts(strongest: Iterable[Verdict], paths: _Paths) -> list[list[str]]:
    """One line for every subject that would alert or act: when, what and where it was then, and why."""
    return [[f"  {page.clock(v.ts)}  {'would act  ' if _acts(v) else 'would alert'}"
             f"  {_located(v.subject, paths, v.ts)}, score {v.score}: {', '.join(map(page.word, v.facts))}"]
            for v in strongest]


# --- the observer and the clock --------------------------------------------------------------------------------------

def _failure(event: Event) -> str:
    """An organ's failure: which organ, on what, and the reason."""
    scope, why = event.attrs.get("scope"), event.attrs.get("why")
    return f"{page.word(event.subject.partition(':')[2])}{f' ({page.word(scope)})' if scope else ''}: " \
           f"{page.quoted(why) if why else 'no reason was given'}"


@dataclass(frozen=True)
class _Behind:
    """A clock that was set back and has not come again to `last`, the time that it showed before: it may be behind. The
    cell's run by it began when it showed `began`. `surely`: it went back by more than a day, and by more than all that
    the record knows it to have jumped over: so it had not run ahead until then."""
    last: int
    began: int
    surely: bool


def _unwatched(own: Iterable[Event]) -> list[_Gap]:
    """The time that nobody watched, as (start, end), from what the observer says of itself in stored order. The start
    is None where it cannot be read.

    A clock that is set back passes the same hours again. What it passes was lived after all, or has a gap of its own:
    an older gap loses that part, and so the gap of a clock that only ran ahead goes when it is put right. The hours
    that a clock jumps over when it is set once more are not passed: one that falls back to 2001 for a minute takes
    back that minute alone.

    A Mac that was off can start with a clock that is behind by days, or in 2001, and no event says how long it was off.
    That comes out when the clock is put right. The run by the wrong clock began as long before that as it had lasted:
    from the last look by the right clock to there nobody watched, and what nobody watched in that run is put right with
    it. When the clock was put right while nobody watched, the gap that ends then would reach back to 2001. It begins at
    that last look instead."""
    past: list[_Gap] = []                                  # from before the clock was set the last time
    now: list[_Gap] = []                                   # and from since then
    begun: int | None = None                               # what it was set to
    behind: _Behind | None = None
    jumped = 0                                             # by gaps and steps of more than a day: it may be ahead by it
    for event in own:
        if event.kind not in _OWN:
            continue
        evaluate.utc(event.ts)                             # a stamp that fits no clock would touch every day
        before, by = event.attrs.get("from"), event.attrs.get("by")
        if event.kind == "gap":
            start = before if _whole(before) and before <= event.ts else None
            if start is not None and behind is not None and behind.surely and \
                    start < behind.last < event.ts - (start - behind.began):        # there was time for that run, too
                start, now, begun, behind = behind.last, [], None, None
            now.append((start, event.ts))
            if start is not None and event.ts - start > DAY:
                jumped += event.ts - start
            continue
        shown = before if event.kind == "clock_back" else event.ts - by if _whole(by) else None
        still = behind is not None and _whole(shown) and shown < behind.last
        if still and event.kind == "clock_set" and behind.began + by > behind.last - GAP:
            started = behind.began + by                    # the run's beginning by the right clock
            past += [(behind.last, started)] if started - behind.last > GAP else []
            past += [(a if a is None else a + by, b + by) for a, b in now]
            behind = None
        else:
            if begun is not None and _whole(shown):
                past = _without(past, begun, shown)
            past += now
            jumped += by if event.kind == "clock_set" and _whole(by) else 0
            if still and event.ts < behind.last:
                behind = replace(behind, began=event.ts)
            elif event.kind == "clock_back" and _whole(before):
                behind = _Behind(before, event.ts, before - event.ts > max(DAY, jumped))
            else:
                behind = None
        now, begun = [], event.ts
    return (past if begun is None else _without(past, begun, _EVER)) + now


def _without(gaps: Iterable[_Gap], begun: int, ended: int) -> list[_Gap]:
    """The gaps without the time from `begun` to `ended`. What is left of one is a gap where the observer would call it
    one."""
    left: list[_Gap] = []
    for start, end in gaps:
        if start is None or end <= begun or ended <= start:
            left.append((start, end))
        else:
            left += [(a, b) for a, b in ((start, begun), (ended, end)) if b - a > GAP]
    return left


def _joined(gaps: Iterable[_Gap]) -> list[tuple[int | None, int, str]]:
    """The gaps as a page tells them, each with what it says of the looks inside it. A Mac that sleeps wakes for some
    seconds again and again: a gap that begins less than SHORT_LOOK after the one before it goes on with that one."""
    found: list[tuple[int | None, int, int]] = []
    for start, end in gaps:
        since, until, looks = found[-1] if found else (None, 0, 0)
        if start is not None and since is not None and 0 <= start - until < SHORT_LOOK:
            found[-1] = since, end, looks + 1
        else:
            found.append((start, end, 0))
    return [(start, end, f", with {page.counted(looks, 'short look')} between" if looks else "")
            for start, end, looks in found]


def _set_from(event: Event) -> int:
    """The time a clock was set ahead from; the time it was set to, when by how much cannot be read."""
    by = event.attrs.get("by")
    return event.ts - by if _whole(by) and by > 0 else event.ts


def _set_ahead(event: Event) -> str:
    """A clock that was set ahead, in the same words on every page."""
    since = _set_from(event)
    return f"the clock was set {page.span(event.ts - since)} ahead: from {page.date(since)} to {page.when(event.ts)}" \
        if since < event.ts else "the clock was set ahead; by how much cannot be read"


def _steps_back(events: Sequence[Event]) -> list[str]:
    """The steps back of the clock, with the largest one when all of them can be read."""
    if not events:
        return []
    steps = [(event.attrs.get("from"), event.attrs.get("to")) for event in events]
    known = all(_whole(before) and _whole(after) for before, after in steps)
    most = f", by {page.span(max(before - after for before, after in steps))} at most" if known else ""
    return [f"the clock stepped back: {page.counted(len(events), 'time')}{most}"]


# --- status ----------------------------------------------------------------------------------------------------------

def status(folder: Path, now: int) -> str:
    """Is the observer alive, what has it seen, and what is wrong with the record. Reads only."""
    with _opened(folder) as st:
        return page.folded(_no_record(folder) if st is None else _status(st, now))


def _status(st: Store, now: int) -> list[str]:
    """The record can hold millions of events: they are counted, and few are read."""
    observer, midnight = _observer(st, now), now // DAY * DAY
    (events, verdicts), own = st.count(), _events(st, None, None, _OWN)
    newest: dict[str, Event] = {}                          # organ -> its newest event of the last hour, as stored
    for event in _events(st, now - HOUR, now + 1, (*_ORGAN_OF, "organ_failure")):
        newest[_ORGAN_OF.get(event.kind) or event.subject.partition(":")[2]] = event
    failing = sorted((event for event in newest.values() if event.kind == "organ_failure"), key=lambda e: e.ts)
    today = _strongest(verdict for verdict, _ in _stored_verdicts(st, midnight, midnight + DAY))
    unreadable = [f"  {what} {page.quoted(name)}: {page.word(value[len(UNREADABLE):].partition(':')[0])}"  # no digest
                  for organ, what in (("startup", "startup item"), ("self", "gate file"))
                  for name, value in sorted(st.snapshot_get(organ).items()) if value.startswith(UNREADABLE)]
    lines = [f"today (UTC): {_counts(today)}"]
    if failing:
        lines.append(f"organs whose newest event of the last hour is a failure: {len(failing)}")
        lines += [f"  {page.clock(event.ts)} UTC  {_failure(event)}" for event in failing]
    lines += _rules_and_reset(st)
    lines += _left_out_of_the_prune(st, own)
    lines += _record(st, now, events, verdicts)
    lines += _processes(st)
    lines.append(_latest_gap(own))
    lines += _steps_back([event for event in own if event.kind == "clock_back"])
    lines.append(_cost(st, now))
    if unreadable:
        lines += [f"items that cannot be read: {len(unreadable)}", *unreadable]
    return [observer, *_unread(st.bad_rows), *lines]


def _unread(rows: int) -> list[str]:
    return [f"rows of the record that could not be read: {rows} (they are missing here)"] if rows else []


def _observer(st: Store, now: int) -> str:
    """The first line: does it run. The time of a tick is noted twice a minute at most."""
    try:
        last = evaluate.stored_number(st, "last_tick")
    except ValueError:
        return "observer: the time of its last tick cannot be read"
    if last is None:
        return "observer: has not ticked yet"
    if now < last:
        return f"observer: last tick noted {page.when(last)}, {page.span(last - now)} ahead of this clock"
    runs = "running" if now - last <= GAP else "not running"
    return f"observer: {runs}, last tick noted {page.span(now - last)} ago ({page.when(last)})"


def _rules_in_use(st: Store) -> tuple[str, str]:
    """The id of the rules the cell goes by, as it noted at its last start, and in words with whose they are. Both are
    empty in a record from before it noted that."""
    whose, _, rules_id = (st.meta_get("rules_used") or "").partition(":")
    if whose not in _WHOSE_RULES or not rules_id:
        return "", ""
    return rules_id, f"{_WHOSE_RULES[whose]}, id {page.digest(rules_id)}"


def _rules_and_reset(st: Store) -> list[str]:
    (_, used), error, reset = _rules_in_use(st), st.meta_get("rules_error"), _number(st, "reset_at")
    lines = [f"rules: {used}"] if used else []
    lines += [f"rules: your rules.json could not be used: {page.quoted(error)}"] if error else []
    if reset is not None:
        lines.append(f"reset: a broken record was moved aside at {page.when(reset)} and this one begun")
    return lines


def _left_out_of_the_prune(st: Store, own: Sequence[Event]) -> list[str]:
    """While the prune still leaves out of its count what the clock was set ahead: when that was, and what it means."""
    offset = _number(st, "clock_offset")
    if not offset:
        return []
    said = next((_set_ahead(event) for event in reversed(own) if event.kind == "clock_set"), "the clock was set ahead")
    return [f"{said}; the prune leaves {page.span(offset)} out of its count, so no event is deleted before its"
            f" {RETAIN_DAYS} days"]


def _pruned(kept: evaluate.Kept) -> str:
    """From when on the record is whole, and why: the same words on every page."""
    if kept.ahead:
        return f"the record was pruned while the clock was set ahead; it is whole from {page.when(kept.since)}"
    return f"events before {page.when(kept.since)} are deleted after {RETAIN_DAYS} days"


def _record(st: Store, now: int, events: int, verdicts: int) -> list[str]:
    holds = f"record: {page.counted(events, 'event')} and {page.counted(verdicts, 'verdict')} kept," \
            f" {st.size_bytes():,} bytes"
    began = st.started()
    if began is None:
        return [f"{holds}; nothing was seen yet"]
    lines = [f"{holds}; it began {page.when(began)}"]
    with contextlib.suppress(ValueError):                  # this only informs: a row that cannot be read is counted
        kept = evaluate.kept(st, now)
        lines += [f"  {_pruned(kept)}"] if kept is not None else []
    day = evaluate.baseline_day(began, now)
    lines.append(f"baseline: day {day} of {BASELINE_DAYS}, not counted against the bar" if day is not None else
                 f"baseline: over; it was the first {BASELINE_DAYS} days from {evaluate.day_of(began)} (UTC)")
    return lines


def _processes(st: Store) -> list[str]:
    seen, system = _number(st, "last_count"), _system_count()
    if seen is None:
        return []
    return [f"processes at the last look: {seen}" + (f" (the system lists {system} now)" if system is not None else "")]


def _latest_gap(own: Iterable[Event]) -> str:
    """The latest as it was stored: a clock that ran ahead can have stamped an older one later."""
    gaps = _joined(_unwatched(own))
    if not gaps:
        return "gaps: none in the record"
    start, end, looks = gaps[-1]
    since = f"to {page.when(end)}; since when cannot be read" if start is None else \
        f"from {page.date(start)} to {page.when(end)} ({page.span(end - start)}){looks}"
    return f"gaps: {len(gaps)} in the record; the latest {since}"


def _cost(st: Store, now: int) -> str:
    """What was measured, and when; nothing that was not."""
    share, at, stretch = (_number(st, key) for key in ("cost_permille", "cost_at", "stretch"))
    slowed = f"polling slowed ×{stretch}; " if stretch is not None and stretch > 1 else ""
    if share is None or at is None:
        return f"cost: {slowed}not measured yet"
    percent = f"{share / 10:.1f}%"
    measured = f"measured at {f'{page.clock(at)} UTC' if at // DAY == now // DAY else page.when(at)}"
    if slowed:
        return f"cost: {slowed}last measured {percent}, budget {BUDGET:.0%} of one core ({measured})"
    return f"cost: {percent} of one core, {measured}"


# --- the day's report ------------------------------------------------------------------------------------------------

def day_bounds(day: str) -> tuple[int, int]:
    """The first second of a UTC day and of the next. `ValueError` for a day not written YYYY-MM-DD."""
    with contextlib.suppress(ValueError):
        if isinstance(day, str) and _DAY_TEXT.fullmatch(day):
            start = calendar.timegm(time.strptime(day, "%Y-%m-%d"))
            return start, start + DAY
    raise ValueError("a day is written YYYY-MM-DD")


@dataclass(frozen=True)
class _Day:
    """What the sections of a day's report are made from."""
    start: int
    end: int
    events: list[Event]                                    # by time
    own: list[Event]                                       # what the observer says of itself, of all days, as stored
    new: frozenset[str]                                    # the keys first seen that day
    every: bool                                            # --all: no list and no text is cut

    def of(self, kind: str) -> list[Event]:
        return [event for event in self.events if event.kind == kind]

    def is_new(self, key: str) -> bool:
        """One execution without a name is never seen again, so it is new, and what it reaches is."""
        return key in self.new or key.startswith((EXEC_PREFIX, f"dest:{EXEC_PREFIX}"))


def report(folder: Path, day: str, now: int, *, every: bool = False) -> str:
    """What was new on one UTC day, what would have alerted or acted and why, and first of all which part of the day
    nobody watched. Reads only. `ValueError` for a day not written YYYY-MM-DD."""
    start, end = day_bounds(day)
    with _opened(folder) as st:
        if st is None:
            return page.folded(_no_record(folder), every)
        events = sorted(_events(st, start, end), key=lambda event: event.ts)       # stored order, shown by time
        seen = _Day(start, end, events, _own_events(st, start, end), frozenset(st.entities_between(start, end)), every)
        top = [*_not_watched(st, seen, now), *_gaps(seen), *_clock_changes(seen), *_how_often(seen),
               *_baseline_and_reset(st, seen), *_unread(st.bad_rows), *_failures(seen),
               f"events that day: {len(events)}"]
        stored = _stored_verdicts(st, start, end)
        strongest = _strongest(verdict for verdict, _ in stored)
        paths = _paths(st, {event.subject for event in seen.of("connection")}.union(v.subject for v in strongest))
        lines = [f"gate sense report for {day} (UTC): {_counts(strongest)}", *top]
        for section in (_identities(seen), _code(seen), _scripts(seen), _destinations(seen, paths),
                        _left_out(seen, paths), _startup_items(seen), _signins(seen), _gate_files(seen)):
            lines += ["", *section] if section else []
        lines += ["", f"verdicts: {_counts(strongest)}", *_made_under(st, (rules_id for _, rules_id in stored)),
                  *page.listed(_alerts(strongest, paths), every)]
        return page.folded(lines, every)


def _own_events(st: Store, start: int, end: int) -> list[Event]:
    """What the observer says of itself in the whole record, in stored order: a gap is stamped at its end, which can be
    days after the day in question, a step back can take away what was stored before it, and a pace holds until the
    next.

    A row that cannot be read counts where it can be missing: for the day's own rows that is done, and a gap that ended
    before the day is none of its."""
    unread = st.bad_rows
    own = _events(st, None, None, _ITSELF)
    st.bad_rows = unread
    _events(st, None, start, (*_CLOCK, "pace"))
    _events(st, end, None, _OWN)
    return own


def _not_watched(st: Store, day: _Day, now: int) -> list[str]:
    """What the record cannot know of the day, right under the heading: without a line here or under `gaps`, a page of
    zeros means a day that was watched and was quiet."""
    if day.start > now:
        ahead = "; its events were stamped by a clock that ran ahead" if day.events else ""
        return [f"that day has not come yet{ahead}"]
    began, kept, seen = evaluate.began(st), evaluate.kept(st, now), st.started() is not None
    lines = []
    if began is None:
        lines += [] if st.meta_get("last_tick") is None else [
            "it is not known when the record began: it holds no event yet"]
    elif day.end <= began:
        return [f"before {'the record began' if seen else FIRST_EVENT} ({page.when(began)})"]
    elif kept is not None and day.start < kept.since:
        lines += _deleted(day, kept)
    if began is not None and day.start < began and (kept is None or kept.since < day.end):
        lines.append(f"nothing is known of that day before {page.clock(began)}: "
                     f"{'the record began then' if seen else f'{FIRST_EVENT} is from then'}")
    return lines + _after_the_last_tick(st, day, now)


def _deleted(day: _Day, kept: evaluate.Kept) -> list[str]:
    """What prunes took from the day, and what they left there: the state of a startup item, or what a start needs."""
    seconds, left = kept.since - day.start, [event for event in day.events if event.ts < kept.since]
    which = "that day" if kept.since >= day.end else \
        f"that day before {page.clock(kept.since)}" if seconds >= 60 else f"the first {seconds} s of that day"
    rest = ""
    if left:
        items = f" about {'a startup item' if len(left) == 1 else 'startup items'}" \
            if all(event.kind == "startup_item" for event in left) else ""
        rest = f"; {len(left)}{items} {'is' if len(left) == 1 else 'are'} kept"
    if kept.ahead:
        return [f"events of {which} are deleted{rest}", _pruned(kept)]
    return [f"events of {which} are deleted after {RETAIN_DAYS} days{rest}"]


def _after_the_last_tick(st: Store, day: _Day, now: int) -> list[str]:
    """A gap is stored when the observer comes back: until then only its last tick tells. An event is a sign of life
    too, for it can be newer than the noted tick. Not one that a clock stamped which ran ahead and was put right: by the
    right one that time had not come."""
    try:
        last = evaluate.stored_number(st, "last_tick")
    except ValueError:
        return ["the time of the observer's last tick cannot be read: that day may not be watched to its end"]
    if last is not None:
        evaluate.utc(last)
        if last > now + GAP:                               # by a clock that ran ahead: by the right one it was earlier
            last -= _number(st, "clock_offset") or 0
        if last > now + GAP:
            with contextlib.closing(st.events(day.end, now + 1)) as later:
                return [] if next(later, None) is not None else [
                    "the observer's last tick is stamped ahead of this clock: how long that day was watched is not"
                    " known"]
    lived = [event.ts for event in day.events
             if last is None or event.ts <= last + GAP or not _ran_ahead(day.own, event)]
    alive = max(lived if last is None else [*lived, last], default=None)
    runs = last is not None and abs(now - last) <= GAP
    if alive is None:
        return ["not watched that day; the observer has not ticked yet"]
    if alive >= day.end or runs and now >= day.end:
        return []
    if runs:
        said = f"not watched after {page.clock(alive)} yet: the day is not over, and the observer runs" \
            if alive >= day.start else "that day has just begun, and the observer runs"
    else:
        said = f"not watched after {page.clock(alive)}" if alive >= day.start else \
            f"not watched that day; the observer last ran {page.when(alive)}"
    ahead = len(day.events) - len(lived)
    if not ahead:
        return [said]
    were = "was" if ahead == 1 else "were"
    return [said, f"{page.counted(ahead, 'event')} of that day {were} stamped by a clock that ran ahead"]


def _ran_ahead(own: Iterable[Event], event: Event) -> bool:
    """Whether the clock was set back from about the time of this event, or from a later one, to before it."""
    return any(back.kind == "clock_back" and _whole(back.attrs.get("from")) and
               back.ts < event.ts <= back.attrs["from"] + GAP for back in own)


def _gaps(day: _Day) -> list[str]:
    """All that nobody watched of the day, clipped to it. No cap: this is what a page of zeros could hide."""
    found: list[_Gap] = []
    for start, end in _unwatched(day.own):
        if start is None and day.start <= end < day.end:
            found.append((start, end))
        elif start is not None and start < day.end and end > day.start:
            found.append((max(start, day.start), min(end, day.end)))
    lines = []
    for start, end, looks in _joined(sorted(found, key=lambda gap: (gap[1], gap[0] or day.start))):
        until = "24:00" if end == day.end else page.clock(end)
        if start is None:
            lines.append(f"  not watched until {until}; since when cannot be read")
        elif page.clock(start) == until:
            lines.append(f"  not watched for {end - start} s at {until}")
        else:
            lines.append(f"  not watched from {page.clock(start)} to {until}{looks}")
    return [f"gaps: {len(lines)}", *lines] if lines else []


def _clock_changes(day: _Day) -> list[str]:
    """A clock that was set ahead is no time that passed: it is told on every day it left, jumped over or reached."""
    return [_set_ahead(event) for event in day.own
            if event.kind == "clock_set" and event.ts >= day.start and _set_from(event) < day.end] + \
        _steps_back(day.of("clock_back"))


def _how_often(day: _Day) -> list[str]:
    """From when on how often programs and connections were looked at: every change of the day, and a pace that is not
    the usual one where the day begins with it. Nothing is said of the usual one, nor of a day on which no organ saw
    anything: nobody may have looked at all."""
    paces = [event for event in day.own if event.kind == "pace"]
    changes = sorted((event for event in paces if day.start <= event.ts < day.end), key=lambda event: event.ts)
    since = [(event.ts, event.attrs.get("stretch")) for event in changes]
    held = [event.attrs.get("stretch") for event in paces if event.ts < day.start][-1:]
    looked = any(event.kind not in (*_ITSELF, "organ_failure") for event in day.events)
    if held and held != [1] and looked and not (since and since[0][0] < day.start + 60):
        since.insert(0, (day.start, held[0]))
    return page.listed([[_pace(ts, stretch)] for ts, stretch in since], day.every)


def _pace(since: int, stretch: object) -> str:
    if not _whole(stretch) or stretch not in PACES:
        return f"how often programs and connections were looked at from {page.clock(since)} on cannot be read"
    programs, connections = (INTERVALS[organ] * stretch for organ in ("executions", "connections"))
    return f"programs were looked at every {programs} s and connections every {connections} s" \
           f" from {page.clock(since)} on"


def _baseline_and_reset(st: Store, day: _Day) -> list[str]:
    lines, began, reset = [], st.started(), _number(st, "reset_at")
    number = evaluate.baseline_day(began, day.start) if began is not None and began < day.end else None
    if number is not None:
        lines.append(f"baseline day {number} of {BASELINE_DAYS}: shown, not counted against the bar")
    if reset is not None:
        lines.append(f"the record was reset at {page.when(reset)}: a broken one was moved aside")
    return lines


def _failures(day: _Day) -> list[str]:
    failures: dict[str, list[int]] = {}
    for event in day.of("organ_failure"):
        failures.setdefault(_failure(event), []).append(event.ts)
    if not failures:
        return []
    items = [[f"  {words}, noted {page.counted(len(times), 'time')}, "
              + (f"at {page.clock(times[0])}" if len(times) == 1 else
                 f"from {page.clock(times[0])} to {page.clock(times[-1])}")]
             for words, times in failures.items()]
    return [f"organ failures: {sum(map(len, failures.values()))}", *page.listed(items, day.every)]


# Each section gives its count first, then its list.

def _new_programs(day: _Day, quiet: bool) -> list[Event]:
    """The first start of every program that is new that day: platform and team code, or all other code."""
    first: dict[str, Event] = {}
    for start in day.of("exec_start"):
        first.setdefault(start.subject, start)
    return [start for subject, start in first.items()
            if day.is_new(subject) and (start.attrs.get("cls") in QUIET_CLASSES) is quiet]


def _identities(day: _Day) -> list[str]:
    starts = _new_programs(day, quiet=True)
    items = [[f"  {page.clock(start.ts)}  {describe(start.subject)}{_at(start.attrs.get('path'))}"] for start in starts]
    return [f"new platform and team identities: {len(items)}", *page.listed(items, day.every)]


def _code(day: _Day) -> list[str]:
    starts = _new_programs(day, quiet=False)
    lines = [f"new local and unsigned code: {len(starts)}"]
    by_location: dict[str, list[list[str]]] = {}
    for start in starts:
        by_location.setdefault(page.word(start.attrs.get("location")), []).append(
            [f"    {page.clock(start.ts)}  {page.word(start.attrs.get('cls'))}, {describe(start.subject)}"
             f"{_at(start.attrs.get('path'))}"])
    for location, items in sorted(by_location.items()):
        lines += [f"  {location}: {len(items)}", *page.listed(items, day.every)]
    return lines


def _scripts(day: _Day) -> list[str]:
    first: dict[str, Event] = {}
    unread = 0
    for start in day.of("exec_start"):
        script = _text(start.attrs.get("script"))
        if script is not None and script in day.new:
            first.setdefault(script, start)
        unread += start.attrs.get("script_how") == "unreadable"
    items = []
    for script, start in first.items():
        path = start.attrs.get("script_path")
        if script.startswith("script:claim:"):
            what = describe(script)
        else:
            note = ", not hashed" if script.startswith("script:path:") else ""
            what = f"{page.quoted(path) if path else describe(script)}" \
                   f" ({page.word(start.attrs.get('script_location'))}{note})"
        items.append([f"  {page.clock(start.ts)}  {what}, run by {describe(start.subject)}"])
    lines = [f"new scripts: {len(items)}", *page.listed(items, day.every)]
    if unread:
        lines.append(f"starts of an interpreter whose arguments could not be read: {unread} (what ran is not known)")
    return lines


def _not_named(event: Event) -> int:
    """How many connections a `more` event stands for; 0 for a connection with its address."""
    more = event.attrs.get("more")
    return more if _whole(more) and more > 0 else 0


def _destinations(day: _Day, paths: _Paths) -> list[str]:
    """One line per program and new address, however often the program started and reached it. The organ notes a
    connection once for each process."""
    found: dict[tuple[str, str | None], list[int]] = {}
    for event in day.of("connection"):
        remote = event.attrs.get("remote")
        if _not_named(event) or event.attrs.get("direction") in ("in", "loopback"):
            continue
        if not isinstance(remote, str):
            found.setdefault((event.subject, None), []).append(event.ts)
        elif day.is_new(f"dest:{event.subject}:{remote}"):
            found.setdefault((event.subject, remote), []).append(event.ts)
    items = [[f"  {page.clock(times[0])}  {_talker(subject, paths, times[0])} to "
              f"{'an address that is not given' if remote is None else page.quoted(remote)},"
              f" noted {page.counted(len(times), 'time')}"] for (subject, remote), times in found.items()]
    subjects = page.counted(len({subject for subject, _ in found}), "subject")
    return [f"new destinations: {len(items)}{f', from {subjects}' if items else ''}", *page.listed(items, day.every)]


def _left_out(day: _Day, paths: _Paths) -> list[str]:
    """The connections that the organ counted and did not name, one line per program. One that waits for its turn is
    counted at every poll, so the counts are not added up."""
    found: dict[str, list[Event]] = {}
    for event in day.of("connection"):
        if _not_named(event):
            found.setdefault(event.subject, []).append(event)
    items = []
    for subject, events in found.items():
        counts = [_not_named(event) for event in events]
        many = f"at {len(counts)} polls, {max(counts)} at most" if len(counts) > 1 else f"{counts[0]} at one poll"
        inbound = ", all of them inbound" if all(event.attrs.get("direction") == "in" for event in events) else ""
        first = events[0].ts
        items.append([f"  {page.clock(first)}  {_talker(subject, paths, first)}: {many}{inbound}"])
    return [f"connections left out of the record: by {page.counted(len(items), 'subject')}",
            *page.listed(items, day.every)] if items else []


def _talker(subject: str, paths: _Paths, ts: int) -> str:
    """Who has a connection: with its file, where the words alone are a hash."""
    return _located(subject, paths, ts) if subject.startswith(_NAMELESS) else describe(subject)


def _startup_items(day: _Day) -> list[str]:
    """Every change of an item: a second one inside the window raises no second verdict."""
    items = []
    for event in day.of("startup_item"):
        change = event.attrs.get("change")
        item = [f"  {page.clock(event.ts)}  {page.word(change)}  {page.word(event.attrs.get('scope'))}"
                f"  {page.quoted(event.subject.partition(':')[2])}"]
        if change != "removed":
            item += [f"    {line}" for line in _what_starts(event)]
        items.append(item)
    return [f"startup items: {page.counted(len(items), 'change')}", *page.listed(items, day.every)]


def _what_starts(event: Event) -> list[str]:
    """What the item starts, as far as the cell could tell: an item that it did not follow to the end names something,
    with the reason why no more is known. A location is the program's, and stands beside it."""
    a = event.attrs
    kind, _, reason = str(a.get("why")).partition(":")
    if a.get("readable") is not True and kind != "unfollowed":          # its file was not read, or not understood
        return [f"cannot be read: {page.word(a.get('why'))}"]
    program = f"{page.quoted(a.get('program'))} ({page.word(a.get('program_location'))})" if a.get("program") else ""
    label = f"label {page.quoted(a['label'])}" if a.get("label") else ""
    names = program or "nothing to start"
    if program and a.get("script"):
        names = f"{page.quoted(a['script'])}, run by {program}"
    named = f"names {names}{', ' if label else ''}{label}"
    if kind == "unfollowed" or a.get("followed") is False:
        return [named, f"the cell cannot follow what it starts: {_why_not_followed(a, kind, reason)}"]
    if not program:
        return [named]
    if a.get("inline") is True:                            # an interpreter without a script that the cell knows
        return [f"starts {program} with code the cell cannot name: inside the item's file, a module, or a script it did"
                f" not find{'; ' if label else ''}{label}"]
    return [f"starts {names}{', ' if label else ''}{label}"]


def _why_not_followed(attrs: Mapping[str, object], kind: str, reason: str) -> str:
    """In words, with the guard's own reason. An item without one was read all the same, and names a path that the guard
    leaves by its text: one in a guarded folder, or one that is no path because it is too long."""
    if kind == "unfollowed":
        return f"{_UNFOLLOWED[reason]} ({reason})" if reason in _UNFOLLOWED else page.word(reason)
    program = attrs.get("program")
    too_long = isinstance(program, str) and len(program.encode()) >= MAX_PATH
    return "a path longer than the system takes" if too_long else "a folder the cell does not look into"


def _signins(day: _Day) -> list[str]:
    """Every sign-in at its own time, which the poll that noticed it may follow by weeks. The first one from each new
    source stands above all others."""
    found = sorted(((*_signed_in(event), event) for event in day.of("signin")), key=lambda signin: signin[1])
    new: dict[str, str] = {}
    others = []
    for when, _, same_day, event in found:
        tty = event.attrs.get("tty")
        line = f"  {when}  {describe(event.subject)}{f' on {page.quoted(tty)}' if tty else ''}"
        noticed = "" if same_day else f", noticed {page.when(event.ts)}"
        if event.subject in day.new and event.subject not in new:
            new[event.subject] = f"{line} (new source){noticed}"
        else:
            others.append(line + noticed)
    return [f"sign-ins noticed: {len(found)}{f'; new sources: {len(new)}' if new else ''}",
            *page.listed([[line] for line in (*new.values(), *others)], day.every)]


def _signed_in(event: Event) -> tuple[str, int, bool]:
    """When a sign-in happened, as the system's tool printed it (UTC, without a year); a stamp to sort it by, in the
    year before the poll; and whether that was on the day of the poll, the weekday included: the same date of another
    year is another day."""
    text = event.attrs.get("when")
    found = _SIGNED_IN.fullmatch(text) if isinstance(text, str) else None
    if found is None:
        return (page.quoted(text) if text else "at an unknown time"), 0, False
    poll = evaluate.utc(event.ts)
    month, day = _MONTHS.index(found[1]) + 1, int(found[2])
    year = poll.tm_year - ((month, day) > (poll.tm_mon, poll.tm_mday))
    same_day = text.startswith(f"{_WEEKDAYS[poll.tm_wday]} {_MONTHS[poll.tm_mon - 1]} {poll.tm_mday:2d} ")
    return text, calendar.timegm((year, month, day, int(found[3]), int(found[4]), 0)), same_day


def _gate_files(day: _Day) -> list[str]:
    items = [[f"  {page.clock(event.ts)}  {page.word(event.attrs.get('change'))}"
              f"  {page.quoted(event.subject.partition(':')[2])}"] for event in day.of("gate_file")]
    return [f"gate files: {page.counted(len(items), 'change')}", *page.listed(items, day.every)]


def _made_under(st: Store, ids: Iterable[str]) -> list[str]:
    """By which rules the day was judged, and by which ones the cell goes now: verdicts of different rules cannot be
    compared. Of a day without a verdict only the second is known."""
    sets, (now, used) = sorted(set(ids)), _rules_in_use(st)
    if used and sets == [now]:
        return [f"  made under {used}"]
    said = [f"made under {page.counted(len(sets), 'rule set')}: {', '.join(map(page.digest, sets))}"] \
        if len(sets) > 1 or used and sets else []
    said += [f"the cell now goes by {used}"] if used else []
    return [f"  {'; '.join(said)}"] if said else []


# --- eval ------------------------------------------------------------------------------------------------------------

def evaluation(folder: Path, rules: Rules, since: int | None, now: int | None = None) -> tuple[str, bool]:
    """Replay the record under `rules` from `since` (default: from where it can be judged): the bar's line, what was
    replayed, the day table and the subjects behind each count; and whether the bar is met. `now` is the reader's time,
    as in `evaluate`: every command gives it. Reads only."""
    with _opened(folder) as st:
        if st is None:
            met, why = evaluate.meets_bar([], (0, 0))
            return page.folded([f"the bar {why}", *_no_record(folder)]), met
        outcome, began = evaluate.run(st, rules, since, now), st.started()
        days = evaluate.summary(outcome.verdicts, began if began is not None else outcome.start or 0)
        met, why = evaluate.meets_bar(days, outcome.judged)
        lines = [f"the bar {why}", *_replayed(st, rules, since, now, outcome.start), *_unread(outcome.unread)]
        if outcome.start is not None:
            lines.append(f"days with verdicts under rules {rules.id[:16]}: {len(days)} (quiet days are not listed)")
        if days:
            lines += ["", f"{'day (UTC)':<12}{'would alert':>11}{'of them would act':>19}  by kind (would alert/act)"]
        for day in days:
            # the kinds are the engine's own: no text from outside
            by_kind = ", ".join(f"{kind} {count}/{day.acts.get(kind, 0)}" for kind, count in day.alerts.items())
            lines.append(f"{day.day:<12}{sum(day.alerts.values()):>11}{sum(day.acts.values()):>19}  "
                         f"{'(baseline) ' if day.baseline else ''}{by_kind}")
        by_day: dict[str, list[Verdict]] = {}
        for verdict in outcome.verdicts:
            by_day.setdefault(evaluate.day_of(verdict.ts), []).append(verdict)
        paths = _paths(st, (verdict.subject for verdict in outcome.verdicts))
        for day in days:
            strongest = _strongest(by_day[day.day])
            lines += ["", f"{day.day}: {_counts(strongest)}{' (baseline)' if day.baseline else ''}",
                      *page.listed(_alerts(strongest, paths), every=True)]
        return page.folded(lines), met


def _replayed(st: Store, rules: Rules, since: int | None, now: int | None, start: int | None) -> list[str]:
    """From when on the record was replayed, and why not from earlier."""
    began, kept, first = st.started(), evaluate.kept(st, now), evaluate.earliest(st, rules, since, now)
    if first is None:
        return ["nothing to replay: the record holds no event yet"]
    limit = _pruned(kept) if kept is not None and first == kept.since + rules.window else ""         # not a given date
    if start is None:
        said = f"nothing to replay: the record holds no event from {page.when(first)} on"
        if now is not None and first > now:
            said = f"nothing can be judged yet: a replay can start at {page.when(first)} at the earliest"
        return [said, *([f"{limit}, and these rules look back {page.span(rules.window)}"] if limit else [])]
    if began is not None and start <= began:
        return [f"replayed from {page.when(began)}, when the record began"]
    return [f"replayed from {page.when(start)}{'; ' if limit else ''}{limit}"]
