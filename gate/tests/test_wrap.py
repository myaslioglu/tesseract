import copy

import pytest

from tesseract_gate import crypto
from tesseract_gate.crypto import (KdfParams, KeyFileError, PrivateKey, WeakKdf, WrongPassphrase, aead_open, aead_seal,
                                   derive, load_service_key, passphrase_ok, service_key_json, unwrap_key, wrap_key)
from tesseract_gate.schema import SUITES, b64e

PASS = "correct horse battery staple of the gate"
RFC8439_CT = bytes.fromhex(
    "d31a8d34648e60db7b86afbc53ef7ec2a4aded51296e08fea9e2b5a736ee62d63dbea45e8ca9671282fafb69da92728b1a71de0a9e060b"
    "2905d6a5b67ecd3b3692ddbd7f2d778b8c9803aee328091b58fab324e4fad675945585808b4831d7bc3ff4def08e4b7a9de576d26586ce"
    "c64b61161ae10b594f09e26a7e902ecbd0600691")
RFC8439_PT = (b"Ladies and Gentlemen of the class of '99: If I could offer you only one tip for the future, "
              b"sunscreen would be it.")


def test_profiles_and_floor_are_the_spec_values():
    assert crypto.KDF_PROFILES == {"root": KdfParams(4, 1048576, 4), "sign": KdfParams(3, 262144, 4)}
    assert crypto.KDF_FLOOR == KdfParams(3, 65536, 1)


def test_argon2id_reference_vector():                 # phc-winner-argon2 test.c, Argon2id v19
    assert derive(b"password", b"somesalt", KdfParams(2, 65536, 1)).hex() == \
        "09316115d5cf24ed5a15a31a3ba326e5cf32edc24702987c02b6566f61913cf7"


def test_chacha20poly1305_rfc8439_2_8_2():
    key, nonce = bytes(range(0x80, 0xA0)), bytes.fromhex("070000004041424344454647")
    aad = bytes.fromhex("50515253c0c1c2c3c4c5c6c7")
    assert aead_seal(key, nonce, aad, RFC8439_PT) == RFC8439_CT
    assert aead_open(key, nonce, aad, RFC8439_CT) == RFC8439_PT


def test_roundtrip(fast_kdf):
    k = PrivateKey.generate(SUITES[0])
    w = wrap_key(k, "sign", PASS)
    assert w["marker"] == "TESSERACT-GATE-KEY-SIGN" and unwrap_key(w, PASS).public.kid == k.public.kid
    r = PrivateKey.generate(SUITES[1])
    assert unwrap_key(wrap_key(r, "root", PASS), PASS).public == r.public


def test_wrong_passphrase(fast_kdf):
    with pytest.raises(WrongPassphrase):
        unwrap_key(wrap_key(PrivateKey.generate(SUITES[0]), "sign", PASS), PASS + "x")


@pytest.mark.parametrize("path", [("kid",), ("role",), ("suite",), ("kdf", "salt"), ("aead", "nonce"), ("marker",)])
def test_header_is_bound(fast_kdf, path):
    w = wrap_key(PrivateKey.generate(SUITES[0]), "sign", PASS)
    other = wrap_key(PrivateKey.generate(SUITES[1]), "root", PASS)
    tampered = copy.deepcopy(w)
    ref, src = tampered, other
    for p in path[:-1]:
        ref, src = ref[p], src[p]
    ref[path[-1]] = src[path[-1]]
    with pytest.raises(KeyFileError):
        unwrap_key(tampered, PASS)


def test_garbage_is_a_key_file_error():
    for junk in (None, {}, {"type": "wrapped_key"}, "x"):
        with pytest.raises(KeyFileError):
            unwrap_key(junk, PASS)


def test_floor_is_checked_before_deriving(monkeypatch):
    w = {"v": 1, "type": "wrapped_key", "marker": "TESSERACT-GATE-KEY-SIGN", "kid": "a" * 64,
         "suite": "ed25519+mldsa65", "role": "sign",
         "kdf": {"alg": "argon2id", "version": 19, "salt": b64e(bytes(16)), "t": 2, "m_kib": 262144, "p": 4},
         "aead": {"alg": "chacha20poly1305", "nonce": b64e(bytes(12))}, "ct": b64e(bytes(80))}
    monkeypatch.setattr(crypto, "derive", lambda *a: pytest.fail("derived below the floor"))
    with pytest.raises(WeakKdf):
        unwrap_key(w, PASS)
    with pytest.raises(WeakKdf):
        unwrap_key(dict(w, kdf=dict(w["kdf"], t=3, m_kib=65535)), PASS)


def test_fresh_salt_and_nonce(fast_kdf):
    k = PrivateKey.generate(SUITES[0])
    a, b = wrap_key(k, "sign", PASS), wrap_key(k, "sign", PASS)
    assert a["kdf"]["salt"] != b["kdf"]["salt"] and a["aead"]["nonce"] != b["aead"]["nonce"]


def test_wrap_refuses_a_weak_passphrase_and_a_bad_role(fast_kdf):
    k = PrivateKey.generate(SUITES[0])
    with pytest.raises(ValueError):
        wrap_key(k, "sign", "short")
    with pytest.raises(ValueError):
        wrap_key(k, "service", PASS)


def test_passphrase_is_nfc_normalised(fast_kdf):
    k = PrivateKey.generate(SUITES[0])
    composed = "café au lait with a long passphrase"
    decomposed = "café au lait with a long passphrase"
    assert unwrap_key(wrap_key(k, "sign", composed), decomposed).public == k.public


@pytest.mark.parametrize("p,ok", [("a" * 19, False), ("a" * 20, True), ("one two three four five six", True),
                                  ("one two six ten red", False), ("a b c d e f", True)])
def test_passphrase_rule(p, ok):
    assert passphrase_ok(p) is ok


def test_service_key_roundtrip():
    k = PrivateKey.generate(SUITES[0])
    j = service_key_json(k)
    assert j["marker"] == "TESSERACT-GATE-KEY-SERVICE" and load_service_key(j).public.kid == k.public.kid
    with pytest.raises(KeyFileError):
        load_service_key(dict(j, kid="0" * 64))
    with pytest.raises(KeyFileError):
        load_service_key(dict(j, marker="TESSERACT-GATE-KEY-SIGN"))
