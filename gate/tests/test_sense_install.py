"""Installing and removing the cell's LaunchAgent, with stand-ins only.

`safety.run_tool` is replaced by a small stand-in launchd with a state, which accepts only the shapes
`safety._launchctl_ok` allows. Behind it stand two more barriers: the tool's path is one that does not exist, and
`subprocess.run` and `Popen` fail the test. So the real `launchctl` is never started. Spies are set inside
`pytest.MonkeyPatch.context()`: `monkeypatch.undo()` would take the barriers away with them. Every home folder is a
stand-in under tmp_path, also the one `install.account_home` gives, and the user database behind that function fails the
test: nothing is ever written into the real ~/Library/LaunchAgents. The clock is a stand-in too, so no test waits. The
platform is set to macOS where the body is tested, so these tests run on Linux as well, and the user id to one that is
not root.
"""

from __future__ import annotations

import errno
import os
import plistlib
import re
import stat
from types import SimpleNamespace

import pytest
import sense_touch

from tesseract_gate import prompts
from tesseract_gate.home import Home
from tesseract_gate.sense import install, safety
from tesseract_gate.sense.organs import startup

ARGS_TAIL = ["-I", "-m", "tesseract_gate.cli", "sense", "run", "--agent"]
KEYS = {"Label", "ProgramArguments", "EnvironmentVariables", "RunAtLoad", "KeepAlive", "ProcessType", "LowPriorityIO",
        "Nice", "ThrottleInterval", "StandardErrorPath"}
LABEL = "local.tesseract-gate.sense"
UID = 501
SERVICE = f"gui/{UID}/{LABEL}"
GONE_NOW = "no cell is loaded now and none starts at login"
MAY_RUN = "the cell may still run until you log out"
NOT_SAID = "launchd did not say whether an earlier cell has stopped"
TOLD = "the earlier cell was told to stop and may still end"
STOPPED = "the earlier cell was stopped"
ITEM_STAYS = "its startup item is still in place, and it starts again at the next login"
LOG_OUT = "log out and in, then try again"
FIX = "put that right and try again"
AGAIN = "run `gate sense install` again"
UNINSTALL = "log out and in, or run `gate sense uninstall`"
A_LINK_OR_A_FILE = "a link or a file stands where the folder should be"


class Clock:
    """Stands in for `install.time`: moves only when someone sleeps or a tool takes its time."""

    def __init__(self):
        self.now, self.sleeps = 1000.0, 0

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps += 1
        if self.sleeps > 5000:
            pytest.fail("a wait that does not end")
        self.now += seconds


class Launchd:
    """Stands in for `safety.run_tool` and for the launchd behind it: one label, with a state.

    `loaded` is the item (its bytes) the cell was loaded from, or None. A cell that was told to stop is gone `stops_in`
    seconds later (None: never); until then `print` finds it and `bootstrap` refuses the label, as launchd does.
    `refuses` names the verbs launchd does not carry out. `answers` is what launchctl says for a verb whatever launchd
    did, once per entry when it is a list: -1 is a tool that did not come back, so a `bootstrap` with -1 is a cell that
    is loading when the owner's command gives up on it. `takes` is how many seconds a verb's tool needs. `before` and
    `after` are called when the tool starts and when launchd has done its part; they may raise, as a Ctrl-C does.
    `watch` sees every call first. A call the runner refuses fails the test, whatever the product catches."""

    def __init__(self, clock):
        self.clock, self.calls = clock, []
        self.loaded, self.ends_at, self.stops_in = None, None, 0.0
        self.refuses, self.answers, self.takes = set(), {}, {}
        self.before, self.after, self.watch = {}, {}, _nothing

    def __call__(self, name, args, *, env=None, timeout=20):
        args = list(args)
        if name != "launchctl" or not safety._launchctl_ok(args):
            pytest.fail(f"a call safety.run_tool refuses: {name} {args}")
        if len(self.calls) > 5000 or timeout < 1:
            pytest.fail("the tool is asked without end, or without time to answer")
        verb = args[0]
        self.watch(verb)
        self.calls.append(args)
        self.before.get(verb, _nothing)()
        truth = getattr(self, f"_{verb}")(args)
        self.after.get(verb, _nothing)()
        needs = self.takes.get(verb, 0.01)
        self.clock.now += min(needs, timeout)
        said = self.answers.get(verb, truth)
        if isinstance(said, list):
            said = said.pop(0) if said else truth
        return (said if needs <= timeout else -1), b""

    def holds(self):
        """The item the cell is loaded from at this moment, or None."""
        if self.ends_at is not None and self.clock.now >= self.ends_at:
            self.loaded = self.ends_at = None
        return self.loaded

    def _bootout(self, args):
        if self.holds() is None:
            return 3                                                # no such process
        if "bootout" in self.refuses:
            return 1
        if self.ends_at is not None:
            return 36                                               # already in progress
        if self.stops_in is not None:
            self.ends_at = self.clock.now + self.stops_in
        return 0                                                    # said before the cell has ended

    def _print(self, args):
        return 113 if self.holds() is None else 0

    def _bootstrap(self, args):
        if self.holds() is not None:
            return 5 if self.ends_at is None else 37                # the label is still there
        if "bootstrap" in self.refuses:
            return 5
        try:
            data = install.Path(args[2]).read_bytes()
            assert plistlib.loads(data)["Label"] == LABEL
        except Exception:                                           # no item at the name, or half of one
            return 5
        self.loaded = data
        return 0

    def story(self):
        """The verbs in order, a row of questions counted once."""
        verbs = [args[0] for args in self.calls]
        return [v for i, v in enumerate(verbs) if v != "print" or i == 0 or verbs[i - 1] != "print"]


BOTH = pytest.mark.parametrize("command, outcome", [("install", "nothing was installed"),
                                                    ("uninstall", "nothing was removed")])


def _nothing(*args):
    pass


def _raises(error, always=False):
    """A function that raises the first time it is called, or always."""
    left = [error]

    def hook(*args, **kwargs):
        if left:
            raise left[0] if always else left.pop()
    return hook


class Stand:
    """An owner's home, a gate with its package, a terminal, a clock and a launchd: all of them stand-ins."""

    def __init__(self, tmp_path, monkeypatch):
        self.home_dir = tmp_path / "home"
        self.home_dir.mkdir()
        tool = tmp_path / "tool"
        self.python = tool / "bin" / "python3"                      # a link, as in every virtual environment
        self.python.parent.mkdir(parents=True)
        (tool / "python3.14").write_bytes(b"#! not really an interpreter\n")
        self.python.symlink_to(tool / "python3.14")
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
        self.terminal, self.uid, self.account = True, UID, None     # None: HOME is the account's home, as it should be
        self.clock = Clock()
        self.launchd = Launchd(self.clock)
        monkeypatch.setattr(safety, "run_tool", self.launchd)
        monkeypatch.setitem(safety.TOOLS, "launchctl", "/nonexistent/launchctl")
        monkeypatch.setattr(safety.subprocess, "run", _no_real_tool)
        monkeypatch.setattr(safety.subprocess, "Popen", _no_real_tool)
        monkeypatch.setattr(prompts, "interactive", lambda: self.terminal)
        monkeypatch.setattr(install.sys, "platform", "darwin")
        monkeypatch.setattr(install.os, "getuid", lambda: self.uid)
        monkeypatch.setattr(install, "account_home", lambda uid: self.account or self.home_dir)
        monkeypatch.setattr(install, "time", self.clock)

    @property
    def plist(self):
        return self.home_dir / "Library" / "LaunchAgents" / f"{LABEL}.plist"

    @property
    def cell(self):
        return self.home.root / "sense"

    def install(self, **paths):
        return install.install(self.home, self.home_dir, paths.get("python", self.python),
                               paths.get("package", self.package))

    def uninstall(self):
        return install.uninstall(self.home_dir)

    def earlier(self):
        """An earlier cell: its item at the plist's name, and loaded from it. Returns the item."""
        self.plist.parent.mkdir(parents=True, exist_ok=True)
        old = install.plist(self.python, self.home_dir / "an-older-gate-home")
        self.plist.write_bytes(old)
        self.launchd.loaded = old
        return old

    def item(self):
        """The bytes at the plist's name, or None."""
        return self.plist.read_bytes() if os.path.lexists(self.plist) else None

    def beside(self):
        """Every other name in the startup folder, with its bytes."""
        if not self.plist.parent.is_dir():
            return {}
        return {p.name: p.read_bytes() for p in self.plist.parent.iterdir() if p != self.plist}

    def states(self):
        """Filled at every call of the tool with what is on disk as it starts: (verb, item, names beside it)."""
        seen = []
        self.launchd.watch = lambda verb: seen.append((verb, self.item(), self.beside()))
        return seen


def _no_real_tool(*args, **kwargs):
    pytest.fail("the real tool must never be started")              # no Exception: nothing in the product catches it


def _no_real_account(*args):
    pytest.fail("the real user database must never be asked")


@pytest.fixture(autouse=True)
def no_real_account(monkeypatch):
    """Below `account_home`, for every test here: the installer's own name for the user database, nobody else's."""
    monkeypatch.setattr(install, "pwd", SimpleNamespace(getpwuid=_no_real_account))


@pytest.fixture
def stand(tmp_path, monkeypatch, no_real_account):
    return Stand(tmp_path, monkeypatch)


def _said(capsys):
    captured = capsys.readouterr()
    assert captured.out == ""
    return captured.err.splitlines()


def _installed(stand):
    return ("installed: the cell is loaded and starts at every login; look at `gate sense status` in ten minutes;"
            f" the record is in {stand.cell}")


def _stays(stand, temporary, why):
    return (f"the temporary file {stand.plist.parent / temporary} could not be removed ({why}): `gate sense uninstall`"
            " removes it")


def _file(path):
    """What a file is: replaced or written again, it is another."""
    info = os.lstat(path)
    return info.st_ino, info.st_mtime_ns, info.st_size


def _blind(mp, stand, error=errno.EIO):
    """A look at the plist's name, or at a name beside it, cannot be made."""
    real = os.lstat

    def lstat(path, *, dir_fd=None):
        if dir_fd is not None or os.path.dirname(os.fspath(path)) == str(stand.plist.parent):
            raise OSError(error, os.strerror(error), os.fspath(path))
        return real(path)

    mp.setattr(install.os, "lstat", lstat)


def _cannot_remove(mp, name, error=errno.EPERM):
    """`os.unlink` refuses this one name."""
    real = os.unlink

    def unlink(path, *, dir_fd=None):
        if os.path.basename(path) == name:
            raise OSError(error, os.strerror(error), os.fspath(path))
        return real(path, dir_fd=dir_fd)

    mp.setattr(install.os, "unlink", unlink)


# --- the file --------------------------------------------------------------------------------------------------

def test_plist_contents(tmp_path):
    python, gate_home = tmp_path / "bin" / "python3", tmp_path / "gate-home"
    data = install.plist(python, gate_home)
    assert data.startswith(b"<?xml")
    parsed = plistlib.loads(data)
    assert set(parsed) == KEYS
    assert parsed["Label"] == install.LABEL == safety.AGENT_LABEL == LABEL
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


ODD = ["\x1b", "\r", "\uffff", "\udcff"]         # refused; comes back as a newline; no reader takes it; no UTF-8


@pytest.mark.parametrize("odd", ODD)
def test_plist_holds_only_paths_that_come_back_as_they_were(tmp_path, odd):
    fine = tmp_path / "a & b <c> \t\n\u0130"
    parsed = plistlib.loads(install.plist(fine / "python3", fine))
    assert parsed["ProgramArguments"][0] == str(fine / "python3") and \
        parsed["EnvironmentVariables"]["GATE_HOME"] == str(fine)
    for python, gate_home in ((tmp_path / odd, tmp_path / "g"), (tmp_path / "python3", tmp_path / odd)):
        with pytest.raises(ValueError):
            install.plist(python, gate_home)


def test_the_item_keeps_the_interpreters_own_path_and_makes_every_path_absolute(stand, tmp_path, monkeypatch):
    """The interpreter of an environment is a link. With the link followed, the cell starts outside the environment,
    finds no package and fails every 30 s, while install reports success."""
    monkeypatch.chdir(tmp_path)
    assert stand.python.is_symlink()
    stand.home = Home(install.Path("gate-home"))
    assert stand.install(python=install.Path("tool/bin/python3"), package=install.Path("tool/lib/tesseract_gate")) == 0
    item = plistlib.loads(stand.item())
    assert item["ProgramArguments"][0] == str(tmp_path / "tool" / "bin" / "python3")
    assert item["EnvironmentVariables"]["GATE_HOME"] == str(tmp_path / "gate-home")
    assert item["StandardErrorPath"] == str(tmp_path / "gate-home" / "sense" / "agent.err")
    assert (tmp_path / "gate-home" / "sense").is_dir()              # the folder made is the one the item names


# --- refusals before anything is done ----------------------------------------------------------------------------

def _untouched(stand):
    return stand.launchd.calls == [] and not (stand.home_dir / "Library").exists() and not os.path.lexists(stand.cell)


@pytest.mark.parametrize("platform, uid", [("darwin", UID), ("linux", UID), ("darwin", 0)])
def test_install_needs_a_terminal(stand, monkeypatch, capsys, platform, uid):
    """22 comes before every other answer."""
    monkeypatch.setattr(install.sys, "platform", platform)
    stand.terminal, stand.uid = False, uid
    assert stand.install() == 22
    assert _said(capsys) == ["gate: this needs the owner at a terminal"]
    assert _untouched(stand)


@pytest.mark.parametrize("uid", [UID, 0])
def test_uninstall_needs_a_terminal(stand, capsys, uid):
    old = stand.earlier()
    stand.terminal, stand.uid = False, uid
    assert stand.uninstall() == 22
    assert _said(capsys) == ["gate: this needs the owner at a terminal"]
    assert stand.launchd.calls == [] and stand.item() == old


@pytest.mark.parametrize("uid", [UID, 0])
def test_install_off_macos_exits_2_and_does_nothing(stand, monkeypatch, capsys, uid):
    monkeypatch.setattr(install.sys, "platform", "linux")
    stand.uid = uid
    assert stand.install() == 2
    assert _said(capsys) == ["gate sense watches macOS only for now"]
    assert _untouched(stand)


def test_uninstall_off_macos_removes_the_file_and_runs_nothing(stand, monkeypatch, capsys):
    stand.earlier()
    monkeypatch.setattr(install.sys, "platform", "linux")
    assert stand.uninstall() == 0
    assert stand.launchd.calls == [] and stand.item() is None
    assert _said(capsys)[0].startswith("removed: ")
    assert stand.uninstall() == 0
    assert stand.launchd.calls == [] and _said(capsys) == ["nothing was installed"]


def test_uninstall_off_macos_says_so_when_the_file_stays(stand, monkeypatch, capsys):
    old = stand.earlier()
    monkeypatch.setattr(install.sys, "platform", "linux")
    with pytest.MonkeyPatch.context() as mp:
        _cannot_remove(mp, stand.plist.name)
        assert stand.uninstall() == 20
    assert stand.item() == old and stand.launchd.calls == []
    assert _said(capsys) == [f"not finished: the startup item {stand.plist} could not be removed"
                             f" ({os.strerror(errno.EPERM)}): remove it by hand, or a cell may start at login"]


def test_neither_command_runs_as_root(stand, tmp_path, capsys):
    stand.uid = 0
    stand.home = Home(tmp_path / "no-gate-home-yet")
    assert stand.install() == 20
    assert _said(capsys) == ["nothing was installed: run it as yourself, not with sudo"]
    assert _untouched(stand) and not stand.home.root.exists()       # no gate home that only root can use
    old = stand.earlier()
    assert stand.uninstall() == 20
    assert _said(capsys) == ["nothing was removed: run it as yourself, not with sudo"]
    assert stand.launchd.calls == [] and stand.item() == old


def test_the_real_account_is_out_of_reach_of_every_test():
    with pytest.raises(pytest.fail.Exception):
        install.account_home(os.getuid())


def test_the_accounts_home_comes_from_the_user_database_and_not_from_home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "another"))
    asked = []

    def getpwuid(uid):
        asked.append(uid)
        if uid == 7:
            raise KeyError("getpwuid(): uid not found: 7")
        return SimpleNamespace(pw_dir={8: "", 9: "relative"}.get(uid, str(tmp_path / "account")))

    monkeypatch.setattr(install, "pwd", SimpleNamespace(getpwuid=getpwuid))
    assert install.account_home(UID) == tmp_path / "account"
    assert [install.account_home(uid) for uid in (7, 8, 9)] == [None, None, None]
    assert asked == [UID, 7, 8, 9]


@BOTH
@pytest.mark.parametrize("home", ["another folder", "a missing one", "a relative one", "one in a guarded folder",
                                  "a link into a guarded folder", "another user's"])
def test_both_commands_refuse_a_home_that_is_not_the_accounts(stand, tmp_path, monkeypatch, capsys, command, outcome,
                                                              home):
    """launchd reads startup items only in the account's own home folder, whatever HOME says."""
    old, account = stand.earlier(), stand.home_dir
    documents = account / "Documents"
    (documents / "work").mkdir(parents=True)
    (account / "link").symlink_to(documents / "work")
    (tmp_path / "another").mkdir()
    monkeypatch.chdir(tmp_path)
    stand.account = account
    stand.home_dir = {"another folder": tmp_path / "another", "a missing one": tmp_path / "missing",
                      "a relative one": install.Path("another"), "one in a guarded folder": documents / "work",
                      "a link into a guarded folder": account / "link",
                      "another user's": install.Path("/Users/somebody-else")}[home]
    ids, seen = sense_touch.guarded_ids([documents]), []
    with pytest.MonkeyPatch.context() as mp:
        at_call = sense_touch.record(mp, seen, ids)
        assert getattr(stand, command)() == 20
    assert at_call == [] and sense_touch.touches(seen, ids) == []
    assert _said(capsys) == [f"{outcome}: HOME is {stand.home_dir}, which is not the home folder of your account, and"
                             f" launchd reads startup items only there; run the command with HOME={account}"]
    assert stand.launchd.calls == [] and stand.launchd.loaded == old and not stand.cell.exists()
    assert install.plist_path(account).read_bytes() == old and os.listdir(tmp_path / "another") == []


@pytest.mark.parametrize("home", ["a link to it", "through its parent", "in capitals"])
def test_another_spelling_of_the_accounts_home_is_the_same_folder(stand, tmp_path, capsys, home):
    """And the item is named by the account's own spelling, the one launchd uses."""
    (tmp_path / "home-link").symlink_to(stand.home_dir)
    stand.account = stand.home_dir
    stand.home_dir = {"a link to it": tmp_path / "home-link", "through its parent": stand.home_dir / ".." / "home",
                      "in capitals": install.Path(str(stand.home_dir).upper())}[home]
    assert stand.install() == 0
    item = install.plist_path(stand.account)
    assert stand.launchd.calls[-1] == ["bootstrap", f"gui/{UID}", str(item)] and item.is_file()
    capsys.readouterr()
    assert stand.uninstall() == 0
    assert not item.exists() and _said(capsys) == [_removed(stand.gate_root / "sense")]


@BOTH
def test_an_account_without_a_home_folder_is_refused(stand, monkeypatch, capsys, command, outcome):
    monkeypatch.setattr(install, "account_home", lambda uid: None)
    assert getattr(stand, command)() == 20
    assert _said(capsys) == [f"{outcome}: the user database names no home folder for your account, and launchd reads"
                             " startup items only there"]
    assert _untouched(stand)


ADVICE = {"python": "install the gate outside it (for example with uv tool install)",
          "package": "install the gate outside it (for example with uv tool install)",
          "gate_home": "choose another gate home (GATE_HOME)"}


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
    """The advice fits the cause: a reinstall does not move a gate home."""
    paths = _guarded_case(stand, where)
    named = paths.get(where) or stand.home.root
    assert stand.install(**paths) == 20
    assert _said(capsys) == [f"nothing was installed: {named} is in a folder the system guards, or cannot be examined;"
                             f" {ADVICE[where]} and try again"]
    assert _untouched(stand)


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


@pytest.mark.parametrize("name", ["Library", "Library/LaunchAgents"])
def test_install_refuses_a_startup_folder_that_leads_into_a_guarded_one(stand, capsys, name):
    documents = stand.home_dir / "Documents"
    (documents / "mine").mkdir(parents=True)
    link = stand.home_dir / name
    link.parent.mkdir(exist_ok=True)
    link.symlink_to(documents / "mine")
    ids, seen = sense_touch.guarded_ids([documents]), []
    with pytest.MonkeyPatch.context() as mp:
        at_call = sense_touch.record(mp, seen, ids)
        assert stand.install() == 20
    assert seen and at_call == [] and sense_touch.touches(seen, ids) == []
    assert os.listdir(documents / "mine") == [] and stand.launchd.calls == [] and not stand.cell.exists()
    assert _said(capsys) == [f"nothing was installed: {stand.plist.parent} is in a folder the system guards, or cannot"
                             " be examined; make it a real folder in your home, not one behind a link, and try again"]


def test_install_refuses_a_home_the_guard_cannot_use(stand, tmp_path, capsys):
    """The account's own home folder, here a link that leads to itself."""
    stand.home_dir = tmp_path / "round-and-round"
    stand.home_dir.symlink_to(stand.home_dir)
    assert stand.install() == 20
    assert _said(capsys) == [f"nothing was installed: your home folder {stand.home_dir} cannot be examined; {FIX}"]
    assert stand.launchd.calls == [] and not stand.cell.exists()


def test_the_refusal_touches_nothing_in_the_guarded_folder(stand):
    paths = _guarded_case(stand, "package")
    desktop = stand.home_dir / "Desktop"
    ids = sense_touch.guarded_ids([desktop])
    seen = []
    with pytest.MonkeyPatch.context() as mp:
        at_call = sense_touch.record(mp, seen, ids)
        assert stand.install(**paths) == 20
    assert seen and at_call == [] and sense_touch.touches(seen, ids) == []


@pytest.mark.parametrize("odd", ODD[:3])                              # the guard refuses what is no UTF-8 before this
@pytest.mark.parametrize("where", ["python", "gate_home"])
def test_a_path_a_plist_cannot_hold_is_refused_before_anything_is_written(stand, tmp_path, capsys, where, odd):
    path = tmp_path / f"od{odd}d" / where
    if where == "gate_home":
        stand.home = Home(path)
        advice = "choose another gate home (GATE_HOME)"
    else:
        stand.python = path
        advice = "install the gate elsewhere (for example with uv tool install)"
    assert stand.install() == 20
    assert _untouched(stand) and not path.parent.exists()
    assert _said(capsys) == [f"nothing was installed: a startup item cannot hold the path {prompts.visible(path)};"
                             f" {advice} and try again"]


# --- the cell's folder -------------------------------------------------------------------------------------------

@pytest.mark.parametrize("what", ["a link", "a dangling link", "a file", "a gate home that is a file"])
def test_install_refuses_a_cell_folder_it_cannot_use(stand, tmp_path, capsys, what):
    old = stand.earlier()
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    os.chmod(elsewhere, 0o755)
    if what == "a link":
        stand.cell.symlink_to(elsewhere)
    elif what == "a dangling link":
        stand.cell.symlink_to(tmp_path / "nowhere")
    elif what == "a file":
        stand.cell.write_text("mine")
    else:
        stand.home = Home(stand.gate_root / "keys" / "sign.key")
    assert stand.install() == 20
    assert _said(capsys) == [f"nothing was installed: the cell's folder {stand.cell} cannot be used"
                             f" ({A_LINK_OR_A_FILE}); put that right and try again"]
    assert stand.launchd.calls == [] and stand.item() == old and stand.beside() == {}       # the earlier cell runs on
    assert os.listdir(elsewhere) == [] and stat.S_IMODE(os.lstat(elsewhere).st_mode) == 0o755
    assert not (tmp_path / "nowhere").exists()


def test_a_cell_folder_the_system_refuses_is_a_refusal_too(stand, monkeypatch, capsys):
    monkeypatch.setattr(safety, "cell_folder",
                        _raises(PermissionError(errno.EACCES, os.strerror(errno.EACCES), "/a/path")))
    assert stand.install() == 20
    assert _said(capsys) == [f"nothing was installed: the cell's folder {stand.cell} cannot be used"
                             f" ({os.strerror(errno.EACCES)}); put that right and try again"]
    assert _untouched(stand)


def test_install_makes_a_missing_gate_home_for_the_cell(stand, tmp_path):
    """launchd cannot open the file for the cell's errors in a folder that is not there."""
    stand.home = Home(tmp_path / "no-gate-home-yet")
    assert stand.install() == 0
    for folder in (stand.home.root, stand.cell):
        assert stat.S_IMODE(os.lstat(folder).st_mode) == 0o700
    assert os.path.dirname(plistlib.loads(stand.item())["StandardErrorPath"]) == str(stand.cell)


@pytest.mark.parametrize("record", [False, True])
def test_install_writes_nothing_into_the_gate_home_but_the_cells_empty_folder(stand, record):
    """A second install finds the cell's folder with the record in it: neither is touched."""
    def tree(root):
        out = {}
        for dirpath, dirnames, filenames in os.walk(root):
            for name in dirnames + filenames:
                path = os.path.join(dirpath, name)
                info = os.lstat(path)
                out[path] = (info.st_mode, info.st_size, info.st_mtime_ns,
                             install.Path(path).read_bytes() if stat.S_ISREG(info.st_mode) else None)
        return out

    os.chmod(stand.gate_root, 0o750)
    if record:
        stand.cell.mkdir(mode=0o700)
        (stand.cell / "sense.db").write_bytes(b"the record")
    before = tree(stand.gate_root)
    opened_for_writing = []
    real_open = os.open

    def spy(path, flags, *args, **kwargs):
        if flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT):
            opened_for_writing.append(os.fspath(path))
        return real_open(path, flags, *args, **kwargs)

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(os, "open", spy)
        assert stand.install() == 0
    after = tree(stand.gate_root)
    if not record:
        assert after.pop(str(stand.cell))[0] == stat.S_IFDIR | 0o700
    assert after == before                                          # keys/, trust/certs/: untouched; no record made
    assert stat.S_IMODE(os.lstat(stand.gate_root).st_mode) == 0o750
    assert len(opened_for_writing) == 1 and not os.path.isabs(opened_for_writing[0])      # the startup item alone


# --- writing and loading -----------------------------------------------------------------------------------------

def test_install_writes_and_loads(stand, capsys):
    assert stand.install() == 0
    assert stand.launchd.calls == [["bootout", SERVICE], ["print", SERVICE],
                                   ["bootstrap", f"gui/{UID}", str(stand.plist)]]
    assert stand.item() == install.plist(stand.python, stand.gate_root) == stand.launchd.holds()
    assert stat.S_IMODE(os.lstat(stand.plist).st_mode) == 0o600
    agents = stand.plist.parent
    assert stat.S_IMODE(os.lstat(agents).st_mode) == 0o700           # created by install
    assert os.listdir(agents) == [stand.plist.name]
    assert _said(capsys) == [_installed(stand)]                      # loaded is what is known, not that it runs


def test_install_keeps_the_mode_of_an_existing_launch_agents_folder(stand):
    agents = stand.plist.parent
    agents.mkdir(parents=True)
    os.chmod(agents, 0o755)
    (agents / "other.plist").write_bytes(b"someone else's")
    assert stand.install() == 0
    assert stat.S_IMODE(os.lstat(agents).st_mode) == 0o755
    assert (agents / "other.plist").read_bytes() == b"someone else's"


@pytest.mark.parametrize("stops_in", [0.0, 0.05, 0.95, 5.0, 29.0])
def test_a_second_install_waits_until_the_earlier_cell_is_gone(stand, capsys, stops_in):
    """`bootout` comes back before the cell has ended, and launchd refuses a label that is still there. The new item
    takes its name only when the earlier cell is gone."""
    old, new = stand.earlier(), install.plist(stand.python, stand.gate_root)
    assert old != new
    stand.launchd.stops_in = stops_in
    states = stand.states()
    assert stand.install() == 0
    assert stand.launchd.story() == ["bootout", "print", "bootstrap"]
    for verb, item, beside in states:
        if verb == "bootstrap":
            assert item == new and beside == {}
        else:
            assert item == old and list(beside.values()) == [new]
    assert stand.launchd.holds() == stand.item() == new and stand.beside() == {}
    assert _said(capsys) == [_installed(stand)]


def test_install_replaces_an_older_plist_of_its_own(stand):
    stand.plist.parent.mkdir(parents=True)
    stand.plist.write_bytes(b"an older one")                         # there, and not loaded
    assert stand.install() == 0
    assert stand.item() == install.plist(stand.python, stand.gate_root) == stand.launchd.holds()


@pytest.mark.parametrize("told, said", [(0, "it was told to stop and may still end"),
                                        (36, "it was told to stop and may still end"), (-1, "it may still end"),
                                        (3, "it may still end"), (113, "it may still end"), (1, None), (5, None)])
def test_a_cell_that_does_not_stop_keeps_its_item(stand, capsys, told, said):
    """Nothing was changed only when launchd refused the stop. Once it has accepted it, or did not say, the cell may
    end any moment: then nothing watches until the next login, and the line must not deny it. 3 and 113 are "no such
    cell", and `print` shows one: nobody knows then."""
    old = stand.earlier()
    before, start = _file(stand.plist), stand.clock.now
    if told in (1, 5):
        stand.launchd.refuses.add("bootout")
    stand.launchd.stops_in, stand.launchd.answers["bootout"] = None, told
    assert stand.install() == 20
    then = "run `gate sense uninstall` and try again, or log out and in"
    assert _said(capsys) == [f"nothing was changed: the cell that is running did not stop; {then}" if said is None else
                             f"nothing was installed: the earlier cell did not stop within 30 s; {said}; {ITEM_STAYS};"
                             f" {then}"]
    assert stand.launchd.story() == ["bootout", "print"]
    assert _file(stand.plist) == before and stand.item() == old == stand.launchd.holds() and stand.beside() == {}
    assert 29.0 <= stand.clock.now - start <= 31.0                   # waited for, and not for ever


@pytest.mark.parametrize("answer", [-1, 1, 3, 5, 36, 37, 112, 125])
@pytest.mark.parametrize("earlier", [True, False])
def test_install_takes_no_answer_but_113_for_gone(stand, capsys, answer, earlier):
    """Another answer does not say that a cell is running either, so the line does not claim it. An earlier item
    stays; without an earlier cell there was nothing to change."""
    old = stand.earlier() if earlier else None
    stand.launchd.answers["print"] = answer
    assert stand.install() == 20
    assert _said(capsys) == [f"nothing was installed: {NOT_SAID}; it was told to stop and may still end; {ITEM_STAYS};"
                             f" {LOG_OUT}" if earlier else f"nothing was changed: {NOT_SAID}; {LOG_OUT}"]
    assert stand.launchd.story() == ["bootout", "print"]
    assert stand.item() == old and stand.beside() == {}


def test_a_question_that_gets_no_answer_is_asked_again(stand):
    stand.earlier()
    stand.launchd.stops_in = 0.5
    stand.launchd.answers["print"] = [-1, 5, -1]
    assert stand.install() == 0


def test_a_tool_that_hangs_does_not_make_the_wait_longer(stand, capsys):
    start = stand.clock.now
    stand.launchd.takes["print"] = 3600
    assert stand.install() == 20
    assert _said(capsys) == [f"nothing was changed: {NOT_SAID}; {LOG_OUT}"]
    assert stand.clock.now - start <= 32.0


@pytest.mark.parametrize("answer", [1, 3, 5, 113, -1])
def test_a_failed_bootout_does_not_stop_the_install(stand, answer):
    stand.launchd.answers["bootout"] = answer                        # nothing was loaded, or it could not say
    assert stand.install() == 0
    assert stand.launchd.story() == ["bootout", "print", "bootstrap"]
    assert stand.item() is not None


@pytest.mark.parametrize("earlier", [True, False])
@pytest.mark.parametrize("answer", [5, 37, 125])
def test_failed_bootstrap_removes_the_plist(stand, capsys, answer, earlier):
    """An earlier cell is gone by then: the line says so by saying that none is loaded."""
    if earlier:
        stand.earlier()
    stand.launchd.refuses.add("bootstrap")
    stand.launchd.answers["bootstrap"] = answer
    assert stand.install() == 20
    assert stand.launchd.story() == ["bootout", "print", "bootstrap", "bootout", "print"]
    assert stand.item() is None and stand.beside() == {} and stand.launchd.holds() is None
    assert _said(capsys) == ["nothing was installed: launchd did not load the cell (launchctl bootstrap ended with"
                             f" {answer}); {GONE_NOW}; log out and in, then try again"]


@pytest.mark.parametrize("how", ["it does not come back", "it was killed", "the runner refuses", "the runner breaks"])
def test_a_bootstrap_that_does_not_finish_leaves_no_cell_behind(stand, capsys, how):
    """launchd has the cell although the tool never said so: it is taken back, and the line does not claim to know."""
    if how == "it does not come back":
        stand.launchd.takes["bootstrap"] = 60
    elif how == "it was killed":
        stand.launchd.answers["bootstrap"] = -9
    else:
        error = safety.Refused("bad_arguments") if how == "the runner refuses" else RuntimeError("boom")
        stand.launchd.after["bootstrap"] = _raises(error)
    states = stand.states()
    assert stand.install() == 20
    assert stand.launchd.story() == ["bootout", "print", "bootstrap", "bootout", "print"]
    assert stand.item() is None and stand.beside() == {} and stand.launchd.holds() is None
    assert states[3][:2] == ("bootout", None)                        # the item goes first
    assert _said(capsys) == [f"nothing was installed: launchctl did not finish loading the cell; {GONE_NOW}; log out"
                             " and in, then try again"]


@pytest.mark.parametrize("item_stays, cell_stays", [(True, False), (False, True), (True, True)])
def test_a_failed_install_says_what_is_left(stand, capsys, item_stays, cell_stays):
    stand.launchd.answers["bootstrap"] = -1
    if cell_stays:
        stand.launchd.after["bootstrap"] = lambda: stand.launchd.refuses.add("bootout")
    with pytest.MonkeyPatch.context() as mp:
        if item_stays:
            _cannot_remove(mp, stand.plist.name)
        assert stand.install() == 20
    assert (stand.item() is not None, stand.launchd.holds() is not None) == (item_stays, cell_stays)
    item = f"the startup item {stand.plist} could not be removed ({os.strerror(errno.EPERM)}): remove it by hand"
    left = {(True, False): f"{item}, or a cell may start at login",
            (False, True): f"the startup item is gone, but {MAY_RUN}",
            (True, True): f"{item}; {MAY_RUN}"}[item_stays, cell_stays]
    assert _said(capsys) == [f"nothing was installed: launchctl did not finish loading the cell; {left}; log out and"
                             " in, then try again"]


@pytest.mark.parametrize("earlier", [True, False])
@pytest.mark.parametrize("bootstrap", ["succeeds", "fails", "hangs", "is interrupted"])
@pytest.mark.parametrize("item_stays", [False, True])
def test_from_the_rename_on_a_look_that_fails_changes_no_way_out(stand, capsys, bootstrap, earlier, item_stays):
    """The rename has returned, so the item is this install's: it goes, the cell is stopped, and the line says what is
    left without claiming what nobody could see. (A folder that lost its search permission refuses every removal too;
    there is no temporary file any more, so none is said to stay.)"""
    if earlier:
        stand.earlier()
        stand.launchd.stops_in = 0.5
    with pytest.MonkeyPatch.context() as mp:
        def blind():
            _blind(mp, stand)
            if item_stays:                                            # no name in there can be removed
                mp.setattr(install.os, "unlink", _raises(OSError(errno.EACCES, os.strerror(errno.EACCES)), always=True))
            if bootstrap == "is interrupted":
                raise KeyboardInterrupt
        stand.launchd.after["bootstrap"] = blind
        if bootstrap == "hangs":
            stand.launchd.takes["bootstrap"] = 60
        elif bootstrap == "fails":
            stand.launchd.refuses.add("bootstrap")
        if bootstrap == "is interrupted":
            with pytest.raises(KeyboardInterrupt):
                stand.install()
        else:
            assert stand.install() == (0 if bootstrap == "succeeds" else 20)
    if bootstrap == "succeeds":
        assert _said(capsys) == [_installed(stand)] and stand.launchd.holds() == stand.item() is not None
        return
    assert stand.launchd.holds() is None and (stand.item() is not None) == item_stays and stand.beside() == {}
    left = (f"the startup item {stand.plist} could not be removed ({os.strerror(errno.EACCES)}): remove it by hand"
            if item_stays else f"whether the startup item {stand.plist} is gone could not be seen"
                               f" ({os.strerror(errno.EIO)}): look there yourself")
    why, then = {"fails": ("launchd did not load the cell (launchctl bootstrap ended with 5)", LOG_OUT),
                 "hangs": ("launchctl did not finish loading the cell", LOG_OUT),
                 "is interrupted": ("it was interrupted", AGAIN)}[bootstrap]
    assert _said(capsys) == [f"nothing was installed: {why}; {left}, or a cell may start at login; {then}"]


def test_an_item_that_something_else_replaced_does_not_hide_the_new_cell(stand, capsys):
    """The rename has returned: from then on the way out does not depend on what stands at the name."""
    old = stand.earlier()
    stand.launchd.answers["bootstrap"] = -1

    def replaced():
        stand.plist.unlink()
        stand.plist.write_bytes(old)
    stand.launchd.after["bootstrap"] = replaced
    assert stand.install() == 20
    assert stand.launchd.holds() is None and stand.item() is None
    assert _said(capsys) == [f"nothing was installed: launchctl did not finish loading the cell; {GONE_NOW}; {LOG_OUT}"]


@pytest.mark.parametrize("step", ["renamed", "rename"])
def test_a_ctrl_c_at_the_rename_with_a_look_that_fails_takes_the_full_way_out(stand, capsys, step):
    """Whether the item has the name can only be seen, and it cannot be seen: it counts as done, and nothing stays."""
    stand.earlier()
    with pytest.MonkeyPatch.context() as mp:
        _ctrl_c(stand, mp, step)
        _blind(mp, stand)
        with pytest.raises(KeyboardInterrupt):
            stand.install()
    assert stand.item() is None and stand.beside() == {} and stand.launchd.holds() is None
    assert stand.launchd.story() == ["bootout", "print", "bootout", "print"]
    assert _said(capsys) == [f"nothing was installed: it was interrupted; whether the startup item {stand.plist} is"
                             f" gone could not be seen ({os.strerror(errno.EIO)}): look there yourself, or a cell may"
                             f" start at login; {AGAIN}"]


def test_a_failed_rename_with_a_look_that_fails_never_says_that_none_starts(stand, capsys):
    """A folder that lost its search permission during the wait: the earlier item is where it was, and nobody can see
    it. The temporary file cannot be removed either, and that is said."""
    old = stand.earlier()
    with pytest.MonkeyPatch.context() as mp:
        denied = _raises(OSError(errno.EACCES, os.strerror(errno.EACCES)), always=True)
        mp.setattr(install.os, "rename", denied)
        mp.setattr(install.os, "unlink", denied)
        _blind(mp, stand, errno.EACCES)
        assert stand.install() == 20
    assert stand.item() == old and stand.launchd.story() == ["bootout", "print"]
    (temporary, _), = stand.beside().items()
    why = os.strerror(errno.EACCES)
    assert _said(capsys) == [f"nothing was installed: the startup item cannot take its name {stand.plist} ({why});"
                             f" {STOPPED}; whether its startup item is still in place could not be seen ({why});"
                             f" {_stays(stand, temporary, why)}; {FIX}"]
    assert stand.uninstall() == 0 and stand.beside() == {}


def test_a_temporary_file_that_somebody_else_removed_does_not_cost_the_earlier_item(stand, capsys):
    """The rename finds nothing to rename. The item at the name is not this install's, whatever became of its own."""
    old = stand.earlier()
    before = _file(stand.plist)

    def gone():
        for name in stand.beside():
            (stand.plist.parent / name).unlink()
    stand.launchd.after["bootout"] = gone
    assert stand.install() == 20
    assert stand.item() == old and _file(stand.plist) == before and stand.launchd.story() == ["bootout", "print"]
    assert _said(capsys) == [f"nothing was installed: the startup item cannot take its name {stand.plist}"
                             f" ({os.strerror(errno.ENOENT)}); {STOPPED}; {ITEM_STAYS}; {FIX}"]


@pytest.mark.parametrize("earlier", [True, False])
def test_a_rename_that_reports_an_error_after_its_work_is_a_rename(stand, capsys, earlier):
    if earlier:
        stand.earlier()
    real = os.rename

    def rename(*args, **kwargs):
        real(*args, **kwargs)
        raise OSError(errno.EIO, os.strerror(errno.EIO))

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(install.os, "rename", rename)
        assert stand.install() == 20
    assert stand.item() is None and stand.beside() == {} and stand.launchd.holds() is None
    assert _said(capsys) == [f"nothing was installed: the startup item cannot take its name {stand.plist}"
                             f" ({os.strerror(errno.EIO)}); {GONE_NOW}; {FIX}"]


@pytest.mark.parametrize("earlier", [True, False])
@pytest.mark.parametrize("error, why", [(OSError(errno.EIO, os.strerror(errno.EIO)), os.strerror(errno.EIO)),
                                        (RuntimeError("boom"), "an unexpected error, RuntimeError")])
def test_an_item_that_cannot_take_its_name_leaves_the_earlier_one(stand, capsys, error, why, earlier):
    """The name was not touched, so what stands there is not this install's to remove."""
    old = stand.earlier() if earlier else None
    before = earlier and _file(stand.plist)
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(install.os, "rename", _raises(error, always=True))
        assert stand.install() == 20
    assert stand.launchd.story() == ["bootout", "print"]             # stopped, and not started again
    assert stand.item() == old and stand.beside() == {} and (not earlier or _file(stand.plist) == before)
    reason = f"the startup item cannot take its name {stand.plist} ({why})"
    assert _said(capsys) == [f"nothing was installed: {reason}; {STOPPED}; {ITEM_STAYS}; {FIX}" if earlier else
                             f"nothing was changed: {reason}; {FIX}"]


@pytest.mark.parametrize("loaded", [True, False])
def test_a_folder_at_the_plists_name_is_said_and_left_alone(stand, capsys, loaded):
    """It is no startup item, so the line does not call it one."""
    (stand.plist / "mine").mkdir(parents=True)
    if loaded:
        stand.launchd.loaded = b"a cell that was loaded before the folder came"
    assert stand.install() == 20
    assert os.listdir(stand.plist) == ["mine"] and os.listdir(stand.plist.parent) == [stand.plist.name]
    reason = f"the startup item cannot take its name {stand.plist} ({os.strerror(errno.EISDIR)})"
    assert _said(capsys) == [f"nothing was installed: {reason}; {GONE_NOW}; {FIX}" if loaded else
                             f"nothing was changed: {reason}; {FIX}"]


@pytest.mark.parametrize("loads", [True, False])
def test_install_never_writes_through_a_link(stand, tmp_path, loads):
    target = tmp_path / "elsewhere.plist"
    target.write_bytes(b"not the cell's")
    stand.plist.parent.mkdir(parents=True)
    stand.plist.symlink_to(target)
    if not loads:
        stand.launchd.refuses.add("bootstrap")
    assert stand.install() == (0 if loads else 20)
    assert target.read_bytes() == b"not the cell's" and not stand.plist.is_symlink()
    if loads:
        assert stat.S_ISREG(os.lstat(stand.plist).st_mode)
        assert stand.item() == install.plist(stand.python, stand.gate_root)


def test_a_link_planted_at_the_temporary_name_is_not_followed(stand, tmp_path, monkeypatch, capsys):
    old, target = stand.earlier(), tmp_path / "target.txt"
    target.write_text("untouched")
    monkeypatch.setattr(install.secrets, "token_hex", lambda n: "0" * (2 * n))
    planted = stand.plist.parent / f".{LABEL}.{'0' * 16}.tmp"
    planted.symlink_to(target)
    assert stand.install() == 20
    assert target.read_text() == "untouched" and planted.is_symlink()                       # not ours: left alone
    assert stand.launchd.calls == [] and stand.item() == old
    assert _said(capsys) == [f"nothing was changed: the startup item cannot be written into {stand.plist.parent}"
                             f" ({os.strerror(errno.EEXIST)}); {FIX}"]


@pytest.mark.parametrize("what", ["a link", "a file"])
def test_install_refuses_a_launch_agents_folder_that_is_a_link(stand, tmp_path, capsys, what):
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (stand.home_dir / "Library").mkdir()
    if what == "a link":
        stand.plist.parent.symlink_to(elsewhere)
    else:
        stand.plist.parent.write_text("mine")
    assert stand.install() == 20
    assert os.listdir(elsewhere) == [] and stand.launchd.calls == []
    assert _said(capsys) == [f"nothing was installed: the startup folder {stand.plist.parent} cannot be used"
                             f" ({A_LINK_OR_A_FILE}); put that right and try again"]


def test_plist_is_written_in_one_step(stand):
    """Create, write, flush; then the earlier cell; then the name; then launchd. Nothing half-written has the name."""
    old = stand.earlier()
    events, made, during = [], [], []
    real_open, real_write, real_fsync, real_rename = os.open, os.write, os.fsync, os.rename

    def spy_open(path, flags, *args, **kwargs):
        fd = real_open(path, flags, *args, **kwargs)
        if flags & os.O_CREAT:
            events.append("create")
            made.append((fd, os.fspath(path), flags, args[0]))
            assert stat.S_IMODE(os.lstat(stand.cell).st_mode) == 0o700                       # the cell's folder first
        return fd

    def spy_write(fd, data):
        events.append("write")
        during.append(stand.item())                                  # what launchd would find at the name now
        return real_write(fd, data)

    def spy_fsync(fd):
        events.append("fsync")
        assert fd == made[0][0]
        return real_fsync(fd)

    def spy_rename(src, dst, **kwargs):
        events.append("rename")
        assert (src, dst) == (made[0][1], stand.plist.name)
        return real_rename(src, dst, **kwargs)

    stand.launchd.watch = events.append
    with pytest.MonkeyPatch.context() as mp:
        for name, spy in (("open", spy_open), ("write", spy_write), ("fsync", spy_fsync), ("rename", spy_rename)):
            mp.setattr(install.os, name, spy)
        assert stand.install() == 0
    assert during and all(item == old for item in during)
    assert [e for i, e in enumerate(events) if i == 0 or e != events[i - 1]] == \
        ["create", "write", "fsync", "bootout", "print", "rename", "bootstrap"]
    (_, name, flags, mode), = made
    assert re.fullmatch(re.escape(f".{LABEL}.") + r"[0-9a-f]{16}\.tmp", name)       # launchd reads *.plist only
    assert flags & os.O_EXCL and flags & os.O_NOFOLLOW and mode == 0o600
    assert os.listdir(stand.plist.parent) == [stand.plist.name]                     # the temporary name is gone
    assert stand.item() == install.plist(stand.python, stand.gate_root)


def test_the_item_is_written_whole_when_the_system_takes_it_in_pieces(stand):
    """A write may take fewer bytes than it is given, and says so only by its result."""
    pieces, real = [], os.write

    def short(fd, data):
        pieces.append(real(fd, data[:100]))
        return pieces[-1]

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(install.os, "write", short)
        assert stand.install() == 0
    assert len(pieces) > 5 and max(pieces) <= 100
    assert stand.item() == install.plist(stand.python, stand.gate_root) == stand.launchd.holds()


@pytest.mark.parametrize("call", ["write", "fsync"])
def test_a_temporary_file_that_stays_is_said(stand, capsys, call):
    """Then something was changed after all. An `uninstall` removes it."""
    old = stand.earlier()
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(install.os, call, _raises(OSError(errno.EIO, os.strerror(errno.EIO))))
        mp.setattr(install.os, "unlink", _raises(OSError(errno.EROFS, os.strerror(errno.EROFS)), always=True))
        assert stand.install() == 20
    (temporary, _), = stand.beside().items()
    assert stand.item() == old == stand.launchd.holds() and stand.launchd.calls == []
    stays = _stays(stand, temporary, os.strerror(errno.EROFS))
    assert _said(capsys) == [f"nothing was installed: the startup item cannot be written into {stand.plist.parent}"
                             f" ({os.strerror(errno.EIO)}); {stays}; {FIX}"]


@pytest.mark.parametrize("call", ["write", "fsync"])
def test_a_failed_write_leaves_no_temporary_file(stand, capsys, call):
    """Step 5: only the temporary file is taken back. The earlier cell runs on, and launchd is not even asked."""
    old = stand.earlier()
    before = _file(stand.plist)
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(install.os, call, _raises(OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))))
        assert stand.install() == 20
    assert stand.beside() == {} and stand.launchd.calls == []
    assert stand.item() == old == stand.launchd.holds() and _file(stand.plist) == before
    assert _said(capsys) == [f"nothing was changed: the startup item cannot be written into {stand.plist.parent}"
                             f" ({os.strerror(errno.ENOSPC)}); {FIX}"]


# --- Ctrl-C --------------------------------------------------------------------------------------------------------

def _ctrl_c(stand, mp, step):
    """One Ctrl-C at this step. `created`, `renamed` and `loaded` come when the work is done and only the answer is
    lost."""
    stop = _raises(KeyboardInterrupt())
    real_open, real_rename = os.open, os.rename
    if step == "created":
        def create(path, flags, *args, **kwargs):
            fd = real_open(path, flags, *args, **kwargs)
            if flags & os.O_CREAT:
                os.close(fd)
                stop()
            return fd
        mp.setattr(install.os, "open", create)
    elif step in ("write", "flush"):
        name = {"write": "write", "flush": "fsync"}[step]
        real = getattr(os, name)
        mp.setattr(install.os, name, lambda *a: stop() or real(*a))
    elif step == "unlink":                                          # just before the name is removed
        real_unlink = os.unlink
        mp.setattr(install.os, "unlink", lambda *a, **k: stop() or real_unlink(*a, **k))
    elif step == "sleep":
        real_sleep = stand.clock.sleep
        mp.setattr(stand.clock, "sleep", lambda seconds: stop() or real_sleep(seconds))
    elif step == "rename":
        mp.setattr(install.os, "rename", lambda *a, **k: stop() or real_rename(*a, **k))
    elif step == "renamed":
        mp.setattr(install.os, "rename", lambda *a, **k: real_rename(*a, **k) or stop())
    elif step == "loaded":
        stand.launchd.after["bootstrap"] = stop
    else:
        stand.launchd.before[step] = stop


def _interrupted_install(stand, step):
    with pytest.MonkeyPatch.context() as mp:
        _ctrl_c(stand, mp, step)
        with pytest.raises(KeyboardInterrupt):
            stand.install()


@pytest.mark.parametrize("earlier", [True, False])
@pytest.mark.parametrize("step", ["created", "write", "flush"])
def test_a_ctrl_c_while_the_item_is_written_changes_nothing(stand, capsys, step, earlier):
    """Step 5, only the temporary file is there: it goes. An earlier cell runs on and keeps its item; launchd is not
    even asked."""
    old = stand.earlier() if earlier else None
    before = earlier and _file(stand.plist)
    _interrupted_install(stand, step)
    assert stand.launchd.calls == [] and stand.beside() == {}
    assert stand.item() == old == stand.launchd.holds() and (not earlier or _file(stand.plist) == before)
    assert _said(capsys) == [f"nothing was changed: it was interrupted; {AGAIN}"]


@pytest.mark.parametrize("step, cell", [("bootout", NOT_SAID), ("print", TOLD), ("sleep", TOLD), ("rename", STOPPED)])
def test_a_ctrl_c_before_the_rename_leaves_the_earlier_item(stand, capsys, step, cell):
    """Step 6, launchd was asked to stop an earlier cell: that cell keeps its item and is not started again, and the
    line says what became of it, as far as launchd has said."""
    old = stand.earlier()
    before = _file(stand.plist)
    stand.launchd.stops_in = 1.0
    _interrupted_install(stand, step)
    assert stand.beside() == {} and stand.item() == old and _file(stand.plist) == before
    assert [args[0] for args in stand.launchd.calls if args[0] != "print"] == ["bootout"]
    assert _said(capsys) == [f"nothing was installed: it was interrupted; {cell}; {ITEM_STAYS}; {AGAIN}"]


@pytest.mark.parametrize("step, outcome", [("bootout", "nothing was installed"), ("print", "nothing was changed"),
                                           ("rename", "nothing was changed")])
def test_a_ctrl_c_before_the_rename_without_an_earlier_cell(stand, capsys, step, outcome):
    """As soon as launchd has said that no cell was loaded, it is known that nothing was changed."""
    _interrupted_install(stand, step)
    assert stand.beside() == {} and stand.item() is None and "bootstrap" not in stand.launchd.story()
    assert _said(capsys) == [f"{outcome}: it was interrupted; {AGAIN}"]


@pytest.mark.parametrize("told", [1, 5])
def test_a_ctrl_c_after_launchd_refused_the_stop_changed_nothing(stand, capsys, told):
    old = stand.earlier()
    stand.launchd.refuses.add("bootout")
    stand.launchd.answers["bootout"] = told
    _interrupted_install(stand, "sleep")
    assert stand.item() == old == stand.launchd.holds() and stand.beside() == {}
    assert _said(capsys) == [f"nothing was changed: it was interrupted; {AGAIN}"]


@pytest.mark.parametrize("told", [1, 5, -1])
def test_a_cell_that_went_although_the_stop_was_refused_is_not_called_unchanged(stand, capsys, told):
    """`bootout` failed to say so, but the cell is gone: that much launchd has said."""
    old = stand.earlier()
    stand.launchd.answers["bootout"] = told
    _interrupted_install(stand, "rename")
    assert stand.item() == old and stand.launchd.holds() is None
    assert _said(capsys) == ["nothing was installed: it was interrupted; the earlier cell is not loaded now;"
                             f" {ITEM_STAYS}; {AGAIN}"]


def test_an_earlier_cell_that_was_stopping_already_is_told_apart_from_none(stand, capsys):
    old = stand.earlier()
    stand.launchd.ends_at = stand.clock.now + 5.0                    # `bootout` answers 36: already in progress
    _interrupted_install(stand, "sleep")
    assert stand.item() == old and stand.beside() == {}
    assert _said(capsys) == [f"nothing was installed: it was interrupted; {TOLD}; {ITEM_STAYS}; {AGAIN}"]


def test_an_earlier_item_that_is_a_link_is_looked_at_and_not_followed(stand, tmp_path, capsys):
    """An owner may keep the item elsewhere and link to it. It is an item, and it stays."""
    target = tmp_path / "dotfiles.plist"
    target.write_bytes(stand.earlier())
    stand.plist.unlink()
    stand.plist.symlink_to(target)
    stand.launchd.stops_in = 1.0
    followed, real_stat = [], os.stat

    def spy(path, *args, **kwargs):
        followed.append(path)
        return real_stat(path, *args, **kwargs)

    with pytest.MonkeyPatch.context() as mp:
        _ctrl_c(stand, mp, "sleep")
        mp.setattr(install.os, "stat", spy)
        with pytest.raises(KeyboardInterrupt):
            stand.install()
    assert not any(str(path).endswith(stand.plist.name) for path in followed)
    assert stand.plist.is_symlink() and stand.beside() == {}
    assert _said(capsys) == [f"nothing was installed: it was interrupted; {TOLD}; {ITEM_STAYS}; {AGAIN}"]


def test_a_ctrl_c_while_a_cell_without_an_item_stops_says_that_it_has_none(stand, capsys):
    stand.earlier()
    stand.plist.unlink()
    stand.launchd.stops_in = 1.0
    _interrupted_install(stand, "sleep")
    assert stand.beside() == {} and stand.item() is None
    assert _said(capsys) == [f"nothing was installed: it was interrupted; {TOLD}, and it has no startup item; {AGAIN}"]


@pytest.mark.parametrize("earlier", [True, False])
@pytest.mark.parametrize("step", ["renamed", "bootstrap", "loaded"])
def test_a_ctrl_c_from_the_rename_on_leaves_nothing_behind(stand, capsys, step, earlier):
    """Step 7, the new item has the name: the item goes, then the cell. The earlier item was replaced, so none is left,
    and the line says so."""
    if earlier:
        stand.earlier()
        stand.launchd.stops_in = 1.0
    _interrupted_install(stand, step)
    assert stand.item() is None and stand.beside() == {} and stand.launchd.holds() is None
    assert _said(capsys) == [f"nothing was installed: it was interrupted; {GONE_NOW}; {AGAIN}"]


@pytest.mark.parametrize("failure", ["the cell does not stop", "the rename fails"])
@pytest.mark.parametrize("when", ["before", "after"])
def test_a_ctrl_c_on_the_way_out_before_the_rename_spares_the_earlier_item(stand, capsys, failure, when):
    """A failure takes its temporary file back, and a Ctrl-C comes just before or just after that: the way out starts
    again and must still know that the plist's name was not touched."""
    old = stand.earlier()
    before = _file(stand.plist)
    stop, real_unlink = _raises(KeyboardInterrupt()), os.unlink

    def unlink(*args, **kwargs):
        if when == "before":
            stop()
        real_unlink(*args, **kwargs)
        stop()

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(install.os, "unlink", unlink)
        if failure == "the rename fails":
            mp.setattr(install.os, "rename", _raises(OSError(errno.EIO, "io"), always=True))
        else:
            stand.launchd.stops_in = None
        with pytest.raises(KeyboardInterrupt):
            stand.install()
    assert stand.item() == old and _file(stand.plist) == before and stand.beside() == {}
    assert [args[0] for args in stand.launchd.calls if args[0] != "print"] == ["bootout"]
    cell = STOPPED if failure == "the rename fails" else TOLD
    assert _said(capsys) == [f"nothing was installed: it was interrupted; {cell}; {ITEM_STAYS}; {AGAIN}"]


@pytest.mark.parametrize("step", ["unlink", "bootout", "print", "sleep"])
def test_a_ctrl_c_during_the_clean_up_starts_it_again(stand, capsys, step):
    """launchd has the cell and the tool did not say so; the Ctrl-C comes while that cell is taken back."""
    stand.launchd.answers["bootstrap"] = -1
    with pytest.MonkeyPatch.context() as mp:
        def loaded():
            stand.launchd.stops_in = 1.0
            _ctrl_c(stand, mp, step)
        stand.launchd.after["bootstrap"] = loaded
        with pytest.raises(KeyboardInterrupt):
            stand.install()
    assert stand.item() is None and stand.beside() == {} and stand.launchd.holds() is None
    assert _said(capsys) == [f"nothing was installed: it was interrupted; {GONE_NOW}; {AGAIN}"]


@pytest.mark.parametrize("verb", ["bootout", "print"])
def test_a_second_ctrl_c_cannot_keep_the_startup_item(stand, capsys, verb):
    stand.launchd.stops_in = 5.0
    always = _raises(KeyboardInterrupt(), always=True)
    stand.launchd.after["bootstrap"] = lambda: stand.launchd.before.update({verb: always}) or always()
    with pytest.raises(KeyboardInterrupt):
        stand.install()
    assert stand.item() is None and stand.beside() == {}
    assert _said(capsys) == [f"nothing was installed: it was interrupted; the startup item is gone, but {MAY_RUN};"
                             f" {UNINSTALL}"]


def test_a_second_ctrl_c_at_the_removal_itself_is_said(stand, capsys):
    always = _raises(KeyboardInterrupt(), always=True)
    stand.launchd.after["bootstrap"] = always
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(install.os, "unlink", always)
        with pytest.raises(KeyboardInterrupt):
            stand.install()
    assert stand.item() is not None
    assert _said(capsys) == [f"nothing was installed: it was interrupted; the startup item {stand.plist} could not be"
                             f" removed (it was not tried): remove it by hand; {MAY_RUN}; {UNINSTALL}"]


@pytest.mark.parametrize("step", ["renamed", "rename"])
def test_a_second_ctrl_c_before_the_way_out_has_looked_at_the_rename(stand, capsys, step):
    """The first came as the rename was called, or as it returned: only the disk can say whether it was done. The line
    looks itself, so it never says that the earlier item is in place when the new one is."""
    old = stand.earlier()
    stop, real = _raises(KeyboardInterrupt()), os.lstat
    with pytest.MonkeyPatch.context() as mp:
        _ctrl_c(stand, mp, step)
        mp.setattr(install.os, "lstat",
                   lambda path, *, dir_fd=None: (dir_fd is not None and stop()) or real(path, dir_fd=dir_fd))
        with pytest.raises(KeyboardInterrupt):
            stand.install()
    if step == "renamed":
        assert stand.item() == install.plist(stand.python, stand.gate_root) and stand.beside() == {}
        left = [f"the startup item {stand.plist} could not be removed (it was not tried): remove it by hand", MAY_RUN,
                UNINSTALL]
    else:
        (temporary, _), = stand.beside().items()
        assert stand.item() == old
        left = [STOPPED, ITEM_STAYS, _stays(stand, temporary, "it was not tried"), AGAIN]
    assert _said(capsys) == ["; ".join(["nothing was installed: it was interrupted", *left])]
    assert stand.uninstall() == 0 and stand.item() is None and stand.beside() == {}


@pytest.mark.parametrize("earlier", [True, False])
@pytest.mark.parametrize("step", ["write", "print", "rename"])
def test_a_second_ctrl_c_that_keeps_the_temporary_file_is_said(stand, capsys, step, earlier):
    """Then something was changed after all. An `uninstall` removes it."""
    old = stand.earlier() if earlier else None
    with pytest.MonkeyPatch.context() as mp:
        _ctrl_c(stand, mp, step)
        mp.setattr(install.os, "unlink", _raises(KeyboardInterrupt(), always=True))
        with pytest.raises(KeyboardInterrupt):
            stand.install()
    (temporary, _), = stand.beside().items()
    assert stand.item() == old
    cell = {"write": [], "print": [TOLD, ITEM_STAYS], "rename": [STOPPED, ITEM_STAYS]}[step] if earlier else []
    assert _said(capsys) == ["; ".join(["nothing was installed: it was interrupted", *cell,
                                        _stays(stand, temporary, "it was not tried"), AGAIN])]
    assert stand.uninstall() == 0 and stand.beside() == {}


@pytest.mark.parametrize("made", [True, False])
def test_a_second_ctrl_c_names_no_temporary_file_that_is_not_there(stand, capsys, made):
    """The second one comes when the file has just gone, or the first one came before it was made."""
    old, real_open, real_unlink = stand.earlier(), os.open, os.unlink
    stop = _raises(KeyboardInterrupt(), always=True)
    with pytest.MonkeyPatch.context() as mp:
        if made:
            _ctrl_c(stand, mp, "write")
        else:
            mp.setattr(install.os, "open", lambda path, flags, *args, **kwargs:
                       stop() if flags & os.O_CREAT else real_open(path, flags, *args, **kwargs))
        mp.setattr(install.os, "unlink", lambda *a, **k: (made and real_unlink(*a, **k)) or stop())
        with pytest.raises(KeyboardInterrupt):
            stand.install()
    assert stand.beside() == {} and stand.item() == old == stand.launchd.holds()
    assert _said(capsys) == [f"nothing was changed: it was interrupted; {AGAIN}"]


def test_an_error_nobody_foresaw_takes_the_same_way_out_and_is_not_called_a_ctrl_c(stand, capsys):
    old = stand.earlier()
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(install.os, "write", _raises(RuntimeError("boom")))
        with pytest.raises(RuntimeError):
            stand.install()
    assert stand.item() == old == stand.launchd.holds() and stand.beside() == {} and stand.launchd.calls == []
    assert _said(capsys) == [f"nothing was changed: an unexpected error stopped it; {AGAIN}"]
    stand.launchd.stops_in = 5.0
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(stand.clock, "sleep", _raises(RuntimeError("boom")))
        with pytest.raises(RuntimeError):
            stand.uninstall()
    assert stand.item() is None
    assert _said(capsys) == ["not finished: an unexpected error stopped it; the startup item is gone, but"
                             f" {MAY_RUN}; {UNINSTALL} again"]


# --- what install says about the package -------------------------------------------------------------------------

def test_the_startup_organ_understands_the_installed_plist(stand):
    assert stand.install() == 0
    guard = safety.Guard(stand.home_dir)
    item = startup.read_item(stand.plist, "user", guard)
    assert item.readable and item.label == install.LABEL
    assert item.program == str(guard.resolve(stand.python)) and item.inline is True and item.script is None


def test_install_says_when_the_package_cannot_be_read(stand, capsys):
    os.link(stand.package / "__init__.py", stand.package / "twin.py")      # a file with a second name
    assert stand.install() == 0
    first, second = _said(capsys)
    assert first == _installed(stand)
    assert second == ("the cell cannot watch its own code: the installer hard-linked the package's files (or made links"
                      " of them) instead of copying them; a reinstall with copies helps (with uv: --link-mode copy)")


@pytest.mark.parametrize("value, why", [("unreadable:guarded", "it is in a folder the system guards"),
                                        ("unreadable:too_large", "it is larger than the cell reads"),
                                        ("unreadable:io", "the disk or its permissions did not allow it"),
                                        ("unreadable:missing", "a file or a folder of it is missing"),
                                        ("unreadable:not_regular:" + "ab" * 32, "it holds something that is neither a"
                                                                               " file nor a folder"),
                                        ("unreadable:bad_path:" + "ab" * 32, "a path in it cannot be examined"),
                                        ("unreadable:a_later_word", "a path in it cannot be examined"),
                                        ("unreadable:", "a path in it cannot be examined")])
def test_the_package_line_says_why_in_plain_words(stand, monkeypatch, capsys, value, why):
    asked = []
    monkeypatch.setattr(install.selfwatch, "package_value", lambda guard, root: asked.append((guard, root)) or value)
    assert stand.install() == 0
    assert _said(capsys) == [_installed(stand), "the cell cannot watch its own code: its package cannot be read in full"
                                                f" ({why})"]
    (guard, root), = asked                                           # the value is computed once
    assert guard.home_dir == stand.home_dir and root == stand.package


@pytest.mark.parametrize("broken", [_raises(RuntimeError("boom")), lambda guard, root: None])
def test_install_says_plainly_when_the_package_check_fails(stand, monkeypatch, capsys, broken):
    monkeypatch.setattr(install.selfwatch, "package_value", broken)
    assert stand.install() == 0
    assert _said(capsys) == [_installed(stand), "whether the cell can watch its own code could not be checked"]


# --- removing ----------------------------------------------------------------------------------------------------

STILL_THERE = (f"not finished: the startup item is gone, but {MAY_RUN}; log out and in, or run `gate sense uninstall`"
               " again")


def _removed(place=None):
    return "removed: no cell is loaded and none starts at login; its record is kept" + (f" in {place}" if place else "")


def _put(stand, data):
    """These bytes at the plist's name; nothing is loaded."""
    stand.plist.parent.mkdir(parents=True, exist_ok=True)
    stand.plist.write_bytes(data)


@pytest.mark.parametrize("stops_in", [0.0, 0.95, 29.0])
def test_uninstall_unloads_and_removes(stand, capsys, stops_in):
    stand.install()
    stand.launchd.calls.clear()
    stand.launchd.stops_in = stops_in
    states = stand.states()
    capsys.readouterr()
    assert stand.uninstall() == 0
    assert stand.launchd.calls[0] == ["bootout", SERVICE] and stand.launchd.story() == ["bootout", "print"]
    assert all(args == ["print", SERVICE] for args in stand.launchd.calls[1:])
    assert [item for _, item, _ in states] == [None] * len(states)   # the item goes first
    assert stand.item() is None and stand.launchd.loaded is None     # gone when it says so, not some time later
    assert _said(capsys) == [_removed(stand.gate_root / "sense")]


def test_an_install_right_after_an_uninstall_works(stand):
    stand.launchd.stops_in = 0.95
    assert [stand.install(), stand.uninstall(), stand.install()] == [0, 0, 0]
    assert stand.launchd.holds() == stand.item() is not None


@pytest.mark.parametrize("answer", [3, 113])
def test_uninstall_when_nothing_is_installed_is_ok(stand, capsys, answer):
    stand.launchd.answers["bootout"] = answer                        # launchd knows no such cell
    assert stand.uninstall() == 0
    assert stand.launchd.calls == [["bootout", SERVICE], ["print", SERVICE]]
    assert not (stand.home_dir / "Library").exists()
    assert _said(capsys) == ["nothing was installed"]


@pytest.mark.parametrize("answer", [1, 5, 36, -1])
def test_uninstall_does_not_claim_what_bootout_left_open(stand, capsys, answer):
    """No item, and `bootout` does not say whether there was a cell: only the end is known."""
    stand.launchd.answers["bootout"] = answer
    assert stand.uninstall() == 0
    assert _said(capsys) == ["nothing is left: no cell is loaded and none starts at login"]


def test_uninstall_does_not_say_nothing_was_installed_of_a_cell_it_has_seen(stand, capsys):
    """`bootout` knew no such cell, `print` showed one, and it went: only the end is known."""
    stand.earlier()
    stand.plist.unlink()
    stand.launchd.stops_in, stand.launchd.answers["bootout"] = 0.5, 3
    assert stand.uninstall() == 0
    assert stand.launchd.holds() is None
    assert _said(capsys) == ["nothing is left: no cell is loaded and none starts at login"]


@pytest.mark.parametrize("what", ["LaunchAgents is a file", "Library is a file", "LaunchAgents is a dangling link"])
def test_uninstall_where_there_can_be_no_plist_is_ok(stand, tmp_path, capsys, what):
    if what == "Library is a file":
        (stand.home_dir / "Library").write_text("mine")
    else:
        (stand.home_dir / "Library").mkdir()
        if what == "LaunchAgents is a file":
            stand.plist.parent.write_text("mine")
        else:
            stand.plist.parent.symlink_to(tmp_path / "nowhere")
    assert stand.uninstall() == 0
    assert _said(capsys) == ["nothing was installed"]


@pytest.mark.parametrize("answer", [1, 5, 36, -1])
def test_uninstall_removes_the_plist_even_when_bootout_fails(stand, capsys, answer):
    """What counts is what `print` says afterwards, not what `bootout` said."""
    stand.install()
    capsys.readouterr()
    stand.launchd.answers["bootout"] = answer                        # it failed to say so, but the cell stops
    assert stand.uninstall() == 0
    assert stand.item() is None and stand.launchd.holds() is None
    assert _said(capsys) == [_removed(stand.gate_root / "sense")]


@pytest.mark.parametrize("why", ["the cell ignores it", "launchd refuses the stop", "bootout does not come back"])
def test_uninstall_never_says_removed_while_the_cell_is_loaded(stand, capsys, why):
    stand.install()
    capsys.readouterr()
    start = stand.clock.now
    if why == "the cell ignores it":
        stand.launchd.stops_in = None
    else:
        stand.launchd.refuses.add("bootout")
        if why == "bootout does not come back":
            stand.launchd.answers["bootout"] = -1
    assert stand.uninstall() == 20
    assert stand.item() is None and stand.launchd.holds() is not None
    assert _said(capsys) == [STILL_THERE]
    assert 29.0 <= stand.clock.now - start <= 31.0


@pytest.mark.parametrize("cell_stays", [False, True])
@pytest.mark.parametrize("interrupted", [False, True])
def test_uninstall_says_so_when_the_item_is_back_after_the_wait(stand, capsys, cell_stays, interrupted):
    """A sync tool, or an install in another window, may put it there again while the cell stops."""
    old = stand.earlier()
    stand.launchd.stops_in = None if cell_stays else 1.0
    stand.launchd.after["bootout"] = lambda: _put(stand, old)
    with pytest.MonkeyPatch.context() as mp:
        if interrupted:
            _ctrl_c(stand, mp, "sleep")
            with pytest.raises(KeyboardInterrupt):
                stand.uninstall()
        else:
            assert stand.uninstall() == 20
    assert stand.item() == old
    back = f"the startup item {stand.plist} is back, put there by something else: run `gate sense uninstall`"
    left = (f"{back}; {MAY_RUN}; {UNINSTALL} again" if cell_stays or interrupted else
            f"{back}, or a cell may start at login")
    assert _said(capsys) == [f"not finished: it was interrupted; {left}" if interrupted else f"not finished: {left}"]


def test_uninstall_does_not_say_finished_when_the_last_look_cannot_be_made(stand, capsys):
    stand.earlier()
    with pytest.MonkeyPatch.context() as mp:
        stand.launchd.after["bootout"] = lambda: _blind(mp, stand)
        assert stand.uninstall() == 20
    assert stand.item() is None and stand.launchd.holds() is None
    assert _said(capsys) == [f"not finished: whether the startup item {stand.plist} is gone could not be seen"
                             f" ({os.strerror(errno.EIO)}): look there yourself, or a cell may start at login"]


def test_an_item_that_goes_after_all_is_gone(stand, capsys):
    """The removal reported an error, but nothing stands at the name when the line is said."""
    stand.earlier()
    real = os.unlink

    def unlink(path, *, dir_fd=None):
        real(path, dir_fd=dir_fd)
        raise OSError(errno.EIO, os.strerror(errno.EIO))

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(install.os, "unlink", unlink)
        assert stand.uninstall() == 0
    assert _said(capsys) == [_removed(stand.home_dir / "an-older-gate-home" / "sense")]


@pytest.mark.parametrize("answer", [-1, 0, 1, 3, 5, 36, 37, 112, 125])
@pytest.mark.parametrize("installed", [True, False])
def test_uninstall_takes_no_answer_but_113_for_gone(stand, capsys, answer, installed):
    if installed:
        stand.install()
        capsys.readouterr()
    stand.launchd.answers["print"] = answer
    assert stand.uninstall() == 20
    assert stand.item() is None and _said(capsys) == [STILL_THERE]


@pytest.mark.parametrize("error", [safety.Refused("bad_arguments"), RuntimeError("boom")])
def test_a_refused_launchctl_call_counts_as_no_answer(stand, capsys, error):
    stand.earlier()
    stand.launchd.before = {verb: _raises(error, always=True) for verb in ("bootout", "print", "bootstrap")}
    old = stand.item()
    assert stand.install() == 20
    assert stand.item() == old and stand.beside() == {}
    assert _said(capsys) == [f"nothing was installed: {NOT_SAID}; {ITEM_STAYS}; {LOG_OUT}"]
    stand.launchd.calls.clear()
    assert stand.uninstall() == 20
    assert stand.launchd.story() == ["bootout", "print"] and stand.item() is None
    assert _said(capsys) == [STILL_THERE]
    assert stand.install() == 20
    assert _said(capsys) == [f"nothing was installed: {NOT_SAID}; {LOG_OUT}"]
    assert stand.item() is None and stand.beside() == {}


def test_uninstall_boots_out_even_when_the_plist_is_gone(stand, capsys):
    stand.install()
    stand.plist.unlink()
    stand.launchd.calls.clear()
    capsys.readouterr()
    assert stand.uninstall() == 0
    assert stand.launchd.calls == [["bootout", SERVICE], ["print", SERVICE]] and stand.launchd.holds() is None
    assert _said(capsys) == [_removed()]                              # nothing says where its record is


@pytest.mark.parametrize("where", ["elsewhere", "beside it"])
def test_uninstall_removes_a_link_not_its_target(stand, tmp_path, capsys, where):
    stand.plist.parent.mkdir(parents=True)
    target = (tmp_path if where == "elsewhere" else stand.plist.parent) / "elsewhere.plist"
    target.write_bytes(install.plist(stand.python, tmp_path / "not-asked"))
    stand.plist.symlink_to(target)
    assert stand.uninstall() == 0
    assert not os.path.lexists(stand.plist) and target.exists()
    assert _said(capsys) == [_removed()]                              # and never reads it


def test_uninstall_works_through_a_launch_agents_folder_that_is_a_link(stand, tmp_path, capsys):
    """A folder kept in a dotfiles repository: install refuses it, uninstall still cleans it."""
    dotfiles = tmp_path / "dotfiles"
    dotfiles.mkdir()
    (stand.home_dir / "Library").mkdir()
    stand.plist.parent.symlink_to(dotfiles)
    _put(stand, install.plist(stand.python, stand.gate_root))
    (dotfiles / "other.plist").write_text("someone else's")
    assert stand.uninstall() == 0
    assert os.listdir(dotfiles) == ["other.plist"]
    assert _said(capsys) == [_removed(stand.gate_root / "sense")]


@pytest.mark.parametrize("cell_stays", [False, True])
@pytest.mark.parametrize("error", [errno.EPERM, errno.EACCES, errno.EROFS])
def test_uninstall_says_so_when_the_plist_cannot_be_removed(stand, capsys, error, cell_stays):
    """EACCES is also the answer for a folder that cannot be examined: the item is not known to be gone."""
    stand.earlier()
    if cell_stays:
        stand.launchd.refuses.add("bootout")
    with pytest.MonkeyPatch.context() as mp:
        _cannot_remove(mp, stand.plist.name, error)
        assert stand.uninstall() == 20
    assert stand.launchd.story() == ["bootout", "print"] and (stand.launchd.holds() is not None) == cell_stays
    item = f"the startup item {stand.plist} could not be removed ({os.strerror(error)}): remove it by hand"
    assert _said(capsys) == [f"not finished: {item}; {MAY_RUN}; log out and in, or run `gate sense uninstall` again"
                             if cell_stays else f"not finished: {item}, or a cell may start at login"]


def test_uninstall_leaves_a_folder_at_the_plists_name_and_says_so(stand, capsys):
    (stand.plist / "mine").mkdir(parents=True)
    assert stand.uninstall() == 20
    assert os.listdir(stand.plist) == ["mine"]
    said = _said(capsys)
    assert len(said) == 1 and said[0].startswith(f"not finished: the startup item {stand.plist} could not be removed (")


def test_uninstall_names_the_record_of_the_installed_cell(stand, tmp_path, monkeypatch, capsys):
    """Installed with one GATE_HOME and removed with another, or with none."""
    assert stand.install() == 0
    capsys.readouterr()
    monkeypatch.setenv("GATE_HOME", str(tmp_path / "another-gate-home"))
    assert stand.uninstall() == 0
    assert _said(capsys) == [_removed(stand.gate_root / "sense")]


def _with_gate_home(value):
    return plistlib.dumps({"Label": LABEL, "EnvironmentVariables": {"GATE_HOME": value}})


@pytest.mark.parametrize("data", [b"not a plist", b"", b"<plist version='1.0'><dict><key>Env", plistlib.dumps([1]),
                                  plistlib.dumps({"Label": LABEL}), plistlib.dumps({"EnvironmentVariables": [1]}),
                                  plistlib.dumps({"EnvironmentVariables": {"HOME": "/x"}}), _with_gate_home(5),
                                  _with_gate_home("gate-home"), _with_gate_home(""), _with_gate_home("/x" * 600),
                                  _with_gate_home("/x") + b" " * safety.MAX_READ,
                                  plistlib.dumps({"EnvironmentVariables": {"GATE_HOME": "/x"}},
                                                 fmt=plistlib.FMT_BINARY)])
def test_uninstall_names_no_place_when_the_plist_does_not_say_it(stand, capsys, data):
    _put(stand, data)
    assert stand.uninstall() == 0
    assert stand.item() is None and _said(capsys) == [_removed()]


def test_uninstall_never_opens_a_pipe_at_the_plists_name(stand, capsys):
    stand.plist.parent.mkdir(parents=True)
    os.mkfifo(stand.plist)                                            # opened for reading, it would wait for ever
    assert stand.uninstall() == 0
    assert not os.path.lexists(stand.plist) and _said(capsys) == [_removed()]


def test_uninstall_lists_and_reads_nothing_in_a_guarded_folder(stand, capsys):
    """`~/Library` was led into Documents after the install. The item goes by its name, as the owner asked; nothing
    there is opened, listed or looked at. So a leftover beside it stays, and that the item did not come back is not
    known."""
    documents = stand.home_dir / "Documents"
    agents = documents / "lib" / "LaunchAgents"
    agents.mkdir(parents=True)
    (stand.home_dir / "Library").symlink_to(documents / "lib")
    _put(stand, install.plist(stand.python, stand.gate_root))
    (agents / OURS[0]).write_bytes(b"x")
    (agents / "private.txt").write_text("private")
    ids, seen = sense_touch.guarded_ids([documents]), []
    with pytest.MonkeyPatch.context() as mp:
        at_call = sense_touch.record(mp, seen, ids)
        assert stand.uninstall() == 20
    assert seen and at_call == [] and sense_touch.touches(seen, ids) == []
    assert sorted(os.listdir(agents)) == sorted([OURS[0], "private.txt"]) and stand.launchd.holds() is None
    assert _said(capsys) == [f"not finished: whether the startup item {stand.plist} is gone could not be seen (it is in"
                             " a folder the system guards): look there yourself, or a cell may start at login"]


OURS = [f".{LABEL}.0123456789abcdef.tmp", f".{LABEL}.{'f' * 16}.tmp"]
NOT_OURS = [f".{LABEL}.{'a' * 15}.tmp", f".{LABEL}.{'a' * 17}.tmp", f".{LABEL}.{'g' * 16}.tmp",
            f".{LABEL}.ABCDEF0123456789.tmp", f"{LABEL}.{'b' * 16}.tmp", f".{LABEL}.{'c' * 16}.tmp.plist",
            f".{LABEL}.{'d' * 16}.tmp\n", f".{LABEL}2.{'e' * 16}.tmp", f".local-tesseract-gate.sense.{'e' * 16}.tmp",
            f"x.{LABEL}.{'e' * 16}.tmp", f".{LABEL}..tmp", "com.example.other.plist"]


@pytest.mark.parametrize("platform", ["darwin", "linux"])
def test_uninstall_removes_exactly_the_temporary_files_install_makes(stand, tmp_path, monkeypatch, platform):
    stand.earlier()
    monkeypatch.setattr(install.sys, "platform", platform)
    target = tmp_path / "target.txt"
    target.write_text("untouched")
    for name in [OURS[0], *NOT_OURS]:
        (stand.plist.parent / name).write_bytes(b"x")
    (stand.plist.parent / OURS[1]).symlink_to(target)                 # a link at such a name goes, its target stays
    assert stand.uninstall() == 0
    assert sorted(os.listdir(stand.plist.parent)) == sorted(NOT_OURS)
    assert target.read_text() == "untouched"


def test_a_temporary_file_of_a_killed_install_is_one_uninstall_removes(stand):
    """The two sides agree on the name: what `install` makes is what `uninstall` looks for."""
    class Killed(BaseException):
        pass

    def killed(*args, **kwargs):
        raise Killed

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(install.os, "fsync", killed)
        mp.setattr(install.os, "unlink", killed)                       # a killed process cleans nothing up
        with pytest.raises(Killed):
            stand.install()
    assert len(stand.beside()) == 1
    assert stand.uninstall() == 0
    assert stand.beside() == {}


@pytest.mark.parametrize("error", [safety.Refused("too_large"), PermissionError(errno.EACCES, "no"),
                                   RuntimeError("boom")])
def test_a_folder_that_cannot_be_listed_does_not_keep_the_cell_loaded(stand, monkeypatch, capsys, error):
    stand.earlier()
    monkeypatch.setattr(safety.Guard, "listdir", _raises(error, always=True))
    assert stand.uninstall() == 0
    assert stand.item() is None and stand.launchd.holds() is None
    assert _said(capsys)[0].startswith("removed: ")


@pytest.mark.parametrize("step", ["read", "unlink", "bootout", "print", "sleep"])
def test_a_ctrl_c_cannot_keep_the_startup_item(stand, capsys, step):
    stand.install()
    capsys.readouterr()
    stand.launchd.stops_in = 5.0
    with pytest.MonkeyPatch.context() as mp:
        if step == "read":
            mp.setattr(safety.Guard, "read", _raises(KeyboardInterrupt()))
        else:
            _ctrl_c(stand, mp, step)
        with pytest.raises(KeyboardInterrupt):
            stand.uninstall()
    assert stand.item() is None
    assert _said(capsys) == [f"not finished: it was interrupted; the startup item is gone, but {MAY_RUN}; {UNINSTALL}"
                             " again"]


def test_a_ctrl_c_after_the_last_step_of_uninstall_says_that_it_is_done(stand, capsys):
    stand.install()
    capsys.readouterr()
    real = install._Cell.stop

    def stop(cell):
        real(cell)
        raise KeyboardInterrupt

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(install._Cell, "stop", stop)
        with pytest.raises(KeyboardInterrupt):
            stand.uninstall()
    assert stand.item() is None and stand.launchd.holds() is None
    assert _said(capsys) == [f"removed: it was interrupted, but {GONE_NOW}"]


# --- the cell never installs itself, and every path is shown safely ----------------------------------------------

def test_nothing_in_the_cell_installs_itself():
    """Nothing in sense/ reaches the installer: only the owner, through `gate sense install`, does."""
    folder = install.Path(install.__file__).parent
    pattern = re.compile(r"import\s+install\b|from\s+\.+install\b|sense\.install\b|install\.(install|plist)\b"
                         r"|bootstrap")
    for path in folder.rglob("*.py"):
        if path.name == "install.py" or path.name == "safety.py":       # safety only lists the allowed shapes
            continue
        assert not pattern.search(path.read_text()), path


def _odd_home(stand):
    stand.home_dir = stand.home_dir / "user\x1b[2J"                  # an escape: a terminal obeys it
    stand.home_dir.mkdir()


def _odd_gate_home(stand):
    stand.home = Home(stand.gate_root / "gate\u202ehome")            # a bidi override: a plist holds it


def _said_with_an_odd_path(stand, case):
    """Runs into one message that shows a path; returns the text the path must be shown with."""
    shown = "\\x1b[2J"
    if case in ("installed", "record kept", "cell folder"):
        _odd_gate_home(stand)
        shown = "\\u202e"
    else:
        _odd_home(stand)
    if case == "installed":
        assert stand.install() == 0
    elif case == "record kept":
        _put(stand, install.plist(stand.python, stand.home.root))
        assert stand.uninstall() == 0
    elif case == "cell folder":
        stand.home.root.write_text("a file")
        assert stand.install() == 20
    elif case == "guarded package":
        assert stand.install(package=stand.home_dir / "Desktop" / "tesseract_gate") == 20
    elif case == "guarded startup folder":
        (stand.home_dir / "Library").symlink_to(stand.home_dir / "Documents")
        assert stand.install() == 20
    elif case == "home folder":
        stand.home_dir.rmdir()
        stand.home_dir.symlink_to(stand.home_dir)                     # it leads to itself
        assert stand.install() == 20
    elif case in ("another HOME", "the account's home"):
        stand.account, plain = stand.home_dir, stand.home_dir.parent
        if case == "another HOME":
            stand.account, stand.home_dir = plain, stand.account
        else:
            stand.home_dir = plain
        assert stand.install() == 20
    elif case == "the temporary file":
        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(install.os, "write", _raises(OSError(errno.EIO, "io")))
            mp.setattr(install.os, "unlink", _raises(OSError(errno.EIO, "io"), always=True))
            mp.setattr(install, "_why", lambda error: "io")
            assert stand.install() == 20
    elif case == "a path a plist cannot hold":
        stand.home = Home(stand.home_dir / "gate")
        assert stand.install() == 20
    elif case == "startup folder":
        (stand.home_dir / "Library").mkdir()
        stand.plist.parent.write_text("a file")
        assert stand.install() == 20
    elif case == "write":
        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(install.os, "write", _raises(OSError(errno.EIO, "io")))
            assert stand.install() == 20
    elif case == "rename and the item that stays":
        stand.plist.mkdir(parents=True)
        assert stand.install() == 20
    else:
        stand.plist.mkdir(parents=True)
        assert stand.uninstall() == 20
    return shown


@pytest.mark.parametrize("case", ["installed", "record kept", "cell folder", "guarded package",
                                  "guarded startup folder", "home folder", "a path a plist cannot hold",
                                  "another HOME", "the account's home", "the temporary file",
                                  "startup folder", "write", "rename and the item that stays",
                                  "uninstall and the item that stays"])
def test_every_path_said_by_install_and_uninstall_is_made_visible(stand, capsys, case):
    shown = _said_with_an_odd_path(stand, case)
    said = _said(capsys)
    assert len(said) == 1 and shown in said[0]
    assert "\x1b" not in said[0] and "\u202e" not in said[0]


def test_a_path_shown_in_a_message_is_made_visible(stand, capsys):
    package = stand.home_dir / "Desktop" / "a\x1b[31mb" / "tesseract_gate"
    package.mkdir(parents=True)
    assert stand.install(package=package) == 20
    said = _said(capsys)
    assert len(said) == 1 and "\x1b" not in said[0] and "a\\x1b[31mb" in said[0]
