"""The self organ: the gate's own files and its installed code. The cell guards itself first.

Each watched file's value is the SHA-256 of its bytes, read through the guard, or `unreadable:<why>`. The installed
package is one entry, `package`, so an upgrade is one change. The cell's own folder, `<home>/sense/`, is never
looked into.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from pathlib import Path

from tesseract_gate import release
from tesseract_gate.home import Home
from tesseract_gate.sense import safety
from tesseract_gate.sense.model import Event

ORGAN = "organ:self"
PACKAGE = "package"
_FOLDERS = ("keys", "trust/certs")


def _name(text: str) -> str:
    """A listed name as storable text: bytes that are not UTF-8 become escapes."""
    return text.encode("utf-8", "surrogateescape").decode("utf-8", "backslashreplace")


def _exists(guard: safety.Guard, path: Path) -> bool | None:
    """True or False from the guard; None when the guard refuses for a reason other than missing."""
    try:
        guard.resolve(path, must_exist=True)
    except safety.Refused as refused:
        return False if refused.reason == "missing" else None
    return True


def _scan(home: Home, guard: safety.Guard) -> tuple[dict[str, Path], list[str]]:
    """The watched files, and the folders (as name prefixes) that could not be listed."""
    trust = _exists(guard, home.trust)
    if trust is False:
        return {}, []
    if trust is None:
        return {}, [""]
    found: dict[str, Path] = {}
    failed: list[str] = []
    for name, path in (("config.toml", home.config_file), ("trust/root.json", home.pin_file)):
        if _exists(guard, path) is not False:
            found[name] = path
    for rel in _FOLDERS:
        folder = home.root / rel
        try:
            names = guard.listdir(folder, [home.root])
        except safety.Refused as refused:
            if refused.reason != "missing":
                failed.append(f"{rel}/")
            continue
        except OSError:
            failed.append(f"{rel}/")
            continue
        for item in names:
            found[f"{rel}/{_name(item)}"] = folder / item
    return found, failed


def watched(home: Home, guard: safety.Guard) -> dict[str, Path]:
    """Relative name to path for config.toml, every name under keys/, trust/root.json, every name under trust/certs/."""
    return _scan(home, guard)[0]


def _value(guard: safety.Guard, path: Path, roots: list[Path]) -> str:
    try:
        return hashlib.sha256(guard.read(path, roots)).hexdigest()
    except safety.Refused as refused:
        return f"unreadable:{refused.reason}"
    except OSError:
        return "unreadable:io"


class SelfOrgan:
    """Reports each new, changed or removed gate file once; the first poll with nothing known is a baseline."""

    def __init__(self, home: Home, guard: safety.Guard, previous: Mapping[str, str],
                 package_root: Path | None = None) -> None:
        self._home = home
        self._guard = guard
        self._known = dict(previous)
        self._baseline = not previous
        self._package_root = package_root if package_root is not None else Path(release.__file__).parent

    def _package(self) -> str:
        if self._guard.is_guarded(self._package_root):
            return "unreadable:guarded"
        try:
            return release.code_digest(release.installed_files())
        except (OSError, ValueError):
            return "unreadable:io"

    def poll(self, now: int) -> list[Event]:
        paths, failed = _scan(self._home, self._guard)
        current = {name: _value(self._guard, path, [self._home.root]) for name, path in paths.items()}
        events = [Event(now, "organ_failure", ORGAN, {"why": "a gate folder could not be listed"}) for _ in failed]
        for prefix in failed:
            for name, value in self._known.items():
                if name != PACKAGE and name.startswith(prefix):
                    current[name] = value
        current[PACKAGE] = self._package()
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
        return dict(self._known)
