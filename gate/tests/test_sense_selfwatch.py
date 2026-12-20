"""The self organ: the gate's own files and its installed code, read only through the guard."""

import builtins
import hashlib
import os
import signal
import types
from contextlib import contextmanager

import pytest

import sense_touch
from tesseract_gate import release
from tesseract_gate.home import Home
from tesseract_gate.sense import safety
from tesseract_gate.sense.organs import selfwatch

PACKAGE_FILES = {"tesseract_gate/__init__.py": "1" * 64}


@pytest.fixture(autouse=True)
def fake_package(monkeypatch):
    """No test hashes the real installed package."""
    monkeypatch.setattr(release, "installed_files", lambda: dict(PACKAGE_FILES))


@pytest.fixture
def gate_home(tmp_path):
    """A gate home under a stand-in home: <tmp>/h/.tesseract-gate, with a guard over <tmp>/h."""
    stand_in = tmp_path / "h"
    root = stand_in / ".tesseract-gate"
    for folder in ("keys", "trust/certs", "sense"):
        (root / folder).mkdir(parents=True)
    (stand_in / "Desktop").mkdir()
    (root / "config.toml").write_text("machine = 'laptop'\n")
    (root / "keys" / "sign.key").write_bytes(b"k1")
    (root / "trust" / "root.json").write_text("{}")
    (root / "trust" / "certs" / "a.json").write_text("{\"a\": 1}")
    (root / "trust" / "certs" / "b.json").write_text("{\"b\": 2}")
    (root / "sense" / "sense.db").write_bytes(b"record")
    package = tmp_path / "pkg"
    package.mkdir()
    return types.SimpleNamespace(home=Home(root), guard=safety.Guard(stand_in), stand_in=stand_in, package=package)


def _organ(g, previous=None, package_root=None):
    return selfwatch.SelfOrgan(g.home, g.guard, previous or {}, package_root=package_root or g.package)


def _changes(events):
    return sorted((e.subject, e.attrs["change"]) for e in events if e.kind == "gate_file")


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@contextmanager
def _bounded(seconds=5):
    def alarm(signum, frame):
        raise AssertionError(f"the organ did not return within {seconds} s")
    previous = signal.signal(signal.SIGALRM, alarm)
    signal.alarm(seconds)
    try:
        yield
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)


def test_watched_names_the_gate_files(gate_home):
    root = gate_home.home.root
    assert selfwatch.watched(gate_home.home, gate_home.guard) == {
        "config.toml": root / "config.toml",
        "keys/sign.key": root / "keys" / "sign.key",
        "trust/root.json": root / "trust" / "root.json",
        "trust/certs/a.json": root / "trust" / "certs" / "a.json",
        "trust/certs/b.json": root / "trust" / "certs" / "b.json",
    }


def test_no_gate_home_means_no_events(tmp_path):
    stand_in = tmp_path / "h"
    stand_in.mkdir()
    home, guard = Home(stand_in / ".tesseract-gate"), safety.Guard(stand_in)
    assert selfwatch.watched(home, guard) == {}
    organ = selfwatch.SelfOrgan(home, guard, {}, package_root=tmp_path)
    assert organ.poll(100) == []
    assert organ.poll(200) == []
    assert set(organ.snapshot()) == {"package"}


def test_a_home_without_trust_has_no_gate_files(gate_home):
    for path in sorted(gate_home.home.trust.rglob("*"), reverse=True):
        path.rmdir() if path.is_dir() else path.unlink()
    gate_home.home.trust.rmdir()
    assert selfwatch.watched(gate_home.home, gate_home.guard) == {}


def test_first_poll_is_a_baseline(gate_home):
    organ = _organ(gate_home)
    assert organ.poll(100) == []
    snap = organ.snapshot()
    assert snap["config.toml"] == _sha(b"machine = 'laptop'\n")
    assert snap["keys/sign.key"] == _sha(b"k1")
    assert snap["trust/certs/a.json"] == _sha(b"{\"a\": 1}")
    assert snap["package"] == release.code_digest(PACKAGE_FILES)
    assert set(snap) == {"config.toml", "keys/sign.key", "trust/root.json", "trust/certs/a.json",
                         "trust/certs/b.json", "package"}


def test_changed_new_and_removed_gate_files(gate_home):
    root = gate_home.home.root
    organ = _organ(gate_home)
    organ.poll(100)
    with open(root / "trust" / "certs" / "a.json", "a") as f:
        f.write("more")
    (root / "keys" / "new.key").write_bytes(b"k2")
    (root / "trust" / "certs" / "b.json").unlink()
    events = organ.poll(200)
    assert _changes(events) == [("gatefile:keys/new.key", "new"), ("gatefile:trust/certs/a.json", "changed"),
                                ("gatefile:trust/certs/b.json", "removed")]
    assert len(events) == 3 and all(e.ts == 200 for e in events)
    assert organ.poll(300) == []
    assert "trust/certs/b.json" not in organ.snapshot()


def test_a_package_change_is_one_event(gate_home, monkeypatch, tmp_path):
    organ = _organ(gate_home, package_root=tmp_path / "pkg")
    organ.poll(100)
    monkeypatch.setattr(release, "installed_files",
                        lambda: {"tesseract_gate/__init__.py": "2" * 64, "tesseract_gate/new.py": "3" * 64})
    events = organ.poll(200)
    assert _changes(events) == [("gatefile:package", "changed")]
    assert len(events) == 1


def test_a_package_in_a_guarded_folder_is_not_read(gate_home, monkeypatch):
    package = gate_home.stand_in / "Desktop" / "venv" / "tesseract_gate"
    package.mkdir(parents=True)
    calls = []
    monkeypatch.setattr(release, "installed_files", lambda: calls.append(1) or dict(PACKAGE_FILES))
    ids = sense_touch.guarded_ids([gate_home.stand_in / "Desktop"])
    seen = []
    sense_touch.record(monkeypatch, seen)
    organ = _organ(gate_home, package_root=package)
    organ.poll(100)
    monkeypatch.undo()
    assert organ.snapshot()["package"] == "unreadable:guarded"
    assert calls == []
    assert seen and sense_touch.touches(seen, ids) == []


def test_a_gate_file_that_cannot_be_read_is_reported_not_skipped(gate_home):
    pin = gate_home.home.pin_file
    organ = _organ(gate_home)
    organ.poll(100)
    pin.unlink()
    os.mkfifo(pin)
    with _bounded():
        events = organ.poll(200)
    assert _changes(events) == [("gatefile:trust/root.json", "changed")]
    assert organ.snapshot()["trust/root.json"] == "unreadable:not_regular"
    pin.unlink()
    pin.write_text("{\"v\": 1}")
    assert _changes(organ.poll(300)) == [("gatefile:trust/root.json", "changed")]
    assert organ.snapshot()["trust/root.json"] == _sha(b"{\"v\": 1}")


def test_a_name_that_is_not_utf8_is_reported_unreadable(gate_home, monkeypatch):
    organ = _organ(gate_home)
    organ.poll(100)
    real = safety.Guard.listdir

    def listing(self, folder, roots):         # APFS refuses such a name, so the listing hands it over
        names = real(self, folder, roots)
        return names + [os.fsdecode(b"k\xff")] if os.fspath(folder) == os.fspath(gate_home.home.keys) else names

    monkeypatch.setattr(safety.Guard, "listdir", listing)
    events = organ.poll(200)
    assert _changes(events) == [("gatefile:keys/k\\xff", "new")]
    assert organ.snapshot()["keys/k\\xff"] == "unreadable:bad_path"


def test_a_listing_failure_keeps_what_was_known(gate_home, monkeypatch):
    organ = _organ(gate_home)
    organ.poll(100)
    known = organ.snapshot()
    (gate_home.home.keys / "sign.key").unlink()
    real = safety.Guard.listdir

    def refusing(self, folder, roots):
        if os.fspath(folder) == os.fspath(gate_home.home.keys):
            raise safety.Refused("loop")
        return real(self, folder, roots)

    monkeypatch.setattr(safety.Guard, "listdir", refusing)
    events = organ.poll(200)
    assert [(e.kind, e.subject) for e in events] == [("organ_failure", "organ:self")]
    assert set(events[0].attrs) == {"why"} and "/" not in events[0].attrs["why"]
    assert organ.snapshot() == known
    monkeypatch.setattr(safety.Guard, "listdir", lambda self, folder, roots: (_ for _ in ()).throw(OSError(5, "io")))
    events = organ.poll(300)
    assert [(e.kind, e.subject) for e in events] == [("organ_failure", "organ:self")] * 2
    assert organ.snapshot() == known


def test_a_trust_folder_that_cannot_be_checked_keeps_what_was_known(gate_home, monkeypatch):
    organ = _organ(gate_home)
    organ.poll(100)
    known = organ.snapshot()
    real = safety.Guard.resolve

    def refusing(self, path, *, must_exist=False):
        if os.fspath(path) == os.fspath(gate_home.home.trust):
            raise safety.Refused("loop")
        return real(self, path, must_exist=must_exist)

    monkeypatch.setattr(safety.Guard, "resolve", refusing)
    events = organ.poll(200)
    assert [(e.kind, e.subject) for e in events] == [("organ_failure", "organ:self")]
    assert organ.snapshot() == known


def test_a_change_while_down_is_seen_at_start(gate_home):
    before = _organ(gate_home)
    before.poll(100)
    (gate_home.home.config_file).write_text("machine = 'other'\n")
    after = _organ(gate_home, previous=before.snapshot())
    assert _changes(after.poll(200)) == [("gatefile:config.toml", "changed")]


def test_gate_files_are_read_only_through_the_guard(gate_home, monkeypatch):
    root = os.fspath(gate_home.home.root)
    inside = []
    opened = []
    for name in ("read", "listdir"):
        real = getattr(safety.Guard, name)

        def wrapper(self, *args, _real=real, **kwargs):
            inside.append(1)
            try:
                return _real(self, *args, **kwargs)
            finally:
                inside.pop()
        monkeypatch.setattr(safety.Guard, name, wrapper)
    real_os_open, real_open = os.open, builtins.open

    def os_open(path, *args, **kwargs):
        opened.append((os.fsdecode(path), bool(inside)))
        return real_os_open(path, *args, **kwargs)

    def py_open(path, *args, **kwargs):
        if not isinstance(path, int):
            opened.append((os.fsdecode(path), bool(inside)))
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr(os, "open", os_open)
    monkeypatch.setattr(builtins, "open", py_open)
    organ = _organ(gate_home)
    organ.poll(100)
    monkeypatch.undo()
    real_root = os.path.realpath(root)
    gate_opens = [(p, guarded) for p, guarded in opened if os.path.realpath(p).startswith(real_root)]
    assert any(guarded for _, guarded in gate_opens)
    assert [p for p, guarded in gate_opens if not guarded] == []


def test_the_cell_folder_is_never_examined(gate_home, monkeypatch):
    ids = sense_touch.guarded_ids([gate_home.home.root / "sense"])
    seen = []
    sense_touch.record(monkeypatch, seen)
    organ = _organ(gate_home)
    organ.poll(100)
    organ.poll(200)
    monkeypatch.undo()
    assert seen and sense_touch.touches(seen, ids) == []
