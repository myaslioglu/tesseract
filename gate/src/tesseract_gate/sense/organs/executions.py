"""The executions organ: one `exec_start` when an execution appears, one `exec_end` when it is gone.

An execution is `(pid, start time, exec generation)`, so an `exec` inside one process is a new execution. For the
owner's own processes it also names the script an interpreter runs (Decision 4), so that a script does not hide behind
its interpreter. Arguments are read once, used to find the script, and dropped: none is kept or put in an event.

The script's path is the process's own claim. Whether it exists is asked through `Guard.resolve` alone, and its bytes
are read only through `Guard.read`, only for a checked file with a script extension under `script_roots`.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping, Sequence
from pathlib import Path

from tesseract_gate.sense import safety
from tesseract_gate.sense.model import Event, ExecKey, Identity, ScriptRef

ORGAN = "organ:executions"

INTERPRETER_IDS = frozenset({
    "com.apple.python3", "com.apple.python2", "com.apple.bash", "com.apple.zsh", "com.apple.sh", "com.apple.dash",
    "com.apple.ksh", "com.apple.tcsh", "com.apple.perl", "com.apple.ruby", "com.apple.osascript", "node",
})
FAMILIES = frozenset({"python", "node", "bash", "sh", "zsh", "dash", "ksh", "tcsh", "fish", "perl", "ruby",
                      "osascript", "php", "lua", "deno", "bun"})
_SHELL_OPTIONS = frozenset({"-o", "-O"})
OPTIONS_WITH_VALUE: Mapping[str, frozenset[str]] = {
    "python": frozenset({"-W", "-X", "-Q"}),
    "bash": _SHELL_OPTIONS, "sh": _SHELL_OPTIONS, "zsh": _SHELL_OPTIONS, "dash": _SHELL_OPTIONS,
    "ksh": _SHELL_OPTIONS,
    "perl": frozenset({"-I", "-M", "-m", "-x"}),
    "ruby": frozenset({"-I", "-r", "-C"}),
    "node": frozenset({"-r", "--require", "--import", "--loader"}),
}
STOP_OPTIONS: frozenset[str] = frozenset({"-c", "-e", "-m", "-p", "--eval", "--print", "-"})
SCRIPT_EXTS = (".py", ".sh", ".bash", ".zsh", ".command", ".js", ".mjs", ".cjs", ".ts", ".rb", ".pl", ".php", ".lua")

_VERSION = re.compile(r"-?[0-9]+(?:\.[0-9]+)*$", re.ASCII)


def interpreter_family(name: str) -> str | None:
    """The interpreter family of an executable name: lower-cased, a trailing version removed."""
    base = _VERSION.sub("", name.lower())
    return base if base in FAMILIES else None


def script_argument(family: str, argv: Sequence[str]) -> str | None:
    """The first argument after the options, or None when inline code or a module stops the search. No file is asked."""
    with_value = OPTIONS_WITH_VALUE.get(family, frozenset())
    index = 1
    while index < len(argv):
        arg = argv[index]
        index += 1
        if arg == "--":
            return argv[index] if index < len(argv) else None
        if not arg.startswith("-") or arg == "-":
            return None if arg in STOP_OPTIONS else arg
        if arg.startswith("--"):
            name, attached = arg.partition("=")[0], "=" in arg
            if name in with_value and not attached:
                index += 1
            elif name in STOP_OPTIONS:
                return None
            continue
        # one dash: a cluster of short options, of which one may take a value (attached or the next argument)
        for at in range(1, len(arg)):
            option = "-" + arg[at]
            if option in with_value:
                if at == len(arg) - 1:
                    index += 1
                break
            if option in STOP_OPTIONS:
                return None
    return None


def script_roots(home_dir: Path) -> list[Path]:
    """The only folders a script is ever opened under."""
    return [home_dir, Path("/private/tmp"), Path("/private/var/folders"), Path("/opt/homebrew"), Path("/usr/local"),
            Path("/Users/Shared")]


def _family(identity: Identity, exe_path: str | None) -> tuple[str | None, str]:
    """By signing identifier for platform and team code, by the executable's name otherwise (Decision 4)."""
    if identity.cls in ("platform", "team"):
        if identity.identifier in INTERPRETER_IDS:
            return interpreter_family(identity.identifier.removeprefix("com.apple.")), "identifier"
        return None, "identifier"
    if not exe_path:
        return None, "name"
    return interpreter_family(exe_path.rsplit("/", 1)[-1]), "name"


def recognise_script(identity: Identity, exe_path: str | None, argv: Sequence[str], cwd: str,
                     guard: safety.Guard) -> tuple[ScriptRef, bool] | None:
    """The script an interpreter runs and whether its file was checked; None when there is none."""
    family, how = _family(identity, exe_path)
    if family is None:
        return None
    claim = script_argument(family, argv)
    if claim is None:
        return None
    candidate = claim if claim.startswith("/") else f"{cwd}/{claim}"     # joined as text, never folded
    try:
        real = guard.resolve(candidate, must_exist=True)
    except safety.Refused as refused:
        if refused.reason == "missing":
            return None
        return ScriptRef(safety.canonical_hint(candidate), None, how), False
    digest = None
    if real.name.lower().endswith(SCRIPT_EXTS):
        try:
            digest = hashlib.sha256(guard.read(real, script_roots(guard.home_dir))).hexdigest()
        except (safety.Refused, OSError):
            digest = None
    return ScriptRef(str(real), digest, how), True


def _pid_of(exec_text: str) -> int | None:
    head = exec_text.split(".", 1)[0]
    return int(head) if head.isascii() and head.isdigit() else None


class ExecutionOrgan:
    """Turns the kernel organ's answers into exec_start and exec_end events."""

    def __init__(self, kernel, guard: safety.Guard, my_uid: int, known: Mapping[str, str]) -> None:
        self._kernel = kernel
        self._guard = guard
        self._my_uid = my_uid
        self._open: dict[str, str] = dict(known)
        self._unseen = set(self._open)                   # from the snapshot and not yet seen by this instance
        self._pids: dict[int, str] = {}
        for exec_text, subject in self._open.items():
            pid = _pid_of(exec_text)
            if pid is not None:
                self._pids[pid] = subject

    def poll(self, now: int) -> list[Event]:
        present: dict[str, ExecKey] = {}
        for pid in self._kernel.list_pids():
            found = self._kernel.key(pid)
            if found is not None:
                present[str(found)] = found
        if not present:                                  # an empty or unreadable list: a failure, not an absence
            return [Event(now, "organ_failure", ORGAN, {"why": "the process list is empty or unreadable"})]

        events: list[Event] = []
        for exec_text in [k for k in self._open if k not in present]:
            subject = self._open.pop(exec_text)
            events.append(Event(now, "exec_end", subject,
                                {"exec": exec_text, "while_down": exec_text in self._unseen}))
            self._unseen.discard(exec_text)
        self._unseen.difference_update(present)

        new = [(text, key) for text, key in present.items() if text not in self._open]
        drafts = [self._identify(key) for _, key in new]
        for (text, key), (subject, _, _) in zip(new, drafts):
            self._open[text] = subject
        self._pids = {key.pid: self._open[text] for text, key in present.items()}
        for (text, key), (subject, attrs, responsible_pid) in zip(new, drafts):
            ppid = attrs["ppid"]
            attrs["parent"] = self._pids.get(ppid) if ppid is not None else None
            attrs["responsible"] = self._pids.get(responsible_pid) if responsible_pid is not None else None
            events.append(Event(now, "exec_start", subject, attrs))
        return events

    def _identify(self, key: ExecKey) -> tuple[str, dict, int | None]:
        kernel = self._kernel
        row = kernel.proc(key.pid)
        identity = kernel.identity(key.pid)
        path = kernel.path(key.pid)
        ppid = row.ppid if row is not None else None
        own = row is not None and row.uid == self._my_uid
        script = None
        responsible_pid = None
        if own:
            responsible_pid = kernel.responsible(key.pid)
            read = kernel.args_cwd(key.pid)
            if read is not None:
                script = recognise_script(identity, path, read[0], read[1], self._guard)
            del read
        attrs = {
            "exec": str(key), "cls": identity.cls, "location": self._guard.location_class(path), "path": path,
            "ppid": ppid, "parent": None, "own": own, "launchd_child": ppid == 1, "responsible": None,
            "script": None, "script_how": None, "script_location": None, "script_checked": False,
        }
        if script is not None:
            ref, checked = script
            attrs.update(script=ref.subject(), script_how=ref.how, script_checked=checked,
                         script_location=self._guard.location_class(ref.path) if checked else "unknown")
        return identity.subject(key), attrs, responsible_pid

    def snapshot(self) -> dict[str, str]:
        """The open executions, for the store."""
        return dict(self._open)

    def subject_of(self, pid: int) -> str | None:
        """The subject of the execution now running as `pid`, for the connection organ."""
        return self._pids.get(pid)
