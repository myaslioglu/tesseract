"""Evidence on subjects: facts from events, the window, scores and draft verdicts. Pure: no file, no clock. Only the
implant's sections have files: there the startup organ reads a stand-in folder, and its events go into the engine, or
through the real observer into a record."""

import ast
import json
import plistlib
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st

from tesseract_gate.sense import WINDOW, evidence, rules, safety
from tesseract_gate.sense.evidence import Applied, Engine, Verdict, score
from tesseract_gate.sense.model import CLASSES, FACTS, LOCATIONS, Event, Identity
from tesseract_gate.sense.observer import Clock, Observer
from tesseract_gate.sense.organs import executions, startup
from tesseract_gate.sense.safety import join_key
from tesseract_gate.sense.store import Store

R = rules.load(None)
W = R.window
T0 = 1_800_000_000
DAY = 86_400
PROG = "program:code:aa"
PY = "program:platform:com.example.python3"
SH = "program:platform:com.example.sh"
SCRIPT = "script:sha256:" + "ab" * 32
SCRIPT_PATH = "/Users/someone/Library/Scripts/job.py"
ITEM = "startup:/Users/someone/Library/LaunchAgents/local.example.plist"
EXE = "/Applications/Example.app/Contents/MacOS/example"


def make_rules(alert_at=60, act_at=100, window=None, **weights):
    full = {fact: 0 for fact in FACTS}
    full.update(weights)
    obj = {"v": 1, "alert_at": alert_at, "act_at": act_at, "weights": full}
    if window is not None:
        obj["window"] = window
    return rules.parse(json.dumps(obj).encode())


FIRST = make_rules(alert_at=60, act_at=100, **dict(R.weights))   # the first cut's levels, with a one-day window


def only(fact):
    """Rules under which one fact alone reaches would_alert and nothing else counts."""
    return make_rules(**{fact: 60})


def start(subject=PROG, ts=T0, **attrs):
    values = {"cls": "local", "location": "applications", "script": None, "script_location": None,
              "launchd_child": False, "path": None}
    values.update(attrs)
    return Event(ts, "exec_start", subject, values)


def conn(subject=PROG, remote="203.0.113.9:443", direction="out", ts=T0):
    return Event(ts, "connection", subject, {"remote": remote, "proto": "TCP", "direction": direction})


def item(change, program=EXE, subject=ITEM, ts=T0, **more):
    attrs = {"change": change, "scope": "user", "readable": True, "label": "local.example", "program": program,
             "script": None}
    attrs.update(more)
    return Event(ts, "startup_item", subject, attrs)


def run_script(ts=T0, location="downloads", subject=PY, script=SCRIPT, **more):
    """An interpreter in a quiet place running a script: as the executions organ will send it."""
    attrs = {"cls": "platform", "location": "system", "path": "/usr/bin/python3", "launchd_child": False,
             "script": script, "script_path": SCRIPT_PATH, "script_location": location}
    attrs.update(more)
    return Event(ts, "exec_start", subject, attrs)


def subjects(applied):
    return [v.subject for v in applied.verdicts]


def verdicts(applied):
    return [(v.subject, v.verdict, v.score) for v in applied.verdicts]


# --- score -----------------------------------------------------------------------------------------------------------

def test_score_is_the_sum_of_the_weights():
    assert score(frozenset(), R) == 0
    assert score(frozenset({"new_code", "user_writable_start"}), R) == 50
    assert score(frozenset(FACTS), R) == sum(R.weights.values())


# --- the heart: observations of one program add up -------------------------------------------------------------------

def test_two_observations_of_one_program_reach_what_neither_reaches_alone():
    eng = Engine(R)
    a = eng.apply(start(cls="local", location="downloads", subject="program:code:aa"))   # 20 + 30 = 50
    b = eng.apply(conn(subject="program:code:aa", remote="203.0.113.9:443", direction="out"))             # + 30 = 80
    assert a.verdicts == () and [(v.verdict, v.score) for v in b.verdicts] == [("would_alert", 80)]
    assert ("program:code:aa", "program") in a.keys and ("dest:program:code:aa:203.0.113.9:443", "dest") in b.keys


def test_the_verdict_names_the_subject_time_and_sorted_facts():
    eng = Engine(R)
    eng.apply(start(location="downloads"))
    (v,) = eng.apply(conn(ts=T0 + 5)).verdicts
    assert v == Verdict(T0 + 5, PROG, 80, "would_alert", ("new_code", "new_destination", "user_writable_start"))


def test_an_unidentified_execution_still_adds_up():
    eng = Engine(R)
    subject = "program:exec:4242.1700000000000000.1"
    assert eng.apply(start(subject, cls="unsigned", location="downloads")).verdicts == ()
    assert verdicts(eng.apply(conn(subject))) == [(subject, "would_alert", 80)]


# --- thresholds ------------------------------------------------------------------------------------------------------

def test_exactly_the_threshold_alerts_and_acts():
    eng = Engine(make_rules(alert_at=50, act_at=80, new_code=20, user_writable_start=30, new_destination=30))
    assert verdicts(eng.apply(start(location="downloads"))) == [(PROG, "would_alert", 50)]
    assert verdicts(eng.apply(conn())) == [(PROG, "would_act", 80)]
    eng = Engine(R)
    assert verdicts(eng.apply(Event(T0, "signin", "signin:someone@192.0.2.7", {}))) == [
        ("signin:someone@192.0.2.7", "would_alert", 70)]


def test_one_below_the_threshold_does_nothing():
    eng = Engine(make_rules(alert_at=51, act_at=81, new_code=20, user_writable_start=30, new_destination=30))
    assert eng.apply(start(location="downloads")).verdicts == ()
    assert verdicts(eng.apply(conn())) == [(PROG, "would_alert", 80)]


def test_straight_past_act_is_one_would_act():
    eng = Engine(make_rules(alert_at=10, act_at=20, new_code=20, user_writable_start=30))
    assert verdicts(eng.apply(start(location="downloads"))) == [(PROG, "would_act", 50)]


# --- connections -----------------------------------------------------------------------------------------------------

def test_inbound_and_loopback_connections_add_nothing():
    eng = Engine(only("new_destination"))
    for way in ("in", "loopback"):
        a = eng.apply(conn(direction=way))
        assert a.verdicts == ()
        assert a.keys == ((PROG, "program"),)
    assert verdicts(eng.apply(conn(direction="out"))) == [(PROG, "would_alert", 60)]


def test_a_known_destination_adds_nothing():
    dest = f"dest:{PROG}:203.0.113.9:443"
    eng = Engine(only("new_destination"), seen={dest: 5})
    assert eng.apply(conn()).verdicts == ()
    assert verdicts(eng.apply(conn(remote="198.51.100.4:443"))) == [(PROG, "would_alert", 60)]
    eng = Engine(only("new_destination"))
    assert verdicts(eng.apply(conn())) == [(PROG, "would_alert", 60)]
    assert eng.apply(conn(ts=T0 + WINDOW)).verdicts == ()                      # the first fact left; no new one came
    assert verdicts(eng.apply(conn(remote="198.51.100.4:443", ts=T0 + WINDOW + 1))) == [(PROG, "would_alert", 60)]


def test_a_destination_is_per_program():
    eng = Engine(only("new_destination"))
    assert verdicts(eng.apply(conn())) == [(PROG, "would_alert", 60)]
    assert verdicts(eng.apply(conn("program:code:bb"))) == [("program:code:bb", "would_alert", 60)]


# --- startup items and the join --------------------------------------------------------------------------------------

def test_a_startup_item_carries_its_own_facts():
    eng = Engine(make_rules(alert_at=40, act_at=80, startup_new=40, startup_changed=50))
    a = eng.apply(item("new"))
    assert verdicts(a) == [(ITEM, "would_alert", 40)] and a.keys == ((ITEM, "startup"),)
    b = eng.apply(item("changed", ts=T0 + 1))
    assert verdicts(b) == [(ITEM, "would_act", 90)]
    assert eng.apply(item("removed", ts=T0 + 2)).keys == ((ITEM, "startup"),)


def test_a_startup_item_joins_its_program_only_through_launchd():
    eng = Engine(only("started_by_startup"))
    eng.apply(item("new"))
    assert eng.apply(start(path=EXE, launchd_child=False)).verdicts == ()
    (v,) = eng.apply(start(path=EXE, launchd_child=True, ts=T0 + 1)).verdicts
    assert (v.subject, v.score, v.facts) == (PROG, 60, ("new_code", "started_by_startup"))   # new_code weighs 0 here


def test_a_warmed_engine_knows_its_startup_items():
    eng = evidence.warmed(only("started_by_startup"), None, [item("new", ts=T0 - 10 * DAY)], [])
    assert verdicts(eng.apply(start(path=EXE, launchd_child=True))) == [(PROG, "would_alert", 60)]


def test_a_removed_startup_item_no_longer_joins():
    eng = Engine(only("started_by_startup"))
    eng.apply(item("new"))
    eng.apply(item("removed", program=None))
    assert eng.apply(start(path=EXE, launchd_child=True)).verdicts == ()
    eng = evidence.warmed(only("started_by_startup"), None, [item("new", ts=T0 - 10 * DAY)], [])
    eng.apply(item("removed", program=None))
    assert eng.apply(start(path=EXE, launchd_child=True)).verdicts == ()


def test_a_changed_startup_item_joins_only_its_new_program():
    other = "/Applications/Other.app/Contents/MacOS/other"
    eng = Engine(only("started_by_startup"))
    eng.apply(item("new"))
    eng.apply(item("changed", program=other))
    assert eng.apply(start(path=EXE, launchd_child=True)).verdicts == ()
    assert verdicts(eng.apply(start("program:code:bb", path=other, launchd_child=True))) == [
        ("program:code:bb", "would_alert", 60)]


def test_a_changed_item_to_a_relative_program_drops_the_old_join():
    eng = Engine(only("started_by_startup"))
    eng.apply(item("new"))
    eng.apply(item("changed", program="example"))
    assert eng.apply(start(path=EXE, launchd_child=True)).verdicts == ()


def test_two_items_on_one_program_join_until_both_are_gone():
    second = "startup:/Users/someone/Library/LaunchAgents/local.second.plist"
    eng = Engine(only("started_by_startup"))
    eng.apply(item("new"))
    eng.apply(item("new", subject=second))
    eng.apply(item("removed", program=None))
    assert verdicts(eng.apply(start(path=EXE, launchd_child=True))) == [(PROG, "would_alert", 60)]
    eng.apply(item("removed", program=None, subject=second))
    assert eng.apply(start("program:code:bb", path=EXE, launchd_child=True)).verdicts == ()


def test_the_join_ignores_letter_case_and_the_data_volume_prefix():
    eng = Engine(only("started_by_startup"))
    eng.apply(item("new", program="/Applications/X.app/Contents/MacOS/x"))
    a = eng.apply(start(path="/System/Volumes/Data/applications/x.app/Contents/MacOS/X", launchd_child=True))
    assert verdicts(a) == [(PROG, "would_alert", 60)]


# --- locations and missing values ------------------------------------------------------------------------------------

@pytest.mark.parametrize("location", ["unknown", "volume", "downloads", "temporary", "user_writable", None, 7, "odd"])
def test_local_code_without_a_path_or_on_a_volume_is_not_quiet(location):
    eng = Engine(only("user_writable_start"), seen={PROG: 1})
    assert verdicts(eng.apply(start(cls="local", location=location))) == [(PROG, "would_alert", 60)]


@pytest.mark.parametrize("location", ["system", "applications", "package_store", "other"])
def test_local_code_in_a_quiet_place_is_quiet(location):
    eng = Engine(only("user_writable_start"), seen={PROG: 1})
    assert eng.apply(start(cls="local", location=location)).verdicts == ()


@pytest.mark.parametrize("cls,expected", [("platform", False), ("team", False), ("local", True), ("unsigned", True),
                                          ("unknown", True), (None, True), ("odd", True)])
def test_user_writable_start_by_class(cls, expected):
    eng = Engine(only("user_writable_start"), seen={PROG: 1})
    assert bool(eng.apply(start(cls=cls, location="downloads")).verdicts) is expected


def test_a_missing_class_and_location_count_as_unknown():
    eng = Engine(only("user_writable_start"), seen={PROG: 1})
    assert verdicts(eng.apply(Event(T0, "exec_start", PROG, {}))) == [(PROG, "would_alert", 60)]


def test_a_script_carries_its_own_facts():
    eng = Engine(make_rules(alert_at=50, act_at=100, new_code=20, user_writable_start=30))
    a = eng.apply(run_script())
    assert verdicts(a) == [(SCRIPT, "would_alert", 50)]
    assert a.keys == ((PY, "program"), (SCRIPT, "script"))


def test_a_known_script_gets_no_new_code():
    assert subjects(Engine(only("new_code"), seen={PY: 1}).apply(run_script())) == [SCRIPT]
    assert subjects(Engine(only("new_code"), seen={PY: 1, SCRIPT: 1}).apply(run_script())) == []


@pytest.mark.parametrize("location", ["system", "applications", "package_store", "other"])
def test_a_script_in_a_quiet_place_gets_no_user_writable_start(location):
    assert subjects(Engine(only("user_writable_start")).apply(run_script(location=location))) == []


@pytest.mark.parametrize("location", ["downloads", "temporary", "user_writable", "volume", "unknown", None, 7, "odd"])
def test_a_script_in_a_loud_or_unreadable_place_is_not_quiet(location):
    assert subjects(Engine(only("user_writable_start")).apply(run_script(location=location))) == [SCRIPT]


def test_a_script_attribute_without_a_script_subject_is_ignored():
    for script in ("/tmp/x.py", 7, ["script:sha256:ab"], "script:"):
        a = Engine(only("new_code"), seen={PY: 1}).apply(run_script(script=script))
        assert a.verdicts == () and a.keys == ((PY, "program"),)


# --- sign-ins and the gate's own files -------------------------------------------------------------------------------

def test_signin_and_gate_file_facts_stay_on_their_own_subjects():
    eng = Engine(R)
    assert eng.apply(start(location="downloads")).verdicts == ()                            # 50
    s = eng.apply(Event(T0 + 1, "signin", "signin:someone@192.0.2.7", {"tty": "ttys001"}))
    g = eng.apply(Event(T0 + 2, "gate_file", "gatefile:config.json", {"change": "changed"}))
    assert verdicts(s) == [("signin:someone@192.0.2.7", "would_alert", 70)]
    assert verdicts(g) == [("gatefile:config.json", "would_alert", 70)]
    assert s.keys == (("signin:someone@192.0.2.7", "signin"),) and g.keys == (("gatefile:config.json", "gatefile"),)
    assert verdicts(eng.apply(conn(ts=T0 + 3))) == [(PROG, "would_alert", 80)]


def test_a_known_signin_source_is_quiet_and_a_gate_file_is_always_counted():
    eng = Engine(R, seen={"signin:someone@192.0.2.7": 1, "gatefile:config.json": 1})
    assert eng.apply(Event(T0, "signin", "signin:someone@192.0.2.7", {})).verdicts == ()
    assert verdicts(eng.apply(Event(T0, "gate_file", "gatefile:config.json", {"change": "removed"}))) == [
        ("gatefile:config.json", "would_alert", 70)]


# --- the window and the levels ---------------------------------------------------------------------------------------

def test_a_fact_leaves_the_window_after_24_hours():
    eng = Engine(FIRST)
    eng.apply(start(location="downloads"))
    assert verdicts(eng.apply(conn(ts=T0 + WINDOW - 1))) == [(PROG, "would_alert", 80)]
    eng = Engine(FIRST)
    eng.apply(start(location="downloads"))
    assert eng.apply(conn(ts=T0 + WINDOW)).verdicts == ()                                   # 30 only


def test_the_shipped_window_is_25_hours():
    eng = Engine(R)
    eng.apply(start(location="downloads"))
    assert verdicts(eng.apply(conn(ts=T0 + W - 1))) == [(PROG, "would_alert", 80)]
    eng = Engine(R)
    eng.apply(start(location="downloads"))
    assert eng.apply(conn(ts=T0 + W)).verdicts == ()


@pytest.mark.parametrize("window", [3600, 2_592_000])
def test_the_rules_window_decides_expiry(window):
    rule_set = make_rules(alert_at=60, act_at=100, window=window, user_writable_start=30, new_destination=30)
    eng = Engine(rule_set, seen={PROG: 1})
    eng.apply(start(location="downloads"))
    assert verdicts(eng.apply(conn(ts=T0 + window - 1))) == [(PROG, "would_alert", 60)]
    eng = Engine(rule_set, seen={PROG: 1})
    eng.apply(start(location="downloads"))
    assert eng.apply(conn(ts=T0 + window)).verdicts == ()


def test_a_fact_observed_again_restarts_its_window():
    eng = Engine(make_rules(user_writable_start=30, new_destination=30))
    eng.apply(start(location="downloads"))
    eng.apply(start(location="downloads", ts=T0 + 1000))
    assert verdicts(eng.apply(conn(ts=T0 + WINDOW + 500))) == [(PROG, "would_alert", 60)]


def test_a_level_is_reported_once_until_it_drops():
    eng = Engine(FIRST)
    eng.apply(start(location="downloads"))
    assert verdicts(eng.apply(conn(ts=T0 + 1))) == [(PROG, "would_alert", 80)]
    assert eng.apply(conn(remote="198.51.100.4:443", ts=T0 + 2)).verdicts == ()
    assert eng.apply(start(location="downloads", ts=T0 + 3)).verdicts == ()
    later = T0 + WINDOW + 10                                                                  # all of it left
    assert eng.apply(start(location="downloads", ts=later)).verdicts == ()                   # 30
    assert verdicts(eng.apply(conn(remote="198.51.100.5:443", ts=later + 1))) == [(PROG, "would_alert", 60)]


def test_act_is_reported_again_after_dropping_to_alert():
    eng = Engine(make_rules(alert_at=30, act_at=60, user_writable_start=30, new_destination=30))
    eng.apply(start(location="downloads"))
    assert verdicts(eng.apply(conn(ts=T0 + 1))) == [(PROG, "would_act", 60)]
    t = T0 + WINDOW                                                      # user_writable_start left, destination stays
    assert eng.apply(conn(remote="198.51.100.4:443", ts=t)).verdicts == ()                   # 30: still alert level
    assert verdicts(eng.apply(start(location="downloads", ts=t + 1))) == [(PROG, "would_act", 60)]


def test_a_backward_clock_neither_raises_nor_expires():
    eng = Engine(R)
    eng.apply(start(location="downloads"))
    assert verdicts(eng.apply(conn(ts=T0 - 50_000))) == [(PROG, "would_alert", 80)]


def test_after_a_step_back_time_goes_on_from_there():
    eng = Engine(FIRST)
    eng.apply(start(location="downloads"))                                   # 50 at T0
    eng.apply(Event(T0 - 3 * DAY, "gap", "organ:observer", {}))              # stamped earlier: moves nothing
    eng.apply(Event(T0 - 3 * DAY, "gate_file", "gatefile:x", {"change": "changed"}))
    assert verdicts(eng.apply(conn(ts=T0 - 3 * DAY + WINDOW - 1))) == [(PROG, "would_alert", 80)]
    eng = Engine(FIRST)
    eng.apply(start(location="downloads"))
    eng.apply(Event(T0 - 3 * DAY, "gate_file", "gatefile:x", {"change": "changed"}))
    assert eng.apply(conn(ts=T0 - 3 * DAY + WINDOW)).verdicts == ()          # one window of forward time: gone


def test_one_event_stamped_ahead_does_not_stop_the_clock():
    def thirty_days(eng):
        out = []
        for day in range(30):
            ts = T0 + 2 * day * DAY
            out += [(v.subject, v.verdict) for v in eng.apply(
                Event(ts, "gate_file", "gatefile:config.toml", {"change": "changed"})).verdicts]
            for n in range(20):
                eng.apply(start(f"program:exec:{day}.{n}.1", cls="unsigned", ts=ts + n))
        return out

    plain = Engine(only("gate_file_changed"))
    jumped = Engine(only("gate_file_changed"))
    jumped.apply(conn(ts=T0 + 10 * 365 * DAY))
    assert thirty_days(jumped) == thirty_days(plain) == [("gatefile:config.toml", "would_alert")] * 30
    assert len(jumped._windows) == len(plain._windows) <= 30


# --- newness ---------------------------------------------------------------------------------------------------------

def test_seen_keys_are_not_new():
    eng = Engine(only("new_code"), seen={"program:code:aa": 1})
    assert eng.apply(start()).verdicts == ()
    eng = Engine(only("new_code"))
    assert verdicts(eng.apply(start())) == [(PROG, "would_alert", 60)]
    assert eng.apply(start(ts=T0 + WINDOW)).verdicts == ()                                  # applied before: not new


def test_a_new_team_app_alone_stays_quiet():
    eng = Engine(R)
    assert eng.apply(start("program:team:EXAMPLE1:com.example.app", cls="team")).verdicts == ()
    assert eng.apply(start("program:platform:com.apple.example", cls="platform", location="system")).verdicts == ()
    eng = Engine(make_rules(alert_at=10, act_at=100, **dict(R.weights)))
    (v,) = eng.apply(start("program:team:EXAMPLE1:com.example.app", cls="team")).verdicts
    assert (v.score, v.facts) == (10, ("new_identity",))


def test_new_code_and_new_identity_by_class():
    for cls, fact in (("platform", "new_identity"), ("team", "new_identity"), ("local", "new_code"),
                      ("unsigned", "new_code"), ("unknown", "new_code"), (None, "new_code"), ("odd", "new_code")):
        (v,) = Engine(make_rules(alert_at=1, act_at=1000, **dict(R.weights))).apply(start(cls=cls)).verdicts
        assert v.facts == (fact,)
    (v,) = Engine(make_rules(alert_at=1, act_at=1000, **dict(R.weights))).apply(
        Event(T0, "exec_start", PROG, {"location": "applications"})).verdicts
    assert v.facts == ("new_code",)                                         # a missing class is unknown, never quiet


def test_an_execution_key_is_never_remembered():
    subject = "program:exec:4242.1700000000000000.1"
    eng = Engine(only("new_code"))
    a = eng.apply(start(subject, cls="unsigned"))
    assert verdicts(a) == [(subject, "would_alert", 60)] and a.keys == ()
    assert verdicts(eng.apply(start(subject, cls="unsigned", ts=T0 + WINDOW))) == [(subject, "would_alert", 60)]
    c = eng.apply(conn(subject))
    assert c.keys == ()


# --- events without facts and malformed events -----------------------------------------------------------------------

@pytest.mark.parametrize("kind", ["exec_end", "organ_failure", "gap", "clock_back", "clock_set"])
def test_other_kinds_give_nothing(kind):
    assert Engine(R).apply(Event(T0, kind, PROG, {})) == Applied((), ())


@pytest.mark.parametrize("subject", ["", "program:", "nocolon", "startup:/x", "script:sha256:ab"])
def test_an_unusable_subject_gives_nothing(subject):
    assert Engine(R).apply(start(subject, location="downloads")) == Applied((), ())


@pytest.mark.parametrize("subject", ["", "script:", "startup:/x", "signin:a@b", "dest:program:code:aa:x"])
def test_a_connection_needs_a_program_or_script_subject(subject):
    assert Engine(R).apply(conn(subject)) == Applied((), ())


def test_something_that_is_not_an_event_gives_nothing():
    eng = Engine(R)
    for thing in (None, 5, "exec_start", object()):
        assert eng.apply(thing) == Applied((), ())


def test_only_usable_events_move_the_clock():
    eng = Engine(R)
    eng.apply(Event(T0, "gate_file", "gatefile:config.toml", {"change": "changed"}))
    eng.apply(Event(T0 + 10 * 365 * DAY, "gap", "organ:observer", {}))                  # unused, stamped far ahead
    eng.apply(Event(T0 + 10 * 365 * DAY, "exec_end", PROG, {}))
    eng.apply(start("", ts=T0 + 10 * 365 * DAY))                                        # unusable subject
    assert eng.apply(Event(T0 + 60, "gate_file", "gatefile:config.toml", {"change": "changed"})).verdicts == ()


def test_the_engine_never_reads_the_system_clock(monkeypatch):
    def no(*args):
        raise AssertionError("the engine read the system clock")

    for name in ("time", "time_ns", "monotonic", "monotonic_ns", "perf_counter", "localtime", "gmtime"):
        monkeypatch.setattr(time, name, no)
    eng = Engine(R)
    eng.apply(start(location="downloads"))
    assert verdicts(eng.apply(conn(ts=T0 + 1))) == [(PROG, "would_alert", 80)]


def test_the_engine_imports_no_clock_and_no_file_system():
    tree = ast.parse(Path(evidence.__file__).read_text(encoding="utf-8"))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            names.add("." * node.level + (node.module or ""))
    allowed = {"__future__", "collections.abc", "dataclasses", "typing", ".", ".model", ".rules", ".safety"}
    assert names <= allowed, names
    assert "open(" not in Path(evidence.__file__).read_text(encoding="utf-8")


def test_the_engine_forgets_what_left_the_window():
    eng = Engine(R)
    for n in range(2000):
        eng.apply(start(f"program:exec:{n}.1.1", cls="unsigned", location="downloads", ts=T0 + 60 * n))
    eng.apply(conn(ts=T0 + 60 * 2000 + 2 * W))
    assert len(eng._windows) <= 2
    assert eng._applied == {PROG, f"dest:{PROG}:203.0.113.9:443"}


def test_known_keys_are_still_returned():
    dest = f"dest:{PROG}:203.0.113.9:443"
    eng = Engine(R, seen={PROG: 1, SCRIPT: 1, dest: 1})
    a = eng.apply(start(script=SCRIPT, script_location="applications"))
    b = eng.apply(conn())
    assert a.keys == ((PROG, "program"), (SCRIPT, "script")) and b.keys == ((PROG, "program"), (dest, "dest"))


def test_a_known_key_is_not_stored_a_second_time():
    dest = f"dest:{PROG}:203.0.113.9:443"
    eng = Engine(R, seen={PROG: 1, dest: 1})
    eng.apply(conn())
    assert eng._applied == set()


def test_ordinary_subjects_are_swept():
    eng = Engine(only("user_writable_start"))
    for n in range(500):
        eng.apply(start(f"program:code:{n:04x}", location="downloads", ts=T0 + 60 * n))
    eng.apply(Event(T0 + 60 * 500 + 2 * WINDOW, "gate_file", "gatefile:config.toml", {"change": "changed"}))
    assert list(eng._windows) == ["gatefile:config.toml"]


def test_a_verdict_on_a_backward_ts_carries_the_events_own_ts():
    eng = Engine(only("new_destination"))
    eng.apply(start())
    (v,) = eng.apply(conn(ts=T0 - 500)).verdicts
    assert v.ts == T0 - 500


# --- resolution 7: a missing or mistyped attribute adds evidence -----------------------------------------------------

@pytest.mark.parametrize("value", ["absent", None, 1, 0, "no"])
def test_a_missing_or_mistyped_launchd_child_still_joins(value):
    eng = evidence.warmed(only("started_by_startup"), None, [item("new", ts=T0 - 10 * DAY)], [])
    attrs = {"cls": "local", "location": "applications", "path": EXE}
    if value != "absent":
        attrs["launchd_child"] = value
    assert subjects(eng.apply(Event(T0, "exec_start", PROG, attrs))) == [PROG]


@pytest.mark.parametrize("attrs", [{"remote": "203.0.113.9:443"}, {"remote": "203.0.113.9:443", "direction": None},
                                   {"remote": "203.0.113.9:443", "direction": "sideways"},
                                   {"remote": "203.0.113.9:443", "direction": 1}])
def test_a_missing_or_unknown_direction_is_outbound(attrs):
    a = Engine(only("new_destination")).apply(Event(T0, "connection", PROG, attrs))
    assert subjects(a) == [PROG] and (f"dest:{PROG}:203.0.113.9:443", "dest") in a.keys


@pytest.mark.parametrize("attrs", [{}, {"change": None}, {"change": "odd"}, {"change": 3}])
def test_an_unknown_change_counts_as_changed(attrs):
    for fact in ("startup_changed", "startup_unreadable"):                          # it does not say that it was read
        assert subjects(Engine(only(fact)).apply(Event(T0, "startup_item", ITEM, attrs))) == [ITEM]
    assert subjects(Engine(only("startup_new")).apply(Event(T0, "startup_item", ITEM, attrs))) == []


@pytest.mark.parametrize("more", [{"readable": True}, {"readable": False}, {"readable": None}, {"inline": True},
                                  {"followed": False}])
def test_a_removed_item_gets_no_fact(more):
    for fact in ("startup_changed", "startup_new", "startup_unreadable"):
        assert subjects(Engine(only(fact)).apply(item("removed", **more))) == []


@pytest.mark.parametrize("remote", ["absent", None, 7, ["203.0.113.9:443"]])
def test_a_connection_without_a_text_remote_counts_and_stores_no_key(remote):
    attrs = {"direction": "out"}
    if remote != "absent":
        attrs["remote"] = remote
    eng = Engine(only("new_destination"))
    a = eng.apply(Event(T0, "connection", PROG, attrs))
    assert subjects(a) == [PROG] and a.keys == ((PROG, "program"),) and eng._applied == {PROG}


# --- the join in both orders -----------------------------------------------------------------------------------------

def test_the_headline_acts_whichever_the_startup_item_or_the_launchd_start_comes_first():
    item_first = [start(location="downloads"), conn(ts=T0 + 10), item("new", ts=T0 + 20),
                  start(location="downloads", path=EXE, launchd_child=True, ts=T0 + 30)]
    start_first = [start(location="downloads"), conn(ts=T0 + 10),
                   start(location="downloads", path=EXE, launchd_child=True, ts=T0 + 20), item("new", ts=T0 + 30)]
    for stream in (item_first, start_first):
        eng = Engine(R)
        got = [(v.ts, v.subject, v.verdict, v.score) for ev in stream for v in eng.apply(ev).verdicts]
        assert got == [(T0 + 10, PROG, "would_alert", 80), (T0 + 30, PROG, "would_act", 110)]


def test_a_launchd_start_seen_before_its_item_gets_the_fact_at_the_items_event():
    eng = Engine(only("started_by_startup"))
    assert eng.apply(start(path=EXE, launchd_child=True)).verdicts == ()
    a = eng.apply(item("new", ts=T0 + 30))
    assert [(v.ts, v.subject, v.verdict) for v in a.verdicts] == [(T0 + 30, PROG, "would_alert")]
    assert a.keys == ((ITEM, "startup"),)


def test_a_start_not_by_launchd_is_not_joined_later():
    eng = Engine(only("started_by_startup"))
    eng.apply(start(path=EXE, launchd_child=False))
    assert eng.apply(item("new", ts=T0 + 30)).verdicts == ()


def test_a_removed_or_other_item_does_not_join_an_earlier_start():
    eng = Engine(only("started_by_startup"))
    eng.apply(start(path=EXE, launchd_child=True))
    assert eng.apply(item("removed", ts=T0 + 1)).verdicts == ()
    assert eng.apply(item("new", program="/Applications/Other.app/Contents/MacOS/other", ts=T0 + 2)).verdicts == ()
    assert subjects(eng.apply(item("changed", ts=T0 + 3))) == [PROG]


def test_a_launchd_start_is_remembered_for_one_window_and_its_fact_dates_from_the_start():
    eng = Engine(only("started_by_startup"))
    eng.apply(start(path=EXE, launchd_child=True))
    assert eng.apply(item("new", ts=T0 + WINDOW)).verdicts == ()
    rule_set = make_rules(started_by_startup=30, new_destination=30)
    eng = Engine(rule_set)
    eng.apply(start(path=EXE, launchd_child=True))
    eng.apply(item("new", ts=T0 + WINDOW - 100))
    assert subjects(eng.apply(conn(ts=T0 + WINDOW - 1))) == [PROG]
    eng = Engine(rule_set)
    eng.apply(start(path=EXE, launchd_child=True))
    eng.apply(item("new", ts=T0 + WINDOW - 100))
    assert eng.apply(conn(ts=T0 + WINDOW)).verdicts == ()                  # the fact left with the start's window


def test_remembered_launchd_starts_are_swept():
    eng = Engine(only("started_by_startup"))
    for n in range(300):
        eng.apply(start(f"program:code:{n:04x}", path=f"/Applications/A{n}.app/Contents/MacOS/a", launchd_child=True,
                        ts=T0 + 60 * n))
    eng.apply(Event(T0 + 60 * 300 + 2 * WINDOW, "gate_file", "gatefile:config.toml", {"change": "changed"}))
    assert not eng._launchd


# --- scripts join and reach every level ------------------------------------------------------------------------------

def test_a_startup_script_joins_the_script_not_the_interpreter():
    for order in ("item_first", "start_first"):
        eng = Engine(only("started_by_startup"))
        events = [item("new", program="/usr/bin/python3", script=SCRIPT_PATH, ts=T0),
                  run_script(ts=T0 + 1, launchd_child=True, location="applications")]
        if order == "start_first":
            events.reverse()
        got = [v.subject for ev in events for v in eng.apply(ev).verdicts]
        assert got == [SCRIPT], order


def test_an_interpreter_item_does_not_join_the_scripts_it_runs():
    eng = Engine(only("started_by_startup"))
    eng.apply(item("new", program="/usr/bin/python3"))
    assert eng.apply(run_script(ts=T0 + 1, launchd_child=True, location="applications")).verdicts == ()


def test_the_script_join_ignores_letter_case_and_the_data_volume_prefix():
    eng = Engine(only("started_by_startup"))
    spelled = "/System/Volumes/Data/users/someone/library/scripts/JOB.py"
    eng.apply(item("new", program="/usr/bin/python3", script=spelled))
    assert subjects(eng.apply(run_script(ts=T0 + 1, launchd_child=True, location="applications"))) == [SCRIPT]


def test_without_a_script_path_the_kernel_path_joins_and_the_script_gets_the_fact():
    eng = Engine(only("started_by_startup"))
    eng.apply(item("new", program="/usr/bin/python3"))
    ev = run_script(ts=T0 + 1, launchd_child=True, location="applications")
    attrs = {k: v for k, v in ev.attrs.items() if k != "script_path"}
    assert subjects(eng.apply(Event(ev.ts, ev.kind, ev.subject, attrs))) == [SCRIPT]


def test_an_item_with_a_relative_script_does_not_join():
    eng = Engine(only("started_by_startup"))
    eng.apply(item("new", program="/usr/bin/python3", script="job.py"))
    assert eng.apply(run_script(ts=T0 + 1, launchd_child=True, location="applications", script_path="job.py")) \
        .verdicts == ()
    assert eng.apply(Event(T0 + 2, "exec_start", PY, {"cls": "platform", "location": "system",
                                                      "path": "/usr/bin/python3", "launchd_child": True})) \
        .verdicts == ()


def test_a_script_reaches_would_alert_and_would_act():
    eng = Engine(R)
    assert eng.apply(run_script()).verdicts == ()                                         # 20 + 30
    assert verdicts(eng.apply(conn(SCRIPT, ts=T0 + 10))) == [(SCRIPT, "would_alert", 80)]
    eng.apply(run_script(ts=T0 + 20, launchd_child=True))
    (v,) = eng.apply(item("new", program="/usr/bin/python3", script=SCRIPT_PATH, ts=T0 + 30)).verdicts
    assert (v.subject, v.verdict, v.score) == (SCRIPT, "would_act", 110)
    assert v.facts == ("new_code", "new_destination", "started_by_startup", "user_writable_start")


def test_a_script_connection_touches_the_script_and_its_destination():
    a = Engine(R).apply(conn(SCRIPT))
    assert a.keys == ((SCRIPT, "script"), (f"dest:{SCRIPT}:203.0.113.9:443", "dest"))


# --- the cell's own execution ----------------------------------------------------------------------------------------

def test_the_cells_own_execution_gets_no_fact_but_returns_its_keys():
    eng = Engine(make_rules(alert_at=1, act_at=1000, **dict(R.weights)))
    eng.apply(item("new", program=EXE))
    a = eng.apply(start(location="downloads", path=EXE, launchd_child=True, script=SCRIPT, ts=T0 + 1,
                        script_location="downloads", **{"self": True}))
    assert a.verdicts == () and a.keys == ((PROG, "program"), (SCRIPT, "script"))
    assert eng.apply(item("changed", program=EXE, ts=T0 + 2)).verdicts == ()               # not remembered either


@pytest.mark.parametrize("value", [False, None, 1, "yes"])
def test_only_a_true_self_exempts(value):
    eng = Engine(make_rules(alert_at=1, act_at=1000, **dict(R.weights)))
    assert subjects(eng.apply(start(location="downloads", **{"self": value}))) == [PROG]


# --- an item that cannot be read -------------------------------------------------------------------------------------

OTHER = "/Applications/Other.app/Contents/MacOS/other"


def joins_after(*attrs_list):
    """Apply `item("new")` for EXE, then one `changed` event per attrs; which of EXE and OTHER then joins."""
    eng = Engine(only("started_by_startup"))
    eng.apply(item("new"))
    for n, attrs in enumerate(attrs_list):
        eng.apply(Event(T0 + 1 + n, "startup_item", ITEM, dict({"change": "changed"}, **attrs)))
    return [path for n, path in enumerate((EXE, OTHER))
            if eng.apply(start(f"program:code:{n:02x}", path=path, launchd_child=True, ts=T0 + 100 + n)).verdicts]


@pytest.mark.parametrize("readable", [False, "absent", None, 1, "yes"])
def test_an_item_not_known_to_be_readable_removes_the_entry(readable):
    for program in (None, OTHER):                     # even when it names a path, an unreadable event sets nothing
        attrs = {"program": program}
        if readable != "absent":
            attrs["readable"] = readable
        assert joins_after(attrs) == [], (readable, program)


@pytest.mark.parametrize("readable", [True, False, None, "absent"])
def test_an_item_that_was_not_followed_joins_by_the_text_it_holds(readable):
    """Whatever it says of being readable: the start of a script is told by the same text."""
    lost = {"program": OTHER, "followed": False}
    if readable != "absent":
        lost["readable"] = readable
    assert joins_after(lost) == [OTHER]
    assert joins_after({**lost, "script": EXE}) == [EXE]                                    # its script, not its shell
    for nothing in ({"inline": True}, {"program": None}, {"program": "relative"}, {"script": "relative.sh"}):
        assert joins_after({**lost, **nothing}) == [], nothing
    eng = Engine(only("started_by_startup"))
    eng.apply(Event(T0, "startup_item", ITEM, {**lost, "change": "new", "program": "relative"}))
    assert eng.apply(start(path="relative", launchd_child=True, ts=T0 + 1)).verdicts == ()
    if readable is not True:
        for followed in (True, None, 0, "no"):              # only a plain no: any other item was not read at all
            assert joins_after({**lost, "followed": followed}) == [], followed


def test_an_inline_item_removes_the_entry():
    assert joins_after({"readable": True, "program": OTHER, "inline": True}) == []
    for inline in (False, None, 1, "absent"):
        attrs = {"readable": True, "program": OTHER}
        if inline != "absent":
            attrs["inline"] = inline
        assert joins_after(attrs) == [OTHER], inline


def test_each_item_event_stands_alone():
    assert joins_after({"readable": False, "program": None}, {"readable": True, "program": OTHER}) == [OTHER]
    assert joins_after({"readable": True, "program": OTHER}, {"readable": False}) == []


def test_an_unreadable_item_still_counts_as_changed():
    assert subjects(Engine(only("startup_changed")).apply(item("changed", program=None, readable=False))) == [ITEM]


@pytest.mark.parametrize("change,fact", [("new", "startup_new"), ("changed", "startup_changed")])
@pytest.mark.parametrize("readable", [False, "absent", None, 0, 1, "yes"])
def test_an_item_not_known_to_be_readable_alerts_alone(change, fact, readable):
    """Whatever the reason, and whatever else the event says."""
    for why, program in ((None, None), ("not_a_plist", None), ("guarded", None), ("io", None),
                         ("unfollowed:bad_path", EXE)):
        attrs = {"change": change, "why": why, "program": program}
        if readable != "absent":
            attrs["readable"] = readable
        a = Engine(R).apply(Event(T0, "startup_item", ITEM, attrs))
        assert a == Applied((Verdict(T0, ITEM, 70, "would_alert", (fact, "startup_unreadable")),), ((ITEM, "startup"),))


@pytest.mark.parametrize("change,fact", [("new", "startup_new"), ("changed", "startup_changed")])
def test_an_item_that_was_read_is_no_more_than_new_or_changed(change, fact):
    for more in ({}, {"program": None}, {"program": "relative"}):                           # read, and it names nothing
        assert Engine(R).apply(item(change, **more)).verdicts == ()
        assert Engine(only("startup_unreadable")).apply(item(change, **more)).verdicts == ()
        (v,) = Engine(only(fact)).apply(item(change, **more)).verdicts
        assert v.facts == (fact,)


@pytest.mark.parametrize("change,fact", [("new", "startup_new"), ("changed", "startup_changed")])
def test_an_item_that_runs_code_from_inside_its_own_file_alerts_alone(change, fact):
    a = Engine(R).apply(item(change, program="/bin/sh", inline=True))
    assert a == Applied((Verdict(T0, ITEM, 70, "would_alert", (fact, "startup_unreadable")),), ((ITEM, "startup"),))
    for inline in (False, None, 0, 1, "yes"):                  # such an item joins what it names
        assert Engine(only("startup_unreadable")).apply(item(change, inline=inline)).verdicts == ()


@pytest.mark.parametrize("change,fact", [("new", "startup_new"), ("changed", "startup_changed")])
def test_an_item_whose_path_was_not_followed_alerts_alone_and_joins_what_it_names(change, fact):
    a = Engine(R).apply(item(change, followed=False))
    assert a == Applied((Verdict(T0, ITEM, 70, "would_alert", (fact, "startup_unreadable")),), ((ITEM, "startup"),))
    eng = Engine(only("started_by_startup"))
    eng.apply(item(change, followed=False))
    assert subjects(eng.apply(start(path=EXE, launchd_child=True, ts=T0 + 1))) == [PROG]
    for followed in (True, None, 0, 1, "no"):                  # only a plain no: an older record does not know the word
        assert Engine(only("startup_unreadable")).apply(item(change, followed=followed)).verdicts == ()


@pytest.mark.parametrize("lost", [{"program": None, "readable": False}, {"program": "/bin/sh", "inline": True},
                                  {"followed": False}, {"program": "/bin/sh", "inline": True, "followed": False}])
def test_the_evidence_of_an_unreadable_item_dates_from_its_event_to_the_second(lost):
    for later, told in ((WINDOW - 1, [(ITEM, "would_alert", 70)]), (WINDOW, [])):
        eng = Engine(make_rules(startup_unreadable=30, startup_changed=40))
        assert eng.apply(item("new", **lost)).verdicts == ()
        assert verdicts(eng.apply(item("changed", ts=T0 + later))) == told


def test_an_item_that_becomes_readable_keeps_its_evidence_for_one_window():
    eng = Engine(make_rules(alert_at=70, act_at=1000, **dict(R.weights)))
    assert verdicts(eng.apply(item("new", program=None, readable=False))) == [(ITEM, "would_alert", 70)]
    assert eng.apply(item("changed", ts=T0 + 60)).verdicts == ()                           # 110, and already reported
    assert eng.apply(item("changed", ts=T0 + WINDOW + 60)).verdicts == ()                  # 40: the rest has left
    assert verdicts(eng.apply(item("changed", program=None, readable=False, ts=T0 + WINDOW + 120))) == [
        (ITEM, "would_alert", 70)]


def test_a_readable_item_without_a_program_drops_the_join():
    eng = Engine(only("started_by_startup"))
    eng.apply(item("new"))
    eng.apply(item("changed", program=None, readable=True, ts=T0 + 1))
    assert eng.apply(start(path=EXE, launchd_child=True, ts=T0 + 2)).verdicts == ()


# --- the shipped values ----------------------------------------------------------------------------------------------

def test_two_everyday_facts_do_not_alert_under_the_shipped_values():
    eng = Engine(R, seen={PROG: 1})
    eng.apply(start(location="user_writable"))
    assert eng.apply(conn(ts=T0 + 1)).verdicts == ()                                       # 30 + 30
    eng = evidence.warmed(R, {PROG: 1}, [item("new", ts=T0 - 10 * DAY)], [])
    eng.apply(start(location="applications", path=EXE, launchd_child=True))
    assert eng.apply(conn(ts=T0 + 1)).verdicts == ()                                       # 30 + 30


def test_a_daily_job_is_refreshed_before_it_expires():
    eng = Engine(R)
    got = []
    for day in range(10):
        got += eng.apply(Event(T0 + day * DAY, "gate_file", "gatefile:config.toml", {"change": "changed"})).verdicts
    assert [v.verdict for v in got] == ["would_alert"]


# --- warming ---------------------------------------------------------------------------------------------------------

def test_warmed_drops_the_warm_up_verdicts_and_keeps_the_evidence():
    eng = evidence.warmed(R, None, [], [start(location="downloads", ts=T0 - 100)])
    assert verdicts(eng.apply(conn(ts=T0))) == [(PROG, "would_alert", 80)]
    eng = evidence.warmed(R, None, [], [start(location="downloads", ts=T0 - 100), conn(ts=T0 - 50)])
    assert eng.apply(conn(remote="198.51.100.4:443", ts=T0)).verdicts == ()               # already reported


def test_warmed_applies_old_startup_events_before_the_window():
    old = [item("changed", program=OTHER, ts=T0 - 9 * DAY)]
    eng = evidence.warmed(only("started_by_startup"), None, old, [])
    assert eng.apply(start(path=EXE, launchd_child=True)).verdicts == ()
    assert subjects(eng.apply(start("program:code:bb", path=OTHER, launchd_child=True))) == ["program:code:bb"]
    # Old first, then the window: the window's change of the item is its state now.
    eng = evidence.warmed(only("started_by_startup"), {ITEM: T0 - 10 * DAY}, [item("new", ts=T0 - 10 * DAY)],
                          [item("changed", program=OTHER, ts=T0 - 100)])
    assert eng.apply(start(path=EXE, launchd_child=True)).verdicts == ()
    assert subjects(eng.apply(start("program:code:bb", path=OTHER, launchd_child=True, ts=T0 + 1))) == [
        "program:code:bb"]


def test_a_warm_up_from_each_items_newest_event_equals_one_engine():
    for unreadable_at in (T0 + 2 * DAY, T0 + 5 * DAY - 3600):            # before the window, and inside it
        stream = [item("new", ts=T0), item("changed", program=None, readable=False, ts=unreadable_at)]
        live = start(path=EXE, launchd_child=True, ts=T0 + 5 * DAY + 60)
        one = Engine(only("started_by_startup"))
        for ev in stream:
            one.apply(ev)
        at, cut = T0 + 5 * DAY, T0 + 5 * DAY - WINDOW
        old = [ev for ev in stream if ev.ts < cut][-1:]
        warm = evidence.warmed(only("started_by_startup"), {ITEM: T0}, old, [ev for ev in stream if cut <= ev.ts < at])
        assert warm.apply(live) == one.apply(live) == Applied((), ((PROG, "program"),))


def test_warmed_takes_the_state_of_the_older_startup_events_and_not_their_evidence():
    """After a step back the window's first event can be stamped earlier than an older startup event: no time passes
    between them, and the older event's points must still not count."""
    old = [item("new", ts=T0)]
    eng = evidence.warmed(R, {ITEM: T0}, old, [start(location="downloads", ts=T0 - 7200)])
    assert ITEM not in eng._windows and eng._item_program == {ITEM: join_key(EXE)}
    assert eng.apply(item("changed", program=OTHER, ts=T0 - 7100)).verdicts == ()        # 40 points, not 80
    assert verdicts(eng.apply(conn(ts=T0 - 7000))) == [(PROG, "would_alert", 80)]        # the window's own count
    eng = evidence.warmed(only("started_by_startup"), {ITEM: T0}, old, [])
    assert subjects(eng.apply(start(path=EXE, launchd_child=True, ts=T0 - 7200))) == [PROG]     # the state is there


def test_every_launchd_start_is_remembered_not_only_the_first():
    eng = Engine(only("started_by_startup"))
    eng.apply(start(path=EXE, launchd_child=True))
    eng.apply(start(path=EXE, launchd_child=True, ts=T0 + WINDOW - 1000))
    assert subjects(eng.apply(item("new", ts=T0 + WINDOW + 10))) == [PROG]               # the second start joins
    rule_set = make_rules(started_by_startup=30, new_destination=30)
    eng = Engine(rule_set)
    eng.apply(start(path=EXE, launchd_child=True))
    eng.apply(start(path=EXE, launchd_child=True, ts=T0 + 50_000))
    eng.apply(item("new", ts=T0 + 60_000))
    assert subjects(eng.apply(conn(ts=T0 + 100_000))) == [PROG]                          # dated from the second start


def test_a_late_join_never_makes_a_newer_fact_older():
    rule_set = make_rules(started_by_startup=30, new_destination=30)
    second = "startup:/Users/someone/Library/LaunchAgents/local.second.plist"
    eng = Engine(rule_set)
    eng.apply(start(path=EXE, launchd_child=True))                                        # remembered under EXE
    eng.apply(item("new", program=OTHER, subject=second, ts=T0 + 1000))
    eng.apply(start(path=OTHER, launchd_child=True, ts=T0 + 2000))                        # joined at once: T0 + 2000
    eng.apply(item("new", ts=T0 + 3000))                                                  # the older start joins late
    assert subjects(eng.apply(conn(ts=T0 + WINDOW + 500))) == [PROG]                      # still dated T0 + 2000


def test_verdicts_of_one_event_come_sorted_by_subject():
    eng = Engine(only("started_by_startup"))
    for subject in ("program:code:cc", "program:code:aa", "program:code:bb"):
        eng.apply(start(subject, path=EXE, launchd_child=True))
    assert subjects(eng.apply(item("new", ts=T0 + 1))) == ["program:code:aa", "program:code:bb", "program:code:cc"]


def test_one_item_event_costs_no_square_of_the_remembered_starts():
    eng = Engine(only("started_by_startup"))
    for n in range(20_000):
        eng.apply(start(f"program:exec:{n}.1.1", cls="unsigned", path=EXE, launchd_child=True, ts=T0 + n))
    began = time.perf_counter()
    a = eng.apply(item("new", ts=T0 + 20_000))
    assert len(a.verdicts) == 20_000 and time.perf_counter() - began < 2.0


# --- the implant, through the startup organ --------------------------------------------------------------------------

@pytest.fixture
def agent(tmp_path, monkeypatch):
    """A new local program that launchd starts from a user-writable folder, and its agent file. `write(data, ts)` writes
    the file, polls the organ and gives the item's event and all verdicts so far."""
    home = tmp_path / "home"
    folder, program = home / "Library" / "LaunchAgents", home / "bin" / "tool"
    path = folder / "a.plist"
    folder.mkdir(parents=True)
    program.parent.mkdir()
    program.write_bytes(b"")
    monkeypatch.setattr(startup, "FOLDERS", lambda home_dir: [(folder, "user-agent")])
    guard = safety.Guard(home)
    organ, eng, seen = startup.StartupOrgan(guard, {}), Engine(R), []

    def write(data, ts):
        path.write_bytes(data)
        (event,) = organ.poll(ts)
        seen.extend(eng.apply(event).verdicts)
        return event, [(v.subject, v.verdict, v.score, v.facts) for v in seen]

    seen.extend(eng.apply(start(location=guard.location_class(str(program)), path=str(program), launchd_child=True,
                                ts=T0)).verdicts)
    plain = plistlib.dumps({"Label": "local.tool", "Program": str(program), "RunAtLoad": True})
    return SimpleNamespace(write=write, plain=plain, subject=f"startup:{path}")


def test_the_implant_alerts_when_its_file_holds_a_comment_the_organ_reads(agent):
    event, seen = agent.write(agent.plain.replace(b"<dict>", b"<dict>\n\t<!-- a note -->", 1), T0 + 50)
    assert event.attrs["readable"] is True
    assert seen == [(PROG, "would_alert", 80, ("new_code", "started_by_startup", "user_writable_start"))]


@pytest.mark.parametrize("data", [
    lambda plain: plain.replace(b"<dict>", b"<dict>\n\t<!-- <key>a</key> -->", 1),         # a comment around an element
    lambda plain: plain.replace(b"\n", b"\r\n"),
    lambda plain: b"\0" + plain,
], ids=["a comment it does not read", "line ends of Windows", "not a plist"])
def test_the_implant_alerts_when_its_file_cannot_be_read(agent, data):
    event, seen = agent.write(data(agent.plain), T0 + 50)
    assert event.attrs["readable"] is False
    assert seen == [(agent.subject, "would_alert", 70, ("startup_new", "startup_unreadable"))]


def test_an_ordinary_change_of_an_item_the_organ_reads_is_no_more_than_that(agent):
    quiet = plistlib.dumps({"Label": "local.other", "Program": "/Applications/Other.app/Contents/MacOS/other"})
    event, seen = agent.write(quiet, T0 + 50)
    assert event.attrs["change"] == "new" and seen == []
    event, seen = agent.write(quiet.replace(b"local.other", b"local.renamed"), T0 + 50 + W)
    assert event.attrs["change"] == "changed" and event.attrs["readable"] is True and seen == []


# --- the implant, through the observer and the record ----------------------------------------------------------------

BASH = Identity("platform", "platform", "com.apple.bash", None)


class Cell:
    """The real observer, engine, record and startup organ over a stand-in home. Only what launchd starts is told by a
    stand-in for the executions organ; which script it is, by that organ's own function."""

    def __init__(self, root):
        self.home, self.record, self.now, self.started = root / "home", root / "sense", T0, []
        self.agents, self.bin = self.home / "Library" / "LaunchAgents", self.home / "bin"
        self.documents = self.home / "Documents"
        for folder in (self.agents, self.bin, self.documents):
            folder.mkdir(parents=True)
        self.record.mkdir(mode=0o700)
        self.item, self.implant = f"startup:{self.agents}/a.plist", self.bin / "implant"
        self.implant.write_bytes(b"")
        self.guard = safety.Guard(self.home)
        self.begin()
        self.observer.tick()                                   # the first look: nothing is there yet

    def begin(self):
        self.store = Store.open(self.record)
        organ = startup.StartupOrgan(self.guard, self.store.snapshot_get("startup"))
        clock = Clock(lambda: self.now, lambda: self.now, lambda: self.now)
        self.observer = Observer(self.record, self.store, {"executions": self, "startup": organ}, R, clock)

    def end(self):
        self.observer.save()
        self.store.close()

    def poll(self, now):
        started, self.started = self.started, []
        return started

    def snapshot(self):
        return {}

    def write(self, **values):
        (self.agents / "a.plist").write_bytes(plistlib.dumps({"Label": "local.tool", **values, "RunAtLoad": True}))

    def look(self, path=None, **attrs):
        """A minute later, after launchd has started the program at `path`: every verdict of the record. A replay gives
        the same ones."""
        self.now += 60
        if path is not None:
            values = {"path": str(path), "location": self.guard.location_class(str(path)), "launchd_child": True}
            self.started = [start(ts=self.now, **{**values, **attrs})]
        self.observer.tick()
        told = [Verdict(row["ts"], row["subject"], row["score"], row["verdict"], tuple(json.loads(row["facts"])))
                for row in self.store.verdicts(0, 2 ** 62)]
        engine = evidence.warmed(R, *self.store.warmup(T0, W))
        assert [v for ev in self.store.events(since=T0) for v in engine.apply(ev).verdicts] == told
        return [(v.subject, v.verdict, v.score, v.facts) for v in told]

    def run(self, *argv):
        """As `look`, after launchd has started a shell with these arguments."""
        ran = executions.recognise_script(BASH, argv[0], argv, "/", self.guard)
        told = {} if ran is None else {"script": ran.subject, "script_path": ran.path, "script_location": ran.location}
        return self.look(argv[0], cls="platform", **told)

    def connect(self, subject):
        """As `look`, after `subject` has reached an address."""
        self.started = [conn(subject, ts=self.now + 60)]
        return self.look()

    def rest(self, days):
        """As `look`, after so many days with a look every two hours, on which nothing happened."""
        for _ in range(12 * days):
            self.now += 7140
            told = self.look()
        return told

    def items(self):
        return [ev.attrs for ev in self.store.events(kinds=["startup_item"])]


@pytest.fixture
def cell(tmp_path, monkeypatch):
    monkeypatch.setattr(startup, "FOLDERS", lambda home_dir: [(home_dir / "Library" / "LaunchAgents", "user-agent")])
    cell = Cell(tmp_path)
    yield cell
    cell.end()


FAR = "./" * 200                                               # more names than one walk of the guard takes
ALERT = ("would_alert", 70, ("startup_new", "startup_unreadable"))
ACT = ("would_act", 110, ("startup_changed", "startup_new", "startup_unreadable"))
JOINED = (PROG, "would_alert", 80, ("new_code", "started_by_startup", "user_writable_start"))


def test_the_implant_alerts_when_its_program_is_behind_a_link_of_200_names(cell):
    (cell.bin / "start").symlink_to(FAR + "implant")
    cell.write(Program=str(cell.bin / "start"))
    assert cell.look(cell.implant) == cell.look() == [(cell.item, *ALERT)]                    # and told once


def test_the_implant_alerts_when_its_program_is_behind_a_link_into_documents(cell):
    implant = cell.implant.rename(cell.documents / "implant")
    (cell.bin / "start").symlink_to(implant)
    cell.write(Program=str(cell.bin / "start"))
    assert cell.look(implant) == cell.look() == [(cell.item, *ALERT)]


@pytest.mark.parametrize("item_first", [False, True], ids=["seen after its start", "seen before its start"])
def test_the_implant_directly_in_documents_is_joined_and_its_item_alerts(cell, item_first):
    implant = cell.implant.rename(cell.documents / "implant")
    cell.write(Program=str(implant))
    if item_first:
        assert cell.look() == [(cell.item, *ALERT)]
        assert cell.look(implant) == cell.look() == [(cell.item, *ALERT), JOINED]
    else:
        assert cell.look(implant) == cell.look() == [JOINED, (cell.item, *ALERT)]


def test_the_implant_named_through_documents_and_out_again_is_joined_and_its_item_alerts(cell):
    """The folded text is the path that the kernel reports."""
    cell.write(Program=f"{cell.documents}/../bin/implant")
    assert cell.look(cell.implant) == cell.look() == [JOINED, (cell.item, *ALERT)]


@pytest.fixture(params=["directly in Documents", "behind a link into Documents", "behind a link into Library",
                        "through Documents and out again"])
def hidden(request, cell):
    """A script that the guard does not follow, as an item names it, and the subject that its start gets: both organs
    keep the same text of it."""
    folder = {"behind a link into Library": cell.home / "Library" / "Application Support" / "Vendor",
              "through Documents and out again": cell.bin}.get(request.param, cell.documents)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "job.sh").write_text("true")
    named = f"{folder}/job.sh"
    if "link" in request.param:
        (cell.bin / "start.sh").symlink_to(named)
        named = f"{cell.bin}/start.sh"
    elif folder == cell.bin:
        named = f"{cell.documents}/../bin/job.sh"
    return named, f"script:path:{safety.canonical_hint(named)}"


def test_a_new_script_that_cannot_be_followed_is_joined_and_would_act_when_it_connects(cell, hidden):
    named, script = hidden
    cell.write(ProgramArguments=["/bin/sh", named])
    told = [(script, *JOINED[1:]), (cell.item, *ALERT)]
    assert cell.run("/bin/sh", named) == cell.look() == told
    assert cell.connect(script) == cell.look() == [
        *told, (script, "would_act", 110, ("new_code", "new_destination", "started_by_startup", "user_writable_start"))]


@pytest.mark.parametrize("restart", [False, True], ids=["one long run", "a restart before the last start"])
def test_a_script_there_for_days_that_cannot_be_followed_alerts_at_a_new_address(cell, hidden, restart):
    """What the script says may be new, too: the cell cannot read it there."""
    named, script = hidden
    cell.write(ProgramArguments=["/bin/sh", named])
    told = cell.run("/bin/sh", named)
    assert cell.rest(days=3) == told
    if restart:
        cell.end()
        cell.begin()
    assert cell.run("/bin/sh", named) == told
    assert cell.connect(script) == cell.look() == [
        *told, (script, "would_alert", 90, ("new_destination", "started_by_startup", "user_writable_start"))]
    assert len(cell.items()) == 1


def test_a_script_that_cannot_be_followed_alerts_when_it_first_starts_days_after_its_item(cell, hidden):
    """The agent file is written on one day, and launchd loads it at a login on another."""
    named, script = hidden
    cell.write(ProgramArguments=["/bin/sh", named])
    assert cell.look() == cell.rest(days=3) == [(cell.item, *ALERT)]
    assert cell.run("/bin/sh", named) == cell.look() == [(cell.item, *ALERT), (script, *JOINED[1:])]


# What an item can name so that the text is guarded and the kernel starts the implant all the same: it reports the
# implant's own path each time (measured with real processes).
SPELLINGS = {
    "a link inside a guarded folder": lambda cell: f"{cell.home}/Library/Application Support/x/start",
    "/.vol/<device>/<inode>": lambda cell: "/.vol/{0.st_dev}/{0.st_ino}".format(cell.implant.stat()),
    "/.resolve/<n>/... through a link": lambda cell: f"/.resolve/2{cell.bin}/start",
    "/Volumes/<the start volume>/...": lambda cell: f"/Volumes/Start{cell.implant}",
}


@pytest.mark.parametrize("spelling", list(SPELLINGS))
def test_the_implant_alerts_when_its_program_is_guarded_as_written_and_lies_elsewhere(cell, spelling):
    for folder in (cell.bin, cell.home / "Library" / "Application Support" / "x"):
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "start").symlink_to(cell.implant)
    cell.write(Program=SPELLINGS[spelling](cell))
    assert cell.look(cell.implant) == cell.look() == [(cell.item, *ALERT)]
    assert [(attrs["readable"], attrs["why"], attrs["followed"]) for attrs in cell.items()] == [(True, None, False)]


def test_the_implant_alerts_when_its_script_is_behind_a_link_of_200_names(cell):
    """Neither organ keeps a text of it: the item alerts, and nothing is joined with it."""
    (cell.bin / "job.sh").write_text("true")
    (cell.bin / "start.sh").symlink_to(FAR + "job.sh")
    cell.write(ProgramArguments=["/bin/sh", str(cell.bin / "start.sh")])
    assert cell.run("/bin/sh", str(cell.bin / "start.sh")) == cell.look() == [(cell.item, *ALERT)]


@pytest.mark.parametrize("down", [False, True], ids=["between two looks", "while the cell was down"])
def test_the_implant_alerts_when_the_link_comes_after_its_item(cell, down):
    """At the first look the item names a program that is not there. No byte of the item changes after that."""
    cell.write(Program=str(cell.bin / "start"))
    assert cell.look() == []
    if down:
        cell.end()
    (cell.bin / "start").symlink_to(FAR + "implant")
    if down:
        cell.begin()
    assert cell.look(cell.implant) == cell.look() == [(cell.item, *ACT)]
    assert [(attrs["change"], attrs["followed"]) for attrs in cell.items()] == [("new", True), ("changed", False)]


def test_a_program_that_does_not_exist_is_no_more_than_a_new_item(cell):
    cell.write(Program=str(cell.bin / "later"))
    assert cell.look() == cell.look() == []
    later = cell.implant.rename(cell.bin / "later")                                         # there now: as before
    assert cell.look(later) == [JOINED, (cell.item, "would_alert", 80, ("startup_changed", "startup_new"))]


@pytest.mark.parametrize("down", [False, True], ids=["between two looks", "while the cell was down"])
def test_a_script_that_does_not_exist_is_no_more_than_a_new_item(cell, down):
    """As a program: an installer may write its agent file first. The item names the script all along."""
    later = cell.bin / "later.sh"
    cell.write(ProgramArguments=["/bin/sh", str(later)])
    assert cell.look() == cell.look() == []
    if down:
        cell.end()
    later.write_text("true")
    if down:
        cell.begin()
    told = cell.run("/bin/sh", str(later))
    script, name = told[0][0], str(cell.guard.resolve(later))
    assert script.startswith("script:") and told == cell.look() == [
        (script, *JOINED[1:]), (cell.item, "would_alert", 80, ("startup_changed", "startup_new"))]
    assert [(attrs["change"], attrs["script"], attrs["inline"]) for attrs in cell.items()] == [
        ("new", name, False), ("changed", name, False)]


@pytest.mark.parametrize("command", [["/bin/sh", "-c", "exec /private/tmp/.h/implant"],
                                     ["/usr/bin/python3", "-c", "import implant"],
                                     ["/usr/bin/python3", "-m", "implant"]], ids=lambda command: " ".join(command[:2]))
def test_an_item_that_runs_inline_code_alerts_once_and_would_act_when_it_changes_soon(cell, command):
    cell.write(ProgramArguments=command)
    assert cell.look() == cell.look() == [(cell.item, *ALERT)]
    cell.end()
    cell.begin()                                                                          # a restart tells nothing new
    assert cell.look() == cell.look() == [(cell.item, *ALERT)] and len(cell.items()) == 1
    cell.write(ProgramArguments=[*command, "more"])
    assert cell.look() == cell.look() == [(cell.item, *ALERT), (cell.item, *ACT)]
    said = [(attrs["readable"], attrs["why"], attrs["inline"], attrs["followed"]) for attrs in cell.items()]
    assert said == [(True, None, True, True)] * 2


def test_an_item_the_cell_can_follow_never_counts_as_unreadable(cell):
    app = cell.home / "Applications" / "Tool.app" / "Contents" / "MacOS" / "tool"
    app.parent.mkdir(parents=True)
    app.write_bytes(b"")
    (cell.bin / "job.sh").write_text("true")
    (cell.bin / "start.sh").symlink_to("job.sh")
    (cell.bin / "start").symlink_to(cell.implant)
    for values in ({"Program": "/usr/bin/true"}, {"Program": str(cell.bin / "start")}, {"Program": str(app)},
                   {"Program": EXE}, {"ProgramArguments": ["/bin/sh", str(cell.bin / "start.sh")]}):
        cell.write(**values)
        (event,) = startup.StartupOrgan(cell.guard, {}).poll(T0)
        assert (event.attrs["readable"], event.attrs["why"], event.attrs["inline"]) == (True, None, False), values
        assert event.attrs["followed"] is True, values
        assert Engine(only("startup_unreadable")).apply(event) == Applied((), ((cell.item, "startup"),)), values
        assert Engine(R).apply(event).verdicts == (), values


# --- the property: the engine equals a naive reference ---------------------------------------------------------------

LOUD = ("downloads", "temporary", "user_writable", "volume", "unknown")
FIT = {"exec_start": ("program",), "connection": ("program", "script"), "startup_item": ("startup",),
       "signin": ("signin",), "gate_file": ("gatefile",)}


def _fits(subject, kinds):
    if not isinstance(subject, str):
        return None
    head, _, rest = subject.partition(":")
    return head if head in kinds and rest else None


def _one(key):
    return key.startswith("program:exec:") or key.startswith("dest:program:exec:")


class Reference:
    """Keeps every fact and every launchd start forever and evaluates every subject at every event."""

    def __init__(self, rule_set, seen=None):
        self.r = rule_set
        self.seen = set(seen or ())
        self.items = {}                 # startup subject -> join key
        self.history = []               # (subject, fact, time)
        self.starts = []                # (join key, subject, time)
        self.reported = {}
        self.clock = 0
        self.last = None

    def live(self, subject):
        latest = {}
        for s, f, t in self.history:
            if s == subject:
                latest[f] = max(latest.get(f, t), t)
        return {f for f, t in latest.items() if self.clock - t < self.r.window}

    def level(self, subject):
        value = score(frozenset(self.live(subject)), self.r)
        return 2 if value >= self.r.act_at else 1 if value >= self.r.alert_at else 0

    def apply(self, ev):
        a = ev.attrs
        head = _fits(ev.subject, FIT.get(ev.kind, ()))
        if head is None:
            return (), ()
        self.clock = 0 if self.last is None else self.clock + max(0, ev.ts - self.last)
        self.last = ev.ts
        for s in list(self.reported):
            self.reported[s] = min(self.reported[s], self.level(s))
        facts, keys = [], []

        def new(key):
            return _one(key) or key not in self.seen

        def touch(key, kind):
            if not _one(key):
                self.seen.add(key)
                keys.append((key, kind))

        subject, now = ev.subject, self.clock
        if ev.kind == "exec_start":
            cls = a.get("cls") if a.get("cls") in CLASSES else "unknown"
            loc = a.get("location") if a.get("location") in LOCATIONS else "unknown"
            script = a.get("script") if _fits(a.get("script"), ("script",)) else None
            exempt = a.get("self") is True
            if not exempt:
                if new(subject) and cls in ("platform", "team"):
                    facts.append((subject, "new_identity", now))
                if new(subject) and cls in ("local", "unsigned", "unknown"):
                    facts.append((subject, "new_code", now))
                if cls in ("local", "unsigned", "unknown") and loc in LOUD:
                    facts.append((subject, "user_writable_start", now))
            touch(subject, "program")
            if script:
                sloc = a.get("script_location") if a.get("script_location") in LOCATIONS else "unknown"
                if not exempt and new(script):
                    facts.append((script, "new_code", now))
                if not exempt and sloc in LOUD:
                    facts.append((script, "user_writable_start", now))
                touch(script, "script")
            text = a.get("script_path") if isinstance(a.get("script_path"), str) and a.get("script_path") \
                else a.get("path")
            if not exempt and a.get("launchd_child") is not False and isinstance(text, str) and text:
                key, target = join_key(text), script or subject
                if key in self.items.values():
                    facts.append((target, "started_by_startup", now))
                self.starts.append((key, target, now))
        elif ev.kind == "connection":
            touch(subject, head)
            if a.get("direction") not in ("in", "loopback"):
                if isinstance(a.get("remote"), str):
                    dest = f"dest:{subject}:{a.get('remote')}"
                    if new(dest):
                        facts.append((subject, "new_destination", now))
                    touch(dest, "dest")
                else:
                    facts.append((subject, "new_destination", now))
        elif ev.kind == "startup_item":
            if a.get("change") == "removed":
                self.items.pop(subject, None)
            else:
                facts.append((subject, "startup_new" if a.get("change") == "new" else "startup_changed", now))
                if a.get("readable") is not True or a.get("inline") is True or a.get("followed") is False:
                    facts.append((subject, "startup_unreadable", now))
                text = a.get("script") if isinstance(a.get("script"), str) and a.get("script") else a.get("program")
                if (a.get("readable") is True or a.get("followed") is False) and a.get("inline") is not True \
                        and isinstance(text, str) and text.startswith("/"):
                    self.items[subject] = join_key(text)
                else:
                    self.items.pop(subject, None)
                if subject in self.items:
                    for key, target, t in self.starts:
                        if key == self.items[subject] and now - t < self.r.window:
                            facts.append((target, "started_by_startup", t))
            touch(subject, "startup")
        elif ev.kind == "signin":
            if new(subject):
                facts.append((subject, "new_signin_source", now))
            touch(subject, "signin")
        else:
            facts.append((subject, "gate_file_changed", now))
            touch(subject, "gatefile")
        self.history += facts
        out = []
        for target in dict.fromkeys(s for s, _, _ in facts):
            lvl = self.level(target)
            if lvl > self.reported.get(target, 0):
                live = frozenset(self.live(target))
                out.append(Verdict(ev.ts, target, score(live, self.r), ("would_alert", "would_act")[lvl - 1],
                                   tuple(sorted(live))))
                self.reported[target] = lvl
        return tuple(sorted(out, key=lambda v: v.subject)), tuple(keys)


PROGS = ["program:code:aa", "program:code:bb", "program:team:T1:com.example.app", PY, "program:exec:1.2.3"]
SCRIPTS = [None, SCRIPT, "script:path:/tmp/x.sh", 7]
PATHS = [None, EXE, "/usr/bin/python3", "/System/Volumes/Data/applications/example.app/Contents/MacOS/EXAMPLE",
         "/Users/someone/Downloads/tool", 5]
SCRIPT_PATHS = [None, None, SCRIPT_PATH, "/tmp/x.sh", "relative.sh"]
ITEMS = [ITEM, "startup:/Library/LaunchDaemons/local.second.plist"]
REMOTES = ["203.0.113.9:443", "198.51.100.4:443", "[2001:db8::1]:443", None]
STEPS = st.sampled_from([0, 0, 1, 30, 3599, 3600, WINDOW // 2, WINDOW - 1, WINDOW, WINDOW + 1, W - 1, W, 2 * W])
BACK = st.sampled_from([-1, -60, -WINDOW // 2, -WINDOW, -3 * WINDOW])


def maybe(values):
    return st.sampled_from(values + ["absent"])


@st.composite
def fitting_event(draw, ts):
    kind = draw(st.sampled_from(["exec_start", "exec_start", "exec_start", "connection", "connection",
                                 "startup_item", "startup_item", "signin", "gate_file", "exec_end", "gap"]))
    pick = {}
    if kind == "exec_start":
        subject = draw(st.sampled_from(PROGS))
        pick = {"cls": maybe(list(CLASSES) + [None]), "location": maybe(list(LOCATIONS) + [None]),
                "path": maybe(PATHS), "launchd_child": maybe([True, True, False, None]), "script": maybe(SCRIPTS),
                "script_path": maybe(SCRIPT_PATHS), "script_location": maybe(list(LOCATIONS) + [None]),
                "self": maybe([False, False, False, True, 1])}
    elif kind == "connection":
        subject = draw(st.sampled_from(PROGS + [SCRIPT]))
        pick = {"remote": maybe(REMOTES), "direction": maybe(["out", "out", "in", "loopback", None])}
    elif kind == "startup_item":
        subject = draw(st.sampled_from(ITEMS))
        pick = {"change": maybe(["new", "changed", "removed", None]), "program": maybe(PATHS + ["relative"]),
                "script": maybe([None, None, SCRIPT_PATH, "relative.py"]), "readable": maybe([True, True, False, None]),
                "inline": maybe([False, False, True]), "followed": maybe([True, True, False, None])}
    elif kind == "signin":
        subject = draw(st.sampled_from(["signin:someone@192.0.2.7", "signin:someone@local"]))
    elif kind == "gate_file":
        subject = draw(st.sampled_from(["gatefile:config.toml", "gatefile:package"]))
    else:
        subject = draw(st.sampled_from(PROGS + ["organ:observer"]))
    attrs = {}
    for name, strategy in pick.items():
        value = draw(strategy)
        if value != "absent":
            attrs[name] = value
    return Event(ts, kind, subject, attrs)


@st.composite
def streams(draw, backward=True, max_size=40):
    ts, out = T0, []
    for _ in range(draw(st.integers(0, max_size))):
        ts += draw(BACK) if backward and draw(st.integers(0, 9)) == 0 else draw(STEPS)
        out.append(draw(fitting_event(ts)))
    return out


RULE_SETS = [R, FIRST, make_rules(alert_at=1, act_at=40, **dict(R.weights)),
             make_rules(alert_at=30, act_at=60, window=3600, **dict(R.weights))]


NOT_FOLLOWED = item("new", readable=False, why="unfollowed:guarded", followed=False)
STARTED = start(path=EXE, launchd_child=True, location="downloads", ts=T0 + 1)          # 80, when it is joined


@settings(max_examples=300, deadline=None)
@given(streams(), st.sampled_from(RULE_SETS), st.sampled_from([None, {PROG: 1, SCRIPT: 1, ITEM: 1}]))
@example([NOT_FOLLOWED, STARTED], R, None)
@example([item("new", inline=True, readable=False, followed=False), STARTED], R, None)
def test_engine_equals_a_naive_reference(stream, rule_set, seen):
    eng, ref = Engine(rule_set, seen), Reference(rule_set, seen)
    for ev in stream:
        applied = eng.apply(ev)
        expected_verdicts, expected_keys = ref.apply(ev)
        assert applied.verdicts == expected_verdicts, ev
        assert applied.keys == expected_keys, ev


def restarted(stream, rule_set, k):
    """A start at `at`, the time of the k-th event, fed what the record's `warmup(at, window)` gives: the keys first
    seen before `at - window`, for each startup subject its newest event before `at - window`, and every event in
    `[at - window, at)`. Then fed the rest, it returns exactly what one engine fed everything returns. That is the
    result."""
    at = stream[k].ts
    cut = at - rule_set.window
    one = Engine(rule_set)
    applied = [one.apply(ev) for ev in stream]
    old = [i for i in range(k) if stream[i].ts < cut]
    seen = {key: stream[i].ts for i in old for key, _ in applied[i].keys}
    newest = {}
    for i in old:
        if stream[i].kind == "startup_item":
            newest[stream[i].subject] = i
    warm = evidence.warmed(rule_set, seen, [stream[i] for i in sorted(newest.values())],
                           [stream[i] for i in range(k) if cut <= stream[i].ts < at])
    for ev, expected in zip(stream[k:], applied[k:]):
        assert warm.apply(ev) == expected, ev
    return applied


@settings(max_examples=200, deadline=None)
@given(streams(backward=False, max_size=60), st.sampled_from(RULE_SETS), st.data())
def test_a_warmed_engine_gives_what_one_engine_gives(stream, rule_set, data):
    starts = [k for k in range(len(stream)) if k == 0 or stream[k - 1].ts < stream[k].ts]
    if starts:
        restarted(stream, rule_set, data.draw(st.sampled_from(starts)))


@pytest.mark.parametrize("lost", [{"program": None, "readable": False},
                                  {"readable": False, "why": "unfollowed:guarded", "followed": False},
                                  {"followed": False}, {"program": "/bin/sh", "inline": True},
                                  {"program": "/bin/sh", "inline": True, "readable": False, "followed": False}],
                         ids=["not read", "not followed", "not followed, taken at its word", "inline",
                              "inline and not followed"])
def test_replay_equals_live_for_an_item_that_cannot_be_read(lost):
    """Each level comes once, wherever the engine was started anew, and again when its evidence has left the window. An
    item that is new, could not be read and then changes in any way stands at 110 for as long."""
    hour = 3600
    stream = [item("new", ts=T0, **lost), item("changed", ts=T0 + hour), item("changed", ts=T0 + 2 * hour, **lost),
              item("removed", ts=T0 + 20 * hour, **lost), item("new", ts=T0 + 24 * hour, **lost),
              item("changed", ts=T0 + 26 * hour, **lost), item("changed", ts=T0 + 60 * hour, **lost),
              item("changed", ts=T0 + 90 * hour)]
    for k in range(len(stream)):
        applied = restarted(stream, R, k)
    assert [(n, v.verdict, v.score) for n, a in enumerate(applied) for v in a.verdicts] == [
        (0, "would_alert", 70), (1, "would_act", 110), (6, "would_alert", 70)]


def test_replay_equals_live_for_a_script_that_was_not_followed():
    """Wherever the engine is started anew, it knows what the item starts: from the item's one event, even when that has
    left the window."""
    hour, days = 3600, 72 * 3600
    ran = {"subject": SH, "path": "/bin/sh", "location": "unknown", "launchd_child": True}
    stream = [item("new", program="/bin/sh", script=SCRIPT_PATH, readable=False, why="unfollowed:guarded",
                   followed=False),
              run_script(ts=T0 + hour, **ran), run_script(ts=T0 + days, **ran), conn(SCRIPT, ts=T0 + days + hour)]
    for k in range(len(stream)):
        applied = restarted(stream, R, k)
    assert [(n, v.subject, v.verdict, v.score) for n, a in enumerate(applied) for v in a.verdicts] == [
        (0, ITEM, "would_alert", 70), (1, SCRIPT, "would_alert", 80), (3, SCRIPT, "would_alert", 90)]


@settings(max_examples=200, deadline=None)
@given(st.lists(st.builds(Event, st.integers(T0 - W, T0 + 4 * W), st.sampled_from(sorted(FIT) + ["gap"]),
                          st.sampled_from(PROGS + ITEMS + [SCRIPT, "", "nocolon", "program:", "signin:a@b"]),
                          st.dictionaries(st.sampled_from(["cls", "location", "script", "script_location",
                                                           "launchd_child", "path", "script_path", "self", "remote",
                                                           "direction", "change", "program", "readable", "inline",
                                                           "followed", "x"]),
                                          st.one_of(st.none(), st.booleans(), st.integers(-3, 3), st.text(max_size=6),
                                                    st.lists(st.text(max_size=3), max_size=2)), max_size=8)),
                max_size=40))
def test_engine_never_raises_on_odd_attributes(evs):
    eng = Engine(R)
    for ev in evs:
        for v in eng.apply(ev).verdicts:
            assert v.score == score(frozenset(v.facts), R) >= R.alert_at
