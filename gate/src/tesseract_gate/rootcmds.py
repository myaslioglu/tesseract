"""Statements only the root signs (spec §6.5, §7.1): advisories, renewal, rotation; and re-rooting by hand.

Root commands run where the root device is plugged in, use that machine's feed clone, pull first and push at
the end. Rotation is one command: the old root signs rotate_root, the new root re-issues every certificate the
old root issued (same key, machine, role and dates, whatever the key's standing now) and renews every live one,
and all of it goes out in one push. Afterwards the old root's certificates and later statements no longer count,
so a revoked, retired or lapsed key keeps its history: its chain still verifies, its dated advisories stay inside
a certificate, a retired key's listed signatures still count and a revoked key's still read as revoked.
"""

from __future__ import annotations

import os
import secrets
import shutil
from pathlib import Path

from . import prompts
from .advise import next_seq
from .advisory import Advisory, bounds_problem, make_advisory, rotation_message
from .crypto import PrivateKey, sign_object
from .enroll import ROOT_SUITE, fingerprint_ok, log_root_signed, store_cert
from .errors import UsageError
from .feedfiles import write_object
from .home import Home
from .keys import ROOT_KEY, ROOT_PUB, pin_object, read_pin, read_wrapped, write_new, write_wrapped
from .log import Log
from .schema import canonical, object_id, validate

DAY = 86_400


def current_root(gate):
    return list(gate.state.trust.roots.values())[-1] if gate.state.trust.roots else None


def open_root(gate, root_dir: Path) -> PrivateKey:
    key = read_wrapped(Path(root_dir) / ROOT_KEY, "root", prompts.ask_secret("Root passphrase: "))
    current = current_root(gate)
    if current is None or key.public.kid != current.kid:
        raise UsageError("that device does not hold the current root")
    return key


def publish(gate, message: str) -> None:
    """Commit what was written into the feed and push it, when a feed is configured."""
    if not gate.config.feed_remote:
        return
    from .feed import Feed
    result = Feed(gate.home, gate.config.feed_remote).push(message)
    if not result.ok:
        raise UsageError("the feed refused the push: " + ", ".join(result.problems))


def propose_through_seq(gate, kid: str) -> int:
    chain = gate.extra.get("chains", {}).get(kid)
    return len(chain.advisories) if chain else 0


def root_advise(gate, root_dir: Path, action: str, args: dict, *, expires_days: int | None, key=None) -> str:
    current = current_root(gate)
    expires = None if expires_days is None else gate.now + expires_days * DAY
    draft = Advisory("", current.kid, 1, gate.now, expires, action, args, {})
    problem = bounds_problem(draft, "root", gate.state.trust, gate.now, gate.state.effective.policy)
    if problem:
        raise UsageError(f"the root may not sign this as given ({problem})")
    key = key or open_root(gate, root_dir)
    seq, prev = next_seq(gate.home, key.public.kid)
    obj = make_advisory(key, seq=seq, prev=prev, action=action, args=args, issued_at=gate.now, expires_at=expires)
    write_object(gate.home.feed, obj)
    adv_id = object_id(obj)
    log_root_signed(gate.home, action, [adv_id])
    publish(gate, f"tesseract-gate: the root signs {action}")
    return adv_id


def _renewed(root: PrivateKey, cert, now: int, days: int) -> dict:
    return sign_object(root, {"v": 1, "type": "cert", "serial": secrets.token_hex(16), "kid": cert.kid,
                              "suite": cert.pub.suite, "pub": cert.pub.to_json(), "machine": cert.machine,
                              "role": cert.role, "not_before": now, "not_after": now + days * DAY})


def _reissued(root: PrivateKey, cert) -> dict:
    """The same certificate (key, machine, role and dates) under another root, with a fresh serial."""
    return sign_object(root, {"v": 1, "type": "cert", "serial": secrets.token_hex(16), "kid": cert.kid,
                              "suite": cert.pub.suite, "pub": cert.pub.to_json(), "machine": cert.machine,
                              "role": cert.role, "not_before": cert.not_before, "not_after": cert.not_after})


def _store_renewals(gate, certs: list[dict]) -> None:
    own = {gate.sign_kid, gate.service_kid}
    for c in certs:
        write_object(gate.home.feed, c)
        if c["kid"] in own:
            store_cert(gate.home.certs, c)


def renew_certs(gate, root_dir: Path, kids: list[str] | None, *, key=None) -> list[dict]:
    trust, now = gate.state.trust, gate.now
    if kids:
        for kid in kids:
            standing = trust.standing(kid, now)
            if standing not in ("live", "lapsed"):
                raise UsageError(f"{kid[:16]} is {standing}: it cannot be renewed")
        targets = list(kids)
    else:
        targets = sorted(kid for kid in trust.certs if trust.standing(kid, now) in ("live", "lapsed"))
    key = key or open_root(gate, root_dir)
    days = gate.state.effective.policy.cert_days
    certs = [_renewed(key, trust.key(kid), now, days) for kid in targets]
    _store_renewals(gate, certs)
    log_root_signed(gate.home, "renew", [object_id(c) for c in certs])
    return certs


def rotate(gate, old_dir: Path, new_dir: Path, new_passphrase: str, *, old_key=None) -> str:
    old = old_key or open_root(gate, old_dir)
    new_dir = Path(new_dir)
    if (new_dir / ROOT_KEY).exists():
        raise UsageError(f"{new_dir / ROOT_KEY} already exists")
    new_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    new = PrivateKey.generate(ROOT_SUITE)
    write_wrapped(new_dir / ROOT_KEY, new, "root", new_passphrase)
    write_new(new_dir / ROOT_PUB, canonical(pin_object(new.public)), mode=0o644)
    pub = new.public.to_json()
    args = {"suite": new.suite, "pub": pub, "new_sig": new.sign(rotation_message(old.public.kid, new.suite, pub))}
    seq, prev = next_seq(gate.home, old.public.kid)
    statement = make_advisory(old, seq=seq, prev=prev, action="rotate_root", args=args, issued_at=gate.now,
                              expires_at=None)
    write_object(gate.home.feed, statement)
    trust, now = gate.state.trust, gate.now
    history = [_reissued(new, c) for kid in sorted(trust.certs)
               for c in sorted(trust.certs[kid], key=lambda c: (c.not_before, c.serial))]
    live = sorted(kid for kid in trust.certs if trust.standing(kid, now) == "live")
    certs = history + [_renewed(new, trust.key(kid), now, gate.state.effective.policy.cert_days) for kid in live]
    _store_renewals(gate, certs)
    log_root_signed(gate.home, "rotate", [object_id(statement)] + [object_id(c) for c in certs])
    publish(gate, "tesseract-gate: the root rotates")
    if not gate.config.feed_remote:
        from .gate import apply_pin_update
        old_pin = current_root(gate)
        apply_pin_update(gate.home, [old_pin, new.public], now)
    return new.public.kid


def _own_pubs(home: Home) -> tuple[dict, str | None]:
    """The public keys of this machine's two keys, read from its old certificates, by role."""
    import json
    pubs, machine = {}, None
    for path in sorted(home.certs.rglob("*.json")):
        try:
            cert = json.loads(path.read_bytes())
            pubs[cert["role"]] = {"role": cert["role"], "suite": cert["suite"], "pub": cert["pub"]}
            machine = cert["machine"]
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return pubs, machine


def reroot(home: Home, root_pub_file: Path, typed: str, *, now: int, request_out: Path | None = None) -> str:
    """Re-root this machine by hand (spec §6.5): pin a new root, drop the old root's certificates."""
    pub = read_pin(Path(root_pub_file))[0]
    if not fingerprint_ok(typed, pub.kid):
        raise UsageError("the fingerprint does not match; nothing was changed")
    pubs, machine = _own_pubs(home)
    shutil.rmtree(home.certs, ignore_errors=True)
    home.certs.mkdir(mode=0o700, parents=True, exist_ok=True)
    shutil.rmtree(home.trust / "old_roots", ignore_errors=True)
    for name in ("chains.json", "feed_head", "ignored_seen.json"):
        (home.trust / name).unlink(missing_ok=True)
    tmp = home.pin_file.with_name("root.json.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, canonical(pin_object(pub)))
    finally:
        os.close(fd)
    os.replace(tmp, home.pin_file)
    if request_out is not None and "sign" in pubs and "service" in pubs and machine:
        request = {"v": 1, "type": "cert_request", "machine": machine, "made_at": now,
                   "keys": [pubs["sign"], pubs["service"]]}
        validate(request, "cert_request")
        write_new(Path(request_out), canonical(request), mode=0o644)
    service = home.keys / "service.key"
    if service.exists():
        from .keys import kid_in_file
        Log(home.log_dir, kid_in_file(service)).append(now, "reroot", actor="owner", detail={"root": pub.kid})
    return pub.kid
