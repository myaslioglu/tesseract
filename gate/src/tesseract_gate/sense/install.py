"""The cell's one LaunchAgent: `gate sense install` writes and loads it, `gate sense uninstall` unloads and removes it.

Only the owner, at a terminal, installs the cell; nothing in the cell calls this module, and `gate sense run` never
writes a startup item. `uninstall` always works and leaves nothing loaded and no startup item behind.

The file is written in one step: the bytes go to a new file beside it (exclusive, non-following create, mode 0600),
which is then renamed over the plist's name, so launchd never loads half a file and a link planted at the name is
replaced, never followed. `uninstall` removes the name itself, never what a link there points to. `launchctl` is
reached only through `safety.run_tool`, in the shapes it allows for the cell's own label and plist.
"""

from __future__ import annotations

import errno
import os
import plistlib
import secrets
import sys
from pathlib import Path

from tesseract_gate.home import Home
from tesseract_gate import prompts
from tesseract_gate.prompts import say, visible

from . import safety
from .organs.selfwatch import SelfOrgan

LABEL = safety.AGENT_LABEL
OK, OFF_MACOS, REFUSED, OWNER_NEEDED = 0, 2, 20, 22
GUARDED = ("{} is in a folder the system guards, or cannot be examined; install the gate outside it (for example with"
           " uv tool install) and try again")


def plist_path(home_dir: Path) -> Path:
    return home_dir / "Library" / "LaunchAgents" / f"{LABEL}.plist"


def guarded_problem(home_dir: Path, python: Path, package: Path, gate_home: Path) -> str | None:
    """The sentence naming the first of the three that lies in a guarded folder (or cannot be examined), else None."""
    try:
        guard = safety.Guard(home_dir)
    except ValueError:
        return GUARDED.format(visible(home_dir))
    for path in (python, package, gate_home):
        if guard.is_guarded(path):
            return GUARDED.format(visible(path))
    return None


def plist(python: Path, gate_home: Path) -> bytes:
    """The agent's file as XML. Every path in it must be absolute; nothing else goes in it (no locale, no launcher)."""
    if not python.is_absolute() or not gate_home.is_absolute():
        raise ValueError("every path in the startup item must be absolute")
    return plistlib.dumps({
        "Label": LABEL,
        "ProgramArguments": [str(python), "-I", "-m", "tesseract_gate.cli", "sense", "run", "--agent"],
        "EnvironmentVariables": {"GATE_HOME": str(gate_home)},
        "RunAtLoad": True,
        "KeepAlive": {"SuccessfulExit": False},
        "ProcessType": "Background",
        "LowPriorityIO": True,
        "Nice": 10,
        "ThrottleInterval": 30,
        "StandardErrorPath": str(gate_home / "sense" / "agent.err"),
    }, fmt=plistlib.FMT_XML)


def _owner_here() -> bool:
    if prompts.interactive():
        return True
    say("gate: this needs the owner at a terminal")       # the core's OwnerNeeded wording, exit 22
    return False


def _absolute(path: Path) -> Path:
    """Made absolute without following a link."""
    return Path(os.path.abspath(path))


def _agents_folder(home_dir: Path) -> int:
    """A descriptor on ~/Library/LaunchAgents, created 0700 where missing (an existing folder keeps its mode). The
    folder itself must not be a link."""
    for folder in (home_dir / "Library", home_dir / "Library" / "LaunchAgents"):
        try:
            os.mkdir(folder, 0o700)
        except FileExistsError:
            pass
    return os.open(home_dir / "Library" / "LaunchAgents", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)


def _write(folder: int, name: str, data: bytes) -> None:
    """Bytes to a new file beside `name`, then renamed over it. The temporary name is gone afterwards in every case."""
    temporary = f".{LABEL}.{secrets.token_hex(8)}.tmp"
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600,
                 dir_fd=folder)
    try:
        try:
            view = memoryview(data)
            while view:
                view = view[os.write(fd, view):]
            os.fsync(fd)
        finally:
            os.close(fd)
        os.rename(temporary, name, src_dir_fd=folder, dst_dir_fd=folder)
    except BaseException:
        try:
            os.unlink(temporary, dir_fd=folder)
        except OSError:
            pass
        raise


def _why(error: Exception) -> str:
    """A short reason without a path."""
    if isinstance(error, OSError):
        if error.errno in (errno.ELOOP, errno.ENOTDIR):
            return "a link or a file stands where the folder should be"
        return error.strerror or type(error).__name__
    return type(error).__name__


def _package_line(home: Home, home_dir: Path, package: Path) -> str | None:
    """One line when the self organ cannot read the package in full; None when it can."""
    try:
        value = SelfOrgan(home, safety.Guard(home_dir), {}, package_root=package)._package()
    except Exception:
        return "the cell runs; whether it can watch its own code could not be checked"
    if not value.startswith("unreadable:"):
        return None
    why = value.split(":", 2)[1]
    return f"the cell runs, but cannot watch its own code: its package cannot be read in full ({visible(why)})"


def _launchctl(args: list[str]) -> int:
    """The tool's exit code; a call the runner refuses counts as a failure."""
    try:
        return safety.run_tool("launchctl", args)[0]
    except safety.Refused:
        return -1


def _still_there(path: Path) -> bool:
    try:
        os.lstat(path)
    except FileNotFoundError:
        return False
    except OSError:
        return True                               # cannot be examined: not known to be gone
    return True


def install(home: Home, home_dir: Path, python: Path, package: Path) -> int:
    if not _owner_here():
        return OWNER_NEEDED
    if sys.platform != "darwin":
        say("gate sense watches macOS only for now")
        return OFF_MACOS
    python, package, gate_home = _absolute(python), _absolute(package), _absolute(home.root)
    problem = guarded_problem(home_dir, python, package, gate_home)
    if problem is not None:
        say(problem)
        return REFUSED
    try:
        data = plist(python, gate_home)
    except (ValueError, UnicodeError):
        say("a path of the gate cannot be written into a startup item; nothing was installed")
        return REFUSED
    target = plist_path(home_dir)
    try:
        folder = _agents_folder(home_dir)
    except OSError as error:
        say(f"the startup folder cannot be used ({_why(error)}); nothing was installed")
        return REFUSED
    try:
        try:
            _write(folder, target.name, data)
        except OSError as error:
            say(f"the startup item could not be written ({_why(error)}); nothing was installed")
            return REFUSED
        uid = os.getuid()
        _launchctl(["bootout", f"gui/{uid}/{LABEL}"])          # an older one, if any; a failure is fine
        code = _launchctl(["bootstrap", f"gui/{uid}", str(target)])
        if code != 0:
            try:
                os.unlink(target.name, dir_fd=folder)
            except FileNotFoundError:
                pass
            say(f"launchd did not load the cell (launchctl bootstrap exited {code});"
                " the startup item was removed again")
            return REFUSED
    finally:
        os.close(folder)
    say("the cell is installed and runs now; it starts again at every login")
    line = _package_line(home, home_dir, package)
    if line is not None:
        say(line)
    say(f"its record is in {visible(gate_home / 'sense')}; look at gate sense status in ten minutes")
    return OK


def uninstall(home_dir: Path, *, gate_home: Path | None = None) -> int:
    """Boots the agent out (even when its file is gone) and removes the file (even when the bootout failed)."""
    if not _owner_here():
        return OWNER_NEEDED
    target = plist_path(home_dir)
    if sys.platform == "darwin":
        _launchctl(["bootout", f"gui/{os.getuid()}/{LABEL}"])  # a failure is fine: maybe nothing was loaded
    try:
        os.unlink(target)                         # the name itself: a link there is removed, never its target
    except OSError:
        pass                                      # judged below by what is left at the name
    if _still_there(target):
        say(f"{visible(target)} could not be removed; remove it by hand, then log out and back in")
        return REFUSED
    record = _absolute(gate_home if gate_home is not None else Home.locate().root) / "sense"
    say("the cell is removed: nothing is loaded and it no longer starts at login")
    say(f"its record is kept in {visible(record)}")
    return OK
