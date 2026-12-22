"""The observer: scheduling, recording, restarts, the clocks, cost, pruning, writes and a safe start. Everything under
tmp_path.

Body tests drive `Observer` with scripted organs and scripted clocks. Tests of `run` need macOS (it returns 2
elsewhere); they set HOME to a stand-in first, and only those that say so build the real organs.
"""

from __future__ import annotations

import collections
import contextlib
import dataclasses
import gc
import json
import os
import random
import re
import shutil
import signal
import sqlite3
import subprocess
import sys
import time
import types
from pathlib import Path

import pytest
import sense_touch
from sense_helpers import events_held, wait_for

from tesseract_gate.home import Home
from tesseract_gate.sense import INTERVALS, RETAIN_DAYS, evidence, observer, rules, safety, store
from tesseract_gate.sense.model import FACTS, Event, ExecKey, Identity
from tesseract_gate.sense.observer import Clock, Observer
from tesseract_gate.sense.organs import executions
from tesseract_gate.sense.organs.connections import ConnectionOrgan
from tesseract_gate.sense.store import Store, StoreBroken

macos = pytest.mark.skipif(sys.platform != "darwin", reason="macOS organ")
MIN, HOUR, DAY, YEAR = 60, 3600, 86_400, 365 * 86_400
T0 = 1_800_000_000 - (1_800_000_000 % DAY) + HOUR         # one hour into a UTC day
Y2001 = 978_307_200                                       # where a Mac's clock begins when its battery is dead
# The tests' own rule set: what the shipped file weighs may change without a word about the observer.
RULES = rules.parse(json.dumps({"v": 1, "alert_at": 70, "act_at": 100, "window": 90_000, "weights": {
    **dict.fromkeys(FACTS, 0), "new_identity": 10, "new_code": 20, "user_writable_start": 30, "new_destination": 30,
    "startup_new": 40, "startup_changed": 40, "started_by_startup": 30, "new_signin_source": 70,
    "gate_file_changed": 70}}).encode())
PROGRAM = "program:code:" + "ab" * 20
OTHER = "program:code:" + "cd" * 20
AGENT_PATH = "/Users/someone/agent"
PLIST = "/Users/someone/Library/LaunchAgents/agent.plist"
FULL = "database or disk is full"


# --- nothing stays open, and nothing hangs ---------------------------------------------------------------------------

REAL_OPEN = Store.open.__func__
OPENED: list[Store] = []


def open_store(folder) -> Store:
    """The record, closed again when the test ends."""
    st = REAL_OPEN(Store, folder)
    OPENED.append(st)
    return st


class Hung(BaseException):
    """Not an Exception: the loop under test counts those as failing ticks and goes on."""


@pytest.fixture(autouse=True)
def nothing_stays_open_or_hangs():
    """A loop without an end fails its test. When the test is over, close what it opened, then collect: a record or a
    pipe that anything else left open warns here, in the test that left it, and under `-W error` fails it."""
    def fired(signum, frame):
        raise Hung("the test took more than a minute")

    previous = signal.signal(signal.SIGALRM, fired)
    signal.alarm(60)
    try:
        yield
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)
    while OPENED:
        OPENED.pop().close()
    gc.collect()


# --- the scripted world ----------------------------------------------------------------------------------------------

class FakeClock:
    """A Mac's three clocks. Awake, all of them move (`step`). Asleep, the scheduling clock stands still. When somebody
    sets the wall clock (`set_by`), no time passes."""

    def __init__(self, wall: float = T0, mono: float = 1000.0) -> None:
        self.wall, self.mono, self.asleep = wall, mono, 0.0

    def clock(self) -> Clock:
        return Clock(lambda: self.wall, lambda: self.mono, lambda: self.mono + self.asleep)

    def step(self, seconds: float) -> None:
        self.wall += seconds
        self.mono += seconds

    def sleep(self, seconds: float) -> None:
        self.wall += seconds
        self.asleep += seconds

    def set_by(self, seconds: float) -> None:
        self.wall += seconds

    def off(self, seconds: float) -> None:
        """The Mac was shut down and is started again: only the wall clock went on."""
        self.wall += seconds
        self.mono, self.asleep = 20.0, 0.0


class Scripted:
    """An organ that replays prepared polls. Each poll is a list of events or event makers (`now -> Event`), or an
    exception to raise; after the script it returns `rest` (a list, or an exception raised every time)."""

    def __init__(self, polls=(), rest=(), snap=None) -> None:
        self.polls = list(polls)
        self.rest = rest
        self.snap = dict(snap or {})
        self.calls: list[int] = []

    def poll(self, now):
        self.calls.append(now)
        item = self.polls.pop(0) if self.polls else self.rest
        if isinstance(item, BaseException):
            raise item
        return [e(now) if callable(e) else e for e in item]

    def snapshot(self):
        return dict(self.snap)


class Items:
    """Shaped like the startup organ: `world` (path -> program) against what it knows from the record; each change is
    reported once and then known."""

    def __init__(self, world, known) -> None:
        self.world, self.known = world, dict(known)

    def poll(self, now):
        out = []
        for path, program in self.world.items():
            before = self.known.get(path)
            if before != program:
                self.known[path] = program
                out.append(self.event(now, path, program, "new" if before is None else "changed"))
        return out

    def event(self, now, path, program, change):
        return startup_item(path, program, change)(now)

    def snapshot(self):
        return dict(self.known)


class Programs:
    """Shaped like the executions organ: `world` maps what runs (its key) to the maker of its exec_start."""

    def __init__(self, world, known) -> None:
        self.world, self.open = world, dict(known)

    def poll(self, now):
        out = [Event(now, "exec_end", self.open.pop(key), {"exec": key, "while_down": False})
               for key in [key for key in self.open if key not in self.world]]
        for key, make_event in self.world.items():
            if key not in self.open:
                out.append(make_event(now))
                self.open[key] = out[-1].subject
        return out

    def snapshot(self):
        return dict(self.open)


class Links:
    """Shaped like the connections organ: nothing is kept over a restart, every live connection is told once."""

    def __init__(self, world) -> None:
        self.world, self.told = world, set()

    def poll(self, now):
        out = [connection(*link)(now) for link in self.world if link not in self.told]
        self.told |= set(self.world)
        return out

    def snapshot(self):
        return {}


def exec_start(subject=PROGRAM, *, cls="unsigned", location="downloads", path="/tmp/x", **extra):
    def make(now):
        attrs = {"exec": f"{abs(hash(subject)) % 30000}.1.1", "cls": cls, "location": location, "path": path,
                 "ppid": 77, "launchd_child": False, "self": False, "script": None, "script_path": None}
        attrs.update(extra)
        return Event(now, "exec_start", subject, attrs)
    return make


def connection(subject=PROGRAM, remote="203.0.113.7:443"):
    return lambda now: Event(now, "connection", subject, {"remote": remote, "proto": "TCP", "direction": "out"})


def failure(organ, why="it broke", **extra):
    return lambda now: Event(now, "organ_failure", f"organ:{organ}", {"why": why, **extra})


def startup_item(path, program, change="new"):
    return lambda now: Event(now, "startup_item", f"startup:{path}", {
        "change": change, "scope": "user", "readable": True, "why": None, "label": "x", "program": program,
        "program_location": "user_writable", "script": None, "inline": False})


@pytest.fixture
def folder(tmp_path):
    path = tmp_path / "sense"
    path.mkdir(mode=0o700)
    return path


def make(folder, organs, fake, rule_set=RULES):
    st = open_store(folder)
    return st, Observer(folder, st, organs, rule_set, fake.clock())


def stored(st, *kinds):
    return [e for e in st.events() if not kinds or e.kind in kinds]


def told(st, *kinds):
    """Kind and attributes of what the observer says about itself, in stored order."""
    return [(e.kind, dict(e.attrs)) for e in stored(st, *(kinds or ("gap", "clock_back", "clock_set")))]


def all_verdicts(st):
    """Every verdict in the order it was stored."""
    rows = sorted(st.verdicts(-2 ** 62, 2 ** 62), key=lambda row: row["id"])
    return [(r["ts"], r["subject"], r["score"], r["verdict"], tuple(json.loads(r["facts"]))) for r in rows]


def entity(st, key):
    rows = st._query("SELECT first_seen, last_seen FROM entities WHERE key = ?", (key,))
    return tuple(rows[0]) if rows else None


def refuse(monkeypatch, method, when=lambda *args: True, error=None):
    """Make one of the record's writes fail while `when` says so; returns a list that fills with the refusals."""
    real, refused = getattr(Store, method), []

    def refusing(self, *args, **kw):
        if when(*args):
            refused.append(args)
            raise error if error is not None else sqlite3.OperationalError(FULL)
        return real(self, *args, **kw)

    monkeypatch.setattr(Store, method, refusing)
    return refused


# --- one tick --------------------------------------------------------------------------------------------------------

def test_events_are_stored_touched_and_scored(folder):
    fake = FakeClock()
    organs = {"executions": Scripted([[exec_start(), connection()]])}
    st, obs = make(folder, organs, fake)
    obs.tick()
    events = stored(st)
    assert [e.kind for e in events] == ["exec_start", "connection"]
    assert all(e.ts == T0 for e in events)
    assert entity(st, PROGRAM) == (T0, T0)
    assert entity(st, f"dest:{PROGRAM}:203.0.113.7:443") == (T0, T0)
    (verdict,) = all_verdicts(st)
    assert verdict[:4] == (T0, PROGRAM, 80, "would_alert")
    assert {"new_code", "new_destination", "user_writable_start"} <= set(verdict[4])
    assert st.verdicts(T0, T0 + 1)[0]["rules_id"] == RULES.id
    assert st.meta_get("last_tick") == str(T0) and st.meta_get("stretch") == "1"
    assert st.meta_get("clock_high") is None and st.meta_get("prune_hold") is None        # an earlier version's


def test_an_organ_runs_only_when_its_interval_has_passed(folder):
    fake = FakeClock()
    organs = {name: Scripted() for name in INTERVALS}
    st, obs = make(folder, organs, fake)
    for _ in range(31):                     # mono 1000 .. 1030, one tick a second
        obs.tick()
        fake.step(1)
    assert len(organs["executions"].calls) == 17          # 0, 2, ..., 14, then 15 with the connections, 17, ..., 29, 30
    assert len(organs["connections"].calls) == 3          # 0, 15, 30
    assert [len(organs[n].calls) for n in ("startup", "self", "signins")] == [1, 1, 1]
    fake.step(1599 - fake.mono)                           # mono 1599: signins not yet due, self is
    obs.tick()
    assert len(organs["signins"].calls) == 1 and len(organs["self"].calls) == 2
    fake.step(1)                                          # mono 1600: 600 s after its first run
    obs.tick()
    assert len(organs["signins"].calls) == 2


class Noting(Scripted):
    """Writes down when it is asked, in a list that it shares with the others."""

    def __init__(self, name, order) -> None:
        super().__init__()
        self.name, self.order = name, order

    def poll(self, now):
        self.order.append((self.name, now))
        return []


def test_organs_run_in_the_stated_order(folder):
    fake, order = FakeClock(), []
    organs = {name: Noting(name, order) for name in reversed(list(INTERVALS))}
    st, obs = make(folder, organs, fake)
    obs.tick()
    assert [name for name, _ in order] == ["executions", "connections", "startup", "self", "signins"]


@pytest.mark.parametrize("stretch", [1, 2, 4])
def test_connections_that_are_due_bring_the_look_at_what_runs_forward(folder, stretch):
    """A listed connection needs to know whose it is, so that look comes first in the same tick, whatever its own
    interval says. Without connections to look at it comes as often as before."""
    fake, order = FakeClock(), []
    st = open_store(folder)
    st.meta_set("stretch", str(stretch))
    obs = Observer(folder, st, {name: Noting(name, order) for name in ("executions", "connections")}, RULES,
                   fake.clock())
    for _ in range(8 * 15 * stretch + 1):
        obs.tick()
        fake.step(1)
    at = {name: [now - T0 for who, now in order if who == name] for name in ("executions", "connections")}
    assert at["connections"] == [n * 15 * stretch for n in range(9)]
    for now in at["connections"]:
        assert order.index(("executions", T0 + now)) + 1 == order.index(("connections", T0 + now)), now
    between = {late - early for early, late in zip(at["executions"], at["executions"][1:])}
    assert max(between) == 2 * stretch and len(at["executions"]) == len(set(at["executions"]))
    obs.rebuild({"executions": Noting("executions", order)})
    order.clear()
    for _ in range(20 * stretch):
        obs.tick()
        fake.step(1)
    assert len(order) == 10


def test_a_raising_organ_is_recorded_and_the_others_still_run(folder):
    fake = FakeClock()
    organs = {"executions": Scripted(rest=OSError("secret /path/in/message")),
              "connections": Scripted([[connection()]])}
    st, obs = make(folder, organs, fake)
    obs.tick()
    failures = stored(st, "organ_failure")
    assert len(failures) == 1
    assert failures[0].subject == "organ:executions"
    assert dict(failures[0].attrs) == {"why": "OSError"}
    assert len(stored(st, "connection")) == 1
    assert organs["connections"].calls == [T0]


def test_a_snapshot_that_raises_is_recorded_and_the_tick_goes_on(folder):
    fake = FakeClock()

    class BadSnapshot(Scripted):
        def snapshot(self):
            raise KeyError("x")

    organs = {"executions": BadSnapshot([[exec_start()]]), "connections": Scripted(snap={"a": "b"})}
    st = open_store(folder)
    st.snapshot_set("executions", {"7.1.1": PROGRAM})
    obs = Observer(folder, st, organs, RULES, fake.clock())
    obs.tick()
    assert [dict(e.attrs) for e in stored(st, "organ_failure")] == [{"why": "KeyError"}]
    assert st.snapshot_get("connections") == {"a": "b"}
    assert st.snapshot_get("executions") == {"7.1.1": PROGRAM}       # what was known stays known


class Gives:
    """An organ whose poll and snapshot give exactly this."""

    def __init__(self, events, snap) -> None:
        self.events, self.snap = events, snap

    def poll(self, now):
        return self.events

    def snapshot(self):
        return self.snap


@pytest.mark.parametrize("events, snap, why", [
    ([5], {}, "TypeError"), (None, {}, "TypeError"), ([], {"a": 5}, "TypeError"), ([], {5: "a"}, "TypeError"),
    ([], None, "TypeError"), ([], {"a": "\ud800"}, "UnicodeEncodeError"), ([], {"\ud800": "a"}, "UnicodeEncodeError")])
def test_what_is_no_event_or_no_text_is_a_failure_of_its_organ(folder, events, snap, why):
    st = open_store(folder)
    st.snapshot_set("startup", {"old": "1"})
    obs = Observer(folder, st, {"startup": Gives(events, snap), "self": Scripted(snap={"a": "b"})}, RULES,
                   FakeClock().clock())
    obs.tick()
    assert [(e.subject, dict(e.attrs)) for e in stored(st)] == [("organ:startup", {"why": why})]
    assert st.snapshot_get("startup") == {"old": "1"} and st.snapshot_get("self") == {"a": "b"}
    assert st.meta_get("last_tick") == str(T0)


def test_organ_failure_is_recorded_once_an_hour(folder):
    fake = FakeClock()
    organs = {"executions": Scripted(rest=RuntimeError("x")),
              "connections": Scripted(rest=[failure("connections", "lsof gave no answer"), connection()])}
    st, obs = make(folder, organs, fake)
    for _ in range(7):                      # 0, 600, ..., 3600 s
        obs.tick()
        fake.step(600)
    raised = [e for e in stored(st, "organ_failure") if e.subject == "organ:executions"]
    returned = [e for e in stored(st, "organ_failure") if e.subject == "organ:connections"]
    assert [e.ts for e in raised] == [T0, T0 + 3600]
    assert [e.ts for e in returned] == [T0, T0 + 3600]
    assert len(stored(st, "connection")) == 7              # the poll's other events are all kept


def test_a_failure_whose_own_write_failed_is_told_by_the_next_tick(folder, monkeypatch):
    fake, organs = FakeClock(), {"executions": Scripted(rest=[failure("executions")])}
    st, obs = make(folder, organs, fake)
    with monkeypatch.context() as patch:
        refuse(patch, "add_event")
        with pytest.raises(sqlite3.OperationalError):
            obs.tick()
    fake.step(1)
    obs.rebuild(organs)
    obs.tick()
    assert [e.ts for e in stored(st)] == [T0 + 1]


def test_an_organ_failure_is_told_again_on_another_utc_day(folder):
    """A Mac that is awake for twenty minutes a day: each day's report must say that an organ sees nothing."""
    fake = FakeClock(wall=T0 + 22 * HOUR)                  # an hour before a UTC midnight
    organs = {"executions": Scripted(rest=RuntimeError("x")),
              "startup": Scripted(rest=[failure("startup", "could not be listed", scope="user"),
                                        failure("startup", "could not be listed", scope="daemon")])}
    st, obs = make(folder, organs, fake)
    days = []
    for _ in range(5):
        for _ in range(20):
            obs.tick()
            fake.step(MIN)
        days.append(int(fake.wall) // DAY)
        fake.sleep(DAY - 20 * MIN)
    found = collections.Counter((e.ts // DAY, e.subject, e.attrs.get("scope")) for e in stored(st, "organ_failure"))
    assert found == {(day, *what): 1 for day in days for what in (
        ("organ:executions", None), ("organ:startup", "user"), ("organ:startup", "daemon"))}
    fake.wall = (int(fake.wall) // DAY + 1) * DAY - 5 * MIN                # five minutes before midnight
    before = len(stored(st, "organ_failure"))
    for _ in range(50):                     # and an hour is still an hour within one day
        obs.tick()
        fake.step(MIN)
    assert len(stored(st, "organ_failure")) == before + 6


def test_a_clock_that_goes_back_over_midnight_and_forth_repeats_no_failure(folder):
    """Within a day it is told at most once an hour, whichever day the clock came from."""
    midnight = (T0 // DAY + 1) * DAY
    fake = FakeClock(wall=midnight - 10)
    st, obs = make(folder, {"executions": Scripted(rest=RuntimeError("x"))}, fake)
    for by in (20, -20, 20, -20, 20):
        obs.tick()
        fake.set_by(by)
        fake.step(2)
    assert [e.ts for e in stored(st, "organ_failure")] == [midnight - 10, midnight + 12]


def test_the_hour_between_two_failures_is_on_the_scheduling_clock(folder):
    fake = FakeClock()
    st, obs = make(folder, {"executions": Scripted(rest=RuntimeError("x"))}, fake)
    obs.tick()
    fake.set_by(2 * HOUR)
    fake.step(2)
    obs.tick()
    assert len(stored(st, "organ_failure")) == 1
    fake.set_by(-2 * HOUR)
    fake.step(HOUR - 2)
    obs.tick()
    assert len(stored(st, "organ_failure")) == 2


def test_organ_failures_are_limited_by_organ_reason_and_scope(folder):
    fake = FakeClock()
    organs = {"connections": Scripted([[failure(f"made-up-{n}", "a name of its own")] for n in range(60)]),
              "startup": Scripted(rest=[failure("startup", "could not be listed", scope="user"),
                                        failure("startup", "could not be listed", scope="system"),
                                        failure("startup", "another reason", scope="user")]),
              "self": Scripted(rest=[failure("self", "could not be listed")]),
              "signins": Scripted(rest=[failure("signins", "could not be listed")])}
    st, obs = make(folder, organs, fake)
    for _ in range(60):                     # one hour of polls, a minute apart
        obs.tick()
        fake.step(60)
    failures = stored(st, "organ_failure")
    keys = sorted((e.subject, e.attrs["why"], e.attrs.get("scope")) for e in failures)
    assert keys == [("organ:made-up-0", "a name of its own", None),       # the organ that was polled counts
                    ("organ:self", "could not be listed", None),
                    ("organ:signins", "could not be listed", None),
                    ("organ:startup", "another reason", "user"),
                    ("organ:startup", "could not be listed", "system"),
                    ("organ:startup", "could not be listed", "user")]


def test_snapshots_are_saved_after_the_events(folder):
    fake = FakeClock()
    order = []

    class Noting(Store):
        def add_event(self, event):
            order.append(("event", event.kind))
            return super().add_event(event)

        def snapshot_set(self, organ, values):
            order.append(("snapshot", organ))
            return super().snapshot_set(organ, values)

    plain = open_store(folder)
    st = Noting(plain._conn)
    organs = {"executions": Scripted([[exec_start(), connection()]], snap={"1.2.3": PROGRAM}),
              "connections": Scripted([[connection(remote="198.51.100.1:80")]], snap={"a": "b"})}
    obs = Observer(folder, st, organs, RULES, fake.clock())
    obs.tick()
    assert order == [("event", "exec_start"), ("event", "connection"), ("event", "connection"),
                     ("snapshot", "executions"), ("snapshot", "connections")]      # when every organ has run
    assert st.snapshot_get("executions") == {"1.2.3": PROGRAM}
    assert st.meta_get("last_count") == "1"


def test_the_count_of_open_executions_is_the_executions_organs_own(folder):
    fake = FakeClock()
    running = {"1.1.1": PROGRAM, "2.1.1": OTHER}
    st, obs = make(folder, {"executions": Scripted(snap=running), "startup": Scripted(snap={PLIST: "x"})}, fake)
    obs.tick()
    assert st.meta_get("last_count") == "2"
    st.close()
    fake.step(60)
    st, obs = make(folder, {"executions": Scripted(rest=OSError("x"))}, fake)
    obs.tick()                              # a start whose first look fails knows no other count
    assert st.meta_get("last_count") == "2"


def test_live_equals_replay(folder):
    fake = FakeClock()
    script = [[exec_start(), connection()], [exec_start(OTHER)], [connection(OTHER)],
              [startup_item("/Users/someone/Library/LaunchAgents/a.plist", "/tmp/a")]]
    st, obs = make(folder, {"executions": Scripted(script[:2])}, fake)
    obs.tick()
    fake.step(2)
    obs.tick()
    st.close()
    fake.step(30)
    st, obs = make(folder, {"executions": Scripted(script[2:])}, fake)
    obs.tick()
    fake.step(2)
    obs.tick()
    engine = evidence.Engine(RULES)
    replayed = [v for e in st.events() for v in engine.apply(e).verdicts]
    live = all_verdicts(st)
    assert len(live) == 2 and live[1][0] > T0 + 30         # the second rose after the restart
    assert live == [(v.ts, v.subject, v.score, v.verdict, v.facts) for v in replayed]


# --- nothing is lost -------------------------------------------------------------------------------------------------

class World:
    """What is there on the Mac, whether the cell runs or not."""

    def __init__(self) -> None:
        self.programs, self.items, self.links = {}, {}, []

    def organs(self, st):
        """As `live_organs` builds them: each from its snapshot in the record."""
        return {"executions": Programs(self.programs, st.snapshot_get("executions")),
                "connections": Links(self.links), "startup": Items(self.items, st.snapshot_get("startup"))}


STORY = (
    lambda w: w.programs.update({"1.1.1": exec_start()}),
    lambda w: w.links.append((PROGRAM, "203.0.113.7:443")),                          # the program would alert
    lambda w: w.programs.update({"2.1.1": exec_start(OTHER, location="user_writable", path=AGENT_PATH,
                                                     launchd_child=True, ppid=1)}),
    lambda w: w.items.update({PLIST: AGENT_PATH}),                                   # the other one too, by its item
    lambda w: w.links.append((OTHER, "198.51.100.9:443")),                           # and would act
    lambda w: w.programs.pop("1.1.1"),
    lambda w: w.items.update({PLIST: AGENT_PATH + "2"}),                             # the item would alert
    *[lambda w: None] * 5,                                                           # long enough for a prune
)


class Killed(BaseException):
    pass


class Tripwire:
    """The record's connection, stopped just before its k-th write (a statement that writes, or a commit): the write
    fails once, or the cell is killed there. `count` goes on over a restart."""

    def __init__(self, conn, how, k, count) -> None:
        self.conn, self.how, self.k, self.count, self.writing = conn, how, k, count, False

    def __getattr__(self, name):
        return getattr(self.conn, name)

    def _step(self, sql) -> None:
        self.writing = self.writing or sql == "BEGIN IMMEDIATE"
        if self.writing and sql.startswith(("INSERT", "UPDATE", "DELETE", "COMMIT")):
            self.count[0] += 1
            if self.count[0] == self.k:
                raise Killed if self.how == "killed" else sqlite3.OperationalError(FULL)
        if sql in ("COMMIT", "ROLLBACK"):
            self.writing = False

    def execute(self, sql, *args):
        self._step(sql)
        return self.conn.execute(sql, *args)

    def executemany(self, sql, *args):
        self._step(sql)
        return self.conn.executemany(sql, *args)


def lived(folder, how=None, k=0):
    """The story once, a tick a minute, with ten minutes asleep in it. What the record holds at the end, and the number
    of writes it took."""
    folder.mkdir(mode=0o700)
    world, fake, count = World(), FakeClock(), [0]
    st = obs = None
    for number, change in enumerate(STORY):
        change(world)
        if number == 5:
            fake.sleep(10 * MIN)
        try:
            if obs is None:
                st = open_store(folder)
                st._conn = Tripwire(st._conn, how, k, count)
                obs = Observer(folder, st, world.organs(st), RULES, fake.clock())
            elif obs.stale:
                obs.rebuild(world.organs(st))              # what the loop does before it goes on
            obs.tick()
        except Killed:
            st.close()
            st = obs = None
        except sqlite3.OperationalError as error:
            assert str(error) == FULL
        fake.step(MIN)
    st = open_store(folder)
    events = {(e.kind, e.subject, e.attrs.get("exec") or e.attrs.get("remote") or e.attrs.get("program"))
              for e in stored(st) if e.kind != "gap"}
    engine = evidence.Engine(RULES)
    found = {"events": events, "keys": set(st.entities_before(2 ** 62)), "gaps": len(stored(st, "gap")),
             "verdicts": collections.Counter(v[1:4] for v in all_verdicts(st)),
             "replayed": collections.Counter((v.subject, v.score, v.verdict)
                                             for e in st.events() for v in engine.apply(e).verdicts)}
    return found, count[0]


@pytest.mark.parametrize("how", ["failed", "killed"])
def test_a_failure_or_a_kill_at_any_write_loses_nothing(tmp_path, how):
    whole, writes = lived(tmp_path / "whole")
    assert len(whole["events"]) == 7 and sum(whole["verdicts"].values()) == 4 and whole["gaps"] == 1
    assert whole["replayed"] == whole["verdicts"] and writes > 50
    for k in range(1, writes + 1):
        found, _ = lived(tmp_path / f"at{k}", how, k)
        for part in whole:                  # no event, key or verdict is missing; no verdict and no gap comes twice
            assert found[part] == whole[part], (how, k, part)


def test_a_tick_that_fails_moves_nothing_and_the_next_one_repeats_it(folder, monkeypatch):
    fake, world = FakeClock(), World()
    st = open_store(folder)
    obs = Observer(folder, st, world.organs(st), RULES, fake.clock())
    obs.tick()
    world.programs["1.1.1"], world.items[PLIST] = exec_start(), AGENT_PATH
    fake.step(MIN)
    with monkeypatch.context() as patch:
        refused = refuse(patch, "add_event", when=lambda event: event.kind == "startup_item")
        with pytest.raises(sqlite3.OperationalError):
            obs.tick()
        assert len(refused) == 1
    with pytest.raises(RuntimeError):
        obs.tick()                          # its organs already know what the record does not
    obs.save()                              # a stop now writes nothing either
    assert st.snapshot_get("executions") == st.snapshot_get("startup") == {}
    assert st.meta_get("last_tick") == str(T0)
    assert obs.stale
    obs.rebuild(world.organs(st))
    assert not obs.stale
    fake.step(1)
    obs.tick()
    assert [e.ts for e in stored(st, "startup_item")] == [T0 + 61]
    assert [e.ts for e in stored(st, "exec_start")] == [T0 + 60, T0 + 61]        # repeated, not lost
    assert st.snapshot_get("startup") == {PLIST: AGENT_PATH} and set(st.snapshot_get("executions")) == {"1.1.1"}


def test_a_failing_stretch_becomes_one_gap(folder, monkeypatch):
    fake = FakeClock()
    organs = {"executions": Scripted(rest=[exec_start()])}
    st, obs = make(folder, organs, fake)
    obs.tick()
    with monkeypatch.context() as patch:
        refuse(patch, "add_event")
        for _ in range(5):
            fake.step(MIN)
            if obs.stale:
                obs.rebuild(organs)
            with pytest.raises(sqlite3.OperationalError):
                obs.tick()
    fake.step(MIN)
    obs.rebuild(organs)
    obs.tick()
    assert told(st) == [("gap", {"from": T0, "to": T0 + 6 * MIN})]


def test_starts_that_do_not_finish_their_first_tick_leave_one_gap(folder, monkeypatch):
    fake = FakeClock()
    st, obs = make(folder, {"executions": Scripted()}, fake)
    obs.tick()
    st.close()
    fake.step(600)                          # shut down for ten minutes
    for _ in range(3):
        st, obs = make(folder, {"executions": Scripted([[exec_start()]])}, fake)
        with monkeypatch.context() as patch:
            refuse(patch, "meta_set")
            with pytest.raises(sqlite3.OperationalError):
                obs.tick()
        st.close()
        fake.step(35)
    for _ in range(2):
        st, obs = make(folder, {"executions": Scripted()}, fake)
        obs.tick()
        st.close()
        fake.step(35)
    assert told(open_store(folder)) == [("gap", {"from": T0, "to": T0 + 600 + 3 * 35})]


class Half(Items):
    """Takes note of a change and raises before it has told it."""

    def event(self, now, path, program, change):
        raise ValueError("secret")


def test_an_organ_that_raised_is_not_saved_until_it_is_built_again(folder):
    fake, world = FakeClock(), {PLIST: AGENT_PATH}
    st, obs = make(folder, {"startup": Half(world, {}), "self": Scripted(snap={"a": "b"})}, fake)
    assert not obs.stale
    for _ in range(3):
        obs.tick()                          # from the second poll on the organ says that there is nothing new
        assert obs.stale and st.snapshot_get("startup") == {} and st.snapshot_get("self") == {"a": "b"}
        fake.step(MIN)
    assert [dict(e.attrs) for e in stored(st)] == [{"why": "ValueError"}]
    obs.rebuild({"startup": Items(world, st.snapshot_get("startup"))})
    assert not obs.stale
    obs.tick()
    assert len(stored(st, "startup_item")) == 1 and st.snapshot_get("startup") == world


def test_an_organ_that_keeps_raising_is_built_again_once_an_hour(folder):
    fake, built = FakeClock(), 0
    st, obs = make(folder, {"executions": Scripted(rest=RuntimeError("x"))}, fake)
    for _ in range(150):                    # two hours and a half, a tick a minute
        if obs.stale:
            built += 1
            obs.rebuild({"executions": Scripted(rest=RuntimeError("x"))})
        obs.tick()
        fake.step(MIN)
    assert built == 3                       # at once, and after each full hour
    assert len(stored(st, "organ_failure")) == 3


class Reopened(Programs):
    """As the executions organ does: what it knows from its snapshot and does not find ended while the cell was down."""

    def __init__(self, world, known) -> None:
        super().__init__(world, known)
        self.unseen = set(known)

    def poll(self, now):
        found = [Event(e.ts, e.kind, e.subject, {**e.attrs, "while_down": e.attrs["exec"] in self.unseen})
                 if e.kind == "exec_end" else e for e in super().poll(now)]
        self.unseen = set()
        return found


def test_after_a_rebuild_nothing_ended_while_the_cell_was_down(folder, monkeypatch):
    fake, running = FakeClock(), {f"{n}.1.1": exec_start(f"program:code:{n:040x}") for n in range(4)}

    def ends(st):
        return {e.attrs["exec"]: e.attrs["while_down"] for e in stored(st, "exec_end")}

    st, obs = make(folder, {"executions": Reopened(running, {})}, fake)
    obs.tick()
    st.close()
    del running["0.1.1"]                    # while the cell is down
    fake.step(MIN)
    st = open_store(folder)
    obs = Observer(folder, st, {"executions": Reopened(running, st.snapshot_get("executions"))}, RULES, fake.clock())
    with monkeypatch.context() as patch:
        refuse(patch, "snapshot_set")       # its first tick fails, after it has stored the event
        with pytest.raises(sqlite3.OperationalError):
            obs.tick()
    fake.step(1)
    obs.rebuild({"executions": Reopened(running, st.snapshot_get("executions"))})
    obs.tick()
    assert ends(st) == {"0.1.1": True} and len(stored(st, "exec_end")) == 2          # so it was down, both times told
    for gone, breaks in (("1.1.1", True), ("2.1.1", False)):
        if breaks:                          # a tick fails; the program ends before the next one
            fake.step(5)
            organs = {"executions": Scripted(rest=[exec_start()])}
            obs.rebuild(organs)
            with monkeypatch.context() as patch:
                refuse(patch, "add_event")
                with pytest.raises(sqlite3.OperationalError):
                    obs.tick()
            obs.rebuild({"executions": Reopened(running, st.snapshot_get("executions"))})
        del running[gone]
        fake.step(5)
        obs.tick()
        assert ends(st)[gone] is False


class Beyond(Items):
    """Its events carry a time that the model accepts and the record refuses."""

    def event(self, now, path, program, change):
        return Event(2 ** 63, "startup_item", f"startup:{path}", {"change": change})


def test_an_event_the_record_refuses_is_dropped_and_told(folder):
    fake, world = FakeClock(), {PLIST: AGENT_PATH}
    st, obs = make(folder, {"executions": Scripted([[exec_start()], [connection()]]), "startup": Beyond(world, {})},
                   fake)
    obs.tick()
    assert [(e.kind, e.subject, e.attrs.get("why")) for e in stored(st)] == [
        ("exec_start", PROGRAM, None), ("organ_failure", "organ:startup", "refused event")]
    assert st.snapshot_get("startup") == world
    fake.step(2)
    obs.tick()                              # the engine does not hold what the record does not: 50 and 30 add up
    assert [v[1:4] for v in all_verdicts(st)] == [(PROGRAM, 80, "would_alert")]
    st.close()
    fake.step(MIN)
    st = open_store(folder)
    obs = Observer(folder, st, {"startup": Beyond(world, st.snapshot_get("startup"))}, RULES, fake.clock())
    obs.tick()                              # and it does not come back
    assert len(stored(st, "organ_failure")) == 1


def test_a_refusal_that_cannot_be_told_fails_the_tick(folder, monkeypatch):
    """The word about it is an event too. A record that takes neither is no fault of the organ."""
    st, obs = make(folder, {"executions": Scripted([[exec_start()]])}, FakeClock())
    refused = refuse(monkeypatch, "record", error=ValueError("no"))
    with pytest.raises(ValueError):
        obs.tick()
    assert [args[0].kind for args in refused] == ["exec_start", "organ_failure"]


def test_an_organ_whose_events_are_all_refused_is_told_once_an_hour(folder):
    fake = FakeClock()
    st, obs = make(folder, {"executions": Scripted(rest=[lambda now: Event(2 ** 63, "exec_start", PROGRAM, {})] * 3)},
                   fake)
    for _ in range(5):
        obs.tick()
        fake.step(600)
    assert [(e.ts, dict(e.attrs)) for e in stored(st) if e.kind != "gap"] == [(T0, {"why": "refused event"})]


def test_an_event_the_engine_cannot_take_is_dropped_and_told(folder, monkeypatch):
    real = evidence.Engine.apply

    def apply(self, event):
        if event.subject == OTHER:
            raise RuntimeError("planted")
        return real(self, event)

    monkeypatch.setattr(evidence.Engine, "apply", apply)
    st, obs = make(folder, {"executions": Scripted([[exec_start(OTHER), exec_start(), connection()]])}, FakeClock())
    obs.tick()
    assert [e.kind for e in stored(st)] == ["organ_failure", "exec_start", "connection"]
    assert dict(stored(st)[0].attrs) == {"why": "refused event"} and len(all_verdicts(st)) == 1


# --- restarts --------------------------------------------------------------------------------------------------------

def test_evidence_adds_up_across_a_restart(folder):
    fake = FakeClock()
    st, obs = make(folder, {"executions": Scripted([[exec_start()]])}, fake)
    obs.tick()
    assert all_verdicts(st) == []                          # 50 points: below the bar
    st.close()
    fake.step(60)
    st, obs = make(folder, {"connections": Scripted([[connection()]])}, fake)
    obs.tick()
    assert [v[1:4] for v in all_verdicts(st)] == [(PROGRAM, 80, "would_alert")]


def test_a_restart_does_not_report_a_level_twice(folder):
    fake = FakeClock()
    st, obs = make(folder, {"executions": Scripted([[exec_start(), connection()]])}, fake)
    obs.tick()
    assert len(all_verdicts(st)) == 1
    st.close()
    fake.step(60)
    st, obs = make(folder, {"executions": Scripted([[exec_start(), connection(remote="198.51.100.2:443")]])}, fake)
    obs.tick()
    assert len(all_verdicts(st)) == 1


def test_events_of_the_last_second_before_a_restart_are_in_the_warm_up(folder):
    fake = FakeClock()
    st, obs = make(folder, {"executions": Scripted([[exec_start()]])}, fake)
    obs.tick()
    st.close()                              # restart within the same second
    st, obs = make(folder, {"connections": Scripted([[connection()]])}, fake)
    obs.tick()
    assert len(all_verdicts(st)) == 1


def test_the_warm_up_covers_the_rules_own_window(folder):
    assert RULES.window > 86_400            # the default of a rule file that names none
    fake = FakeClock()
    st, obs = make(folder, {"executions": Scripted([[exec_start()], [exec_start(OTHER)]])}, fake)
    obs.tick()
    fake.step(RULES.window - 10)
    obs.tick()
    st.close()
    fake.step(5)                            # the first start is still fresh, if only just
    st, obs = make(folder, {"connections": Scripted([[connection()]])}, fake)
    obs.tick()
    assert [v[1:4] for v in all_verdicts(st)] == [(PROGRAM, 80, "would_alert")]


def test_a_start_holds_one_event_of_its_window_at_a_time(folder, monkeypatch):
    """The README lets the owner choose the window, up to a month: a start must not need the memory for all of it."""
    long = dataclasses.replace(RULES, window=30 * DAY)
    fake, tools = FakeClock(), [f"program:code:{n:040x}" for n in range(40)]
    st, obs = make(folder, {"executions": Scripted([[exec_start(tool) for tool in tools]] * 25)}, fake, long)
    for _ in range(25):
        obs.tick()
        fake.step(DAY)
    gaps, held = len(stored(st, "gap")), events_held(monkeypatch)
    again = Observer(folder, st, {}, long, fake.clock())
    assert held.ever == 1000 + gaps and held.most <= 2
    assert again._engine._windows.keys() == set(tools)     # and they are its evidence


def test_a_startup_target_seen_before_its_item_is_joined(folder):
    fake = FakeClock()
    executions = Scripted([[exec_start(location="user_writable", path=AGENT_PATH, launchd_child=True, ppid=1)]])
    startup = Scripted([[], [startup_item(PLIST, AGENT_PATH)]])
    st, obs = make(folder, {"executions": executions, "startup": startup}, fake)
    for _ in range(61):
        obs.tick()
        fake.step(1)
    assert len(startup.calls) == 2
    program = [v for v in all_verdicts(st) if v[1] == PROGRAM]
    assert len(program) == 1 and "started_by_startup" in program[0][4]


# --- a restart changes nothing, whatever the wall clock did ----------------------------------------------------------

S, C, S2, C2 = exec_start(), connection(), exec_start(OTHER), connection(OTHER)
WRONG = [T0 + 31 * DAY + n * 6 * HOUR for n in range(28)]             # a week under a clock a month ahead
BACK = T0 - 20 * YEAR
# label: the wall time of each tick, the events of each tick, the ticks before which the cell is started again, and the
# number of verdicts
SEQUENCES = {
    "A1 step back of two hours; start before it, connection after it": (
        [T0, T0 + MIN, T0 - 2 * HOUR, T0 - 2 * HOUR + MIN], [[], [S], [], [C]], {3}, 1),
    "A2 step back of two hours; a tool first seen after it; the same tool a day later": (
        [T0, T0 + 2 * MIN - 2 * HOUR, T0 + 3 * MIN - 2 * HOUR, T0 + 24 * HOUR, T0 + 24 * HOUR + MIN],
        [[], [S], [C], [], [S, C]], {4}, 1),
    "B1 one tick a year ahead; then start and connection": (
        [T0, T0 + YEAR, T0 + 10, T0 + 20], [[], [], [S], [C]], {3}, 1),
    "B2 one tick a year ahead that holds an event of its own": (
        [T0, T0 + YEAR, T0 + 10, T0 + 20], [[], [S2], [S], [C]], {3}, 1),
    "B3 start; one tick a year ahead; connection": (
        [T0, T0 + YEAR, T0 + 10, T0 + 20], [[S], [], [], [C]], {3}, 1),
    "B4 one tick a year ahead; the same tool every hour": (
        [T0, T0 + YEAR] + [T0 + n * HOUR + s for n in range(4) for s in (10, 20)], [[], []] + [[S], [C]] * 4,
        {4, 6, 8}, 1),
    "B5 a tool first seen in the tick a year ahead; the same tool": (
        [T0, T0 + YEAR, T0 + 10, T0 + 20], [[], [S, C], [], [S, C]], {3}, 1),
    "B6 the same, two days later": (
        [T0, T0 + YEAR, T0 + 10, T0 + 2 * DAY, T0 + 2 * DAY + 20], [[], [S, C], [], [], [S, C]], {4}, 1),
    "C1 a month ahead for a week; start; put right; connection": (
        [T0, *WRONG, T0 + 7 * DAY, T0 + 7 * DAY + MIN], [[]] * 28 + [[S], [], [C]], {30}, 1),
    "C2 a tool first seen in the wrong week; put right; the same tool days later": (
        [T0, *WRONG] + [T0 + 7 * DAY + n * 12 * HOUR for n in range(6)],
        [[]] * 11 + [[S, C]] + [[]] * 17 + [[S2]] * 5 + [[S, C]], {34}, 1),
    "C3 the same, the tool on each of the days after": (
        [T0, *WRONG] + [T0 + 7 * DAY + n * 26 * HOUR for n in range(6)],
        [[]] * 11 + [[S, C]] + [[]] * 18 + [[S, C]] * 5, {30, 31, 32, 33, 34}, 1),
    "D1 inside the second of the last event": ([T0, T0 + 10, T0 + 10], [[], [S], [C]], {2}, 1),
    "D2 the same, the connection in a later tick": ([T0, T0 + 10, T0 + 10, T0 + 30], [[], [S], [], [C]], {2}, 1),
    "E1 a clock years behind; start; put right; connection": (
        [BACK, BACK + 10, T0, T0 + 10], [[], [S], [], [C]], {3}, 0),
    "E2 a tool first seen under a clock years behind; put right; the same tool": (
        [BACK, BACK + 10, T0, T0 + 10], [[], [S, C], [], [S, C]], {3}, 1),
    "F1 while the clock is still ahead": (
        [T0, T0 + 31 * DAY, T0 + 31 * DAY + MIN, T0 + 31 * DAY + 2 * MIN], [[], [S], [], [C]], {3}, 1),
    "G step back of thirty hours, more than a window": (
        [T0, T0 + MIN, T0 - 30 * HOUR, T0 - 30 * HOUR + MIN], [[], [S], [], [C]], {3}, 1),
}


class ByStep:
    """An organ that hands over the events prepared for the tick the story is at."""

    def __init__(self) -> None:
        self.events = []

    def poll(self, now):
        return [make_event(now) for make_event in self.events]

    def snapshot(self):
        return {}


def play(folder, walls, plan, restarts=(), passed=None):
    """One tick per wall time; the cell is started again before each tick in `restarts`. `passed`: the time that truly
    went by before each tick; without it ten seconds do. Returns the verdicts in the order in which they were raised,
    for a prune may delete one later."""
    folder.mkdir(mode=0o700)
    fake, organ, found, known = FakeClock(wall=walls[0]), ByStep(), [], 0
    st = obs = None
    for number, (wall, events) in enumerate(zip(walls, plan, strict=True)):
        fake.step(10 if passed is None else max(2, passed[number]))      # the organ is due at every tick
        fake.wall, organ.events = wall, events
        if obs is None or number in restarts:
            if st is not None:
                st.close()
            st, obs = make(folder, {"executions": organ}, fake)
        obs.tick()
        new = [row for row in st.verdicts(-2 ** 62, 2 ** 62) if row["id"] > known]
        found += sorted((r["id"], r["ts"], r["subject"], r["score"], r["verdict"], r["facts"]) for r in new)
        known = max([known, *(row["id"] for row in new)])
    st.close()
    return [verdict[1:] for verdict in found]


@pytest.mark.parametrize("name", SEQUENCES)
def test_a_restart_changes_no_verdict(tmp_path, name):
    walls, plan, restarts, count = SEQUENCES[name]
    one = play(tmp_path / "one", walls, plan)
    assert len(one) == count
    assert play(tmp_path / "restarted", walls, plan, restarts) == one


PATHS = [f"/Users/someone/bin/p{n}" for n in range(4)]
ITEMS = [f"/Users/someone/Library/LaunchAgents/i{n}.plist" for n in range(2)]
TOOLS = [f"program:code:{n:040x}" for n in range(4)]


def any_event(rng):
    n, kind = rng.randrange(4), rng.random()
    if kind < 0.40:
        return exec_start(TOOLS[n], cls=rng.choice(("unsigned", "local", "platform")), path=PATHS[n], ppid=1,
                          location=rng.choice(("downloads", "system", "user_writable")),
                          launchd_child=rng.random() < 0.4)
    if kind < 0.75:
        return connection(TOOLS[n], f"203.0.113.{rng.randrange(3)}:443")
    if kind < 0.92:
        return startup_item(rng.choice(ITEMS), PATHS[n], rng.choice(("new", "changed", "changed", "removed")))
    source = f"signin:someone@192.0.2.{rng.randrange(2)}"
    return lambda now: Event(now, "signin", source, {"tty": "ttys001", "when": "made-up"})


def a_story(rng, clock):
    """Random ticks hours or seconds apart under a clock that is right, that steps back a little, or that somebody sets
    at will. Returns the wall times, the events, the restarts, and the true time between ticks."""
    wall, shift, walls, plan, passed = T0, 0, [T0], [[]], [0]
    for _ in range(1, rng.randrange(9, 23)):
        passed.append(0 if rng.random() < 0.1 else rng.choice((1, 2, 30, 300, HOUR, 5 * HOUR, 11 * HOUR, 26 * HOUR)))
        wall += passed[-1]
        if clock == "small steps back" and rng.random() < 0.2:
            shift -= rng.choice((5, 600, HOUR, 2 * HOUR))
        if clock == "set at will":
            roll = rng.random()
            if roll < 0.10:
                shift += rng.choice((3 * DAY, 31 * DAY, YEAR))
            elif roll < 0.20:
                shift -= rng.choice((2 * HOUR, 30 * HOUR, 31 * DAY))
            elif roll < 0.35:
                shift = 0                   # put right
        walls.append(wall + shift)
        plan.append([any_event(rng) for _ in range(rng.choice((0, 1, 1, 2)))])
    return walls, plan, {n for n in range(1, len(walls)) if rng.random() < 0.25}, passed


@pytest.mark.parametrize("clock", ["right", "small steps back", "set at will"])
def test_random_stories_give_the_verdicts_of_an_observer_that_never_stopped(tmp_path, clock):
    rng, told_any = random.Random(20261222), 0
    for number in range(40):
        walls, plan, restarts, passed = a_story(rng, clock)
        one = play(tmp_path / f"one{number}", walls, plan)
        told_any += bool(one)
        assert play(tmp_path / f"cut{number}", walls, plan, restarts) == one, number
        assert play(tmp_path / f"timed{number}", walls, plan, restarts, passed) == one, number
    assert told_any > 25


# --- the record's start ----------------------------------------------------------------------------------------------

def test_the_record_begins_with_the_first_complete_tick(folder, monkeypatch):
    fake, organs = FakeClock(), {"executions": Scripted()}
    st, obs = make(folder, organs, fake)
    with monkeypatch.context() as patch:
        refuse(patch, "meta_set", when=lambda key, value: key == "stretch")
        with pytest.raises(sqlite3.OperationalError):
            obs.tick()
    assert st.started() is None             # a tick that failed did not begin anything
    fake.step(5)
    obs.rebuild(organs)
    obs.tick()
    assert st.meta_get("started_at") == str(T0 + 5) and st.started() == T0 + 5
    for restart in (False, True):
        fake.step(3 * DAY)
        if restart:
            st.close()
            st, obs = make(folder, {"executions": Scripted([[exec_start()]])}, fake)
        obs.tick()
        assert st.started() == T0 + 5


def test_one_tick_under_a_clock_that_is_behind_moves_neither_the_start_nor_what_was_new(folder):
    fake, both = FakeClock(), [exec_start(), exec_start(OTHER)]
    st, obs = make(folder, {"executions": Scripted([both[:1], both[1:], both])}, fake)
    obs.tick()
    fake.step(2 * DAY)
    obs.tick()                              # another program, two days later
    fake.set_by(-26 * YEAR)
    fake.step(10)
    obs.tick()                              # both again, in 2001
    fake.set_by(26 * YEAR)
    fake.step(10)
    obs.tick()
    assert st.started() == T0
    assert st.first_seen(PROGRAM) == T0 and st.first_seen(OTHER) == T0 + 2 * DAY


def test_a_first_look_by_a_clock_that_ran_ahead_is_not_the_start_for_a_year(folder):
    """The cell is installed while the clock is a year ahead. A quarter of an hour later that is put right: when it has
    stayed so for ten minutes of running, the record began with the first look by the right clock."""
    fake = FakeClock(wall=T0 + YEAR)
    st, obs = busy(folder, fake)
    go_on(obs, fake, 15)
    assert st.started() == T0 + YEAR
    fake.set_by(-YEAR)
    right = int(fake.wall)
    for restart in (True, False):           # ten minutes in a row: a start begins them anew, as those of the prune
        for minute in range(10):
            obs.tick()
            assert st.started() == T0 + YEAR, minute
            fake.step(MIN)
        if restart:
            st.close()
            st, obs = busy(folder, fake)
            right = int(fake.wall)
    obs.tick()
    assert st.started() == right and st.first_seen(PROGRAM) == T0 + YEAR
    fake.step(MIN)
    obs.tick()                              # and what is seen again is known since then
    assert st.first_seen(PROGRAM) == right + 11 * MIN and st.started() == right


@pytest.mark.parametrize("minutes, follows", [(1, False), (9, False), (11, True)])
def test_the_start_follows_a_clock_that_is_behind_for_ten_minutes_and_none_before(folder, minutes, follows):
    """A flat battery, and the Mac starts in 2001. The limit of the rule: when nobody puts the clock right for ten
    minutes, the record began in 2001, and it stays so afterwards."""
    fake = FakeClock()
    st, obs, _ = filled(folder, fake, 3)
    began = st.started()
    st.close()
    fake.off(8 * HOUR)
    right, fake.wall = fake.wall, Y2001 + 20
    st, obs = busy(folder, fake)
    go_on(obs, fake, minutes)
    fake.wall = right + minutes * MIN
    go_on(obs, fake, 30)
    assert began == T0 - 3 * DAY and st.started() == (Y2001 + 20 if follows else began)


def test_short_looks_by_a_clock_that_is_behind_do_not_add_up(folder):
    fake = FakeClock()
    st, obs = busy(folder, fake)
    obs.tick()
    for _ in range(3):
        fake.set_by(-YEAR)
        go_on(obs, fake, 8)
        fake.set_by(YEAR)
        go_on(obs, fake, 8)
    assert st.started() == T0


def test_a_flat_battery_on_the_way_does_not_make_the_start_2001(folder):
    """The first look was by a clock a year ahead. The next start is in 2001, for a minute; then the clock is right, and
    still earlier than the start that was noted."""
    fake = FakeClock(wall=T0 + YEAR)
    st, obs = busy(folder, fake)
    go_on(obs, fake, 5)
    st.close()
    fake.off(HOUR)
    fake.wall = Y2001 + 20
    st, obs = busy(folder, fake)
    go_on(obs, fake, 1)
    fake.wall = T0 + HOUR
    go_on(obs, fake, 12)
    assert T0 + HOUR - MIN <= st.started() <= T0 + HOUR


def test_a_noted_start_that_cannot_be_read_is_noted_again(folder):
    fake = FakeClock()
    st, obs = busy(folder, fake)
    obs.tick()
    st.meta_set("started_at", "soon")
    st.close()
    fake.step(DAY)
    st, obs = busy(folder, fake)
    obs.tick()
    assert st.meta_get("started_at") == str(T0)


def test_a_record_without_a_noted_start_begins_with_its_first_key(folder):
    fake = FakeClock()
    st = open_store(folder)
    st.touch(PROGRAM, "program", T0 - 9 * DAY)
    st.meta_set("last_tick", str(T0 - DAY))
    Observer(folder, st, {"executions": Scripted([[exec_start(OTHER)]])}, RULES, fake.clock()).tick()
    assert st.meta_get("started_at") == str(T0 - 9 * DAY)


# --- time ------------------------------------------------------------------------------------------------------------

def test_a_gap_is_recorded_after_downtime(folder):
    fake = FakeClock()
    st = open_store(folder)
    st.meta_set("last_tick", str(T0 - 600))
    obs = Observer(folder, st, {"executions": Scripted()}, RULES, fake.clock())
    obs.tick()
    fake.step(1)
    obs.tick()
    assert told(st) == [("gap", {"from": T0 - 600, "to": T0})]


def test_a_gap_while_running_is_recorded_once(folder):
    fake = FakeClock()
    st, obs = make(folder, {"executions": Scripted()}, fake)
    obs.tick()
    fake.step(120)
    obs.tick()                              # exactly 120 s: not a gap
    fake.sleep(300)
    fake.step(1)
    obs.tick()
    fake.step(1)
    obs.tick()
    assert told(st) == [("gap", {"from": T0 + 120, "to": T0 + 421})]


def test_a_clock_moving_back_is_recorded_and_sensing_goes_on(folder):
    fake = FakeClock()
    executions = Scripted()
    st, obs = make(folder, {"executions": executions}, fake)
    obs.tick()
    fake.set_by(-HOUR)
    for _ in range(2):
        fake.step(2)
        obs.tick()
    assert told(st) == [("clock_back", {"from": T0, "to": T0 - HOUR + 2})]        # once, and no gap
    assert executions.calls == [T0, T0 - HOUR + 2, T0 - HOUR + 4]
    assert st.meta_get("last_tick") == str(T0 - HOUR + 2)                         # noted at once: a restart tells it
    st.close()                                                                    # no second time
    fake.step(1)
    st, obs = make(folder, {}, fake)
    obs.tick()
    assert len(told(st)) == 1


@pytest.mark.parametrize("back", [0, 1, 60, 119, 120, 121])
def test_a_small_step_back_is_told_too(folder, back):
    fake = FakeClock()
    st, obs = make(folder, {"executions": Scripted()}, fake)
    obs.tick()
    fake.set_by(-back)
    obs.tick()
    assert told(st) == ([("clock_back", {"from": T0, "to": T0 - back})] if back else [])


def test_a_key_first_seen_while_the_clock_is_behind_is_not_long_known(folder):
    fake = FakeClock()
    st, obs = make(folder, {"executions": Scripted([[], [exec_start()]])}, fake)
    obs.tick()
    fake.set_by(-30 * HOUR)                 # more than a window
    fake.step(2)
    obs.tick()
    assert entity(st, PROGRAM) == (T0 - 30 * HOUR + 2, T0 - 30 * HOUR + 2)        # its event's own time
    st.close()
    st, obs = make(folder, {"executions": Scripted([[connection()]])}, fake)
    obs.tick()                              # after a restart its start is still new
    assert [v[1:4] for v in all_verdicts(st)] == [(PROGRAM, 80, "would_alert")]


def test_time_passed_to_the_store_is_whole(folder):
    fake = FakeClock(wall=T0 + 0.75, mono=1000.5)
    seen = []

    class Checking(Store):
        def touch(self, key, kind, ts):
            seen.append(ts)
            return super().touch(key, kind, ts)

        def add_verdict(self, ts, *args):
            seen.append(ts)
            return super().add_verdict(ts, *args)

        def prune(self, now, keep_from):
            seen.extend((now, keep_from))
            return super().prune(now, keep_from)

    st = Checking(open_store(folder)._conn)
    obs = Observer(folder, st, {"executions": Scripted([[exec_start(), connection()]])}, RULES, fake.clock())
    obs.tick()
    fake.set_by(2 * DAY + 0.5)
    fake.step(DAY + 700.25)
    obs.tick()
    assert len(seen) == 8 and all(type(t) is int for t in seen)        # two keys twice, a verdict, two prunes
    assert st.meta_get("last_tick") == str(T0 + 3 * DAY + 701)
    assert [type(v) for _, attrs in told(st) for v in attrs.values()] == [int] * 3
    assert all(type(v) is int for step in json.loads(st.meta_get("clock_steps")) for v in step)


def test_a_clock_set_ahead_is_told_as_such_and_is_no_gap(folder):
    fake = FakeClock()
    st, obs = make(folder, {"executions": Scripted()}, fake)
    obs.tick()
    fake.set_by(YEAR)
    fake.step(5)
    obs.tick()
    fake.set_by(-YEAR)
    fake.step(5)
    obs.tick()
    assert told(st) == [("clock_set", {"by": YEAR}), ("clock_back", {"from": T0 + YEAR + 5, "to": T0 + 10})]
    fake.set_by(DAY)                        # not more than a day: by the rule that is time that passed
    fake.step(1)
    obs.tick()
    fake.set_by(DAY + 1)
    fake.step(1)
    obs.tick()
    assert told(st)[2:] == [("gap", {"from": T0 + 10, "to": T0 + DAY + 11}), ("clock_set", {"by": DAY + 1})]
    assert {e.subject for e in stored(st)} == {"observer"}


def test_a_clock_set_during_sleep_leaves_the_time_asleep_as_the_gap(folder):
    fake = FakeClock()
    st, obs = make(folder, {"executions": Scripted()}, fake)
    obs.tick()
    fake.sleep(8 * HOUR)
    fake.set_by(YEAR)
    fake.step(1)
    obs.tick()
    now = T0 + 8 * HOUR + YEAR + 1
    assert told(st) == [("clock_set", {"by": YEAR}), ("gap", {"from": now - 8 * HOUR - 1, "to": now})]
    fake.sleep(3 * HOUR)
    fake.set_by(-YEAR)                      # put right in the next night
    obs.tick()
    right = T0 + 11 * HOUR + 1
    assert told(st)[2:] == [("clock_back", {"from": now, "to": right}),
                            ("gap", {"from": right - 3 * HOUR, "to": right})]


def test_without_a_clock_that_runs_in_sleep_every_step_ahead_is_time_that_passed(folder):
    fake = FakeClock()
    st = open_store(folder)
    obs = Observer(folder, st, {"executions": Scripted()}, RULES, Clock(lambda: fake.wall, lambda: fake.mono))
    obs.tick()
    fake.set_by(YEAR)
    fake.step(1)
    obs.tick()
    assert told(st) == [("gap", {"from": T0, "to": T0 + YEAR + 1})] and st.meta_get("clock_offset") is None


def test_the_running_cells_clocks_are_the_right_three(monkeypatch):
    asked = []
    monkeypatch.setattr(observer.time, "clock_gettime", lambda which: asked.append(which) or 5.0)
    clock = observer.live_clock()
    assert clock.steady() == 5.0 and asked == [observer.time.CLOCK_MONOTONIC_RAW]      # it runs on in sleep
    assert clock.wall is time.time and clock.mono is time.monotonic


# --- pruning, and a wall clock that is wrong for a while -------------------------------------------------------------

MIDNIGHT = T0 - HOUR + DAY


def busy(folder, fake):
    """An observer whose executions organ has one event at every poll."""
    return make(folder, {"executions": Scripted(rest=[exec_start()])}, fake)


def filled(folder, fake, days):
    """A sound record of so many days up to now, an event every six hours; also returns the events' times."""
    now = fake.wall
    fake.set_by(-days * DAY)
    st, obs = busy(folder, fake)
    while fake.wall < now:
        obs.tick()
        fake.step(6 * HOUR)
    return st, obs, times(st)


def times(st):
    return {e.ts for e in stored(st, "exec_start")}


def go_on(obs, fake, minutes) -> None:
    for _ in range(minutes):
        obs.tick()
        fake.step(MIN)


@pytest.mark.parametrize("before_midnight", [12 * HOUR, 180, 5])
def test_a_clock_that_ran_ahead_does_not_prune_at_once(folder, before_midnight):
    fake = FakeClock(wall=MIDNIGHT - before_midnight)
    st, obs, real = filled(folder, fake, 20)
    fake.set_by(400 * DAY)
    for _ in range(300):                    # ten minutes under the wrong clock, over a UTC midnight or not
        obs.tick()
        fake.step(2)
    assert len(real) == 80 and real <= times(st)
    assert st.meta_get("clock_offset") == str(400 * DAY)
    fake.set_by(-400 * DAY + 7)             # put right, if not to the second
    for _ in range(3):                      # the prune goes on where it was
        obs.tick()
        fake.step(DAY)
    assert real <= times(st) and st.meta_get("clock_offset") == "0"


@pytest.mark.parametrize("jumps", [[40 * DAY], [365 * DAY, 40 * DAY]])
def test_a_jump_of_one_tick_erases_nothing_also_after_a_larger_one(folder, jumps):
    fake = FakeClock()
    st, obs, real = filled(folder, fake, 29)
    for ahead in jumps:
        fake.set_by(ahead)
        fake.step(2)
        obs.tick()
        fake.set_by(-ahead)
        fake.step(2)
        obs.tick()
    assert len(real) == 116 and real <= times(st)


@pytest.mark.parametrize("restart", [False, True])
def test_a_clock_a_month_ahead_for_a_week_costs_only_what_is_old(folder, restart):
    fake = FakeClock(wall=T0 + 10 * HOUR)
    st, obs, real = filled(folder, fake, 29)
    fake.set_by(31 * DAY)
    for hour in range(7 * 24):
        obs.tick()
        fake.step(HOUR)
        if restart and hour == 60:
            st.close()
            st, obs = busy(folder, fake)
    fake.set_by(-31 * DAY)
    for _ in range(48):
        obs.tick()
        fake.step(HOUR)
    young = {ts for ts in real if ts >= fake.wall - RETAIN_DAYS * DAY}
    left = real & times(st)
    assert len(young) == 84 and young <= left
    assert min(left) >= fake.wall - (RETAIN_DAYS + 1) * DAY            # what is old by its true age did go


@pytest.mark.parametrize("down", ["asleep", "the cell stopped", "shut down"])
@pytest.mark.parametrize("awake, away", [(9 * HOUR, 39 * HOUR), (40 * MIN, DAY + MIN), (8 * HOUR, 6 * DAY + 16 * HOUR),
                                         (9 * MIN, DAY - 9 * MIN), (9 * MIN, 3 * HOUR)])
def test_a_mac_used_now_and_then_keeps_thirty_days(folder, down, awake, away):
    fake = FakeClock(wall=T0 + 5 * HOUR)
    st, obs = busy(folder, fake)
    for _ in range(int(130 * DAY // (awake + away)) if away > DAY / 2 else 270):
        for _ in range(8):
            obs.tick()
            fake.step(awake / 8)
        last = fake.wall
        if down != "asleep":
            st.close()
        (fake.off if down == "shut down" else fake.sleep)(away)
        if down != "asleep":
            st, obs = busy(folder, fake)
    assert 22 * DAY < last - min(times(st)) <= (RETAIN_DAYS + 1) * DAY
    assert st.meta_get("clock_offset") is None and told(st, "clock_set") == []


@pytest.mark.parametrize("every, off, most", [
    (DAY, False, 31), (DAY, True, 31), (DAY + 7, False, 32), (2 * DAY, False, 33), (7 * DAY, False, 38),
    (2 * DAY, True, 64), (7 * DAY, True, 80)])
def test_a_record_that_only_single_looks_fill_is_pruned_too(folder, every, off, most):
    """`run --once` now and then: no look runs for ten minutes. On a Mac that was not started again in between, its
    other clock tells the time that passed. Else what a start saw go by is time when it is 30 days old."""
    fake = FakeClock()
    for number in range(int(150 * DAY // every)):
        if number == 5:
            fake.set_by(2 * HOUR)           # summer time by hand: from the next look on the clocks agree again
        st, obs = busy(folder, fake)
        obs.tick()
        st.close()
        (fake.off if off else fake.sleep)(every)
    kept = times(open_store(folder))
    assert 28 * DAY <= fake.wall - every - min(kept) <= most * DAY and len(kept) >= RETAIN_DAYS * DAY // every


def test_the_first_prune_waits_for_ten_minutes_of_running(folder):
    """A start cannot tell time that passed from a clock that was set while the cell was down."""
    fake = FakeClock()
    st, obs, real = filled(folder, fake, 20)
    before = st.meta_get("pruned_before")
    st.close()
    fake.set_by(400 * DAY)
    st, obs = busy(folder, fake)
    for _ in range(5):                      # put right after five minutes
        obs.tick()
        fake.step(MIN)
    fake.sleep(8 * HOUR)                    # sleep is not running
    obs.tick()
    assert real <= times(st) and st.meta_get("pruned_before") == before
    fake.set_by(-400 * DAY)
    for _ in range(5):
        fake.step(MIN - 1)
        obs.tick()
    assert st.meta_get("pruned_before") == before          # five seconds are missing
    fake.step(5)
    obs.tick()
    assert real <= times(st) and st.meta_get("pruned_before") == str(int(fake.wall) - RETAIN_DAYS * DAY)


@pytest.mark.parametrize("away, waits", [(DAY - 6 * HOUR, False), (DAY - 6 * HOUR + 1, True)])
def test_a_start_waits_only_when_it_sees_more_than_a_day_go_by(folder, away, waits):
    fake = FakeClock()
    st, obs, _ = filled(folder, fake, 40)                  # its last tick was six hours ago
    st.close()
    fake.off(away)
    at_the_start = int(fake.wall)
    st, obs = busy(folder, fake)
    for second in range(0, 601, 60):
        obs.tick()
        by = int(fake.wall) if waits and second == 600 else T0 - 6 * HOUR if waits else at_the_start
        assert (int(st.meta_get("pruned_before")) + RETAIN_DAYS * DAY) // DAY == by // DAY, second
        fake.step(60)


@pytest.mark.parametrize("ahead", [0, 31 * DAY])
def test_a_start_that_sees_no_day_go_by_prunes_at_midnight_as_ever(folder, monkeypatch, ahead):
    """Two minutes before it the cell is started again. A step that is known is no reason to wait."""
    fake, calls, real_prune = FakeClock(wall=MIDNIGHT - HOUR), [], Store.prune
    monkeypatch.setattr(Store, "prune", lambda self, now, *more: calls.append(now) or real_prune(self, now, *more))
    st, obs = busy(folder, fake)
    obs.tick()
    fake.set_by(ahead)
    fake.step(58 * MIN)
    obs.tick()
    st.close()
    st, obs = busy(folder, fake)
    go_on(obs, fake, 4)
    assert [now - MIDNIGHT for now in calls] == [-HOUR, 0]


@pytest.mark.parametrize("was_behind", [False, True])
def test_another_start_does_not_end_the_wait(folder, was_behind):
    """The clock is 400 days ahead, and the cell is started again and again until the system puts it right."""
    fake = FakeClock()
    st, obs, real = filled(folder, fake, 20)
    for by in (-3 * DAY, 3 * DAY) if was_behind else ():   # something else is in the list as well
        fake.set_by(by)
        go_on(obs, fake, 1)
    st.close()
    fake.off(MIN)
    fake.set_by(400 * DAY)
    for _ in range(12):                     # twelve minutes, but never ten in a row
        st, obs = busy(folder, fake)
        for _ in range(4):
            obs.tick()
            fake.step(15)
        assert real <= times(st)
        st.close()
    fake.off(MIN)
    fake.set_by(-400 * DAY)
    st, obs = busy(folder, fake)
    for _ in range(40):
        obs.tick()
        fake.step(MIN)
    assert real <= times(st) and int(st.meta_get("pruned_before")) < fake.wall - RETAIN_DAYS * DAY


def test_a_start_whose_clock_stays_wrong_prunes_by_it(folder):
    """The limit of that rule: nothing tells the start that its clock is 400 days ahead."""
    fake = FakeClock()
    st, obs, real = filled(folder, fake, 20)
    st.close()
    fake.step(MIN)
    fake.set_by(400 * DAY)
    st, obs = busy(folder, fake)
    for minute in range(120):
        obs.tick()
        assert bool(real & times(st)) == (minute < 10)
        fake.step(MIN)


def test_without_a_clock_that_runs_in_sleep_a_jump_makes_the_prune_wait_again(folder):
    fake = FakeClock()
    st, obs, real = filled(folder, fake, 20)
    st.close()
    st = open_store(folder)
    obs = Observer(folder, st, {"executions": Scripted(rest=[exec_start()])}, RULES,
                   Clock(lambda: fake.wall, lambda: fake.mono))
    for _ in range(20):
        fake.step(MIN)
        obs.tick()
    before = st.meta_get("pruned_before")
    fake.set_by(400 * DAY)
    for _ in range(10):                     # time that passed, or a clock that was set: nothing tells
        fake.step(MIN)
        obs.tick()
    assert real <= times(st) and st.meta_get("pruned_before") == before
    fake.set_by(-400 * DAY)
    for _ in range(20):
        fake.step(MIN)
        obs.tick()
    assert real <= times(st)


def test_the_offset_is_kept_over_a_restart_and_ends_after_thirty_days(folder):
    fake = FakeClock(wall=T0 + 0.5)
    st, obs, real = filled(folder, fake, 20)
    assert st.meta_get("clock_offset") is None             # never set
    fake.set_by(YEAR)
    for day in range(34):
        obs.tick()
        if day <= 30:                       # by the corrected time only what is thirty days old went
            assert {ts for ts in real if ts >= fake.wall - YEAR - RETAIN_DAYS * DAY} <= times(st), day
            assert st.meta_get("clock_offset") == str(YEAR), day
        if day % 5 == 0:
            st.close()
            st, obs = busy(folder, fake)
        fake.step(DAY - 0.25)               # two clocks are never a whole number of seconds apart
    assert st.meta_get("clock_offset") == "0"              # a clock that stays where it was set is the clock
    assert min(times(st)) >= fake.wall - (RETAIN_DAYS + 2) * DAY


def test_a_clock_put_right_while_the_cell_was_down_ends_the_offset(folder):
    fake = FakeClock()
    st, obs, real = filled(folder, fake, 20)
    fake.set_by(400 * DAY)
    obs.tick()
    st.close()
    fake.set_by(-400 * DAY)
    fake.sleep(2 * DAY)                     # and two days pass: the start sees a step back of 398 days
    st, obs = busy(folder, fake)
    obs.tick()
    assert int(st.meta_get("clock_offset")) <= 2 * DAY
    for _ in range(45):
        fake.step(DAY)
        obs.tick()
    assert st.meta_get("clock_offset") == "0"
    assert min(times(st)) >= fake.wall - (RETAIN_DAYS + 1) * DAY


def test_what_was_stored_under_a_clock_behind_outlives_its_correction(folder):
    fake = FakeClock()
    st, obs = busy(folder, fake)
    obs.tick()
    fake.set_by(-31 * DAY)
    for _ in range(24):
        fake.step(HOUR)
        obs.tick()
    behind = {ts for ts in times(st) if ts < T0}
    fake.set_by(31 * DAY)
    for _ in range(48):
        fake.step(HOUR)
        obs.tick()
    assert len(behind) == 24 and behind <= times(st)       # stamped a month ago, and hours old


def dead_clock_starts(folder, on, off, behind=None):
    """Months of a Mac whose clock begins in 2001 at every start, or so far behind, and is put right by the system a
    minute later. Yields the record and the true time after each tick."""
    fake = FakeClock()
    st, obs = busy(folder, fake)
    while fake.wall < T0 + 100 * DAY + 2 * off:
        for _ in range(int(on // (6 * HOUR)) + 1):
            obs.tick()
            yield st, fake.wall
            fake.step(on / (on // (6 * HOUR) + 1))
        st.close()
        fake.off(off)
        right, fake.wall = fake.wall, Y2001 + 20 if behind is None else fake.wall - behind
        st, obs = busy(folder, fake)
        obs.tick()
        yield st, right
        fake.step(MIN)
        fake.wall = right + MIN


@pytest.mark.parametrize("on, off, behind, most", [
    (16 * HOUR, 8 * HOUR, None, 32), (7 * DAY, 8 * HOUR, None, 32), (DAY, 3 * DAY, None, 35),
    (20 * DAY, 60 * DAY, None, 111), (16 * HOUR, 8 * HOUR, 30 * HOUR, 32), (16 * HOUR, 8 * HOUR, 20 * HOUR, 32),
    (7 * DAY, 8 * HOUR, 12 * DAY, 32)])
def test_a_clock_that_is_behind_at_every_start_keeps_thirty_days(folder, on, off, behind, most):
    """A dead battery. Neither more is kept nor less, also of what was stored in the minute in 2001, and nobody says
    that the clock is ahead."""
    born, longest = {}, 0
    for st, now in dead_clock_starts(folder, on, off, behind):
        left = {row["id"] for row in st._query("SELECT id FROM events")}
        for gone in born.keys() - left:
            assert now - born[gone] >= (RETAIN_DAYS - (behind == 20 * HOUR)) * DAY            # a day or less is time
        born = {ident: born.get(ident, now) for ident in left}
        longest = max(longest, now - min(born.values()))
        assert st.meta_get("clock_offset") is None
    assert 30 * DAY <= longest <= most * DAY and len(json.loads(st.meta_get("clock_steps"))) <= 35


@pytest.mark.parametrize("days, most", [(1, 32), (3, 70)])
def test_a_dead_clock_battery_and_a_few_minutes_at_a_time_are_pruned_too(folder, days, most):
    """The right time comes after the start's first tick, and no session is long enough for the wait."""
    fake, right = FakeClock(), T0
    for _ in range(120 // days):
        st, obs = busy(folder, fake)
        obs.tick()
        fake.step(MIN)
        fake.wall = right + MIN
        for _ in range(4):
            obs.tick()
            fake.step(MIN)
        st.close()
        right, now = right + days * DAY, fake.wall
        fake.off(days * DAY)
        fake.wall = Y2001 + 20
    assert 29 * DAY <= now - min(ts for ts in times(open_store(folder)) if ts > Y2001 + DAY) <= most * DAY


@pytest.mark.parametrize("behind, most", [(3 * DAY + HOUR, 32), (12 * DAY + HOUR, 32), (None, 32)])
def test_a_clock_that_is_put_right_between_two_looks_is_pruned_too(folder, behind, most):
    """Every day the Mac starts with a clock that is behind by days, or in 2001. There is a look, the system puts the
    clock right, and there is another look. None of them lasts for ten minutes."""
    fake, right = FakeClock(), T0
    st, obs = busy(folder, fake)
    obs.tick()
    for _ in range(100):
        right += DAY
        fake.off(DAY)
        for wall in (Y2001 + 20 if behind is None else right - behind, right):
            st.close()
            fake.wall = wall
            st, obs = busy(folder, fake)
            obs.tick()
            fake.step(MIN)
    first = min(ts for ts in times(st) if ts % DAY == T0 % DAY and ts > Y2001 + DAY)       # by a clock that was right
    assert 29 * DAY <= right - first <= (most + (behind or 0) // DAY) * DAY


@pytest.mark.parametrize("two_starts", [False, True])
def test_what_a_dead_clock_has_stamped_is_kept_with_its_verdicts(folder, two_starts):
    """What starts at the login is seen in that minute. It makes no difference that the start before, some minutes ago,
    saw two days go by."""
    fake = FakeClock()
    st, obs = make(folder, {"executions": Scripted()}, fake)
    obs.tick()
    st.close()
    if two_starts:
        fake.off(2 * DAY)
        st, obs = make(folder, {"executions": Scripted()}, fake)
        obs.tick()
        st.close()
    fake.off(5 * MIN if two_starts else 8 * HOUR)
    right, fake.wall = fake.wall, Y2001 + 20
    st, obs = make(folder, {"executions": Scripted([[exec_start(), connection()]], rest=[exec_start(OTHER)])}, fake)
    obs.tick()
    fake.step(MIN)
    fake.wall = right + MIN
    for hour in range(0, 32 * 24, 6):
        obs.tick()
        if hour <= 30 * 24:
            assert [v[:2] for v in all_verdicts(st)] == [(Y2001 + 20, PROGRAM)] and Y2001 + 20 in times(st), hour
        fake.step(6 * HOUR)
    assert all_verdicts(st) == [] and Y2001 + 20 not in times(st)


def test_a_record_that_begins_under_a_dead_clock_comes_right(folder):
    """The first step ahead looks like a clock that is set ahead. It ends after 30 days, whatever each start does."""
    fake, right = FakeClock(wall=Y2001), T0
    for day in range(70):
        fake.wall = Y2001 + 20
        st, obs = busy(folder, fake)
        obs.tick()
        fake.step(MIN)
        fake.wall = right + MIN
        for _ in range(4):
            obs.tick()
            fake.step(4 * HOUR)
        st.close()
        right, now = right + DAY, fake.wall
        fake.off(8 * HOUR)
    st = open_store(folder)
    assert now - min(ts for ts in times(st) if ts > Y2001 + DAY) <= 32 * DAY and st.meta_get("clock_offset") == "0"


def test_a_virtual_mac_suspended_every_weekend_is_pruned(folder):
    """For 60 hours neither of its other clocks goes on. Then its wall clock is moved ahead, as if somebody set it."""
    fake, longest = FakeClock(), 0
    st, obs = busy(folder, fake)
    for _ in range(40):                     # weeks
        for _ in range(18):
            obs.tick()
            longest = max(longest, fake.wall - min(times(st)))
            fake.step(6 * HOUR)
        fake.set_by(60 * HOUR)
    assert 40 * DAY < longest <= 45 * DAY


@pytest.mark.parametrize("by, while_it_runs, at_a_start", [
    (-DAY - 1, 1, 1), (-DAY, 0, 1), (-121, 0, 1), (-120, 0, 0), (100, 0, 0), (DAY, 0, 0), (DAY + 1, 1, 1)])
def test_only_steps_of_more_than_a_day_and_starts_that_are_behind_are_noted(folder, by, while_it_runs, at_a_start):
    for number, start in ((while_it_runs, False), (at_a_start, True)):
        fake = FakeClock()
        st, obs = busy(folder / str(start), fake)
        obs.tick()
        fake.set_by(by)
        if start:
            st.close()
            fake.off(0)
            st, obs = busy(folder / str(start), fake)
        obs.tick()
        assert len(json.loads(st.meta_get("clock_steps") or "[]")) == number, start


def test_each_step_ahead_ends_when_it_is_thirty_days_old(folder):
    fake = FakeClock()
    st, obs, _ = filled(folder, fake, 5)
    offsets = {}
    for day in range(45):
        if day in (0, 1, 20):
            fake.set_by({0: 31 * DAY, 1: YEAR, 20: 40 * DAY}[day])
        fake.step(DAY)
        obs.tick()
        offsets[day] = int(st.meta_get("clock_offset")) // DAY
    assert [offsets[day] for day in (0, 1, 19, 20, 30, 31, 32, 44)] == [31, 396, 396, 436, 436, 405, 40, 40]


@pytest.mark.parametrize("restart", [False, True])
def test_two_steps_ahead_lose_nothing_young(folder, restart):
    """The second one makes the first look a year old. It is not."""
    fake = FakeClock()
    st, obs, real = filled(folder, fake, 20)
    ahead = 0
    for by in (31 * DAY, 31 * DAY, YEAR):
        fake.set_by(by)
        ahead += by
        for _ in range(4):
            obs.tick()
            fake.step(6 * HOUR)
        if restart:
            st.close()
            st, obs = busy(folder, fake)
            obs.tick()
    assert real <= times(st) and st.meta_get("clock_offset") == str(ahead)
    fake.set_by(-ahead)
    obs.tick()
    assert real <= times(st) and st.meta_get("clock_offset") == "0"


def test_a_clock_that_is_put_right_while_the_mac_is_off_is_right(folder):
    """It was set a month ahead. Two days later the Mac starts with the right time: only the two days are in doubt."""
    fake = FakeClock()
    st, obs, _ = filled(folder, fake, 5)
    fake.set_by(31 * DAY)
    go_on(obs, fake, 5)
    st.close()
    fake.off(2 * DAY)
    fake.set_by(-31 * DAY)
    st, obs = busy(folder, fake)
    obs.tick()
    (_, _, by, down), = json.loads(st.meta_get("clock_steps"))
    assert st.meta_get("clock_offset") == "0" and by // DAY == 2 and down == 1
    fake.step(MIN)
    go_on(obs, fake, 10)
    assert st.meta_get("clock_steps") == "[]"


def test_a_start_that_takes_back_a_part_leaves_the_rest_ahead(folder):
    """The clock was set a year ahead, and at the next start it is a month less."""
    fake = FakeClock()
    st, obs, real = filled(folder, fake, 20)
    fake.set_by(YEAR)
    go_on(obs, fake, 2)
    st.close()
    fake.off(HOUR)
    fake.set_by(-31 * DAY)
    st, obs = busy(folder, fake)
    go_on(obs, fake, 20)
    assert 0 <= int(st.meta_get("clock_offset")) - (YEAR - 31 * DAY) <= 2 * HOUR and real <= times(st)


def test_months_that_passed_under_a_start_that_was_wrong_are_time(folder):
    """The Mac was off for forty days, and its clock begins a year ahead. When it is put right, forty days are left."""
    fake = FakeClock()
    st, obs, real = filled(folder, fake, 5)
    st.close()
    fake.off(40 * DAY)
    fake.set_by(YEAR)
    st, obs = busy(folder, fake)
    go_on(obs, fake, 2)
    fake.set_by(-YEAR)
    go_on(obs, fake, 9)
    assert real <= times(st)                # a start's gap: ten minutes in doubt
    go_on(obs, fake, 3)
    assert not real & times(st) and st.meta_get("clock_steps") == "[]"


def test_a_clock_that_was_set_back_leaves_no_doubt_about_later_gaps(folder):
    """When the record began it ran a month ahead, and it was put right while the cell ran. What later starts see go by
    is time after ten minutes, as ever."""
    fake = FakeClock()
    st, obs = busy(folder, fake)
    go_on(obs, fake, 1)
    fake.set_by(-31 * DAY)
    go_on(obs, fake, 1)
    for _ in range(5):
        st.close()
        fake.off(2 * DAY)
        st, obs = busy(folder, fake)
        go_on(obs, fake, 12)
        assert [step[2] for step in json.loads(st.meta_get("clock_steps"))] == [-31 * DAY]


def test_a_step_back_is_undone_only_by_as_much(folder):
    """A clock that was set back for an hour and is then put right is right. One that goes far beyond is ahead."""
    fake = FakeClock()
    st, obs, real = filled(folder, fake, 20)
    for by, offset in ((-31, None), (31, None), (-31, None), (400, 400 * DAY), (-369, 0)):
        fake.set_by(by * DAY)
        for _ in range(3):
            fake.step(HOUR)
            obs.tick()
            assert st.meta_get("clock_offset") == (offset if offset is None else str(offset)), by
        assert real <= times(st)


def test_a_clock_that_is_set_by_hand_is_right_to_a_day(folder):
    """Five days ahead, and after ten days set back by six hours too much: that undoes it. When it is five days ahead
    again, that is a new step, and it is held for thirty days from then."""
    fake = FakeClock()
    st, obs, _ = filled(folder, fake, 1)
    offsets = []
    for by, days in ((5 * DAY, 10), (-5 * DAY - 6 * HOUR, 10), (5 * DAY + 6 * HOUR, 25)):
        fake.set_by(by)
        for _ in range(days):
            obs.tick()
            fake.step(DAY)
        offsets.append(int(st.meta_get("clock_offset")))
    assert offsets == [5 * DAY, 0, 5 * DAY + 6 * HOUR]


def test_a_wrong_start_ends_no_earlier_step(folder):
    """The clock was set a month ahead 15 days ago. A start sees it another 20 days ahead, for five minutes: that must
    not make the first step 35 days old."""
    fake = FakeClock()
    st, obs, real = filled(folder, fake, 14)
    fake.set_by(31 * DAY)
    for _ in range(30):
        obs.tick()
        fake.step(DAY / 2)
    st.close()
    fake.off(MIN)
    fake.set_by(20 * DAY)
    st, obs = busy(folder, fake)
    for _ in range(5):
        obs.tick()
        fake.step(MIN)
    fake.set_by(-20 * DAY)
    for _ in range(20):
        obs.tick()
        fake.step(MIN)
    assert real <= times(st) and st.meta_get("clock_offset") == str(31 * DAY)


def test_a_short_gap_that_was_a_wrong_clock_ends_no_earlier_step(folder):
    """The clock was set a month ahead four weeks ago. A start meets it another two and a half days ahead, and half of
    that is taken back: the month does not end before its time for that."""
    fake = FakeClock()
    st, obs, real = filled(folder, fake, 1)
    fake.set_by(31 * DAY)
    for _ in range(4 * 28):
        obs.tick()
        fake.step(6 * HOUR)
    st.close()
    fake.off(HOUR)
    fake.set_by(2.5 * DAY)
    st, obs = busy(folder, fake)
    go_on(obs, fake, 5)
    fake.set_by(-1.2 * DAY)
    go_on(obs, fake, 20)
    assert real <= times(st)


def test_a_clock_put_right_beyond_a_day_waits_like_a_start(folder):
    """A start's clock is two hours behind. A minute later it goes 20 days ahead, for five minutes: time that passed
    before that start, or a clock that is wrong."""
    fake = FakeClock()
    st, obs, real = filled(folder, fake, 28)
    st.close()
    fake.off(HOUR)
    fake.set_by(-9 * HOUR)
    st, obs = busy(folder, fake)
    go_on(obs, fake, 1)
    fake.set_by(20 * DAY)
    go_on(obs, fake, 5)
    assert real <= times(st)
    fake.set_by(-20 * DAY + 9 * HOUR)
    go_on(obs, fake, 20)
    assert real <= times(st) and st.meta_get("clock_offset") is None


def test_a_gap_that_the_clock_went_back_from_is_not_believed(folder):
    """A start's clock is 400 days ahead. Somebody sets it, but only a month back, and leaves it so."""
    fake = FakeClock()
    st, obs, real = filled(folder, fake, 20)
    st.close()
    fake.off(HOUR)
    fake.set_by(400 * DAY)
    st, obs = busy(folder, fake)
    go_on(obs, fake, 2)
    fake.set_by(-31 * DAY)
    go_on(obs, fake, 60)
    assert real <= times(st)


def test_a_month_that_a_start_saw_go_by_makes_no_step_old(folder):
    """The clock was set a month ahead. Then two starts, a day apart, meet it another 400 days ahead, each for a few
    minutes."""
    fake = FakeClock()
    st, obs, real = filled(folder, fake, 20)
    fake.set_by(31 * DAY)
    go_on(obs, fake, 1)
    st.close()
    fake.set_by(400 * DAY)
    for _ in range(2):
        fake.off(25 * HOUR)
        st, obs = busy(folder, fake)
        go_on(obs, fake, 5)
        st.close()
    fake.set_by(-400 * DAY)
    fake.off(MIN)
    st, obs = busy(folder, fake)
    go_on(obs, fake, 20)
    assert real <= times(st) and st.meta_get("clock_offset") == str(31 * DAY)


def test_what_a_dead_clock_has_stamped_outlives_a_later_step(folder):
    """The clock was five days ahead when the Mac was started in 2001, and it was set right only after that."""
    fake = FakeClock()
    st, obs, _ = filled(folder, fake, 40)
    fake.set_by(5 * DAY)
    go_on(obs, fake, 1)
    st.close()
    fake.off(HOUR)
    before, fake.wall = fake.wall, Y2001 + 20
    st, obs = busy(folder, fake)
    go_on(obs, fake, 1)
    fake.wall = before + MIN                               # still five days ahead
    go_on(obs, fake, 5)
    fake.set_by(-5 * DAY)
    for _ in range(12):                                    # three days: the next start needs that event no more
        obs.tick()
        fake.step(6 * HOUR)
    assert Y2001 + 20 in times(st) and st.meta_get("clock_offset") == "0"
    assert int(st.meta_get("pruned_before")) >= fake.wall - RETAIN_DAYS * DAY - DAY


def test_a_start_whose_clock_catches_up_is_behind_no_more(folder):
    """At every start it is six hours before the last tick and is put right by less than a day, which counts as time.
    That must not make other steps older than they are."""
    fake = FakeClock()
    st, obs, real = filled(folder, fake, 2)
    fake.set_by(31 * DAY)
    for _ in range(27):
        go_on(obs, fake, 1)
        fake.step(16 * HOUR)
        obs.tick()
        st.close()
        fake.off(8 * HOUR)
        fake.set_by(-14 * HOUR)
        st, obs = busy(folder, fake)
        go_on(obs, fake, 1)
        fake.set_by(14 * HOUR)
    go_on(obs, fake, 2)
    assert real <= times(st) and st.meta_get("clock_offset") == str(31 * DAY)
    assert len(json.loads(st.meta_get("clock_steps"))) <= 2


def test_clocks_that_are_ahead_by_different_amounts_do_not_explain_each_other(folder):
    """Within two weeks four starts meet a clock that is ahead, each for a few minutes. That the third one was set back
    by 31 days does not make the fourth right, which is ahead by as much."""
    fake = FakeClock()
    st, obs, real = filled(folder, fake, 16)
    for off, ahead, while_it_runs, days in ((2 * DAY, 2, False, 0), (HOUR, 12, True, 5), (HOUR, 31, True, 6),
                                            (HOUR, 31, True, 0)):
        st.close()
        fake.off(off)
        fake.set_by(ahead * DAY)
        st, obs = busy(folder, fake)
        go_on(obs, fake, 3)
        assert real <= times(st), ahead
        fake.set_by(-ahead * DAY)
        if not while_it_runs:
            st.close()
            fake.off(5 * HOUR)
            st, obs = busy(folder, fake)
        go_on(obs, fake, 3)
        for _ in range(4 * days):
            fake.step(6 * HOUR)
            obs.tick()
    assert real <= times(st) and fake.wall - min(real) < RETAIN_DAYS * DAY


def test_a_clock_that_is_behind_vouches_for_nothing(folder):
    """A start's clock is twelve days behind, that of the next one three, and two days later it is right. No nine days
    passed between the two starts, however long the cell runs by that clock: what was stored at the first is young."""
    fake = FakeClock()
    st, obs, _ = filled(folder, fake, 28)
    st.close()
    fake.off(HOUR)
    fake.set_by(-12 * DAY)
    st, obs = busy(folder, fake)
    before = times(st)
    for _ in range(4):
        obs.tick()
        fake.step(5 * MIN)
    behind = times(st) - before
    st.close()
    fake.off(MIN)
    fake.set_by(9 * DAY)
    st, obs = busy(folder, fake)
    for day in range(30):
        if day == 2:
            fake.set_by(3 * DAY)
        obs.tick()
        assert behind <= times(st), day
        fake.step(DAY)
    assert len(behind) == 4


def test_a_short_lag_at_a_start_makes_no_step_ahead_into_time(folder):
    """The clock began an hour behind the last tick. Then somebody sets it 400 days ahead: no time that passed."""
    fake = FakeClock()
    st, obs, real = filled(folder, fake, 20)
    st.close()
    fake.off(HOUR)
    fake.set_by(-8 * HOUR)
    st, obs = busy(folder, fake)
    obs.tick()
    fake.step(MIN)
    fake.set_by(400 * DAY)
    for _ in range(30):
        obs.tick()
        fake.step(MIN)
    assert real <= times(st) and st.meta_get("clock_offset") == str(400 * DAY)


def test_a_prune_spares_what_the_next_start_needs(folder):
    """A start's clock is 400 days ahead for a quarter of an hour in which nothing happens: what is deleted by it must
    not be the evidence of the last day."""
    fake = FakeClock()
    st, obs = make(folder, {"executions": Scripted([[exec_start(OTHER)], [exec_start()]])}, fake)
    obs.tick()
    fake.step(2 * DAY)
    obs.tick()
    st.close()
    fake.off(MIN)
    fake.set_by(400 * DAY)
    st, obs = make(folder, {"executions": Scripted()}, fake)
    for _ in range(15):
        obs.tick()
        fake.step(MIN)
    assert [e.subject for e in stored(st, "exec_start")] == [PROGRAM]                # the older start is gone
    fake.set_by(-400 * DAY)
    obs.tick()
    st.close()
    st, obs = make(folder, {"connections": Scripted([[connection()]])}, fake)
    obs.tick()
    assert [v[1:4] for v in all_verdicts(st)] == [(PROGRAM, 80, "would_alert")]


def test_two_programs_that_fight_over_the_clock_do_not_fill_the_record(folder):
    """A virtual Mac's host sets the clock ten days back each minute, and the system puts it right each minute."""
    fake = FakeClock()
    st, obs, real = filled(folder, fake, 20)
    longest = 0
    for _ in range(300):
        for by in (-10 * DAY, 10 * DAY):
            fake.set_by(by)
            fake.step(30)
            obs.tick()
            longest = max(longest, len(st.meta_get("clock_steps")))
    assert longest < 400 and real <= times(st) and st.meta_get("clock_offset") is None
    assert len(times(st)) == 80 + 600       # and of what was stamped ten days early nothing is gone


@pytest.mark.parametrize("damaged", ["", "x", "[1]", "[[1,2,3]]", '[[1,2,"3",0]]', "[[1,2,3.0,0]]", "null", "{\"a\":1}",
                                     "[[1,2,true,0]]", f"[[1,2,{10 ** 30},0]]",
                                     f"[[1,2,{-10 ** 30},0]]", None])
def test_a_list_of_steps_that_cannot_be_read_is_held_by_its_sum(folder, damaged):
    fake = FakeClock()
    st, obs, real = filled(folder, fake, 20)
    fake.set_by(YEAR)
    obs.tick()
    if damaged is None:
        st._conn.execute("DELETE FROM meta WHERE key = 'clock_steps'")
    else:
        st.meta_set("clock_steps", damaged)
    st.close()
    fake.step(HOUR)
    st, obs = busy(folder, fake)
    for _ in range(3):
        obs.tick()
        fake.step(DAY)
    assert real <= times(st) and st.meta_get("clock_offset") == str(YEAR)
    fake.set_by(-YEAR)
    obs.tick()
    assert real <= times(st) and st.meta_get("clock_offset") == "0" and st.meta_get("clock_steps") == "[]"


def test_a_sum_without_a_last_tick_is_from_nobody_knows_when(folder):
    fake = FakeClock()
    st, obs, _ = filled(folder, fake, 2)
    fake.set_by(YEAR)
    obs.tick()
    for key in ("clock_steps", "last_tick"):
        st.meta_set(key, "x")
    st.close()
    fake.step(HOUR)
    st, obs = busy(folder, fake)
    obs.tick()
    assert st.meta_get("clock_offset") == "0" and st.meta_get("last_tick") == str(int(fake.wall))


# Random weeks of a Mac: what happens before a tick, and how likely.

def set_while_it_runs(rng, mac):
    roll = rng.random()
    if roll < 0.10:
        mac.set_to(mac.shift + rng.choice((4 * DAY, 31 * DAY, YEAR)))
    elif roll < 0.20:
        mac.set_to(mac.shift - rng.choice((4 * DAY, 31 * DAY, 400 * DAY)))
    elif roll < 0.40:
        mac.set_to(0)                       # put right
    elif roll < 0.50:
        mac.stop(rng.choice((MIN, 8 * HOUR)))              # the cell, not the Mac
    mac.go_on(rng.choice((HOUR, 6 * HOUR, 14 * HOUR, DAY)))


def off_and_on(rng, mac):
    if rng.random() < 0.4:
        mac.stop(rng.choice((MIN, 8 * HOUR, 20 * HOUR, 3 * DAY, 9 * DAY)), off=True)
    mac.go_on(rng.choice((MIN, 5 * MIN, HOUR, 8 * HOUR)))


def dead_battery(rng, mac):
    if rng.random() < 0.3:
        mac.stop(rng.choice((MIN, 8 * HOUR, 20 * HOUR, 3 * DAY)), off=True)
        mac.set_to(Y2001 + 20 - mac.true)
    elif mac.shift and rng.random() < 0.8:
        mac.set_to(0)
    mac.go_on(rng.choice((MIN, MIN, HOUR, 8 * HOUR)))


def days_behind(rng, mac):
    """At every start of the Mac its clock is behind by days; the system puts it right while the cell runs, or not."""
    if rng.random() < 0.3:
        mac.stop(rng.choice((MIN, 8 * HOUR, 20 * HOUR)), off=True)
        mac.set_to(-rng.choice((3 * DAY, 12 * DAY)))
    elif mac.shift and rng.random() < 0.9:
        mac.set_to(0)
    mac.go_on(rng.choice((MIN, HOUR, 8 * HOUR, 20 * HOUR)))


def wrong_starts(rng, mac):
    """Every fifth start or so meets a clock that is far ahead, and is put right before the cell has run for ten
    minutes, or while it is down."""
    if mac.shift:
        if rng.random() < 0.3:
            mac.stop(rng.choice((MIN, 8 * HOUR)), off=rng.random() < 0.5)
        if rng.random() < 0.5 or mac.wrong_for > 5 * MIN:
            mac.set_to(0)
    elif rng.random() < 0.4:
        mac.stop(rng.choice((MIN, 8 * HOUR, 20 * HOUR)), off=True)
        if rng.random() < 0.3:
            mac.set_to(rng.choice((5 * DAY, 12 * DAY, 31 * DAY, 400 * DAY)))
    mac.go_on(rng.choice((MIN, 2 * MIN)) if mac.shift else rng.choice((MIN, HOUR, 8 * HOUR, 20 * HOUR)))


class Mac:
    """The true time, and how far the wall clock is from it. After every tick each event that is gone must have been
    stored 30 days ago or more."""

    def __init__(self, folder, rng) -> None:
        self.folder, self.rng, self.fake = folder, rng, FakeClock()
        self.true, self.shift, self.wrong_for = float(T0), 0, 0
        self.st, self.obs, self.born, self.oldest, self.stored = None, None, {}, 0, 0
        folder.mkdir(mode=0o700)

    def set_to(self, shift) -> None:
        self.fake.set_by(shift - self.shift)
        self.shift, self.wrong_for = shift, 0

    def stop(self, seconds, off=False) -> None:
        if self.st is not None:
            self.st.close()
        self.st = None
        (self.fake.off if off else self.fake.sleep)(seconds)
        self.true += seconds

    def go_on(self, seconds) -> None:
        self.fake.step(seconds)
        self.true += seconds
        self.wrong_for += seconds
        if self.st is None:
            self.st, self.obs = busy(self.folder, self.fake)
        self.obs.tick()
        left = [row["id"] for row in self.st._query("SELECT id FROM events ORDER BY id")]
        for gone in self.born.keys() - set(left):
            assert self.true - self.born[gone] >= RETAIN_DAYS * DAY, (gone, self.true - self.born[gone])
        self.stored += len(set(left) - self.born.keys())
        self.born = {ident: self.born.get(ident, self.true) for ident in left}
        self.oldest = max(self.oldest, self.true - self.born[left[0]])


@pytest.mark.parametrize("life, most", [(set_while_it_runs, 75), (off_and_on, 75), (dead_battery, 50),
                                        (days_behind, 75), (wrong_starts, 75)])
def test_no_event_is_deleted_before_it_is_thirty_days_old(tmp_path, life, most):
    rng, deleted = random.Random(f"20261222 {life.__name__}"), 0
    for number in range(10):
        mac = Mac(tmp_path / str(number), rng)
        for _ in range(130):
            life(rng, mac)
        deleted += mac.stored - len(mac.born)
        mac.st.close()
        assert mac.oldest <= most * DAY, number
    assert deleted > 100


def test_pruning_runs_once_a_day(folder, monkeypatch):
    fake = FakeClock()
    calls = []
    real_drop, real_prune = store.drop_old_aside, Store.prune
    monkeypatch.setattr(store, "drop_old_aside", lambda f, now: calls.append(("drop", now)) or real_drop(f, now))
    monkeypatch.setattr(Store, "prune",
                        lambda self, now, *more: calls.append(("prune", now)) or real_prune(self, now, *more))
    old = folder / f"sense.db.broken-{T0 - 5 * DAY}"
    old.write_bytes(b"x")
    st, obs = busy(folder, fake)
    for number in range(2 * (RETAIN_DAYS + 2)):            # two ticks a day
        if number % 7 == 0:
            st.close()                      # and the cell is started again now and then
            st, obs = busy(folder, fake)
        obs.tick()
        fake.step(DAY // 2)
    assert min(times(st)) > T0
    assert calls[::2] == [("prune", now) for _, now in calls[::2]]
    assert calls[1::2] == [("drop", now) for _, now in calls[::2]]                # both by the same time
    days = [now // DAY for _, now in calls[::2]]
    assert days == list(range(days[0], days[0] + RETAIN_DAYS + 2))
    assert not old.exists()


def test_the_day_of_a_prune_is_that_of_the_corrected_time(folder, monkeypatch):
    """And the copy of a broken record grows old by that time too."""
    fake, calls, real_prune = FakeClock(wall=MIDNIGHT - 6 * HOUR), [], Store.prune
    monkeypatch.setattr(Store, "prune", lambda self, now, *more: calls.append(now) or real_prune(self, now, *more))
    copy = folder / f"sense.db.broken-{MIDNIGHT - 5 * DAY}"
    copy.write_bytes(b"x")
    st, obs = busy(folder, fake)
    obs.tick()
    fake.set_by(400 * DAY + 3 * HOUR)       # now midnight is three hours away by this clock, and six in truth
    for _ in range(8):
        fake.step(HOUR)
        obs.tick()
    assert [now // DAY - MIDNIGHT // DAY for now in calls] == [-1, 0] and copy.exists()


def test_a_broken_record_grows_old_by_the_time_that_passed(folder):
    """Amendment 20: a clock that was set ahead makes no event old before its time, and no copy of a broken record."""
    fake = FakeClock()
    copy = folder / f"sense.db.broken-{T0 - 5 * DAY}"
    copy.write_bytes(b"what was left of it")
    st, obs = busy(folder, fake)
    obs.tick()
    fake.set_by(400 * DAY)
    fake.step(MIN)
    obs.tick()
    fake.step(DAY)                          # under that clock the next day comes, and with it a prune
    obs.tick()
    assert st.meta_get("pruned_before") == str(T0 + MIN + DAY - RETAIN_DAYS * DAY) and copy.exists()
    fake.set_by(-400 * DAY)                 # put right; and the copy, five days old when all this began, goes at 30
    for day in range(2, RETAIN_DAYS - 5 + 1):
        assert copy.exists(), day
        fake.step(DAY)
        obs.tick()
    assert not copy.exists()


def test_a_prune_that_fails_costs_one_tick_a_day(folder, monkeypatch):
    fake = FakeClock()
    refused = refuse(monkeypatch, "prune")
    organs = {"executions": Scripted(rest=[exec_start()])}
    st, obs = make(folder, organs, fake)
    failed = 0
    for _ in range(48):                     # two days, a tick an hour
        if obs.stale:
            obs.rebuild(organs)
        try:
            obs.tick()
        except sqlite3.OperationalError:
            failed += 1
        fake.step(HOUR)
    assert failed == len(refused) == 3      # one on each UTC day
    assert len(stored(st, "exec_start")) == 48


# --- whose a connection is -------------------------------------------------------------------------------------------

class Downloads:
    """A kernel and a listing of connections for the two real organs: programs of one kind that come and go, each with
    one connection. `running`: pid -> its key and its address."""

    def __init__(self, monkeypatch) -> None:
        self.running, self.gen, self.listed = {}, 0, set()
        monkeypatch.setattr(safety, "run_tool", self.lsof)

    def start(self, pid, remote) -> None:
        self.gen += 1
        self.running[pid] = ExecKey(pid, self.gen * 1_000_000, self.gen), remote

    def lsof(self, name, args, **kw):
        self.listed |= {(str(key), remote) for key, remote in self.running.values()}
        return 0, "".join(f"p{pid}\ncx\nf5\nPTCP\nn192.0.2.10:50000->{remote}\nTST=ESTABLISHED\n"
                          for pid, (_, remote) in self.running.items()).encode() or b"p1\ncx\n"

    def organs(self, st, guard):
        organ = executions.ExecutionOrgan(self, guard, 501, st.snapshot_get("executions"), cell_pid=-1)
        return {"executions": organ, "connections": ConnectionOrgan(organ.subject_of, organ.exec_of)}

    def list_pids(self):
        return [1, *self.running]

    def key(self, pid):
        return ExecKey(1, 1, 0) if pid == 1 else self.running[pid][0]

    def exec_gen(self, pid):
        return self.key(pid).gen

    def proc(self, pid):
        return types.SimpleNamespace(ppid=1, uid=501)

    def identity(self, pid):
        return Identity("platform", "platform", "com.example.curl", "cc" * 20)

    def path(self, pid):
        return "/usr/bin/curl"

    def args_cwd(self, pid):
        return ("curl",), "/"

    def responsible(self, pid):
        return None


@pytest.mark.parametrize("stretch", [1, 2])
def test_every_listed_connection_is_told_with_the_execution_it_belongs_to(folder, monkeypatch, tmp_path, stretch):
    """Two hours of downloads that take two seconds and a half: many of them start after the last look at what runs and
    end before the next one. Whatever a listing holds is in the record, under the key that its start has there; also
    when the cell is started again on the way."""
    fake, mac, rng, guard = FakeClock(), Downloads(monkeypatch), random.Random(20261222), safety.Guard(tmp_path)
    st = open_store(folder)
    st.meta_set("stretch", str(stretch))
    obs, ends = Observer(folder, st, mac.organs(st, guard), RULES, fake.clock()), {}
    for second in range(2 * HOUR):
        for pid in [pid for pid, end in ends.items() if end <= fake.mono]:
            del mac.running[pid], ends[pid]
        if rng.random() < 0.25:
            pid = 100 + second % 900
            mac.start(pid, f"198.51.100.{rng.randrange(250)}:{1000 + second}")
            ends[pid] = fake.mono + 2.5
        if second % 1500 == 1499:
            st.close()
            st = open_store(folder)
            obs = Observer(folder, st, mac.organs(st, guard), RULES, fake.clock())
        obs.tick()
        fake.step(1.03)
    told, starts = stored(st, "connection"), {e.attrs["exec"]: e.subject for e in stored(st, "exec_start")}
    assert len(mac.listed) > 100 and {(e.attrs["exec"], e.attrs["remote"]) for e in told} == mac.listed
    assert all(starts[e.attrs["exec"]] == e.subject for e in told)


# --- cost ------------------------------------------------------------------------------------------------------------

class Meter:
    """Stands in for getrusage: the CPU seconds that a test lets the cell and its children use."""

    def __init__(self, monkeypatch) -> None:
        self.used = collections.Counter()
        monkeypatch.setattr(observer.resource, "getrusage", self.read)

    def read(self, who):
        name = {observer.resource.RUSAGE_SELF: "self", observer.resource.RUSAGE_CHILDREN: "children"}[who]
        return types.SimpleNamespace(ru_utime=self.used[name, "user"], ru_stime=self.used[name, "system"])


def test_over_budget_stretches_and_under_budget_relaxes(folder, monkeypatch):
    fake, meter = FakeClock(), Meter(monkeypatch)
    executions = Scripted()
    st, obs = make(folder, {"executions": executions}, fake)
    obs.tick()

    def run_for(seconds, share, step=10):
        for _ in range(seconds // step):
            fake.step(step)
            meter.used["self", "user"] += step * share
            obs.tick()

    run_for(600, 0.05)                      # 5 % of a core: over budget
    assert st.meta_get("stretch") == "2"
    run_for(600, 0.05)
    assert st.meta_get("stretch") == "4"
    calls = len(executions.calls)
    run_for(80, 0.05, step=1)
    assert len(executions.calls) - calls == 10            # every 8 s while stretched by 4
    run_for(520, 0.05)
    assert st.meta_get("stretch") == "4"    # at most 4
    run_for(600, 0.005)                     # below half the budget, not yet for 1800 s
    assert st.meta_get("stretch") == "4"
    run_for(1200, 0.005)
    assert st.meta_get("stretch") == "2"
    run_for(600, 0.015)                     # within the budget, above half: no change, and the count starts again
    run_for(1200, 0.005)
    assert st.meta_get("stretch") == "2"
    run_for(600, 0.005)
    assert st.meta_get("stretch") == "1"
    run_for(1800, 0.0)
    assert st.meta_get("stretch") == "1"    # at least 1
    # Each change is one event, stamped with the tick that made it; so the record says when the cell looked less often.
    assert [(e.ts - T0, dict(e.attrs)) for e in stored(st, "pace")] == [
        (600, {"stretch": 2}), (1200, {"stretch": 4}), (3600, {"stretch": 2}), (6000, {"stretch": 1})]
    assert {e.subject for e in stored(st)} == {"observer"}


def test_a_change_of_the_pace_is_told_once_whatever_fails(folder, monkeypatch):
    """The event and the noted pace are one write: a tick that fails tells neither, and the next one tells both."""
    fake, meter, organs = FakeClock(), Meter(monkeypatch), {"executions": Scripted()}
    st, obs = make(folder, organs, fake)
    obs.tick()
    assert stored(st, "pace") == []         # a record begins with the usual pace, and nothing is said of that
    meter.used["self", "user"] += 60
    fake.step(600)
    with monkeypatch.context() as patch:
        refuse(patch, "meta_set", when=lambda key, value: key == "last_tick")
        with pytest.raises(sqlite3.OperationalError):
            obs.tick()
    assert stored(st, "pace") == [] and st.meta_get("stretch") == "1"
    fake.step(1)
    obs.rebuild(organs)
    obs.tick()
    for restart in (False, True):
        if restart:
            st.close()
            st, obs = make(folder, organs, fake)
        fake.step(2)
        obs.tick()
        assert [(e.ts, dict(e.attrs)) for e in stored(st, "pace")] == [(T0 + 601, {"stretch": 2})]
        assert st.meta_get("stretch") == "2"
    assert all_verdicts(st) == [] and st.entities_before(2 ** 62) == {}          # it is evidence of nothing


@pytest.mark.parametrize("who", ["self", "children"])
@pytest.mark.parametrize("where", ["user", "system"])
@pytest.mark.parametrize("share, stretch", [(0.021, "2"), (0.02, "1")])
def test_the_budget_is_two_percent_for_the_cell_and_its_children(folder, monkeypatch, who, where, share, stretch):
    fake, meter = FakeClock(), Meter(monkeypatch)
    st, obs = make(folder, {}, fake)
    obs.tick()
    meter.used[who, where] += 600 * share
    fake.step(600)
    obs.tick()
    assert st.meta_get("stretch") == stretch


def test_time_asleep_is_not_cheap_time(folder, monkeypatch):
    fake, meter = FakeClock(), Meter(monkeypatch)
    st, obs = make(folder, {}, fake)
    obs.tick()
    meter.used["self", "user"] += 30        # 5 % of the ten minutes the Mac was awake
    fake.sleep(8 * HOUR)
    fake.step(600)
    obs.tick()
    assert st.meta_get("stretch") == "2" and st.meta_get("cost_permille") == "50"


@pytest.mark.parametrize("kept, stretch", [("1", 1), ("2", 2), ("4", 4), ("0", 1), ("99", 1), ("fast", 1), (None, 1)])
def test_a_start_takes_the_stretch_from_the_record_and_it_slows_every_organ(folder, monkeypatch, kept, stretch):
    fake, meter = FakeClock(), Meter(monkeypatch)
    st = open_store(folder)
    if kept is not None:
        st.meta_set("stretch", kept)
    for name, seconds in INTERVALS.items():
        organ = Scripted()
        obs = Observer(folder, st, {name: organ}, RULES, fake.clock())
        obs.tick()
        meter.used["self", "user"] += 0.015 * seconds * stretch           # within the budget: no change
        fake.step(seconds * stretch - 1)
        obs.tick()
        assert len(organ.calls) == 1, name
        fake.step(1)
        obs.tick()
        assert len(organ.calls) == 2, name


def test_the_measured_cost_is_in_the_record_with_its_time(folder, monkeypatch):
    fake, meter = FakeClock(), Meter(monkeypatch)
    st, obs = make(folder, {}, fake)
    for _ in range(599):
        obs.tick()
        fake.step(1)
    assert st.meta_get("cost_permille") is None and st.meta_get("cost_at") is None       # nothing measured yet
    meter.used["self", "user"], meter.used["children", "system"] = 5.0, 3.6
    fake.step(1)
    obs.tick()
    assert (st.meta_get("cost_permille"), st.meta_get("cost_at")) == ("14", str(T0 + 600))        # 8.6 s of 600


# --- what a tick writes ----------------------------------------------------------------------------------------------

class Counting(Store):
    """A record that notes every write it is asked for, and every transaction."""

    def __init__(self, conn) -> None:
        super().__init__(conn)
        self.writes, self.said = [], []
        conn.set_trace_callback(self.said.append)

    def transactions(self) -> int:
        return sum(sql == "BEGIN IMMEDIATE" for sql in self.said)

    def add_event(self, event):
        self.writes.append(("event", event.kind))
        return super().add_event(event)

    def snapshot_set(self, organ, values):
        self.writes.append(("snapshot", organ))
        return super().snapshot_set(organ, values)

    def meta_set(self, key, value):
        self.writes.append((key, value))
        return super().meta_set(key, value)

    def clear(self) -> None:
        self.writes.clear()
        self.said.clear()


def counting(folder, organs, fake):
    st = Counting(open_store(folder)._conn)
    return st, Observer(folder, st, organs, RULES, fake.clock())


def quiet_organs():
    return {name: Scripted(snap={f"{name}-{n}": "x" for n in range(5)}) for name in INTERVALS}


def test_a_quiet_mac_writes_the_time_twice_a_minute_and_nothing_else(folder):
    fake = FakeClock()
    st, obs = counting(folder, quiet_organs(), fake)
    obs.tick()
    assert sorted(name for name, _ in st.writes) == ["clock_zero", "last_count", "last_tick"] + ["snapshot"] * 5 + [
        "started_at", "stretch"]
    assert st.transactions() == 2           # the day's prune is one of its own
    st.clear()
    for _ in range(300):                    # five minutes, a tick a second, organs polled at their intervals
        fake.step(1)
        obs.tick()
    assert st.writes == [("last_tick", str(T0 + n * 30)) for n in range(1, 11)]
    assert st.transactions() == 10
    assert sum(sql.startswith(("INSERT", "UPDATE", "DELETE")) for sql in st.said) == 10


def test_where_the_other_clock_began_is_noted_again_only_when_the_clock_was_set(folder):
    """The readings have fractions and the wall clock's time has none: a second more or less is no news."""
    fake = FakeClock()
    st, obs = counting(folder, quiet_organs(), fake)
    obs.tick()
    began = int(st.meta_get("clock_zero"))
    st.clear()
    for _ in range(200):
        fake.step(1.37)
        obs.tick()
    assert {name for name, _ in st.writes} == {"last_tick"}
    for by in (-150, 150, 2 * DAY):         # back as well as ahead
        fake.set_by(by)
        obs.tick()
        began += by
        assert abs(int(st.meta_get("clock_zero")) - began) <= 1, by


def test_a_snapshot_is_written_when_it_changes_and_only_then(folder):
    fake, organs = FakeClock(), quiet_organs()
    st, obs = counting(folder, organs, fake)
    obs.tick()
    st.clear()
    organs["executions"].snap["another"] = "y"
    for _ in range(20):
        fake.step(1)
        obs.tick()
    assert st.writes == [("snapshot", "executions"), ("last_count", "6")] and st.transactions() == 1
    assert st.snapshot_get("executions")["another"] == "y"
    st.clear()
    again = Observer(folder, st, organs, RULES, fake.clock())
    again.tick()                            # a start with nothing new writes no snapshot either
    assert st.writes == []


def test_an_event_its_keys_and_its_verdicts_are_one_transaction(folder):
    fake = FakeClock()
    st, obs = counting(folder, {"executions": Scripted([[], [exec_start(), connection()]])}, fake)
    obs.tick()
    st.clear()
    fake.step(2)
    obs.tick()
    assert st.writes == [("event", "exec_start"), ("event", "connection")] and st.transactions() == 2
    assert len(all_verdicts(st)) == 1


def test_a_clean_stop_writes_the_time_of_the_last_tick(folder):
    fake, organs = FakeClock(), quiet_organs()
    st, obs = counting(folder, organs, fake)
    obs.tick()
    fake.step(7)
    obs.tick()
    st.clear()
    organs["self"].snap["another"] = "y"
    obs.save()
    assert st.writes == [("snapshot", "self"), ("last_tick", str(T0 + 7))] and st.transactions() == 1
    st.clear()
    obs.save()
    assert st.writes == []


# --- run: the start --------------------------------------------------------------------------------------------------

def stand_in(tmp_path, monkeypatch) -> Path:
    home = tmp_path / "home"
    home.mkdir(mode=0o700)
    monkeypatch.setenv("HOME", str(home))
    return home


def gate_home(tmp_path, monkeypatch) -> Home:
    return Home(stand_in(tmp_path, monkeypatch) / ".tesseract-gate")


def scripted_live(monkeypatch, organs=None):
    """Scripted organs in place of the real ones; returns a list of (store, organs), one per time they were built."""
    built = []

    def live(home, st, guard):
        made = organs(st) if callable(organs) else organs
        built.append((st, made if made is not None else {"executions": Scripted(rest=[exec_start()])}))
        return built[-1][1]

    monkeypatch.setattr(observer, "live_organs", live)
    return built


def scripted_time(monkeypatch, fake, pause=1.0) -> None:
    """`run` on a scripted clock: each pause of its loop is time that passes."""
    monkeypatch.setattr(observer, "live_clock", fake.clock)
    monkeypatch.setattr(observer, "SLEEP", pause)
    monkeypatch.setattr(observer.time, "sleep", fake.step)


def record_of(home) -> Store:
    return open_store(home.root / "sense")


def asides(home) -> list[str]:
    """The records moved aside, without their side files."""
    return sorted(p.name for p in (home.root / "sense").glob("sense.db.broken-*")
                  if not p.name.endswith(("-wal", "-shm")))


def test_off_macos_run_says_so_and_returns_2(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(observer.sys, "platform", "linux")
    home = gate_home(tmp_path, monkeypatch)
    assert observer.run(home, once=True) == 2
    assert "gate sense watches macOS only for now" in capsys.readouterr().err
    assert not home.root.exists()


@macos
@pytest.mark.parametrize("linked", [False, True])
def test_a_gate_home_in_a_guarded_folder_is_refused_untouched(tmp_path, monkeypatch, capsys, linked):
    root = stand_in(tmp_path, monkeypatch)
    documents = root / "Documents"
    documents.mkdir()
    (documents / "notes.txt").write_text("x")
    if linked:                              # the text of the path does not show where it leads
        (root / "gates").symlink_to(documents)
    home = Home((root / "gates" if linked else documents) / ".tesseract-gate")
    scripted_live(monkeypatch)
    ids = sense_touch.guarded_ids([documents])
    seen = []
    with pytest.MonkeyPatch.context() as mp:
        at_call = sense_touch.record(mp, seen, ids)
        first = observer.run(home, once=True)
        second = observer.run(home, once=True, agent=True)
    assert (first, second) == (20, 0)
    assert at_call == [] and sense_touch.touches(seen, ids) == []
    assert any(path and str(tmp_path) in path for _, path in seen)     # the recorder saw the walk
    assert not os.path.lexists(home.root)
    assert "is in a folder the system guards" in capsys.readouterr().err


@macos
def test_a_home_that_cannot_be_walked_is_refused(tmp_path, monkeypatch):
    home = gate_home(tmp_path, monkeypatch)
    monkeypatch.setenv("HOME", "relative/home")
    assert observer.run(home, once=True) == 20
    assert observer.run(home, once=True, agent=True) == 0
    assert not home.root.exists()


@macos
def test_a_system_without_a_safe_walk_is_refused(tmp_path, monkeypatch, capsys):
    home = gate_home(tmp_path, monkeypatch)
    monkeypatch.setattr(safety.Guard, "kernel_nofollow", property(lambda self: False))
    assert observer.run(home, once=True) == 20
    assert observer.run(home, once=True, agent=True) == 0
    assert "this system does not offer what the cell needs to walk paths safely" in capsys.readouterr().err
    assert not home.root.exists()


@macos
def test_a_cell_folder_that_cannot_be_made_returns_23(tmp_path, monkeypatch):
    home = gate_home(tmp_path, monkeypatch)
    home.root.mkdir(mode=0o700)
    (home.root / "sense").write_text("not a folder")
    assert observer.run(home, once=True) == 23


HOLD_LOCK = ("import sys, time; from pathlib import Path; from tesseract_gate.sense import store; "
             "fd = store.run_lock(Path(sys.argv[1])); print('held' if fd is not None else 'free', flush=True); "
             "sys.stdin.readline()")


class LockHolder:
    def __init__(self, folder):
        self.child = subprocess.Popen([sys.executable, "-c", HOLD_LOCK, str(folder)], stdin=subprocess.PIPE,
                                      stdout=subprocess.PIPE, text=True)

    def __enter__(self):
        assert self.child.stdout.readline().strip() == "held"
        return self

    def __exit__(self, *exc):
        self.child.stdin.close()
        self.child.wait(timeout=10)
        self.child.stdout.close()


@macos
def test_a_second_run_exits_20_and_0_as_an_agent(tmp_path, monkeypatch, capsys):
    home = gate_home(tmp_path, monkeypatch)
    folder = safety.cell_folder(home)
    built = scripted_live(monkeypatch)
    with LockHolder(folder):
        assert observer.run(home, once=True) == 20
        assert observer.run(home, once=True, agent=True) == 0
    assert "another gate sense run is running" in capsys.readouterr().err
    assert built == [] and not (folder / "sense.db").exists()
    assert observer.run(home, once=True) == 0             # the lock is free again


@macos
def test_a_second_run_never_opens_or_moves_a_broken_record(tmp_path, monkeypatch):
    home = gate_home(tmp_path, monkeypatch)
    folder = safety.cell_folder(home)
    garbage = b"this is not a database " * 200
    (folder / "sense.db").write_bytes(garbage)
    scripted_live(monkeypatch)
    with LockHolder(folder):
        assert observer.run(home, once=True) == 20
        assert observer.run(home, once=True, agent=True) == 0
    assert (folder / "sense.db").read_bytes() == garbage
    assert sorted(p.name for p in folder.iterdir()) == ["run.lock", "sense.db"]


@macos
def test_a_malformed_store_is_moved_aside_and_reported(tmp_path, monkeypatch, capsys):
    home = gate_home(tmp_path, monkeypatch)
    folder = safety.cell_folder(home)
    (folder / "sense.db").write_bytes(b"MARKER, not a database " * 200)
    scripted_live(monkeypatch)
    assert observer.run(home, once=True) == 0
    assert len(asides(home)) == 1
    st = record_of(home)
    assert int(st.meta_get("reset_at")) >= int(time.time()) - 60
    assert stored(st, "exec_start")
    said = capsys.readouterr().err.splitlines()
    assert len(said) == 1 and "moved aside" in said[0] and "MARKER" not in said[0]


@macos
def test_a_healthy_start_sets_no_reset(tmp_path, monkeypatch, capsys):
    home = gate_home(tmp_path, monkeypatch)
    scripted_live(monkeypatch)
    assert observer.run(home, once=True) == 0
    assert observer.run(home, once=True) == 0
    assert record_of(home).meta_get("reset_at") is None
    assert asides(home) == [] and capsys.readouterr().err == ""


# --- run: a damaged record -------------------------------------------------------------------------------------------

def lived_in(home) -> bytes:
    """A closed record of some hundred events, keys and snapshot rows, so that every table and index has pages of its
    own below its root. Returns the file's bytes."""
    folder, now = safety.cell_folder(home), int(time.time())
    st = REAL_OPEN(Store, folder)
    with st.transaction():
        for n in range(700):
            seen = connection(remote=f"203.0.113.{n % 250}:{1000 + n}")(now - 7000 + n)
            st.record(seen, [(PROGRAM, "program"), (f"dest:{PROGRAM}:{seen.attrs['remote']}", "dest")], [])
        st.add_verdict(now - 5, PROGRAM, 80, "would_alert", ["new_code"], RULES.id)
        st.snapshot_set("executions", {f"{n}.1.1": f"program:platform:com.example.tool{n}" for n in range(700)})
        st.meta_set("last_tick", str(now - 5))
    st.close()
    return (folder / "sense.db").read_bytes()


def pages_of(db: Path) -> dict[tuple[str, str], int]:
    """A page of every kind, page 1 apart: the root of each table and index, and the first leaf below a root that is
    none itself."""
    data = db.read_bytes()
    size = int.from_bytes(data[16:18], "big")
    with contextlib.closing(sqlite3.connect(db)) as conn:
        roots = conn.execute("SELECT name, rootpage FROM sqlite_master WHERE rootpage > 0").fetchall()
    found = {}
    for name, number in roots:
        while True:
            page = data[(number - 1) * size:number * size]
            leaf = page[0] in (0x0A, 0x0D)
            found[name, "leaf" if leaf else "inner"] = number
            if leaf:
                break
            cell = int.from_bytes(page[12:14], "big")      # an inner page's first cell begins with its child's number
            number = int.from_bytes(page[cell:cell + 4], "big")
    return found


@macos
def test_a_record_damaged_on_any_kind_of_page_is_put_right_at_the_first_start(tmp_path, monkeypatch, capsys):
    home = gate_home(tmp_path, monkeypatch)
    sound = lived_in(home)
    folder = home.root / "sense"
    scripted_live(monkeypatch, lambda st: {"executions": Programs({"9.9.9": exec_start(OTHER)},
                                                                  st.snapshot_get("executions"))})
    kinds = pages_of(folder / "sense.db")
    assert len(kinds) == 17 and sum(kind == "inner" for _, kind in kinds) == 6
    damaged = {str(kind): (sound[:(page - 1) * 4096] + b"\xff" * 4096 + sound[page * 4096:])
               for kind, page in kinds.items()}
    middle = len(sound) // 4096 // 2 * 4096
    damaged |= {"cut to three quarters": sound[:middle // 2 * 3 // 4096 * 4096], "cut to half": sound[:middle],
                "its last page cut in half": sound[:-2048],
                "a page of zeros": sound[:middle] + bytes(4096) + sound[middle + 4096:]}
    for title, data in damaged.items():
        shutil.rmtree(folder)
        folder.mkdir(mode=0o700)
        (folder / "sense.db").write_bytes(data)
        assert observer.run(home, once=True) == 0, title
        assert len(asides(home)) == 1, title
        st = record_of(home)
        assert st.meta_get("reset_at") is not None and len(stored(st, "exec_start")) == 1, title
        st.close()
        assert observer.run(home, once=True) == 0 and len(asides(home)) == 1, title
        said = capsys.readouterr().err.splitlines()
        assert len(said) == 1 and "moved aside" in said[0], title
    shutil.rmtree(folder)
    folder.mkdir(mode=0o700)
    (folder / "sense.db").write_bytes(sound)               # and a sound one is kept
    assert observer.run(home, once=True) == 0 and asides(home) == []
    assert len(stored(record_of(home), "connection")) == 700


def one_byte_damages(db: Path, kind: str) -> list[tuple[int, int]]:
    """Places in the file, each with the value that a wrong byte has there."""
    data, pages, rng = db.read_bytes(), pages_of(db), random.Random(20261222)
    if kind == "page 1":                    # the header and the tables' text, without the two bytes that stay a limit:
        places = [at for at in range(4096) if data[at] and at not in (18, 47)]       # the write version and the format
    elif kind == "the snapshots' index":
        page = pages["sqlite_autoindex_snapshots_1", "leaf"] - 1
        places = [at for at in range(page * 4096, page * 4096 + 4096) if data[at]]
    else:                                   # the byte in a row's header that says: this is a number of four bytes
        places = []
        for table, before in (("events", rb"[\x05-\x09]\x00"), ("entities", rb"[\x07-\x0a].{1,2}\x15"),
                              ("verdicts", rb"[\x07-\x0a]\x00")):
            page = data[(pages[table, "leaf"] - 1) * 4096:pages[table, "leaf"] * 4096]
            found = [match.end() for match in re.finditer(before + rb"(?=\x04)", page, re.DOTALL)]
            assert len(found) > 10, table
            places += [(pages[table, "leaf"] - 1) * 4096 + at for at in rng.sample(found, 10)]
        return [(at, 0x15) for at in places]                              # and now it is a text of four bytes
    return [(at, rng.choice([value for value in range(256) if value != data[at]])) for at in rng.sample(places, 90)]


@macos
@pytest.mark.parametrize("kind", ["page 1", "the snapshots' index", "a stored time"])
def test_one_wrong_byte_never_keeps_the_cell_off(tmp_path, monkeypatch, capsys, kind):
    """The first start after the damage watches again, with the record as it is or with a new one beside the copy."""
    home, world = gate_home(tmp_path, monkeypatch), World()
    folder = safety.cell_folder(home)
    db = folder / "sense.db"
    world.programs.update({f"{n}.1.1": exec_start(f"program:code:{n:040x}") for n in range(12)})
    world.items.update({PLIST: AGENT_PATH, PLIST + "2": AGENT_PATH})
    world.links.append((PROGRAM, "203.0.113.7:443"))
    scripted_live(monkeypatch, world.organs)
    before = (int(time.time()) - 2 * HOUR) // 256 * 256 + 0xC0          # times whose bytes are no text
    st = REAL_OPEN(Store, folder)
    for n in range(32):
        st.record(connection(remote=f"203.0.113.{n}:80")(before + n), [(f"dest:{n}", "dest")], [
            (before + n, PROGRAM, 80, "would_alert", ("new_code",), RULES.id)])
    st.close()
    assert observer.run(home, once=True) == 0
    sound, copies = db.read_bytes(), 0
    for at, value in one_byte_damages(db, kind):
        for path in folder.iterdir():
            path.unlink()
        db.write_bytes(sound[:at] + bytes([value]) + sound[at + 1:])
        assert observer.run(home, once=True) == 0, (kind, at, value)
        copies += len(asides(home))
        said = capsys.readouterr().err
        assert len(said.splitlines()) == len(asides(home)) <= 1 and "Traceback" not in said
    assert copies > 5                       # and in that sample there were some that hurt


@macos
@pytest.mark.parametrize("table", ["snapshots", "meta"])
def test_a_value_that_is_not_text_stops_no_start(tmp_path, monkeypatch, capsys, table):
    home, world = gate_home(tmp_path, monkeypatch), World()
    world.programs["1.1.1"], world.items[PLIST] = exec_start(), AGENT_PATH
    scripted_live(monkeypatch, world.organs)
    assert observer.run(home, once=True) == 0
    with contextlib.closing(sqlite3.connect(home.root / "sense" / "sense.db", isolation_level=None)) as conn:
        conn.execute(f"UPDATE {table} SET value = CAST(x'4D41524B4552FF' AS TEXT)")
    for _ in range(2):
        assert observer.run(home, once=True) == 0
    assert "MARKER" not in capsys.readouterr().err and asides(home) == []
    st = record_of(home)
    again = table == "snapshots"            # what the organs no longer know is reported as new, once
    assert len(stored(st, "exec_start")) == len(stored(st, "startup_item")) == 1 + again
    assert st.snapshot_get("startup") == {PLIST: AGENT_PATH} and st.meta_get("last_tick") is not None
    assert st.bad_rows == 0                 # what was unreadable has been written again


STAGES = {"the look at its pages": lambda patch, fail: refuse(patch, "check", fail, StoreBroken("planted")),
          "the rules": lambda patch, fail: refuse(patch, "meta_get", lambda key: key == "rules_error" and fail(),
                                                  StoreBroken("planted")),
          "the organs": lambda patch, fail: refuse(patch, "snapshot_get", fail, StoreBroken("planted")),
          "the warm-up": lambda patch, fail: refuse(patch, "tail", fail, StoreBroken("planted"))}


@macos
@pytest.mark.parametrize("stage", STAGES)
@pytest.mark.parametrize("times_broken", [1, 3, 4])
def test_a_start_recovers_a_record_that_breaks_at_any_step(tmp_path, monkeypatch, stage, times_broken):
    home = gate_home(tmp_path, monkeypatch)
    folder = safety.cell_folder(home)
    scripted_live(monkeypatch, lambda st: {"executions": Programs({"9.9.9": exec_start()},
                                                                  st.snapshot_get("executions"))})
    left, moved = [times_broken], []

    def fail(*args):
        left[0] -= 1
        return left[0] >= 0

    def move_aside(folder, now):            # it would find nothing wrong with this record
        moved.append(now)
        for name in os.listdir(folder):
            if name.startswith("sense.db") and ".broken-" not in name:
                os.rename(folder / name, folder / name.replace("sense.db", f"sense.db.broken-{now}.{len(moved)}"))
        return folder / f"sense.db.broken-{now}.{len(moved)}"

    STAGES[stage](monkeypatch, fail)
    monkeypatch.setattr(store, "move_aside", move_aside)
    code = observer.run(home, once=True)
    monkeypatch.undo()
    if times_broken == 4:                   # four opens and three moves, then it gives up
        assert code == 23 and len(moved) == 3
    else:
        assert code == 0 and len(moved) == times_broken
        assert open_store(folder).meta_get("reset_at") == str(moved[-1])
    assert all(type(now) is int for now in moved)


@macos
def test_recovery_stops_after_three_rounds(tmp_path, monkeypatch, capsys):
    home = gate_home(tmp_path, monkeypatch)
    scripted_live(monkeypatch)
    opened, moved = [], []

    def broken(cls, folder, **kw):
        opened.append(folder)
        raise StoreBroken("still broken")

    monkeypatch.setattr(store.Store, "open", classmethod(broken))

    def move_aside(folder, now):
        moved.append(now)
        if len(moved) > 10:
            raise AssertionError("recovery has no end")
        return folder / "sense.db.broken-1"

    monkeypatch.setattr(store, "move_aside", move_aside)
    assert observer.run(home, once=True) == 23
    assert len(opened) == 4 and len(moved) == 3
    assert all(type(now) is int for now in moved)
    assert "still broken after 3" in capsys.readouterr().err.splitlines()[-1]


@macos
def test_nothing_moved_means_the_next_round_simply_opens(tmp_path, monkeypatch):
    home = gate_home(tmp_path, monkeypatch)
    scripted_live(monkeypatch)
    tries = []

    def flaky(cls, folder, **kw):
        tries.append(1)
        if len(tries) == 1:
            raise StoreBroken("someone else recovered it")
        return REAL_OPEN(cls, folder, **kw)

    monkeypatch.setattr(store.Store, "open", classmethod(flaky))
    monkeypatch.setattr(store, "move_aside", lambda folder, now: None)
    assert observer.run(home, once=True) == 0
    assert len(tries) == 2
    assert record_of(home).meta_get("reset_at") is None


@macos
def test_the_time_of_a_move_is_kept_when_a_later_round_moves_nothing(tmp_path, monkeypatch):
    """The first round moves a broken record. The second finds the new one broken too, but nothing to move."""
    home = gate_home(tmp_path, monkeypatch)
    folder = safety.cell_folder(home)
    scripted_live(monkeypatch)
    rounds, answers = [], [folder / "sense.db.broken-5", None]

    def flaky(cls, folder, **kw):
        rounds.append(1)
        if len(rounds) <= 2:
            raise StoreBroken("planted")
        return REAL_OPEN(cls, folder, **kw)

    monkeypatch.setattr(store.Store, "open", classmethod(flaky))
    monkeypatch.setattr(store, "move_aside", lambda folder, now: moved.append(now) or answers.pop(0))
    moved = []
    assert observer.run(home, once=True) == 0
    assert len(rounds) == 3 and len(moved) == 2
    assert record_of(home).meta_get("reset_at") == str(moved[0])


@macos
def test_a_reset_that_could_not_be_noted_is_noted_by_the_next_start(tmp_path, monkeypatch, capsys):
    home = gate_home(tmp_path, monkeypatch)
    folder = safety.cell_folder(home)
    (folder / "sense.db").write_bytes(b"not a database " * 300)
    scripted_live(monkeypatch)
    with monkeypatch.context() as patch:
        refuse(patch, "meta_set", when=lambda key, value: key == "reset_at")
        assert observer.run(home, once=True) == 23          # the code, and no exception out of run
    said = capsys.readouterr().err
    assert FULL in said and "Traceback" not in said
    (moved,) = asides(home)
    for _ in range(2):
        assert observer.run(home, once=True) == 0
    st = record_of(home)
    assert st.meta_get("reset_at") == moved.rpartition("-")[2]
    st.meta_set("reset_at", "5")                            # noted once: an old copy changes nothing later
    st.close()
    assert observer.run(home, once=True) == 0
    assert record_of(home).meta_get("reset_at") == "5"


BUSY = r"""
import sqlite3, sys, time
conn = sqlite3.connect(sys.argv[1], isolation_level=None, timeout=0)
conn.execute("BEGIN IMMEDIATE")
conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES ('held', '1')")
print("held", flush=True)
time.sleep(1.0)
print(time.monotonic(), flush=True)        # from here on it lets go
conn.execute("COMMIT")
conn.close()
"""


@macos
def test_a_busy_store_is_not_moved_aside(tmp_path, monkeypatch):
    home = gate_home(tmp_path, monkeypatch)
    folder = safety.cell_folder(home)
    open_store(folder).close()
    scripted_live(monkeypatch)
    child = subprocess.Popen([sys.executable, "-c", BUSY, str(folder / "sense.db")], stdout=subprocess.PIPE, text=True)
    try:
        assert child.stdout.readline().strip() == "held"
        assert observer.run(home, once=True) == 0
        returned = time.monotonic()
        assert returned > float(child.stdout.readline())    # it waited for the holder
    finally:
        child.wait(timeout=10)
        child.stdout.close()
    assert asides(home) == []


@macos
def test_an_open_that_fails_otherwise_returns_23_and_moves_nothing(tmp_path, monkeypatch, capsys):
    home = gate_home(tmp_path, monkeypatch)
    scripted_live(monkeypatch)
    moved = []
    monkeypatch.setattr(store, "move_aside", lambda folder, now: moved.append(now))
    for error, words in ((sqlite3.OperationalError("database is locked"), "database is locked"),
                         (OSError(28, "No space left on device", "/a/path"), "No space left on device"),
                         (sqlite3.OperationalError("a sentence with MARKER in it"), "OperationalError")):
        def failing(cls, folder, error=error, **kw):
            raise error
        monkeypatch.setattr(store.Store, "open", classmethod(failing))
        assert observer.run(home, once=True) == 23
        said = capsys.readouterr().err
        assert words in said and "MARKER" not in said and "/a/path" not in said and len(said.splitlines()) == 1
    assert moved == []


@macos
def test_a_warm_up_that_fails_returns_23(tmp_path, monkeypatch, capsys):
    home = gate_home(tmp_path, monkeypatch)
    scripted_live(monkeypatch)
    refuse(monkeypatch, "tail", error=sqlite3.OperationalError("disk I/O error"))
    assert observer.run(home, once=True) == 23
    assert "disk I/O error" in capsys.readouterr().err and asides(home) == []


@macos
def test_a_bad_local_rule_file_falls_back_and_is_reported(tmp_path, monkeypatch):
    home = gate_home(tmp_path, monkeypatch)
    folder = safety.cell_folder(home)
    (folder / "rules.json").write_text("{")
    used = []
    real_init = Observer.__init__

    def noting(self, folder, st, organs, rule_set, clock):
        used.append(rule_set)
        real_init(self, folder, st, organs, rule_set, clock)

    monkeypatch.setattr(Observer, "__init__", noting)
    scripted_live(monkeypatch)
    assert observer.run(home, once=True) == 0
    assert used[-1].id == rules.load(None).id
    st = open_store(folder)
    assert st.meta_get("rules_error")
    assert stored(st, "exec_start")                         # the tick ran
    st.close()
    shipped = json.loads(rules._packaged())
    shipped["alert_at"] = 60
    (folder / "rules.json").write_text(json.dumps(shipped))
    assert observer.run(home, once=True) == 0
    assert used[-1].alert_at == 60
    assert not open_store(folder).meta_get("rules_error")


@macos
def test_the_record_says_which_rules_the_cell_goes_by(tmp_path, monkeypatch):
    """The owner sees on the pages whether the file he put there is in use, and that one is there at all."""
    home = gate_home(tmp_path, monkeypatch)
    folder = safety.cell_folder(home)
    own = json.loads(rules._packaged()) | {"alert_at": 60}
    scripted_live(monkeypatch)

    def says():
        assert observer.run(home, once=True) == 0
        with contextlib.closing(open_store(folder)) as st:
            return st.meta_get("rules_used")

    assert says() == f"packaged:{rules.load(None).id}"
    (folder / "rules.json").write_text(json.dumps(own))
    assert says() == f"own:{rules.load(folder).id}" != f"own:{rules.load(None).id}"
    (folder / "rules.json").write_text("{")
    assert says() == f"packaged:{rules.load(None).id}"
    (folder / "rules.json").write_bytes(rules._packaged())
    assert says() == f"own:{rules.load(None).id}"
    (folder / "rules.json").unlink()
    assert says() == f"packaged:{rules.load(None).id}"


# --- run: the loop ---------------------------------------------------------------------------------------------------

@macos
def test_the_loop_runs_until_stop_and_saves_the_snapshots(tmp_path, monkeypatch):
    home = gate_home(tmp_path, monkeypatch)
    monkeypatch.setattr(observer, "SLEEP", 0.0)
    organ = Scripted(snap={"k": "v"})
    scripted_live(monkeypatch, {"executions": organ})
    ticks = []
    real_tick = Observer.tick

    def counting(self):
        ticks.append(1)
        real_tick(self)
        organ.snap = {"k": str(len(ticks))}

    monkeypatch.setattr(Observer, "tick", counting)
    assert observer.run(home, stop=lambda: len(ticks) >= 3) == 0
    assert len(ticks) == 3
    assert record_of(home).snapshot_get("executions") == {"k": "3"}     # saved once more when the loop ended


@macos
def test_ten_failing_ticks_end_the_loop_with_23(tmp_path, monkeypatch, capsys):
    home = gate_home(tmp_path, monkeypatch)
    monkeypatch.setattr(observer, "SLEEP", 0.0)
    scripted_live(monkeypatch)
    ticks = []

    def failing(self):
        ticks.append(1)
        if len(ticks) in (3, 7):
            return                          # a tick that completes starts the count again
        raise RuntimeError("tick failed with MARKER in it")

    monkeypatch.setattr(Observer, "tick", failing)
    assert observer.run(home, stop=lambda: len(ticks) > 100) == 23
    assert len(ticks) == 17
    said = capsys.readouterr().err
    assert "RuntimeError" in said and "MARKER" not in said


@macos
def test_ten_minutes_without_a_completed_tick_end_the_loop_with_23(tmp_path, monkeypatch):
    home, fake = gate_home(tmp_path, monkeypatch), FakeClock()
    scripted_time(monkeypatch, fake)
    scripted_live(monkeypatch)
    ticks = []

    def failing(self):
        ticks.append(1)
        fake.step(70)                       # each write waited for a busy record
        if len(ticks) <= 2:
            return
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(Observer, "tick", failing)
    assert observer.run(home, stop=lambda: len(ticks) > 100) == 23
    assert len(ticks) == 2 + 9              # nine times 71 s


@macos
def test_the_ten_failing_minutes_do_not_count_sleep(tmp_path, monkeypatch):
    """A tick fails just before the Mac falls asleep for the night: the next one is the second, not the last."""
    home, fake = gate_home(tmp_path, monkeypatch), FakeClock()
    scripted_time(monkeypatch, fake)
    scripted_live(monkeypatch)
    ticks = []

    def failing(self):
        ticks.append(1)
        if len(ticks) < 4:
            fake.sleep(8 * HOUR)
            raise sqlite3.OperationalError("disk I/O error")

    monkeypatch.setattr(Observer, "tick", failing)
    assert observer.run(home, stop=lambda: len(ticks) >= 6) == 0


@macos
def test_a_failing_tick_is_said_once_an_hour(tmp_path, monkeypatch, capsys):
    home, fake = gate_home(tmp_path, monkeypatch), FakeClock()
    scripted_time(monkeypatch, fake, pause=60.0)
    scripted_live(monkeypatch, lambda st: {"executions": Scripted()})
    ticks = []
    real_tick = Observer.tick

    def every_second(self):
        ticks.append(1)
        real_tick(self)
        if len(ticks) % 2:
            raise sqlite3.OperationalError(FULL)

    monkeypatch.setattr(Observer, "tick", every_second)
    assert observer.run(home, stop=lambda: len(ticks) >= 130) == 0
    said = capsys.readouterr().err.splitlines()
    assert len(said) == 3 and all("OperationalError" in line and FULL in line for line in said)      # 0, 60, 120 min


@macos
def test_a_failure_tied_to_one_organs_writes_ends_the_loop(tmp_path, monkeypatch, capsys):
    home, fake = gate_home(tmp_path, monkeypatch), FakeClock()
    scripted_time(monkeypatch, fake)
    built = scripted_live(monkeypatch, lambda st: {"executions": Scripted(snap={"a": "b"}), "connections": Scripted()})
    refused = refuse(monkeypatch, "snapshot_set", when=lambda organ, values: organ == "executions")
    assert observer.run(home, stop=lambda: fake.mono > 5000) == 23
    assert len(refused) == len(built) == 10               # every repeat asks every organ again, new from the record
    assert "10 failing tick(s)" in capsys.readouterr().err.splitlines()[-1]


@macos
def test_a_rebuild_that_fails_counts_as_a_failing_tick(tmp_path, monkeypatch, capsys):
    home = gate_home(tmp_path, monkeypatch)
    monkeypatch.setattr(observer, "SLEEP", 0.0)
    built = scripted_live(monkeypatch)
    written = refuse(monkeypatch, "add_event")
    read = refuse(monkeypatch, "tail", when=lambda *args: len(built) > 1)
    assert observer.run(home) == 23
    assert len(written) == 1 and len(read) == 9            # one tick failed, then nine looks at the record
    assert "10 failing tick(s)" in capsys.readouterr().err.splitlines()[-1]


@macos
def test_a_write_that_fails_once_is_repeated_and_nothing_is_lost(tmp_path, monkeypatch):
    home, world, fake = gate_home(tmp_path, monkeypatch), World(), FakeClock()
    scripted_time(monkeypatch, fake)
    built = scripted_live(monkeypatch, world.organs)
    ticks = []

    def on_the_way():
        ticks.append(1)
        if len(ticks) == 2:
            world.programs["1.1.1"], world.items[PLIST] = exec_start(), AGENT_PATH
            fake.step(MIN)
        return len(ticks) >= 5

    refused = refuse(monkeypatch, "add_event", when=lambda event: event.kind == "startup_item" and not refused)
    assert observer.run(home, stop=on_the_way) == 0
    st = record_of(home)
    assert len(refused) == 1 and len(built) == 2
    assert len(stored(st, "startup_item")) == 1 and st.snapshot_get("startup") == {PLIST: AGENT_PATH}


@macos
def test_a_stop_right_after_a_failing_tick_writes_no_snapshot(tmp_path, monkeypatch):
    home, world = gate_home(tmp_path, monkeypatch), World()
    monkeypatch.setattr(observer, "SLEEP", 0.0)
    world.items[PLIST] = AGENT_PATH
    scripted_live(monkeypatch, world.organs)
    with monkeypatch.context() as patch:
        refused = refuse(patch, "add_event")
        assert observer.run(home, stop=lambda: True) == 0
        assert len(refused) == 1
    st = record_of(home)
    assert st.snapshot_get("startup") == {} and st.meta_get("last_tick") is None
    st.close()
    assert observer.run(home, once=True) == 0
    assert len(stored(record_of(home), "startup_item")) == 1


@macos
def test_an_organ_that_raised_is_built_again_by_the_loop(tmp_path, monkeypatch):
    home, world, fake = gate_home(tmp_path, monkeypatch), {PLIST: AGENT_PATH}, FakeClock()
    scripted_time(monkeypatch, fake)
    built = scripted_live(monkeypatch, lambda st: {"startup": (Items if built else Half)(world,
                                                                                         st.snapshot_get("startup"))})
    assert observer.run(home, stop=lambda: fake.mono > 1100) == 0
    assert [e.kind for e in stored(record_of(home))] == ["organ_failure", "startup_item"] and len(built) == 2


@macos
def test_once_returns_23_when_its_tick_fails_and_leaves_the_loop_after_one(tmp_path, monkeypatch, capsys):
    home = gate_home(tmp_path, monkeypatch)
    built = scripted_live(monkeypatch)
    with monkeypatch.context() as patch:
        refuse(patch, "add_event")
        assert observer.run(home, once=True) == 23
    said = capsys.readouterr().err.splitlines()
    assert len(said) == 1 and FULL in said[0]
    assert observer.run(home, once=True, stop=lambda: False) == 0
    assert len(built) == 2 and len(built[1][1]["executions"].calls) == 1


@macos
def test_a_tick_that_raises_store_broken_ends_the_loop_at_once(tmp_path, monkeypatch):
    home = gate_home(tmp_path, monkeypatch)
    monkeypatch.setattr(observer, "SLEEP", 0.0)
    scripted_live(monkeypatch)
    ticks = []

    def broken(self):
        ticks.append(1)
        raise StoreBroken("the record broke")

    monkeypatch.setattr(Observer, "tick", broken)
    assert observer.run(home, stop=lambda: len(ticks) > 100) == 23
    assert len(ticks) == 1


@macos
@pytest.mark.parametrize("during", ["a tick", "the last save", "the look before a repeated tick"])
def test_a_record_that_breaks_under_the_loop_is_replaced_at_once(tmp_path, monkeypatch, capsys, during):
    home = gate_home(tmp_path, monkeypatch)
    monkeypatch.setattr(observer, "SLEEP", 0.0)
    lived_in(home)
    db = home.root / "sense" / "sense.db"
    page = pages_of(db)["verdicts_ts", "leaf"]
    built = scripted_live(monkeypatch)
    closed = []

    def breaks(self, *args):
        with open(db, "r+b") as file:
            file.seek((page - 1) * 4096)
            file.write(b"\xff" * 4096)
        raise StoreBroken("the record is broken: planted")

    real_move = store.move_aside

    def move_aside(folder, now):
        with pytest.raises(sqlite3.ProgrammingError):       # it is closed before it is moved
            built[-1][0].meta_get("last_tick")
        closed.append(now)
        return real_move(folder, now)

    with monkeypatch.context() as patch:
        patch.setattr(store, "move_aside", move_aside)
        if during == "a tick":
            patch.setattr(Observer, "tick", breaks)
        elif during == "the last save":
            patch.setattr(Observer, "save", breaks)
        else:
            refuse(patch, "add_event")
            patch.setattr(Observer, "rebuild", lambda self, organs, first=[], real=Observer.rebuild:
                          real(self, organs) if not first and not first.append(1) else breaks(self))
        ticks = []
        assert observer.run(home, stop=lambda: ticks.append(1) or len(ticks) >= 2) == 23
    assert len(closed) == 1 and len(asides(home)) == 1
    st = record_of(home)
    assert st.meta_get("reset_at") == str(closed[0]) and stored(st) == []
    st.close()
    assert "moved aside" in capsys.readouterr().err
    assert observer.run(home, once=True) == 0 and len(asides(home)) == 1


@macos
def test_the_last_save_that_fails_is_said(tmp_path, monkeypatch, capsys):
    home = gate_home(tmp_path, monkeypatch)
    scripted_live(monkeypatch)
    refuse(monkeypatch, "check", when=lambda *args: False)
    monkeypatch.setattr(Observer, "save", lambda self: (_ for _ in ()).throw(sqlite3.OperationalError(FULL)))
    assert observer.run(home, once=True) == 23
    said = capsys.readouterr().err.splitlines()
    assert len(said) == 1 and FULL in said[0] and "save" in said[0]


@macos
def test_a_record_that_is_gone_ends_the_loop(tmp_path, monkeypatch, capsys):
    home, fake = gate_home(tmp_path, monkeypatch), FakeClock()
    scripted_time(monkeypatch, fake)
    built = scripted_live(monkeypatch)

    def stop():
        if fake.mono == 1300:
            shutil.rmtree(home.root)        # the owner removed the gate's home
        return fake.mono > 5000

    assert observer.run(home, stop=stop) == 23
    assert fake.mono == 1600                # the next time the cost is measured
    said = capsys.readouterr().err.splitlines()
    assert len(said) == 1 and "no longer in its place" in said[0]
    assert not home.root.exists() and len(built) == 1
    fake.step(30)
    assert observer.run(home, once=True) == 0               # a start begins a new record there


@macos
def test_a_failing_tick_is_repeated_after_a_pause(tmp_path, monkeypatch):
    home = gate_home(tmp_path, monkeypatch)
    scripted_live(monkeypatch)
    pauses = []
    monkeypatch.setattr(observer.time, "sleep", pauses.append)
    refuse(monkeypatch, "add_event")
    assert observer.run(home) == 23
    assert pauses == [1.0] * 9


SIGNALS = [signal.SIGTERM, signal.SIGINT]


@macos
@pytest.mark.parametrize("number", SIGNALS)
def test_a_signal_during_the_pause_ends_the_loop_without_another_tick(tmp_path, monkeypatch, number):
    home, fake = gate_home(tmp_path, monkeypatch), FakeClock()
    scripted_time(monkeypatch, fake)
    built = scripted_live(monkeypatch)

    def pause(seconds):
        if fake.mono == 1001:
            signal.getsignal(number)(number, None)          # what the interpreter does when the signal comes
        fake.step(seconds)

    monkeypatch.setattr(observer.time, "sleep", pause)
    assert observer.run(home, stop=lambda: fake.mono > 1100) == 0
    assert fake.mono == 1002 and len(built[0][1]["executions"].calls) == 1       # two ticks, one poll
    assert record_of(home).meta_get("last_tick") == str(T0 + 1)                  # a clean stop


class Hangs(Scripted):
    """A poll that does not come back; `signals` arrive while it hangs."""

    def __init__(self, *signals) -> None:
        super().__init__(snap={"a": "b"})
        self.signals = list(signals)

    def poll(self, now):
        for number in self.signals:
            signal.getsignal(number)(number, None)
        return []


@macos
@pytest.mark.parametrize("signals, finished", [
    ([signal.SIGINT], True), ([signal.SIGTERM, signal.SIGTERM], True), ([signal.SIGTERM, signal.SIGINT], True),
    ([signal.SIGINT, signal.SIGINT], False), ([signal.SIGINT, signal.SIGTERM, signal.SIGINT], False)])
def test_only_a_second_ctrl_c_does_not_wait_for_the_tick(tmp_path, monkeypatch, capsys, signals, finished):
    home = gate_home(tmp_path, monkeypatch)
    monkeypatch.setattr(observer, "SLEEP", 0.0)
    built = scripted_live(monkeypatch, {"executions": Hangs(*signals)})
    assert observer.run(home) == 0
    assert capsys.readouterr().err == "" and len(built) == 1
    with pytest.raises(sqlite3.ProgrammingError):
        built[0][0].meta_get("last_tick")   # the record is closed
    assert record_of(home).snapshot_get("executions") == ({"a": "b"} if finished else {})


@macos
def test_a_signal_during_the_start_ends_it_before_the_first_tick(tmp_path, monkeypatch):
    home = gate_home(tmp_path, monkeypatch)
    organ = Scripted(rest=[exec_start()])

    def organs(st):
        signal.getsignal(signal.SIGTERM)(signal.SIGTERM, None)
        return {"executions": organ}

    scripted_live(monkeypatch, organs)
    assert observer.run(home, stop=lambda: True) == 0
    assert organ.calls == [] and stored(record_of(home)) == []


@macos
def test_ctrl_c_during_one_look_ends_it_without_a_traceback(tmp_path, monkeypatch, capsys):
    home = gate_home(tmp_path, monkeypatch)
    built = scripted_live(monkeypatch, lambda st: {"startup": Scripted([[exec_start()]], snap={"a": "b"}),
                                                   "self": Interrupted()})
    assert observer.run(home, once=True) == 0
    assert capsys.readouterr().err == ""
    with pytest.raises(sqlite3.ProgrammingError):
        built[0][0].meta_get("last_tick")
    assert record_of(home).snapshot_get("startup") == {}    # the look was not finished


class Interrupted(Scripted):
    def poll(self, now):
        raise KeyboardInterrupt


@macos
def test_a_run_closes_the_record_and_puts_the_handlers_back(tmp_path, monkeypatch):
    home = gate_home(tmp_path, monkeypatch)
    monkeypatch.setattr(observer, "SLEEP", 0.0)
    before = [signal.getsignal(number) for number in SIGNALS]
    built = scripted_live(monkeypatch)
    assert observer.run(home, once=True) == 0
    assert observer.run(home, stop=lambda: True) == 0
    with monkeypatch.context() as patch:
        refuse(patch, "add_event")
        assert observer.run(home, once=True) == 23
        assert observer.run(home, stop=lambda: False) == 23
    assert [signal.getsignal(number) for number in SIGNALS] == before
    assert len(built) == 3 + 10
    for st, _ in built:
        with pytest.raises(sqlite3.ProgrammingError):
            st.meta_get("last_tick")


LOOP = r"""
import sys
from pathlib import Path
from tesseract_gate.home import Home
from tesseract_gate.sense import observer
class Quiet:
    def poll(self, now): return []
    def snapshot(self): return {}
observer.live_organs = lambda home, st, guard: {"executions": Quiet()}
print("start", flush=True)
sys.exit(observer.run(Home(Path(sys.argv[1]))))
"""


def ended_by(home, number) -> tuple[int, str]:
    """The loop in a process of its own, sent a signal after its first tick: its exit code and what it said."""
    child = subprocess.Popen([sys.executable, "-c", LOOP, str(home.root)], stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, text=True)
    try:
        assert child.stdout.readline().strip() == "start"

        def ticked():
            try:
                ro = Store.open_readonly(home.root / "sense")
            except (StoreBroken, sqlite3.Error):
                return False
            if ro is None:
                return False
            try:
                return ro.meta_get("last_tick") is not None
            finally:
                ro.close()

        wait_for(ticked, timeout=20)
        child.send_signal(number)
        return child.wait(timeout=10), child.stderr.read()
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=10)
        child.stdout.close()
        child.stderr.close()


@macos
def test_sigterm_ends_the_loop_with_0(tmp_path, monkeypatch):
    assert ended_by(gate_home(tmp_path, monkeypatch), signal.SIGTERM) == (0, "")


@macos
def test_ctrl_c_ends_the_loop_like_sigterm(tmp_path, monkeypatch):
    assert ended_by(gate_home(tmp_path, monkeypatch), signal.SIGINT) == (0, "")


HANG = r"""
import sys, time
from pathlib import Path
from tesseract_gate.home import Home
from tesseract_gate.sense import observer
class Hangs:
    def poll(self, now):
        print("polling", flush=True)
        time.sleep(120)
        return []
    def snapshot(self): return {}
observer.live_organs = lambda home, st, guard: {"executions": Hangs()}
sys.exit(observer.run(Home(Path(sys.argv[1]))))
"""


@macos
def test_a_second_ctrl_c_ends_a_poll_that_hangs(tmp_path, monkeypatch):
    home = gate_home(tmp_path, monkeypatch)
    child = subprocess.Popen([sys.executable, "-c", HANG, str(home.root)], stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, text=True)
    try:
        assert child.stdout.readline().strip() == "polling"
        child.send_signal(signal.SIGINT)
        with pytest.raises(subprocess.TimeoutExpired):
            child.wait(timeout=0.5)         # the first one asks for a clean stop: the tick is to be finished
        child.send_signal(signal.SIGINT)
        assert child.wait(timeout=10) == 0 and child.stderr.read() == ""
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=10)
        child.stdout.close()
        child.stderr.close()
    assert observer.run(home, once=True) == 0                                    # and the next start goes on


# --- run: the real organs --------------------------------------------------------------------------------------------

RUN_ONCE = ("import sys; from pathlib import Path; from tesseract_gate.home import Home; "
            "from tesseract_gate.sense import observer; sys.exit(observer.run(Home(Path(sys.argv[1])), once=True))")
MARK = "--token=SECRETMARKER-7f3a"


def run_once_in_child(home: Home) -> int:
    """The cell does not announce its own children, so with real organs it runs in a child of its own: the test's
    processes are then its siblings, as other programs are to a real cell."""
    return subprocess.run([sys.executable, "-c", RUN_ONCE, str(home.root)], timeout=120).returncode


@contextlib.contextmanager
def settled_child(*args):
    """A child that has become its last program: it says so itself, from its own Python code. A look that meets a
    process in the middle of an exec announces it at the next poll, and `once` has none."""
    child = subprocess.Popen([sys.executable, "-c", "print('ready', flush=True); import time; time.sleep(60)", *args],
                             stdout=subprocess.PIPE, text=True)
    try:
        assert child.stdout.readline().strip() == "ready"
        yield child
    finally:
        if child.poll() is None:
            child.kill()
        child.wait(timeout=10)
        child.stdout.close()


def events_of(home, pid, kind):
    with contextlib.closing(REAL_OPEN(Store, home.root / "sense")) as st:
        return [e for e in stored(st, kind) if e.attrs.get("exec", "").startswith(f"{pid}.")]


@macos
def test_arguments_never_reach_the_store(tmp_path, monkeypatch):
    from tesseract_gate.sense.organs import kernel
    home = gate_home(tmp_path, monkeypatch)
    with settled_child(MARK) as child:
        assert MARK in kernel.args_cwd(child.pid)[0]        # the kernel really holds the marker
        assert run_once_in_child(home) == 0
        files = [p for p in (home.root / "sense").iterdir() if p.is_file()]
        blob = b"".join(p.read_bytes() for p in files)      # every file: the log (-wal) holds the newest events
        assert len(blob) > 0
        leaked = b"SECRETMARKER-7f3a" in blob                # a failure must not print the record's bytes
        assert not leaked
        starts = events_of(home, child.pid, "exec_start")
        assert len(starts) == 1 and starts[0].attrs["script_how"] is None      # announced, and its arguments were read


@macos
def test_restart_closes_what_ended_and_keeps_what_runs(tmp_path, monkeypatch):
    home = gate_home(tmp_path, monkeypatch)
    with settled_child() as ended, settled_child() as survivor:
        assert run_once_in_child(home) == 0
        ended.kill()
        ended.wait(timeout=10)
        assert run_once_in_child(home) == 0
        assert len(events_of(home, ended.pid, "exec_start")) == 1
        assert [e.attrs["while_down"] for e in events_of(home, ended.pid, "exec_end")] == [True]
        assert len(events_of(home, survivor.pid, "exec_start")) == 1
        assert events_of(home, survivor.pid, "exec_end") == []


@macos
def test_a_real_tick_sees_most_processes(tmp_path, monkeypatch):
    """Every execution that is there before and after the look is in the record, the cell's own children apart."""
    from tesseract_gate.sense.organs import kernel
    home = gate_home(tmp_path, monkeypatch)

    def alive():
        return {str(key) for key in map(kernel.key, kernel.list_pids()) if key is not None}

    before = alive()
    assert observer.run(home, once=True) == 0
    rows = {key: kernel.proc(int(key.split(".")[0])) for key in before & alive()}
    through = {key for key, row in rows.items() if row is not None and row.ppid != os.getpid()}
    st = record_of(home)
    seen = st.snapshot_get("executions")
    missing = len(through - set(seen))                      # a number only: a failure must not print the process list
    assert len(through) > 50 and missing == 0
    assert int(st.meta_get("last_count")) == len(seen)


@macos
def test_every_real_organ_starts_from_its_snapshot(tmp_path, monkeypatch):
    home = gate_home(tmp_path, monkeypatch)
    agents = Path(os.environ["HOME"]) / "Library" / "LaunchAgents"
    agents.mkdir(parents=True)
    (agents / "com.example.helper.plist").write_bytes(
        b'<?xml version="1.0" encoding="UTF-8"?>\n<plist version="1.0"><dict><key>Label</key>'
        b"<string>com.example.helper</string><key>Program</key><string>/bin/ls</string></dict></plist>\n")
    real_tool = safety.run_tool
    listing = f"{'alice':<10} {'ttys003':<8} {'192.0.2.17':<22} Mon Dec 21 09:14   still logged in\n".encode()
    monkeypatch.setattr(safety, "run_tool", lambda name, args, **kw: (0, listing) if name == "last"
                        else real_tool(name, args, **kw))
    assert observer.run(home, once=True) == 0
    st = record_of(home)
    first = {kind: len(stored(st, kind)) for kind in ("startup_item", "signin", "gate_file")}
    assert first["startup_item"] >= 1 and first["signin"] == 1 and first["gate_file"] == 0
    st.close()
    home.config_file.write_text("changed while the cell was down")
    assert observer.run(home, once=True) == 0
    st = record_of(home)
    assert [len(stored(st, kind)) for kind in ("startup_item", "signin")] == [first["startup_item"], 1]
    assert "gatefile:config.toml" in {e.subject for e in stored(st, "gate_file")}


@macos
def test_the_connections_organ_asks_the_executions_organ_whose_a_process_is(tmp_path, monkeypatch):
    home = gate_home(tmp_path, monkeypatch)
    st = open_store(safety.cell_folder(home))
    listing = f"p{os.getpid()}\ncpython\nf5\ntIPv4\nPTCP\nn192.0.2.10:50000->203.0.113.9:443\nTST=ESTABLISHED\n"
    monkeypatch.setattr(safety, "run_tool", lambda name, args, **kw: (0, listing.encode()))
    organs = observer.live_organs(home, st, safety.Guard(Path.home()))
    assert list(organs) == list(INTERVALS)
    (own,) = [e for e in organs["executions"].poll(T0) if e.attrs.get("self") is True]
    (seen,) = organs["connections"].poll(T0)
    assert (seen.kind, seen.subject, seen.attrs["remote"]) == ("connection", own.subject, "203.0.113.9:443")
    assert seen.attrs["exec"] == own.attrs["exec"] and seen.attrs["exec"].startswith(f"{os.getpid()}.")
