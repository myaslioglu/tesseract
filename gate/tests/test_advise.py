import json
import sys
from pathlib import Path

from conftest import ROOT_PASS, SIGN_PASS
from factory import DAY, T0, adv, file_sig, put_feed
from tesseract_gate.advisory import trust_statements
from tesseract_gate.alerts import pending
from tesseract_gate.cli import EXIT_DENIED, EXIT_OWNER_NEEDED, EXIT_USAGE, main
from tesseract_gate.crypto import sign_object
from tesseract_gate.gate import Gate
from tesseract_gate.keys import ROOT_KEY, kid_in_file, read_wrapped
from tesseract_gate.schema import canonical, object_id, sha256_hex


def sk(home):
    return read_wrapped(home.keys / "sign.key", "sign", SIGN_PASS)


def service_dir(home):
    return home.feed / "advisories" / kid_in_file(home.keys / "service.key")


def advisories(folder: Path):
    return [json.loads(p.read_bytes()) for p in sorted(folder.glob("*.json"))] if folder.is_dir() else []


def on(fleet, home):
    fleet.use(home.root)
    return home


def write(path: Path, data: bytes, sig=None):
    path.write_bytes(data)
    if sig is not None:
        Path(str(path) + ".gsig").write_bytes(canonical(sig))
    return path


def run(path):
    return main(["run", "--with", sys.executable, str(path)])


def test_e1_at_run_issues_block(fleet, tmp_path):
    d = on(fleet, fleet.desktop)
    good, evil = b"print('good')\n", b"print('evil')\n"
    s = write(tmp_path / "s.py", evil, file_sig(sk(d), good, name="s.py"))
    assert run(s) == EXIT_DENIED
    (obj,) = advisories(service_dir(d))
    assert obj["seq"] == 1 and obj["action"] == "block_hash"
    assert obj["args"] == {"sha256": sha256_hex(evil), "evidence": "false_signature", "claimed": sha256_hex(good)}
    assert obj["expires_at"] - obj["issued_at"] == 30 * DAY
    assert "advisory_issued" in {a["kind"] for a in pending(d)}


def test_e1_bundle_each_mismatching_file(fleet, tmp_path):
    d = on(fleet, fleet.desktop)
    app = tmp_path / "app"
    app.mkdir()
    (app / "main.py").write_bytes(b"import helper\n")
    (app / "helper.py").write_bytes(b"X = 1\n")
    fleet.scripted.answers = [SIGN_PASS]
    assert main(["sign", "--bundle", str(app)]) == 0
    (app / "helper.py").write_bytes(b"X = 2\n")
    assert run(app / "main.py") == EXIT_DENIED
    (obj,) = advisories(service_dir(d))
    assert obj["args"] == {"sha256": sha256_hex(b"X = 2\n"), "evidence": "false_signature",
                           "claimed": sha256_hex(b"X = 1\n")}


def test_e1_at_in_only_for_code_purpose_gsig(fleet, tmp_path):
    d = on(fleet, fleet.desktop)
    doc = write(tmp_path / "doc.txt", b"text", file_sig(sk(d), b"other", name="doc.txt", purpose="provenance"))
    assert main(["in", str(doc)]) == 21 and advisories(service_dir(d)) == []
    code = write(tmp_path / "doc2.txt", b"text 2", file_sig(sk(d), b"other", name="doc2.txt", purpose="code"))
    assert main(["in", str(code)]) == 21 and len(advisories(service_dir(d))) == 1


def test_no_issue_when_accepted_signature_stored(fleet, tmp_path):
    d = on(fleet, fleet.desktop)
    s = write(tmp_path / "s.py", b"print(1)\n")
    fleet.scripted.answers = [SIGN_PASS]
    assert main(["sign", str(s)]) == 0
    write(s, b"print(1)\n", file_sig(sk(d), b"print(2)\n", name="s.py"))
    assert run(s) == EXIT_DENIED and advisories(service_dir(d)) == []


def test_no_issue_when_released_locally(fleet, tmp_path):
    d = on(fleet, fleet.desktop)
    data = b"print(3)\n"
    releases = d.local / "releases"
    releases.mkdir(parents=True, exist_ok=True)
    rel = sign_object(sk(d), {"v": 1, "type": "local_release", "sha256": sha256_hex(data), "created_at": T0})
    (releases / f"{sha256_hex(data)}.json").write_bytes(canonical(rel))
    s = write(tmp_path / "s.py", data, file_sig(sk(d), b"other\n", name="s.py"))
    assert run(s) == EXIT_DENIED and advisories(service_dir(d)) == []


def test_renewal_window(fleet, tmp_path):
    d = on(fleet, fleet.desktop)
    s = write(tmp_path / "s.py", b"evil\n", file_sig(sk(d), b"good\n", name="s.py"))
    run(s)
    fleet.set_now(T0 + 10 * DAY)
    run(s)
    assert len(advisories(service_dir(d))) == 1
    fleet.set_now(T0 + 21 * DAY)
    run(s)
    objs = advisories(service_dir(d))
    assert len(objs) == 2 and objs[1]["seq"] == 2 and objs[1]["prev"] == object_id(objs[0])


def test_arrival_without_false_signature_never_renews(fleet, tmp_path):
    d = on(fleet, fleet.desktop)
    s = write(tmp_path / "s.py", b"evil\n", file_sig(sk(d), b"good\n", name="s.py"))
    run(s)
    Path(str(s) + ".gsig").unlink()
    fleet.set_now(T0 + 25 * DAY)
    fleet.scripted.tty = False
    assert run(s) == EXIT_DENIED
    assert len(advisories(service_dir(d))) == 1


def test_daily_cap_then_alert(fleet, tmp_path):
    d = on(fleet, fleet.desktop)
    wrong = file_sig(sk(d), b"the one that was signed\n", name="x.py")
    for i in range(21):
        run(write(tmp_path / f"x{i}.py", f"print({i})\n".encode(), wrong))
    assert len(advisories(service_dir(d))) == 20
    assert [a["kind"] for a in pending(d)].count("cap_reached") == 1


def test_no_advisory_from_guesses(fleet, tmp_path):
    d = on(fleet, fleet.desktop)
    main(["in", str(write(tmp_path / "invoice.pdf.exe", b"MZ"))])
    root = read_wrapped(fleet.root_dir / ROOT_KEY, "root", ROOT_PASS)
    put_feed(d, adv(root, 1, "quarantine_name", {"name": "bad.txt"}, expires_at=None))
    main(["in", str(write(tmp_path / "bad.txt", b"x"))])
    main(["out", str(write(tmp_path / "leak.txt", b"AKIAIOSFODNN7EXAMPLE"))])
    main(["in", str(write(tmp_path / "doc.txt", b"d", file_sig(sk(d), b"e", name="doc.txt", purpose="provenance")))])
    assert advisories(service_dir(d)) == []


def test_manual_bounds(fleet):
    d = on(fleet, fleet.desktop)
    fleet.scripted.answers = ["a reason"]
    assert main(["advise", "name", "a*.exe"]) == EXIT_USAGE
    assert main(["advise", "literal", "00" * 15]) == EXIT_USAGE
    fleet.scripted.answers = ["seen in a phishing mail", SIGN_PASS]
    assert main(["advise", "name", "invoice.pdf.exe"]) == 0
    sign_dir = d.feed / "advisories" / kid_in_file(d.keys / "sign.key")
    (obj,) = advisories(sign_dir)
    assert obj["args"] == {"name": "invoice.pdf.exe"} and obj["expires_at"] - obj["issued_at"] == 30 * DAY
    for path in d.feed.rglob("*"):
        if path.is_file():
            assert b"phishing" not in path.read_bytes()


def test_manual_needs_terminal_and_passphrase(fleet):
    on(fleet, fleet.desktop)
    fleet.scripted.answers = ["a reason", "wrong passphrase, quite long though"]
    assert main(["advise", "name", "x.exe"]) == EXIT_USAGE
    fleet.scripted.tty = False
    assert main(["advise", "name", "x.exe"]) == EXIT_OWNER_NEEDED


def test_renew_and_revoke_self(fleet):
    d = on(fleet, fleet.desktop)
    fleet.scripted.answers = ["a reason", SIGN_PASS]
    assert main(["advise", "name", "x.exe"]) == 0
    sign_dir = d.feed / "advisories" / kid_in_file(d.keys / "sign.key")
    first = advisories(sign_dir)[0]
    fleet.set_now(T0 + 25 * DAY)
    fleet.scripted.answers = [SIGN_PASS]
    assert main(["advise", "--renew", object_id(first)]) == 0
    assert advisories(sign_dir)[1]["args"] == first["args"]
    fleet.scripted.answers = ["revoke desktop", SIGN_PASS]
    assert main(["advise", "revoke-self"]) == 0
    g = Gate.open(d, T0 + 25 * DAY)
    revoked, _ = trust_statements(g.extra["chains"], g.state.trust.roots)
    assert kid_in_file(d.keys / "sign.key") in revoked and kid_in_file(d.keys / "service.key") in revoked


def test_paired_signature_poisoning(fleet, tmp_path):
    lap = fleet.laptop
    lk = sk(lap)
    s_bytes, t_bytes = b"print('S')\n", b"print('T')\n"
    (tmp_path / "lap").mkdir()
    (tmp_path / "desk").mkdir()
    s_lap = write(tmp_path / "lap" / "s.py", s_bytes, file_sig(lk, s_bytes, name="s.py"))
    on(fleet, fleet.desktop)
    assert main(["feed", "pull"]) == 0                     # the desktop learns the laptop's certificates
    s_desk = write(tmp_path / "desk" / "s.py", s_bytes, file_sig(lk, t_bytes, name="s.py"))
    assert run(s_desk) == EXIT_DENIED
    assert len(advisories(service_dir(fleet.desktop))) == 1
    on(fleet, lap)
    assert main(["feed", "pull"]) == 0
    assert sha256_hex(s_bytes) in Gate.open(lap, T0).state.effective.blocks
    assert run(s_lap) == 0


def test_renew_takes_the_printed_short_id(fleet, capsys):
    on(fleet, fleet.desktop)
    fleet.scripted.answers = ["a reason", SIGN_PASS]
    capsys.readouterr()
    assert main(["advise", "name", "x.exe"]) == 0
    short = capsys.readouterr().out.split("issued ", 1)[1].split()[0]
    assert len(short) == 16
    fleet.scripted.answers = [SIGN_PASS]
    assert main(["advise", "--renew", short]) == 0
    assert main(["advise", "--renew", short[:11]]) == EXIT_USAGE            # too short to name one advisory
    assert main(["advise", "--renew", "0" * 16]) == EXIT_USAGE
