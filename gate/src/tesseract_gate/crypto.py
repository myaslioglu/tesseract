"""Hybrid Ed25519 + ML-DSA keys and signatures, and keys at rest.

This is the only module that touches pyca/cryptography and argon2-cffi (spec §6.2). A hybrid signature holds
while either family holds, so both halves must verify (§6.4). Every verifier returns a bool and never raises.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property

from cryptography.hazmat.primitives.asymmetric import ed25519

from .schema import MLDSA_PUB_BYTES, SUITES, ParseError, b64d, b64e, canonical, sha256_hex, signed_bytes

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
