"""Certificates, each key's standing, and what a presented signature is worth (spec §6.5).

The chain is root → certificate → statement. Trust is recomputed from signed objects every time; a key's
standing is live, lapsed, retired, revoked or unknown. Dates are checked against now, never against the
signer's own signed_at, which a holder of an old key could backdate.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, Mapping

from .crypto import PublicKey, suite_rank, verify_object
from .schema import ParseError, is_hex64, object_id, parse_strict, sha256_hex, validate

RETIRE_LIST_MAX = 64 << 20
SIGNING_ROLES = ("sign", "external")
INCOMPLETE = "incomplete"          # a bundle whose listed files are not all there to be judged


@dataclass(frozen=True)
class Cert:
    serial: str
    kid: str
    pub: PublicKey
    machine: str
    role: str
    not_before: int
    not_after: int
    issuer: str
    obj: dict = field(compare=False, repr=False)


@dataclass(frozen=True)
class Retirement:
    through_seq: int
    sig_ids: frozenset[str] | None    # None: the list is missing or does not match its digest


@dataclass(frozen=True)
class SigCheck:
    status: str
    kid: str | None = None
    purpose: str | None = None
    sig_id: str | None = None
    claimed: str | None = None
    machine: str | None = None


def cert_from_object(obj: object, roots: Mapping[str, PublicKey]) -> Cert | None:
    """A certificate the root signed for the key it names, or None. Never raises."""
    try:
        validate(obj, "cert")
        root = roots.get(obj["issuer"])
        if root is None or not verify_object(root, obj):
            return None
        pub = PublicKey.from_json(obj["suite"], obj["pub"])
        if pub.kid != obj["kid"]:
            return None
        return Cert(obj["serial"], obj["kid"], pub, obj["machine"], obj["role"], obj["not_before"],
                    obj["not_after"], obj["issuer"], obj)
    except Exception:
        return None


@dataclass
class TrustState:
    roots: dict[str, PublicKey]
    certs: dict[str, list[Cert]]
    revoked: dict[str, int]
    retired: dict[str, Retirement]
    rotated: dict[str, int] = field(default_factory=dict)    # old root kid -> seq of its rotate_root

    def standing(self, kid: str, now: int) -> str:
        if kid in self.revoked:
            return "revoked"
        if kid in self.retired:
            return "retired"
        certs = self.certs.get(kid)
        if not certs:
            return "unknown"
        if any(c.not_before <= now <= c.not_after for c in certs):
            return "live"
        return "lapsed"

    def key(self, kid: str) -> Cert | None:
        """The key's most recent certificate; every certificate of a key repeats its pub, role and machine."""
        certs = self.certs.get(kid)
        return max(certs, key=lambda c: (c.not_after, c.serial)) if certs else None

    def live_suites(self, now: int) -> list[str]:
        return [self.key(kid).pub.suite for kid in self.certs
                if self.standing(kid, now) == "live" and self.key(kid).role in SIGNING_ROLES]

    def has_cert_at(self, kid: str, t: int) -> bool:
        return any(c.not_before <= t <= c.not_after for c in self.certs.get(kid, ()))


def build_trust(roots: Mapping[str, PublicKey], cert_objects: Iterable[object], revoked: Mapping[str, int],
                retired: Mapping[str, Retirement]) -> TrustState:
    certs: dict[str, list[Cert]] = {}
    seen: set[str] = set()
    for obj in cert_objects:
        c = cert_from_object(obj, roots)
        if c is None or c.serial in seen:
            continue
        seen.add(c.serial)
        certs.setdefault(c.kid, []).append(c)
    return TrustState(dict(roots), certs, dict(revoked), dict(retired))


def retire_list_from_bytes(data: bytes, list_sha256: str) -> frozenset[str] | None:
    """The sorted, unique signature ids of a retirement list whose bytes match the root's digest; else None."""
    try:
        if len(data) > RETIRE_LIST_MAX or sha256_hex(data) != list_sha256:
            return None
        ids = parse_strict(data, max_bytes=RETIRE_LIST_MAX)
        if not isinstance(ids, list) or not all(is_hex64(x) for x in ids):
            return None
        if any(a >= b for a, b in zip(ids, ids[1:])):
            return None
        return frozenset(ids)
    except Exception:
        return None


def _subject_matches(subject: dict, *, sha256: str, size: int, name: str,
                     bundle: Mapping[str, tuple[int, str]] | None) -> tuple[bool | str | None, str | None]:
    """(matches, claimed digest). matches is None when a bundle cannot be judged without its files, and INCOMPLETE
    when the file in hand matches but another file the bundle lists is missing."""
    if subject["kind"] == "file":
        return subject["sha256"] == sha256 and subject["size"] == size, subject["sha256"]
    listed = {f["path"]: (f["size"], f["sha256"]) for f in subject["files"]}
    claimed = listed[name][1] if name in listed else None
    if bundle is None:
        return None, claimed
    if name not in listed or listed[name] != (size, sha256):
        return False, claimed
    if any(bundle.get(path) not in (None, entry) for path, entry in listed.items()):
        return False, claimed
    if any(path not in bundle for path in listed):
        return INCOMPLETE, claimed
    return True, claimed


def classify(sig_obj: object, *, sha256: str, size: int, name: str, bundle: Mapping[str, tuple[int, str]] | None,
             trust: TrustState, min_suite: str, now: int) -> SigCheck:
    """What a presented signature is worth for these bytes (spec §6.5). Never raises."""
    try:
        return _classify(sig_obj, sha256=sha256, size=size, name=name, bundle=bundle, trust=trust,
                         min_suite=min_suite, now=now)
    except Exception:
        return SigCheck("untrusted")


def _classify(sig_obj, *, sha256, size, name, bundle, trust, min_suite, now) -> SigCheck:
    if sig_obj is None:
        return SigCheck("none")
    try:
        validate(sig_obj, "sig")
    except ParseError:
        return SigCheck("untrusted")
    kid, purpose, sig_id = sig_obj["issuer"], sig_obj["purpose"], object_id(sig_obj)
    matches, claimed = _subject_matches(sig_obj["subject"], sha256=sha256, size=size, name=name, bundle=bundle)
    base = {"kid": kid, "purpose": purpose, "sig_id": sig_id, "claimed": claimed}

    root = trust.roots.get(kid)
    if root is not None:
        return SigCheck("false" if verify_object(root, sig_obj) else "untrusted", **base)

    standing = trust.standing(kid, now)
    if standing == "unknown":
        return SigCheck("untrusted", **base)
    cert = trust.key(kid)
    base["machine"] = cert.machine
    if standing == "revoked":
        return SigCheck("revoked", **base)
    signing_role = cert.role in SIGNING_ROLES
    if standing == "live" and not signing_role:
        return SigCheck("false", **base)
    if matches is None:
        return SigCheck("untrusted", **base)
    # A bundle with a listed file missing is judged like a whole one (genuineness, the key's standing, its list, the
    # suite), and is "incomplete" only where it would otherwise be accepted: never evidence, never a way around an
    # alert the key's standing calls for.
    incomplete = matches == INCOMPLETE

    genuine = verify_object(cert.pub, sig_obj) and (incomplete or matches)
    if not genuine:
        return SigCheck({"live": "false", "lapsed": "untrusted"}.get(standing, "retired_unlisted"), **base)

    if standing == "lapsed" or not signing_role:
        return SigCheck("untrusted" if standing == "lapsed" else "retired_unlisted", **base)
    if standing == "retired":
        listed = trust.retired[kid].sig_ids
        if listed is None or sig_id not in listed:
            return SigCheck("retired_unlisted", **base)
    if suite_rank(cert.pub.suite) < suite_rank(min_suite):
        return SigCheck("weak", **base)
    return SigCheck(INCOMPLETE if incomplete else "accepted", **base)
