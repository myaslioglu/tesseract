"""The self organ: the gate's own files and its installed code, read only through the guard, never through a link."""

import builtins
import contextlib
import hashlib
import io
import os
import re
import signal
import sqlite3
import types
from pathlib import Path

import pytest

import sense_touch
import tesseract_gate
from conftest import ROOT_PASS, SIGN_PASS
from tesseract_gate import release
from tesseract_gate.cli import main
from tesseract_gate.home import Home
from tesseract_gate.sense import safety
from tesseract_gate.sense.organs import selfwatch
from tesseract_gate.sense.store import Store


@pytest.fixture(autouse=True)
def no_installed_files(monkeypatch):
    """The organ walks the package through the guard; it never calls release.installed_files."""
    def refuse():
        raise AssertionError("release.installed_files was called")
    monkeypatch.setattr(release, "installed_files", refuse)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


KID = "0a" * 32                    # a key's id: the core keeps that key's certificates in a folder of this name
CERTS = f"trust/certs/{KID}"


@pytest.fixture
def gate_home(tmp_path):
    """A gate home under a stand-in home: <tmp>/h/.tesseract-gate, a guard over <tmp>/h, a package under <tmp>/pkg. It
    is laid out as the core lays it out, which `test_every_file_of_a_gate_that_the_core_made_is_watched` holds."""
    stand_in = tmp_path / "h"
    root = stand_in / ".tesseract-gate"
    for folder in ("keys", CERTS, "sense"):
        (root / folder).mkdir(parents=True)
    for folder in ("Desktop", "Documents", ".ssh"):
        (stand_in / folder).mkdir()
    (stand_in / "Documents" / "notes.txt").write_text("private")
    (stand_in / ".ssh" / "id").write_text("secret key")
    (root / "config.toml").write_text("machine = 'laptop'\n")
    (root / "keys" / "sign.key").write_bytes(b"k1")
    (root / "trust" / "root.json").write_text("{}")
    (root / CERTS / "a.json").write_text("{\"a\": 1}")
    (root / CERTS / "b.json").write_text("{\"b\": 2}")
    (root / "sense" / "sense.db").write_bytes(b"record")
    package = tmp_path / "pkg" / "tesseract_gate"
    (package / "sense" / "__pycache__").mkdir(parents=True)
    (package / "__init__.py").write_text("__version__ = '1'\n")
    (package / "sense" / "model.py").write_text("x = 1\n")
    (package / "sense" / "__pycache__" / "model.cpython-315.pyc").write_bytes(b"cache")
    (package / "stray.pyc").write_bytes(b"cache")
    return types.SimpleNamespace(home=Home(root), guard=safety.Guard(stand_in), stand_in=stand_in, package=package)


def _expected_package(package) -> str:
    """What release.installed_files() and code_digest would give for an ordinary package folder."""
    files = {}
    for path in sorted(package.rglob("*")):
        rel = path.relative_to(package)
        if path.is_file() and "__pycache__" not in rel.parts and not path.name.endswith(".pyc"):
            files[f"tesseract_gate/{rel.as_posix()}"] = _sha(path.read_bytes())
    return release.code_digest(files)


def _organ(g, previous=None, package_root=None):
    return selfwatch.SelfOrgan(g.home, g.guard, previous or {}, package_root=package_root or g.package)


MARKER = "(baseline)"            # the snapshot's own row: a baseline was taken


def _changes(events):
    return sorted((e.subject, e.attrs["change"]) for e in events if e.kind == "gate_file")


def _failures(events):
    return [e.attrs["why"] for e in events if e.kind == "organ_failure" and e.subject == "organ:self"]


@contextlib.contextmanager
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
        f"{CERTS}/a.json": root / CERTS / "a.json",
        f"{CERTS}/b.json": root / CERTS / "b.json",
    }


def test_no_gate_home_means_no_events(tmp_path, gate_home):
    stand_in = tmp_path / "other"
    stand_in.mkdir()
    home, guard = Home(stand_in / ".tesseract-gate"), safety.Guard(stand_in)
    organ = selfwatch.SelfOrgan(home, guard, {}, package_root=gate_home.package)
    assert organ.poll(100) == []
    assert organ.poll(200) == []
    assert set(organ.snapshot()) == {"package", MARKER}


def test_first_poll_is_a_baseline(gate_home):
    organ = _organ(gate_home)
    assert organ.poll(100) == []
    snap = organ.snapshot()
    assert snap["config.toml"] == _sha(b"machine = 'laptop'\n")
    assert snap["keys/sign.key"] == _sha(b"k1")
    assert snap[f"{CERTS}/a.json"] == _sha(b"{\"a\": 1}")
    assert snap["package"] == _expected_package(gate_home.package)
    assert set(snap) == {"config.toml", "keys/sign.key", "trust/root.json", f"{CERTS}/a.json", f"{CERTS}/b.json",
                         "package", MARKER}


def test_changed_new_and_removed_gate_files(gate_home):
    root = gate_home.home.root
    organ = _organ(gate_home)
    organ.poll(100)
    with open(root / CERTS / "a.json", "a") as f:
        f.write("more")
    (root / "keys" / "new.key").write_bytes(b"k2")
    (root / CERTS / "b.json").unlink()
    events = organ.poll(200)
    assert _changes(events) == [("gatefile:keys/new.key", "new"), (f"gatefile:{CERTS}/a.json", "changed"),
                                (f"gatefile:{CERTS}/b.json", "removed")]
    assert len(events) == 3 and all(e.ts == 200 for e in events)
    assert organ.poll(300) == []
    assert f"{CERTS}/b.json" not in organ.snapshot()


def test_each_watched_name_stands_on_its_own(gate_home):
    organ = _organ(gate_home)
    organ.poll(100)
    for path in sorted(gate_home.home.trust.rglob("*"), reverse=True):
        path.rmdir() if path.is_dir() else path.unlink()
    gate_home.home.trust.rmdir()
    events = organ.poll(200)
    assert _changes(events) == [(f"gatefile:{CERTS}/a.json", "removed"), (f"gatefile:{CERTS}/b.json", "removed"),
                                ("gatefile:trust/root.json", "removed")]
    assert len(events) == 3
    assert {"config.toml", "keys/sign.key"} <= set(organ.snapshot())


def test_a_missing_keys_folder_is_no_failure(gate_home):
    organ = _organ(gate_home)
    organ.poll(100)
    (gate_home.home.keys / "sign.key").unlink()
    gate_home.home.keys.rmdir()
    assert [(e.kind, e.subject, dict(e.attrs)) for e in organ.poll(200)] == [
        ("gate_file", "gatefile:keys/sign.key", {"change": "removed"})]


def test_a_config_refused_for_another_reason_is_reported(gate_home):
    organ = _organ(gate_home)
    organ.poll(100)
    gate_home.home.config_file.unlink()
    gate_home.home.config_file.mkdir()
    assert _changes(organ.poll(200)) == [("gatefile:config.toml", "changed")]
    assert organ.snapshot()["config.toml"] == "unreadable:not_regular"


def test_a_read_error_is_unreadable_io(gate_home, monkeypatch):
    organ = _organ(gate_home)
    organ.poll(100)
    real = safety.Guard.read

    def failing(self, path, roots, **kwargs):
        if os.fspath(path) == os.fspath(gate_home.home.keys / "sign.key"):
            raise OSError(5, "io")
        return real(self, path, roots, **kwargs)

    monkeypatch.setattr(safety.Guard, "read", failing)
    assert _changes(organ.poll(200)) == [("gatefile:keys/sign.key", "changed")]
    assert organ.snapshot()["keys/sign.key"] == "unreadable:io"


# --- a gate that the core made --------------------------------------------------------------------------------------

@pytest.fixture
def enrolled(tmp_path, monkeypatch, fast_kdf, frozen_now, scripted, root_dir):
    """A gate made by the core's own commands, `gate init` and `gate enroll`, and nothing else."""
    monkeypatch.setenv("GATE_HOME", str(tmp_path / "h" / ".tesseract-gate"))
    scripted.answers = [ROOT_PASS, ROOT_PASS]
    assert main(["init", "--root-dir", str(root_dir), "--force"]) == 0
    scripted.answers = [SIGN_PASS, SIGN_PASS, ROOT_PASS]
    assert main(["enroll", "--machine", "laptop", "--root-dir", str(root_dir), "--force"]) == 0
    package = tmp_path / "pkg"
    package.mkdir()
    (package / "__init__.py").write_text("x = 1\n")
    return types.SimpleNamespace(home=Home(tmp_path / "h" / ".tesseract-gate"), guard=safety.Guard(tmp_path / "h"),
                                 package=package)


def test_every_file_of_a_gate_that_the_core_made_is_watched(enrolled):
    root = enrolled.home.root
    (root / "config.toml").write_text("machine = 'laptop'\n")
    there = {path.relative_to(root).as_posix(): path for folder in ("keys", "trust")
             for path in (root / folder).rglob("*") if path.is_file()}
    assert sum(name.startswith("trust/certs/") for name in there) == 2 and "trust/root.json" in there
    assert selfwatch.watched(enrolled.home, enrolled.guard) == {"config.toml": root / "config.toml", **there}
    organ = _organ(enrolled)
    assert organ.poll(100) == [] and organ.poll(200) == []
    assert [name for name, value in organ.snapshot().items() if value.startswith("unreadable:")] == []


def test_a_certificate_that_is_changed_added_or_removed_is_one_event(enrolled):
    organ, root = _organ(enrolled), enrolled.home.root
    organ.poll(100)
    one, two = sorted(enrolled.home.certs.rglob("*.json"))

    def told(now):
        events = organ.poll(now)
        assert len(events) <= 1 and organ.poll(now + 1) == []
        return [(event.subject.removeprefix("gatefile:"), event.attrs["change"]) for event in events]

    def named(path):
        return path.relative_to(root).as_posix()

    one.write_bytes(one.read_bytes().replace(b"laptop", b"lapt0p"))
    assert told(200) == [(named(one), "changed")]
    renewed = two.with_name("ff" * 16 + ".json")            # a second certificate for the same key, as after a renewal
    renewed.write_bytes(two.read_bytes())
    assert told(300) == [(named(renewed), "new")]
    two.unlink()
    assert told(400) == [(named(two), "removed")]
    other = enrolled.home.certs / ("ab" * 32) / ("cd" * 16 + ".json")                        # and one for another key
    other.parent.mkdir()
    assert told(500) == []                                  # an empty folder holds no certificate
    other.write_text("{}")
    assert told(600) == [(named(other), "new")]


def test_what_is_no_folder_among_the_certificates_is_watched_as_a_file(gate_home):
    certs = gate_home.home.certs
    organ = _organ(gate_home)
    organ.poll(100)
    (certs / "stray.json").write_text("{}")
    os.mkfifo(certs / "pipe")
    (certs / KID / "deeper").mkdir()
    with _bounded():
        events = organ.poll(200)
    assert _changes(events) == [(f"gatefile:{CERTS}/deeper", "new"), ("gatefile:trust/certs/pipe", "new"),
                                ("gatefile:trust/certs/stray.json", "new")] and _failures(events) == []
    snap = organ.snapshot()
    assert snap["trust/certs/stray.json"] == _sha(b"{}")
    assert snap["trust/certs/pipe"] == snap[f"{CERTS}/deeper"] == "unreadable:not_regular"


def test_a_keys_folder_of_certificates_that_cannot_be_listed_is_a_failure_and_no_absence(gate_home, monkeypatch):
    organ, other = _organ(gate_home), gate_home.home.certs / ("0b" * 32)
    other.mkdir()
    (other / "c.json").write_text("{}")
    organ.poll(100)
    known, real = organ.snapshot(), safety.Guard.listdir

    def failing(self, folder, roots, **kwargs):
        if os.fspath(folder) == os.fspath(gate_home.home.root / CERTS):
            raise PermissionError(13, "no")
        return real(self, folder, roots, **kwargs)

    monkeypatch.setattr(safety.Guard, "listdir", failing)
    (gate_home.home.root / CERTS / "a.json").unlink()       # not seen while the folder cannot be listed
    (other / "c.json").unlink()                             # and what stands beside it is
    events = organ.poll(200)
    assert _failures(events) == [f"cannot list {CERTS}: io"]
    assert _changes(events) == [(f"gatefile:trust/certs/{'0b' * 32}/c.json", "removed")] and len(events) == 2
    assert {**organ.snapshot(), f"trust/certs/{'0b' * 32}/c.json": _sha(b"{}")} == known
    monkeypatch.undo()
    assert _changes(organ.poll(300)) == [(f"gatefile:{CERTS}/a.json", "removed")]


@pytest.mark.parametrize("over", [False, True])
def test_the_names_of_certificates_are_bounded_as_those_of_the_package(gate_home, monkeypatch, over):
    monkeypatch.setattr(selfwatch, "PACKAGE_MAX_NAMES", 12)               # one key with two certificates: three names
    organ = _organ(gate_home)
    organ.poll(100)
    known = organ.snapshot()
    more = gate_home.home.certs / ("0b" * 32)
    more.mkdir()
    for n in range(8 + over):
        (more / f"{n}.json").write_text("{}")
    calls = _guard_calls(monkeypatch)
    events = organ.poll(200)
    if over:                                                # none of them is read, and nothing counts as removed
        assert _failures(events) == ["cannot list trust/certs: too_large"] and len(events) == 1
        assert organ.snapshot() == known and calls.count("read") < 12
    else:
        assert _failures(events) == [] and len(_changes(events)) == 8


# --- links: the organ is never led anywhere -----------------------------------------------------------------------

def _link_into_cell(g, where):
    root = g.home.root
    sense = root / "sense"
    if where == "under keys":
        (root / "keys" / "x").symlink_to("../sense/sense.db")
    elif where == "keys":
        (root / "keys" / "sign.key").unlink()
        (root / "keys").rmdir()
        (root / "keys").symlink_to(sense)
    elif where in ("trust/certs", CERTS):
        for name in ("a.json", "b.json"):
            (root / CERTS / name).unlink()
        (root / CERTS).rmdir()
        if where == "trust/certs":
            (root / where).rmdir()
        (root / where).symlink_to(sense)
    elif where == "config.toml":
        (root / "config.toml").unlink()
        (root / "config.toml").symlink_to(sense / "sense.db")
    elif where == "trust/root.json":
        (root / "trust" / "root.json").unlink()
        (root / "trust" / "root.json").symlink_to(sense / "sense.db")


@pytest.mark.parametrize("where,name,value,failure", [
    ("under keys", "keys/x", "unreadable:link", None),
    ("keys", "keys/sign.key", "@kept", "cannot list keys: link"),
    ("trust/certs", f"{CERTS}/a.json", "@kept", "cannot list trust/certs: link"),
    (CERTS, CERTS, "unreadable:link", None),
    (CERTS, f"{CERTS}/a.json", "@kept", None),
    ("config.toml", "config.toml", "unreadable:link", None),
    ("trust/root.json", "trust/root.json", "unreadable:link", None),
])
def test_a_link_into_the_cell_folder_is_never_followed(gate_home, monkeypatch, where, name, value, failure):
    organ = _organ(gate_home)
    organ.poll(100)
    known = organ.snapshot()
    _link_into_cell(gate_home, where)
    ids = sense_touch.guarded_ids([gate_home.home.root / "sense"])
    seen = []
    at_call = sense_touch.record(monkeypatch, seen, ids)
    events = organ.poll(200)
    monkeypatch.undo()
    assert seen and at_call == [] and sense_touch.touches(seen, ids) == []
    assert organ.snapshot()[name] == (known[name] if value == "@kept" else value)
    assert _failures(events) == ([failure] if failure else [])
    assert all(e.attrs.get("change") != "removed" for e in events)


def test_keys_swapped_for_a_link_after_the_listing_is_not_followed(gate_home, monkeypatch):
    root = gate_home.home.root
    (root / "keys" / "sense.db").write_bytes(b"decoy")       # the same name as the record
    organ = _organ(gate_home)
    organ.poll(100)
    real = safety.Guard.listdir

    def swapping(self, folder, roots, **kwargs):
        names = real(self, folder, roots, **kwargs)
        if os.fspath(folder) == os.fspath(gate_home.home.keys):
            for name in names:
                (root / "keys" / name).unlink()
            (root / "keys").rmdir()
            (root / "keys").symlink_to(root / "sense")
        return names

    monkeypatch.setattr(safety.Guard, "listdir", swapping)
    ids = sense_touch.guarded_ids([root / "sense"])
    seen = []
    at_call = sense_touch.record(monkeypatch, seen, ids)
    organ.poll(200)
    monkeypatch.undo()
    # judged at the moment of each call only: afterwards `keys` is the link, and the listing's own open of the real
    # folder, made before the swap, would look like a touch
    assert seen and at_call == []
    assert organ.snapshot()["keys/sense.db"] == "unreadable:link"
    assert organ.snapshot()["keys/sign.key"] == "unreadable:link"


def test_a_trust_folder_that_is_a_link_is_not_followed(gate_home, monkeypatch):
    root = gate_home.home.root
    elsewhere = gate_home.stand_in / "elsewhere"
    (elsewhere / "certs").mkdir(parents=True)
    (elsewhere / "root.json").write_text("not the gate's")
    (elsewhere / "certs" / "a.json").write_text("not the gate's")
    organ = _organ(gate_home)
    organ.poll(100)
    known = organ.snapshot()
    for path in sorted(gate_home.home.trust.rglob("*"), reverse=True):
        path.rmdir() if path.is_dir() else path.unlink()
    gate_home.home.trust.rmdir()
    gate_home.home.trust.symlink_to(elsewhere)
    ids = sense_touch.guarded_ids([elsewhere])
    seen = []
    at_call = sense_touch.record(monkeypatch, seen, ids)
    events = organ.poll(200)
    monkeypatch.undo()
    assert seen and at_call == [] and sense_touch.touches(seen, ids) == []
    assert organ.snapshot()["trust/root.json"] == "unreadable:link"
    assert _failures(events) == ["cannot list trust/certs: link"]
    assert organ.snapshot()[f"{CERTS}/a.json"] == known[f"{CERTS}/a.json"]
    assert root.exists()


@pytest.mark.parametrize("target", [".ssh/id", "Documents/notes.txt"])
def test_a_link_elsewhere_in_the_home_is_not_read(gate_home, monkeypatch, target):
    organ = _organ(gate_home)
    organ.poll(100)
    (gate_home.home.keys / "x").symlink_to(gate_home.stand_in / target)
    gate_home.home.config_file.unlink()
    gate_home.home.config_file.symlink_to(gate_home.stand_in / target)
    ids = sense_touch.guarded_ids([gate_home.stand_in / ".ssh", gate_home.stand_in / "Documents"])
    seen = []
    at_call = sense_touch.record(monkeypatch, seen, ids)
    events = organ.poll(200)
    monkeypatch.undo()
    assert seen and at_call == [] and sense_touch.touches(seen, ids) == []
    assert _changes(events) == [("gatefile:config.toml", "changed"), ("gatefile:keys/x", "new")]
    assert organ.snapshot()["keys/x"] == organ.snapshot()["config.toml"] == "unreadable:link"


def _opens_of(seen, target) -> list:
    """The recorded opens whose file is `target` (by identity, so a second name is caught)."""
    want = os.stat(target)
    found = []
    for name, path in seen:
        if name in ("open", "builtins.open", "io.open") and path is not None:
            try:
                st = sense_touch.REAL["stat"](path)
            except OSError:
                continue
            if (st.st_dev, st.st_ino) == (want.st_dev, want.st_ino):
                found.append((name, path))
    return found


@pytest.mark.parametrize("name", ["keys/x", "config.toml", f"{CERTS}/c.json", "trust/certs/c.json"])
def test_a_second_name_for_the_record_is_not_read(gate_home, monkeypatch, name):
    root = gate_home.home.root
    record = root / "sense" / "sense.db"
    organ = _organ(gate_home)
    organ.poll(100)
    (root / name).unlink(missing_ok=True)
    os.link(record, root / name)
    seen = []
    sense_touch.record(monkeypatch, seen)
    events = organ.poll(200)
    monkeypatch.undo()
    assert seen and _opens_of(seen, record) == []
    assert organ.snapshot()[name] == "unreadable:link"
    assert len(_changes(events)) == 1


def test_a_second_name_in_the_package_is_a_part_not_a_skip(gate_home, monkeypatch):
    for path in gate_home.package.rglob("*"):
        assert path.is_dir() or os.lstat(path).st_nlink == 1
    organ = _organ(gate_home)
    organ.poll(100)
    readable = organ.snapshot()["package"]
    assert readable == _expected_package(gate_home.package)
    record = gate_home.home.root / "sense" / "sense.db"
    os.link(record, gate_home.package / "linked.py")
    seen = []
    sense_touch.record(monkeypatch, seen)
    events = organ.poll(200)
    monkeypatch.undo()
    assert seen and _opens_of(seen, record) == []
    value = organ.snapshot()["package"]
    assert value == "unreadable:link:" + _package_with(gate_home, None, {"tesseract_gate/linked.py": "unreadable:link"})
    assert value not in (readable, _expected_package(gate_home.package))      # neither skipped nor read
    assert _changes(events) == [("gatefile:package", "changed")]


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


@pytest.mark.parametrize("name,expected", [(os.fsdecode(b"k\xff"), "keys/k\\xff"), ("k\ud800", "keys/k\\ud800")])
def test_a_name_that_is_not_utf8_is_reported_unreadable(gate_home, monkeypatch, name, expected):
    organ = _organ(gate_home)
    organ.poll(100)
    real = safety.Guard.listdir

    def listing(self, folder, roots, **kwargs):         # APFS refuses such a name, so the listing hands it over
        names = real(self, folder, roots, **kwargs)
        return names + [name] if os.fspath(folder) == os.fspath(gate_home.home.keys) else names

    monkeypatch.setattr(safety.Guard, "listdir", listing)
    events = organ.poll(200)
    assert _changes(events) == [(f"gatefile:{expected}", "new")]
    assert organ.snapshot()[expected] == "unreadable:bad_path"


def test_a_listing_failure_keeps_what_was_known(gate_home, monkeypatch):
    organ = _organ(gate_home)
    organ.poll(100)
    known = organ.snapshot()
    (gate_home.home.keys / "sign.key").unlink()
    real = safety.Guard.listdir

    def refusing(self, folder, roots, **kwargs):
        if os.fspath(folder) == os.fspath(gate_home.home.keys):
            raise safety.Refused("loop")
        return real(self, folder, roots, **kwargs)

    monkeypatch.setattr(safety.Guard, "listdir", refusing)
    events = organ.poll(200)
    assert [(e.kind, e.subject, dict(e.attrs)) for e in events] == [
        ("organ_failure", "organ:self", {"why": "cannot list keys: loop"})]
    assert organ.snapshot() == known

    def failing(self, folder, roots, **kwargs):
        if os.fspath(folder) in (os.fspath(gate_home.home.keys), os.fspath(gate_home.home.certs)):
            raise OSError(5, "io")
        return real(self, folder, roots, **kwargs)

    monkeypatch.setattr(safety.Guard, "listdir", failing)
    events = organ.poll(300)
    assert sorted(_failures(events)) == ["cannot list keys: io", "cannot list trust/certs: io"] and len(events) == 2
    assert organ.snapshot() == known


def test_a_change_while_down_is_seen_at_start(gate_home):
    before = _organ(gate_home)
    before.poll(100)
    (gate_home.home.config_file).write_text("machine = 'other'\n")
    after = _organ(gate_home, previous=before.snapshot())
    assert _changes(after.poll(200)) == [("gatefile:config.toml", "changed")]


# --- the marker: only a first start gives an empty snapshot ----------------------------------------------------------

def test_with_the_marker_every_file_without_a_row_is_new(gate_home):
    events = _organ(gate_home, previous={MARKER: "taken"}).poll(100)
    assert _changes(events) == [(f"gatefile:{name}", "new") for name in (
        "config.toml", "keys/sign.key", "package", f"{CERTS}/a.json", f"{CERTS}/b.json", "trust/root.json")]
    assert len(events) == 6                                       # and no word about the marker


def test_a_snapshot_without_the_marker_is_read_as_before(gate_home):
    first = _organ(gate_home)
    first.poll(100)
    old = {name: value for name, value in first.snapshot().items() if name != MARKER}
    (gate_home.package / "new.py").write_text("y = 1\n")
    (gate_home.home.keys / "sign.key").unlink()
    organ = _organ(gate_home, previous=old)
    events = organ.poll(200)
    assert _changes(events) == [("gatefile:keys/sign.key", "removed"), ("gatefile:package", "changed")]
    assert len(events) == 2 and MARKER in organ.snapshot()        # from now on it has the marker
    assert organ.poll(300) == []


def test_an_organ_that_never_polled_took_no_baseline(gate_home):
    """The observer saves an organ's snapshot also when it was built and not polled yet."""
    first = _organ(gate_home)
    assert first.snapshot() == {}
    first.poll(100)
    old = {name: value for name, value in first.snapshot().items() if name != MARKER}
    assert _organ(gate_home, previous=first.snapshot()).snapshot() == first.snapshot()
    assert _organ(gate_home, previous=old).snapshot() == first.snapshot()


@pytest.mark.parametrize("marked", [True, False], ids=["with the marker", "written before it"])
@pytest.mark.parametrize("damage", ["key", "value"])
def test_a_change_behind_a_row_that_the_record_cannot_read(tmp_path, gate_home, marked, damage):
    """The package is the only thing watched, and its row in the record is damaged while the cell is down."""
    stand_in = tmp_path / "other"
    stand_in.mkdir()
    home, guard = Home(stand_in / ".tesseract-gate"), safety.Guard(stand_in)
    before = selfwatch.SelfOrgan(home, guard, {}, package_root=gate_home.package)
    assert before.poll(100) == []
    record = Store.open(tmp_path / "cell")
    try:
        rows = {name: value for name, value in before.snapshot().items() if marked or name != MARKER}
        record.snapshot_set("self", rows)
        with contextlib.closing(sqlite3.connect(tmp_path / "cell" / "sense.db", isolation_level=None)) as conn:
            conn.execute(f"UPDATE snapshots SET {damage} = CAST(X'32FF' AS TEXT) WHERE key = 'package'")
        (gate_home.package / "planted.py").write_text("y = 1\n")
        previous = record.snapshot_get("self")
        assert previous == ({MARKER: "taken"} if marked else {}) and record.bad_rows == 1
        after = selfwatch.SelfOrgan(home, guard, previous, package_root=gate_home.package)
        assert _changes(after.poll(200)) == ([("gatefile:package", "new")] if marked else [])
        assert after.poll(300) == []
    finally:
        record.close()


def test_gate_files_are_read_only_through_the_guard(gate_home, monkeypatch):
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
    real_os_open, real_open, real_io_open = os.open, builtins.open, io.open

    def os_open(path, *args, **kwargs):
        opened.append((os.fsdecode(path), bool(inside)))
        return real_os_open(path, *args, **kwargs)

    def wrap_open(real):
        def py_open(path, *args, **kwargs):
            if not isinstance(path, int):
                opened.append((os.fsdecode(path), bool(inside)))
            return real(path, *args, **kwargs)
        return py_open

    monkeypatch.setattr(os, "open", os_open)
    monkeypatch.setattr(builtins, "open", wrap_open(real_open))
    monkeypatch.setattr(io, "open", wrap_open(real_io_open))
    organ = _organ(gate_home)
    organ.poll(100)
    monkeypatch.undo()
    roots = (os.path.realpath(gate_home.home.root), os.path.realpath(gate_home.package))
    ours = [(p, guarded) for p, guarded in opened if os.path.realpath(p).startswith(roots)]
    assert any(guarded and p.endswith("model.py") for p, guarded in ours)
    assert any(guarded and p.endswith("sign.key") for p, guarded in ours)
    assert [p for p, guarded in ours if not guarded] == []


def test_the_cell_folder_is_never_examined(gate_home, monkeypatch):
    ids = sense_touch.guarded_ids([gate_home.home.root / "sense"])
    seen = []
    at_call = sense_touch.record(monkeypatch, seen, ids)
    organ = _organ(gate_home)
    organ.poll(100)
    organ.poll(200)
    monkeypatch.undo()
    assert seen and at_call == [] and sense_touch.touches(seen, ids) == []


# --- the package -------------------------------------------------------------------------------------------------

def test_the_package_digest_is_what_release_would_give(gate_home):
    for path in gate_home.package.rglob("*"):                 # each file has exactly one name
        assert path.is_dir() or os.lstat(path).st_nlink == 1
    organ = _organ(gate_home)
    organ.poll(100)
    assert organ.snapshot()["package"] == _expected_package(gate_home.package)


def test_a_package_change_is_one_event(gate_home):
    organ = _organ(gate_home)
    organ.poll(100)
    (gate_home.package / "sense" / "model.py").write_text("x = 2\n")
    (gate_home.package / "new.py").write_text("y = 1\n")
    (gate_home.package / "sense" / "__pycache__" / "other.pyc").write_bytes(b"ignored")
    events = organ.poll(200)
    assert [(e.kind, e.subject, dict(e.attrs)) for e in events] == [
        ("gate_file", "gatefile:package", {"change": "changed"})]
    assert organ.snapshot()["package"] == _expected_package(gate_home.package)


def test_only_caches_leave_the_package_unchanged(gate_home):
    organ = _organ(gate_home)
    organ.poll(100)
    (gate_home.package / "sense" / "__pycache__" / "other.cpython-315.pyc").write_bytes(b"ignored")
    (gate_home.package / "more.pyc").write_bytes(b"ignored")
    assert organ.poll(200) == []


def test_a_package_in_a_guarded_folder_is_not_read(gate_home, monkeypatch):
    package = gate_home.stand_in / "Desktop" / "venv" / "tesseract_gate"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("x")
    ids = sense_touch.guarded_ids([gate_home.stand_in / "Desktop"])
    seen = []
    at_call = sense_touch.record(monkeypatch, seen, ids)
    organ = _organ(gate_home, package_root=package)
    organ.poll(100)
    monkeypatch.undo()
    assert organ.snapshot()["package"] == "unreadable:guarded"
    assert seen and at_call == [] and sense_touch.touches(seen, ids) == []


def _package_with(gate_home, name, parts):
    files = {}
    for path in sorted(gate_home.package.rglob("*")):
        rel = path.relative_to(gate_home.package)
        if path.is_file() and not path.is_symlink() and "__pycache__" not in rel.parts \
                and not path.name.endswith(".pyc"):
            files[f"tesseract_gate/{rel.as_posix()}"] = _sha(path.read_bytes())
    files.update(parts)
    return release.code_digest(files)


def test_a_link_in_the_package_is_not_followed(gate_home, monkeypatch):
    (gate_home.package / "notes.txt").symlink_to(gate_home.stand_in / "Documents" / "notes.txt")
    (gate_home.package / "outside").symlink_to(gate_home.stand_in / "Documents")
    ids = sense_touch.guarded_ids([gate_home.stand_in / "Documents"])
    seen = []
    at_call = sense_touch.record(monkeypatch, seen, ids)
    organ = _organ(gate_home)
    organ.poll(100)
    monkeypatch.undo()
    assert seen and at_call == [] and sense_touch.touches(seen, ids) == []
    assert organ.snapshot()["package"] == "unreadable:link:" + _package_with(gate_home, None, {
        "tesseract_gate/notes.txt": "unreadable:link", "tesseract_gate/outside": "unreadable:link"})


def test_odd_package_files_are_parts_of_the_value(gate_home):
    os.mkfifo(gate_home.package / "pipe")
    with open(gate_home.package / "big.bin", "wb") as f:
        f.truncate(safety.MAX_READ + 1)                       # sparse: no disk used
    organ = _organ(gate_home)
    with _bounded():
        organ.poll(100)
    # big.bin sorts before pipe, so its reason leads
    assert organ.snapshot()["package"] == "unreadable:too_large:" + _package_with(gate_home, None, {
        "tesseract_gate/pipe": "unreadable:not_regular", "tesseract_gate/big.bin": "unreadable:too_large"})
    (gate_home.package / "pipe").unlink()
    (gate_home.package / "pipe").write_text("now a file")
    with _bounded():
        events = organ.poll(200)
    assert _changes(events) == [("gatefile:package", "changed")]


def _names_in(package) -> int:
    """Every name the walk lists: files and folders, caches included, without descending into `__pycache__`."""
    count = 0
    for folder, folders, files in os.walk(package):
        count += len(folders) + len(files)
        folders[:] = [f for f in folders if f != "__pycache__"]
    return count


def _guard_calls(monkeypatch):
    calls = []
    for name in ("read", "listdir"):
        real = getattr(safety.Guard, name)

        def counting(self, *args, _real=real, _name=name, **kwargs):
            calls.append(_name)
            return _real(self, *args, **kwargs)
        monkeypatch.setattr(safety.Guard, name, counting)
    return calls


def test_too_many_package_names_is_too_large(gate_home):
    many = gate_home.package / "many"
    many.mkdir()
    for i in range(selfwatch.PACKAGE_MAX_NAMES - _names_in(gate_home.package) + 1):
        (many / f"f{i}").touch()
    assert _names_in(gate_home.package) == selfwatch.PACKAGE_MAX_NAMES + 1
    organ = _organ(gate_home)
    organ.poll(100)
    assert organ.snapshot()["package"] == "unreadable:too_large"


def test_as_many_package_names_as_allowed_is_read(gate_home):
    many = gate_home.package / "many"
    many.mkdir()
    for i in range(selfwatch.PACKAGE_MAX_NAMES - _names_in(gate_home.package)):
        (many / f"f{i}").touch()
    assert _names_in(gate_home.package) == selfwatch.PACKAGE_MAX_NAMES
    organ = _organ(gate_home)
    organ.poll(100)
    assert organ.snapshot()["package"] == _expected_package(gate_home.package)


def test_empty_folders_count_against_the_bound(gate_home, monkeypatch):
    for i in range(selfwatch.PACKAGE_MAX_NAMES + 1):
        (gate_home.package / f"d{i}").mkdir()
    organ = _organ(gate_home, previous={"package": "x"})
    calls = _guard_calls(monkeypatch)
    organ.poll(100)
    package_calls = len(calls)
    monkeypatch.undo()
    assert organ.snapshot()["package"] == "unreadable:too_large"
    # the gate files cost a handful of calls; the package must not cost one call per folder
    assert package_calls < 20


def test_a_fifo_at_the_deepest_level_is_a_part(gate_home):
    folder = gate_home.package
    for i in range(selfwatch.PACKAGE_MAX_DEPTH):
        folder = folder / f"d{i}"
    folder.mkdir(parents=True)
    os.mkfifo(folder / "pipe")
    rel = "/".join(f"d{i}" for i in range(selfwatch.PACKAGE_MAX_DEPTH))
    organ = _organ(gate_home)
    with _bounded():
        organ.poll(100)
    assert organ.snapshot()["package"] == "unreadable:not_regular:" + _package_with(gate_home, None, {
        f"tesseract_gate/{rel}/pipe": "unreadable:not_regular"})


def test_a_package_folder_swapped_for_a_link_during_the_walk_is_not_listed(gate_home, monkeypatch):
    elsewhere = gate_home.stand_in / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / "planted.py").write_text("not the package's")
    sense = gate_home.package / "sense"
    real = safety.Guard.read

    def swapping(self, path, roots, **kwargs):
        try:
            return real(self, path, roots, **kwargs)
        finally:
            if os.fspath(path) == os.fspath(sense) and not sense.is_symlink():
                sense.rename(gate_home.package.parent / "sense-moved")
                sense.symlink_to(elsewhere)

    monkeypatch.setattr(safety.Guard, "read", swapping)
    ids = sense_touch.guarded_ids([elsewhere])
    seen = []
    at_call = sense_touch.record(monkeypatch, seen, ids)
    organ = _organ(gate_home)
    organ.poll(100)
    monkeypatch.undo()
    assert sense.is_symlink() and seen and at_call == []
    assert organ.snapshot()["package"] == "unreadable:link:" + release.code_digest({
        "tesseract_gate/__init__.py": _sha(b"__version__ = '1'\n"), "tesseract_gate/sense": "unreadable:link"})


@pytest.mark.parametrize("levels,too_deep", [(selfwatch.PACKAGE_MAX_DEPTH, False),
                                             (selfwatch.PACKAGE_MAX_DEPTH + 1, True)])
def test_a_deep_package_is_too_large(gate_home, levels, too_deep):
    folder = gate_home.package
    for i in range(levels):
        folder = folder / f"d{i}"
    folder.mkdir(parents=True)
    (folder / "deep.py").write_text("z = 1\n")
    organ = _organ(gate_home)
    organ.poll(100)
    value = organ.snapshot()["package"]
    assert value == ("unreadable:too_large" if too_deep else _expected_package(gate_home.package))


@pytest.mark.parametrize("error", [OSError(5, "io"), MemoryError(), RecursionError(), KeyError("k"),
                                   RuntimeError("r")])
def test_nothing_leaves_poll_while_the_package_is_read(gate_home, monkeypatch, error):
    real = safety.Guard.listdir

    def failing(self, folder, roots, **kwargs):
        if os.fspath(folder).startswith(os.fspath(gate_home.package)):
            raise error
        return real(self, folder, roots, **kwargs)

    monkeypatch.setattr(safety.Guard, "listdir", failing)
    organ = _organ(gate_home)
    assert organ.poll(100) == []
    assert organ.snapshot()["package"] == "unreadable:io"
    assert organ.snapshot()["keys/sign.key"] == _sha(b"k1")


# --- a package that cannot be read in full: `unreadable:<why>:<digest>` ----------------------------------------

_PREFIXED = re.compile(r"unreadable:([a-z_]+):([0-9a-f]{64})")


def test_one_second_name_is_plain_and_readable_files_stay_watched(gate_home):
    os.link(gate_home.package / "__init__.py", gate_home.package / "twin.py")
    organ = _organ(gate_home)
    organ.poll(100)
    first = organ.snapshot()["package"]
    found = _PREFIXED.fullmatch(first)
    assert found and found.group(1) == "link"
    (gate_home.package / "sense" / "model.py").write_text("x = 3\n")
    events = organ.poll(200)
    second = organ.snapshot()["package"]
    assert _PREFIXED.fullmatch(second) and second.startswith("unreadable:link:") and second != first
    assert _changes(events) == [("gatefile:package", "changed")]


def test_every_file_with_a_second_name_is_plain(gate_home, tmp_path):
    cache = tmp_path / "installer-cache"
    cache.mkdir()
    for path in [p for p in gate_home.package.rglob("*") if p.is_file()]:
        os.link(path, cache / f"{len(list(cache.iterdir()))}")
    organ = _organ(gate_home)
    organ.poll(100)
    found = _PREFIXED.fullmatch(organ.snapshot()["package"])
    assert found and found.group(1) == "link"


def test_the_reason_is_that_of_the_first_name_in_sorted_order(gate_home):
    os.mkfifo(gate_home.package / "a_pipe")                       # sorts first: not_regular
    (gate_home.package / "z_link").symlink_to(gate_home.package / "__init__.py")
    organ = _organ(gate_home)
    with _bounded():
        organ.poll(100)
    assert organ.snapshot()["package"] == "unreadable:not_regular:" + _package_with(gate_home, None, {
        "tesseract_gate/a_pipe": "unreadable:not_regular", "tesseract_gate/z_link": "unreadable:link"})


def test_the_first_name_is_the_first_in_sorted_order_not_in_the_walk(gate_home):
    (gate_home.package / "a").mkdir()
    os.mkfifo(gate_home.package / "a" / "x")                      # walked first: the folder `a` is listed before `a.py`
    (gate_home.package / "a.py").symlink_to(gate_home.package / "__init__.py")       # sorts first: "." before "/"
    organ = _organ(gate_home)
    with _bounded():
        organ.poll(100)
    assert organ.snapshot()["package"] == "unreadable:link:" + _package_with(gate_home, None, {
        "tesseract_gate/a/x": "unreadable:not_regular", "tesseract_gate/a.py": "unreadable:link"})


def test_a_fully_readable_package_has_no_prefix(gate_home):
    organ = _organ(gate_home)
    organ.poll(100)
    value = organ.snapshot()["package"]
    assert re.fullmatch(r"[0-9a-f]{64}", value) and value == _expected_package(gate_home.package)


# --- package_value: the package's value for others, the installer among them ----------------------------------------

def _second_name(g):
    os.link(g.package / "__init__.py", g.package / "twin.py")


def _too_many(g):
    for i in range(selfwatch.PACKAGE_MAX_NAMES + 1):
        (g.package / f"d{i}").mkdir()


@pytest.mark.parametrize("prepare,where,expected", [
    (None, "", "[0-9a-f]{64}"),
    (_second_name, "", "unreadable:link:[0-9a-f]{64}"),
    (_too_many, "", "unreadable:too_large"),
    (None, "nowhere", "unreadable:missing"),
    (None, "__init__.py", "unreadable:not_a_folder"),
], ids=["readable", "a second name", "too many names", "missing", "a file"])
def test_package_value_is_what_the_organ_stores(gate_home, prepare, where, expected):
    if prepare is not None:
        prepare(gate_home)
    root = gate_home.package / where
    value = selfwatch.package_value(gate_home.guard, root)
    assert re.fullmatch(expected, value), value
    organ = _organ(gate_home, package_root=root)
    organ.poll(100)
    assert organ.snapshot()["package"] == value


def test_package_value_reads_nothing_in_a_guarded_folder(gate_home, monkeypatch):
    package = gate_home.stand_in / "Desktop" / "tesseract_gate"
    package.mkdir()
    (package / "__init__.py").write_text("x")
    ids = sense_touch.guarded_ids([gate_home.stand_in / "Desktop"])
    seen = []
    at_call = sense_touch.record(monkeypatch, seen, ids)
    value = selfwatch.package_value(gate_home.guard, package)
    monkeypatch.undo()
    assert value == "unreadable:guarded"
    assert seen and at_call == [] and sense_touch.touches(seen, ids) == []


def test_without_a_root_the_package_is_the_installed_one(gate_home, monkeypatch):
    assert selfwatch._DEFAULT_PACKAGE == Path(tesseract_gate.__file__).parent       # by name only: it is not read here
    monkeypatch.setattr(selfwatch, "_DEFAULT_PACKAGE", gate_home.package)
    assert selfwatch.package_value(gate_home.guard) == _expected_package(gate_home.package)
    organ = selfwatch.SelfOrgan(gate_home.home, gate_home.guard, {})
    organ.poll(100)
    assert organ.snapshot()["package"] == _expected_package(gate_home.package)


def test_the_organ_uses_package_value(gate_home, monkeypatch):
    asked = []
    monkeypatch.setattr(selfwatch, "package_value", lambda guard, package_root=None: asked.append(
        (guard, package_root)) or "the value")
    organ = _organ(gate_home)
    organ.poll(100)
    assert organ.snapshot()["package"] == "the value"
    assert asked == [(gate_home.guard, gate_home.package)]


@pytest.mark.parametrize("error", [OSError(5, "io"), MemoryError(), RecursionError(), RuntimeError("r")])
def test_package_value_never_raises(gate_home, monkeypatch, error):
    def failing(self, folder, roots, **kwargs):
        raise error

    monkeypatch.setattr(safety.Guard, "listdir", failing)
    assert selfwatch.package_value(gate_home.guard, gate_home.package) == "unreadable:io"
