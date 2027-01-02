import json
import os
import sys

from conftest import ROOT_PASS, SIGN_PASS
from factory import DAY, T0, adv, cert, file_sig, key, put_feed
from tesseract_gate.cli import EXIT_DENIED, EXIT_USAGE, main
from tesseract_gate.enroll import request_fingerprint
from tesseract_gate.gate import Gate
from tesseract_gate.keys import ROOT_KEY, kid_in_file, read_service, read_wrapped
from tesseract_gate.schema import canonical, object_id, sha256_hex


def export(fleet, tmp_path, name="req.json"):
    fleet.use(fleet.laptop.root)
    assert main(["retire", "--export", str(tmp_path / name)]) == 0
    return json.loads((tmp_path / name).read_bytes())


def root_retire(fleet, tmp_path, request, name="req.json"):
    fleet.use(fleet.laptop.root)
    fleet.scripted.answers = [request_fingerprint(request)[:16], ROOT_PASS]
    return main(["root", "retire", str(tmp_path / name), "--root-dir", str(fleet.root_dir)])


def sign_on_laptop(fleet, path, data):
    path.write_bytes(data)
    fleet.use(fleet.laptop.root)
    fleet.scripted.answers = [SIGN_PASS]
    assert main(["sign", str(path)]) == 0


def test_export_lists_signatures_and_seqs(fleet, tmp_path):
    sign_on_laptop(fleet, tmp_path / "a.py", b"print('a')\n")
    out = tmp_path / "doc.txt"
    out.write_bytes(b"a report")
    fleet.scripted.answers = [SIGN_PASS]
    assert main(["out", str(out)]) == 0
    request = export(fleet, tmp_path)
    ids = [object_id(json.loads((tmp_path / "a.py.gsig").read_bytes())),
           object_id(json.loads((tmp_path / "doc.txt.gsig").read_bytes()))]
    assert request["sig_ids"] == sorted(ids) and request["machine"] == "laptop"
    assert {k["role"]: k["through_seq"] for k in request["keys"]} == {"sign": 0, "service": 0}


def test_export_refuses_broken_log(fleet, tmp_path):
    path = fleet.laptop.log_dir / "log.jsonl"
    lines = path.read_bytes().splitlines(keepends=True)
    lines[0] = lines[0].replace(b'"actor":"owner"', b'"actor":"other"')
    path.write_bytes(b"".join(lines))
    fleet.use(fleet.laptop.root)
    assert main(["retire", "--export", str(tmp_path / "req.json")]) == EXIT_DENIED


def test_retired_listed_signature_works_elsewhere_after_expiry(fleet, tmp_path, capfd):
    early = tmp_path / "early.py"
    sign_on_laptop(fleet, early, b"print('before retirement')\n")
    request = export(fleet, tmp_path)
    assert root_retire(fleet, tmp_path, request) == 0
    lk = read_wrapped(fleet.laptop.keys / "sign.key", "sign", SIGN_PASS)
    late = tmp_path / "late.py"
    late.write_bytes(b"print('after')\n")
    (tmp_path / "late.py.gsig").write_bytes(canonical(file_sig(lk, b"print('after')\n", name="late.py")))
    fleet.set_now(T0 + 400 * DAY)
    fleet.use(fleet.desktop.root)
    assert main(["feed", "pull"]) == 0
    capfd.readouterr()
    assert main(["run", "--with", sys.executable, str(early)]) == 0
    assert "before retirement" in capfd.readouterr().out
    assert main(["run", "--with", sys.executable, str(late)]) == EXIT_DENIED
    assert "retired_unlisted" in "".join(capfd.readouterr())


def test_service_key_retired_without_list_and_chain_cut(fleet, tmp_path):
    sv = read_service(fleet.laptop.keys / "service.key")
    one = adv(sv, 1, "block_hash", {"sha256": "a1" * 32, "evidence": "false_signature", "claimed": None})
    two = adv(sv, 2, "block_hash", {"sha256": "a2" * 32, "evidence": "false_signature", "claimed": None},
              prev=object_id(one))
    put_feed(fleet.laptop, one, two)
    request = export(fleet, tmp_path)
    assert {k["role"]: k["through_seq"] for k in request["keys"]}["service"] == 2
    assert root_retire(fleet, tmp_path, request) == 0
    three = adv(sv, 3, "block_hash", {"sha256": "a3" * 32, "evidence": "false_signature", "claimed": None},
                prev=object_id(two))
    put_feed(fleet.laptop, three)
    fleet.use(fleet.laptop.root)
    assert main(["feed", "push"]) == 0
    fleet.use(fleet.desktop.root)
    assert main(["feed", "pull"]) == 0
    g = Gate.open(fleet.desktop, T0)
    retire_args = [a.args for c in g.extra["chains"].values() for a in c.advisories if a.action == "retire_key"]
    assert {"kid": sv.public.kid, "through_seq": 2, "list_sha256": None} in retire_args
    assert {"a1" * 32, "a2" * 32} <= set(g.state.effective.blocks) and "a3" * 32 not in g.state.effective.blocks
    assert (object_id(three), "past_through_seq") in g.state.effective.ignored


def test_external_cannot_be_retired(fleet, tmp_path):
    root = read_wrapped(fleet.root_dir / ROOT_KEY, "root", ROOT_PASS)
    ext = key()
    put_feed(fleet.laptop, cert(root, ext, role="external", machine="partner"))
    request = {"v": 1, "type": "retire_request", "machine": "partner", "made_at": T0,
               "keys": [{"kid": ext.public.kid, "role": "sign", "through_seq": 0}], "sig_ids": []}
    (tmp_path / "ext.json").write_bytes(canonical(request))
    assert root_retire(fleet, tmp_path, request, "ext.json") == EXIT_USAGE


def test_list_over_1mib_reads_and_mismatch_refused(fleet, tmp_path, capfd):
    early = tmp_path / "early.py"
    sign_on_laptop(fleet, early, b"print('listed among many')\n")
    request = export(fleet, tmp_path)
    request["sig_ids"] = sorted(set(request["sig_ids"]) | {os.urandom(32).hex() for _ in range(20_000)})
    (tmp_path / "req.json").write_bytes(canonical(request))
    assert root_retire(fleet, tmp_path, request) == 0
    sign_kid = kid_in_file(fleet.laptop.keys / "sign.key")
    assert (fleet.laptop.feed / "retired" / f"{sign_kid}.json").stat().st_size > 1 << 20
    fleet.use(fleet.desktop.root)
    assert main(["feed", "pull"]) == 0
    capfd.readouterr()
    assert main(["run", "--with", sys.executable, str(early)]) == 0
    clone = tmp_path / "attacker"
    fleet.git("clone", "-q", str(fleet.remote), str(clone))
    listed = clone / "retired" / f"{sign_kid}.json"
    data = json.loads(listed.read_bytes())
    listed.write_bytes(canonical(data[:-1]))
    fleet.git("-C", str(clone), "commit", "-qam", "drop one id")
    fleet.git("-C", str(clone), "push", "-q", "origin", "HEAD:main")
    assert main(["feed", "pull"]) == 0
    assert main(["run", "--with", sys.executable, str(early)]) == EXIT_DENIED
    assert "retired_unlisted" in "".join(capfd.readouterr())
