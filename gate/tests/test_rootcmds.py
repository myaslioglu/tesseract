import json
import sys
from pathlib import Path

from conftest import ROOT_PASS, SIGN_PASS
from factory import DAY, T0, adv, cert, file_sig, put_feed
from tesseract_gate.cli import EXIT_DENIED, EXIT_USAGE, main
from tesseract_gate.crypto import PrivateKey, sign_object
from tesseract_gate.enroll import request_fingerprint
from tesseract_gate.gate import Gate
from tesseract_gate.keys import ROOT_KEY, ROOT_PUB, kid_in_file, pin_object, read_pin, read_wrapped
from tesseract_gate.log import Log
from tesseract_gate.policy import DEFAULT_POLICY, policy_to_dict
from tesseract_gate.schema import canonical, object_id

NEW_PASS = "the new root passphrase is long enough"


def root_kid(fleet):
    return read_pin(fleet.laptop.pin_file)[0].kid


def root_chain(home, kid):
    folder = home.feed / "advisories" / kid
    return [json.loads(p.read_bytes()) for p in sorted(folder.glob("*.json"))]


def root_advise(fleet, *args, answers=(ROOT_PASS,)):
    fleet.use(fleet.laptop.root)
    fleet.scripted.answers = list(answers)
    return main(["root", "advise", *args, "--root-dir", str(fleet.root_dir)])


def pull(fleet, home):
    fleet.use(home.root)
    assert main(["feed", "pull"]) == 0
    return Gate.open(home, fleet_now(fleet))


def fleet_now(fleet):
    from tesseract_gate import clock
    return clock.now()


def test_root_advise_any_action_with_and_without_expiry(fleet):
    assert root_advise(fleet, "block", "ab" * 32) == 0
    assert root_advise(fleet, "name", "x.exe", "--expires-days", "5") == 0
    chain = root_chain(fleet.laptop, root_kid(fleet))
    assert [o["action"] for o in chain] == ["block_hash", "quarantine_name"]
    assert chain[0]["expires_at"] is None and chain[1]["expires_at"] == T0 + 5 * DAY
    assert root_advise(fleet, "revoke-release", "1.0.0", "--expires-days", "5") == EXIT_USAGE
    g = pull(fleet, fleet.desktop)
    assert "ab" * 32 in g.state.effective.blocks and "x.exe" in g.state.effective.names


def test_revoke_key_proposes_through_seq_and_cuts_chain(fleet, capsys):
    lk = read_wrapped(fleet.laptop.keys / "sign.key", "sign", SIGN_PASS)
    objs, prev = [], lk.public.kid
    for i in range(3):
        o = adv(lk, i + 1, "block_hash", {"sha256": f"{i + 1:064x}", "evidence": "manual", "claimed": None}, prev=prev)
        objs.append(o)
        prev = object_id(o)
    put_feed(fleet.laptop, *objs)
    capsys.readouterr()
    assert root_advise(fleet, "revoke-key", lk.public.kid, answers=("2", ROOT_PASS)) == 0
    assert "proposed through_seq: 3" in capsys.readouterr().out
    g = pull(fleet, fleet.desktop)
    assert set(g.state.effective.blocks) == {f"{1:064x}", f"{2:064x}"}
    assert (object_id(objs[2]), "past_through_seq") in g.state.effective.ignored


def test_cancel_by_ids_and_by_issuer(fleet):
    assert root_advise(fleet, "block", "11" * 32) == 0
    assert root_advise(fleet, "block", "22" * 32) == 0
    first = object_id(root_chain(fleet.laptop, root_kid(fleet))[0])
    assert root_advise(fleet, "cancel", "--ids", first) == 0
    g = pull(fleet, fleet.desktop)
    assert set(g.state.effective.blocks) == {"22" * 32}
    assert root_advise(fleet, "cancel", "--issuer", root_kid(fleet), "--through-seq", "2") == 0
    assert pull(fleet, fleet.desktop).state.effective.blocks == {}


def test_set_policy_applies_after_pull(fleet, tmp_path):
    policy = tmp_path / "policy.json"
    policy.write_text(json.dumps(dict(policy_to_dict(DEFAULT_POLICY), max_feed_age_days=3)))
    assert root_advise(fleet, "set-policy", str(policy)) == 0
    assert pull(fleet, fleet.desktop).state.effective.policy.max_feed_age_days == 3


def test_renew_keeps_signatures_and_refuses_revoked_retired(fleet, tmp_path, capfd):
    desk_sign = kid_in_file(fleet.desktop.keys / "sign.key")
    fleet.use(fleet.desktop.root)
    s = tmp_path / "s.py"
    s.write_bytes(b"print('renewed')\n")
    fleet.scripted.answers = [SIGN_PASS]
    assert main(["sign", str(s)]) == 0
    assert main(["feed", "push"]) == 0
    fleet.set_now(T0 + 300 * DAY)
    fleet.use(fleet.laptop.root)
    assert main(["feed", "pull"]) == 0
    fleet.scripted.answers = [ROOT_PASS]
    assert main(["root", "certify", "--renew", desk_sign, "--root-dir", str(fleet.root_dir)]) == 0
    fleet.set_now(T0 + 400 * DAY)
    fleet.use(fleet.desktop.root)
    assert main(["feed", "pull"]) == 0
    capfd.readouterr()
    assert main(["run", "--with", sys.executable, str(s)]) == 0 and "renewed" in capfd.readouterr().out
    assert root_advise(fleet, "revoke-key", desk_sign, answers=("", ROOT_PASS)) == 0
    fleet.scripted.answers = [ROOT_PASS]
    assert main(["root", "certify", "--renew", desk_sign, "--root-dir", str(fleet.root_dir)]) == EXIT_USAGE


def test_rotate_root(fleet, tmp_path, capfd):
    old_kid = root_kid(fleet)
    new_dir = tmp_path / "newroot"
    fleet.use(fleet.desktop.root)
    assert main(["feed", "push"]) == 0                 # every machine's certificates are in the feed first
    fleet.use(fleet.laptop.root)
    assert main(["feed", "pull"]) == 0
    fleet.scripted.answers = [ROOT_PASS, NEW_PASS, NEW_PASS]
    assert main(["root", "rotate", "--root-dir", str(fleet.root_dir), "--new-root-dir", str(new_dir),
                 "--force"]) == 0
    new_kid = read_pin(new_dir / ROOT_PUB)[0].kid
    assert read_pin(fleet.laptop.pin_file)[0].kid == new_kid
    g = pull(fleet, fleet.desktop)
    pin_pub, pin = read_pin(fleet.desktop.pin_file)
    assert pin_pub.kid == new_kid and pin["previous"] == [old_kid] and g.state.healthy
    assert any(e["event"] == "root_rotated" for e in Log(fleet.desktop.log_dir, "").entries())
    old_root = read_wrapped(fleet.root_dir / ROOT_KEY, "root", ROOT_PASS)
    stray = PrivateKey.generate("ed25519+mldsa65")
    late_cert = sign_object(old_root, {"v": 1, "type": "cert", "serial": "cd" * 16, "kid": stray.public.kid,
                                       "suite": stray.suite, "pub": stray.public.to_json(), "machine": "stray",
                                       "role": "sign", "not_before": T0, "not_after": T0 + DAY})
    chain = root_chain(fleet.laptop, old_kid)
    late = adv(old_root, len(chain) + 1, "block_hash", {"sha256": "ee" * 32, "evidence": "manual", "claimed": None},
               prev=object_id(chain[-1]), expires_at=None)
    put_feed(fleet.laptop, late_cert, late)
    fleet.use(fleet.laptop.root)
    assert main(["feed", "push"]) == 0
    g = pull(fleet, fleet.desktop)
    assert stray.public.kid not in g.state.trust.certs
    assert (object_id(late), "after_rotation") in g.state.effective.ignored
    s = tmp_path / "s.py"
    s.write_bytes(b"print('after rotation')\n")
    fleet.scripted.answers = [SIGN_PASS]
    assert main(["sign", str(s)]) == 0
    capfd.readouterr()
    assert main(["run", "--with", sys.executable, str(s)]) == 0 and "after rotation" in capfd.readouterr().out


def test_enroll_reroot_needs_typed_fingerprint(fleet, tmp_path):
    new_root = PrivateKey.generate("ed25519+mldsa87")
    pub_file = tmp_path / "new.pub.json"
    pub_file.write_bytes(canonical(pin_object(new_root.public)))
    fleet.use(fleet.desktop.root)
    before = fleet.desktop.pin_file.read_bytes()
    fleet.scripted.answers = ["0" * 16]
    assert main(["enroll", "--reroot", "--root-pub", str(pub_file)]) == EXIT_USAGE
    assert fleet.desktop.pin_file.read_bytes() == before
    fleet.scripted.answers = [new_root.public.kid[:16]]
    request = tmp_path / "req.json"
    assert main(["enroll", "--reroot", "--root-pub", str(pub_file), "--request-out", str(request)]) == 0
    assert read_pin(fleet.desktop.pin_file)[0].kid == new_root.public.kid
    assert list(fleet.desktop.certs.rglob("*.json")) == [] and request.exists()
    assert [e for e in Log(fleet.desktop.log_dir, "").entries()][-1]["event"] == "reroot"


def test_rotation_keeps_every_key_and_its_chain(fleet, tmp_path, capfd):
    """C1/I1: rotate after a revoked, a self-revoked, a lapsed and a retired key; the fleet still syncs."""
    old_root = read_wrapped(fleet.root_dir / ROOT_KEY, "root", ROOT_PASS)
    k_rev, k_self, k_old = (PrivateKey.generate("ed25519+mldsa65") for _ in range(3))
    c_rev, c_self = cert(old_root, k_rev, machine="stolen"), cert(old_root, k_self, machine="gone")
    c_old = cert(old_root, k_old, machine="old", nb=T0 - 400 * DAY, na=T0 - 30 * DAY)
    a_rev = adv(k_rev, 1, "block_hash", {"sha256": "aa" * 32, "evidence": "manual", "claimed": None}, cert=c_rev)
    a_self = adv(k_self, 1, "quarantine_name", {"name": "x.exe"}, cert=c_self)
    a_self2 = adv(k_self, 2, "revoke_self", {}, prev=object_id(a_self), expires_at=None, cert=c_self)
    a_old = adv(k_old, 1, "quarantine_name", {"name": "y.exe"}, issued_at=T0 - 40 * DAY, expires_at=T0 - 11 * DAY,
                cert=c_old)
    put_feed(fleet.laptop, c_rev, c_self, c_old, a_rev, a_self, a_self2, a_old)
    fleet.use(fleet.laptop.root)
    assert main(["feed", "push"]) == 0
    assert root_advise(fleet, "revoke-key", k_rev.public.kid, answers=("", ROOT_PASS)) == 0
    revoked_sig = tmp_path / "rv.py"
    revoked_sig.write_bytes(b"print('revoked')\n")
    (tmp_path / "rv.py.gsig").write_bytes(canonical(file_sig(k_rev, b"print('revoked')\n", name="rv.py",
                                                            cert=c_rev)))
    listed = tmp_path / "s.py"
    listed.write_bytes(b"print('listed')\n")
    fleet.use(fleet.desktop.root)
    fleet.scripted.answers = [SIGN_PASS]
    assert main(["sign", str(listed)]) == 0
    assert main(["feed", "push"]) == 0
    assert main(["retire", "--export", str(tmp_path / "req.json")]) == 0
    request = json.loads((tmp_path / "req.json").read_bytes())
    fleet.use(fleet.laptop.root)
    fleet.scripted.answers = [request_fingerprint(request)[:16], ROOT_PASS]
    assert main(["root", "retire", str(tmp_path / "req.json"), "--root-dir", str(fleet.root_dir)]) == 0
    desk_sign = kid_in_file(fleet.desktop.keys / "sign.key")
    kids = (k_rev.public.kid, k_self.public.kid, k_old.public.kid, desk_sign)
    g = pull(fleet, fleet.desktop)
    before = ([g.state.trust.standing(k, T0) for k in kids],
              {k: len(c.advisories) for k, c in g.extra["chains"].items() if k in kids})
    assert before[0] == ["revoked", "revoked", "lapsed", "retired"]

    fleet.use(fleet.laptop.root)
    assert main(["feed", "pull"]) == 0
    fleet.scripted.answers = [ROOT_PASS, NEW_PASS, NEW_PASS]
    assert main(["root", "rotate", "--root-dir", str(fleet.root_dir), "--new-root-dir", str(tmp_path / "newroot"),
                 "--force"]) == 0
    g = pull(fleet, fleet.desktop)                       # asserts the pull is not refused as a rollback
    after = ([g.state.trust.standing(k, T0) for k in kids],
             {k: len(c.advisories) for k, c in g.extra["chains"].items() if k in kids})
    assert after == before
    assert "aa" * 32 in g.state.effective.blocks         # a revoked key's earlier tightening stays (spec §3)
    fleet.use(fleet.laptop.root)
    assert main(["feed", "pull"]) == 0
    fleet.scripted.tty = False
    capfd.readouterr()
    assert main(["run", "--with", sys.executable, str(listed)]) == 0 and "listed" in capfd.readouterr().out
    assert main(["run", "--with", sys.executable, str(revoked_sig)]) == EXIT_DENIED
    assert "revoked_signature" in capfd.readouterr().err
