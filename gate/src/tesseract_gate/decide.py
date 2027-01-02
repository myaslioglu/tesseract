"""decide(): the pure decision (spec §6.3). No clock, file or network access; it never raises.

The gate measures the facts (digest, size, findings, bundle digests) and passes them in, so this function
stays pure while files stream. It knows no boundary by name: rules follow the direction and the kind.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping

from .advisory import Effective
from .checks import Finding
from .trust import SigCheck, TrustState, classify

KINDS = frozenset({("in", "code"), ("in", "document"), ("out", "document"), ("out", "commits")})
VERDICTS = ("allow", "deny", "quarantine", "ask")
_CODE_STATUS = {
    "none": ("ask", "unsigned"),
    "untrusted": ("ask", "untrusted_signature"),
    "weak": ("ask", "weak_signature"),
    "false": ("deny", "false_signature"),
    "revoked": ("deny", "revoked_signature"),
    "retired_unlisted": ("deny", "retired_unlisted"),
    "incomplete": ("deny", "bundle_incomplete"),
}
_BAD_GSIG = {"false": "false_signature", "revoked": "revoked_signature", "retired_unlisted": "retired_unlisted"}


@dataclass(frozen=True)
class Request:
    boundary: str
    direction: str
    kind: str
    subject: str
    content: bytes | Path
    signature: object | None
    context: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class Facts:
    sha256: str | None
    size: int | None
    findings: tuple[Finding, ...] = ()
    bundle: Mapping[str, tuple[int, str]] | None = None
    unreadable: str | None = None
    known_document: bool = True


@dataclass(frozen=True)
class State:
    healthy: bool
    trust: TrustState
    effective: Effective
    local_releases: frozenset[str] = frozenset()
    overrides: frozenset[str] = frozenset()
    feed_stale: bool = False
    health: tuple[str, ...] = ()


@dataclass(frozen=True)
class Decision:
    verdict: str
    reasons: tuple[str, ...]
    findings: tuple[Finding, ...] = ()
    sha256: str | None = None
    signer: str | None = None
    log_seq: int | None = None
    sig_id: str | None = None
    evidence: str | None = None
    claimed: str | None = None
    sig_status: str | None = None


def decide(request: Request, facts: Facts, state: State, now: int) -> Decision:
    try:
        return _decide(request, facts, state, now)
    except Exception:
        return Decision("deny", ("internal_error",), sha256=getattr(facts, "sha256", None))


def _decide(request: Request, facts: Facts, state: State, now: int) -> Decision:
    def done(verdict: str, reasons, sig: SigCheck | None = None, evidence: str | None = None) -> Decision:
        return Decision(verdict, tuple(reasons), tuple(facts.findings), facts.sha256,
                        sig.kid if sig else None, None, sig.sig_id if sig else None, evidence,
                        sig.claimed if (sig and evidence) else None, sig.status if sig else None)

    # 1. Health and shape.
    if not state.healthy:
        return done("deny", ("unhealthy",))
    direction, kind = request.direction, request.kind
    if (not isinstance(request.boundary, str) or not request.boundary or not isinstance(direction, str)
            or not isinstance(kind, str) or (direction, kind) not in KINDS):
        return done("deny", ("malformed",))
    if facts.unreadable:
        return done("deny", ("unreadable",))
    effective = state.effective
    policy = effective.policy
    incoming, is_code = direction == "in", kind == "code"

    # 2. A stale feed may close code.
    if is_code and state.feed_stale and policy.stale_feed == "deny_code":
        return done("deny", ("stale_feed",))

    # 3. What the presented signature is worth.
    sig = classify(request.signature, sha256=facts.sha256 or "", size=facts.size or 0, name=request.subject,
                   bundle=facts.bundle, trust=state.trust, min_suite=effective.min_suite, now=now)
    code_signature = sig.status == "accepted" and sig.purpose == "code"
    evidence = None
    if sig.status == "false" and (is_code or (incoming and sig.purpose == "code")):
        evidence = "false_signature"
    hold = "quarantine" if (incoming and not is_code) else "deny"

    # 4. Blocks, by who made them. A provenance signature never lifts one.
    reasons: list[str] = []
    sources = effective.blocks.get(facts.sha256, frozenset()) if facts.sha256 else frozenset()
    released = bool(facts.sha256) and facts.sha256 in state.local_releases
    if any(s.cls == "root" for s in sources):
        return done(hold, ("blocked_root",), sig, evidence)
    for s in sources:
        if s.cls == "manual" and not ((code_signature and sig.machine != s.machine) or released):
            return done(hold, ("blocked_manual",), sig, evidence)
    if any(s.cls == "auto" for s in sources):
        if is_code and not code_signature:
            return done("deny", ("blocked_auto",), sig, evidence)
        if not is_code:
            reasons.append("auto_block_noted")

    # 5. Incoming code.
    if incoming and is_code:
        if code_signature:
            return done("allow", ("signed",), sig, evidence)
        if sig.status == "accepted":
            return done("ask", ("provenance_only",), sig, evidence)
        verdict, reason = _CODE_STATUS[sig.status]
        return done(verdict, (reason,), sig, evidence)

    # 6. Incoming, any other kind.
    if incoming:
        liftable: list[str] = []
        root_threat = False
        for f in facts.findings:
            if f.severity == "threat":
                if f.source == "root":
                    root_threat = True
                elif "threat" not in liftable:
                    liftable.append("threat")
        if sig.status in _BAD_GSIG:
            liftable.append(_BAD_GSIG[sig.status])
        if policy.unknown_document == "quarantine" and not facts.known_document:
            liftable.append("unknown_document")
        if root_threat:
            return done("quarantine", ["threat_root"] + liftable, sig, evidence)
        if liftable and not released:
            return done("quarantine", liftable, sig, evidence)
        return done("allow", reasons + (["released_locally"] if liftable else ["clean"]), sig, evidence)

    # 7. Outgoing, any kind.
    overridden = False
    for f in facts.findings:
        if f.severity != "stop":
            continue
        if f.overridable and f.keyed is not None and f.keyed in state.overrides:
            overridden = True
            continue
        return done("ask", ["secret_stop"] + (["overridden"] if overridden else []), sig, evidence)
    if any(f.severity == "opaque" for f in facts.findings):
        if policy.opaque_out == "deny":
            return done("deny", ("opaque",), sig, evidence)
        if policy.opaque_out == "ask":
            return done("ask", ("opaque",), sig, evidence)
        reasons.append("opaque")
    if overridden:
        reasons.insert(0, "overridden")
    else:
        reasons.insert(0, "clean")
    if any(f.severity == "warn" for f in facts.findings):
        reasons.append("warn")
    return done("allow", reasons, sig, evidence)
