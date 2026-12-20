import ast
import ctypes
import os
import struct
import subprocess
import sys
import time
from pathlib import Path

import pytest
from hypothesis import given, settings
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
    assert 0 not in ours                                     # the kernel is not a program the cell watches


@macos
def test_a_full_pid_buffer_is_asked_for_again(monkeypatch):
    calls = []

    class Libs:
        @staticmethod
        def proc_listallpids(buf, size):
            calls.append(size)
            if buf is None:
                return 10                                    # an estimate far below the 300 that exist
            written = min(size // 4, 300)
            for i in range(written):
                buf[i] = i                                   # pid 0 first, as the kernel lists it
            return written

    monkeypatch.setattr(kernel, "_libs", lambda: Libs)
    assert kernel.list_pids() == list(range(1, 300))
    assert len(calls) > 2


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
def test_both_row_sources_carry_the_effective_uid(monkeypatch):
    kinfo = bytearray(648)
    struct.pack_into("<qi", kinfo, 0, 1_700_000_000, 5)
    struct.pack_into("<i", kinfo, 40, 4242)
    struct.pack_into("<II", kinfo, 392, 501, 502)            # real and saved uid
    struct.pack_into("<I", kinfo, 420, 0)                    # effective uid
    struct.pack_into("<ii", kinfo, 560, 1, 77)               # parent, process group
    monkeypatch.setattr(kernel, "_sysctl", lambda mib, size: bytes(kinfo))
    assert kernel._proc_kinfo(4242) == kernel.ProcRow(4242, 1, 0, 1_700_000_000_000_005)

    bsd = bytearray(136)
    struct.pack_into("<IIII", bsd, 12, 4242, 1, 0, 20)       # pid, parent, effective uid, gid
    struct.pack_into("<I", bsd, 28, 501)                     # real uid
    struct.pack_into("<I", bsd, 36, 502)                     # saved uid
    struct.pack_into("<QQ", bsd, 120, 1_700_000_000, 5)
    monkeypatch.setattr(kernel, "_pidinfo", lambda pid, flavor, size: bytes(bsd))
    assert kernel._proc_bsdinfo(4242) == kernel.ProcRow(4242, 1, 0, 1_700_000_000_000_005)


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
    keys = []
    wait_for(lambda: keys.append(kernel.key(child.pid)) or keys[-1] is not None)   # /bin/sh execs bash at once
    before = keys[-1]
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


@macos
def test_key_is_none_when_the_generation_moves_during_the_read(monkeypatch):
    gens = iter([7, 8])
    monkeypatch.setattr(kernel, "exec_gen", lambda pid: next(gens))
    assert kernel.key(os.getpid()) is None
    gens = iter([7, 7])
    assert kernel.key(os.getpid()) == ExecKey(os.getpid(), kernel.proc(os.getpid()).start_us, 7)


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
    # 1. the status call fails
    (dict(status=None, category=1, identifier="com.apple.x", cdhash=HASH), Identity.unknown()),
    # 2. not valid: unsigned, whatever the blob says
    (dict(status=SIGNED, category=10, identifier="com.example.broken", cdhash=HASH),
     Identity("unsigned", None, None, None)),
    (dict(status=0, category=10), Identity("unsigned", None, None, None)),
    (dict(status=SIGNED, category=6, identifier="com.example.tool", team="ABCDE12345", cdhash=HASH),
     Identity("unsigned", None, None, None)),
    (dict(status=SIGNED | PLATFORM, category=1, identifier="com.apple.x", cdhash=HASH),
     Identity("unsigned", None, None, None)),
    # 3. platform: category 1 or the flag, before any team
    (dict(status=VALID | SIGNED | PLATFORM, category=1, identifier="com.apple.x", cdhash=HASH),
     Identity("platform", "platform", "com.apple.x", HASH.hex())),
    (dict(status=VALID | SIGNED, category=1, identifier="com.apple.x", cdhash=HASH),
     Identity("platform", "platform", "com.apple.x", HASH.hex())),
    (dict(status=VALID | PLATFORM, category=None, identifier=None, cdhash=None),
     Identity("platform", "platform", None, None)),
    (dict(status=VALID | SIGNED | PLATFORM, category=6, identifier="com.apple.x", team="ABCDE12345", cdhash=HASH),
     Identity("platform", "platform", "com.apple.x", HASH.hex())),
    # 4. team
    (dict(status=VALID | SIGNED, category=6, identifier="com.example.tool", team="ABCDE12345", cdhash=HASH),
     Identity("team", "ABCDE12345", "com.example.tool", HASH.hex())),
    # 5. local, named by its code hash; without one it cannot be named
    (dict(status=VALID | SIGNED, category=10, identifier="com.apple.zsh", cdhash=HASH),
     Identity("local", None, "com.apple.zsh", HASH.hex())),
    (dict(status=VALID | SIGNED, category=None, identifier=None, cdhash=HASH),
     Identity("local", None, None, HASH.hex())),
    (dict(status=VALID | SIGNED, category=10, identifier="com.apple.zsh", cdhash=None), Identity.unknown()),
])
def test_class_follows_decision_two(monkeypatch, fake, expected):
    monkeypatch.setattr(kernel, "_csops", _fake_csops(**fake))
    ident = kernel.identity(os.getpid())
    assert ident == expected
    if ident.cls == "local":
        assert ident.subject(ExecKey(1, 2, 3)) == f"program:code:{HASH.hex()}"


@macos
def test_identity_read_across_an_exec_is_unknown(monkeypatch):
    # The reviewer's forced order: the status of a platform program, then the process execs a local program that
    # borrows an Apple identifier. The answer must not mix the two.
    state = {"gen": 7}

    def csops(pid, op, size):
        if op == 0:
            answer = struct.pack("<I", VALID | SIGNED | PLATFORM)
            state["gen"] = 8                                 # the exec happens right after the status read
            return answer.ljust(size, b"\0")
        return _fake_csops(status=VALID | SIGNED, category=10, identifier="com.apple.zsh", cdhash=HASH)(pid, op, size)

    monkeypatch.setattr(kernel, "_csops", csops)
    monkeypatch.setattr(kernel, "exec_gen", lambda pid: state["gen"])
    assert kernel.identity(os.getpid()) == Identity.unknown()


@macos
def test_identity_read_across_an_exec_at_the_team_read_is_unknown(monkeypatch):
    # The last read: a local program's identifier, then an exec before the team read puts it under another's team.
    state = {"gen": 7}
    fake = _fake_csops(status=VALID | SIGNED, category=10, identifier="com.example.own", team="ABCDE12345",
                       cdhash=HASH)

    def csops(pid, op, size):
        if op == 14:
            state["gen"] = 8
        return fake(pid, op, size)

    monkeypatch.setattr(kernel, "_csops", csops)
    monkeypatch.setattr(kernel, "exec_gen", lambda pid: state["gen"])
    assert kernel.identity(os.getpid()) == Identity.unknown()


@macos
@pytest.mark.parametrize("gens", [[None], [None, None], [7, None], [7, 8]])
def test_identity_without_one_stable_generation_is_unknown(monkeypatch, gens):
    sequence = iter(gens)
    monkeypatch.setattr(kernel, "_csops", _fake_csops(status=VALID | SIGNED | PLATFORM, category=1,
                                                       identifier="com.apple.x", cdhash=HASH))
    monkeypatch.setattr(kernel, "exec_gen", lambda pid: next(sequence))
    assert kernel.identity(os.getpid()) == Identity.unknown()


@macos
def test_identifier_text_that_is_not_utf8_comes_back_storable(monkeypatch):
    blob = b"com.\xff\xfeexample\0"
    blob = struct.pack(">II", 0, 8 + len(blob)) + blob
    fake = _fake_csops(status=VALID | SIGNED, category=10, cdhash=HASH)

    def csops(pid, op, size):
        return blob.ljust(size, b"\0") if op == 11 else fake(pid, op, size)

    monkeypatch.setattr(kernel, "_csops", csops)
    ident = kernel.identity(os.getpid())
    assert ident.identifier == "com.\\xff\\xfeexample"
    ident.identifier.encode("utf-8")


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
@pytest.mark.parametrize("exe, argv", [("sleeper", ("", "first")), ("/bin/sleep", ("", "30")),
                                       ("sleeper", ("", "", "x"))])
def test_an_empty_first_argument_does_not_reach_the_environment(tmp_path, spawn, exe, argv):
    if exe == "sleeper":
        exe = compile_c(tmp_path, "sleeper")
    child = spawn(list(argv), executable=exe, cwd=tmp_path, env={"SENSE_ENV_MARKER": "must-not-come-back"})
    _running(child, exe)
    got, _ = kernel.args_cwd(child.pid)
    assert got == argv


@macos
def test_argument_parsing_takes_exactly_argc_arguments():
    # The kernel pads the executable path so that argv[0] starts at 4 + roundup8(len(path) + 1): byte 20 here.
    head = struct.pack("<i", 2) + b"/bin/tool".ljust(16, b"\0")
    assert kernel._arguments(head + b"tool\0x\0SECRET=1\0") == ("tool", "x")
    assert kernel._arguments(head + b"\0x\0SECRET=1\0") == ("", "x")    # an empty argv[0] is an argument
    assert kernel._arguments(struct.pack("<i", 0) + b"/bin/tool".ljust(16, b"\0") + b"SECRET=1\0") == ()
    assert kernel._arguments(head + b"tool\0") is None                 # fewer than argc: nothing
    assert kernel._arguments(head + b"tool\0x") is None                 # cut inside the last argument: nothing
    assert kernel._arguments(struct.pack("<i", 2) + bytes(28)) is None  # a cut buffer: argc, then zeros
    assert kernel._arguments(b"\x01\0") is None
    # A path of 8 bytes: its own NUL makes 9, so argv[0] starts at 4 + 16 = 20, not at 4 + 8.
    eight = struct.pack("<i", 2) + b"/bin/too".ljust(16, b"\0")
    assert kernel._arguments(eight + b"tool\0x\0SECRET=1\0") == ("tool", "x")
    # What lies where the padding should be is not padding: not the layout this code knows.
    assert kernel._arguments(struct.pack("<i", 2) + b"/bin/tool\0\0\0X\0\0\0" + b"tool\0x\0") is None


@macos
def test_a_read_that_fills_the_whole_request_is_not_trusted(monkeypatch):
    # A process that execs between the size query and the read grows its area; the kernel then fills the whole
    # request with bytes that parse as empty arguments. A whole read returns less than a request with slack.
    requested = []
    body = struct.pack("<i", 2) + b"A" * 100

    def sysctl(mib, size):
        if tuple(mib) == (1, 8):
            return struct.pack("<i", 1_048_576)
        requested.append(size)
        return (body + b"\0" * size)[:size] if fill else body + b"\0" * 4 + b"x\0y\0"  # argv[0] at 4 + roundup8(101)

    monkeypatch.setattr(kernel, "_sysctl_size", lambda mib: 5_580)
    monkeypatch.setattr(kernel, "_sysctl", sysctl)
    monkeypatch.setattr(kernel, "_cwd", lambda pid: "/somewhere")
    fill = True
    assert kernel.args_cwd(os.getpid()) is None
    fill = False
    assert kernel.args_cwd(os.getpid()) == (("x", "y"), "/somewhere")
    assert requested == [5_580 + 4096] * 2


@macos
def test_a_megabyte_of_arguments_is_still_read(tmp_path, spawn):
    # The kernel refuses a request above kern.argmax + 4 bytes; the area here is within 4 KiB of that limit.
    exe = compile_c(tmp_path, "sleeper")
    child = spawn([exe, "big-marker"], cwd=tmp_path, env={"BIG": "x" * 1_044_000})
    _running(child, exe)
    assert kernel.args_cwd(child.pid) == ((str(exe), "big-marker"), os.path.realpath(tmp_path))


def _dir_of_length(tmp_path, length):
    """A folder under tmp_path whose real path is exactly `length` bytes, built from components of at most 200."""
    path = os.path.realpath(tmp_path)
    while len(path) < length:
        part = min(200, length - len(path) - 1)
        if 0 < length - len(path) - 1 - part < 2:           # leave room for one more "/x"
            part -= 2
        path += "/" + "d" * part
    os.makedirs(path)
    assert len(path) == length
    return path


@macos
@pytest.mark.parametrize("length, trusted", [(200, True), (257, True), (258, False), (700, False)])
def test_a_working_directory_is_trusted_below_258_bytes(tmp_path, spawn, length, trusted):
    exe = compile_c(tmp_path, "sleeper")
    folder = _dir_of_length(tmp_path, length)
    child = spawn([exe, "cwd-marker"], cwd=folder)
    _running(child, exe)
    assert kernel.args_cwd(child.pid) == ((str(exe), "cwd-marker"), folder if trusted else None)


@macos
def test_a_cut_working_directory_under_a_long_name_is_none(tmp_path, spawn):
    # One folder name may be 765 bytes on APFS (255 three-byte characters). Behind it, the kernel's cut report of a
    # directory over 1023 bytes is only the two short names: about 302 bytes, under 768, another absolute path.
    exe = compile_c(tmp_path, "sleeper")
    long_name, short = "\u20ac" * 255, "s" * 150
    assert len(long_name.encode()) == 765
    assert len(os.path.realpath(tmp_path)) + 1 + 765 + 2 * 151 > 1023
    script = 'for d in "$1" "$2" "$3"; do mkdir "$d" && cd "$d" || exit 9; done; exec "$4" deep-marker'
    child = spawn(["/bin/sh", "-c", script, "sh", long_name, short, short, str(exe)], cwd=tmp_path)
    _running(child, exe)
    assert kernel.args_cwd(child.pid) == ((str(exe), "deep-marker"), None)


@macos
def test_a_working_directory_the_kernel_cuts_is_none_and_the_arguments_stay(tmp_path, spawn):
    # A folder longer than 1023 bytes: the kernel reports only its tail, behind a slash, with success.
    exe = compile_c(tmp_path, "sleeper")
    relative = "/".join(["c" * 200] * 5)
    assert len(os.path.realpath(tmp_path)) + 1 + len(relative) > 1023
    child = spawn(["/bin/sh", "-c", 'mkdir -p "$1" && cd "$1" && exec "$2" deep-marker', "sh", relative, str(exe)],
                  cwd=tmp_path)
    _running(child, exe)
    assert kernel.args_cwd(child.pid) == ((str(exe), "deep-marker"), None)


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
def test_path_and_working_directory_text_that_is_not_utf8_comes_back_storable(monkeypatch):
    class Libs:
        @staticmethod
        def proc_pidpath(pid, buf, size):
            data = b"/tmp/\xff\xfe-tool"
            ctypes.memmove(buf, data, len(data))
            return len(data)

    monkeypatch.setattr(kernel, "_libs", lambda: Libs)
    assert kernel.path(os.getpid()) == "/tmp/\\xff\\xfe-tool"
    raw = bytearray(2352)
    raw[152:152 + 12] = b"/tmp/\xff\xfe-dir"
    monkeypatch.setattr(kernel, "_pidinfo", lambda pid, flavor, size: bytes(raw))
    assert kernel._cwd(os.getpid()) == "/tmp/\\xff\\xfe-dir"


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


# --- a process that has gone --------------------------------------------------------------------------------------

def _all_calls(pid):
    return (kernel.proc(pid), kernel.exec_gen(pid), kernel.key(pid), kernel.path(pid), kernel.args_cwd(pid),
            kernel.responsible(pid), kernel.identity(pid))


@macos
def test_a_process_that_has_gone_gives_nothing(tmp_path):
    exe = compile_c(tmp_path, "sleeper")
    child = subprocess.Popen([exe, "gone-marker"], cwd=tmp_path, stdout=subprocess.DEVNULL)
    try:
        _running(child, exe)
        child.terminate()
        wait_for(lambda: kernel.exec_gen(child.pid) is None)                # a zombie: exited, not yet waited for
        assert child.pid in kernel.list_pids() and kernel.proc(child.pid) is not None
        assert _all_calls(child.pid)[1:] == (None,) * 5 + (Identity.unknown(),)
    finally:
        child.kill()
        child.wait(timeout=5)                                               # reaped, also when the test fails
    assert _all_calls(child.pid) == (None,) * 6 + (Identity.unknown(),)
    for op, size in ((0, 4), (5, 20), (11, 1024), (14, 1024), (17, 4)):
        assert kernel._csops(child.pid, op, size) is None


# --- never raises --------------------------------------------------------------------------------------------------

@macos
@settings(deadline=None)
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
    calls = []                                   # recorded, not raised: every call swallows its own exceptions
    monkeypatch.setattr(kernel, "_libs", lambda: calls.append("_libs"))
    for platform in ("linux", "win32"):
        monkeypatch.setattr(sys, "platform", platform)
        assert kernel.list_pids() == []
        pid = os.getpid()
        assert (kernel.proc(pid), kernel.exec_gen(pid), kernel.key(pid), kernel.path(pid), kernel.args_cwd(pid),
                kernel.responsible(pid)) == (None,) * 6
        assert kernel.identity(pid) == Identity.unknown()
    assert calls == []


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
