"""Helpers for the sense tests: a small compiled program, a bounded wait, records that the real observer makes from
made-up events (documentation addresses, made-up names), and the lines of a page."""

import json
import subprocess
import time
from pathlib import Path
from types import SimpleNamespace

from tesseract_gate.sense import rules, store
from tesseract_gate.sense.evidence import Verdict
from tesseract_gate.sense.model import FACTS, Event
from tesseract_gate.sense.observer import Clock, Observer
from tesseract_gate.sense.store import Store

SLEEPER = "int main(){sleep(30);return 0;}"


def compile_c(tmp_path, name, source=SLEEPER) -> Path:
    """Build `source` with `cc` into `tmp_path/name`. `unistd.h` is included, so the default sleeper compiles."""
    src = Path(tmp_path) / f"{name}.c"
    exe = Path(tmp_path) / name
    src.write_text(source)
    subprocess.run(["/usr/bin/cc", "-include", "unistd.h", "-o", str(exe), str(src)], check=True, timeout=60)
    return exe


def wait_for(predicate, timeout=5.0):
    """Poll `predicate` until it is true; fail the test when `timeout` seconds pass first."""
    deadline = time.monotonic() + timeout
    while True:
        if predicate():
            return True
        if time.monotonic() > deadline:
            raise AssertionError(f"condition not met within {timeout} s")
        time.sleep(0.02)


def events_held(monkeypatch) -> SimpleNamespace:
    """Counts the events that the store makes from now on: how many there have `ever` been, how many live `now`, and the
    `most` that lived at one time."""
    held = SimpleNamespace(ever=0, now=0, most=0)

    class Counted(Event):
        def __post_init__(self):
            super().__post_init__()
            held.ever, held.now = held.ever + 1, held.now + 1
            held.most = max(held.most, held.now)

        def __del__(self):
            held.now -= 1

    monkeypatch.setattr(store, "Event", Counted)
    return held


# --- records: times and rules ----------------------------------------------------------------------------------------

DAY = 86_400
D0 = 1_800_000_000 - (1_800_000_000 % DAY)               # a UTC midnight: 2027-01-15


def rules_text(alert_at=70, act_at=100, window=90_000, **weights) -> str:
    """A rule file with the tests' own weights: what the shipped file weighs may change without a word about the
    reports. A fact that is not named here weighs nothing."""
    full = {**dict.fromkeys(FACTS, 0), "new_identity": 10, "new_code": 20, "user_writable_start": 30,
            "new_destination": 30, "startup_new": 40, "startup_changed": 40, "started_by_startup": 30,
            "new_signin_source": 70, "gate_file_changed": 70, **weights}
    return json.dumps({"v": 1, "alert_at": alert_at, "act_at": act_at, "window": window, "weights": full})


RULES = rules.parse(rules_text().encode())


def day_text(ts: int) -> str:
    return time.strftime("%Y-%m-%d", time.gmtime(ts))


# --- records: made-up events, with the attributes the organs give ----------------------------------------------------

TOOL = "program:code:" + "aa" * 20


def code(n: int) -> str:
    return f"program:code:{n:040x}"


def _execution(ts, subject) -> str:
    return f"{1000 + sum(subject.encode()) % 30000}.{ts}000000.1"


def exec_start(ts, subject, *, cls="unsigned", location="downloads", path="/Users/someone/Downloads/tool", **extra):
    attrs = {"exec": _execution(ts, subject), "cls": cls, "cdhash": None, "claimed_identifier": None,
             "location": location, "path": path, "ppid": 77, "parent": None, "own": True, "launchd_child": False,
             "responsible": None, "self": False, "script": None, "script_how": None, "script_path": None,
             "script_location": None, "script_checked": False}
    attrs.update(extra)
    return Event(ts, "exec_start", subject, attrs)


def connection(ts, subject=TOOL, remote="203.0.113.7:443", direction="out", **extra):
    return Event(ts, "connection", subject, {"exec": _execution(ts, subject), "remote": remote,
                                             "proto": "TCP" if remote else None, "direction": direction, **extra})


def startup_item(ts, path="/Users/someone/Library/LaunchAgents/com.example.helper.plist", change="new", *,
                 readable=True, why=None, scope="user-agent", label="com.example.helper",
                 program="/Users/someone/Downloads/tool", location="downloads", script=None, inline=False,
                 followed=True):
    unfollowed = (why or "").startswith("unfollowed:")
    texts = readable or unfollowed                         # an item that was read keeps what it says
    return Event(ts, "startup_item", f"startup:{path}", {
        "change": change, "scope": scope, "readable": readable, "why": why, "label": label if texts else None,
        "program": program if texts else None, "program_location": location if texts else "unknown",
        "script": script if texts else None, "inline": inline, "followed": followed and not unfollowed})


def last_when(ts: int) -> str:
    """A time as the sign-in tool prints it: in UTC, without a year."""
    return time.strftime("%a %b ", time.gmtime(ts)) + f"{time.gmtime(ts).tm_mday:2d}" + \
        time.strftime(" %H:%M", time.gmtime(ts))


def signin(ts, user="alice", source="(local)", tty="console", when=None):
    return Event(ts, "signin", f"signin:{user}@{source}", {"tty": tty, "when": when or last_when(ts)})


def gate_file(ts, name="trust/root.json", change="changed"):
    return Event(ts, "gate_file", f"gatefile:{name}", {"change": change})


def pace(ts, stretch):
    return Event(ts, "pace", "observer", {"stretch": stretch})


def failure(ts, organ="connections", why="lsof gave no answer", **extra):
    return Event(ts, "organ_failure", f"organ:{organ}", {"why": why, **extra})


# --- records: the real observer over a script ------------------------------------------------------------------------

class World:
    """One record, driven tick by tick by the real `Observer`; its one organ hands over the events a tick is given.

    Time passes as the wall clock says, and at least ten seconds from tick to tick. `set_by` says how much of a tick's
    step is somebody setting the clock."""

    def __init__(self, folder, wall: int, rule_set=RULES) -> None:
        self.folder, self.rules = Path(folder), rule_set
        self.wall, self.passed, self.queue = wall, 1000.0, []
        self._begin()

    def _begin(self) -> None:
        self.store = Store.open(self.folder)
        self.observer = Observer(self.folder, self.store, {"executions": self}, self.rules,
                                 Clock(lambda: self.wall, lambda: self.passed, lambda: self.passed))

    def poll(self, now):
        events, self.queue = self.queue, []
        return events

    def snapshot(self):
        return {}

    def tick(self, wall: int, events=(), *, set_by: int = 0) -> None:
        self.passed += max(10, wall - self.wall - set_by)
        self.wall, self.queue = wall, list(events)
        self.observer.tick()

    def idle(self, start: int, end: int, step: int = 100) -> None:
        """Ticks without events, close enough together to be no gap. The last one is at `end`."""
        for wall in (*range(start, end, step), end):
            self.tick(wall)

    def restart(self) -> None:
        self.close()
        self._begin()

    def close(self) -> None:
        self.observer.save()
        self.store.close()


def build(folder, ticks, rule_set=RULES, *, keep_open=False):
    """One observer tick per (wall time, events) in the given order; the store is closed unless asked."""
    world = World(folder, ticks[0][0], rule_set)
    for wall, events in ticks:
        world.tick(wall, events)
    if keep_open:
        return world.store
    world.close()
    return None


def stored_verdicts(st, since=None):
    """The verdicts the observer stored, in the order it did."""
    rows = sorted(st.verdicts(-2 ** 62, 2 ** 62), key=lambda row: row["id"])
    return [Verdict(r["ts"], r["subject"], r["score"], r["verdict"], tuple(json.loads(r["facts"])))
            for r in rows if since is None or r["ts"] >= since]


# --- pages -----------------------------------------------------------------------------------------------------------

def unfolded(text):
    """The lines of a page before the fold: a row that goes on stands four columns further in than its line, and one
    that goes on inside a text from outside five. (Where it was folded between two columns, one space is left of two.)
    """
    lines, indent = [], 0
    for row in text.splitlines():
        here = len(row) - len(row.lstrip(" "))
        if lines and row.strip() and here in (indent + 4, indent + 5):
            lines[-1] += f"{' ' if here == indent + 4 else ''}{row.strip()}"
        else:
            lines.append(row)
            indent = here
    return lines
