"""The kernel organ: the process list, each process's parent, owner, start, path and code identity, through ctypes.

Every answer is the kernel's, for the running process: no file is hashed and no tool is run. Every public call
returns `None`, `[]` or `Identity.unknown()` on any failure and off macOS, and never raises. Nothing here writes:
`csops` is offered only its five read operations, and `sysctl` is never given a new value.

Arguments are read only to be returned: only the `argc` arguments, never the environment the kernel keeps after
them, and no argument text goes into an exception or a log line.
"""

from __future__ import annotations

import ctypes
import struct
import sys
from dataclasses import dataclass

from tesseract_gate.sense.model import ExecKey, Identity

_LIBSYSTEM = "/usr/lib/libSystem.B.dylib"
_PID_MAX = 2**31 - 1

# libproc
_PROC_PIDTBSDINFO, _TBSDINFO_SIZE = 3, 136
_PROC_PIDVNODEPATHINFO, _VNODEPATHINFO_SIZE, _CDIR_PATH_AT, _MAXPATHLEN = 9, 2352, 152, 1024
_PROC_PIDUNIQIDENTIFIERINFO, _UNIQIDENTIFIERINFO_SIZE, _IDVERSION_AT = 17, 56, 32
_PROC_PIDPATHINFO_MAXSIZE = 4096

# sysctl: KERN_PROC_PID answers for every process; struct kinfo_proc is 648 bytes on 64-bit macOS
_CTL_KERN, _KERN_PROC, _KERN_PROC_PID, _KERN_PROCARGS2 = 1, 14, 1, 49
_KINFO_SIZE, _KINFO_START_AT, _KINFO_PID_AT, _KINFO_UID_AT, _KINFO_PPID_AT = 648, 0, 40, 420, 560
_ARGS_SLACK = 4096

# csops: only these read operations are ever passed to the kernel
_CS_OPS_STATUS, _CS_OPS_CDHASH, _CS_OPS_IDENTITY, _CS_OPS_TEAMID, _CS_OPS_VALIDATION_CATEGORY = 0, 5, 11, 14, 17
_CSOPS_READS = frozenset({_CS_OPS_STATUS, _CS_OPS_CDHASH, _CS_OPS_IDENTITY, _CS_OPS_TEAMID,
                          _CS_OPS_VALIDATION_CATEGORY})
_CS_VALID, _CS_PLATFORM_BINARY = 0x1, 0x4000000
_CS_CATEGORY_PLATFORM = 1
_CDHASH_SIZE, _BLOB_SIZE = 20, 1024


@dataclass(frozen=True)
class ProcRow:
    """One process as the kernel lists it: its pid, its parent, its effective owner, its start in microseconds."""
    pid: int
    ppid: int
    uid: int
    start_us: int


_loaded = None


def _libs():
    """libSystem with every foreign function typed; loaded on first use, never at import."""
    global _loaded
    if _loaded is None:
        lib = ctypes.CDLL(_LIBSYSTEM, use_errno=True)
        c_int, c_void_p, size_p = ctypes.c_int, ctypes.c_void_p, ctypes.POINTER(ctypes.c_size_t)
        lib.proc_listallpids.argtypes = [c_void_p, c_int]
        lib.proc_listallpids.restype = c_int
        lib.proc_pidinfo.argtypes = [c_int, c_int, ctypes.c_uint64, c_void_p, c_int]
        lib.proc_pidinfo.restype = c_int
        lib.proc_pidpath.argtypes = [c_int, c_void_p, ctypes.c_uint32]
        lib.proc_pidpath.restype = c_int
        lib.csops.argtypes = [c_int, ctypes.c_uint32, c_void_p, ctypes.c_size_t]
        lib.csops.restype = c_int
        lib.sysctl.argtypes = [ctypes.POINTER(c_int), ctypes.c_uint, c_void_p, size_p, c_void_p, ctypes.c_size_t]
        lib.sysctl.restype = c_int
        lib.responsibility_get_pid_responsible_for_pid.argtypes = [c_int]
        lib.responsibility_get_pid_responsible_for_pid.restype = c_int
        _loaded = lib
    return _loaded


def _on_macos() -> bool:
    return sys.platform == "darwin"


def _askable(pid: object, lowest: int = 0) -> bool:
    """On macOS, and a pid the kernel's int can hold. pid 0 is the kernel itself, askable only where it means that."""
    return _on_macos() and type(pid) is int and lowest <= pid <= _PID_MAX


def _text(raw: bytes) -> str:
    """Kernel bytes as text that can always be stored: what is not UTF-8 comes back as backslash escapes."""
    return raw.decode("utf-8", "backslashreplace")


def _cstring(raw: bytes) -> bytes:
    return raw.split(b"\0", 1)[0]


def _pidinfo(pid: int, flavor: int, size: int) -> bytes | None:
    buf = ctypes.create_string_buffer(size)
    if _libs().proc_pidinfo(pid, flavor, 0, buf, ctypes.sizeof(buf)) != size:
        return None
    return ctypes.string_at(buf, size)


def _sysctl(mib: tuple[int, ...], size: int) -> bytes | None:
    """Read at most `size` bytes; never a new value. Returns what the kernel wrote."""
    name = (ctypes.c_int * len(mib))(*mib)
    buf = ctypes.create_string_buffer(size)
    length = ctypes.c_size_t(ctypes.sizeof(buf))
    if _libs().sysctl(name, len(mib), buf, ctypes.byref(length), None, 0) != 0:
        return None
    return ctypes.string_at(buf, min(length.value, size))


def _sysctl_size(mib: tuple[int, ...]) -> int | None:
    name = (ctypes.c_int * len(mib))(*mib)
    length = ctypes.c_size_t(0)
    if _libs().sysctl(name, len(mib), None, ctypes.byref(length), None, 0) != 0:
        return None
    return length.value


def _csops(pid: int, op: int, size: int) -> bytes | None:
    """One read operation of csops into a fresh buffer of `size` bytes. Any other operation is refused unasked."""
    if op not in _CSOPS_READS:
        return None
    buf = ctypes.create_string_buffer(size)
    if _libs().csops(pid, op, buf, ctypes.sizeof(buf)) != 0:
        return None
    return ctypes.string_at(buf, size)


# --- the process list and each process ----------------------------------------------------------------------------

def list_pids() -> list[int]:
    """Every pid the kernel lists, the kernel's own pid 0 included."""
    if not _on_macos():
        return []
    try:
        lib = _libs()
        count = lib.proc_listallpids(None, 0)
        if count <= 0:
            return []
        pids = (ctypes.c_int * (count + count // 4 + 64))()
        written = lib.proc_listallpids(pids, ctypes.sizeof(pids))     # the size in bytes; the answer is a count
        if written <= 0:
            return []
        return [pids[i] for i in range(min(written, len(pids)))]
    except Exception:
        return []


def _proc_bsdinfo(pid: int) -> ProcRow | None:
    """PROC_PIDTBSDINFO. On this Mac the kernel refuses it (EPERM) for other users' processes."""
    raw = _pidinfo(pid, _PROC_PIDTBSDINFO, _TBSDINFO_SIZE)
    if raw is None:
        return None
    got, ppid, uid = struct.unpack_from("<III", raw, 12)
    seconds, micros = struct.unpack_from("<QQ", raw, 120)
    if got != pid:
        return None
    return ProcRow(pid, ppid, uid, seconds * 1_000_000 + micros)


def _proc_kinfo(pid: int) -> ProcRow | None:
    """sysctl KERN_PROC_PID (struct kinfo_proc), which answers for every process."""
    raw = _sysctl((_CTL_KERN, _KERN_PROC, _KERN_PROC_PID, pid), _KINFO_SIZE)
    if raw is None or len(raw) != _KINFO_SIZE:          # a pid that does not exist gives no bytes
        return None
    seconds, micros = struct.unpack_from("<qi", raw, _KINFO_START_AT)
    (got,) = struct.unpack_from("<i", raw, _KINFO_PID_AT)
    (uid,) = struct.unpack_from("<I", raw, _KINFO_UID_AT)
    (ppid,) = struct.unpack_from("<i", raw, _KINFO_PPID_AT)
    if got != pid or seconds < 0 or not 0 <= micros < 1_000_000:
        return None
    return ProcRow(pid, ppid, uid, seconds * 1_000_000 + micros)


def proc(pid: int) -> ProcRow | None:
    if not _askable(pid):
        return None
    try:
        return _proc_bsdinfo(pid) or _proc_kinfo(pid)
    except Exception:
        return None


def exec_gen(pid: int) -> int | None:
    """The kernel's exec generation: it changes when the process execs, while the pid and start time stay."""
    if not _askable(pid):
        return None
    try:
        raw = _pidinfo(pid, _PROC_PIDUNIQIDENTIFIERINFO, _UNIQIDENTIFIERINFO_SIZE)
        return None if raw is None else struct.unpack_from("<i", raw, _IDVERSION_AT)[0]
    except Exception:
        return None


def key(pid: int) -> ExecKey | None:
    """The execution running as `pid`. The generation is read on both sides of the row, so an exec or a reused pid
    in between gives `None` rather than a key that mixes two executions."""
    gen = exec_gen(pid)
    row = proc(pid)
    if gen is None or row is None or exec_gen(pid) != gen:
        return None
    return ExecKey(pid, row.start_us, gen)


def path(pid: int) -> str | None:
    if not _askable(pid):
        return None
    try:
        buf = ctypes.create_string_buffer(_PROC_PIDPATHINFO_MAXSIZE)
        length = _libs().proc_pidpath(pid, buf, ctypes.sizeof(buf))
        if not 0 < length <= ctypes.sizeof(buf):
            return None
        return _text(_cstring(ctypes.string_at(buf, length)))
    except Exception:
        return None


# --- code identity -------------------------------------------------------------------------------------------------

def _uint32(pid: int, op: int) -> int | None:
    raw = _csops(pid, op, 4)
    return None if raw is None else struct.unpack("<I", raw)[0]


def _blob_text(pid: int, op: int) -> str | None:
    """A csops blob: 8 bytes of big-endian header (type, total length), then a NUL-terminated string."""
    raw = _csops(pid, op, _BLOB_SIZE)
    if raw is None:
        return None
    _, total = struct.unpack_from(">II", raw, 0)
    if not 8 < total <= len(raw):
        return None
    value = _cstring(raw[8:total])
    return _text(value) if value else None


def identity(pid: int) -> Identity:
    """Decision 2: status fails -> unknown; category 1 or the platform flag -> platform; a team -> team;
    the valid flag -> local; otherwise unsigned. For local and unsigned code the code hash is the identity."""
    if not _askable(pid, lowest=1):                     # csops with pid 0 answers for the caller itself
        return Identity.unknown()
    try:
        status = _uint32(pid, _CS_OPS_STATUS)
        if status is None:
            return Identity.unknown()
        category = _uint32(pid, _CS_OPS_VALIDATION_CATEGORY)
        raw_hash = _csops(pid, _CS_OPS_CDHASH, _CDHASH_SIZE)
        cdhash = raw_hash.hex() if raw_hash is not None else None
        identifier = _blob_text(pid, _CS_OPS_IDENTITY)
        if category == _CS_CATEGORY_PLATFORM or status & _CS_PLATFORM_BINARY:
            return Identity("platform", "platform", identifier, cdhash)
        team = _blob_text(pid, _CS_OPS_TEAMID)
        if team:
            return Identity("team", team, identifier, cdhash)
        if status & _CS_VALID:
            return Identity("local", None, identifier, cdhash)
        return Identity("unsigned", None, None, cdhash)
    except Exception:
        return Identity.unknown()


# --- the owner's processes only ------------------------------------------------------------------------------------

def _arguments(raw: bytes) -> tuple[str, ...] | None:
    """KERN_PROCARGS2: int32 argc, the executable path, NUL padding, then argc NUL-terminated arguments. Exactly argc
    arguments or nothing: the bytes after them are the environment and are never looked at. The kernel cuts a buffer
    that is too small without saying so; a cut buffer lacks an argument's end, and gives nothing."""
    if len(raw) < 4:
        return None
    (argc,) = struct.unpack_from("<i", raw, 0)
    if argc < 0:
        return None
    at = raw.find(b"\0", 4)                             # the end of the executable path
    if at < 0:
        return None
    while at < len(raw) and raw[at] == 0:
        at += 1
    args = []
    for _ in range(argc):
        end = raw.find(b"\0", at)
        if end < 0:
            return None
        args.append(_text(raw[at:end]))
        at = end + 1
    return tuple(args)


def _cwd(pid: int) -> str | None:
    raw = _pidinfo(pid, _PROC_PIDVNODEPATHINFO, _VNODEPATHINFO_SIZE)
    if raw is None:
        return None
    value = _cstring(raw[_CDIR_PATH_AT:_CDIR_PATH_AT + _MAXPATHLEN])
    return _text(value) if value else None


def args_cwd(pid: int) -> tuple[tuple[str, ...], str] | None:
    """The arguments and the working directory, the process's own word; the kernel gives them only for the owner's
    processes. `None` when either cannot be read."""
    if not _askable(pid, lowest=1):
        return None
    try:
        mib = (_CTL_KERN, _KERN_PROCARGS2, pid)
        size = _sysctl_size(mib)
        if not size:
            return None
        raw = _sysctl(mib, size + _ARGS_SLACK)
        argv = None if raw is None else _arguments(raw)
        cwd = _cwd(pid)
        if argv is None or cwd is None:
            return None
        return argv, cwd
    except Exception:
        return None


def responsible(pid: int) -> int | None:
    """The process macOS holds responsible for `pid`; `None` when the kernel answers −1 (another user's process)."""
    if not _askable(pid, lowest=1):
        return None
    try:
        answer = _libs().responsibility_get_pid_responsible_for_pid(pid)
        return answer if answer > 0 else None
    except Exception:
        return None
