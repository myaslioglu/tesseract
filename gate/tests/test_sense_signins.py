"""The sign-in organ: `last` in the C locale, each sign-in reported once, across restarts, and failures kept apart."""

import sys
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tesseract_gate.sense import safety
from tesseract_gate.sense.organs import signins
from tesseract_gate.sense.organs.signins import SignIn

FIXTURE = Path(__file__).parent / "sense_fixtures" / "last_c_locale.txt"
C_ENV = {"LC_ALL": "C", "PATH": "/usr/bin:/bin"}

OPEN = (
    "alice      ttys003  192.0.2.17             Mon Dec 21 09:14   still logged in\n"
    "alice      console                         Mon Dec 21 08:02   still logged in\n"
)
ENDED = (
    "alice      ttys003  192.0.2.17             Mon Dec 21 09:14 - 10:00  (00:46)\n"
    "alice      console                         Mon Dec 21 08:02   still logged in\n"
)
LATER = (
    "bob        ttys001  host7.example.net      Mon Dec 21 11:00   still logged in\n"
    "alice      console                         Mon Dec 21 08:02   still logged in\n"
)


class FakeLast:
    """Stands in for safety.run_tool: hands out the queued (code, text) answers and records each call."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls = []

    def __call__(self, name, args, *, env=None, timeout=20):
        self.calls.append((name, list(args), env))
        code, text = self.answers.pop(0)
        return code, text.encode("utf-8")


def _fake(monkeypatch, *answers) -> FakeLast:
    fake = FakeLast(*answers)
    monkeypatch.setattr(safety, "run_tool", fake)
    return fake


def _signins(events):
    return sorted((e.subject, e.attrs["tty"], e.attrs["when"]) for e in events if e.kind == "signin")


def test_parse_last_c_locale_fixture():
    assert signins.parse_last(FIXTURE.read_text(encoding="utf-8")) == [
        SignIn("alice", "ttys003", "192.0.2.17", "Mon Dec 21 09:14"),
        SignIn("alice", "console", "local", "Mon Dec 21 08:02"),
        SignIn("bob", "ttys001", "host7.example.net", "Sun Dec 20 22:40"),
        SignIn("alice", "console", "local", "Sat Dec 19 07:55"),
        SignIn("carol", "ttys002", "198.51.100.4", "Fri Dec 18 13:00"),
        SignIn("dave", "console", "local", "Thu Dec  3 09:00"),
        SignIn("maintenance-01", "ttys004", "local", "Thu Dec  3 10:00"),
        SignIn("eve", "ttys005", "203.0.113.250", "Wed Dec  2 23:59"),
    ]


def test_a_line_is_reported_once(monkeypatch):
    _fake(monkeypatch, (0, OPEN), (0, OPEN))
    organ = signins.SigninOrgan({})
    first = organ.poll(100)
    assert _signins(first) == [("signin:alice@192.0.2.17", "ttys003", "Mon Dec 21 09:14"),
                               ("signin:alice@local", "console", "Mon Dec 21 08:02")]
    assert all(e.ts == 100 for e in first)
    assert organ.poll(200) == []


def test_the_end_of_a_session_is_not_a_second_signin(monkeypatch):
    _fake(monkeypatch, (0, OPEN), (0, ENDED))
    organ = signins.SigninOrgan({})
    assert len(organ.poll(100)) == 2
    assert organ.poll(200) == []


def test_a_line_seen_before_a_restart_is_not_reported_again(monkeypatch):
    _fake(monkeypatch, (0, OPEN), (0, ENDED + "carol      ttys002  198.51.100.4           Mon Dec 21 12:00   still"
                                             " logged in\n"))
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


def test_last_runs_in_the_c_locale(monkeypatch):
    fake = _fake(monkeypatch, (0, OPEN))
    signins.SigninOrgan({}).poll(100)
    assert fake.calls == [("last", ["-n", "50"], C_ENV)]


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS organ")
def test_real_last_is_the_same_under_a_day_first_locale(monkeypatch):
    code, out = safety.run_tool("last", ["-n", "50"], env=C_ENV)
    assert code == 0
    expected = signins.parse_last(out.decode("utf-8", "backslashreplace"))
    if not expected:
        pytest.skip("this machine has recorded no sign-in")
    monkeypatch.setenv("LANG", "tr_TR.UTF-8")
    monkeypatch.setenv("LC_ALL", "tr_TR.UTF-8")
    organ = signins.SigninOrgan({})
    events = organ.poll(100)
    # compared by count and by key only, so a failure prints no name from this machine
    assert len([e for e in events if e.kind == "signin"]) == len(set(expected))
    assert sorted(organ.snapshot()) == sorted({signins.key(s) for s in expected})


@pytest.mark.parametrize("answer", [(1, ""), (-1, "")])
def test_last_failure_is_an_organ_failure_event(monkeypatch, answer):
    _fake(monkeypatch, (0, OPEN), answer, (0, OPEN))
    organ = signins.SigninOrgan({})
    organ.poll(100)
    known = organ.snapshot()
    failed = organ.poll(200)
    assert [(e.kind, e.subject) for e in failed] == [("organ_failure", "organ:signins")]
    assert set(failed[0].attrs) == {"why"} and "last" in failed[0].attrs["why"]
    assert organ.snapshot() == known
    assert organ.poll(300) == []


def test_undecodable_output_is_stored_as_escapes(monkeypatch):
    raw = b"al\xffce      ttys003  192.0.2.17             Mon Dec 21 09:14   still logged in\n"
    monkeypatch.setattr(safety, "run_tool", lambda name, args, *, env=None, timeout=20: (0, raw))
    events = signins.SigninOrgan({}).poll(100)
    assert [e.subject for e in events] == ["signin:al\\xffce@192.0.2.17"]


@pytest.mark.parametrize("line", [
    "wtmp begins Tue Dec  1 08:00:00 +03 2026",
    "wtmp begins Tue Dec  1 08:00",
    "reboot    ~                               Sun Dec 20 08:00",
    "shutdown  ~                               Fri Dec  4 18:00",
    "alice      ttys003  192.0.2.17  extra      Mon Dec 21 09:14   still logged in",
    "alice                                      Mon Dec 21 09:14",
])
def test_lines_that_are_not_signins_are_passed_over(line):
    assert signins.parse_last(line + "\n") == []


@given(st.text(max_size=2000))
def test_parse_last_never_raises(text):
    signins.parse_last(text)


_PIECES = FIXTURE.read_text(encoding="utf-8").splitlines(keepends=True) + [
    "Mon Dec 21 09:14", "Fri Dec  4 18:00", " ", "  ", "\t", "\n", "alice", "ttys003", "~", "reboot", "wtmp begins",
    "\x00", "İ", "\udcff", " ",
]


@given(st.lists(st.sampled_from(_PIECES) | st.text(max_size=12), max_size=30))
def test_parse_last_never_raises_on_near_misses(pieces):
    text = "".join(pieces)
    for signin in signins.parse_last(text):
        assert signin.user and signin.tty and signin.source and signin.when
        signins.key(signin)
