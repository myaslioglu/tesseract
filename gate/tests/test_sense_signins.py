"""The sign-in organ: `last` in the C locale and UTC, each sign-in reported once, across restarts, failures kept apart."""

import hashlib
import sys
import unicodedata
from pathlib import Path

import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from tesseract_gate.sense import evidence, rules, safety
from tesseract_gate.sense.organs import signins
from tesseract_gate.sense.organs.signins import SignIn

FIXTURE = Path(__file__).parent / "sense_fixtures" / "last_c_locale.txt"
TOOL_ENV = {"LC_ALL": "C", "TZ": "UTC", "PATH": "/usr/bin:/bin"}
STILL = "  still logged in"


def line(user, tty, host, when, tail=STILL):
    """One line as the tool prints it: `%-10s %-8s %-22.22s` and the start time."""
    return f"{user:<10} {tty:<8} {host[:22]:<22} {when} {tail}".rstrip() + "\n"


OPEN = line("alice", "ttys003", "192.0.2.17", "Mon Dec 21 09:14") + line("alice", "console", "", "Mon Dec 21 08:02")
ENDED = (line("alice", "ttys003", "192.0.2.17", "Mon Dec 21 09:14", "- 10:00  (00:46)")
         + line("alice", "console", "", "Mon Dec 21 08:02"))
LATER = line("bob", "ttys001", "host7.example.net", "Mon Dec 21 11:00") + line("alice", "console", "", "Mon Dec 21 08:02")


class FakeLast:
    """Stands in for safety.run_tool: hands out the queued (code, text) answers and records each call."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls = []

    def __call__(self, name, args, *, env=None, timeout=20):
        self.calls.append((name, list(args), env))
        code, text = self.answers.pop(0)
        return code, text.encode("utf-8") if isinstance(text, str) else text


def _fake(monkeypatch, *answers) -> FakeLast:
    fake = FakeLast(*answers)
    monkeypatch.setattr(safety, "run_tool", fake)
    return fake


def _signins(events):
    return sorted((e.subject, e.attrs["tty"], e.attrs["when"]) for e in events if e.kind == "signin")


def _failures(events):
    return [e.attrs["why"] for e in events if e.kind == "organ_failure" and e.subject == "organ:signins"]


def test_parse_last_c_locale_fixture():
    assert signins.parse_last(FIXTURE.read_text(encoding="utf-8")) == [
        SignIn("alice", "ttys003", "192.0.2.17", "Mon Dec 21 09:14"),
        SignIn("alice", "console", "(local)", "Mon Dec 21 08:02"),
        SignIn("bob", "ttys001", "host7.example.net", "Sun Dec 20 22:40"),
        SignIn("alice", "console", "(local)", "Sat Dec 19 07:55"),
        SignIn("carol", "ttys002", "198.51.100.4", "Fri Dec 18 13:00"),
        SignIn("dave", "console", "(local)", "Thu Dec  3 09:00"),
        SignIn("maintenance-01", "ttys004", "(local)", "Thu Dec  3 10:00"),
        SignIn("eve", "ttys005", "203.0.113.250", "Wed Dec  2 23:59"),
    ]
    assert signins.read_last(FIXTURE.read_text(encoding="utf-8"))[1] == 0


def test_a_line_is_reported_once(monkeypatch):
    _fake(monkeypatch, (0, OPEN), (0, OPEN))
    organ = signins.SigninOrgan({})
    first = organ.poll(100)
    assert _signins(first) == [("signin:alice@(local)", "console", "Mon Dec 21 08:02"),
                               ("signin:alice@192.0.2.17", "ttys003", "Mon Dec 21 09:14")]
    assert len(first) == 2 and all(e.ts == 100 for e in first)
    assert organ.poll(200) == []


def test_one_signin_listed_twice_is_one_event(monkeypatch):
    twice = line("alice", "ttys003", "192.0.2.17", "Mon Dec 21 09:14")
    _fake(monkeypatch, (0, twice + twice))
    organ = signins.SigninOrgan({})
    assert len(organ.poll(100)) == 1
    assert len(organ.snapshot()) == 1


BASE = ("alice", "ttys003", "192.0.2.17", "Mon Dec 21 09:14")


@pytest.mark.parametrize("part,value", [(0, "alicf"), (1, "ttys004"), (2, "192.0.2.18"), (3, "Mon Dec 21 09:15")])
def test_each_part_of_the_key_counts(monkeypatch, part, value):
    other = list(BASE)
    other[part] = value
    _fake(monkeypatch, (0, line(*BASE)), (0, line(*BASE)), (0, line(*BASE) + line(*other)))
    alone = signins.SigninOrgan({})
    alone.poll(100)
    organ = signins.SigninOrgan({})
    organ.poll(100)
    events = organ.poll(200)
    assert len(events) == 1 and events[0].kind == "signin"
    assert (events[0].subject, events[0].attrs["tty"], events[0].attrs["when"]) == (
        f"signin:{other[0]}@{other[2]}", other[1], other[3])
    assert len(organ.snapshot()) == 2 and set(alone.snapshot()) < set(organ.snapshot())


def test_a_host_named_local_is_not_the_empty_column():
    named, empty = signins.parse_last(line("alice", "ttys003", "local", "Mon Dec 21 09:14")
                                      + line("alice", "ttys003", "", "Mon Dec 21 09:14"))
    assert (named.source, empty.source) == ("local", "(local)")
    assert signins.key(named) != signins.key(empty)


def test_a_host_with_a_space_is_read_from_its_column():
    assert signins.read_last(line("alice", "ttys003", "my host", "Mon Dec 21 09:14")) == (
        [SignIn("alice", "ttys003", "my host", "Mon Dec 21 09:14")], 0)


# --- a host that cannot be read: still a sign-in, from a source of its own ------------------------------------------

def _printed(host: bytes, when: str = "Mon Dec 21 13:00") -> bytes:
    """A line of mallory's as the tool prints it: the host cut at 22 bytes and padded to 22 bytes."""
    return b"mallory    ttys009  " + host[:22].ljust(22) + f" {when}   still logged in\n".encode()


def _marker(host: bytes) -> str:
    return f"(unreadable {hashlib.sha256(host).hexdigest()[:8]})"


UNREADABLE_HOSTS = {
    "an at sign": b"me@host.example", "nothing but an at sign": b"@", "x@(local)": b"x@(local)",
    "@(local)": b"@(local)", "(local) itself": b"(local)", "(local) behind a blank": b" (local)",
    "the marker of another such host": _marker(b"@").encode(), "a marker without its end": b"(unreadable",
    "a tab": b"my\thost", "nothing but a tab": b"\t", "a carriage return": b"a\rb", "U+0085": "my\x85host".encode(),
    "a no-break space": "my\xa0host".encode(), "U+2028": "my\u2028host".encode(),
    "nothing but U+3000": "\u3000".encode(), "an escape": b"\x1b[2K(local)", "NUL": b"a\0b", "BEL": b"a\x07b",
    "DEL": b"a\x7fb", "U+009B": "\x9b2K".encode(),
    # a newline splits the tool's line: the halves belong together
    "a newline": b"my\nhost", "a newline first": b"\nhost", "a newline last": b"x" * 21 + b"\n",
    "nothing but newlines": b"\n" * 22, "a newline and a line that is passed over": b"\nreboot time",
    "a newline and the end of the listing": b"\n\nwtmp begins", "a newline and a sign-in": b"\nalice      console",
}


@pytest.mark.parametrize("host", UNREADABLE_HOSTS.values(), ids=UNREADABLE_HOSTS)
def test_a_signin_from_a_host_that_cannot_be_read_is_a_signin(monkeypatch, host):
    listing = _printed(host) + OPEN.encode()
    _fake(monkeypatch, (0, OPEN), (0, listing), (0, listing), (0, listing))
    organ = signins.SigninOrgan({})
    organ.poll(100)
    (event,) = organ.poll(200)                             # one sign-in, and no failure
    assert (event.kind, event.subject) == ("signin", f"signin:mallory@{_marker(host)}")
    assert dict(event.attrs) == {"tty": "ttys009", "when": "Mon Dec 21 13:00"}
    assert organ.poll(300) == []
    assert signins.SigninOrgan(organ.snapshot()).poll(400) == []


def test_each_unreadable_host_is_a_new_source_to_the_engine_once(monkeypatch):
    hosts = list(UNREADABLE_HOSTS.values())
    first = b"".join(_printed(host) for host in hosts)
    again = b"".join(_printed(host, "Mon Dec 21 14:30") for host in hosts)
    _fake(monkeypatch, (0, first), (0, again + first))
    organ, engine = signins.SigninOrgan({}), evidence.Engine(rules.load(None))
    alerts = {event.subject: engine.apply(event).verdicts for event in organ.poll(100)}
    assert set(alerts) == {f"signin:mallory@{_marker(host)}" for host in hosts} and len(alerts) == len(hosts)
    assert all([v.facts for v in verdicts] == [("new_signin_source",)] for verdicts in alerts.values())
    second = organ.poll(200)                               # the same hosts an hour later: each sign-in is told,
    assert {event.subject for event in second} == set(alerts) and len(second) == len(hosts)
    assert [engine.apply(event).verdicts for event in second] == [()] * len(hosts)       # and none is a new source


def test_an_at_sign_in_the_user_leaves_the_empty_host_local():
    (signin,), unreadable = signins.read_last(line("a@b", "ttys009", "", "Mon Dec 21 13:00"))
    assert (signin.user, signin.source, unreadable) == ("a@b", "(local)", 0)


_HOST_PIECES = st.sampled_from(["(local)", "@", " ", "x", "(", ")", "\t", "\n", "\x1b", "\u2028", "\xa0", "\udcff",
                                "192.0.2.17", "time"])


@given(st.lists(_HOST_PIECES, max_size=6).map("".join) | st.text(max_size=22))
@example("time")                                           # no `<word> time` line of the tool's: it is passed over
def test_every_host_gives_one_signin_and_only_an_empty_column_is_local(host):
    column = host.encode("utf-8", "surrogatepass")[:22]
    listing = OPEN.encode() + _printed(column) + LATER.encode()
    found, not_understood = signins.read_last(listing.decode("utf-8", "surrogateescape"))
    assert not_understood == 0 and found[:2] + found[3:] == signins.parse_last(OPEN + LATER)   # no other line changes
    signin = found[2]
    assert (signin.user, signin.tty, signin.when) == ("mallory", "ttys009", "Mon Dec 21 13:00")
    text = column.strip(b" ").decode("utf-8", "backslashreplace")
    odd = "@" in text or text == "(local)" or text.startswith("(unreadable") or any(
        unicodedata.category(c) == "Cc" or c.isspace() and c != " " for c in text)
    assert signin.source == ("(local)" if not text else _marker(column.rstrip(b" ")) if odd else text)
    assert "@" not in signin.source               # so a subject splits at its last "@" into the user and the source


@pytest.mark.parametrize("space", ["\t", "\x0b", "\x0c", "\r", "\x1c", "\x85", "\xa0", "\u2028", "\u3000"],
                         ids=lambda c: f"U+{ord(c):04X}")
def test_white_space_other_than_a_blank_makes_the_host_unreadable(space):
    def source(host: str) -> str:
        (signin,), unreadable = signins.read_last(_printed(host.encode()).decode())
        assert unreadable == 0
        return signin.source
    assert source(f"my{space}host") == _marker(f"my{space}host".encode())
    assert source("my host") == "my host"


def test_the_end_of_a_session_is_not_a_second_signin(monkeypatch):
    _fake(monkeypatch, (0, OPEN), (0, ENDED))
    organ = signins.SigninOrgan({})
    assert len(organ.poll(100)) == 2
    assert organ.poll(200) == []


def test_a_line_seen_before_a_restart_is_not_reported_again(monkeypatch):
    _fake(monkeypatch, (0, OPEN), (0, ENDED + line("carol", "ttys002", "198.51.100.4", "Mon Dec 21 12:00")))
    before = signins.SigninOrgan({})
    assert len(before.poll(100)) == 2
    after = signins.SigninOrgan(before.snapshot())
    assert _signins(after.poll(200)) == [("signin:carol@198.51.100.4", "ttys002", "Mon Dec 21 12:00")]


def test_the_memory_holds_only_the_listing(monkeypatch):
    _fake(monkeypatch, (0, OPEN), (0, LATER))
    organ = signins.SigninOrgan({})
    organ.poll(100)
    assert len(organ.snapshot()) == 2
    assert _signins(organ.poll(200)) == [("signin:bob@host7.example.net", "ttys001", "Mon Dec 21 11:00")]
    expected = signins.SigninOrgan({})
    _fake(monkeypatch, (0, LATER))
    expected.poll(300)
    assert organ.snapshot() == expected.snapshot()


def test_last_runs_in_the_c_locale_and_utc(monkeypatch):
    fake = _fake(monkeypatch, (0, OPEN))
    signins.SigninOrgan({}).poll(100)
    assert fake.calls == [("last", ["-n", "200"], TOOL_ENV)]


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS organ")
def test_real_last_is_the_same_under_a_day_first_locale(monkeypatch):
    def listed():
        code, out = safety.run_tool("last", ["-n", "200"], env=TOOL_ENV)
        assert code == 0
        return {signins.key(s) for s in signins.parse_last(out.decode("utf-8", "surrogateescape"))}

    monkeypatch.setenv("LANG", "tr_TR.UTF-8")
    monkeypatch.setenv("LC_ALL", "tr_TR.UTF-8")
    monkeypatch.setenv("TZ", "Asia/Tokyo")
    for _ in range(3):                    # a sign-in between two runs of the tool moves the window: try again
        before = listed()
        if not before:
            pytest.skip("this machine has recorded no sign-in")
        organ = signins.SigninOrgan({})
        events = organ.poll(100)
        after = listed()
        # compared by count and by key only, so a failure prints no name from this machine
        if set(organ.snapshot()) in (before, after):
            assert len([e for e in events if e.kind == "signin"]) == len(organ.snapshot())
            return
    pytest.fail("the organ's listing matched neither run of the tool in the C locale and UTC, three times")


@pytest.mark.parametrize("code,why", [(1, "last exited with status 1"), (-1, "last gave no answer"),
                                      (-9, "last was stopped by signal 9")])
def test_last_failure_is_an_organ_failure_event(monkeypatch, code, why):
    leak = line("mallory", "ttys009", "secret.example.net", "Mon Dec 21 13:00")
    _fake(monkeypatch, (0, OPEN), (code, leak), (0, OPEN))
    organ = signins.SigninOrgan({})
    organ.poll(100)
    known = organ.snapshot()
    failed = organ.poll(200)
    assert [(e.kind, e.subject) for e in failed] == [("organ_failure", "organ:signins")]
    assert dict(failed[0].attrs) == {"why": why}
    assert organ.snapshot() == known
    assert organ.poll(300) == []


def test_an_empty_answer_is_no_answer(monkeypatch):
    _fake(monkeypatch, (0, OPEN), (0, ""), (0, OPEN))
    organ = signins.SigninOrgan({})
    organ.poll(100)
    known = organ.snapshot()
    assert _failures(organ.poll(200)) == ["last gave no answer"]
    assert organ.snapshot() == known
    assert organ.poll(300) == []


DAY_FIRST = "alice      ttys003  192.0.2.17             Pzt 21 Ara 09:14   still logged in\n"


def test_lines_that_cannot_be_read_are_a_failure(monkeypatch):
    _fake(monkeypatch, (0, OPEN), (0, OPEN + DAY_FIRST + line("bob", "ttys001", "", "Mon Dec 21 11:00")))
    organ = signins.SigninOrgan({})
    organ.poll(100)
    events = organ.poll(200)
    assert _signins(events) == [("signin:bob@(local)", "ttys001", "Mon Dec 21 11:00")]
    assert _failures(events) == ["last output not understood"]
    assert len(events) == 2


def test_output_with_nothing_readable_forgets_nothing(monkeypatch):
    _fake(monkeypatch, (0, OPEN), (0, DAY_FIRST * 5), (0, "garbage\n\x00\n"), (0, OPEN))
    organ = signins.SigninOrgan({})
    organ.poll(100)
    known = organ.snapshot()
    for ts in (200, 300):
        events = organ.poll(ts)
        assert [(e.kind, e.attrs["why"]) for e in events] == [("organ_failure", "last output not understood")]
        assert organ.snapshot() == known
    assert organ.poll(400) == []


def _many(count, minute0=0):
    return "".join(line("user%d" % (i % 7), "ttys%03d" % (i % 50), "192.0.2.%d" % (i % 250),
                        "Sun Dec 20 %02d:%02d" % (((minute0 + i) // 60) % 24, (minute0 + i) % 60))
                   for i in range(count))


def test_a_full_listing_with_nothing_remembered_may_have_missed_signins(monkeypatch):
    _fake(monkeypatch, (0, OPEN), (0, _many(200)))
    organ = signins.SigninOrgan({})
    organ.poll(100)
    events = organ.poll(200)
    assert len(_signins(events)) == 200
    assert _failures(events) == ["sign-ins may have been missed"]


def test_full_counts_the_lines_printed_not_the_signins_read(monkeypatch):
    reboots = "reboot time                                Sun Dec 20 08:00\n" * 50
    _fake(monkeypatch, (0, OPEN), (0, _many(150) + reboots))
    organ = signins.SigninOrgan({})
    organ.poll(100)
    assert _failures(organ.poll(200)) == ["sign-ins may have been missed"]


@pytest.mark.parametrize("listing", [OPEN + _many(198), _many(199)], ids=["full, overlapping", "not full"])
def test_no_overlap_alarm_without_cause(monkeypatch, listing):
    _fake(monkeypatch, (0, OPEN), (0, listing))
    organ = signins.SigninOrgan({})
    organ.poll(100)
    assert _failures(organ.poll(200)) == []


def test_nothing_remembered_is_no_overlap_alarm(monkeypatch):
    _fake(monkeypatch, (0, _many(200)))
    assert _failures(signins.SigninOrgan({}).poll(100)) == []


def test_undecodable_output_is_stored_as_escapes(monkeypatch):
    raw = b"al\xffce      ttys003  192.0.2.17             Mon Dec 21 09:14   still logged in\n"
    monkeypatch.setattr(safety, "run_tool", lambda name, args, *, env=None, timeout=20: (0, raw))
    events = signins.SigninOrgan({}).poll(100)
    assert [e.subject for e in events] == ["signin:al\\xffce@192.0.2.17"]


def test_columns_are_counted_in_bytes(monkeypatch):
    user = "çağ".encode()                                  # 5 bytes, 3 characters: the tool pads it to 10 bytes
    raw = user.ljust(10) + b" " + b"ttys003 " + b" " + "hôte".encode().ljust(22) + b" Mon Dec 21 09:14   still\n"
    monkeypatch.setattr(safety, "run_tool", lambda name, args, *, env=None, timeout=20: (0, raw))
    events = signins.SigninOrgan({}).poll(100)
    assert [(e.kind, e.subject, e.attrs.get("tty")) for e in events] == [("signin", "signin:çağ@hôte", "ttys003")]


@pytest.mark.parametrize("text", [
    "wtmp begins Tue Dec  1 08:00:00 +03 2026",
    "wtmp begins Tue Dec  1 08:00",
    "reboot time                                Sun Dec 20 08:00",
    "shutdown time                              Fri Dec  4 18:00",
    "old time                                   Sun Dec 20 07:59",
    "new time                                   Sun Dec 20 08:01",
    "",
    "   ",
])
def test_lines_that_are_not_signins_are_passed_over(text):
    assert signins.read_last(text + "\n") == ([], 0)


@pytest.mark.parametrize("text", [
    "alice               192.0.2.17             Mon Dec 21 09:14   still logged in",      # empty terminal column
    DAY_FIRST.rstrip("\n"),
    "alice      ttys003  192.0.2.17             Mon Dec 21 2026 09:14",                   # with the year
    "alice      ttys003  me@host.example        Mon Dec 21 2026 09:14",                   # and an unreadable host
    "alice               me@host.example        Mon Dec 21 09:14",
    "al\tce      ttys003  192.0.2.17             Mon Dec 21 09:14",                        # white space in the user
    "alice      ttys\t03  192.0.2.17             Mon Dec 21 09:14",                        # and in the terminal
    " alice     ttys003  192.0.2.17             Mon Dec 21 09:14",
    "alice                                      Mon Dec 21 09:14",
    "garbage",
])
def test_lines_of_another_shape_are_unreadable(text):
    assert signins.read_last(text + "\n") == ([], 1)


@pytest.mark.parametrize("half", ["alice      ttys003", "alice      ttys003  ", "alice      ttys003  x", "alice"])
def test_a_line_that_ends_early_takes_no_other_line_with_it(half):
    bob = line("bob", "ttys001", "host7.example.net", "Mon Dec 21 11:00")
    for between in ("", "\n", "reboot time                                Sun Dec 20 08:00\n"):
        assert signins.read_last(half + "\n" + between + bob + bob) == (signins.parse_last(bob + bob), 1)
    assert signins.read_last(half) == signins.read_last(half + "\n") == ([], 1)


@pytest.mark.parametrize("separator", [" ", "\x85", "\x0b", "\x1c"])
def test_the_listing_is_split_at_newlines_only(separator):
    tail = line("mallory", "ttys009", "", "Mon Dec 21 13:00").rstrip("\n")
    text = f"{'alice':<10} {'ttys003':<8} {'a' + separator + tail}\n"
    found, unreadable = signins.read_last(text)
    assert all(s.user != "mallory" for s in found)
    assert (found, unreadable) == ([], 1)


@given(st.text(max_size=2000))
def test_parse_last_never_raises(text):
    signins.parse_last(text)


_PIECES = FIXTURE.read_text(encoding="utf-8").splitlines(keepends=True) + [
    "Mon Dec 21 09:14", "Fri Dec  4 18:00", " ", "  ", "\t", "\n", "alice", "ttys003", "~", "reboot", "wtmp begins",
    "\x00", "İ", "\udcff", " ", "\x85", "time",
]


@given(st.lists(st.sampled_from(_PIECES) | st.text(max_size=12), max_size=30))
def test_parse_last_never_raises_on_near_misses(pieces):
    text = "".join(pieces)
    found, unreadable = signins.read_last(text)
    assert unreadable >= 0
    for signin in found:
        assert signin.user and signin.tty and signin.source and signin.when
        assert not any(c.isspace() for c in signin.user + signin.tty)
        assert signin.source == signin.source.strip(" ") and signin.source != ""
        assert not any(c.isspace() and c != " " for c in signin.source)
        signins.key(signin)
