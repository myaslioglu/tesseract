import ast
import os
import struct
import subprocess
import sys
import time
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st
from sense_helpers import compile_c, wait_for

from tesseract_gate.sense.model import ExecKey, Identity
from tesseract_gate.sense.organs import kernel

macos = pytest.mark.skipif(sys.platform != "darwin", reason="macOS organ")
KERNEL_SOURCE = Path(kernel.__file__)
VALID, PLATFORM, SIGNED = 0x1, 0x4000000, 0x20000000
HASH = bytes(range(20))


@pytest.fixture
def spawn():
    """Start children that are always terminated and waited for, also when the test fails."""
    children = []

    def start(argv, **kw):
        child = subprocess.Popen(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kw)
        children.append(child)
        return child

    yield start
    for child in children:
        if child.poll() is None:
            child.terminate()
        try:
            child.wait(timeout=5)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait(timeout=5)


def _running(child, exe):
    """Wait until the child has exec'd `exe`, so the kernel answers for it and not for the forked test process."""
    want = os.path.realpath(exe)
    wait_for(lambda: kernel.path(child.pid) == want)


# --- the process list and each process ----------------------------------------------------------------------------

@macos
def test_list_pids_matches_ps():
    ours = set(kernel.list_pids())
    ps = {int(x) for x in subprocess.run(["/bin/ps", "-A", "-o", "pid="], capture_output=True, text=True,
                                         timeout=30).stdout.split()}
    assert len(ours ^ ps) <= 25 and len(ours) > 100          # churn only


@macos
def test_this_process_and_its_ancestors_are_listed():
    listed = set(kernel.list_pids())
    pid, seen = os.getpid(), []
    while True:
        assert pid in listed
        row = kernel.proc(pid)
        assert row is not None and row.pid == pid
        seen.append(pid)
        if pid == 1:
            break
        assert len(seen) < 64
        pid = row.ppid
    assert seen[-1] == 1


@macos
def test_proc_of_another_users_process():
    # On this Mac PROC_PIDTBSDINFO is refused (EPERM) for other users' processes, launchd included; the row then
    # comes from sysctl KERN_PROC_PID, which answers for every process.
    row = kernel.proc(1)
    assert row is not None
    assert (row.pid, row.ppid, row.uid) == (1, 0, 0)
    assert 0 < row.start_us < time.time() * 1_000_000


@macos
def test_proc_row_of_a_child(spawn):
    child = spawn(["/bin/sleep", "30"])
    row = kernel.proc(child.pid)
    assert (row.pid, row.ppid, row.uid) == (child.pid, os.getpid(), os.getuid())
    assert abs(row.start_us - time.time() * 1_000_000) < 5_000_000


@macos
def test_start_time_keeps_its_microseconds(spawn):
    for _ in range(3):
        before = time.time()
        child = spawn(["/bin/sleep", "30"])
        after = time.time()
        start = kernel.proc(child.pid).start_us
        assert (before - 0.01) * 1_000_000 <= start <= (after + 0.01) * 1_000_000


@macos
def test_both_process_row_sources_agree_on_an_own_child(spawn):
    child = spawn(["/bin/sleep", "30"])
    _running(child, "/bin/sleep")
    assert kernel._proc_bsdinfo(child.pid) == kernel._proc_kinfo(child.pid) is not None


@macos
def test_path_of_a_child_and_of_launchd(spawn):
    child = spawn(["/bin/sleep", "30"])
    _running(child, "/bin/sleep")
    assert kernel.path(child.pid) == "/bin/sleep"
    assert kernel.path(1) == "/sbin/launchd"


# --- the execution key ---------------------------------------------------------------------------------------------

@macos
def test_exec_generation_changes_on_exec(spawn):
    child = spawn(["/bin/sh", "-c", "sleep 1; exec /bin/sleep 30"])
    before = kernel.key(child.pid)
    wait_for(lambda: kernel.path(child.pid) == "/bin/sleep")
    after = kernel.key(child.pid)
    assert (before.pid, before.start_us) == (after.pid, after.start_us) and before.gen != after.gen


@macos
def test_key_is_stable_and_two_runs_of_one_program_differ(spawn):
    one, two = spawn(["/bin/sleep", "30"]), spawn(["/bin/sleep", "30"])
    _running(one, "/bin/sleep")
    _running(two, "/bin/sleep")
    key = kernel.key(one.pid)
    row = kernel.proc(one.pid)
    assert key == ExecKey(one.pid, row.start_us, kernel.exec_gen(one.pid)) == kernel.key(one.pid)
    assert kernel.exec_gen(one.pid) != kernel.exec_gen(two.pid)


# --- code identity -------------------------------------------------------------------------------------------------

@macos
def test_platform_tool_identity(spawn):
    child = spawn(["/bin/sleep", "30"])
    _running(child, "/bin/sleep")
    ident = kernel.identity(child.pid)
    assert (ident.cls, ident.signer, ident.identifier) == ("platform", "platform", "com.apple.sleep")
    assert len(ident.cdhash) == 40 and int(ident.cdhash, 16) >= 0


@macos
def test_compiled_binary_is_local_named_by_code_hash(tmp_path, spawn):
    exe = compile_c(tmp_path, "sleeper")
    child = spawn([exe])
    _running(child, exe)
    ident = kernel.identity(child.pid)
    assert ident.cls == "local" and ident.signer is None and len(ident.cdhash) == 40
    assert ident.subject(kernel.key(child.pid)) == f"program:code:{ident.cdhash}"


@macos
def test_borrowed_identifier_is_still_local(tmp_path, spawn):
    exe = compile_c(tmp_path, "fake")
    subprocess.run(["/usr/bin/codesign", "-s", "-", "-f", "-i", "com.apple.zsh", exe], check=True,
                   capture_output=True, timeout=60)
    child = spawn([exe])
    _running(child, exe)
    ident = kernel.identity(child.pid)
    assert ident.cls == "local" and ident.signer is None and ident.identifier == "com.apple.zsh"
    assert ident.subject(kernel.key(child.pid)).startswith("program:code:")


@macos
def test_identity_of_another_users_process():
    assert kernel.identity(1).cls == "platform"


@macos
def test_identity_of_pid_zero_is_unknown():
    # csops with pid 0 answers for the caller itself, so pid 0 is never asked.
    assert kernel.identity(0) == Identity.unknown()


@macos
def test_team_identities_name_their_team_apart_from_their_identifier():
    team = [ident for ident in map(kernel.identity, kernel.list_pids()) if ident.cls == "team"]
    if not team:
        pytest.skip("no team-signed process is running")
    # Counted, not listed: a failure must not print the names of this machine's programs.
    unnamed = sum(1 for ident in team if not ident.signer or ident.signer == ident.identifier)
    assert unnamed == 0


def _blob(text):
    data = text.encode() + b"\0"
    return struct.pack(">II", 0xFADE7171, 8 + len(data)) + data


def _fake_csops(status=None, category=None, identifier=None, team=None, cdhash=None):
    answers = {0: None if status is None else struct.pack("<I", status),
               17: None if category is None else struct.pack("<I", category),
               5: cdhash,
               11: None if identifier is None else _blob(identifier),
               14: None if team is None else _blob(team)}

    def csops(pid, op, size):
        data = answers[op]
        return None if data is None else data.ljust(size, b"\0")[:size]
    return csops


@macos
@pytest.mark.parametrize("fake, expected", [
    (dict(status=None, category=1, identifier="com.apple.x", cdhash=HASH), Identity.unknown()),
    (dict(status=VALID | SIGNED | PLATFORM, category=1, identifier="com.apple.x", cdhash=HASH),
     Identity("platform", "platform", "com.apple.x", HASH.hex())),
    (dict(status=VALID | SIGNED, category=1, identifier="com.apple.x", cdhash=HASH),
     Identity("platform", "platform", "com.apple.x", HASH.hex())),
    (dict(status=VALID | PLATFORM, category=None, identifier=None, cdhash=None),
     Identity("platform", "platform", None, None)),
    (dict(status=VALID | SIGNED, category=6, identifier="com.example.tool", team="ABCDE12345", cdhash=HASH),
     Identity("team", "ABCDE12345", "com.example.tool", HASH.hex())),
    (dict(status=VALID | SIGNED, category=10, identifier="com.apple.zsh", cdhash=HASH),
     Identity("local", None, "com.apple.zsh", HASH.hex())),
    (dict(status=VALID | SIGNED, category=None, identifier=None, cdhash=HASH),
     Identity("local", None, None, HASH.hex())),
    (dict(status=SIGNED, category=10, identifier="com.example.broken", cdhash=HASH),
     Identity("unsigned", None, None, HASH.hex())),
    (dict(status=0, category=10), Identity("unsigned", None, None, None)),
])
def test_class_follows_decision_two(monkeypatch, fake, expected):
    monkeypatch.setattr(kernel, "_csops", _fake_csops(**fake))
    ident = kernel.identity(os.getpid())
    assert ident == expected
    if ident.cls == "local":
        assert ident.subject(ExecKey(1, 2, 3)) == f"program:code:{HASH.hex()}"


@macos
def test_csops_refuses_operations_that_are_not_reads(monkeypatch):
    calls = []

    class Libs:
        @staticmethod
        def csops(pid, op, buf, size):
            calls.append(op)
            return 0

    monkeypatch.setattr(kernel, "_libs", lambda: Libs)
    for op in (1, 2, 3, 4, 6, 7, 8, 9, 10, 12, 13, 15, 16, 18, -1, 2**32 + 5):
        assert kernel._csops(os.getpid(), op, 4) is None
    assert calls == []
    for op in (0, 5, 11, 14, 17):
        assert kernel._csops(os.getpid(), op, 4) == b"\0" * 4
    assert calls == [0, 5, 11, 14, 17]


# --- the owner's processes only ------------------------------------------------------------------------------------

@macos
def test_args_and_cwd_of_an_own_child(tmp_path, spawn):
    exe = compile_c(tmp_path, "sleeper")
    child = spawn([exe, "sense-marker-argument"], cwd=tmp_path)
    _running(child, exe)
    argv, cwd = kernel.args_cwd(child.pid)
    assert argv[-1] == "sense-marker-argument"
    assert cwd == os.path.realpath(tmp_path)


@macos
def test_arguments_stop_before_the_environment(tmp_path, spawn):
    exe = compile_c(tmp_path, "sleeper")
    child = spawn([exe, "first", "second"], cwd=tmp_path, env={"SENSE_ENV_MARKER": "must-not-come-back"})
    _running(child, exe)
    argv, _ = kernel.args_cwd(child.pid)
    assert argv == (str(exe), "first", "second")
    assert not any("SENSE_ENV_MARKER" in item or "must-not-come-back" in item for item in argv)


@macos
def test_argument_parsing_takes_exactly_argc_arguments():
    head = struct.pack("<i", 2) + b"/bin/tool\0\0\0\0"
    assert kernel._arguments(head + b"tool\0x\0SECRET=1\0") == ("tool", "x")
    assert kernel._arguments(head + b"tool\0") is None                 # fewer than argc: nothing
    assert kernel._arguments(head + b"tool\0x") is None                 # cut inside the last argument: nothing
    assert kernel._arguments(b"\x01\0") is None


@macos
def test_an_argument_that_is_not_utf8_comes_back_storable(tmp_path, spawn):
    exe = compile_c(tmp_path, "sleeper")
    child = spawn([bytes(exe), b"\xff\xfe"], cwd=tmp_path)
    _running(child, exe)
    argv, cwd = kernel.args_cwd(child.pid)
    for text in (*argv, cwd):
        text.encode("utf-8")
    assert argv[-1] == "\\xff\\xfe"


@macos
def test_args_of_another_users_process_are_none():
    assert kernel.args_cwd(1) is None


@macos
def test_responsible_of_a_child_is_a_pid(spawn):
    child = spawn(["/bin/sleep", "30"])
    _running(child, "/bin/sleep")
    responsible = kernel.responsible(child.pid)
    assert isinstance(responsible, int) and responsible > 0 and responsible in kernel.list_pids()
    assert kernel.responsible(1) is None


# --- never raises --------------------------------------------------------------------------------------------------

@macos
@given(st.integers(min_value=-5, max_value=2**31 - 1))
def test_calls_never_raise(pid):
    kernel.proc(pid); kernel.exec_gen(pid); kernel.key(pid); kernel.path(pid); kernel.identity(pid)
    kernel.args_cwd(pid); kernel.responsible(pid)


@macos
@pytest.mark.parametrize("pid", [-2**40, -1, 2**31, 2**63, 2**80])
def test_pids_outside_the_kernel_range_are_empty(pid):
    assert (kernel.proc(pid), kernel.exec_gen(pid), kernel.key(pid), kernel.path(pid), kernel.args_cwd(pid),
            kernel.responsible(pid)) == (None,) * 6
    assert kernel.identity(pid) == Identity.unknown()


def test_every_call_is_safe_off_macos(monkeypatch):
    def no_library():
        raise AssertionError("a library was loaded off macOS")

    monkeypatch.setattr(kernel, "_libs", no_library)
    for platform in ("linux", "win32"):
        monkeypatch.setattr(sys, "platform", platform)
        assert kernel.list_pids() == []
        pid = os.getpid()
        assert (kernel.proc(pid), kernel.exec_gen(pid), kernel.key(pid), kernel.path(pid), kernel.args_cwd(pid),
                kernel.responsible(pid)) == (None,) * 6
        assert kernel.identity(pid) == Identity.unknown()


def test_the_module_imports_without_loading_a_library_or_starting_a_process():
    probe = ("import ctypes\n"
             "def boom(*a, **k): raise AssertionError('library loaded at import')\n"
             "ctypes.CDLL = boom\n"
             "import tesseract_gate.sense.organs.kernel\n")
    subprocess.run([sys.executable, "-c", probe], check=True, timeout=60)
    imported = set()
    for node in ast.walk(ast.parse(KERNEL_SOURCE.read_text())):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imported.add((node.module or "").split(".")[0])
    assert not imported & {"subprocess", "signal", "multiprocessing"}
