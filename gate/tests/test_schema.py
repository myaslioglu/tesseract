import base64

import pytest
from hypothesis import given, settings

from conftest import json_values
from tesseract_gate.schema import (ACTIONS, MAX_BYTES, POLICY_FIELDS, ParseError, b64d, b64e, canonical,
                                   is_hex64, is_int, object_id, parse_strict, sha256_hex, signed_bytes, validate,
                                   validate_args)

H = "ab" * 32
POLICY = {"min_suite": "ed25519+mldsa65", "max_feed_age_days": 7, "stale_feed": "warn", "opaque_out": "allow",
          "unknown_document": "allow", "cert_days": 365, "cert_warn_days": 30, "machine_advisory_days": 30,
          "advisory_renew_days": 10, "auto_advisories_per_day": 20}


def b64(n: int) -> str:
    return base64.b64encode(bytes(n)).decode("ascii")


def test_canonical_is_sorted_compact_ascii():
    assert canonical({"b": 1, "a": "é", "c": [True, None]}) == b'{"a":"\\u00e9","b":1,"c":[true,null]}'


def test_canonical_refuses_floats():
    with pytest.raises(ParseError):
        canonical({"x": 1.0})


@pytest.mark.parametrize("raw", [b'{"a":1,"a":2}', b'{"a":1.0}', b'{"a":1e3}', b'{"a":NaN}',
                                 b'{"a":Infinity}', b'"\xff"', b'{"a":1} x', b''])
def test_parse_refuses(raw):
    with pytest.raises(ParseError):
        parse_strict(raw)


def test_parse_size_limit():
    ok = b'"' + b"a" * (MAX_BYTES - 2) + b'"'
    assert parse_strict(ok) == "a" * (MAX_BYTES - 2)
    with pytest.raises(ParseError):
        parse_strict(ok + b" ")


def test_parse_depth_limit():
    parse_strict(b"[" * 32 + b"]" * 32)
    for depth in (33, 100_000):
        with pytest.raises(ParseError):
            parse_strict(b"[" * depth + b"]" * depth)


def test_is_int():
    assert is_int(3) and not is_int(3.0) and not is_int(True) and not is_int("3")


def test_is_hex64():
    assert is_hex64(H) and not is_hex64(H.upper()) and not is_hex64(H[:-1]) and not is_hex64(5)


def test_b64d_strict():
    assert b64d("AAEC") == b"\x00\x01\x02"
    assert b64d(b64e(b"\x00\x01\x02"), length=3) == b"\x00\x01\x02"
    for bad in ["AAEC\n", "AA=C", "AB==", "A", 5, None]:
        with pytest.raises(ParseError):
            b64d(bad)
    with pytest.raises(ParseError):
        b64d("AAEC", length=4)


def test_signed_bytes_and_id():
    obj = {"v": 1, "type": "sig", "z": 1, "sig": {"a": 1}, "cert": {"b": 2}}
    assert signed_bytes(obj) == b'tesseract-gate/v1/sig\n{"type":"sig","v":1,"z":1}'
    assert object_id(obj) == sha256_hex(signed_bytes(obj))


def test_validate_cert_exact_fields(valid_cert):
    assert validate(valid_cert, "cert") is valid_cert
    assert valid_cert["serial"] != valid_cert["serial"].upper()          # the fixture's serial has hex letters
    for broken in (dict(valid_cert, extra=1), {k: v for k, v in valid_cert.items() if k != "role"},
                   dict(valid_cert, v=2), dict(valid_cert, serial=valid_cert["serial"].upper()),
                   dict(valid_cert, not_after=valid_cert["not_before"]), dict(valid_cert, role="root"),
                   dict(valid_cert, machine="Laptop_1"), dict(valid_cert, machine="laptop\n")):
        with pytest.raises(ParseError):
            validate(broken, "cert")


def test_cert_mldsa_length_follows_suite(valid_cert):
    with pytest.raises(ParseError):
        validate(dict(valid_cert, suite="ed25519+mldsa87"), "cert")
    ok = dict(valid_cert, suite="ed25519+mldsa87", pub={"ed25519": b64(32), "mldsa": b64(2592)})
    assert validate(ok, "cert") is ok


@pytest.mark.parametrize("bad", [1.0, True, -1, "1", 0])
def test_advisory_seq_must_be_int(valid_advisory, bad):
    with pytest.raises(ParseError):
        validate(dict(valid_advisory, seq=bad), "advisory")


def test_advisory_args_follow_action(valid_advisory):
    with pytest.raises(ParseError):
        validate(dict(valid_advisory, args={"x": 1}), "advisory")
    ok = dict(valid_advisory, action="raise_min_suite", args={"suite": "ed25519+mldsa87"}, expires_at=5)
    assert validate(ok, "advisory") is ok


@pytest.mark.parametrize("path", ["../x", "/abs", "a//b", "./a", "a/./b", "a/../b", "", "a/"])
def test_bundle_paths_refused(valid_sig, path):
    subj = {"kind": "bundle", "files": [{"path": path, "size": 1, "sha256": H}]}
    with pytest.raises(ParseError):
        validate(dict(valid_sig, subject=subj), "sig")


def test_bundle_files_sorted_and_unique(valid_sig):
    f = lambda p: {"path": p, "size": 1, "sha256": H}  # noqa: E731
    ok = dict(valid_sig, subject={"kind": "bundle", "files": [f("a"), f("b/c.py")]})
    assert validate(ok, "sig") is ok
    for files in ([f("b"), f("a")], [f("a"), f("a")], []):
        with pytest.raises(ParseError):
            validate(dict(valid_sig, subject={"kind": "bundle", "files": files}), "sig")


def test_sig_with_embedded_cert(valid_sig, valid_cert):
    ok = dict(valid_sig, cert=valid_cert)
    assert validate(ok, "sig") is ok
    with pytest.raises(ParseError):
        validate(dict(valid_sig, cert=dict(valid_cert, role="admin")), "sig")


@pytest.mark.parametrize("type_name", ["manifest", "override", "local_release"])
def test_other_signed_types(request, type_name):
    obj = request.getfixturevalue(f"valid_{type_name}")
    assert validate(obj, type_name) is obj
    with pytest.raises(ParseError):
        validate(dict(obj, extra=True), type_name)


@pytest.mark.parametrize("action,args", [
    ("block_hash", {"sha256": H, "evidence": "manual", "claimed": None}),
    ("block_hash", {"sha256": H, "evidence": "false_signature", "claimed": H}),
    ("quarantine_name", {"name": "invoice.pdf.exe"}),
    ("quarantine_name", {"glob": "*.scr"}),
    ("quarantine_literal", {"hex": "00ff" * 8}),
    ("raise_min_suite", {"suite": "ed25519+mldsa87"}),
    ("revoke_self", {}),
    ("revoke_key", {"kid": H, "through_seq": 0}),
    ("retire_key", {"kid": H, "through_seq": 3, "list_sha256": None}),
    ("cancel", {"ids": [H]}),
    ("cancel", {"issuer": H, "through_seq": 2}),
    ("set_policy", {"policy": POLICY}),
    ("release", {"version": "1.2.3", "artifacts": [{"name": "w.whl", "size": 1, "sha256": H}],
                 "files": {"tesseract_gate/x.py": H}, "code_digest": H, "requires": []}),
    ("revoke_release", {"version": "1.2.3"}),
    ("rotate_root", {"suite": "ed25519+mldsa87", "pub": {"ed25519": b64(32), "mldsa": b64(2592)},
                     "new_sig": {"ed25519": b64(64), "mldsa": b64(4627)}}),
])
def test_validate_args_accepts(action, args):
    assert validate_args(action, args) is args


def test_every_action_is_covered():
    assert set(ACTIONS) == {"block_hash", "quarantine_name", "quarantine_literal", "raise_min_suite",
                            "revoke_self", "revoke_key", "retire_key", "cancel", "set_policy", "release",
                            "revoke_release", "rotate_root"}
    assert set(POLICY_FIELDS) == set(POLICY)


@pytest.mark.parametrize("action,args", [
    ("block_hash", {"sha256": H, "evidence": "manual", "claimed": None, "x": 1}),
    ("block_hash", {"sha256": H, "evidence": "guess", "claimed": None}),
    ("quarantine_name", {"name": "a", "glob": "*"}),
    ("quarantine_name", {"name": ""}),
    ("quarantine_literal", {"hex": "ABCD"}), ("quarantine_literal", {"hex": "abc"}),
    ("quarantine_literal", {"hex": "00" * 4097}),
    ("cancel", {"ids": [H], "issuer": H, "through_seq": 1}),
    ("cancel", {"ids": []}),
    ("revoke_self", {"x": 1}), ("release", {"version": "1.0"}),
    ("set_policy", {"policy": dict(POLICY, stale_feed="never")}),
    ("set_policy", {"policy": dict(POLICY, cert_days=0)}),
    ("set_policy", {"policy": {k: v for k, v in POLICY.items() if k != "cert_days"}}),
    ("rotate_root", {"suite": "ed25519+mldsa87", "pub": {"ed25519": b64(32), "mldsa": b64(1952)},
                     "new_sig": {"ed25519": b64(64), "mldsa": b64(4627)}}),
    ("nonsense", {}),
])
def test_validate_args_refuses(action, args):
    with pytest.raises(ParseError):
        validate_args(action, args)


def test_key_files_and_requests():
    wrapped = {"v": 1, "type": "wrapped_key", "marker": "TESSERACT-GATE-KEY-SIGN", "kid": H,
               "suite": "ed25519+mldsa65", "role": "sign",
               "kdf": {"alg": "argon2id", "version": 19, "salt": b64(16), "t": 3, "m_kib": 262144, "p": 4},
               "aead": {"alg": "chacha20poly1305", "nonce": b64(12)}, "ct": b64(80)}
    assert validate(wrapped, "wrapped_key") is wrapped
    with pytest.raises(ParseError):
        validate(dict(wrapped, kdf=dict(wrapped["kdf"], version=16)), "wrapped_key")
    service = {"v": 1, "type": "service_key", "marker": "TESSERACT-GATE-KEY-SERVICE", "kid": H,
               "suite": "ed25519+mldsa65", "role": "service", "seed": {"ed25519": b64(32), "mldsa": b64(32)}}
    assert validate(service, "service_key") is service
    key = lambda role: {"role": role, "suite": "ed25519+mldsa65",  # noqa: E731
                        "pub": {"ed25519": b64(32), "mldsa": b64(1952)}}
    request = {"v": 1, "type": "cert_request", "machine": "desk", "made_at": 1, "keys": [key("sign"), key("service")]}
    assert validate(request, "cert_request") is request
    for keys in ([key("sign"), key("sign")], [key("sign")]):
        with pytest.raises(ParseError):
            validate(dict(request, keys=keys), "cert_request")
    retire = {"v": 1, "type": "retire_request", "machine": "desk", "made_at": 1,
              "keys": [{"kid": H, "role": "sign", "through_seq": 2}], "sig_ids": ["a" * 64, "b" * 64]}
    assert validate(retire, "retire_request") is retire
    with pytest.raises(ParseError):
        validate(dict(retire, sig_ids=["b" * 64, "a" * 64]), "retire_request")
    pin = {"v": 1, "type": "root_pin", "suite": "ed25519+mldsa87",
           "pub": {"ed25519": b64(32), "mldsa": b64(2592)}, "previous": []}
    assert validate(pin, "root_pin") is pin


@settings(max_examples=300, deadline=None)
@given(json_values())
def test_validate_raises_only_parse_error(x):
    for t in ("cert", "sig", "advisory", "manifest", "override", "local_release", "wrapped_key", "service_key",
              "cert_request", "retire_request", "root_pin"):
        try:
            validate(x, t)
        except ParseError:
            pass


@settings(max_examples=300, deadline=None)
@given(json_values())
def test_validate_args_raises_only_parse_error(x):
    for action in ("block_hash", "cancel", "release", "set_policy", "rotate_root", "quarantine_name"):
        try:
            validate_args(action, x)
        except ParseError:
            pass
