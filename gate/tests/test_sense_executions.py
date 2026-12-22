import errno
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import unicodedata
from collections import Counter
from pathlib import Path

import pytest
import sense_touch
from sense_helpers import compile_c, wait_for

from tesseract_gate.sense import safety
from tesseract_gate.sense.model import ExecKey, Identity
from tesseract_gate.sense.organs import executions, kernel
from tesseract_gate.sense.organs.executions import ExecutionOrgan, recognise_script, script_argument

macos = pytest.mark.skipif(sys.platform != "darwin", reason="macOS organ")
UID = 501
CELL = 4242                                              # the cell's own pid in the fake-kernel tests
PYTHON = Identity("platform", "platform", "com.apple.python3", "aa" * 20)
BASH = Identity("platform", "platform", "com.apple.bash", "bb" * 20)
SLEEP = Identity("platform", "platform", "com.apple.sleep", "cc" * 20)
PERL = Identity("platform", "platform", "com.apple.perl", "dd" * 20)
NODE = Identity("team", "HX7739G8FX", "node", "ee" * 20)
PY_EXE = "/Library/Frameworks/Python3.framework/Versions/3.12/Resources/Python.app/Contents/MacOS/Python"
MARK = "SECRETMARKER"


def now() -> int:
    return int(time.time())


def sha(path: Path) -> str:
    return "script:sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def claim_subject(text: str) -> str:
    return "script:claim:" + hashlib.sha256(text.encode()).hexdigest()[:32]


@pytest.fixture
def home(tmp_path, monkeypatch):
    folder = tmp_path / "home"
    folder.mkdir()
    monkeypatch.setenv("HOME", str(folder))
    return folder


@pytest.fixture
def guard(home):
    return safety.Guard(home)


def write(path: Path, text: str = "print(1)\n") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def opened(seen, target: Path) -> list:
    real = os.path.realpath(target)
    return [p for n, p in seen if n in ("open", "builtins.open", "io.open") and p and os.path.realpath(p) == real]


# --- a fake kernel for the body tests -------------------------------------------------------------------------------

class Row:
    def __init__(self, pid, ppid, uid, start_us):
        self.pid, self.ppid, self.uid, self.start_us = pid, ppid, uid, start_us


class FakeKernel:
    """The kernel organ's functions over a table of processes; every call is counted."""

    def __init__(self):
        self.procs: dict[int, dict] = {}
        self.calls: Counter = Counter()
        self.listing: list[int] | None = None          # set to force the process list

    def add(self, pid, *, start=1_000_000, gen=1, ppid=1, uid=UID, identity=SLEEP, path="/bin/sleep", args=None,
            cwd="/", responsible=None, unreadable=False, norow=False, moved=False, explode=False, exec_in=None,
            gen_gone=False):
        self.procs[pid] = dict(start=start, gen=gen, ppid=ppid, uid=uid, identity=identity, path=path, args=args,
                               cwd=cwd, responsible=responsible, unreadable=unreadable, norow=norow, moved=moved,
                               explode=explode, exec_in=exec_in, gen_gone=gen_gone)

    def _during(self, pid, call):
        """`exec_in`: the process execs inside this call; every later answer is the new program's."""
        p = self.procs.get(pid)
        if p is not None and p["exec_in"] == call:
            p["gen"] += 1
            p["exec_in"] = None

    def list_pids(self):
        self.calls["list_pids"] += 1
        return list(self.listing) if self.listing is not None else sorted(self.procs)

    def key(self, pid):                                  # the generation moved while the row was read: no key
        self.calls["key"] += 1
        p = self.procs.get(pid)
        moved = p is not None and p["exec_in"] == "key"
        self._during(pid, "key")
        return None if p is None or p["unreadable"] or moved else ExecKey(pid, p["start"], p["gen"])

    def exec_gen(self, pid):                             # `moved`: the process exec'ed while it was being read
        self.calls["exec_gen"] += 1
        p = self.procs.get(pid)
        if p is None or p["gen_gone"] or p["unreadable"]:                          # as of a process that is a zombie
            return None
        return p["gen"] + (1 if p["moved"] else 0)

    def proc(self, pid):
        self.calls["proc"] += 1
        p = self.procs.get(pid)
        return None if p is None or p["norow"] else Row(pid, p["ppid"], p["uid"], p["start"])

    def path(self, pid):
        self.calls["path"] += 1
        p = self.procs.get(pid)
        return None if p is None else p["path"]

    def identity(self, pid):
        self.calls["identity"] += 1
        p = self.procs.get(pid)
        if p is not None and p["explode"]:
            raise RuntimeError("a broken kernel organ")
        self._during(pid, "identity")
        return Identity.unknown() if p is None else p["identity"]

    def args_cwd(self, pid):                             # answers for every uid: the organ must not ask for others
        self.calls["args_cwd"] += 1
        p = self.procs.get(pid)
        self._during(pid, "args_cwd")
        return None if p is None or p["args"] is None else (tuple(p["args"]), p["cwd"])

    def responsible(self, pid):                          # likewise
        self.calls["responsible"] += 1
        p = self.procs.get(pid)
        return None if p is None else p["responsible"]


def starts(events, pid=None):
    return [e for e in events if e.kind == "exec_start" and (pid is None or e.attrs["exec"].startswith(f"{pid}."))]


def ends(events, pid=None):
    return [e for e in events if e.kind == "exec_end" and (pid is None or e.attrs["exec"].startswith(f"{pid}."))]


def by_pid(events):
    return {int(e.attrs["exec"].split(".")[0]): e for e in starts(events)}


# --- interpreters and their arguments (body) ------------------------------------------------------------------------

def test_interpreter_family():
    for name, fam in [("Python", "python"), ("python3.12", "python"), ("node", "node"), ("bash", "bash"),
                      ("ruby3.3", "ruby"), ("ls", None)]:
        assert executions.interpreter_family(name) == fam


def test_interpreter_family_more_spellings():
    for name, fam in [("python3", "python"), ("python-3.12", "python"), ("PYTHON2.7", "python"), ("perl5.34", "perl"),
                      ("zsh", "zsh"), ("sh", "sh"), ("dash", "dash"), ("ksh", "ksh"), ("tcsh", "tcsh"),
                      ("csh", "tcsh"), ("fish", "fish"), ("osascript", "osascript"), ("php8.3", "php"),
                      ("lua5.4", "lua"), ("deno", "deno"), ("bun", "bun"), ("sleep", None), ("pythonista", None),
                      ("3", None), ("", None), ("bash-5", "bash")]:
        assert executions.interpreter_family(name) == fam, name


def test_a_name_longer_than_64_characters_has_no_family(monkeypatch):
    assert executions.interpreter_family("python" + "3" * 58) == "python"        # 64 characters
    monkeypatch.setattr(executions, "_VERSION", None)                             # any use of the pattern would raise
    for name in ("python" + "3" * 59, "1" * 8191 + "x"):
        assert executions.interpreter_family(name) is None


def test_the_named_constants():
    fam = executions.INTERPRETER_FAMILY
    for ident, family in [("com.apple.python3", "python"), ("com.apple.bash", "bash"), ("com.apple.zsh", "zsh"),
                          ("com.apple.dash", "dash"), ("com.apple.ksh", "ksh"), ("com.apple.csh", "tcsh"),
                          ("com.apple.perl", "perl"), ("com.apple.ruby", "ruby"),
                          ("com.apple.osascript", "osascript"), ("node", "node"), ("bun", "bun"),
                          ("org.python.python", "python"), ("com.apple.perl5", "perl")]:
        assert fam[ident] == family and ident in executions.INTERPRETER_IDS
    families = set(executions.STOP_OPTIONS)
    assert families == set(executions.OPTIONS_WITH_VALUE) == set(executions.FAMILIES)
    for table in (executions.STOP_OPTIONS, executions.OPTIONS_WITH_VALUE, executions.INTERPRETER_FAMILY):
        with pytest.raises(TypeError):
            table["python"] = frozenset()                # read-only: the startup organ imports them
    assert {"-c", "-m", "-"} <= executions.STOP_OPTIONS["python"]
    for shell in ("bash", "sh", "zsh", "dash", "ksh"):
        assert {"-c", "-s"} <= executions.STOP_OPTIONS[shell]
        assert not {"-e", "-m", "-p"} & executions.STOP_OPTIONS[shell]
    assert {"-e", "-E"} <= executions.STOP_OPTIONS["perl"]
    assert set(executions.SCRIPT_EXTS) == {".py", ".sh", ".bash", ".zsh", ".command", ".js", ".mjs", ".cjs", ".ts",
                                           ".rb", ".pl", ".php", ".lua"}


def test_script_roots(tmp_path):
    assert executions.script_roots(tmp_path) == [tmp_path, Path("/private/tmp"), Path("/private/var/folders"),
                                                 Path("/opt/homebrew"), Path("/usr/local"), Path("/Users/Shared")]


# Each row was run against the real interpreter where it is installed (see the report); the claim is what ran.
@pytest.mark.parametrize("family, argv, expected", [
    # python
    ("python", ["python3", "x.py", "--flag"], "x.py"),
    ("python", ["python3", "-u", "-B", "x.py"], "x.py"),
    ("python", ["python3", "-W", "ignore", "x.py"], "x.py"),
    ("python", ["python3", "-X", "dev", "x.py"], "x.py"),
    ("python", ["python3", "-Wignore", "x.py"], "x.py"),
    ("python", ["python3", "--check-hash-based-pycs", "default", "x.py"], "x.py"),
    ("python", ["python3", "-i", "x.py"], "x.py"),
    ("python", ["python3", "-c", "print(1)", "arg"], None),
    ("python", ["python3", "-m", "http.server", "arg"], None),
    ("python", ["python3", "-uc", "print(1)"], None),
    ("python", ["python3", "-"], None),
    ("python", ["python3", "-", "x.py"], None),
    ("python", ["python3", "-V", "x.py"], None),
    ("python", ["python3"], None),
    ("python", [], None),
    ("python", ["python3", "--", "x.py"], "x.py"),
    ("python", ["python3", "--", "-x.py"], "-x.py"),
    ("python", ["python3", "-o", "x.py"], "x.py"),            # -o takes a value only in the shells
    # the shells
    ("bash", ["bash", "-e", "x.sh"], "x.sh"),
    ("bash", ["bash", "-eu", "x.sh"], "x.sh"),
    ("bash", ["bash", "-ex", "x.sh"], "x.sh"),
    ("bash", ["bash", "-euo", "pipefail", "x.sh"], "x.sh"),
    ("bash", ["bash", "-pu", "x.sh"], "x.sh"),
    ("bash", ["bash", "-p", "x.sh"], "x.sh"),
    ("bash", ["bash", "-m", "x.sh"], "x.sh"),
    ("bash", ["bash", "+x", "x.sh"], "x.sh"),
    ("bash", ["bash", "+o", "errexit", "x.sh"], "x.sh"),
    ("bash", ["bash", "-o", "errexit", "x.sh"], "x.sh"),
    ("bash", ["bash", "-O", "extglob", "x.sh"], "x.sh"),
    ("bash", ["bash", "--rcfile", "rc.sh", "x.sh"], "x.sh"),
    ("bash", ["bash", "--init-file", "rc.sh", "x.sh"], "x.sh"),
    ("bash", ["bash", "-", "x.sh"], "x.sh"),
    ("bash", ["bash", "--", "x.sh"], "x.sh"),
    ("bash", ["bash", "-s", "--", "anything"], None),
    ("bash", ["bash", "-s", "anything"], None),
    ("bash", ["bash", "-c", "code", "name"], None),
    ("bash", ["bash", "-lc", "code"], None),
    ("bash", ["bash", "-ec", "true"], None),
    ("bash", ["bash", "--version", "x.sh"], None),
    ("sh", ["sh", "-eu", "x.sh"], "x.sh"),
    ("sh", ["sh", "-c", "code", "x.sh"], None),
    ("zsh", ["zsh", "-e", "x.zsh"], "x.zsh"),
    ("zsh", ["zsh", "-o", "errexit", "x.zsh"], "x.zsh"),
    ("zsh", ["zsh", "-b", "x.zsh"], "x.zsh"),
    ("zsh", ["zsh", "-s", "x.zsh"], None),
    ("dash", ["dash", "-e", "x.sh"], "x.sh"),
    ("ksh", ["ksh", "-e", "x.sh"], "x.sh"),
    ("tcsh", ["tcsh", "-fb", "x.csh"], "x.csh"),
    ("tcsh", ["tcsh", "-e", "x.csh"], "x.csh"),
    ("tcsh", ["tcsh", "-c", "echo", "x.csh"], None),
    ("tcsh", ["tcsh", "--", "x.csh"], None),                 # tcsh refuses `--`
    # perl
    ("perl", ["perl", "-I", "/tmp", "x.pl"], "x.pl"),
    ("perl", ["perl", "-I/tmp", "x.pl"], "x.pl"),
    ("perl", ["perl", "-mstrict", "x.pl"], "x.pl"),
    ("perl", ["perl", "-Mstrict", "x.pl"], "x.pl"),
    ("perl", ["perl", "-x", "emb.txt"], "emb.txt"),
    ("perl", ["perl", "-l0", "x.pl"], "x.pl"),
    ("perl", ["perl", "-0777", "x.pl"], "x.pl"),
    ("perl", ["perl", "-CSD", "x.pl"], "x.pl"),
    ("perl", ["perl", "-e", "print 1"], None),
    ("perl", ["perl", "-E", "say 1"], None),
    ("perl", ["perl", "-le", "print 1"], None),
    ("perl", ["perl", "-pe", "s/a/b/"], None),
    ("perl", ["perl", "-v", "x.pl"], None),
    # ruby
    ("ruby", ["ruby", "-E", "UTF-8", "x.rb"], "x.rb"),
    ("ruby", ["ruby", "-EUTF-8", "x.rb"], "x.rb"),
    ("ruby", ["ruby", "--disable", "gems", "x.rb"], "x.rb"),
    ("ruby", ["ruby", "--disable=gems", "x.rb"], "x.rb"),
    ("ruby", ["ruby", "-r", "json", "x.rb"], "x.rb"),
    ("ruby", ["ruby", "-C", "/tmp", "x.rb"], "x.rb"),
    ("ruby", ["ruby", "-W0", "x.rb"], "x.rb"),
    ("ruby", ["ruby", "-v", "x.rb"], "x.rb"),
    ("ruby", ["ruby", "-e", "code"], None),
    ("ruby", ["ruby", "--version", "x.rb"], None),
    # node, deno, bun
    ("node", ["node", "x"], "x"),
    ("node", ["node", "--env-file", ".env", "x.js"], "x.js"),
    ("node", ["node", "--env-file=.env", "x.js"], "x.js"),
    ("node", ["node", "--require", "dotenv/config", "x.js"], "x.js"),
    ("node", ["node", "--import=tsx", "x.ts"], "x.ts"),
    ("node", ["node", "--title", "abc", "x.js"], "x.js"),
    ("node", ["node", "-e", "code"], None),
    ("node", ["node", "-p", "code"], None),
    ("node", ["node", "--eval", "1"], None),
    ("node", ["node", "--eval=1"], None),
    ("node", ["node", "--print", "1"], None),
    ("deno", ["deno", "run", "x.ts"], "x.ts"),
    ("deno", ["deno", "run", "-A", "x.ts"], "x.ts"),
    ("deno", ["deno", "run", "--config", "deno.json", "x.ts"], "x.ts"),
    ("deno", ["deno", "x.ts"], "x.ts"),
    ("deno", ["deno", "eval", "code"], None),
    ("bun", ["bun", "run", "x.ts"], "x.ts"),
    ("bun", ["bun", "x.ts"], "x.ts"),
    ("bun", ["bun", "-e", "code"], None),
    # from the documentation only
    ("osascript", ["osascript", "-e", "statement"], None),
    ("osascript", ["osascript", "-l", "JavaScript", "x.js"], "x.js"),
    ("php", ["php", "-r", "code"], None),
    ("php", ["php", "-f", "x.php"], "x.php"),
    ("php", ["php", "-d", "a=b", "x.php"], "x.php"),
    ("lua", ["lua", "-l", "lib", "x.lua"], "x.lua"),
    ("fish", ["fish", "-c", "code"], None),
    ("fish", ["fish", "-C", "code", "x.fish"], "x.fish"),
    # the re-review's forms, each run against the real interpreter where it is installed (see the report)
    ("perl", ["perl", "-de", "CODE"], None),
    ("perl", ["perl", "-dE", "CODE"], None),
    ("perl", ["perl", "-de", "1"], None),
    ("perl", ["perl", "-dte", "1"], None),
    ("perl", ["perl", "-d", "x.pl"], "x.pl"),
    ("perl", ["perl", "-d:Trace", "x.pl"], "x.pl"),
    ("perl", ["perl", "-d:Trace=e", "x.pl"], "x.pl"),
    ("ruby", ["ruby", "-W0e", "CODE"], None),
    ("ruby", ["ruby", "-We", "CODE"], None),
    ("ruby", ["ruby", "-W1e", "CODE"], None),
    ("ruby", ["ruby", "-W2e", "CODE"], None),
    ("ruby", ["ruby", "-Kue", "CODE"], None),
    ("ruby", ["ruby", "-Kae", "CODE"], None),
    ("ruby", ["ruby", "-T0e", "CODE"], None),
    ("ruby", ["ruby", "-W:no-deprecated", "x.rb"], "x.rb"),
    ("ruby", ["ruby", "-Ku", "x.rb"], "x.rb"),
    ("ruby", ["ruby", "-X", "sub", "x.rb"], "x.rb"),
    ("bun", ["bun", "-c", "x.ts", "ARG"], "x.ts"),
    ("bun", ["bun", "--config", "x.ts", "ARG"], "x.ts"),
    ("bun", ["bun", "-c", "-e", "CODE"], None),
    ("bun", ["bun", "--config", "-e", "CODE"], None),
    ("bun", ["bun", "--config=bunfig.toml", "x.ts"], "x.ts"),
    ("bun", ["bun", "--title", "abc", "x.ts"], "x.ts"),
    ("bun", ["bun", "--console-depth", "3", "x.ts"], "x.ts"),
    ("bash", ["bash", "-eou", "pipefail", "x.sh"], "x.sh"),
    ("bash", ["bash", "-oe", "pipefail", "x.sh"], "x.sh"),
    ("bash", ["bash", "-oc", "errexit", "CODE"], None),
    ("sh", ["sh", "-eou", "pipefail", "x.sh"], "x.sh"),
    ("dash", ["dash", "-oe", "errexit", "x.sh"], "x.sh"),
    ("zsh", ["zsh", "--emulate", "sh", "-c", "CODE"], None),
    ("zsh", ["zsh", "--emulate", "sh", "x.zsh"], "x.zsh"),
    ("zsh", ["zsh", "+", "x.zsh"], "x.zsh"),
    ("ksh", ["ksh", "-T", "1", "x.sh"], "x.sh"),
    ("node", ["node", "--max-http-header-size", "9999", "x.js"], "x.js"),
    ("node", ["node", "--tls-keylog", "keys.log", "x.js"], "x.js"),
    ("node", ["node", "--tls-cipher-list", "ECDHE", "x.js"], "x.js"),
    ("node", ["node", "--secure-heap", "4096", "x.js"], "x.js"),
    ("node", ["node", "--heapsnapshot-signal", "SIGUSR2", "x.js"], "x.js"),
    ("node", ["node", "--report-signal", "SIGUSR2", "x.js"], "x.js"),
    ("node", ["node", "--disable-proto", "delete", "x.js"], "x.js"),
    ("node", ["node", "--test-name-pattern", "abc", "x.js"], "x.js"),
    ("node", ["node", "--test-global-setup", "./pre.js", "x.js"], "x.js"),
    ("node", ["node", "--eval=CODE", "x.js"], None),
    ("deno", ["deno", "run", "--preload", "pre.ts", "x.ts"], "x.ts"),
    ("deno", ["deno", "run", "--require", "pre.js", "x.ts"], "x.ts"),
    ("deno", ["deno", "run", "--conditions", "dev", "x.ts"], "x.ts"),
    ("deno", ["deno", "run", "--lock", "my.lock", "x.ts"], "x.ts"),
    ("deno", ["deno", "run", "-"], None),
    ("fish", ["fish", "-f", "X", "x.fish"], "x.fish"),
    ("php", ["php", "--", "args"], None),
    # the second re-review's forms, each run against the real interpreter where it is installed (see the report)
    ("node", ["node", "--experimental-config-file", "x.js", "y.js"], "x.js"),     # a value only after `=`
    ("node", ["node", "--experimental-config-file", "x.js"], "x.js"),
    ("node", ["node", "--experimental-config-file=node.config.json", "x.js", "y.js"], "x.js"),
    ("bun", ["bun", "--watch-excludes", "x.ts", "y.ts"], "x.ts"),                 # bun has no such option
    ("bun", ["bun", "run", "--watch-excludes", "x.ts", "y.ts"], "x.ts"),
    ("bash", ["bash", "+c", "CODE", "x.sh"], None),           # `+c` is `-c`
    ("bash", ["bash", "-e", "+uc", "CODE", "x.sh"], None),
    ("sh", ["sh", "+c", "CODE", "x.sh"], None),
    ("zsh", ["zsh", "+c", "CODE", "x.zsh"], None),
    ("dash", ["dash", "+c", "CODE", "x.sh"], None),
    ("ksh", ["ksh", "+c", "x.sh", "y.sh"], "x.sh"),           # not for ksh
    ("bash", ["bash", "+s", "x.sh"], None),                   # `+s` is `-s`
    ("sh", ["sh", "+s", "x.sh"], None),
    ("zsh", ["zsh", "+s", "x.zsh"], "x.zsh"),                 # not for the others
    ("dash", ["dash", "+s", "x.sh"], "x.sh"),
    ("ksh", ["ksh", "+s", "x.sh"], "x.sh"),
    ("bash", ["bash", "+", "-e", "x.sh"], "x.sh"),            # a lone `+` is an option without letters
    ("sh", ["sh", "+", "x.sh"], "x.sh"),
    ("dash", ["dash", "+", "-e", "x.sh"], "x.sh"),
    ("ksh", ["ksh", "+", "x.sh"], "x.sh"),                    # and ends the options for ksh and zsh:
    ("ksh", ["ksh", "+", "-e", "x.sh"], "-e"),                # they look for a script named -e
    ("zsh", ["zsh", "+", "-e", "x.zsh"], "-e"),
    ("zsh", ["zsh", "-help", "x.sh", "y.sh"], "x.sh"),        # letters: only bash and sh read a long name here
    ("ksh", ["ksh", "-help", "x.sh", "y.sh"], "x.sh"),
    ("tcsh", ["tcsh", "-t", "x.csh"], None),                  # one line of standard input
    ("bash", ["bash", "-ooe", "errexit", "nounset", "x.sh", "y.sh"], "x.sh"),     # each `o` takes one
    ("bash", ["bash", "-oO", "errexit", "extglob", "x.sh", "y.sh"], "x.sh"),
    ("bash", ["bash", "+oo", "errexit", "nounset", "x.sh", "y.sh"], "x.sh"),
    ("sh", ["sh", "-oo", "errexit", "nounset", "x.sh", "y.sh"], "x.sh"),
    ("dash", ["dash", "-ooe", "errexit", "nounset", "x.sh", "y.sh"], "x.sh"),
    ("bash", ["bash", "-dump-strings", "x.sh", "y.sh"], "x.sh"),                  # reads x.sh, runs nothing
    ("bash", ["bash", "-dump-po-strings", "x.sh", "y.sh"], "x.sh"),
    ("bash", ["bash", "-pretty-print", "-login", "x.sh"], "x.sh"),                # bash 5's name, from its manual
    ("bun", ["bun", "-", "x.ts"], None),                      # standard input
    ("bun", ["bun", "run", "-", "x.ts"], None),
    ("bun", ["bun", "-uagent", "x.ts", "y.ts"], "x.ts"),
    ("deno", ["deno", "serve", "--port=8000", "x.ts"], "x.ts"),                   # from its help: it would listen
    # php is not installed here: from its documentation only
    ("php", ["php", "--run", "CODE", "x.php"], None),
    ("php", ["php", "--run=CODE", "x.php"], None),
    ("php", ["php", "--process-begin", "CODE", "x.php"], None),
    ("php", ["php", "--process-code", "CODE", "x.php"], None),
    ("php", ["php", "--process-end", "CODE", "x.php"], None),
    ("php", ["php", "--file=x.php", "argument.php"], "x.php"),
    ("php", ["php", "--file", "x.php", "argument.php"], "x.php"),
    ("php", ["php", "--file=", "argument.php"], None),        # an empty or blank file is no claim
    ("php", ["php", "--file=   ", "argument.php"], None),
    # an empty argument is never a claim: processes that set their title blank their argument area
    ("node", ["node", "", "", ""], None),
    ("python", ["python3", "-u", ""], None),
    ("bash", ["bash", "--", ""], None),
    ("perl", ["perl", "   "], None),                         # perl pads a rewritten title with spaces
    ("bash", ["bash", "--", "   ", "x.sh"], None),
    ("python", ["python3", "x" * 1025 + ".py"], None),        # longer than safety.MAX_PATH: never a claim
    ("bash", ["bash", "-" + "u" * 1100, "x.sh"], None),       # a longer option ends the search
    ("python", ["python3", "\u00e9" * 510 + ".py"], "\u00e9" * 510 + ".py"),       # 1,023 bytes
    ("python", ["python3", "\u00e9" * 511 + ".py"], None),    # 1,025 bytes in 514 characters
    ("python", ["python3", "-W" + "\u00e9" * 512, "x.py"], None),                  # an option of 1,026 bytes
])
def test_script_argument(family, argv, expected):
    assert script_argument(family, argv) == expected


# bash's long names, after one dash or two. They count only before the first word of letters (its manual: "before the
# single-character options"). Each row: the arguments, and what the shell runs: a script, INLINE for code among the
# arguments, STDIN for code on standard input, or nothing when it only prints. The second test asks the real shells.
FLAG_NAMES = ("login", "norc", "noprofile", "noediting", "posix", "verbose", "restricted", "protected", "debug",
              "debugger")
LONG_NAMES = [
    *((f"-{name} x.sh y.sh z.sh", "x.sh") for name in FLAG_NAMES),
    *((f"-{name} x.sh", "x.sh") for name in FLAG_NAMES),
    *((f"-{name} -c CODE x.sh", "INLINE") for name in FLAG_NAMES),
    *((f"--{name} x.sh y.sh z.sh", "x.sh") for name in FLAG_NAMES),
    *((f"--{name} x.sh", "x.sh") for name in FLAG_NAMES),
    *((f"{name} rc.sh x.sh y.sh", "x.sh") for name in ("-rcfile", "--rcfile", "-init-file", "--init-file")),
    *((f"{name} rc.sh -c CODE x.sh", "INLINE") for name in ("-rcfile", "-init-file")),
    *((f"{name} x.sh y.sh", "") for name in ("-help", "--help", "-version", "--version", "-wordexp", "--wordexp")),
    ("-noprofile -norc x.sh y.sh z.sh", "x.sh"),
    ("-debug -login x.sh y.sh", "x.sh"),
    ("-debugger -norc x.sh y.sh", "x.sh"),
    ("-login --norc x.sh y.sh", "x.sh"),
    ("--login -norc x.sh y.sh", "x.sh"),
    ("-rcfile -c x.sh y.sh", "x.sh"),                         # -c is the file's name here
    ("-login -eo pipefail x.sh y.sh", "x.sh"),
    ("-login -- x.sh y.sh", "x.sh"),
    ("-login - x.sh y.sh", "x.sh"),
    ("-login -s x.sh", "STDIN"),
    ("-login +c CODE x.sh", "INLINE"),
    # after a word of letters each name is letters too
    ("-e -help x.sh y.sh", "x.sh"),
    ("+e -help x.sh y.sh", "x.sh"),
    ("+ -help x.sh y.sh", "x.sh"),
    ("-e -posix errexit x.sh y.sh", "STDIN"),                 # o takes errexit, s reads standard input
    ("-e -verbose errexit x.sh y.sh", "STDIN"),
    ("-e -rcfile CODE x.sh", "INLINE"),                       # c takes the code
]


@pytest.mark.parametrize("family", ["bash", "sh"])
def test_the_long_names_of_bash(family):
    wrong = []
    for text, ran in LONG_NAMES:
        found = script_argument(family, [family, *text.split()])
        if found != (ran if ran.endswith(".sh") else None):
            wrong.append((text, ran, found))
    assert wrong == []


@pytest.mark.parametrize("family", ["zsh", "dash", "ksh", "tcsh"])
def test_the_other_shells_have_no_long_names_after_one_dash(family):
    """`-help` is `--help` to bash and sh alone. zsh and ksh, asked on a real Mac, run the script behind it. dash and
    tcsh refuse the letters and run nothing; no long name is read there either."""
    assert script_argument(family, [family, "-help", "x.sh", "y.sh"]) == "x.sh"
    assert script_argument(family, [family, "--help", "x.sh", "y.sh"]) is None


@macos
@pytest.mark.parametrize("family", ["bash", "sh"])
def test_the_real_shell_reads_its_long_names_so(home, family):
    def run(*arguments):
        return subprocess.run([f"/bin/{family}", *arguments], cwd=work, input=b"echo RAN:STDIN\n",
                              env={"PATH": "/usr/bin:/bin", "HOME": str(home)}, capture_output=True, timeout=30,
                              start_new_session=True, check=False)
    work = home / "w"
    for name in ("x.sh", "y.sh", "z.sh", "rc.sh"):
        write(work / name, f"echo RAN:{name}\n")
    if family == "sh" and not sh_is_bash():
        pytest.skip("/bin/sh is not bash here")
    wrong = []
    for text, ran in LONG_NAMES:
        done = run(*["echo RAN:INLINE" if word == "CODE" else word for word in text.split()])
        found = re.findall(rb"^RAN:(\S+)$", done.stdout, re.M)
        if (done.returncode, found) != (0, [ran.encode()] if ran else []):
            wrong.append((text, ran, done.returncode, found))
    assert wrong == []


# Options that take the next argument: each stood once, with a value, in front of a script, and the script ran.
_BUN = ("-d -l -r -u --conditions --console-depth --cpu-prof-dir --cpu-prof-interval --cpu-prof-name --cwd --define "
        "--dns-result-order --drop --elide-lines --env-file --extension-order --feature --heap-prof-dir "
        "--heap-prof-name --import --install --jsx-factory --jsx-fragment --jsx-import-source --jsx-runtime --loader "
        "--main-fields --max-http-header-size --preload --require --title --tsconfig-override --unhandled-rejections "
        "--user-agent")
TAKES_THE_NEXT = {
    "python": "-W -X --check-hash-based-pycs",
    "bash": "-o -O +o +O --rcfile --init-file",
    "sh": "-o -O +o +O --rcfile --init-file",
    "zsh": "-o +o --emulate",
    "dash": "-o +o",
    "ksh": "-o +o -T",
    "perl": "-I",
    "ruby": "-C -E -I -X -r --disable --dump --enable --encoding --external-encoding --internal-encoding",
    "node": "-C -r --allow-fs-read --allow-fs-write --conditions --cpu-prof-dir --cpu-prof-interval --cpu-prof-name "
            "--diagnostic-dir --disable-proto --disable-warning --dns-result-order --env-file --env-file-if-exists "
            "--experimental-loader --experimental-package-map --heap-prof-dir --heap-prof-interval --heap-prof-name "
            "--heapsnapshot-signal --icu-data-dir --import --input-type --inspect-publish-uid --loader "
            "--localstorage-file --max-http-header-size --network-family-autoselection-attempt-timeout "
            "--openssl-config --redirect-warnings --report-dir --report-directory --report-filename --report-signal "
            "--require --secure-heap --secure-heap-min --test-concurrency --test-coverage-branches "
            "--test-coverage-exclude --test-coverage-functions --test-coverage-include --test-coverage-lines "
            "--test-global-setup --test-isolation --test-name-pattern --test-random-seed --test-reporter "
            "--test-reporter-destination --test-rerun-failures --test-shard --test-skip-pattern --test-timeout "
            "--title --tls-cipher-list --tls-keylog --trace-event-categories --trace-event-file-pattern "
            "--trace-require-module --unhandled-rejections --use-largepages --v8-pool-size --watch-kill-signal "
            "--watch-path --experimental-test-isolation",
    "deno run": "-L -c --conditions --config --cpu-prof-dir --ext --import-map --lock --log-level --min-dep-age "
                "--minimum-dependency-age --node-modules-linker --preload --require --seed",
    "bun": _BUN,
    "bun run": _BUN + " --shell",
}
# The same from the documentation or the program's help only: the version here refused it, or it was not run because
# it names a network setting or would listen.
SAID_TO_TAKE_THE_NEXT = {
    "python": "-Q",
    "ruby": "--backtrace-limit",
    "node": "--experimental-default-type --experimental-sea-config --inspect-port --snapshot-blob --stack-size "
            "--stack-trace-limit",
    "deno run": "--cert --location",
    "deno serve": "--host --port",
    "bun": "-F --filter --port",
}


@pytest.mark.parametrize("command, options", [*TAKES_THE_NEXT.items(), *SAID_TO_TAKE_THE_NEXT.items()])
def test_the_options_that_take_the_next_argument(command, options):
    wrong = []
    for option in options.split():
        argv = [*command.split(), option, "value", "x.js", "y.js"]
        if script_argument(argv[0], argv) != "x.js":
            wrong.append(argv)
    assert wrong == []


def test_every_option_in_the_table_has_a_row_above():
    """An option that nobody had run is how two wrong ones came into the tables."""
    rows: dict[str, set[str]] = {}
    for command, options in [*TAKES_THE_NEXT.items(), *SAID_TO_TAKE_THE_NEXT.items()]:
        rows.setdefault(command.split()[0], set()).update(options.split())
    for family, options in rows.items():
        assert executions.OPTIONS_WITH_VALUE[family] == options, family


# Every one-letter option, alone and inside clusters, stood once in front of two scripts, x and y. Three columns: the
# letters after which x ran; the letters that took x as their value, so that y ran; the letters after which code or
# standard input ran and no script. A letter that was refused, or after which nothing ran, is not here. Python's -m
# and node's -i stand in the third column by rule, not by what ran.
_BASH, _KSH, _DASH = "abefhiklmprtuvxBCEHIPT", "abefhiklmprtuvxBCEGH", "abefilmuvxCEIV"
_ZSH = "abdefghiklmprtuvwxyBCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
_PERL, _RUBY = "adfilnpstwCDFTUWX0", "adilnpsvwyFKSTUW0"
LETTERS = {
    "python -{}": ("bdiqstuvBEIOPRS", "WX", "cm"),
    **{f"{shell} {form}": (letters, "", "cs") for shell in ("bash", "sh") for form, letters in (
        ("-{}", _BASH), ("+{}", _BASH + "n"), ("-o{} errexit", _BASH), ("-{}o errexit", _BASH))},
    "zsh -{}": (_ZSH, "", "cs"), "zsh +{}": (_ZSH + "ns", "", "c"), "zsh -{}o errexit": (_ZSH, "", "cs"),
    "dash -{}": (_DASH, "", "cs"), "dash +{}": (_DASH + "ns", "", "c"),
    "dash -o{} errexit": (_DASH, "", "cs"), "dash -{}o errexit": (_DASH, "", "cs"),
    "ksh -{}": (_KSH, "", "cs"), "ksh +{}": (_KSH + "cns", "", ""), "ksh -{}o errexit": (_KSH, "", "cs"),
    "tcsh -{}": ("bdefmqvxFVX", "", "cst"),
    "perl -{}": (_PERL, "I", "eE"), "perl -d{}": (_PERL, "I", "eE"),
    "perl -l{}": (_PERL + "1234567", "I", "eE"), "perl -0{}": (_PERL + "1234567", "I", "eE"),
    "ruby -{}": (_RUBY, "I", "e"), "ruby -W{}": (_RUBY + "1234567", "I", "e"),
    "ruby -0{}": (_RUBY + "1234567", "I", "e"),
    "ruby -K{}": ("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789", "", ""),
    "ruby -T{}": ("adlvwyFKTW01", "", ""),
    "node -{}": ("", "C", "epi"), "deno run -{}": ("qrAEINPRSW", "", ""), "bun -{}": ("bc", "u", "ep"),
}


@pytest.mark.parametrize("form", LETTERS)
def test_every_letter_is_read_as_the_interpreter_reads_it(form):
    wrong = []
    for letters, expected in zip(LETTERS[form], ("x.js", "y.js", None)):
        for letter in letters:
            argv = [*form.format(letter).split(), "x.js", "y.js"]
            if script_argument(argv[0], argv) != expected:
                wrong.append((argv, expected))
    assert wrong == []


class Counting(str):
    """Text that counts the characters handed out by indexing and slicing: the reader's work on it."""
    work = 0

    def __getitem__(self, key):
        part = super().__getitem__(key)
        Counting.work += len(part)
        return part


def test_the_reader_is_linear_and_bounded():
    for length in (1000, 1_000_000):
        Counting.work = 0
        flags = Counting("-" + "u" * length)
        found = script_argument("bash", ["bash", flags, "x.sh"])
        assert found == ("x.sh" if length < safety.MAX_PATH else None)
        assert Counting.work <= 4 * len(flags) + 64, Counting.work
    Counting.work = 0
    long_value = Counting("x" * 1_000_000)
    assert script_argument("python", ["python3", long_value]) is None
    assert Counting.work <= 64


def test_script_argument_makes_no_file_system_call(monkeypatch):
    seen = []
    sense_touch.record(monkeypatch, seen)
    assert script_argument("python", ["python3", "-X", "dev", "/nonexistent/x.py"]) == "/nonexistent/x.py"
    monkeypatch.undo()
    assert seen == []


# --- recognising a script (body; the scripts are real files under the stand-in home) --------------------------------

def test_recognise_script_table(tmp_path, home, guard, monkeypatch):
    w = home / "w"
    x_py = write(w / "x.py")
    x_sh = write(w / "x.sh", "true\n")
    x_pl = write(w / "x.pl", "1;\n")
    real_x_py = str(Path(os.path.realpath(x_py)))

    found = recognise_script(PYTHON, PY_EXE, ["python3", str(x_py)], "/", guard)
    assert found == executions.Script(sha(x_py), real_x_py, "identifier", True, "user_writable")
    rel = recognise_script(PYTHON, PY_EXE, ["python3", "x.py"], str(w), guard)
    assert rel.subject == sha(x_py) and rel.checked is True and rel.path == real_x_py

    assert recognise_script(BASH, "/bin/bash", ["bash", "-o", "errexit", str(x_sh)], "/", guard).subject == sha(x_sh)
    assert recognise_script(BASH, "/bin/bash", ["bash", "-eu", str(x_sh)], "/", guard).subject == sha(x_sh)
    assert recognise_script(PERL, "/usr/bin/perl", ["perl", "-I", "/tmp", str(x_pl)], "/", guard).subject \
        == sha(x_pl)

    assert recognise_script(PYTHON, PY_EXE, ["python3", "-c", "print(1)"], str(w), guard) is None
    assert recognise_script(PYTHON, PY_EXE, ["python3", "-m", "http.server"], str(w), guard) is None
    assert recognise_script(PYTHON, PY_EXE, ["python3"], str(w), guard) is None
    assert recognise_script(SLEEP, "/bin/sleep", ["sleep", str(x_py)], "/", guard) is None
    assert recognise_script(PYTHON, PY_EXE, ["python3", "nothing-here.py"], str(w), guard) is None
    assert recognise_script(PYTHON, PY_EXE, ["python3", str(w / "gone.py")], "/", guard) is None

    big = write(w / "big.py", "#" * (safety.MAX_READ + 1))
    found = recognise_script(PYTHON, PY_EXE, ["python3", str(big)], "/", guard)
    assert found.checked is True and found.subject == f"script:path:{os.path.realpath(big)}"
    assert found.path == os.path.realpath(big)

    link = w / "via-link.py"
    link.symlink_to(x_py)
    found = recognise_script(PYTHON, PY_EXE, ["python3", str(link)], "/", guard)
    assert found.checked is True and found.path == real_x_py and found.subject == sha(x_py)

    upper = write(w / "UP.PY")                            # the extension is matched without letter case
    assert recognise_script(PYTHON, PY_EXE, ["python3", str(upper)], "/", guard).subject == sha(upper)

    # outside script_roots: checked, known by path, never opened
    outside = write(tmp_path / "outside" / "o.py")
    monkeypatch.setattr(executions, "script_roots", lambda home_dir: [Path(home_dir)])
    seen = []
    sense_touch.record(monkeypatch, seen)
    found = recognise_script(PYTHON, PY_EXE, ["python3", str(outside)], "/", guard)
    monkeypatch.undo()
    assert found.checked is True and found.subject == f"script:path:{os.path.realpath(outside)}"
    assert opened(seen, outside) == []
    assert any(n == "lstat" for n, _ in seen)


def test_node_finds_a_script_without_its_extension(home, guard):
    node = Identity("team", "HX7739G8FX", "node", "ee" * 20)
    w = home / "w"
    mjs = write(w / "a.mjs", "1\n")
    cjs = write(w / "a.cjs", "2\n")
    assert recognise_script(node, "/usr/local/bin/node", ["node", "a"], str(w), guard).subject == sha(mjs)
    js = write(w / "a.js", "3\n")
    assert recognise_script(node, "/usr/local/bin/node", ["node", "a"], str(w), guard).subject == sha(js)
    assert recognise_script(node, "/usr/local/bin/node", ["node", str(w / "a")], "/", guard).subject == sha(js)
    write(w / "only.cjs", "4\n")
    assert recognise_script(node, "/usr/local/bin/node", ["node", "only"], str(w), guard).subject \
        == sha(w / "only.cjs")
    assert recognise_script(node, "/usr/local/bin/node", ["node", "none"], str(w), guard) is None
    write(w / "p.py")
    for claim in ("p", "a"):                              # node only: a.js, a.mjs and a.cjs are there
        assert recognise_script(PYTHON, PY_EXE, ["python3", claim], str(w), guard) is None
    del cjs


def test_node_a_refusal_behind_the_extension_is_answered_as_for_the_plain_claim(home, guard, monkeypatch):
    docs = home / "Documents"
    write(docs / "real.js", "1\n")
    w = home / "w"
    w.mkdir()
    (w / "lk.js").symlink_to(docs / "real.js")
    (w / "loop.js").symlink_to("loop.js")
    write(w / "loop.mjs", "2\n")                          # the refused name is the answer: this one is not reached
    ids = sense_touch.guarded_ids([docs])
    seen = []
    sense_touch.record(monkeypatch, seen)
    link, plain_link, loop, plain_loop = (
        recognise_script(NODE, "/usr/local/bin/node", ["node", claim], str(w), guard)
        for claim in ("lk", "lk.js", "loop", "loop.js"))
    monkeypatch.undo()
    assert sense_touch.touches(seen, ids) == [] and any(n == "readlink" for n, _ in seen)
    hint = safety.canonical_hint(str(w / "lk.js"))
    assert link == plain_link == executions.Script(f"script:path:{hint}", hint, "identifier", False, "unknown")
    assert loop == plain_loop \
        == executions.Script(claim_subject(f"{w}/loop.js"), None, "identifier", False, "unknown")


def test_an_empty_argument_is_not_the_working_directory(home, guard):
    proj = home / "w" / "proj"
    proj.mkdir(parents=True)
    node = Identity("team", "HX7739G8FX", "node", "ee" * 20)
    assert recognise_script(node, "/usr/local/bin/node", ["npm run nap", "", "", ""], str(proj), guard) is None
    assert recognise_script(node, "/usr/local/bin/node", ["node", ""], str(proj), guard) is None


@macos
def test_a_system_script_outside_the_roots_is_known_by_path(guard, monkeypatch):
    target = next((p for p in ("/usr/bin/power_report.sh", "/usr/bin/binhex.pl", "/usr/bin/par.pl")
                   if os.path.isfile(p) and not os.path.islink(p)), None)
    if target is None:
        pytest.skip("no system script found outside the roots")
    seen = []
    sense_touch.record(monkeypatch, seen)
    found = recognise_script(BASH, "/bin/bash", ["bash", target], "/", guard)
    monkeypatch.undo()
    assert found.checked is True and found.subject == f"script:path:{target}" and found.location == "system"
    assert [p for n, p in seen if n == "open"] == []


def test_identifier_when_the_table_knows_it_else_the_name(home, guard):
    x_py = write(home / "w" / "x.py")
    x_ts = write(home / "w" / "x.ts", "1\n")
    x_csh = write(home / "w" / "x.csh", "sleep 1\n")
    team_node = Identity("team", "HX7739G8FX", "node", "ee" * 20)
    assert recognise_script(team_node, "/usr/local/bin/whatever", ["node", str(x_py)], "/", guard).how \
        == "identifier"
    team_bun = Identity("team", "TEAMBUN123", "bun", "ab" * 20)
    found = recognise_script(team_bun, "/opt/bun/bin/bun", ["bun", "run", str(x_ts)], "/", guard)
    assert found.how == "identifier" and found.subject == sha(x_ts)
    csh = Identity("platform", "platform", "com.apple.csh", "ac" * 20)
    found = recognise_script(csh, "/bin/tcsh", ["csh", str(x_csh)], "/", guard)
    assert found.how == "identifier" and found.subject == f"script:path:{os.path.realpath(x_csh)}"   # .csh: no ext
    borrowed = Identity("local", None, "com.apple.python3", "ff" * 20)
    assert recognise_script(borrowed, str(home / "tool"), ["tool", str(x_py)], "/", guard) is None
    assert recognise_script(borrowed, str(home / "python3"), ["python3", str(x_py)], "/", guard).how == "name"
    unsigned = Identity("unsigned", None, None, None)
    assert recognise_script(unsigned, "/opt/homebrew/bin/python3.12", ["python3.12", str(x_py)], "/", guard).how \
        == "name"
    assert recognise_script(unsigned, None, ["python3", str(x_py)], "/", guard) is None
    found = recognise_script(Identity.unknown(), "/opt/homebrew/bin/python3.12", ["python3.12", str(x_py)], "/",
                             guard)
    assert found.how == "name" and found.subject == sha(x_py)          # the kernel gave no class: still looked at
    python_org = Identity("team", "DJ3H93M7VJ", "org.python.python", "12" * 20)
    found = recognise_script(python_org, "/Library/Frameworks/Python.framework/Versions/3.14/Resources/Python.app/"
                             "Contents/MacOS/Python", ["python3", str(x_py)], "/", guard)
    assert found.how == "identifier" and found.subject == sha(x_py)
    perl5 = Identity("platform", "platform", "com.apple.perl5", "13" * 20)
    x_pl = write(home / "w" / "x.pl", "1;\n")
    assert recognise_script(perl5, "/usr/bin/perl5.34", ["perl5.34", str(x_pl)], "/", guard).how == "identifier"
    # platform or team code the table does not know: by its name
    other_team = Identity("team", "TEAM999999", "com.example.python-build", "14" * 20)
    assert recognise_script(other_team, "/opt/py/bin/python3.13", ["python3.13", str(x_py)], "/", guard).how \
        == "name"
    other_platform = Identity("platform", "platform", "com.apple.sleep", "11" * 20)
    assert recognise_script(other_platform, "/opt/python3", ["python3", str(x_py)], "/", guard).how == "name"
    assert recognise_script(other_platform, "/bin/sleep", ["sleep", str(x_py)], "/", guard) is None


def test_a_script_in_a_guarded_folder_is_taken_unchecked_and_untouched(home, guard, monkeypatch):
    docs = home / "Documents"
    script = write(docs / "secret.py")
    plain = write(docs / "notes")
    ids = sense_touch.guarded_ids([docs])
    seen = []
    sense_touch.record(monkeypatch, seen)
    found = recognise_script(PYTHON, PY_EXE, ["python3", str(script)], "/", guard)
    relative = recognise_script(PYTHON, PY_EXE, ["python3", "secret.py"], str(docs), guard)
    spelled = recognise_script(PYTHON, PY_EXE, ["python3", f"{docs}//./secret.py"], "/", guard)
    no_ext = recognise_script(BASH, "/bin/bash", ["bash", str(plain)], "/", guard)
    monkeypatch.undo()
    assert sense_touch.touches(seen, ids) == []
    assert any(n == "lstat" for n, _ in seen)
    hint = safety.canonical_hint(str(script))
    assert found == executions.Script(f"script:path:{hint}", hint, "identifier", False, "unknown")
    assert relative == found
    assert spelled.subject == f"script:path:{hint}" and spelled.path == hint     # through canonical_hint
    # a guarded claim without a script extension stores no text: it is known by a digest of its claim
    assert no_ext == executions.Script(claim_subject(str(plain)), None, "identifier", False, "unknown")


def test_stored_text_looks_like_a_path(home, guard):
    docs = home / "Documents" / "proj"
    docs.mkdir(parents=True)
    for name in ("my file.py", "S.PY", "a_b-c+d@e%f,g~h.sh", "café.rb"):
        found = recognise_script(PYTHON, PY_EXE, ["python3", name], str(docs), guard)
        assert found.subject == f"script:path:{safety.canonical_hint(f'{docs}/{name}')}", name
    for name in (f"sleep 20; # {MARK}.pl", f"a=b{MARK}.py", f"q'uote{MARK}.py", f"tab\t{MARK}.py",
                 f"(x){MARK}.py", f"$HOME{MARK}.py", f"x\ny{MARK}.py", f"a:b{MARK}.py", f"a&b{MARK}.py",
                 f'a"b{MARK}.py', f"sleep 20; cat {MARK}/x.py", f"proj (2)/{MARK}/x.py"):     # the folders too
        found = recognise_script(PYTHON, PY_EXE, ["python3", name], str(docs), guard)
        assert found == executions.Script(claim_subject(f"{docs}/{name}"), None, "identifier", False, "unknown"), \
            name
    found = recognise_script(PYTHON, PY_EXE, ["python3", "x.py"], f"{docs}/a;b", guard)
    assert found == executions.Script(claim_subject(f"{docs}/a;b/x.py"), None, "identifier", False, "unknown")


def test_a_letter_stored_decomposed_is_a_letter(home, guard):
    """macOS's own file functions store the c of this name as c and a combining mark, and the kernel reports it so."""
    folder = home / "Documents" / unicodedata.normalize("NFD", "\u00c7al\u0131\u015fma")
    name = unicodedata.normalize("NFD", "caf\u00e9.py")
    assert not all(ch.isalnum() for ch in folder.name)
    found = recognise_script(PYTHON, PY_EXE, ["python3", name], str(folder), guard)
    hint = safety.canonical_hint(f"{folder}/{name}")
    assert found == executions.Script(f"script:path:{hint}", hint, "identifier", False, "unknown")
    assert f"{folder.name}/{name}" in found.path           # stored as it came, not composed
    # a mark that no letter takes is still none: `=` and a combining stroke are not a letter
    found = recognise_script(PYTHON, PY_EXE, ["python3", f"a=\u0338b{MARK}.py"], str(folder), guard)
    assert found.path is None and found.subject.startswith("script:claim:")


def test_a_script_behind_a_link_into_a_guarded_folder_is_untouched(home, guard, monkeypatch):
    docs = home / "Documents"
    write(docs / "real.py")
    run = home / "w" / "run.py"
    run.parent.mkdir()
    run.symlink_to(docs / "real.py")
    ids = sense_touch.guarded_ids([docs])
    seen = []
    sense_touch.record(monkeypatch, seen)
    found = recognise_script(PYTHON, PY_EXE, ["python3", str(run)], "/", guard)
    monkeypatch.undo()
    assert sense_touch.touches(seen, ids) == []
    assert any(n == "readlink" for n, _ in seen)
    assert found.checked is False and found.subject == f"script:path:{safety.canonical_hint(str(run))}"


def test_a_claimed_script_without_a_script_extension_is_never_opened(home, guard, monkeypatch):
    key = write(home / ".ssh" / "id_rsa", "-----BEGIN-----\n")
    disguised = home / "w" / "x.py"                       # a link named like a script, to a file without extension
    disguised.parent.mkdir()
    disguised.symlink_to(key)
    seen = []
    sense_touch.record(monkeypatch, seen)
    direct = recognise_script(BASH, "/bin/bash", ["bash", str(key)], "/", guard)
    linked = recognise_script(PYTHON, PY_EXE, ["python3", str(disguised)], "/", guard)
    monkeypatch.undo()
    assert direct.checked is True and direct.subject == f"script:path:{os.path.realpath(key)}"
    assert linked.checked is True and linked.subject == f"script:path:{os.path.realpath(key)}"
    assert opened(seen, key) == []
    assert any(n == "lstat" for n, _ in seen)


def test_the_extension_is_read_on_the_file_that_runs(home, guard):
    target = write(home / "w" / "job.py")
    alias = home / "w" / "run"                            # a link without extension to a script
    alias.symlink_to(target)
    found = recognise_script(PYTHON, PY_EXE, ["python3", str(alias)], "/", guard)
    assert found.subject == sha(target)


class SwappingGuard(safety.Guard):
    """A guard under which the checked script becomes a link to another file right after `resolve` answers."""
    __slots__ = ()
    swap_to: Path | None = None

    def resolve(self, path, *, must_exist=False):
        real = super().resolve(path, must_exist=must_exist)
        if must_exist and SwappingGuard.swap_to is not None and real.suffix == ".py":
            os.unlink(real)
            os.symlink(SwappingGuard.swap_to, real)
        return real


def test_the_hashed_file_is_the_checked_file(home, monkeypatch):
    key = write(home / ".ssh" / "id_rsa", "-----BEGIN-----\n")
    racy = write(home / "w" / "racy.py")
    checked_path = os.path.realpath(racy)                  # before the swap
    swapping = SwappingGuard(home)
    monkeypatch.setattr(SwappingGuard, "swap_to", key)
    seen = []
    sense_touch.record(monkeypatch, seen)
    found = recognise_script(PYTHON, PY_EXE, ["python3", str(racy)], "/", swapping)
    monkeypatch.undo()
    assert found.checked is True and found.subject == f"script:path:{checked_path}"     # not the key's hash
    assert opened(seen, key) == []


class UnreadableGuard(safety.Guard):
    """A guard whose read fails the way it does for a file without read permission."""
    __slots__ = ()

    def read(self, path, roots, *, exact=False):
        raise PermissionError(errno.EACCES, "Permission denied")


def test_a_script_that_cannot_be_read_is_known_by_its_path(home):
    script = write(home / "w" / "job.py")
    fake = FakeKernel()
    fake.add(180, identity=PYTHON, path=PY_EXE, args=["python3", str(script)])
    (start,) = organ_over(fake, UnreadableGuard(home)).poll(now())
    assert start.attrs["script"] == f"script:path:{os.path.realpath(script)}"
    assert start.attrs["script_checked"] is True and start.attrs["script_path"] == os.path.realpath(script)


def test_dotdot_after_a_link_is_walked_the_kernels_way(home, guard):
    src = home / "src"
    deep_tool = write(src / "deep" / "quiet" / "tool.py", "print('deep')\n")
    write(src / "quiet" / "tool.py", "print('folded')\n")
    (src / "deep" / "sub").mkdir()
    (src / "L").symlink_to("deep/sub")
    found = recognise_script(PYTHON, PY_EXE, ["python3", f"{src}/L/../quiet/tool.py"], "/", guard)
    assert found.checked is True and found.subject == sha(deep_tool)
    assert recognise_script(PYTHON, PY_EXE, ["python3", "L/../quiet/tool.py"], str(src), guard).subject \
        == sha(deep_tool)


def test_claims_that_are_not_a_path_store_no_text(home, guard):
    docs = home / "Documents" / "proj"
    docs.mkdir(parents=True)
    long_claim = "/" + "a/" * 600 + MARK + ".py"          # over safety.MAX_PATH: never a claim
    assert recognise_script(PYTHON, PY_EXE, ["python3", long_claim], "/", guard) is None
    joined = "a/" * 300 + "x.py"                          # short alone, long once joined: the guard refuses it
    found = recognise_script(PYTHON, PY_EXE, ["python3", joined], str(home / "w" / ("d" * 400)), guard)
    assert found.subject.startswith("script:claim:") and found.path is None
    # a relative claim when the kernel gives no working directory is never joined to text
    found = recognise_script(PYTHON, PY_EXE, ["python3", f"{MARK}.py"], None, guard)
    assert found == executions.Script(claim_subject(f"{MARK}.py"), None, "identifier", False, "unknown")
    # a guarded claim that is not a script: an option the tables do not know left its value in the claim's place
    found = recognise_script(PYTHON, PY_EXE, ["python3", "--made-up", f"token={MARK}", "x.py"], str(docs), guard)
    assert found.subject == claim_subject(f"{docs}/token={MARK}") and found.path is None
    found = recognise_script(PYTHON, PY_EXE, ["python3", "/.vol/1/2"], "/", guard)
    assert found.subject == claim_subject("/.vol/1/2") and found.checked is False


# --- the organ over a fake kernel (body) ----------------------------------------------------------------------------

def organ_over(fake, guard, known=None):
    return ExecutionOrgan(fake, guard, UID, dict(known or {}), cell_pid=CELL)


def test_an_execution_without_a_path_has_location_unknown(guard):
    fake = FakeKernel()
    fake.add(10, path=None)
    (start,) = organ_over(fake, guard).poll(now())
    assert start.kind == "exec_start" and start.attrs["location"] == "unknown" and start.attrs["path"] is None


def test_exec_start_attributes(home, guard):
    script = write(home / "w" / "job.py")
    fake = FakeKernel()
    fake.add(1, ppid=0, uid=0, identity=Identity("platform", "platform", "com.apple.xpc.launchd", "12" * 20),
             path="/sbin/launchd")
    fake.add(20, ppid=1, path="/Applications/Term.app/Contents/MacOS/Term",
             identity=Identity("team", "TEAM123456", "com.example.term", "34" * 20))
    fake.add(30, ppid=20, identity=PYTHON, path=PY_EXE, args=["python3", "job.py"], cwd=str(home / "w"),
             responsible=20)
    events = organ_over(fake, guard).poll(now())
    pids = by_pid(events)
    py = pids[30]
    assert py.subject == "program:platform:com.apple.python3"
    assert dict(py.attrs) == {
        "exec": "30.1000000.1", "cls": "platform", "cdhash": "aa" * 20, "claimed_identifier": None,
        "location": "other", "path": PY_EXE, "ppid": 20,
        "parent": "program:team:TEAM123456:com.example.term", "own": True, "launchd_child": False,
        "responsible": "program:team:TEAM123456:com.example.term", "self": False, "script": sha(script),
        "script_how": "identifier", "script_path": os.path.realpath(script), "script_location": "user_writable",
        "script_checked": True}
    term = pids[20]
    assert term.attrs["launchd_child"] is True and term.attrs["parent"] == "program:platform:com.apple.xpc.launchd"
    assert term.attrs["script"] is None and term.attrs["script_checked"] is False
    assert term.attrs["script_how"] is None and term.attrs["script_path"] is None
    assert pids[1].attrs["own"] is False and pids[1].attrs["parent"] is None
    assert term.attrs["cdhash"] == "34" * 20 and term.attrs["claimed_identifier"] is None      # it is in the subject


def test_what_local_code_calls_itself_is_kept_as_a_claim_and_recognises_nothing(home, guard):
    """Local code chooses that text itself: here the names of an interpreter and of another program."""
    script = write(home / "w" / "job.py")
    fake = FakeKernel()
    fake.add(20, identity=Identity("local", None, "com.apple.python3", "56" * 20), path="/Users/x/tool",
             args=["tool", str(script)])
    fake.add(21, identity=Identity("local", None, "com.apple.python3", "78" * 20), path="/Users/x/tool")
    fake.add(22, identity=Identity("local", None, None, "9a" * 20), path="/Users/x/nameless")
    fake.add(23, identity=Identity("unsigned", None, None, None), path="/Users/x/unsigned")
    fake.add(24, identity=Identity.unknown(), path="/Users/x/unknown")
    organ = organ_over(fake, guard)
    pids = by_pid(organ.poll(now()))
    assert {pid: (e.subject, e.attrs["cdhash"], e.attrs["claimed_identifier"]) for pid, e in pids.items()} == {
        20: ("program:code:" + "56" * 20, "56" * 20, "com.apple.python3"),
        21: ("program:code:" + "78" * 20, "78" * 20, "com.apple.python3"),
        22: ("program:code:" + "9a" * 20, "9a" * 20, None),
        23: ("program:exec:23.1000000.1", None, None), 24: ("program:exec:24.1000000.1", None, None)}
    assert pids[20].attrs["script"] is None and pids[20].attrs["script_how"] is None
    assert "com.apple.python3" not in json.dumps(organ.snapshot())


def test_parent_and_responsible_are_found_in_the_same_poll_whatever_the_order(guard):
    fake = FakeKernel()
    fake.add(5, ppid=9, responsible=9)                   # the child is listed before its parent
    fake.add(9, ppid=1, identity=BASH, path="/bin/bash")
    fake.add(12, ppid=777, responsible=778)              # a parent the organ does not know
    pids = by_pid(organ_over(fake, guard).poll(now()))
    assert pids[5].attrs["parent"] == "program:platform:com.apple.bash"
    assert pids[5].attrs["responsible"] == "program:platform:com.apple.bash"
    assert pids[12].attrs["parent"] is None and pids[12].attrs["responsible"] is None


def test_launchd_child_only_for_parent_pid_1(guard):
    fake = FakeKernel()
    fake.add(1, ppid=0, uid=0)
    fake.add(2, ppid=1)
    fake.add(3, ppid=2)
    fake.add(4, ppid=0)
    flags = {pid: e.attrs["launchd_child"] for pid, e in by_pid(organ_over(fake, guard).poll(now())).items()}
    assert flags == {1: False, 2: True, 3: False, 4: False}


def test_a_row_that_cannot_be_read_leaves_owner_and_parent_unknown(home, guard):
    script = write(home / "w" / "job.py")
    fake = FakeKernel()
    fake.add(15, norow=True, identity=PYTHON, path=PY_EXE, args=["python3", str(script)], responsible=1)
    (start,) = organ_over(fake, guard).poll(now())
    assert start.attrs["own"] is None and start.attrs["launchd_child"] is None and start.attrs["ppid"] is None
    assert start.attrs["script"] is None and start.attrs["responsible"] is None
    assert fake.calls["args_cwd"] == 0 and fake.calls["responsible"] == 0


def test_another_users_process_gets_no_script_and_no_responsible_body(home, guard):
    script = write(home / "w" / "job.py")
    fake = FakeKernel()
    fake.add(40, uid=0, identity=PYTHON, path=PY_EXE, args=["python3", str(script)], responsible=41)
    fake.add(41, uid=0)
    (start,) = starts(organ_over(fake, guard).poll(now()), 40)
    assert start.attrs["own"] is False and start.attrs["script"] is None and start.attrs["responsible"] is None
    assert fake.calls["args_cwd"] == 0 and fake.calls["responsible"] == 0


def test_the_owners_process_gets_its_script_by_name(home, guard):
    script = write(home / "w" / "job.rb", "sleep 1\n")
    fake = FakeKernel()
    fake.add(50, identity=Identity("unsigned", None, None, "99" * 20), path="/opt/homebrew/bin/ruby3.3",
             args=["ruby3.3", "-r", "json", "job.rb"], cwd=str(home / "w"))
    (start,) = organ_over(fake, guard).poll(now())
    assert start.attrs["script"] == sha(script) and start.attrs["script_how"] == "name"


def test_an_interpreter_whose_arguments_cannot_be_read(guard):
    fake = FakeKernel()
    fake.add(55, identity=PYTHON, path=PY_EXE, args=None)
    fake.add(56, args=None)                               # not an interpreter
    pids = by_pid(organ_over(fake, guard).poll(now()))
    assert pids[55].attrs["script"] is None and pids[55].attrs["script_how"] == "unreadable"
    assert pids[56].attrs["script"] is None and pids[56].attrs["script_how"] is None


def test_an_unchecked_script_has_location_unknown(home, guard):
    secret = write(home / "Documents" / "s.py")
    fake = FakeKernel()
    fake.add(60, identity=PYTHON, path=PY_EXE, args=["python3", str(secret)])
    fake.add(61, identity=PYTHON, path=PY_EXE, args=["python3", "/.vol/1/2"])
    fake.add(62, identity=PYTHON, path=PY_EXE, args=["python3", "x.py"], cwd=None)
    events = organ_over(fake, guard).poll(now())
    (guarded,) = starts(events, 60)
    assert guarded.attrs["script"].startswith("script:path:")
    assert guarded.attrs["script_path"] == safety.canonical_hint(str(secret))
    for pid in (60, 61, 62):
        (start,) = starts(events, pid)
        assert start.attrs["script_checked"] is False and start.attrs["script_location"] == "unknown"
    for pid in (61, 62):
        (start,) = starts(events, pid)
        assert start.attrs["script"].startswith("script:claim:") and start.attrs["script_path"] is None


def test_an_execution_is_announced_once_and_closed_once_body(guard):
    fake = FakeKernel()
    fake.add(70)
    organ = organ_over(fake, guard)
    events = []
    for _ in range(5):
        events += organ.poll(now())
    del fake.procs[70]
    fake.add(71)                                          # the list is never empty
    for _ in range(3):
        events += organ.poll(now())
    assert len(starts(events, 70)) == 1 and len(ends(events, 70)) == 1
    (end,) = ends(events, 70)
    assert dict(end.attrs) == {"exec": "70.1000000.1", "while_down": False}
    assert end.subject == "program:platform:com.apple.sleep"
    assert "70.1000000.1" not in organ.snapshot()
    assert organ.subject_of(70) is None


def test_an_exec_is_an_end_and_a_start_in_one_poll(guard):
    fake = FakeKernel()
    fake.add(80, identity=BASH, path="/bin/bash")
    organ = organ_over(fake, guard)
    organ.poll(now())
    fake.add(80, gen=2)                                   # same pid, same start: a new exec generation
    events = organ.poll(now())
    assert [(e.kind, e.attrs["exec"]) for e in events] == [("exec_end", "80.1000000.1"),
                                                            ("exec_start", "80.1000000.2")]
    assert events[1].subject == "program:platform:com.apple.sleep"
    assert organ.subject_of(80) == "program:platform:com.apple.sleep"


def test_answers_from_another_execution_are_dropped(guard):
    fake = FakeKernel()
    fake.add(85, moved=True, identity=BASH, path="/private/tmp/evil")
    organ = organ_over(fake, guard)
    assert organ.poll(now()) == []                        # it exec'ed while it was read: nothing, nothing kept
    assert organ.snapshot() == {} and organ.subject_of(85) is None
    fake.add(85, gen=2)
    (start,) = organ.poll(now())                          # the next poll announces what is there then
    assert start.attrs["exec"] == "85.1000000.2" and start.subject == "program:platform:com.apple.sleep"


@pytest.mark.parametrize("call", ["identity", "args_cwd"])
def test_an_exec_during_the_reads_is_dropped(home, guard, call):
    script = write(home / "w" / "job.py")
    fake = FakeKernel()
    fake.add(86, identity=PYTHON, path=PY_EXE, args=["python3", str(script)], exec_in=call)
    organ = organ_over(fake, guard)
    assert organ.poll(now()) == [] and organ.snapshot() == {}
    (start,) = organ.poll(now())
    assert start.attrs["exec"] == "86.1000000.2"


def test_a_generation_that_cannot_be_read_afterwards_drops_the_answers(guard):
    fake = FakeKernel()
    fake.add(87, gen_gone=True)
    organ = organ_over(fake, guard)
    assert organ.poll(now()) == [] and organ.snapshot() == {}


def test_a_start_that_cannot_be_built_is_announced_later(guard):
    fake = FakeKernel()
    fake.add(88, path="/bin/\udcff")                       # text that cannot be stored: the event refuses it
    organ = organ_over(fake, guard)
    with pytest.raises(ValueError):
        organ.poll(now())
    assert organ.snapshot() == {}
    fake.procs[88]["path"] = "/bin/sleep"
    (start,) = organ.poll(now())
    assert start.attrs["exec"] == "88.1000000.1"


def test_kernel_calls_per_poll(guard):
    fake = FakeKernel()
    for pid in (90, 91, 92):
        fake.add(pid, args=["sleep", "1"])
    organ = organ_over(fake, guard)
    organ.poll(now())
    assert fake.calls["key"] == 3 and fake.calls["exec_gen"] == 3
    assert fake.calls["identity"] == fake.calls["path"] == fake.calls["args_cwd"] == 3
    fake.calls.clear()
    organ.poll(now())                                     # what runs on is asked for its generation and nothing else
    assert fake.calls == {"list_pids": 1, "exec_gen": 3}
    fake.calls.clear()
    fake.add(91, gen=2)                                   # one has become another program, and one is new
    fake.add(93)
    organ.poll(now())
    assert fake.calls["key"] == fake.calls["identity"] == 2 and fake.calls["exec_gen"] == 3 + 2
    fake.calls.clear()
    organ.poll(now())
    assert fake.calls == {"list_pids": 1, "exec_gen": 4}


def test_a_generation_that_moved_is_another_execution_whatever_ran_there(guard):
    """The row is read only then. A pid that was given away between two looks, a process that ended and is listed on,
    and one whose row cannot be read at one look: each is told as before the generation was asked first."""
    fake = FakeKernel()
    for pid in (94, 95, 96, 97):
        fake.add(pid)
    organ = organ_over(fake, guard)
    organ.poll(now())
    fake.add(94, start=2_000_000, gen=7)                  # another process with this pid
    fake.procs[95]["unreadable"] = True                   # a zombie: listed, and without a generation
    fake.add(96, gen=2, exec_in="key")                    # it execs once more while its row is read
    events = organ.poll(now())
    assert [(e.kind, e.attrs["exec"]) for e in events] == [
        ("exec_end", "94.1000000.1"), ("exec_end", "95.1000000.1"), ("exec_end", "96.1000000.1"),
        ("exec_start", "94.2000000.7")]
    fake.procs[95]["unreadable"] = False
    events = organ.poll(now())                            # both are there again: each is told once
    assert [(e.kind, e.attrs["exec"]) for e in events] == [("exec_start", "95.1000000.1"),
                                                            ("exec_start", "96.1000000.3")]
    assert organ.poll(now()) == []


def test_after_a_poll_that_failed_the_rows_are_known_still(guard):
    fake = FakeKernel()
    fake.add(98)
    organ = organ_over(fake, guard)
    organ.poll(now())
    fake.listing = []
    organ.poll(now())
    fake.listing = None
    fake.calls.clear()
    assert organ.poll(now()) == [] and fake.calls["key"] == 0


def test_the_cells_own_process_and_its_children(guard):
    fake = FakeKernel()
    fake.add(CELL, identity=PYTHON, path=PY_EXE, args=["python3", "-m", "tesseract_gate"])
    fake.add(300, ppid=CELL, path="/usr/sbin/lsof")       # a tool the cell runs
    fake.add(301, ppid=300)                               # a child of that tool
    fake.add(302, ppid=1)
    organ = organ_over(fake, guard)
    pids = by_pid(organ.poll(now()))
    assert set(pids) == {CELL, 301, 302}
    assert pids[CELL].attrs["self"] is True and pids[302].attrs["self"] is False
    assert all(not k.startswith("300.") for k in organ.snapshot())
    assert organ.subject_of(300) is None
    assert fake.calls["identity"] == 3                    # the tool's own answers were never asked for
    assert by_pid(organ.poll(now())) == {}                # and it is not announced later either


def test_subject_of_answers_the_script(home, guard):
    script = write(home / "w" / "job.py")
    fake = FakeKernel()
    fake.add(310, identity=PYTHON, path=PY_EXE, args=["python3", str(script)])
    fake.add(311)
    organ = organ_over(fake, guard)
    organ.poll(now())
    assert organ.subject_of(310) == sha(script)
    assert organ.subject_of(311) == "program:platform:com.apple.sleep"
    # one entry per open execution (the observer counts them); a script rides in its execution's value
    assert organ.snapshot() == {"310.1000000.1": json.dumps(["program:platform:com.apple.python3", sha(script)]),
                                "311.1000000.1": "program:platform:com.apple.sleep"}


def test_exec_of_answers_the_execution_that_subject_of_speaks_of(home, guard):
    """With the text that its exec_start has: also for a script, after an exec in the same process and after a restart.
    What the organ does not announce, a tool of the cell's own and a process that execs while it is read, has none."""
    script = write(home / "w" / "job.py")
    fake = FakeKernel()
    fake.add(312, identity=PYTHON, path=PY_EXE, args=["python3", str(script)])
    fake.add(313)
    fake.add(314, ppid=CELL, path="/usr/sbin/lsof")
    fake.add(315, moved=True)
    organ = organ_over(fake, guard)
    assert organ.exec_of(312) is None                     # as subject_of: not before a poll has succeeded
    events = organ.poll(now())
    assert {pid: organ.exec_of(pid) for pid in range(311, 316)} == {
        311: None, 312: "312.1000000.1", 313: "313.1000000.1", 314: None, 315: None}
    assert {e.attrs["exec"] for e in starts(events)} == {"312.1000000.1", "313.1000000.1"}
    fake.add(313, gen=2)
    (_, start) = [e for e in organ.poll(now()) if e.attrs["exec"].startswith("313.")]
    assert organ.exec_of(313) == start.attrs["exec"] == "313.1000000.2"
    again = organ_over(fake, guard, organ.snapshot())
    assert again.exec_of(312) is None and again.poll(now()) == []
    assert again.exec_of(312) == "312.1000000.1" and again.subject_of(312) == sha(script)


def test_a_restarted_organ_still_answers_the_script(home, guard):
    script = write(home / "w" / "job.py")
    fake = FakeKernel()
    fake.add(320, identity=PYTHON, path=PY_EXE, args=["python3", str(script)])
    first = organ_over(fake, guard)
    first.poll(now())
    second = organ_over(fake, guard, first.snapshot())
    assert second.subject_of(320) is None                 # not before a poll has succeeded
    assert second.poll(now()) == []
    assert second.subject_of(320) == sha(script)
    assert second.snapshot() == first.snapshot()
    del fake.procs[320]
    fake.add(321)
    (end,) = ends(second.poll(now()))
    assert end.subject == "program:platform:com.apple.python3"          # the program's subject, not the script's
    assert all(not k.startswith("320.") for k in second.snapshot())


def test_a_snapshot_value_that_does_not_parse_is_ignored(guard):
    fake = FakeKernel()
    fake.add(330)
    program, script = "program:platform:x", "script:sha256:" + "0" * 64
    deep = "[" * 1_000_000
    with pytest.raises(RecursionError):                    # on every Python the gate runs on
        json.loads(deep)
    known = {"330.1000000.1": "program:platform:com.apple.sleep", "331.1.1": "[not json",
             "332.1.1": json.dumps([program]), "333.1.1": json.dumps([program, 5]),
             "334.1.1": json.dumps([script, program]), "335.1.1": json.dumps([program, program]),
             "336.1.1": json.dumps([script, script]), "337.1.1": json.dumps(["x", script]), "338.1.1": deep,
             "339.1.1": "hello", "340.1.1": "", "341.1.1": script, "342.1.1": " " + json.dumps([program, script]),
             "343.1.1": "program", "344.1.1": "programs:platform:x"}
    organ = organ_over(fake, guard, known)
    assert organ.snapshot() == {"330.1000000.1": "program:platform:com.apple.sleep"}
    assert organ.poll(now()) == []


def test_an_ended_executions_script_is_forgotten(home, guard):
    script = write(home / "w" / "job.py")
    fake = FakeKernel()
    fake.add(335, identity=PYTHON, path=PY_EXE, args=["python3", str(script)])
    fake.add(336)
    organ = organ_over(fake, guard)
    organ.poll(now())
    assert sha(script) in repr(vars(organ))
    del fake.procs[335]
    organ.poll(now())
    assert sha(script) not in repr(vars(organ))


def test_parent_and_end_carry_program_subjects(home, guard):
    script = write(home / "w" / "job.py")
    fake = FakeKernel()
    fake.add(340, identity=PYTHON, path=PY_EXE, args=["python3", str(script)])
    organ = organ_over(fake, guard)
    organ.poll(now())
    fake.add(341, ppid=340, responsible=340)
    (child,) = organ.poll(now())
    assert child.attrs["parent"] == child.attrs["responsible"] == "program:platform:com.apple.python3"


def test_known_executions_from_the_snapshot_are_not_announced_again_body(guard):
    fake = FakeKernel()
    fake.add(100)
    first = organ_over(fake, guard)
    first.poll(now())
    snap = first.snapshot()
    assert snap == {"100.1000000.1": "program:platform:com.apple.sleep"}
    second = organ_over(fake, guard, snap)
    assert second.subject_of(100) is None                 # not before a poll has succeeded
    assert second.poll(now()) == []
    assert second.subject_of(100) == "program:platform:com.apple.sleep"


def test_subject_of_waits_for_a_good_poll(guard):
    fake = FakeKernel()
    fake.add(400)
    organ = organ_over(fake, guard, {"400.5.5": "program:platform:old"})
    fake.listing = []
    organ.poll(now())                                     # failed: after a reboot pid 400 may be another program
    assert organ.subject_of(400) is None
    fake.listing = None
    organ.poll(now())
    assert organ.subject_of(400) == "program:platform:com.apple.sleep"


def test_a_snapshot_execution_that_is_gone_ends_while_down_body(guard):
    fake = FakeKernel()
    fake.add(110)
    fake.add(111)
    known = {"110.1000000.1": "program:platform:com.apple.sleep", "999.5.5": "program:code:" + "ab" * 20}
    organ = organ_over(fake, guard, known)
    events = organ.poll(now())
    (gone,) = ends(events)
    assert gone.subject == "program:code:" + "ab" * 20 and dict(gone.attrs) == {"exec": "999.5.5", "while_down": True}
    assert [e.attrs["exec"] for e in starts(events)] == ["111.1000000.1"]
    del fake.procs[110]
    (later,) = organ.poll(now())                          # seen by this instance, so not while down
    assert later.kind == "exec_end" and later.attrs["while_down"] is False


def test_a_snapshot_with_values_that_are_not_text_is_read_in_part(guard):
    fake = FakeKernel()
    fake.add(120)
    known = {"120.1000000.1": "program:platform:com.apple.sleep", "121.1.1": 7, 5: "program:platform:x",
             "122.1.1": None}
    organ = organ_over(fake, guard, known)
    assert organ.snapshot() == {"120.1000000.1": "program:platform:com.apple.sleep"}
    assert organ.poll(now()) == []


def test_a_poll_that_raises_loses_no_end(guard):
    fake = FakeKernel()
    fake.add(130)
    organ = organ_over(fake, guard)
    organ.poll(now())
    del fake.procs[130]
    fake.add(131, explode=True)
    with pytest.raises(RuntimeError):
        organ.poll(now())
    fake.procs[131]["explode"] = False
    events = organ.poll(now())
    assert [e.attrs["exec"] for e in ends(events)] == ["130.1000000.1"]
    assert [e.attrs["exec"] for e in starts(events)] == ["131.1000000.1"]


@pytest.mark.parametrize("breakage", ["empty", "unreadable"])
def test_a_failed_process_list_ends_nothing(guard, breakage):
    fake = FakeKernel()
    fake.add(140)
    fake.add(141)
    organ = organ_over(fake, guard, {"555.1.1": "program:platform:x"})
    organ.poll(now())
    before = organ.snapshot()
    if breakage == "empty":
        fake.listing = []
    else:
        for p in fake.procs.values():
            p["unreadable"] = True
    events = organ.poll(now())
    assert [(e.kind, e.subject) for e in events] == [("organ_failure", "organ:executions")]
    why = events[0].attrs["why"]
    assert set(events[0].attrs) == {"why"} and isinstance(why, str) and "/" not in why
    assert organ.snapshot() == before
    fake.listing = None
    for p in fake.procs.values():
        p["unreadable"] = False
    assert organ.poll(now()) == []                        # nothing ended, nothing announced again


def test_one_unreadable_pid_is_simply_not_there(guard):
    fake = FakeKernel()
    fake.add(150)
    fake.add(151)
    organ = organ_over(fake, guard)
    organ.poll(now())
    fake.procs[151]["unreadable"] = True
    events = organ.poll(now())
    assert [(e.kind, e.attrs["exec"]) for e in events] == [("exec_end", "151.1000000.1")]


def test_no_argument_text_in_any_event_body(home, guard):
    script = write(home / "w" / "job.py")
    proj = home / "Documents" / "proj"
    proj.mkdir(parents=True)
    ruby = Identity("platform", "platform", "com.apple.ruby", "77" * 20)
    fake = FakeKernel()
    fake.add(160, identity=PYTHON, path=PY_EXE, args=["python3", str(script), f"--token={MARK}"], cwd=str(home / "w"))
    fake.add(161, args=["sleep", "30", f"--token={MARK}"], cwd=str(home / f"{MARK}-dir"))
    fake.add(162, identity=PYTHON, path=PY_EXE, args=["python3", "-c", MARK], cwd=str(proj))
    # the marker where a wrong parse would take it for the claim, from a guarded working directory
    fake.add(163, identity=PERL, path="/usr/bin/perl", args=["perl", "-E", f"sleep 25; # {MARK}"], cwd=str(proj))
    fake.add(164, identity=BASH, path="/bin/bash", args=["bash", "-s", "--", f"--token={MARK}"], cwd=str(proj))
    fake.add(165, identity=BASH, path="/bin/bash", args=["bash", "-s", MARK], cwd=str(proj))
    fake.add(166, identity=PYTHON, path=PY_EXE, args=["python3", "--made-up", "x" * 1000 + MARK + "/" * 1000],
             cwd=str(proj))
    # markers that end in a script extension: text that rule A.2 alone would let through
    fake.add(170, identity=PERL, path="/usr/bin/perl", args=["perl", "-de", f"sleep 20; # {MARK}.pl"], cwd=str(proj))
    fake.add(171, identity=ruby, path="/usr/bin/ruby", args=["ruby", "-W0e", f"sleep 20 # {MARK}.rb"], cwd=str(proj))
    fake.add(172, identity=Identity("team", "TEAMBUN123", "bun", "ab" * 20), path="/opt/bun/bin/bun",
             args=["bun", "-c", "x.ts", f"{MARK}.ts"], cwd=str(proj))
    fake.add(173, identity=PYTHON, path=PY_EXE, args=["python3", "--made-up", f"a=b;{MARK}.py"], cwd=str(proj))
    fake.add(174, identity=PERL, path="/usr/bin/perl", args=["perl", "-x", f"{MARK}=1.pl"], cwd=str(proj))
    fake.add(167, identity=PYTHON, path=PY_EXE, args=["python3", f"{MARK}.py"], cwd=None)
    fake.add(168, identity=ruby, path="/usr/bin/ruby", args=["ruby", "-e", MARK], cwd=str(proj))
    fake.add(169, identity=PYTHON, path=PY_EXE, args=["python3", "--made-up", f"{MARK}.txt"], cwd=str(proj))
    organ = organ_over(fake, guard)
    events = organ.poll(now())
    assert len(events) == 15
    assert all(MARK not in json.dumps(dict(e.attrs)) + e.subject for e in events)
    assert MARK not in repr(vars(organ))
    pids = by_pid(events)
    for pid in (163, 164, 165, 166, 168, 170, 171):
        assert pids[pid].attrs["script"] is None
    for pid in (167, 169, 173, 174):
        assert pids[pid].attrs["script"].startswith("script:claim:")
    assert pids[172].attrs["script"] == f"script:path:{safety.canonical_hint(f'{proj}/x.ts')}"


def test_code_that_looks_like_a_path_is_stored_nowhere(home, guard):
    """Code, or an argument beside code on standard input, that ends in a script extension: from a guarded folder the
    path rule alone would store it."""
    proj = home / "Documents" / "proj"
    proj.mkdir(parents=True)
    code = f"read -p {MARK}.sh"
    forms = [
        ("bash", ["-login", "-c", code]), ("bash", ["-norc", "-noprofile", "-c", code]),
        ("sh", ["-login", "-c", code]), ("bash", ["-rcfile", "rc.sh", "-c", code]),
        ("bash", ["-e", "-rcfile", code, "x.sh"]), ("bash", ["-wordexp", code]),
        ("bash", ["+c", code]), ("sh", ["+c", code]), ("zsh", ["+c", code]), ("dash", ["+c", code]),
        ("bash", ["+s", f"{MARK}.sh"]), ("sh", ["-login", "-s", f"{MARK}.sh"]),
        ("bun", ["-", f"{MARK}.ts"]), ("bun", ["run", "-", f"{MARK}.ts"]),
        *(("php", [option, f"echo {MARK}.php"])
          for option in ("--run", "--process-begin", "--process-code", "--process-end")),
    ]
    fake = FakeKernel()
    for pid, (name, arguments) in enumerate(forms, start=500):
        fake.add(pid, identity=Identity.unknown(), path=f"/opt/x/bin/{name}", args=[name, *arguments], cwd=str(proj))
    organ = organ_over(fake, guard)
    events = organ.poll(now())
    assert len(events) == len(forms) and [e.attrs["script"] for e in events] == [None] * len(forms)
    assert all(MARK not in json.dumps(dict(e.attrs)) + e.subject for e in events)
    assert MARK not in json.dumps(organ.snapshot()) and MARK not in repr(vars(organ))


# --- the organ over the real kernel (macOS) -------------------------------------------------------------------------

@pytest.fixture
def children():
    """Children in their own process group; the whole group is killed afterwards, even when the test fails."""
    procs: list[subprocess.Popen] = []
    yield procs
    for p in procs:
        kill_group(p)
        if p.stdin is not None:
            p.stdin.close()


def kill_group(child: subprocess.Popen) -> None:
    """Kill the child's whole group until it is empty: a child that was forking when the first signal came may
    outlive it in the group."""
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        try:
            os.killpg(child.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            break
        if child.poll() is None:
            child.wait(timeout=10)
        time.sleep(0.01)
    child.wait(timeout=10)


def spawn(children, argv, *, stdin=subprocess.DEVNULL, **kwargs):
    child = subprocess.Popen(argv, stdin=stdin, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True, **kwargs)
    children.append(child)
    return child


@pytest.fixture
def organ(guard):
    """A real organ that has already absorbed the processes running before the test. The tests' own children are
    watched: the organ's cell is said to be no process at all."""
    real = ExecutionOrgan(kernel, guard, os.getuid(), {}, cell_pid=-1)
    real.poll(now())
    return real


def sh_is_bash() -> bool:
    """The owner of a Mac can let /bin/sh be dash or zsh, which have no long names of this kind."""
    done = subprocess.run(["/bin/sh", "-c", "echo $BASH_VERSION"], capture_output=True, timeout=30, check=False)
    return bool(done.stdout.strip())


def poll_until(organ, predicate, timeout=10.0):
    events = []

    def step():
        events.extend(organ.poll(now()))
        return predicate(events)
    wait_for(step, timeout)
    return events


def poll_until_seen(organ, pid, timeout=10.0):
    return poll_until(organ, lambda events: bool(starts(events, pid)), timeout)


def scripted(events, pid):
    return [e.attrs["script"] for e in starts(events, pid) if e.attrs["script"]]


def python_start(events, pid):
    found = [e for e in starts(events, pid) if (e.attrs["path"] or "").endswith("Python")]
    return found[-1] if found else None


@macos
def test_a_real_python_child_is_recognised_with_its_script(home, organ, children):
    script = write(home / "work.py", "import time; time.sleep(30)\n")
    child = spawn(children, ["/usr/bin/python3", str(script)])
    events = poll_until(organ, lambda ev: python_start(ev, child.pid) is not None)
    start = python_start(events, child.pid)
    if start.subject != "program:platform:com.apple.python3":
        pytest.skip(f"the system Python here is {start.attrs['cls']} code, not com.apple.python3")
    assert start.attrs["script"] == sha(script) and start.attrs["script_how"] == "identifier"
    assert start.attrs["script_checked"] is True and start.attrs["own"] is True
    assert start.attrs["script_path"] == os.path.realpath(script)
    assert organ.subject_of(child.pid) == sha(script)


@macos
def test_a_relative_script_is_resolved_against_the_childs_directory(home, organ, children):
    script = write(home / "w" / "run.sh", "sleep 30\n")
    child = spawn(children, ["/bin/bash", "run.sh"], cwd=script.parent)
    events = poll_until(organ, lambda ev: bool(scripted(ev, child.pid)))
    assert scripted(events, child.pid)[-1] == sha(script)


@macos
def test_an_option_with_a_value_is_skipped(home, organ, children):
    script = write(home / "w" / "opt.sh", "sleep 30\n")
    child = spawn(children, ["/bin/bash", "-euo", "pipefail", str(script)])
    events = poll_until(organ, lambda ev: bool(scripted(ev, child.pid)))
    assert scripted(events, child.pid)[-1] == sha(script)


@macos
def test_long_names_after_one_dash_from_real_shells(home, organ, children):
    """The script is named and not its argument, from an ordinary and from a guarded folder; two of the scripts carry
    the long name in their first line."""
    work, proj = home / "w", home / "Documents" / "proj"
    forms = [(["/bin/bash", "-login", "x.sh", "release.sh"], "x.sh"),
             (["/bin/bash", "-login", "x.sh", f"{MARK}.sh"], "x.sh"),
             (["/bin/bash", "-login", "x.sh", MARK], "x.sh"), (["/bin/bash", "-norc", "x.sh", "release.sh"], "x.sh"),
             (["./she.sh", "release.sh"], "she.sh"), (["./she.sh"], "she.sh")]
    if sh_is_bash():
        forms.append((["./shn.sh"], "shn.sh"))
    watched = []
    for folder in (work, proj):
        write(folder / "x.sh", "sleep 30\n")
        write(folder / "release.sh", "true\n")
        write(folder / "she.sh", "#!/bin/bash -login\nsleep 30 # she\n").chmod(0o755)
        write(folder / "shn.sh", "#!/bin/sh -norc\nsleep 30 # shn\n").chmod(0o755)
        for argv, name in forms:
            watched.append((spawn(children, argv, cwd=folder), folder / name))
    events = poll_until(organ, lambda ev: all(scripted(ev, child.pid) for child, _ in watched))
    for child, script in watched:
        expected = sha(script) if script.parent == work else f"script:path:{safety.canonical_hint(str(script))}"
        assert scripted(events, child.pid)[-1] == expected == organ.subject_of(child.pid)
    assert all(MARK not in json.dumps(dict(e.attrs)) + e.subject for e in events)
    assert MARK not in json.dumps(organ.snapshot())


@macos
def test_inline_code_after_a_long_name_from_real_shells(home, organ, children):
    """`bash -login -c CODE` from a guarded folder: the code looks like a path to a script, and is stored nowhere."""
    proj = home / "Documents" / "proj"
    proj.mkdir(parents=True)
    code = f"read -p {MARK}.sh"
    forms = [["/bin/bash", "-login", "-c", code], ["/bin/bash", "-login", "-c", f"sleep 30; : {MARK}"],
             ["/bin/bash", "--login", "-c", code], ["/bin/bash", "-lc", code], ["/bin/bash", "+c", code]]
    if sh_is_bash():
        forms.append(["/bin/sh", "-login", "-c", code])
    watched = [spawn(children, argv, cwd=folder, stdin=subprocess.PIPE) for argv in forms for folder in (proj, home)]
    events = poll_until(organ, lambda ev: all(starts(ev, c.pid) and starts(ev, c.pid)[-1].attrs["path"] == "/bin/bash"
                                              for c in watched))
    for child in watched:
        assert any(MARK in a for a in kernel.args_cwd(child.pid)[0])     # the organ had the marker to leak
        assert starts(events, child.pid)[-1].attrs["script"] is None
        assert organ.subject_of(child.pid) == "program:platform:com.apple.bash"
    assert all(MARK not in json.dumps(dict(e.attrs)) + e.subject for e in events)
    assert MARK not in json.dumps(organ.snapshot()) and MARK not in repr(vars(organ))


@macos
@pytest.mark.parametrize("program, option, name", [("node", "--experimental-config-file", "x.js"),
                                                   ("bun", "--watch-excludes", "x.ts")])
def test_an_option_that_takes_no_argument_from_real_children(home, organ, children, program, option, name):
    exe = shutil.which(program)
    if exe is None:
        pytest.skip(f"{program} is not installed here")
    script = write(home / "w" / name, "setTimeout(() => {}, 30000)\n")
    write(home / "w" / f"other-{name}", "1\n")
    child = spawn(children, [exe, option, name, f"other-{name}"], cwd=script.parent)
    events = poll_until(organ, lambda ev: bool(scripted(ev, child.pid)) or child.poll() is not None)
    if child.poll() is not None:
        pytest.skip(f"this {program} reads the option otherwise")
    assert scripted(events, child.pid)[-1] == sha(script)


@macos
def test_a_borrowed_identifier_is_recognised_by_name(tmp_path, home, organ, children):
    exe = compile_c(tmp_path, "python3")
    subprocess.run(["/usr/bin/codesign", "-s", "-", "-f", "-i", "com.apple.python3", str(exe)], check=True,
                   capture_output=True, timeout=60)
    script = write(home / "w" / "b.py")
    child = spawn(children, [str(exe), str(script)])
    events = poll_until_seen(organ, child.pid)
    (start,) = starts(events, child.pid)
    assert start.attrs["cls"] == "local" and start.attrs["claimed_identifier"] == "com.apple.python3"
    assert start.subject == f"program:code:{start.attrs['cdhash']}"
    assert start.attrs["script"] == sha(script) and start.attrs["script_how"] == "name"


INTERPRETERS = [                                           # (program, script name, a script that only waits)
    ("/bin/bash", "w.sh", "sleep 30\n"), ("/bin/sh", "w.sh", "sleep 30\n"), ("/bin/zsh", "w.zsh", "sleep 30\n"),
    ("/bin/dash", "w.sh", "sleep 30\n"), ("/bin/ksh", "w.sh", "sleep 30\n"), ("/bin/tcsh", "w.csh", "sleep 30\n"),
    ("/bin/csh", "w.csh", "sleep 30\n"), ("/usr/bin/perl", "w.pl", "sleep 30;\n"),
    ("/usr/bin/perl5.34", "w.pl", "sleep 30;\n"), ("/usr/local/bin/python3", "w.py", "import time\ntime.sleep(30)\n"),
    ("/usr/bin/ruby", "w.rb", "sleep 30\n"), ("/usr/bin/python3", "w.py", "import time\ntime.sleep(30)\n"),
    ("/usr/bin/osascript", "w.scpt", "delay 30\n"), ("node", "w.js", "setTimeout(() => {}, 30000)\n"),
    ("bun", "w.js", "setTimeout(() => {}, 30000)\n"),
]
IDS = [p.rsplit("/", 1)[-1] + ("-local" if p.startswith("/usr/local/") else "") for p, _, _ in INTERPRETERS]


def table_knows(subject: str) -> bool:
    """Whether the program subject names a signing identifier the table maps to a family."""
    parts = subject.split(":")
    if subject.startswith("program:platform:"):
        return ":".join(parts[2:]) in executions.INTERPRETER_FAMILY
    if subject.startswith("program:team:"):
        return ":".join(parts[3:]) in executions.INTERPRETER_FAMILY
    return False


@macos
@pytest.mark.parametrize("program, name, text", INTERPRETERS, ids=IDS)
def test_each_installed_interpreter_is_recognised(home, organ, children, program, name, text):
    exe = program if program.startswith("/") else shutil.which(program)
    if exe is None or not os.path.exists(exe):
        pytest.skip(f"{program} is not installed here")
    script = write(home / "w" / name, text)
    child = spawn(children, [exe, str(script)])
    events = poll_until(organ, lambda ev: bool(scripted(ev, child.pid)))
    start = [e for e in starts(events, child.pid) if e.attrs["script"]][-1]
    found = start.attrs["script"]
    assert found in (sha(script), f"script:path:{os.path.realpath(script)}")       # .scpt is no script extension
    known = start.attrs["cls"] in ("platform", "team") and table_knows(start.subject)
    assert start.attrs["script_how"] == ("identifier" if known else "name")


@macos
def test_exec_inside_one_process_is_two_executions(organ, children):
    child = spawn(children, ["/bin/sh", "-c", "sleep 1; exec /bin/sleep 30"])
    # wait until /bin/sh has become the shell it selects, then watch the one exec that follows
    wait_for(lambda: kernel.identity(child.pid).identifier not in (None, "com.apple.sh"), timeout=10)
    organ.poll(now())
    events = poll_until(organ, lambda ev: any(e.subject == "program:platform:com.apple.sleep"
                                              for e in starts(ev, child.pid)))
    mine = [e for e in events if e.attrs.get("exec", "").startswith(f"{child.pid}.")]
    assert len(ends(mine)) == 1 and len(starts(mine)) == 1
    assert ends(mine)[0].attrs["exec"].split(".")[:2] == starts(mine)[0].attrs["exec"].split(".")[:2]
    assert ends(mine)[0].attrs["exec"] != starts(mine)[0].attrs["exec"]


@macos
def test_an_execution_is_announced_once_and_closed_once(organ, children):
    child = spawn(children, ["/bin/sleep", "30"])
    events = poll_until_seen(organ, child.pid)
    for _ in range(4):
        events += organ.poll(now())
    kill_group(child)
    events += poll_until(organ, lambda ev: bool(ends(ev, child.pid)))
    for _ in range(3):
        events += organ.poll(now())
    assert len(starts(events, child.pid)) == 1 and len(ends(events, child.pid)) == 1


@macos
def test_known_executions_from_the_snapshot_are_not_announced_again(guard, organ, children):
    child = spawn(children, ["/bin/sleep", "30"])
    poll_until_seen(organ, child.pid)
    again = ExecutionOrgan(kernel, guard, os.getuid(), organ.snapshot(), cell_pid=-1)
    events = again.poll(now()) + again.poll(now())
    assert starts(events, child.pid) == []
    assert again.subject_of(child.pid) == "program:platform:com.apple.sleep"


@macos
def test_a_snapshot_execution_that_is_gone_ends_while_down(guard, organ, children):
    child = spawn(children, ["/bin/sleep", "30"])
    poll_until_seen(organ, child.pid)
    snap = organ.snapshot()
    kill_group(child)
    later = ExecutionOrgan(kernel, guard, os.getuid(), snap, cell_pid=-1)
    (end,) = ends(later.poll(now()), child.pid)
    assert end.attrs["while_down"] is True and end.subject == "program:platform:com.apple.sleep"


@macos
def test_the_cells_own_children_are_not_announced(guard, children):
    cell = ExecutionOrgan(kernel, guard, os.getuid(), {})           # this process is the cell
    cell.poll(now())
    tool = spawn(children, ["/bin/sh", "-c", "/bin/sleep 30 & wait"])
    wait_for(lambda: any((kernel.proc(p) or Row(0, 0, 0, 0)).ppid == tool.pid for p in kernel.list_pids()),
             timeout=10)
    grandchild = next(p for p in kernel.list_pids() if (kernel.proc(p) or Row(0, 0, 0, 0)).ppid == tool.pid)
    events = poll_until_seen(cell, grandchild)
    events += cell.poll(now())
    assert starts(events, tool.pid) == []
    assert all(not k.startswith(f"{tool.pid}.") for k in cell.snapshot())
    assert starts(events, grandchild)[0].attrs["self"] is False


@macos
def test_no_argument_text_in_any_event(home, organ, children):
    script = write(home / "w" / "tok.py", "import time; time.sleep(30)\n")
    proj = home / "Documents" / "proj"
    proj.mkdir(parents=True)
    shell = spawn(children, ["/bin/sh", "-c", "sleep 30; :", f"--token={MARK}"])
    python = spawn(children, ["/usr/bin/python3", str(script), f"--token={MARK}"])
    perl = spawn(children, ["/usr/bin/perl", "-E", f"sleep 25; # {MARK} " + "x/" * 600], cwd=proj)
    stdin_shell = spawn(children, ["/bin/bash", "-s", "--", f"--token={MARK}"], stdin=subprocess.PIPE, cwd=proj)
    stdin_shell.stdin.write(b"sleep 30\n")
    stdin_shell.stdin.flush()
    # markers that end in a script extension, in the claim's place of a wrong reading
    debugger = spawn(children, ["/usr/bin/perl", "-de", f"sleep 25; # {MARK}.pl"], cwd=proj,
                     env={**os.environ, "PERLDB_OPTS": "NonStop"})
    ruby = spawn(children, ["/usr/bin/ruby", "-W0e", f"sleep 25 # {MARK}.rb"], cwd=proj)
    pids = (shell.pid, perl.pid, stdin_shell.pid, debugger.pid, ruby.pid)
    events = poll_until(organ, lambda ev: all(starts(ev, p) for p in pids) and python_start(ev, python.pid))
    for pid in pids:
        assert any(MARK in a for a in kernel.args_cwd(pid)[0])           # the organ had the marker to leak
    assert all(MARK not in json.dumps(dict(e.attrs)) + e.subject for e in events)
    assert MARK not in repr(vars(organ))
    assert python_start(events, python.pid).attrs["script"] == sha(script)
    assert starts(events, perl.pid)[-1].attrs["script"] is None
    assert starts(events, stdin_shell.pid)[-1].attrs["script"] is None
    assert starts(events, debugger.pid)[-1].attrs["script"] is None
    assert starts(events, ruby.pid)[-1].attrs["script"] is None
    stdin_shell.stdin.close()


@macos
def test_another_users_process_has_no_script_and_no_responsible(guard):
    if os.getuid() == 0:
        pytest.skip("run as root, pid 1 is the runner's own process")
    events = ExecutionOrgan(kernel, guard, os.getuid(), {}, cell_pid=-1).poll(now())
    (launchd,) = starts(events, 1)
    assert launchd.attrs["own"] is False and launchd.attrs["script"] is None and launchd.attrs["responsible"] is None
    assert launchd.attrs["launchd_child"] is False
