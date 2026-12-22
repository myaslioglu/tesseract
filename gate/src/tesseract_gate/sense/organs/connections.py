"""The connections organ: which program talks to which remote address, and in which direction (Decision 5).

It reads `lsof -nP -i -F pcnPTt` through `safety.run_tool`, in the C locale. It opens no network endpoint of its own
and keeps nothing across restarts.

Direction can only be judged from the listing, so it is a claim, not a proof: a connection is inbound when the same
process listens with the same protocol on its local port, on the wildcard address or on the connection's own local
address. A program can still arrange its sockets to look inbound; the evidence step must treat `in` as its own word.
"""

from __future__ import annotations

import ipaddress
import random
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
MAX_NEW = 50                # new connection events for one pid in one poll; half of the places are for new keys
MAX_MEMORY = 20_000         # remembered connections; the oldest are dropped first
MAX_WAITING = 20_000        # connections left out by the cap, waiting for their turn; beyond this only counted
MAX_INBOUND = 20_000        # connections remembered as inbound; beyond this only counted

_KNOWN_TAGS = frozenset("pcftPnT")
_NOT_CONNECTED = ("LISTEN", "CLOSED")
_HOST = r"\[[^\[\]]*\]|[^\[\]:\s]+"
_NAME = re.compile(rf"(?P<lh>{_HOST}):(?P<lp>[0-9]{{1,5}}|\*)(?:->(?P<rh>{_HOST}):(?P<rp>[0-9]{{1,5}}|\*))?", re.ASCII)
_PID = re.compile(r"[0-9]{1,7}", re.ASCII)
_PROTO = re.compile(r"[A-Za-z0-9]{1,16}", re.ASCII)
_LOOPBACK_V4 = ipaddress.ip_network("127.0.0.0/8")
_LOOPBACK_V6 = ipaddress.IPv6Address("::1")
_Owner = tuple[str, str | None]             # whose a connection is: the subject, and the execution's key
_Key = tuple[int, _Owner, str, str]         # what is told once: pid, owner, direction, address (with the port when out)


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
        if proto == "TCP" and state is None:
            return False                # no state: neither a listener nor a connection can be told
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


def _storable(subject: object) -> str | None:
    """The subject when an event can carry it, else None."""
    if not isinstance(subject, str):
        return None
    try:
        subject.encode("utf-8")
    except UnicodeEncodeError:
        return None
    return subject


class ConnectionOrgan:
    """Reports each connection of an execution once while its pid stays in the listing, with that execution's key: many of
    one program can run at a time. `subject_of` and `exec_of` tell whose the connections of a pid are.

    Outbound connections are remembered by remote address and port; inbound ones by the peer's address alone, so a
    peer's changing ports give one event. Loopback is neither reported nor remembered. A connection once seen inbound
    stays inbound while it lasts. At most `MAX_INBOUND` are remembered as that, for all processes together; a full set
    drops nothing it knows, adds nothing, and an `organ_failure` counts what it left out (such a connection turns
    `out` when its listener goes).

    At most `MAX_NEW` (50) connection events per process and poll, then one `more` event that counts the rest and
    says whether an outbound one was among them. Which ones are reported is not the program's to choose:
    - Half of the places, 25, are for new connections whenever there are that many. Connections left out earlier take
      the rest, in the order they were left out. Places one side does not need go to the other.
    - Of the new ones, outbound go before inbound, and inside each of these two groups the organ's own random
      generator picks.

    So a flood of new connections delays the naming of one, and never stops it. An outbound connection that is new at
    a poll, beside N other new outbound ones of its process, is named at that poll with a probability of at least
    25/(N+1) (and surely when N is below 25), whatever key it shows and whatever waits. If it is left out, it waits
    for as long as the same key is in every good listing (a poll at which its process has no subject does not cost it
    its place) and moves up by at least 25 places per poll: the last of D that wait is named after D/25 polls at
    most, and after D/50 when nothing new comes. If it goes and comes back, it is new again.
    What this does not cover:
    - A new inbound connection gets only the places the new outbound ones leave. A program that listens on the local
      port of its connection makes it look inbound; if it also renews it before every poll, behind 50 new outbound
      ones, or 25 while 25 others wait, its address is never named and only the `more` event counts it.
    - A flood that keeps the tool from answering within `LSOF_TIMEOUT` seconds: every poll is an `organ_failure`.

    The waiting memory is one for all processes and holds at most `MAX_WAITING` keys; beyond that, a connection that
    is left out is only counted, and is new again at the next poll. The memory holds at most `MAX_MEMORY` entries,
    oldest dropped first, so a long-lived connection may be reported again.
    A listing that failed, or that held a line that could not be read, forgets nothing.
    """

    def __init__(self, subject_of: Callable[[int], str | None], exec_of: Callable[[int], str | None] = lambda pid: None,
                 *, rng: random.Random | None = None) -> None:
        self._subject_of, self._exec_of = subject_of, exec_of
        # The stored events show what was drawn, and the next draws of `random.Random` could be worked out from that;
        # the system's cannot. Tests pass a seeded generator.
        self._rng = rng if rng is not None else random.SystemRandom()
        self._memory: OrderedDict[_Key, None] = OrderedDict()
        self._waiting: OrderedDict[_Key, None] = OrderedDict()
        self._inbound: set[tuple] = set()

    def _owner(self, pid: int) -> tuple[_Owner | None, bool]:
        """(whose its connections are, None when that is not known; whether the lookup raised)."""
        try:
            subject = _storable(self._subject_of(pid))
            return None if subject is None else (subject, _storable(self._exec_of(pid))), False
        except Exception:               # a fault elsewhere: this pid is unknown at this poll
            return None, True

    def poll(self, now: int) -> list[Event]:
        code, out = safety.run_tool("lsof", list(LSOF_ARGS), env=LSOF_ENV, timeout=LSOF_TIMEOUT)
        if code != 0:
            why = "lsof gave no answer" if code < 0 else f"lsof exited with status {code}"
            return [Event(now, "organ_failure", ORGAN, {"why": why})]
        listing = read_lsof(out.decode("utf-8", "backslashreplace"))
        complete = listing.unreadable == 0
        built: dict[int, set[tuple[str, str | None, int]]] = {}
        for sock in listing.sockets:
            if sock.listening and sock.local_port is not None:
                built.setdefault(sock.pid, set()).add((sock.proto, sock.local_addr, sock.local_port))
        listeners = {pid: frozenset(found) for pid, found in built.items()}
        none: frozenset[tuple[str, str | None, int]] = frozenset()

        # This poll's candidates per (pid, owner): key -> (remote text, proto, direction), first socket wins.
        candidates: dict[tuple[int, _Owner], dict[_Key, tuple[str, str, str]]] = {}
        inbound: dict[tuple, None] = {}         # in the order of the listing
        owners: dict[int, _Owner | None] = {}
        lookup_failed = False
        for sock in listing.sockets:
            if sock.remote is None:
                continue
            way = direction(sock, listeners.get(sock.pid, none))
            if way == "loopback":
                continue
            if way == "out" and _identity(sock) in self._inbound:
                way = "in"
            if way == "in":
                inbound[_identity(sock)] = None
            if sock.pid not in owners:
                owners[sock.pid], raised = self._owner(sock.pid)
                lookup_failed = lookup_failed or raised
            owner = owners[sock.pid]
            if owner is None:
                continue
            remote = _remote_text(sock.remote)
            key = (sock.pid, owner, way, sock.remote[0] if way == "in" else remote)
            if key in self._memory:
                continue
            candidates.setdefault((sock.pid, owner), {}).setdefault(key, (remote, sock.proto, way))

        events: list[Event] = []
        reported: list[_Key] = []
        left_out: list[_Key] = []
        rank = {key: n for n, key in enumerate(self._waiting)}
        for (_pid, (subject, execution)), found in candidates.items():
            waiting = sorted((key for key in found if key in rank), key=rank.__getitem__)
            fresh = [key for key in found if key not in self._waiting]
            outbound = [k for k in fresh if k[2] == "out"]
            inbound_keys = [k for k in fresh if k[2] != "out"]
            if len(waiting) + len(fresh) > MAX_NEW:
                self._rng.shuffle(outbound)
                self._rng.shuffle(inbound_keys)
            new = outbound + inbound_keys
            line = waiting[:MAX_NEW - min(len(new), MAX_NEW // 2)]       # leaves half of the places to new keys
            taken = new[:MAX_NEW - len(line)]
            for key in line + taken:
                remote, proto, way = found[key]
                events.append(Event(now, "connection", subject, {"exec": execution, "remote": remote, "proto": proto,
                                                                 "direction": way}))
                reported.append(key)
            rest = waiting[len(line):] + new[len(taken):]
            if rest:
                way = "out" if any(key[2] == "out" for key in rest) else "in"
                events.append(Event(now, "connection", subject, {"exec": execution, "remote": None, "proto": None,
                                                                 "direction": way, "more": len(rest)}))
                left_out.extend(rest)
        # What is known as inbound stays known (after a good listing: if it is still there); then new ones, if they fit.
        known = self._inbound & inbound.keys() if complete else set(self._inbound)
        unknown = [identity for identity in inbound if identity not in known]
        room = MAX_INBOUND - len(known)
        if lookup_failed:
            events.append(Event(now, "organ_failure", ORGAN, {"why": "subject lookup failed"}))
        if len(unknown) > room:
            events.append(Event(now, "organ_failure", ORGAN, {"why": "inbound memory full",
                                                              "more": len(unknown) - room}))
        if not complete:
            events.append(Event(now, "organ_failure", ORGAN, {"why": "lsof output not understood"}))

        # Every event exists: only now is anything remembered or forgotten.
        if complete:
            for key in [k for k in self._memory if k[0] not in listing.pids]:
                del self._memory[key]
            still = {key for found in candidates.values() for key in found}
            silent = {pid for pid, owner in owners.items() if owner is None}           # no owner is no absence
            for key in [k for k in self._waiting if k not in still and k[0] not in silent]:
                del self._waiting[key]
        for key in reported:
            self._memory[key] = None
            self._waiting.pop(key, None)
        while len(self._memory) > MAX_MEMORY:
            self._memory.popitem(last=False)
        for key in left_out:
            if key not in self._waiting and len(self._waiting) < MAX_WAITING:
                self._waiting[key] = None
        self._inbound = known.union(unknown[:room])
        return events

    def snapshot(self) -> dict[str, str]:
        return {}
