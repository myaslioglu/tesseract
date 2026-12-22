import itertools
import random
import selectors
import socket
import subprocess
import sys
from pathlib import Path

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from sense_helpers import compile_c, wait_for

from tesseract_gate.sense import safety
from tesseract_gate.sense.organs import connections
from tesseract_gate.sense.organs.connections import ConnectionOrgan, Socket, direction

macos = pytest.mark.skipif(sys.platform != "darwin", reason="macOS organ")
FIXTURE = Path(__file__).parent / "sense_fixtures" / "lsof_sample.txt"
LSOF_ARGS = ["-nP", "-i", "-F", "pcnPTt"]
HOST = "192.0.2.10"


def listing(*blocks: str) -> bytes:
    return "".join(blocks).encode()


def proc(pid: int, *sockets: str, command: str = "prog") -> str:
    return f"p{pid}\nc{command}\n" + "".join(sockets)


def tcp(name: str, state: str | None = "ESTABLISHED", fd: int = 5) -> str:
    tail = "" if state is None else f"TST={state}\nTQR=0\nTQS=0\n"
    return f"f{fd}\ntIPv4\nPTCP\nn{name}\n{tail}"


def udp(name: str, fd: int = 9) -> str:
    return f"f{fd}\ntIPv4\nPUDP\nn{name}\n"


def other(proto: str, name: str, fd: int = 11) -> str:
    return f"f{fd}\ntIPv4\nP{proto}\nn{name}\n"


def out_conn(port: int, remote: str, fd: int = 5) -> str:
    return tcp(f"{HOST}:{port}->{remote}", fd=fd)


class ListingOrder:
    """A stand-in generator that keeps the listing's order: the planted defect, and a way to pin an order."""

    def shuffle(self, items):
        pass


class FakeLsof:
    """Stands in for `safety.run_tool`: answers each call with the next (code, output) and records the calls."""

    def __init__(self, *answers: tuple[int, bytes]) -> None:
        self.answers = list(answers)
        self.calls: list[tuple[str, list[str], dict | None, int]] = []

    def __call__(self, name, args, *, env=None, timeout=20):
        self.calls.append((name, list(args), None if env is None else dict(env), timeout))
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
                   dict(e.attrs).get("direction")) for e in events if e.kind == "connection")


def failures(events):
    return [dict(e.attrs)["why"] for e in events if e.kind == "organ_failure"]


def remotes(events):
    """The addresses the events name, in their order (a `more` event names none)."""
    return [e.attrs["remote"] for e in events if e.kind == "connection" and "more" not in e.attrs]


# --- parsing ---------------------------------------------------------------------------------------------------------

def test_parse_lsof_fixture():
    sockets = connections.parse_lsof(FIXTURE.read_text())
    assert sockets == [
        Socket(101, "TCP", 51000, ("203.0.113.9", 443), False, HOST),
        Socket(101, "TCP", 51001, ("2001:db8::1", 443), False, "2001:db8::10"),
        Socket(101, "TCP", 51002, ("198.51.100.7", 80), False, HOST),
        Socket(101, "TCP", 51003, ("198.51.100.8", 80), False, HOST),
        Socket(101, "UDP", 53000, ("198.51.100.53", 53), False, HOST),
        Socket(101, "TCP", 51004, ("127.0.0.1", 8080), False, "127.0.0.1"),
        Socket(202, "TCP", 8080, None, True, None),
        Socket(202, "TCP", 8443, None, True, "::1"),
        Socket(202, "TCP", 8080, ("203.0.113.50", 60123), False, HOST),
        Socket(303, "UDP", 52000, ("2001:db8::53", 53), False, "2001:db8::20"),
        Socket(404, "ICMP", None, ("192.0.2.1", None), False, None),
        Socket(404, "TCP", 51030, ("198.51.100.30", 22), False, HOST),
    ]


def test_read_lsof_counts_what_it_cannot_read():
    result = connections.read_lsof(FIXTURE.read_text())
    assert result.pids == frozenset({101, 202, 303, 404})
    # '#' line, 'x?' line, empty name, a name of no shape, a p line that is no pid, the socket under it,
    # port 99999, a host that is no address
    assert result.unreadable == 8
    assert connections.read_lsof(proc(1, out_conn(51000, "203.0.113.9:443"))).unreadable == 0


@pytest.mark.parametrize("file_set", [
    "f3\ntIPv4\nPT!P\nn192.0.2.10:1->203.0.113.9:443\n",            # a protocol token of other characters
    "f3\ntIPv4\nPTCP\nn192.0.2.10:1->203.0.113.9:*\nTST=ESTABLISHED\n",   # a TCP remote port '*'
    "f3\ntIPv4\nPUDP\nn192.0.2.10:1->203.0.113.9:*\n",               # a UDP remote port '*'
    "f3\ntIPv4\nPTCP\nnfoo:1->203.0.113.9:443\nTST=ESTABLISHED\n",  # a local address that is no address
    "f3\ntIPv4\nn192.0.2.10:1->203.0.113.9:443\n",                   # a socket with no P line
    "f3\ntIPv4\nPTCP\nn*:8080\n",                                   # TCP with no remote end and no state line
], ids=["proto-token", "tcp-remote-star", "udp-remote-star", "local-not-address", "no-P-line", "tcp-no-state"])
def test_each_unreadable_form_is_counted(file_set):
    result = connections.read_lsof("p1\ncprog\n" + file_set)
    assert (result.sockets, result.unreadable) == ([], 1)


def test_tcp_with_a_remote_end_is_a_connection_in_every_state_but_listen_and_closed():
    for state in ("ESTABLISHED", "CLOSE_WAIT", "FIN_WAIT_1", "FIN_WAIT_2", "SYN_SENT", "LAST_ACK", "CLOSING", None):
        assert connections.parse_lsof(proc(1, tcp("192.0.2.10:51000->203.0.113.9:443", state))) == [
            Socket(1, "TCP", 51000, ("203.0.113.9", 443), False, HOST)], state
    for state in ("LISTEN", "CLOSED"):
        assert connections.parse_lsof(proc(1, tcp("192.0.2.10:51000->203.0.113.9:443", state))) == [], state


def test_a_tcp_socket_with_no_state_line_is_reported(lsof):
    lsof((0, listing(proc(7, tcp("192.0.2.10:51000->203.0.113.9:443", None)))))
    assert summary(ConnectionOrgan({7: "s"}.get).poll(1)) == [("connection", "s", "203.0.113.9:443", "TCP", "out")]


def test_parse_lsof_a_listener_has_no_remote_and_listens():
    assert connections.parse_lsof(proc(4, tcp("*:8080", "LISTEN"), tcp("192.0.2.10:9090", "LISTEN", 6))) == [
        Socket(4, "TCP", 8080, None, True, None), Socket(4, "TCP", 9090, None, True, HOST)]
    assert connections.parse_lsof(proc(4, tcp("*:8080", "ESTABLISHED"))) == []


def test_parse_lsof_udp_needs_a_remote_end():
    assert connections.parse_lsof(proc(5, udp("*:5353"), udp("192.0.2.10:5000", 10), udp("*:*", 11))) == []
    assert connections.parse_lsof(proc(5, udp("192.0.2.10:5000->198.51.100.53:53"))) == [
        Socket(5, "UDP", 5000, ("198.51.100.53", 53), False, HOST)]


def test_a_wildcard_local_port_with_a_remote_end_is_reported(lsof):
    text = proc(5, udp("*:*->203.0.113.9:53"))
    assert connections.parse_lsof(text) == [Socket(5, "UDP", None, ("203.0.113.9", 53), False, None)]
    lsof((0, listing(text)))
    assert summary(ConnectionOrgan({5: "s"}.get).poll(1)) == [("connection", "s", "203.0.113.9:53", "UDP", "out")]


def test_another_protocol_with_a_remote_end_is_reported_by_address(lsof):
    text = proc(6, other("ICMP", "*:*->192.0.2.1:*"), other("ICMPV6", "*:*->[2001:db8::7]:*", 12),
                other("ICMP", "*:*", 13), other("ICMP", "*:*->127.0.0.1:*", 14))
    lsof((0, listing(text)))
    events = ConnectionOrgan({6: "s"}.get).poll(1)
    assert summary(events) == [("connection", "s", "192.0.2.1", "ICMP", "out"),
                               ("connection", "s", "2001:db8::7", "ICMPV6", "out")]
    assert failures(events) == []


def test_parse_lsof_ipv6_splits_the_port_after_the_bracket():
    text = proc(6, tcp("[2001:db8::10]:51001->[2001:db8:0:1::443]:8443"))
    assert connections.parse_lsof(text) == [
        Socket(6, "TCP", 51001, ("2001:db8:0:1::443", 8443), False, "2001:db8::10")]


def test_parse_lsof_drops_sockets_without_a_valid_pid():
    assert connections.parse_lsof(tcp("192.0.2.10:51000->203.0.113.9:443")) == []
    assert connections.parse_lsof("pnotapid\n" + tcp("192.0.2.10:51000->203.0.113.9:443")) == []


SEPARATORS = ["\u2028", "\u2029", "\u0085", "\x0b", "\x0c", "\x1c", "\x1d", "\x1e", "\r"]


@pytest.mark.parametrize("sep", SEPARATORS, ids=[f"U+{ord(c):04X}" for c in SEPARATORS])
def test_a_command_name_cannot_add_a_line(sep):
    text = (proc(202, tcp("*:9999", "LISTEN", 3)) +
            proc(101, out_conn(51000, "203.0.113.9:443"), command=f"x{sep}p202{sep}f1{sep}PUDP"))
    result = connections.read_lsof(text)
    assert result.sockets == [Socket(202, "TCP", 9999, None, True, None),
                              Socket(101, "TCP", 51000, ("203.0.113.9", 443), False, HOST)]
    assert result.unreadable == 0


def test_the_tool_runs_in_the_c_locale_with_a_short_timeout(lsof):
    fake = lsof((0, b""))
    ConnectionOrgan({}.get).poll(1)
    assert fake.calls == [("lsof", LSOF_ARGS, {"LC_ALL": "C"}, 5)]


def test_parse_lsof_long_digit_runs_do_not_raise():
    long = "9" * 4301
    for text in (f"p{long}\n", f"p1\nf1\nPTCP\nn{HOST}:{long}->203.0.113.9:443\n",
                 f"p1\nf1\nPTCP\nn{HOST}:1->203.0.113.9:{long}\n", f"p1\nf1\nPTCP\nn*:{long}\nTST=LISTEN\n",
                 "p12345678\nf1\nPTCP\nn192.0.2.10:1->203.0.113.9:2\n"):
        result = connections.read_lsof(text)
        assert result.sockets == [] and result.unreadable >= 1, text[:20]


@given(st.text(max_size=2000))
def test_parse_lsof_never_raises(text):
    connections.parse_lsof(text)


PARTS = st.sampled_from(["p", "f", "PTCP", "PUDP", "PICMP", "n", "n*:", "n*:*->", "n1.2.3.4:", "n[::1]:5->1.2.3.4:",
                         "n[:5->[::2]:", "n1.2.3.4:5->[zz]:", "TST=", "c\udcff", "\u2028", "\u0663", "->", ":", "*",
                         "[", "]", "\n"])
DIGITS = st.integers(0, 6000).map(lambda n: "9" * n)


@given(st.lists(st.one_of(PARTS, DIGITS), max_size=40))
def test_parse_lsof_never_raises_on_near_misses(parts):
    result = connections.read_lsof("".join(parts))
    for sock in result.sockets:
        assert sock.pid < 10 ** 7
        assert sock.local_port is None or 0 <= sock.local_port <= 65535


HOSTS = st.sampled_from(["192.0.2.10", "203.0.113.9", "*", "[2001:db8::1]", "[::1]", "127.0.0.1", "[zz]", "[",
                         "2001:db8::1", "not.an.address", "", "1.2.3", "[2001:db8::1"])
LONG = st.integers(4290, 4400).map(lambda n: "9" * n)
PORTS = st.one_of(st.integers(0, 70000).map(str), LONG, st.just("*"), st.just(""), st.just("\u0663"))
NAMES = st.one_of(st.builds(lambda h, p: f"{h}:{p}", HOSTS, PORTS),
                  st.builds(lambda rh, rp: f"192.0.2.10:51000->{rh}:{rp}", HOSTS, PORTS),
                  st.builds(lambda h, p, rh, rp, sep: f"{h}:{p}{sep}{rh}:{rp}", HOSTS, PORTS, HOSTS, PORTS,
                            st.sampled_from(["->", "->", "-", ">", "->->"])))
FILE_SETS = st.builds(lambda proto, name, state: f"f3\ntIPv4\nP{proto}\nn{name}\n" + state,
                      st.sampled_from(["TCP", "UDP", "ICMP", "", "T!P", "X" * 17]), NAMES,
                      st.sampled_from(["", "TST=ESTABLISHED\n", "TST=LISTEN\n", "TST=CLOSED\n", "TST=\n"]))


@given(st.lists(st.tuples(st.one_of(st.integers(0, 10 ** 8).map(str), LONG), st.lists(FILE_SETS, max_size=4)),
                max_size=6))
@example([("1", ["f3\ntIPv4\nPTCP\nn192.0.2.10:" + "9" * 4301 + "->203.0.113.9:443\nTST=ESTABLISHED\n"])])
@example([("1", ["f3\ntIPv4\nPTCP\nn192.0.2.10:1->203.0.113.9:" + "9" * 4301 + "\nTST=ESTABLISHED\n"])])
@example([("9" * 4301, ["f3\ntIPv4\nPTCP\nn192.0.2.10:1->203.0.113.9:443\nTST=ESTABLISHED\n"])])
def test_parse_lsof_never_raises_on_whole_file_sets(processes):
    text = "".join(f"p{pid}\ncprog\n" + "".join(sets) for pid, sets in processes)
    result = connections.read_lsof(text)
    for sock in result.sockets:
        assert 0 <= sock.pid < 10 ** 7
        assert sock.local_port is None or 0 <= sock.local_port <= 65535
        assert sock.remote is None or sock.remote[1] is None or 0 <= sock.remote[1] <= 65535
    assert len(result.sockets) + result.unreadable <= sum(1 + len(sets) for _pid, sets in processes)


def test_whole_file_sets_reach_the_parser():
    text = "p1\ncprog\nf3\ntIPv4\nPTCP\nn192.0.2.10:1->203.0.113.9:443\n"
    assert connections.read_lsof(text).sockets == [Socket(1, "TCP", 1, ("203.0.113.9", 443), False, HOST)]


# --- direction -------------------------------------------------------------------------------------------------------

def test_direction():
    listen = frozenset({("TCP", None, 8080)})
    assert direction(Socket(1, "TCP", 51000, ("93.184.216.34", 443), False), listen) == "out"
    assert direction(Socket(1, "TCP", 8080, ("203.0.113.9", 51000), False), listen) == "in"
    assert direction(Socket(1, "TCP", 51000, ("127.0.0.1", 8080), False), listen) == "loopback"
    assert direction(Socket(1, "TCP", 51000, ("::1", 8080), False), listen) == "loopback"


def test_direction_edges():
    listen = frozenset({("TCP", None, 8080)})
    assert direction(Socket(1, "TCP", 51000, ("127.200.3.4", 80), False), listen) == "loopback"
    assert direction(Socket(1, "TCP", 8080, ("127.0.0.1", 51000), False), listen) == "loopback"
    assert direction(Socket(1, "TCP", 51000, ("128.0.0.1", 80), False), listen) == "out"
    assert direction(Socket(1, "TCP", 51000, ("2001:db8::1", 80), False), listen) == "out"
    assert direction(Socket(1, "UDP", None, ("203.0.113.9", 53), False), listen) == "out"
    assert direction(Socket(1, "TCP", 51000, ("203.0.113.9", 443), False), frozenset()) == "out"


def test_inbound_needs_a_listener_of_the_same_protocol_and_a_covering_address():
    sock = Socket(1, "TCP", 8080, ("203.0.113.9", 51000), False, HOST)
    assert direction(sock, frozenset({("TCP", None, 8080)})) == "in"
    assert direction(sock, frozenset({("TCP", HOST, 8080)})) == "in"
    assert direction(sock, frozenset({("TCP", "127.0.0.1", 8080)})) == "out"
    assert direction(sock, frozenset({("TCP", "192.0.2.11", 8080)})) == "out"
    assert direction(sock, frozenset({("TCP", None, 8081)})) == "out"
    udp_sock = Socket(1, "UDP", 8080, ("203.0.113.9", 51000), False, HOST)
    assert direction(udp_sock, frozenset({("TCP", None, 8080)})) == "out"


def test_a_loopback_listener_does_not_make_an_outbound_connection_inbound(lsof):
    text = proc(3, tcp("127.0.0.1:7000", "LISTEN", 3), tcp("192.0.2.10:7000->203.0.113.7:443", fd=4),
                udp("192.0.2.10:7000->192.0.2.1:9", 5))
    lsof((0, listing(text)))
    assert summary(ConnectionOrgan({3: "c"}.get).poll(1)) == [
        ("connection", "c", "192.0.2.1:9", "UDP", "out"), ("connection", "c", "203.0.113.7:443", "TCP", "out")]


# --- the organ -------------------------------------------------------------------------------------------------------

SUBJECTS = {101: "program:platform:com.example.fetcher", 202: "program:code:" + "ab" * 20,
            303: "program:team:EXAMPLE1:com.example.udp", 404: "program:code:" + "cd" * 20}


def test_organ_reports_the_fixture_with_directions(lsof):
    fake = lsof((0, FIXTURE.read_bytes()))
    events = ConnectionOrgan(SUBJECTS.get).poll(1000)
    assert [c[:2] for c in fake.calls] == [("lsof", LSOF_ARGS)]
    assert all(e.ts == 1000 for e in events)
    f, w, u, i = SUBJECTS[101], SUBJECTS[202], SUBJECTS[303], SUBJECTS[404]
    assert summary(events) == sorted([
        ("connection", f, "203.0.113.9:443", "TCP", "out"),
        ("connection", f, "[2001:db8::1]:443", "TCP", "out"),
        ("connection", f, "198.51.100.7:80", "TCP", "out"),
        ("connection", f, "198.51.100.8:80", "TCP", "out"),
        ("connection", f, "198.51.100.53:53", "UDP", "out"),
        ("connection", w, "203.0.113.50:60123", "TCP", "in"),
        ("connection", u, "[2001:db8::53]:53", "UDP", "out"),
        ("connection", i, "192.0.2.1", "ICMP", "out"),
        ("connection", i, "198.51.100.30:22", "TCP", "out"),
    ])
    assert all(set(e.attrs) == {"exec", "remote", "proto", "direction"} for e in events if e.kind == "connection")
    assert failures(events) == ["lsof output not understood"]
    assert [e.subject for e in events if e.kind == "organ_failure"] == ["organ:connections"]


def test_unreadable_lines_give_one_failure_next_to_the_events(lsof):
    text = listing(proc(7, out_conn(51000, "203.0.113.9:443"), tcp("192.0.2.10:1->nowhere:2", fd=6)), "?odd\n")
    lsof((0, text))
    events = ConnectionOrgan({7: "s"}.get).poll(1)
    assert summary(events) == [("connection", "s", "203.0.113.9:443", "TCP", "out")]
    assert failures(events) == ["lsof output not understood"]


def test_loopback_connections_are_not_reported(lsof):
    text = listing(proc(7, tcp("127.0.0.1:51000->127.0.0.1:8080"), tcp("[::1]:51001->[::1]:8080", fd=6),
                        tcp("127.0.0.1:8080->127.0.0.1:51000", fd=7), tcp("*:8080", "LISTEN", 8)))
    lsof((0, text))
    assert ConnectionOrgan({7: "s"}.get).poll(1) == []


def test_inbound_is_judged_by_the_same_process_listeners(lsof):
    text = listing(proc(1, tcp("*:8080", "LISTEN", 3)),
                   proc(2, tcp("192.0.2.10:8080->203.0.113.9:443")),
                   proc(3, tcp("*:9090", "LISTEN", 3), tcp("192.0.2.10:9090->203.0.113.7:50000", fd=4)))
    lsof((0, text))
    events = ConnectionOrgan({1: "a", 2: "b", 3: "c"}.get).poll(1)
    assert summary(events) == [("connection", "b", "203.0.113.9:443", "TCP", "out"),
                               ("connection", "c", "203.0.113.7:50000", "TCP", "in")]


def test_an_inbound_connection_stays_inbound_when_its_listener_goes(lsof):
    accepted = tcp("192.0.2.10:8080->198.51.100.7:50123", fd=4)
    lsof((0, listing(proc(3, tcp("*:8080", "LISTEN", 3), accepted))), (0, listing(proc(3, accepted))))
    organ = ConnectionOrgan({3: "srv"}.get)
    assert summary(organ.poll(1)) == [("connection", "srv", "198.51.100.7:50123", "TCP", "in")]
    assert organ.poll(2) == []


def test_inbound_peers_are_remembered_by_address(lsof):
    peers = [f"203.0.113.{n}" for n in range(1, 11)]
    answers = []
    for round_ in range(5):
        socks = [tcp(f"192.0.2.10:8080->{peer}:{40000 + round_ * 200 + k}", fd=10 + i * 20 + k)
                 for i, peer in enumerate(peers) for k in range(20)]
        answers.append((0, listing(proc(3, tcp("*:8080", "LISTEN", 3), *socks))))
    lsof(*answers)
    organ = ConnectionOrgan({3: "srv"}.get)
    events = [e for r in range(5) for e in organ.poll(r)]
    assert summary(events) == sorted(("connection", "srv", f"{peer}:40000", "TCP", "in") for peer in peers)


def test_the_direction_is_part_of_the_memory_key(lsof):
    text = listing(proc(3, tcp("*:8080", "LISTEN", 3), tcp("192.0.2.10:8080->198.51.100.7:50123", fd=4),
                        other("ICMP", "*:*->198.51.100.7:*", 5)))
    lsof((0, text))
    assert summary(ConnectionOrgan({3: "srv"}.get).poll(1)) == [
        ("connection", "srv", "198.51.100.7", "ICMP", "out"),
        ("connection", "srv", "198.51.100.7:50123", "TCP", "in")]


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


def test_at_most_max_new_events_per_pid_per_poll(lsof):
    assert connections.MAX_NEW == 50
    text = listing(proc(7, *(out_conn(50000 + n, f"198.51.100.{n % 250}:{1000 + n}", fd=10 + n) for n in range(200))),
                   proc(8, out_conn(51000, "203.0.113.9:443")))
    lsof((0, text))
    organ = ConnectionOrgan({7: "busy", 8: "calm"}.get, {7: "7.1.1", 8: "8.1.1"}.get)
    seen = set()
    for left in (150, 100, 50, 0):
        events = organ.poll(1)
        busy = [e for e in events if e.subject == "busy"]
        more = [e for e in busy if "more" in e.attrs]
        plain = [e for e in busy if "more" not in e.attrs]
        assert len(plain) == 50
        seen.update(e.attrs["remote"] for e in plain)
        if left:
            assert [dict(e.attrs) for e in more] == [
                {"exec": "7.1.1", "remote": None, "proto": None, "direction": "out", "more": left}]
        else:
            assert more == []
    assert len(seen) == 200
    assert organ.poll(1) == []


def test_the_memory_drops_its_oldest_entries_at_its_limit(lsof, monkeypatch):
    monkeypatch.setattr(connections, "MAX_MEMORY", 3)
    three = [out_conn(50000 + n, f"198.51.100.{n}:443", fd=10 + n) for n in range(3)]
    fourth = out_conn(50010, "198.51.100.9:443", fd=20)
    lsof((0, listing(proc(7, *three))), (0, listing(proc(7, *three, fourth))), (0, listing(proc(7, *three, fourth))))
    organ = ConnectionOrgan({7: "s"}.get)
    assert len(organ.poll(1)) == 3
    assert summary(organ.poll(2)) == [("connection", "s", "198.51.100.9:443", "TCP", "out")]
    # the oldest (198.51.100.0) was dropped and comes back once; adding it drops the next oldest
    assert summary(organ.poll(3)) == [("connection", "s", "198.51.100.0:443", "TCP", "out")]


def test_the_memory_never_exceeds_max_memory(lsof):
    assert connections.MAX_MEMORY == 20_000
    blocks = [proc(pid, *(out_conn(50000 + n, f"198.51.{pid % 250}.{n}:443", fd=10 + n) for n in range(50)))
              for pid in range(1, 402)]
    lsof((0, listing(*blocks)))
    organ = ConnectionOrgan(lambda pid: f"s{pid}")
    assert len(organ.poll(1)) == 20_050
    # 20,000 are remembered: the oldest 50 were dropped and are new again, which drops the next oldest 50
    again = organ.poll(2)
    assert len(again) == 50 and {e.subject for e in again} == {"s1"}
    assert {e.subject for e in organ.poll(3)} == {"s2"}


def test_a_pid_with_no_known_subject_is_skipped_until_it_is_known(lsof):
    text = listing(proc(8, tcp("192.0.2.10:51000->203.0.113.9:443")))
    lsof((0, text))
    known = {}
    organ = ConnectionOrgan(known.get)
    assert organ.poll(1) == []
    known[8] = "program:late"
    assert summary(organ.poll(2)) == [("connection", "program:late", "203.0.113.9:443", "TCP", "out")]


def test_a_raising_subject_of_is_unknown_for_that_pid_only(lsof):
    text = listing(proc(7, out_conn(51000, "203.0.113.9:443")), proc(8, out_conn(51001, "203.0.113.8:443")))
    lsof((0, text))
    broken = {8}

    def subject_of(pid):
        if pid in broken:
            raise RuntimeError("kernel said no")
        return f"s{pid}"

    organ = ConnectionOrgan(subject_of)
    first = organ.poll(1)
    assert summary(first) == [("connection", "s7", "203.0.113.9:443", "TCP", "out")]
    assert failures(first) == ["subject lookup failed"]
    broken.clear()
    second = organ.poll(2)
    assert summary(second) == [("connection", "s8", "203.0.113.8:443", "TCP", "out")]
    assert failures(second) == []


@pytest.mark.parametrize("refused", [5, b"bytes", "bad\udcff", ["x"]], ids=["int", "bytes", "surrogate", "list"])
def test_a_subject_the_model_refuses_is_no_subject(lsof, refused):
    text = listing(proc(7, out_conn(51000, "203.0.113.9:443")), proc(8, out_conn(51001, "203.0.113.8:443")))
    lsof((0, text))
    events = ConnectionOrgan({7: refused, 8: "s8"}.get).poll(1)
    assert summary(events) == [("connection", "s8", "203.0.113.8:443", "TCP", "out")]
    assert failures(events) == []


def test_nothing_is_remembered_when_the_events_cannot_be_built(lsof):
    text = listing(proc(7, out_conn(51000, "203.0.113.9:443")))
    lsof((0, text))
    organ = ConnectionOrgan({7: "s"}.get)
    with pytest.raises(ValueError):
        organ.poll(1.5)
    assert summary(organ.poll(2)) == [("connection", "s", "203.0.113.9:443", "TCP", "out")]


def test_lsof_failure_is_an_organ_failure_event(lsof):
    for answer, why in (((1, b""), "lsof exited with status 1"), ((-1, b""), "lsof gave no answer"),
                        ((1, FIXTURE.read_bytes()), "lsof exited with status 1")):
        lsof(answer)
        events = ConnectionOrgan(SUBJECTS.get).poll(50)
        assert len(events) == 1, answer
        (event,) = events
        assert (event.ts, event.kind, event.subject) == (50, "organ_failure", "organ:connections")
        assert dict(event.attrs) == {"why": why}


def test_a_failed_listing_forgets_nothing(lsof):
    text = listing(proc(7, tcp("192.0.2.10:51000->203.0.113.9:443")))
    lsof((0, text), (1, b""), (0, text))
    organ = ConnectionOrgan({7: "program:x"}.get)
    assert len(organ.poll(1)) == 1
    assert [e.kind for e in organ.poll(2)] == ["organ_failure"]
    assert organ.poll(3) == []


def test_a_failed_listing_keeps_an_inbound_connection_inbound(lsof):
    accepted = tcp("192.0.2.10:8080->198.51.100.7:50123", fd=4)
    lsof((0, listing(proc(3, tcp("*:8080", "LISTEN", 3), accepted))), (-1, b""), (0, listing(proc(3, accepted))))
    organ = ConnectionOrgan({3: "srv"}.get)
    organ.poll(1)
    organ.poll(2)
    assert organ.poll(3) == []


def test_a_pid_gone_from_a_good_listing_is_forgotten(lsof):
    text = listing(proc(7, tcp("192.0.2.10:51000->203.0.113.9:443")))
    other_pid = listing(proc(9, tcp("192.0.2.10:51000->198.51.100.9:443")))
    lsof((0, text), (0, other_pid), (0, text))
    organ = ConnectionOrgan({7: "program:x", 9: "program:y"}.get)
    assert len(organ.poll(1)) == 1
    organ.poll(2)
    assert summary(organ.poll(3)) == [("connection", "program:x", "203.0.113.9:443", "TCP", "out")]


def test_a_pid_with_any_file_set_is_present(lsof):
    conn = tcp("192.0.2.10:51000->203.0.113.9:443")
    lsof((0, listing(proc(7, conn))), (0, listing(proc(7, udp("*:5353")))), (0, listing(proc(7, conn))),
         (0, listing(proc(7, tcp("*:8080", "LISTEN", 3)))), (0, listing(proc(7, conn))))
    organ = ConnectionOrgan({7: "s"}.get)
    assert len(organ.poll(1)) == 1
    assert organ.poll(2) == []
    assert organ.poll(3) == []
    assert organ.poll(4) == []
    assert organ.poll(5) == []


def test_a_reused_pid_with_another_subject_starts_fresh(lsof):
    text = listing(proc(7, tcp("192.0.2.10:51000->203.0.113.9:443")))
    lsof((0, text))
    subjects = {7: "program:old"}
    organ = ConnectionOrgan(subjects.get)
    assert len(organ.poll(1)) == 1
    subjects[7] = "program:new"
    assert summary(organ.poll(2)) == [("connection", "program:new", "203.0.113.9:443", "TCP", "out")]


def told(events):
    """(subject, execution, address) of each connection, in the order of the listing."""
    return [(e.subject, e.attrs["exec"], e.attrs["remote"]) for e in events if e.kind == "connection"]


def test_a_connection_names_the_execution_it_belongs_to(lsof):
    """Three of one program run at once, and two of them reach the same address."""
    lsof((0, listing(proc(7, out_conn(50000, "203.0.113.9:443")), proc(8, out_conn(50001, "203.0.113.9:443")),
                     proc(9, out_conn(50002, "198.51.100.1:80")))))
    organ = ConnectionOrgan(lambda pid: "program:platform:com.example.curl", lambda pid: f"{pid}.1000.{pid + 1}")
    curl = "program:platform:com.example.curl"
    assert told(organ.poll(1)) == [(curl, "7.1000.8", "203.0.113.9:443"), (curl, "8.1000.9", "203.0.113.9:443"),
                                   (curl, "9.1000.10", "198.51.100.1:80")]
    assert organ.poll(2) == []


def test_a_connection_of_another_execution_of_the_same_program_is_told_again(lsof):
    """A server that starts itself anew inside its process keeps its pid, its name and its address: without this the
    record would say that the second one never connected."""
    lsof((0, listing(proc(7, out_conn(50000, "203.0.113.9:443")))))
    running = {7: "7.1000.1"}
    organ = ConnectionOrgan({7: "program:x"}.get, running.get)
    assert told(organ.poll(1)) == [("program:x", "7.1000.1", "203.0.113.9:443")]
    running[7] = "7.1000.2"
    assert told(organ.poll(2)) == [("program:x", "7.1000.2", "203.0.113.9:443")] and organ.poll(3) == []


def test_an_execution_that_cannot_be_asked_for_leaves_the_connection_for_the_next_look(lsof):
    lsof((0, listing(proc(7, out_conn(50000, "203.0.113.9:443")))))
    broken = [True]

    def exec_of(pid):
        if broken[0]:
            raise RuntimeError("kernel said no")
        return "7.1.1"

    organ = ConnectionOrgan({7: "program:x"}.get, exec_of)
    first = organ.poll(1)
    assert told(first) == [] and failures(first) == ["subject lookup failed"]
    broken[0] = False
    assert told(organ.poll(2)) == [("program:x", "7.1.1", "203.0.113.9:443")]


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
    for banned in ("subprocess", "socket.", "import socket", "import os", "os.kill", "open(", "Path("):
        assert banned not in source, banned


# --- the cap's order: the program must not choose what is left out -----------------------------------------------

def _decoys(round_: int, count: int = 50) -> list[str]:
    return [udp(f"192.0.2.10:{20000 + round_ * 100 + n}->198.51.100.{n}:{1000 + round_}", fd=3 + n)
            for n in range(count)]


KEPT = tcp("192.0.2.10:51900->203.0.113.200:443", fd=900)


def test_a_connection_kept_behind_fresh_decoys_is_named_at_the_second_poll(lsof):
    lsof(*((0, listing(proc(7, *_decoys(r), KEPT))) for r in range(4)))
    organ = ConnectionOrgan({7: "loud"}.get, rng=ListingOrder())   # pins that waiting goes first
    first = organ.poll(1)
    assert "203.0.113.200:443" not in [e.attrs["remote"] for e in first]
    assert [dict(e.attrs)["more"] for e in first if "more" in e.attrs] == [1]
    second = organ.poll(2)
    named = [e.attrs["remote"] for e in second if "more" not in e.attrs]
    assert "203.0.113.200:443" in named and named[0] == "203.0.113.200:443"
    assert "203.0.113.200:443" not in [e.attrs["remote"] for e in organ.poll(3) + organ.poll(4)]


def test_an_outbound_connection_is_not_hidden_behind_new_inbound_peers(lsof):
    def server(round_):
        peers = [tcp(f"192.0.2.10:8080->203.0.{round_}.{n}:40000", fd=4 + n) for n in range(60)]
        return listing(proc(3, tcp("*:8080", "LISTEN", 3), *peers, tcp("192.0.2.10:51000->198.51.100.77:443", fd=900)))
    lsof((0, server(1)), (0, server(2)))
    events = ConnectionOrgan({3: "srv"}.get).poll(1)
    plain = [e for e in events if "more" not in e.attrs]
    assert ("198.51.100.77:443", "out") in [(e.attrs["remote"], e.attrs["direction"]) for e in plain]
    assert len(plain) == 50


def test_the_more_event_says_which_kind_was_left_out(lsof):
    inbound = [tcp(f"192.0.2.10:8080->203.0.113.{n}:40000", fd=4 + n) for n in range(60)]
    outbound = [out_conn(50000 + n, f"198.51.100.{n}:443", fd=200 + n) for n in range(60)]
    lsof((0, listing(proc(3, tcp("*:8080", "LISTEN", 3), *inbound))),
         (0, listing(proc(4, tcp("*:8080", "LISTEN", 3), *inbound, *outbound))))
    only_in = [dict(e.attrs) for e in ConnectionOrgan({3: "srv"}.get).poll(1) if "more" in e.attrs]
    assert only_in == [{"exec": None, "remote": None, "proto": None, "direction": "in", "more": 10}]
    mixed = [dict(e.attrs) for e in ConnectionOrgan({4: "srv"}.get).poll(1) if "more" in e.attrs]
    assert mixed == [{"exec": None, "remote": None, "proto": None, "direction": "out", "more": 70}]


def test_more_counts_distinct_keys(lsof):
    socks = [out_conn(50000 + n, f"198.51.100.{n}:443", fd=10 + n) for n in range(50)]
    twice = [out_conn(51000, "203.0.113.9:443", fd=100), out_conn(51001, "203.0.113.9:443", fd=101)]
    lsof((0, listing(proc(7, *socks, *twice))))
    more = [dict(e.attrs)["more"] for e in ConnectionOrgan({7: "s"}.get).poll(1) if "more" in e.attrs]
    assert more == [1]


def test_outbound_is_remembered_with_the_port(lsof):
    lsof((0, listing(proc(7, out_conn(51000, "203.0.113.9:443"), out_conn(51001, "203.0.113.9:8443", fd=6)))))
    assert summary(ConnectionOrgan({7: "s"}.get).poll(1)) == [
        ("connection", "s", "203.0.113.9:443", "TCP", "out"), ("connection", "s", "203.0.113.9:8443", "TCP", "out")]


@pytest.mark.parametrize("fresh,steady_named", [
    (0, [50, 50, 50, 50]),                        # nothing new comes: the line takes every place
    (10, [50, 40, 40, 40, 30]),                   # the new ones take what they need, the line the rest
    (25, [50, 25, 25, 25, 25, 25, 25]),           # 25 new ones or more: the line moves up by 25 at every poll
    (60, [50, 25, 25, 25, 25, 25, 25]),
])
def test_200_steady_connections_are_all_reported_once_each_within_the_bound(lsof, fresh, steady_named):
    steady = [out_conn(50000 + n, f"203.0.113.{n}:{2000 + n}", fd=300 + n) for n in range(200)]
    lsof(*((0, listing(proc(7, *(_decoys(r, fresh) if r else []), *steady))) for r in range(len(steady_named) + 1)))
    organ = ConnectionOrgan({7: "s"}.get)
    seen = []
    for expected in steady_named:
        named = remotes(organ.poll(1))
        ours = [remote for remote in named if remote.startswith("203.0.113.")]
        assert len(ours) == expected and len(named) <= 50
        if seen:                                  # from the second poll on, with `fresh` new ones beside the steady
            assert len(named) - len(ours) == min(fresh, 50 - expected)
        seen += ours
    assert len(seen) == 200 and len(set(seen)) == 200
    assert not [remote for remote in remotes(organ.poll(1)) if remote.startswith("203.0.113.")]


def test_the_waiting_memory_is_bounded(lsof, monkeypatch):  # listing order pinned by the stub
    assert connections.MAX_WAITING == 20_000
    monkeypatch.setattr(connections, "MAX_NEW", 2)
    monkeypatch.setattr(connections, "MAX_WAITING", 3)
    lsof((0, listing(proc(7, *(out_conn(52000 + n, f"203.0.113.{n}:443", fd=900 + n) for n in range(1, 8))))))
    organ = ConnectionOrgan({7: "s"}.get, rng=ListingOrder())

    def named():
        return [int(remote.split(":")[0].split(".")[-1]) for remote in remotes(organ.poll(1))]
    assert named() == [1, 2]                      # 3, 4 and 5 wait; 6 and 7 are only counted
    assert named() == [3, 6]                      # so 6 is still new and takes the new keys' place; else 4 would come
    assert named() == [4, 5]                      # 7 waits behind them now
    assert named() == [7]


def test_a_waiting_key_gone_from_a_good_listing_is_dropped(lsof, monkeypatch):
    monkeypatch.setattr(connections, "MAX_NEW", 1)
    a = out_conn(50000, "198.51.100.1:443", fd=3)
    b = out_conn(50001, "198.51.100.2:443", fd=900)
    d = out_conn(50002, "198.51.100.3:443", fd=4)
    lsof((0, listing(proc(7, a, b))), (0, listing(proc(7, a))), (0, listing(proc(7, a, d, b))))
    organ = ConnectionOrgan({7: "s"}.get, rng=ListingOrder())
    organ.poll(1)
    organ.poll(2)
    assert [e.attrs["remote"] for e in organ.poll(3) if "more" not in e.attrs] == ["198.51.100.3:443"]


def test_a_partly_unreadable_listing_forgets_nothing(lsof):
    listener = tcp("*:8080", "LISTEN", 3)
    accepted = tcp("192.0.2.10:8080->198.51.100.7:50123", fd=4)
    outbound = out_conn(51000, "203.0.113.9:443", fd=5)
    garbled = "pgarbled\ncprog\n" + accepted + outbound
    lsof((0, listing(proc(3, listener, accepted, outbound))), (0, listing(garbled)),
         (0, listing(proc(3, accepted, outbound))))
    organ = ConnectionOrgan({3: "srv"}.get)
    assert len(organ.poll(1)) == 2
    assert failures(organ.poll(2)) == ["lsof output not understood"]
    assert organ.poll(3) == []


def test_a_partly_unreadable_listing_keeps_waiting_keys(lsof, monkeypatch):
    monkeypatch.setattr(connections, "MAX_NEW", 1)
    a = out_conn(50000, "198.51.100.1:443", fd=3)
    b = out_conn(50001, "198.51.100.2:443", fd=900)
    d = out_conn(50002, "198.51.100.3:443", fd=4)
    lsof((0, listing(proc(7, a, b))), (0, listing(proc(7, a), "?odd\n")), (0, listing(proc(7, a, d, b))))
    organ = ConnectionOrgan({7: "s"}.get, rng=ListingOrder())
    organ.poll(1)
    organ.poll(2)
    assert [e.attrs["remote"] for e in organ.poll(3) if "more" not in e.attrs] == ["198.51.100.2:443"]


# --- the inbound set -------------------------------------------------------------------------------------------------

def test_an_inbound_socket_that_went_and_came_back_without_a_listener_is_out(lsof):
    listener = tcp("*:8080", "LISTEN", 3)
    accepted = tcp("192.0.2.10:8080->198.51.100.7:50123", fd=4)
    lsof((0, listing(proc(3, listener, accepted))), (0, listing(proc(3, listener))), (0, listing(proc(3, accepted))))
    organ = ConnectionOrgan({3: "srv"}.get)
    organ.poll(1)
    assert organ.poll(2) == []
    assert summary(organ.poll(3)) == [("connection", "srv", "198.51.100.7:50123", "TCP", "out")]


def test_a_later_outbound_connection_to_a_peer_that_connected_in_is_out(lsof):
    listener = tcp("*:8080", "LISTEN", 3)
    accepted = tcp("192.0.2.10:8080->198.51.100.7:50123", fd=4)
    lsof((0, listing(proc(3, listener, accepted))),
         (0, listing(proc(3, listener, accepted, out_conn(51000, "198.51.100.7:443", fd=5)))))
    organ = ConnectionOrgan({3: "srv"}.get)
    organ.poll(1)
    assert summary(organ.poll(2)) == [("connection", "srv", "198.51.100.7:443", "TCP", "out")]


@pytest.mark.parametrize("lookup", ["none", "raise"])
def test_an_inbound_socket_of_an_unknown_subject_stays_inbound(lsof, lookup):
    listener = tcp("*:8080", "LISTEN", 3)
    accepted = tcp("192.0.2.10:8080->198.51.100.7:50123", fd=4)
    lsof((0, listing(proc(3, listener, accepted))), (0, listing(proc(3, accepted))))
    subjects = {}

    def subject_of(pid):
        if pid not in subjects and lookup == "raise":
            raise RuntimeError("kernel said no")
        return subjects.get(pid)

    organ = ConnectionOrgan(subject_of)
    assert summary(organ.poll(1)) == []
    subjects[3] = "srv"
    assert summary(organ.poll(2)) == [("connection", "srv", "198.51.100.7:50123", "TCP", "in")]


def test_the_inbound_set_holds_only_the_last_good_listing(lsof):
    listener = tcp("*:8080", "LISTEN", 3)
    rounds = [listing(proc(3, listener, *(tcp(f"192.0.2.10:8080->198.51.100.{n}:{40000 + r}", fd=4 + n)
                                          for n in range(20)))) for r in range(3)]
    stale = [tcp(f"192.0.2.10:8080->198.51.100.{n}:{40000 + r}", fd=4 + n) for r in range(3) for n in range(2)]
    lsof(*((0, text) for text in rounds), (0, listing(proc(3, *stale))))
    organ = ConnectionOrgan({3: "srv"}.get)
    for _ in range(3):
        organ.poll(1)
    # without the listener, the sockets of the two earlier listings are no longer inbound: one `out` each;
    # those of the last good listing stay inbound and give nothing new
    assert len([e for e in organ.poll(2) if e.attrs.get("direction") == "out"]) == 4


def test_each_pid_is_judged_against_one_listener_set(lsof, monkeypatch):
    socks = [tcp(f"127.0.0.1:{10000 + n}", "LISTEN", 3 + 2 * n) + tcp(f"192.0.2.10:{10000 + n}->203.0.113.9:443",
                                                                       fd=4 + 2 * n) for n in range(30)]
    lsof((0, listing(proc(3, *socks), proc(4, *socks))))
    seen = {}
    real = connections.direction

    def spy(sock, listeners):
        seen.setdefault(sock.pid, set()).add(id(listeners))
        return real(sock, listeners)

    monkeypatch.setattr(connections, "direction", spy)
    ConnectionOrgan({3: "a", 4: "b"}.get).poll(1)
    assert {pid: len(ids) for pid, ids in seen.items()} == {3: 1, 4: 1}



# --- round 3: the program cannot predict which new keys the cap reports --------------------------------------------

def _renewing(round_: int) -> bytes:
    """50 new decoys, and the real connection under a new key (three remote ports in turn) on a high descriptor."""
    kept = tcp(f"192.0.2.10:{52000 + round_}->203.0.113.200:{443 + round_ % 3}", fd=900)
    return listing(proc(7, *_decoys(round_), kept))


def _named_at(organ, polls: int) -> int | None:
    for n in range(1, polls + 1):
        named = remotes(organ.poll(n))
        assert len(named) <= 50
        if any(remote.startswith("203.0.113.200:") for remote in named):
            return n
    return None


@pytest.mark.parametrize("seed", range(20))
def test_a_renewed_connection_behind_fresh_decoys_is_named_within_a_few_polls(lsof, seed):
    lsof(*((0, _renewing(r)) for r in range(10)))
    assert _named_at(ConnectionOrgan({7: "loud"}.get, rng=random.Random(seed)), 3) is not None


def test_in_listing_order_a_renewed_connection_is_never_named(lsof):
    lsof(*((0, _renewing(r)) for r in range(30)))
    assert _named_at(ConnectionOrgan({7: "loud"}.get, rng=ListingOrder()), 30) is None


def test_the_organ_has_its_own_generator_when_none_is_given(lsof):
    lsof(*((0, _renewing(r)) for r in range(10)))
    assert _named_at(ConnectionOrgan({7: "loud"}.get), 10) is not None


def test_the_random_choice_stays_inside_each_direction(lsof):
    inbound = [tcp(f"192.0.2.10:8080->203.0.113.{n}:40000", fd=4 + n) for n in range(60)]
    outbound = [out_conn(50000 + n, f"198.51.100.{n}:443", fd=200 + n) for n in range(30)]
    for seed in range(10):
        lsof((0, listing(proc(3, tcp("*:8080", "LISTEN", 3), *inbound, *outbound))))
        events = ConnectionOrgan({3: "srv"}.get, rng=random.Random(seed)).poll(1)
        plain = [e.attrs["direction"] for e in events if "more" not in e.attrs]
        assert plain[:30] == ["out"] * 30 and plain[30:] == ["in"] * 20


def test_waiting_keys_go_in_the_order_they_were_left_out(lsof):
    def round_(r):
        current = [udp(f"192.0.2.10:{20000 + r * 100 + n}->198.51.{r % 250}.{n}:53", fd=3 + (r % 2) * 100 + n)
                   for n in range(100)]
        older = [] if r == 0 else [udp(f"192.0.2.10:{20000 + (r - 1) * 100 + n}->198.51.{(r - 1) % 250}.{n}:53",
                                       fd=3 + ((r - 1) % 2) * 100 + n) for n in range(100)]
        return listing(proc(7, *sorted(current + older, key=lambda b: int(b.split("\n")[0][1:])), KEPT))
    lsof(*((0, round_(r)) for r in range(6)))
    organ = ConnectionOrgan({7: "loud"}.get, rng=ListingOrder())
    assert _named_at(organ, 6) == 3


def test_more_is_in_when_only_inbound_keys_were_left_out(lsof):
    inbound = [tcp(f"192.0.2.10:8080->203.0.113.{n}:40000", fd=4 + n) for n in range(60)]
    lsof((0, listing(proc(3, tcp("*:8080", "LISTEN", 3), *inbound, out_conn(51000, "198.51.100.77:443", fd=900)))))
    events = ConnectionOrgan({3: "srv"}.get).poll(1)
    assert [dict(e.attrs) for e in events if "more" in e.attrs] == [
        {"exec": None, "remote": None, "proto": None, "direction": "in", "more": 11}]
    assert "198.51.100.77:443" in [e.attrs["remote"] for e in events]


def test_the_cap_is_per_process_not_per_subject(lsof):
    blocks = [proc(pid, *(out_conn(50000 + n, f"198.51.{pid}.{n}:443", fd=10 + n) for n in range(40)))
              for pid in range(1, 6)]
    lsof((0, listing(*blocks)))
    events = ConnectionOrgan(lambda pid: "one-program").poll(1)
    assert len(events) == 200 and not [e for e in events if "more" in e.attrs]


def test_one_lookup_failure_event_however_many_pids_raised(lsof):
    lsof((0, listing(*(proc(pid, out_conn(51000, f"203.0.113.{pid}:443")) for pid in (7, 8, 9)))))

    def subject_of(pid):
        if pid != 9:
            raise RuntimeError("kernel said no")
        return "s9"

    events = ConnectionOrgan(subject_of).poll(1)
    assert failures(events) == ["subject lookup failed"]
    assert summary(events) == [("connection", "s9", "203.0.113.9:443", "TCP", "out")]


def test_a_partly_unreadable_listing_keeps_this_polls_inbound_judgements(lsof):
    listener = tcp("*:8080", "LISTEN", 3)
    a = tcp("192.0.2.10:8080->198.51.100.7:50123", fd=4)
    b = tcp("192.0.2.10:8080->198.51.100.8:50124", fd=5)
    lsof((0, listing(proc(3, listener, a))), (0, listing(proc(3, listener, a, b), "?odd\n")),
         (0, listing(proc(3, a, b))))
    organ = ConnectionOrgan({3: "srv"}.get)
    organ.poll(1)
    organ.poll(2)
    assert organ.poll(3) == []


def test_the_pid_is_part_of_an_inbound_socket_identity(lsof):
    accepted = tcp("192.0.2.10:8080->198.51.100.7:50123", fd=4)
    lsof((0, listing(proc(3, tcp("*:8080", "LISTEN", 3), accepted))), (0, listing(proc(4, accepted))))
    organ = ConnectionOrgan({3: "srv", 4: "other"}.get)
    organ.poll(1)
    assert summary(organ.poll(2)) == [("connection", "other", "198.51.100.7:50123", "TCP", "out")]


@pytest.mark.parametrize("lookup", ["none", "raise"])
def test_a_waiting_key_keeps_its_place_when_its_pid_has_no_subject_at_one_poll(lsof, lookup):
    lsof(*((0, listing(proc(7, *_decoys(r), KEPT))) for r in range(6)))
    calls = {"n": 0}

    def subject_of(pid):
        calls["n"] += 1
        if calls["n"] % 2 == 0:        # every second poll has no subject
            if lookup == "raise":
                raise RuntimeError("kernel said no")
            return None
        return "loud"

    organ = ConnectionOrgan(subject_of, rng=ListingOrder())
    assert _named_at(organ, 6) == 3


# --- round 4: half of the places are for new keys, so a full waiting line cannot stop the draw ---------------------

def _renewed(round_: int) -> str:
    """The real connection under a new key at every poll (three remote ports in turn), last in the listing."""
    return tcp(f"192.0.2.10:{52000 + round_}->203.0.113.200:{443 + round_ % 3}", fd=900)


def _two_poll_decoys(round_: int, count: int) -> list[str]:
    """`count` new decoys per poll, each open for two polls. The first batch is double: it fills the line at once."""
    batches = [_decoys(r, 2 * count if r == 0 else count) for r in (round_ - 1, round_) if r >= 0]
    return [decoy for batch in batches for decoy in batch]


STEADY = [out_conn(30000 + n, f"203.0.113.{n % 200}:{3000 + n // 200}", fd=300 + n) for n in range(1000)]
FULL_LINES = {                                    # each keeps 25 keys or more waiting
    "50 new decoys per poll, each for two polls": lambda r: _two_poll_decoys(r, 50),
    "60 new decoys per poll, each for two polls": lambda r: _two_poll_decoys(r, 60),
    "1,000 that stay and 49 new decoys per poll": lambda r: STEADY + _decoys(r, 49),       # 50 new keys: they fit alone
}
full_lines = pytest.mark.parametrize("line", FULL_LINES.values(), ids=FULL_LINES)


def _behind(line, since: int, rounds: int) -> list[tuple[int, bytes]]:
    return [(0, listing(proc(7, *line(r), *([_renewed(r)] if r >= since else [])))) for r in range(rounds)]


@full_lines
@pytest.mark.parametrize("since", [0, 1], ids=["there from the start", "there once the line is full"])
def test_a_renewed_connection_behind_a_full_waiting_line_is_named(lsof, line, since):
    answers = _behind(line, since, 20)
    for seed in range(20):
        lsof(*answers)
        assert _named_at(ConnectionOrgan({7: "loud"}.get, rng=random.Random(seed)), 20) is not None, seed


@full_lines
def test_in_listing_order_it_is_never_named_behind_a_full_waiting_line(lsof, line):
    """The control for the test above: the draw is what names it."""
    lsof(*_behind(line, 1, 30))
    assert _named_at(ConnectionOrgan({7: "loud"}.get, rng=ListingOrder()), 30) is None


@pytest.mark.parametrize("seed", range(20))
def test_a_program_that_keeps_the_line_full_cannot_stop_the_draw(lsof, seed):
    """It even knows what was named: it closes just that, keeps what waits, and opens 50 new decoys before every
    poll. 50 keys or more wait at every poll, and still the renewed connection is named."""
    fake = lsof((0, b""))
    organ = ConnectionOrgan({7: "loud"}.get, rng=random.Random(seed))
    decoys = {f"198.51.100.{n}:999": out_conn(20000 + n, f"198.51.100.{n}:999", fd=3 + n) for n in range(100)}
    for r in range(20):
        real = [_renewed(r)] if r else []         # it comes once the line is full
        fake.answers = [(0, listing(proc(7, *decoys.values(), *real)))]
        named = remotes(organ.poll(r))
        assert len(named) == 50
        if any(remote.startswith("203.0.113.200:") for remote in named):
            return
        for remote in named:
            del decoys[remote]
        assert len(decoys) >= 50
        decoys.update((f"198.51.100.{n}:{1000 + r}", out_conn(21000 + n, f"198.51.100.{n}:{1000 + r}", fd=200 + n))
                      for n in range(50))
    pytest.fail("not named in 20 polls")


@pytest.mark.parametrize("seed", range(20))
def test_a_connection_that_stays_is_named_by_the_second_poll_whatever_is_drawn(lsof, seed):
    lsof(*((0, listing(proc(7, *_decoys(r, 200), KEPT))) for r in range(2)))
    assert _named_at(ConnectionOrgan({7: "loud"}.get, rng=random.Random(seed)), 2) is not None


def test_a_new_outbound_connection_does_not_wait_behind_waiting_inbound_peers(lsof):
    peers = [tcp(f"192.0.2.10:8080->203.0.113.{n}:40000", fd=4 + n) for n in range(200)]
    listener = tcp("*:8080", "LISTEN", 3)
    lsof((0, listing(proc(3, listener, *peers))),
         (0, listing(proc(3, listener, *peers, out_conn(51000, "198.51.100.77:443", fd=900)))))
    organ = ConnectionOrgan({3: "srv"}.get)
    organ.poll(1)
    assert "198.51.100.77:443" in remotes(organ.poll(2))


@pytest.mark.parametrize("waiting,outbound,named", [(0, 49, True), (0, 50, False), (25, 24, True), (25, 25, False)])
def test_a_new_inbound_connection_gets_the_places_the_new_outbound_ones_leave(lsof, waiting, outbound, named):
    """The limit in the docstring: behind how many a program keeps a connection unnamed that it makes look inbound."""
    steady = [out_conn(40000 + n, f"203.0.113.{n}:2000", fd=3 + n) for n in range(50 + waiting)]
    looks_inbound = [tcp("*:52000", "LISTEN", 900), tcp("192.0.2.10:52000->203.0.113.200:443", fd=901)]
    lsof((0, listing(proc(7, *steady))), (0, listing(proc(7, *steady, *_decoys(1, outbound), *looks_inbound))))
    organ = ConnectionOrgan({7: "loud"}.get)
    organ.poll(1)                                 # names 50 of the steady ones: `waiting` wait
    second = organ.poll(2)
    assert ("203.0.113.200:443" in remotes(second)) == named
    more = [(e.attrs["more"], e.attrs["direction"]) for e in second if "more" in e.attrs]
    assert more == ([] if named else [(1, "in")])


KEYS = st.frozensets(st.integers(0, 14))


@given(st.lists(st.tuples(KEYS, KEYS), min_size=1, max_size=7), st.integers(0, 2 ** 32))
@example([(frozenset(), frozenset(range(12))), (frozenset(), frozenset(range(15)))], 0)           # inbound only
@example([(frozenset(range(12)), frozenset()), (frozenset(range(12)), frozenset(range(4)))], 0)   # beside 6 that wait
def test_the_cap_and_both_shares_hold_for_any_mix_of_connections(rounds, seed):
    """Six places, and any outbound and inbound connections at each poll: what has to hold whatever the program does."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(connections, "MAX_NEW", 6)
        fake = FakeLsof((0, b""))
        patch.setattr(safety, "run_tool", fake)
        organ = ConnectionOrgan({3: "srv"}.get, rng=random.Random(seed))
        done: set[str] = set()
        line: list[set[str]] = []                 # what waits, one set for each poll that left it out, oldest first
        for n, (outs, ins) in enumerate(rounds):
            out_keys = {f"198.51.100.{k}:443" for k in outs}
            fake.answers = [(0, listing(proc(3, tcp("*:8080", "LISTEN", 3),
                                             *(tcp(f"{HOST}:8080->203.0.113.{k}:40000") for k in sorted(ins)),
                                             *(out_conn(51000 + k, f"198.51.100.{k}:443") for k in sorted(outs)))))]
            events = organ.poll(n)
            named = set(remotes(events))
            found = (out_keys | {f"203.0.113.{k}:40000" for k in ins}) - done
            line = [left & found for left in line]        # what is gone from the listing has lost its place
            waiting = set().union(*line)
            new = found - waiting
            assert named <= found and len(named) == len(remotes(events)) == min(6, len(found))
            assert len(named & new) >= min(3, len(new))
            assert len(named & waiting) >= min(3, len(waiting))
            for earlier, later in itertools.combinations(line, 2):
                assert not named & later or earlier <= named
            assert not named & (new - out_keys) or new & out_keys <= named
            rest = found - named
            assert [(e.attrs["more"], e.attrs["direction"]) for e in events if "more" in e.attrs] == (
                [(len(rest), "out" if rest & out_keys else "in")] if rest else [])
            done |= named
            line = [left - named for left in line] + [new - named]


# the rules of the earlier rounds that no test pinned

def _many(count: int, port: int = 443) -> list[str]:
    return [out_conn(20000 + n, f"198.51.100.{n}:{port}", fd=3 + n) for n in range(count)]


def test_two_organs_with_their_own_generators_choose_differently(lsof):
    lsof((0, listing(proc(7, *_many(250)))))
    first, second = (set(remotes(ConnectionOrgan({7: "s"}.get).poll(1))) for _ in range(2))
    assert len(first) == len(second) == 50
    assert first != second                        # the same 50 of 250 twice: one chance in 10 ** 53


def test_the_default_generator_draws_from_the_system(lsof, monkeypatch):
    drawn = []

    class Spy(random.SystemRandom):
        def shuffle(self, items):
            drawn.append(len(items))
            super().shuffle(items)

    monkeypatch.setattr(random, "SystemRandom", Spy)
    lsof((0, listing(proc(7, *_many(60)))))
    ConnectionOrgan({7: "s"}.get).poll(1)
    assert 60 in drawn
    drawn.clear()
    ConnectionOrgan({7: "s"}.get, rng=random.Random(1)).poll(1)
    assert drawn == []                            # a given generator is the one that is used


def test_new_inbound_keys_are_drawn_too(lsof):
    peers = [f"203.0.113.{n}:40000" for n in range(60)]
    lsof((0, listing(proc(3, tcp("*:8080", "LISTEN", 3),
                          *(tcp(f"192.0.2.10:8080->{peer}", fd=4 + n) for n, peer in enumerate(peers))))))
    for seed in range(10):
        named = remotes(ConnectionOrgan({3: "srv"}.get, rng=random.Random(seed)).poll(1))
        assert len(named) == 50 and set(named) != set(peers[:50]), seed


def test_new_keys_are_drawn_also_when_they_alone_fit_under_the_cap(lsof):
    late = [f"203.0.113.{n}:443" for n in range(40)]
    new = [out_conn(30000 + n, remote, fd=300 + n) for n, remote in enumerate(late)]
    for seed in range(10):
        lsof((0, listing(proc(7, *_many(90)))), (0, listing(proc(7, *_many(90), *new))))
        organ = ConnectionOrgan({7: "s"}.get, rng=random.Random(seed))
        organ.poll(1)                             # 40 wait
        named = [remote for remote in remotes(organ.poll(2)) if remote in late]
        assert len(named) == 25 and set(named) != set(late[:25]), seed


@pytest.mark.parametrize("seed", range(10))
def test_waiting_keys_are_not_drawn(lsof, seed):
    early, late = _many(110, 1000), _many(100, 1001)
    lsof((0, listing(proc(7, *early))), (0, listing(proc(7, *early, *late))))
    organ = ConnectionOrgan({7: "s"}.get, rng=random.Random(seed))
    organ.poll(1)                                 # 60 of the early ones wait
    organ.poll(2)                                 # 25 of them are named, 35 still wait, and 75 late ones behind them
    third = [remote.split(":")[1] for remote in remotes(organ.poll(3))]
    assert third == ["1000"] * 35 + ["1001"] * 15


def test_a_waiting_key_is_dropped_when_its_process_is_gone(lsof, monkeypatch):
    monkeypatch.setattr(connections, "MAX_NEW", 2)
    three = listing(proc(7, *_many(3)))
    lsof((0, three), (0, listing(proc(9, out_conn(51000, "203.0.113.9:443")))), (0, three))
    organ = ConnectionOrgan({7: "s", 9: "other"}.get, rng=ListingOrder())
    assert remotes(organ.poll(1)) == ["198.51.100.0:443", "198.51.100.1:443"]            # the third one waits
    organ.poll(2)
    assert remotes(organ.poll(3)) == ["198.51.100.0:443", "198.51.100.1:443"]            # it waits no longer


@pytest.mark.parametrize("lookup", ["none", "raise"])
def test_a_process_without_a_subject_keeps_no_other_process_key_waiting(lsof, monkeypatch, lookup):
    monkeypatch.setattr(connections, "MAX_NEW", 2)
    first, second, gone, *later = _many(5)
    unknown = proc(8, out_conn(51000, "203.0.113.9:443"))
    lsof((0, listing(proc(7, first, second, gone))), (0, listing(proc(7, first, second), unknown)),
         (0, listing(proc(7, first, second, *later, gone))))

    def subject_of(pid):
        if pid == 8 and lookup == "raise":
            raise RuntimeError("kernel said no")
        return {7: "s"}.get(pid)

    organ = ConnectionOrgan(subject_of, rng=ListingOrder())
    organ.poll(1)                                 # `gone` waits, and is missing from the next good listing
    organ.poll(2)
    assert remotes(organ.poll(3)) == ["198.51.100.3:443", "198.51.100.4:443"]


# the inbound set is bounded

def _peers(*numbers: int) -> list[str]:
    return [tcp(f"192.0.2.10:8080->203.0.113.{n}:40000", fd=4 + n) for n in numbers]


def _left_out(events) -> list[int]:
    return [e.attrs["more"] for e in events if e.kind == "organ_failure" and e.attrs["why"] == "inbound memory full"]


def test_a_full_inbound_set_adds_nothing_and_counts_what_it_left_out(lsof, monkeypatch):
    assert connections.MAX_INBOUND == 20_000
    monkeypatch.setattr(connections, "MAX_INBOUND", 3)
    listener = tcp("*:8080", "LISTEN", 3)
    lsof((0, listing(proc(3, listener, *_peers(0, 1)))),
         (0, listing(proc(3, listener, *_peers(2, 3, 4, 5)), "?odd\n")),      # not complete: 0 and 1 are not forgotten
         (0, listing(proc(3, listener, *_peers(2, 3, 4, 5)), "?odd\n")),
         (0, listing(proc(3, *_peers(0, 1, 2, 3, 4, 5)))))                     # the listener is gone
    organ = ConnectionOrgan({3: "srv"}.get)
    assert _left_out(organ.poll(1)) == []
    second = organ.poll(2)
    assert _left_out(second) == [3]               # 2 took the last place
    assert failures(second) == ["inbound memory full", "lsof output not understood"]
    assert {e.subject for e in second if e.kind == "organ_failure"} == {"organ:connections"}
    assert _left_out(organ.poll(3)) == [3]        # counted at every poll, not added up
    assert summary(organ.poll(4)) == [("connection", "srv", f"203.0.113.{n}:40000", "TCP", "out") for n in (3, 4, 5)]


def test_a_full_inbound_set_drops_nothing_it_knows(lsof, monkeypatch):
    monkeypatch.setattr(connections, "MAX_INBOUND", 2)
    listener = tcp("*:8080", "LISTEN", 3)
    lsof((0, listing(proc(3, listener, *_peers(8, 9)))),
         (0, listing(proc(3, listener, *_peers(1, 2, 8, 9)))),                 # a good listing, the new ones first
         (0, listing(proc(3, *_peers(1, 2, 8, 9)))))
    organ = ConnectionOrgan({3: "srv"}.get)
    first = organ.poll(1)
    assert _left_out(first) == [] and failures(first) == []                    # exactly full is not too full
    second = organ.poll(2)
    assert _left_out(second) == [2] and failures(second) == ["inbound memory full"]
    assert summary(organ.poll(3)) == [("connection", "srv", f"203.0.113.{n}:40000", "TCP", "out") for n in (1, 2)]


def test_a_good_listing_makes_room_in_the_inbound_set(lsof, monkeypatch):
    monkeypatch.setattr(connections, "MAX_INBOUND", 2)
    listener = tcp("*:8080", "LISTEN", 3)
    lsof((0, listing(proc(3, listener, *_peers(1, 2)))), (0, listing(proc(3, listener, *_peers(3, 4)))),
         (0, listing(proc(3, *_peers(3, 4)))))
    organ = ConnectionOrgan({3: "srv"}.get)
    assert [_left_out(organ.poll(n)) for n in (1, 2)] == [[], []]
    assert organ.poll(3) == []                    # 3 and 4 took the places of 1 and 2, and stay inbound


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
    """Start children that end when their input closes. They are closed newest first, so a client lets go of `nc`
    before `nc` is asked to end; each is waited for, and killed after 5 s, also when the test fails."""
    started = []

    def start(argv):
        child = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        started.append(child)
        return child

    yield start
    for child in reversed(started):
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
    return child.stdout.readline().decode("utf-8", "backslashreplace").strip()


def _free_port(address: str) -> int:
    with socket.socket() as probe:
        probe.bind((address, 0))
        return probe.getsockname()[1]


def _listens(pid: int, port: int) -> bool:
    code, out = safety.run_tool("lsof", LSOF_ARGS, env={"LC_ALL": "C"}, timeout=5)
    sockets = connections.parse_lsof(out.decode("utf-8", "backslashreplace")) if code == 0 else []
    return any(s.pid == pid and s.listening and s.local_port == port for s in sockets)


def _serve(address, children):
    # The server is Apple's own nc: the application firewall, when on, holds `accept` for an unsigned listener.
    port = _free_port(address)
    server = children(["/usr/bin/nc", "-l", address, str(port)])
    wait_for(lambda: _listens(server.pid, port), timeout=10.0)
    return server, port


def _watch(organ, subjects):
    seen, failed = [], []

    def all_seen():
        events = organ.poll(1)
        seen.extend(e for e in events if e.kind == "connection")
        failed.extend(failures(events))
        return {e.subject for e in seen} >= subjects

    wait_for(all_seen, timeout=10.0)
    return seen, failed


@pytest.fixture
def address(tmp_path, monkeypatch):
    found = _host_address()
    if found is None:
        pytest.skip("this host has no non-loopback IPv4 address")
    monkeypatch.setenv("HOME", str(tmp_path))
    return found


@macos
def test_a_real_client_and_server(address, children):
    server, port = _serve(address, children)
    client = children([sys.executable, "-c", CLIENT, address, str(port)])
    client_port = int(_line(client))
    organ = ConnectionOrgan({server.pid: "test:server", client.pid: "test:client"}.get)
    seen, failed = _watch(organ, {"test:server", "test:client"})
    assert summary(seen) == sorted([
        ("connection", "test:client", f"{address}:{port}", "TCP", "out"),
        ("connection", "test:server", f"{address}:{client_port}", "TCP", "in"),
    ])
    assert failed == []


C_CLIENT = r"""
#include <arpa/inet.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/socket.h>
int main(int argc, char **argv) {
    int s = socket(AF_INET, SOCK_STREAM, 0);
    struct sockaddr_in a = {0};
    a.sin_family = AF_INET;
    a.sin_port = htons(atoi(argv[2]));
    inet_pton(AF_INET, argv[1], &a.sin_addr);
    if (connect(s, (struct sockaddr *)&a, sizeof a)) return 1;
    socklen_t n = sizeof a;
    getsockname(s, (struct sockaddr *)&a, &n);
    printf("%d\n", ntohs(a.sin_port));
    fflush(stdout);
    char b;
    while (read(0, &b, 1) > 0) {}
    return 0;
}
"""


@macos
def test_a_program_named_with_a_line_separator_keeps_its_connection(address, children, tmp_path, monkeypatch):
    monkeypatch.setenv("LANG", "en_US.UTF-8")
    monkeypatch.setenv("LC_ALL", "en_US.UTF-8")
    server, port = _serve(address, children)
    client_exe = compile_c(tmp_path, f"x\u2028p{server.pid}", C_CLIENT)
    client = children([str(client_exe), address, str(port)])
    client_port = int(_line(client))
    organ = ConnectionOrgan({server.pid: "test:server", client.pid: "test:client"}.get)
    seen, failed = _watch(organ, {"test:server", "test:client"})
    assert summary(seen) == sorted([
        ("connection", "test:client", f"{address}:{port}", "TCP", "out"),
        ("connection", "test:server", f"{address}:{client_port}", "TCP", "in"),
    ])
    assert failed == []
