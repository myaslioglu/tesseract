"""What keeps the cell harmless: the only code that opens files and the only function that starts commands.

Nothing inside a folder the system guards is opened, listed or asked for its metadata. A path has more than one
spelling (letter case, Unicode normal form, `/System/Volumes/Data`, `/.vol`, `/.nofollow`, links), so `Guard.resolve`
walks the path one name at a time and checks the physical prefix it is about to touch, through `canonical_hint` and
`norm`, before every file-system call. A run from a terminal holding Full Disk Access could not show a guarded touch:
only this refusal, tested directly, proves the rule.

On macOS every `lstat` and `readlink` of the walk is asked through the kernel's `/.nofollow` spelling, so a folder on
the walked path that is swapped for a link between two calls makes the kernel refuse (ELOOP) instead of following it.
The Guard checks once, when it is built, that the kernel honours the spelling. Off macOS (or where it does not) the
walk uses plain paths and is NOT safe against a concurrent swap of a folder on the path; the cell runs on macOS only.
Callers may never use the kernel's spellings themselves: a path whose first name is `.nofollow`, `.resolve` or `.vol`
is refused.

Text of `MAX_PATH` bytes or more is not a path (the kernel takes at most 1,023): it is refused before any work. A walk
takes at most `MAX_NAMES` names, those of link targets and every `..` included: each name costs a look at the whole
path so far, and a few links in a deep folder could otherwise hold the cell for seconds.
"""

from __future__ import annotations

import errno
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
MAX_PATH = 1024
MAX_NAMES = 128
GUARDED_HOME = ("Desktop", "Documents", "Downloads", "Pictures", "Movies", "Music", ".Trash")
REASONS = ("guarded", "missing", "outside_roots", "not_regular", "not_a_folder", "too_large", "loop", "bad_path",
           "bad_arguments", "unknown_tool", "link")
AGENT_LABEL = "local.tesseract-gate.sense"
TOOLS = {"lsof": "/usr/sbin/lsof", "last": "/usr/bin/last", "launchctl": "/bin/launchctl"}

_NOFOLLOW = getattr(os, "O_NOFOLLOW_ANY", None) or os.O_NOFOLLOW
_NOFOLLOW_PREFIX = "/.nofollow"
_DATA = ("system", "volumes", "data")
_PRIVATE = ("tmp", "var", "etc")
_SPECIAL = (".vol", ".nofollow", ".resolve")
_SYSTEM = (("system",), ("usr",), ("bin",), ("sbin",), ("library", "apple"))
_PACKAGES = (("opt", "homebrew"), ("usr", "local"), ("nix",))
_TEMPORARY = (("private", "tmp"), ("private", "var", "folders"), ("private", "var", "tmp"), ("library", "caches"))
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


def _fits(text: str) -> bool:
    """Fewer than MAX_PATH bytes of UTF-8 (the kernel takes at most 1,023). Decided from the length first, so long text
    costs nothing."""
    if len(text) >= MAX_PATH:
        return False
    try:
        return len(text.encode("utf-8", "surrogatepass")) < MAX_PATH
    except UnicodeEncodeError:
        return False


def _fold(path: str, kernel: bool = False) -> tuple[bool, list[str]]:
    """Whether the path is absolute, and its names with `.` and `..` folded and the known prefixes replaced.

    A leading `/System/Volumes/Data` is dropped as often as it comes. With `kernel`, so are a leading `/.nofollow` and
    `/.resolve/<digits>`: they name the same file as the rest of the path. The guard does not drop them: it refuses them.
    """
    absolute = path.startswith("/")
    raw = [n for n in path.split("/") if n not in ("", ".")]
    if absolute and kernel:                 # the kernel takes its prefixes before it resolves anything, `..` included
        raw = _drop_kernel_prefixes(raw)
    names: list[str] = []
    for name in raw:
        if name == ".." and names and names[-1] != "..":
            names.pop()
        elif name == ".." and absolute:
            continue
        else:
            names.append(name)
    if absolute:
        while names:
            if len(names) >= 3 and tuple(norm(n) for n in names[:3]) == _DATA:
                del names[:3]
            elif kernel and _drop_kernel_prefixes(names[:2]) != names[:2]:
                names[:] = _drop_kernel_prefixes(names)
            else:
                break
        if names and norm(names[0]) in _PRIVATE:
            names.insert(0, "private")
    return absolute, names


def _drop_kernel_prefixes(names: list[str]) -> list[str]:
    """Without the leading `/.nofollow` and `/.resolve/<ASCII digits>`, as often as they come."""
    names = list(names)
    while names:
        if norm(names[0]) == ".nofollow":
            del names[:1]
        elif len(names) >= 2 and norm(names[0]) == ".resolve" and names[1].isascii() and names[1].isdigit():
            del names[:2]
        else:
            break
    return names


def canonical_hint(path: str) -> str:
    """A claimed path made comparable with a kernel-reported one, keeping the spelling of what it does not replace.

    Text of MAX_PATH bytes or more is returned unchanged, without folding it.
    """
    if not _fits(path):
        return path
    absolute, names = _fold(path, kernel=True)
    if absolute:
        return "/" + "/".join(names)
    return "/".join(names) or "."


def join_key(path: str) -> str:
    if not _fits(path):
        return path
    return norm(canonical_hint(path))


def _valid(text: object) -> bool:
    if not isinstance(text, str) or not text.startswith("/") or "\0" in text or len(text) >= MAX_PATH:
        return False
    try:
        return len(text.encode("utf-8")) < MAX_PATH
    except UnicodeEncodeError:
        return False


def _key(text: str, kernel: bool = False) -> tuple[str, ...]:
    return tuple(norm(n) for n in _fold(text, kernel)[1])


def _path_text(path: object) -> object:
    """The text of a path, or None for what is not a path at all."""
    try:
        return os.fspath(path)
    except TypeError:
        return None


def _nofollow_works() -> bool:
    """Whether the kernel answers `/.nofollow/<path>` for the plain path (macOS); asked once per Guard."""
    try:
        spelled = os.lstat(_NOFOLLOW_PREFIX + "/usr")
        plain = os.lstat("/usr")
    except (OSError, ValueError):
        return False
    return (spelled.st_dev, spelled.st_ino) == (plain.st_dev, plain.st_ino)


def _names(text: str) -> list[str]:
    """The names of a path as a stack for the walk (last name first). A trailing slash is a trailing `.`: after a
    file the kernel refuses both."""
    names = [n for n in text.split("/") if n]
    if names and text.endswith("/"):
        names.append(".")
    names.reverse()
    return names


def _under(key: tuple[str, ...], prefix: tuple[str, ...]) -> bool:
    return key[:len(prefix)] == prefix


def _open(real: Path, flags: int, exact: bool) -> int:
    """Open a resolved path. With `exact`, the kernel's refusal of a link on the path is `Refused("link")`."""
    try:
        return os.open(real, flags)
    except OSError as exc:
        if exact and exc.errno == errno.ELOOP:
            raise Refused("link") from None
        raise


def _roots_ok(roots: object) -> list[Path]:
    if not isinstance(roots, (list, tuple)):
        raise Refused("bad_arguments")
    return list(roots)


# --- the guard -------------------------------------------------------------------------------------------------

class Guard:
    """The only way the cell resolves, reads or lists a path. Built once for the owner's home."""

    __slots__ = ("_home_dir", "_homes", "_prefix")

    def __init__(self, home_dir: Path) -> None:
        text = _path_text(home_dir)
        if not _valid(text):
            raise ValueError("the home must be an absolute path")
        object.__setattr__(self, "_home_dir", Path(text))
        object.__setattr__(self, "_prefix", _NOFOLLOW_PREFIX if _nofollow_works() else "")
        try:
            walked = self._walk(text, must_exist=False, guarded=False)[0]
        except Refused:
            raise ValueError("the home cannot be walked") from None
        object.__setattr__(self, "_homes", tuple({_key(text), _key(str(walked))}))

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("a Guard is read-only")

    @property
    def home_dir(self) -> Path:
        """The home as it was given, not the resolved spelling."""
        return self._home_dir

    @property
    def kernel_nofollow(self) -> bool:
        """True when the walk asks the kernel through the no-follow spelling (the check at construction succeeded)."""
        return self._prefix == _NOFOLLOW_PREFIX

    def lexically_guarded(self, path: str) -> bool:
        """Decided from the text alone. True for a guarded folder, anything below it, and text that is not a path."""
        if not _valid(path):
            return True
        key = _key(path)
        if not key:
            return False
        if key[0] in _SPECIAL or key[0] == "volumes":
            return True
        for home in self._homes:
            if _under(key, home) and len(key) > len(home):
                rest = key[len(home):]
                if rest[0] in _GUARDED_NAMES:
                    return True
                if rest[0] == "library" and len(rest) >= 2 and rest[1] != "launchagents":
                    return True
        if key[0] == "users" and len(key) >= 2 and key[1] != "shared":
            return not self._own_users_path(key)
        return False

    def _own_users_path(self, key: tuple[str, ...]) -> bool:
        """`/Users/<name>/...` belongs to the owner only for a home that is exactly `/Users/<name>`. For a deeper home
        only its chain of parent folders and the home itself are the owner's; the rest of `/Users/<name>` is not."""
        for home in self._homes:
            if home[:2] != ("users", key[1]):
                continue
            if len(home) == 2:
                return True
            if key == home[:len(key)] or _under(key, home):
                return True
        return False

    def _walk(self, text: str, *, must_exist: bool, guarded: bool = True) -> tuple[Path, os.stat_result | None]:
        """Follow links one name at a time, MAX_NAMES names at most; return the physical path and the last lstat (None
        when missing)."""
        if not _valid(text):
            raise Refused("bad_path")
        pending = _names(text)
        current: list[str] = []
        last: os.stat_result | None = None
        missing = False
        not_folder = False
        hops = 0
        taken = 0
        prefix = self._prefix
        while pending:
            taken += 1
            if taken > MAX_NAMES:               # counted here and not by depth: a link's target may go to and fro
                raise Refused("bad_path")
            name = pending.pop()
            if not_folder:                      # the kernel answers ENOTDIR for any name after a file
                raise Refused("bad_path")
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
            if not _fits(candidate):            # grown past a path during the walk: no call could open it
                raise Refused("bad_path")
            if guarded and self.lexically_guarded(candidate):
                raise Refused("guarded")
            if missing:
                current.append(name)
                continue
            try:
                info = os.lstat(prefix + candidate)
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
                not_folder = not stat.S_ISDIR(info.st_mode)
                continue
            hops += 1
            if hops > MAX_HOPS:
                raise Refused("loop")
            try:
                target = os.readlink(prefix + candidate)
            except (OSError, ValueError):
                raise Refused("bad_path") from None
            if not target:
                raise Refused("bad_path")
            if target.startswith("/"):
                current = []
            pending.extend(_names(target))
            last = None
        return Path("/" + "/".join(current)), last

    def _final_lstat(self, current: list[str], guarded: bool) -> os.stat_result:
        """The walk ended on a `..`: look at the folder it landed on (already checked on the way down)."""
        candidate = "/" + "/".join(current)
        if guarded and self.lexically_guarded(candidate):
            raise Refused("guarded")
        try:
            return os.lstat(self._prefix + candidate)
        except FileNotFoundError:
            raise Refused("missing") from None
        except (OSError, ValueError):
            raise Refused("bad_path") from None

    def resolve(self, path: Path, *, must_exist: bool = False) -> Path:
        """The physical path, links followed. Refuses before touching anything guarded. Never calls realpath."""
        return self._walk(_path_text(path), must_exist=must_exist)[0]

    def is_guarded(self, path: Path) -> bool:
        """False only when the path resolves and neither its text nor its result is guarded."""
        text = _path_text(path)
        try:
            real = self.resolve(path)
        except Refused:
            return True
        return self.lexically_guarded(text) or self.lexically_guarded(str(real))

    def _exact(self, path: Path, roots: list[Path]) -> tuple[Path, os.stat_result | None]:
        """The path as text under a root (given or resolved spelling); below the root, no link is followed."""
        text = _path_text(path)
        if not _valid(text):
            raise Refused("bad_path")
        names = [n for n in text.split("/") if n not in ("", ".")]
        trailing = text.endswith("/") or text.endswith("/.")
        if ".." in names or len(names) > MAX_NAMES:
            raise Refused("bad_path")
        base, rest = None, None
        for root in roots:
            root_text = _path_text(root)
            if not _valid(root_text):
                continue
            try:
                resolved = self.resolve(root)
            except Refused:
                continue
            for spelling in ([n for n in root_text.split("/") if n not in ("", ".")], list(resolved.parts[1:])):
                if names[:len(spelling)] == spelling:
                    base, rest = resolved, names[len(spelling):]
                    break
            if base is not None:
                break
        if base is None:
            raise Refused("outside_roots")
        current = list(base.parts[1:])
        info: os.stat_result | None = None
        not_folder = False
        for name in rest:
            if not_folder:
                raise Refused("bad_path")
            candidate = "/" + "/".join(current + [name])
            if not _fits(candidate):
                raise Refused("bad_path")
            if self.lexically_guarded(candidate):
                raise Refused("guarded")
            try:
                info = os.lstat(self._prefix + candidate)
            except FileNotFoundError:
                raise Refused("missing") from None
            except OSError as exc:              # the kernel's ELOOP: a name above became a link during the walk
                raise Refused("link" if exc.errno == errno.ELOOP else "bad_path") from None
            except ValueError:
                raise Refused("bad_path") from None
            if stat.S_ISLNK(info.st_mode):
                raise Refused("link")
            current.append(name)
            not_folder = not stat.S_ISDIR(info.st_mode)
        if trailing and not_folder:
            raise Refused("bad_path")
        return Path("/" + "/".join(current)), info

    def _inside(self, path: Path, roots: Sequence[Path], kind: str,
                exact: bool = False) -> tuple[Path, os.stat_result]:
        roots = _roots_ok(roots)
        if exact:
            real, info = self._exact(path, roots)
        else:
            real, info = self._walk(_path_text(path), must_exist=True)
        if self.lexically_guarded(str(real)):
            raise Refused("guarded")
        inside = False
        for root in roots if not exact else ():
            try:
                resolved_root = self.resolve(root)
            except Refused:
                continue
            if real.parts[:len(resolved_root.parts)] == resolved_root.parts:     # exact names: see the report
                inside = True
                break
        if not inside and not exact:
            raise Refused("outside_roots")
        if info is None:
            info = self._final_lstat(list(real.parts[1:]), True)
        if kind == "file" and not stat.S_ISREG(info.st_mode):
            raise Refused("not_regular")
        if exact and kind == "file" and info.st_nlink > 1:     # a second name (a hard link): not exactly this file
            raise Refused("link")
        if kind == "folder" and not stat.S_ISDIR(info.st_mode):
            raise Refused("not_a_folder")
        return real, info

    def read(self, path: Path, roots: Sequence[Path], *, exact: bool = False) -> bytes:
        """At most MAX_READ bytes of a regular file that resolves under one of the roots. No file object leaves.

        With `exact`, the path must lie as text under a root, and below the root no link is followed: a link at any
        name, or one that appears before the open, is `Refused("link")`. So is a regular file with more than one name
        (a hard link, `st_nlink > 1` in the walk's last `lstat`), decided before anything is opened.
        What this does not close: a second name made between that `lstat` and the open. The descriptor's link count
        is checked again after the open, so no bytes are returned, but the file was opened once."""
        real, info = self._inside(path, roots, "file", exact)
        fd = _open(real, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC | _NOFOLLOW, exact)
        try:
            opened = os.fstat(fd)
            if (opened.st_dev, opened.st_ino) != (info.st_dev, info.st_ino) or not stat.S_ISREG(opened.st_mode):
                raise Refused("not_regular")
            if exact and opened.st_nlink > 1:
                raise Refused("link")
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

    def listdir(self, folder: Path, roots: Sequence[Path], *, exact: bool = False) -> list[str]:
        """The sorted names in a folder that resolves under one of the roots; more than MAX_LIST is refused.
        `exact` as for `read`."""
        real, info = self._inside(folder, roots, "folder", exact)
        fd = _open(real, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC | _NOFOLLOW, exact)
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
        key = _key(path, kernel=True)
        if key and key[0] in _SPECIAL:                # /.vol/... cannot be translated from text
            return "unknown"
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
        if key[:1] == ("users",) and len(key) >= 2:   # /Users/Shared, and other users' homes
            return "user_writable"
        return "other"


# --- the cell's folder and the command runner ------------------------------------------------------------------

def _open_folder(folder: Path) -> int:
    try:
        return os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except OSError as exc:
        if exc.errno in (errno.ELOOP, errno.ENOTDIR):
            raise Refused("not_a_folder") from None
        raise


def _unlock_folder(folder: Path) -> None:
    """A folder the owner cannot read because of its mode (0300, 0000, a strict umask): set 0700 without following a
    link, so that it can be opened. `lchmod` on macOS; on Linux through an O_PATH descriptor."""
    info = os.lstat(folder)
    if not stat.S_ISDIR(info.st_mode):
        raise Refused("not_a_folder")
    if os.chmod in os.supports_follow_symlinks:
        os.chmod(folder, 0o700, follow_symlinks=False)          # changes a link itself, never what it points to
        return
    o_path = getattr(os, "O_PATH", None)
    if o_path is None or not os.path.isdir("/proc/self/fd"):
        raise Refused("not_a_folder")
    fd = _open_path(folder, o_path)
    try:
        os.chmod(f"/proc/self/fd/{fd}", 0o700)
    finally:
        os.close(fd)


def _open_path(folder: Path, o_path: int) -> int:
    try:
        return os.open(folder, o_path | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except OSError as exc:
        if exc.errno in (errno.ELOOP, errno.ENOTDIR):
            raise Refused("not_a_folder") from None
        raise


def _make_private(folder: Path, created: bool) -> None:
    """Narrow a folder to 0700 through a descriptor opened without following a link; never by path. A folder that
    cannot be opened for its mode is first set 0700 without following a link."""
    try:
        fd = _open_folder(folder)
    except PermissionError:
        _unlock_folder(folder)
        fd = _open_folder(folder)
    try:
        info = os.fstat(fd)
        if not stat.S_ISDIR(info.st_mode):
            raise Refused("not_a_folder")
        if created or stat.S_IMODE(info.st_mode) & ~0o700:
            os.fchmod(fd, 0o700)
    finally:
        os.close(fd)


def cell_folder(home: Home) -> Path:
    """<home>/sense, created 0700 (and the home 0700) if missing; an existing one must be a real folder, made 0700."""
    try:
        home.root.mkdir(mode=0o700, parents=True)
        _make_private(home.root, True)
    except FileExistsError:
        pass
    folder = home.root / "sense"
    try:
        folder.mkdir(mode=0o700)
        created = True
    except FileExistsError:
        created = False
    _make_private(folder, created)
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
    if not isinstance(name, str) or name not in TOOLS:
        raise Refused("unknown_tool")
    if not isinstance(args, (list, tuple)) or not all(isinstance(a, str) for a in args):
        raise Refused("bad_arguments")
    if env is not None and (not isinstance(env, Mapping)
                            or not all(isinstance(k, str) and isinstance(v, str) for k, v in env.items())):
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
