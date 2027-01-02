"""The cell's value types and the closed name sets every organ and rule speaks in."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass

CLASSES = ("platform", "team", "local", "unsigned", "unknown")
LOCATIONS = ("system", "applications", "package_store", "downloads", "temporary", "user_writable", "volume", "other",
             "unknown")
EVENT_KINDS = ("exec_start", "exec_end", "connection", "startup_item", "signin", "gate_file", "organ_failure", "gap",
               "clock_back", "clock_set", "pace")
FACTS = ("new_identity", "new_code", "user_writable_start", "new_destination", "startup_new", "startup_changed",
         "startup_unreadable", "started_by_startup", "new_signin_source", "gate_file_changed")
SCRIPT_HOW = ("identifier", "name")
MAX_TEXT = 4096         # characters kept of a subject and of each text value; the head is kept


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
        """Decision 3. A name the class needs and the kernel did not give falls back to the execution, never wider."""
        if self.cls == "platform":
            if self.identifier:
                return f"program:platform:{self.identifier}"
        elif self.cls == "team":
            if self.signer and self.identifier:
                return f"program:team:{self.signer}:{self.identifier}"
        elif self.cls in ("local", "unsigned"):
            if self.cdhash:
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


def _text(value: str, what: str) -> str:
    """Stored text: cut to MAX_TEXT characters (a process chooses its own arguments; one long claimed path must
    neither fill the record nor fail an organ's poll), then required to be UTF-8."""
    return _utf8(value[:MAX_TEXT], what)


def _utf8(value: str, what: str) -> str:
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise ValueError(f"{what} is not UTF-8 text") from None
    return value


def _check_value(name: str, value: object) -> object:
    if isinstance(value, str):
        return _text(value, f"attribute {name!r}")
    if value is None or isinstance(value, int):        # bool is an int
        return value
    if isinstance(value, list) and all(isinstance(item, str) for item in value):
        return [_text(item, f"attribute {name!r}") for item in value]
    raise ValueError(f"attribute {name!r} must be str, int, bool, None or a list of str")


class Attrs(Mapping):
    """An event's attributes: a read-only copy that can still be copied, pickled and compared with a dict."""

    def __init__(self, values: Mapping[str, object]) -> None:
        self._values = dict(values)

    def __getitem__(self, key: str) -> object:
        return self._values[key]

    def __iter__(self) -> Iterator[str]:
        return iter(self._values)

    def __len__(self) -> int:
        return len(self._values)

    def __repr__(self) -> str:
        return f"Attrs({self._values!r})"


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
        object.__setattr__(self, "subject", _text(self.subject, "subject"))
        if not isinstance(self.attrs, Mapping):
            raise ValueError("attrs must be a mapping")
        attrs = {}
        for name, value in self.attrs.items():
            if not isinstance(name, str):
                raise ValueError("attribute names must be str")
            attrs[_utf8(name, "an attribute name")] = _check_value(name, value)
        object.__setattr__(self, "attrs", Attrs(attrs))
