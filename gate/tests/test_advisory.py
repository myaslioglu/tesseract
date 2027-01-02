from dataclasses import replace

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from factory import (DAY, S65, S87, T0, adv, cert, chain_objs, fold_of, key, keys_of, root_key, trust_of)
from tesseract_gate.advisory import (BlockSource, Effective, bounds_problem, fold, normalize_name, trust_statements,
                                     verify_chains)
from tesseract_gate.policy import DEFAULT_POLICY, Policy, apply_local, policy_to_dict
from tesseract_gate.schema import ParseError, object_id
from tesseract_gate.trust import Retirement, build_trust

H, H2 = "ab" * 32, "cd" * 32
HS = [f"{i:064x}" for i in range(1, 30)]
R, SG, SV, EX = root_key(), key(), key(), key()
WIDE = {"nb": T0 - 400 * DAY, "na": T0 + 365 * DAY}
CERTS = [cert(R, SG, role="sign", **WIDE), cert(R, SV, role="service", **WIDE),
         cert(R, EX, role="external", machine="partner", **WIDE)]
TRUST = trust_of(R, *CERTS)
KEYS = keys_of(TRUST)
NOEXP = {"expires_at": None}


def block(sha, evidence="manual", claimed=None):
    return ("block_hash", {"sha256": sha, "evidence": evidence, "claimed": claimed})


def test_chain_rules():
    r = R
    objs = chain_objs(r, [("raise_min_suite", {"suite": S87})] * 3, expires_at=None)
    assert [a.seq for a in verify_chains({r.public.kid: objs}, KEYS).get(r.public.kid).advisories] == [1, 2, 3]
    assert objs[1]["prev"] == r.public.kid
    gap = {1: objs[1], 3: objs[3]}
    c = verify_chains({r.public.kid: gap}, KEYS)[r.public.kid]
    assert len(c.advisories) == 1 and c.stopped == "gap@2"
    bad = {**objs, 2: dict(objs[2], prev="00" * 32)}
    assert verify_chains({r.public.kid: bad}, KEYS)[r.public.kid].stopped == "bad_prev@2"
    unparsable = {**objs, 2: ParseError("x")}
    assert verify_chains({r.public.kid: unparsable}, KEYS)[r.public.kid].stopped == "parse@2"
    forged = {**objs, 2: dict(objs[2], issued_at=T0 + 1)}
    assert verify_chains({r.public.kid: forged}, KEYS)[r.public.kid].stopped == "bad_signature@2"
    stranger = key()
    assert verify_chains({stranger.public.kid: chain_objs(stranger, [block(H)])}, KEYS)[
        stranger.public.kid].advisories == ()


BOUNDS = [
    ("service", "block_hash", {"sha256": H, "evidence": "false_signature", "claimed": H2}, 30, None),
    ("service", "block_hash", {"sha256": H, "evidence": "manual", "claimed": None}, 30, "evidence"),
    ("service", "quarantine_name", {"name": "x.pdf"}, 30, "action_not_allowed"),
    ("service", "quarantine_literal", {"hex": "00" * 16}, 30, "action_not_allowed"),
    ("service", "raise_min_suite", {"suite": S87}, 30, "action_not_allowed"),
    ("service", "revoke_self", {}, None, None),
    ("sign", "block_hash", {"sha256": H, "evidence": "manual", "claimed": None}, 30, None),
    ("sign", "block_hash", {"sha256": H, "evidence": "false_signature", "claimed": H2}, 30, "evidence"),
    ("sign", "quarantine_name", {"name": "invoice.pdf.exe"}, 30, None),
    ("sign", "quarantine_name", {"glob": "*.exe"}, 30, "glob_from_machine"),
    ("sign", "quarantine_name", {"name": "a*.exe"}, 30, "wildcard_in_name"),
    ("sign", "quarantine_literal", {"hex": "00" * 15}, 30, "literal_size"),
    ("sign", "quarantine_literal", {"hex": "00" * 16}, 30, None),
    ("sign", "quarantine_literal", {"hex": "00" * 4096}, 30, None),
    ("sign", "raise_min_suite", {"suite": S87}, 30, None),
    ("sign", "quarantine_name", {"name": "x"}, 31, "expiry"),
    ("sign", "quarantine_name", {"name": "x"}, None, "expiry"),
    ("sign", "revoke_key", {"kid": H, "through_seq": 0}, 30, "action_not_allowed"),
    ("sign", "cancel", {"ids": [H]}, 30, "action_not_allowed"),
    ("sign", "set_policy", {"policy": policy_to_dict(DEFAULT_POLICY)}, 30, "action_not_allowed"),
    ("root", "quarantine_name", {"glob": "*.scr"}, None, None),
    ("root", "revoke_key", {"kid": H, "through_seq": 0}, 30, "expiry"),
    ("root", "revoke_self", {}, None, "action_not_allowed"),
]
ROLE_KEYS = {"root": R, "sign": SG, "service": SV}


def one(k, action, args, **kw):
    objs = {1: adv(k, 1, action, args, **kw)}
    return verify_chains({k.public.kid: objs}, KEYS)[k.public.kid].advisories[0]


@pytest.mark.parametrize("role,action,args,days,expected", BOUNDS)
def test_bounds(role, action, args, days, expected):
    a = one(ROLE_KEYS[role], action, args, expires_at=None if days is None else T0 + days * DAY)
    assert bounds_problem(a, role, TRUST, T0, DEFAULT_POLICY) == expected


def test_dates():
    outside = one(SG, *block(H), issued_at=T0 - 500 * DAY, expires_at=T0 - 480 * DAY)
    assert bounds_problem(outside, "sign", TRUST, T0, DEFAULT_POLICY) == "issued_outside_cert"
    future = one(SG, *block(H), issued_at=T0 + 301, expires_at=T0 + 301 + 10 * DAY)
    assert bounds_problem(future, "sign", TRUST, T0, DEFAULT_POLICY) == "issued_in_future"
    near = one(SG, *block(H), issued_at=T0 + 300, expires_at=T0 + 300 + 10 * DAY)
    assert bounds_problem(near, "sign", TRUST, T0, DEFAULT_POLICY) is None


DESK_SG, DESK_SV = key(), key()
TRUST6 = trust_of(R, *CERTS, cert(R, DESK_SG, machine="desk", **WIDE),
                  cert(R, DESK_SV, role="service", machine="desk", **WIDE))
_OBJS6 = {
    R.public.kid: chain_objs(R, [block(HS[0]), ("quarantine_name", {"glob": "*.scr"}),
                                 ("set_policy", {"policy": dict(policy_to_dict(DEFAULT_POLICY), stale_feed="deny_code")})],
                             expires_at=None),
    SG.public.kid: chain_objs(SG, [block(HS[1]), ("quarantine_name", {"name": "Invoice.PDF.exe"}),
                                   ("quarantine_literal", {"hex": "ee" * 20})]),
    SV.public.kid: chain_objs(SV, [block(HS[2], "false_signature", HS[3])]),
    DESK_SG.public.kid: chain_objs(DESK_SG, [block(HS[4]), ("raise_min_suite", {"suite": S87})]),
    DESK_SV.public.kid: chain_objs(DESK_SV, [block(HS[5], "false_signature", None), ("revoke_self", {})],
                                   expires_at=T0 + 10 * DAY),
    EX.public.kid: chain_objs(EX, [block(HS[6])]),
}
CHAIN_ITEMS = list(verify_chains(_OBJS6, keys_of(TRUST6)).items())


@settings(max_examples=50, deadline=None)
@given(st.permutations(range(6)))
def test_fold_is_order_independent(order):
    assert fold(dict(CHAIN_ITEMS[i] for i in order), TRUST6, T0) == fold(dict(CHAIN_ITEMS), TRUST6, T0)


def test_fold_of_six_chains():
    eff = fold(dict(CHAIN_ITEMS), TRUST6, T0)
    assert set(eff.blocks) == {HS[0], HS[1], HS[2], HS[4], HS[5]}
    revoke = object_id(_OBJS6[DESK_SV.public.kid][2])                 # a revoke_self with an expiry is out of bounds
    assert dict(eff.ignored)[revoke] == "expiry"
    assert eff.globs == ("*.scr",) and eff.names == {normalize_name("invoice.pdf.exe"): "machine"}
    assert eff.literals == ((bytes.fromhex("ee" * 20), "machine"),) and eff.policy.stale_feed == "deny_code"
    ignored = dict(eff.ignored)
    assert ignored[object_id(_OBJS6[EX.public.kid][1])] == "issuer_role"


def test_revoked_or_retired_issuer_keeps_through_seq():
    objs = chain_objs(SG, [block(HS[i]) for i in range(4)])
    id3 = object_id(objs[3])
    for stop in ({"revoked": {SG.public.kid: 2}}, {"retired": {SG.public.kid: Retirement(2, None)}}):
        eff = fold_of(trust_of(R, *CERTS, **stop), (SG, objs))
        assert set(eff.blocks) == {HS[0], HS[1]} and (id3, "past_through_seq") in eff.ignored
    with_revoke = chain_objs(SG, [block(HS[0]), block(HS[1]), ("revoke_self", {}), block(HS[3])])
    with_revoke[3] = adv(SG, 3, "revoke_self", {}, prev=object_id(with_revoke[2]), expires_at=None)
    with_revoke[4] = adv(SG, 4, *block(HS[3]), prev=object_id(with_revoke[3]))
    chains = verify_chains({SG.public.kid: with_revoke}, KEYS)
    revoked, _ = trust_statements(chains, TRUST.roots)
    assert revoked == {SG.public.kid: 3}
    eff = fold(chains, trust_of(R, *CERTS, revoked=revoked), T0)
    assert set(eff.blocks) == {HS[0], HS[1]} and (object_id(with_revoke[4]), "past_through_seq") in eff.ignored


def test_trust_statements_take_the_lowest_through_seq():
    objs = chain_objs(R, [("revoke_key", {"kid": SG.public.kid, "through_seq": 5}),
                          ("revoke_key", {"kid": SG.public.kid, "through_seq": 2}),
                          ("retire_key", {"kid": SV.public.kid, "through_seq": 4, "list_sha256": None})],
                      expires_at=None)
    revoked, retired = trust_statements(verify_chains({R.public.kid: objs}, KEYS), TRUST.roots)
    assert revoked == {SG.public.kid: 2} and retired == {SV.public.kid: (4, None)}


def test_cancel_by_id_and_by_issuer():
    a = chain_objs(SG, [block(HS[0]), block(HS[1]), block(HS[2])])
    by_id = chain_objs(R, [("cancel", {"ids": [object_id(a[1])]})], **NOEXP)
    assert set(fold_of(TRUST, (SG, a), (R, by_id)).blocks) == {HS[1], HS[2]}
    by_issuer = chain_objs(R, [("cancel", {"issuer": SG.public.kid, "through_seq": 2})], **NOEXP)
    assert set(fold_of(TRUST, (SG, a), (R, by_issuer)).blocks) == {HS[2]}


def test_expired_is_inactive():
    a = chain_objs(SG, [block(H)], issued_at=T0 - 10 * DAY, expires_at=T0 - 1)
    eff = fold_of(TRUST, (SG, a))
    assert H not in eff.blocks and not eff.ignored


def test_daily_cap_at_receiver():
    auto = chain_objs(SV, [block(HS[i], "false_signature", None) for i in range(21)])
    eff = fold_of(TRUST, (SV, auto))
    assert len(eff.blocks) == 20 and eff.ignored == ((object_id(auto[21]), "over_cap"),)
    manual = chain_objs(SG, [block(f"{i:064x}") for i in range(100, 125)])
    assert len(fold_of(TRUST, (SG, manual)).blocks) == 25


def test_min_suite_cap():
    machine = chain_objs(SG, [("raise_min_suite", {"suite": S87})])
    assert fold_of(TRUST, (SG, machine)).min_suite == S65
    root = chain_objs(R, [("raise_min_suite", {"suite": S87})], **NOEXP)
    assert fold_of(TRUST, (R, root)).min_suite == S87


def test_policy_latest_set_policy_wins_and_defaults():
    assert fold({}, TRUST, T0).policy == DEFAULT_POLICY == Policy(
        "ed25519+mldsa65", 7, "warn", "allow", "allow", 365, 30, 30, 10, 20)
    base = policy_to_dict(DEFAULT_POLICY)
    objs = chain_objs(R, [("set_policy", {"policy": dict(base, stale_feed="deny_code")}),
                          ("set_policy", {"policy": dict(base, max_feed_age_days=3)})], **NOEXP)
    p = fold_of(TRUST, (R, objs)).policy
    assert p.max_feed_age_days == 3 and p.stale_feed == "warn"


def test_apply_local_only_stricter():
    p, warn = apply_local(DEFAULT_POLICY, {"stale_feed": "deny_code", "opaque_out": "allow", "cert_days": 1})
    assert p.stale_feed == "deny_code" and p.opaque_out == "allow" and p.cert_days == 365 and len(warn) == 1
    p2, warn2 = apply_local(replace(DEFAULT_POLICY, opaque_out="ask"), {"opaque_out": "allow"})
    assert p2.opaque_out == "ask" and warn2
    p3, warn3 = apply_local(DEFAULT_POLICY, {"min_suite": S87, "max_feed_age_days": 2, "unknown_document": "nope"})
    assert p3.min_suite == S87 and p3.max_feed_age_days == 2 and len(warn3) == 1
    p4, warn4 = apply_local(DEFAULT_POLICY, {"max_feed_age_days": 30})
    assert p4.max_feed_age_days == 7 and warn4


def test_block_classes():
    eff = fold_of(TRUST, (R, chain_objs(R, [block(H)], **NOEXP)), (SG, chain_objs(SG, [block(H)])),
                  (SV, chain_objs(SV, [block(H, "false_signature", None)])))
    assert eff.blocks[H] == {BlockSource("root", R.public.kid, None), BlockSource("manual", SG.public.kid, "laptop"),
                             BlockSource("auto", SV.public.kid, "laptop")}


def test_names_normalized():
    assert normalize_name("INVOICE.PDF") == normalize_name("invoice.pdf")
    assert normalize_name("é.txt") == normalize_name("é.txt")


def test_root_name_outranks_machine_name():
    eff = fold_of(TRUST, (SG, chain_objs(SG, [("quarantine_name", {"name": "X.exe"})])),
                  (R, chain_objs(R, [("quarantine_name", {"name": "x.EXE"})], **NOEXP)))
    assert eff.names == {normalize_name("x.exe"): "root"}


def test_releases_and_revoke_release():
    rel = lambda v: ("release", {"version": v, "artifacts": [{"name": "w.whl", "size": 1, "sha256": H}],  # noqa
                                 "files": {"tesseract_gate/x.py": H}, "code_digest": H, "requires": []})
    objs = chain_objs(R, [rel("1.0.0"), rel("1.1.0"), ("revoke_release", {"version": "1.0.0"})], **NOEXP)
    assert set(fold_of(TRUST, (R, objs)).releases) == {"1.1.0"}


def test_lapsed_issuer_runs_to_expiry():
    lk = key()
    t = trust_of(R, cert(R, lk, nb=T0 - 100 * DAY, na=T0 - DAY))
    objs = chain_objs(lk, [block(H)], issued_at=T0 - 2 * DAY, expires_at=T0 + 20 * DAY)
    assert H in fold_of(t, (lk, objs)).blocks
    assert H not in fold_of(t, (lk, objs), now=T0 + 21 * DAY).blocks


def test_newest_signed_at_ignores_future_dates():
    objs = chain_objs(SG, [block(H)], issued_at=T0 - DAY)
    later = adv(SG, 2, *block(H2), prev=object_id(objs[1]), issued_at=T0 + 10 * DAY, expires_at=T0 + 20 * DAY)
    eff = fold_of(TRUST, (SG, {**objs, 2: later}))
    assert eff.newest_signed_at == T0 - DAY


def test_effective_defaults():
    e = Effective()
    assert e.policy == DEFAULT_POLICY and e.blocks == {} and e.min_suite == S65 and e.newest_signed_at is None
