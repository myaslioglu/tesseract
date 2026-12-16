"""Overrides of secret-scan findings (spec §9): by the owner, at a terminal, with a typed reason and the sign key.

An override is stored as an object signed by the sign key, keyed by an HMAC of the rule and the match, valid on
this machine only. A finding of the root key can never be overridden.
"""

from __future__ import annotations

import os

from . import prompts
from .crypto import sign_object
from .errors import OwnerNeeded, UsageError
from .log import Log, LogError
from .schema import canonical

EXIT_OK, EXIT_DENIED = 0, 20


def _latest_finding(gate, display_id: str) -> dict | None:
    if gate.log is None:
        return None
    found = None
    try:
        for entry in gate.log.entries():
            detail = entry.get("detail") or {}
            for f in detail.get("findings", []) if isinstance(detail, dict) else []:
                keyed = f.get("keyed") if isinstance(f, dict) else None
                if isinstance(keyed, str) and keyed[:16] == display_id:
                    found = f
    except LogError:
        return found
    return found


def add_override(gate, display_id: str) -> int:
    display_id = (display_id or "").strip().lower()
    finding = _latest_finding(gate, display_id)
    if finding is None:
        raise UsageError(f"no logged finding has the id {display_id!r}")
    if finding.get("rule") == "gate-root-key" or not finding.get("overridable", True):
        prompts.say("this finding cannot be overridden: it is the root key")
        return EXIT_DENIED
    if not prompts.interactive():
        raise OwnerNeeded("an override needs the owner at a terminal")
    reason = prompts.ask(f"Why is this {finding['rule']} finding not a secret? ").strip()
    if not reason:
        raise UsageError("an override needs a reason")
    key = gate.sign_key()
    obj = sign_object(key, {"v": 1, "type": "override", "rule": finding["rule"], "keyed_hash": finding["keyed"],
                            "created_at": gate.now})
    folder = gate.home.local / "overrides"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = folder / f"{finding['keyed']}.json"
    tmp = path.with_name(path.name + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, canonical(obj))
    finally:
        os.close(fd)
    os.replace(tmp, path)
    gate.log_event("override", actor="owner", detail={"rule": finding["rule"], "id": display_id, "reason": reason})
    gate.alert("override", finding["keyed"], machine=gate.machine, rule=finding["rule"])
    print(f"override stored for {finding['rule']} [id {display_id}] on this machine")
    return EXIT_OK
