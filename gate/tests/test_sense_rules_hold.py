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
import contextlib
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
from hypothesis import given
from hypothesis import strategies as st
from sense_helpers import code, exec_start, startup_item

from tesseract_gate import prompts
from tesseract_gate.home import Home
from tesseract_gate.sense import evidence, install, observer, reports, rules, safety, store
from tesseract_gate.sense.model import FACTS, ExecKey, Identity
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

    def __init__(self, name: str, text: str) -> None:
        self.name, self.tree = name, ast.parse(text)
        package = ["tesseract_gate", "sense", *name.split("/")[:-1]]
        self.imports: list[str] = []                     # everything imported, by its full name
        self._names: dict[str, str] = {}                 # a name in the module -> its full name
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    self.imports.append(alias.name)
                    top = alias.name.partition(".")[0]
                    self._names[alias.asname or top] = alias.name if alias.asname else top
            elif isinstance(node, ast.ImportFrom):
                above = package[:len(package) - node.level + 1] if node.level else []
                for alias in node.names:
                    full = ".".join([*above, *filter(None, [node.module]), alias.name])
                    self.imports.append(full)
                    self._names[alias.asname or alias.name] = full

    def nodes(self, kind: type) -> list:
        return [node for node in ast.walk(self.tree) if isinstance(node, kind)]

    def full(self, node: ast.AST) -> str | None:
        """The full name an expression spells when it begins with an imported name, `os.path.exists`, or is one of the
        built-ins that matter here."""
        parts = []
        while isinstance(node, ast.Attribute):
            parts.append(node.attr)
            node = node.value
        if not isinstance(node, ast.Name) or node.id not in self._names and (parts or node.id not in _BUILTINS):
            return None
        return ".".join([self._names.get(node.id, node.id), *reversed(parts)])

    def uses(self, node: ast.AST | None = None) -> Iterator[tuple[str, int]]:
        """Every full name in the module at its longest, with its line. `getattr(os, "kill")` spells `os.kill`."""
        node = self.tree if node is None else node
        full, inside = self.full(node), ast.iter_child_nodes(node)
        if isinstance(node, ast.Call) and self.full(node.func) == "getattr" and isinstance(node.args[1], ast.Constant):
            owner, inside = self.full(node.args[0]), node.args
            full = None if owner is None else f"{owner}.{node.args[1].value}"
        if full is not None:
            yield full, node.lineno
        else:
            for child in inside:
                yield from self.uses(child)


SOURCES = [Source(path.relative_to(SENSE).as_posix(), path.read_text(encoding="utf-8"))
           for path in sorted(SENSE.rglob("*.py"))]


def _found(pattern: str) -> dict[str, set[str]]:
    """The names imported or used in sense/ that match, by module."""
    found: dict[str, set[str]] = {}
    for source in SOURCES:
        for name in (*source.imports, *(name for name, _ in source.uses())):
            if re.fullmatch(pattern, name):
                found.setdefault(source.name, set()).add(name)
    return found


def _attributes(names: set[str], modules_without=()) -> set[tuple[str, str]]:
    """Where an attribute of one of these names is asked for, on whatever: (module, the whole expression)."""
    return {(source.name, ast.unparse(node)) for source in SOURCES if source.name not in modules_without
            for node in source.nodes(ast.Attribute) if node.attr in names}


def test_a_name_is_seen_however_it_is_spelled():
    """The control for the tests below."""
    for text in ("import os\nos.kill(1, 9)", "import os as o\nf = o.kill", "from os import kill as k\nk(1, 9)",
                 "def f():\n    from os import kill\n", 'import os\ngetattr(os, "kill")(1, 9)',
                 "import os\nx = [lambda: getattr(os, 'kill', None)]"):
        source = Source("organs/planted.py", text)
        assert "os.kill" in {*source.imports, *(name for name, _ in source.uses())}, text
    source = Source("organs/planted.py", "from .. import alerts\nfrom ...feed import Feed\nimport os.path\nx = open")
    assert source.imports == ["tesseract_gate.sense.alerts", "tesseract_gate.feed.Feed", "os.path"]
    assert [name for name, _ in source.uses()] == ["open"]


SENDS = {"kill", "killpg", "pthread_kill", "raise_signal", "pidfd_send_signal", "send_signal", "terminate", "abort",
         "alarm", "setitimer"}


def test_sense_sends_no_signal():
    """`signal.signal`, to receive one, is all that sense knows of them. The names count on any object: a module, a
    process that `subprocess` started, the C library."""
    assert _attributes(SENDS) == set()
    assert _found(rf"(.*\.)?({'|'.join(SENDS)})") == {}
    assert _found(r"signal(\..*)?") == {"observer.py": {"signal", "signal.signal", "signal.SIGINT", "signal.SIGTERM"}}


def test_subprocess_is_imported_only_in_safety():
    """A command starts only in `safety.run_tool`, and each of the three tools has one module that asks for it."""
    starts = _found(r"(subprocess|_posixsubprocess|multiprocessing|concurrent|pty)(\..*)?"
                    r"|os\.(system|popen|fork\w*|exec\w*|spawn\w*|posix_spawn\w*|startfile)")
    assert set(starts) == {"safety.py"}
    assert {name.partition(".")[0] for name in starts["safety.py"]} == {"subprocess"}
    guard, = [source for source in SOURCES if source.name == "safety.py"]
    runner, = [node for node in guard.nodes(ast.FunctionDef) if node.name == "run_tool"]
    lines = [line for name, line in guard.uses() if name.startswith("subprocess")]
    assert lines and runner.lineno < min(lines) and max(lines) <= runner.end_lineno
    asked = {(source.name, ast.literal_eval(call.args[0])) for source in SOURCES for call in source.nodes(ast.Call)
             if (source.full(call.func) or "").endswith("safety.run_tool")}
    assert asked == {("install.py", "launchctl"), ("organs/connections.py", "lsof"), ("organs/signins.py", "last")}
    assert set(safety.TOOLS) == {"launchctl", "last", "lsof"}


CONNECTS = ("socket", "ssl", "select", "selectors", "http", "urllib", "ftplib", "smtplib", "poplib", "imaplib",
            "telnetlib", "nntplib", "asyncio", "socketserver", "xmlrpc", "webbrowser", "_socket", "_ssl")


def test_sense_imports_nothing_that_acts_or_sends():
    """No module that can connect, and of the gate itself only the three that act on nothing: so no alerts, no log, no
    quarantine, no feed and no advisories."""
    able = _found(rf"({'|'.join(CONNECTS)})(\..*)?")
    # The one part of urllib that opens no connection: the store quotes its path for SQLite's `file:` URI with it.
    assert {module: {".".join(name.split(".")[:2]) for name in names} for module, names in able.items()} == {
        "store.py": {"urllib.parse"}}
    ours = {name for source in SOURCES for name in source.imports if name.partition(".")[0] == "tesseract_gate"}
    outside = {".".join(name.split(".")[:2]) for name in ours} - {"tesseract_gate.sense"}
    assert outside == {"tesseract_gate.home", "tesseract_gate.prompts", "tesseract_gate.release"}
    others = {name.partition(".")[0] for source in SOURCES for name in source.imports} - {"tesseract_gate"}
    assert others <= sys.stdlib_module_names


def test_only_the_kernel_organ_reaches_the_c_library_and_only_to_ask():
    """`ctypes` could call anything. The six functions that are called answer questions; `sysctl`, which could also
    set a value, is never given one. (Which operations `csops` gets is tested with the organ.)"""
    assert set(_found(r"_?ctypes(\..*)?|cffi(\..*)?|_cffi_backend")) == {"organs/kernel.py"}
    organ, = [source for source in SOURCES if source.name == "organs/kernel.py"]
    reached = {node.attr for node in organ.nodes(ast.Attribute) if ast.unparse(node.value) in ("lib", "_libs()")}
    assert reached == {"proc_listallpids", "proc_pidinfo", "proc_pidpath", "csops", "sysctl",
                       "responsibility_get_pid_responsible_for_pid"}
    asked = [call.args[4:] for call in organ.nodes(ast.Call)
             if isinstance(call.func, ast.Attribute) and call.func.attr == "sysctl"]
    assert [[ast.unparse(value) for value in values] for values in asked] == [["None", "0"]] * 2


def test_no_call_hides_its_name():
    """What these tests read is what runs: no name is made up at run time, and no module that could act is handed
    around as a value."""
    assert _found(r"getattr|setattr|delattr|eval|exec|compile|globals|locals|vars|__import__|sys\.modules"
                  r"|(builtins|runpy|code|importlib(?!\.resources))(\..*)?|operator\.(attrgetter|methodcaller)") == {}
    assert _attributes({"__dict__", "__globals__", "__builtins__", "__getattribute__", "__subclasses__"}) == set()
    bare = {(source.name, name) for source in SOURCES for name, _ in source.uses()
            if name in ("os", "sys", "signal", "subprocess", "ctypes", "sqlite3", "importlib.resources")}
    assert bare == set()


OWN_FILES = ("safety.py", "store.py", "rules.py", "install.py")         # the guard, and who opens the cell's own files
ASKS = {"exists", "is_file", "is_dir", "is_symlink", "is_mount", "stat", "lstat", "read_bytes", "read_text", "iterdir",
        "glob", "rglob", "walk", "readlink", "samefile", "resolve", "open"}                    # methods of a Path


def test_organs_make_no_file_system_call_of_their_own():
    """Everything else asks the guard, or the store for its own record."""
    calls = _found(r"open|(io|glob|shutil|tempfile|fileinput|linecache|mmap)(\..*)?"
                   r"|os\.(open|stat|lstat|statvfs|readlink|listdir|scandir|walk|fwalk|access|getxattr|listxattr|chdir)"
                   r"|os\.path\.(l?exists|is(file|dir|link|mount|junction)|realpath|get\w+|same\w+)")
    assert {module: names for module, names in calls.items() if module not in OWN_FILES} == {}
    assert _attributes(ASKS, OWN_FILES) == {
        ("organs/executions.py", "guard.resolve"), ("organs/startup.py", "guard.resolve"),
        ("observer.py", "store.Store.open")}


WRITERS = {"install.py", "safety.py", "store.py"}
CHANGES = {"write_bytes", "write_text", "touch", "rename", "unlink", "remove", "rmdir", "mkdir", "chmod", "lchmod",
           "symlink_to", "hardlink_to"}


def _writes(source: Source, call: ast.Call) -> bool:
    """`open`, also a path's own, with a mode that is not plainly one for reading; and `Path.replace`, for the `replace`
    of a text takes two texts."""
    name = source.full(call.func) or ""
    method = call.func.attr if isinstance(call.func, ast.Attribute) else ""
    if method == "replace":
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
    folder; and the installer, whose one file is the startup item. Where they do is seen below, in the living cell."""
    calls = _found(r"os\.(O_(WRONLY|RDWR|CREAT|TRUNC|APPEND)|p?writev?|sendfile|fdopen|f?truncate|renames?|replace"
                   r"|unlink|remove(dirs|xattr)?|rmdir|mkdir|makedirs|mkfifo|mknod|link|symlink|[fl]?ch(mod|own|flags)"
                   r"|utime|setxattr)|sqlite3\.connect|(shutil|tempfile)(\..*)?")
    assert set(calls) == WRITERS and {module for module, names in calls.items() if "sqlite3.connect" in names} == {
        "store.py"}
    assert {module for module, _ in _attributes(CHANGES)} <= WRITERS
    assert {source.name for source in SOURCES for call in source.nodes(ast.Call) if _writes(source, call)} == set()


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


@given(family=_family, folder=st.sampled_from((*FOLDERS, None)), ext=st.sampled_from(executions.SCRIPT_EXTS),
       form=st.sampled_from(("a script", "code or standard input", "nothing it knows", "no interpreter")),
       absolute=st.booleans(), data=st.data())
def test_no_stored_event_holds_arguments_or_content(owner, family, folder, ext, form, absolute, data):
    """Whatever an interpreter is started with, what is stored of its arguments is the path of the script it runs, and
    of the script a digest."""
    marked = data.draw(st.lists(_no_path if form == "nothing it knows" else _anything, min_size=1, max_size=4))
    if form == "a script":
        marked.insert(0, f"{owner}/{folder or FOLDERS[0]}/job{ext}" if absolute else f"job{ext}")
    elif form == "code or standard input":
        marked.insert(0, data.draw(st.sampled_from(sorted(executions.STOP_OPTIONS[family]))))
    name = "tool" if form == "no interpreter" else family
    cwd = f"{owner}/{folder}" if folder else None
    organ = executions.ExecutionOrgan(Kernel({1: LAUNCHD, 7: (1, BUILT, f"/opt/x/{name}", (name, *marked), cwd)}),
                                      safety.Guard(owner), os.geteuid(), {}, cell_pid=-1)
    events = organ.poll(1_800_000_000)
    stored = json.dumps([[event.kind, event.subject, dict(event.attrs)] for event in events] +
                        [organ.snapshot(), organ.subject_of(7)])
    assert ARGUMENT not in stored and CONTENT not in stored and ARGUMENT not in repr(vars(organ))
    script = events[-1].attrs["script"]                    # so the arguments were read, and rightly
    if form != "nothing it knows":
        assert (script is not None) == (form == "a script"), script


# --- off macOS, at a start, and in the engine ------------------------------------------------------------------------

BODY = ("model", "safety", "store", "evidence", "rules", "evaluate", "reports")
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


def test_the_readme_shows_the_rules_the_cell_comes_with():
    """The owner tunes from that text; and every fact that a report can name is explained there."""
    page = (TESTS.parent / "README.md").read_text(encoding="utf-8").partition("## Self-perception")[2]
    shown, = re.findall(r"```json\n(.*?)```", page, re.DOTALL)
    assert rules.parse(shown.encode()) == rules.load(None)
    assert [fact for fact in FACTS if not re.search(rf"^\|.*`{fact}`.*\|", page, re.MULTILINE)] == []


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


@pytest.mark.parametrize("why", [{"readable": False, "why": "unfollowed:bad_path"}, {"inline": True}],
                         ids=["not followed", "inline code"])
def test_an_item_that_joins_nothing_joins_no_earlier_start_either(why):
    """Decision 6, in the order that is usual: launchd's start is seen before its item. An item that names a program and
    does not tell for certain what it starts gives that program no evidence. (The control: one that does tell.)"""
    def scored(**state):
        engine = evidence.Engine(rules.load(None))
        engine.apply(exec_start(START, code(1), path="/Users/someone/bin/tool", launchd_child=True))
        verdicts = engine.apply(startup_item(START + 60, program="/Users/someone/bin/tool", **state)).verdicts
        return {verdict.subject for verdict in verdicts if verdict.subject == code(1)}

    assert scored() == {code(1)} and scored(**why) == set()


# --- a whole cell, and what it does ----------------------------------------------------------------------------------

LSOF = "p60\ncpython\nf5\ntIPv4\nPTCP\nn192.0.2.10:51000->203.0.113.60:443\nTST=ESTABLISHED\n" \
       "p70\nctool\nf5\ntIPv4\nPTCP\nn192.0.2.10:51001->203.0.113.70:443\nTST=ESTABLISHED"
LAST = "alice      ttys003  198.51.100.4           Fri Jan 15 08:00   still logged in\n\nwtmp begins Fri Jan  1 08:00"
PYTHON = Identity("platform", "platform", "com.apple.python3", "02" * 20)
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
    """What an audit event says: a path that was `changed` or `read`, a program that was `started`, or `sent`."""
    if event == "open":
        if isinstance(args[0], int):                       # a descriptor: opened before this, or a pipe
            return []
        return [("changed" if isinstance(args[2], int) and args[2] & WRITING else "read", _place(args[0]))]
    if event in ("os.listdir", "os.scandir"):
        return [("read", _place(args[0]))]
    if event in ("os.rename", "os.link"):
        return [("changed", _place(args[0], args[2])), ("changed", _place(args[1], args[3]))]
    if event in ("os.remove", "os.rmdir", "os.mkdir", "os.chmod", "os.chown", "os.utime"):
        return [("changed", _place(args[0], args[-1]))]
    if event in ("sqlite3.connect", "os.truncate", "os.symlink"):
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


class Life:
    """A cell's life among stand-ins, in a process that is thrown away afterwards: so nothing is ever put back. An audit
    hook notes what Python is asked to do while the cell is at work, and not while the world around it moves on."""

    def __init__(self, root: Path) -> None:
        self.root, self.home, self.gate, self.cell = root, root / "home", Home(root / "gate"), root / "gate" / "sense"
        self.agents = self.home / "Library" / "LaunchAgents"
        self.wall, self.mono = float(START), 1000.0
        self.noted: set[tuple[str, str]] = set()
        self.at_work = False
        self._make_the_world()
        self._stand_in()
        sys.addaudithook(lambda event, args: self.noted.update(_noted(event, args)) if self.at_work else None)

    def _make_the_world(self) -> None:
        """A script and a program with a secret inside, and a secret among the arguments of what runs."""
        for path in ("home/bin/job.py", "home/Downloads/tool", "home/Documents/item.plist", "gate/keys/sign.key",
                     "gate/config.toml", "gate/trust/certs/a.json", "system/readme", "tools/readme", "elsewhere/readme",
                     "tool/bin/python3", "tool/lib/tesseract_gate/__init__.py", "home/Library/LaunchAgents/readme"):
            (self.root / path).parent.mkdir(parents=True, exist_ok=True)
            (self.root / path).write_text(f"# {CONTENT}\n")
        job = ("/usr/bin/python3", f"{self.home}/bin/job.py", f"--token={ARGUMENT}")
        self._item("job", ProgramArguments=list(job), EnvironmentVariables={"TOKEN": ARGUMENT})
        (self.agents / "com.example.linked.plist").symlink_to(self.home / "Documents" / "item.plist")
        self.running = {1: LAUNCHD, 60: (1, PYTHON, "/usr/bin/python3", job, "/"),
                        61: (60, PYTHON, "/usr/bin/python3", ("python3", "-c", ARGUMENT), str(self.home))}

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
        return minutes >= 15                                # long enough for a prune

    def lead(self) -> dict:
        """Installed, at work for a quarter of an hour, reported on, begun again on a record that broke, and removed."""
        before, now = _tree(self.root), int(START + 900)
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
        return {"codes": codes, "noted": sorted(self.noted), "pages": pages, "kept": kept.hex(), "words": words,
                "before": before, "after": _tree(self.root)}


@pytest.fixture(scope="module")
def life(tmp_path_factory) -> SimpleNamespace:
    root = tmp_path_factory.mktemp("life").resolve()
    env = {**os.environ, "HOME": str(root / "home"), "PYTHONDONTWRITEBYTECODE": "1"}
    done = subprocess.run([sys.executable, __file__, str(root)], capture_output=True, text=True, timeout=120, env=env)
    assert done.returncode == 0, done.stderr
    led = SimpleNamespace(**json.loads(done.stdout), root=root, said=done.stderr, cell=f"{root}/gate/sense",
                          agents=f"{root}/home/Library/LaunchAgents")
    led.noted = {kind: {what for noted, what in led.noted if noted == kind}
                 for kind in ("changed", "read", "started", "sent")}
    return led


def test_the_living_cell_saw_what_there_was(life):
    """The control for the tests below: each organ was at work, and so was the installer."""
    assert life.codes == [0, 0, 0, 0] and "installed: " in life.said and "removed: " in life.said
    status, report, bar = (" ".join(page.split()) for page in life.pages)          # the pages fold their lines
    assert "observer: running" in status and "processes at the last look: 3 " in status
    for words in ("would act script", 'home/bin/job.py"', "would act code abababababababab at", 'home/Downloads/tool"',
                  '"203.0.113.70:443"', 'com.example.linked.plist"', 'sign-in of "alice" from "198.51.100.4"',
                  'changed "config.toml"'):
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


def test_a_living_cell_opens_nothing_the_system_guards(life):
    guarded = (f"{life.root}/home/Downloads", f"{life.root}/home/Documents")
    assert f"{life.root}/home/bin/job.py" in life.noted["read"]
    assert {path for path in life.noted["read"] if path.startswith(guarded)} == set()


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
