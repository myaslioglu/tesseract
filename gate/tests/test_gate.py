import os
import shutil

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from conftest import ROOT_PASS, SIGN_PASS, json_values
from factory import T0, adv, file_sig, key, put_feed
from tesseract_gate import crypto
from tesseract_gate import gate as gate_module
from tesseract_gate.cli import EXIT_UNHEALTHY, main
from tesseract_gate.crypto import PrivateKey, sign_object
from tesseract_gate.decide import Request
from tesseract_gate.gate import Gate
from tesseract_gate.keys import ROOT_KEY, pin_object, read_wrapped
from tesseract_gate.log import Log
from tesseract_gate.schema import canonical, sha256_hex


def code_request(content, signature=None, name="tool.py"):
    return Request("file", "in", "code", name, content, signature)


def sign_key(g):
    return read_wrapped(g.home.keys / "sign.key", "sign", SIGN_PASS)


def test_open_healthy_after_enroll(gate_home):
    g = Gate.open(gate_home.home, T0)
    assert g.state.healthy and g.state.health == () and g.machine == "laptop" and g.mode == "dev"
    assert g.sign_kid in g.state.trust.certs and g.service_kid in g.state.trust.certs


def _damage(gate_home, monkeypatch, tmp_path, which):
    home = gate_home.home
    if which == "keys_mode":
        os.chmod(home.keys / "sign.key", 0o644)
    elif which == "home_mode":
        os.chmod(home.root, 0o755)
    elif which == "keys_symlink":
        shutil.move(str(home.keys), str(tmp_path / "keys-elsewhere"))
        os.symlink(tmp_path / "keys-elsewhere", home.keys)
    elif which == "pin":
        os.chmod(home.pin_file, 0o600)
        home.pin_file.write_bytes(canonical(pin_object(PrivateKey.generate("ed25519+mldsa87").public)))
    elif which == "tip":
        (home.log_dir / "tip.json").write_bytes(canonical({"seq": 1, "hash": "0" * 64}))
    elif which == "clock":
        gate_home.set_now(T0 - 1000)
        return T0 - 1000
    elif which == "mldsa":
        monkeypatch.setattr(crypto, "mldsa_available", lambda: False)
    return T0


@pytest.mark.parametrize("which,code", [("keys_mode", "mode:keys/sign.key"), ("home_mode", "home_mode"),
                                        ("keys_symlink", "symlink:keys"), ("pin", "pin_mismatch"),
                                        ("tip", "log_tip_mismatch"), ("clock", "clock_behind"),
                                        ("mldsa", "mldsa_missing")])
def test_unhealthy_reasons(gate_home, monkeypatch, tmp_path, which, code):
    now = _damage(gate_home, monkeypatch, tmp_path, which)
    g = Gate.open(gate_home.home, now)
    assert g.state.healthy is False and code in g.state.health
    assert main(["status"]) == EXIT_UNHEALTHY
    d = g.check(code_request(b"print(1)"))
    assert (d.verdict, d.reasons) == ("deny", ("unhealthy",))


def test_check_logs_every_decision(gate_home, tmp_path):
    script = tmp_path / "tool.py"
    script.write_bytes(b"print('hi')")
    g = Gate.open(gate_home.home, T0)
    d = g.check(code_request(script))
    assert (d.verdict, d.reasons) == ("ask", ("unsigned",)) and d.sha256 == sha256_hex(b"print('hi')")
    last = list(Log(gate_home.home.log_dir, "").entries())[-1]
    assert last["event"] == "decision" and last["verdict"] == "ask" and last["seq"] == d.log_seq
    assert last["sha256"] == d.sha256 and last["subject"] == "tool.py" and last["actor"] == "owner"


def test_signed_code_is_allowed(gate_home):
    g = Gate.open(gate_home.home, T0)
    data = b"print('signed')"
    d = g.check(code_request(data, file_sig(sign_key(g), data)))
    assert (d.verdict, d.reasons) == ("allow", ("signed",)) and d.signer == g.sign_kid


def test_allow_becomes_deny_when_log_fails(gate_home, monkeypatch):
    g = Gate.open(gate_home.home, T0)
    data = b"print('signed')"
    monkeypatch.setattr(Log, "append", lambda *a, **k: (_ for _ in ()).throw(OSError("disk full")))
    d = g.check(code_request(data, file_sig(sign_key(g), data)))
    assert (d.verdict, d.reasons) == ("deny", ("log_failed",))


def test_check_never_raises(gate_home, monkeypatch):
    g = Gate.open(gate_home.home, T0)
    monkeypatch.setattr(gate_module, "decide", lambda *a: 1 / 0)
    d = g.check(code_request(b"x"))
    assert (d.verdict, d.reasons) == ("deny", ("internal_error",))


@settings(max_examples=100, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(sig=json_values(), data=st.binary(max_size=64))
def test_check_never_raises_property(gate_home, sig, data):
    g = Gate.open(gate_home.home, T0)
    assert g.check(code_request(data, sig)).verdict in {"allow", "deny", "quarantine", "ask"}
    assert Log(gate_home.home.log_dir, g.service_kid).verify() == (True, None)


def test_dev_mode_notice_on_stderr(gate_home, capsys):
    capsys.readouterr()
    main(["status"])
    assert "tesseract-gate: dev mode (no release statement for 0.1.0)" in capsys.readouterr().err


def test_measure_unreadable(gate_home, tmp_path):
    d = Gate.open(gate_home.home, T0).check(code_request(tmp_path / "vanished.py"))
    assert (d.verdict, d.reasons) == ("deny", ("unreadable",))


def test_local_objects_need_own_sign_key(gate_home):
    g = Gate.open(gate_home.home, T0)
    releases = gate_home.home.local / "releases"
    releases.mkdir(parents=True, exist_ok=True)
    body = {"v": 1, "type": "local_release", "sha256": "a" * 64, "created_at": T0}
    (releases / ("a" * 64 + ".json")).write_bytes(canonical(sign_object(key(), body)))
    assert Gate.open(gate_home.home, T0).state.local_releases == frozenset()
    own = dict(body, sha256="b" * 64)
    (releases / ("b" * 64 + ".json")).write_bytes(canonical(sign_object(sign_key(g), own)))
    assert Gate.open(gate_home.home, T0).state.local_releases == frozenset({"b" * 64})


def test_state_reads_feed_files(gate_home):
    root = read_wrapped(gate_home.root_dir / ROOT_KEY, "root", ROOT_PASS)
    put_feed(gate_home.home, adv(root, 1, "block_hash", {"sha256": "c" * 64, "evidence": "manual", "claimed": None},
                                 expires_at=None))
    assert "c" * 64 in Gate.open(gate_home.home, T0).state.effective.blocks


def test_quarantine_and_bad_signatures_queue_alerts(gate_home):
    from tesseract_gate.alerts import pending
    g = Gate.open(gate_home.home, T0)
    data = b"print('x')"
    g.check(code_request(data, file_sig(sign_key(g), b"other bytes")))
    kinds = {a["kind"] for a in pending(gate_home.home)}
    assert "false_signature" in kinds


def test_status_and_log_verify_cli(gate_home, capsys):
    capsys.readouterr()
    assert main(["status"]) == 0
    out = capsys.readouterr().out
    assert "laptop" in out and "dev" in out and "healthy" in out
    assert main(["log", "verify"]) == 0
    path = gate_home.home.log_dir / "log.jsonl"
    lines = path.read_bytes().splitlines(keepends=True)
    lines[0] = lines[0].replace(b'"actor":"owner"', b'"actor":"mallory"')
    path.write_bytes(b"".join(lines))
    capsys.readouterr()
    assert main(["log", "verify"]) == 20
    assert "2" in capsys.readouterr().out


def test_unhealthy_gate_refuses_every_action_with_23(gate_home, tmp_path, capsys):      # final review I2
    import sys
    from tesseract_gate.alerts import pending
    home = gate_home.home
    tool, doc = tmp_path / "t.py", tmp_path / "d.txt"
    tool.write_bytes(b"print(1)\n")
    doc.write_bytes(b"text")
    os.chmod(home.keys / "sign.key", 0o644)
    assert main(["status"]) == EXIT_UNHEALTHY
    gate_home.scripted.answers = [SIGN_PASS]
    assert main(["sign", str(tool)]) == EXIT_UNHEALTHY and not (tmp_path / "t.py.gsig").exists()
    gate_home.scripted.answers = ["a reason", SIGN_PASS]
    assert main(["advise", "block", "ab" * 32]) == EXIT_UNHEALTHY
    gate_home.scripted.answers = [ROOT_PASS]
    assert main(["root", "advise", "block", "ab" * 32, "--root-dir", str(gate_home.root_dir)]) == EXIT_UNHEALTHY
    for argv in (["run", "--with", sys.executable, str(tool)], ["in", str(doc)], ["out", str(doc)]):
        assert main(argv) == EXIT_UNHEALTHY, argv
    assert doc.exists()
    assert main(["quarantine", "list"]) == 0 and main(["log", "verify"]) == 0 and main(["attest"]) == 0
    assert "unhealthy" in {a["kind"] for a in pending(home)}
    assert "unhealthy" in capsys.readouterr().err


def test_root_backup_and_check_work_before_enrollment(tmp_path, monkeypatch, fast_kdf, scripted, frozen_now):
    monkeypatch.setenv("GATE_HOME", str(tmp_path / "fresh"))
    device, copy = tmp_path / "root-a", tmp_path / "root-b"
    scripted.answers = [ROOT_PASS, ROOT_PASS]
    assert main(["init", "--root-dir", str(device), "--force"]) == 0
    scripted.answers = [ROOT_PASS, "backup passphrase that is long enough", "backup passphrase that is long enough"]
    assert main(["root", "backup", "--root-dir", str(device), "--to", str(copy), "--force"]) == 0
    scripted.answers = ["backup passphrase that is long enough"]
    assert main(["root", "check", "--root-dir", str(copy)]) == 0
