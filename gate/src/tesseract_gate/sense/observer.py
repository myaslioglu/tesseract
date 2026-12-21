"""The observer: the loop that starts the cell safely, runs each organ at its own interval, stores what it saw and
feeds the engine.

Scheduling uses the monotonic clock and timestamps the wall clock (Decision 8). Every time given to the store is a
whole number of seconds. The observer starts no process, sends no signal and makes no file-system call of its own:
the folder comes from `safety.cell_folder`, the record from `store`, the rules from `rules`.
"""

from __future__ import annotations

import os
import resource
import signal
import sqlite3
import sys
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from tesseract_gate.home import Home
from tesseract_gate.prompts import say, visible

from . import BUDGET, INTERVALS, evidence, rules, safety, store
from .model import Event
from .rules import Rules
from .store import Store, StoreBroken

DAY = 86_400
GAP = 120                   # seconds of wall time between ticks beyond which a gap is recorded
FAILURE_EVERY = 3600        # one organ_failure per organ, reason and scope per hour
COST_EVERY = 600            # seconds between two measurements of the cell's own cost
RELAX_AFTER = 1800          # seconds below half the budget before the stretch halves
MAX_STRETCH = 4
MAX_FAILING_TICKS = 10
OPEN_ROUNDS = 3             # moves aside of a broken record before the start gives up
SLEEP = 1.0
SUBJECT = "observer"        # the subject of gap and clock_back events
REFUSED, BROKEN, OFF_MACOS = 20, 23, 2


class Organ(Protocol):
    def poll(self, now: int) -> list[Event]: ...

    def snapshot(self) -> dict[str, str]: ...


Organs = Mapping[str, Organ]


@dataclass(frozen=True)
class Clock:
    wall: Callable[[], float]
    mono: Callable[[], float]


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
            "connections": ConnectionOrgan(executions.subject_of),
            "startup": StartupOrgan(guard, store.snapshot_get("startup")),
            "self": SelfOrgan(home, guard, store.snapshot_get("self")),
            "signins": SigninOrgan(store.snapshot_get("signins"))}


def _meta_int(st: Store, key: str) -> int | None:
    value = st.meta_get(key)
    try:
        return int(value) if value is not None else None
    except ValueError:
        return None


def _cpu() -> float:
    """CPU seconds of this process and its children together."""
    used = 0.0
    for who in (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN):
        usage = resource.getrusage(who)
        used += usage.ru_utime + usage.ru_stime
    return used


class Observer:
    """One cell's loop over one open record. Built warm: the engine has applied the record's last window."""

    def __init__(self, folder: Path, store: Store, organs: Organs, rules: Rules, clock: Clock) -> None:
        self._folder = Path(folder)
        self._store = store
        self._organs = organs
        self._rules = rules
        self._clock = clock
        self._last_tick = _meta_int(store, "last_tick")
        self._high = _meta_int(store, "clock_high")
        self._hold = _meta_int(store, "prune_hold")       # the UTC day after a jump ahead: no prune on it
        stretch = _meta_int(store, "stretch")
        self._stretch = stretch if stretch in (1, 2, 4) else 1
        self._last_count = _meta_int(store, "last_count")
        self._ran: dict[str, float] = {}                  # organ -> monotonic time of its last run
        self._failed: dict[tuple[str, str, str], float] = {}
        self._pruned: int | None = None
        now = int(clock.wall())
        mono = clock.mono()
        self._cost_at, self._cost_cpu, self._low_since = mono, _cpu(), None
        at = max(now, self._high if self._high is not None else now) + 1
        self._engine = evidence.warmed(rules, *store.warmup(at, rules.window))
        self._check_clock(now)

    # --- recording -----------------------------------------------------------------------------------------------

    def _record(self, event: Event) -> None:
        """Store the event, apply it, touch its keys no earlier than the highest wall time, store its verdicts."""
        self._store.add_event(event)
        applied = self._engine.apply(event)
        seen = self._high if self._high is not None else event.ts
        for key, kind in applied.keys:
            self._store.touch(key, kind, seen)
        for verdict in applied.verdicts:
            self._store.add_verdict(verdict.ts, verdict.subject, verdict.score, verdict.verdict, verdict.facts,
                                    self._rules.id)

    def _check_clock(self, now: int) -> None:
        """A jump ahead holds the day's prune; a step back or a gap since the last tick is recorded once."""
        if self._high is not None and now > self._high + DAY:
            self._hold = now // DAY
            self._store.meta_set("prune_hold", str(self._hold))
        self._high = now if self._high is None else max(self._high, now)
        last, self._last_tick = self._last_tick, now
        if last is None:
            return
        if now < last:
            self._record(Event(now, "clock_back", SUBJECT, {"from": last, "to": now}))
        elif now - last > GAP:
            self._record(Event(now, "gap", SUBJECT, {"from": last, "to": now}))

    def _failure_due(self, name: str, event: Event, mono: float) -> bool:
        why, scope = event.attrs.get("why"), event.attrs.get("scope")
        key = (name, why if isinstance(why, str) else "", scope if isinstance(scope, str) else "")
        last = self._failed.get(key)
        if last is not None and mono - last < FAILURE_EVERY:
            return False
        self._failed[key] = mono
        return True

    @staticmethod
    def _failure(name: str, now: int, error: BaseException) -> Event:
        return Event(now, "organ_failure", f"organ:{name}", {"why": type(error).__name__})

    def _poll(self, name: str, organ: Organ, now: int) -> list[Event]:
        try:
            events = list(organ.poll(now))
            if not all(isinstance(event, Event) for event in events):
                raise TypeError("an organ returned something that is not an event")
            return events
        except Exception as error:                        # an organ never stops the tick
            return [self._failure(name, now, error)]

    def _snapshot(self, name: str, organ: Organ, now: int) -> tuple[dict[str, str] | None, list[Event]]:
        try:
            values = dict(organ.snapshot())
            if not all(isinstance(k, str) and isinstance(v, str) for k, v in values.items()):
                raise TypeError("a snapshot holds something that is not text")
            return values, []
        except Exception as error:
            return None, [self._failure(name, now, error)]

    # --- the tick ------------------------------------------------------------------------------------------------

    def tick(self) -> None:
        now = int(self._clock.wall())
        mono = self._clock.mono()
        self._check_clock(now)
        for name in INTERVALS:
            organ = self._organs.get(name)
            if organ is None:
                continue
            last = self._ran.get(name)
            if last is not None and mono - last < INTERVALS[name] * self._stretch:
                continue
            self._ran[name] = mono
            events = self._poll(name, organ, now)
            values, failed = self._snapshot(name, organ, now)
            for event in events + failed:
                if event.kind == "organ_failure" and not self._failure_due(name, event, mono):
                    continue
                self._record(event)
            if values is not None:                        # events first, the snapshot last
                self._store.snapshot_set(name, values)
                if name == "executions":
                    self._last_count = len(values)
        self._measure(mono)
        self._store.meta_set("last_tick", str(now))
        if self._last_count is not None:
            self._store.meta_set("last_count", str(self._last_count))
        self._store.meta_set("stretch", str(self._stretch))
        self._store.meta_set("clock_high", str(self._high))
        self._prune(now)

    def _measure(self, mono: float) -> None:
        elapsed = mono - self._cost_at
        if elapsed < COST_EVERY:
            return
        cpu = _cpu()
        share = (cpu - self._cost_cpu) / elapsed
        if share > BUDGET:
            self._stretch = min(MAX_STRETCH, self._stretch * 2)
            self._low_since = None
        elif share < BUDGET / 2:
            if self._low_since is None:
                self._low_since = self._cost_at
            if mono - self._low_since >= RELAX_AFTER:
                self._stretch = max(1, self._stretch // 2)
                self._low_since = mono
        else:
            self._low_since = None
        self._cost_at, self._cost_cpu = mono, cpu

    def _prune(self, now: int) -> None:
        """Once per UTC day, never on the day the clock jumped ahead. No events() iterator is open here."""
        day = now // DAY
        if day == self._pruned or day == self._hold:
            return
        self._pruned = day
        self._store.prune(now)
        store.drop_old_aside(self._folder, now)

    def save(self) -> None:
        """Save every organ's snapshot, as when the loop ends."""
        for name in INTERVALS:
            organ = self._organs.get(name)
            if organ is None:
                continue
            values, _ = self._snapshot(name, organ, int(self._clock.wall()))
            if values is not None:
                self._store.snapshot_set(name, values)


# --- run -------------------------------------------------------------------------------------------------------------

def _why(error: BaseException) -> str:
    if isinstance(error, safety.Refused):
        return error.reason
    if isinstance(error, OSError) and error.strerror:
        return error.strerror
    return f"{type(error).__name__}: {error}" if str(error) else type(error).__name__


def _open(folder: Path, now: int) -> Store | int:
    """The record, recovered when it is broken; or the exit code."""
    moved = False
    for round_ in range(OPEN_ROUNDS + 1):
        try:
            st = store.Store.open(folder)
            break
        except StoreBroken as error:
            if round_ == OPEN_ROUNDS:
                say(f"the record is still broken after {OPEN_ROUNDS} moves aside: {visible(error)}")
                return BROKEN
            try:
                moved = store.move_aside(folder, now) is not None or moved
            except (OSError, sqlite3.Error) as failed:
                say(f"the broken record could not be moved aside: {visible(_why(failed))}")
                return BROKEN
        except (OSError, sqlite3.Error) as error:
            say(f"the record could not be opened: {visible(_why(error))}")
            return BROKEN
    if moved:
        st.meta_set("reset_at", str(now))
    return st


def _rules(folder: Path, st: Store) -> Rules:
    try:
        loaded = rules.load(folder)
    except ValueError as error:
        text = str(error)[:200]
        say(f"the local rules file cannot be used, the packaged rules are used: {visible(text)}")
        st.meta_set("rules_error", text)
        return rules.load(None)
    if st.meta_get("rules_error"):
        st.meta_set("rules_error", "")
    return loaded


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
        say(f"the cell's folder cannot be used: {visible(_why(error))}")
        return BROKEN
    if lock is None:
        say("another gate sense run is running")
        return refused
    try:
        clock = Clock(time.time, time.monotonic)
        opened = _open(folder, int(clock.wall()))
        if isinstance(opened, int):
            return opened
        st = opened
        try:
            return _serve(home, folder, st, guard, clock, once, stop)
        finally:
            st.close()
    finally:
        os.close(lock)                                    # closing the descriptor releases the lock


def _serve(home: Home, folder: Path, st: Store, guard: safety.Guard, clock: Clock, once: bool,
           stop: Callable[[], bool] | None) -> int:
    try:
        rule_set = _rules(folder, st)
        watcher = Observer(folder, st, live_organs(home, st, guard), rule_set, clock)
    except StoreBroken as error:
        say(f"the record broke while the cell started; the next start recovers it: {visible(error)}")
        return BROKEN
    except sqlite3.Error as error:
        say(f"the record could not be read: {visible(_why(error))}")
        return BROKEN
    stopped: list[bool] = []
    previous = None if once else signal.signal(signal.SIGTERM, lambda signum, frame: stopped.append(True))
    try:
        code = _loop(watcher, once, stop, stopped)
    finally:
        if previous is not None:
            signal.signal(signal.SIGTERM, previous)
    if code == 0:                                         # after a tick that failed part-way, a snapshot could
        try:                                              # be ahead of the events it stands for
            watcher.save()
        except (StoreBroken, sqlite3.Error):
            return BROKEN
    return code


def _loop(watcher: Observer, once: bool, stop: Callable[[], bool] | None, stopped: list[bool]) -> int:
    failures = 0
    while True:
        try:
            watcher.tick()
            failures = 0
        except StoreBroken as error:
            say(f"the record broke; the next start recovers it: {visible(error)}")
            return BROKEN
        except Exception as error:
            failures += 1
            if once or failures >= MAX_FAILING_TICKS:
                say(f"the cell stops after {failures} failing tick(s): {visible(type(error).__name__)}")
                return BROKEN
        if once or stopped or (stop is not None and stop()):
            return 0
        time.sleep(SLEEP)
