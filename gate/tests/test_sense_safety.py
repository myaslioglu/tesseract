import os
import subprocess

import pytest

from tesseract_gate.home import Home
from tesseract_gate.sense import safety
from tesseract_gate.sense.model import LOCATIONS


def _root(tmp_path):
    home = tmp_path / "home"
    root = home / "Library" / "LaunchAgents"
    root.mkdir(parents=True)
    return home, root


def test_open_allowed_reads_inside_a_root(tmp_path):
    home, root = _root(tmp_path)
    (root / "a.plist").write_bytes(b"<plist/>")
    (root / "full").write_bytes(b"x" * safety.MAX_READ)
    (root / "link.plist").symlink_to(root / "a.plist")
    with safety.open_allowed(root / "a.plist", [root], home) as f:
        assert f.read() == b"<plist/>"
    with safety.open_allowed(root / "link.plist", [root], home) as f:
        assert f.read() == b"<plist/>"
    with safety.open_allowed(root / "full", [tmp_path / "other", root], home) as f:
        assert len(f.read()) == safety.MAX_READ
        assert os.get_blocking(f.fileno())        # non-blocking was cleared


def test_open_allowed_refuses_outside_roots(tmp_path):
    home, root = _root(tmp_path)
    (home / "src").mkdir()
    (home / "src" / "x").write_bytes(b"x")
    (root / "out").symlink_to(home / "src" / "x")
    for path in (home / "src" / "x", root / "out", root / ".." / ".." / "src" / "x"):
        with pytest.raises(safety.Refused):
            safety.open_allowed(path, [root], home)
    with pytest.raises(safety.Refused):
        safety.open_allowed(home / "src" / "x", [], home)


def test_open_allowed_refuses_a_link_into_a_guarded_folder(tmp_path):
    home = tmp_path / "home"; (home / "Downloads").mkdir(parents=True); root = home / "Library" / "LaunchAgents"; root.mkdir(parents=True)
    (home / "Downloads" / "secret.plist").write_bytes(b"x"); (root / "a.plist").symlink_to(home / "Downloads" / "secret.plist")
    with pytest.raises(safety.Refused): safety.open_allowed(root / "a.plist", [root], home)


def test_open_allowed_refuses_fifo_folder_and_oversize(tmp_path):
    home, root = _root(tmp_path)
    os.mkfifo(root / "fifo")
    (root / "folder").mkdir()
    (root / "big").write_bytes(b"x" * (safety.MAX_READ + 1))
    for name in ("fifo", "folder", "big"):
        with pytest.raises(safety.Refused):
            safety.open_allowed(root / name, [root], home)


def test_resolve_refuses_a_link_loop(tmp_path):
    home, root = _root(tmp_path)
    (root / "a").symlink_to(root / "b")
    (root / "b").symlink_to(root / "a")
    with pytest.raises(safety.Refused):
        safety.resolve(root / "a", home)
    with pytest.raises(safety.Refused):
        safety.resolve(root.relative_to(tmp_path), home)


def test_nothing_inside_a_guarded_folder_is_touched(tmp_path, monkeypatch):
    home, root = _root(tmp_path)
    (home / "src").mkdir()
    for rel in ("Downloads", "Documents", "Library/Mobile Documents"):
        (home / rel).mkdir(parents=True)
        (home / rel / "secret").write_bytes(b"x")
    (root / "link").symlink_to(home / "Downloads" / "secret")
    (root / "chain1").symlink_to(home / "src" / "chain2")
    (home / "src" / "chain2").symlink_to(home / "Documents" / "secret")
    (root / "folder").symlink_to(home / "Library" / "Mobile Documents")

    seen: list[str] = []
    for name in ("lstat", "stat", "readlink", "open", "scandir"):
        real = getattr(os, name)

        def wrapper(path, *args, _real=real, **kwargs):
            seen.append(os.fsdecode(path) if not isinstance(path, int) else "<fd>")
            return _real(path, *args, **kwargs)

        monkeypatch.setattr(os, name, wrapper)

    cases = (home / "Downloads" / "secret", root / "link", root / "chain1", root / "folder" / "secret",
             home / "downloads" / "secret")
    for path in cases:
        assert safety.is_guarded(path, home)
        with pytest.raises(safety.Refused):
            safety.resolve(path, home)
        with pytest.raises(safety.Refused):
            safety.open_allowed(path, [root, home], home)
    monkeypatch.undo()

    assert any(p.endswith("chain2") for p in seen)       # the recorder saw the walk
    touched = [p for p in seen if p != "<fd>" and safety.lexically_guarded(p, home)]
    assert touched == []


@pytest.mark.parametrize("rel", ["Desktop/x", "Documents/a/b", "Downloads/x", "Library/Mail/x", "Library/Mobile Documents/x"])
def test_is_guarded(rel, tmp_path): assert safety.is_guarded(tmp_path / rel, tmp_path)


def test_is_guarded_false_for_ordinary_places(tmp_path):
    for rel in ("src", ".local/bin", "Library/LaunchAgents"):
        (tmp_path / rel).mkdir(parents=True)
        assert not safety.is_guarded(tmp_path / rel, tmp_path)
    assert safety.is_guarded(tmp_path.parent / "Volumes" / "x", tmp_path) is False
    assert safety.lexically_guarded("/Volumes/USB/x", tmp_path)
    assert safety.lexically_guarded("/System/Volumes/Data" + str(tmp_path) + "/DESKTOP", tmp_path)
    assert not safety.lexically_guarded(str(tmp_path) + "/Desktopper", tmp_path)


@pytest.mark.parametrize("path,cls", [("/usr/bin/python3", "system"), ("/usr/local/bin/x", "package_store"),
    ("/opt/homebrew/bin/git", "package_store"), ("/Applications/X.app/Contents/MacOS/X", "applications"),
    ("/private/tmp/x", "temporary"), ("/System/Volumes/Data/private/tmp/x", "temporary"), ("/TMP/x", "temporary"),
    ("/private/var/folders/ab/cd/T/x", "temporary"), ("HOME/Downloads/x", "downloads"), ("HOME/downloads/x", "downloads"),
    ("HOME/src/x", "user_writable"), ("/Users/Shared/x", "user_writable"), ("/Library/Foo/x", "other"), (None, "other")])
def test_location_class(path, cls, tmp_path):
    home = tmp_path / "home"
    if path is not None:
        path = path.replace("HOME", str(home))
    assert safety.location_class(path, home) == cls
    assert cls in LOCATIONS


def test_canonical_hint():
    assert safety.canonical_hint("/tmp/a/../x") == "/private/tmp/x" and safety.canonical_hint("/System/Volumes/Data/Users/a/x") == "/Users/a/x"


def test_run_tool_refuses_unknown_tools_and_launchctl_verbs():
    for bad in (("sudo", ["x"]), ("launchctl", ["kickstart", "gui/501/x"]), ("launchctl", ["bootout", "system/x"])):
        with pytest.raises(safety.Refused): safety.run_tool(*bad)


def test_run_tool_starts_only_after_its_checks(monkeypatch):
    calls = []

    def fake_run(argv, **kwargs):
        calls.append((argv, kwargs))
        return subprocess.CompletedProcess(argv, 3, b"out", None)

    monkeypatch.setattr(safety.subprocess, "run", fake_run)
    for bad in (("sudo", ["x"]), ("launchctl", []), ("launchctl", ["print"]), ("launchctl", ["kickstart", "gui/501/x"]),
                ("launchctl", ["bootout", "system/x"]), ("/usr/sbin/lsof", ["-n"])):
        with pytest.raises(safety.Refused):
            safety.run_tool(*bad)
    assert calls == []
    assert safety.run_tool("launchctl", ["print", "gui/501/x"]) == (3, b"out")
    assert safety.run_tool("last", [], env={"LC_ALL": "C"}, timeout=5) == (3, b"out")
    (argv1, kw1), (argv2, kw2) = calls
    assert argv1 == ["/bin/launchctl", "print", "gui/501/x"] and argv2 == ["/usr/bin/last"]
    assert kw1["check"] is False and kw1.get("shell", False) is False and kw2["env"] == {"LC_ALL": "C"}
    assert kw2["timeout"] == 5


def test_run_tool_reports_a_timeout_as_failure(monkeypatch):
    def timeout(argv, **kwargs):
        raise subprocess.TimeoutExpired(argv, kwargs.get("timeout"))

    monkeypatch.setattr(safety.subprocess, "run", timeout)
    assert safety.run_tool("lsof", ["-n"]) == (-1, b"")

    def missing(argv, **kwargs):
        raise FileNotFoundError(argv[0])

    monkeypatch.setattr(safety.subprocess, "run", missing)
    assert safety.run_tool("lsof", ["-n"]) == (-1, b"")


def test_cell_folder_is_made_private(tmp_path):
    home = Home(tmp_path / "gatehome")
    folder = safety.cell_folder(home)
    assert folder == home.root / "sense"
    assert (folder.stat().st_mode & 0o777, home.root.stat().st_mode & 0o777) == (0o700, 0o700)
    assert safety.cell_folder(home) == folder
