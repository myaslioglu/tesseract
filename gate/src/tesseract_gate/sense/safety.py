"""What keeps the cell harmless: the only code that opens files and the only function that starts commands.

Nothing inside a folder the system guards is opened, listed or asked for its metadata. A path has more than one
spelling (letter case, Unicode normal form, `/System/Volumes/Data`, `/.vol`, `/.nofollow`, links), so `Guard.resolve`
walks the path one name at a time and checks the physical prefix it is about to touch, through `canonical_hint` and
`norm`, before every file-system call. A run from a terminal holding Full Disk Access could not show a guarded touch:
only this refusal, tested directly, proves the rule.
"""

from __future__ import annotations

import os
import re
import stat
import subprocess
import unicodedata
from pathlib import Path
from typing import Mapping, Sequence

from ..home import Home

MAX_READ = 1_048_576
MAX_HOPS = 40
MAX_LIST = 10_000
GUARDED_HOME = ("Desktop", "Documents", "Downloads", "Pictures", "Movies", "Music", ".Trash")
REASONS = ("guarded", "missing", "outside_roots", "not_regular", "not_a_folder", "too_large", "loop", "bad_path",
           "bad_arguments", "unknown_tool")
AGENT_LABEL = "local.tesseract-gate.sense"
TOOLS = {"lsof": "/usr/sbin/lsof", "last": "/usr/bin/last", "launchctl": "/bin/launchctl"}

_NOFOLLOW = getattr(os, "O_NOFOLLOW_ANY", None) or os.O_NOFOLLOW
_DATA = ("system", "volumes", "data")
_PRIVATE = ("tmp", "var", "etc")
_SPECIAL = (".vol", ".nofollow", ".resolve")
_SYSTEM = (("system",), ("usr",), ("bin",), ("sbin",), ("library", "apple"))
_PACKAGES = (("opt", "homebrew"), ("usr", "local"), ("nix",))
_TEMPORARY = (("private", "tmp"), ("private", "var", "folders"), ("private", "var", "tmp"))
_GUARDED_NAMES = frozenset(unicodedata.normalize("NFD", unicodedata.normalize("NFD", n).casefold())
                           for n in GUARDED_HOME)
_GUI = r"gui/[0-9]+"
_LABEL = re.escape(AGENT_LABEL)
_PLIST_END = f"/Library/LaunchAgents/{AGENT_LABEL}.plist"


class Refused(Exception):
    """The cell will not touch this path or start this command. The text names the reason, never a path."""

    def __init__(self, reason: str) -> None:
        if reason not in REASONS:
            raise ValueError("unknown refusal reason")
        super().__init__(reason)
        self.reason = reason


# --- text helpers: no file-system call -------------------------------------------------------------------------

def norm(text: str) -> str:
    """The form in which names are compared: NFD(casefold(NFD(text)))."""
    return unicodedata.normalize("NFD", unicodedata.normalize("NFD", text).casefold())


def _fold(path: str) -> tuple[bool, list[str]]:
    """Whether the path is absolute, and its names with `.` and `..` folded and the known prefixes replaced."""
    absolute = path.startswith("/")
    names: list[str] = []
    for name in path.split("/"):
        if name in ("", "."):
            continue
        if name == ".." and names and names[-1] != "..":
            names.pop()
        elif name == ".." and absolute:
            continue
        else:
            names.append(name)
    if absolute:
        while len(names) >= 3 and tuple(norm(n) for n in names[:3]) == _DATA:
            del names[:3]
        if names and norm(names[0]) in _PRIVATE:
            names.insert(0, "private")
    return absolute, names


def canonical_hint(path: str) -> str:
    """A claimed path made comparable with a kernel-reported one, keeping the spelling of what it does not replace."""
    absolute, names = _fold(path)
    if absolute:
        return "/" + "/".join(names)
    return "/".join(names) or "."


def join_key(path: str) -> str:
    return norm(canonical_hint(path))


def _valid(text: object) -> bool:
    if not isinstance(text, str) or not text.startswith("/") or "\0" in text:
        return False
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _key(text: str) -> tuple[str, ...]:
    return tuple(norm(n) for n in _fold(text)[1])


def _under(key: tuple[str, ...], prefix: tuple[str, ...]) -> bool:
    return key[:len(prefix)] == prefix


def _roots_ok(roots: object) -> list[Path]:
    if not isinstance(roots, (list, tuple)):
        raise Refused("bad_arguments")
    return list(roots)


# --- the guard -------------------------------------------------------------------------------------------------

class Guard:
    """The only way the cell resolves, reads or lists a path. Built once for the owner's home."""

    __slots__ = ("_home_dir", "_homes")

    def __init__(self, home_dir: Path) -> None:
        text = os.fspath(home_dir)
        if not _valid(text):
            raise ValueError("the home must be an absolute path")
        object.__setattr__(self, "_home_dir", Path(text))
        spellings = {_key(text)}
        try:
            spellings.add(_key(str(self._walk(text, must_exist=False, guarded=False)[0])))
        except Refused:
            pass
        object.__setattr__(self, "_homes", tuple(spellings))

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("a Guard is read-only")

    @property
    def home_dir(self) -> Path:
        """The home as it was given, not the resolved spelling."""
        return self._home_dir

    def lexically_guarded(self, path: str) -> bool:
        """Decided from the text alone. True for a guarded folder, anything below it, and text that is not a path."""
        if not _valid(path):
            return True
        key = _key(path)
        if not key:
            return False
        if key[0] in _SPECIAL or key[0] == "volumes":
            return True
        own_names = set()
        for home in self._homes:
            if len(home) >= 2 and home[0] == "users":
                own_names.add(home[1])
            if _under(key, home) and len(key) > len(home):
                rest = key[len(home):]
                if rest[0] in _GUARDED_NAMES:
                    return True
                if rest[0] == "library" and len(rest) >= 2 and rest[1] != "launchagents":
                    return True
        if key[0] == "users" and len(key) >= 2 and key[1] != "shared" and key[1] not in own_names:
            return True
        return False

    def _walk(self, text: str, *, must_exist: bool, guarded: bool = True) -> tuple[Path, os.stat_result | None]:
        """Follow links one name at a time; return the physical path and the last lstat (None when missing)."""
        if not _valid(text):
            raise Refused("bad_path")
        pending = [n for n in reversed(text.split("/")) if n]
        current: list[str] = []
        last: os.stat_result | None = None
        missing = False
        hops = 0
        while pending:
            name = pending.pop()
            if name == ".":
                continue
            if name == "..":
                if missing:
                    raise Refused("bad_path")
                if current:
                    current.pop()
                last = None
                continue
            candidate = "/" + "/".join(current + [name])
            if guarded and self.lexically_guarded(candidate):
                raise Refused("guarded")
            if missing:
                current.append(name)
                continue
            try:
                info = os.lstat(candidate)
            except FileNotFoundError:
                if must_exist:
                    raise Refused("missing") from None
                missing = True
                current.append(name)
                last = None
                continue
            except (OSError, ValueError):
                raise Refused("bad_path") from None
            if not stat.S_ISLNK(info.st_mode):
                current.append(name)
                last = info
                continue
            hops += 1
            if hops > MAX_HOPS:
                raise Refused("loop")
            try:
                target = os.readlink(candidate)
            except (OSError, ValueError):
                raise Refused("bad_path") from None
            if not target:
                raise Refused("bad_path")
            if target.startswith("/"):
                current = []
            pending.extend(n for n in reversed(target.split("/")) if n)
            last = None
        return Path("/" + "/".join(current)), last

    def _final_lstat(self, current: list[str], guarded: bool) -> os.stat_result:
        """The walk ended on a `..`: look at the folder it landed on (already checked on the way down)."""
        candidate = "/" + "/".join(current)
        if guarded and self.lexically_guarded(candidate):
            raise Refused("guarded")
        try:
            return os.lstat(candidate)
        except FileNotFoundError:
            raise Refused("missing") from None
        except (OSError, ValueError):
            raise Refused("bad_path") from None

    def resolve(self, path: Path, *, must_exist: bool = False) -> Path:
        """The physical path, links followed. Refuses before touching anything guarded. Never calls realpath."""
        return self._walk(os.fspath(path), must_exist=must_exist)[0]

    def is_guarded(self, path: Path) -> bool:
        try:
            text = os.fspath(path)
            real = self.resolve(path)
        except Refused:
            return True
        return self.lexically_guarded(text) or self.lexically_guarded(str(real))

    def _inside(self, path: Path, roots: Sequence[Path], kind: str) -> tuple[Path, os.stat_result]:
        roots = _roots_ok(roots)
        real, info = self._walk(os.fspath(path), must_exist=True)
        if self.lexically_guarded(str(real)):
            raise Refused("guarded")
        inside = False
        for root in roots:
            try:
                resolved_root = self.resolve(root)
            except Refused:
                continue
            if real.parts[:len(resolved_root.parts)] == resolved_root.parts:     # exact names: see the report
                inside = True
                break
        if not inside:
            raise Refused("outside_roots")
        if info is None:
            info = self._final_lstat(list(real.parts[1:]), True)
        if kind == "file" and not stat.S_ISREG(info.st_mode):
            raise Refused("not_regular")
        if kind == "folder" and not stat.S_ISDIR(info.st_mode):
            raise Refused("not_a_folder")
        return real, info

    def read(self, path: Path, roots: Sequence[Path]) -> bytes:
        """At most MAX_READ bytes of a regular file that resolves under one of the roots. No file object leaves."""
        real, info = self._inside(path, roots, "file")
        fd = os.open(real, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC | _NOFOLLOW)
        try:
            opened = os.fstat(fd)
            if (opened.st_dev, opened.st_ino) != (info.st_dev, info.st_ino) or not stat.S_ISREG(opened.st_mode):
                raise Refused("not_regular")
            chunks: list[bytes] = []
            size = 0
            while size <= MAX_READ:
                chunk = os.read(fd, MAX_READ + 1 - size)
                if not chunk:
                    break
                chunks.append(chunk)
                size += len(chunk)
        finally:
            os.close(fd)
        if size > MAX_READ:
            raise Refused("too_large")
        return b"".join(chunks)

    def listdir(self, folder: Path, roots: Sequence[Path]) -> list[str]:
        """The sorted names in a folder that resolves under one of the roots; more than MAX_LIST is refused."""
        real, info = self._inside(folder, roots, "folder")
        fd = os.open(real, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC | _NOFOLLOW)
        try:
            opened = os.fstat(fd)
            if (opened.st_dev, opened.st_ino) != (info.st_dev, info.st_ino) or not stat.S_ISDIR(opened.st_mode):
                raise Refused("not_a_folder")
            names: list[str] = []
            with os.scandir(fd) as entries:
                for entry in entries:
                    names.append(entry.name)
                    if len(names) > MAX_LIST:
                        raise Refused("too_large")
        finally:
            os.close(fd)
        return sorted(names)

    def location_class(self, path: str | None) -> str:
        """Where a kernel-reported path lies, one of model.LOCATIONS, from the text alone; a hint, never a class."""
        if path is None or not _valid(path):          # a missing or unreadable value is never the quiet class
            return "unknown"
        key = _key(path)
        if _under(key, ("volumes",)) and len(key) > 1:
            return "volume"
        for home in self._homes:
            if _under(key, home + ("downloads",)):
                return "downloads"
            if _under(key, home + ("applications",)):
                return "applications"
        for home in self._homes:
            if _under(key, home):
                return "user_writable"
        if any(_under(key, p) for p in _PACKAGES):
            return "package_store"
        if any(_under(key, p) for p in _SYSTEM):
            return "system"
        if _under(key, ("applications",)):
            return "applications"
        if any(_under(key, p) for p in _TEMPORARY):
            return "temporary"
        if _under(key, ("users", "shared")):
            return "user_writable"
        return "other"


# --- the cell's folder and the command runner ------------------------------------------------------------------

def cell_folder(home: Home) -> Path:
    """<home>/sense, created 0700 (and the home 0700) if missing; an existing one must be a real folder, made 0700."""
    try:
        home.root.mkdir(mode=0o700, parents=True)
        os.chmod(home.root, 0o700)
    except FileExistsError:
        pass
    folder = home.root / "sense"
    try:
        folder.mkdir(mode=0o700)
        os.chmod(folder, 0o700)
        return folder
    except FileExistsError:
        pass
    info = os.lstat(folder)
    if not stat.S_ISDIR(info.st_mode):
        raise Refused("not_a_folder")
    if stat.S_IMODE(info.st_mode) & ~0o700:
        os.chmod(folder, 0o700)
    return folder


def _launchctl_ok(args: list[str]) -> bool:
    if len(args) == 3 and args[0] == "bootstrap":
        return bool(re.fullmatch(_GUI, args[1])) and args[2].startswith("/") and args[2].endswith(_PLIST_END)
    if len(args) == 2 and args[0] in ("bootout", "print"):
        return bool(re.fullmatch(f"{_GUI}/{_LABEL}", args[1]))
    return False


def run_tool(name: str, args: Sequence[str], *, env: Mapping[str, str] | None = None,
             timeout: int = 20) -> tuple[int, bytes]:
    """Run one of three known tools by absolute path, without a shell. A timeout or start failure is (-1, b"")."""
    if name not in TOOLS:
        raise Refused("unknown_tool")
    if not isinstance(args, (list, tuple)) or not all(isinstance(a, str) for a in args):
        raise Refused("bad_arguments")
    argv = list(args)
    if name == "launchctl" and not _launchctl_ok(argv):
        raise Refused("bad_arguments")
    try:
        done = subprocess.run([TOOLS[name], *argv], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, env=dict(env) if env is not None else None, timeout=timeout,
                              check=False)
    except (subprocess.TimeoutExpired, OSError, ValueError):
        return -1, b""
    return done.returncode, done.stdout
