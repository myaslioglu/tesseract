"""Hybrid Ed25519 + ML-DSA keys and signatures, and keys at rest.

This is the only module that touches pyca/cryptography and argon2-cffi (spec §6.2). A hybrid signature holds
while either family holds, so both halves must verify (§6.4). Every verifier returns a bool and never raises.
"""

from __future__ import annotations

import os
import unicodedata
from dataclasses import dataclass
from functools import cached_property

from argon2.low_level import Type, hash_secret_raw
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.asymmetric import ed25519
from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305

from .schema import (MLDSA_PUB_BYTES, SUITES, ParseError, b64d, b64e, canonical, parse_strict, sha256_hex,
                     signed_bytes, validate)

try:  # cryptography >= 47 ships ML-DSA; without it the gate refuses to start (selfcheck)
    from cryptography.hazmat.primitives.asymmetric import mldsa as _mldsa
except ImportError:  # pragma: no cover - exercised only on an old library
    _mldsa = None


def suite_rank(suite: str) -> int:
    """0 for ed25519+mldsa65, 1 for ed25519+mldsa87; ParseError for anything else."""
    if not isinstance(suite, str) or suite not in SUITES:
        raise ParseError(f"unknown suite {suite!r}")
    return SUITES.index(suite)


def mldsa_available() -> bool:
    return _mldsa is not None and all(
        hasattr(_mldsa, name) for name in ("MLDSA65PrivateKey", "MLDSA65PublicKey", "MLDSA87PrivateKey",
                                           "MLDSA87PublicKey"))


def _mldsa_classes(suite: str) -> tuple[type, type]:
    if not mldsa_available():
        raise ParseError("ML-DSA is not available in this cryptography build")
    if suite == SUITES[0]:
        return _mldsa.MLDSA65PrivateKey, _mldsa.MLDSA65PublicKey
    if suite == SUITES[1]:
        return _mldsa.MLDSA87PrivateKey, _mldsa.MLDSA87PublicKey
    raise ParseError(f"unknown suite {suite!r}")


def mldsa_verify(suite: str, pub: bytes, sig: bytes, msg: bytes, context: bytes = b"") -> bool:
    """Pure ML-DSA verification (FIPS 204, external interface). Never raises."""
    try:
        _, public_class = _mldsa_classes(suite)
        key = public_class.from_public_bytes(bytes(pub))
        key.verify(bytes(sig), bytes(msg), bytes(context) if context else None)
        return True
    except Exception:
        return False


@dataclass(frozen=True)
class PublicKey:
    suite: str
    ed25519: bytes
    mldsa: bytes

    def to_json(self) -> dict:
        return {"ed25519": b64e(self.ed25519), "mldsa": b64e(self.mldsa)}

    @cached_property
    def kid(self) -> str:
        """SHA-256 of the canonical {"suite", "pub"}: it survives a renewed certificate."""
        return sha256_hex(canonical({"suite": self.suite, "pub": self.to_json()}))

    @staticmethod
    def from_json(suite: str, pub: object) -> PublicKey:
        if not isinstance(suite, str) or suite not in SUITES:
            raise ParseError(f"unknown suite {suite!r}")
        if not isinstance(pub, dict) or set(pub) != {"ed25519", "mldsa"}:
            raise ParseError("a public key is exactly {ed25519, mldsa}")
        return PublicKey(suite, b64d(pub["ed25519"], length=32), b64d(pub["mldsa"], length=MLDSA_PUB_BYTES[suite]))


class PrivateKey:
    """An Ed25519 key and an ML-DSA key used together. Stored only as their two 32-byte seeds."""

    def __init__(self, suite: str, ed_key: ed25519.Ed25519PrivateKey, mldsa_key: object) -> None:
        self.suite = suite
        self._ed = ed_key
        self._mldsa = mldsa_key
        self.public = PublicKey(suite, ed_key.public_key().public_bytes_raw(),
                                mldsa_key.public_key().public_bytes_raw())

    @classmethod
    def generate(cls, suite: str) -> PrivateKey:
        private_class, _ = _mldsa_classes(suite)
        return cls(suite, ed25519.Ed25519PrivateKey.generate(), private_class.generate())

    @classmethod
    def from_seeds(cls, suite: str, ed25519_seed: bytes, mldsa_seed: bytes) -> PrivateKey:
        if len(ed25519_seed) != 32 or len(mldsa_seed) != 32:
            raise ParseError("each seed is 32 bytes")
        private_class, _ = _mldsa_classes(suite)
        return cls(suite, ed25519.Ed25519PrivateKey.from_private_bytes(bytes(ed25519_seed)),
                   private_class.from_seed_bytes(bytes(mldsa_seed)))

    def seeds(self) -> tuple[bytes, bytes]:
        return self._ed.private_bytes_raw(), self._mldsa.private_bytes_raw()

    def sign(self, message: bytes) -> dict:
        message = bytes(message)
        return {"ed25519": b64e(self._ed.sign(message)), "mldsa": b64e(self._mldsa.sign(message))}

    def __repr__(self) -> str:  # never show key material
        return f"PrivateKey({self.suite}, kid={self.public.kid[:16]})"


def verify(pub: PublicKey, message: bytes, sig: object) -> bool:
    """Both halves must verify over the same message. Never raises."""
    try:
        if not isinstance(pub, PublicKey) or not isinstance(message, (bytes, bytearray)):
            return False
        if not isinstance(sig, dict) or set(sig) != {"ed25519", "mldsa"}:
            return False
        ed_sig = b64d(sig["ed25519"], length=64)
        mldsa_sig = b64d(sig["mldsa"])
        ed25519.Ed25519PublicKey.from_public_bytes(pub.ed25519).verify(ed_sig, bytes(message))
        return mldsa_verify(pub.suite, pub.mldsa, mldsa_sig, bytes(message))
    except Exception:
        return False


def sign_object(key: PrivateKey, obj: dict) -> dict:
    """Return a copy of obj with issuer set to the key's kid and a hybrid signature over its signed bytes."""
    if not isinstance(obj, dict):
        raise ParseError("only a JSON object can be signed")
    issuer = obj.get("issuer")
    if issuer is not None and issuer != key.public.kid:
        raise ValueError("the object names a different issuer")
    out = {k: v for k, v in obj.items() if k != "sig"}
    out["issuer"] = key.public.kid
    out["sig"] = key.sign(signed_bytes(out))
    return out


def verify_object(pub: PublicKey, obj: object) -> bool:
    """The object's issuer is this key and both signatures cover its signed bytes. Never raises."""
    try:
        if not isinstance(pub, PublicKey) or not isinstance(obj, dict) or obj.get("issuer") != pub.kid:
            return False
        return verify(pub, signed_bytes(obj), obj.get("sig"))
    except Exception:
        return False


# --- keys at rest (spec §6.5) -----------------------------------------------------------------------------------


@dataclass(frozen=True)
class KdfParams:
    t: int
    m_kib: int
    p: int


KDF_PROFILES = {"root": KdfParams(4, 1048576, 4), "sign": KdfParams(3, 262144, 4)}
KDF_FLOOR = KdfParams(3, 65536, 1)
MARKERS = {"root": "TESSERACT-GATE-KEY-ROOT", "sign": "TESSERACT-GATE-KEY-SIGN",
           "service": "TESSERACT-GATE-KEY-SERVICE"}


class KeyFileError(Exception):
    """A key file that cannot be used: malformed, tampered with, or not the key it claims to be."""


class WrongPassphrase(KeyFileError):
    """The passphrase does not open this key file (or the file's header was changed)."""


class WeakKdf(KeyFileError):
    """The file's Argon2id parameters are below the floor; refused before anything is derived."""


def passphrase_ok(passphrase: str) -> bool:
    """A new passphrase needs at least 20 characters, or at least 6 whitespace-separated words."""
    text = unicodedata.normalize("NFC", passphrase)
    return len(text) >= 20 or len(text.split()) >= 6


def _passphrase_bytes(passphrase: str) -> bytes:
    return unicodedata.normalize("NFC", passphrase).encode("utf-8")


def derive(passphrase: bytes, salt: bytes, params: KdfParams) -> bytes:
    """Argon2id, version 19, 32-byte output."""
    return hash_secret_raw(secret=passphrase, salt=salt, time_cost=params.t, memory_cost=params.m_kib,
                           parallelism=params.p, hash_len=32, type=Type.ID, version=19)


def aead_seal(key: bytes, nonce: bytes, aad: bytes, plaintext: bytes) -> bytes:
    return ChaCha20Poly1305(key).encrypt(nonce, plaintext, aad)


def aead_open(key: bytes, nonce: bytes, aad: bytes, ciphertext: bytes) -> bytes:
    return ChaCha20Poly1305(key).decrypt(nonce, ciphertext, aad)


def _seeds_json(key: PrivateKey) -> dict:
    ed_seed, mldsa_seed = key.seeds()
    return {"ed25519": b64e(ed_seed), "mldsa": b64e(mldsa_seed)}


def wrap_key(key: PrivateKey, role: str, passphrase: str) -> dict:
    """Encrypt a root or sign key under a passphrase; the whole header is the AEAD's associated data."""
    if role not in ("root", "sign"):
        raise ValueError(f"only root and sign keys are wrapped, not {role!r}")
    if not passphrase_ok(passphrase):
        raise ValueError("a new passphrase needs 20 characters or 6 words")
    params = KDF_PROFILES[role]
    salt, nonce = os.urandom(16), os.urandom(12)
    header = {"v": 1, "type": "wrapped_key", "marker": MARKERS[role], "kid": key.public.kid, "suite": key.suite,
              "role": role,
              "kdf": {"alg": "argon2id", "version": 19, "salt": b64e(salt), "t": params.t, "m_kib": params.m_kib,
                      "p": params.p},
              "aead": {"alg": "chacha20poly1305", "nonce": b64e(nonce)}}
    secret = derive(_passphrase_bytes(passphrase), salt, params)
    ct = aead_seal(secret, nonce, canonical(header), canonical(_seeds_json(key)))
    return {**header, "ct": b64e(ct)}


def _key_from_seeds(suite: str, seeds: object, kid: str) -> PrivateKey:
    if not isinstance(seeds, dict) or set(seeds) != {"ed25519", "mldsa"}:
        raise KeyFileError("the key file does not hold two seeds")
    try:
        key = PrivateKey.from_seeds(suite, b64d(seeds["ed25519"], length=32), b64d(seeds["mldsa"], length=32))
    except (ParseError, ValueError) as exc:
        raise KeyFileError(f"bad seeds: {exc}") from None
    if key.public.kid != kid:
        raise KeyFileError("the key does not match the kid its file names")
    return key


def unwrap_key(wrapped: object, passphrase: str) -> PrivateKey:
    """Open a wrapped key: schema, marker, KDF floor (before deriving), AEAD, then the kid."""
    try:
        validate(wrapped, "wrapped_key")
    except ParseError as exc:
        raise KeyFileError(f"not a wrapped key: {exc}") from None
    role = wrapped["role"]
    if wrapped["marker"] != MARKERS[role]:
        raise KeyFileError("the marker does not match the role")
    kdf = wrapped["kdf"]
    floor = KDF_FLOOR
    if kdf["t"] < floor.t or kdf["m_kib"] < floor.m_kib or kdf["p"] < floor.p:
        raise WeakKdf("the key file's Argon2id parameters are below the floor")
    params = KdfParams(kdf["t"], kdf["m_kib"], kdf["p"])
    secret = derive(_passphrase_bytes(passphrase), b64d(kdf["salt"]), params)
    header = {k: v for k, v in wrapped.items() if k != "ct"}
    try:
        plain = aead_open(secret, b64d(wrapped["aead"]["nonce"]), canonical(header), b64d(wrapped["ct"]))
    except InvalidTag:
        raise WrongPassphrase("wrong passphrase, or the key file was changed") from None
    try:
        seeds = parse_strict(plain)
    except ParseError as exc:
        raise KeyFileError(f"bad key payload: {exc}") from None
    return _key_from_seeds(wrapped["suite"], seeds, wrapped["kid"])


def service_key_json(key: PrivateKey) -> dict:
    """The service key is kept in a 0600 file without a passphrase (spec §6.5)."""
    return {"v": 1, "type": "service_key", "marker": MARKERS["service"], "kid": key.public.kid, "suite": key.suite,
            "role": "service", "seed": _seeds_json(key)}


def load_service_key(obj: object) -> PrivateKey:
    try:
        validate(obj, "service_key")
    except ParseError as exc:
        raise KeyFileError(f"not a service key: {exc}") from None
    if obj["marker"] != MARKERS["service"]:
        raise KeyFileError("the marker does not match the role")
    return _key_from_seeds(obj["suite"], obj["seed"], obj["kid"])
