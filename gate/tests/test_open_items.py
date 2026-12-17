"""The ten minor findings the core's review left open (M1 to M10), now closed: M1, M2, M4 and M6 to M9 here, M3
in test_out_hook, M5 in test_release; M10 was documentation."""

import json
import os
import sys
from pathlib import Path

import pytest

from conftest import ROOT_PASS, SIGN_PASS
from factory import DAY, T0, cert, key
from tesseract_gate import quarantine
from tesseract_gate.alerts import pending, queue_alert, send_pending
from tesseract_gate.cli import EXIT_DENIED, EXIT_QUARANTINED, EXIT_UNHEALTHY, main
from tesseract_gate.feed import Feed
from tesseract_gate.feedfiles import object_path, write_object
from tesseract_gate.gate import Gate
from tesseract_gate.keys import ROOT_KEY, kid_in_file, read_wrapped
from tesseract_gate.log import Log
from tesseract_gate.quarantine import list_held
from tesseract_gate.schema import MAX_BYTES, ParseError, sha256_hex


# --- M1: a bundle with a listed file missing ---------------------------------------------------------------------

def test_m1_a_bundle_missing_a_file_is_incomplete_not_false(gate_home, tmp_path, capsys):
    app = tmp_path / "app"
    app.mkdir()
    (app / "main.py").write_bytes(b"print('main')\n")
    (app / "notes.txt").write_bytes(b"notes\n")
    gate_home.scripted.answers = [SIGN_PASS]
    assert main(["sign", "--bundle", str(app)]) == 0
    (app / "notes.txt").unlink()
    capsys.readouterr()
    assert main(["run", "--with", sys.executable, str(app / "main.py")]) == EXIT_DENIED
    assert "bundle_incomplete" in capsys.readouterr().err
    service = gate_home.home.feed / "advisories" / kid_in_file(gate_home.home.keys / "service.key")
    assert not list(service.glob("*.json"))                         # no automatic block of main.py
    assert "false_signature" not in {a["kind"] for a in pending(gate_home.home)}


def test_m1_a_bundle_never_lists_python_caches(gate_home, tmp_path):
    app = tmp_path / "app"
    (app / "__pycache__").mkdir(parents=True)
    (app / "main.py").write_bytes(b"print('main')\n")
    (app / "__pycache__" / "main.cpython-315.pyc").write_bytes(b"\x00cache")
    (app / "stale.pyc").write_bytes(b"\x00cache")
    gate_home.scripted.answers = [SIGN_PASS]
    assert main(["sign", "--bundle", str(app)]) == 0
    listed = [f["path"] for f in json.loads((app / ".bundle.gsig").read_bytes())["subject"]["files"]]
    assert listed == ["main.py"]


# --- M2: gate in on a symlink ------------------------------------------------------------------------------------

def test_m2_in_refuses_a_symlink(gate_home, tmp_path, capsys):
    target = tmp_path / "real.pdf.exe"
    target.write_bytes(b"MZ real")
    link = tmp_path / "link.pdf.exe"
    link.symlink_to(target)
    mode = target.stat().st_mode
    capsys.readouterr()
    assert main(["in", str(link)]) == EXIT_DENIED
    assert "symbolic link" in capsys.readouterr().err
    assert link.is_symlink() and target.stat().st_mode == mode and list_held(gate_home.home) == []


# --- M4: errors that used to escape -----------------------------------------------------------------------------

def test_m4_an_unreadable_config_is_reported_not_raised(gate_home):
    config = gate_home.home.config_file
    if config.exists():
        config.unlink()
    config.mkdir()
    g = Gate.open(gate_home.home, T0)
    assert "config_error" in g.state.health
    assert main(["status"]) == EXIT_UNHEALTHY


def test_m4_an_unexpected_error_exits_20_with_one_line(gate_home, monkeypatch, capsys):
    from tesseract_gate import cli

    def broken(args, home):
        raise RuntimeError("something nobody expected")

    monkeypatch.setattr(cli, "cmd_status", broken)
    capsys.readouterr()
    assert main(["status"]) == EXIT_DENIED
    err = capsys.readouterr().err
    assert "RuntimeError" in err and "Traceback" not in err


# --- M6: feed objects are written whole, and read only within the size limit -------------------------------------

def test_m6_a_crash_while_writing_leaves_no_half_object(gate_home, monkeypatch):
    from tesseract_gate import feedfiles
    root = read_wrapped(gate_home.root_dir / ROOT_KEY, "root", ROOT_PASS)
    obj = cert(root, key(), machine="other")
    real_write = os.write

    def half_then_crash(fd, data):
        real_write(fd, data[: len(data) // 2])
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(feedfiles.os, "write", half_then_crash)
    with pytest.raises(OSError):
        write_object(gate_home.home.feed, obj)
    monkeypatch.undo()
    assert not object_path(gate_home.home.feed, obj).exists()
    assert not [p for p in gate_home.home.feed.rglob("*") if p.name.endswith(".tmp")]
    assert write_object(gate_home.home.feed, obj).exists()


def test_m6_an_oversized_feed_file_is_not_read(gate_home, monkeypatch):
    from tesseract_gate import feedfiles
    big = gate_home.home.feed / "advisories" / ("ab" * 32) / "00000001.json"
    big.parent.mkdir(parents=True)
    with open(big, "wb") as fh:
        fh.truncate(MAX_BYTES + 1)
    monkeypatch.setattr(Path, "read_bytes", lambda self: pytest.fail(f"read {self.name}, a file over the limit"))
    assert isinstance(feedfiles._parse(big), ParseError)


# --- M7: a tip left behind by a crash -----------------------------------------------------------------------------

def _log(home):
    return Log(home.log_dir, kid_in_file(home.keys / "service.key"))


def test_m7_log_repair_after_a_crash_between_entry_and_tip(gate_home):
    home = gate_home.home
    log = _log(home)
    saved_tip = log.tip_path.read_bytes()
    log.append(T0, "test_event", actor="owner")
    log.tip_path.write_bytes(saved_tip)                         # the entry is there, its tip was never saved
    assert "log_tip_mismatch" in Gate.open(home, T0).state.health
    gate_home.scripted.answers = ["repair"]
    assert main(["log", "repair"]) == 0
    assert Gate.open(home, T0).state.healthy
    assert list(log.entries())[-1]["event"] == "log_repaired"
    assert main(["log", "verify"]) == 0


def test_m7_log_repair_refuses_a_cut_log(gate_home):
    home = gate_home.home
    log = _log(home)
    log.append(T0, "test_event", actor="owner")
    lines = log.path.read_bytes().splitlines(keepends=True)
    log.path.write_bytes(b"".join(lines[:-1]))                  # the last entry is gone, the tip is ahead
    gate_home.scripted.answers = ["repair"]
    assert main(["log", "repair"]) == EXIT_DENIED
    assert "log_tip_mismatch" in Gate.open(home, T0).state.health


# --- M8: alert bookkeeping -----------------------------------------------------------------------------------------

def test_m8_queue_files_keep_the_whole_key(gate_home):
    home = gate_home.home
    for machine in ("a-long-machine-label-one", "a-long-machine-label-two"):
        queue_alert(home, "attestation_mismatch", f"{machine}-dev_mode", {"machine": machine, "problem": "dev_mode"})
    assert len(pending(home)) == 2


def test_m8_a_git_failure_is_a_feed_error_not_a_rollback(gate_home):
    Feed(gate_home.home, "unused")._refuse(["git:rebase"], None)
    assert [a["kind"] for a in pending(gate_home.home)] == ["feed_error"]


def test_m8_at_most_25_issues_a_day(gate_home, fake_gh):
    home = gate_home.home
    home.config_file.write_text('release_repo = "owner/gate-feed"\n')
    config, _ = home.load_config()
    for i in range(30):
        queue_alert(home, "quarantine", f"{i:064x}", {"machine": "laptop", "name": f"f{i}.pdf"})

    def titles():
        return [json.loads(line)[json.loads(line).index("--title") + 1] for line in fake_gh.read_text().splitlines()]

    assert send_pending(home, config, None) == 26
    assert sum(": quarantine " in t for t in titles()) == 25 and sum(": alert_overflow " in t for t in titles()) == 1
    assert len(pending(home)) == 5
    assert send_pending(home, config, None) == 0 and len(titles()) == 26
    gate_home.set_now(T0 + DAY)
    assert send_pending(home, config, None) == 5 and pending(home) == []


# --- M9: quarantine bookkeeping -----------------------------------------------------------------------------------

def test_m9_quarantine_files_what_it_took(gate_home, tmp_path, monkeypatch):
    real_hold = quarantine.hold

    def changed_on_the_way(home, path, decision, *args, **kwargs):
        Path(path).write_bytes(b"MZ changed after the check")
        return real_hold(home, path, decision, *args, **kwargs)

    monkeypatch.setattr(quarantine, "hold", changed_on_the_way)
    f = tmp_path / "invoice.pdf.exe"
    f.write_bytes(b"MZ original")
    assert main(["in", str(f)]) == EXIT_QUARANTINED
    (held,) = list_held(gate_home.home)
    assert held.sha256 == sha256_hex(b"MZ changed after the check") == sha256_hex(held.payload.read_bytes())
    assert "changed_after_check" in held.meta["reasons"]


def test_m9_a_second_arrival_keeps_the_first_record(gate_home, tmp_path, capsys):
    for folder in ("first", "second"):
        (tmp_path / folder).mkdir()
        f = tmp_path / folder / "invoice.pdf.exe"
        f.write_bytes(b"MZ the same bytes")
        assert main(["in", str(f)]) == EXIT_QUARANTINED and not f.exists()
    (held,) = list_held(gate_home.home)
    assert held.meta["original_path"] == str(tmp_path / "first" / "invoice.pdf.exe")
    arrivals = [json.loads(p.read_bytes()) for p in sorted((held.folder / "arrivals").glob("*.json"))]
    assert [a["original_path"] for a in arrivals] == [str(tmp_path / "second" / "invoice.pdf.exe")]
    capsys.readouterr()
    assert main(["quarantine", "show", held.sha256[:12]]) == 0
    assert "later arrivals: 1" in capsys.readouterr().out



# --- the review of these fixes: I1, I3, m1, m4, m5 ---------------------------------------------------------------

def test_a_flood_of_one_kind_holds_back_no_other(gate_home, fake_gh):                      # review I1
    home = gate_home.home
    home.config_file.write_text('release_repo = "owner/gate-feed"\n')
    config, _ = home.load_config()
    for i in range(30):
        queue_alert(home, "quarantine", f"{i:064x}", {"machine": "laptop", "name": f"f{i}.pdf"})
    queue_alert(home, "revoked_signature", "ee" * 32, {"machine": "laptop", "name": "x.py"})
    queue_alert(home, "rollback", "ff" * 32, {"problem": "rollback"})
    assert send_pending(home, config, None) == 28                  # 25 quarantine, the two others, one overflow
    titles = [json.loads(line)[json.loads(line).index("--title") + 1] for line in fake_gh.read_text().splitlines()]
    assert any(": revoked_signature " in t for t in titles) and any(": rollback " in t for t in titles)
    assert sum(": alert_overflow " in t for t in titles) == 1
    assert {a["kind"] for a in pending(home)} == {"quarantine"}


def test_a_cut_log_stays_unhealthy(gate_home, tmp_path):                                   # review I3
    home = gate_home.home
    log = _log(home)
    log.append(T0, "first", actor="owner")
    log.append(T0, "second", actor="owner")
    lines = log.path.read_bytes().splitlines(keepends=True)
    log.path.write_bytes(b"".join(lines[:-2]))                       # two entries cut off the end
    doc = tmp_path / "note.txt"
    doc.write_bytes(b"text")
    assert main(["in", str(doc)]) == EXIT_UNHEALTHY                  # its deny cannot re-anchor the log
    assert "log_tip_mismatch" in Gate.open(home, T0).state.health
    assert main(["log", "verify"]) == EXIT_DENIED


def test_log_repair_shows_the_entry_it_accepts(gate_home, capsys):                      # review, minor
    home = gate_home.home
    log = _log(home)
    saved_tip = log.tip_path.read_bytes()
    log.append(T0, "entry_to_accept", actor="owner")
    log.tip_path.write_bytes(saved_tip)
    gate_home.scripted.answers = ["no"]
    capsys.readouterr()
    assert main(["log", "repair"]) == EXIT_DENIED
    assert "entry_to_accept" in capsys.readouterr().out


def test_feed_writes_fall_back_where_hard_links_are_refused(gate_home, monkeypatch):    # review m4
    from tesseract_gate import feedfiles
    root = read_wrapped(gate_home.root_dir / ROOT_KEY, "root", ROOT_PASS)
    obj = cert(root, key(), machine="other")

    def no_links(src, dst):
        raise PermissionError(1, "Operation not permitted")

    monkeypatch.setattr(feedfiles.os, "link", no_links)
    path = write_object(gate_home.home.feed, obj)
    assert path.exists() and not [p for p in gate_home.home.feed.rglob("*") if p.name.endswith(".tmp")]
    assert write_object(gate_home.home.feed, obj) == path                 # the same object again is fine


def test_tmp_files_are_never_committed_whatever_the_pathspec_mode(fleet, monkeypatch):  # review m5
    monkeypatch.setenv("GIT_GLOB_PATHSPECS", "1")
    feed = Feed(fleet.laptop, str(fleet.remote))
    folder = fleet.laptop.feed / "advisories" / ("ab" * 32)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / ".00000001.json.0123456789abcdef.tmp").write_bytes(b"half")
    (folder / "00000009.json").write_bytes(b"{}")
    feed.commit("test")
    staged = feed.git("ls-files")
    assert "00000009.json" in staged and ".tmp" not in staged
