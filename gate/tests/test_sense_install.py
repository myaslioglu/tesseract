"""Installing and removing the cell's LaunchAgent, with stand-ins only.

`safety.run_tool` is replaced by a recorder that accepts only the shapes `safety._launchctl_ok` allows, and the real
`subprocess.run` is replaced by a function that fails the test, so the real `launchctl` is never started. Every
`home_dir` is a stand-in under tmp_path: nothing is ever written into the real ~/Library/LaunchAgents. The platform
is set to macOS where the body is tested, so these tests run on Linux too.
"""

from __future__ import annotations

import os
import plistlib
import stat

import pytest
import sense_touch

from tesseract_gate import prompts
from tesseract_gate.home import Home
from tesseract_gate.sense import install, safety
from tesseract_gate.sense.organs import startup

ARGS_TAIL = ["-I", "-m", "tesseract_gate.cli", "sense", "run", "--agent"]
KEYS = {"Label", "ProgramArguments", "EnvironmentVariables", "RunAtLoad", "KeepAlive", "ProcessType", "LowPriorityIO",
        "Nice", "ThrottleInterval", "StandardErrorPath"}


class Recorder:
    """Stands in for safety.run_tool: records each launchctl call and answers with a scripted exit code."""

    def __init__(self, codes=None):
        self.calls = []
        self.codes = codes or {}

    def __call__(self, name, args, *, env=None, timeout=20):
        assert name == "launchctl" and safety._launchctl_ok(list(args)), args
        self.calls.append(list(args))
        return self.codes.get(args[0], 0), b""


class Stand:
    def __init__(self, tmp_path, monkeypatch):
        self.home_dir = tmp_path / "home"
        self.home_dir.mkdir()
        tool = tmp_path / "tool"
        self.python = tool / "bin" / "python3"
        self.python.parent.mkdir(parents=True)
        self.python.write_bytes(b"#! not really an interpreter\n")
        self.package = tool / "lib" / "tesseract_gate"
        (self.package / "sense").mkdir(parents=True)
        (self.package / "__init__.py").write_text("__version__ = '1'\n")
        (self.package / "sense" / "model.py").write_text("x = 1\n")
        self.gate_root = tmp_path / "gate-home"
        for folder in ("keys", "trust/certs"):
            (self.gate_root / folder).mkdir(parents=True)
        (self.gate_root / "keys" / "sign.key").write_bytes(b"k1")
        (self.gate_root / "trust" / "certs" / "a.json").write_text("{}")
        self.home = Home(self.gate_root)
        self.plist = self.home_dir / "Library" / "LaunchAgents" / "local.tesseract-gate.sense.plist"
        self.run = Recorder()
        self.terminal = True
        monkeypatch.setattr(safety, "run_tool", self.run)
        monkeypatch.setattr(safety.subprocess, "run", _no_real_tool)
        monkeypatch.setattr(prompts, "interactive", lambda: self.terminal)
        monkeypatch.setattr(install.sys, "platform", "darwin")

    def install(self, **paths):
        return install.install(self.home, self.home_dir, paths.get("python", self.python),
                               paths.get("package", self.package))

    def uninstall(self):
        return install.uninstall(self.home_dir, gate_home=self.gate_root)

    def uid(self):
        return os.getuid()


def _no_real_tool(*args, **kwargs):
    raise AssertionError("the real tool must never be started")


@pytest.fixture
def stand(tmp_path, monkeypatch):
    return Stand(tmp_path, monkeypatch)


def _said(capsys):
    captured = capsys.readouterr()
    assert captured.out == ""
    return captured.err.splitlines()


# --- the file --------------------------------------------------------------------------------------------------

def test_plist_contents(tmp_path):
    python, gate_home = tmp_path / "bin" / "python3", tmp_path / "gate-home"
    data = install.plist(python, gate_home)
    assert data.startswith(b"<?xml")
    parsed = plistlib.loads(data)
    assert set(parsed) == KEYS
    assert parsed["Label"] == install.LABEL == safety.AGENT_LABEL == "local.tesseract-gate.sense"
    assert parsed["ProgramArguments"] == [str(python), *ARGS_TAIL]
    assert parsed["EnvironmentVariables"] == {"GATE_HOME": str(gate_home)}
    assert parsed["RunAtLoad"] is True
    assert parsed["KeepAlive"] == {"SuccessfulExit": False}
    assert parsed["ProcessType"] == "Background"
    assert parsed["LowPriorityIO"] is True
    assert parsed["Nice"] == 10 and parsed["ThrottleInterval"] == 30
    assert parsed["StandardErrorPath"] == str(gate_home / "sense" / "agent.err")
    assert "Program" not in parsed                                  # no launcher: the interpreter is started itself
    assert not any(a in ("/bin/sh", "/bin/bash", "/bin/zsh", "-c") for a in parsed["ProgramArguments"])


def test_plist_path_is_the_label_in_the_owners_launch_agents(tmp_path):
    assert install.plist_path(tmp_path) == tmp_path / "Library" / "LaunchAgents" / "local.tesseract-gate.sense.plist"


def test_plist_runs_with_the_agent_flag(tmp_path):
    arguments = plistlib.loads(install.plist(tmp_path / "python3", tmp_path / "g"))["ProgramArguments"]
    assert arguments[1] == "-I"                                     # isolated: no PYTHON* variable, no user site
    assert arguments[-1] == "--agent" and arguments[2:6] == ["-m", "tesseract_gate.cli", "sense", "run"]


def test_plist_has_no_locale_and_only_absolute_paths(tmp_path):
    parsed = plistlib.loads(install.plist(tmp_path / "python3", tmp_path / "g"))
    assert list(parsed["EnvironmentVariables"]) == ["GATE_HOME"]
    assert not any(k == "LANG" or k.startswith("LC_") for k in parsed["EnvironmentVariables"])
    for path in (parsed["ProgramArguments"][0], parsed["EnvironmentVariables"]["GATE_HOME"],
                 parsed["StandardErrorPath"]):
        assert path.startswith("/")
    with pytest.raises(ValueError):
        install.plist(install.Path("python3"), tmp_path / "g")
    with pytest.raises(ValueError):
        install.plist(tmp_path / "python3", install.Path("gate-home"))


# --- refusals before anything is done ----------------------------------------------------------------------------

def test_install_needs_a_terminal(stand, monkeypatch, capsys):
    stand.terminal = False
    assert stand.install() == 22
    assert _said(capsys) == ["gate: this needs the owner at a terminal"]
    assert stand.run.calls == [] and not (stand.home_dir / "Library").exists()


def test_uninstall_needs_a_terminal(stand, capsys):
    stand.install()
    capsys.readouterr()
    stand.run.calls.clear()
    stand.terminal = False
    assert stand.uninstall() == 22
    assert _said(capsys) == ["gate: this needs the owner at a terminal"]
    assert stand.run.calls == [] and stand.plist.exists()


def test_install_off_macos_exits_2_and_does_nothing(stand, monkeypatch, capsys):
    monkeypatch.setattr(install.sys, "platform", "linux")
    assert stand.install() == 2
    assert _said(capsys) == ["gate sense watches macOS only for now"]
    assert stand.run.calls == [] and not (stand.home_dir / "Library").exists()


def test_uninstall_off_macos_removes_the_file_and_runs_nothing(stand, monkeypatch, capsys):
    stand.install()
    stand.run.calls.clear()
    monkeypatch.setattr(install.sys, "platform", "linux")
    assert stand.uninstall() == 0
    assert stand.run.calls == [] and not stand.plist.exists()


def _guarded_case(stand, where):
    """A stand-in for `where` (python, package or gate_home) inside the stand-in home's Desktop."""
    desktop = stand.home_dir / "Desktop"
    desktop.mkdir(exist_ok=True)
    (desktop / "notes.txt").write_text("private")
    if where == "python":
        path = desktop / "venv" / "bin" / "python3"
        path.parent.mkdir(parents=True)
        path.write_bytes(b"x")
        return {"python": path}
    if where == "package":
        path = desktop / "checkout" / "tesseract_gate"
        path.mkdir(parents=True)
        (path / "__init__.py").write_text("")
        return {"package": path}
    stand.home = Home(desktop / ".tesseract-gate")
    return {}


@pytest.mark.parametrize("where", ["python", "package", "gate_home"])
def test_install_refuses_a_package_in_a_guarded_folder(stand, capsys, where):
    paths = _guarded_case(stand, where)
    named = paths.get(where) or stand.home.root
    assert stand.install(**paths) == 20
    assert _said(capsys) == [f"{named} is in a folder the system guards, or cannot be examined; install the gate"
                             " outside it (for example with uv tool install) and try again"]
    assert stand.run.calls == []
    assert not (stand.home_dir / "Library").exists()                 # nothing written


def test_install_refuses_a_guarded_interpreter_and_home(stand):
    desktop = stand.home_dir / "Desktop"
    documents = stand.home_dir / "Documents"
    python, gate_home = desktop / "python3", documents / ".tesseract-gate"
    problem = install.guarded_problem(stand.home_dir, python, stand.package, gate_home)
    assert problem is not None and problem.startswith(f"{python} is in a folder")      # the first of the three
    problem = install.guarded_problem(stand.home_dir, stand.python, stand.package, gate_home)
    assert problem is not None and problem.startswith(f"{gate_home} is in a folder")
    other_user = install.Path("/Users/someone-else/.local/bin/python3")
    problem = install.guarded_problem(stand.home_dir, stand.python, other_user, stand.gate_root)
    assert problem is not None and problem.startswith(f"{other_user} is in a folder")
    assert install.guarded_problem(stand.home_dir, stand.python, stand.package, stand.gate_root) is None


def test_the_refusal_touches_nothing_in_the_guarded_folder(stand, monkeypatch):
    paths = _guarded_case(stand, "package")
    desktop = stand.home_dir / "Desktop"
    ids = sense_touch.guarded_ids([desktop])
    seen = []
    with pytest.MonkeyPatch.context() as mp:
        at_call = sense_touch.record(mp, seen, ids)
        assert stand.install(**paths) == 20
    assert seen and at_call == [] and sense_touch.touches(seen, ids) == []


def test_a_path_shown_in_a_message_is_made_visible(stand, capsys):
    desktop = stand.home_dir / "Desktop"
    package = desktop / "a\x1b[31mb" / "tesseract_gate"
    package.mkdir(parents=True)
    assert stand.install(package=package) == 20
    said = _said(capsys)
    assert len(said) == 1 and "\x1b" not in said[0] and "a\\x1b[31mb" in said[0]


# --- writing and loading -----------------------------------------------------------------------------------------

def test_install_writes_and_loads(stand, capsys):
    assert stand.install() == 0
    uid = stand.uid()
    assert stand.run.calls == [["bootout", f"gui/{uid}/local.tesseract-gate.sense"],
                               ["bootstrap", f"gui/{uid}", str(stand.plist)]]
    assert stand.plist.read_bytes() == install.plist(stand.python, stand.gate_root)
    assert stat.S_IMODE(os.lstat(stand.plist).st_mode) == 0o600
    agents = stand.plist.parent
    assert stat.S_IMODE(os.lstat(agents).st_mode) == 0o700           # created by install
    assert sorted(os.listdir(agents)) == ["local.tesseract-gate.sense.plist"]
    said = _said(capsys)
    assert said[0].startswith("the cell is installed")
    assert any(str(stand.gate_root / "sense") in line and "gate sense status" in line and "ten minutes" in line
               for line in said)
    assert not any("watch its own code" in line for line in said)


def test_install_keeps_the_mode_of_an_existing_launch_agents_folder(stand):
    agents = stand.plist.parent
    agents.mkdir(parents=True)
    os.chmod(agents, 0o755)
    (agents / "other.plist").write_bytes(b"someone else's")
    assert stand.install() == 0
    assert stat.S_IMODE(os.lstat(agents).st_mode) == 0o755
    assert (agents / "other.plist").read_bytes() == b"someone else's"


def test_install_replaces_an_older_plist_of_its_own(stand):
    stand.plist.parent.mkdir(parents=True)
    stand.plist.write_bytes(b"an older one")
    assert stand.install() == 0
    assert stand.plist.read_bytes() == install.plist(stand.python, stand.gate_root)


def test_failed_bootstrap_removes_the_plist(stand, capsys):
    stand.run.codes = {"bootstrap": 5}
    assert stand.install() == 20
    assert [c[0] for c in stand.run.calls] == ["bootout", "bootstrap"]
    assert not stand.plist.exists()
    assert os.listdir(stand.plist.parent) == []
    said = _said(capsys)
    assert len(said) == 1 and "5" in said[0] and "removed" in said[0]


def test_a_failed_bootout_does_not_stop_the_install(stand):
    stand.run.codes = {"bootout": 3}                 # nothing was loaded: launchctl says so with a non-zero code
    assert stand.install() == 0
    assert [c[0] for c in stand.run.calls] == ["bootout", "bootstrap"]
    assert stand.plist.exists()


def test_install_never_writes_through_a_link(stand, tmp_path):
    target = tmp_path / "elsewhere.plist"
    target.write_bytes(b"not the cell's")
    stand.plist.parent.mkdir(parents=True)
    stand.plist.symlink_to(target)
    assert stand.install() == 0
    assert not stand.plist.is_symlink() and stat.S_ISREG(os.lstat(stand.plist).st_mode)
    assert target.read_bytes() == b"not the cell's"
    assert stand.plist.read_bytes() == install.plist(stand.python, stand.gate_root)


def test_install_refuses_a_launch_agents_folder_that_is_a_link(stand, tmp_path, capsys):
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (stand.home_dir / "Library").mkdir()
    stand.plist.parent.symlink_to(elsewhere)
    assert stand.install() == 20
    assert os.listdir(elsewhere) == [] and stand.run.calls == []
    assert len(_said(capsys)) == 1


def test_plist_is_written_in_one_step(stand, monkeypatch):
    stand.plist.parent.mkdir(parents=True)
    stand.plist.write_bytes(b"an older one")
    opened, renamed, during = [], [], []
    real_open, real_rename, real_write = os.open, os.rename, os.write

    def spy_open(path, flags, *args, **kwargs):
        opened.append((os.fspath(path), flags, args, kwargs))
        return real_open(path, flags, *args, **kwargs)

    def spy_rename(src, dst, *args, **kwargs):
        renamed.append((os.fspath(src), os.fspath(dst)))
        return real_rename(src, dst, *args, **kwargs)

    def spy_write(fd, data):
        during.append(stand.plist.read_bytes())          # what launchd would find at the name at this moment
        return real_write(fd, data)

    monkeypatch.setattr(install.os, "open", spy_open)
    monkeypatch.setattr(install.os, "rename", spy_rename)
    monkeypatch.setattr(install.os, "write", spy_write)
    assert stand.install() == 0
    monkeypatch.undo()
    assert during and all(seen == b"an older one" for seen in during)
    writes = [o for o in opened if o[1] & os.O_CREAT]
    assert len(writes) == 1
    name, flags, args, _ = writes[0]
    assert os.path.basename(name) != stand.plist.name and not name.endswith(".plist")
    assert flags & os.O_EXCL and flags & os.O_NOFOLLOW and args[0] == 0o600
    assert len(renamed) == 1 and os.path.basename(renamed[0][0]) == os.path.basename(name)
    assert os.path.basename(renamed[0][1]) == stand.plist.name
    assert sorted(os.listdir(stand.plist.parent)) == [stand.plist.name]          # the temporary name is gone
    assert stand.plist.read_bytes() == install.plist(stand.python, stand.gate_root)


def test_a_failed_write_leaves_no_temporary_file(stand, monkeypatch, capsys):
    def broken(fd, data):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(install.os, "write", broken)
    assert stand.install() == 20
    assert os.listdir(stand.plist.parent) == [] and stand.run.calls == []
    said = _said(capsys)
    assert len(said) == 1 and "nothing was installed" in said[0]


def test_the_startup_organ_understands_the_installed_plist(stand):
    assert stand.install() == 0
    guard = safety.Guard(stand.home_dir)
    item = startup.read_item(stand.plist, "user", guard)
    assert item.readable and item.label == install.LABEL
    assert item.program == str(guard.resolve(stand.python)) and item.inline is True and item.script is None


def test_install_says_when_the_package_cannot_be_read(stand, capsys):
    os.link(stand.package / "__init__.py", stand.package / "twin.py")      # a file with a second name
    assert stand.install() == 0
    said = _said(capsys)
    own = [line for line in said if "watch its own code" in line]
    assert len(own) == 1 and "link" in own[0]
    assert said[0].startswith("the cell is installed")


def test_install_says_plainly_when_the_package_check_fails(stand, monkeypatch, capsys):
    def broken(self):
        raise RuntimeError("boom")

    monkeypatch.setattr(install.SelfOrgan, "_package", broken)
    assert stand.install() == 0
    said = _said(capsys)
    assert sum("could not be checked" in line for line in said) == 1 and not any("boom" in line for line in said)


def test_install_writes_nothing_into_the_gate_home_but_nothing(stand, monkeypatch):
    def tree(root):
        out = {}
        for dirpath, dirnames, filenames in os.walk(root):
            for name in dirnames + filenames:
                path = os.path.join(dirpath, name)
                info = os.lstat(path)
                out[path] = (info.st_mode, info.st_size, info.st_mtime_ns,
                             install.Path(path).read_bytes() if stat.S_ISREG(info.st_mode) else None)
        return out

    before = tree(stand.gate_root)
    opened_for_writing = []
    real_open = os.open

    def spy(path, flags, *args, **kwargs):
        if flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT):
            opened_for_writing.append(os.fspath(path))
        return real_open(path, flags, *args, **kwargs)

    monkeypatch.setattr(os, "open", spy)
    assert stand.install() == 0
    monkeypatch.undo()
    assert tree(stand.gate_root) == before                       # keys/, trust/certs/: untouched
    assert not (stand.gate_root / "sense").exists()              # the record is neither created nor opened
    assert not any(str(stand.gate_root) in path for path in opened_for_writing)


# --- removing ----------------------------------------------------------------------------------------------------

def test_uninstall_unloads_and_removes(stand, capsys):
    stand.install()
    stand.run.calls.clear()
    capsys.readouterr()
    assert stand.uninstall() == 0
    assert stand.run.calls == [["bootout", f"gui/{stand.uid()}/local.tesseract-gate.sense"]]
    assert not stand.plist.exists()
    said = _said(capsys)
    assert said[0].startswith("the cell is removed")
    assert any("kept" in line and str(stand.gate_root / "sense") in line for line in said)


def test_uninstall_when_nothing_is_installed_is_ok(stand, capsys):
    stand.run.codes = {"bootout": 3}
    assert stand.uninstall() == 0
    assert stand.run.calls == [["bootout", f"gui/{stand.uid()}/local.tesseract-gate.sense"]]
    assert not (stand.home_dir / "Library").exists()
    assert _said(capsys)[0].startswith("the cell is removed")


def test_uninstall_removes_the_plist_even_when_bootout_fails(stand):
    stand.install()
    stand.run.calls.clear()
    stand.run.codes = {"bootout": 5}
    assert stand.uninstall() == 0
    assert stand.run.calls == [["bootout", f"gui/{stand.uid()}/local.tesseract-gate.sense"]]
    assert not stand.plist.exists()


def test_uninstall_boots_out_even_when_the_plist_is_gone(stand):
    stand.install()
    stand.plist.unlink()
    stand.run.calls.clear()
    assert stand.uninstall() == 0
    assert stand.run.calls == [["bootout", f"gui/{stand.uid()}/local.tesseract-gate.sense"]]


def test_uninstall_removes_a_link_not_its_target(stand, tmp_path):
    target = tmp_path / "elsewhere.plist"
    target.write_bytes(b"not the cell's")
    stand.plist.parent.mkdir(parents=True)
    stand.plist.symlink_to(target)
    assert stand.uninstall() == 0
    assert not os.path.lexists(stand.plist) and target.read_bytes() == b"not the cell's"


def test_uninstall_says_so_when_the_plist_cannot_be_removed(stand, capsys):
    stand.plist.mkdir(parents=True)                      # something at the name that unlink cannot remove
    assert stand.uninstall() == 20
    assert [c[0] for c in stand.run.calls] == ["bootout"]
    said = _said(capsys)
    assert len(said) == 1 and "could not be removed" in said[0] and str(stand.plist) in said[0]


def test_nothing_in_the_cell_installs_itself():
    """Nothing in sense/ reaches the installer: only the owner, through `gate sense install`, does."""
    import re
    folder = install.Path(install.__file__).parent
    pattern = re.compile(r"import\s+install\b|from\s+\.+install\b|sense\.install\b|install\.(install|plist)\b"
                         r"|bootstrap")
    for path in folder.rglob("*.py"):
        if path.name == "install.py" or path.name == "safety.py":       # safety only lists the allowed shapes
            continue
        assert not pattern.search(path.read_text()), path


def test_every_path_said_by_install_and_uninstall_is_made_visible(stand, tmp_path, capsys):
    stand.gate_root = tmp_path / "gate\u202ehome"          # a bidi override: a plist holds it, a terminal obeys it
    stand.home = Home(stand.gate_root)
    assert stand.install() == 0
    assert stand.uninstall() == 0
    odd = tmp_path / "user\x1b[2J"
    odd.mkdir()
    install.plist_path(odd).mkdir(parents=True)              # cannot be removed: the line names it
    assert install.uninstall(odd, gate_home=stand.gate_root) == 20
    said = _said(capsys)
    assert sum("\\u202e" in line for line in said) == 2 and sum("\\x1b[2J" in line for line in said) == 1
    assert not any("\x1b" in line or "\u202e" in line for line in said)


def test_a_path_a_plist_cannot_hold_is_refused_before_anything_is_written(stand, tmp_path, capsys):
    stand.home = Home(tmp_path / "gate\x1bhome")             # XML cannot hold a control character
    assert stand.install() == 20
    assert stand.run.calls == [] and not (stand.home_dir / "Library").exists()
    said = _said(capsys)
    assert len(said) == 1 and "nothing was installed" in said[0]


def test_a_refused_launchctl_call_counts_as_a_failure(stand, monkeypatch, capsys):
    def refuse(name, args, **kwargs):
        stand.run.calls.append(list(args))
        raise safety.Refused("bad_arguments")

    monkeypatch.setattr(safety, "run_tool", refuse)
    assert stand.install() == 20
    assert [c[0] for c in stand.run.calls] == ["bootout", "bootstrap"]
    assert not os.path.lexists(stand.plist)
    capsys.readouterr()
    stand.plist.write_bytes(b"x")
    assert stand.uninstall() == 0 and not os.path.lexists(stand.plist)
