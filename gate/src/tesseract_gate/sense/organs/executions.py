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
import json
import os
import re
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

from tesseract_gate.sense import safety
from tesseract_gate.sense.model import Event, ExecKey, Identity, ScriptRef

ORGAN = "organ:executions"

# Signing identifiers of platform and team interpreters, probed on macOS 26 unless marked. Platform or team code
# whose identifier is not here is recognised by its name, as all other code is.
INTERPRETER_FAMILY: Mapping[str, str] = MappingProxyType({
    "com.apple.python3": "python",
    "com.apple.python2": "python",          # older macOS; nothing reports it on macOS 26
    "org.python.python": "python",          # the python.org framework build (team code)
    "com.apple.bash": "bash",               # also the shell /bin/sh selects, once it has become it
    "com.apple.sh": "sh",                   # older macOS; nothing reports it on macOS 26
    "com.apple.zsh": "zsh",
    "com.apple.dash": "dash",
    "com.apple.ksh": "ksh",
    "com.apple.csh": "tcsh",                # /bin/tcsh and /bin/csh, one program
    "com.apple.tcsh": "tcsh",               # from the plan; nothing reports it on macOS 26
    "com.apple.perl": "perl",
    "com.apple.perl5": "perl",              # /usr/bin/perl5.34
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
_MAX_NAME = 64                                             # characters of an interpreter's name with its version

SCRIPT_EXTS = (".py", ".sh", ".bash", ".zsh", ".command", ".js", ".mjs", ".cjs", ".ts", ".rb", ".pl", ".php", ".lua")
CLAIM_HEX = 32
_PATH_PUNCTUATION = frozenset(" ._-/~+@%,")


def _f(*names: str) -> frozenset[str]:
    return frozenset(names)


_SHELLS = ("bash", "sh", "zsh", "dash", "ksh")
_HELP = ("--help", "--version")

# Options after which there is no script: inline code, a module, standard input, help or version. (bash's `--wordexp`
# expands its words, and runs the commands in them.)
STOP_OPTIONS: Mapping[str, frozenset[str]] = MappingProxyType({
    "python": _f("-c", "-m", "-", "-h", "-?", "--help", "--help-env", "--help-xoptions", "--help-all", "-V",
                 "--version"),
    **{shell: _f("-c", "+c", "-s", "+s", "--wordexp", *_HELP) for shell in ("bash", "sh")},
    **{shell: _f("-c", "+c", "-s", *_HELP) for shell in ("zsh", "dash")},
    "ksh": _f("-c", "-s", *_HELP),                        # `+c` is a plain flag here
    "tcsh": _f("-c", "-s", "-t", "--", *_HELP),           # `-t`: a line of standard input; tcsh refuses `--`
    "fish": _f("-c", "--command", "-v", "--version", "-h", "--help", "-"),
    "perl": _f("-e", "-E", "-v", "-V", "-h", "-"),
    "ruby": _f("-e", "-h", "--help", "--version", "--copyright", "-"),
    "node": _f("-e", "--eval", "-p", "--print", "-i", "--interactive", "-h", "--help", "-v", "--version", "--run",
               "-"),
    "deno": _f("-h", "--help", "-V", "--version", "-"),
    "bun": _f("-e", "--eval", "-p", "--print", "-h", "--help", "-v", "--version", "--revision", "-"),
    "php": _f("-r", "--run", "-B", "--process-begin", "-R", "--process-code", "-E", "--process-end", "-a", "-h", "-v",
              "-i", "-m", "-", "--", "--help", "--version"),                      # after `--`: arguments, no script
    "lua": _f("-e", "-"),
    "osascript": _f("-e", "-i", "-"),
})

# Options whose value is the next argument, or for a short option also the rest of the same argument.
OPTIONS_WITH_VALUE: Mapping[str, frozenset[str]] = MappingProxyType({
    "python": _f("-W", "-X", "-Q", "--check-hash-based-pycs"),
    "bash": _f("-o", "-O", "+o", "+O", "--rcfile", "--init-file"),
    "sh": _f("-o", "-O", "+o", "+O", "--rcfile", "--init-file"),
    "zsh": _f("-o", "+o", "--emulate"),
    "dash": _f("-o", "+o"),
    "ksh": _f("-o", "+o", "-T"),
    "tcsh": _f(),
    "fish": _f("-C", "--init-command", "-d", "--debug", "-o", "--debug-output", "-f", "--features", "-p",
               "--profile", "--profile-startup"),
    "perl": _f("-I"),
    "ruby": _f("-I", "-r", "-C", "-X", "-E", "--encoding", "--external-encoding", "--internal-encoding", "--disable",
               "--enable", "--dump", "--backtrace-limit"),
    "node": _f("-r", "--require", "--import", "--loader", "--experimental-loader", "--env-file",
               "--env-file-if-exists", "--title", "--input-type", "-C", "--conditions", "--inspect-port",
               "--redirect-warnings", "--diagnostic-dir", "--icu-data-dir", "--openssl-config", "--watch-path",
               "--report-dir", "--report-directory", "--report-filename", "--dns-result-order", "--disable-warning",
               "--localstorage-file", "--unhandled-rejections", "--cpu-prof-dir", "--cpu-prof-name",
               "--heap-prof-dir", "--heap-prof-name", "--experimental-default-type", "--trace-event-categories",
               "--trace-event-file-pattern", "--test-reporter", "--test-reporter-destination", "--stack-size",
               "--max-http-header-size", "--tls-cipher-list", "--tls-keylog", "--secure-heap", "--secure-heap-min",
               "--heapsnapshot-signal", "--report-signal", "--disable-proto", "--test-name-pattern",
               "--test-skip-pattern", "--test-global-setup", "--test-concurrency", "--test-timeout", "--test-shard",
               "--inspect-publish-uid", "--use-largepages", "--snapshot-blob", "--v8-pool-size",
               "--watch-kill-signal", "--network-family-autoselection-attempt-timeout", "--trace-require-module",
               "--experimental-sea-config", "--allow-fs-read", "--allow-fs-write", "--test-coverage-include",
               "--test-coverage-exclude", "--test-coverage-lines", "--test-coverage-branches",
               "--test-coverage-functions", "--test-isolation", "--experimental-test-isolation",
               "--test-random-seed", "--test-rerun-failures", "--experimental-package-map", "--cpu-prof-interval",
               "--heap-prof-interval", "--stack-trace-limit"),
    "deno": _f("-c", "--config", "-L", "--log-level", "--import-map", "--location", "--seed", "--cert", "--ext",
               "--preload", "--require", "--conditions", "--lock", "--minimum-dependency-age", "--min-dep-age",
               "--node-modules-linker", "--cpu-prof-dir", "--port", "--host"),
    "bun": _f("-r", "--preload", "--require", "--import", "--cwd", "--env-file", "--tsconfig-override", "--port",
              "--main-fields", "--extension-order", "--conditions", "-d", "--define", "-l", "--loader", "--title",
              "-u", "--user-agent", "--install", "--jsx-factory", "--jsx-fragment", "--jsx-import-source",
              "--jsx-runtime", "--dns-result-order", "--unhandled-rejections", "--console-depth",
              "--max-http-header-size", "--feature", "--shell", "--filter", "-F", "--elide-lines",
              "--cpu-prof-name", "--cpu-prof-dir", "--cpu-prof-interval", "--heap-prof-name", "--heap-prof-dir",
              "--drop"),
    "php": _f("-c", "-d", "-z", "-t", "-S"),
    "lua": _f("-l"),
    "osascript": _f("-l", "-s"),
})

# The long names bash reads after one dash as after two, each with the spelling the tables use. It knows them only
# before the first word of letters: in `-e -posix` the second word is letters too. (`pretty-print` is bash 5's.)
_ONE_DASH: Mapping[str, Mapping[str, str]] = {
    shell: {f"-{name}": f"--{name}" for name in (
        "debug", "debugger", "dump-po-strings", "dump-strings", "help", "init-file", "login", "noediting",
        "noprofile", "norc", "posix", "pretty-print", "protected", "rcfile", "restricted", "verbose", "version",
        "wordexp")}
    for shell in ("bash", "sh")
}
# Short options whose value is only the rest of the same argument, possibly empty; never the next argument.
_ATTACHED: Mapping[str, frozenset[str]] = {
    "perl": _f("-M", "-m", "-x", "-i", "-C", "-D", "-F", "-V"),
    "ruby": _f("-x", "-F", "-i"),
    "bun": _f("-c"),                                   # bun's `-c`/`--config` take a value only when attached
}
# Short options followed by an optional value of this shape in the same argument, after which the cluster goes on
# (`perl -l0e CODE`, `perl -de CODE`, `ruby -W0e CODE`).
_OPTIONAL_VALUE: Mapping[str, Mapping[str, re.Pattern[str]]] = {
    "perl": {"-l": re.compile(r"[0-7]*"), "-0": re.compile(r"x[0-9a-fA-F]+|[0-7]*"),
             "-d": re.compile(r"t?(?:[:=].*)?", re.DOTALL)},
    "ruby": {"-0": re.compile(r"[0-7]*"), "-W": re.compile(r":.*|[0-9]?", re.DOTALL),
             "-K": re.compile(r"[A-Za-z]?"), "-T": re.compile(r"[0-9]{0,2}")},
}
# Families whose short options with a value take the next argument even inside a cluster, which then goes on
# (`bash -eou pipefail x.sh`).
_NEXT_IN_CLUSTER = frozenset({"bash", "sh", "dash"})
# Options whose value is the script itself.
_SCRIPT_VALUE: Mapping[str, frozenset[str]] = {"php": _f("-f", "--file")}
# Arguments that end the options: the next argument is the script.
_END: Mapping[str, frozenset[str]] = {
    **{shell: _f("--", "-") for shell in _SHELLS},
    "zsh": _f("--", "-", "-b", "+"),
    "ksh": _f("--", "-", "+"),
    "tcsh": _f("-b"),
    "php": _f(),
}
_PLUS = frozenset(_SHELLS)                                 # `+x` is an option for the shells, `+` one without letters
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
    """The interpreter family of an executable name: lower-cased, a trailing version removed. A name longer than
    `_MAX_NAME` characters has none; that is decided first, because the pattern's work grows with the square of it."""
    if len(name) > _MAX_NAME:
        return None
    base = _VERSION.sub("", name.lower())
    base = _ALIASES.get(base, base)
    return base if base in FAMILIES else None


def _too_long(text: str) -> bool:
    """Longer than `safety.MAX_PATH` bytes: never a path the guard would walk."""
    if len(text) > safety.MAX_PATH:
        return True
    return len(text.encode("utf-8", "surrogatepass")) > safety.MAX_PATH


def _claim(argv: Sequence[str], index: int) -> str | None:
    """The argument at `index` as a claim: an empty or blank argument (a rewritten argument area) is none, and so is
    one too long to be a path."""
    if index >= len(argv):
        return None
    arg = argv[index]
    if not arg.strip() or _too_long(arg):
        return None
    return arg


def script_argument(family: str, argv: Sequence[str]) -> str | None:
    """The script an interpreter of `family` is asked to run, read from `argv` alone; None when there is none.

    Options are read per family: an option that means inline code, a module, standard input, help or version ends
    the search with None; an option that takes a value skips it; a word after one dash is a long name where the
    interpreter reads it so, else letters, which may be clustered. An option the tables do not know is a plain flag.
    An argument longer than `safety.MAX_PATH` bytes ends the search. The work is linear in the length of what is
    read. No file is asked."""
    stop = STOP_OPTIONS.get(family, _f("-"))
    with_value = OPTIONS_WITH_VALUE.get(family, _NONE)
    attached = _ATTACHED.get(family, _NONE)
    optional = _OPTIONAL_VALUE.get(family, {})
    script_value = _SCRIPT_VALUE.get(family, _NONE)
    end = _END.get(family, _f("--"))
    run_words = _RUN_WORDS.get(family, _NONE)
    other_words = _OTHER_WORDS.get(family, _NONE)
    next_in_cluster = family in _NEXT_IN_CLUSTER
    one_dash = _ONE_DASH.get(family, {})
    subcommand_done = not run_words
    index = 1
    while index < len(argv):
        arg = argv[index]
        if _too_long(arg):
            return None
        index += 1
        arg = one_dash.get(arg, arg)
        if arg in end:
            return _claim(argv, index)
        if arg in stop:
            return None
        if arg.startswith("--"):
            name, equals, value = arg.partition("=")
            if name in stop:
                return None
            if name in script_value:
                return _claim([value], 0) if equals else _claim(argv, index)
            if name in with_value and not equals:
                index += 1
            continue
        if (len(arg) > 1 and arg[0] == "-") or (arg.startswith("+") and family in _PLUS):
            one_dash = {}                                   # after a word of letters bash knows no long name
            sign, size, at, values = arg[0], len(arg), 1, 0
            while at < size:                                # by index: each letter is looked at once
                option = sign + arg[at]
                has_rest = at + 1 < size
                if option in stop:
                    return None
                if option in script_value:
                    return arg[at + 1:] if has_rest else _claim(argv, index)
                if option in with_value:
                    if next_in_cluster:
                        values += 1                         # its value is the next argument; the cluster goes on
                        at += 1
                        continue
                    if not has_rest:
                        values += 1
                    break
                if option in attached:
                    break
                if option in end and not has_rest:
                    return _claim(argv, index)
                if option in optional:
                    at = optional[option].match(arg, at + 1).end()
                    continue
                at += 1
            index += values
            continue
        if not arg.strip():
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
    """By signing identifier when platform or team code names one the table knows; otherwise, for code of any class,
    by the executable's name. Local code's identifier is a hint it chose itself and is never trusted."""
    if identity.cls in ("platform", "team"):
        family = INTERPRETER_FAMILY.get(identity.identifier or "")
        if family is not None:
            return family, "identifier"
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


def _looks_like_a_path(text: str) -> bool:
    """Only letters, digits, a space and `. _ - / ~ + @ % ,`: inline code that ends in `.py` is not stored. Judged
    composed: macOS often stores a letter and its accent apart, and an accent alone is not a letter."""
    return all(ch.isalnum() or ch in _PATH_PUNCTUATION for ch in unicodedata.normalize("NFC", text))


_NODE_EXTS = ("", ".js", ".mjs", ".cjs")                 # the claim as it is, then what node tries for a missing one


def _checked(real: Path, how: str, guard: safety.Guard) -> Script:
    digest = None
    if _has_script_ext(real.name):                         # the file that would be opened, not the claim
        try:
            digest = hashlib.sha256(guard.read(real, script_roots(guard.home_dir), exact=True)).hexdigest()
        except (safety.Refused, OSError):                  # known by its path; `link` is a link made since the check,
            digest = None                                  # or a file with a second name (a hard link)
    ref = ScriptRef(str(real), digest, how)
    return Script(ref.subject(), ref.path, how, True, guard.location_class(ref.path))


def _digest_only(claim: str, how: str) -> Script:
    """A claim that was not checked and is not plainly a script's path: none of its text is kept."""
    hexdigest = hashlib.sha256(claim.encode("utf-8", "backslashreplace")).hexdigest()[:CLAIM_HEX]
    return Script(f"script:claim:{hexdigest}", None, how, False, "unknown")


def _script_at(candidate: str, how: str, guard: safety.Guard) -> Script | None:
    """The script at a claimed path: checked, or taken at the process's word where the guard refuses the path. None
    when nothing is there."""
    try:
        real = guard.resolve(candidate, must_exist=True)
    except safety.Refused as refused:
        if refused.reason == "missing":
            return None
        if refused.reason == "guarded" and _has_script_ext(candidate.rsplit("/", 1)[-1]) \
                and _looks_like_a_path(candidate):
            ref = ScriptRef(safety.canonical_hint(candidate), None, how)
            return Script(ref.subject(), ref.path, how, False, "unknown")
        return _digest_only(candidate, how)
    return _checked(real, how, guard)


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
        candidate = claim
    elif cwd:
        candidate = f"{cwd}/{claim}"                           # joined as text, never folded
    else:
        return _digest_only(claim, how)
    for ext in _NODE_EXTS if family == "node" else ("",):
        script = _script_at(candidate + ext, how, guard)
        if script is not None:                                 # found, or refused: the answer either way
            return script
    return None


def _entry(program: str, evidence: str) -> str:
    return program if evidence == program else json.dumps([program, evidence])


def _parse_entry(value: object) -> tuple[str, str] | None:
    """A snapshot value as (program subject, subject_of's answer); None for one that is not ours."""
    if not isinstance(value, str):
        return None
    if value.startswith("program:"):
        return value, value
    if not value.startswith("["):
        return None
    try:
        pair = json.loads(value)
    except (ValueError, RecursionError):                 # not JSON, or nested deeper than Python reads
        return None
    if isinstance(pair, list) and len(pair) == 2 and all(isinstance(x, str) for x in pair) \
            and pair[0].startswith("program:") and pair[1].startswith("script:"):
        return pair[0], pair[1]
    return None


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
        self._open: dict[str, str] = {}
        self._evidence: dict[str, str] = {}
        for text, value in known.items():
            entry = _parse_entry(value) if isinstance(text, str) else None
            if entry is not None:
                self._open[text], self._evidence[text] = entry
        self._unseen = set(self._open)                   # from the snapshot and not yet seen by this instance
        self._running: dict[int, ExecKey] = {}           # pid -> what ran there at the last good poll

    def poll(self, now: int) -> list[Event]:
        """The kernel gives every start and every exec a generation of its own, and none twice. So what runs on is known
        by that one answer, and a process's row is read only when its pid is new or its generation moved: there are
        hundreds of processes, and a look every two seconds."""
        running: dict[int, ExecKey] = {}
        for pid in self._kernel.list_pids():
            found = self._running.get(pid)
            if found is None or self._kernel.exec_gen(pid) != found.gen:
                found = self._kernel.key(pid)
            if found is not None:
                running[pid] = found
        if not running:                                  # an empty or unreadable list: a failure, not an absence
            return [Event(now, "organ_failure", ORGAN, {"why": "the process list is empty or unreadable"})]
        present = {str(key): key for key in running.values()}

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
        for draft in drafts.values():
            attrs = dict(draft.attrs)
            attrs["parent"] = programs.get(draft.ppid) if draft.ppid is not None else None
            attrs["responsible"] = programs.get(draft.responsible) if draft.responsible is not None else None
            events.append(Event(now, "exec_start", draft.subject, attrs))

        self._open, self._evidence, self._running = opened, evidence, running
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
            "exec": str(key), "cls": identity.cls, "cdhash": identity.cdhash,
            # What local code says of itself. It chose that text, so nothing is ever recognised by it.
            "claimed_identifier": identity.identifier if identity.cls == "local" else None,
            "location": self._guard.location_class(path), "path": path,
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
        """The open executions, for the store, one entry each: the program's subject, or for an execution that runs
        a script the JSON list `[program subject, script subject]`."""
        return {text: _entry(subject, self._evidence.get(text, subject)) for text, subject in self._open.items()}

    def subject_of(self, pid: int) -> str | None:
        """For the connection organ: the script's subject when the execution runs one, else the program's. None
        until a poll has succeeded: after a restart the snapshot's pids may belong to other programs."""
        key = self._running.get(pid)
        return None if key is None else self._evidence.get(str(key))

    def exec_of(self, pid: int) -> str | None:
        """Beside `subject_of`: the key of the execution that it answers for, as it stands in its `exec_start`."""
        return None if self.subject_of(pid) is None else str(self._running[pid])
