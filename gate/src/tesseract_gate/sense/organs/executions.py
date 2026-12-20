"""The executions organ: one `exec_start` when an execution appears, one `exec_end` when it is gone.

An execution is `(pid, start time, exec generation)`, so an `exec` inside one process is a new execution. For the
owner's own processes it also names the script an interpreter runs (Decision 4), so that a script does not hide behind
its interpreter. Arguments are read once, used to find the script, and dropped: none is kept or put in an event.

The script's path is the process's own claim, and the one piece of argument text that may be stored. It is stored
only when it is a path: the resolved path of a claim that `Guard.resolve` found, or the claimed text of a script with
a script extension inside a guarded folder. Any other claim is known only by a digest of its text. Bytes are read only
through `Guard.read`, only for a checked file with a script extension under `script_roots`.
"""

from __future__ import annotations

import hashlib
import os
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

from tesseract_gate.sense import safety
from tesseract_gate.sense.model import Event, ExecKey, Identity, ScriptRef

ORGAN = "organ:executions"

# Signing identifiers of platform and team interpreters, probed on macOS 26 unless marked.
INTERPRETER_FAMILY: Mapping[str, str] = MappingProxyType({
    "com.apple.python3": "python",
    "com.apple.python2": "python",          # older macOS; nothing reports it on macOS 26
    "com.apple.bash": "bash",               # also what /bin/sh becomes
    "com.apple.sh": "sh",                   # older macOS; nothing reports it on macOS 26
    "com.apple.zsh": "zsh",
    "com.apple.dash": "dash",
    "com.apple.ksh": "ksh",
    "com.apple.csh": "tcsh",                # /bin/tcsh and /bin/csh, one program
    "com.apple.tcsh": "tcsh",               # from the plan; nothing reports it on macOS 26
    "com.apple.perl": "perl",
    "com.apple.ruby": "ruby",
    "com.apple.osascript": "osascript",
    "node": "node",                         # team code
    "bun": "bun",                           # team code
})
INTERPRETER_IDS = frozenset(INTERPRETER_FAMILY)

FAMILIES = frozenset({"python", "node", "bash", "sh", "zsh", "dash", "ksh", "tcsh", "fish", "perl", "ruby",
                      "osascript", "php", "lua", "deno", "bun"})
_ALIASES = {"csh": "tcsh"}
_VERSION = re.compile(r"-?[0-9]+(?:\.[0-9]+)*$", re.ASCII)

SCRIPT_EXTS = (".py", ".sh", ".bash", ".zsh", ".command", ".js", ".mjs", ".cjs", ".ts", ".rb", ".pl", ".php", ".lua")
SCRIPT_HOW = ("identifier", "name", "unreadable")
CLAIM_HEX = 32


def _f(*names: str) -> frozenset[str]:
    return frozenset(names)


_SHELLS = ("bash", "sh", "zsh", "dash", "ksh")
_HELP = ("--help", "--version")

# Options after which there is no script: inline code, a module, standard input, help or version.
STOP_OPTIONS: Mapping[str, frozenset[str]] = MappingProxyType({
    "python": _f("-c", "-m", "-", "-h", "-?", "--help", "--help-env", "--help-xoptions", "--help-all", "-V",
                 "--version"),
    **{shell: _f("-c", "-s", *_HELP) for shell in _SHELLS},
    "tcsh": _f("-c", "-s", "--", *_HELP),                 # tcsh refuses `--`
    "fish": _f("-c", "--command", "-v", "--version", "-h", "--help", "-"),
    "perl": _f("-e", "-E", "-v", "-V", "-h", "-"),
    "ruby": _f("-e", "-h", "--help", "--version", "--copyright", "-"),
    "node": _f("-e", "--eval", "-p", "--print", "-i", "--interactive", "-h", "--help", "-v", "--version", "--run",
               "-"),
    "deno": _f("-h", "--help", "-V", "--version"),
    "bun": _f("-e", "--eval", "-p", "--print", "-h", "--help", "-v", "--version", "--revision"),
    "php": _f("-r", "-a", "-h", "-v", "-i", "-m", "-B", "-R", "-E", "-", "--help", "--version"),
    "lua": _f("-e", "-"),
    "osascript": _f("-e", "-i", "-"),
})

# Options whose value is the next argument, or for a short option also the rest of the same argument.
OPTIONS_WITH_VALUE: Mapping[str, frozenset[str]] = MappingProxyType({
    "python": _f("-W", "-X", "-Q", "--check-hash-based-pycs"),
    "bash": _f("-o", "-O", "+o", "+O", "--rcfile", "--init-file"),
    "sh": _f("-o", "-O", "+o", "+O", "--rcfile", "--init-file"),
    "zsh": _f("-o", "+o"),
    "dash": _f("-o", "+o"),
    "ksh": _f("-o", "+o"),
    "tcsh": _f(),
    "fish": _f("-C", "--init-command", "-d", "--debug", "-o", "--debug-output", "--features", "-p", "--profile",
               "--profile-startup"),
    "perl": _f("-I"),
    "ruby": _f("-I", "-r", "-C", "-E", "--encoding", "--external-encoding", "--internal-encoding", "--disable",
               "--enable", "--dump", "--backtrace-limit"),
    "node": _f("-r", "--require", "--import", "--loader", "--experimental-loader", "--env-file",
               "--env-file-if-exists", "--title", "--input-type", "-C", "--conditions", "--inspect-port",
               "--redirect-warnings", "--diagnostic-dir", "--icu-data-dir", "--openssl-config", "--watch-path",
               "--report-dir", "--report-directory", "--report-filename", "--dns-result-order", "--disable-warning",
               "--localstorage-file", "--unhandled-rejections", "--cpu-prof-dir", "--cpu-prof-name",
               "--heap-prof-dir", "--heap-prof-name", "--experimental-default-type", "--trace-event-categories",
               "--trace-event-file-pattern", "--test-reporter", "--test-reporter-destination", "--stack-size"),
    "deno": _f("-c", "--config", "-L", "--log-level", "--import-map", "--location", "--seed", "--cert", "--ext"),
    "bun": _f("-r", "--preload", "--require", "--import", "-c", "--config", "--cwd", "--env-file",
              "--tsconfig-override", "--port", "--main-fields", "--extension-order", "--conditions", "-d",
              "--define", "-l", "--loader"),
    "php": _f("-c", "-d", "-z", "-t", "-S"),
    "lua": _f("-l"),
    "osascript": _f("-l", "-s"),
})

# Short options whose value is only the rest of the same argument, possibly empty; never the next argument.
_ATTACHED: Mapping[str, frozenset[str]] = {
    "perl": _f("-M", "-m", "-x", "-i", "-C", "-d", "-D", "-F", "-V"),
    "ruby": _f("-K", "-T", "-W", "-x", "-F", "-i"),
}
# Short options followed by optional digits in the same argument, after which the cluster goes on (`perl -l0e`).
_DIGITS: Mapping[str, Mapping[str, re.Pattern[str]]] = {
    "perl": {"-l": re.compile(r"[0-7]*"), "-0": re.compile(r"x[0-9a-fA-F]+|[0-7]*")},
    "ruby": {"-0": re.compile(r"[0-7]*")},
}
# Options whose value is the script itself.
_SCRIPT_VALUE: Mapping[str, frozenset[str]] = {"php": _f("-f")}
# Arguments that end the options: the next argument is the script.
_END: Mapping[str, frozenset[str]] = {
    **{shell: _f("--", "-") for shell in _SHELLS},
    "zsh": _f("--", "-", "-b"),
    "tcsh": _f("-b"),
}
_PLUS = frozenset(_SHELLS)                                 # `+x` is an option for the shells
# Subcommands: the words stepped over before the script, and the words after which there is none.
_RUN_WORDS: Mapping[str, frozenset[str]] = {"deno": _f("run", "serve"), "bun": _f("run")}
_OTHER_WORDS: Mapping[str, frozenset[str]] = {
    "deno": _f("bench", "bundle", "cache", "check", "clean", "compile", "completions", "coverage", "doc", "eval",
               "fmt", "info", "init", "install", "jupyter", "lint", "lsp", "publish", "add", "remove", "repl", "task",
               "test", "types", "uninstall", "upgrade", "vendor", "outdated", "x", "update", "help"),
    "bun": _f("test", "x", "repl", "exec", "install", "i", "add", "a", "remove", "rm", "update", "outdated", "link",
              "unlink", "pm", "build", "init", "create", "c", "upgrade", "completions", "publish", "patch", "audit",
              "info", "why", "help"),
}
_NONE: frozenset[str] = frozenset()


def interpreter_family(name: str) -> str | None:
    """The interpreter family of an executable name: lower-cased, a trailing version removed."""
    base = _VERSION.sub("", name.lower())
    base = _ALIASES.get(base, base)
    return base if base in FAMILIES else None


def _claim(argv: Sequence[str], index: int) -> str | None:
    """The argument at `index` as a claim: an empty argument (a blanked argument area) is none."""
    if index >= len(argv) or not argv[index]:
        return None
    return argv[index]


def script_argument(family: str, argv: Sequence[str]) -> str | None:
    """The script an interpreter of `family` is asked to run, read from `argv` alone; None when there is none.

    Options are read per family: an option that means inline code, a module, standard input, help or version ends
    the search with None; an option that takes a value skips it; short options may be clustered. An option the
    tables do not know is a plain flag. No file is asked."""
    stop = STOP_OPTIONS.get(family, _f("-"))
    with_value = OPTIONS_WITH_VALUE.get(family, _NONE)
    attached = _ATTACHED.get(family, _NONE)
    digits = _DIGITS.get(family, {})
    script_value = _SCRIPT_VALUE.get(family, _NONE)
    end = _END.get(family, _f("--"))
    run_words = _RUN_WORDS.get(family, _NONE)
    other_words = _OTHER_WORDS.get(family, _NONE)
    subcommand_done = not run_words
    index = 1
    while index < len(argv):
        arg = argv[index]
        index += 1
        if arg in end:
            return _claim(argv, index)
        if arg in stop:
            return None
        if arg.startswith("--"):
            name, equals, value = arg.partition("=")
            if name in stop:
                return None
            if name in script_value:
                return (value or None) if equals else _claim(argv, index)
            if name in with_value and not equals:
                index += 1
            continue
        if len(arg) > 1 and (arg[0] == "-" or (arg[0] == "+" and family in _PLUS)):
            at = 1
            while at < len(arg):
                option, rest = arg[0] + arg[at], arg[at + 1:]
                if option in stop:
                    return None
                if option in script_value:
                    return rest or _claim(argv, index)
                if option in with_value:
                    if not rest:
                        index += 1
                    break
                if option in attached:
                    break
                if option in end and not rest:
                    return _claim(argv, index)
                if option in digits:
                    at += 1 + digits[option].match(rest).end()
                    continue
                at += 1
            continue
        if not arg:
            return None
        if not subcommand_done:
            subcommand_done = True
            if arg in run_words:
                continue
            if arg in other_words:
                return None
        return arg
    return None


def script_roots(home_dir: Path) -> list[Path]:
    """The only folders a script is ever opened under."""
    return [home_dir, Path("/private/tmp"), Path("/private/var/folders"), Path("/opt/homebrew"), Path("/usr/local"),
            Path("/Users/Shared")]


def _family(identity: Identity, exe_path: str | None) -> tuple[str | None, str]:
    """By signing identifier for platform and team code, by the executable's name otherwise (Decision 4)."""
    if identity.cls in ("platform", "team"):
        return INTERPRETER_FAMILY.get(identity.identifier or ""), "identifier"
    if not exe_path:
        return None, "name"
    return interpreter_family(exe_path.rsplit("/", 1)[-1]), "name"


@dataclass(frozen=True)
class Script:
    """A script an interpreter runs, as the organ knows it. `path` is None for a claim known only by its digest."""
    subject: str
    path: str | None
    how: str
    checked: bool
    location: str


def _has_script_ext(name: str) -> bool:
    return name.lower().endswith(SCRIPT_EXTS)


def recognise_script(identity: Identity, exe_path: str | None, argv: Sequence[str], cwd: str | None,
                     guard: safety.Guard) -> Script | None:
    """The script an interpreter runs; None when there is none."""
    family, how = _family(identity, exe_path)
    if family is None:
        return None
    claim = script_argument(family, argv)
    if not claim:
        return None
    if claim.startswith("/"):
        candidate: str | None = claim
    else:
        candidate = f"{cwd}/{claim}" if cwd else None            # joined as text, never folded
    if candidate is not None:
        try:
            real = guard.resolve(candidate, must_exist=True)
        except safety.Refused as refused:
            if refused.reason == "missing":
                return None
            if refused.reason == "guarded" and _has_script_ext(candidate.rsplit("/", 1)[-1]):
                ref = ScriptRef(safety.canonical_hint(candidate), None, how)
                return Script(ref.subject(), ref.path, how, False, "unknown")
        else:
            digest = None
            if _has_script_ext(real.name):                     # the file that would be opened, not the claim
                try:
                    digest = hashlib.sha256(guard.read(real, script_roots(guard.home_dir))).hexdigest()
                except (safety.Refused, OSError):
                    digest = None
            ref = ScriptRef(str(real), digest, how)
            return Script(ref.subject(), ref.path, how, True, guard.location_class(ref.path))
    text = candidate if candidate is not None else claim
    hexdigest = hashlib.sha256(text.encode("utf-8", "backslashreplace")).hexdigest()[:CLAIM_HEX]
    return Script(f"script:claim:{hexdigest}", None, how, False, "unknown")


def _pid_of(exec_text: str) -> int | None:
    head = exec_text.split(".", 1)[0]
    return int(head) if head.isascii() and head.isdigit() else None


@dataclass(frozen=True)
class _Draft:
    subject: str                     # the program's
    evidence: str                    # what subject_of answers: the script's when there is one
    attrs: dict
    ppid: int | None
    responsible: int | None


class ExecutionOrgan:
    """Turns the kernel organ's answers into exec_start and exec_end events.

    `cell_pid` is the cell's own process (default: this one). Its own execution is marked `self`; its children, the
    tools it runs, are not announced and not kept."""

    def __init__(self, kernel, guard: safety.Guard, my_uid: int, known: Mapping[str, str], *,
                 cell_pid: int | None = None) -> None:
        self._kernel = kernel
        self._guard = guard
        self._my_uid = my_uid
        self._cell_pid = os.getpid() if cell_pid is None else cell_pid
        self._open: dict[str, str] = {k: v for k, v in known.items() if isinstance(k, str) and isinstance(v, str)}
        self._evidence: dict[str, str] = dict(self._open)
        self._unseen = set(self._open)                   # from the snapshot and not yet seen by this instance
        self._programs: dict[int, str] = {}              # pid -> program subject, after the last good poll
        self._pids: dict[int, str] = {}                  # pid -> subject_of's answer, after the last good poll

    def poll(self, now: int) -> list[Event]:
        present: dict[str, ExecKey] = {}
        for pid in self._kernel.list_pids():
            found = self._kernel.key(pid)
            if found is not None:
                present[str(found)] = found
        if not present:                                  # an empty or unreadable list: a failure, not an absence
            return [Event(now, "organ_failure", ORGAN, {"why": "the process list is empty or unreadable"})]

        events = [Event(now, "exec_end", subject, {"exec": text, "while_down": text in self._unseen})
                  for text, subject in self._open.items() if text not in present]
        drafts: dict[str, _Draft] = {}
        for text, key in present.items():
            if text not in self._open:
                draft = self._identify(key)
                if draft is not None:
                    drafts[text] = draft

        opened = {t: s for t, s in self._open.items() if t in present}
        evidence = {t: s for t, s in self._evidence.items() if t in present}
        for text, draft in drafts.items():
            opened[text] = draft.subject
            evidence[text] = draft.evidence
        programs = {key.pid: opened[text] for text, key in present.items() if text in opened}
        pids = {key.pid: evidence[text] for text, key in present.items() if text in evidence}
        for draft in drafts.values():
            attrs = dict(draft.attrs)
            attrs["parent"] = programs.get(draft.ppid) if draft.ppid is not None else None
            attrs["responsible"] = programs.get(draft.responsible) if draft.responsible is not None else None
            events.append(Event(now, "exec_start", draft.subject, attrs))

        self._open, self._evidence, self._programs, self._pids = opened, evidence, programs, pids
        self._unseen.clear()
        return events

    def _identify(self, key: ExecKey) -> _Draft | None:
        """One new execution's answers, or None for the cell's own child or when the process changed meanwhile."""
        kernel = self._kernel
        row = kernel.proc(key.pid)
        ppid = row.ppid if row is not None else None
        if ppid is not None and ppid == self._cell_pid:
            return None
        identity = kernel.identity(key.pid)
        path = kernel.path(key.pid)
        own = None if row is None else row.uid == self._my_uid
        script = None
        unreadable = False
        responsible_pid = None
        if own is True:
            responsible_pid = kernel.responsible(key.pid)
            read = kernel.args_cwd(key.pid)
            if read is not None:
                script = recognise_script(identity, path, read[0], read[1], self._guard)
            else:
                unreadable = _family(identity, path)[0] is not None
            del read
        if kernel.exec_gen(key.pid) != key.gen:           # answers from another execution: the next poll sees it
            return None
        subject = identity.subject(key)
        attrs = {
            "exec": str(key), "cls": identity.cls, "location": self._guard.location_class(path), "path": path,
            "ppid": ppid, "parent": None, "own": own, "launchd_child": None if ppid is None else ppid == 1,
            "responsible": None, "self": key.pid == self._cell_pid,
            "script": None, "script_how": "unreadable" if unreadable else None, "script_path": None,
            "script_location": None, "script_checked": False,
        }
        if script is not None:
            attrs.update(script=script.subject, script_how=script.how, script_path=script.path,
                         script_checked=script.checked, script_location=script.location)
        return _Draft(subject, script.subject if script is not None else subject, attrs, ppid, responsible_pid)

    def snapshot(self) -> dict[str, str]:
        """The open executions, for the store: each execution's program subject."""
        return dict(self._open)

    def subject_of(self, pid: int) -> str | None:
        """For the connection organ: the script's subject when the execution runs one, else the program's. None
        until a poll has succeeded: after a restart the snapshot's pids may belong to other programs."""
        return self._pids.get(pid)
