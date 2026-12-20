import contextlib
import hashlib
import os
import plistlib
import signal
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
    path = plist(agents / "a.plist", Label="a", Program="/private/tmp/.h/implant", ProgramArguments=["/usr/bin/true"])
    item = read_item(path, "user-agent", guard)
    assert item == Item(str(path), "user-agent", sha(path), True, "a", "/private/tmp/.h/implant", None, "temporary")


def test_program_arguments_zero_when_there_is_no_program(guard, agents):
    path = plist(agents / "a.plist", Label="a", ProgramArguments=["/private/tmp/.h/implant", "-x"])
    assert read_item(path, "user-agent", guard).program == "/private/tmp/.h/implant"


def test_interpreter_target_reports_its_script(guard, agents):
    path = plist(agents / "a.plist", Label="a", ProgramArguments=["/bin/sh", "/tmp/evil.sh"])
    item = read_item(path, "user-agent", guard)
    assert item.program == str(guard.resolve(Path("/bin/sh")))
    if sys.platform == "darwin":
        assert item.program == "/bin/sh"
    assert item.script == "/tmp/evil.sh"


def test_an_interpreter_named_by_program_takes_its_script_from_the_arguments(guard, agents):
    path = plist(agents / "a.plist", Program="/usr/bin/python3", ProgramArguments=["python3", "-u", "/tmp/x.py"])
    assert read_item(path, "user-agent", guard).script == "/tmp/x.py"


def test_a_program_that_is_not_an_interpreter_has_no_script(guard, agents):
    path = plist(agents / "a.plist", ProgramArguments=["/private/tmp/.h/implant", "/tmp/evil.sh"])
    assert read_item(path, "user-agent", guard).script is None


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
])
def test_a_value_of_the_wrong_type_makes_the_item_unreadable(guard, agents, values):
    path = plist(agents / "a.plist", **values)
    assert read_item(path, "user-agent", guard) == Item(str(path), "user-agent", not_a_plist(path.read_bytes()),
                                                        False, None, None, None, "unknown")


def test_a_plist_that_is_not_a_dictionary_is_unreadable(guard, agents):
    path = agents / "a.plist"
    path.write_bytes(plistlib.dumps(["/bin/sh"]))
    assert read_item(path, "user-agent", guard).fingerprint == not_a_plist(path.read_bytes())


def test_text_that_is_not_utf8_is_stored_with_escapes(guard, agents, monkeypatch):
    path = plist(agents / "a.plist", Label="stand-in")
    monkeypatch.setattr(startup.plistlib, "loads", lambda data: {
        "Label": "x\ud800y", "ProgramArguments": ["/bin/sh", "/tmp/\udcff.sh"]})
    item = read_item(path, "user-agent", guard)
    assert item.readable
    assert item.label == "x\\ud800y"
    assert item.script == "/tmp/\\udcff.sh"
    for text in (item.label, item.program, item.script):
        text.encode("utf-8")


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
        assert item.fingerprint == hashlib.sha256(data).hexdigest()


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
    d = plist(folders[2][0] / "d.plist", Label="d", Program="/private/tmp/.h/implant")
    events = StartupOrgan(guard, {}).poll(NOW)
    found = items_of(events)
    assert set(found) == {subject(a), subject(d)} and len(events) == 2
    ev = found[subject(d)]
    assert ev.ts == NOW and ev.kind == "startup_item"
    assert dict(ev.attrs) == {"change": "new", "scope": "daemon", "readable": True, "why": None, "label": "d",
                              "program": "/private/tmp/.h/implant", "program_location": "temporary", "script": None}
    assert found[subject(a)].attrs["scope"] == "user-agent"
    assert found[subject(a)].attrs["program_location"] == guard.location_class(str(guard.resolve(Path("/usr/bin/true"))))


def test_a_relative_program_has_location_unknown(guard, agents):
    plist(agents / "a.plist", ProgramArguments=["implant"])
    (ev,) = StartupOrgan(guard, {}).poll(NOW)
    assert ev.attrs["program"] == "implant" and ev.attrs["program_location"] == "unknown"


def test_new_changed_and_removed(guard, agents):
    path = plist(agents / "a.plist", Label="a", ProgramArguments=["/usr/bin/true"])
    organ = StartupOrgan(guard, {})
    assert [e.attrs["change"] for e in organ.poll(NOW)] == ["new"]
    assert organ.poll(NOW + 60) == []
    plist(path, Label="a", ProgramArguments=["/bin/sh", "/tmp/evil.sh"])
    (ev,) = organ.poll(NOW + 120)
    assert ev.subject == subject(path) and ev.attrs["change"] == "changed" and ev.attrs["script"] == "/tmp/evil.sh"
    assert organ.snapshot() == {str(path): sha(path)}
    assert organ.poll(NOW + 180) == []
    path.unlink()
    (ev,) = organ.poll(NOW + 240)
    assert ev.subject == subject(path) and ev.attrs["change"] == "removed" and ev.attrs["scope"] == "user-agent"
    assert ev.attrs["label"] == "a" and ev.attrs["script"] == "/tmp/evil.sh"
    assert organ.snapshot() == {}
    assert organ.poll(NOW + 300) == []


def test_a_change_while_down_is_seen_at_start(guard, agents):
    path = plist(agents / "a.plist", Label="a", ProgramArguments=["/usr/bin/true"])
    same = plist(agents / "same.plist", Label="same")
    gone = agents / "gone.plist"
    previous = {str(path): "0" * 64, str(same): sha(same), str(gone): "1" * 64}
    organ = StartupOrgan(guard, previous)
    found = items_of(organ.poll(NOW))
    assert {k: e.attrs["change"] for k, e in found.items()} == {subject(path): "changed", subject(gone): "removed"}
    assert found[subject(gone)].attrs["readable"] is True and found[subject(gone)].attrs["label"] is None
    assert organ.snapshot() == {str(path): sha(path), str(same): sha(same)}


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
                                                        None, "unknown")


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
    target = plist(apps / "Tool.app" / "agent.plist", Label="tool", Program="/private/tmp/.h/implant")
    monkeypatch.setattr(startup, "item_roots", lambda home_dir: [f for f, _ in folders] + [apps])
    link = folders[1][0] / "tool.plist"
    link.symlink_to(target)
    item = read_item(link, "system-agent", guard)
    assert item == Item(str(link), "system-agent", sha(target), True, "tool", "/private/tmp/.h/implant", None,
                        "temporary")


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
    assert organ.snapshot() == {str(a): sha(a), str(b): sha(b)}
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
                 "exists(", "subprocess", "socket", "import os"):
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


@pytest.mark.parametrize("before, after", [
    (b"\n", b""), (b"  \t\r\n", b""), (b"\xef\xbb\xbf", b""), (b"\xef\xbb\xbf\n\n", b""),
    (b"", b"\ntrailing bytes"), (b"", b"\0\0\0"), (b"\n ", b"<plist><dict></dict></plist>"),
])
def test_what_the_system_reader_tolerates_is_understood(guard, agents, before, after):
    data = before + plistlib.dumps({"Label": "a", "Program": "/private/tmp/.h/implant"}) + after
    path = agents / "a.plist"
    path.write_bytes(data)
    item = read_item(path, "user-agent", guard)
    assert item.readable and item.label == "a" and item.program == "/private/tmp/.h/implant"
    assert item.fingerprint == hashlib.sha256(data).hexdigest()


def test_a_binary_plist_after_blank_space_is_not_understood(guard, agents):
    data = b"\n" + plistlib.dumps({"Label": "a"}, fmt=plistlib.FMT_BINARY)
    path = agents / "a.plist"
    path.write_bytes(data)
    assert read_item(path, "user-agent", guard).fingerprint == not_a_plist(data)


@pytest.mark.parametrize("name", ["UPPER.PLIST", "Mixed.Plist", "x.pLiSt"])
def test_the_suffix_is_matched_without_regard_to_letter_case(guard, agents, name):
    path = plist(agents / name, Label="x", Program="/private/tmp/.h/implant")
    organ = StartupOrgan(guard, {})
    (ev,) = organ.poll(NOW)
    assert ev.subject == subject(path) and ev.attrs["readable"] is True
    assert organ.snapshot() == {str(path): sha(path)}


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
    path = plist(agents / "a.plist", ProgramArguments=[f"{tmp_path}/runner", "/tmp/x.py"])
    item = read_item(path, "user-agent", guard)
    assert item.program == str(guard.resolve(real)) and item.script == "/tmp/x.py"


@pytest.mark.parametrize("arguments", [
    ["/bin/sh", "evil.sh"],                                  # relative: not a path the join can use
    ["/usr/bin/python3", "x.py"],
    ["/bin/sh", "/" + "a" * safety.MAX_PATH],                # longer than MAX_PATH bytes
    ["/bin/sh", "/tmp/a\0b.sh"],                             # not a path
    ["/usr/bin/perl", "-E", "print 1"],                      # inline code
])
def test_a_script_that_is_not_an_absolute_path_is_not_stored(guard, agents, arguments):
    path = agents / "a.plist"
    path.write_bytes(plistlib.dumps({"ProgramArguments": arguments}, fmt=plistlib.FMT_BINARY))
    item = read_item(path, "user-agent", guard)
    assert item.readable and item.script is None


def test_a_script_of_exactly_max_path_bytes_is_stored(guard, agents):
    script = "/" + "a" * (safety.MAX_PATH - 1)
    path = plist(agents / "a.plist", ProgramArguments=["/bin/sh", script])
    assert read_item(path, "user-agent", guard).script == script


def test_bash_with_an_option_reports_its_script(guard, agents):
    path = plist(agents / "a.plist", ProgramArguments=["/bin/bash", "-e", "/x/run.sh"])
    assert read_item(path, "user-agent", guard).script == "/x/run.sh"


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
