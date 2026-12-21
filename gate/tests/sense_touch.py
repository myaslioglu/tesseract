"""The "not touched" recorder and its inode oracle, shared by the sense tests.

"Not touched" is judged by inode, never by the code under test, so no spelling of a path can hide a touch.

- `guarded_ids(folders)`: before the calls, with unwrapped functions, the set G of `(st_dev, st_ino)` of each
  stand-in guarded folder itself and of everything beneath it.
- `record(monkeypatch, seen, ids=None)`: wraps `os.lstat`, `os.stat`, `os.readlink`, `os.open`, `os.scandir`,
  `os.listdir`, `os.access`, the builtin `open` (recorded as "builtins.open") and `io.open` (recorded as "io.open",
  which `Path.read_bytes` and friends use), so that each call appends `(name, path)` to `seen` (`path` is None for a
  call on a descriptor). Each wrapper wraps the function installed at the time `record` is called, so a test can put
  its own wrapper on top and have it run first. `monkeypatch.undo()` stops the recording.
  With `ids`, every call is also judged at the moment it is made: just before the real function runs, the three rules
  below are applied, and a touch is appended to the list `record` returns. A call that the kernel then refuses with
  ELOOP depends on how the call refuses links:
  - a call that refuses a link at any name (a `/.nofollow` path, an `os.open` with `O_NOFOLLOW_ANY`) stopped at the
    first link on its path: it is a touch exactly when the folder that holds that link is in G (the kernel looked
    inside it), whatever the rules said;
  - any other call (`O_NOFOLLOW`, a link loop) followed the earlier links and refused at the last name: it is a touch
    when the folder that holds the last name, links followed, is in G, or when the folder holding the first link is.
  A call that fails with any other error keeps the judgment made before it ran.
  Use this when the test swaps folders while the code runs; judged afterwards, the swap may be gone.
- `touches(seen, ids)`: afterwards, with unwrapped functions, the recorded calls that touched G.

A call on a path is a touch when
  - the path's own identity without following a final link (`lstat`) is in G; or
  - the call follows a final link (`stat`, `open`, `scandir`, `listdir`, `access`, the builtin and `io` open) and the
    path's identity with links followed is in G; or
  - the deepest existing folder above the path's last name, links followed, is in G (a missing name inside a guarded
    folder).

A test must also check that `seen` holds calls on the unguarded part of the walk: a recorder that records nothing
proves nothing.
"""

from __future__ import annotations

import builtins
import errno
import io
import os
import stat

RECORDED = ("lstat", "stat", "readlink", "open", "scandir", "listdir", "access")
FOLLOWING = ("stat", "open", "scandir", "listdir", "access", "builtins.open", "io.open")
REAL = {name: getattr(os, name) for name in RECORDED}
REAL_OPEN = builtins.open


def guarded_ids(folders) -> set[tuple[int, int]]:
    ids = set()
    for folder in folders:
        st = REAL["lstat"](folder)
        ids.add((st.st_dev, st.st_ino))
        for dirpath, dirnames, filenames in os.walk(folder):
            for name in dirnames + filenames:
                st = REAL["lstat"](os.path.join(dirpath, name))
                ids.add((st.st_dev, st.st_ino))
    return ids


def _ident(fn, path):
    try:
        st = fn(path)
    except (OSError, ValueError, TypeError):
        return None
    return (st.st_dev, st.st_ino)


def _deepest_existing_parent(path: str):
    folder = os.path.dirname(path)
    while True:
        ident = _ident(REAL["stat"], folder)
        if ident is not None or folder in ("/", ""):
            return ident
        folder = os.path.dirname(folder)


def is_touch(name: str, path: str | None, ids) -> bool:
    """The three rules, applied now, to one call."""
    if path is None:
        return False
    return (_ident(REAL["lstat"], path) in ids
            or (name in FOLLOWING and _ident(REAL["stat"], path) in ids)
            or _deepest_existing_parent(path) in ids)


def first_link_folder(path: str):
    """The identity of the folder that holds the first link on the path, or None when no link is found.
    A leading `/.nofollow` is the kernel's spelling, not a folder on the path."""
    if path.startswith("/.nofollow/"):
        path = path[len("/.nofollow"):]
    path = os.path.join(os.getcwd(), path)
    current = ""
    for name in path.split("/"):
        if not name or name == ".":
            continue
        candidate = (current or "") + "/" + name
        try:
            st = REAL["lstat"](candidate)
        except (OSError, ValueError):
            return None
        if stat.S_ISLNK(st.st_mode):
            return _ident(REAL["lstat"], current or "/")
        current = candidate
    return None


def _path_text(path) -> str | None:
    if isinstance(path, int):
        return None
    try:
        return os.fsdecode(path)
    except TypeError:
        return None


_NOFOLLOW_ANY = getattr(os, "O_NOFOLLOW_ANY", 0)


def _refuses_any_link(name: str, text: str, args, kwargs) -> bool:
    if text.startswith("/.nofollow/"):
        return True
    flags = args[0] if args else kwargs.get("flags", 0)
    return name == "open" and bool(_NOFOLLOW_ANY) and isinstance(flags, int) and bool(flags & _NOFOLLOW_ANY)


def _wrap(name: str, real, seen: list, ids, at_call: list):
    def wrapper(path, *args, **kwargs):
        text = _path_text(path)
        seen.append((name, text))
        hit = ids is not None and is_touch(name, text, ids)
        try:
            return real(path, *args, **kwargs)
        except OSError as exc:
            if exc.errno == errno.ELOOP and ids is not None and text is not None:
                looked_inside = first_link_folder(text) in ids
                if _refuses_any_link(name, text, args, kwargs):
                    hit = looked_inside
                else:
                    folder = os.path.dirname(os.path.join(os.getcwd(), text))
                    hit = looked_inside or _ident(REAL["stat"], folder) in ids
            raise
        finally:
            if hit:
                at_call.append((name, text))
    return wrapper


def record(monkeypatch, seen: list, ids=None) -> list[tuple[str, str]]:
    at_call: list[tuple[str, str]] = []
    for name in RECORDED:
        monkeypatch.setattr(os, name, _wrap(name, getattr(os, name), seen, ids, at_call))
    monkeypatch.setattr(builtins, "open", _wrap("builtins.open", builtins.open, seen, ids, at_call))
    monkeypatch.setattr(io, "open", _wrap("io.open", io.open, seen, ids, at_call))
    return at_call


def touches(seen, ids) -> list[tuple[str, str]]:
    return [(name, path) for name, path in seen if is_touch(name, path, ids)]
