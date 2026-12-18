"""The cell's value types and the closed name sets every organ and rule speaks in."""

from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import Mapping

CLASSES = ("platform", "team", "local", "unsigned", "unknown")
LOCATIONS = ("system", "applications", "package_store", "downloads", "temporary", "user_writable", "other")
EVENT_KINDS = ("exec_start", "exec_end", "connection", "startup_item", "signin", "gate_file", "organ_failure", "gap",
               "clock_back")
FACTS = ("new_identity", "new_code", "user_writable_start", "new_destination", "startup_new", "startup_changed",
         "started_by_startup", "new_signin_source", "gate_file_changed")
SCRIPT_HOW = ("identifier", "name")


@dataclass(frozen=True)
class ExecKey:
    """One program in one process: the pid, its start time in microseconds and the kernel's exec generation."""
    pid: int
    start_us: int
    gen: int

    def __str__(self) -> str:
        return f"{self.pid}.{self.start_us}.{self.gen}"


@dataclass(frozen=True)
class Identity:
    """A program's class and the kernel's names for it. For local and unsigned code the identifier is a hint."""
    cls: str
    signer: str | None
    identifier: str | None
    cdhash: str | None

    def __post_init__(self) -> None:
        if self.cls not in CLASSES:
            raise ValueError(f"unknown class {self.cls!r}")

    @classmethod
    def unknown(cls) -> Identity:
        return cls("unknown", None, None, None)

    def subject(self, exec_key: ExecKey) -> str:
        if self.cls == "platform" and self.identifier:
            return f"program:platform:{self.identifier}"
        if self.cls == "team" and self.signer and self.identifier:
            return f"program:team:{self.signer}:{self.identifier}"
        if self.cls != "unknown" and self.cdhash:
            return f"program:code:{self.cdhash}"
        return f"program:exec:{exec_key}"


@dataclass(frozen=True)
class ScriptRef:
    """A script an interpreter runs: its claimed path, its content hash where it could be read, how it was found."""
    path: str
    sha256: str | None
    how: str

    def __post_init__(self) -> None:
        if self.how not in SCRIPT_HOW:
            raise ValueError(f"unknown script recognition {self.how!r}")

    def subject(self) -> str:
        return f"script:sha256:{self.sha256}" if self.sha256 else f"script:path:{self.path}"


def _check_value(name: str, value: object) -> object:
    if value is None or isinstance(value, (str, int)):        # bool is an int
        return value
    if isinstance(value, list) and all(isinstance(item, str) for item in value):
        return list(value)
    raise ValueError(f"attribute {name!r} must be str, int, bool, None or a list of str")


@dataclass(frozen=True)
class Event:
    """One thing an organ saw. Its attributes are flat: str, int, bool, None and lists of str."""
    ts: int
    kind: str
    subject: str
    attrs: Mapping[str, object]

    def __post_init__(self) -> None:
        if not isinstance(self.ts, int) or isinstance(self.ts, bool):
            raise ValueError("ts must be an int")
        if self.kind not in EVENT_KINDS:
            raise ValueError(f"unknown event kind {self.kind!r}")
        if not isinstance(self.subject, str):
            raise ValueError("subject must be a str")
        attrs = {}
        for name, value in self.attrs.items():
            if not isinstance(name, str):
                raise ValueError("attribute names must be str")
            attrs[name] = _check_value(name, value)
        object.__setattr__(self, "attrs", MappingProxyType(attrs))
