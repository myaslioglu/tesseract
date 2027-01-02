import json

from conftest import ROOT_PASS, SIGN_PASS
from factory import DAY, T0, adv, cert, file_sig, put_feed
from tesseract_gate.alerts import pending
from tesseract_gate.cli import EXIT_DENIED, main
from tesseract_gate.decide import Request
from tesseract_gate.gate import Gate
from tesseract_gate.keys import ROOT_KEY, kid_in_file, read_pin, read_wrapped
from tesseract_gate.policy import DEFAULT_POLICY, policy_to_dict
from tesseract_gate.schema import canonical, object_id


def root(fleet):
    return read_wrapped(fleet.root_dir / ROOT_KEY, "root", ROOT_PASS)


def root_chain(r, *items):
    objs, prev = [], r.public.kid
    for seq, (action, args) in enumerate(items, start=1):
        obj = adv(r, seq, action, args, prev=prev, expires_at=None)
        objs.append(obj)
        prev = object_id(obj)
    return objs


def block(n):
    return ("block_hash", {"sha256": f"{n:064x}", "evidence": "manual", "claimed": None})


def push_from_laptop(fleet, *objs):
    put_feed(fleet.laptop, *objs)
    fleet.use(fleet.laptop.root)
    assert main(["feed", "push"]) == 0


def pull_on_desktop(fleet):
    fleet.use(fleet.desktop.root)
    return main(["feed", "pull"])


def desktop(fleet, now=T0):
    return Gate.open(fleet.desktop, now)


def test_push_pull_carries_certs_and_root_statements(fleet):
    policy = dict(policy_to_dict(DEFAULT_POLICY), stale_feed="deny_code")
    push_from_laptop(fleet, *root_chain(root(fleet), ("set_policy", {"policy": policy})))
    assert pull_on_desktop(fleet) == 0
    g = desktop(fleet)
    assert g.state.effective.policy.stale_feed == "deny_code"
    assert kid_in_file(fleet.laptop.keys / "sign.key") in g.state.trust.certs


def test_rollback_refused_state_kept(fleet, capsys):
    r = root(fleet)
    first, second = root_chain(r, block(1), block(2))
    push_from_laptop(fleet, first)
    head1 = fleet.git("-C", str(fleet.remote), "rev-parse", "main")
    push_from_laptop(fleet, second)
    assert pull_on_desktop(fleet) == 0 and f"{2:064x}" in desktop(fleet).state.effective.blocks
    fleet.git("-C", str(fleet.remote), "update-ref", "refs/heads/main", head1)
    capsys.readouterr()
    assert pull_on_desktop(fleet) == EXIT_DENIED
    out = "".join(capsys.readouterr())
    assert "not_fast_forward" in out or "rollback:" in out
    assert f"{2:064x}" in desktop(fleet).state.effective.blocks
    assert {a["kind"] for a in pending(fleet.desktop)} & {"rollback", "fork"}


def _attacker_clone(fleet, tmp_path):
    clone = tmp_path / "attacker"
    fleet.git("clone", "-q", str(fleet.remote), str(clone))
    return clone


def test_fork_refused(fleet, tmp_path, capsys):
    r = root(fleet)
    objs = root_chain(r, block(1), block(2))
    push_from_laptop(fleet, *objs)
    assert pull_on_desktop(fleet) == 0
    clone = _attacker_clone(fleet, tmp_path)
    other = adv(r, 2, *block(99), prev=object_id(objs[0]), expires_at=None)
    target = clone / "advisories" / r.public.kid / "00000002.json"
    target.write_bytes(canonical(other))
    fleet.git("-C", str(clone), "commit", "-qam", "replace seq 2")
    fleet.git("-C", str(clone), "push", "-q", "origin", "HEAD:main")
    capsys.readouterr()
    assert pull_on_desktop(fleet) == EXIT_DENIED and "fork:" in "".join(capsys.readouterr())
    blocks = desktop(fleet).state.effective.blocks
    assert f"{2:064x}" in blocks and f"{99:064x}" not in blocks


def test_gap_stops_chain_and_replay_is_noop(fleet):
    r = root(fleet)
    one, _, three = root_chain(r, block(1), block(2), block(3))
    push_from_laptop(fleet, one, three)
    assert pull_on_desktop(fleet) == 0
    g = desktop(fleet)
    assert set(g.state.effective.blocks) == {f"{1:064x}"} and g.extra["chains"][r.public.kid].stopped == "gap@2"
    assert pull_on_desktop(fleet) == 0 and desktop(fleet).state.effective == g.state.effective


def test_partial_and_junk_files_do_not_break_pull(fleet, tmp_path):        # Review Focus 3
    r = root(fleet)
    objs = root_chain(r, block(1), block(2), block(3))
    put_feed(fleet.laptop, objs[0], objs[1])
    folder = fleet.laptop.feed / "advisories" / r.public.kid
    (folder / "00000003.json").write_bytes(canonical(objs[2])[:40])
    (fleet.laptop.feed / "notes").mkdir()
    (fleet.laptop.feed / "notes" / "x.txt").write_text("junk")
    fleet.use(fleet.laptop.root)
    assert main(["feed", "push"]) == 0
    assert pull_on_desktop(fleet) == 0
    g = desktop(fleet)
    assert g.extra["chains"][r.public.kid].stopped == "parse@3" and len(g.state.effective.blocks) == 2


def test_two_machines_push_without_conflict(fleet):
    lk = read_wrapped(fleet.laptop.keys / "sign.key", "sign", SIGN_PASS)
    dk = read_wrapped(fleet.desktop.keys / "sign.key", "sign", SIGN_PASS)
    push_from_laptop(fleet, adv(lk, 1, *block(5)))
    put_feed(fleet.desktop, adv(dk, 1, *block(6)))
    fleet.use(fleet.desktop.root)
    assert main(["feed", "push"]) == 0
    fleet.use(fleet.laptop.root)
    assert main(["feed", "pull"]) == 0
    assert {f"{5:064x}", f"{6:064x}"} <= set(Gate.open(fleet.laptop, T0).state.effective.blocks)


def test_stale_feed_warns_and_deny_code_option(fleet, capsys):
    assert pull_on_desktop(fleet) == 0
    fleet.set_now(T0 + 8 * DAY)
    g = desktop(fleet, T0 + 8 * DAY)
    assert g.state.feed_stale is True
    capsys.readouterr()
    main(["status"])
    assert "stale" in capsys.readouterr().out
    assert "stale_feed" in {a["kind"] for a in pending(fleet.desktop)}
    fleet.set_now(T0)
    policy = dict(policy_to_dict(DEFAULT_POLICY), stale_feed="deny_code")
    push_from_laptop(fleet, *root_chain(root(fleet), ("set_policy", {"policy": policy})))
    assert pull_on_desktop(fleet) == 0
    fleet.set_now(T0 + 8 * DAY)
    g = desktop(fleet, T0 + 8 * DAY)
    k = read_wrapped(fleet.desktop.keys / "sign.key", "sign", SIGN_PASS)
    d = g.check(Request("file", "in", "code", "t.py", b"x", file_sig(k, b"x")))
    assert d.reasons == ("stale_feed",)


def test_feed_pull_installs_renewed_certs(fleet):
    r = root(fleet)
    sign_kid = kid_in_file(fleet.laptop.keys / "sign.key")
    from tesseract_gate.crypto import PublicKey, sign_object
    old = Gate.open(fleet.laptop, T0).state.trust.key(sign_kid)
    renewed = sign_object(r, {"v": 1, "type": "cert", "serial": "ab" * 16, "kid": sign_kid, "suite": old.pub.suite,
                              "pub": old.pub.to_json(), "machine": "laptop", "role": "sign",
                              "not_before": T0 + 300 * DAY, "not_after": T0 + 700 * DAY})
    push_from_laptop(fleet, renewed)
    assert pull_on_desktop(fleet) == 0
    assert len(desktop(fleet).state.trust.certs[sign_kid]) == 2
    assert desktop(fleet, T0 + 500 * DAY).state.trust.standing(sign_kid, T0 + 500 * DAY) == "live"


def test_ignored_advisory_alerts_once(fleet, tmp_path):
    lk = read_wrapped(fleet.laptop.keys / "sign.key", "sign", SIGN_PASS)
    bad = adv(lk, 1, "quarantine_name", {"glob": "*.exe"})
    push_from_laptop(fleet, bad)
    assert pull_on_desktop(fleet) == 0
    ignored = [a for a in pending(fleet.desktop) if a["kind"] == "advisory_ignored"]
    assert len(ignored) == 1 and ignored[0]["key"] == object_id(bad) and ignored[0]["count"] == 1
    assert pull_on_desktop(fleet) == 0
    assert [a["count"] for a in pending(fleet.desktop) if a["kind"] == "advisory_ignored"] == [1]
    tool = tmp_path / "tool.exe"
    tool.write_bytes(b"MZ")
    fleet.use(fleet.desktop.root)
    assert main(["in", str(tool)]) == 0


def test_push_writes_root_pub(fleet, tmp_path):
    clone = _attacker_clone(fleet, tmp_path)
    pin_bytes = fleet.laptop.pin_file.read_bytes()
    assert (clone / "root.pub.json").read_bytes() == pin_bytes
    from tesseract_gate.crypto import PrivateKey
    from tesseract_gate.keys import pin_object
    (clone / "root.pub.json").write_bytes(canonical(pin_object(PrivateKey.generate("ed25519+mldsa87").public)))
    fleet.git("-C", str(clone), "commit", "-qam", "swap the pin")
    fleet.git("-C", str(clone), "push", "-q", "origin", "HEAD:main")
    before = fleet.desktop.pin_file.read_bytes()
    assert pull_on_desktop(fleet) == 0
    assert fleet.desktop.pin_file.read_bytes() == before and desktop(fleet).state.healthy


def test_feed_needs_a_remote(gate_home):
    assert main(["feed", "pull"]) == 2
