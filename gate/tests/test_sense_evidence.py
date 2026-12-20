"""Evidence on subjects: facts from events, the window, scores and draft verdicts. Pure: no file, no clock."""

import ast
import json
import time
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from tesseract_gate.sense import WINDOW, evidence, rules
from tesseract_gate.sense.evidence import Applied, Engine, Verdict, score
from tesseract_gate.sense.model import EVENT_KINDS, FACTS, Event

R = rules.load(None)
T0 = 1_800_000_000
PROG = "program:code:aa"
ITEM = "startup:/Users/someone/Library/LaunchAgents/local.example.plist"
EXE = "/Applications/Example.app/Contents/MacOS/example"


def make_rules(alert_at=60, act_at=100, **weights):
    full = {fact: 0 for fact in FACTS}
    full.update(weights)
    return rules.parse(json.dumps({"v": 1, "alert_at": alert_at, "act_at": act_at, "weights": full}).encode())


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


def item(change, program=EXE, subject=ITEM, ts=T0):
    return Event(ts, "startup_item", subject, {"change": change, "scope": "user", "readable": True,
                                               "label": "local.example", "program": program})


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
        ("signin:someone@192.0.2.7", "would_alert", 60)]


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


def test_a_seeded_program_joins():
    eng = Engine(only("started_by_startup"), programs={evidence.join_key(EXE): ITEM})
    assert verdicts(eng.apply(start(path=EXE, launchd_child=True))) == [(PROG, "would_alert", 60)]


def test_a_removed_startup_item_no_longer_joins():
    eng = Engine(only("started_by_startup"))
    eng.apply(item("new"))
    eng.apply(item("removed", program=None))
    assert eng.apply(start(path=EXE, launchd_child=True)).verdicts == ()
    eng = Engine(only("started_by_startup"), programs={evidence.join_key(EXE): ITEM})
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
    script = "script:sha256:" + "ab" * 32
    eng = Engine(make_rules(alert_at=50, act_at=100, new_code=20, user_writable_start=30))
    a = eng.apply(start(cls="platform", subject="program:platform:com.example.python", location="system",
                        script=script, script_location="downloads"))
    assert verdicts(a) == [(script, "would_alert", 50)]
    assert ("program:platform:com.example.python", "program") in a.keys and (script, "script") in a.keys
    eng = Engine(make_rules(alert_at=50, act_at=100, new_code=20, user_writable_start=30), seen={script: 1})
    assert eng.apply(start(script=script, script_location="applications")).verdicts == ()


# --- sign-ins and the gate's own files -------------------------------------------------------------------------------

def test_signin_and_gate_file_facts_stay_on_their_own_subjects():
    eng = Engine(R)
    assert eng.apply(start(location="downloads")).verdicts == ()                            # 50
    s = eng.apply(Event(T0 + 1, "signin", "signin:someone@192.0.2.7", {"tty": "ttys001"}))
    g = eng.apply(Event(T0 + 2, "gate_file", "gatefile:config.json", {"change": "changed"}))
    assert verdicts(s) == [("signin:someone@192.0.2.7", "would_alert", 60)]
    assert verdicts(g) == [("gatefile:config.json", "would_alert", 60)]
    assert s.keys == (("signin:someone@192.0.2.7", "signin"),) and g.keys == (("gatefile:config.json", "gatefile"),)
    assert verdicts(eng.apply(conn(ts=T0 + 3))) == [(PROG, "would_alert", 80)]


def test_a_known_signin_source_is_quiet_and_a_gate_file_is_always_counted():
    eng = Engine(R, seen={"signin:someone@192.0.2.7": 1, "gatefile:config.json": 1})
    assert eng.apply(Event(T0, "signin", "signin:someone@192.0.2.7", {})).verdicts == ()
    assert verdicts(eng.apply(Event(T0, "gate_file", "gatefile:config.json", {"change": "removed"}))) == [
        ("gatefile:config.json", "would_alert", 60)]


# --- the window and the levels ---------------------------------------------------------------------------------------

def test_a_fact_leaves_the_window_after_24_hours():
    eng = Engine(R)
    eng.apply(start(location="downloads"))
    assert verdicts(eng.apply(conn(ts=T0 + WINDOW - 1))) == [(PROG, "would_alert", 80)]
    eng = Engine(R)
    eng.apply(start(location="downloads"))
    assert eng.apply(conn(ts=T0 + WINDOW)).verdicts == ()                                   # 30 only


def test_a_fact_observed_again_restarts_its_window():
    eng = Engine(make_rules(user_writable_start=30, new_destination=30))
    eng.apply(start(location="downloads"))
    eng.apply(start(location="downloads", ts=T0 + 1000))
    assert verdicts(eng.apply(conn(ts=T0 + WINDOW + 500))) == [(PROG, "would_alert", 60)]


def test_a_level_is_reported_once_until_it_drops():
    eng = Engine(R)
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
                      ("unsigned", "new_code")):
        (v,) = Engine(make_rules(alert_at=1, act_at=1000, **dict(R.weights))).apply(start(cls=cls)).verdicts
        assert v.facts == (fact,)
    assert Engine(make_rules(alert_at=1, act_at=1000, **dict(R.weights))).apply(start(cls="unknown")).verdicts == ()


def test_an_execution_key_is_never_remembered():
    subject = "program:exec:4242.1700000000000000.1"
    eng = Engine(only("new_code"))
    a = eng.apply(start(subject, cls="unsigned"))
    assert verdicts(a) == [(subject, "would_alert", 60)] and a.keys == ()
    assert verdicts(eng.apply(start(subject, cls="unsigned", ts=T0 + WINDOW))) == [(subject, "would_alert", 60)]
    c = eng.apply(conn(subject))
    assert c.keys == ()


# --- events without facts and malformed events -----------------------------------------------------------------------

@pytest.mark.parametrize("kind", ["exec_end", "organ_failure", "gap", "clock_back"])
def test_other_kinds_give_nothing(kind):
    assert Engine(R).apply(Event(T0, kind, PROG, {})) == Applied((), ())


@pytest.mark.parametrize("subject", ["", "program:", "nocolon", "startup:/x", "script:sha256:ab"])
def test_an_unusable_subject_gives_nothing(subject):
    assert Engine(R).apply(start(subject, location="downloads")) == Applied((), ())


def test_something_that_is_not_an_event_gives_nothing():
    eng = Engine(R)
    for thing in (None, 5, "exec_start", object()):
        assert eng.apply(thing) == Applied((), ())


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
    eng.apply(conn(ts=T0 + 60 * 2000 + 2 * WINDOW))
    assert len(eng._windows) <= 2
    assert eng._applied == {PROG, f"dest:{PROG}:203.0.113.9:443"}


# --- the property ----------------------------------------------------------------------------------------------------

VALUES = st.one_of(st.none(), st.booleans(), st.integers(-3, 3), st.text(max_size=6),
                   st.lists(st.text(max_size=3), max_size=2),
                   st.sampled_from(["local", "unsigned", "platform", "team", "unknown", "downloads", "volume",
                                    "applications", "out", "in", "loopback", "new", "changed", "removed", EXE,
                                    "/System/Volumes/Data/Applications/Example.app/Contents/MacOS/example",
                                    "script:sha256:ab", "script:path:/tmp/x.py", "203.0.113.9:443"]))
ATTRS = st.dictionaries(st.sampled_from(["cls", "location", "script", "script_location", "launchd_child", "path",
                                         "remote", "direction", "change", "program", "x"]), VALUES, max_size=8)
SUBJECTS = st.sampled_from(["program:code:aa", "program:code:bb", "program:exec:1.2.3", "program:", "script:x",
                            ITEM, "startup:", "signin:a@192.0.2.1", "gatefile:config.json", "", "nocolon",
                            "dest:program:code:aa:203.0.113.9:443"])


@st.composite
def events(draw):
    ts = draw(st.integers(T0 - WINDOW, T0 + 4 * WINDOW))
    kind = draw(st.sampled_from(EVENT_KINDS))
    return Event(ts, kind, draw(SUBJECTS), draw(ATTRS))


@settings(max_examples=300)
@given(st.lists(events(), max_size=40), st.sampled_from([R, make_rules(alert_at=1, act_at=40, **dict(R.weights))]))
def test_engine_never_raises_and_scores_are_sums(evs, rule_set):
    eng = Engine(rule_set, seen={"program:code:bb": 1}, programs={evidence.join_key(EXE): ITEM})
    for ev in evs:                                       # unsorted on purpose: the clock may run backward
        applied = eng.apply(ev)
        assert isinstance(applied, Applied)
        for v in applied.verdicts:
            assert v.score == score(frozenset(v.facts), rule_set) >= rule_set.alert_at
            assert v.verdict == ("would_act" if v.score >= rule_set.act_at else "would_alert")
            assert list(v.facts) == sorted(set(v.facts)) and v.ts == ev.ts
        assert len({v.subject for v in applied.verdicts}) == len(applied.verdicts)
        for key, kind in applied.keys:
            assert kind in ("program", "script", "startup", "signin", "gatefile", "dest")
            assert not key.startswith("program:exec:") and not key.startswith("dest:program:exec:")
            assert kind == "dest" or key.split(":", 1)[0] == kind
