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


# --- advisories (Task 5) ----------------------------------------------------------------------------------------

from tesseract_gate.advisory import Effective, fold, make_advisory, verify_chains  # noqa: E402
from tesseract_gate.schema import object_id  # noqa: E402


def adv(k: PrivateKey, seq: int, action: str, args: dict, *, prev: str | None = None, issued_at: int = T0,
        expires_at: int | None = T0 + 30 * DAY, cert: dict | None = None) -> dict:
    return make_advisory(k, seq=seq, prev=prev if prev is not None else k.public.kid, action=action, args=args,
                         issued_at=issued_at, expires_at=expires_at, cert=cert)


def chain_objs(k: PrivateKey, items: list, **kw) -> dict:
    """Advisories seq 1..n, each linked to the one before."""
    out, prev = {}, k.public.kid
    for seq, (action, args) in enumerate(items, start=1):
        out[seq] = adv(k, seq, action, args, prev=prev, **kw)
        prev = object_id(out[seq])
    return out


def keys_of(trust: TrustState):
    def lookup(kid: str):
        if kid in trust.roots:
            return trust.roots[kid]
        c = trust.key(kid)
        return c.pub if c else None
    return lookup


def fold_of(trust: TrustState, *issuer_objs, now: int = T0) -> Effective:
    objects = {k.public.kid: objs for k, objs in issuer_objs}
    return fold(verify_chains(objects, keys_of(trust)), trust, now)


# --- decisions (Task 8) -----------------------------------------------------------------------------------------

from tesseract_gate.decide import Request, State  # noqa: E402


def state(trust: TrustState, effective: Effective | None = None, **kw) -> State:
    return State(True, trust, effective if effective is not None else Effective(), **kw)


def req(kind: str, direction: str = "in", signature: object = None, subject: str = "tool.py",
        boundary: str = "file") -> Request:
    return Request(boundary, direction, kind, subject, b"", signature)


# --- the gate's home (Task 12) ----------------------------------------------------------------------------------


def put_feed(home, *objs: dict) -> None:
    from tesseract_gate.feedfiles import write_object
    for obj in objs:
        write_object(home.feed, obj)
