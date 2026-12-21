"""Replay, day summaries, the bar, and the text of `gate sense status` and `report`. Everything under tmp_path.

Records are built by a real `Observer` fed made-up events through a scripted organ and a scripted clock, so the
stored verdicts are the live engine's own. Nothing here needs macOS.
"""

from __future__ import annotations

import json
import sqlite3

import pytest

from tesseract_gate.cli import main
from tesseract_gate.sense import BASELINE_DAYS, evaluate, evidence, reports, rules
from tesseract_gate.sense.evidence import Verdict
from tesseract_gate.sense.model import Event
from tesseract_gate.sense.observer import Clock, Observer
from tesseract_gate.sense.store import Store

DAY = 86_400
D0 = 1_800_000_000 - (1_800_000_000 % DAY)               # a UTC midnight
RULES = rules.load(None)
TOOL = "program:code:" + "aa" * 20
BUILT = "program:code:" + "bb" * 20
EDITOR = "program:team:ABCDE12345:com.example.editor"
NEWTHING = "program:platform:com.example.newthing"
PYTHON = "program:platform:com.example.python3"
SHELL = "program:platform:com.example.bash"
JOB = "script:sha256:" + "cc" * 32
CLAIM = "script:claim:" + "d" * 32
HELPER = "startup:/Users/someone/Library/LaunchAgents/com.example.helper.plist"
BROKEN_ITEM = "startup:/Library/LaunchAgents/com.example.broken.plist"


def day_text(ts: int) -> str:
    import time
    return time.strftime("%Y-%m-%d", time.gmtime(ts))


# --- made-up events --------------------------------------------------------------------------------------------------

def exec_start(ts, subject, *, cls="unsigned", location="downloads", path="/Users/someone/Downloads/tool", **extra):
    attrs = {"exec": f"{abs(hash((subject, ts))) % 30000}.1.1", "cls": cls, "location": location, "path": path,
             "ppid": 77, "parent": None, "own": True, "launchd_child": False, "responsible": None, "self": False,
             "script": None, "script_how": None, "script_path": None, "script_location": None,
             "script_checked": False}
    attrs.update(extra)
    return Event(ts, "exec_start", subject, attrs)


def connection(ts, subject=TOOL, remote="203.0.113.7:443", direction="out", **extra):
    return Event(ts, "connection", subject, {"remote": remote, "proto": "TCP", "direction": direction, **extra})


def startup_item(ts, subject=HELPER, change="new", *, readable=True, why=None, label="com.example.helper",
                 program="/Users/someone/Downloads/tool", location="downloads"):
    return Event(ts, "startup_item", subject, {
        "change": change, "scope": "user", "readable": readable, "why": why, "label": label,
        "program": program if readable else None, "program_location": location if readable else None,
        "script": None, "inline": False})


def signin(ts, user="alice", source="(local)", tty="console"):
    return Event(ts, "signin", f"signin:{user}@{source}", {"tty": tty, "when": "made-up"})


def gate_file(ts, name="trust/root.json", change="changed"):
    return Event(ts, "gate_file", f"gatefile:{name}", {"change": change})


# --- building a record with the real observer ------------------------------------------------------------------------

class Feed:
    """An organ that hands over the events queued for the tick's wall time."""

    def __init__(self) -> None:
        self.queue: dict[int, list[Event]] = {}

    def poll(self, now):
        return self.queue.pop(now, [])

    def snapshot(self):
        return {}


class FakeClock:
    def __init__(self, wall: int) -> None:
        self.wall, self.mono = wall, 1000.0

    def clock(self) -> Clock:
        return Clock(lambda: self.wall, lambda: self.mono)


def build(folder, ticks, rule_set=RULES, *, keep_open=False):
    """One observer tick per (wall time, events) in the given order; the store is closed unless asked."""
    st = Store.open(folder)
    fake = FakeClock(ticks[0][0])
    feed = Feed()
    obs = Observer(folder, st, {"executions": feed}, rule_set, fake.clock())
    for wall, events in ticks:
        fake.wall = wall
        fake.mono += 10
        feed.queue[wall] = list(events)
        obs.tick()
    if keep_open:
        return st
    st.close()
    return None


def stored_verdicts(st, since=None):
    rows = sorted(st.verdicts(-2 ** 62, 2 ** 62), key=lambda row: row["id"])
    return [Verdict(r["ts"], r["subject"], r["score"], r["verdict"], tuple(json.loads(r["facts"])))
            for r in rows if since is None or r["ts"] >= since]


@pytest.fixture
def folder(tmp_path):
    (tmp_path / "home").mkdir()
    return tmp_path / "home" / "sense"


def five_days():
    """Day 0 to day 5, with a clock that steps back on day 4."""
    return [
        (D0 + 3600, [signin(D0 + 3600, "alice"), exec_start(D0 + 3600, TOOL),
                     connection(D0 + 3600, TOOL, "203.0.113.7:443")]),
        (D0 + DAY + 3600, [exec_start(D0 + DAY + 3600, EDITOR, cls="team", location="applications",
                                      path="/Applications/Editor.app/Contents/MacOS/Editor")]),
        (D0 + 4 * DAY + 7200, [signin(D0 + 4 * DAY + 7200, "bob", "198.51.100.4", "ttys001"),
                               exec_start(D0 + 4 * DAY + 7200, TOOL)]),
        (D0 + 4 * DAY + 3600, [signin(D0 + 4 * DAY + 3600, "carol", "198.51.100.5", "ttys002"),   # the clock stepped back
                               connection(D0 + 4 * DAY + 3600, TOOL, "203.0.113.9:443")]),
        (D0 + 5 * DAY + 3600, [gate_file(D0 + 5 * DAY + 3600), exec_start(D0 + 5 * DAY + 3600, BUILT,
                                                                           cls="local", location="temporary",
                                                                           path="/private/tmp/build/a.out")]),
    ]


# --- replay ----------------------------------------------------------------------------------------------------------

def test_replay_with_the_default_rules_equals_the_stored_verdicts(folder):
    st = build(folder, five_days(), keep_open=True)
    live = stored_verdicts(st)
    assert len(live) >= 4
    assert [v.ts for v in live] != sorted(v.ts for v in live)          # the record holds a step back
    assert evaluate.replay(st, RULES) == live
    st.close()


def test_replay_is_deterministic(folder):
    build(folder, five_days())
    st = Store.open_readonly(folder)
    first = evaluate.replay(st, RULES)
    assert first and evaluate.replay(st, RULES) == first
    st.close()


def test_replay_from_a_date_treats_earlier_entities_as_known(folder):
    st = build(folder, five_days(), keep_open=True)
    at = D0 + 4 * DAY
    replayed = evaluate.replay(st, RULES, since=at)
    assert replayed == stored_verdicts(st, since=at)
    assert all(v.ts >= at for v in replayed)
    assert TOOL not in {v.subject for v in replayed if "new_code" in v.facts}
    # An engine that starts empty at the same date sees the tool as new code: the warm-up is what knows it.
    cold = evidence.Engine(RULES)
    naive = [v for e in st.events(since=at) for v in cold.apply(e).verdicts]
    assert TOOL in {v.subject for v in naive if "new_code" in v.facts}
    # A date whose warm-up window holds verdicts (day 4's sign-ins): they are not returned again.
    at = D0 + 5 * DAY
    assert [v for v in stored_verdicts(st) if at - RULES.window <= v.ts < at]
    assert evaluate.replay(st, RULES, since=at) == stored_verdicts(st, since=at)
    st.close()


def test_a_stricter_rule_file_changes_the_counts(folder, tmp_path):
    build(folder, five_days())
    strict_file = tmp_path / "strict.json"
    weights = dict(RULES.weights)
    strict_file.write_text(json.dumps({"v": 1, "alert_at": 20, "act_at": 60, "weights": weights}))
    strict = rules.load_path(strict_file)
    st = Store.open_readonly(folder)
    first = st.first_ts()
    loose = evaluate.summary(evaluate.replay(st, RULES), first)
    tight = evaluate.summary(evaluate.replay(st, strict), first)
    st.close()
    total = lambda days, part: sum(sum(getattr(d, part).values()) for d in days)
    assert total(tight, "alerts") > total(loose, "alerts")
    assert total(tight, "acts") > total(loose, "acts")


# --- summary and the bar ---------------------------------------------------------------------------------------------

def v(ts, subject, verdict="would_alert"):
    return Verdict(ts, subject, 70, verdict, ("new_code",))


def test_summary_marks_the_first_three_days_as_baseline():
    first = D0 + 23 * 3600                               # late on day 0: day 0 is still the first baseline day
    verdicts = [v(D0 + DAY * n + 60, f"signin:u{n}@198.51.100.{n}") for n in range(5)]
    verdicts += [v(D0 + 3 * DAY + 120, TOOL), v(D0 + 3 * DAY + 180, TOOL),          # twice on one day: one subject
                 v(D0 + 3 * DAY + 240, TOOL, "would_act"), v(D0 + 3 * DAY + 300, JOB)]
    days = evaluate.summary(verdicts, first)
    assert [d.day for d in days] == [day_text(D0 + n * DAY) for n in range(5)]
    assert [d.baseline for d in days] == [True] * BASELINE_DAYS + [False, False]
    day3 = days[3]
    assert dict(day3.alerts) == {"signin": 1, "program": 1, "script": 1}
    assert dict(day3.acts) == {"program": 1}
    assert dict(days[0].alerts) == {"signin": 1} and dict(days[0].acts) == {}


def day(n, alerts=0, acts=0, baseline=False):
    return evaluate.DaySummary(day_text(D0 + n * DAY), baseline, {"program": alerts} if alerts else {},
                               {"program": acts} if acts else {})


def test_meets_bar():
    ok, why = evaluate.meets_bar([day(0, 9, 3, True), day(1, 9, 0, True), day(2, 0, 2, True), day(3, 3), day(4, 3, 1)])
    assert ok, why
    ok, why = evaluate.meets_bar([day(3, 3), day(4, 4), day(5, 1)])
    assert not ok and day_text(D0 + 4 * DAY) in why and day_text(D0 + 5 * DAY) not in why
    ok, why = evaluate.meets_bar([day(3, 1, 1), day(9, 1, 1)])                       # six days apart: one week
    assert not ok and day_text(D0 + 3 * DAY) in why
    ok, why = evaluate.meets_bar([day(3, 1, 1), day(10, 1, 1)])                      # seven days apart: two weeks
    assert ok, why
    ok, why = evaluate.meets_bar([day(3, 1, 2)])
    assert not ok and day_text(D0 + 3 * DAY) in why
    assert evaluate.meets_bar([])[0]


# --- status ----------------------------------------------------------------------------------------------------------

def test_status_without_a_store_says_so(tmp_path):
    folder = tmp_path / "home" / "sense"
    text = reports.status(folder, D0)
    assert "no record" in text
    assert not (tmp_path / "home").exists()
    folder.mkdir(parents=True)
    assert "no record" in reports.status(folder, D0)
    assert list(folder.iterdir()) == []


def test_status_shows_tick_count_gaps_reset_and_stretch(folder, monkeypatch):
    monkeypatch.setattr(reports, "_system_count", lambda: 412)
    st = build(folder, five_days(), keep_open=True)
    now = D0 + 5 * DAY + 3610
    st.meta_set("last_tick", str(now - 4))
    st.meta_set("last_count", "380")
    st.meta_set("stretch", "2")
    st.meta_set("reset_at", str(D0 + 3600))
    st.meta_set("rules_error", "rules are not valid JSON")
    st.meta_set("prune_hold", str(now // DAY))
    st.snapshot_set("startup", {"/Library/LaunchAgents/com.example.broken.plist": "unreadable:guarded",
                                "/Users/someone/Library/LaunchAgents/ok.plist": "ab" * 32 + ":" + "0" * 16})
    st.snapshot_set("self", {"trust/root.json": "unreadable:io", "config.toml": "cd" * 32})
    st.close()
    text = reports.status(folder, now)
    lines = text.splitlines()
    assert "running" in lines[0] and "not running" not in lines[0] and "4 s ago" in lines[0]
    assert "380" in text and "412" in text
    assert "gaps: 3" in text                                         # three jumps of a day or more between ticks
    assert "stepped back: 1" in text
    assert day_text(D0) in text and "reset" in text
    assert "x2" in text
    assert "rules are not valid JSON" in text
    assert "pruning is held today" in text
    assert "com.example.broken.plist" in text and "guarded" in text
    assert "trust/root.json" in text and "ok.plist" not in text
    assert "baseline" in text
    assert "rows that could not be read" not in text
    later = reports.status(folder, now + 3600)
    assert "not running" in later.splitlines()[0]
    st = Store.open(folder)
    st.meta_set("rules_error", "")
    st.close()
    cleared = reports.status(folder, now)
    assert "rules are not valid JSON" not in cleared and "packaged rules" not in cleared


def test_status_shows_rows_that_cannot_be_read(folder, monkeypatch):
    monkeypatch.setattr(reports, "_system_count", lambda: None)
    build(folder, five_days())
    conn = sqlite3.connect(folder / "sense.db")
    conn.execute("UPDATE events SET attrs = 'not json' WHERE id = 1")
    conn.commit()
    conn.close()
    text = reports.status(folder, D0 + 6 * DAY)
    assert "rows that could not be read: 1" in text


# --- the day's report ------------------------------------------------------------------------------------------------

def rich_day(base=D0 + 4 * DAY):
    t1, t2, t3 = base + 3600, base + 7200, base + 10800
    return [
        (D0 + 3600, [exec_start(D0 + 3600, SHELL, cls="platform", location="system", path="/bin/bash")]),
        (t1, [exec_start(t1, NEWTHING, cls="platform", location="system", path="/usr/libexec/newthing"),
              exec_start(t1, EDITOR, cls="team", location="applications",
                         path="/Applications/Editor.app/Contents/MacOS/Editor"),
              exec_start(t1, TOOL),
              exec_start(t1, BUILT, cls="local", location="temporary", path="/private/tmp/build/a.out"),
              exec_start(t1, PYTHON, cls="platform", location="system", path="/usr/bin/python3", script=JOB,
                         script_how="identifier", script_path="/Users/someone/work/job.py",
                         script_location="user_writable", script_checked=True),
              exec_start(t1, SHELL, cls="platform", location="system", path="/bin/bash", script=CLAIM,
                         script_how="identifier", script_location="unknown")]),
        (t2, [connection(t2, TOOL, "203.0.113.7:443"),
              connection(t2, TOOL, None, more=12),
              connection(t2, TOOL, "192.0.2.1:22", direction="in"),
              startup_item(t2),
              startup_item(t2, BROKEN_ITEM, readable=False, why="guarded", label=None),
              signin(t2, "alice", "(local)"),
              signin(t2, "bob", "198.51.100.4", "ttys001"),
              gate_file(t2)]),
        (t3, [startup_item(t3, change="changed", program="/Users/someone/Downloads/tool2")]),
        (base + DAY + 60, [signin(base + DAY + 60, "dave", "198.51.100.77")]),
    ]


def section(text, heading):
    """The lines from a heading to the next blank line."""
    lines = text.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith(heading))
    out = []
    for line in lines[start:]:
        if not line.strip():
            break
        out.append(line)
    return "\n".join(out)


def test_report_lists_each_section(folder):
    build(folder, rich_day())
    text = reports.report(folder, day_text(D0 + 4 * DAY))
    assert "dave" not in text                                       # the next day is not this day
    ids = section(text, "new platform and team identities")
    assert "com.example.newthing" in ids and "com.example.editor" in ids and "ABCDE12345" in ids
    assert "com.example.bash" not in ids                           # seen on day 0: not new
    code = section(text, "new local and unsigned code")
    assert "downloads" in code and "/Users/someone/Downloads/tool" in code
    assert "temporary" in code and "/private/tmp/build/a.out" in code
    assert code.index("downloads") < code.index("/Users/someone/Downloads/tool")
    scripts = section(text, "new scripts")
    assert "/Users/someone/work/job.py" in scripts
    assert "could not be checked" in scripts
    dests = section(text, "new destinations")
    assert "203.0.113.7:443" in dests and "192.0.2.1" not in dests
    assert "12 more connections left out" in dests
    startup = section(text, "startup items")
    assert "com.example.helper.plist" in startup and "new" in startup and "changed" in startup
    assert "/Users/someone/Downloads/tool2" in startup
    assert "com.example.broken.plist" in startup and "cannot be read: guarded" in startup
    signins = section(text, "sign-ins")
    assert "local sign-in" in signins and "alice" in signins
    assert "bob" in signins and "198.51.100.4" in signins
    gate = section(text, "gate files")
    assert "trust/root.json" in gate and "changed" in gate
    verdicts = section(text, "verdicts")
    assert "would alert" in verdicts and "would act" in verdicts
    assert "signin" in verdicts or "sign-in" in verdicts
    assert "new_signin_source" in verdicts


def test_report_shows_the_baseline_and_the_gaps_at_the_top(folder):
    build(folder, rich_day())
    top = reports.report(folder, day_text(D0 + 4 * DAY)).split("new platform and team identities")[0]
    assert "gap" in top and "baseline" not in top
    first = reports.report(folder, day_text(D0))
    assert "baseline day 1 of 3" in first.split("new platform and team identities")[0]


def test_report_without_a_store_and_with_a_bad_day(tmp_path):
    assert "no record" in reports.report(tmp_path / "sense", "2026-12-20")
    with pytest.raises(ValueError):
        reports.report(tmp_path / "sense", "20-12-2026")


def test_names_are_escaped(folder, monkeypatch):
    monkeypatch.setattr(reports, "_system_count", lambda: None)
    base = D0 + 4 * DAY
    bad_path = "/Users/someone/Downloads/\x1b[31mred\nline"
    ticks = [(base + 3600, [exec_start(base + 3600, TOOL, path=bad_path),
                            connection(base + 3600, TOOL, "203.0.113.7:443\x1b[2J"),
                            startup_item(base + 3600, "startup:/Users/someone/Library/LaunchAgents/‮evil.plist",
                                         label="lab\x07el", program=bad_path),
                            signin(base + 3600, "eve\x1b]0;x\x07", "198.51.100.9\n")])]
    st = build(folder, ticks, keep_open=True)
    st.snapshot_set("startup", {"/Library/LaunchAgents/\x1b[31mx.plist": "unreadable:guarded"})
    st.close()
    for text in (reports.report(folder, day_text(base)), reports.status(folder, base + 3700)):
        assert "\x1b" not in text and "‮" not in text and "\x07" not in text
        assert "\\x1b[31m" in text
    text = reports.report(folder, day_text(base))
    assert "red\\x0aline" in text and "\\u202eevil.plist" in text and "198.51.100.9\\x0a" in text
    assert not any(line.startswith("line") for line in text.splitlines())


# --- read only -------------------------------------------------------------------------------------------------------

def test_reports_do_not_write(folder, monkeypatch):
    monkeypatch.setattr(reports, "_system_count", lambda: None)
    build(folder, rich_day())
    before = (folder / "sense.db").read_bytes()
    stamp = (folder / "sense.db").stat().st_mtime_ns
    names = {p.name for p in folder.iterdir()}
    reports.status(folder, D0 + 5 * DAY)
    reports.report(folder, day_text(D0 + 4 * DAY))
    reports.evaluation(folder, RULES, None)
    assert (folder / "sense.db").read_bytes() == before
    assert (folder / "sense.db").stat().st_mtime_ns == stamp
    assert {p.name for p in folder.iterdir()} <= names | {"sense.db-shm", "sense.db-wal"}
    wal = folder / "sense.db-wal"
    assert not wal.exists() or wal.stat().st_size == 0


def test_status_of_a_record_that_cannot_be_read_says_so_and_exits_23(tmp_path, monkeypatch, capsys):
    home = tmp_path / "home"
    folder = home / "sense"
    folder.mkdir(parents=True)
    garbage = b"this is not a database, it is /secret/path text " * 40
    (folder / "sense.db").write_bytes(garbage)
    with pytest.raises(reports.Unreadable) as caught:
        reports.status(folder, D0)
    assert "/secret/path" not in str(caught.value) and str(tmp_path) not in str(caught.value)
    monkeypatch.setenv("GATE_HOME", str(home))
    for argv in (["sense", "status"], ["sense", "report", "--day", "2026-12-20"]):
        assert main(argv) == 23
        err = capsys.readouterr().err
        assert "record" in err and "cannot be read" in err and "/secret/path" not in err
    assert (folder / "sense.db").read_bytes() == garbage
    assert sorted(p.name for p in folder.iterdir()) == ["sense.db"]


# --- standing unreadable items: the reason only, never the digest ----------------------------------------------------

def standing(folder, organ, values, monkeypatch):
    monkeypatch.setattr(reports, "_system_count", lambda: None)
    st = build(folder, five_days(), keep_open=True)
    st.snapshot_set(organ, values)
    st.close()
    return reports.status(folder, D0 + 6 * DAY)


def test_status_shows_an_unreadable_item_with_its_reason(folder, monkeypatch):
    text = standing(folder, "self", {"trust/root.json": "unreadable:io"}, monkeypatch)
    assert "  gate file trust/root.json: io" in text.splitlines()


def test_status_shows_a_startup_item_not_understood_without_its_digest(folder, monkeypatch):
    digest = "ef" * 32
    text = standing(folder, "startup", {"/Users/someone/Library/LaunchAgents/odd.plist": f"unreadable:not_a_plist:{digest}",
                                        "/Users/someone/Library/LaunchAgents/fine.plist": f"{digest}:{'0' * 16}"},
                    monkeypatch)
    assert "  startup item /Users/someone/Library/LaunchAgents/odd.plist: not_a_plist" in text.splitlines()
    assert digest not in text and "fine.plist" not in text


def test_status_shows_a_package_partly_unreadable_without_its_digest(folder, monkeypatch):
    digest = "9a" * 32
    text = standing(folder, "self", {"package": f"unreadable:link:{digest}"}, monkeypatch)
    assert "  gate file package: link" in text.splitlines()
    assert digest not in text
