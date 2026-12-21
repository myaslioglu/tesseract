"""The observer: scheduling, recording, gaps, the clock, cost, pruning and a safe start. Everything under tmp_path.

Body tests drive `Observer` with scripted organs and a scripted clock. Tests of `run` need macOS (it returns 2
elsewhere); they set HOME to a stand-in first, and only those that say so build the real organs.
"""

from __future__ import annotations

import json
import os
import signal
import sqlite3
import subprocess
import sys
import time
import types
from pathlib import Path

import pytest
import sense_touch
from sense_helpers import wait_for

from tesseract_gate.home import Home
from tesseract_gate.sense import INTERVALS, RETAIN_DAYS, evidence, observer, rules, safety, store
from tesseract_gate.sense.model import Event
from tesseract_gate.sense.observer import Clock, Observer
from tesseract_gate.sense.store import Store, StoreBroken

macos = pytest.mark.skipif(sys.platform != "darwin", reason="macOS organ")
DAY = 86_400
T0 = 1_800_000_000 - (1_800_000_000 % DAY) + 3600         # one hour into a UTC day
RULES = rules.load(None)
PROGRAM = "program:code:" + "ab" * 20
AGENT_PATH = "/Users/someone/agent"


# --- the scripted world ----------------------------------------------------------------------------------------------

class FakeClock:
    def __init__(self, wall: float = T0, mono: float = 1000.0) -> None:
        self.wall, self.mono = wall, mono

    def clock(self) -> Clock:
        return Clock(lambda: self.wall, lambda: self.mono)

    def step(self, seconds: float) -> None:
        self.wall += seconds
        self.mono += seconds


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


def open_store(folder) -> Store:
    return Store.open(folder)


def make(folder, organs, fake, rule_set=RULES):
    st = open_store(folder)
    return st, Observer(folder, st, organs, rule_set, fake.clock())


def stored(st, kind=None):
    return [e for e in st.events() if kind is None or e.kind == kind]


def all_verdicts(st):
    return st.verdicts(-2 ** 62, 2 ** 62)


def entity(st, key):
    rows = st._query("SELECT first_seen, last_seen FROM entities WHERE key = ?", (key,))
    return tuple(rows[0]) if rows else None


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
    verdicts = all_verdicts(st)
    assert len(verdicts) == 1
    assert verdicts[0]["subject"] == PROGRAM and verdicts[0]["verdict"] == "would_alert"
    assert verdicts[0]["rules_id"] == RULES.id and verdicts[0]["ts"] == T0
    assert st.meta_get("last_tick") == str(T0) and st.meta_get("clock_high") == str(T0)
    assert st.meta_get("stretch") == "1"


def test_an_organ_runs_only_when_its_interval_has_passed(folder):
    fake = FakeClock()
    organs = {name: Scripted() for name in INTERVALS}
    st, obs = make(folder, organs, fake)
    for _ in range(31):                     # mono 1000 .. 1030, one tick a second
        obs.tick()
        fake.step(1)
    assert len(organs["executions"].calls) == 16          # 0, 2, ..., 30
    assert len(organs["connections"].calls) == 3          # 0, 15, 30
    assert [len(organs[n].calls) for n in ("startup", "self", "signins")] == [1, 1, 1]
    fake.step(1599 - fake.mono)                           # mono 1599: signins not yet due, self is
    obs.tick()
    assert len(organs["signins"].calls) == 1 and len(organs["self"].calls) == 2
    fake.step(1)                                          # mono 1600: 600 s after its first run
    obs.tick()
    assert len(organs["signins"].calls) == 2


def test_organs_run_in_the_stated_order(folder):
    fake = FakeClock()
    order = []

    class Noting(Scripted):
        def __init__(self, name):
            super().__init__()
            self.name = name

        def poll(self, now):
            order.append(self.name)
            return []

    organs = {name: Noting(name) for name in reversed(list(INTERVALS))}
    st, obs = make(folder, organs, fake)
    obs.tick()
    assert order == ["executions", "connections", "startup", "self", "signins"]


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
    st, obs = make(folder, organs, fake)
    obs.tick()
    assert [dict(e.attrs) for e in stored(st, "organ_failure")] == [{"why": "KeyError"}]
    assert st.snapshot_get("connections") == {"a": "b"}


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


def test_organ_failures_are_limited_by_organ_reason_and_scope(folder):
    fake = FakeClock()
    organs = {"startup": Scripted(rest=[failure("startup", "could not be listed", scope="user"),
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
    assert keys == [("organ:self", "could not be listed", None),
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
              "connections": Scripted([[connection(remote="198.51.100.1:80")]])}
    obs = Observer(folder, st, organs, RULES, fake.clock())
    obs.tick()
    assert order == [("event", "exec_start"), ("event", "connection"), ("snapshot", "executions"),
                     ("event", "connection"), ("snapshot", "connections")]
    assert st.snapshot_get("executions") == {"1.2.3": PROGRAM}
    assert st.meta_get("last_count") == "1"


def test_live_equals_replay(folder):
    fake = FakeClock()
    script = [[exec_start(), connection()], [exec_start("program:code:" + "cd" * 20)],
              [connection("program:code:" + "cd" * 20)], [startup_item("/Users/someone/Library/LaunchAgents/a.plist",
                                                                       "/tmp/a")]]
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
    live = [(r["ts"], r["subject"], r["score"], r["verdict"], tuple(json.loads(r["facts"]))) for r in all_verdicts(st)]
    assert len(live) == 2 and live[1][0] > T0 + 30         # the second rose after the restart
    assert live == [(v.ts, v.subject, v.score, v.verdict, v.facts) for v in replayed]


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
    verdicts = all_verdicts(st)
    assert [(v["subject"], v["verdict"]) for v in verdicts] == [(PROGRAM, "would_alert")]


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


def test_a_warm_up_starts_past_the_highest_time_seen(folder):
    fake = FakeClock()
    st, obs = make(folder, {"executions": Scripted([[exec_start()]])}, fake)
    obs.tick()
    st.close()
    fake.wall -= 3600                       # restart with the clock an hour behind what was stored
    st, obs = make(folder, {"connections": Scripted([[connection()]])}, fake)
    obs.tick()
    assert len(all_verdicts(st)) == 1


def test_a_startup_target_seen_before_its_item_is_joined(folder):
    fake = FakeClock()
    executions = Scripted([[exec_start(location="user_writable", path=AGENT_PATH, launchd_child=True, ppid=1)]])
    startup = Scripted([[], [startup_item("/Users/someone/Library/LaunchAgents/agent.plist", AGENT_PATH)]])
    st, obs = make(folder, {"executions": executions, "startup": startup}, fake)
    for _ in range(61):
        obs.tick()
        fake.step(1)
    assert len(startup.calls) == 2
    program = [v for v in all_verdicts(st) if v["subject"] == PROGRAM]
    assert len(program) == 1
    assert "started_by_startup" in json.loads(program[0]["facts"])


# --- time ------------------------------------------------------------------------------------------------------------

def test_a_gap_is_recorded_after_downtime(folder):
    fake = FakeClock()
    st = open_store(folder)
    st.meta_set("last_tick", str(T0 - 600))
    st.meta_set("clock_high", str(T0 - 600))
    obs = Observer(folder, st, {"executions": Scripted()}, RULES, fake.clock())
    obs.tick()
    fake.step(1)
    obs.tick()
    gaps = stored(st, "gap")
    assert len(gaps) == 1
    assert dict(gaps[0].attrs) == {"from": T0 - 600, "to": T0}


def test_a_gap_while_running_is_recorded_once(folder):
    fake = FakeClock()
    st, obs = make(folder, {"executions": Scripted()}, fake)
    obs.tick()
    fake.step(120)
    obs.tick()                              # exactly 120 s: not a gap
    fake.step(300)                          # the machine slept
    obs.tick()
    fake.step(1)
    obs.tick()
    assert [dict(e.attrs) for e in stored(st, "gap")] == [{"from": T0 + 120, "to": T0 + 420}]


def test_a_clock_moving_back_is_recorded_and_sensing_goes_on(folder):
    fake = FakeClock()
    executions = Scripted()
    st, obs = make(folder, {"executions": executions}, fake)
    obs.tick()
    fake.mono += 2
    fake.wall -= 100
    obs.tick()
    fake.step(2)
    obs.tick()
    backs = stored(st, "clock_back")
    assert [dict(e.attrs) for e in backs] == [{"from": T0, "to": T0 - 100}]
    assert executions.calls == [T0, T0 - 100, T0 - 98]
    assert st.meta_get("clock_high") == str(T0)
    assert st.meta_get("last_tick") == str(T0 - 98)


def test_a_key_first_seen_while_the_clock_is_behind_is_not_long_known(folder):
    fake = FakeClock()
    organs = {"executions": Scripted([[], [exec_start()]])}
    st, obs = make(folder, organs, fake)
    obs.tick()
    fake.mono += 2
    fake.wall -= 5000
    obs.tick()
    assert stored(st, "exec_start")[0].ts == T0 - 5000
    assert entity(st, PROGRAM) == (T0, T0)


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

        def prune(self, now):
            seen.append(now)
            return super().prune(now)

    st = Checking(open_store(folder)._conn)
    obs = Observer(folder, st, {"executions": Scripted([[exec_start(), connection()]])}, RULES, fake.clock())
    obs.tick()
    assert seen and all(type(t) is int for t in seen)
    assert {st.meta_get(k) for k in ("last_tick", "clock_high")} == {str(T0)}


def test_a_clock_that_ran_ahead_does_not_prune_at_once(folder):
    fake = FakeClock()
    st, obs = make(folder, {"executions": Scripted(rest=[exec_start()])}, fake)
    obs.tick()
    before = len(stored(st))
    fake.step(2)
    fake.wall += 400 * DAY                  # the clock jumps ahead
    obs.tick()
    assert len([e for e in stored(st) if e.ts <= T0]) == before
    st.close()
    fake.step(2)                            # restarted on the same day: still no prune
    st, obs = make(folder, {"executions": Scripted(rest=[exec_start()])}, fake)
    obs.tick()
    assert len([e for e in stored(st) if e.ts <= T0]) == before
    fake.step(2)
    fake.wall = T0 + 10                     # corrected: back to normal
    obs.tick()
    assert len([e for e in stored(st) if e.ts <= T0]) == before


def test_pruning_runs_once_a_day(folder, monkeypatch):
    fake = FakeClock()
    calls = []
    real_drop = store.drop_old_aside
    monkeypatch.setattr(store, "drop_old_aside", lambda f, now: calls.append(("drop", now)) or real_drop(f, now))
    st, obs = make(folder, {"executions": Scripted(rest=[exec_start()])}, fake)
    obs.tick()
    first = stored(st)[0].ts
    for _ in range(2 * (RETAIN_DAYS + 2)):  # half a day per step: never a jump
        fake.step(DAY // 2)
        obs.tick()
    assert all(e.ts > first for e in stored(st, "exec_start"))
    days = [now // DAY for _, now in calls]
    assert days == sorted(set(days)) and len(days) == RETAIN_DAYS + 3


# --- cost ------------------------------------------------------------------------------------------------------------

def test_over_budget_stretches_and_under_budget_relaxes(folder, monkeypatch):
    fake = FakeClock()
    cpu = {"self": 0.0}

    def getrusage(who):
        used = cpu["self"] if who == observer.resource.RUSAGE_SELF else 0.0
        return types.SimpleNamespace(ru_utime=used, ru_stime=0.0)

    monkeypatch.setattr(observer.resource, "getrusage", getrusage)
    executions = Scripted()
    st, obs = make(folder, {"executions": executions}, fake)
    obs.tick()

    def run_for(seconds, share, step=10):
        for _ in range(seconds // step):
            fake.step(step)
            cpu["self"] += step * share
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


# --- run: the start ------------------------------------------------------------------------------------------------

def stand_in(tmp_path, monkeypatch) -> Path:
    home = tmp_path / "home"
    home.mkdir(mode=0o700)
    monkeypatch.setenv("HOME", str(home))
    return home


def gate_home(tmp_path, monkeypatch) -> Home:
    return Home(stand_in(tmp_path, monkeypatch) / ".tesseract-gate")


def scripted_live(monkeypatch, organs=None):
    built = []

    def live(home, st, guard):
        made = organs if organs is not None else {"executions": Scripted(rest=[exec_start()])}
        built.append(made)
        return made

    monkeypatch.setattr(observer, "live_organs", live)
    return built


def test_off_macos_run_says_so_and_returns_2(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(observer.sys, "platform", "linux")
    home = gate_home(tmp_path, monkeypatch)
    assert observer.run(home, once=True) == 2
    assert "gate sense watches macOS only for now" in capsys.readouterr().err
    assert not home.root.exists()


@macos
def test_a_gate_home_in_a_guarded_folder_is_refused_untouched(tmp_path, monkeypatch, capsys):
    root = stand_in(tmp_path, monkeypatch)
    documents = root / "Documents"
    documents.mkdir()
    (documents / "notes.txt").write_text("x")
    home = Home(documents / ".tesseract-gate")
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
def test_a_malformed_store_is_moved_aside_and_reported(tmp_path, monkeypatch):
    home = gate_home(tmp_path, monkeypatch)
    folder = safety.cell_folder(home)
    (folder / "sense.db").write_bytes(b"this is not a database " * 200)
    scripted_live(monkeypatch)
    assert observer.run(home, once=True) == 0
    assert len(list(folder.glob("sense.db.broken-*"))) == 1
    st = Store.open(folder)
    assert st.meta_get("reset_at") is not None
    assert int(st.meta_get("reset_at")) >= int(time.time()) - 60
    assert stored(st, "exec_start")


@macos
def test_a_healthy_start_sets_no_reset(tmp_path, monkeypatch):
    home = gate_home(tmp_path, monkeypatch)
    scripted_live(monkeypatch)
    assert observer.run(home, once=True) == 0
    assert observer.run(home, once=True) == 0
    st = Store.open(home.root / "sense")
    assert st.meta_get("reset_at") is None
    assert not list((home.root / "sense").glob("sense.db.broken-*"))


@macos
def test_recovery_stops_after_three_rounds(tmp_path, monkeypatch):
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
    assert len(moved) == 3
    assert all(type(now) is int for now in moved)


@macos
def test_nothing_moved_means_the_next_round_simply_opens(tmp_path, monkeypatch):
    home = gate_home(tmp_path, monkeypatch)
    scripted_live(monkeypatch)
    real_open = store.Store.open.__func__
    tries = []

    def flaky(cls, folder, **kw):
        tries.append(1)
        if len(tries) == 1:
            raise StoreBroken("someone else recovered it")
        return real_open(cls, folder, **kw)

    monkeypatch.setattr(store.Store, "open", classmethod(flaky))
    monkeypatch.setattr(store, "move_aside", lambda folder, now: None)
    assert observer.run(home, once=True) == 0
    assert len(tries) == 2
    st = real_open(store.Store, home.root / "sense")
    assert st.meta_get("reset_at") is None


BUSY = r"""
import sqlite3, sys, time
conn = sqlite3.connect(sys.argv[1], isolation_level=None, timeout=0)
conn.execute("BEGIN IMMEDIATE")
conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES ('held', '1')")
print("held", flush=True)
time.sleep(1.0)
conn.execute("COMMIT")
conn.close()
"""


@macos
def test_a_busy_store_is_not_moved_aside(tmp_path, monkeypatch):
    home = gate_home(tmp_path, monkeypatch)
    folder = safety.cell_folder(home)
    Store.open(folder).close()
    scripted_live(monkeypatch)
    child = subprocess.Popen([sys.executable, "-c", BUSY, str(folder / "sense.db")], stdout=subprocess.PIPE, text=True)
    try:
        assert child.stdout.readline().strip() == "held"
        started = time.monotonic()
        assert observer.run(home, once=True) == 0
        assert time.monotonic() - started >= 0.5            # it waited for the holder
    finally:
        child.wait(timeout=10)
    assert not list(folder.glob("sense.db.broken-*"))


@macos
def test_an_open_that_fails_otherwise_returns_23_and_moves_nothing(tmp_path, monkeypatch):
    home = gate_home(tmp_path, monkeypatch)
    scripted_live(monkeypatch)
    moved = []
    monkeypatch.setattr(store, "move_aside", lambda folder, now: moved.append(now))
    for error in (sqlite3.OperationalError("database is locked"), OSError(28, "No space left on device")):
        def failing(cls, folder, error=error, **kw):
            raise error
        monkeypatch.setattr(store.Store, "open", classmethod(failing))
        assert observer.run(home, once=True) == 23
    assert moved == []


@macos
def test_a_warm_up_that_fails_returns_23(tmp_path, monkeypatch):
    home = gate_home(tmp_path, monkeypatch)
    scripted_live(monkeypatch)

    def failing(self, at, window):
        raise sqlite3.OperationalError("disk I/O error")

    monkeypatch.setattr(store.Store, "warmup", failing)
    assert observer.run(home, once=True) == 23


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
    st = Store.open(folder)
    assert st.meta_get("rules_error")
    assert stored(st, "exec_start")                         # the tick ran
    st.close()
    shipped = json.loads(rules._packaged())
    shipped["alert_at"] = 60
    (folder / "rules.json").write_text(json.dumps(shipped))
    assert observer.run(home, once=True) == 0
    assert used[-1].alert_at == 60
    st = Store.open(folder)
    assert not st.meta_get("rules_error")


# --- run: the loop -------------------------------------------------------------------------------------------------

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
    st = Store.open(home.root / "sense")
    assert st.snapshot_get("executions") == {"k": "3"}     # saved once more when the loop ended


@macos
def test_ten_failing_ticks_end_the_loop_with_23(tmp_path, monkeypatch):
    home = gate_home(tmp_path, monkeypatch)
    monkeypatch.setattr(observer, "SLEEP", 0.0)
    scripted_live(monkeypatch)
    ticks = []

    def failing(self):
        ticks.append(1)
        if len(ticks) in (3, 7):
            return                          # a tick that completes starts the count again
        raise RuntimeError("tick failed")

    monkeypatch.setattr(Observer, "tick", failing)
    assert observer.run(home, stop=lambda: len(ticks) > 100) == 23
    assert len(ticks) == 17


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


SIGTERM_CHILD = r"""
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


@macos
def test_sigterm_ends_the_loop_with_0(tmp_path, monkeypatch):
    home = gate_home(tmp_path, monkeypatch)
    child = subprocess.Popen([sys.executable, "-c", SIGTERM_CHILD, str(home.root)], stdout=subprocess.PIPE,
                             text=True, env={**os.environ, "HOME": os.environ["HOME"]})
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
        child.send_signal(signal.SIGTERM)
        assert child.wait(timeout=10) == 0
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=10)


# --- run: the real organs ------------------------------------------------------------------------------------------

RUN_ONCE = ("import sys; from pathlib import Path; from tesseract_gate.home import Home; "
            "from tesseract_gate.sense import observer; sys.exit(observer.run(Home(Path(sys.argv[1])), once=True))")


def run_once_in_child(home: Home) -> int:
    """The cell does not announce its own children, so with real organs it runs in a child of its own: the test's
    processes are then its siblings, as other programs are to a real cell."""
    return subprocess.run([sys.executable, "-c", RUN_ONCE, str(home.root)], timeout=120).returncode


def _children_cleanup(children):
    for child in children:
        if child.poll() is None:
            child.kill()
        child.wait(timeout=10)


@macos
def test_arguments_never_reach_the_store(tmp_path, monkeypatch):
    from tesseract_gate.sense.organs import kernel
    home = gate_home(tmp_path, monkeypatch)
    # `/bin/sleep 30 --token=…` exits at once on this macOS, so the child is a Python that keeps its arguments
    child = subprocess.Popen(["/usr/bin/python3", "-c", "import time; time.sleep(30)", "--token=SECRETMARKER-7f3a"])
    try:
        def holds_marker():
            read = kernel.args_cwd(child.pid)
            return read is not None and any("SECRETMARKER-7f3a" in a for a in read[0])

        wait_for(holds_marker, timeout=10)                  # the kernel really holds the marker
        assert run_once_in_child(home) == 0
        files = [p for p in (home.root / "sense").iterdir() if p.is_file()]
        blob = b"".join(p.read_bytes() for p in files)      # every file: the log (-wal) holds the newest events
        assert len(blob) > 0
        leaked = b"SECRETMARKER-7f3a" in blob                # a failure must not print the record's bytes
        assert not leaked
        st = Store.open(home.root / "sense")
        assert any(e.attrs.get("exec", "").startswith(f"{child.pid}.") for e in stored(st, "exec_start"))
    finally:
        _children_cleanup([child])


@macos
def test_restart_closes_what_ended_and_keeps_what_runs(tmp_path, monkeypatch):
    home = gate_home(tmp_path, monkeypatch)
    children = [subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"]) for _ in range(2)]
    try:
        assert run_once_in_child(home) == 0
        ended, survivor = children
        ended.kill()
        ended.wait(timeout=10)
        assert run_once_in_child(home) == 0
        st = Store.open(home.root / "sense")

        def of(pid, kind):
            return [e for e in stored(st, kind) if e.attrs.get("exec", "").startswith(f"{pid}.")]

        assert len(of(ended.pid, "exec_start")) == 1
        ends = of(ended.pid, "exec_end")
        assert len(ends) == 1 and ends[0].attrs["while_down"] is True
        assert len(of(survivor.pid, "exec_start")) == 1
        assert len(of(survivor.pid, "exec_end")) == 0
    finally:
        _children_cleanup(children)


@macos
def test_a_real_tick_sees_most_processes(tmp_path, monkeypatch):
    from tesseract_gate.sense.organs import kernel
    home = gate_home(tmp_path, monkeypatch)
    assert observer.run(home, once=True) == 0
    st = Store.open(home.root / "sense")
    count = int(st.meta_get("last_count"))
    assert abs(count - len(kernel.list_pids())) <= 25
