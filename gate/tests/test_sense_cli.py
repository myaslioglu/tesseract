"""The `gate sense` command group: exit codes, no enrolled gate needed, and the core's commands left as they were.

Everything under tmp_path; the observer is never run for real (off macOS it refuses before doing anything).
"""

from __future__ import annotations

import contextlib
import io
import sys
import time

import pytest
import sense_touch
from sense_helpers import D0, DAY, build, code, day_text, exec_start, gate_file, rules_text, signin, unfolded

from tesseract_gate import cli
from tesseract_gate.cli import main
from tesseract_gate.sense import observer, reports, rules
from tesseract_gate.sense.store import Store

NOW = D0 + 6 * DAY + 3600


@pytest.fixture
def home(tmp_path, monkeypatch):
    path = tmp_path / "home"
    path.mkdir()
    monkeypatch.setenv("GATE_HOME", str(path))
    monkeypatch.setattr("tesseract_gate.clock.now", lambda: NOW)
    monkeypatch.setattr(reports, "_system_count", lambda: None)
    return path


def eval_record(folder):
    """Five alerting sign-ins on baseline day 0; on day 4, two new sign-in sources (alerting under the usual rules)
    and two new unsigned programs in Downloads (50 points each: alerting only under stricter rules)."""
    t = D0 + 4 * DAY + 3600
    build(folder, [(D0 + 3600, [signin(D0 + 3600, f"user{n}", f"198.51.100.{n}") for n in range(5)]),
                   (t, [signin(t, "bob", "203.0.113.4"), signin(t, "carol", "203.0.113.5"),
                        exec_start(t, code(1)), exec_start(t, code(2))])])


@pytest.fixture
def usual(tmp_path):
    path = tmp_path / "usual.json"
    path.write_text(rules_text())
    return str(path)


@pytest.fixture
def strict(tmp_path):
    path = tmp_path / "strict.json"
    path.write_text(rules_text(alert_at=40, act_at=1000))
    return str(path)


def said(capsys):
    """What the command itself said on stderr, below the core's line about its mode: no line wider than a window. A row
    that goes on stands two columns further in."""
    rows = [row for row in capsys.readouterr().err.splitlines() if not row.startswith("tesseract-gate: dev mode")]
    assert max(map(len, rows), default=0) <= 80
    return "\n".join(rows).replace("\n  ", " ").splitlines()


def test_cli_eval_exit_codes(home, usual, strict, tmp_path, capsys):
    eval_record(home / "sense")
    assert main(["sense", "eval", "--rules", usual]) == 0
    lines = unfolded(capsys.readouterr().out)
    assert lines[0] == "the bar is met: 1 day judged, 1 with verdicts"
    assert f"{day_text(D0)}: 5 would alert, 0 of them would act (baseline)" in lines
    assert '  01:00  would alert  sign-in of "bob" from "203.0.113.4", score 70: new_signin_source' in lines
    assert main(["sense", "eval", "--rules", strict]) == 1
    assert capsys.readouterr().out.startswith(f"the bar is not met: 4 would alert on {day_text(D0 + 4 * DAY)} ")
    assert main(["sense", "eval", "--rules", usual, "--days", "1"]) == 1           # nothing happened in the last day
    assert capsys.readouterr().out.startswith("the bar cannot be judged yet: ")
    (tmp_path / "bad.json").write_text("{not json")
    (tmp_path / "facts.json").write_text(rules_text().replace("new_code", "old_code"))
    for name in ("bad.json", "facts.json", "missing.json"):
        assert main(["sense", "eval", "--rules", str(tmp_path / name)]) == 2
        line, = said(capsys)
        assert line.startswith("gate: the rules file cannot be used: ")
    assert main(["sense", "eval"]) == 2                              # --rules is required


def test_cli_eval_days_are_days(home, usual, capsys):
    eval_record(home / "sense")
    assert main(["sense", "eval", "--rules", usual, "--days", "2"]) == 0
    assert capsys.readouterr().out.splitlines()[1] == f"replayed from {day_text(D0 + 4 * DAY)} 01:00 UTC"
    assert main(["sense", "eval", "--rules", usual]) == 0
    whole = capsys.readouterr().out
    for days in ("36500", "1000000"):                                # longer than the record: the same moment
        assert main(["sense", "eval", "--rules", usual, "--days", days]) == 0
        assert capsys.readouterr().out == whole
    for days in ("0", "-3", "1000001", "999999999999", "9" * 22):
        assert main(["sense", "eval", "--rules", usual, "--days", days]) == 2
        assert said(capsys) == ["gate: --days counts whole days, from 1 to 1000000"]
    assert main(["sense", "eval", "--rules", usual, "--days", "two"]) == 2


def test_cli_eval_knows_what_time_it_is(home, usual, capsys):
    """A cutoff that lies ahead is from a prune under a clock that ran ahead: only the time now tells it from
    another."""
    eval_record(home / "sense")
    with contextlib.closing(Store.open(home / "sense")) as st:
        st._conn.execute("DELETE FROM events")
        st.meta_set("pruned_before", str(NOW + 370 * DAY))
        st.add_event(signin(NOW - 60))
    assert main(["sense", "eval", "--rules", usual]) == 1
    lines = unfolded(capsys.readouterr().out)
    assert lines[1].startswith("nothing can be judged yet: a replay can start at ")
    assert lines[2].startswith("the record was pruned while the clock was set ahead; it is whole from ")


def test_cli_eval_reads_the_file_with_load_path(home, usual, monkeypatch):
    eval_record(home / "sense")
    seen, real = [], rules.load_path
    monkeypatch.setattr(rules, "load_path", lambda path: seen.append(str(path)) or real(path))
    assert main(["sense", "eval", "--rules", usual]) == 0
    assert seen == [usual]


def test_cli_sense_needs_no_enrolled_gate(home, usual, capsys):
    """Without a record the reports say so. `eval` exits 1 then: 0 would say that the bar is met."""
    for argv, exit_code in ((["status"], 0), (["report"], 0), (["eval", "--rules", usual], 1)):
        assert main(["sense", *argv]) == exit_code
        assert "no record yet: gate sense has not run here" in capsys.readouterr().out.splitlines()
    assert list(home.iterdir()) == []


def test_cli_reports_of_a_record_that_cannot_be_read_exit_23(home, usual, capsys):
    (home / "sense").mkdir()
    (home / "sense" / "sense.db").write_bytes(b"garbage" * 200)
    for argv in (["status"], ["report"], ["eval", "--rules", usual]):
        assert main(["sense", *argv]) == 23
        assert said(capsys) == ["gate: the record cannot be read as the cell's: gate sense run moves it aside and"
                                " starts a new one"]


def test_cli_report_day(home, capsys):
    eval_record(home / "sense")
    assert main(["sense", "report", "--day", day_text(D0 + 4 * DAY)]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == (f"gate sense report for {day_text(D0 + 4 * DAY)} (UTC): 2 would alert, 0 of them would act")
    assert main(["sense", "report"]) == 0                            # today, UTC; the observer stopped on day 4
    assert capsys.readouterr().out.splitlines()[:2] == [
        f"gate sense report for {day_text(NOW)} (UTC): 0 would alert, 0 of them would act",
        f"not watched that day; the observer last ran {day_text(D0 + 4 * DAY)} 01:00 UTC"]
    assert main(["sense", "report", "--day", day_text(NOW + DAY)]) == 0
    assert capsys.readouterr().out.splitlines()[1] == "that day has not come yet"
    for day in ("yesterday", "", "2026-02-30"):
        assert main(["sense", "report", "--day", day]) == 2
        assert said(capsys) == ["gate: a day is written YYYY-MM-DD"]


def test_cli_report_of_today_is_of_the_utc_day(home, monkeypatch, capsys):
    """NOW is one in the morning, UTC: three hours further west it is still yesterday."""
    try:
        with monkeypatch.context() as patch:
            patch.setenv("TZ", "Etc/GMT+3")
            time.tzset()
            assert time.localtime(NOW).tm_mday == time.gmtime(NOW).tm_mday - 1
            build(home / "sense", [(NOW - 60, [signin(NOW - 60)])])
            assert main(["sense", "report"]) == 0
            assert capsys.readouterr().out.startswith(f"gate sense report for {day_text(NOW)} (UTC): 1 would alert,")
    finally:
        time.tzset()


def test_cli_report_all_lists_every_item(home, capsys):
    t = D0 + 4 * DAY
    build(home / "sense", [(t, [gate_file(t, f"keys/{n:02d}") for n in range(25)])])
    assert main(["sense", "report", "--day", day_text(t)]) == 0
    out = capsys.readouterr().out
    assert "  ... and 5 more (--all lists them)" in out.splitlines() and '"keys/24"' not in out
    assert main(["sense", "report", "--day", day_text(t), "--all"]) == 0
    out = capsys.readouterr().out
    assert "more (" not in out and '  00:00  changed  "keys/24"' in out.splitlines()


def test_cli_status_with_a_record(home, capsys):
    eval_record(home / "sense")
    assert main(["sense", "status"]) == 0
    assert capsys.readouterr().out.startswith("observer: not running, last tick noted 2 days ago")


def test_cli_a_reader_that_has_seen_enough_is_no_error(home, monkeypatch, usual, capsys):
    """`gate sense eval ... | head` closes the pipe before a long page is out: nothing failed, and nothing is in the
    log. The exit code still says what the command found."""
    class Closed(io.TextIOBase):
        encoding = "utf-8"

        def write(self, text):
            raise BrokenPipeError(32, "Broken pipe")

    eval_record(home / "sense")
    monkeypatch.setattr(sys, "stdout", Closed())
    for argv, exit_code in ((["status"], 0), (["report"], 0), (["eval", "--rules", usual], 0),
                            (["eval", "--rules", usual, "--days", "1"], 1)):
        assert main(["sense", *argv]) == exit_code
    assert said(capsys) == []


def test_cli_a_terminal_that_cannot_show_a_letter_gets_its_escape(home, monkeypatch, usual):
    """A page can hold any letter of a name, and `…` for what was cut: it must not end in an unexpected error."""
    t = D0 + 4 * DAY
    build(home / "sense", [(t, [gate_file(t, "keys/ş"), gate_file(t, "keys/" + "x" * 200)])])
    for encoding, shown in (("ascii", b"keys/\\u015f"), ("iso8859-9", b"keys/\xfe"), ("utf-8", "keys/ş".encode())):
        stdout = io.TextIOWrapper(io.BytesIO(), encoding=encoding)
        monkeypatch.setattr(sys, "stdout", stdout)
        for argv, exit_code in ((["status"], 0), (["report", "--day", day_text(t)], 0),
                                (["eval", "--rules", usual], 1)):
            assert main(["sense", *argv]) == exit_code
        stdout.flush()
        assert shown in stdout.buffer.getvalue()


def test_cli_run_off_macos_exits_2(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("GATE_HOME", str(tmp_path / "home"))
    monkeypatch.setattr(sys, "platform", "linux")
    assert main(["sense", "run", "--once"]) == 2
    assert "gate sense watches macOS only for now" in capsys.readouterr().err
    assert not (tmp_path / "home").exists()


def test_cli_run_hands_its_flags_to_the_observer(monkeypatch, tmp_path):
    monkeypatch.setenv("GATE_HOME", str(tmp_path / "home"))
    calls = []
    monkeypatch.setattr(observer, "run", lambda home, **kw: calls.append((home.root, kw)) or 7)
    assert main(["sense", "run", "--once", "--agent"]) == 7
    assert main(["sense", "run"]) == 7
    assert calls == [(tmp_path / "home", {"once": True, "agent": True}),
                     (tmp_path / "home", {"once": False, "agent": False})]


def test_cli_run_ends_without_the_cores_last_errands(monkeypatch, tmp_path):
    """Those can wait on the network for half a minute, while launchd waits for the agent to stop. Every other command
    still runs them, also after a usage error."""
    monkeypatch.setenv("GATE_HOME", str(tmp_path / "home"))
    monkeypatch.setattr(observer, "run", lambda home, **kw: 0)
    errands = []
    monkeypatch.setattr(cli, "_after_command", errands.append)
    assert main(["sense", "run"]) == 0 and main(["sense", "run", "--once", "--agent"]) == 0
    assert errands == []

    def fails(home, **kw):
        raise OSError("no")

    monkeypatch.setattr(observer, "run", fails)
    assert main(["sense", "run"]) == 20 and errands == []
    assert main(["sense", "status"]) == 0 and len(errands) == 1
    assert main(["sense", "report", "--day", "never"]) == 2 and len(errands) == 2


def test_cli_run_opens_no_gate_home_before_the_observer_has_judged_it(tmp_path, monkeypatch, capsys):
    """How the gate runs, dev or release, stands in its configuration and its trust. For a home that has moved into a
    guarded folder the system would ask the owner at every login, for a cell that then refuses to run there. The other
    commands say it as before."""
    documents = tmp_path.resolve() / "Documents"
    (documents / "gate" / "trust").mkdir(parents=True)
    (documents / "gate" / "config.toml").write_text('machine = "laptop"\n')
    monkeypatch.setenv("HOME", str(tmp_path.resolve()))
    monkeypatch.setenv("GATE_HOME", str(documents / "gate"))
    ids, seen = sense_touch.guarded_ids([documents]), []

    def lead(*argv):
        with pytest.MonkeyPatch.context() as patch:
            touched = sense_touch.record(patch, seen, ids)
            return main(["sense", *argv]), bool(touched), "dev mode" in capsys.readouterr().err

    refused = (20, 0) if sys.platform == "darwin" else (2, 2)
    assert [lead("run"), lead("run", "--once", "--agent")] == [(code, False, False) for code in refused]
    assert lead("status") == (0, True, True)


def test_cli_help_says_what_the_commands_cannot_do(capsys):
    assert main(["sense", "run", "--help"]) == 0
    assert "one look can miss a program that is just starting" in " ".join(capsys.readouterr().out.split())
    assert main(["sense", "report", "--help"]) == 0
    assert "default: today, UTC" in " ".join(capsys.readouterr().out.split())


def test_the_core_commands_are_unchanged():
    parser = cli.build_parser()
    commands = parser._subparsers._group_actions[0].choices
    assert set(commands) == {"init", "enroll", "root", "update", "sign", "run", "in", "out", "hook", "quarantine",
                             "advise", "feed", "attest", "retire", "status", "log", "sense"}
    assert commands["status"].get_default("handler") is cli.cmd_status
    assert commands["run"].get_default("handler") is cli.cmd_run
    sense = commands["sense"]._subparsers._group_actions[0].choices
    assert set(sense) == {"run", "status", "report", "eval", "install", "uninstall"}
    assert sense["install"].get_default("handler") is cli.cmd_sense_install
    assert sense["uninstall"].get_default("handler") is cli.cmd_sense_uninstall


# --- install and uninstall (the body is tested in test_sense_install.py) ----------------------------------------

@pytest.fixture(autouse=True)
def no_real_account(monkeypatch):
    """For every test here: the installer's lookup of the account's home fails the test, and never ends at the real home
    folder. A test that needs an account gives a stand-in."""
    from types import SimpleNamespace

    from tesseract_gate.sense import install

    def refuse(*args):
        pytest.fail("the real user database must never be asked")   # no Exception: nothing in the product catches it

    monkeypatch.setattr(install, "pwd", SimpleNamespace(getpwuid=refuse))


def test_the_real_account_is_out_of_reach_of_the_commands(home, tmp_path, monkeypatch):
    """The barrier holds: a command that gets as far as the lookup fails its test."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr("tesseract_gate.prompts.interactive", lambda: True)
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr("os.getuid", lambda: 501)
    _no_launchctl(monkeypatch)
    for command in ("install", "uninstall"):
        with pytest.raises(pytest.fail.Exception, match="user database"):
            main(["sense", command])


def _no_launchctl(monkeypatch):
    from tesseract_gate.sense import safety

    def refuse(*args, **kwargs):
        pytest.fail("launchctl must not be reached")                # no Exception: nothing in the product catches it

    monkeypatch.setattr(safety, "run_tool", refuse)
    monkeypatch.setattr(safety.subprocess, "run", refuse)


@pytest.mark.parametrize("command", ["install", "uninstall"])
def test_cli_install_and_uninstall_need_a_terminal(home, tmp_path, monkeypatch, capsys, command):
    """The core's own question comes first: the installer is not reached. It asks again itself, whoever calls it."""
    from tesseract_gate.sense import install
    stand_in = tmp_path / "user"
    stand_in.mkdir()
    monkeypatch.setenv("HOME", str(stand_in))
    monkeypatch.setattr("tesseract_gate.prompts.interactive", lambda: False)
    _no_launchctl(monkeypatch)
    assert main(["sense", command]) == 22
    assert "gate: this needs the owner at a terminal" in capsys.readouterr().err
    assert list(stand_in.iterdir()) == [] and list(home.iterdir()) == []
    monkeypatch.setattr(install, command, lambda *a, **kw: pytest.fail("the installer must not be reached"))
    assert main(["sense", command]) == 22


def test_cli_install_hands_the_running_gate_to_the_installer(home, tmp_path, monkeypatch):
    import os

    import tesseract_gate
    from tesseract_gate.sense import install
    stand_in = tmp_path / "user"
    stand_in.mkdir()
    monkeypatch.setenv("HOME", str(stand_in))
    monkeypatch.setattr("tesseract_gate.prompts.interactive", lambda: True)
    calls = []
    monkeypatch.setattr(install, "install", lambda *a: calls.append(a) or 7)
    monkeypatch.setattr(install, "uninstall", lambda *a, **kw: calls.append((a, kw)) or 8)
    assert main(["sense", "install"]) == 7
    assert main(["sense", "uninstall"]) == 8
    (gate_home, home_dir, python, package), (args, kw) = calls
    assert gate_home.root == home and home_dir == stand_in
    assert python == cli.Path(os.path.abspath(sys.executable))              # absolute, links not followed
    assert package == cli.Path(os.path.abspath(tesseract_gate.__file__)).parent
    assert args == (stand_in,) and kw == {}                         # the installed item says where the record is


def test_cli_install_off_macos_exits_2(home, tmp_path, monkeypatch, capsys):
    stand_in = tmp_path / "user"
    stand_in.mkdir()
    monkeypatch.setenv("HOME", str(stand_in))
    monkeypatch.setattr("tesseract_gate.prompts.interactive", lambda: True)
    monkeypatch.setattr(sys, "platform", "linux")
    _no_launchctl(monkeypatch)
    assert main(["sense", "install"]) == 2
    assert "gate sense watches macOS only for now" in capsys.readouterr().err
    assert list(stand_in.iterdir()) == [] and list(home.iterdir()) == []


@pytest.mark.parametrize("command, words", [
    ("install", "nothing was installed: run it as yourself, not with sudo"),
    ("uninstall", "nothing was removed: run it as yourself, not with sudo")])
def test_cli_install_and_uninstall_refuse_root(home, tmp_path, monkeypatch, capsys, command, words):
    """As root it would ask root's launchd, not the owner's, and could make a gate home that only root can use."""
    stand_in = tmp_path / "user"
    stand_in.mkdir()
    monkeypatch.setenv("HOME", str(stand_in))
    monkeypatch.setattr("tesseract_gate.prompts.interactive", lambda: True)
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr("os.getuid", lambda: 0)
    _no_launchctl(monkeypatch)
    assert main(["sense", command]) == 20
    assert words in capsys.readouterr().err.splitlines()
    assert list(stand_in.iterdir()) == [] and list(home.iterdir()) == []


@pytest.mark.parametrize("command, outcome", [("install", "nothing was installed"),
                                              ("uninstall", "nothing was removed")])
def test_cli_install_and_uninstall_refuse_a_home_that_is_not_the_accounts(home, tmp_path, monkeypatch, capsys, command,
                                                                          outcome):
    """launchd reads startup items only in the account's home folder. With HOME on another one, `uninstall` would look
    in the wrong place and call it removed."""
    from tesseract_gate.sense import install
    account, other = tmp_path / "account", tmp_path / "other"
    item = install.plist_path(account)
    item.parent.mkdir(parents=True)
    item.write_text("the item of the owner")
    other.mkdir()
    monkeypatch.setenv("HOME", str(other))
    monkeypatch.setattr(install, "account_home", lambda uid: account)
    monkeypatch.setattr("tesseract_gate.prompts.interactive", lambda: True)
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr("os.getuid", lambda: 501)
    _no_launchctl(monkeypatch)
    assert main(["sense", command]) == 20
    assert capsys.readouterr().err.splitlines()[-1] == (
        f"{outcome}: HOME is {other}, which is not the home folder of your account, and launchd reads startup items"
        f" only there; run the command with HOME={account}")
    assert list(other.iterdir()) == [] and list(home.iterdir()) == [] and item.read_text() == "the item of the owner"


def test_cli_uninstall_with_nothing_installed_says_so_and_exits_0(home, tmp_path, monkeypatch, capsys):
    from tesseract_gate.sense import install
    stand_in = tmp_path / "user"
    stand_in.mkdir()
    monkeypatch.setattr(install, "account_home", lambda uid: stand_in)
    monkeypatch.setenv("HOME", str(stand_in))
    monkeypatch.setattr("tesseract_gate.prompts.interactive", lambda: True)
    monkeypatch.setattr(sys, "platform", "linux")                   # no launchd to ask
    monkeypatch.setattr("os.getuid", lambda: 501)
    _no_launchctl(monkeypatch)
    assert main(["sense", "uninstall"]) == 0
    assert "nothing was installed" in capsys.readouterr().err.splitlines()
    assert list(stand_in.iterdir()) == [] and list(home.iterdir()) == []
