"""Manifests and mutual attestation (spec §11): each gate says what it runs; the others compare.

A gate can lie about itself, so this catches drift and accidents, not a careful attacker.
"""

from __future__ import annotations

import platform
import sys

from . import __version__
from .crypto import sign_object, verify_object
from .policy import policy_to_dict
from .release import code_digest, installed_files
from .schema import canonical, sha256_hex


def own_seqs(gate) -> dict[str, int]:
    return {issuer: chain.advisories[-1].seq for issuer, chain in gate.extra.get("chains", {}).items()
            if chain.advisories}


def policy_digest(policy) -> str:
    return sha256_hex(canonical(policy_to_dict(policy)))


def make_manifest(gate) -> dict:
    trust = gate.state.trust
    standings = sorted([kid, trust.standing(kid, gate.now)] for kid in trust.certs)
    tip = gate.log.tip() if gate.log is not None else None
    body = {"v": 1, "type": "manifest", "machine": gate.machine, "gate_version": __version__, "mode": gate.mode,
            "code_digest": code_digest(installed_files()), "policy_digest": policy_digest(gate.state.effective.policy),
            "trust_digest": sha256_hex(canonical(standings)), "seqs": own_seqs(gate),
            "log_tip": {"seq": tip[0], "hash": tip[1]} if tip else None,
            "platform": f"{sys.platform}-{platform.machine()}"[:64], "issued_at": gate.now}
    cert = trust.key(gate.service_kid)
    if cert is not None:
        body["cert"] = cert.obj
    return sign_object(gate.service_key(), body)


def _revoked_versions(gate) -> set[str]:
    out = set()
    for issuer, chain in gate.extra.get("chains", {}).items():
        if issuer in gate.state.trust.roots:
            out |= {a.args["version"] for a in chain.advisories if a.action == "revoke_release"}
    return out


def newest_manifests(gate) -> dict[str, dict]:
    """Each other machine's newest manifest that its service key really signed."""
    objects = gate.extra.get("objects")
    out = {}
    for issuer, found in (objects.manifests.items() if objects else []):
        if issuer == gate.service_kid:
            continue
        cert = gate.state.trust.key(issuer)
        if cert is None or cert.role != "service":
            continue
        valid = [m for m in found if isinstance(m, dict) and verify_object(cert.pub, m)]
        if valid:
            out[issuer] = max(valid, key=lambda m: m.get("issued_at", 0))
    return out


def compare(gate) -> list[tuple[str, str]]:
    releases, revoked = gate.state.effective.releases, _revoked_versions(gate)
    mine = own_seqs(gate)
    my_policy = policy_digest(gate.state.effective.policy)
    problems = []
    for m in newest_manifests(gate).values():
        machine = m.get("machine", "?")
        if m.get("mode") == "dev":
            problems.append((machine, "dev_mode"))
        elif m.get("gate_version") in revoked:
            problems.append((machine, "revoked_release"))
        else:
            release = releases.get(m.get("gate_version"))
            if release is None or release.get("code_digest") != m.get("code_digest"):
                problems.append((machine, "code_digest"))
        if m.get("seqs") == mine and m.get("policy_digest") != my_policy:
            problems.append((machine, "policy_mismatch"))
    return sorted(problems)


def alert_mismatches(gate) -> list[tuple[str, str]]:
    problems = compare(gate)
    for machine, problem in problems:
        gate.alert("attestation_mismatch", f"{machine}-{problem}", machine=machine, problem=problem)
    return problems
