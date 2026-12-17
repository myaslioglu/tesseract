import pytest
from hypothesis import given, settings

from conftest import json_values
from factory import DAY, S65, S87, T0, bundle_sig, cert, file_sig, key, root_key, roots, trust_of
from tesseract_gate.schema import b64e, canonical, object_id, sha256_hex
from tesseract_gate.trust import Retirement, cert_from_object, classify, retire_list_from_bytes

H1, H2 = "1" * 64, "2" * 64
_R, _K = root_key(), key()
TRUST = trust_of(_R, cert(_R, _K))


def cls(t, sig, data, **kw):
    return classify(sig, sha256=sha256_hex(data), size=len(data), name=kw.pop("name", "tool.py"),
                    bundle=kw.pop("bundle", None), trust=t, min_suite=kw.pop("min_suite", S65), now=kw.pop("now", T0))


def test_live_lapsed_and_renewal():
    r, k = root_key(), key()
    old = cert(r, k, nb=T0 - 400 * DAY, na=T0 - DAY)
    assert trust_of(r, old).standing(k.public.kid, T0) == "lapsed"
    assert trust_of(r, old, cert(r, k, nb=T0 - DAY, na=T0 + 300 * DAY)).standing(k.public.kid, T0) == "live"
    assert trust_of(r).standing(k.public.kid, T0) == "unknown"


def test_cert_rules():
    r, other, k = root_key(), root_key(), key()
    assert cert_from_object(cert(other, k), roots(r)) is None
    c = cert(r, k)
    assert cert_from_object(c, roots(r)).kid == k.public.kid
    assert cert_from_object(dict(c, machine="desk"), roots(r)) is None
    assert cert_from_object(dict(c, kid=key().public.kid), roots(r)) is None
    assert cert_from_object("junk", roots(r)) is None


def test_certs_dedup_by_serial_and_helpers():
    r, k, e = root_key(), key(), key(S87)
    c = cert(r, k, serial="0a" * 16)
    t = trust_of(r, c, c, cert(r, e, role="external", machine="partner"))
    assert len(t.certs[k.public.kid]) == 1
    assert sorted(t.live_suites(T0)) == [S65, S87]
    assert t.key(k.public.kid).role == "sign" and t.key("f" * 64) is None
    assert t.has_cert_at(k.public.kid, T0) and not t.has_cert_at(k.public.kid, T0 + 400 * DAY)


def test_revoked_beats_everything_and_retired_standing():
    r, k = root_key(), key()
    c = cert(r, k)
    assert trust_of(r, c, revoked={k.public.kid: 0}).standing(k.public.kid, T0) == "revoked"
    assert trust_of(r, c, retired={k.public.kid: Retirement(0, frozenset())}).standing(k.public.kid, T0) == "retired"
    both = trust_of(r, c, revoked={k.public.kid: 0}, retired={k.public.kid: Retirement(0, frozenset())})
    assert both.standing(k.public.kid, T0) == "revoked"


def test_accepted_and_none_and_untrusted():
    r, k = root_key(), key()
    c = cert(r, k)
    t = trust_of(r, c)
    s = file_sig(k, b"print(1)", cert=c)
    got = cls(t, s, b"print(1)")
    assert got.status == "accepted" and got.kid == k.public.kid and got.sig_id == object_id(s)
    assert got.machine == "laptop" and got.purpose == "code"
    assert cls(t, None, b"x").status == "none"
    assert cls(t, {"junk": 1}, b"x").status == "untrusted"
    assert cls(t, file_sig(key(), b"x"), b"x").status == "untrusted"             # unknown key


def test_false_forged_and_false_other_bytes():
    r, k = root_key(), key()
    c = cert(r, k)
    t = trust_of(r, c)
    s = file_sig(k, b"good", cert=c)
    forged = dict(s, sig={"ed25519": s["sig"]["ed25519"], "mldsa": b64e(bytes(3309))})
    assert cls(t, forged, b"good").status == "false"
    got = cls(t, s, b"evil")
    assert got.status == "false" and got.claimed == sha256_hex(b"good")


def test_false_for_service_and_root_signers():
    r, sv = root_key(), key()
    t = trust_of(r, cert(r, sv, role="service"))
    assert cls(t, file_sig(sv, b"x"), b"x").status == "false"
    assert cls(t, file_sig(r, b"x"), b"x").status == "false"


def test_external_may_sign_provenance():
    r, e = root_key(), key()
    t = trust_of(r, cert(r, e, role="external", machine="partner"))
    got = cls(t, file_sig(e, b"doc", purpose="provenance", name="a.pdf"), b"doc", name="a.pdf")
    assert got.status == "accepted" and got.purpose == "provenance"


def test_weak_below_min_suite():
    r, k = root_key(), key()
    t = trust_of(r, cert(r, k))
    assert cls(t, file_sig(k, b"x"), b"x", min_suite=S87).status == "weak"


def test_lapsed_is_untrusted_until_renewed_and_backdating_changes_nothing():
    r, k = root_key(), key()
    old = cert(r, k, nb=T0 - 400 * DAY, na=T0 - DAY)
    s = file_sig(k, b"x", signed_at=T0 - 200 * DAY)
    assert cls(trust_of(r, old), s, b"x").status == "untrusted"
    assert cls(trust_of(r, old), s, b"y").status == "untrusted"                  # lapsed and false: untrusted
    assert cls(trust_of(r, old, cert(r, k)), s, b"x").status == "accepted"


def test_retired_list():
    r, k = root_key(), key()
    c = cert(r, k, nb=T0 - 400 * DAY, na=T0 - DAY)           # expired: retirement ignores dates
    s1, s2 = file_sig(k, b"a"), file_sig(k, b"b")
    t = trust_of(r, c, retired={k.public.kid: Retirement(0, frozenset({object_id(s1)}))})
    assert cls(t, s1, b"a").status == "accepted"
    assert cls(t, s2, b"b").status == "retired_unlisted"
    assert cls(t, s1, b"z").status == "retired_unlisted"     # a listed signature presented with other bytes
    t2 = trust_of(r, c, retired={k.public.kid: Retirement(0, None)})
    assert cls(t2, s1, b"a").status == "retired_unlisted"
    t3 = trust_of(r, c, revoked={k.public.kid: 0}, retired={k.public.kid: Retirement(0, frozenset({object_id(s1)}))})
    assert cls(t3, s1, b"a").status == "revoked"


def test_retired_service_key_is_never_accepted():
    r, sv = root_key(), key()
    s = file_sig(sv, b"a")
    t = trust_of(r, cert(r, sv, role="service"), retired={sv.public.kid: Retirement(0, frozenset({object_id(s)}))})
    assert cls(t, s, b"a").status != "accepted"


def test_retire_list_digest():
    data = canonical([H1, H2])
    assert retire_list_from_bytes(data, sha256_hex(data)) == frozenset({H1, H2})
    assert retire_list_from_bytes(data, "00" * 32) is None
    assert retire_list_from_bytes(canonical([H2, H1]), sha256_hex(canonical([H2, H1]))) is None   # not sorted
    assert retire_list_from_bytes(b"[1]", sha256_hex(b"[1]")) is None


def test_bundle_rules():
    r, k = root_key(), key()
    c = cert(r, k)
    t = trust_of(r, c)
    files = {"main.py": b"import helper", "helper.py": b"X = 1"}
    s = bundle_sig(k, files, cert=c)
    measured = {p: (len(b), sha256_hex(b)) for p, b in files.items()}
    got = cls(t, s, files["main.py"], name="main.py", bundle=measured)
    assert got.status == "accepted" and got.claimed == sha256_hex(files["main.py"])
    assert cls(t, s, b"x", name="other.py", bundle=dict(measured, **{"other.py": (1, sha256_hex(b"x"))})).status == "false"
    changed = dict(measured, **{"helper.py": (5, sha256_hex(b"X = 2"))})
    assert cls(t, s, files["main.py"], name="main.py", bundle=changed).status == "false"
    missing = {"main.py": measured["main.py"]}                       # open item M1: not false, so no E1
    assert cls(t, s, files["main.py"], name="main.py", bundle=missing).status == "incomplete"
    other = bundle_sig(key(), files, cert=c)                         # well formed, but not k's signature
    forged = dict(s, sig=other["sig"])
    assert cls(t, forged, files["main.py"], name="main.py", bundle=missing).status == "false"


def test_bundle_signature_without_measured_files_is_untrusted():
    r, k = root_key(), key()
    c = cert(r, k)
    s = bundle_sig(k, {"main.py": b"x"}, cert=c)
    assert cls(trust_of(r, c), s, b"x", name="main.py", bundle=None).status == "untrusted"


@settings(max_examples=200, deadline=None)
@given(json_values())
def test_classify_never_raises(junk):
    assert cls(TRUST, junk, b"x").status in {"none", "untrusted", "false", "accepted", "weak", "revoked",
                                              "retired_unlisted"}



def test_an_incomplete_bundle_never_hides_the_keys_standing():                            # review m1
    from tesseract_gate.trust import Retirement
    r, k = root_key(), key()
    files = {"main.py": b"import helper", "helper.py": b"X = 1"}
    missing = {"main.py": (len(files["main.py"]), sha256_hex(files["main.py"]))}
    retired_cert = cert(r, k, nb=T0 - 400 * DAY, na=T0 - DAY)
    s = bundle_sig(k, files, cert=retired_cert)
    retired = trust_of(r, retired_cert, retired={k.public.kid: Retirement(0, frozenset())})
    assert cls(retired, s, files["main.py"], name="main.py", bundle=missing).status == "retired_unlisted"
    lapsed = trust_of(r, retired_cert)
    assert cls(lapsed, s, files["main.py"], name="main.py", bundle=missing).status == "untrusted"
