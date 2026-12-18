"""What keeps the cell harmless: the only function that opens files and the only function that starts commands.

Nothing inside a folder the system guards is opened, listed or asked for its metadata. `resolve` decides from a
path's text before each file-system call, because a run from a terminal holding Full Disk Access could not show a
guarded touch: only this refusal, tested directly, proves the rule.
"""

from __future__ import annotations

import fcntl
import os
import posixpath
import re
import stat
import subprocess
from pathlib import Path
from typing import BinaryIO, Mapping, Sequence

from ..home import Home

MAX_READ = 1 << 20
MAX_HOPS = 40
GUARDED = ("Desktop", "Documents", "Downloads", "Library/Mail", "Library/Messages", "Library/Safari",
           "Library/Mobile Documents", "Library/CloudStorage", "Library/Containers", "Library/Group Containers",
           "Library/Application Support/AddressBook", "Library/Calendars", "Pictures", "Movies", "Music")
VOLUMES = "/Volumes"            # anything under it is guarded as well
TOOLS = {"lsof": "/usr/sbin/lsof", "last": "/usr/bin/last", "launchctl": "/bin/launchctl"}
LAUNCHCTL_VERBS = ("bootstrap", "bootout", "print")

_DATA = "/system/volumes/data"
_PRIVATE = ("/tmp", "/var", "/etc")
_SYSTEM = ("/system", "/usr", "/bin", "/sbin", "/library/apple")
_PACKAGES = ("/opt/homebrew", "/usr/local", "/nix")
_TEMPORARY = ("/private/tmp", "/private/var/folders", "/private/var/tmp")


class Refused(Exception):
    """The cell will not touch this path or start this command."""


def _under(path: str, prefix: str) -> bool:
    """path is prefix or below it; both already folded to one case."""
    return path == prefix or path.startswith(prefix.rstrip("/") + "/")


def canonical_hint(path: str) -> str:
    """A claimed path made comparable with a kernel-reported one, without touching the file."""
    text = re.sub(r"^/+", "/", posixpath.normpath(path)) if path else path
    if _under(text.casefold(), _DATA):
        text = text[len(_DATA):] or "/"
    for prefix in _PRIVATE:
        if _under(text.casefold(), prefix):
            text = "/private" + text
            break
    return text


def _folded(path: str) -> str:
    return canonical_hint(path).casefold()


def lexically_guarded(path: str, home_dir: Path) -> bool:
    """True when the path's text names a guarded folder or something below it. Makes no file-system call."""
    text = _folded(path)
    if text.startswith(VOLUMES.casefold() + "/"):
        return True
    home = _folded(os.fspath(home_dir))
    return any(_under(text, f"{home}/{rel.casefold()}") for rel in GUARDED)


def _check(prefix: str, home_dir: Path) -> None:
    if lexically_guarded(prefix, home_dir):
        raise Refused("inside a guarded folder")


def resolve(path: Path, home_dir: Path) -> Path:
    """Follow symbolic links one component at a time, refusing before any call that would touch a guarded folder.

    A component that does not exist ends the walk; the rest is joined by text, still checked. Never calls
    os.path.realpath.
    """
    text = os.fspath(path)
    if not text.startswith("/"):
        raise Refused("not an absolute path")
    _check(text, home_dir)
    pending = [part for part in reversed(text.split("/")) if part]
    current = "/"
    hops = 0
    missing = False
    while pending:
        part = pending.pop()
        if part == ".":
            continue
        if part == "..":
            current = posixpath.dirname(current)
            continue
        candidate = posixpath.join(current, part)
        _check(candidate, home_dir)
        if missing:
            current = candidate
            continue
        try:
            info = os.lstat(candidate)
        except (FileNotFoundError, NotADirectoryError):
            missing = True
            current = candidate
            continue
        except OSError as exc:
            raise Refused(f"cannot resolve: {exc.strerror or exc}") from None
        if not stat.S_ISLNK(info.st_mode):
            current = candidate
            continue
        hops += 1
        if hops > MAX_HOPS:
            raise Refused("too many symbolic links")
        try:
            target = os.readlink(candidate)
        except OSError as exc:
            raise Refused(f"cannot resolve: {exc.strerror or exc}") from None
        if target.startswith("/"):
            current = "/"
        pending.extend(p for p in reversed(target.split("/")) if p)
    return Path(current)


def is_guarded(path: Path, home_dir: Path) -> bool:
    """True when the path names a guarded folder, or leads into one, or cannot be resolved safely."""
    if lexically_guarded(os.fspath(path), home_dir):
        return True
    try:
        resolve(path, home_dir)
    except Refused:
        return True
    return False


def open_allowed(path: Path, roots: Sequence[Path], home_dir: Path) -> BinaryIO:
    """Open a regular file of at most MAX_READ bytes for reading, only when it resolves under one of the roots."""
    real = resolve(path, home_dir)
    inside = False
    for root in roots:
        try:
            resolved_root = resolve(root, home_dir)
        except Refused:
            continue
        if real.is_relative_to(resolved_root):
            inside = True
            break
    if not inside:
        raise Refused("outside the allowed roots")
    fd = os.open(real, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise Refused("not a regular file")
        if info.st_size > MAX_READ:
            raise Refused("larger than the read limit")
        fcntl.fcntl(fd, fcntl.F_SETFL, fcntl.fcntl(fd, fcntl.F_GETFL) & ~os.O_NONBLOCK)
        return os.fdopen(fd, "rb")
    except BaseException:
        os.close(fd)
        raise


def location_class(path: str | None, home_dir: Path) -> str:
    """Where a kernel-reported path lies, as one of model.LOCATIONS; a hint, never a class."""
    if path is None:
        return "other"
    text = _folded(path)
    home = _folded(os.fspath(home_dir))
    if _under(text, home + "/downloads"):
        return "downloads"
    if _under(text, home + "/applications"):
        return "applications"
    if _under(text, home):
        return "user_writable"
    if any(_under(text, p) for p in _PACKAGES):
        return "package_store"
    if any(_under(text, p) for p in _SYSTEM):
        return "system"
    if _under(text, "/applications"):
        return "applications"
    if any(_under(text, p) for p in _TEMPORARY):
        return "temporary"
    if _under(text, "/users/shared"):
        return "user_writable"
    return "other"


def cell_folder(home: Home) -> Path:
    """<home>/sense, created 0700 (and the home 0700) if missing."""
    folder = home.root / "sense"
    for path in (home.root, folder):
        try:
            path.mkdir(mode=0o700, parents=True)
        except FileExistsError:
            continue
        os.chmod(path, 0o700)
    return folder


def run_tool(name: str, args: Sequence[str], *, env: Mapping[str, str] | None = None,
             timeout: int = 20) -> tuple[int, bytes]:
    """Run one of three known tools by absolute path, without a shell. A timeout or start failure is (-1, b"")."""
    if name not in TOOLS:
        raise Refused(f"unknown tool {name!r}")
    argv = list(args)
    if not all(isinstance(a, str) for a in argv):
        raise Refused("arguments must be text")
    if name == "launchctl" and (len(argv) < 2 or argv[0] not in LAUNCHCTL_VERBS or not argv[1].startswith("gui/")):
        raise Refused("launchctl is used only to bootstrap, boot out or print a gui/ domain")
    try:
        done = subprocess.run([TOOLS[name], *argv], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, env=dict(env) if env is not None else None, timeout=timeout,
                              check=False)
    except (subprocess.TimeoutExpired, OSError):
        return -1, b""
    return done.returncode, done.stdout
