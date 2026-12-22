"""The draft rule set: parsing, the shipped default, the local override. Files live only under tmp_path."""

import contextlib
import hashlib
import json
import os
import signal

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from tesseract_gate.sense import WINDOW, rules
from tesseract_gate.sense.model import FACTS

DEFAULT_WEIGHTS = {"new_identity": 10, "new_code": 20, "user_writable_start": 30, "new_destination": 30,
                   "startup_new": 40, "startup_changed": 40, "startup_unreadable": 30, "started_by_startup": 30,
                   "new_signin_source": 70, "gate_file_changed": 70}


def default_obj():
    return {"v": 1, "alert_at": 70, "act_at": 100, "window": 90_000, "weights": dict(DEFAULT_WEIGHTS)}


def encode(obj):
    return json.dumps(obj).encode("utf-8")


class Hung(AssertionError):
    """Not an OSError (as TimeoutError is), so code that turns OSError into ValueError cannot swallow it."""


@contextlib.contextmanager
def alarm(seconds=5):
    """Fail the test instead of hanging when something blocks."""
    def fired(signum, frame):
        raise Hung("the alarm fired: something hung")

    previous = signal.signal(signal.SIGALRM, fired)
    signal.alarm(seconds)
    try:
        yield
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)


def test_rules_shipped_default():
    r = rules.load(None)
    assert len(r.id) == 64 and all(c in "0123456789abcdef" for c in r.id)
    assert (r.alert_at, r.act_at, r.window) == (70, 100, 90_000)
    assert dict(r.weights) == DEFAULT_WEIGHTS
    assert set(r.weights) == set(FACTS)
    assert rules.parse(encode(default_obj())) == r


def test_an_item_that_cannot_be_read_alerts_alone_under_the_shipped_weights():
    r = rules.load(None)
    for fact in ("startup_new", "startup_changed"):
        assert r.weights[fact] < r.alert_at <= r.weights[fact] + r.weights["startup_unreadable"] < r.act_at


def test_a_rule_file_without_the_new_weight_is_refused_as_any_that_lacks_one(tmp_path):
    """Nothing is guessed for it: the observer then says so and runs with the packaged rules."""
    obj = default_obj()
    del obj["weights"]["startup_unreadable"]
    (tmp_path / "rules.json").write_bytes(encode(obj))
    for load in (lambda: rules.load(tmp_path), lambda: rules.load_path(tmp_path / "rules.json")):
        with pytest.raises(ValueError, match="weights must name exactly the facts"):
            load()


def test_rules_id_is_the_sha256_of_the_canonical_json():
    r = rules.parse(encode(default_obj()))
    canonical = json.dumps(default_obj(), sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    assert r.id == hashlib.sha256(canonical).hexdigest()


def test_rules_id_ignores_spacing_and_key_order_but_not_values():
    spaced = json.dumps(default_obj(), indent=4).encode("utf-8")
    obj = default_obj()
    reordered = json.dumps({"weights": dict(reversed(list(obj["weights"].items()))), "act_at": 100, "v": 1,
                            "window": 90_000, "alert_at": 70}).encode("utf-8")
    assert rules.parse(spaced).id == rules.parse(reordered).id == rules.parse(encode(obj)).id
    obj["weights"]["new_code"] = 21
    assert rules.parse(encode(obj)).id != rules.parse(spaced).id


def test_rules_are_frozen():
    r = rules.load(None)
    with pytest.raises(Exception):
        r.alert_at = 1
    with pytest.raises(TypeError):
        r.weights["new_code"] = 0


def _changed(change):
    obj = default_obj()
    if change == "duplicate_key":
        text = encode(obj).decode()
        return text.replace('"new_code": 20', '"new_code": 20, "new_code": 0').encode()
    if change == "duplicate_top_key":
        return encode(obj)[:-1] + b', "alert_at": 61}'
    if change == "unknown_fact":
        obj["weights"]["new_thing"] = 5
    elif change == "missing_fact":
        del obj["weights"]["gate_file_changed"]
    elif change == "alert_not_below_act":
        obj["alert_at"] = obj["act_at"]
    elif change == "alert_above_act":
        obj["alert_at"] = 101
    elif change == "alert_zero":
        obj["alert_at"] = 0
    elif change == "negative_weight":
        obj["weights"]["new_code"] = -1
    elif change == "weight_too_large":
        obj["weights"]["new_code"] = 1001
    elif change == "weight_true":
        obj["weights"]["new_code"] = True
    elif change == "weight_float":
        obj["weights"]["new_code"] = 1.0
    elif change == "weight_text":
        obj["weights"]["new_code"] = "20"
    elif change == "extra_key":
        obj["comment"] = "x"
    elif change == "missing_key":
        del obj["act_at"]
    elif change == "v2":
        obj["v"] = 2
    elif change == "v_true":
        obj["v"] = True
    elif change == "act_true":
        obj["alert_at"], obj["act_at"] = 0, True
    elif change == "alert_float":
        obj["alert_at"] = 60.0
    elif change == "alert_true":
        obj["alert_at"] = True
    elif change == "window_short":
        obj["window"] = 3599
    elif change == "window_long":
        obj["window"] = 2_592_001
    elif change == "window_true":
        obj["window"] = True
    elif change == "window_float":
        obj["window"] = 90_000.0
    elif change == "window_text":
        obj["window"] = "90000"
    elif change == "window_null":
        obj["window"] = None
    elif change == "weights_not_object":
        obj["weights"] = list(obj["weights"].items())
    elif change == "not_object":
        return encode([obj])
    elif change == "nan":
        return encode(obj).replace(b'"new_code": 20', b'"new_code": NaN')
    elif change == "infinity":
        return encode(obj).replace(b'"new_code": 20', b'"new_code": Infinity')
    elif change == "not_utf8":
        return encode(obj).replace(b'"v"', b'"v\xff"')
    elif change == "utf16":
        return json.dumps(obj).encode("utf-16")
    elif change == "deep":
        return b"[" * 30_000 + b"]" * 30_000             # 60,000 bytes: under the size limit
    elif change == "oversized":
        return encode(obj) + b" " * (65_537 - len(encode(obj)))     # valid rules, one byte too many
    elif change == "empty":
        return b""
    return encode(obj)


@pytest.mark.parametrize("change", ["duplicate_key", "unknown_fact", "missing_fact", "alert_not_below_act",
                                    "negative_weight", "extra_key", "v2"])
def test_rules_parse_rejects(change):
    with pytest.raises(ValueError):
        rules.parse(_changed(change))


@pytest.mark.parametrize("change", ["duplicate_top_key", "alert_above_act", "alert_zero", "weight_too_large",
                                    "weight_true", "weight_float", "weight_text", "missing_key", "v_true", "act_true",
                                    "alert_float", "alert_true", "window_short", "window_long", "window_true",
                                    "window_float", "window_text", "window_null", "weights_not_object", "not_object",
                                    "nan", "infinity", "not_utf8", "utf16", "deep", "oversized", "empty"])
def test_rules_parse_rejects_more(change):
    with pytest.raises(ValueError):
        rules.parse(_changed(change))


def test_rules_parse_accepts_the_edges():
    obj = default_obj()
    obj["weights"] = {fact: 0 for fact in FACTS}
    obj["weights"]["new_code"] = 1000
    obj["alert_at"], obj["act_at"] = 1, 2
    r = rules.parse(encode(obj))
    assert r.weights["new_code"] == 1000 and (r.alert_at, r.act_at) == (1, 2)
    assert rules.parse(encode(default_obj()) + b" " * (65_536 - len(encode(default_obj())))).alert_at == 70
    for window in (3600, 2_592_000):
        obj["window"] = window
        assert rules.parse(encode(obj)).window == window


def test_a_recursion_error_never_escapes(monkeypatch):
    def deep(*args, **kwargs):
        raise RecursionError("maximum recursion depth exceeded")

    monkeypatch.setattr(rules.json, "loads", deep)
    with pytest.raises(ValueError):
        rules.parse(encode(default_obj()))


def test_the_window_defaults_to_one_day_and_the_id_covers_it():
    obj = default_obj()
    del obj["window"]
    without = rules.parse(encode(obj))
    assert without.window == WINDOW
    obj["window"] = WINDOW
    assert rules.parse(encode(obj)).id == without.id                    # the same rule set, the same id
    obj["window"] = WINDOW + 1
    assert rules.parse(encode(obj)).id != without.id


@settings(deadline=None)
@given(st.binary(max_size=4096))
def test_rules_parse_raises_only_value_error(data):
    try:
        rules.parse(data)
    except ValueError:
        pass


@settings(deadline=None)
@given(st.recursive(st.none() | st.booleans() | st.integers() | st.floats() | st.text(),
                    lambda inner: st.lists(inner) | st.dictionaries(st.text(), inner), max_leaves=30))
def test_rules_parse_raises_only_value_error_on_json(obj):
    try:
        rules.parse(json.dumps(obj).encode("utf-8"))
    except ValueError:
        pass


# --- load ------------------------------------------------------------------------------------------------------------

def test_local_rules_override_the_default(tmp_path):
    assert rules.load(tmp_path) == rules.load(None)
    obj = default_obj()
    obj["alert_at"] = 80
    (tmp_path / "rules.json").write_bytes(encode(obj))
    local = rules.load(tmp_path)
    assert local.alert_at == 80 and local.id != rules.load(None).id
    assert rules.load(str(tmp_path)) == local


def test_a_missing_folder_means_the_default(tmp_path):
    assert rules.load(tmp_path / "absent") == rules.load(None)


def test_the_rules_know_whether_they_are_the_owners(tmp_path):
    """Two sets with the same content are the same rules, whoever wrote them; the pages say whose file is in use."""
    shipped = rules.load(tmp_path)
    (tmp_path / "rules.json").write_bytes(rules._packaged())
    owners = rules.load(tmp_path)
    assert (shipped.own, owners.own, rules.load(None).own) == (False, True, False)
    assert shipped == owners == rules.load(None)


def test_load_does_not_follow_a_link(tmp_path):
    target = tmp_path / "elsewhere.json"
    target.write_bytes(encode(default_obj()))
    (tmp_path / "rules.json").symlink_to(target)
    with pytest.raises(ValueError):
        rules.load(tmp_path)


def test_load_refuses_a_dangling_link(tmp_path):
    (tmp_path / "rules.json").symlink_to(tmp_path / "nowhere.json")
    with pytest.raises(ValueError):
        rules.load(tmp_path)


def test_load_does_not_read_a_fifo(tmp_path, monkeypatch):
    os.mkfifo(tmp_path / "rules.json")

    def no_read(fd, n):
        raise AssertionError("load read from a FIFO")

    monkeypatch.setattr(rules.os, "read", no_read)
    with alarm(5), pytest.raises(ValueError):
        rules.load(tmp_path)


def test_load_refuses_a_folder(tmp_path):
    (tmp_path / "rules.json").mkdir()
    with pytest.raises(ValueError):
        rules.load(tmp_path)


def test_load_refuses_an_oversized_file(tmp_path):
    (tmp_path / "rules.json").write_bytes(encode(default_obj()) + b" " * 65_536)
    with pytest.raises(ValueError):
        rules.load(tmp_path)


def test_load_refuses_content_that_does_not_parse(tmp_path):
    obj = default_obj()
    obj["v"] = 2
    (tmp_path / "rules.json").write_bytes(encode(obj))
    with pytest.raises(ValueError):
        rules.load(tmp_path)


def test_load_refuses_a_folder_that_is_a_file(tmp_path):
    (tmp_path / "file").write_bytes(b"x")
    with pytest.raises(ValueError):
        rules.load(tmp_path / "file")


@pytest.mark.skipif(os.geteuid() == 0, reason="root reads any file")
def test_load_refuses_an_unreadable_file_instead_of_falling_back(tmp_path):
    path = tmp_path / "rules.json"
    path.write_bytes(encode(default_obj()))
    path.chmod(0)
    try:
        with pytest.raises(ValueError):
            rules.load(tmp_path)
    finally:
        path.chmod(0o600)


def test_load_none_never_reads_the_working_folder(tmp_path, monkeypatch):
    (tmp_path / "rules.json").write_bytes(b"not rules")
    monkeypatch.chdir(tmp_path)
    assert rules.load(None).alert_at == 70


@pytest.mark.parametrize("folder", [5, b"/tmp", ["/tmp"], 1.5])
def test_load_refuses_what_is_not_a_path(folder):
    with pytest.raises(ValueError):
        rules.load(folder)


# --- load_path -------------------------------------------------------------------------------------------------------

def test_load_path_reads_one_file_by_its_own_path(tmp_path):
    obj = default_obj()
    obj["act_at"] = 120
    path = tmp_path / "trial.json"
    path.write_bytes(encode(obj))
    assert rules.load_path(path).act_at == 120
    assert rules.load_path(str(path)).act_at == 120


def test_load_path_refuses_a_missing_file(tmp_path):
    with pytest.raises(ValueError):
        rules.load_path(tmp_path / "absent.json")


def test_load_path_does_not_follow_a_link(tmp_path):
    target = tmp_path / "elsewhere.json"
    target.write_bytes(encode(default_obj()))
    (tmp_path / "trial.json").symlink_to(target)
    with pytest.raises(ValueError):
        rules.load_path(tmp_path / "trial.json")


def test_load_path_does_not_read_a_fifo(tmp_path, monkeypatch):
    os.mkfifo(tmp_path / "trial.json")

    def no_read(fd, n):
        raise AssertionError("load_path read from a FIFO")

    monkeypatch.setattr(rules.os, "read", no_read)
    with alarm(5), pytest.raises(ValueError):
        rules.load_path(tmp_path / "trial.json")


def test_load_path_refuses_a_folder_an_oversized_file_and_bad_content(tmp_path):
    (tmp_path / "folder.json").mkdir()
    (tmp_path / "big.json").write_bytes(encode(default_obj()) + b" " * 65_536)
    (tmp_path / "bad.json").write_bytes(b'{"v": 2}')
    for name in ("folder.json", "big.json", "bad.json"):
        with pytest.raises(ValueError):
            rules.load_path(tmp_path / name)


@pytest.mark.parametrize("path", [None, 5, b"/tmp/x.json"])
def test_load_path_refuses_what_is_not_a_path(path):
    with pytest.raises(ValueError):
        rules.load_path(path)


class _BadPath:
    def __init__(self, result):
        self.result = result

    def __fspath__(self):
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


@pytest.mark.parametrize("bad", [_BadPath(5), _BadPath(b"/tmp"), _BadPath(RuntimeError("no")), _BadPath(None)])
def test_a_misbehaving_path_object_is_a_value_error(bad):
    with pytest.raises(ValueError):
        rules.load(bad)
    with pytest.raises(ValueError):
        rules.load_path(bad)


def test_an_empty_path_never_reads_the_working_folder(tmp_path, monkeypatch):
    obj = default_obj()
    obj["alert_at"] = 80
    (tmp_path / "rules.json").write_bytes(encode(obj))
    monkeypatch.chdir(tmp_path)
    for loader in (rules.load, rules.load_path):
        with pytest.raises(ValueError):
            loader("")
