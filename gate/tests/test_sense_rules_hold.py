"""The watching cell's rules as tests.

First, over the syntax tree of every module under `sense/`: what may be imported, called and written there, and by which
module. A forbidden call is forbidden by its name; `import os` as such is not. Then arguments and file contents are put
before the organs and looked for in what is stored. Then a whole cell lives in a child process: it is installed,
watches, reports, loses its record and is removed, while an audit hook writes down every file, program and socket that
Python is asked for. The kernel, the tools and all folders are stand-ins there. Last, the planted defects.

Run as a program, this file is that child: `python test_sense_rules_hold.py <an empty folder>`.
"""

from __future__ import annotations

import ast
import calendar
import contextlib
import dataclasses
import fcntl
import json
import os
import plistlib
import re
import subprocess
import sys
import urllib.parse
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace

import pytest
import sense_touch
from hypothesis import given
from hypothesis import strategies as st
from sense_helpers import code, exec_start, startup_item, unfolded

from tesseract_gate import prompts
from tesseract_gate.home import Home
from tesseract_gate.sense import evidence, install, observer, reports, rules, safety, store
from tesseract_gate.sense.model import FACTS, Event, ExecKey, Identity
from tesseract_gate.sense.organs import executions, kernel, selfwatch, startup

TESTS = Path(__file__).resolve().parent
SENSE = Path(safety.__file__).resolve().parent        # what is imported: a planted copy is read, not the checkout
ARGUMENT, CONTENT = "ARGUMENT-7f3a91", "CONTENT-c20b64"          # what must never be stored
START = 1_800_000_000                                             # 2027-01-15, 08:00 UTC


# --- the source ------------------------------------------------------------------------------------------------------

_BUILTINS = {"open", "getattr", "setattr", "delattr", "eval", "exec", "compile", "globals", "locals", "vars",
             "__import__"}


class Source:
    """One module as a syntax tree. A name in it is known by where it was imported from, whatever it is called there."""

    def __init__(self, name: str, text: str, package: tuple[str, ...] = ("tesseract_gate", "sense")) -> None:
        self.name, self.tree = name, ast.parse(text)
        package = (*package, *name.split("/")[:-1])
        self.imports: list[str] = []                     # everything imported, by its full name
        self.names: dict[str, str] = {}                  # a name in the module -> its full name
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    self.imports.append(alias.name)
                    top = alias.name.partition(".")[0]
                    self.names[alias.asname or top] = alias.name if alias.asname else top
            elif isinstance(node, ast.ImportFrom):
                above = package[:len(package) - node.level + 1] if node.level else ()
                for alias in node.names:
                    full = ".".join([*above, *filter(None, [node.module]), alias.name])
                    self.imports.append(full)
                    self.names[alias.asname or alias.name] = full
        self.uses = list(self._uses(self.tree))          # every full name in it at its longest, with its line
        self.asked = list(self._asked())                 # every attribute that is asked for, and of what

    def nodes(self, kind: type) -> list:
        return [node for node in ast.walk(self.tree) if isinstance(node, kind)]

    def full(self, node: ast.AST) -> str | None:
        """The full name an expression spells when it begins with an imported name, `os.path.exists`, or is one of the
        built-ins that matter here."""
        parts = []
        while isinstance(node, ast.Attribute):
            parts.append(node.attr)
            node = node.value
        if not isinstance(node, ast.Name) or node.id not in self.names and (parts or node.id not in _BUILTINS):
            return None
        return ".".join([self.names.get(node.id, node.id), *reversed(parts)])

    def _spelled(self, node: ast.AST) -> bool:
        """`getattr(os, "kill")` spells its name out, as `os.kill` does."""
        return isinstance(node, ast.Call) and self.full(node.func) == "getattr" \
            and isinstance(node.args[1], ast.Constant)

    def _uses(self, node: ast.AST) -> Iterator[tuple[str, int]]:
        full, inside = self.full(node), ast.iter_child_nodes(node)
        if self._spelled(node):
            owner, inside = self.full(node.args[0]), node.args
            full = None if owner is None else f"{owner}.{node.args[1].value}"
        if full is not None:
            yield full, node.lineno
        else:
            for child in inside:
                yield from self._uses(child)

    def _asked(self) -> Iterator[tuple[str, str]]:
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Attribute):
                yield node.attr, ast.unparse(node.value)
            elif self._spelled(node):
                yield str(node.args[1].value), ast.unparse(node.args[0])


SOURCES = [Source(path.relative_to(SENSE).as_posix(), path.read_text(encoding="utf-8"))
           for path in sorted(SENSE.rglob("*.py"))]
GATE_MODULES = ("home", "prompts", "release")            # all of the gate that sense may import (Global Constraints)
OURS = {f"tesseract_gate.sense.{source.name.removesuffix('.py').replace('/', '.')}": source for source in SOURCES}
OURS |= {f"tesseract_gate.{name}": Source(name, (SENSE.parent / f"{name}.py").read_text(encoding="utf-8"),
                                          package=("tesseract_gate",)) for name in GATE_MODULES}


def _through(name: str) -> str:
    """A name reached through another module of the gate is that module's own: `safety.subprocess` is `subprocess`."""
    parts = name.split(".")
    for at in range(2, len(parts)):
        module = OURS.get(".".join(parts[:at]))
        if module is not None and parts[at] in module.names:
            return _through(".".join([module.names[parts[at]], *parts[at + 1:]]))
    return name


def _found(pattern: str) -> dict[str, set[str]]:
    """The names imported or used in sense/ that match, by module."""
    found: dict[str, set[str]] = {}
    for source in SOURCES:
        for name in map(_through, (*source.imports, *(name for name, _ in source.uses))):
            if re.fullmatch(pattern, name):
                found.setdefault(source.name, set()).add(name)
    return found


def _attributes(names: set[str], but_in: tuple[str, ...] = ()) -> set[tuple[str, str]]:
    """Where one of these attributes is asked for, of whatever: (module, the expression)."""
    return {(source.name, f"{of}.{name}") for source in SOURCES if source.name not in but_in
            for name, of in source.asked if name in names}


def _source(name: str) -> Source:
    return next(source for source in SOURCES if source.name == name)


SENDS = {"kill", "killpg", "pthread_kill", "raise_signal", "pidfd_send_signal", "send_signal", "terminate", "abort",
         "alarm", "setitimer"}


def test_sense_sends_no_signal():
    """`signal.signal`, to receive one, is all that sense knows of them. The names count on any object: a module, a
    process that `subprocess` started, the C library. (`subprocess.run` ends a tool that does not answer in time.)"""
    assert _attributes(SENDS) == set()
    assert _found(rf"(.*\.)?({'|'.join(SENDS)})") == {}
    assert _found(r"signal(\..*)?") == {"observer.py": {"signal", "signal.signal", "signal.SIGINT", "signal.SIGTERM"}}


def test_subprocess_is_imported_only_in_safety():
    """A command starts only in `safety.run_tool`. Each of the three tools is asked for in one place, with the arguments
    that the organ's own tests pin."""
    starts = _found(r"(subprocess|_posixsubprocess|multiprocessing|concurrent|pty)(\..*)?"
                    r"|os\.(system|popen|fork\w*|exec\w*|spawn\w*|posix_spawn\w*|startfile)")
    assert set(starts) == {"safety.py"}
    assert {name.partition(".")[0] for name in starts["safety.py"]} == {"subprocess"}
    guard = _source("safety.py")
    runner, = [node for node in guard.nodes(ast.FunctionDef) if node.name == "run_tool"]
    lines = [line for name, line in guard.uses if name.startswith("subprocess")]
    assert lines and runner.lineno < min(lines) and max(lines) <= runner.end_lineno
    asked = [(source.name, *map(ast.unparse, call.args)) for source in SOURCES for call in source.nodes(ast.Call)
             if (source.full(call.func) or "").endswith("safety.run_tool")]
    assert sorted(asked) == [("install.py", "'launchctl'", "args"),
                             ("organs/connections.py", "'lsof'", "list(LSOF_ARGS)"),
                             ("organs/signins.py", "'last'", "list(LAST_ARGS)")]


CONNECTS = ("socket", "ssl", "select", "selectors", "http", "urllib", "ftplib", "smtplib", "poplib", "imaplib",
            "telnetlib", "nntplib", "asyncio", "socketserver", "xmlrpc", "webbrowser", "_socket", "_ssl")
ONLY_COMPUTE = {"__future__", "abc", "base64", "binascii", "bisect", "calendar", "collections", "contextlib", "copy",
                "dataclasses", "datetime", "enum", "errno", "functools", "hashlib", "heapq", "ipaddress", "itertools",
                "json", "math", "operator", "plistlib", "random", "re", "secrets", "stat", "statistics", "string",
                "struct", "textwrap", "types", "typing", "unicodedata", "zlib"}
CAN_ACT = {"ctypes", "fcntl", "importlib", "os", "pathlib", "pwd", "resource", "signal", "sqlite3", "subprocess", "sys",
           "time", "urllib"}                             # each is held by a test here, or only asks


def test_sense_imports_nothing_that_acts_or_sends():
    """Nothing that can connect, and nothing that nobody has looked at: a new import is judged here first."""
    able = _found(rf"({'|'.join(CONNECTS)})(\..*)?")
    # The one part of urllib that opens no connection: the store quotes its path for SQLite's `file:` URI with it.
    assert {module: {".".join(name.split(".")[:2]) for name in names} for module, names in able.items()} == {
        "store.py": {"urllib.parse"}}
    others = {name.partition(".")[0] for source in SOURCES for name in source.imports} - {"tesseract_gate"}
    assert others - ONLY_COMPUTE - CAN_ACT == set() and CAN_ACT <= others <= sys.stdlib_module_names


def test_of_the_gate_sense_uses_only_what_acts_on_nothing():
    """So no alerts, no log, no quarantine, no feed and no advisories; of a home its paths and none of the methods that
    read or make its files; words for the terminal; and the digest of names and hashes that it is given."""
    ours = {".".join(name.split(".")[:2]) for source in SOURCES for name in source.imports
            if name.partition(".")[0] == "tesseract_gate"}
    assert ours == {"tesseract_gate.sense", *(f"tesseract_gate.{name}" for name in GATE_MODULES)}
    used = {name for names in _found(r"tesseract_gate\.(home|prompts|release)(\..*)?").values() for name in names}
    assert used == {f"tesseract_gate.{name}" for name in ("home.Home", "prompts", "prompts.interactive", "prompts.say",
                                                          "prompts.visible", "release.code_digest")}
    methods = {name for name, value in vars(Home).items() if name[:2] != "__" and not isinstance(value, property)}
    assert "load_config" in methods and _attributes(methods) == set()


def test_no_module_reaches_into_another():
    """The guard's own walk can be told not to guard, and `safety` has a function that opens files: what begins with an
    underscore stays where it is."""
    inner = re.compile(r"_[^_]")
    assert {(source.name, name) for source in SOURCES for name in source.imports
            if inner.match(name.rpartition(".")[2])} == set()
    assert {(source.name, f"{of}.{name}") for source in SOURCES for name, of in source.asked
            if inner.match(name) and of not in ("self", "cls")} == {("evidence.py", "engine._windows")}     # its own


def test_only_the_kernel_organ_reaches_the_c_library_and_only_to_ask():
    """`ctypes` could call anything. The library is loaded once, whatever holds it is asked only for these six
    functions, which answer questions, and `sysctl`, which could also set a value, is never given one. (Which operations
    `csops` gets is tested with the organ.)"""
    assert set(_found(r"_?ctypes(\..*)?|cffi(\..*)?|_cffi_backend")) == {"organs/kernel.py"}
    organ = _source("organs/kernel.py")
    assert [name for name, _ in organ.uses if name.endswith("DLL")] == ["ctypes.CDLL"]
    above = {inside: node for node in ast.walk(organ.tree) for inside in ast.iter_child_nodes(node)}
    held = {"lib", "_loaded"}

    def holds(node: ast.AST) -> bool:
        if isinstance(node, ast.Call):
            return ast.unparse(node.func) in ("_libs", "ctypes.CDLL")
        return isinstance(node, ast.Name) and node.id in held and isinstance(node.ctx, ast.Load)

    for _ in range(3):                                   # a name for a name for it
        held |= {target.id for node in organ.nodes(ast.Assign) if holds(node.value) for target in node.targets
                 if isinstance(target, ast.Name)}
    around = [above[node] for node in ast.walk(organ.tree) if holds(node)]
    assert {node.attr for node in around if isinstance(node, ast.Attribute)} == {
        "proc_listallpids", "proc_pidinfo", "proc_pidpath", "csops", "sysctl",
        "responsibility_get_pid_responsible_for_pid"}
    assert {type(node) for node in around} <= {ast.Attribute, ast.Assign, ast.Return, ast.Compare}   # handed to nobody
    asked = [call.args[4:] for call in organ.nodes(ast.Call)
             if isinstance(call.func, ast.Attribute) and call.func.attr == "sysctl"]
    assert [[ast.unparse(value) for value in values] for values in asked] == [["None", "0"]] * 2


def test_no_call_hides_its_name():
    """What these tests read is what runs: no name is made up at run time, and no module that could act is handed
    around as a value."""
    assert _found(r"getattr|setattr|delattr|eval|exec|compile|globals|locals|vars|__import__|sys\.modules"
                  r"|(builtins|runpy|code|importlib(?!\.resources))(\..*)?|operator\.(attrgetter|methodcaller)") == {}
    assert _attributes({"__dict__", "__globals__", "__builtins__", "__getattribute__", "__subclasses__"}) == set()
    bare = {(source.name, name) for source in SOURCES for name, _ in source.uses if name in CAN_ACT}
    assert bare == set()


OWN_FILES = ("safety.py", "store.py", "rules.py", "install.py")         # the guard, and who opens the cell's own files
ASKS = {"exists", "is_file", "is_dir", "is_symlink", "is_mount", "is_junction", "is_socket", "is_fifo",
        "is_char_device", "is_block_device", "stat", "lstat", "owner", "read_bytes", "read_text", "iterdir", "glob",
        "rglob", "walk", "readlink", "samefile", "resolve", "open"}                               # methods of a Path


def test_organs_make_no_file_system_call_of_their_own():
    """Everything else asks the guard, or the store for its own record."""
    calls = _found(r"open|(io|glob|shutil|tempfile|fileinput|linecache|mmap)(\..*)?"
                   r"|os\.(open|stat|lstat|statvfs|readlink|listdir|scandir|walk|fwalk|access|getxattr|listxattr|chdir)"
                   r"|os\.path\.(l?exists|is(file|dir|link|mount|junction)|realpath|get\w+|same\w+)")
    assert {module: names for module, names in calls.items() if module not in OWN_FILES} == {}
    assert _attributes(ASKS, but_in=OWN_FILES) == {
        ("organs/executions.py", "guard.resolve"), ("organs/startup.py", "guard.resolve"),
        ("observer.py", "store.Store.open")}


WRITERS = {"install.py", "safety.py", "store.py"}
CHANGES = {"write_bytes", "write_text", "touch", "rename", "unlink", "remove", "rmdir", "mkdir", "chmod", "lchmod",
           "symlink_to", "hardlink_to", "copy_into", "move", "move_into"}


def _writes(source: Source, call: ast.Call) -> bool:
    """`open`, also a path's own, with a mode that is not plainly one for reading; and a path's `replace` and `copy`,
    for the `replace` of a text takes two texts and the `copy` of a mapping takes nothing."""
    name = source.full(call.func) or ""
    method = call.func.attr if isinstance(call.func, ast.Attribute) else ""
    if method in ("replace", "copy"):
        return len(call.args) == 1
    if name in ("open", "io.open"):
        given = call.args[1:]
    elif method == "open" and not name.endswith(("os.open", "store.Store.open")):
        given = call.args
    else:
        return False
    given = [keyword.value for keyword in call.keywords if keyword.arg == "mode"] + given
    return bool(given) and (not isinstance(given[0], ast.Constant) or bool(set(str(given[0].value)) & set("wax+")))


def test_files_are_written_only_in_the_cell_folder_or_the_plist():
    """Only three modules can change a file at all: the store, in the cell's folder; the safety layer, which makes that
    folder; and the installer, whose one file is the startup item. Where they do is seen below, in the living cell. But
    what SQLite writes by itself no hook would see: so it is never told to use another file."""
    calls = _found(r"os\.(O_(WRONLY|RDWR|CREAT|TRUNC|APPEND)|p?writev?|sendfile|fdopen|f?truncate|renames?|replace"
                   r"|unlink|remove(dirs|xattr)?|rmdir|mkdir|makedirs|mkfifo|mknod|link|symlink|[fl]?ch(mod|own|flags)"
                   r"|utime|setxattr)|sqlite3\.connect|(shutil|tempfile)(\..*)?")
    assert set(calls) == WRITERS and {module for module, names in calls.items() if "sqlite3.connect" in names} == {
        "store.py"}
    assert {module for module, _ in _attributes(CHANGES)} <= WRITERS
    assert {source.name for source in SOURCES for call in source.nodes(ast.Call) if _writes(source, call)} == set()
    assert {source.name for source in SOURCES for text in source.nodes(ast.Constant)
            if re.search(r"\b(attach|vacuum|load_extension)\b", str(text.value), re.IGNORECASE)} == set()


ORGAN, KERNEL, GUARD, STORE = "organs/connections.py", "organs/kernel.py", "safety.py", "store.py"
WAYS = {                        # the test that has to notice -> the modules, and what somebody adds to them
    test_sense_sends_no_signal: [
        (ORGAN, "import os as o\ndef f(p): o.kill(p, 9)"), (ORGAN, "from os import kill as k\ndef f(p): k(p, 9)"),
        (ORGAN, "import os\ndef f(p): getattr(os, 'kill')(p, 9)"), (ORGAN, "def f(p): safety.os.killpg(p, 9)"),
        (GUARD, "def f(process): process.kill()"), (GUARD, "def f(process): getattr(process, 'terminate')()")],
    test_subprocess_is_imported_only_in_safety: [
        (ORGAN, "def f():\n    import subprocess"), (ORGAN, "def f(): safety.subprocess.run(['/bin/ls'])"),
        (ORGAN, "from tesseract_gate import release\ndef f(): release.subprocess.run(['/bin/ls'])"),
        (ORGAN, "def f(at): safety.run_tool('lsof', ['+D', at])"), (GUARD, "def f(): subprocess.run(['/bin/ls'])")],
    test_sense_imports_nothing_that_acts_or_sends: [
        (ORGAN, "import http.client"), (STORE, "import urllib.request"), (ORGAN, "from urllib import parse"),
        (ORGAN, "import logging.handlers"), (ORGAN, "import platform")],
    test_of_the_gate_sense_uses_only_what_acts_on_nothing: [
        (ORGAN, "from ... import alerts"), (ORGAN, "from tesseract_gate.release import installed_files"),
        ("observer.py", "def f(home): return home.load_config()")],
    test_no_module_reaches_into_another: [
        ("organs/startup.py", "def f(guard, p): guard._walk(p, guarded=False)"),
        ("organs/startup.py", "from tesseract_gate.sense.safety import _open")],
    test_only_the_kernel_organ_reaches_the_c_library_and_only_to_ask: [
        (ORGAN, "import ctypes"), (KERNEL, "def f(c): _libs().system(c)"), (KERNEL, "def f(c): _libs()['system'](c)"),
        (KERNEL, "def f(c):\n    x = _libs()\n    x.system(c)"), (KERNEL, "def f(c): _loaded.posix_spawn(c)"),
        (KERNEL, "def f(c): ctypes.CDLL(None).system(c)")],
    test_no_call_hides_its_name: [
        (ORGAN, "import os\ndef f(p): getattr(os, 'ki' + 'll')(p, 9)"), (ORGAN, "import os\ndef f(g): g(os)"),
        (ORGAN, "import importlib\ndef f(): importlib.import_module('socket')")],
    test_organs_make_no_file_system_call_of_their_own: [
        (ORGAN, "from os import stat as look\ndef f(p): look(p)"), (ORGAN, "def f(p): open(p).close()"),
        (ORGAN, "from pathlib import Path\ndef f(p): Path(p).is_socket()")],
    test_files_are_written_only_in_the_cell_folder_or_the_plist: [
        ("reports.py", "def f(p): open(p, 'w').close()"), ("reports.py", "def f(p, q): p.replace(q)"),
        ("reports.py", "def f(p, q): p.copy(q)"),
        ("reports.py", "from tesseract_gate import release\ndef f(p, q): release.shutil.copy(p, q)"),
        (STORE, "def f(c, p): c.execute('VACUUM INTO ?', (p,))")]}


@pytest.mark.parametrize("notices, module, added", [(test, *way) for test, ways in WAYS.items() for way in ways],
                         ids=[f"{module}: {added}" for ways in WAYS.values() for module, added in ways])
def test_a_way_around_a_rule_is_noticed(monkeypatch, notices, module, added):
    """The control for the rules above, which only read: nothing that is added here ever runs."""
    text = (SENSE / module).read_text(encoding="utf-8")
    changed = Source(module, f"{text}\n\n{added}\n")
    monkeypatch.setitem(globals(), "SOURCES", [changed if source.name == module else source for source in SOURCES])
    with pytest.raises(AssertionError):
        notices()


# --- arguments and contents ------------------------------------------------------------------------------------------

class Kernel:
    """Stands in for the kernel organ over a table: pid -> (parent, identity, path, arguments, working directory)."""

    def __init__(self, table: dict) -> None:
        self.table = table

    def list_pids(self):
        return sorted(self.table)

    def key(self, pid):
        return ExecKey(pid, 1_000_000 + pid, 1) if pid in self.table else None

    def exec_gen(self, pid):
        return 1

    def proc(self, pid):
        return SimpleNamespace(pid=pid, ppid=self.table[pid][0], uid=os.geteuid(), start_us=1_000_000 + pid)

    def identity(self, pid):
        return self.table[pid][1]

    def path(self, pid):
        return self.table[pid][2]

    def args_cwd(self, pid):
        return tuple(self.table[pid][3]), self.table[pid][4]

    def responsible(self, pid):
        return pid


LAUNCHD = (0, Identity("platform", "platform", "com.example.launchd", "01" * 20), "/sbin/launchd", (), "/")
BUILT = Identity("local", None, "tool", "ab" * 20)
FOLDERS = ("work", "Documents/work")                      # one the cell may read, and one the system guards

# The marked argument where no path is looked for, in any shape; and where one is, only shapes that are no script's
# path: the path of a script is the one piece of an argument that may be stored.
_SHAPES = ("{}", "--token={}", "-p{}", "{}=1", "{}; sleep 1", "print('{}')", "/private/tmp/{}", "{}=1.py", "a;{}.sh",
           "https://192.0.2.1/{}.js", "{}.txt")
_PATHS = ("{}.py", "./{}.sh", "/Users/other/{}.rb", "work/{}.js", "{} x.command")
_no_path = st.sampled_from(_SHAPES).map(lambda shape: shape.format(ARGUMENT))
_anything = st.sampled_from(_SHAPES + _PATHS).map(lambda shape: shape.format(ARGUMENT))
_family = st.sampled_from(sorted(executions.FAMILIES))


@pytest.fixture(scope="module")
def owner(tmp_path_factory) -> Path:
    """A home with the same scripts in both folders."""
    home = tmp_path_factory.mktemp("owner").resolve() / "home"
    for folder in FOLDERS:
        (home / folder).mkdir(parents=True)
        for ext in executions.SCRIPT_EXTS:
            (home / folder / f"job{ext}").write_text(f"# {CONTENT}\n")
    return home


def _told(owner: Path, folder: str | None, name: str, *arguments: str) -> tuple[str, str | None]:
    """What the organ tells and keeps of a program with this name, started with these arguments in this folder; and the
    script it names."""
    running = {1: LAUNCHD, 7: (1, BUILT, f"/opt/x/{name}", (name, *arguments), f"{owner}/{folder}" if folder else None)}
    organ = executions.ExecutionOrgan(Kernel(running), safety.Guard(owner), os.geteuid(), {}, cell_pid=-1)
    events = organ.poll(START)
    stored = [[event.kind, event.subject, dict(event.attrs)] for event in events]
    return json.dumps([stored, organ.snapshot(), organ.subject_of(7)]) + repr(vars(organ)), events[-1].attrs["script"]


@given(family=_family, folder=st.sampled_from((*FOLDERS, None)), ext=st.sampled_from(executions.SCRIPT_EXTS),
       form=st.sampled_from(("a script", "nothing it knows", "no interpreter")), absolute=st.booleans(), data=st.data())
def test_no_stored_event_holds_arguments_or_content(owner, family, folder, ext, form, absolute, data):
    """Whatever an interpreter is started with, what is stored of its arguments is the path of the script it runs, and
    of the script a digest."""
    marked = data.draw(st.lists(_no_path if form == "nothing it knows" else _anything, min_size=1, max_size=4))
    if form == "a script":
        marked.insert(0, f"{owner}/{folder or FOLDERS[0]}/job{ext}" if absolute else f"job{ext}")
    told, script = _told(owner, folder, "tool" if form == "no interpreter" else family, *marked)
    assert ARGUMENT not in told and CONTENT not in told
    if form != "nothing it knows":                         # so the arguments were read, and rightly
        assert (script is not None) == (form == "a script"), script


@pytest.mark.parametrize("family", sorted(executions.FAMILIES))
def test_code_given_to_an_interpreter_is_forgotten(owner, family):
    """Every way to give it code, or none at all: `-c CODE`, `-e CODE`, a module, standard input. Nothing of it is told
    and nothing kept, also where the code looks like a script in a folder that the cell may not look into."""
    for option in sorted(executions.STOP_OPTIONS[family]):
        for folder in (*FOLDERS, None):
            told, script = _told(owner, folder, family, option, f"{ARGUMENT}.py", f"/Users/other/{ARGUMENT}.sh")
            assert ARGUMENT not in told and script is None, option


# --- rules that no organ's own tests hold -----------------------------------------------------------------------------

BODY = ("model", "safety", "store", "evidence", "rules", "evaluate", "page", "reports")
_IMPORT_AS = """
import importlib, os, sys
names = sys.argv[2:]
for name in names:                              # the standard library, as it is on this system
    importlib.import_module(name)
for name in [name for name in sys.modules if name.partition(".")[0] == "tesseract_gate"]:
    del sys.modules[name]
sys.platform = sys.argv[1]
if hasattr(os, "O_NOFOLLOW_ANY"):
    del os.O_NOFOLLOW_ANY                       # macOS alone has it
for name in names:
    importlib.import_module(name)
print(len(names))
"""


@pytest.mark.parametrize("platform", ["linux", "win32"])
def test_body_modules_import_off_macos(platform):
    """Each of them first in turn, so that none leans on what another has imported."""
    names = [f"tesseract_gate.sense.{name}" for name in BODY]
    for at in range(len(names)):
        turned = names[at:] + names[:at]
        done = subprocess.run([sys.executable, "-c", _IMPORT_AS, platform, *turned], capture_output=True, text=True,
                              timeout=60)
        assert (done.returncode, done.stdout) == (0, f"{len(names)}\n"), done.stderr


def _readme() -> str:
    """The section about the cell."""
    return (TESTS.parent / "README.md").read_text(encoding="utf-8").partition("## Self-perception")[2]


def test_the_readme_shows_the_rules_the_cell_comes_with():
    """The owner tunes from that text; and every fact that a report can name is explained there."""
    page = _readme()
    shown, = re.findall(r"```json\n(.*?)```", page, re.DOTALL)
    assert rules.parse(shown.encode()) == rules.load(None)
    assert [fact for fact in FACTS if not re.search(rf"^\|.*`{fact}`.*\|", page, re.MULTILINE)] == []


def test_the_readme_quotes_status_as_it_speaks(tmp_path, monkeypatch):
    """After the first install the owner compares the page with these lines."""
    page, at = _readme(), calendar.timegm((2027, 3, 1, 8, 15, 0))
    quoted, = re.findall(r"```text\n(.*?)\n *```", page, re.DOTALL)
    with contextlib.closing(store.Store.open(tmp_path / "sense")) as record:
        record.add_event(Event(at, "organ_failure", "organ:self", {"why": "it broke"}))
        record.add_event(Event(at, "clock_set", "observer", {"by": 60 * 3600}))
        for key, value in {"last_tick": at, "last_count": 640, "cost_permille": 11, "cost_at": at - 300,
                           "clock_offset": 60 * 3600, "rules_used": f"packaged:{rules.load(None).id}"}.items():
            record.meta_set(key, str(value))
    monkeypatch.setattr(reports, "_system_count", lambda: 643)
    status = reports.status(tmp_path / "sense", at + 12)
    assert {line.strip() for line in quoted.splitlines()} <= set(status.splitlines())
    for start in ("organs whose newest event of the last hour is a failure: ", "the clock was set 2 days 12 h ahead: ",
                  "gaps: "):
        assert f"`{start}…`" in page and re.search(f"^{re.escape(start)}", status, re.MULTILINE), start
    with contextlib.closing(store.Store.open(tmp_path / "sense")) as record:
        for n in range(12):                                # a night on which the Mac woke for a minute, again and again
            record.add_event(Event(at + 3600 * (n + 1), "gap", "observer", {"from": at + 3600 * n + 60}))
        record.meta_set("stretch", "2")
        record.meta_set("rules_used", f"own:{'ab' * 32}")
    status = " ".join(unfolded(reports.status(tmp_path / "sense", at + 13 * 3600)))
    for words in ("polling slowed ×2", "with 11 short looks between", "your rules.json", "not running"):
        assert f"`{words}`" in page and words in status, words


def test_every_organ_starts_from_its_snapshot(tmp_path):
    """Decision 7. Nothing is polled here: this is only how `live_organs` builds them."""
    held = {"executions": {"7.1000007.1": "program:platform:com.example.tool"}, "connections": {},
            "startup": {"/Library/LaunchAgents/com.example.a.plist": "11" * 32},
            "self": {selfwatch.BASELINE: "taken", "package": "22" * 32},
            "signins": {"33" * 32: "signin:alice@(local)"}}
    with contextlib.closing(store.Store.open(tmp_path / "sense")) as record:
        for name, rows in held.items():
            record.snapshot_set(name, rows)
        organs = observer.live_organs(Home(tmp_path), record, safety.Guard(tmp_path.resolve()))
        assert {name: organ.snapshot() for name, organ in organs.items()} == held


@pytest.mark.parametrize("why", [{"readable": False, "why": "not_a_plist"}, {"inline": True}],
                         ids=["not read", "inline code"])
def test_an_item_that_joins_nothing_joins_no_earlier_start_either(why):
    """Decision 6, in the order that is usual: launchd's start is seen before its item. An item that was not read, or
    that runs code from inside its own file, gives a program no evidence, whatever name stands in it. (The controls: one
    that was followed to its end does; and so does one that was not, for it joins by the text it holds.)"""
    program = "/Users/someone/bin/tool"

    def scored(**state):
        engine = evidence.Engine(rules.load(None))
        engine.apply(exec_start(START, code(1), path=program, launchd_child=True))
        item = startup_item(START + 60, **state)               # without a name when it was not read: here it gets one
        item = dataclasses.replace(item, attrs={**item.attrs, "program": program})
        return {verdict.subject for verdict in engine.apply(item).verdicts if verdict.subject == code(1)}

    assert scored() == {code(1)} and scored(**why) == set()
    assert scored(readable=False, why="unfollowed:bad_path") == {code(1)}


# --- a whole cell, and what it does ----------------------------------------------------------------------------------

LSOF = "p60\ncpython\nf5\ntIPv4\nPTCP\nn192.0.2.10:51000->203.0.113.60:443\nTST=ESTABLISHED\n" \
       "p70\nctool\nf5\ntIPv4\nPTCP\nn192.0.2.10:51001->203.0.113.70:443\nTST=ESTABLISHED"
LAST = "alice      ttys003  198.51.100.4           Fri Jan 15 08:00   still logged in\n\nwtmp begins Fri Jan  1 08:00"
PYTHON = Identity("platform", "platform", "com.apple.python3", "02" * 20)
VENDOR = Identity("team", "EXAMPLE123", "com.example.updater", "03" * 20)
WRITING = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND


def _place(path, folder=-1) -> str:
    """The absolute path a call goes to. `open` does not tell a hook which folder a bare name lies in: it stays bare."""
    if isinstance(path, int):
        if hasattr(fcntl, "F_GETPATH"):
            return os.fsdecode(fcntl.fcntl(path, fcntl.F_GETPATH, bytes(1024)).rstrip(b"\0"))
        return os.readlink(f"/proc/self/fd/{path}")
    text = os.fsdecode(path)
    if text.startswith("file:"):                           # as SQLite is asked
        text = urllib.parse.unquote(text[5:].partition("?")[0])
    return text if text.startswith("/") or not isinstance(folder, int) or folder < 0 else f"{_place(folder)}/{text}"


def _noted(event: str, args: tuple) -> list[tuple[str, str]]:
    """What an audit event says: a path that was `changed` or `read`, and `plainly` when not by `os.open`; a program
    that was `started`; or something `sent`."""
    if event == "open":
        if isinstance(args[0], int):                       # a descriptor: opened before this, or a pipe
            return []
        place, writing = _place(args[0]), isinstance(args[2], int) and args[2] & WRITING
        return [("changed" if writing else "read", place)] + [("plainly", place)] * (args[1] is not None)
    if event in ("os.listdir", "os.scandir"):
        return [("read", _place(args[0]))]
    if event in ("os.rename", "os.link"):
        return [("changed", _place(args[0], args[2])), ("changed", _place(args[1], args[3]))]
    if event in ("os.remove", "os.rmdir", "os.mkdir", "os.chmod", "os.chown", "os.utime"):
        return [("changed", _place(args[0], args[-1]))]
    if event == "os.symlink":                              # the new name, not what it leads to
        return [("changed", _place(args[1], args[2]))]
    if event in ("sqlite3.connect", "os.truncate"):
        return [("changed", _place(args[0]))]
    if event.startswith(("shutil.", "tempfile.")):
        return [("changed", event)]
    if event in ("subprocess.Popen", "os.posix_spawn", "os.exec", "os.spawn", "os.system", "os.fork", "os.forkpty"):
        return [("started", str(args[0]) if args else event)]
    if event in ("os.kill", "os.killpg", "signal.pthread_kill") or event.startswith(("socket.", "http.", "urllib.")):
        return [("sent", event)]
    return []


def _tree(root: Path) -> dict[str, str]:
    """Every file, link and folder below `root`, with what is in it."""
    return {str(path): os.readlink(path) if path.is_symlink() else "" if path.is_dir() else path.read_bytes().hex()
            for path in root.rglob("*")}


def test_the_hook_notes_where_a_call_goes():
    assert _noted("os.symlink", ("/a/target", "/b/name", -1)) == [("changed", "/b/name")]
    assert _noted("os.rename", ("/a/old", "/b/new", -1, -1)) == [("changed", "/a/old"), ("changed", "/b/new")]
    assert _noted("open", ("/a/file", "r", os.O_RDONLY)) == [("read", "/a/file"), ("plainly", "/a/file")]
    assert _noted("open", ("/a/file", None, os.O_WRONLY | os.O_CREAT)) == [("changed", "/a/file")]
    assert _noted("sqlite3.connect", ("file:/a/my%20record?mode=ro",)) == [("changed", "/a/my record")]


GUARDED = ("home/Downloads", "home/Documents", "home/Library/Application Support")


class Life:
    """A cell's life among stand-ins, in a process that is thrown away afterwards: so nothing is ever put back. An audit
    hook notes what Python is asked to do while the cell is at work, and not while the world around it moves on. It
    hears of no `stat`, `lstat`, `readlink` or `access`: `sense_touch` judges those, and every other call that goes to a
    path, as they are made."""

    def __init__(self, root: Path) -> None:
        self.root, self.home, self.gate, self.cell = root, root / "home", Home(root / "gate"), root / "gate" / "sense"
        self.agents = self.home / "Library" / "LaunchAgents"
        self.wall, self.mono = float(START), 1000.0
        self.noted: set[tuple[str, str]] = set()
        self.at_work = False
        self._make_the_world()
        self._stand_in()
        self.before = _tree(root)
        self.looks: list[tuple[str, str | None]] = []
        guarded = sense_touch.guarded_ids([root / folder for folder in GUARDED])
        self.touches = sense_touch.record(SimpleNamespace(setattr=setattr), self.looks, guarded)
        sys.addaudithook(lambda event, args: self.noted.update(_noted(event, args)) if self.at_work else None)

    def _make_the_world(self) -> None:
        """A script and programs with a secret inside, and a secret among the arguments of what runs."""
        for path in ("home/bin/job.py", "home/Downloads/tool", "home/Documents/item.plist", "gate/keys/sign.key",
                     "home/Library/Application Support/Vendor/updater", "home/Library/LaunchAgents/readme",
                     "gate/config.toml", f"gate/trust/certs/{'0a' * 32}/{'0b' * 16}.json", "system/readme",
                     "tools/readme", "elsewhere/readme", "tool/bin/python3", "tool/lib/tesseract_gate/__init__.py"):
            (self.root / path).parent.mkdir(parents=True, exist_ok=True)
            (self.root / path).write_text(f"# {CONTENT}\n")
        job = ("/usr/bin/python3", f"{self.home}/bin/job.py", f"--token={ARGUMENT}")
        self._item("job", ProgramArguments=list(job), EnvironmentVariables={"TOKEN": ARGUMENT})
        updater = f"{self.home}/Library/Application Support/Vendor/updater"
        self._item("updater", ProgramArguments=[updater, ARGUMENT])
        (self.agents / "com.example.linked.plist").symlink_to(self.home / "Documents" / "item.plist")
        self.running = {1: LAUNCHD, 60: (1, PYTHON, "/usr/bin/python3", job, "/"),
                        61: (60, PYTHON, "/usr/bin/python3", ("python3", "-c", ARGUMENT), str(self.home)),
                        62: (1, VENDOR, updater, (updater, ARGUMENT), "/")}

    def _item(self, name: str, **values) -> None:
        label = f"com.example.{name}"
        (self.agents / f"{label}.plist").write_bytes(plistlib.dumps({"Label": label, **values}))

    def _stand_in(self) -> None:
        """For the kernel, the tools, the clocks, the terminal, the account and the system's own startup folders."""
        sys.platform = "darwin"                             # whatever needs macOS has a stand-in here
        os.chdir(self.root / "elsewhere")                   # so that a relative path shows
        processes = Kernel(self.running)
        for name in ("list_pids", "key", "exec_gen", "proc", "identity", "path", "args_cwd", "responsible"):
            setattr(kernel, name, getattr(processes, name))
        startup.FOLDERS = lambda home: [(self.agents, "user-agent"), (self.root / "system", "daemon")]
        safety.Guard.kernel_nofollow = property(lambda guard: True)
        for name, script in (("lsof", f"cat <<'END'\n{LSOF}\nEND"), ("last", f"cat <<'END'\n{LAST}\nEND"),
                             ("launchctl", 'case "$1" in bootstrap) exit 0;; print) exit 113;; *) exit 3;; esac')):
            tool = self.root / "tools" / name
            tool.write_text(f"#!/bin/sh\n{script}\n")
            tool.chmod(0o700)
            safety.TOOLS[name] = str(tool)
        observer.live_clock = lambda: observer.Clock(lambda: self.wall, lambda: self.mono, lambda: self.mono)
        observer.time, observer.SLEEP = SimpleNamespace(sleep=self._pass), 60.0      # `subprocess` keeps the real one
        prompts.interactive, install.os.getuid, install.account_home = lambda: True, lambda: 501, lambda uid: self.home

    def _pass(self, seconds: float) -> None:
        self.wall += seconds
        self.mono += seconds

    @contextlib.contextmanager
    def _work(self, at_work: bool = True) -> Iterator[None]:
        before, self.at_work = self.at_work, at_work
        try:
            yield
        finally:
            self.at_work = before

    def _a_minute_later(self) -> bool:
        """The loop asks this after every tick: whether to stop. Meanwhile the world moves on."""
        minutes = round((self.mono - 1000) / 60)
        with self._work(False):
            if minutes == 3:                                # a program from the downloads folder, and its startup item
                program = str(self.home / "Downloads" / "tool")
                self.running[70] = (1, BUILT, program, ("tool", ARGUMENT), "/")
                del self.running[61]
                self._item("tool", Program=program)
            if minutes == 6:
                self.gate.config_file.write_text(f"# changed: {CONTENT}\n")
        return minutes >= 15                                # until every organ has looked again, and the cost is known

    def lead(self) -> dict:
        """Installed, at work for a quarter of an hour, reported on, begun again on a record that broke, and removed."""
        now = START + 900
        python, package = self.root / "tool" / "bin" / "python3", self.root / "tool" / "lib" / "tesseract_gate"
        with self._work():
            codes = [install.install(self.gate, self.home, python, package),
                     observer.run(self.gate, stop=self._a_minute_later)]
            pages = [reports.status(self.cell, now), reports.report(self.cell, "2027-01-15", now, every=True),
                     reports.evaluation(self.cell, rules.load(None), None)[0]]
        kept = b"".join(path.read_bytes() for path in self.cell.iterdir())
        with contextlib.closing(store.Store.open_readonly(self.cell)) as record:
            words = {event.kind: sorted(event.attrs) for event in record.events()}
        (self.cell / "sense.db").write_bytes(b"no record " * 999)
        with self._work():
            codes += [observer.run(self.gate, once=True)]
            store.drop_old_aside(self.cell, now + 31 * 86_400)
            codes += [install.uninstall(self.home)]
        led = {"codes": codes, "noted": sorted(self.noted), "pages": pages, "kept": kept.hex(), "words": words,
               "touches": sorted(set(self.touches)),
               "looks": sorted({name for name, path in self.looks if (path or "").endswith("bin/job.py")})}
        return {**led, "before": self.before, "after": _tree(self.root)}        # which looks at everything itself


@pytest.fixture(scope="module")
def life(tmp_path_factory) -> SimpleNamespace:
    root = tmp_path_factory.mktemp("life").resolve()
    env = {**os.environ, "HOME": str(root / "home"), "PYTHONDONTWRITEBYTECODE": "1"}
    done = subprocess.run([sys.executable, __file__, str(root)], capture_output=True, text=True, timeout=120, env=env)
    assert done.returncode == 0, done.stderr
    led = SimpleNamespace(**json.loads(done.stdout), root=root, said=done.stderr, cell=f"{root}/gate/sense",
                          agents=f"{root}/home/Library/LaunchAgents")
    led.noted = {kind: {what for noted, what in led.noted if noted == kind}
                 for kind in ("changed", "read", "plainly", "started", "sent")}
    return led


def test_the_living_cell_saw_what_there_was(life):
    """The control for the tests below: each organ was at work, and so was the installer."""
    assert life.codes == [0, 0, 0, 0] and "installed: " in life.said and "removed: " in life.said
    status, report, bar = (" ".join(" ".join(unfolded(page)).split()) for page in life.pages)
    assert "observer: running" in status and "processes at the last look: 4 " in status
    for words in ("would act script", 'home/bin/job.py"', "would act code abababababababab at", 'home/Downloads/tool"',
                  '"203.0.113.70:443"', 'com.example.linked.plist"', 'sign-in of "alice" from "198.51.100.4"',
                  'changed "config.toml"', 'Application Support/Vendor/updater"', 'com.example.updater.plist"'):
        assert words in report, words
    assert bar.startswith("the bar cannot be judged yet")


def test_a_living_cell_changes_files_only_in_its_folder_and_at_its_plist(life):
    plist = f"{life.agents}/{install.LABEL}.plist"
    inside, outside = set(), set()
    for path in life.noted["changed"]:
        (inside if path == life.cell or path.startswith(f"{life.cell}/") else outside).add(path)
    temporary = {path for path in outside if install.TEMPORARY.fullmatch(path.removeprefix(f"{life.agents}/"))}
    made_if_missing = {str(Path(life.cell).parent), life.agents, str(Path(life.agents).parent)}
    assert inside and temporary and outside - temporary - made_if_missing == {plist, os.devnull}  # that one: subprocess
    # And by what is on the disk: apart from the cell's folder, only what the world itself did.
    differ = {path for path in life.before.keys() | life.after.keys() if life.before.get(path) != life.after.get(path)}
    assert {path for path in differ if not path.startswith(life.cell)} == {
        f"{life.root}/gate/config.toml", f"{life.agents}/com.example.tool.plist"}


def test_a_living_cell_starts_only_its_tools_and_sends_nothing(life):
    assert life.noted["started"] == {f"{life.root}/tools/{name}" for name in ("lsof", "last", "launchctl")}
    assert life.noted["sent"] == set()


def test_a_living_cell_touches_nothing_the_system_guards(life):
    """Not even with a look, though a program runs from Downloads, one from Application Support, and items name both. In
    the whole world around the cell nothing is opened but by `os.open`: by the guard, and by the store for its own."""
    assert life.looks == ["lstat", "open"]                  # a script that it may read was looked at and read
    guarded = tuple(f"{life.root}/{folder}" for folder in GUARDED)
    assert life.touches == [] and [path for path in life.noted["read"] if path.startswith(guarded)] == []
    assert [path for path in life.noted["plainly"] if path.startswith(f"{life.root}/")] == []


def test_a_living_cell_keeps_no_argument_and_no_content(life):
    """In no byte of its folder (the record, its log, its locks), and in nothing it said."""
    kept = bytes.fromhex(life.kept)
    assert b"home/bin/job.py" in kept and b"com.example.linked" in kept            # what it does keep of them
    for secret in (ARGUMENT, CONTENT):
        assert secret.encode() not in kept and secret not in "".join(life.pages) + life.said


def test_the_recorded_stream_speaks_as_the_organs_do(life):
    """The story of the end-to-end tests is made up; its words are not. Its events have the attributes that the same
    organs gave here, no more and no fewer. (An organ's failure has its reason, and what else the organ adds.)"""
    stream = json.loads((TESTS / "sense_fixtures" / "stream.json").read_text(encoding="utf-8"))
    told = {event["kind"]: sorted(event["attrs"]) for event in stream["events"]}
    assert told.pop("organ_failure") == ["why"]
    assert told.items() <= life.words.items() and len(told) == 6


# --- the planted defects ---------------------------------------------------------------------------------------------

def test_planted_defects_all_fail():
    """Each of them is a rule broken, and the tests named for it must notice."""
    command = [sys.executable, str(TESTS / "planted_defects.py")]
    with subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True) as script:
        try:
            said, _ = script.communicate(timeout=600)
        finally:
            if script.poll() is None:
                script.terminate()                          # it ends its own children first
    assert script.returncode == 0, said


if __name__ == "__main__":
    print(json.dumps(Life(Path(sys.argv[1])).lead()))
