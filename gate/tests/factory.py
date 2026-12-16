"""Builders for keys, certificates, signatures and trust states used across the tests."""

import secrets

from tesseract_gate.crypto import PrivateKey, sign_object
from tesseract_gate.schema import sha256_hex
from tesseract_gate.trust import TrustState, build_trust

T0 = 1_800_000_000
DAY = 86_400
S65, S87 = "ed25519+mldsa65", "ed25519+mldsa87"


def root_key() -> PrivateKey:
    return PrivateKey.generate(S87)


def key(suite: str = S65) -> PrivateKey:
    return PrivateKey.generate(suite)


def roots(*root_keys: PrivateKey) -> dict:
    return {r.public.kid: r.public for r in root_keys}


def cert(root: PrivateKey, k: PrivateKey, *, machine: str = "laptop", role: str = "sign", nb: int = T0 - DAY,
         na: int = T0 + 365 * DAY, serial: str | None = None) -> dict:
    return sign_object(root, {"v": 1, "type": "cert", "serial": serial or secrets.token_hex(16),
                              "kid": k.public.kid, "suite": k.suite, "pub": k.public.to_json(), "machine": machine,
                              "role": role, "not_before": nb, "not_after": na})


def file_sig(k: PrivateKey, data: bytes, *, cert: dict | None = None, name: str = "tool.py", purpose: str = "code",
             basis: str = "authored", signed_at: int = T0) -> dict:
    body = {"v": 1, "type": "sig", "purpose": purpose, "basis": basis,
            "subject": {"kind": "file", "name": name, "size": len(data), "sha256": sha256_hex(data)},
            "signed_at": signed_at}
    if cert is not None:
        body["cert"] = cert
    return sign_object(k, body)


def bundle_sig(k: PrivateKey, files: dict, *, cert: dict | None = None, purpose: str = "code",
               signed_at: int = T0) -> dict:
    entries = [{"path": p, "size": len(b), "sha256": sha256_hex(b)} for p, b in sorted(files.items())]
    body = {"v": 1, "type": "sig", "purpose": purpose, "basis": "authored",
            "subject": {"kind": "bundle", "files": entries}, "signed_at": signed_at}
    if cert is not None:
        body["cert"] = cert
    return sign_object(k, body)


def trust_of(root: PrivateKey, *cert_objs: dict, revoked: dict | None = None,
             retired: dict | None = None) -> TrustState:
    return build_trust(roots(root), cert_objs, revoked or {}, retired or {})
