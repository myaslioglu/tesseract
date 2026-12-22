"""The `gate sense` command group: exit codes, no enrolled gate needed, and the core's commands left as they were.

Everything under tmp_path; the observer is never run for real (off macOS it refuses before doing anything).
"""

from __future__ import annotations

import json
import sys

import pytest
from test_sense_reports import D0, DAY, RULES, build, day_text, exec_start, signin

from tesseract_gate import cli
from tesseract_gate.cli import main
from tesseract_gate.sense import observer, rules

NOW = D0 + 6 * DAY + 3600


@pytest.fixture
def home(tmp_path, monkeypatch):
    path = tmp_path / "home"
    path.mkdir()
    monkeypatch.setenv("GATE_HOME", str(path))
    monkeypatch.setattr("tesseract_gate.clock.now", lambda: NOW)
    return path


def eval_record(folder):
    """Five alerting sign-ins on baseline day 0; on day 4, two new sign-in sources (alerting under the default
    rules) and two new unsigned programs in Downloads (50 points each: alerting only under stricter rules)."""
    day0 = [signin(D0 + 3600, f"user{n}", f"198.51.100.{n}") for n in range(5)]
    t = D0 + 4 * DAY + 3600
    day4 = [signin(t, "bob", "203.0.113.4"), signin(t, "carol", "203.0.113.5"),
            exec_start(t, "program:code:" + "e1" * 20), exec_start(t, "program:code:" + "e2" * 20)]
    build(folder, [(D0 + 3600, day0), (t, day4)])


def rule_file(path, alert_at, act_at):
    path.write_text(json.dumps({"v": 1, "alert_at": alert_at, "act_at": act_at, "weights": dict(RULES.weights)}))
    return path


def test_cli_eval_exit_codes(home, tmp_path, capsys):
    eval_record(home / "sense")
    shipped = rule_file(tmp_path / "shipped.json", RULES.alert_at, RULES.act_at)
    assert main(["sense", "eval", "--rules", str(shipped)]) == 0
    out = capsys.readouterr().out
    assert day_text(D0) in out and "baseline" in out and day_text(D0 + 4 * DAY) in out
    assert "signin:bob@203.0.113.4" in out                          # the subjects behind the counts
    assert "the bar is met" in out
    strict = rule_file(tmp_path / "strict.json", 40, 1000)
    assert main(["sense", "eval", "--rules", str(strict)]) == 1
    out = capsys.readouterr().out
    assert "the bar is not met" in out and day_text(D0 + 4 * DAY) in out.splitlines()[-1]
    assert main(["sense", "eval", "--rules", str(strict), "--days", "1"]) == 0     # day 4 is before the replay
    capsys.readouterr()
    bad = tmp_path / "bad.json"
    bad.write_text("{not json")
    assert main(["sense", "eval", "--rules", str(bad)]) == 2
    err = capsys.readouterr().err
    said = [line for line in err.splitlines() if line.startswith("gate:")]
    assert len(said) == 1 and "rules" in said[0]
    assert main(["sense", "eval", "--rules", str(tmp_path / "missing.json")]) == 2
    assert main(["sense", "eval"]) == 2                              # --rules is required


def test_cli_eval_reads_the_file_with_load_path(home, tmp_path, monkeypatch):
    eval_record(home / "sense")
    shipped = rule_file(tmp_path / "shipped.json", RULES.alert_at, RULES.act_at)
    seen = []
    real = rules.load_path

    def spy(path):
        seen.append(str(path))
        return real(path)

    monkeypatch.setattr(rules, "load_path", spy)
    assert main(["sense", "eval", "--rules", str(shipped)]) == 0
    assert seen == [str(shipped)]


def test_cli_sense_needs_no_enrolled_gate(home, tmp_path, capsys):
    rule = rule_file(tmp_path / "rules.json", RULES.alert_at, RULES.act_at)
    assert main(["sense", "status"]) == 0
    assert "no record" in capsys.readouterr().out
    assert main(["sense", "report"]) == 0
    assert "no record" in capsys.readouterr().out
    assert main(["sense", "eval", "--rules", str(rule)]) == 0
    assert list(home.iterdir()) == []


def test_cli_report_day(home, capsys):
    eval_record(home / "sense")
    assert main(["sense", "report", "--day", day_text(D0 + 4 * DAY)]) == 0
    assert "203.0.113.4" in capsys.readouterr().out
    assert main(["sense", "report"]) == 0                            # today, UTC
    assert day_text(NOW) in capsys.readouterr().out
    assert main(["sense", "report", "--day", "yesterday"]) == 2


def test_cli_status_with_a_record(home, capsys, monkeypatch):
    from tesseract_gate.sense import reports
    monkeypatch.setattr(reports, "_system_count", lambda: None)
    eval_record(home / "sense")
    assert main(["sense", "status"]) == 0
    out = capsys.readouterr().out
    assert "not running" in out.splitlines()[0]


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
