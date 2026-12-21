import contextlib
import hashlib
import json
import os
import plistlib
import random
import signal
import subprocess
import sys
from pathlib import Path

import pytest
import sense_touch
from hypothesis import example, given, settings
from hypothesis import strategies as st

from tesseract_gate.sense import safety
from tesseract_gate.sense.organs import startup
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


def fp(data: bytes, program, script, location) -> str:
    """The readable fingerprint, computed here independently of the organ."""
    starts = "\0".join([program or "", script or "", location]).encode("utf-8")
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
                              "program": IMPLANT, "program_location": "unknown", "script": None, "inline": False}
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
    assert len(events) == 4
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
    (ev,) = StartupOrgan(guard, {}).poll(NOW)
    assert ev.attrs["program_location"] == "unknown"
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


@pytest.mark.parametrize("arguments", [
    ["/bin/sh", "evil.sh"],                                  # relative: not a path the join can use
    ["/usr/bin/python3", "x.py"],
    ["/bin/sh", "/" + "a" * safety.MAX_PATH],                # longer than MAX_PATH bytes
    ["/usr/bin/perl", "-E", "print 1"],                      # inline code
    ["/bin/sh", "-c", "/usr/bin/true"],                      # inline code that looks like a path
    ["/bin/sh", "/private/tmp/.h/missing.sh"],               # a claim no file stands behind
])
def test_a_script_that_is_not_a_path_is_not_stored_and_the_item_is_inline(guard, agents, arguments):
    path = agents / "a.plist"
    path.write_bytes(binary(ProgramArguments=arguments))
    item = read_item(path, "user-agent", guard)
    assert item.readable and item.script is None and item.inline is True


def test_a_token_after_an_unknown_option_is_not_stored(guard, agents, tmp_path):
    app = script_file(tmp_path / "s", "app.js")
    path = plist(agents / "a.plist", ProgramArguments=["/usr/local/bin/node", "--made-up-flag", "/Ab3dTOKEN==",
                                                       str(app)])
    item = read_item(path, "user-agent", guard)
    assert item.script is None and item.inline is True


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


def bplist(objects, top=0) -> bytes:
    """A binary plist from raw objects, with 2-byte offsets and 1-byte references."""
    data = bytearray(b"bplist00")
    offsets = []
    for obj in objects:
        offsets.append(len(data))
        data += obj
    table = len(data)
    for offset in offsets:
        data += offset.to_bytes(2, "big")
    data += bytes(6) + bytes([2, 1]) + len(objects).to_bytes(8, "big") + top.to_bytes(8, "big") \
        + table.to_bytes(8, "big")
    return bytes(data)


def ascii_obj(text: bytes) -> bytes:
    return (bytes([0x50 | len(text)]) if len(text) < 15 else bytes([0x5F, 0x10, len(text)])) + text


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
    "a comment inside the document": HEAD + b"<plist><dict><!-- c -->" + pair(b"/x") + b"</dict></plist>",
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
    real = plistlib.loads

    def counted(data, **kwargs):
        calls.append(1)
        return real(data, **kwargs)
    monkeypatch.setattr(startup.plistlib, "loads", counted)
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
    assert ev.attrs["change"] == "removed" and ev.attrs["inline"] is False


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
data = sys.stdin.buffer.read()
top = create(data, len(data))
if not top:
    print("null")
    sys.exit(0)
try:
    if kind(top) != "dict":
        print(json.dumps({"top": kind(top)}))
    else:
        print(json.dumps({"top": "dict", **{k: value(get(top, k.encode()), True)
                                            for k in ("Label", "Program", "ProgramArguments")}}))
finally:
    lib.xpc_release(top)
'''


def loader_reads(data: bytes):
    """The loader's reader, only in a throwaway child with a two-second timeout (killed on timeout by run)."""
    if data.startswith(b"bplist"):
        plistlib.loads(data, fmt=plistlib.FMT_BINARY)      # never hand that reader a binary file plistlib refuses
    done = subprocess.run([sys.executable, "-I", "-c", CHILD], input=data, capture_output=True, timeout=2)
    if done.returncode == 3:
        pytest.skip("the loader's reader is not on this machine")
    assert done.returncode == 0, done.stderr[-300:]
    return json.loads(done.stdout)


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
    for data in items:
        assert organ_values(data) is not None
        assert organ_values(data) == loader_reads(data), data[:120]
    assert sum(data.startswith(b"bplist00") for data in items) == 20


@macos
@pytest.mark.parametrize("name", list(UNDERSTOOD))
def test_on_the_subset_the_organ_reads_what_the_loader_reads(name):
    data = UNDERSTOOD[name]
    assert organ_values(data) == loader_reads(data)


@macos
@pytest.mark.parametrize("name", ["a DOCTYPE with a quoted '>' hiding a document", "a hexadecimal character reference",
                                  "a binary key 'Program' + NUL", "a carriage return inside a value",
                                  "an 8-bit encoding declared over UTF-8 bytes"])
def test_where_the_readers_differ_the_organ_does_not_claim_to_understand(name):
    data = NOT_UNDERSTOOD[name]
    loader = loader_reads(data)
    plistlib_reads = plistlib.loads(data)
    program = lambda top: top.get("Program") or (top.get("ProgramArguments") or [None])[0]
    assert program(loader) != program(plistlib_reads)                       # the shape still differs today
    assert organ_values(data) is None


@macos
def test_mutated_items_never_make_the_organ_claim_another_program_than_the_loader():
    rng = random.Random(62)
    bases = [ORDINARY, plistlib.dumps({"Label": "x", "ProgramArguments": ["/bin/sh", "/private/tmp/.h/j.sh"]})]
    checked = 0
    for _ in range(200):
        data = bytearray(rng.choice(bases))
        for _ in range(rng.randrange(1, 4)):
            at = rng.randrange(len(data))
            op = rng.randrange(3)
            if op == 0:
                data[at] = rng.choice(b"<>&#;![]?-/\r\n\t\0 xA\xc3\xa9")
            elif op == 1:
                del data[at]
            else:
                data.insert(at, rng.choice(b"<>&#;![]?-/\r\n\t\0 xA"))
        data = bytes(data)
        ours = organ_values(data)
        if ours is not None:
            theirs = loader_reads(data)
            # the loader refusing what the organ reads is harmless (launchd would not load it); reading another
            # program is not
            assert theirs is None or ours == theirs, data
            checked += theirs is not None
    assert checked > 20
