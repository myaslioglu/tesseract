import json

import pytest

from conftest import ROOT_PASS, SIGN_PASS
from tesseract_gate.cli import EXIT_OWNER_NEEDED, EXIT_USAGE, main
from tesseract_gate.home import Home
from tesseract_gate.keys import ROOT_KEY, ROOT_PUB, kid_in_file, read_wrapped
from tesseract_gate.log import Log

BACKUP_PASS = "backup passphrase that is long enough too"


def fingerprint(out: str) -> str:
    line = [l for l in out.splitlines() if "fingerprint:" in l][-1]
    return line.split(":", 1)[1].replace(" ", "").strip()


def pin_kid(home: Home) -> str:
    from tesseract_gate.keys import read_pin
    return read_pin(home.pin_file)[0].kid


def test_init_creates_root_and_pin(tmp_path, monkeypatch, fast_kdf, frozen_now, scripted, capsys):
    monkeypatch.setenv("GATE_HOME", str(tmp_path / "home"))
    scripted.answers = [ROOT_PASS, ROOT_PASS]
    assert main(["init", "--root-dir", str(tmp_path / "rd"), "--force"]) == 0
    key_file = tmp_path / "rd" / ROOT_KEY
    assert key_file.stat().st_mode & 0o777 == 0o600 and b"TESSERACT-GATE-KEY-ROOT" in key_file.read_bytes()
    out = capsys.readouterr().out
    assert fingerprint(out) == pin_kid(Home(tmp_path / "home")) and "Write it down." in out
    assert (tmp_path / "rd" / ROOT_PUB).exists()


def test_init_refusals(tmp_path, monkeypatch, fast_kdf, frozen_now, scripted):
    monkeypatch.setenv("GATE_HOME", str(tmp_path / "home"))
    assert main(["init", "--root-dir", str(tmp_path / "rd")]) == EXIT_USAGE            # same volume, no --force
    scripted.answers = ["a" * 19, "a" * 19]
    assert main(["init", "--root-dir", str(tmp_path / "rd"), "--force"]) == EXIT_USAGE
    scripted.answers = [ROOT_PASS, ROOT_PASS + "x"]
    assert main(["init", "--root-dir", str(tmp_path / "rd"), "--force"]) == EXIT_USAGE
    scripted.answers = [ROOT_PASS, ROOT_PASS]
    assert main(["init", "--root-dir", str(tmp_path / "rd"), "--force"]) == 0
    assert main(["init", "--root-dir", str(tmp_path / "rd2"), "--force"]) == EXIT_USAGE  # a second init
    scripted.tty = False
    monkeypatch.setenv("GATE_HOME", str(tmp_path / "other"))
    assert main(["init", "--root-dir", str(tmp_path / "rd3"), "--force"]) == EXIT_OWNER_NEEDED


def test_enroll_with_root_dir(gate_home):
    home = gate_home.home
    certs = [json.loads(p.read_bytes()) for p in sorted(home.certs.rglob("*.json"))]
    assert sorted(c["role"] for c in certs) == ["service", "sign"]
    assert all(c["not_after"] - c["not_before"] == 365 * 86400 and c["machine"] == "laptop" for c in certs)
    first = next(Log(home.log_dir, "").entries())
    assert first["prev"] == kid_in_file(home.keys / "service.key") and first["event"] == "enroll"
    assert first["detail"] == {"root": pin_kid(home), "machine": "laptop"}
    assert b"TESSERACT-GATE-KEY-SIGN" in (home.keys / "sign.key").read_bytes()
    assert (home.keys / "override.key").stat().st_size == 32
    assert main(["enroll", "--machine", "laptop", "--root-dir", str(gate_home.root_dir), "--force"]) == EXIT_USAGE


def test_enroll_by_request_then_certify_then_install(gate_home, tmp_path, monkeypatch, capsys):
    scripted = gate_home.scripted
    desk = tmp_path / "desk"
    monkeypatch.setenv("GATE_HOME", str(desk))
    root_kid = pin_kid(gate_home.home)
    scripted.answers = [root_kid[:16], SIGN_PASS, SIGN_PASS]
    request_file = tmp_path / "req.json"
    assert main(["enroll", "--machine", "desk", "--root-pub", str(gate_home.root_dir / ROOT_PUB),
                 "--request-out", str(request_file)]) == 0
    request_fp = fingerprint(capsys.readouterr().out)
    assert b"seed" not in request_file.read_bytes() and b"ct" not in json.loads(request_file.read_bytes())
    monkeypatch.setenv("GATE_HOME", str(gate_home.home.root))
    scripted.answers = [request_fp[:16], ROOT_PASS]
    certs_file = tmp_path / "certs.json"
    assert main(["root", "certify", str(request_file), "--root-dir", str(gate_home.root_dir),
                 "--out", str(certs_file)]) == 0
    monkeypatch.setenv("GATE_HOME", str(desk))
    assert main(["enroll", "--install", str(certs_file)]) == 0
    assert len(list(Home(desk).certs.rglob("*.json"))) == 2 and pin_kid(Home(desk)) == root_kid
    scripted.answers = ["0" * 16]
    assert main(["root", "certify", str(request_file), "--root-dir", str(gate_home.root_dir),
                 "--out", str(tmp_path / "again.json")]) == EXIT_USAGE


def test_enroll_wrong_fingerprint_writes_nothing(gate_home, tmp_path, monkeypatch):
    other = tmp_path / "other"
    monkeypatch.setenv("GATE_HOME", str(other))
    gate_home.scripted.answers = ["0" * 16]
    assert main(["enroll", "--machine", "desk", "--root-dir", str(gate_home.root_dir), "--force"]) == EXIT_USAGE
    assert not (other / "trust" / "root.json").exists() and not (other / "keys" / "sign.key").exists()


def test_root_backup_and_check(gate_home, tmp_path, capsys):
    scripted, rd = gate_home.scripted, gate_home.root_dir
    copy = tmp_path / "backupdev"
    scripted.answers = [ROOT_PASS, BACKUP_PASS, BACKUP_PASS]
    assert main(["root", "backup", "--root-dir", str(rd), "--to", str(copy), "--force"]) == 0
    assert read_wrapped(copy / ROOT_KEY, "root", BACKUP_PASS).public.kid == pin_kid(gate_home.home)
    capsys.readouterr()
    scripted.answers = [ROOT_PASS]
    assert main(["root", "check", "--root-dir", str(rd)]) == 0
    first = fingerprint(capsys.readouterr().out)
    scripted.answers = [BACKUP_PASS]
    assert main(["root", "check", "--root-dir", str(copy)]) == 0
    assert fingerprint(capsys.readouterr().out) == first == pin_kid(gate_home.home)
    assert main(["root", "backup", "--root-dir", str(rd), "--to", str(rd), "--force"]) == EXIT_USAGE
    scripted.answers = ["wrong passphrase, not the right one"]
    assert main(["root", "check", "--root-dir", str(rd)]) == EXIT_USAGE


def test_root_commands_log_root_signed(gate_home, tmp_path):
    scripted = gate_home.scripted
    scripted.answers = [ROOT_PASS, BACKUP_PASS, BACKUP_PASS]
    main(["root", "backup", "--root-dir", str(gate_home.root_dir), "--to", str(tmp_path / "b2"), "--force"])
    scripted.answers = [ROOT_PASS]
    main(["root", "check", "--root-dir", str(gate_home.root_dir)])
    events = [(e["event"], (e["detail"] or {}).get("what")) for e in Log(gate_home.home.log_dir, "").entries()]
    assert ("root_signed", "certs") in events and ("root_signed", "backup") in events
    assert ("root_signed", "check") in events


def test_usage_errors_are_2():
    assert main(["no-such-command"]) == EXIT_USAGE
    assert main(["root"]) == EXIT_USAGE
