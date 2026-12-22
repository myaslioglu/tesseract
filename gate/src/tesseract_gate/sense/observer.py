"""The observer: the loop that starts the cell safely, runs each organ at its own interval, stores what it saw and
feeds the engine.

Scheduling uses the monotonic clock and timestamps the wall clock (Decision 8). A third clock, which nobody sets and
which runs on while the Mac sleeps, tells time that passed from a wall clock that was set.

A tick stores each event with its keys and verdicts in one transaction, in the order the organs gave them. When every
organ has run, one more transaction says that the tick is complete: it holds the organs' snapshots, the observer's own
events and the meta rows, each only when it changed. So a tick that fails, or a kill at any moment, repeats events and
loses none: the organs and the engine then begin again from the record, as at a start.

Every time given to the store is a whole number of seconds. The observer starts no process, sends no signal and makes
no file-system call of its own: the folder comes from `safety.cell_folder`, the record from `store`, the rules from
`rules`. What it prints holds no text from the record.
"""

from __future__ import annotations

import contextlib
import json
import math
import os
import resource
import signal
import sqlite3
import sys
import time
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple, Protocol

from tesseract_gate.home import Home
from tesseract_gate.prompts import say, visible

from . import BUDGET, INTERVALS, RETAIN_DAYS, evidence, rules, safety, store
from .model import Event
from .rules import Rules
from .store import Store, StoreBroken

HOUR, DAY = 3600, 86_400
RETAIN = RETAIN_DAYS * DAY
WEEKEND = 3 * DAY           # a clock that is set ahead by less may be that of a virtual Mac which was suspended
GAP = 120                   # seconds of wall time between ticks beyond which a gap is recorded
FAILURE_EVERY = 3600        # one organ_failure per organ, reason and scope per hour; one word on failing ticks per hour
COST_EVERY = 600            # seconds between two measurements of the cell's own cost
RELAX_AFTER = 1800          # seconds below half the budget before the stretch halves
PACES = (1, 2, 4)           # by how much the pauses between looks may be stretched
PRUNE_AFTER = 600           # seconds of running before a clock is believed that is more than a day ahead at a start, or
                            # earlier than the record's start
NOTE_EVERY = 30             # seconds between two writes of `last_tick`
MAX_FAILING_TICKS = 10      # in a row
MAX_FAILING_TIME = 600      # seconds without a complete tick
OPEN_ROUNDS = 3             # moves aside of a broken record before the start gives up
SLEEP = 1.0
SUBJECT = "observer"        # the subject of gap, clock_back, clock_set and pace events
REFUSED_EVENT = "refused event"
META = ("last_tick", "last_count", "stretch", "clock_offset", "clock_steps", "clock_zero", "cost_permille", "cost_at",
        "started_at")
REFUSED, BROKEN, OFF_MACOS = 20, 23, 2


class Organ(Protocol):
    def poll(self, now: int) -> list[Event]: ...

    def snapshot(self) -> dict[str, str]: ...


Organs = Mapping[str, Organ]


@dataclass(frozen=True)
class Clock:
    """`wall` stamps the events. `mono` schedules and measures the cost: it stands still while the Mac sleeps. `steady`
    runs on in sleep and nobody sets it; without one, every step ahead of the wall clock counts as time that passed."""
    wall: Callable[[], float]
    mono: Callable[[], float]
    steady: Callable[[], float] | None = None


def live_clock() -> Clock:
    return Clock(time.time, time.monotonic, lambda: time.clock_gettime(time.CLOCK_MONOTONIC_RAW))


def live_organs(home: Home, store: Store, guard: safety.Guard) -> Organs:
    """The five real organs, each started from its snapshot in the record (Decision 7)."""
    from .organs import kernel
    from .organs.connections import ConnectionOrgan
    from .organs.executions import ExecutionOrgan
    from .organs.selfwatch import SelfOrgan
    from .organs.signins import SigninOrgan
    from .organs.startup import StartupOrgan

    executions = ExecutionOrgan(kernel, guard, os.geteuid(), store.snapshot_get("executions"))
    return {"executions": executions,
            "connections": ConnectionOrgan(executions.subject_of, executions.exec_of),
            "startup": StartupOrgan(guard, store.snapshot_get("startup")),
            "self": SelfOrgan(home, guard, store.snapshot_get("self")),
            "signins": SigninOrgan(store.snapshot_get("signins"))}


def _whole(text: str | None) -> int | None:
    try:
        return int(text) if text is not None else None
    except ValueError:
        return None


def _pace(stretch: int | None) -> int:
    """By how much the pauses between looks are stretched, as the record has it: 1 where it says nothing that can be."""
    return stretch if stretch in PACES else 1


def _cpu() -> float:
    """CPU seconds of this process and its children together."""
    used = 0.0
    for who in (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN):
        usage = resource.getrusage(who)
        used += usage.ru_utime + usage.ru_stime
    return used


class RecordGone(Exception):
    """The record's file is no longer in its place: what is stored now goes where nobody finds it."""


# --- what the wall clock did -----------------------------------------------------------------------------------------
#
# A stamp tells how old an event is only while nobody sets the clock. What was stored before a step ahead is younger
# than its stamp says, by as much; so is what was stored under a clock that was behind, once that is put right. So the
# prune needs the steps of the last 30 days: it holds back by their sum, and it leaves alone what was stored since the
# oldest of them, for that is younger than 30 days whatever its stamp says.

class _Step(NamedTuple):
    """The wall clock was set by more than a day while the cell ran (`down` 0). Or a start saw it more than a day ahead
    of the last tick, or behind it (`down` 1): then time that passed is in `by`, and nobody knows how much. With `by` 0
    the clock was behind from the event `first` on, and was put right at `at`."""
    first: int                                            # the id of the first event stored after it
    at: int                                               # the wall clock after it
    by: int                                               # seconds ahead, below 0 back
    down: int


Steps = tuple[_Step, ...]                                 # in the order in which they happened


def _stepped(steps: Steps, new: _Step) -> Steps:
    """The clock moved. When that brings it back to where it was before an earlier step, those since then are over: to a
    day, or at a start to the time that passed, which is all that is left then. It never leads back behind the last time
    the clock was put right.

    A start's clock that is earlier than before those steps is not put right but dead: the next step ahead shows where
    it belongs. One that is ahead may itself be the wrong one, whatever it undoes: all of it stays in doubt, except
    after a clock that was behind by more than a month, for such a clock is dead."""
    since, left, by, down = len(steps), abs(new.by), new.by, new.down
    for n in reversed(range(len(steps))):
        if steps[n].by == 0:
            break
        by, down = by + steps[n].by, down or steps[n].down
        returned = -(GAP if new.down and new.by < 0 else DAY) <= by <= DAY
        time_passed = down and by > 0 and (by < RETAIN or 2 * by <= abs(new.by))         # not years after a small lag
        if (returned or time_passed) and abs(by) < left:
            since, left = n, abs(by)
    if since == len(steps):
        return (*steps, new)
    kept, over = steps[:since], steps[since:]
    behind = next((step.first for step in over if step.by < 0), None)
    right = ()
    if behind is not None and not any(step.by == 0 and 0 <= new.at - step.at < HOUR for step in kept):
        right = (_Step(behind, new.at, 0, 0),)            # one an hour will do, where two programs fight over the clock
    if new.down and new.by > 0 and not any(step.by <= -RETAIN for step in over):
        return (*kept, *right, new)                       # in this order, so that a step back can undo the new one
    return (*kept, _Step(over[0].first, new.at, left, 1), *right) if left > DAY else (*kept, *right)


def _is_time(steps: Steps, n: int) -> bool:
    """Whether what a start saw go by at `n` may be time that passed: the clock did not go back after it, and no start's
    clock is behind, for such a clock tells nothing."""
    return steps[n].down == 1 and not any(step.by < 0 and (step.down or m > n) for m, step in enumerate(steps))


def _lasting(steps: Steps, now: int) -> Steps:
    """The steps that are younger than 30 days. For the age of a step a later one ahead is no time, except where it may
    well be: less than a weekend, or what a start saw go by, unless that was a month or came within the last day."""
    left, no_time, in_doubt = [], 0, 0
    for n in reversed(range(len(steps))):
        step = steps[n]
        age = now - step.at - no_time
        if age - in_doubt <= RETAIN:
            left.append(step)
        if step.by < RETAIN and _is_time(steps, n):
            in_doubt += step.by if age <= DAY else 0
        elif step.down or not 0 < step.by < WEEKEND:
            no_time += step.by
    return tuple(reversed(left))


def _sum_ahead(steps: Steps) -> int:
    """By how much an event may be younger than its stamp says, at the most: the largest sum of the steps since any."""
    most = by = 0
    for step in reversed(steps):
        by += step.by
        most = max(most, by)
    return most


def _read_steps(text: str | None) -> Steps | None:
    """The list as `_complete` writes it; None for anything else."""
    with contextlib.suppress(TypeError, ValueError, RecursionError):
        steps = tuple(_Step(*row) for row in json.loads(text))
        if all(type(value) is int and abs(value) < 2 ** 50 for step in steps for value in step):
            return steps
    return None


@dataclass(frozen=True)
class _Look:
    """The clocks at the start of a tick, and what the wall clock did since the last complete one. It counts only when
    this tick completes."""
    now: int
    mono: float
    steady: float | None
    steps: Steps
    unsure_at: float                                      # since when it runs by a clock that may be days ahead
    events: tuple[Event, ...]                             # gap, clock_back, clock_set

    @property
    def offset(self) -> int:
        """Seconds by which the prune holds back."""
        return _sum_ahead(self.steps)


class Observer:
    """One cell's loop over one open record.

    What the record can give is taken from it by `rebuild`, at the start and after a tick that failed: the organs'
    state, the engine, and what is stored already. What only this process knows stays over a rebuild: the last
    complete tick's clocks, the failures told within the hour, the cost, the day of the last prune, and since when the
    clock has been earlier than the record's start."""

    def __init__(self, folder: Path, store: Store, organs: Organs, rules: Rules, clock: Clock) -> None:
        self._folder = Path(folder)
        self._store = store
        self._rules = rules
        self._clock = clock
        self._watched = False                             # whether a tick has completed
        self._early_at: float | None = None               # since when the clock is earlier than the record's start
        # organ, reason, scope and UTC day -> when that failure was stored, on the scheduling clock
        self._told: dict[tuple[str, str, str, int], float] = {}
        self._raised: set[str] = set()                    # organs that raised since they were built
        self._renewed: float | None = None                # when they were last built again for that reason
        self._cost: tuple[int, int] | None = None         # the last measured share in thousandths, and its time
        self._cost_at, self._cost_cpu, self._low_since = clock.mono(), _cpu(), None
        self.rebuild(organs)
        last, stretch, zero = self._number("last_tick"), self._number("stretch"), self._number("clock_zero")
        self._last: tuple[int, float | None] | None = None if last is None else (              # wall, steady
            last, None if zero is None else last - zero)
        self._last_count = self._number("last_count")
        self._stretch = _pace(stretch)
        steps, offset = _read_steps(self._meta["clock_steps"]), self._number("clock_offset")
        if steps is None:                                 # without the list, what it summed up to is held anew
            steps = (_Step(store.last_id() + 1, last, offset, 0),) if last is not None and (offset or 0) > DAY else ()
        self._steps = steps
        self._unsure_at = math.inf if any(step.down and step.by > 0 for step in steps) else -math.inf
        cutoff = _whole(store.meta_get("pruned_before"))
        self._pruned = None if cutoff is None else (cutoff + RETAIN) // DAY        # the UTC day of the last prune

    # --- beginning from the record -------------------------------------------------------------------------------

    @property
    def stale(self) -> bool:
        """Whether the organs must be built again before the next tick, because the last one failed or an organ
        raised. The second at most once an hour: an organ that always raises must not make all others start over."""
        return self._incomplete or bool(self._raised) and (
            self._renewed is None or self._clock.mono() - self._renewed >= FAILURE_EVERY)

    def rebuild(self, organs: Organs) -> None:
        """Begin from the record, with organs just built from it: all of them are due."""
        self._incomplete = True                           # until this is done
        if self._raised:
            self._renewed = self._clock.mono()
        self._organs, self._raised = organs, set()
        self._ran: dict[str, float] = {}                  # organ -> monotonic time of its last run
        self._meta = {key: self._store.meta_get(key) for key in META}
        self._snapshots = {name: self._store.snapshot_get(name) for name in organs}
        self._warm()
        self._incomplete = False

    def _warm(self) -> None:
        """The engine as one that never stopped would be, from the record's last window. It takes each event as it is
        read: the owner's rules may look back for a month."""
        with self._store.tail(self._rules.window, tuple(evidence.SUBJECT_KINDS)) as needed:
            self._engine = evidence.warmed(self._rules, *needed)

    def _number(self, key: str) -> int | None:
        return _whole(self._meta[key])

    # --- the tick ------------------------------------------------------------------------------------------------

    def tick(self) -> None:
        if self._incomplete:
            raise RuntimeError("the last tick failed: rebuild first")
        self._incomplete = True                           # until its last write: a tick that raises moved nothing
        look = self._look()
        snapshots: dict[str, dict[str, str]] = {}
        for name in self._due(look.mono):
            organ = self._organs[name]
            self._ran[name] = look.mono
            events = self._poll(name, organ, look.now)
            values, failed = self._snapshot(name, organ, look.now)
            for event in events + failed:
                self._record(name, event, look)
            if values is not None:
                snapshots[name] = values
                if name == "executions":
                    self._last_count = len(values)
        self._measure(look)
        self._prune(look)
        self._complete(look, snapshots)
        self._incomplete = False

    def _due(self, mono: float) -> list[str]:
        """The organs that look now, in their order. A look at connections brings one at executions with it, whatever
        the pause of that organ says: a listed connection is told only when it is known which execution it belongs to.
        """
        due = {name for name, seconds in INTERVALS.items() if name in self._organs and (
            name not in self._ran or mono - self._ran[name] >= seconds * self._stretch)}
        if "connections" in due:
            due.add("executions")
        return [name for name in INTERVALS if name in due and name in self._organs]

    def _look(self) -> _Look:
        """Read the clocks. What the wall clock moved beyond the steady one since the last complete tick, when it is
        more than a day, is the clock being set; the rest is time that passed. At a start the steady clock tells only
        when both went on together. Else the Mac was started again, or its clock was set, and every step ahead is told
        as time that passed."""
        now, mono = int(self._clock.wall()), self._clock.mono()
        steady = self._clock.steady() if self._clock.steady is not None else None
        if self._last is None:                            # the record's first tick
            return _Look(now, mono, steady, self._steps, self._unsure_at, ())
        last, before = self._last
        moved = now - last
        known = steady is not None and before is not None and (
            self._watched or abs(moved - (steady - before)) <= GAP)
        passed = max(0, int(steady - before) if known else moved)
        set_by = moved - passed
        events, watched_until = [], last
        if moved < 0:
            events.append(Event(now, "clock_back", SUBJECT, {"from": last, "to": now}))
            watched_until = now - passed                  # by the clock as it is now
        elif set_by > DAY:
            events.append(Event(now, "clock_set", SUBJECT, {"by": set_by}))
            watched_until = now - passed
        if now - watched_until > GAP:
            events.append(Event(now, "gap", SUBJECT, {"from": watched_until, "to": now}))
        steps, unsure_at = self._clock_steps(now, mono, set_by if known else moved, known)
        return _Look(now, mono, steady, steps, unsure_at, tuple(events))

    def _clock_steps(self, now: int, mono: float, by: int, known: bool) -> tuple[Steps, float]:
        """The steps of the clock with this one: it moved by `by`, beyond the time that passed, or with it when that is
        not known. And since when the cell runs by a clock that may be days ahead."""
        steps = tuple(step for step in self._steps        # a start's clock that has caught up is not behind any more
                      if step.by >= 0 or not step.down or now - by - step.at < -step.by)
        unsure_at = min(self._unsure_at, mono)            # a start that finds a doubt in the record begins its wait
        if abs(by) > DAY or by < -GAP and not known:
            before, steps = steps, _stepped(steps, _Step(self._store.last_id() + 1, now, by, int(not known)))
            if any(step.down and step.by > 0 and step not in before for step in steps):
                unsure_at = mono
        if mono - unsure_at >= PRUNE_AFTER:               # nobody has put it right: that was time
            steps = tuple(step for n, step in enumerate(steps) if not _is_time(steps, n))
        return _lasting(steps, now), unsure_at

    def _poll(self, name: str, organ: Organ, now: int) -> list[Event]:
        try:
            events = list(organ.poll(now))
            if not all(isinstance(event, Event) for event in events):
                raise TypeError("an organ returned something that is not an event")
        except Exception as error:                        # an organ never stops the tick
            return [self._raises(name, now, error)]
        if self._watched:                                 # an organ that was built again cannot know that the cell ran
            events = [Event(event.ts, event.kind, event.subject, {**event.attrs, "while_down": False})
                      if event.attrs.get("while_down") is True else event for event in events]
        return events

    def _snapshot(self, name: str, organ: Organ, now: int) -> tuple[dict[str, str] | None, list[Event]]:
        """The organ's snapshot, or None. Not from one that has raised: it may have taken note of a change that it did
        not tell, and the record must not know it either."""
        if name in self._raised:
            return None, []
        try:
            values = dict(organ.snapshot())
            for text in (*values, *values.values()):
                if not isinstance(text, str):
                    raise TypeError("a snapshot holds something that is not text")
                text.encode("utf-8")
            return values, []
        except Exception as error:
            return None, [self._raises(name, now, error)]

    def _raises(self, name: str, now: int, error: Exception) -> Event:
        self._raised.add(name)
        return Event(now, "organ_failure", f"organ:{name}", {"why": type(error).__name__})

    def _record(self, name: str, event: Event, look: _Look) -> None:
        """Apply an organ's event and store it with its keys and verdicts. One that the engine or the store cannot take
        is dropped and told as a failure of its organ, for it would come back at every rebuild. The same failure is
        told once an hour, and again on another UTC day: a report is about one day."""
        failure, day = None, look.now // DAY
        if event.kind == "organ_failure":
            why, scope = event.attrs.get("why"), event.attrs.get("scope")
            failure = (name, why if isinstance(why, str) else "", scope if isinstance(scope, str) else "", day)
            if look.mono - self._told.get(failure, -math.inf) < FAILURE_EVERY:
                return
        try:
            applied = self._engine.apply(event)
            self._store.record(event, applied.keys, [(v.ts, v.subject, v.score, v.verdict, v.facts, self._rules.id)
                                                     for v in applied.verdicts])
        except (StoreBroken, sqlite3.Error, OSError, MemoryError):
            raise                                         # not the event's fault: the next tick repeats it
        except Exception:
            self._warm()                                  # the engine may hold what the record does not
            if failure == (name, REFUSED_EVENT, "", day):
                raise
            self._record(name, Event(look.now, "organ_failure", f"organ:{name}", {"why": REFUSED_EVENT}), look)
            return
        if failure is not None:
            self._told[failure] = look.mono

    def _measure(self, look: _Look) -> None:
        """Every ten minutes: is the record still in its place, and what did the cell cost since the last time?"""
        elapsed = look.mono - self._cost_at
        if elapsed < COST_EVERY:
            return
        if not self._store.in_place():
            raise RecordGone
        cpu = _cpu()
        share = (cpu - self._cost_cpu) / elapsed
        if share > BUDGET:
            self._stretch = min(PACES[-1], self._stretch * 2)
            self._low_since = None
        elif share < BUDGET / 2:
            if self._low_since is None:
                self._low_since = self._cost_at
            if look.mono - self._low_since >= RELAX_AFTER:
                self._stretch = max(1, self._stretch // 2)
                self._low_since = look.mono
        else:
            self._low_since = None
        self._cost = round(share * 1000), look.now
        self._cost_at, self._cost_cpu = look.mono, cpu

    def _prune(self, look: _Look) -> None:
        """Once per UTC day by the corrected time. A start that sees more than a day go by cannot tell time that passed
        from a clock that was set while the cell was down. Such a clock is usually put right within minutes. So the tick
        that sees it prunes by the last one before, and then no other does until the cell has run for ten minutes.
        Whatever the stamps say, what the next start warms its engine with is kept, and what was stored since the oldest
        step of the clock in the list. No events() iterator is open here."""
        at = look.now - look.offset
        if at // DAY == self._pruned or 0 < look.mono - look.unsure_at < PRUNE_AFTER:
            return
        self._pruned = at // DAY                          # before it is tried: a prune that fails costs one tick a day
        tail = self._store.tail_start(self._rules.window, tuple(evidence.SUBJECT_KINDS))
        self._store.prune(at, min([tail, *(step.first for step in look.steps)]))
        store.drop_old_aside(self._folder, max(0, at))

    # --- the last write of a tick --------------------------------------------------------------------------------

    def _complete(self, look: _Look, snapshots: Mapping[str, dict[str, str]]) -> None:
        rows = {"stretch": str(self._stretch)}
        if self._last_count is not None:
            rows["last_count"] = str(self._last_count)
        if self._cost is not None:
            rows["cost_permille"], rows["cost_at"] = map(str, self._cost)
        ahead = _sum_ahead(tuple(step for step in look.steps if not step.down or step.by < 0))      # known to be set
        if ahead or self._meta["clock_offset"] is not None:            # absent for a clock that was never set ahead
            rows["clock_offset"] = str(ahead)
        if look.steps or self._meta["clock_steps"] is not None:
            rows["clock_steps"] = json.dumps(look.steps, separators=(",", ":"))
        zero = self._number("clock_zero")
        if look.steady is not None and (zero is None or abs(look.now - look.steady - zero) > GAP):
            rows["clock_zero"] = str(int(look.now - look.steady))      # when the steady clock began, by the wall clock
        began, early_at = self._number("started_at"), None
        if began is None:
            first = self._store.started()                 # of a record that has begun without this key
            rows["started_at"] = str(look.now if first is None else first)
        elif look.now < began:
            # The first look was by a clock that ran ahead. Or this clock is behind, but then it is put right soon.
            early_at = look.mono if self._early_at is None else self._early_at
            if look.mono - early_at >= PRUNE_AFTER:
                rows["started_at"] = str(int(look.now - (look.mono - early_at)))
        noted = self._number("last_tick")
        if noted is None or not 0 <= look.now - noted < NOTE_EVERY:
            rows["last_tick"] = str(look.now)
        events = look.events
        if self._stretch != _pace(self._number("stretch")):
            events += (Event(look.now, "pace", SUBJECT, {"stretch": self._stretch}),)
        self._write(events, snapshots, rows)
        self._last, self._early_at = (look.now, look.steady), early_at
        self._steps, self._unsure_at, self._watched = look.steps, look.unsure_at, True

    def _write(self, events: tuple[Event, ...], snapshots: Mapping[str, dict[str, str]],
               rows: Mapping[str, str]) -> None:
        """One transaction with the events and with those snapshots and meta rows that differ from what is stored."""
        snapshots = {name: values for name, values in snapshots.items() if values != self._snapshots.get(name)}
        rows = {key: value for key, value in rows.items() if value != self._meta[key]}
        if not events and not snapshots and not rows:
            return
        with self._store.transaction():
            for event in events:
                self._store.record(event, (), ())
            for name, values in snapshots.items():
                self._store.snapshot_set(name, values)
            for key, value in rows.items():
                self._store.meta_set(key, value)
        self._snapshots.update(snapshots)
        self._meta.update(rows)

    def save(self) -> None:
        """The end of a clean stop: the snapshots and the time of the last tick. After a tick that failed there is
        nothing to save: its organs may know what the record does not."""
        if self._incomplete or self._last is None:
            return
        now, _ = self._last
        taken = {name: self._snapshot(name, organ, now)[0] for name, organ in self._organs.items()}
        self._write((), {name: values for name, values in taken.items() if values is not None}, {"last_tick": str(now)})


# --- run -------------------------------------------------------------------------------------------------------------

def _why(error: BaseException) -> str:
    """The class of the error, with words only where they can hold neither a path nor text from the record."""
    if isinstance(error, sqlite3.Error):
        return store.in_words(error)
    if isinstance(error, (safety.Refused, StoreBroken)):
        return visible(error)
    if isinstance(error, OSError) and error.strerror:
        return f"{type(error).__name__}: {error.strerror}"
    return type(error).__name__


def _rules(folder: Path, st: Store) -> Rules:
    """The rules the cell goes by until it is started again. The record says which they are, for the pages."""
    error = ""
    try:
        used = rules.load(folder)
    except ValueError as problem:
        error = str(problem)[:200]
        say(f"the local rules file cannot be used, the packaged rules are used: {visible(error)}")
        used = rules.load(None)
    for key, value in (("rules_error", error), ("rules_used", f"{'own' if used.own else 'packaged'}:{used.id}")):
        if (st.meta_get(key) or "") != value:
            st.meta_set(key, value)
    return used


def _note_reset(folder: Path, st: Store, reset: int | None) -> None:
    """Meta `reset_at` in a record that was begun because a broken one was moved aside. A start that could not write it
    leaves a record without a tick beside the copy; the next one takes the time from the copy's name."""
    if reset is None and st.meta_get("last_tick") is None and st.meta_get("reset_at") is None:
        reset = store.newest_aside(folder)
    if reset is not None:
        st.meta_set("reset_at", str(reset))


def _move_aside(folder: Path, clock: Clock, broken: StoreBroken) -> int | None:
    """Move a broken record, closed before, aside and say so. The time it was moved at; None when nothing was moved."""
    now = int(clock.wall())
    if store.move_aside(folder, now) is None:
        return None
    say(f"the record was moved aside and a new one is begun: {_why(broken)}")
    return now


def _open(home: Home, folder: Path, guard: safety.Guard, clock: Clock, reset: int | None) -> tuple[Store, Observer]:
    """Open the record, look it over, and build the observer from it. Whatever fails, the record is closed again."""
    st = store.Store.open(folder)
    try:
        st.check()
        _note_reset(folder, st, reset)
        rule_set = _rules(folder, st)
        return st, Observer(folder, st, live_organs(home, st, guard), rule_set, clock)
    except BaseException:
        st.close()
        raise


def _start(home: Home, folder: Path, guard: safety.Guard, clock: Clock) -> tuple[Store, Observer] | int:
    """The open record and its observer, or the exit code. A record that turns out broken at any step is moved aside and
    begun anew, OPEN_ROUNDS times at most."""
    reset = None
    for left in range(OPEN_ROUNDS, -1, -1):
        try:
            return _open(home, folder, guard, clock, reset)
        except StoreBroken as error:
            broken = error
        except (OSError, sqlite3.Error) as error:
            say(f"the cell cannot start from its record: {_why(error)}")
            return BROKEN
        if left:
            try:
                reset = _move_aside(folder, clock, broken) or reset
            except (OSError, sqlite3.Error) as error:
                say(f"the broken record could not be moved aside: {_why(error)}")
                return BROKEN
    say(f"the record is still broken after {OPEN_ROUNDS} attempts to begin a new one: {_why(broken)}")
    return BROKEN


def _replace(folder: Path, clock: Clock, broken: StoreBroken) -> None:
    """The record broke under the loop, which has closed it: leave a new one for the next start."""
    try:
        reset = _move_aside(folder, clock, broken)
        if reset is None:
            say(f"the cell stops, the record could not be used: {_why(broken)}")
            return
        with contextlib.closing(store.Store.open(folder)) as st:
            _note_reset(folder, st, reset)
    except (StoreBroken, OSError, sqlite3.Error) as error:
        say(f"the cell stops, its record broke and no new one could be begun: {_why(error)}")


@contextlib.contextmanager
def _told_to_stop(once: bool) -> Iterator[list[int]]:
    """A list that fills when SIGTERM or Ctrl-C arrives: the tick that runs is finished, then the loop ends as after
    `stop`. A second Ctrl-C does not wait for that tick, for a poll may hang. One look needs no handler."""
    told: list[int] = []

    def note(number: int, frame: object) -> None:
        if number == signal.SIGINT and number in told:
            raise KeyboardInterrupt
        told.append(number)

    before = {number: signal.signal(number, note) for number in (() if once else (signal.SIGTERM, signal.SIGINT))}
    try:
        yield told
    finally:
        for number, handler in before.items():
            if handler is not None:
                signal.signal(number, handler)


def run(home: Home, *, once: bool = False, agent: bool = False, stop: Callable[[], bool] | None = None) -> int:
    if sys.platform != "darwin":
        say("gate sense watches macOS only for now")
        return OFF_MACOS
    refused = 0 if agent else REFUSED                     # launchd must not start a refused cell again
    try:
        guard = safety.Guard(Path.home())
    except ValueError as error:
        say(f"the home folder cannot be used: {visible(error)}")
        return refused
    if not guard.kernel_nofollow:
        say("this system does not offer what the cell needs to walk paths safely")
        return refused
    if guard.is_guarded(home.root):
        say(f"{visible(home.root)} is in a folder the system guards, or cannot be examined;"
            " the cell does not run there")
        return refused
    try:
        folder = safety.cell_folder(home)
        lock = store.run_lock(folder)
    except (safety.Refused, OSError) as error:
        say(f"the cell's folder cannot be used: {_why(error)}")
        return BROKEN
    if lock is None:
        say("another gate sense run is running")
        return refused
    try:
        return _serve(home, folder, guard, once, stop)
    except KeyboardInterrupt:                             # in one look, or the second: what was not finished is not
        return 0                                          # saved, and the next start repeats it
    finally:
        os.close(lock)                                    # closing the descriptor releases the lock


def _serve(home: Home, folder: Path, guard: safety.Guard, once: bool, stop: Callable[[], bool] | None) -> int:
    clock = live_clock()
    with _told_to_stop(once) as told:
        started = _start(home, folder, guard, clock)
        if isinstance(started, int):
            return started
        st, watcher = started
        try:
            return _loop(watcher, lambda: live_organs(home, st, guard), clock, once, stop, told)
        except StoreBroken as error:
            broken = error
        except RecordGone:
            say("the cell stops: its record is no longer in its place")
            return BROKEN
        finally:
            st.close()
        _replace(folder, clock, broken)
        return BROKEN


def _loop(watcher: Observer, organs: Callable[[], Organs], clock: Clock, once: bool,
          stop: Callable[[], bool] | None, told: list[int]) -> int:
    """Tick until told to stop. A tick that fails is said once an hour and repeated from the record; ten in a row, or
    ten minutes without a complete one, end the loop."""
    failures, complete, said = 0, clock.mono(), None
    while not told:
        try:
            if watcher.stale:
                watcher.rebuild(organs())
            watcher.tick()
        except (StoreBroken, RecordGone):
            raise
        except Exception as error:
            failures, mono = failures + 1, clock.mono()
            if once or failures >= MAX_FAILING_TICKS or mono - complete >= MAX_FAILING_TIME:
                say(f"the cell stops after {failures} failing tick(s): {_why(error)}")
                return BROKEN
            if said is None or mono - said >= FAILURE_EVERY:
                said = mono
                say(f"a tick failed and is repeated: {_why(error)}")
        else:
            failures, complete = 0, clock.mono()
        if once or stop is not None and stop():
            break
        time.sleep(SLEEP)
    try:
        watcher.save()
    except (OSError, sqlite3.Error) as error:
        say(f"the last save failed: {_why(error)}")
        return BROKEN
    return 0
