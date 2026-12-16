import json

from conftest import SIGN_PASS
from factory import T0, put_feed
from tesseract_gate.alerts import pending
from tesseract_gate.cli import EXIT_DENIED, main
from tesseract_gate.crypto import sign_object, verify_object
from tesseract_gate.gate import Gate
from tesseract_gate.keys import kid_in_file, read_service
from tesseract_gate.log import Log, entry_hash
from tesseract_gate.schema import canonical, validate


def manifests(home):
    folder = home.feed / "manifests" / kid_in_file(home.keys / "service.key")
    return [json.loads(p.read_bytes()) for p in sorted(folder.glob("*.json"))]


def test_manifest_fields_and_signature(fleet):
    fleet.use(fleet.laptop.root)
    assert main(["attest"]) == 0
    (m,) = manifests(fleet.laptop)
    validate(m, "manifest")
    assert (m["machine"], m["gate_version"], m["mode"], m["issued_at"]) == ("laptop", "0.1.0", "dev", T0)
    log = Log(fleet.laptop.log_dir, kid_in_file(fleet.laptop.keys / "service.key"))
    assert m["log_tip"]["seq"] <= log.tip()[0]
    entries = {e["seq"]: e for e in log.entries()}
    assert entry_hash(entries[m["log_tip"]["seq"]]) == m["log_tip"]["hash"]
    sv = read_service(fleet.laptop.keys / "service.key")
    assert verify_object(sv.public, m) and len(m["code_digest"]) == 64 and isinstance(m["seqs"], dict)


def test_check_flags_dev_and_policy_mismatch(fleet, capsys):
    fleet.use(fleet.laptop.root)
    assert main(["attest"]) == 0 and main(["feed", "push"]) == 0
    fleet.use(fleet.desktop.root)
    assert main(["feed", "pull"]) == 0
    assert ("attestation_mismatch" in {a["kind"] for a in pending(fleet.desktop)})
    capsys.readouterr()
    assert main(["attest", "--check"]) == EXIT_DENIED
    assert "laptop: dev_mode" in capsys.readouterr().out
    desk = Gate.open(fleet.desktop, T0)
    seqs = {issuer: c.advisories[-1].seq for issuer, c in desk.extra["chains"].items() if c.advisories}
    sv = read_service(fleet.laptop.keys / "service.key")
    lap = Gate.open(fleet.laptop, T0)
    body = dict(manifests(fleet.laptop)[0], seqs=seqs, policy_digest="00" * 64, issued_at=T0 + 1)
    del body["sig"]
    put_feed(fleet.laptop, sign_object(sv, body))
    fleet.use(fleet.laptop.root)
    assert main(["feed", "push"]) == 0
    fleet.use(fleet.desktop.root)
    assert main(["feed", "pull"]) == 0
    capsys.readouterr()
    main(["attest", "--check"])
    assert "laptop: policy_mismatch" in capsys.readouterr().out
    del lap


def test_log_truncation_visible_against_published_manifest(fleet, capsys):
    fleet.use(fleet.laptop.root)
    fleet.scripted.answers = [SIGN_PASS]
    assert main(["attest"]) == 0
    (m,) = manifests(fleet.laptop)
    log_file = fleet.laptop.log_dir / "log.jsonl"
    lines = log_file.read_bytes().splitlines(keepends=True)
    kept = [l for l in lines if json.loads(l)["seq"] < m["log_tip"]["seq"]]
    log_file.write_bytes(b"".join(kept))
    last = json.loads(kept[-1])
    (fleet.laptop.log_dir / "tip.json").write_bytes(canonical({"seq": last["seq"], "hash": entry_hash(last)}))
    capsys.readouterr()
    assert main(["log", "verify"]) == EXIT_DENIED
    assert "manifest" in capsys.readouterr().out
