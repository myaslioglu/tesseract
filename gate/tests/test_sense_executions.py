import hashlib
import json
import os
import subprocess
import sys
import time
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
PYTHON = Identity("platform", "platform", "com.apple.python3", "aa" * 20)
BASH = Identity("platform", "platform", "com.apple.bash", "bb" * 20)
SLEEP = Identity("platform", "platform", "com.apple.sleep", "cc" * 20)
PY_EXE = "/Library/Frameworks/Python3.framework/Versions/3.12/Resources/Python.app/Contents/MacOS/Python"


def now() -> int:
    return int(time.time())


def sha(path: Path) -> str:
    return "script:sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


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
            cwd="/", responsible=None, unreadable=False):
        self.procs[pid] = dict(start=start, gen=gen, ppid=ppid, uid=uid, identity=identity, path=path, args=args,
                               cwd=cwd, responsible=responsible, unreadable=unreadable)

    def list_pids(self):
        self.calls["list_pids"] += 1
        return list(self.listing) if self.listing is not None else sorted(self.procs)

    def key(self, pid):
        self.calls["key"] += 1
        p = self.procs.get(pid)
        return None if p is None or p["unreadable"] else ExecKey(pid, p["start"], p["gen"])

    def exec_gen(self, pid):
        self.calls["exec_gen"] += 1
        p = self.procs.get(pid)
        return None if p is None else p["gen"]

    def proc(self, pid):
        self.calls["proc"] += 1
        p = self.procs.get(pid)
        return None if p is None else Row(pid, p["ppid"], p["uid"], p["start"])

    def path(self, pid):
        self.calls["path"] += 1
        p = self.procs.get(pid)
        return None if p is None else p["path"]

    def identity(self, pid):
        self.calls["identity"] += 1
        p = self.procs.get(pid)
        return Identity.unknown() if p is None else p["identity"]

    def args_cwd(self, pid):                             # answers for every uid: the organ must not ask for others
        self.calls["args_cwd"] += 1
        p = self.procs.get(pid)
        return None if p is None or p["args"] is None else (tuple(p["args"]), p["cwd"])

    def responsible(self, pid):                          # likewise
        self.calls["responsible"] += 1
        p = self.procs.get(pid)
        return None if p is None else p["responsible"]


def starts(events, pid=None):
    return [e for e in events if e.kind == "exec_start" and (pid is None or e.attrs["exec"].startswith(f"{pid}."))]


def ends(events, pid=None):
    return [e for e in events if e.kind == "exec_end" and (pid is None or e.attrs["exec"].startswith(f"{pid}."))]


# --- interpreters and their arguments (body) ------------------------------------------------------------------------

def test_interpreter_family():
    for name, fam in [("Python", "python"), ("python3.12", "python"), ("node", "node"), ("bash", "bash"),
                      ("ruby3.3", "ruby"), ("ls", None)]:
        assert executions.interpreter_family(name) == fam


def test_interpreter_family_more_spellings():
    for name, fam in [("python3", "python"), ("python-3.12", "python"), ("PYTHON2.7", "python"), ("perl5.34", "perl"),
                      ("zsh", "zsh"), ("sh", "sh"), ("dash", "dash"), ("ksh", "ksh"), ("tcsh", "tcsh"),
                      ("fish", "fish"), ("osascript", "osascript"), ("php8.3", "php"), ("lua5.4", "lua"),
                      ("deno", "deno"), ("bun", "bun"), ("sleep", None), ("pythonista", None), ("3", None),
                      ("", None), ("bash-5", "bash")]:
        assert executions.interpreter_family(name) == fam, name


def test_the_named_constants():
    for ident in ("com.apple.python3", "com.apple.python2", "com.apple.bash", "com.apple.zsh", "com.apple.sh",
                  "com.apple.dash", "com.apple.ksh", "com.apple.tcsh", "com.apple.perl", "com.apple.ruby",
                  "com.apple.osascript", "node"):
        assert ident in executions.INTERPRETER_IDS
    assert executions.STOP_OPTIONS == frozenset({"-c", "-e", "-m", "-p", "--eval", "--print", "-"})
    owv = executions.OPTIONS_WITH_VALUE
    assert owv["python"] == {"-W", "-X", "-Q"}
    for fam in ("bash", "sh", "zsh", "dash", "ksh"):
        assert owv[fam] == {"-o", "-O"}
    assert owv["perl"] == {"-I", "-M", "-m", "-x"}
    assert owv["ruby"] == {"-I", "-r", "-C"}
    assert owv["node"] == {"-r", "--require", "--import", "--loader"}
    assert set(executions.SCRIPT_EXTS) == {".py", ".sh", ".bash", ".zsh", ".command", ".js", ".mjs", ".cjs", ".ts",
                                           ".rb", ".pl", ".php", ".lua"}


def test_script_roots(tmp_path):
    assert executions.script_roots(tmp_path) == [tmp_path, Path("/private/tmp"), Path("/private/var/folders"),
                                                 Path("/opt/homebrew"), Path("/usr/local"), Path("/Users/Shared")]


@pytest.mark.parametrize("family, argv, expected", [
    ("python", ["python3", "x.py", "--flag"], "x.py"),
    ("python", ["python3", "-u", "-B", "x.py"], "x.py"),
    ("python", ["python3", "-W", "ignore", "x.py"], "x.py"),
    ("python", ["python3", "-X", "dev", "x.py"], "x.py"),
    ("python", ["python3", "-Wignore", "x.py"], "x.py"),
    ("python", ["python3", "-c", "print(1)"], None),
    ("python", ["python3", "-m", "http.server"], None),
    ("python", ["python3", "-uc", "print(1)"], None),
    ("python", ["python3", "-"], None),
    ("python", ["python3"], None),
    ("python", [], None),
    ("python", ["python3", "--", "x.py"], "x.py"),
    ("bash", ["bash", "-o", "errexit", "x.sh"], "x.sh"),
    ("bash", ["bash", "-O", "extglob", "x.sh"], "x.sh"),
    ("bash", ["bash", "-e", "x.sh"], None),                     # -e is a STOP_OPTIONS member, whatever bash means
    ("bash", ["bash", "-ec", "true"], None),
    ("bash", ["bash", "-x", "x.sh"], "x.sh"),
    ("perl", ["perl", "-I", "/tmp", "x.pl"], "x.pl"),
    ("perl", ["perl", "-I/tmp", "x.pl"], "x.pl"),
    ("perl", ["perl", "-m", "strict", "x.pl"], "x.pl"),       # the family's own option comes first
    ("perl", ["perl", "-e", "print 1"], None),
    ("perl", ["perl", "-pe", "s/a/b/"], None),
    ("ruby", ["ruby", "-r", "json", "x.rb"], "x.rb"),
    ("ruby", ["ruby", "-C", "/tmp", "x.rb"], "x.rb"),
    ("node", ["node", "--require", "dotenv/config", "x.js"], "x.js"),
    ("node", ["node", "--import=tsx", "x.ts"], "x.ts"),
    ("node", ["node", "--eval", "1"], None),
    ("node", ["node", "--eval=1"], None),
    ("node", ["node", "--print", "1"], None),
    ("node", ["node", "-p", "1"], None),
    ("zsh", ["zsh", "-o", "errexit", "x.zsh"], "x.zsh"),
    ("python", ["python3", "-o", "x.py"], "x.py"),            # -o takes a value only in the shells
])
def test_script_argument(family, argv, expected):
    assert script_argument(family, argv) == expected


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
    real_x_py = Path(os.path.realpath(x_py))

    found = recognise_script(PYTHON, PY_EXE, ["python3", str(x_py)], "/", guard)
    assert found is not None
    ref, checked = found
    assert checked is True and ref.subject() == sha(x_py) and ref.how == "identifier"
    assert ref.path == str(real_x_py)
    rel, rel_checked = recognise_script(PYTHON, PY_EXE, ["python3", "x.py"], str(w), guard)
    assert rel.subject() == sha(x_py) and rel_checked is True

    assert recognise_script(BASH, "/bin/bash", ["bash", "-o", "errexit", str(x_sh)], "/", guard)[0].subject() \
        == sha(x_sh)
    perl = Identity("platform", "platform", "com.apple.perl", "dd" * 20)
    assert recognise_script(perl, "/usr/bin/perl", ["perl", "-I", "/tmp", str(x_pl)], "/", guard)[0].subject() \
        == sha(x_pl)

    assert recognise_script(PYTHON, PY_EXE, ["python3", "-c", "print(1)"], str(w), guard) is None
    assert recognise_script(PYTHON, PY_EXE, ["python3", "-m", "http.server"], str(w), guard) is None
    assert recognise_script(PYTHON, PY_EXE, ["python3"], str(w), guard) is None
    assert recognise_script(SLEEP, "/bin/sleep", ["sleep", str(x_py)], "/", guard) is None
    assert recognise_script(PYTHON, PY_EXE, ["python3", "nothing-here.py"], str(w), guard) is None
    assert recognise_script(PYTHON, PY_EXE, ["python3", str(w / "gone.py")], "/", guard) is None

    big = write(w / "big.py", "#" * (safety.MAX_READ + 1))
    ref, checked = recognise_script(PYTHON, PY_EXE, ["python3", str(big)], "/", guard)
    assert checked is True and ref.subject() == f"script:path:{os.path.realpath(big)}"

    link = w / "via-link.py"
    link.symlink_to(x_py)
    ref, checked = recognise_script(PYTHON, PY_EXE, ["python3", str(link)], "/", guard)
    assert checked is True and ref.path == str(real_x_py) and ref.subject() == sha(x_py)

    # outside script_roots: checked, known by path, never opened
    outside = write(tmp_path / "outside" / "o.py")
    monkeypatch.setattr(executions, "script_roots", lambda home_dir: [Path(home_dir)])
    seen = []
    sense_touch.record(monkeypatch, seen)
    ref, checked = recognise_script(PYTHON, PY_EXE, ["python3", str(outside)], "/", guard)
    monkeypatch.undo()
    assert checked is True and ref.subject() == f"script:path:{os.path.realpath(outside)}"
    assert [p for n, p in seen if n == "open" and p and os.path.realpath(p) == os.path.realpath(outside)] == []
    assert any(n == "lstat" for n, _ in seen)


@macos
def test_a_system_script_outside_the_roots_is_known_by_path(guard, monkeypatch):
    target = next((p for p in ("/usr/bin/power_report.sh", "/usr/bin/binhex.pl", "/usr/bin/par.pl")
                   if os.path.isfile(p) and not os.path.islink(p)), None)
    if target is None:
        pytest.skip("no system script found outside the roots")
    seen = []
    sense_touch.record(monkeypatch, seen)
    ref, checked = recognise_script(BASH, "/bin/bash", ["bash", target], "/", guard)
    monkeypatch.undo()
    assert checked is True and ref.subject() == f"script:path:{target}"
    assert [p for n, p in seen if n == "open"] == []


def test_identifier_is_trusted_only_for_platform_and_team_code(home, guard):
    x_py = write(home / "w" / "x.py")
    team_node = Identity("team", "HX7739G8FX", "node", "ee" * 20)
    assert recognise_script(team_node, "/usr/local/bin/whatever", ["node", str(x_py)], "/", guard)[0].how \
        == "identifier"
    borrowed = Identity("local", None, "com.apple.python3", "ff" * 20)
    assert recognise_script(borrowed, str(home / "tool"), ["tool", str(x_py)], "/", guard) is None
    ref, _ = recognise_script(borrowed, str(home / "python3"), ["python3", str(x_py)], "/", guard)
    assert ref.how == "name"
    unsigned = Identity("unsigned", None, None, None)
    assert recognise_script(unsigned, "/opt/homebrew/bin/python3.12", ["python3.12", str(x_py)], "/", guard)[0].how \
        == "name"
    assert recognise_script(unsigned, None, ["python3", str(x_py)], "/", guard) is None
    other_platform = Identity("platform", "platform", "com.apple.sleep", "11" * 20)
    assert recognise_script(other_platform, "/opt/python3", ["python3", str(x_py)], "/", guard) is None


def test_a_script_in_a_guarded_folder_is_taken_unchecked_and_untouched(home, guard, monkeypatch):
    docs = home / "Documents"
    script = write(docs / "secret.py")
    ids = sense_touch.guarded_ids([docs])
    seen = []
    sense_touch.record(monkeypatch, seen)
    found = recognise_script(PYTHON, PY_EXE, ["python3", str(script)], "/", guard)
    relative = recognise_script(PYTHON, PY_EXE, ["python3", "secret.py"], str(docs), guard)
    monkeypatch.undo()
    assert sense_touch.touches(seen, ids) == []
    assert any(n == "lstat" for n, _ in seen)
    ref, checked = found
    assert checked is False and ref.sha256 is None
    assert ref.subject() == f"script:path:{safety.canonical_hint(str(script))}"
    assert relative[1] is False and relative[0].subject() == f"script:path:{safety.canonical_hint(str(script))}"


def test_a_script_behind_a_link_into_a_guarded_folder_is_untouched(home, guard, monkeypatch):
    docs = home / "Documents"
    write(docs / "real.py")
    run = home / "w" / "run.py"
    run.parent.mkdir()
    run.symlink_to(docs / "real.py")
    ids = sense_touch.guarded_ids([docs])
    seen = []
    sense_touch.record(monkeypatch, seen)
    ref, checked = recognise_script(PYTHON, PY_EXE, ["python3", str(run)], "/", guard)
    monkeypatch.undo()
    assert sense_touch.touches(seen, ids) == []
    assert any(n == "readlink" for n, _ in seen)
    assert checked is False and ref.subject() == f"script:path:{safety.canonical_hint(str(run))}"


def test_a_claimed_script_without_a_script_extension_is_never_opened(home, guard, monkeypatch):
    key = write(home / ".ssh" / "id_rsa", "-----BEGIN-----\n")
    seen = []
    sense_touch.record(monkeypatch, seen)
    ref, checked = recognise_script(BASH, "/bin/bash", ["bash", str(key)], "/", guard)
    monkeypatch.undo()
    assert checked is True and ref.subject() == f"script:path:{os.path.realpath(key)}"
    assert [p for n, p in seen if n == "open" and p and os.path.realpath(p) == os.path.realpath(key)] == []
    assert any(n == "lstat" for n, _ in seen)


def test_dotdot_after_a_link_is_walked_the_kernels_way(home, guard):
    src = home / "src"
    deep_tool = write(src / "deep" / "quiet" / "tool.py", "print('deep')\n")
    write(src / "quiet" / "tool.py", "print('folded')\n")
    (src / "deep" / "sub").mkdir()
    (src / "L").symlink_to("deep/sub")
    ref, checked = recognise_script(PYTHON, PY_EXE, ["python3", f"{src}/L/../quiet/tool.py"], "/", guard)
    assert checked is True and ref.subject() == sha(deep_tool)
    ref, _ = recognise_script(PYTHON, PY_EXE, ["python3", "L/../quiet/tool.py"], str(src), guard)
    assert ref.subject() == sha(deep_tool)


# --- the organ over a fake kernel (body) ----------------------------------------------------------------------------

def organ_over(fake, guard, known=None):
    return ExecutionOrgan(fake, guard, UID, dict(known or {}))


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
    by_pid = {int(e.attrs["exec"].split(".")[0]): e for e in starts(events)}
    py = by_pid[30]
    assert py.subject == "program:platform:com.apple.python3"
    assert dict(py.attrs) == {
        "exec": "30.1000000.1", "cls": "platform", "location": "other", "path": PY_EXE, "ppid": 20,
        "parent": "program:team:TEAM123456:com.example.term", "own": True, "launchd_child": False,
        "responsible": "program:team:TEAM123456:com.example.term", "script": sha(script),
        "script_how": "identifier", "script_location": "user_writable", "script_checked": True}
    term = by_pid[20]
    assert term.attrs["launchd_child"] is True and term.attrs["parent"] == "program:platform:com.apple.xpc.launchd"
    assert term.attrs["script"] is None and term.attrs["script_checked"] is False
    assert by_pid[1].attrs["own"] is False and by_pid[1].attrs["parent"] is None


def test_parent_and_responsible_are_found_in_the_same_poll_whatever_the_order(guard):
    fake = FakeKernel()
    fake.add(5, ppid=9, responsible=9)                   # the child is listed before its parent
    fake.add(9, ppid=1, identity=BASH, path="/bin/bash")
    fake.add(12, ppid=777, responsible=778)              # a parent the organ does not know
    events = organ_over(fake, guard).poll(now())
    by_pid = {int(e.attrs["exec"].split(".")[0]): e for e in starts(events)}
    assert by_pid[5].attrs["parent"] == "program:platform:com.apple.bash"
    assert by_pid[5].attrs["responsible"] == "program:platform:com.apple.bash"
    assert by_pid[12].attrs["parent"] is None and by_pid[12].attrs["responsible"] is None


def test_launchd_child_only_for_parent_pid_1(guard):
    fake = FakeKernel()
    fake.add(1, ppid=0, uid=0)
    fake.add(2, ppid=1)
    fake.add(3, ppid=2)
    fake.add(4, ppid=0)
    events = organ_over(fake, guard).poll(now())
    flags = {int(e.attrs["exec"].split(".")[0]): e.attrs["launchd_child"] for e in starts(events)}
    assert flags == {1: False, 2: True, 3: False, 4: False}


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


def test_an_unchecked_script_has_location_unknown(home, guard):
    secret = write(home / "Documents" / "s.py")
    fake = FakeKernel()
    fake.add(60, identity=PYTHON, path=PY_EXE, args=["python3", str(secret)])
    fake.add(61, identity=PYTHON, path=PY_EXE, args=["python3", "/.vol/1/2"])
    events = organ_over(fake, guard).poll(now())
    for pid in (60, 61):
        (start,) = starts(events, pid)
        assert start.attrs["script"].startswith("script:path:")
        assert start.attrs["script_checked"] is False and start.attrs["script_location"] == "unknown"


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


def test_kernel_calls_per_poll(guard):
    fake = FakeKernel()
    for pid in (90, 91, 92):
        fake.add(pid, args=["sleep", "1"])
    organ = organ_over(fake, guard)
    organ.poll(now())
    assert fake.calls["key"] == 3
    assert fake.calls["identity"] == fake.calls["path"] == fake.calls["args_cwd"] == 3
    fake.calls.clear()
    organ.poll(now())
    assert fake.calls["key"] == 3 and fake.calls["list_pids"] == 1
    assert sum(fake.calls[n] for n in ("identity", "path", "args_cwd", "responsible", "proc")) == 0


def test_known_executions_from_the_snapshot_are_not_announced_again_body(guard):
    fake = FakeKernel()
    fake.add(100)
    first = organ_over(fake, guard)
    first.poll(now())
    snap = first.snapshot()
    assert snap == {"100.1000000.1": "program:platform:com.apple.sleep"}
    second = organ_over(fake, guard, snap)
    assert second.poll(now()) == []
    assert second.subject_of(100) == "program:platform:com.apple.sleep"


def test_a_snapshot_execution_that_is_gone_ends_while_down_body(guard):
    fake = FakeKernel()
    fake.add(110)
    fake.add(111)
    known = {"110.1000000.1": "program:platform:com.apple.sleep", "999.5.5": "program:code:" + "ab" * 20}
    organ = organ_over(fake, guard, known)
    assert organ.subject_of(999) == "program:code:" + "ab" * 20      # before the first poll, from the snapshot
    events = organ.poll(now())
    (gone,) = ends(events)
    assert gone.subject == "program:code:" + "ab" * 20 and dict(gone.attrs) == {"exec": "999.5.5", "while_down": True}
    assert [e.attrs["exec"] for e in starts(events)] == ["111.1000000.1"]
    del fake.procs[110]
    (later,) = organ.poll(now())                          # seen by this instance, so not while down
    assert later.kind == "exec_end" and later.attrs["while_down"] is False


@pytest.mark.parametrize("breakage", ["empty", "unreadable"])
def test_a_failed_process_list_ends_nothing(guard, breakage):
    fake = FakeKernel()
    fake.add(120)
    fake.add(121)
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
    fake.add(130)
    fake.add(131)
    organ = organ_over(fake, guard)
    organ.poll(now())
    fake.procs[131]["unreadable"] = True
    events = organ.poll(now())
    assert [(e.kind, e.attrs["exec"]) for e in events] == [("exec_end", "131.1000000.1")]


def test_no_argument_text_in_any_event_body(home, guard):
    script = write(home / "w" / "job.py")
    fake = FakeKernel()
    fake.add(140, identity=PYTHON, path=PY_EXE, args=["python3", str(script), "--token=SECRETMARKER"],
             cwd=str(home / "w"))
    fake.add(141, args=["sleep", "30", "--token=SECRETMARKER"], cwd=str(home / "SECRETMARKER-dir"))
    fake.add(142, identity=PYTHON, path=PY_EXE, args=["python3", "-c", "SECRETMARKER"], cwd=str(home / "Documents"))
    organ = organ_over(fake, guard)
    events = organ.poll(now())
    assert len(events) == 3
    assert all("SECRETMARKER" not in json.dumps(dict(e.attrs)) + e.subject for e in events)
    assert "SECRETMARKER" not in repr(vars(organ))


# --- the organ over the real kernel (macOS) -------------------------------------------------------------------------

@pytest.fixture
def children():
    procs: list[subprocess.Popen] = []
    yield procs
    for p in procs:
        if p.poll() is None:
            p.kill()
        p.wait(timeout=10)


def spawn(children, argv, **kwargs):
    child = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             **kwargs)
    children.append(child)
    return child


@pytest.fixture
def organ(guard):
    """A real organ that has already absorbed the processes running before the test."""
    real = ExecutionOrgan(kernel, guard, os.getuid(), {})
    real.poll(now())
    return real


def poll_until(organ, predicate, timeout=5.0):
    events = []

    def step():
        events.extend(organ.poll(now()))
        return predicate(events)
    wait_for(step, timeout)
    return events


def poll_until_seen(organ, pid, timeout=5.0):
    return poll_until(organ, lambda events: bool(starts(events, pid)), timeout)


def poll_for(organ, seconds):
    events = []
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        events.extend(organ.poll(now()))
        time.sleep(0.05)
    return events


def python_start(events, pid):
    found = [e for e in starts(events, pid) if (e.attrs["path"] or "").endswith("Python")]
    return found[-1] if found else None


@macos
def test_a_real_python_child_is_recognised_with_its_script(home, organ, children):
    script = write(home / "work.py", "import time; time.sleep(30)\n")
    child = spawn(children, ["/usr/bin/python3", str(script)])
    events = poll_until(organ, lambda ev: python_start(ev, child.pid) is not None, timeout=10.0)
    start = python_start(events, child.pid)
    assert start.attrs["script"] == sha(script) and start.attrs["script_how"] == "identifier"
    assert start.attrs["script_checked"] is True and start.attrs["own"] is True


@macos
def test_a_relative_script_is_resolved_against_the_childs_directory(home, organ, children):
    script = write(home / "w" / "run.sh", "sleep 30\n")
    child = spawn(children, ["/bin/bash", "run.sh"], cwd=script.parent)
    events = poll_until(organ, lambda ev: any(e.attrs["script"] for e in starts(ev, child.pid)))
    assert [e.attrs["script"] for e in starts(events, child.pid) if e.attrs["script"]][-1] == sha(script)


@macos
def test_an_option_with_a_value_is_skipped(home, organ, children):
    script = write(home / "w" / "opt.sh", "sleep 30\n")
    child = spawn(children, ["/bin/bash", "-o", "errexit", str(script)])
    events = poll_until(organ, lambda ev: any(e.attrs["script"] for e in starts(ev, child.pid)))
    assert [e.attrs["script"] for e in starts(events, child.pid) if e.attrs["script"]][-1] == sha(script)


@macos
def test_a_borrowed_identifier_is_recognised_by_name(tmp_path, home, organ, children):
    exe = compile_c(tmp_path, "python3")
    subprocess.run(["/usr/bin/codesign", "-s", "-", "-f", "-i", "com.apple.python3", str(exe)], check=True,
                   capture_output=True, timeout=60)
    script = write(home / "w" / "b.py")
    child = spawn(children, [str(exe), str(script)])
    events = poll_until_seen(organ, child.pid)
    (start,) = starts(events, child.pid)
    assert start.attrs["cls"] == "local"
    assert start.attrs["script"] == sha(script) and start.attrs["script_how"] == "name"


@macos
def test_exec_inside_one_process_is_two_executions(organ, children):
    child = spawn(children, ["/bin/sh", "-c", "sleep 1; exec /bin/sleep 30"])
    time.sleep(0.3)                                       # past /bin/sh's own exec into the shell it selects
    events = poll_for(organ, 3.0)
    mine = [e for e in events if e.attrs.get("exec", "").startswith(f"{child.pid}.")]
    kinds = [(e.kind, e.subject) for e in mine]
    assert ("exec_start", "program:platform:com.apple.sleep") in kinds
    assert len({e.attrs["exec"] for e in mine if e.kind == "exec_start"}) == 2
    assert len({e.attrs["exec"].split(".")[1] for e in mine}) == 1          # one start time: one process
    assert len(ends(mine)) == 1


@macos
def test_an_execution_is_announced_once_and_closed_once(organ, children):
    child = spawn(children, ["/bin/sleep", "30"])
    time.sleep(0.3)
    events = []
    for _ in range(5):
        events += organ.poll(now())
        time.sleep(0.05)
    child.kill()
    child.wait(timeout=10)
    events += poll_until(organ, lambda ev: bool(ends(ev, child.pid)))
    events += poll_for(organ, 0.3)
    assert len(starts(events, child.pid)) == 1 and len(ends(events, child.pid)) == 1


@macos
def test_known_executions_from_the_snapshot_are_not_announced_again(guard, organ, children):
    child = spawn(children, ["/bin/sleep", "30"])
    time.sleep(0.3)
    poll_until_seen(organ, child.pid)
    again = ExecutionOrgan(kernel, guard, os.getuid(), organ.snapshot())
    events = again.poll(now()) + poll_for(again, 0.3)
    assert starts(events, child.pid) == []
    assert again.subject_of(child.pid) == "program:platform:com.apple.sleep"


@macos
def test_a_snapshot_execution_that_is_gone_ends_while_down(guard, organ, children):
    child = spawn(children, ["/bin/sleep", "30"])
    time.sleep(0.3)
    poll_until_seen(organ, child.pid)
    snap = organ.snapshot()
    child.kill()
    child.wait(timeout=10)
    later = ExecutionOrgan(kernel, guard, os.getuid(), snap)
    (end,) = ends(later.poll(now()), child.pid)
    assert end.attrs["while_down"] is True and end.subject == "program:platform:com.apple.sleep"


@macos
def test_no_argument_text_in_any_event(home, organ, children):
    script = write(home / "w" / "tok.py", "import time; time.sleep(30)\n")
    shell = spawn(children, ["/bin/sh", "-c", "sleep 30; :", "--token=SECRETMARKER"])
    python = spawn(children, ["/usr/bin/python3", str(script), "--token=SECRETMARKER"])
    events = poll_until(organ, lambda ev: bool(starts(ev, shell.pid)) and python_start(ev, python.pid) is not None,
                        timeout=10.0)
    assert "--token=SECRETMARKER" in kernel.args_cwd(shell.pid)[0]      # the organ had the marker to leak
    assert all("SECRETMARKER" not in json.dumps(dict(e.attrs)) + e.subject for e in events)
    assert "SECRETMARKER" not in repr(vars(organ))
    assert python_start(events, python.pid).attrs["script"] == sha(script)


@macos
def test_another_users_process_has_no_script_and_no_responsible(guard):
    events = ExecutionOrgan(kernel, guard, os.getuid(), {}).poll(now())
    (launchd,) = starts(events, 1)
    assert launchd.attrs["own"] is False and launchd.attrs["script"] is None and launchd.attrs["responsible"] is None
    assert launchd.attrs["launchd_child"] is False
