"""The connections organ: which program talks to which remote address, and in which direction (Decision 5).

It reads `lsof -nP -i -F pcnPTt` through `safety.run_tool`, in the C locale. It opens no network endpoint of its own
and keeps nothing across restarts.

Direction can only be judged from the listing, so it is a claim, not a proof: a connection is inbound when the same
process listens with the same protocol on its local port, on the wildcard address or on the connection's own local
address. A program can still arrange its sockets to look inbound; the evidence step must treat `in` as its own word.
"""

from __future__ import annotations

import ipaddress
import re
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass

from tesseract_gate.sense import safety
from tesseract_gate.sense.model import Event

LSOF_ARGS = ("-nP", "-i", "-F", "pcnPTt")
LSOF_ENV = {"LC_ALL": "C"}
LSOF_TIMEOUT = 5
ORGAN = "organ:connections"
MAX_NEW = 50                # new connection events for one pid in one poll
MAX_MEMORY = 20_000         # remembered connections; the oldest are dropped first

_KNOWN_TAGS = frozenset("pcftPnT")
_NOT_CONNECTED = ("LISTEN", "CLOSED")
_HOST = r"\[[^\[\]]*\]|[^\[\]:\s]+"
_NAME = re.compile(rf"(?P<lh>{_HOST}):(?P<lp>[0-9]{{1,5}}|\*)(?:->(?P<rh>{_HOST}):(?P<rp>[0-9]{{1,5}}|\*))?", re.ASCII)
_PID = re.compile(r"[0-9]{1,7}", re.ASCII)
_PROTO = re.compile(r"[A-Za-z0-9]{1,16}", re.ASCII)
_LOOPBACK_V4 = ipaddress.ip_network("127.0.0.0/8")
_LOOPBACK_V6 = ipaddress.IPv6Address("::1")


@dataclass(frozen=True)
class Socket:
    """One socket of one process. `remote` is (address without brackets, port), with no port for a protocol that has
    none; None for a listener. `local_addr` is the local address without brackets, None for the wildcard."""
    pid: int
    proto: str
    local_port: int | None
    remote: tuple[str, int | None] | None
    listening: bool
    local_addr: str | None = None


@dataclass(frozen=True)
class Listing:
    """What one listing holds: the sockets, the pids that had any file set, and how many lines could not be read."""
    sockets: list[Socket]
    pids: frozenset[int]
    unreadable: int


def _port(text: str) -> int | None:
    port = int(text)                    # at most five digits by the pattern
    return port if port <= 65535 else None


def _address(text: str) -> str | None:
    host = text[1:-1] if text.startswith("[") and text.endswith("]") else text
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return None
    return host


def _socket(pid: int, proto: str, name: str, state: str | None) -> Socket | None | bool:
    """The socket a file set describes; None when it is readable but no connection or listener; False when unreadable."""
    found = _NAME.fullmatch(name)
    if found is None or not _PROTO.fullmatch(proto):
        return False
    local_addr = None
    if found["lh"] != "*":
        local_addr = _address(found["lh"])
        if local_addr is None:
            return False
    local_port = None if found["lp"] == "*" else _port(found["lp"])
    if found["lp"] != "*" and local_port is None:
        return False
    if found["rh"] is None:
        if proto == "TCP" and state == "LISTEN" and local_port is not None:
            return Socket(pid, proto, local_port, None, True, local_addr)
        return None
    host = _address(found["rh"])
    if host is None:
        return False
    if proto not in ("TCP", "UDP"):
        return Socket(pid, proto, local_port, (host, None), False, local_addr)
    port = None if found["rp"] == "*" else _port(found["rp"])
    if port is None:
        return False
    if proto == "TCP" and state in _NOT_CONNECTED:
        return None
    return Socket(pid, proto, local_port, (host, port), False, local_addr)


def read_lsof(text: str) -> Listing:
    """Read lsof's field output. The text is split at LF only: no name can add a line. Never raises.

    A socket is one file set (from an `f` line); its `T` lines follow its `n` line, so it is complete at the next
    `p`, `f` or `n` line or at the end. A TCP socket with a remote end is a connection in every state but `LISTEN`
    and `CLOSED`, also with no state line; `TST=LISTEN` without a remote end is a listener; UDP and other protocols
    count only with a remote end. A line of unknown kind, a `p` line that is no pid, a socket outside a valid
    process and a name, address or port that does not parse are counted as unreadable.
    """
    sockets: list[Socket] = []
    pids: set[int] = set()
    unreadable = 0
    pid: int | None = None
    proto: str | None = None
    name: str | None = None
    state: str | None = None

    def flush() -> None:
        nonlocal unreadable
        if name is None:
            return
        if pid is None or proto is None:
            unreadable += 1
            return
        sock = _socket(pid, proto, name, state)
        if sock is False:
            unreadable += 1
        elif sock is not None:
            sockets.append(sock)

    for line in text.split("\n"):
        tag, value = line[:1], line[1:]
        if tag == "p":
            flush()
            pid = int(value) if _PID.fullmatch(value) else None
            if pid is None:
                unreadable += 1
            proto = name = state = None
        elif tag == "f":
            flush()
            proto = name = state = None
            if pid is not None:
                pids.add(pid)
        elif tag == "n":
            flush()
            name, state = value, None
        elif tag == "P":
            proto = value
        elif tag == "T":
            if value.startswith("ST="):
                state = value[3:]
        elif line and tag not in _KNOWN_TAGS:
            unreadable += 1
    flush()
    return Listing(sockets, frozenset(pids), unreadable)


def parse_lsof(text: str) -> list[Socket]:
    """The sockets of `read_lsof`. Never raises."""
    return read_lsof(text).sockets


def _is_loopback(host: str) -> bool:
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    if address.version == 4:
        return address in _LOOPBACK_V4
    return address == _LOOPBACK_V6


def direction(sock: Socket, listeners: frozenset[tuple[str, str | None, int]]) -> str:
    """`loopback` for a remote in 127.0.0.0/8 or ::1. Else `in` when `listeners` (protocol, local address or None for
    the wildcard, port) of the same process hold one of the socket's protocol on its local port, on the wildcard or
    on its own local address. Else `out`."""
    if sock.remote is not None and _is_loopback(sock.remote[0]):
        return "loopback"
    if sock.local_port is not None and ((sock.proto, None, sock.local_port) in listeners or (
            sock.local_addr is not None and (sock.proto, sock.local_addr, sock.local_port) in listeners)):
        return "in"
    return "out"


def _remote_text(remote: tuple[str, int | None]) -> str:
    host, port = remote
    if port is None:
        return host
    return f"[{host}]:{port}" if ":" in host else f"{host}:{port}"


def _identity(sock: Socket) -> tuple:
    return (sock.pid, sock.proto, sock.local_addr, sock.local_port, sock.remote)


class ConnectionOrgan:
    """Reports each connection of a program once while its pid stays in the listing.

    Outbound connections are remembered by remote address and port; inbound ones by the peer's address alone, so a
    peer's changing ports give one event. Loopback is neither reported nor remembered. A connection once seen inbound
    stays inbound while it lasts. At most `MAX_NEW` events per pid and poll, then one `more` event; the rest come at
    later polls. The memory holds at most `MAX_MEMORY` entries; a dropped one may be reported again, never hidden.
    """

    def __init__(self, subject_of: Callable[[int], str | None]) -> None:
        self._subject_of = subject_of
        self._memory: OrderedDict[tuple[int, str, str, str], None] = OrderedDict()
        self._inbound: set[tuple] = set()

    def _subject(self, pid: int) -> str | None:
        try:
            return self._subject_of(pid)
        except Exception:               # a fault elsewhere: this pid is unknown at this poll
            return None

    def poll(self, now: int) -> list[Event]:
        code, out = safety.run_tool("lsof", list(LSOF_ARGS), env=LSOF_ENV, timeout=LSOF_TIMEOUT)
        if code != 0:
            why = "lsof gave no answer" if code < 0 else f"lsof exited with status {code}"
            return [Event(now, "organ_failure", ORGAN, {"why": why})]
        listing = read_lsof(out.decode("utf-8", "backslashreplace"))
        listeners: dict[int, set[tuple[str, str | None, int]]] = {}
        for sock in listing.sockets:
            if sock.listening and sock.local_port is not None:
                listeners.setdefault(sock.pid, set()).add((sock.proto, sock.local_addr, sock.local_port))

        events: list[Event] = []
        new_keys: list[tuple[int, str, str, str]] = []
        pending: set[tuple[int, str, str, str]] = set()
        inbound: set[tuple] = set()
        left_out: dict[tuple[int, str], set[tuple[int, str, str, str]]] = {}
        new_count: dict[int, int] = {}
        subjects: dict[int, str | None] = {}
        for sock in listing.sockets:
            if sock.remote is None:
                continue
            way = direction(sock, frozenset(listeners.get(sock.pid, ())))
            if way == "loopback":
                continue
            if way == "out" and _identity(sock) in self._inbound:
                way = "in"
            if way == "in":
                inbound.add(_identity(sock))
            if sock.pid not in subjects:
                subjects[sock.pid] = self._subject(sock.pid)
            subject = subjects[sock.pid]
            if subject is None:
                continue
            remote = _remote_text(sock.remote)
            key = (sock.pid, subject, way, sock.remote[0] if way == "in" else remote)
            if key in self._memory or key in pending:
                continue
            if new_count.get(sock.pid, 0) >= MAX_NEW:
                left_out.setdefault((sock.pid, subject), set()).add(key)
                continue
            events.append(Event(now, "connection", subject, {"remote": remote, "proto": sock.proto,
                                                             "direction": way}))
            new_count[sock.pid] = new_count.get(sock.pid, 0) + 1
            pending.add(key)
            new_keys.append(key)
        for (_pid, subject), keys in left_out.items():
            events.append(Event(now, "connection", subject, {"remote": None, "proto": None, "direction": "out",
                                                             "more": len(keys)}))
        if listing.unreadable:
            events.append(Event(now, "organ_failure", ORGAN, {"why": "lsof output not understood"}))

        # Every event exists: only now is the memory changed.
        for key in [k for k in self._memory if k[0] not in listing.pids]:
            del self._memory[key]
        for key in new_keys:
            self._memory[key] = None
        while len(self._memory) > MAX_MEMORY:
            self._memory.popitem(last=False)
        self._inbound = inbound
        return events

    def snapshot(self) -> dict[str, str]:
        return {}
