"""Retirement (spec §6.5): a leaving machine's keys sign nothing new; what its sign key signed stays valid.

The signer writes signed_at, so time cannot tell old signatures from new ones; retirement therefore freezes a
list of signature ids taken from the leaving machine's verified log. The root signs retire_key for each key.
"""

from __future__ import annotations

from pathlib import Path

from . import prompts
from .advise import _own_chain, next_seq
from .advisory import make_advisory
from .enroll import fingerprint_ok, grouped, log_root_signed, request_fingerprint
from .errors import UsageError
from .feedfiles import write_object, write_retire_list
from .log import LogError
from .rootcmds import open_root, publish
from .schema import ParseError, object_id, validate


def export_request(gate) -> dict:
    if gate.log is None or gate.sign_kid is None or gate.service_kid is None:
        raise UsageError("this machine is not enrolled")
    ok, bad = gate.log.verify()
    if not ok:
        raise LogError(f"the log is broken at entry {bad}: revoke this machine's keys instead of retiring them")
    sig_ids = sorted({e["sig_id"] for e in gate.log.entries() if e.get("event") == "sign" and e.get("sig_id")})
    keys = [{"kid": kid, "role": role, "through_seq": len(_own_chain(gate.home, kid))}
            for kid, role in ((gate.sign_kid, "sign"), (gate.service_kid, "service"))]
    request = {"v": 1, "type": "retire_request", "machine": gate.machine, "made_at": gate.now, "keys": keys,
               "sig_ids": sig_ids}
    validate(request, "retire_request")
    return request


def root_retire(gate, root_dir: Path, request: dict) -> list[str]:
    try:
        validate(request, "retire_request")
    except ParseError as exc:
        raise UsageError(f"not a retirement request: {exc}") from None
    trust = gate.state.trust
    for entry in request["keys"]:
        cert = trust.key(entry["kid"])
        if cert is None:
            raise UsageError(f"{entry['kid'][:16]} is not a known key")
        if cert.role == "external":
            raise UsageError("an external key cannot be retired (there is no log of what it signed); revoke it")
        if cert.role != entry["role"]:
            raise UsageError(f"{entry['kid'][:16]} is a {cert.role} key, not {entry['role']}")
    fingerprint = request_fingerprint(request)
    print(f"Retirement request for {request['machine']}: {len(request['keys'])} key(s), "
          f"{len(request['sig_ids'])} signature(s) kept valid")
    print(f"Request fingerprint: {grouped(fingerprint)}")
    typed = prompts.ask("Type the first 16 characters of the request fingerprint to confirm: ")
    if not fingerprint_ok(typed, fingerprint):
        raise UsageError("the fingerprint does not match; nothing was signed")
    root = open_root(gate, root_dir)
    ids = []
    for entry in sorted(request["keys"], key=lambda e: e["role"] != "sign"):
        digest = None
        if entry["role"] == "sign":
            digest = write_retire_list(gate.home.feed, entry["kid"], request["sig_ids"])
        seq, prev = next_seq(gate.home, root.public.kid)
        obj = make_advisory(root, seq=seq, prev=prev, action="retire_key",
                            args={"kid": entry["kid"], "through_seq": entry["through_seq"], "list_sha256": digest},
                            issued_at=gate.now, expires_at=None)
        write_object(gate.home.feed, obj)
        ids.append(object_id(obj))
    log_root_signed(gate.home, "retire", ids)
    publish(gate, f"tesseract-gate: the root retires {request['machine']}")
    return ids
