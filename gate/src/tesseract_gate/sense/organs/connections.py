"""The connections organ: which program talks to which remote address, and in which direction (Decision 5).

It reads `lsof -nP -i -F pcnPTt` through `safety.run_tool`. It opens no socket and keeps nothing across restarts.
"""

from __future__ import annotations

import ipaddress
import re
from collections.abc import Callable
from dataclasses import dataclass

from tesseract_gate.sense import safety
from tesseract_gate.sense.model import Event

LSOF_ARGS = ("-nP", "-i", "-F", "pcnPTt")
ORGAN = "organ:connections"

_HOST = r"\[[^\[\]]*\]|[^\[\]:\s]+"
_NAME = re.compile(rf"(?P<lh>{_HOST}):(?P<lp>[0-9]+|\*)(?:->(?P<rh>{_HOST}):(?P<rp>[0-9]+))?", re.ASCII)
_PID = re.compile(r"[0-9]+", re.ASCII)


@dataclass(frozen=True)
class Socket:
    """One socket of one process. `remote` is (address without brackets, port), or None for a listener."""
    pid: int
    proto: str
    local_port: int | None
    remote: tuple[str, int] | None
    listening: bool


def _port(text: str) -> int | None:
    port = int(text)
    return port if port <= 65535 else None


def _address(text: str) -> str | None:
    host = text[1:-1] if text.startswith("[") and text.endswith("]") else text
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return None
    return host


def _socket(pid: int | None, proto: str | None, name: str | None, state: str | None) -> Socket | None:
    if pid is None or name is None or proto not in ("TCP", "UDP"):
        return None
    found = _NAME.fullmatch(name)
    if found is None:
        return None
    local_port = None if found["lp"] == "*" else _port(found["lp"])
    if found["lp"] != "*" and local_port is None:
        return None
    if found["rh"] is None:
        if proto == "TCP" and state == "LISTEN" and local_port is not None:
            return Socket(pid, proto, local_port, None, True)
        return None
    if proto == "TCP" and state != "ESTABLISHED":
        return None
    host, port = _address(found["rh"]), _port(found["rp"])
    if host is None or port is None:
        return None
    return Socket(pid, proto, local_port, (host, port), False)


def parse_lsof(text: str) -> list[Socket]:
    """One socket per `n` line that is an established TCP connection, a TCP listener or a UDP socket with a remote end.

    A file's `T` lines follow its `n` line, so a socket is complete at the next `p`, `f` or `n` line or at the end.
    Lines that fit no shape are passed over; this never raises.
    """
    sockets: list[Socket] = []
    pid: int | None = None
    proto: str | None = None
    name: str | None = None
    state: str | None = None

    def flush() -> None:
        sock = _socket(pid, proto, name, state)
        if sock is not None:
            sockets.append(sock)

    for line in text.splitlines():
        tag, value = line[:1], line[1:]
        if tag == "p":
            flush()
            pid = int(value) if _PID.fullmatch(value) else None
            proto = name = state = None
        elif tag == "f":
            flush()
            proto = name = state = None
        elif tag == "n":
            flush()
            name, state = value, None
        elif tag == "P":
            proto = value
        elif tag == "T" and value.startswith("ST="):
            state = value[3:]
    flush()
    return sockets


def _is_loopback(host: str) -> bool:
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    if address.version == 4:
        return address in ipaddress.ip_network("127.0.0.0/8")
    return address == ipaddress.IPv6Address("::1")


def direction(sock: Socket, listening_ports: frozenset[int]) -> str:
    """`loopback` for 127.0.0.0/8 and ::1, else `in` when the local port is one the process listens on, else `out`."""
    if sock.remote is not None and _is_loopback(sock.remote[0]):
        return "loopback"
    if sock.local_port is not None and sock.local_port in listening_ports:
        return "in"
    return "out"


def _remote_text(remote: tuple[str, int]) -> str:
    host, port = remote
    return f"[{host}]:{port}" if ":" in host else f"{host}:{port}"


class ConnectionOrgan:
    """Reports each (pid, subject, remote, direction) once while the pid keeps a socket in the listing."""

    def __init__(self, subject_of: Callable[[int], str | None]) -> None:
        self._subject_of = subject_of
        self._seen: dict[int, set[tuple[str, str, str]]] = {}

    def poll(self, now: int) -> list[Event]:
        code, out = safety.run_tool("lsof", list(LSOF_ARGS))
        if code != 0:
            why = "lsof did not run" if code < 0 else f"lsof exited with status {code}"
            return [Event(now, "organ_failure", ORGAN, {"why": why})]
        sockets = parse_lsof(out.decode("utf-8", "backslashreplace"))
        listening: dict[int, set[int]] = {}
        for sock in sockets:
            if sock.listening and sock.local_port is not None:
                listening.setdefault(sock.pid, set()).add(sock.local_port)
        present = {sock.pid for sock in sockets}
        for pid in list(self._seen):
            if pid not in present:
                del self._seen[pid]
        events = []
        for sock in sockets:
            if sock.remote is None:
                continue
            subject = self._subject_of(sock.pid)
            if subject is None:
                continue
            way = direction(sock, frozenset(listening.get(sock.pid, ())))
            remote = _remote_text(sock.remote)
            key = (subject, remote, way)
            seen = self._seen.setdefault(sock.pid, set())
            if key in seen:
                continue
            seen.add(key)
            events.append(Event(now, "connection", subject, {"remote": remote, "proto": sock.proto, "direction": way}))
        return events

    def snapshot(self) -> dict[str, str]:
        return {}
