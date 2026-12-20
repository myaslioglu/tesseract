"""The "not touched" recorder and its inode oracle, shared by the sense tests.

"Not touched" is judged by inode, never by the code under test, so no spelling of a path can hide a touch.

- `guarded_ids(folders)`: before the calls, with unwrapped functions, the set G of `(st_dev, st_ino)` of each
  stand-in guarded folder itself and of everything beneath it.
- `record(monkeypatch, seen)`: wraps `os.lstat`, `os.stat`, `os.readlink`, `os.open`, `os.scandir` and `os.listdir`
  so that each call appends `(name, path)` to `seen` (`path` is None for a call on a descriptor). `monkeypatch.undo()`
  stops the recording.
- `touches(seen, ids)`: afterwards, with unwrapped functions, the recorded calls that touched G. A call is a touch when
  - the path's own identity without following a final link (`lstat`) is in G; or
  - the call follows a final link (`stat`, `open`, `scandir`, `listdir`) and the path's identity with links followed
    is in G; or
  - the deepest existing folder above the path's last name, links followed, is in G (a missing name inside a guarded
    folder).

A test must also check that `seen` holds calls on the unguarded part of the walk: a recorder that records nothing
proves nothing.
"""

from __future__ import annotations

import os

RECORDED = ("lstat", "stat", "readlink", "open", "scandir", "listdir")
FOLLOWING = ("stat", "open", "scandir", "listdir")
REAL = {name: getattr(os, name) for name in RECORDED}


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


def record(monkeypatch, seen: list) -> None:
    for name in RECORDED:
        def wrapper(path, *args, _real=REAL[name], _name=name, **kwargs):
            seen.append((_name, None if isinstance(path, int) else os.fsdecode(path)))
            return _real(path, *args, **kwargs)
        monkeypatch.setattr(os, name, wrapper)


def _ident(fn, path):
    try:
        st = fn(path)
    except (OSError, ValueError):
        return None
    return (st.st_dev, st.st_ino)


def _deepest_existing_parent(path: str):
    folder = os.path.dirname(path)
    while True:
        ident = _ident(REAL["stat"], folder)
        if ident is not None or folder in ("/", ""):
            return ident
        folder = os.path.dirname(folder)


def touches(seen, ids) -> list[tuple[str, str]]:
    found = []
    for name, path in seen:
        if path is None:
            continue
        if _ident(REAL["lstat"], path) in ids \
                or (name in FOLLOWING and _ident(REAL["stat"], path) in ids) \
                or _deepest_existing_parent(path) in ids:
            found.append((name, path))
    return found
