"""The cell's one LaunchAgent: `gate sense install` writes and loads it, `gate sense uninstall` unloads and removes it.

Only the owner, at a terminal and not as root, installs the cell; nothing in the cell calls this module, and `gate sense
run` never writes a startup item.

Both commands say only what they know. `launchctl bootout` comes back before the cell has ended, and launchd refuses a
label that is still there. So after every `bootout` they ask `launchctl print` until it exits 113 (no such service), for
at most WAIT seconds; any other answer, or none, never counts as "gone".

`install` writes the new item beside the plist's name (exclusive, non-following create, mode 0600, flushed to disk) and
renames it over the name only when an earlier cell is gone: launchd never loads half a file, a link planted at the name
is replaced, never followed, and an earlier cell that does not stop keeps its own item. A failure and a Ctrl-C take the
same way out, which takes back what this install did and nothing else (`_Attempt`), and one line says what was changed.

`uninstall` removes the name itself, never what a link there points to, and removes it first, so that no Ctrl-C can keep
it. It exits 0 only when the item is gone and launchd has said that the cell is. `launchctl` is reached only through
`safety.run_tool`, in the shapes it allows for the cell's own label and plist.
"""

from __future__ import annotations

import errno
import os
import plistlib
import re
import secrets
import stat
import sys
import time
from pathlib import Path

from tesseract_gate.home import Home
from tesseract_gate import prompts
from tesseract_gate.prompts import say, visible

from . import safety
from .organs.selfwatch import SelfOrgan

LABEL = safety.AGENT_LABEL
OK, OFF_MACOS, REFUSED, OWNER_NEEDED = 0, 2, 20, 22
GONE = 113                          # `launchctl print`: no such service. The only answer that says so
NOT_LOADED = (3, 113)               # `launchctl bootout`: no such process, no such service. Nothing was loaded
STOPPING = (0, 36)                  # `launchctl bootout`: the cell was told to stop, now or before
NO_ANSWER = -1                      # the tool did not start, did not come back in time, or was killed
TOOL_TIME = 20                      # seconds one call of the tool may take
WAIT, STEP = 30, 0.2                # seconds a cell gets to stop (it needs one or two), and between two questions
TEMPORARY = re.compile(re.escape(f".{LABEL}.") + r"[0-9a-f]{16}\.tmp")

GUARDED = "{} is in a folder the system guards, or cannot be examined; {} and try again"
OUTSIDE = "install the gate outside it (for example with uv tool install)"
ELSEWHERE = "install the gate elsewhere (for example with uv tool install)"
OTHER_HOME = "choose another gate home (GATE_HOME)"
REAL_FOLDER = "make it a real folder in your home, not one behind a link,"
AS_YOURSELF = "run it as yourself, not with sudo"
FIX = "put that right and try again"
LOG_OUT = "log out and in, then try again"
MAY_RUN = "the cell may still run until you log out"
ALL_GONE = "no cell is loaded now and none starts at login"
NOT_SAID = "launchd did not say whether an earlier cell has stopped"
ITEM_STAYS = ("its startup item is still in place, and it starts again at the next login or after `gate sense"
              " install`")
UNREADABLE = {"guarded": "it is in a folder the system guards",
              "missing": "a file or a folder of it is missing",
              "too_large": "it is larger than the cell reads",
              "not_regular": "it holds something that is neither a file nor a folder",
              "io": "the disk or its permissions did not allow it"}


def plist_path(home_dir: Path) -> Path:
    return home_dir / "Library" / "LaunchAgents" / f"{LABEL}.plist"


def guarded_problem(home_dir: Path, python: Path, package: Path, gate_home: Path) -> str | None:
    """The sentence naming the first of the three, or the startup folder, that lies in a guarded folder (also through a
    link) or cannot be examined, with the advice that fits it; else None."""
    try:
        guard = safety.Guard(home_dir)
    except ValueError:
        return (f"the home folder {visible(home_dir)} is not an absolute path, or cannot be examined; set HOME to your"
                " home folder and try again")
    for path, advice in ((python, OUTSIDE), (package, OUTSIDE), (gate_home, OTHER_HOME),
                         (plist_path(home_dir).parent, REAL_FOLDER)):
        if guard.is_guarded(path):
            return GUARDED.format(visible(path), advice)
    return None


def plist(python: Path, gate_home: Path) -> bytes:
    """The agent's file as XML: these keys and nothing else (no locale, no launcher). ValueError for a path that is not
    absolute, or that the file would not give back as it is."""
    if not all(path.is_absolute() and _holds(path) for path in (python, gate_home)):
        raise ValueError("a startup item holds only absolute paths that come back from it as they were")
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


def _holds(path: Path) -> bool:
    """Whether a plist gives the path back as it was: most control characters do not go in, a carriage return comes
    back as a newline, and a few other characters make a file that no reader takes."""
    try:
        return plistlib.loads(plistlib.dumps(str(path))) == str(path)
    except Exception:
        return False


def _owner_here() -> bool:
    if prompts.interactive():
        return True
    say("gate: this needs the owner at a terminal")       # the core's OwnerNeeded wording, exit 22
    return False


def _refuse(why: str) -> int:
    say(f"nothing was installed: {why}")
    return REFUSED


def _absolute(path: Path) -> Path:
    """Made absolute without following a link."""
    return Path(os.path.abspath(path))


def _why(error: Exception) -> str:
    """A short reason in plain words, without a path."""
    if isinstance(error, safety.Refused) or getattr(error, "errno", None) in (errno.ELOOP, errno.ENOTDIR):
        return "a link or a file stands where the folder should be"          # `cell_folder` refuses for nothing else
    return getattr(error, "strerror", None) or f"an unexpected error, {type(error).__name__}"


# --- the startup item ------------------------------------------------------------------------------------------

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
    """Bytes to a new file, flushed to disk."""
    fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600, dir_fd=folder)
    try:
        view = memoryview(data)
        while view:
            view = view[os.write(fd, view):]
        os.fsync(fd)
    finally:
        os.close(fd)


def _mode(name: str, folder: int) -> int | None:
    """The mode of what stands at the name, of a link itself and not of its target. None when nothing does, 0 when that
    cannot be told."""
    try:
        return os.lstat(name, dir_fd=folder).st_mode
    except FileNotFoundError:
        return None
    except OSError:
        return 0


def _unlink(path: Path | str, folder: int | None = None) -> tuple[bool, str | None]:
    """Removes the name itself, never what a link there points to: whether there was one, and why it is still there."""
    try:
        os.unlink(path, dir_fd=folder)
    except (FileNotFoundError, NotADirectoryError):
        return False, None
    except OSError as error:                              # it stays, or it cannot be examined: not known to be gone
        return True, _why(error)
    return True, None


def _remove_temporaries(home_dir: Path) -> None:
    """The files an `install` that was killed left beside the plist: exactly the names it makes."""
    folder = plist_path(home_dir).parent
    try:
        names = safety.Guard(home_dir).listdir(folder, [folder])
    except Exception:                                     # no such folder, or none that can be listed: launchd reads
        return                                            # only *.plist there, and the cell still has to be stopped
    for name in names:
        if TEMPORARY.fullmatch(name):
            _unlink(folder / name)


def _record_of(home_dir: Path) -> Path | None:
    """Where the installed cell keeps its record, by its own startup item; None when the item does not say."""
    target = plist_path(home_dir)
    try:
        data = safety.Guard(home_dir).read(target, [target.parent], exact=True)
        gate_home = plistlib.loads(data, fmt=plistlib.FMT_XML)["EnvironmentVariables"]["GATE_HOME"]
        if gate_home.startswith("/") and len(gate_home) < safety.MAX_PATH:
            return Path(gate_home) / "sense"
    except Exception:                                     # no item, a link, or not one that `install` wrote
        pass
    return None


# --- launchd ---------------------------------------------------------------------------------------------------

def _launchctl(args: list[str], timeout: int = TOOL_TIME) -> int:
    """The tool's exit code, or NO_ANSWER. Whatever goes wrong with the call is no answer; only a Ctrl-C goes on."""
    try:
        return max(NO_ANSWER, safety.run_tool("launchctl", args, timeout=timeout)[0])
    except Exception:
        return NO_ANSWER


class _Cell:
    """The cell as launchd knows it under the label: `told` is what `bootout` answered, `last` the last answer of
    `print`. A Ctrl-C leaves what was heard until then."""

    def __init__(self, uid: int) -> None:
        self.domain, self.service = f"gui/{uid}", f"gui/{uid}/{LABEL}"
        self.told = self.last = NO_ANSWER

    def stop(self) -> None:
        """Tells launchd to stop the cell and waits until it is gone, for at most WAIT seconds."""
        self.told = _launchctl(["bootout", self.service])
        left = WAIT
        end = time.monotonic() + left
        while True:                                       # a tool that hangs gets no more time than is left
            self.last = _launchctl(["print", self.service], timeout=max(1, min(TOOL_TIME, int(left))))
            left = end - time.monotonic()
            if self.gone or left <= 0:
                return
            time.sleep(min(STEP, left))

    @property
    def gone(self) -> bool:
        """Only GONE from `print` says that no cell is loaded."""
        return self.last == GONE


def _ended_by(error: BaseException) -> str:
    return "it was interrupted" if isinstance(error, KeyboardInterrupt) else "an unexpected error stopped it"


def _what_is_left(target: Path, stays: str | None, gone: bool) -> str:
    """In words, from why the startup item is still there (None: it is gone) and whether launchd says the cell is."""
    if stays is None:
        return ALL_GONE if gone else f"the startup item is gone, but {MAY_RUN}"
    item = f"the startup item {visible(target)} could not be removed ({stays}): remove it by hand"
    return f"{item}, or a cell may start at login" if gone else f"{item}; {MAY_RUN}"


# --- one install, from its first byte on --------------------------------------------------------------------------

class _Failed(Exception):
    """A step did not succeed: why, what to do, and whether the earlier cell is loaded as it was."""

    def __init__(self, why: str, what_to_do: str, unchanged: bool = False) -> None:
        super().__init__(why)
        self.why, self.what_to_do, self.unchanged = why, what_to_do, unchanged


class _Attempt:
    """One install in three steps. It knows how far it came, so that a failure and a Ctrl-C take the same way out: it
    takes back what it did itself, and nothing else.

    - "write", only the temporary file is there: it goes, and nothing was changed.
    - "stop", launchd was asked to stop an earlier cell: the temporary file goes. That cell keeps its startup item, and
      it is not started again.
    - "load", the new item has the plist's name: the item goes first, so that no second Ctrl-C can keep it, then the
      cell."""

    def __init__(self, folder: int, target: Path, uid: int) -> None:
        self.folder, self.target = folder, target
        self.temporary = f".{LABEL}.{secrets.token_hex(8)}.tmp"
        self.ours = True                                  # what stands at that name, if anything does
        self.earlier, self.new = _Cell(uid), _Cell(uid)
        self.step, self.stays = "write", "it was not tried"

    def load(self, data: bytes) -> bool:
        """Whether launchd has loaded the cell; when it has not, the line is said. A Ctrl-C goes on after its line."""
        try:
            try:
                self._steps(data)
                return True
            except _Failed as failure:
                self._take_back()
                say(self._line(failure.why, failure.what_to_do, failure.unchanged))
                return False
        except BaseException as error:                    # also one that comes on the way out above: it starts again
            try:
                self._take_back()
            finally:                                      # said also when another Ctrl-C ends the way out
                say(self._line(_ended_by(error)))
            raise

    def _steps(self, data: bytes) -> None:
        try:
            _write(self.folder, self.temporary, data)
        except OSError as error:
            self.ours = not isinstance(error, FileExistsError)      # the name was taken: that file stays
            raise _Failed(f"the startup item cannot be written into {visible(self.target.parent)} ({_why(error)})",
                          FIX) from None
        self.step = "stop"
        self.earlier.stop()
        if self.earlier.last == 0:                        # after all that time launchd still has it
            raise _Failed("the cell that is running did not stop", "run `gate sense uninstall` and try again, or log"
                          " out and in", unchanged=True)
        if not self.earlier.gone:
            raise _Failed(NOT_SAID, LOG_OUT)
        self.step = "load"
        try:
            os.rename(self.temporary, self.target.name, src_dir_fd=self.folder, dst_dir_fd=self.folder)
        except Exception as error:
            raise _Failed(f"the startup item cannot take its name {visible(self.target)} ({_why(error)})",
                          FIX) from None
        code = _launchctl(["bootstrap", self.new.domain, str(self.target)])
        if code == NO_ANSWER:                             # launchd may have the cell all the same
            raise _Failed("launchctl did not finish loading the cell", LOG_OUT)
        if code != 0:
            raise _Failed(f"launchd did not load the cell (launchctl bootstrap ended with {code})", LOG_OUT)

    def _take_back(self) -> None:
        if self.step == "load" and _mode(self.temporary, self.folder) is not None:
            self.step = "stop"                            # it is still beside the name, so the name was not touched
        if self.step == "load":
            self.stays = _unlink(self.target.name, self.folder)[1]
            self.new.stop()
        elif self.ours:
            _unlink(self.temporary, self.folder)

    def _line(self, why: str, what_to_do: str = "", unchanged: bool = False) -> str:
        if self.step == "load":
            words = [f"nothing was installed: {why}", _what_is_left(self.target, self.stays, self.new.gone)]
        elif self.step == "write" or unchanged or self.earlier.told in NOT_LOADED:
            words = [f"nothing was changed: {why}"]
        else:
            words = [f"nothing was installed: {why}", *(w for w in self._earlier_cell() if w != why)]
        return "; ".join([*words, what_to_do] if what_to_do else words)

    def _earlier_cell(self) -> list[str]:
        """What became of the earlier cell and of its startup item, as far as that is known."""
        told_to_stop = self.earlier.told in STOPPING
        mode = _mode(self.target.name, self.folder)
        if mode is not None and (stat.S_ISREG(mode) or stat.S_ISLNK(mode)):
            if self.earlier.gone:
                return ["the earlier cell was stopped", ITEM_STAYS]
            return ["the earlier cell was told to stop" if told_to_stop else NOT_SAID, ITEM_STAYS]
        if self.earlier.gone:
            return [ALL_GONE]
        return ["the earlier cell was told to stop, and it has no startup item"] if told_to_stop else []


# --- the two commands ------------------------------------------------------------------------------------------

def _package_line(home: Home, home_dir: Path, package: Path) -> str | None:
    """One line when the self organ cannot read the package in full; None when it can."""
    try:
        value = SelfOrgan(home, safety.Guard(home_dir), {}, package_root=package)._package()
        if not value.startswith("unreadable:"):
            return None
        why = value.split(":", 2)[1]
    except Exception:
        return "whether the cell can watch its own code could not be checked"
    if why == "link":
        return ("the cell cannot watch its own code: the installer hard-linked the package's files (or made links of"
                " them) instead of copying them; a reinstall with copies helps (with uv: --link-mode copy)")
    return ("the cell cannot watch its own code: its package cannot be read in full"
            f" ({UNREADABLE.get(why, 'a path in it cannot be examined')})")


def install(home: Home, home_dir: Path, python: Path, package: Path) -> int:
    """Exit 0 when launchd has loaded the cell; 22 without a terminal, 2 off macOS, and 20 with one line that says why
    not, what is left and what to do."""
    if not _owner_here():
        return OWNER_NEEDED
    if sys.platform != "darwin":
        say("gate sense watches macOS only for now")
        return OFF_MACOS
    uid = os.getuid()
    if uid == 0:                                          # it would ask root's launchd, and make a gate home of root's
        return _refuse(AS_YOURSELF)
    python, package, gate_home = _absolute(python), _absolute(package), _absolute(home.root)
    problem = guarded_problem(home_dir, python, package, gate_home)
    if problem is not None:
        return _refuse(problem)
    try:
        data = plist(python, gate_home)
    except ValueError:
        path, advice = (gate_home, OTHER_HOME) if _holds(python) else (python, ELSEWHERE)
        return _refuse(f"a startup item cannot hold the path {visible(path)}; {advice} and try again")
    cell, target = gate_home / "sense", plist_path(home_dir)
    try:
        safety.cell_folder(Home(gate_home))               # launchd opens the file for the cell's errors in it
    except (safety.Refused, OSError) as error:
        return _refuse(f"the cell's folder {visible(cell)} cannot be used ({_why(error)}); {FIX}")
    try:
        folder = _agents_folder(home_dir)
    except OSError as error:
        return _refuse(f"the startup folder {visible(target.parent)} cannot be used ({_why(error)}); {FIX}")
    try:
        loaded = _Attempt(folder, target, uid).load(data)
    finally:
        os.close(folder)
    if not loaded:
        return REFUSED
    say("installed: the cell is loaded and starts at every login; look at `gate sense status` in ten minutes; the"
        f" record is in {visible(cell)}")                 # loaded, not running: a `gate sense run` may hold the lock
    line = _package_line(home, home_dir, package)
    if line is not None:
        say(line)
    return OK


def uninstall(home_dir: Path) -> int:
    """Exit 0 when the startup item is gone and launchd says that the cell is; 22 without a terminal, and 20 with one
    line that says what is left and what to do. Off macOS only the item can be there."""
    if not _owner_here():
        return OWNER_NEEDED
    uid = os.getuid()
    if uid == 0:
        say(f"nothing was removed: {AS_YOURSELF}")
        return REFUSED
    target, cell, record = plist_path(home_dir), _Cell(uid), None
    was_there, stays = False, "it was not tried"
    try:
        record = _record_of(home_dir)
        was_there, stays = _unlink(target)
        _remove_temporaries(home_dir)
        if sys.platform == "darwin":
            cell.stop()
        else:
            cell.told = cell.last = GONE                  # there is no launchd, so nothing can be loaded
    except BaseException as error:
        if stays is not None:                             # no Ctrl-C can keep the item, wherever it came
            _, stays = _unlink(target)
        say(f"not finished: {_ended_by(error)}; {_what_is_left(target, stays, cell.gone)}")
        raise
    if stays is not None or not cell.gone:
        again = "" if cell.gone else "; log out and in, or run `gate sense uninstall` again"
        say(f"not finished: {_what_is_left(target, stays, cell.gone)}{again}")
        return REFUSED
    if was_there or cell.told == 0:
        say("removed: no cell is loaded and none starts at login; its record is kept"
            + (f" in {visible(record)}" if record is not None else ""))
    elif cell.told in NOT_LOADED:
        say("nothing was installed")
    else:                                                 # `bootout` did not say whether there was a cell
        say("nothing is left: no cell is loaded and none starts at login")
    return OK
