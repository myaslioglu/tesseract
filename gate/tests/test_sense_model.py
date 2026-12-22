import copy
import dataclasses
import pickle

import pytest

from tesseract_gate import sense
from tesseract_gate.sense.model import CLASSES, EVENT_KINDS, LOCATIONS, Event, ExecKey, Identity, ScriptRef


def test_constants():
    assert (sense.RETAIN_DAYS, sense.WINDOW, sense.BASELINE_DAYS, sense.BUDGET) == (30, 86_400, 3, 0.02)
    assert sense.INTERVALS == {"executions": 2, "connections": 15, "startup": 60, "self": 300, "signins": 600}


def test_exec_key_text():
    assert str(ExecKey(7, 1_700_000_000_000_000, 3)) == "7.1700000000000000.3"


def test_identity_subjects():
    k = ExecKey(7, 1_700_000_000_000_000, 3)
    assert Identity("platform", "platform", "com.apple.ls", "aa").subject(k) == "program:platform:com.apple.ls"
    assert Identity("team", "ABCDE12345", "com.x.app", "bb").subject(k) == "program:team:ABCDE12345:com.x.app"
    assert Identity("local", None, "com.apple.zsh", "cc").subject(k) == "program:code:cc"       # a borrowed identifier names nothing
    assert Identity("unsigned", None, None, None).subject(k) == "program:exec:7.1700000000000000.3"
    assert Identity("platform", "platform", None, "aa").subject(k) == "program:exec:7.1700000000000000.3"   # no identifier: named by the execution
    assert Identity("team", None, "com.x.app", "bb").subject(k) == "program:exec:7.1700000000000000.3"      # no team: named by the execution
    assert Identity.unknown().subject(k) == "program:exec:7.1700000000000000.3"


def test_identity_falls_back_to_narrower_names():
    k = ExecKey(1, 2, 3)
    assert Identity("unsigned", None, "x", "dd").subject(k) == "program:code:dd"
    assert Identity("local", None, "x", None).subject(k) == "program:exec:1.2.3"
    assert Identity("unknown", None, "com.apple.ls", "ee").subject(k) == "program:exec:1.2.3"
    assert Identity.unknown().cls == "unknown" and "unknown" in CLASSES
    with pytest.raises(ValueError):
        Identity("trusted", None, None, None)


def test_script_subjects():
    assert ScriptRef("/a/b.py", "ab" * 32, "name").subject() == "script:sha256:" + "ab" * 32
    assert ScriptRef("/a/b.py", None, "identifier").subject() == "script:path:/a/b.py"
    with pytest.raises(ValueError):
        ScriptRef("/a/b.py", None, "guess")


def test_locations_name_the_missing_and_the_mounted():
    assert LOCATIONS == ("system", "applications", "package_store", "downloads", "temporary", "user_writable", "volume",
                         "other", "unknown")


def test_event_attrs_are_checked():
    for bad in (["a"], "a=b", None, {"a": {"b": 1}}, {"a": b"x"}, {"a": 1.5}, {"a": ["x", 1]}, {"a": ("x",)}, {1: "x"},
                {"a": "bad\udcff"}, {"a": ["ok", "\ud800"]}, {"\ud800": "x"}):
        with pytest.raises(ValueError):
            Event(1, "exec_start", "program:code:aa", bad)
    with pytest.raises(ValueError):
        Event(1, "exec_start", "program:path:\udcff", {})
    with pytest.raises(ValueError):
        Event(1, "exec_begin", "program:code:aa", {})
    e = Event(1, "exec_start", "program:code:aa", {"s": "x", "n": 2, "b": True, "z": None, "l": ["a", "b"]})
    assert dict(e.attrs) == {"s": "x", "n": 2, "b": True, "z": None, "l": ["a", "b"]}
    assert "organ_failure" in EVENT_KINDS


def test_the_kinds_of_events():
    assert EVENT_KINDS == ("exec_start", "exec_end", "connection", "startup_item", "signin", "gate_file", "organ_failure",
                           "gap", "clock_back", "clock_set", "pace")
    assert dict(Event(1, "clock_set", "observer", {"by": 86_401}).attrs) == {"by": 86_401}
    assert dict(Event(1, "pace", "observer", {"stretch": 2}).attrs) == {"stretch": 2}


def test_event_attrs_are_a_copy():
    source = {"l": ["a"]}
    e = Event(1, "gap", "self", source)
    source["l"].append("b")
    source["x"] = "y"
    assert dict(e.attrs) == {"l": ["a"]}
    with pytest.raises(TypeError):
        e.attrs["x"] = "y"


def test_event_can_be_copied_and_pickled():
    e = Event(1, "gap", "self", {"l": ["a"], "n": 1})
    assert copy.deepcopy(e) == e and pickle.loads(pickle.dumps(e)) == e
    assert dataclasses.asdict(e)["attrs"] == {"l": ["a"], "n": 1}


def test_stored_text_is_cut_to_a_bound():
    from tesseract_gate.sense.model import MAX_TEXT
    assert MAX_TEXT == 4096
    long = "p" * (MAX_TEXT + 500)
    exact = "q" * MAX_TEXT
    e = Event(1, "exec_start", "program:path:" + long, {"v": long, "l": ["ok", long], "x": exact, "y": [exact]})
    assert e.subject == ("program:path:" + long)[:MAX_TEXT]
    assert e.attrs["v"] == long[:MAX_TEXT] and e.attrs["l"] == ["ok", long[:MAX_TEXT]]
    assert e.attrs["x"] == exact and e.attrs["y"] == [exact]
    huge = Event(1, "gap", "self", {"v": "z" * 1_000_000})          # never raises for long text
    assert len(huge.attrs["v"]) == MAX_TEXT
