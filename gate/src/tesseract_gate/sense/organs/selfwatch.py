"""The self organ: the gate's own files and its installed code. The cell guards itself first.

Each watched file's value is the SHA-256 of its bytes, or `unreadable:<why>`. Every file and folder is read and listed
with the guard's `exact=True` under the gate home, so a link is never followed: a planted link cannot lead the
organ into the cell's own record (`<home>/sense/`, never looked into) or anywhere else. The installed package is one
entry, `package`, whose digest is built the way `release` builds it, but through the guard and within bounds; an
upgrade is one change. A file of the package that cannot be read (a link, a second name, a FIFO, too large) goes into
the digest as `unreadable:<why>`, and the value is then `unreadable:<why>:<digest>`, with `<why>` the reason of the
first such file in sorted order of the names: the owner sees that the package cannot be read in full, and the other
files stay watched. A fully readable package's value is the plain digest. When the package as a whole cannot be
walked the value is `unreadable:guarded`, `unreadable:too_large`, `unreadable:<reason>` or `unreadable:io`.

The first poll of a first start is a baseline: it tells nothing. From then on the snapshot holds one row of its own, so
an empty snapshot means a first start, and not a record that had to skip the only row because it could not read it. A
file whose row was skipped is new to the next start, and is told.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from pathlib import Path

from tesseract_gate.home import Home
from tesseract_gate.release import code_digest
from tesseract_gate.sense import safety
from tesseract_gate.sense.model import Event

ORGAN = "organ:self"
BASELINE = "(baseline)"                  # the snapshot's own row, no watched name: a baseline was taken
PACKAGE = "package"
PACKAGE_NAME = "tesseract_gate"          # release.PACKAGE: the prefix of every name in the digest
PACKAGE_MAX_NAMES = 2000          # files and folders together
PACKAGE_MAX_DEPTH = 8
_DEFAULT_PACKAGE = Path(__file__).parents[2]        # organs -> sense -> tesseract_gate


class _TooLarge(Exception):
    pass


def _name(text: str) -> str:
    """A listed name as storable text: bytes that are not UTF-8, and any other lone surrogate, become escapes."""
    try:
        return text.encode("utf-8", "surrogateescape").decode("utf-8", "backslashreplace")
    except UnicodeEncodeError:
        return text.encode("utf-8", "backslashreplace").decode("utf-8")


def _why(error: Exception) -> str:
    return error.reason if isinstance(error, safety.Refused) else "io"


def _scan(home: Home, guard: safety.Guard) -> tuple[dict[str, tuple[Path, list[Path]]], list[tuple[str, str]]]:
    """Each watched name with its path and its root, and the folders that could not be listed, with the reason.

    `config.toml` and `trust/root.json` are always named; a missing one has no value. A folder that does not exist
    has no names. Every file is read and every folder listed with the single root `[home.root]`: the guard
    follows no link below the root, so a link at `keys`, `trust`, `certs` or any watched name is refused, also one
    swapped in between the listing and the read. (A narrower root would itself be resolved, links followed.)
    """
    found: dict[str, tuple[Path, list[Path]]] = {
        "config.toml": (home.config_file, [home.root]),
        "trust/root.json": (home.pin_file, [home.root]),
    }
    failed: list[tuple[str, str]] = []
    names, why = _listed(home, guard, home.keys)
    if why is not None:
        failed.append(("keys", why))
    found |= {f"keys/{_name(item)}": (home.keys / item, [home.root]) for item in names}
    found |= {name: (path, [home.root]) for name, path in _certificates(home, guard, failed).items()}
    return found, failed


def _listed(home: Home, guard: safety.Guard, folder: Path) -> tuple[list[str], str | None]:
    """The names in a folder, and why it could not be listed. A folder that does not exist has no names."""
    try:
        return guard.listdir(folder, [home.root], exact=True), None
    except (safety.Refused, OSError) as error:
        return [], None if _why(error) == "missing" else _why(error)


def _certificates(home: Home, guard: safety.Guard, failed: list[tuple[str, str]]) -> dict[str, Path]:
    """The core keeps the certificates of each key in a folder of its own, `trust/certs/<key id>/<serial>.json`. So the
    names in every such folder are watched, and of `trust/certs` itself whatever is no folder: a file, or a link that is
    not followed. The names of all these folders together are bounded as the package's: past PACKAGE_MAX_NAMES no
    certificate is looked at, and what was known of them stays known."""
    found: dict[str, Path] = {}
    keys, why = _listed(home, guard, home.certs)
    names = len(keys)
    for key in keys:
        if names > PACKAGE_MAX_NAMES:
            break
        rel, folder = f"trust/certs/{_name(key)}", home.certs / key
        serials, refused = _listed(home, guard, folder)
        if refused in ("not_a_folder", "link"):
            found[rel] = folder
        elif refused is not None:
            failed.append((rel, refused))
        names += len(serials)
        found |= {f"{rel}/{_name(serial)}": folder / serial for serial in serials}
    if names > PACKAGE_MAX_NAMES:
        found, why = {}, "too_large"
    if why is not None:
        failed.append(("trust/certs", why))
    return found


def watched(home: Home, guard: safety.Guard) -> dict[str, Path]:
    """Relative name to path for config.toml, every name under keys/, trust/root.json, and every certificate under
    trust/certs/, one folder deeper."""
    return {name: path for name, (path, _) in _scan(home, guard)[0].items()}


def _value(guard: safety.Guard, path: Path, roots: list[Path]) -> str | None:
    """The SHA-256 of the file, `unreadable:<why>`, or None when there is no such file."""
    try:
        return hashlib.sha256(guard.read(path, roots, exact=True)).hexdigest()
    except (safety.Refused, OSError) as error:
        return None if _why(error) == "missing" else f"unreadable:{_why(error)}"


def _walk_package(guard: safety.Guard, root: Path, rel: tuple[str, ...], files: dict[str, str],
                  seen: list[int]) -> None:
    """Add `tesseract_gate/<relative path>` -> SHA-256 (or `unreadable:<why>`) for the files below `rel`, as
    release.installed_files does, without `__pycache__` folders and `.pyc` files. Every name listed, file or folder,
    counts against PACKAGE_MAX_NAMES before it is visited, and a folder deeper than PACKAGE_MAX_DEPTH is not walked:
    past either bound it raises _TooLarge."""
    folder = root.joinpath(*rel)
    items = guard.listdir(folder, [root], exact=True)
    seen[0] += len(items)
    if seen[0] > PACKAGE_MAX_NAMES or (items and len(rel) > PACKAGE_MAX_DEPTH):
        raise _TooLarge
    for item in items:
        if item == "__pycache__" or item.endswith(".pyc"):
            continue
        parts = rel + (item,)
        name = "/".join((PACKAGE_NAME,) + tuple(_name(p) for p in parts))
        try:
            files[name] = hashlib.sha256(guard.read(folder / item, [root], exact=True)).hexdigest()
        except (safety.Refused, OSError) as error:
            if _why(error) != "not_regular":
                files[name] = f"unreadable:{_why(error)}"
            else:
                try:
                    _walk_package(guard, root, parts, files, seen)
                except (safety.Refused, OSError) as inner:
                    why = _why(inner)
                    files[name] = "unreadable:not_regular" if why == "not_a_folder" else f"unreadable:{why}"


def package_value(guard: safety.Guard, package_root: Path | None = None) -> str:
    """The package's value, exactly as the organ stores it under `package` (its forms are in the module's docstring).
    Without a root it is the installed package's. Never raises."""
    root = package_root if package_root is not None else _DEFAULT_PACKAGE
    try:
        if guard.is_guarded(root):
            return "unreadable:guarded"
        files: dict[str, str] = {}
        _walk_package(guard, root, (), files, [0])
        digest = code_digest(files)
        unreadable = sorted(name for name, value in files.items() if value.startswith("unreadable:"))
        if not unreadable:
            return digest
        why = files[unreadable[0]].split(":", 1)[1]
        return f"unreadable:{why}:{digest}"
    except _TooLarge:
        return "unreadable:too_large"
    except safety.Refused as refused:
        return f"unreadable:{refused.reason}"
    except Exception:                   # nothing leaves poll: an organ never raises into the loop
        return "unreadable:io"


class SelfOrgan:
    """Reports each new, changed or removed gate file once; the first poll after an empty snapshot is a baseline. A
    snapshot from before it had a row of its own is read as it was then."""

    def __init__(self, home: Home, guard: safety.Guard, previous: Mapping[str, str],
                 package_root: Path | None = None) -> None:
        self._home = home
        self._guard = guard
        self._known = {name: value for name, value in previous.items() if name != BASELINE}
        self._baseline = not previous
        self._package_root = package_root

    def poll(self, now: int) -> list[Event]:
        found, failed = _scan(self._home, self._guard)
        current = {}
        for name, (path, roots) in found.items():
            value = _value(self._guard, path, roots)
            if value is not None:
                current[name] = value
        events = [Event(now, "organ_failure", ORGAN, {"why": f"cannot list {rel}: {why}"}) for rel, why in failed]
        links = [name for name, value in current.items() if value == "unreadable:link"]        # not looked behind
        for rel in [rel for rel, _ in failed] + links:
            for name, value in self._known.items():
                if name.startswith(f"{rel}/"):
                    current[name] = value
        current[PACKAGE] = package_value(self._guard, self._package_root)
        if not self._baseline:
            for name in sorted(set(self._known) | set(current)):
                before, after = self._known.get(name), current.get(name)
                if before == after:
                    continue
                change = "new" if before is None else "removed" if after is None else "changed"
                events.append(Event(now, "gate_file", f"gatefile:{name}", {"change": change}))
        self._baseline = False
        self._known = current
        return events

    def snapshot(self) -> dict[str, str]:
        """Empty until the baseline is taken, also when it is saved before the first poll."""
        return {} if self._baseline else {BASELINE: "taken", **self._known}
