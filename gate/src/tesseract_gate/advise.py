"""A machine's countermeasures (spec §7.2): automatic E1 blocks from the service key, and bounded advisories
the owner issues by hand with the sign key's passphrase.

E1 proves that a claim about some bytes is false, not that the bytes are hostile; so an automatic block binds
code only, gives way to any accepted code signature, and lives while its evidence keeps arriving, not the bytes.
"""

from __future__ import annotations

from pathlib import Path

from . import prompts
from .advisory import Advisory, bounds_problem, make_advisory
from .errors import UsageError
from .feedfiles import _parse, real_folders, write_object
from .schema import ParseError, object_id
from .trust import classify

DAY = 86_400
issued_this_run: list[str] = []


def _own_chain(home, kid: str) -> list[dict]:
    """This machine's chain under kid, up to the first file that is unreadable: one that does not parse, is over
    the size limit or is not a regular file (feedfiles._parse reads nothing else). Nothing is read from under a
    folder that is a symbolic link, as read_objects reads nothing there either."""
    folder = home.feed / "advisories" / kid
    out = []
    if real_folders(home.feed, folder):
        for path in sorted(folder.glob("[0-9]" * 8 + ".json")):
            obj = _parse(path)
            if isinstance(obj, ParseError):
                break
            out.append(obj)
    return out


def next_seq(home, kid: str) -> tuple[int, str]:
    chain = _own_chain(home, kid)
    if not chain:
        return 1, kid
    return chain[-1]["seq"] + 1, object_id(chain[-1])


def _cert_obj(gate, kid: str | None) -> dict | None:
    cert = gate.state.trust.key(kid) if kid else None
    return cert.obj if cert else None


def _publish(gate, obj: dict, message: str) -> str:
    write_object(gate.home.feed, obj)
    if (gate.home.feed / ".git").exists():
        from .feed import Feed, FeedError
        try:
            Feed(gate.home, gate.config.feed_remote).commit(message)
        except FeedError:
            pass
    adv_id = object_id(obj)
    issued_this_run.append(adv_id)
    return adv_id


def _block_left(gate, sha: str) -> int | None:
    """The most time left on any active block of these bytes (None: no expiry), or -1 when there is none."""
    best = -1
    blocks = []
    for chain in gate.extra.get("chains", {}).values():
        blocks += [(a.expires_at, a.id) for a in chain.advisories
                   if a.action == "block_hash" and a.args.get("sha256") == sha]
    if gate.service_kid:
        blocks += [(o.get("expires_at"), object_id(o)) for o in _own_chain(gate.home, gate.service_kid)
                   if o.get("action") == "block_hash" and o.get("args", {}).get("sha256") == sha]
    ignored = {adv_id for adv_id, _ in gate.state.effective.ignored}
    for expires_at, adv_id in blocks:
        if adv_id in ignored:
            continue
        if expires_at is None:
            return None
        if expires_at >= gate.now:
            best = max(best, expires_at - gate.now)
    return best


def _automatic_today(gate) -> int:
    day = gate.now // DAY
    return sum(1 for o in _own_chain(gate.home, gate.service_kid)
               if o.get("action") == "block_hash" and o.get("args", {}).get("evidence") == "false_signature"
               and isinstance(o.get("issued_at"), int) and o["issued_at"] // DAY == day)


def _accepted_in_store(gate, sha: str) -> bool:
    from . import sigstore
    for sig in sigstore.stored_for(gate.home, sha):
        try:
            size = sig["subject"]["size"]
        except (KeyError, TypeError):
            continue
        check = classify(sig, sha256=sha, size=size, name="", bundle=None, trust=gate.state.trust,
                         min_suite=gate.state.effective.min_suite, now=gate.now)
        if check.status == "accepted":
            return True
    return False


def _evidence_targets(decision, facts, signature) -> list[tuple[str, str | None]]:
    """(sha256, claimed) pairs to block: the arriving bytes, or each bundle file that does not match."""
    try:
        subject = signature["subject"] if isinstance(signature, dict) else None
    except (KeyError, TypeError):
        subject = None
    if subject and subject.get("kind") == "bundle" and facts is not None and facts.bundle:
        listed = {f["path"]: (f["size"], f["sha256"]) for f in subject["files"]}
        targets = [(facts.bundle[path][1], entry[1]) for path, entry in sorted(listed.items())
                   if path in facts.bundle and facts.bundle[path] != entry]
        if targets:
            return targets
    return [(decision.sha256, decision.claimed)] if decision.sha256 else []


def issue_auto_block(gate, decision, facts=None, signature=None) -> str | None:
    """Sign block_hash for bytes seen under a false code signature, unless one of the spec's exceptions holds."""
    if decision.evidence != "false_signature" or gate.service_kid is None:
        return None
    policy = gate.state.effective.policy
    issued = None
    for sha, claimed in _evidence_targets(decision, facts, signature):
        if _accepted_in_store(gate, sha) or sha in gate.state.local_releases:
            continue
        left = _block_left(gate, sha)
        if left is None or left > policy.advisory_renew_days * DAY:
            continue
        if _automatic_today(gate) >= policy.auto_advisories_per_day:
            gate.alert("cap_reached", f"day{gate.now // DAY}", machine=gate.machine,
                       limit=policy.auto_advisories_per_day)
            return issued
        service = gate.service_key()
        seq, prev = next_seq(gate.home, service.public.kid)
        obj = make_advisory(service, seq=seq, prev=prev, action="block_hash",
                            args={"sha256": sha, "evidence": "false_signature", "claimed": claimed},
                            issued_at=gate.now, expires_at=gate.now + policy.machine_advisory_days * DAY,
                            cert=_cert_obj(gate, gate.service_kid))
        issued = _publish(gate, obj, f"tesseract-gate: {gate.machine} blocks bytes seen under a false signature")
        gate.log_event("advisory_issued", actor="gate", sha256=sha,
                       detail={"id": issued, "action": "block_hash", "evidence": "false_signature", "seq": seq})
        gate.alert("advisory_issued", issued, machine=gate.machine, action="block_hash")
    return issued


def manual_problem(gate, action: str, args: dict) -> str | None:
    """The bounds check for an advisory the owner is about to sign by hand (spec §7.1)."""
    if gate.sign_kid is None:
        return "not_enrolled"
    expires = None if action == "revoke_self" else gate.now + gate.state.effective.policy.machine_advisory_days * DAY
    draft = Advisory("", gate.sign_kid, 1, gate.now, expires, action, args, {})
    try:
        from .schema import validate_args
        validate_args(action, args)
    except ParseError:
        return "bad_arguments"
    return bounds_problem(draft, "sign", gate.state.trust, gate.now, gate.state.effective.policy)


def issue_manual(gate, action: str, args: dict, reason: str) -> str:
    problem = manual_problem(gate, action, args)
    if problem:
        raise ValueError(problem)
    key = gate.sign_key()
    seq, prev = next_seq(gate.home, gate.sign_kid)
    expires = None if action == "revoke_self" else gate.now + gate.state.effective.policy.machine_advisory_days * DAY
    obj = make_advisory(key, seq=seq, prev=prev, action=action, args=args, issued_at=gate.now, expires_at=expires,
                        cert=_cert_obj(gate, gate.sign_kid))
    adv_id = _publish(gate, obj, f"tesseract-gate: {gate.machine} issues {action} by hand")
    gate.log_event("advisory_issued", actor="owner", detail={"id": adv_id, "action": action, "seq": seq,
                                                           "reason": reason})
    gate.alert("advisory_issued", adv_id, machine=gate.machine, action=action)
    return adv_id


RENEW_PREFIX_MIN = 12


def renew(gate, advisory_id: str) -> str:
    """Issue one of this machine's advisories again, by hand; the id may be the 16 characters gate advise prints."""
    wanted = advisory_id.strip().lower()
    if len(wanted) < RENEW_PREFIX_MIN:
        raise UsageError(f"give at least {RENEW_PREFIX_MIN} characters of the advisory id")
    found = [obj for kid in filter(None, (gate.sign_kid, gate.service_kid))
             for obj in _own_chain(gate.home, kid) if object_id(obj).startswith(wanted)]
    if not found:
        raise UsageError(f"no advisory of this machine has the id {advisory_id}")
    if len({object_id(obj) for obj in found}) > 1:
        raise UsageError(f"{advisory_id} names more than one advisory: give more of its id")
    obj = found[0]
    args = dict(obj["args"])
    if obj["action"] == "block_hash":
        args = {"sha256": args["sha256"], "evidence": "manual", "claimed": None}
    return issue_manual(gate, obj["action"], args, f"renewal of {object_id(obj)}")


def revoke_self(gate) -> list[str]:
    typed = prompts.ask(f"Type 'revoke {gate.machine}' to revoke both of this machine's keys: ")
    if typed.strip() != f"revoke {gate.machine}":
        raise UsageError("not confirmed; nothing was revoked")
    ids = []
    service = gate.service_key()
    seq, prev = next_seq(gate.home, service.public.kid)
    ids.append(_publish(gate, make_advisory(service, seq=seq, prev=prev, action="revoke_self", args={},
                                            issued_at=gate.now, expires_at=None,
                                            cert=_cert_obj(gate, gate.service_kid)),
                        f"tesseract-gate: {gate.machine} revokes its service key"))
    ids.append(issue_manual(gate, "revoke_self", {}, "revoke-self"))
    gate.log_event("advisory_issued", actor="owner", detail={"id": ids[0], "action": "revoke_self"})
    return ids
