import copy
import json
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from conftest import SIGNED_TYPES, json_values
from tesseract_gate.crypto import (PrivateKey, PublicKey, mldsa_available, mldsa_verify, sign_object, suite_rank,
                                   verify, verify_object)
from tesseract_gate.schema import SUITES, ParseError, b64d, b64e, canonical, is_int, sha256_hex

CASES = json.loads((Path(__file__).parent / "vectors/acvp_mldsa_sigver.json").read_text())["cases"]
PSET = {"ML-DSA-65": "ed25519+mldsa65", "ML-DSA-87": "ed25519+mldsa87"}
PUB = PrivateKey.generate(SUITES[0]).public


@pytest.mark.parametrize("c", CASES, ids=lambda c: f'{c["parameterSet"]}-{c["tcId"]}')
def test_acvp_mldsa_sigver(c):
    assert mldsa_verify(PSET[c["parameterSet"]], bytes.fromhex(c["pk"]), bytes.fromhex(c["signature"]),
                        bytes.fromhex(c["message"]), bytes.fromhex(c["context"])) is c["testPassed"]


def test_acvp_vectors_cover_both_outcomes():
    assert len(CASES) == 10 and sum(c["testPassed"] for c in CASES) == 2


def test_mldsa_available():
    assert mldsa_available() is True


def test_rfc8032_test_1():
    k = PrivateKey.from_seeds("ed25519+mldsa65",
                              bytes.fromhex("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60"),
                              bytes(32))
    assert k.public.ed25519.hex() == "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a"
    assert b64d(k.sign(b"")["ed25519"]).hex() == (
        "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e0652249015"
        "55fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b")


@pytest.mark.parametrize("suite", SUITES)
def test_roundtrip(suite):
    k = PrivateKey.generate(suite)
    assert verify(k.public, b"m", k.sign(b"m")) and not verify(k.public, b"n", k.sign(b"m"))


def test_seeds_roundtrip():
    k = PrivateKey.generate(SUITES[1])
    again = PrivateKey.from_seeds(SUITES[1], *k.seeds())
    assert again.public == k.public and verify(again.public, b"x", k.sign(b"x"))


def test_each_half_matters():
    k = PrivateKey.generate(SUITES[0])
    s = k.sign(b"m")
    for half in ("ed25519", "mldsa"):
        raw = bytearray(b64d(s[half]))
        raw[0] ^= 1
        assert not verify(k.public, b"m", dict(s, **{half: b64e(bytes(raw))}))
    assert not verify(k.public, b"m", {"ed25519": s["ed25519"]})
    assert not verify(k.public, b"m", dict(s, extra="x"))
    assert not verify(k.public, b"m", {"ed25519": s["mldsa"], "mldsa": s["ed25519"]})
    other = PrivateKey.generate(SUITES[0]).sign(b"m")
    assert not verify(k.public, b"m", {"ed25519": s["ed25519"], "mldsa": other["mldsa"]})


def test_kid():
    k = PrivateKey.generate(SUITES[1])
    assert k.public.kid == sha256_hex(canonical({"suite": SUITES[1], "pub": k.public.to_json()}))


def test_public_from_json_checks_lengths():
    k = PrivateKey.generate(SUITES[0])
    j = k.public.to_json()
    assert PublicKey.from_json(SUITES[0], j) == k.public
    with pytest.raises(ParseError):
        PublicKey.from_json(SUITES[1], j)            # mldsa65 key bytes under the mldsa87 suite
    with pytest.raises(ParseError):
        PublicKey.from_json(SUITES[0], dict(j, ed25519=b64e(bytes(31))))
    with pytest.raises(ParseError):
        PublicKey.from_json("rsa", j)


def test_suite_rank():
    assert suite_rank("ed25519+mldsa65") == 0 and suite_rank("ed25519+mldsa87") == 1
    with pytest.raises(ParseError):
        suite_rank("ed25519+mldsa44")


def test_sign_object_binds_every_field(valid_sig):
    k = PrivateKey.generate(SUITES[0])
    obj = sign_object(k, {key: v for key, v in valid_sig.items() if key not in ("sig", "issuer")})
    assert obj["issuer"] == k.public.kid and verify_object(k.public, obj)
    assert verify_object(k.public, dict(obj, cert={"any": 1}))   # cert is outside the signed bytes
    for key in obj:
        if key not in ("sig", "cert"):
            assert not verify_object(k.public, dict(obj, **{key: "tampered"}))


def test_sign_object_refuses_a_foreign_issuer(valid_sig):
    k = PrivateKey.generate(SUITES[0])
    with pytest.raises(ValueError):
        sign_object(k, dict(valid_sig, issuer="f" * 64))


def test_verify_object_needs_the_issuer():
    k = PrivateKey.generate(SUITES[0])
    obj = sign_object(k, {"v": 1, "type": "local_release", "sha256": "c" * 64, "created_at": 1})
    assert not verify_object(PrivateKey.generate(SUITES[0]).public, obj)
    assert not verify_object(k.public, {key: v for key, v in obj.items() if key != "issuer"})
    assert not verify_object(k.public, "not an object")


def _leaves(obj, path=()):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from _leaves(v, path + (k,))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from _leaves(v, path + (i,))
    else:
        yield path


@pytest.mark.parametrize("type_name", SIGNED_TYPES)
def test_tamper_every_signed_field(request, type_name):        # §14: generated from the schema table
    k = PrivateKey.generate(SUITES[0])
    base = request.getfixturevalue(f"valid_{type_name}")
    obj = sign_object(k, {key: v for key, v in base.items() if key not in ("sig", "issuer", "cert")})
    assert verify_object(k.public, obj)
    for path in _leaves({key: v for key, v in obj.items() if key not in ("sig", "cert")}):
        bad = copy.deepcopy(obj)
        ref = bad
        for p in path[:-1]:
            ref = ref[p]
        old = ref[path[-1]]
        ref[path[-1]] = (old + 1) if is_int(old) else (not old) if isinstance(old, bool) else "x" if old != "x" else "y"
        assert not verify_object(k.public, bad), path


def test_mldsa_half_uses_empty_context():
    from cryptography.hazmat.primitives.asymmetric import mldsa
    k = PrivateKey.generate(SUITES[0])
    s = k.sign(b"m")
    mldsa.MLDSA65PublicKey.from_public_bytes(k.public.mldsa).verify(b64d(s["mldsa"]), b"m")


@settings(max_examples=200, deadline=None)
@given(json_values(), st.binary(max_size=64))
def test_verify_never_raises(sig, msg):
    assert verify(PUB, msg, sig) in (True, False)


@settings(max_examples=200, deadline=None)
@given(json_values())
def test_verify_object_never_raises(obj):
    assert verify_object(PUB, obj) in (True, False)
