from dataclasses import replace

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from conftest import json_values
from factory import DAY, S87, T0, cert, file_sig, key, req, root_key, state, trust_of
from tesseract_gate.advisory import BlockSource, Effective
from tesseract_gate.checks import Finding
from tesseract_gate.decide import KINDS, Facts, Request, State, decide
from tesseract_gate.policy import DEFAULT_POLICY
from tesseract_gate.schema import sha256_hex
from tesseract_gate.trust import Retirement

R, SG, DESK, SV, EX = root_key(), key(), key(), key(), key()
WIDE = {"nb": T0 - 400 * DAY, "na": T0 + 365 * DAY}
CERTS = (cert(R, SG, **WIDE), cert(R, DESK, machine="desk", **WIDE), cert(R, SV, role="service", **WIDE),
         cert(R, EX, role="external", machine="partner", **WIDE))
TRUST = trust_of(R, *CERTS)
DATA, OTHER = b"print('hello')", b"print('evil')"
SHA = sha256_hex(DATA)


def facts(data=DATA, **kw):
    return Facts(sha256_hex(data), len(data), **kw)


def blocks(*sources):
    return Effective(blocks={SHA: frozenset(sources)})


def run(request, st_=None, f=None):
    return decide(request, f or facts(), st_ or state(TRUST), T0)


ROOT_BLOCK = BlockSource("root", R.public.kid, None)
LAPTOP_MANUAL = BlockSource("manual", SG.public.kid, "laptop")
LAPTOP_AUTO = BlockSource("auto", SV.public.kid, "laptop")


def test_unhealthy_denies_everything():
    for direction, kind in KINDS:
        d = decide(req(kind, direction), facts(), State(False, TRUST, Effective()), T0)
        assert (d.verdict, d.reasons) == ("deny", ("unhealthy",))


def test_malformed_and_unreadable():
    assert run(req("commits", "in")).reasons == ("malformed",)
    assert run(req("code", boundary="")).reasons == ("malformed",)
    assert run(Request("file", ["in"], "code", "x", b"", None)).reasons == ("malformed",)
    d = run(req("code"), f=Facts(None, None, unreadable="gone"))
    assert (d.verdict, d.reasons) == ("deny", ("unreadable",))


def test_decide_ignores_boundary_name():
    s = file_sig(SG, DATA)
    assert run(req("code", signature=s, boundary="file")) == run(req("code", signature=s, boundary="x-new"))


def test_stale_feed_deny_code_only_for_code():
    st_ = state(TRUST, Effective(policy=replace(DEFAULT_POLICY, stale_feed="deny_code")), feed_stale=True)
    assert run(req("code", signature=file_sig(SG, DATA)), st_).reasons == ("stale_feed",)
    assert run(req("document", subject="a.txt"), st_).verdict == "allow"
    warn_only = state(TRUST, Effective(), feed_stale=True)
    assert run(req("code", signature=file_sig(SG, DATA)), warn_only).verdict == "allow"


def test_root_block_denies_signed_code_and_quarantines_documents():
    st_ = state(TRUST, blocks(ROOT_BLOCK))
    d = run(req("code", signature=file_sig(DESK, DATA)), st_)
    assert (d.verdict, d.reasons) == ("deny", ("blocked_root",))
    assert run(req("document", subject="a.txt"), st_).verdict == "quarantine"
    assert run(req("document", direction="out", subject="a.txt"), st_).verdict == "deny"


def test_manual_block_lifted_by_other_machine_code_signature():
    d = run(req("code", signature=file_sig(DESK, DATA)), state(TRUST, blocks(LAPTOP_MANUAL)))
    assert (d.verdict, d.reasons) == ("allow", ("signed",))


def test_manual_block_holds_against_own_machine_signature():
    d = run(req("code", signature=file_sig(SG, DATA)), state(TRUST, blocks(LAPTOP_MANUAL)))
    assert (d.verdict, d.reasons) == ("deny", ("blocked_manual",))


def test_manual_block_holds_against_provenance_signature():
    s = file_sig(DESK, DATA, purpose="provenance", name="a.txt")
    d = run(req("document", signature=s, subject="a.txt"), state(TRUST, blocks(LAPTOP_MANUAL)))
    assert (d.verdict, d.reasons) == ("quarantine", ("blocked_manual",))


def test_manual_block_lifted_by_local_release_but_root_never():
    released = state(TRUST, blocks(LAPTOP_MANUAL), local_releases=frozenset({SHA}))
    assert run(req("document", subject="a.txt"), released).verdict == "allow"
    root_released = state(TRUST, blocks(ROOT_BLOCK, LAPTOP_MANUAL), local_releases=frozenset({SHA}))
    assert run(req("document", subject="a.txt"), root_released).reasons == ("blocked_root",)


def test_auto_block_denies_unsigned_code_with_blocked_auto():
    d = run(req("code"), state(TRUST, blocks(LAPTOP_AUTO)))
    assert (d.verdict, d.reasons) == ("deny", ("blocked_auto",))


def test_auto_block_lifted_by_any_accepted_code_signature():
    d = run(req("code", signature=file_sig(SG, DATA)), state(TRUST, blocks(LAPTOP_AUTO)))
    assert (d.verdict, d.reasons) == ("allow", ("signed",))


def test_auto_block_ignores_documents():
    d = run(req("document", subject="a.txt"), state(TRUST, blocks(LAPTOP_AUTO)))
    assert d.verdict == "allow" and "auto_block_noted" in d.reasons


def _status_case(status):
    if status == "accepted":
        return file_sig(SG, DATA), state(TRUST)
    if status == "none":
        return None, state(TRUST)
    if status == "untrusted":
        return file_sig(key(), DATA), state(TRUST)
    if status == "weak":
        return file_sig(SG, DATA), state(TRUST, Effective(min_suite=S87))
    if status == "false":
        return file_sig(SG, OTHER), state(TRUST)
    if status == "revoked":
        return file_sig(SG, DATA), state(trust_of(R, *CERTS, revoked={SG.public.kid: 0}))
    return file_sig(SG, DATA), state(trust_of(R, *CERTS, retired={SG.public.kid: Retirement(0, frozenset())}))


@pytest.mark.parametrize("status,verdict,reason", [
    ("accepted", "allow", "signed"), ("none", "ask", "unsigned"), ("untrusted", "ask", "untrusted_signature"),
    ("weak", "ask", "weak_signature"), ("false", "deny", "false_signature"), ("revoked", "deny", "revoked_signature"),
    ("retired_unlisted", "deny", "retired_unlisted")])
def test_incoming_code(status, verdict, reason):
    sig, st_ = _status_case(status)
    d = run(req("code", signature=sig), st_)
    assert (d.verdict, d.reasons, d.sig_status) == (verdict, (reason,), status)


def test_provenance_only_code_asks():
    d = run(req("code", signature=file_sig(SG, DATA, purpose="provenance")))
    assert (d.verdict, d.reasons) == ("ask", ("provenance_only",))


def test_code_false_signature_carries_evidence_and_claimed():
    s = file_sig(SG, OTHER)
    d = run(req("code", signature=s))
    assert d.evidence == "false_signature" and d.claimed == sha256_hex(OTHER) and d.signer == SG.public.kid
    assert d.sha256 == SHA and d.sig_id is not None


def test_document_code_gsig_false_is_evidence_but_provenance_false_is_not():
    code = run(req("document", signature=file_sig(SG, OTHER, name="a.txt"), subject="a.txt"))
    assert (code.verdict, code.reasons, code.evidence) == ("quarantine", ("false_signature",), "false_signature")
    prov = run(req("document", signature=file_sig(SG, OTHER, purpose="provenance", name="a.txt"), subject="a.txt"))
    assert (prov.verdict, prov.reasons, prov.evidence) == ("quarantine", ("false_signature",), None)


def test_document_revoked_and_unknown_signatures():
    revoked = state(trust_of(R, *CERTS, revoked={SG.public.kid: 0}))
    d = run(req("document", signature=file_sig(SG, DATA, name="a.txt"), subject="a.txt"), revoked)
    assert (d.verdict, d.reasons) == ("quarantine", ("revoked_signature",))
    d = run(req("document", signature=file_sig(key(), DATA, name="a.txt"), subject="a.txt"))
    assert (d.verdict, d.reasons, d.sig_status) == ("allow", ("clean",), "untrusted")


def test_document_threats_and_releases():
    root_threat = Finding("threat-name", "threat", "name", "root")
    machine_threat = Finding("threat-literal", "threat", "offset 0", "machine")
    builtin = Finding("double-extension", "threat", "name", "builtin")
    released = state(TRUST, local_releases=frozenset({SHA}))
    assert run(req("document", subject="a"), released, facts(findings=(root_threat,))).reasons == ("threat_root",)
    for f in (machine_threat, builtin):
        held = run(req("document", subject="a"), state(TRUST), facts(findings=(f,)))
        assert (held.verdict, held.reasons, held.findings) == ("quarantine", ("threat",), (f,))
        freed = run(req("document", subject="a"), released, facts(findings=(f,)))
        assert (freed.verdict, freed.reasons) == ("allow", ("released_locally",))


def test_document_unknown_type_policy():
    strict = state(TRUST, Effective(policy=replace(DEFAULT_POLICY, unknown_document="quarantine")))
    d = run(req("document", subject="blob"), strict, facts(known_document=False))
    assert (d.verdict, d.reasons) == ("quarantine", ("unknown_document",))
    assert run(req("document", subject="blob"), state(TRUST), facts(known_document=False)).verdict == "allow"


def test_out_secret_override_and_root_key():
    stop = Finding("aws-access-key-id", "stop", "line 3", "secret", "k1" * 32)
    root = Finding("gate-root-key", "stop", "line 1", "secret", "k2" * 32, overridable=False)
    out = req("document", direction="out", subject="a.txt")
    assert run(out, state(TRUST), facts(findings=(stop,))).reasons == ("secret_stop",)
    d = run(out, state(TRUST, overrides=frozenset({"k1" * 32})), facts(findings=(stop,)))
    assert (d.verdict, d.reasons) == ("allow", ("overridden",))
    d = run(out, state(TRUST, overrides=frozenset({"k2" * 32})), facts(findings=(root,)))
    assert (d.verdict, d.reasons) == ("ask", ("secret_stop",))
    warn = Finding("jwt", "warn", "line 2", "secret", "k3" * 32)
    assert run(out, state(TRUST), facts(findings=(warn,))).reasons == ("clean", "warn")


@pytest.mark.parametrize("mode,verdict", [("allow", "allow"), ("ask", "ask"), ("deny", "deny")])
def test_out_opaque_policy(mode, verdict):
    st_ = state(TRUST, Effective(policy=replace(DEFAULT_POLICY, opaque_out=mode)))
    opaque = Finding("opaque", "opaque", "file (PDF)", "secret")
    d = run(req("document", direction="out", subject="r.pdf"), st_, facts(findings=(opaque,)))
    assert d.verdict == verdict and "opaque" in d.reasons


def test_commits_go_out_like_documents():
    stop = Finding("github-token", "stop", "commit abc1234 x.py line 1", "secret", "k4" * 32)
    d = decide(Request("git", "out", "commits", "origin main", b"", None), Facts(None, None, (stop,)), state(TRUST), T0)
    assert (d.verdict, d.reasons) == ("ask", ("secret_stop",))


STATE = state(TRUST, Effective(blocks={SHA: frozenset({LAPTOP_AUTO, LAPTOP_MANUAL})}))
_findings = st.lists(st.builds(Finding, rule=st.sampled_from(["r", "gate-root-key"]),
                               severity=st.sampled_from(["stop", "warn", "opaque", "threat", "x"]),
                               location=st.just("line 1"), source=st.sampled_from(["secret", "root", "machine"]),
                               keyed=st.one_of(st.none(), st.just("k1" * 32)), overridable=st.booleans()),
                     max_size=3).map(tuple)


@settings(max_examples=300, deadline=None)
@given(st.builds(Request, boundary=st.sampled_from(["file", "git", "", "x"]),
                 direction=st.sampled_from(["in", "out", "x"]), kind=st.sampled_from(["code", "document", "commits", "x"]),
                 subject=st.text(max_size=20), content=st.just(b""), signature=st.none()),
       st.builds(Facts, sha256=st.one_of(st.none(), st.just(SHA)), size=st.one_of(st.none(), st.integers(0, 99)),
                 findings=_findings, unreadable=st.one_of(st.none(), st.just("gone")), known_document=st.booleans()),
       st.one_of(json_values(), st.just(file_sig(SG, DATA)), st.just(file_sig(SG, OTHER))))
def test_decide_never_raises(r, f, s):
    assert decide(replace(r, signature=s), f, STATE, T0).verdict in {"allow", "deny", "quarantine", "ask"}
