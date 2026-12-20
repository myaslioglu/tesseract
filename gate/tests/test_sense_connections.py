import selectors
import socket
import subprocess
import sys
from pathlib import Path

import pytest
from hypothesis import given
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


SEPARATORS = [" ", " ", "\u0085", "\x0b", "\x0c", "\x1c", "\x1d", "\x1e", "\r"]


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
                         "n[:5->[::2]:", "n1.2.3.4:5->[zz]:", "TST=", "c\udcff", " ", "٣", "->", ":", "*",
                         "[", "]", "\n"])
DIGITS = st.integers(0, 6000).map(lambda n: "9" * n)


@given(st.lists(st.one_of(PARTS, DIGITS), max_size=40))
def test_parse_lsof_never_raises_on_near_misses(parts):
    result = connections.read_lsof("".join(parts))
    for sock in result.sockets:
        assert sock.pid < 10 ** 7
        assert sock.local_port is None or 0 <= sock.local_port <= 65535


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
    assert all(set(e.attrs) == {"remote", "proto", "direction"} for e in events if e.kind == "connection")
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
    organ = ConnectionOrgan({7: "busy", 8: "calm"}.get)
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
                {"remote": None, "proto": None, "direction": "out", "more": left}]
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
              for pid in range(1, 501)]
    lsof((0, listing(*blocks)))
    organ = ConnectionOrgan(lambda pid: f"s{pid}")
    assert len(organ.poll(1)) == 25_000
    assert len(organ._memory) == 20_000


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
    assert summary(organ.poll(1)) == [("connection", "s7", "203.0.113.9:443", "TCP", "out")]
    broken.clear()
    assert summary(organ.poll(2)) == [("connection", "s8", "203.0.113.8:443", "TCP", "out")]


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
    client_exe = compile_c(tmp_path, f"x p{server.pid}", C_CLIENT)
    client = children([str(client_exe), address, str(port)])
    client_port = int(_line(client))
    organ = ConnectionOrgan({server.pid: "test:server", client.pid: "test:client"}.get)
    seen, failed = _watch(organ, {"test:server", "test:client"})
    assert summary(seen) == sorted([
        ("connection", "test:client", f"{address}:{port}", "TCP", "out"),
        ("connection", "test:server", f"{address}:{client_port}", "TCP", "in"),
    ])
    assert failed == []
