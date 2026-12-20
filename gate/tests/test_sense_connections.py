import selectors
import socket
import subprocess
import sys
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st
from sense_helpers import wait_for

from tesseract_gate.sense import safety
from tesseract_gate.sense.organs import connections
from tesseract_gate.sense.organs.connections import ConnectionOrgan, Socket, direction

macos = pytest.mark.skipif(sys.platform != "darwin", reason="macOS organ")
FIXTURE = Path(__file__).parent / "sense_fixtures" / "lsof_sample.txt"
LSOF_ARGS = ["-nP", "-i", "-F", "pcnPTt"]


def listing(*blocks: str) -> bytes:
    return "".join(blocks).encode()


def proc(pid: int, *sockets: str) -> str:
    return f"p{pid}\ncprog\n" + "".join(sockets)


def tcp(name: str, state: str = "ESTABLISHED", fd: int = 5) -> str:
    return f"f{fd}\ntIPv4\nPTCP\nn{name}\nTST={state}\nTQR=0\nTQS=0\n"


def udp(name: str, fd: int = 9) -> str:
    return f"f{fd}\ntIPv4\nPUDP\nn{name}\n"


class FakeLsof:
    """Stands in for `safety.run_tool`: answers each call with the next (code, output) and records the calls."""

    def __init__(self, *answers: tuple[int, bytes]) -> None:
        self.answers = list(answers)
        self.calls: list[tuple[str, list[str]]] = []

    def __call__(self, name, args, *, env=None, timeout=20):
        self.calls.append((name, list(args)))
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]


@pytest.fixture
def lsof(monkeypatch):
    def install(*answers):
        fake = FakeLsof(*answers)
        monkeypatch.setattr(safety, "run_tool", fake)
        return fake
    return install


def summary(events):
    return sorted((e.kind, e.subject, dict(e.attrs).get("remote"), dict(e.attrs).get("proto"),
                   dict(e.attrs).get("direction")) for e in events)


# --- parsing ---------------------------------------------------------------------------------------------------------

def test_parse_lsof_fixture():
    sockets = connections.parse_lsof(FIXTURE.read_text())
    assert sockets == [
        Socket(101, "TCP", 51000, ("203.0.113.9", 443), False),
        Socket(101, "TCP", 51001, ("2001:db8::1", 443), False),
        Socket(101, "UDP", 53000, ("198.51.100.53", 53), False),
        Socket(101, "TCP", 51004, ("127.0.0.1", 8080), False),
        Socket(202, "TCP", 8080, None, True),
        Socket(202, "TCP", 8443, None, True),
        Socket(202, "TCP", 8080, ("203.0.113.50", 60123), False),
        Socket(303, "UDP", 52000, ("2001:db8::53", 53), False),
    ]


def test_parse_lsof_only_established_tcp_connects():
    for state in ("SYN_SENT", "CLOSE_WAIT", "CLOSED", "TIME_WAIT", "LISTEN"):
        text = proc(1, tcp("192.0.2.10:51000->203.0.113.9:443", state))
        assert connections.parse_lsof(text) == [], state
    assert connections.parse_lsof(proc(1, tcp("192.0.2.10:51000->203.0.113.9:443"))) == [
        Socket(1, "TCP", 51000, ("203.0.113.9", 443), False)]


def test_parse_lsof_a_listener_has_no_remote_and_listens():
    assert connections.parse_lsof(proc(4, tcp("*:8080", "LISTEN"), tcp("192.0.2.10:9090", "LISTEN", 6))) == [
        Socket(4, "TCP", 8080, None, True), Socket(4, "TCP", 9090, None, True)]
    assert connections.parse_lsof(proc(4, tcp("*:8080", "ESTABLISHED"))) == []


def test_parse_lsof_udp_needs_a_remote_end():
    assert connections.parse_lsof(proc(5, udp("*:5353"), udp("192.0.2.10:5000", 10), udp("*:*", 11))) == []
    assert connections.parse_lsof(proc(5, udp("192.0.2.10:5000->198.51.100.53:53"))) == [
        Socket(5, "UDP", 5000, ("198.51.100.53", 53), False)]


def test_parse_lsof_ipv6_splits_the_port_after_the_bracket():
    text = proc(6, tcp("[2001:db8::10]:51001->[2001:db8:0:1::443]:8443"))
    assert connections.parse_lsof(text) == [Socket(6, "TCP", 51001, ("2001:db8:0:1::443", 8443), False)]


def test_parse_lsof_drops_sockets_without_a_valid_pid():
    assert connections.parse_lsof(tcp("192.0.2.10:51000->203.0.113.9:443")) == []
    assert connections.parse_lsof("pnotapid\n" + tcp("192.0.2.10:51000->203.0.113.9:443")) == []


@given(st.text(max_size=2000))
def test_parse_lsof_never_raises(text):
    connections.parse_lsof(text)


@given(st.lists(st.sampled_from(["p1", "p", "p-3", "f5", "PTCP", "PUDP", "P", "n", "n*:*", "n*:80", "n[::1]:1",
                                 "n1.2.3.4:5->6.7.8.9:10", "n[::1]:5->[::2]:6", "n[:5->[::2]:", "n1.2.3.4:99999->::",
                                 "n1.2.3.4:5->[zz]:6", "TST=LISTEN", "TST=ESTABLISHED", "TST", "T=", "c\udcff",
                                 "n1.2.3.4:5->1.2.3.4:٣"]), max_size=60))
def test_parse_lsof_never_raises_on_near_misses(lines):
    for sock in connections.parse_lsof("\n".join(lines)):
        assert sock.proto in ("TCP", "UDP")


# --- direction -------------------------------------------------------------------------------------------------------

def test_direction():
    listen = frozenset({8080})
    assert direction(Socket(1, "TCP", 51000, ("93.184.216.34", 443), False), listen) == "out"
    assert direction(Socket(1, "TCP", 8080, ("203.0.113.9", 51000), False), listen) == "in"
    assert direction(Socket(1, "TCP", 51000, ("127.0.0.1", 8080), False), listen) == "loopback"
    assert direction(Socket(1, "TCP", 51000, ("::1", 8080), False), listen) == "loopback"


def test_direction_edges():
    listen = frozenset({8080})
    assert direction(Socket(1, "TCP", 51000, ("127.200.3.4", 80), False), listen) == "loopback"
    assert direction(Socket(1, "TCP", 8080, ("127.0.0.1", 51000), False), listen) == "loopback"
    assert direction(Socket(1, "TCP", 51000, ("128.0.0.1", 80), False), listen) == "out"
    assert direction(Socket(1, "TCP", 51000, ("2001:db8::1", 80), False), listen) == "out"
    assert direction(Socket(1, "UDP", None, ("203.0.113.9", 53), False), listen) == "out"
    assert direction(Socket(1, "TCP", 51000, ("203.0.113.9", 443), False), frozenset()) == "out"


# --- the organ -------------------------------------------------------------------------------------------------------

SUBJECTS = {101: "program:platform:com.example.fetcher", 202: "program:code:" + "ab" * 20,
            303: "program:team:EXAMPLE1:com.example.udp"}


def test_organ_reports_the_fixture_with_directions(lsof):
    fake = lsof((0, FIXTURE.read_bytes()))
    events = ConnectionOrgan(SUBJECTS.get).poll(1000)
    assert fake.calls == [("lsof", LSOF_ARGS)]
    assert all(e.ts == 1000 for e in events)
    f, w, u = SUBJECTS[101], SUBJECTS[202], SUBJECTS[303]
    assert summary(events) == sorted([
        ("connection", f, "203.0.113.9:443", "TCP", "out"),
        ("connection", f, "[2001:db8::1]:443", "TCP", "out"),
        ("connection", f, "198.51.100.53:53", "UDP", "out"),
        ("connection", f, "127.0.0.1:8080", "TCP", "loopback"),
        ("connection", w, "203.0.113.50:60123", "TCP", "in"),
        ("connection", u, "[2001:db8::53]:53", "UDP", "out"),
    ])
    assert all(set(e.attrs) == {"remote", "proto", "direction"} for e in events)


def test_inbound_is_judged_by_the_same_process_listeners(lsof):
    text = listing(proc(1, tcp("*:8080", "LISTEN", 3)),
                   proc(2, tcp("192.0.2.10:8080->203.0.113.9:443")),
                   proc(3, tcp("*:9090", "LISTEN", 3), tcp("192.0.2.10:9090->203.0.113.7:50000", fd=4)))
    lsof((0, text))
    events = ConnectionOrgan({1: "a", 2: "b", 3: "c"}.get).poll(1)
    assert summary(events) == [("connection", "b", "203.0.113.9:443", "TCP", "out"),
                               ("connection", "c", "203.0.113.7:50000", "TCP", "in")]


def test_a_long_lived_connection_is_reported_once(lsof):
    text = listing(proc(7, tcp("192.0.2.10:51000->203.0.113.9:443")))
    fake = lsof((0, text), (0, text), (0, text))
    organ = ConnectionOrgan({7: "program:x"}.get)
    assert len(organ.poll(1)) == 1
    assert organ.poll(2) == []
    assert organ.poll(3) == []
    assert len(fake.calls) == 3


def test_a_new_remote_of_a_known_pid_is_reported(lsof):
    one = listing(proc(7, tcp("192.0.2.10:51000->203.0.113.9:443")))
    two = listing(proc(7, tcp("192.0.2.10:51000->203.0.113.9:443"), tcp("192.0.2.10:51001->198.51.100.1:443", fd=6)))
    lsof((0, one), (0, two))
    organ = ConnectionOrgan({7: "program:x"}.get)
    organ.poll(1)
    assert summary(organ.poll(2)) == [("connection", "program:x", "198.51.100.1:443", "TCP", "out")]


def test_a_pid_with_no_known_subject_is_skipped_until_it_is_known(lsof):
    text = listing(proc(8, tcp("192.0.2.10:51000->203.0.113.9:443")))
    lsof((0, text))
    known = {}
    organ = ConnectionOrgan(known.get)
    assert organ.poll(1) == []
    known[8] = "program:late"
    assert summary(organ.poll(2)) == [("connection", "program:late", "203.0.113.9:443", "TCP", "out")]


def test_lsof_failure_is_an_organ_failure_event(lsof):
    for answer in ((1, b""), (-1, b""), (1, FIXTURE.read_bytes())):
        lsof(answer)
        events = ConnectionOrgan(SUBJECTS.get).poll(50)
        assert len(events) == 1, answer
        (event,) = events
        assert (event.ts, event.kind, event.subject) == (50, "organ_failure", "organ:connections")
        assert set(event.attrs) == {"why"}
        why = event.attrs["why"]
        assert why and "/" not in why and "lsof" in why and "-nP" not in why


def test_a_failed_listing_forgets_nothing(lsof):
    text = listing(proc(7, tcp("192.0.2.10:51000->203.0.113.9:443")))
    lsof((0, text), (1, b""), (0, text))
    organ = ConnectionOrgan({7: "program:x"}.get)
    assert len(organ.poll(1)) == 1
    assert [e.kind for e in organ.poll(2)] == ["organ_failure"]
    assert organ.poll(3) == []


def test_a_pid_gone_from_a_good_listing_is_forgotten(lsof):
    text = listing(proc(7, tcp("192.0.2.10:51000->203.0.113.9:443")))
    other = listing(proc(9, tcp("192.0.2.10:51000->198.51.100.9:443")))
    lsof((0, text), (0, other), (0, text))
    organ = ConnectionOrgan({7: "program:x", 9: "program:y"}.get)
    assert len(organ.poll(1)) == 1
    organ.poll(2)
    assert organ._seen.keys() == {9}
    assert summary(organ.poll(3)) == [("connection", "program:x", "203.0.113.9:443", "TCP", "out")]


def test_a_reused_pid_with_another_subject_starts_fresh(lsof):
    text = listing(proc(7, tcp("192.0.2.10:51000->203.0.113.9:443")))
    lsof((0, text))
    subjects = {7: "program:old"}
    organ = ConnectionOrgan(subjects.get)
    assert len(organ.poll(1)) == 1
    subjects[7] = "program:new"
    assert summary(organ.poll(2)) == [("connection", "program:new", "203.0.113.9:443", "TCP", "out")]


def test_snapshot_is_empty(lsof):
    lsof((0, FIXTURE.read_bytes()))
    organ = ConnectionOrgan(SUBJECTS.get)
    organ.poll(1)
    assert organ.snapshot() == {}


def test_bytes_that_are_not_utf8_do_not_break_the_poll(lsof):
    lsof((0, b"p7\nc\xff\xfeprog\n" + tcp("192.0.2.10:51000->203.0.113.9:443").encode() + b"n\xff:1->\xfe:2\n"))
    events = ConnectionOrgan({7: "program:x"}.get).poll(1)
    assert summary(events) == [("connection", "program:x", "203.0.113.9:443", "TCP", "out")]


def test_the_module_starts_nothing_itself_and_opens_no_socket():
    source = Path(connections.__file__).read_text()
    for banned in ("import subprocess", "import socket", "import os", "os.kill", "open(", "Path("):
        assert banned not in source, banned


# --- the real tool ---------------------------------------------------------------------------------------------------

def _host_address() -> str | None:
    """This host's non-loopback IPv4 address, learnt without sending: a UDP 'connect' only picks a route."""
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.connect(("192.0.2.1", 9))
        address = probe.getsockname()[0]
    except OSError:
        return None
    finally:
        probe.close()
    return None if address.startswith("127.") or address == "0.0.0.0" else address


CLIENT = """
import socket, sys
c = socket.create_connection((sys.argv[1], int(sys.argv[2])), timeout=5)
print(c.getsockname()[1], flush=True)
sys.stdin.read()
"""


@pytest.fixture
def children():
    """Start children that end when their input closes; they are always waited for, also when the test fails."""
    started = []

    def start(argv):
        child = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        started.append(child)
        return child

    yield start
    for child in started:
        try:
            child.stdin.close()
            child.wait(timeout=5)
        except Exception:
            child.kill()
            child.wait(timeout=5)
        finally:
            child.stdout.close()


def _line(child, timeout=10.0) -> str:
    """One line of a child's output, or fail when it does not come within `timeout` seconds."""
    with selectors.DefaultSelector() as sel:
        sel.register(child.stdout, selectors.EVENT_READ)
        if not sel.select(timeout):
            raise AssertionError("child said nothing in time")
    return child.stdout.readline().decode().strip()


def _free_port(address: str) -> int:
    with socket.socket() as probe:
        probe.bind((address, 0))
        return probe.getsockname()[1]


def _listens(pid: int, port: int) -> bool:
    code, out = safety.run_tool("lsof", LSOF_ARGS)
    return code == 0 and Socket(pid, "TCP", port, None, True) in connections.parse_lsof(out.decode())


@macos
def test_a_real_client_and_server(tmp_path, monkeypatch, children):
    # The server is Apple's own nc: the application firewall, when on, holds `accept` for an unsigned Python.
    address = _host_address()
    if address is None:
        pytest.skip("this host has no non-loopback IPv4 address")
    monkeypatch.setenv("HOME", str(tmp_path))
    port = _free_port(address)
    server = children(["/usr/bin/nc", "-l", address, str(port)])
    wait_for(lambda: _listens(server.pid, port), timeout=10.0)
    client = children([sys.executable, "-c", CLIENT, address, str(port)])
    client_port = int(_line(client))
    organ = ConnectionOrgan({server.pid: "test:server", client.pid: "test:client"}.get)
    seen = []

    def both_seen():
        seen.extend(e for e in organ.poll(1) if e.kind == "connection")
        return {e.subject for e in seen} == {"test:server", "test:client"}

    wait_for(both_seen, timeout=10.0)
    assert summary(seen) == sorted([
        ("connection", "test:client", f"{address}:{port}", "TCP", "out"),
        ("connection", "test:server", f"{address}:{client_port}", "TCP", "in"),
    ])
