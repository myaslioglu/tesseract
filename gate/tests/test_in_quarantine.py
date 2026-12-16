import json
import os
from pathlib import Path

import pytest

from conftest import ROOT_PASS, SIGN_PASS
from factory import adv, file_sig, key, put_feed
from tesseract_gate.adapters.files import watch_inbox
from tesseract_gate.cli import EXIT_DENIED, EXIT_QUARANTINED, main
from tesseract_gate.gate import Gate
from tesseract_gate.keys import ROOT_KEY, kid_in_file, read_wrapped
from tesseract_gate.log import Log
from tesseract_gate.quarantine import list_held
from tesseract_gate.schema import canonical, sha256_hex

META_FIELDS = {"sha256", "size", "original_name", "original_path", "received_at", "boundary", "reasons", "rule_ids",
               "advisory_ids", "log_seq"}
EXE = b"MZ\x90\x00 pretend executable"


def last_decision(home):
    return [e for e in Log(home.log_dir, "").entries() if e["event"] == "decision"][-1]


def root(gate_home):
    return read_wrapped(gate_home.root_dir / ROOT_KEY, "root", ROOT_PASS)


def sign_key(gate_home):
    return read_wrapped(gate_home.home.keys / "sign.key", "sign", SIGN_PASS)


def test_in_clean_allowed_and_logged(gate_home, tmp_path):
    f = tmp_path / "notes.txt"
    f.write_bytes(b"hello")
    assert main(["in", str(f)]) == 0 and f.exists()
    d = last_decision(gate_home.home)
    assert (d["verdict"], d["kind"], d["direction"], d["subject"]) == ("allow", "document", "in", "notes.txt")


def test_in_builtin_rule_quarantines(gate_home, tmp_path):
    f = tmp_path / "invoice.pdf.exe"
    f.write_bytes(EXE)
    assert main(["in", str(f)]) == EXIT_QUARANTINED and not f.exists()
    (held,) = list_held(gate_home.home)
    assert held.payload.stat().st_mode & 0o777 == 0o400 and held.payload.read_bytes() == EXE
    assert set(held.meta) == META_FIELDS and held.meta["original_name"] == "invoice.pdf.exe"
    assert held.meta["rule_ids"] == ["double-extension"] and held.meta["sha256"] == sha256_hex(EXE)
    assert held.meta["log_seq"] == last_decision(gate_home.home)["seq"]


def test_in_root_threat_name_quarantines(gate_home, tmp_path):
    put_feed(gate_home.home, adv(root(gate_home), 1, "quarantine_name", {"name": "Bad.PDF"}, expires_at=None))
    f = tmp_path / "bad.pdf"
    f.write_bytes(b"%PDF-1.7 harmless")
    assert main(["in", str(f)]) == EXIT_QUARANTINED


def _gsig(path, sig):
    Path(str(path) + ".gsig").write_bytes(canonical(sig))


def test_in_gsig_cases(gate_home, tmp_path):
    k = sign_key(gate_home)
    data = b"a document"
    cases = []
    ok = tmp_path / "ok.txt"
    ok.write_bytes(data)
    _gsig(ok, file_sig(k, data, name="ok.txt", purpose="provenance"))
    assert main(["in", str(ok)]) == 0
    d = last_decision(gate_home.home)
    assert d["detail"]["signer"] == k.public.kid and d["detail"]["sig_status"] == "accepted"
    false_code = tmp_path / "fc.txt"
    false_code.write_bytes(data)
    _gsig(false_code, file_sig(k, b"other bytes", name="fc.txt", purpose="code"))
    assert main(["in", str(false_code)]) == EXIT_QUARANTINED
    assert last_decision(gate_home.home)["detail"]["evidence"] == "false_signature"
    false_prov = tmp_path / "fp.txt"
    false_prov.write_bytes(data)
    _gsig(false_prov, file_sig(k, b"other bytes", name="fp.txt", purpose="provenance"))
    assert main(["in", str(false_prov)]) == EXIT_QUARANTINED
    assert last_decision(gate_home.home)["detail"]["evidence"] is None
    unknown = tmp_path / "unknown.txt"
    unknown.write_bytes(b"from a stranger")
    _gsig(unknown, file_sig(key(), b"from a stranger", name="unknown.txt"))
    assert main(["in", str(unknown)]) == 0
    assert last_decision(gate_home.home)["detail"]["sig_status"] == "untrusted"
    put_feed(gate_home.home, adv(root(gate_home), 1, "revoke_key", {"kid": k.public.kid, "through_seq": 0},
                                 expires_at=None))
    revoked = tmp_path / "rv.txt"
    revoked.write_bytes(data)
    _gsig(revoked, file_sig(k, data, name="rv.txt", purpose="provenance"))
    assert main(["in", str(revoked)]) == EXIT_QUARANTINED


def test_in_odd_names_and_binary(gate_home, tmp_path):            # Review Focus 2
    deep = tmp_path.joinpath(*(["d" * 250] * 3))           # near PATH_MAX (1024 on macOS)
    deep.mkdir(parents=True)
    paths = [tmp_path / "a\nb.txt", tmp_path / "cod‮gnp.txt", tmp_path / ("n" * 250 + ".txt"),
             deep / "deep.txt", tmp_path / "empty.txt", tmp_path / "random.bin"]
    try:
        weird = tmp_path / os.fsdecode(b"bad\xffname.txt")
        weird.write_bytes(b"x")
        paths.append(weird)
    except OSError:                                                # APFS refuses names that are not UTF-8
        pass
    for p in paths:
        if not p.exists():
            p.write_bytes(os.urandom(1 << 20) if p.name == "random.bin" else (b"" if "empty" in p.name else b"x"))
    for p in paths:
        assert main(["in", str(p)]) in (0, EXIT_DENIED, EXIT_QUARANTINED)
    log = Log(gate_home.home.log_dir, kid_in_file(gate_home.home.keys / "service.key"))
    assert log.verify() == (True, None) and len(list(log.entries())) >= len(paths)
    assert all(len(line.splitlines()) == 1 for line in (gate_home.home.log_dir / "log.jsonl").read_bytes()
               .splitlines(keepends=True))


def test_watch_moves_clean_and_quarantines_bad(gate_home, tmp_path):
    inbox, accepted = gate_home.home.inbox, gate_home.home.accepted
    (inbox / "clean.txt").write_bytes(b"fine")
    (inbox / "invoice.pdf.exe").write_bytes(EXE)
    calls = {"n": 0}

    def stop():
        calls["n"] += 1
        return calls["n"] > 2

    def open_gate():
        return Gate.open(gate_home.home, 1_800_000_000)

    assert watch_inbox(open_gate, inbox, accepted, interval=0.01, stop=stop) == 0
    assert (accepted / "clean.txt").read_bytes() == b"fine" and not (inbox / "clean.txt").exists()
    assert not (inbox / "invoice.pdf.exe").exists() and len(list_held(gate_home.home)) == 1


def _quarantine_exe(tmp_path):
    f = tmp_path / "invoice.pdf.exe"
    f.write_bytes(EXE)
    assert main(["in", str(f)]) == EXIT_QUARANTINED
    return f


def test_release_machine_held(gate_home, tmp_path):
    f = _quarantine_exe(tmp_path)
    sha = sha256_hex(EXE)
    gate_home.scripted.answers = [sha, SIGN_PASS]
    assert main(["quarantine", "release", sha[:12]]) == 0
    assert f.read_bytes() == EXE and list_held(gate_home.home) == []
    assert (gate_home.home.local / "releases" / f"{sha}.json").exists()
    assert main(["in", str(f)]) == 0
    assert "released_locally" in last_decision(gate_home.home)["reasons"]


def test_release_root_held_refused(gate_home, tmp_path, capsys):
    put_feed(gate_home.home, adv(root(gate_home), 1, "quarantine_name", {"name": "bad.pdf"}, expires_at=None))
    f = tmp_path / "bad.pdf"
    f.write_bytes(b"%PDF-1.7 harmless")
    assert main(["in", str(f)]) == EXIT_QUARANTINED
    capsys.readouterr()
    assert main(["quarantine", "release", sha256_hex(b"%PDF-1.7 harmless")[:12]]) == EXIT_DENIED
    assert "only the root can cancel this block" in capsys.readouterr().err


def test_release_object_edit_is_ignored(gate_home, tmp_path):
    f = _quarantine_exe(tmp_path)
    sha = sha256_hex(EXE)
    gate_home.scripted.answers = [sha, SIGN_PASS]
    assert main(["quarantine", "release", sha[:12]]) == 0
    release = gate_home.home.local / "releases" / f"{sha}.json"
    obj = json.loads(release.read_bytes())
    obj["created_at"] += 1
    release.write_bytes(canonical(obj))
    assert main(["in", str(f)]) == EXIT_QUARANTINED


def test_purge_needs_typed_digest(gate_home, tmp_path):
    _quarantine_exe(tmp_path)
    sha = sha256_hex(EXE)
    gate_home.scripted.answers = ["0" * 64]
    assert main(["quarantine", "purge", sha[:12]]) == EXIT_DENIED and len(list_held(gate_home.home)) == 1
    gate_home.scripted.answers = [sha]
    assert main(["quarantine", "purge", sha[:12]]) == 0 and list_held(gate_home.home) == []


def test_quarantine_list_and_show(gate_home, tmp_path, capsys):
    _quarantine_exe(tmp_path)
    capsys.readouterr()
    assert main(["quarantine", "list"]) == 0
    out = capsys.readouterr().out
    assert sha256_hex(EXE)[:16] in out and "invoice.pdf.exe" in out
    assert main(["quarantine", "show", sha256_hex(EXE)[:12]]) == 0
    assert "double-extension" in capsys.readouterr().out
    assert main(["quarantine", "show", "abc"]) == 2


def test_companion_probe_survives_a_name_too_long(gate_home, tmp_path, monkeypatch):
    """Python 3.11's Path.is_file/exists raise ENAMETOOLONG where later versions return False."""
    import errno
    import pathlib
    real_is_file, real_exists = pathlib.Path.is_file, pathlib.Path.exists

    def strict(real):
        def probe(self, *args, **kwargs):
            if len(self.name.encode()) > 255:
                raise OSError(errno.ENAMETOOLONG, "File name too long", str(self))
            return real(self, *args, **kwargs)
        return probe

    f = tmp_path / ("n" * 251 + ".txt")
    f.write_bytes(b"x")
    monkeypatch.setattr(pathlib.Path, "is_file", strict(real_is_file))
    monkeypatch.setattr(pathlib.Path, "exists", strict(real_exists))
    assert main(["in", str(f)]) == 0
    gate_home.scripted.tty = False
    assert main(["run", "--with", "python3", str(f)]) in (EXIT_DENIED, 22)


def test_visible_escapes_what_a_terminal_would_obey():                              # final review I5, I6
    from tesseract_gate.prompts import visible
    shown = visible("bad\udcffname\x1b[2K‮\n\tok é.txt")
    assert shown == "bad\\udcffname\\x1b[2K\\u202e\\x0a\tok é.txt"
    shown.encode("utf-8")


def test_names_are_shown_escaped(gate_home, tmp_path, capfd):                     # final review I6
    f = tmp_path / "a\x1b[2Kb\nc.txt"
    f.write_bytes(b"text")
    capfd.readouterr()
    assert main(["in", str(f)]) == 0
    out, err = capfd.readouterr()
    assert "\x1b" not in out + err and "a\\x1b[2Kb\\x0ac.txt" in out


def test_undecodable_name_does_not_crash(gate_home, tmp_path, monkeypatch):        # final review I6
    import io
    import sys
    raw = os.fsencode(str(tmp_path)) + b"/bad\xffname.txt"
    try:
        fd = os.open(raw, os.O_WRONLY | os.O_CREAT, 0o600)
    except OSError:
        pytest.skip("this filesystem refuses names that are not UTF-8")
    os.write(fd, b"text")
    os.close(fd)
    stream = io.TextIOWrapper(io.BytesIO(), encoding="utf-8", errors="strict")
    monkeypatch.setattr(sys, "stdout", stream)
    assert main(["in", os.fsdecode(raw)]) == 0
    stream.flush()
    assert b"bad\\udcffname.txt" in stream.buffer.getvalue()


def test_watch_sends_alerts_and_decides_a_denied_file_once(gate_home, tmp_path, monkeypatch, fake_gh):   # I7
    import time as time_module
    from tesseract_gate.adapters import files as files_module
    home = gate_home.home
    home.config_file.write_text('release_repo = "owner/gate-feed"\n')
    (home.inbox / "invoice.pdf.exe").write_bytes(EXE)
    unreadable = home.inbox / "locked.txt"
    unreadable.write_bytes(b"secret plans")
    os.chmod(unreadable, 0)
    (home.inbox / "boom.txt").write_bytes(b"x")
    (home.inbox / "clean.txt").write_bytes(b"fine")
    real_check_in = files_module.check_in

    def flaky(gate, paths, **kw):
        if paths[0].name == "boom.txt":
            raise RuntimeError("boom")
        return real_check_in(gate, paths, **kw)

    monkeypatch.setattr(files_module, "check_in", flaky)
    sleeps, sent_while_watching = {"n": 0}, []

    def fake_sleep(_):
        sleeps["n"] += 1
        if sleeps["n"] == 3:
            sent_while_watching.append(fake_gh.exists() and len(fake_gh.read_text().splitlines()))
        if sleeps["n"] >= 5:
            raise KeyboardInterrupt

    monkeypatch.setattr(time_module, "sleep", fake_sleep)
    try:
        assert main(["in", "--watch"]) == 0
    finally:
        os.chmod(unreadable, 0o600)
    assert sent_while_watching and sent_while_watching[0]                # alerts went out during the watch
    decisions = [e for e in Log(home.log_dir, "").entries() if e["event"] == "decision" and e["subject"] == "locked.txt"]
    assert len(decisions) == 1                                          # a denied file is decided once
    assert (home.accepted / "clean.txt").exists() and (home.inbox / "boom.txt").exists()
