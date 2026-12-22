import contextlib
import datetime
import hashlib
import json
import os
import pickle
import plistlib
import random
import re
import signal
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest
import sense_touch
from hypothesis import example, given, settings
from hypothesis import strategies as st

from tesseract_gate.sense import safety
from tesseract_gate.sense.model import Identity
from tesseract_gate.sense.organs import executions, startup
from tesseract_gate.sense.organs.startup import Item, StartupOrgan, read_item

NOW = 1_800_000_000
IMPLANT = "/private/tmp/.h/implant"          # never exists: its location is unknown (Minor 1)
macos = pytest.mark.skipif(sys.platform != "darwin", reason="macOS organ")


class Hung(Exception):
    pass


@contextlib.contextmanager
def alarm(seconds=5):
    def fire(signum, frame):
        raise Hung("the alarm fired: something hung")
    previous = signal.signal(signal.SIGALRM, fire)
    signal.alarm(seconds)
    try:
        yield
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)


@pytest.fixture
def home(tmp_path, monkeypatch):
    folder = tmp_path / "home"
    folder.mkdir()
    monkeypatch.setenv("HOME", str(folder))
    return folder


@pytest.fixture
def guard(home):
    return safety.Guard(home)


@pytest.fixture
def folders(tmp_path, home, monkeypatch):
    """Three stand-in startup folders: one in the stand-in home, two beside it."""
    found = [(home / "Library" / "LaunchAgents", "user-agent"),
             (tmp_path / "sys" / "LaunchAgents", "system-agent"),
             (tmp_path / "sys" / "LaunchDaemons", "daemon")]
    for folder, _ in found:
        folder.mkdir(parents=True)
    monkeypatch.setattr(startup, "FOLDERS", lambda home_dir: list(found))
    return found


@pytest.fixture
def agents(folders):
    return folders[0][0]


def plist(path: Path, **values) -> Path:
    path.write_bytes(plistlib.dumps(values))
    return path


def items_of(events):
    return {e.subject: e for e in events if e.kind == "startup_item"}


def subject(path: Path) -> str:
    return f"startup:{path}"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def not_a_plist(data: bytes) -> str:
    return "unreadable:not_a_plist:" + hashlib.sha256(data).hexdigest()


def fp(data: bytes, program, script, location, *refused) -> str:
    """The fingerprint of an item that was understood, computed here independently of the organ. `refused`: the guard's
    reasons for the program and for the script, only when there is one."""
    starts = "\0".join([program or "", script or "", location, *refused]).encode("utf-8")
    return hashlib.sha256(data).hexdigest() + ":" + hashlib.sha256(starts).hexdigest()[:16]


def fingerprint_of(path: Path, guard) -> str:
    return read_item(path, "user-agent", guard).fingerprint


def script_file(folder: Path, name: str = "job.sh") -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text("echo hi\n")
    return folder / name


def binary(**values) -> bytes:
    return plistlib.dumps(values, fmt=plistlib.FMT_BINARY)


# --- the folders and the roots --------------------------------------------------------------------------------------

def test_the_real_folders_and_roots():
    home = Path("/Users/someone")
    assert startup.FOLDERS(home) == [(home / "Library/LaunchAgents", "user-agent"),
                                     (Path("/Library/LaunchAgents"), "system-agent"),
                                     (Path("/Library/LaunchDaemons"), "daemon")]
    assert startup.item_roots(home) == [home / "Library/LaunchAgents", Path("/Library/LaunchAgents"),
                                        Path("/Library/LaunchDaemons"), Path("/Applications"), home / "Applications",
                                        Path("/Library"), Path("/System/Library"), Path("/opt/homebrew"),
                                        Path("/usr/local")]


# --- reading one item -----------------------------------------------------------------------------------------------

def test_program_wins_over_program_arguments(guard, agents):
    path = plist(agents / "a.plist", Label="a", Program=IMPLANT, ProgramArguments=["/usr/bin/true"])
    item = read_item(path, "user-agent", guard)
    assert item == Item(str(path), "user-agent", fp(path.read_bytes(), IMPLANT, None, "unknown"), True, "a", IMPLANT,
                        None, "unknown", False)


def test_program_arguments_zero_when_there_is_no_program(guard, agents):
    path = plist(agents / "a.plist", Label="a", ProgramArguments=["/private/tmp/.h/implant", "-x"])
    assert read_item(path, "user-agent", guard).program == "/private/tmp/.h/implant"


def test_interpreter_target_reports_its_script(guard, agents, tmp_path):
    evil = script_file(tmp_path / "s", "evil.sh")
    path = plist(agents / "a.plist", Label="a", ProgramArguments=["/bin/sh", str(evil)])
    item = read_item(path, "user-agent", guard)
    assert item.program == str(guard.resolve(Path("/bin/sh")))
    if sys.platform == "darwin":
        assert item.program == "/bin/sh"
    assert item.script == str(guard.resolve(evil)) and item.inline is False


def test_an_interpreter_named_by_program_takes_its_script_from_the_arguments(guard, agents, tmp_path):
    script = script_file(tmp_path / "s", "x.py")
    path = plist(agents / "a.plist", Program="/usr/bin/python3", ProgramArguments=["python3", "-u", str(script)])
    assert read_item(path, "user-agent", guard).script == str(guard.resolve(script))


def test_a_program_that_is_not_an_interpreter_has_no_script(guard, agents, tmp_path):
    evil = script_file(tmp_path / "s", "evil.sh")
    path = plist(agents / "a.plist", ProgramArguments=[IMPLANT, str(evil)])
    item = read_item(path, "user-agent", guard)
    assert item.script is None and item.inline is False


def test_a_relative_program_is_stored_as_written(guard, agents):
    path = plist(agents / "a.plist", ProgramArguments=["implant", "arg"])
    item = read_item(path, "user-agent", guard)
    assert item.program == "implant" and item.readable


def test_a_program_the_guard_refuses_is_stored_as_its_hint(guard, home, agents):
    path = plist(agents / "a.plist", Program=f"{home}/Desktop/../Desktop/run")
    assert read_item(path, "user-agent", guard).program == safety.canonical_hint(f"{home}/Desktop/run")


def test_a_program_reached_through_a_link_is_stored_with_links_followed(guard, tmp_path, agents):
    real = tmp_path / "bin" / "tool"
    real.parent.mkdir()
    real.write_bytes(b"")
    (tmp_path / "alias").symlink_to(tmp_path / "bin")
    path = plist(agents / "a.plist", Program=f"{tmp_path}/alias/tool")
    assert read_item(path, "user-agent", guard).program == str(guard.resolve(real))


@pytest.mark.parametrize("values", [
    {"Label": 7}, {"Program": ["/bin/sh"]}, {"ProgramArguments": "/bin/sh"}, {"ProgramArguments": ["/bin/sh", 3]},
    {"Program": b"/bin/sh"}, {"ProgramArguments": ["/bin/sh", {"a": "b"}]},
])
def test_a_value_of_the_wrong_type_makes_the_item_unreadable(guard, agents, values):
    path = plist(agents / "a.plist", **values)
    assert read_item(path, "user-agent", guard) == Item(str(path), "user-agent", not_a_plist(path.read_bytes()),
                                                        False, None, None, None, "unknown", False)


def test_a_plist_that_is_not_a_dictionary_is_unreadable(guard, agents):
    path = agents / "a.plist"
    path.write_bytes(plistlib.dumps(["/bin/sh"]))
    assert read_item(path, "user-agent", guard).fingerprint == not_a_plist(path.read_bytes())


@pytest.mark.parametrize("values", [
    {"Label": "x\ud800y"}, {"Program": "/tmp/\udcff"}, {"ProgramArguments": ["/bin/sh", "/tmp/\ud800.sh"]},
])
def test_a_text_with_a_surrogate_is_not_understood(guard, agents, monkeypatch, values):
    path = plist(agents / "a.plist", Label="stand-in")
    monkeypatch.setattr(startup.plistlib, "loads", lambda data, **kwargs: dict(values))
    assert read_item(path, "user-agent", guard).fingerprint == not_a_plist(path.read_bytes())


class GarbageGuard:
    """A real guard whose read returns the bytes under test: parsing is what is tried here."""

    def __init__(self, data: bytes) -> None:
        self._guard = safety.Guard(Path("/nonexistent-home"))
        self._data = data
        self.home_dir = self._guard.home_dir

    def read(self, path, roots):
        return self._data

    def resolve(self, path, *, must_exist=False):
        return self._guard.resolve(path, must_exist=must_exist)

    def location_class(self, path):
        return self._guard.location_class(path)

    def lexically_guarded(self, path):
        return self._guard.lexically_guarded(path)


@settings(max_examples=200, deadline=None)
@given(st.binary(max_size=4096))
@example(b"")
@example(b"bplist00")
@example(b"bplist00\xd1\x01\x02\x01" + b"\x00" * 32)
@example(b"<?xml version='1.0'?><plist><dict><key>Label</key>" + b"<array>" * 5000 + b"</dict></plist>")
@example(b"<plist>" + b"<array>" * 100_000 + b"</array>" * 100_000 + b"</plist>")
@example(plistlib.dumps({"Label": "a", "ProgramArguments": ["/bin/sh", "/tmp/a.sh"]}, fmt=plistlib.FMT_BINARY)[:-9])
def test_read_item_never_raises(data):
    item = read_item(Path("/x/a.plist"), "daemon", GarbageGuard(data))
    assert isinstance(item, Item)
    assert item.path == "/x/a.plist" and item.scope == "daemon"
    if not item.readable:
        assert item.fingerprint == not_a_plist(data)
        assert (item.label, item.program, item.script) == (None, None, None)
    else:
        assert item.fingerprint == fp(data, item.program, item.script, item.program_location)


def test_read_item_never_raises_on_deep_binary_nesting():
    data = bytearray(b"bplist00")
    count = 3000
    for index in range(count):                        # object i is a one-element array holding object i + 1
        data += bytes([0xA1]) + (index + 1).to_bytes(2, "big")
    data += b"\x08"                                   # the last object: false
    offsets_at = len(data)
    for index in range(count + 1):
        data += (8 + 3 * index).to_bytes(4, "big")
    data += bytes(6) + bytes([4, 2]) + (count + 1).to_bytes(8, "big") + (0).to_bytes(8, "big") \
        + offsets_at.to_bytes(8, "big")
    item = read_item(Path("/x/a.plist"), "daemon", GarbageGuard(bytes(data)))
    assert item.fingerprint == not_a_plist(bytes(data))


# --- polls: new, changed, removed ----------------------------------------------------------------------------------

def test_first_ever_poll_reports_existing_items_as_new(guard, folders):
    a = plist(folders[0][0] / "a.plist", Label="a", ProgramArguments=["/usr/bin/true"])
    d = plist(folders[2][0] / "d.plist", Label="d", Program=IMPLANT)
    events = StartupOrgan(guard, {}).poll(NOW)
    found = items_of(events)
    assert set(found) == {subject(a), subject(d)} and len(events) == 2
    ev = found[subject(d)]
    assert ev.ts == NOW and ev.kind == "startup_item"
    assert dict(ev.attrs) == {"change": "new", "scope": "daemon", "readable": True, "why": None, "label": "d",
                              "program": IMPLANT, "program_location": "unknown", "script": None, "inline": False,
                              "followed": True}
    assert found[subject(a)].attrs["scope"] == "user-agent"
    assert found[subject(a)].attrs["program_location"] == guard.location_class(str(guard.resolve(Path("/usr/bin/true"))))


def test_a_relative_program_has_location_unknown(guard, agents):
    plist(agents / "a.plist", ProgramArguments=["implant"])
    (ev,) = StartupOrgan(guard, {}).poll(NOW)
    assert ev.attrs["program"] == "implant" and ev.attrs["program_location"] == "unknown"


def test_new_changed_and_removed(guard, agents, tmp_path):
    evil = str(guard.resolve(script_file(tmp_path / "s", "evil.sh")))
    path = plist(agents / "a.plist", Label="a", ProgramArguments=["/usr/bin/true"])
    organ = StartupOrgan(guard, {})
    assert [e.attrs["change"] for e in organ.poll(NOW)] == ["new"]
    assert organ.poll(NOW + 60) == []
    plist(path, Label="a", ProgramArguments=["/bin/sh", evil])
    (ev,) = organ.poll(NOW + 120)
    assert ev.subject == subject(path) and ev.attrs["change"] == "changed" and ev.attrs["script"] == evil
    assert organ.snapshot() == {str(path): fingerprint_of(path, guard)}
    assert organ.poll(NOW + 180) == []
    path.unlink()
    (ev,) = organ.poll(NOW + 240)
    assert ev.subject == subject(path) and ev.attrs["change"] == "removed" and ev.attrs["scope"] == "user-agent"
    assert ev.attrs["label"] == "a" and ev.attrs["script"] == evil
    assert organ.snapshot() == {}
    assert organ.poll(NOW + 300) == []


def test_a_change_while_down_is_seen_at_start(guard, agents):
    path = plist(agents / "a.plist", Label="a", ProgramArguments=["/usr/bin/true"])
    same = plist(agents / "same.plist", Label="same")
    gone = agents / "gone.plist"
    previous = {str(path): "0" * 64, str(same): fingerprint_of(same, guard), str(gone): "1" * 64}
    organ = StartupOrgan(guard, previous)
    found = items_of(organ.poll(NOW))
    assert {k: e.attrs["change"] for k, e in found.items()} == {subject(path): "changed", subject(gone): "removed"}
    assert found[subject(gone)].attrs["readable"] is True and found[subject(gone)].attrs["label"] is None
    assert organ.snapshot() == {str(path): fingerprint_of(path, guard), str(same): fingerprint_of(same, guard)}


def test_a_known_item_outside_the_folders_is_left_alone(guard, agents, tmp_path):
    other = str(tmp_path / "elsewhere" / "x.plist")
    organ = StartupOrgan(guard, {other: "0" * 64})
    assert organ.poll(NOW) == []
    assert organ.snapshot() == {other: "0" * 64}


# --- items that cannot be read --------------------------------------------------------------------------------------

def test_an_item_that_cannot_be_read_is_still_reported(guard, agents):
    (agents / "broken.plist").write_bytes(b"<?xml version='1.0'?><plist><dict><key>")
    os.mkfifo(agents / "fifo.plist")
    (agents / "folder.plist").mkdir()
    (agents / "large.plist").write_bytes(b" " * (safety.MAX_READ + 1))
    with alarm(5):
        events = StartupOrgan(guard, {}).poll(NOW)
    found = items_of(events)
    assert len(events) == 4 and all(e.attrs["followed"] is True for e in events)     # there was nothing to follow
    why = {k.rsplit("/", 1)[1]: (e.attrs["change"], e.attrs["readable"], e.attrs["program"], e.attrs["label"],
                                 e.attrs["why"]) for k, e in found.items()}
    assert why == {"broken.plist": ("new", False, None, None, "not_a_plist"),
                   "fifo.plist": ("new", False, None, None, "not_regular"),
                   "folder.plist": ("new", False, None, None, "not_regular"),
                   "large.plist": ("new", False, None, None, "too_large")}
    with alarm(5):
        assert read_item(agents / "broken.plist", "user-agent", guard).fingerprint \
            == not_a_plist((agents / "broken.plist").read_bytes())
        assert read_item(agents / "fifo.plist", "user-agent", guard).fingerprint == "unreadable:not_regular"
        assert read_item(agents / "folder.plist", "user-agent", guard).fingerprint == "unreadable:not_regular"
        assert read_item(agents / "large.plist", "user-agent", guard).fingerprint == "unreadable:too_large"


def test_an_io_error_is_unreadable_io(guard, agents, monkeypatch):
    path = plist(agents / "a.plist", Label="a")

    def broken(self, path, roots):
        raise OSError(5, "Input/output error")
    monkeypatch.setattr(safety.Guard, "read", broken)
    assert read_item(path, "user-agent", guard) == Item(str(path), "user-agent", "unreadable:io", False, None, None,
                                                        None, "unknown", False)


def test_a_name_that_is_not_utf8_is_an_unreadable_item(guard, agents, monkeypatch):
    real = safety.Guard.listdir

    def listdir(self, folder, roots):
        names = real(self, folder, roots)
        return names + ["bad\udcff.plist"] if Path(folder) == agents else names
    monkeypatch.setattr(safety.Guard, "listdir", listdir)
    (ev,) = StartupOrgan(guard, {}).poll(NOW)
    assert ev.subject == f"startup:{agents}/bad\\xff.plist"
    assert ev.attrs["readable"] is False and ev.attrs["change"] == "new"


def test_a_link_into_a_guarded_folder_is_reported_unreadable_and_untouched(guard, home, agents, monkeypatch):
    desktop = home / "Desktop"
    desktop.mkdir()
    plist(desktop / "secret.plist", Label="secret", Program="/bin/sh")
    (agents / "a.plist").symlink_to(desktop / "secret.plist")
    ids = sense_touch.guarded_ids([desktop])
    seen = []
    sense_touch.record(monkeypatch, seen)
    events = StartupOrgan(guard, {}).poll(NOW)
    monkeypatch.undo()
    assert sense_touch.touches(seen, ids) == []
    assert any(path is not None and path.removeprefix("/.nofollow") == str(agents / "a.plist") for _, path in seen)        # the walk was recorded
    (ev,) = events
    assert ev.attrs["readable"] is False and ev.attrs["label"] is None and ev.attrs["change"] == "new"
    assert read_item(agents / "a.plist", "user-agent", guard).fingerprint == "unreadable:guarded"


def test_a_link_to_a_plist_under_an_item_root_is_read(guard, tmp_path, folders, monkeypatch):
    apps = tmp_path / "apps"
    (apps / "Tool.app").mkdir(parents=True)
    target = plist(apps / "Tool.app" / "agent.plist", Label="tool", Program=IMPLANT)
    monkeypatch.setattr(startup, "item_roots", lambda home_dir: [f for f, _ in folders] + [apps])
    link = folders[1][0] / "tool.plist"
    link.symlink_to(target)
    item = read_item(link, "system-agent", guard)
    assert item == Item(str(link), "system-agent", fp(target.read_bytes(), IMPLANT, None, "unknown"), True, "tool",
                        IMPLANT, None, "unknown", False)


def test_a_link_to_a_plist_in_another_startup_folder_is_read(guard, folders):
    target = plist(folders[2][0] / "real.plist", Label="real")
    link = folders[0][0] / "link.plist"
    link.symlink_to(target)
    assert read_item(link, "user-agent", guard).label == "real"


def test_a_link_to_a_file_outside_the_item_roots_is_never_opened(guard, home, agents, monkeypatch):
    key = home / ".ssh" / "key"
    key.parent.mkdir()
    plist(key, Label="private")
    (agents / "a.plist").symlink_to(key)
    real_open = os.open
    opened = []

    def watch(path, *args, **kwargs):
        opened.append(os.fsdecode(path) if not isinstance(path, int) else None)
        return real_open(path, *args, **kwargs)
    monkeypatch.setattr(os, "open", watch)
    item = read_item(agents / "a.plist", "user-agent", guard)
    events = StartupOrgan(guard, {}).poll(NOW)
    monkeypatch.undo()
    assert item.fingerprint == "unreadable:outside_roots" and item.label is None
    assert events[0].attrs["readable"] is False
    target = os.stat(key)
    assert opened, "the folder listing opens its folder: a recorder that saw nothing proves nothing"
    for path in opened:
        if path is not None:
            with contextlib.suppress(OSError):
                st = os.stat(path.removeprefix("/.nofollow"))
                assert (st.st_dev, st.st_ino) != (target.st_dev, target.st_ino), "the target was opened"


def test_an_unreadable_item_that_becomes_readable_is_changed(guard, agents):
    path = agents / "a.plist"
    path.write_bytes(b"not a plist")
    organ = StartupOrgan(guard, {})
    (ev,) = organ.poll(NOW)
    assert ev.attrs["readable"] is False
    assert organ.snapshot() == {str(path): not_a_plist(b"not a plist")}
    plist(path, Label="a", ProgramArguments=["/usr/bin/true"])
    (ev,) = organ.poll(NOW + 60)
    assert ev.attrs["change"] == "changed" and ev.attrs["readable"] is True and ev.attrs["label"] == "a"


def test_names_that_do_not_end_in_plist_are_ignored(guard, agents):
    (agents / ".DS_Store").write_bytes(b"\0\0\0\1Bud1")
    plist(agents / "x.plist.bak", Label="bak")
    plist(agents / "x.PLIST.txt", Label="txt")
    (agents / "notes").mkdir()
    organ = StartupOrgan(guard, {})
    assert organ.poll(NOW) == []
    assert organ.snapshot() == {}


def test_a_missing_folder_has_no_items_and_is_no_failure(guard, folders):
    plist(folders[0][0] / "a.plist", Label="a")
    folders[2][0].rmdir()
    organ = StartupOrgan(guard, {})
    events = organ.poll(NOW)
    assert [e.kind for e in events] == ["startup_item"]
    assert organ.poll(NOW + 60) == []


def test_a_folder_that_goes_missing_removes_its_items(guard, folders):
    path = plist(folders[2][0] / "d.plist", Label="d")
    organ = StartupOrgan(guard, {})
    organ.poll(NOW)
    path.unlink()
    folders[2][0].rmdir()
    (ev,) = organ.poll(NOW + 60)
    assert ev.kind == "startup_item" and ev.attrs["change"] == "removed"


@pytest.mark.parametrize("failure", [safety.Refused("not_a_folder"), PermissionError(13, "Permission denied")])
def test_a_listing_failure_is_reported_and_removes_nothing(guard, agents, monkeypatch, failure):
    a = plist(agents / "a.plist", Label="a")
    b = plist(agents / "b.plist", Label="b")
    organ = StartupOrgan(guard, {})
    assert len(organ.poll(NOW)) == 2
    real = safety.Guard.listdir

    def refuse(self, folder, roots):
        if Path(folder) == agents:
            raise failure
        return real(self, folder, roots)
    monkeypatch.setattr(safety.Guard, "listdir", refuse)
    events = organ.poll(NOW + 60)
    assert len(events) == 1
    (ev,) = events
    assert ev.kind == "organ_failure" and ev.subject == "organ:startup" and ev.ts == NOW + 60
    assert set(ev.attrs) == {"why", "scope"} and ev.attrs["scope"] == "user-agent"
    assert str(agents) not in ev.attrs["why"] and "/" not in ev.attrs["why"]
    assert organ.snapshot() == {str(a): fingerprint_of(a, guard), str(b): fingerprint_of(b, guard)}
    monkeypatch.setattr(safety.Guard, "listdir", real)
    assert organ.poll(NOW + 120) == []


def test_a_listing_failure_keeps_items_known_only_from_the_record(guard, agents, monkeypatch):
    previous = {str(agents / "a.plist"): "0" * 64}

    def refuse(self, folder, roots):
        raise safety.Refused("not_a_folder")
    monkeypatch.setattr(safety.Guard, "listdir", refuse)
    organ = StartupOrgan(guard, previous)
    events = organ.poll(NOW)
    assert [e.kind for e in events] == ["organ_failure"] * 3
    assert {e.attrs["scope"] for e in events} == {"user-agent", "system-agent", "daemon"}
    assert organ.snapshot() == previous


def test_the_organ_makes_no_file_system_call_of_its_own():
    source = Path(startup.__file__).read_text()
    for call in ("os.stat", "os.lstat", "os.path", "open(", "readlink", "read_bytes", "iterdir", "scandir",
                 "exists(", "subprocess", "socket", "import os", "ctypes"):
        assert call not in source, call
    assert source.count("listdir(") == source.count("guard.listdir(")


# --- fix round 1 ----------------------------------------------------------------------------------------------------

def test_a_change_behind_an_item_that_is_not_understood_is_changed(guard, agents):
    path = agents / "a.plist"
    path.write_bytes(b"{ Label = a; ProgramArguments = (/usr/bin/true); }")      # the old plain-text form
    organ = StartupOrgan(guard, {})
    (ev,) = organ.poll(NOW)
    assert ev.attrs["readable"] is False and ev.attrs["why"] == "not_a_plist"
    assert organ.poll(NOW + 60) == []
    path.write_bytes(b"{ Label = a; ProgramArguments = (/private/tmp/.h/implant); }")
    (ev,) = organ.poll(NOW + 120)
    assert ev.attrs["change"] == "changed" and ev.attrs["readable"] is False and ev.attrs["why"] == "not_a_plist"
    assert organ.snapshot() == {str(path): not_a_plist(path.read_bytes())}


@pytest.mark.parametrize("name", ["UPPER.PLIST", "Mixed.Plist", "x.pLiSt"])
def test_the_suffix_is_matched_without_regard_to_letter_case(guard, agents, name):
    path = plist(agents / name, Label="x", Program=IMPLANT)
    organ = StartupOrgan(guard, {})
    (ev,) = organ.poll(NOW)
    assert ev.subject == subject(path) and ev.attrs["readable"] is True
    assert organ.snapshot() == {str(path): fingerprint_of(path, guard)}


def test_a_program_the_guard_refused_has_location_unknown(guard, home, agents):
    documents = home / "Documents"
    documents.mkdir()
    (documents / "implant").write_bytes(b"")
    fake = home / "Applications" / "Fake.app" / "Contents" / "MacOS"
    fake.mkdir(parents=True)
    (fake / "run").symlink_to(documents / "implant")
    path = plist(agents / "a.plist", Program=str(fake / "run"))
    item = read_item(path, "user-agent", guard)
    assert item.program == safety.canonical_hint(str(fake / "run")) and item.program_location == "unknown"
    assert item.readable is False                                            # a link leads there: it is not followed
    (ev,) = StartupOrgan(guard, {}).poll(NOW)
    assert ev.attrs["program_location"] == "unknown"
    assert (ev.attrs["readable"], ev.attrs["why"], ev.attrs["followed"]) == (False, "unfollowed:guarded", False)
    assert guard.location_class(str(fake / "run")) == "applications"          # what the claimed text would give


def test_a_program_under_a_file_has_location_unknown(guard, agents, tmp_path):
    (tmp_path / "file").write_bytes(b"")
    path = plist(agents / "a.plist", Program=f"{tmp_path}/file/x")
    item = read_item(path, "user-agent", guard)
    with pytest.raises(safety.Refused):
        guard.resolve(Path(f"{tmp_path}/file/x"))
    assert item.program_location == "unknown"


def test_a_followed_program_has_the_location_of_its_real_path(guard, home, agents, tmp_path):
    real = tmp_path / "pkg" / "tool"
    real.parent.mkdir()
    real.write_bytes(b"")
    apps = home / "Applications"
    apps.mkdir()
    (apps / "tool").symlink_to(real)
    path = plist(agents / "a.plist", Program=str(apps / "tool"))
    item = read_item(path, "user-agent", guard)
    assert item.program == str(guard.resolve(real))
    assert item.program_location == guard.location_class(item.program) != "applications"


def test_the_interpreter_is_also_recognised_by_the_resolved_name(guard, tmp_path, agents):
    real = tmp_path / "real" / "python3"
    real.parent.mkdir()
    real.write_bytes(b"")
    (tmp_path / "runner").symlink_to(real)
    script = script_file(tmp_path / "s", "x.py")
    path = plist(agents / "a.plist", ProgramArguments=[f"{tmp_path}/runner", str(script)])
    item = read_item(path, "user-agent", guard)
    assert item.program == str(guard.resolve(real)) and item.script == str(guard.resolve(script))


def test_the_interpreter_is_also_recognised_by_the_written_name(guard, tmp_path, agents):
    real = tmp_path / "real" / "runner"
    real.parent.mkdir()
    real.write_bytes(b"")
    (tmp_path / "python3").symlink_to(real)
    script = script_file(tmp_path / "s", "x.py")
    path = plist(agents / "a.plist", ProgramArguments=[f"{tmp_path}/python3", str(script)])
    item = read_item(path, "user-agent", guard)
    assert item.program == str(guard.resolve(real)) and item.script == str(guard.resolve(script))


@pytest.mark.parametrize("arguments", [
    ["/bin/sh", "evil.sh"],                                  # relative: not a path the join can use
    ["/usr/bin/python3", "x.py"],
    ["/bin/sh", "/" + "a" * safety.MAX_PATH],                # longer than MAX_PATH bytes
    ["/usr/bin/perl", "-E", "print 1"],                      # inline code
    ["/bin/sh", "-c", "/usr/bin/true"],                      # inline code that looks like a path
    ["/bin/sh", "-c", "/private/tmp/.h/missing.sh"],         # the same, and no file has that name
])
def test_a_script_that_is_not_a_path_is_not_stored_and_the_item_is_inline(guard, agents, arguments):
    path = agents / "a.plist"
    path.write_bytes(binary(ProgramArguments=arguments))
    item = read_item(path, "user-agent", guard)
    assert item.readable and item.script is None and item.inline is True


@pytest.mark.parametrize("before", [["/usr/local/bin/node"], ["/bin/bash", "-e"]], ids=" ".join)
def test_a_token_after_an_unknown_option_is_not_stored(guard, agents, tmp_path, before):
    app = script_file(tmp_path / "s", "app.js")
    for after in ([str(app)], []):
        path = plist(agents / "a.plist", ProgramArguments=[*before, "--made-up-flag", "/Ab3dTOKEN==", *after])
        item = read_item(path, "user-agent", guard)
        assert item.script is None and item.inline is True and "TOKEN" not in repr(item)


def test_bash_with_an_option_reports_its_script(guard, agents, tmp_path):
    run = script_file(tmp_path / "x", "run.sh")
    path = plist(agents / "a.plist", ProgramArguments=["/bin/bash", "-e", str(run)])
    assert read_item(path, "user-agent", guard).script == str(guard.resolve(run))


def test_a_removed_item_known_from_the_record_says_why_from_its_fingerprint(guard, agents):
    organ = StartupOrgan(guard, {str(agents / "a.plist"): "unreadable:too_large", str(agents / "b.plist"): "0" * 64})
    found = items_of(organ.poll(NOW))
    assert found[subject(agents / "a.plist")].attrs["why"] == "too_large"
    assert found[subject(agents / "a.plist")].attrs["readable"] is False
    assert found[subject(agents / "b.plist")].attrs["why"] is None


def test_a_name_with_a_surrogate_that_is_not_an_escaped_byte_does_not_raise(guard, agents, monkeypatch):
    real = safety.Guard.listdir

    def listdir(self, folder, roots):
        names = real(self, folder, roots)
        return names + ["bad\ud800.plist"] if Path(folder) == agents else names
    monkeypatch.setattr(safety.Guard, "listdir", listdir)
    item = read_item(agents / "bad\ud800.plist", "user-agent", guard)
    assert item.path == f"{agents}/bad\\ud800.plist" and item.readable is False
    (ev,) = StartupOrgan(guard, {}).poll(NOW)
    assert ev.subject == f"startup:{agents}/bad\\ud800.plist"


def test_the_organ_has_no_programs_map():
    assert not hasattr(StartupOrgan, "programs")


# --- fix round 2: the subset both readers agree on -----------------------------------------------------------------

ORDINARY = plistlib.dumps({"Label": "a", "Program": IMPLANT})
HEAD = b'<?xml version="1.0" encoding="UTF-8"?>\n'
DOCTYPE = b'<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n'


def pair(program: bytes, key: bytes = b"Program") -> bytes:
    return b"<key>" + key + b"</key><string>" + program + b"</string>"


def plain(program: bytes) -> bytes:
    return b"<plist><dict>" + pair(program) + b"</dict></plist>"


def item_of(body: bytes, opening: bytes = b'<plist version="1.0">') -> bytes:
    """An item with the usual head, a chosen opening tag, and `body` in its dictionary."""
    return HEAD + DOCTYPE + opening + b"<dict>" + body + b"</dict></plist>\n"


def bplist(objects, top=0, offset_size=2, ref_size=1) -> bytes:
    """A binary plist from raw objects. An object given as a number lies where the object of that number lies."""
    data = bytearray(b"bplist00")
    offsets = []
    for obj in objects:
        offsets.append(offsets[obj] if isinstance(obj, int) else len(data))
        data += b"" if isinstance(obj, int) else obj
    table = len(data)
    for offset in offsets:
        data += offset.to_bytes(offset_size, "big")
    data += bytes(6) + bytes([offset_size, ref_size]) + len(objects).to_bytes(8, "big") + top.to_bytes(8, "big") \
        + table.to_bytes(8, "big")
    return bytes(data)


def sized(kind: int, count: int) -> bytes:
    """The first bytes of a binary object: its kind and how many letters, elements or pairs follow."""
    return bytes([kind | count]) if count < 15 else bytes([kind | 15, 0x12]) + count.to_bytes(4, "big")


def ascii_obj(text: bytes) -> bytes:
    return sized(0x50, len(text)) + text


def wide_obj(text: str) -> bytes:
    raw = text.encode("utf-16-be")
    return sized(0x60, len(raw) // 2) + raw


COUNTED = bplist([bytes([0xD1, 1, 2]), ascii_obj(b"Program"), ascii_obj(b"/usr/bin/true"), ascii_obj(b"spare")])
BENIGN = pair(b"/usr/bin/true")
ARGUMENTS = b"<key>ProgramArguments</key><array><string>" + IMPLANT.encode() + b"</string></array>"
KINDS = {"Label": "local.kinds", "Program": IMPLANT, "ProgramArguments": ["implant", "-v", "a > b & c", ""],
         "KeepAlive": {"SuccessfulExit": False, "Crashed": True}, "RunAtLoad": True, "StartInterval": 300, "Nice": -5,
         "Big": 2**63, "Ratio": 1.5, "Since": datetime.datetime(2026, 12, 22, 9, 30), "Token": bytes(80),
         "NoToken": b"", "None": {}, "Nothing": [], "WatchPaths": [], "QueueDirectories": []}
BOTH_TRUE = {"Label": "local.agent", "ProgramArguments": [IMPLANT], "RunAtLoad": True, "KeepAlive": True}
# what `plutil -convert xml1` wrote on macOS 26 for a stand-in item
PLUTIL = b"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
\t<key>KeepAlive</key>
\t<dict>
\t\t<key>Crashed</key>
\t\t<true/>
\t</dict>
\t<key>Label</key>
\t<string>local.kinds</string>
\t<key>None</key>
\t<dict/>
\t<key>Program</key>
\t<string>/private/tmp/.h/implant</string>
\t<key>ProgramArguments</key>
\t<array>
\t\t<string>implant</string>
\t\t<string>a &gt; b &amp; c</string>
\t\t<string></string>
\t</array>
\t<key>Since</key>
\t<date>2026-12-22T09:30:00Z</date>
\t<key>Token</key>
\t<data>
\tAAH+/w==
\t</data>
</dict>
</plist>
"""
# what `plutil -convert binary1` wrote on macOS 26 for BOTH_TRUE: its table holds `true` twice, and nobody names the
# second one
PLUTIL_BINARY = bytes.fromhex(
    "62706c6973743030d401020304050708075f101050726f6772616d417267756d656e7473594b656570416c697665554c6162"
    "656c5952756e41744c6f6164a1065f10172f707269766174652f746d702f2e682f696d706c616e74095b6c6f63616c2e6167"
    "656e74090811242e343e405a5b670000000000000101000000000000000a00000000000000000000000000000068")
STARTS = [bytes([0xD1, 1, 2]), ascii_obj(b"Program"), ascii_obj(IMPLANT.encode())]     # other objects are put beside it


UNDERSTOOD = {
    "plistlib's XML": ORDINARY,
    "plistlib's binary": binary(Label="a", Program=IMPLANT),
    "a byte-order mark before": b"\xef\xbb\xbf" + ORDINARY,
    "blank space before": b"\n  \t" + ORDINARY,
    "a byte-order mark, then blank space": b"\xef\xbb\xbf\n\n" + ORDINARY,
    "bytes after the closing tag": ORDINARY + b"\ntrailing bytes",
    "no declaration, no DOCTYPE": plain(IMPLANT.encode()),
    "a DOCTYPE, no declaration": DOCTYPE + plain(IMPLANT.encode()),
    "an encoding written in lower case": b'<?xml version="1.0" encoding="utf-8"?>' + plain(IMPLANT.encode()),
    "a declaration without an encoding": b"<?xml version='1.0'?>" + plain(IMPLANT.encode()),
    "the five named entities": HEAD + plain(b"/private/tmp/.h/a&amp;b&lt;c&gt;d&quot;e&apos;f").replace(
        b"a&amp;b&lt;c&gt;d&quot;e&apos;f", b"a&amp;b&lt;c&gt;d&quot;e&apos;f"),
    "non-ASCII text": HEAD + plain("/private/tmp/.h/café/日本".encode()),
    "every kind of value, as plistlib writes it": plistlib.dumps(KINDS),
    "every kind of value, in plistlib's binary": plistlib.dumps(KINDS, fmt=plistlib.FMT_BINARY),
    "what plutil writes": PLUTIL,
    "the DOCTYPE of older tools": HEAD + DOCTYPE.replace(b"Apple//", b"Apple Computer//") + plain(IMPLANT.encode()),
    "a bare '>' in a <string> and in a <key>": item_of(pair(b"x>y", b"a>b") + pair(b"/private/tmp/.h/a>b]]c")),
    "empty elements": item_of(pair(IMPLANT.encode()) + b"<key>Label</key><string/><key>ProgramArguments</key><array/>"
                              b"<key>a</key><dict/><key>b</key><string></string><key>c</key><array></array>"),
    "the same keys in a nested dictionary":
        item_of(b"<key>Sub</key><dict>" + BENIGN + ARGUMENTS + b"</dict>" + pair(IMPLANT.encode())),
    "a text named twice in a binary file": binary(ProgramArguments=[IMPLANT, "-v", "x", "-v"], Program=IMPLANT),
    "long texts and many keys in a binary file":
        binary(Program=IMPLANT, A="x" * 300, B="é" * 70_000, C=bytes(300), D={f"k{n}": n for n in range(300)}),
    "comments where vendors write them":
        HEAD + b"<!-- a licence -->\n" + DOCTYPE + b"<!--\n\thow to install it\n-->\n"
        + plain(IMPLANT.encode()).replace(b"<dict>", b"<dict>\n\t<!-- what it starts -->\n\t")
        + b"\n<!-- vim: ft=xml -->\n",
    "a comment first, and no declaration": b"<!-- a note -->\n" + DOCTYPE + plain(IMPLANT.encode()),
    "<true /> and <false />": item_of(pair(IMPLANT.encode()) + b"<key>RunAtLoad</key><true /><key>KeepAlive</key><dict>"
                                      b"<key>Crashed</key><false /></dict>"),
    "what plutil writes in binary, a second `true` named by nobody": PLUTIL_BINARY,
    "a real of 4 bytes in a binary file": bplist([bytes([0xD2, 1, 2, 3, 4]), ascii_obj(b"Program"), ascii_obj(b"x"),
                                                  ascii_obj(IMPLANT.encode()), b"\x22" + struct.pack(">f", 1.5)]),
    "an empty list and an empty dictionary in two places each": bplist(
        [bytes([0xD5, 1, 2, 3, 4, 5, 6, 7, 7, 8, 8]), ascii_obj(b"Program"), *map(ascii_obj, (b"a", b"b", b"c", b"d")),
         ascii_obj(IMPLANT.encode()), b"\xa0", b"\xd0"]),
    "a binary file whose top object is not the first":
        bplist([ascii_obj(b"Program"), ascii_obj(IMPLANT.encode()), bytes([0xD1, 0, 1])], top=2),
    "binary objects that hold nothing and that nobody names":
        bplist([*STARTS, ascii_obj(b"spare"), wide_obj("é"), b"\x09", b"\x10\x07", b"\x41x", b"\xa0", b"\xd0"]),
}

NOT_UNDERSTOOD = {
    # the re-review's five shapes on which plistlib and the loader read different programs
    "a DOCTYPE with a quoted '>' hiding a document":
        b'<?xml version="1.0"?><!DOCTYPE plist SYSTEM "x>' + plain(IMPLANT.encode()) + b'<!--">'
        + plain(b"/usr/bin/true"),
    "a hexadecimal character reference": HEAD + plain(b"/private/tmp/.h/to&#x6F;&#x6C;"),
    "a binary key 'Program' + NUL": bplist([bytes([0xD2, 1, 3, 2, 4]), ascii_obj(b"Program\x00x"),
                                            ascii_obj(IMPLANT.encode()), ascii_obj(b"ProgramArguments"),
                                            bytes([0xA1, 5]), ascii_obj(b"/usr/bin/true")]),
    "a carriage return inside a value": HEAD + plain(b"/private/tmp/.h/a\rb"),
    "an 8-bit encoding declared over UTF-8 bytes":
        b'<?xml version="1.0" encoding="ISO-8859-1"?>' + plain("/private/tmp/.caché/implant".encode()),
    # and more outside the subset
    "a decimal character reference": HEAD + plain(b"/usr&#47;bin/true"),
    "an entity": b'<?xml version="1.0"?><!DOCTYPE plist [<!ENTITY p "/x">]><plist><dict>' + pair(b"&p;")
                 + b"</dict></plist>",
    "an undeclared entity": HEAD + plain(b"&e;"),
    "a DOCTYPE with an inline subset": b'<?xml version="1.0"?><!DOCTYPE plist [ ]>' + plain(b"/x"),
    "a DOCTYPE in lower case": b'<?xml version="1.0"?><!doctype plist>' + plain(b"/x"),
    "a comment before the declaration": b"<!-- c -->\n" + ORDINARY,
    "a comment holding '--'": HEAD + b"<!-- a -- b -->" + plain(b"/x"),
    "a CDATA section": HEAD + b"<plist><dict><key>Program</key><string><![CDATA[/x]]></string></dict></plist>",
    "a processing instruction inside": HEAD + b"<plist><?pi x?><dict>" + pair(b"/x") + b"</dict></plist>",
    "a processing instruction before": HEAD + b"<?note hello?>" + plain(b"/x"),
    "a carriage return between elements": ORDINARY.replace(b"\n", b"\r\n"),
    "a carriage return in a value the organ does not read":
        HEAD + b"<plist><dict><key>Other</key><string>a\rb</string>" + pair(IMPLANT.encode()) + b"</dict></plist>",
    "a NUL after the document": ORDINARY + b"\0",
    "bytes that are not UTF-8": HEAD + plain(b"/private/tmp/caf\xe9"),
    "a bogus encoding name": b'<?xml version="1.0" encoding="x-nothing"?>' + plain(b"/x"),
    "UTF-16": ORDINARY.decode().replace("UTF-8", "UTF-16").encode("utf-16"),
    "blank space before a byte-order mark": b"\n\xef\xbb\xbf" + ORDINARY,
    "a NUL before": b"\0" + ORDINARY,
    "a form feed before": b"\x0c" + ORDINARY,
    "a duplicate key in XML": HEAD + b"<plist><dict>" + pair(b"/usr/bin/true") + pair(IMPLANT.encode())
                              + b"</dict></plist>",
    "a duplicate key in binary": bplist([bytes([0xD2, 1, 1, 2, 3]), ascii_obj(b"Program"),
                                         ascii_obj(b"/usr/bin/true"), ascii_obj(IMPLANT.encode())]),
    "a header bplist01": binary(Program=IMPLANT).replace(b"bplist00", b"bplist01"),
    "blank space before a binary plist": b"\n" + binary(Program=IMPLANT),
    "a tab inside Program": HEAD + plain(b"/private/tmp/.h/a\tb"),
    "a newline inside Label": HEAD + b"<plist><dict><key>Label</key><string>a\nb</string>" + pair(b"/x")
                              + b"</dict></plist>",
    "a control character in a binary text": binary(ProgramArguments=["/bin/sh", "/tmp/a\x00b.sh"]),
    "a C1 control character": HEAD + plain("/private/tmp/.h/a\u0085b".encode()),
    "a binary key with a control character": bplist([bytes([0xD1, 1, 2]), ascii_obj(b"Pro\x01gram"),
                                                     ascii_obj(b"/x")]),
    "a document that is not closed": HEAD + b"<plist><dict>" + pair(b"/x"),
    "a <plist> look-alike": HEAD + b"<plistx><dict>" + pair(b"/x") + b"</dict></plistx>",
    "the old plain-text form": b'{ Program = "/usr/bin/true"; }',
    # the loader ends a start tag at its first '>', and knows an element by the beginning of its name
    "an attribute value holding '>' on the key Program":
        item_of(pair(b"x", b"Label") + b'<key a=">">Program</key><string>/usr/bin/true</string>' + ARGUMENTS),
    "a <dict1> around the key Program": item_of(ARGUMENTS + b"<key></key><dict1>" + BENIGN + b"</dict1>"),
    "an <array1> around the value of Program":
        item_of(b"<key>Program</key><array1><string>/usr/bin/true</string></array1>" + ARGUMENTS),
    # an attribute is never trusted
    "an attribute on <key>": item_of(b'<key a="b">Program</key><string>/x</string>'),
    "an attribute on <string>": item_of(b'<key>Program</key><string a="b">/x</string>'),
    "an attribute on <dict>": item_of(BENIGN).replace(b"<dict>", b'<dict a="b">'),
    "an attribute on <array>": item_of(ARGUMENTS).replace(b"<array>", b'<array a="b">'),
    **{f"the opening tag {opening.decode()!r}": item_of(BENIGN, opening) for opening in (
        b'<plist version="1.0" a="b">', b'<plist a="b" version="1.0">', b'<plist a="b">', b"<plist version='1.0'>",
        b'<plist version="1.0" >', b'<plist  version="1.0">', b'<plist version = "1.0">', b'<plist\nversion="1.0">',
        b"<plist >", b'<plist version="1.1">', b'<plist version="">', b'<plist version="1.0>">')},
    # every other tag is spelled as the tools spell it, and stands where they put it
    "blank space in <key >": item_of(b"<key >Program</key><string>/x</string>"),
    "blank space in </key >": item_of(b"<key>Program</key ><string>/x</string>"),
    **{f"the tag {tag.decode()!r}": item_of(BENIGN + b"<key>x</key>" + tag) for tag in (
        b"<true  />", b"<true\t/>", b"<true\n/>", b"<true/ >", b"< true/>", b"<true ></true>", b"<false  />",
        b"<string />", b"<array />", b"<dict />")},
    "names in another letter case": item_of(BENIGN + b"<Key>Program</Key><String>/x</String>"),
    "an element that is no plist's": item_of(BENIGN + b"<x/>"),
    "an element with a dot in its name": item_of(BENIGN + b"<a.b>x</a.b>"),
    "<true></true>": item_of(BENIGN + b"<key>RunAtLoad</key><true></true>"),
    "<key/>": item_of(b"<key/><string>x</string>" + BENIGN),
    "<data/>": item_of(BENIGN + b"<key>x</key><data/>"),
    "an empty key without a value": item_of(b"<key></key>" + BENIGN),
    "a key without a value": item_of(BENIGN + b"<key>x</key>"),
    "an element inside a <string>": item_of(b"<key>Program</key><string>/x<x/></string>"),
    "a <string> inside a <string>": item_of(ARGUMENTS.replace(b"</string>", b"<string>/x</string></string>")),
    "a <string> around a <string>":
        item_of(b"<key>ProgramArguments</key><array><string><string>/x</string></string></array>"),
    "text between two elements": item_of(b"<key>Program</key>x<string>/x</string>"),
    "']]>' in a text": item_of(pair(b"/x]]>y")),
    "a date without its time": item_of(BENIGN + b"<key>x</key><date>2026-12-22Z</date>"),
    "data that is not base64": item_of(BENIGN + b"<key>x</key><data>QU*JD</data>"),
    "a second document": item_of(BENIGN) + item_of(pair(IMPLANT.encode())),
    "a tag after the closing tag": item_of(BENIGN) + b"</dict></plist>",
    "a newline after <?xml": b'<?xml\nversion="1.0"?>' + plain(b"/x"),
    "a DOCTYPE of another name": b"<!DOCTYPE dict>" + plain(b"/x"),
    "a newline after <!DOCTYPE": b"<!DOCTYPE\nplist>" + plain(b"/x"),
    # a binary file is laid out as the tools lay it out: the loader drops a byte-order mark and takes a length of 16
    # bytes, where plistlib keeps the mark and reads the length as 0
    "a binary key Program behind a byte-order mark": bplist(
        [bytes([0xD2, 1, 2, 3, 4]), wide_obj("\ufeffProgram"), ascii_obj(b"ProgramArguments"),
         ascii_obj(IMPLANT.encode()), bytes([0xA1, 5]), ascii_obj(b"/usr/bin/true")]),
    "a binary Program behind a byte-order mark": bplist(
        [bytes([0xD1, 1, 2]), ascii_obj(b"Program"), wide_obj("\ufeff/usr/bin/true")]),
    "a binary Program behind a swapped byte-order mark": bplist(
        [bytes([0xD1, 1, 2]), ascii_obj(b"Program"), wide_obj("\ufffe/usr/bin/true")]),
    "a binary Program with a length of 16 bytes": bplist(
        [bytes([0xD1, 1, 2]), ascii_obj(b"Program"),
         b"\x5f\x14" + bytes([0] * 15 + [len(IMPLANT)]) + IMPLANT.encode()]),
    "a binary dictionary with a length of 16 bytes": bplist(
        [b"\xdf\x14" + bytes([0] * 15 + [1]) + bytes([1, 2]), ascii_obj(b"Program"), ascii_obj(IMPLANT.encode())]),
    "a binary length that is no number": bplist(
        [bytes([0xD1, 1, 2]), ascii_obj(b"Program"), b"\x5f\x50\x02/x"]),
    "a binary Program that is null": bplist(
        [bytes([0xD2, 1, 2, 3, 4]), ascii_obj(b"Program"), ascii_obj(b"ProgramArguments"), b"\0", bytes([0xA1, 5]),
         ascii_obj(b"/usr/bin/true")]),
    "a binary object of a kind no tool writes": bplist(
        [bytes([0xD2, 1, 2, 3, 4]), ascii_obj(b"Program"), ascii_obj(b"x"), ascii_obj(b"/usr/bin/true"), b"\x80\x05"]),
    "a spare byte between two binary objects": bplist(
        [bytes([0xD1, 1, 2]), ascii_obj(b"Program") + b"\0", ascii_obj(b"/usr/bin/true")]),
    "a spare byte after the last binary object": bplist(
        [bytes([0xD1, 1, 2]), ascii_obj(b"Program"), ascii_obj(b"/usr/bin/true") + b"\0"]),
    "a spare byte before the binary trailer": binary(Program=IMPLANT)[:-32] + b"\0" + binary(Program=IMPLANT)[-32:],
    "a binary object that the trailer does not count":
        COUNTED[:-24] + (3).to_bytes(8, "big") + COUNTED[-16:],
    "a binary trailer that says more": binary(Program=IMPLANT)[:-32] + b"\1" + binary(Program=IMPLANT)[-31:],
    # no byte of a binary file has two owners, and no list or dictionary two places
    "a binary list that holds itself": bplist([bytes([0xD2, 1, 2, 3, 4]), ascii_obj(b"Program"), ascii_obj(b"x"),
                                               ascii_obj(b"/usr/bin/true"), bytes([0xA1, 4])]),
    "a binary dictionary that holds itself": bplist([bytes([0xD2, 1, 2, 3, 0]), ascii_obj(b"Program"),
                                                     ascii_obj(b"x"), ascii_obj(b"/usr/bin/true")]),
    "a full binary list held twice": bplist([bytes([0xD3, 1, 2, 3, 4, 5, 5]), ascii_obj(b"Program"), ascii_obj(b"x"),
                                             ascii_obj(b"y"), ascii_obj(b"/usr/bin/true"), bytes([0xA1, 4])]),
    "a full binary dictionary held twice": bplist([bytes([0xD3, 1, 2, 3, 4, 5, 5]), ascii_obj(b"Program"),
                                                   ascii_obj(b"x"), ascii_obj(b"y"), ascii_obj(b"/usr/bin/true"),
                                                   bytes([0xD1, 2, 4])]),
    # and none that holds something is left unnamed: plistlib never looks there, and the loader cannot be asked safely
    "a binary list nobody names, that holds itself": bplist([*STARTS, bytes([0xA1, 3])]),
    "two binary lists nobody names, each in the other": bplist([*STARTS, bytes([0xA1, 4]), bytes([0xA1, 3])]),
    "a binary list nobody names, that names an object beyond the table": bplist([*STARTS, bytes([0xA1, 9])]),
    "a binary dictionary nobody names": bplist([*STARTS, bytes([0xD1, 1, 2])]),
    "a binary list that names the top object": bplist(
        [bytes([0xA1, 1]), bytes([0xD1, 2, 3]), ascii_obj(b"Program"), ascii_obj(b"/usr/bin/true")], top=1),
    "a binary list that names an object beyond the table": bplist(
        [bytes([0xD2, 1, 2, 3, 4]), ascii_obj(b"Program"), ascii_obj(b"x"), ascii_obj(b"/usr/bin/true"),
         bytes([0xA1, 9])]),
    "a binary file with one text in two objects": bplist([bytes([0xD2, 1, 2, 3, 4]), ascii_obj(b"Program"),
                                                          ascii_obj(b"Label"), ascii_obj(b"/usr/bin/true"), 3]),
    "a binary key that is no text, in a nested dictionary":
        bplist([bytes([0xD2, 1, 2, 3, 4]), ascii_obj(b"Program"), ascii_obj(b"x"), ascii_obj(b"/usr/bin/true"),
                bytes([0xD1, 5, 5]), bytes([0x10, 7])]),
    "binary arguments that add up to more than the kernel takes":
        bplist([bytes([0xD1, 1, 2]), ascii_obj(b"ProgramArguments"), sized(0xA0, 600) + bytes([3]) * 600,
                ascii_obj(b"x" * 2000)]),
}


@pytest.mark.parametrize("name", list(UNDERSTOOD))
def test_the_subset_is_understood(guard, agents, name):
    data = UNDERSTOOD[name]
    path = agents / "a.plist"
    path.write_bytes(data)
    item = read_item(path, "user-agent", guard)
    assert item.readable, name
    assert item.program.startswith("/private/tmp/.")


@pytest.mark.parametrize("name", list(NOT_UNDERSTOOD))
def test_everything_outside_the_subset_is_not_understood(guard, agents, name):
    data = NOT_UNDERSTOOD[name]
    path = agents / "a.plist"
    path.write_bytes(data)
    item = read_item(path, "user-agent", guard)
    assert item == Item(str(path), "user-agent", not_a_plist(data), False, None, None, None, "unknown", False), name


def test_the_named_entities_are_read(guard, agents):
    path = agents / "a.plist"
    path.write_bytes(UNDERSTOOD["the five named entities"])
    assert read_item(path, "user-agent", guard).program == "/private/tmp/.h/a&b<c>d\"e'f"


def test_one_item_costs_one_parse(guard, agents, monkeypatch):
    calls = []
    real = plistlib.load                                  # loads goes through it too

    def counted(source, **kwargs):
        calls.append(1)
        return real(source, **kwargs)
    monkeypatch.setattr(startup.plistlib, "load", counted)
    for data in (ORDINARY, b"\n" + ORDINARY, binary(Program="/x"), HEAD + plain(b"&e;")):
        calls.clear()
        path = agents / "a.plist"
        path.write_bytes(data)
        read_item(path, "user-agent", guard)
        assert len(calls) <= 1


# --- fix round 2: the script stored like the program (N1) -----------------------------------------------------------

def test_a_script_behind_a_link_is_stored_with_links_followed(guard, agents, tmp_path):
    real = script_file(tmp_path / "real", "job.sh")
    (tmp_path / "alias").symlink_to(tmp_path / "real")
    path = plist(agents / "a.plist", ProgramArguments=["/bin/sh", f"{tmp_path}/alias/job.sh"])
    item = read_item(path, "user-agent", guard)
    assert item.script == str(guard.resolve(real)) and item.inline is False


def test_a_script_in_a_guarded_folder_is_taken_as_its_hint_and_untouched(guard, home, agents, monkeypatch):
    documents = home / "Documents"
    script_file(documents, "job.sh")
    path = plist(agents / "a.plist", ProgramArguments=["/bin/sh", f"{documents}/../Documents/job.sh"])
    ids = sense_touch.guarded_ids([documents])
    seen = []
    sense_touch.record(monkeypatch, seen)
    item = read_item(path, "user-agent", guard)
    monkeypatch.undo()
    assert sense_touch.touches(seen, ids) == []
    assert seen, "the read of the item was recorded"
    assert item.script == safety.canonical_hint(f"{documents}/job.sh") and item.inline is False


def test_a_guarded_claim_without_a_script_extension_is_not_stored(guard, home, agents):
    documents = home / "Documents"
    script_file(documents, "job")
    path = plist(agents / "a.plist", ProgramArguments=["/bin/sh", f"{documents}/job"])
    item = read_item(path, "user-agent", guard)
    assert item.script is None and item.inline is True


def test_a_script_extension_in_another_letter_case_counts_when_guarded(guard, home, agents):
    path = plist(agents / "a.plist", ProgramArguments=["/bin/sh", f"{home}/Documents/JOB.SH"])
    assert read_item(path, "user-agent", guard).script == safety.canonical_hint(f"{home}/Documents/JOB.SH")


# --- fix round 2: what the item starts is in its fingerprint (N2) ----------------------------------------------------

def test_the_fingerprint_covers_what_the_item_starts(guard, agents, tmp_path):
    script = script_file(tmp_path / "s", "job.sh")
    path = plist(agents / "a.plist", ProgramArguments=["/bin/sh", str(script)])
    item = read_item(path, "user-agent", guard)
    assert item.fingerprint == fp(path.read_bytes(), item.program, item.script, item.program_location)
    assert item.script is not None and item.program_location != "unknown"


def test_a_repointed_program_link_is_changed(guard, agents, tmp_path):
    for version in ("v1", "v2"):
        (tmp_path / version).mkdir()
        (tmp_path / version / "tool").write_bytes(b"")
    (tmp_path / "cur").symlink_to(tmp_path / "v1")
    path = plist(agents / "a.plist", Program=f"{tmp_path}/cur/tool")
    organ = StartupOrgan(guard, {})
    (ev,) = organ.poll(NOW)
    assert ev.attrs["program"] == str(guard.resolve(tmp_path / "v1" / "tool"))
    saved = organ.snapshot()
    (tmp_path / "cur").unlink()
    (tmp_path / "cur").symlink_to(tmp_path / "v2")
    (ev,) = organ.poll(NOW + 60)
    assert ev.attrs["change"] == "changed" and ev.attrs["program"] == str(guard.resolve(tmp_path / "v2" / "tool"))
    assert organ.poll(NOW + 120) == []
    (ev,) = StartupOrgan(guard, saved).poll(NOW + 180)                     # the same change, made while down
    assert ev.subject == subject(path) and ev.attrs["change"] == "changed"


def test_a_repointed_script_link_is_changed(guard, agents, tmp_path):
    for version in ("v1", "v2"):
        script_file(tmp_path / version, "job.sh")
    (tmp_path / "cur").symlink_to(tmp_path / "v1")
    plist(agents / "a.plist", ProgramArguments=["/bin/sh", f"{tmp_path}/cur/job.sh"])
    organ = StartupOrgan(guard, {})
    organ.poll(NOW)
    (tmp_path / "cur").unlink()
    (tmp_path / "cur").symlink_to(tmp_path / "v2")
    (ev,) = organ.poll(NOW + 60)
    assert ev.attrs["change"] == "changed" and ev.attrs["script"] == str(guard.resolve(tmp_path / "v2" / "job.sh"))


def test_a_program_that_appears_later_is_changed(guard, agents, tmp_path):
    path = plist(agents / "a.plist", Program=f"{tmp_path}/later/tool")
    organ = StartupOrgan(guard, {})
    (ev,) = organ.poll(NOW)
    assert ev.attrs["program_location"] == "unknown"
    (tmp_path / "later").mkdir()
    (tmp_path / "later" / "tool").write_bytes(b"")
    (ev,) = organ.poll(NOW + 60)
    assert ev.subject == subject(path) and ev.attrs["change"] == "changed"
    assert ev.attrs["program_location"] == guard.location_class(str(guard.resolve(tmp_path / "later" / "tool")))


# --- fix round 2: inline and the Minors -------------------------------------------------------------------------------

def test_inline_only_for_an_interpreter_without_a_stored_script(guard, agents, tmp_path):
    script = script_file(tmp_path / "s", "job.sh")
    cases = {
        "inline.plist": (["/bin/sh", "-c", "echo hi"], True),
        "relative.plist": (["/bin/sh", "job.sh"], True),
        "bare.plist": (["/bin/sh"], True),
        "script.plist": (["/bin/sh", str(script)], False),
        "later.plist": (["/bin/sh", str(script.with_name("later.sh"))], False),
        "binary.plist": (["/usr/bin/true", "-c", "x"], False),
    }
    for name, (arguments, _) in cases.items():
        plist(agents / name, ProgramArguments=arguments)
    (agents / "broken.plist").write_bytes(b"garbage")
    found = items_of(StartupOrgan(guard, {}).poll(NOW))
    assert {k.rsplit("/", 1)[1]: e.attrs["inline"] for k, e in found.items()} == \
        {**{name: inline for name, (_, inline) in cases.items()}, "broken.plist": False}


def test_a_program_that_does_not_exist_has_location_unknown(guard, home, agents):
    run = f"{home}/Applications/Nothing.app/Contents/MacOS/run"
    path = plist(agents / "a.plist", Program=run)
    item = read_item(path, "user-agent", guard)
    assert item.program == str(guard.resolve(Path(run))) and item.program_location == "unknown"
    assert guard.location_class(run) == "applications"                       # what the written text would give


def test_a_removed_item_known_from_the_record_is_not_inline(guard, agents):
    (ev,) = StartupOrgan(guard, {str(agents / "a.plist"): "0" * 64}).poll(NOW)
    assert ev.attrs["change"] == "removed" and ev.attrs["inline"] is False and ev.attrs["followed"] is True


# --- closing round: where a comment may stand, and which binary files are one tree ------------------------------------

# a document that holds every element, without blank space, cut at its tags
WHOLE = re.findall(rb"<[^>]*>|[^<]+", item_of(
    pair(b"local.whole", b"Label") + pair(IMPLANT.encode())
    + b"<key>ProgramArguments</key><array><string>implant</string><string></string><string/></array>"
      b"<key>a</key><dict><key>b</key><true/><key>c</key><false/></dict><key>d</key><integer>5</integer>"
      b"<key>e</key><real>1.5</real><key>f</key><date>2026-12-22T09:30:00Z</date><key>g</key><data>QUJD</data>"
      b"<key>h</key><array></array><key>i</key><dict></dict><key>j</key><array/><key>k</key><dict/>")
    .replace(b"\n", b""))
BEGINNINGS = (WHOLE, WHOLE[1:], WHOLE[:1] + WHOLE[2:], WHOLE[2:])   # whole; no declaration; no DOCTYPE; neither
COMMENTS = {"empty": b"", "a note": b" a note ", "lines": b"\n\ta\n\tb\n", "single dashes": b" a-b - c ",
            "a dash first": b"-a", "text like an element": b" key Program /key string /usr/bin/true /string ",
            "quotes and wide letters": " it's \"é日本😀".encode(), "a long one": b"x-" * 2000 + b"x"}
OTHER_COMMENTS = [b"<!-- a -- b -->", b"<!-- a --->", b"<!-->", b"<!--->", b"<!----->", b"<!-- a -- >", b"<!-- a --",
                  b"<!-- a", b"<!- a -->", b"<! a >", b"<!-- a > b -->", b"<!-- a < b -->", b"<!-- <key>a</key> -->",
                  b"<!-- a & b -->", b"<!-- a &amp; b -->"]


def put_everywhere(comment: bytes, parts: list[bytes]) -> dict[str, tuple[bytes, bool]]:
    """The document with the comment at each of its boundaries, and whether a tag may stand there too: not in an element
    that holds text, and not before the declaration."""
    found = {}
    for at in range(len(parts) + 1):
        before, after = b"".join(parts[at - 1:at] if at else []), b"".join(parts[at:at + 1])
        in_a_text = before in (b"<key>", b"<string>", b"<integer>", b"<real>", b"<date>", b"<data>") \
            or before[:1] not in (b"", b"<")
        found[f"{at}: {before.decode()} . {after.decode()}"] = (
            b"".join(parts[:at]) + comment + b"".join(parts[at:]), not in_a_text and not after.startswith(b"<?xml"))
    return found


def commented() -> list[tuple[str, bytes, bool]]:
    """Each of COMMENTS alone, amid blank space and three in a row, at every boundary."""
    found = []
    for name, text in COMMENTS.items():
        comment = b"<!--" + text + b"-->"
        for put in (comment, b"\n " + comment + b"\t\n", comment * 3):
            for parts in BEGINNINGS:
                found += [(f"{name}, {place}", *kept) for place, kept in put_everywhere(put, parts).items()]
    return found


def test_a_comment_is_read_where_a_tag_may_stand_and_nowhere_else():
    whole = organ_values(b"".join(WHOLE))
    assert whole == {"top": "dict", "Label": "local.whole", "Program": IMPLANT, "ProgramArguments": ["implant", "", ""]}
    for place, data, free in commented():
        assert organ_values(data) == (whole if free else None), place


@pytest.mark.parametrize("comment", OTHER_COMMENTS)
def test_a_comment_of_another_form_is_read_nowhere(comment):
    for parts in BEGINNINGS:
        for place, (data, _) in put_everywhere(comment, parts).items():
            assert organ_values(data) is None, place


def test_no_expression_repeats_a_group_possessively():
    """Python before 3.11.5 loses its place in such a repeat: a comment would never be read there."""
    patterns = [value.pattern for value in vars(startup).values() if isinstance(value, re.Pattern)]
    assert len(patterns) > 5
    assert [pattern for pattern in patterns if re.search(r"\)(?:[*+?]|\{[0-9,]+\})\+", pattern)] == []


# a binary file with a list in a dictionary, a list in a list, an empty one of each, and texts named more than once
LINKED = [bytes([0xD5, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10]), ascii_obj(b"Program"), ascii_obj(b"ProgramArguments"),
          *map(ascii_obj, (b"a", b"b", b"c")), ascii_obj(IMPLANT.encode()), bytes([0xA2, 6, 11]), bytes([0xD1, 3, 12]),
          bytes([0xA3, 13, 14, 15]), b"\x09", ascii_obj(b"-v"), bytes([0xA1, 10]), bytes([0xA1, 11]), b"\xa0", b"\xd0"]


def rewired(rng: random.Random) -> list[bytes]:
    """The objects of that file, up to three of whose references name another object, or one beyond the table."""
    objects = [bytearray(data) for data in LINKED]
    for _ in range(rng.randrange(4)):
        holder = rng.choice([data for data in objects if data[0] & 0xF0 in (0xA0, 0xD0) and len(data) > 1])
        holder[rng.randrange(1, len(holder))] = rng.randrange(len(objects) + 1)
    return [bytes(data) for data in objects]


def one_tree(objects: list[bytes]) -> bool:
    """The rule, told plainly: who follows every reference from the top one comes to an end, and has met every list and
    dictionary that holds something exactly once."""
    full = [number for number, data in enumerate(objects) if data[0] & 0xF0 in (0xA0, 0xD0) and len(data) > 1]
    met: list[int] = []

    def follow(number: int, above: tuple[int, ...]) -> None:
        if number in above or number >= len(objects):
            raise ValueError
        if number in full:
            met.append(number)
            for named in objects[number][1:]:
                follow(named, (*above, number))
    try:
        follow(0, ())
    except ValueError:
        return False
    return sorted(met) == full


def test_a_binary_file_is_understood_only_when_it_is_one_tree():
    rng, trees = random.Random(64), 0
    for _ in range(4000):
        objects = rewired(rng)
        data, tree = bplist(objects), one_tree(objects)
        trees += tree
        assert startup._laid_out(data) or not tree, objects                  # no tree is refused for its shape
        assert tree or organ_values(data) is None, objects                   # and nothing else is understood
    assert 1000 < trees < 3000


# --- closing round 2: a program or a script the guard does not follow to its end --------------------------------------

def linked(link: Path, target) -> str:
    link.symlink_to(target)
    return str(link)


FAR = "./" * 200                                             # more names than one walk takes; the kernel takes them
# How an item can name `job.sh` in the folder `s` of the home so that the guard leaves the path before its end, and the
# guard's reason. The kernel comes to a file by the first five.
UNFOLLOWED = {
    "a link of 200 names": (lambda home, s: linked(s / "l.sh", FAR + "job.sh"), "bad_path"),
    "a folder behind such a link": (lambda home, s: linked(home / "go", FAR + "s") + "/job.sh", "bad_path"),
    "a link into a guarded folder": (lambda home, s: linked(s / "l.sh", home / "Documents" / "job.sh"), "guarded"),
    "the same, without a script's extension":
        (lambda home, s: linked(s / "l", home / "Documents" / "job.sh"), "guarded"),
    "through a guarded folder and out again": (lambda home, s: f"{home}/Documents/../s/job.sh", "guarded"),
    "links in a circle": (lambda home, s: linked(s / "m.sh", "l.sh") and linked(s / "l.sh", "m.sh"), "loop"),
    "a name below a file": (lambda home, s: f"{s}/job.sh/x.sh", "bad_path"),
}


@pytest.fixture(params=list(UNFOLLOWED))
def unfollowed(request, home):
    """The path as the item names it, and the guard's reason."""
    make, why = UNFOLLOWED[request.param]
    script_file(home / "Documents")
    return make(home, script_file(home / "s").parent), why


def test_an_item_whose_program_is_not_followed_is_not_read_and_keeps_its_names(guard, agents, unfollowed):
    claimed, why = unfollowed
    path = plist(agents / "a.plist", Label="a", Program=claimed)
    hint = safety.canonical_hint(claimed)
    organ = StartupOrgan(guard, {})
    (ev,) = organ.poll(NOW)
    assert dict(ev.attrs) == {"change": "new", "scope": "user-agent", "readable": False, "why": f"unfollowed:{why}",
                              "label": "a", "program": hint, "program_location": "unknown", "script": None,
                              "inline": False, "followed": False}
    assert organ.snapshot() == {str(path): fp(path.read_bytes(), hint, None, "unknown", why, "")}
    assert organ.poll(NOW + 60) == StartupOrgan(guard, organ.snapshot()).poll(NOW + 120) == []        # told once


def test_an_item_whose_script_is_not_followed_is_not_read_and_keeps_its_names(guard, agents, unfollowed):
    claimed, why = unfollowed
    path = plist(agents / "a.plist", Label="a", ProgramArguments=["/bin/sh", claimed])
    script = safety.canonical_hint(claimed) if why == "guarded" and claimed.endswith(".sh") else None
    shell = str(guard.resolve(Path("/bin/sh")))
    organ = StartupOrgan(guard, {})
    (ev,) = organ.poll(NOW)
    assert dict(ev.attrs) == {"change": "new", "scope": "user-agent", "readable": False, "why": f"unfollowed:{why}",
                              "label": "a", "program": shell, "program_location": guard.location_class(shell),
                              "script": script, "inline": script is None, "followed": False}
    assert organ.snapshot() == {str(path): fp(path.read_bytes(), shell, script, guard.location_class(shell), "", why)}
    assert organ.poll(NOW + 60) == StartupOrgan(guard, organ.snapshot()).poll(NOW + 120) == []


def test_when_neither_is_followed_the_reason_is_the_programs(guard, home, agents):
    s = script_file(home / "s").parent
    far = linked(s / "l.sh", FAR + "job.sh")
    path = plist(agents / "a.plist", Program=linked(s / "sh", home / "Documents" / "sh"), ProgramArguments=["sh", far])
    (ev,) = StartupOrgan(guard, {}).poll(NOW)
    assert ev.subject == subject(path) and ev.attrs["why"] == "unfollowed:guarded"
    plist(path, Program=f"{home}/Documents/sh", ProgramArguments=["sh", far])        # taken at its word: it gives none
    (ev,) = StartupOrgan(guard, {}).poll(NOW)
    assert (ev.attrs["readable"], ev.attrs["why"], ev.attrs["followed"]) == (False, "unfollowed:bad_path", False)


@pytest.mark.parametrize("claimed", ["{home}/Documents/job.sh", "{home}/Documents/job",
                                     "{home}/Library/Application Support/x/job.sh", "/Volumes/Stick/job.sh",
                                     "/.nofollow{home}/s/job.sh", "/.resolve/2{home}/s/job.sh", "/.vol/1/2"])
def test_a_path_that_is_guarded_as_written_joins_and_is_not_followed(guard, home, agents, claimed):
    """The cell may not look there. It takes the path at its word, as before, and says that it did not follow it."""
    claimed = claimed.format(home=home)
    shell, hint = str(guard.resolve(Path("/bin/sh"))), safety.canonical_hint(claimed)
    script, place = hint if claimed.endswith(".sh") else None, guard.location_class(shell)
    organ, path = StartupOrgan(guard, {}), agents / "a.plist"
    for values, names, location, refused in (({"Program": claimed}, (hint, None), "unknown", ("guarded", "")),
                                             ({"ProgramArguments": ["/bin/sh", claimed]}, (shell, script), place,
                                              ("", "guarded"))):
        plist(path, **values)
        (ev,) = organ.poll(NOW)
        assert (ev.attrs["readable"], ev.attrs["why"], ev.attrs["followed"]) == (True, None, False)
        assert (ev.attrs["program"], ev.attrs["script"], ev.attrs["program_location"]) == (*names, location)
        assert ev.attrs["inline"] is (names == (shell, None))
        assert organ.snapshot() == {str(path): fp(path.read_bytes(), *names, location, *refused)}


def test_a_name_that_does_not_exist_yet_is_kept(guard, home, agents):
    """A script's as a program's. The guard refused nothing, so the item was followed; its place is unknown."""
    s, shell = script_file(home / "s").parent, str(guard.resolve(Path("/bin/sh")))
    linked(s / "l", "none")
    for claimed, stored in ((f"{s}/none", str(guard.resolve(s / "none"))), (f"{s}/l", str(guard.resolve(s / "none"))),
                            (f"{s}/none/../job.sh", safety.canonical_hint(f"{s}/job.sh"))):
        for values, names in (({"Program": claimed}, (stored, None)),
                              ({"ProgramArguments": ["/bin/sh", claimed]}, (shell, stored))):
            path = plist(agents / "a.plist", **values)
            organ = StartupOrgan(guard, {})
            (ev,) = organ.poll(NOW)
            assert (ev.attrs["readable"], ev.attrs["why"], ev.attrs["followed"]) == (True, None, True)
            assert (ev.attrs["program"], ev.attrs["script"]) == names
            assert (ev.attrs["program_location"], ev.attrs["inline"]) == ("unknown", False)
            assert organ.snapshot() == {str(path): fp(path.read_bytes(), *names, "unknown")}
            assert organ.poll(NOW + 60) == StartupOrgan(guard, organ.snapshot()).poll(NOW + 120) == []    # told once


@pytest.mark.parametrize("starts, placed", [(lambda path: {"Program": path}, True),
                                            (lambda path: {"ProgramArguments": ["/bin/sh", path]}, True),
                                            (lambda path: {"Program": "/.vol/1/sh", "ProgramArguments": ["sh", path]},
                                             False)],
                         ids=["the program", "the script", "the script of a program that is guarded as written"])
@pytest.mark.parametrize("down", [False, True], ids=["between two looks", "while the organ was down"])
def test_whatever_comes_to_stand_at_the_path_is_one_change(guard, home, agents, starts, placed, down):
    """No byte of the item changes. The newest event says how the item stands, whatever the look before had found. (An
    item whose program is guarded as written has no place: when its script's file comes, nothing that it says changes.)
    """
    s = script_file(home / "s").parent
    script_file(home / "Documents")
    plist(agents / "a.plist", **starts(f"{s}/start.sh"))
    states = [None, "a file", "job.sh", FAR + "job.sh", home / "Documents" / "job.sh", "start.sh"]     # and four links

    def look(organ, state):
        (s / "start.sh").unlink(missing_ok=True)
        if state == "a file":
            script_file(s, "start.sh")
        elif state is not None:
            (s / "start.sh").symlink_to(state)
        return [(ev.attrs["change"], {**ev.attrs, "change": None}) for ev in organ.poll(NOW)]
    for before in states:
        for after in states:
            organ = StartupOrgan(guard, {})
            (_, first), = look(organ, before)
            told = look(StartupOrgan(guard, organ.snapshot()) if down else organ, after)
            (_, as_new), = look(StartupOrgan(guard, {}), after)
            same = before == after or not placed and {before, after} == {None, "a file"}
            assert told == ([] if same else [("changed", as_new)]), (before, after)
            assert (first == as_new) is same, (before, after)


# --- closing round 4: a script that is not there yet ------------------------------------------------------------------

def test_a_script_that_appears_later_is_changed(guard, agents, tmp_path):
    """The item has named it all along: its place tells the change, as for a program that appears later."""
    path = plist(agents / "a.plist", ProgramArguments=["/bin/sh", f"{tmp_path}/later/job.sh"])
    shell, script = str(guard.resolve(Path("/bin/sh"))), str(guard.resolve(tmp_path / "later" / "job.sh"))
    organ = StartupOrgan(guard, {})
    (first,) = organ.poll(NOW)
    assert (first.attrs["script"], first.attrs["program_location"], first.attrs["inline"]) == (script, "unknown", False)
    script_file(tmp_path / "later")
    (ev,) = organ.poll(NOW + 60)
    assert ev.subject == subject(path)
    assert dict(ev.attrs) == {**first.attrs, "change": "changed", "program_location": guard.location_class(shell)}
    assert organ.snapshot() == {str(path): fp(path.read_bytes(), shell, script, guard.location_class(shell))}
    assert organ.poll(NOW + 120) == []


def test_a_name_that_no_file_has_is_kept_only_where_it_is_a_script_for_certain(guard, home, agents):
    """What stands behind a long option can be the value of one that the tables do not know, and no argument is stored:
    there the name needs a script's extension. (The tables know every option of one letter.)"""
    later, bash = f"{home}/s/later", str(guard.resolve(Path("/bin/bash")))
    for arguments, stored in (([later], later), (["-eu", later], later), (["-o", "pipefail", later], later),
                              ([later, "--daily"], later), (["--login", f"{later}.sh"], f"{later}.sh"),
                              (["--login", f"{later}.SH", "--daily"], f"{later}.SH"), (["--login", later], None),
                              (["--login", "-e", later], None), (["-e", "--login", later, later], None)):
        path = plist(agents / "a.plist", ProgramArguments=["/bin/bash", *arguments])
        item = read_item(path, "user-agent", guard)
        script = None if stored is None else str(guard.resolve(Path(stored)))
        place = guard.location_class(bash) if stored is None else "unknown"
        assert item == Item(str(path), "user-agent", fp(path.read_bytes(), bash, script, place), True, None, bash,
                            script, place, stored is None), arguments


BASH, NODE = Identity("platform", "platform", "com.apple.bash", None), Identity("team", "TEAM1", "node", None)


@pytest.mark.parametrize("interpreter, identity", [("/bin/sh", BASH), ("/usr/local/bin/node", NODE)],
                         ids=["sh", "node"])
def test_an_item_names_its_script_as_the_executions_organ_does(guard, home, agents, interpreter, identity):
    """The engine joins the two by that text, whether the guard followed it or not. For a name that no file has, node
    tries a few endings: the item, too, names the file that runs."""
    s, named = script_file(home / "s").parent, {}
    for name in ("app.js", "tool.js.js", "mod.mjs", "old.cjs", "both.mjs", "both.js", "run", "run.js"):
        script_file(s, name)
    script_file(home / "Documents")
    linked(s / "hid.js", home / "Documents" / "job.sh")
    endings = {"app": "app.js", "tool.js": "tool.js.js", "mod": "mod.mjs", "old": "old.cjs", "both": "both.js",
               "run": "run", "hid": "hid.js"}
    claims = [make(home, script_file(home / f"s{n}").parent) for n, (make, _) in enumerate(UNFOLLOWED.values())]
    for claim in (*claims, *(f"{s}/{name}" for name in (*endings, "job.sh", "none", "none/../job.sh")), str(s),
                  linked(s / "alias.sh", s / "job.sh"), linked(s / "late.sh", "none.sh"), f"{home}/Documents/job.sh",
                  f"{home}/Documents/job", f"/.nofollow{s}/job.sh", "/.vol/1/2"):
        argv = [interpreter, claim]
        item = read_item(plist(agents / "a.plist", ProgramArguments=argv), "user-agent", guard)
        ran = executions.recognise_script(identity, interpreter, argv, "/", guard)
        named[claim] = item.script
        if ran is None:                          # no file has the name, and nothing runs: it is kept as a program's is
            as_program = read_item(plist(agents / "a.plist", Program=claim), "user-agent", guard)
            assert (item.script, item.program_location) == (as_program.program, "unknown"), claim
        else:
            assert (item.script, item.inline) == (ran.path, ran.path is None), claim
    assert {name: Path(named[f"{s}/{name}"]).name for name in endings} == (
        endings if interpreter.endswith("node") else {name: name for name in endings})


@pytest.mark.parametrize("command", [["/opt/homebrew/bin/bun"], ["/opt/homebrew/bin/bun", "run"],
                                     ["/opt/homebrew/bin/deno", "run"]], ids=lambda command: " ".join(command)[18:])
def test_a_script_that_bun_or_deno_may_find_under_another_name_stays_inline(guard, home, agents, command):
    """bun runs app.ts for `app` and even for `app.js`, and so does deno when it is told to. The executions organ does
    not follow them there: that no file has the name does not say that nothing runs."""
    s = script_file(home / "s", "app.ts").parent
    for name, script in (("app.ts", str(guard.resolve(s / "app.ts"))), ("app", None), ("app.js", None)):
        path = plist(agents / "a.plist", ProgramArguments=[*command, f"{s}/{name}"])
        item = read_item(path, "user-agent", guard)
        assert (item.script, item.inline, item.followed) == (script, script is None, True), name


# --- fix round 2: the subset checked against the loader's own reader, contained in a child process ------------------

CHILD = r'''
import ctypes, json, sys
lib = ctypes.CDLL(None)
if not hasattr(lib, "xpc_create_from_plist"):
    sys.exit(3)
create = lib.xpc_create_from_plist
create.restype, create.argtypes = ctypes.c_void_p, [ctypes.c_char_p, ctypes.c_size_t]
lib.xpc_get_type.restype, lib.xpc_get_type.argtypes = ctypes.c_void_p, [ctypes.c_void_p]
get = lib.xpc_dictionary_get_value
get.restype, get.argtypes = ctypes.c_void_p, [ctypes.c_void_p, ctypes.c_char_p]
count = lib.xpc_array_get_count
count.restype, count.argtypes = ctypes.c_size_t, [ctypes.c_void_p]
item = lib.xpc_array_get_value
item.restype, item.argtypes = ctypes.c_void_p, [ctypes.c_void_p, ctypes.c_size_t]
text = lib.xpc_string_get_string_ptr
text.restype, text.argtypes = ctypes.c_char_p, [ctypes.c_void_p]
lib.xpc_release.argtypes = [ctypes.c_void_p]
TYPES = {ctypes.addressof(ctypes.c_void_p.in_dll(lib, name)): kind for name, kind in
         (("_xpc_type_dictionary", "dict"), ("_xpc_type_array", "array"), ("_xpc_type_string", "string"))}
kind = lambda obj: TYPES.get(lib.xpc_get_type(obj), "other")
def value(obj, nested):
    if not obj:
        return None
    k = kind(obj)
    if k == "string":
        return text(obj).decode("utf-8", "backslashreplace")
    if k == "array" and nested:
        return [value(item(obj, i), False) for i in range(count(obj))]
    return {"other": k}
def read(data):
    top = create(data, len(data))
    if not top:
        return None
    try:
        if kind(top) != "dict":
            return {"top": kind(top)}
        return {"top": "dict", **{k: value(get(top, k.encode()), True)
                                  for k in ("Label", "Program", "ProgramArguments")}}
    finally:
        lib.xpc_release(top)
while size := sys.stdin.buffer.read(4):
    print(json.dumps(read(sys.stdin.buffer.read(int.from_bytes(size, "big")))))
'''


def contained(data: bytes) -> None:
    """Raises for a binary file the loader must not see. From every object of its table, named by another or not,
    plistlib must read something that does not hold itself and does not unfold into more than 50,000 objects."""
    def size(value: object) -> int:
        if not isinstance(value, (dict, list)):
            return 1
        if id(value) not in known:
            known[id(value)] = None                       # being counted
            known[id(value)] = 1 + sum(map(size, value.values() if isinstance(value, dict) else value))
        if known[id(value)] is None:
            raise ValueError("it holds itself")
        return known[id(value)]
    for top in range(int.from_bytes(data[-24:-16], "big")):
        known: dict[int, int | None] = {}
        whole = plistlib.loads(data[:-16] + top.to_bytes(8, "big") + data[-8:], fmt=plistlib.FMT_BINARY)
        if size(whole) > 50_000:
            raise ValueError("it unfolds without end")


@pytest.mark.parametrize("objects", [
    [bytes([0xA1, 0])], [bytes([0xD1, 1, 0]), ascii_obj(b"a")],                      # a list, a dictionary in itself
    [*STARTS, bytes([0xA1, 3])], [*STARTS, bytes([0xA1, 9])],                        # the same where nobody looks
    [bytes([0xA2, n + 1, n + 1]) for n in range(40)] + [b"\x09"],                    # 2 ** 40 objects in 162 bytes
])
def test_the_loader_never_sees_a_file_without_an_end(objects):
    with pytest.raises(ValueError):
        loader_reads_many([bplist(objects)])


def loader_reads_many(items: list[bytes]) -> list:
    """The loader's reader, only in throwaway children with a two-second timeout (killed on timeout by run). A file hands
    over the items: a parent that writes into a pipe while the child writes its answers can block, and with it the
    timeout."""
    for data in items:
        if data.startswith(b"bplist"):
            contained(data)
    found = []
    for at in range(0, len(items), 500):
        with tempfile.TemporaryFile() as batch:
            batch.writelines(len(data).to_bytes(4, "big") + data for data in items[at:at + 500])
            batch.seek(0)
            done = subprocess.run([sys.executable, "-I", "-c", CHILD], stdin=batch, capture_output=True, timeout=2)
        if done.returncode == 3:
            pytest.skip("the loader's reader is not on this machine")
        assert done.returncode == 0, done.stderr[-300:]
        found += [json.loads(line) for line in done.stdout.splitlines()]
    assert len(found) == len(items)
    return found


def loader_reads(data: bytes):
    return loader_reads_many([data])[0]


def organ_values(data: bytes):
    parsed = startup._parse(data)
    if parsed is None:
        return None
    label, program, arguments = parsed
    return {"top": "dict", "Label": label, "Program": program, "ProgramArguments": arguments}


def ordinary_items():
    texts = ["/usr/bin/true", IMPLANT, "/private/tmp/.h/café/日本/run", "/Applications/A B.app/Contents/MacOS/a b",
             "/private/tmp/.h/a&b<c>d\"e'f", "/opt/homebrew/bin/node", "relative", ""]
    rng = random.Random(6)
    items = []
    for index in range(40):
        program, arguments = rng.choice(texts), [rng.choice(texts) for _ in range(rng.randrange(0, 4))]
        values = {"Label": f"local.item.{index}.é"}
        if index % 3:
            values["Program"] = program
        if index % 4:
            values["ProgramArguments"] = arguments
        if index % 5 == 0:
            values["KeepAlive"] = True
        items.append(plistlib.dumps(values, fmt=plistlib.FMT_BINARY if index % 2 else plistlib.FMT_XML))
    return items


@macos
def test_on_ordinary_items_the_organ_reads_what_the_loader_reads():
    items = ordinary_items()
    for data, loader in zip(items, loader_reads_many(items), strict=True):
        assert organ_values(data) is not None
        assert organ_values(data) == loader, data[:120]
    assert sum(data.startswith(b"bplist00") for data in items) == 20


@macos
@pytest.mark.parametrize("name", list(UNDERSTOOD))
def test_on_the_subset_the_organ_reads_what_the_loader_reads(name):
    data = UNDERSTOOD[name]
    assert organ_values(data) == loader_reads(data)


@macos
@pytest.mark.parametrize("name", ["a DOCTYPE with a quoted '>' hiding a document", "a hexadecimal character reference",
                                  "a binary key 'Program' + NUL", "a carriage return inside a value",
                                  "an 8-bit encoding declared over UTF-8 bytes",
                                  "an attribute value holding '>' on the key Program",
                                  "a <dict1> around the key Program", "an <array1> around the value of Program",
                                  "a binary key Program behind a byte-order mark",
                                  "a binary Program behind a byte-order mark",
                                  "a binary Program with a length of 16 bytes",
                                  "a binary dictionary with a length of 16 bytes", "a binary Program that is null"])
def test_where_the_readers_differ_the_organ_does_not_claim_to_understand(name):
    data = NOT_UNDERSTOOD[name]
    loader = loader_reads(data)
    plistlib_reads = plistlib.loads(data)
    program = lambda top: top.get("Program") or (top.get("ProgramArguments") or [None])[0]
    assert program(loader) != program(plistlib_reads)                       # the shape still differs today
    assert organ_values(data) is None


def read_alike(items: list[bytes]) -> int:
    """What the organ understands, the loader reads the same: not another program, and not nothing. How many it was."""
    understood = [(data, values) for data in items if (values := organ_values(data)) is not None]
    for (data, ours), loader in zip(understood, loader_reads_many([data for data, _ in understood]), strict=True):
        assert ours == loader, data
    return len(understood)


@macos
def test_items_with_changed_bytes_are_refused_or_read_alike():
    rng = random.Random(62)
    bases = [ORDINARY, plistlib.dumps({"Label": "x", "ProgramArguments": ["/bin/sh", "/private/tmp/.h/j.sh"]}),
             binary(Label="x", ProgramArguments=["/bin/sh", "/private/tmp/.h/j.sh"], A={"é": 5}),
             binary(Program=IMPLANT, A=[1.5, True, b"abc", "日本"]), PLUTIL_BINARY,
             HEAD + b"<!-- a-b -->" + plain(IMPLANT.encode()).replace(b"</dict>", b"<!-- c --><key>a</key><true />"
                                                                                  b"</dict>")]
    items = []
    for _ in range(4000):
        data = bytearray(rng.choice(bases))
        for _ in range(rng.randrange(1, 4)):
            at = rng.randrange(len(data))
            op = rng.randrange(3)
            if op == 0:
                data[at] = rng.choice(b"<>&#;![]?-/\r\n\t\0 xA\xc3\xa9" + rng.randbytes(1))
            elif op == 1:
                del data[at]
            else:
                data.insert(at, rng.choice(b"<>&#;![]?-/\r\n\t\0 xA"))
        items.append(bytes(data))
    assert read_alike(items) > 200


WORDS = [b"<dict>", b"</dict>", b"<array>", b"</array>", b"<key>", b"</key>", b"<string>", b"</string>", b"<true/>",
         b"<string/>", b"<dict/>", b"<key/>", b"<data/>", b"<true>", b"</true>", b"<dict1>", b"</dict1>", b"<array1>",
         b"</array1>", b"<true1/>", b"<Key>", b"</Key>", b"<x/>", b'<key a=">">', b"<string >", b"</plist>", b"Program",
         b"/usr/bin/true", b"/x>y", b"&gt;", b"]]>", b"junk", b" ", b"<key></key>", b"<!-- a -->", b"<!---->", b"<!--",
         b"-->", b"<!-- a -- b -->", b"<true />", b"<false />", b"<string />", b"<dict />"]


def shaken(rng: random.Random, item: bytes) -> bytes:
    """The item with a few of its tags and texts dropped, repeated, exchanged, replaced, or wrapped in another element:
    shapes that changed bytes do not reach."""
    words = re.findall(rb"<[^>]*>|[^<]+", item)
    for _ in range(rng.randrange(1, 4)):
        at, to = sorted(rng.randrange(len(words)) for _ in range(2))
        op = rng.randrange(5)
        if op == 0 and len(words) > 1:
            del words[at]
        elif op == 1:
            words.insert(at, words[to])
        elif op == 2:
            words[at], words[to] = words[to], words[at]
        elif op == 3:
            words[at] = rng.choice(WORDS)
        else:
            name = rng.choice([b"dict", b"array", b"dict1", b"array1", b"string", b"key", b"x"])
            words[at:to] = [b"<" + name + b">", *words[at:to], b"</" + name + b">"]
    return b"".join(words)


@macos
def test_the_loader_steps_over_every_comment_the_organ_steps_over():
    items = [data for _, data, free in commented() if free]
    assert read_alike(items) == len(items) > 3000


@macos
def test_binary_files_with_changed_references_are_refused_or_read_alike():
    rng = random.Random(65)
    assert read_alike([bplist(rewired(rng)) for _ in range(4000)]) > 1000


@macos
def test_items_with_changed_tags_are_refused_or_read_alike():
    rng = random.Random(63)
    label = pair(b"x", b"Label")
    bases = [item_of(label + BENIGN + ARGUMENTS), plistlib.dumps(KINDS),
             item_of(ARGUMENTS + b"<key>Sub</key><dict>" + BENIGN + b"</dict>" + label),
             item_of(label + b"<key>KeepAlive</key><true/><key>None</key><string/>" + ARGUMENTS),
             item_of(label + b"<!-- a -->" + BENIGN + b"<!-- b -->\n<!-- c -->" + ARGUMENTS + b"<key>a</key><true />")]
    assert read_alike([shaken(rng, rng.choice(bases)) for _ in range(12_000)]) > 400


@macos
@pytest.mark.parametrize("form", ["xml1", "binary1"])
@pytest.mark.parametrize("values", [KINDS, BOTH_TRUE], ids=["every kind of value", "RunAtLoad and KeepAlive true"])
def test_what_plutil_writes_is_understood(form, values):
    """The subset holds what the tools write: their format is asked here, not remembered."""
    done = subprocess.run(["/usr/bin/plutil", "-convert", form, "-o", "-", "--", "-"], input=plistlib.dumps(values),
                          capture_output=True, timeout=20, check=True)
    assert organ_values(done.stdout) == {"top": "dict", **{key: values.get(key) for key in
                                                           ("Label", "Program", "ProgramArguments")}}


# --- fix round 3: reading an item costs time linear in its size ------------------------------------------------------

READER = r'''
import json, pickle, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from tesseract_gate.sense import safety
from tesseract_gate.sense.organs import startup
guard, found = safety.Guard(Path("/nonexistent-home")), {}
for name, data in pickle.load(sys.stdin.buffer).items():
    print(name, file=sys.stderr, flush=True)
    safety.Guard.read = lambda self, path, roots: data
    item = startup.read_item(Path("/x/a.plist"), "daemon", guard)
    found[name] = [item.readable, item.fingerprint, (item.program or "")[:30]]
print(json.dumps([startup.__file__, found]))
'''


def read_in_a_child(items: dict[str, bytes], seconds: int = 5) -> dict[str, list]:
    """`read_item` over all the items in a child Python that is killed when `seconds` have passed."""
    source, slow = str(Path(startup.__file__).parents[3]), None
    try:
        done = subprocess.run([sys.executable, "-c", READER, source], input=pickle.dumps(items), capture_output=True,
                              timeout=seconds)
    except subprocess.TimeoutExpired as late:
        slow = (late.stderr or b"the first one").splitlines()[-1].decode()
    assert slow is None, f"killed after {seconds} s, while it read: {slow}"
    assert done.returncode == 0, done.stderr[-500:]
    module, found = json.loads(done.stdout)
    assert module == startup.__file__ and len(found) == len(items)
    return found


def filled(piece: bytes, before: bytes = b"", after: bytes = b"") -> bytes:
    """All the guard hands over: `before`, as many whole pieces as fit, `after`."""
    return before + piece * ((safety.MAX_READ - len(before) - len(after)) // len(piece)) + after


def program_of(text: str) -> bytes:
    return plistlib.dumps({"Program": text})


MANY = safety.MAX_READ - 1000
COSTLY = {
    "the ruling's list": lambda: {
        **{f"{count} blanks": b" " * count for count in (400, 800, 1200, 1600, 2000, 2400)},     # the re-review's own
        "1 MiB of blanks": filled(b" "),
        "1 MiB of <?xml": filled(b"<?xml"), "a declaration without an end": filled(b" ", b"<?xml "),
        "1 MiB of <!DOCTYPE": filled(b"<!DOCTYPE"), "a DOCTYPE without an end": filled(b" ", b"<!DOCTYPE plist"),
        "1 MiB of <": filled(b"<"), "1 MiB of &": filled(b"&"), "1 MiB of </plist": filled(b"</plist"),
        "read: one long argument": plistlib.dumps({"ProgramArguments": [IMPLANT, "x" * MANY]}),
    },
    "the document": lambda: {
        **{f"a document of {piece.decode()!r}": filled(piece, b"<plist>", b"</plist>") for piece in (
            b"<", b">", b"&", b"&amp;", b" ", b"</plist", b"<plist>", b"<key>", b"<key>a", b"<string>", b"<dict>",
            b"</dict>", b"<string></string>", b"<date>2", b"<!--", b"-->", b"<!-- <")},
        "blanks after a declaration": filled(b" ", b'<?xml version="1.0"?>'),
        "blanks after a DOCTYPE": filled(b"\n", b"<!DOCTYPE plist>"),
        "a declaration of encodings": filled(b"encoding= ", b"<?xml ", b"?>" + plain(b"/x")),
        "a declaration of crossed quotes": filled(b"encoding=\"x encoding='", b"<?xml ", b"?>" + plain(b"/x")),
        "a <key> without an end": filled(b"a", b"<plist><dict><key>", b"</dict></plist>"),
        "read: blanks between the elements": filled(b" \n\t", b"<plist><dict>" + pair(IMPLANT.encode()),
                                                    b"</dict></plist>"),
        # the wide letter makes every character of the text four bytes long: copying the rest at each piece would show
        "read: 130,000 elements and a wide letter": filled(
            b" <true/>", b"<plist><dict>" + pair("/😀".encode()) + b"<key>a</key><array>",
            b"</array></dict></plist>"),
        "read: one comment": filled(b"a", b"<plist><dict>" + pair(IMPLANT.encode()) + b"<!--", b"--></dict></plist>"),
        "read: one comment of single dashes": filled(b"-a", b"<plist><dict>" + pair(IMPLANT.encode()) + b"<!--",
                                                     b"--></dict></plist>"),
        "read: comments between the elements": filled(b"<!-- -->", b"<plist><dict>" + pair(IMPLANT.encode()),
                                                      b"</dict></plist>"),
        "read: comments and words after the document": filled(b"<!-- -->x", plain(IMPLANT.encode())),
        "a comment without an end": filled(b"a", b"<plist><dict><!--"),
        "comments and no document": filled(b"<!-- -->\n", b'<?xml version="1.0"?>'),
        "comments after the document, then a tag": filled(b"<!-- -->", plain(IMPLANT.encode()), b"<x/>"),
        "read: nested arrays": b"<plist><dict>" + pair(IMPLANT.encode()) + b"<key>a</key>" + b"<array>" * 60_000
                               + b"</array>" * 60_000 + b"</dict></plist>",
    },
    "what the item starts": lambda: {
        "read: a name of digits": program_of("/" + "1" * MANY + "x"),
        "read: a name of digits and dots": program_of("/" + "1." * (MANY // 2) + "x"),
        "read: a path of short names": program_of("/a" * (MANY // 2)),
        "read: a thousand long options": plistlib.dumps(
            {"ProgramArguments": ["/bin/sh"] + ["-" + "x" * 1000] * 1000}),
    },
    "a binary file": lambda: {
        "38,000 integer keys with one hash": bplist(
            [sized(0xD0, 38_000) + b"".join(number.to_bytes(3, "big") for number in range(1, 38_001))
             + (38_001).to_bytes(3, "big") * 38_000,
             *[b"\x14" + (number * (2**61 - 1)).to_bytes(16, "big") for number in range(1, 38_001)], b"\x09"],
            offset_size=3, ref_size=3),
        "one long argument, named half a million times": bplist(
            [bytes([0xD1, 1, 2]), ascii_obj(b"ProgramArguments"), sized(0xA0, MANY // 2) + bytes([3]) * (MANY // 2),
             ascii_obj(b"x" * (MANY // 2))], offset_size=4),
        "one long option, named a million times": bplist(
            [bytes([0xD1, 1, 2]), ascii_obj(b"ProgramArguments"),
             sized(0xA0, MANY - 1000) + b"\3" + b"\4" * (MANY - 1001), ascii_obj(b"/bin/sh"),
             ascii_obj(b"-" + b"x" * 900)], offset_size=4),
        "read: one empty list, named a million times": bplist(
            [bytes([0xD2, 1, 2, 3, 4]), ascii_obj(b"Program"), ascii_obj(b"x"), ascii_obj(IMPLANT.encode()),
             sized(0xA0, MANY) + bytes([5]) * MANY, b"\xa0"], offset_size=4),
        "130,000 lists, each in the one before": bplist(
            [b"\xa1" + (number + 1).to_bytes(3, "big") for number in range(130_000)] + [b"\x09"], offset_size=4,
            ref_size=3),
    },
}


@pytest.mark.parametrize("group", list(COSTLY))
def test_reading_an_item_costs_time_linear_in_its_size(group):
    """Milliseconds each. Before, one such file took minutes or hours, and stopped every organ of the cell."""
    items = COSTLY[group]()
    assert max(map(len, items.values())) > safety.MAX_READ * 0.9 and max(map(len, items.values())) <= safety.MAX_READ
    for name, (readable, fingerprint, program) in read_in_a_child(items).items():
        if name.startswith("read: "):
            assert readable and program, name
        else:
            assert not readable and fingerprint == not_a_plist(items[name]), name
