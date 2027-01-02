"""Gate: loads state from signed objects, measures what it is shown, decides, and logs before anyone acts.

Gate.open and Gate.check never raise. An allow that cannot be logged becomes a deny (spec §6.3).
"""

from __future__ import annotations

import os
import tempfile
import time
from dataclasses import replace
from pathlib import Path
from typing import Callable

from . import alerts, prompts, selfcheck
from .advisory import Chain, Effective, fold, follow_rotations, trust_statements, verify_chains
from .checks import Finding
from .checks.documents import builtin_findings, is_known_document, threat_findings
from .checks.secrets import scan_path
from .crypto import PrivateKey, verify_object
from .decide import Decision, Facts, Request, State, decide
from .feedfiles import FeedObjects, read_objects
from .home import Config, ConfigError, Home
from .keys import (OVERRIDE_FILE, SERVICE_FILE, SIGN_FILE, kid_in_file, read_override_key, read_pin, read_service,
                   read_wrapped)
from .log import Log
from .policy import apply_local
from .schema import SUITES, ParseError, parse_strict, sha256_hex, validate
from .trust import Retirement, TrustState, build_trust, cert_from_object, retire_list_from_bytes

CHUNK = 1 << 20
DAY = 86_400
CLOCK_SKEW = 300
_ALERT_REASONS = ("false_signature", "revoked_signature", "retired_unlisted")
WIDE_MATCH = 10              # a machine advisory quarantining more different files than this in a day alerts


def _json_files(directory: Path) -> list[object]:
    out = []
    if directory.is_dir():
        for path in sorted(directory.rglob("*.json")):
            if path.is_file() and not path.is_symlink():
                try:
                    out.append(parse_strict(path.read_bytes()))
                except (OSError, ParseError):
                    continue
    return out


def _local_objects(home: Home, type_name: str, sub: str, field: str, sign_pub) -> frozenset[str]:
    if sign_pub is None:
        return frozenset()
    keep = set()
    for obj in _json_files(home.local / sub):
        try:
            validate(obj, type_name)
        except ParseError:
            continue
        if verify_object(sign_pub, obj):
            keep.add(obj[field])
    return frozenset(keep)


def load_state(home: Home, config: Config, now: int) -> tuple[State, dict]:
    """Recompute the whole trust state from signed objects (spec §11: editing a cache changes nothing)."""
    pin, pin_obj = read_pin(home.pin_file)
    anchors = []
    for old_kid in pin_obj["previous"]:
        old_pin = home.trust / "old_roots" / f"{old_kid}.json"
        if old_pin.exists():
            anchors.append(read_pin(old_pin)[0])
    anchors.append(pin)
    objects = read_objects(home.feed) if home.feed.is_dir() else FeedObjects()
    order, root_chains, rotated = follow_rotations(anchors, objects.advisories)
    current_root = order[-1]
    roots = {r.kid: r for r in order}                  # every root, oldest first
    cert_roots = {current_root.kid: current_root}      # only the newest root's certificates count
    cert_objects = _json_files(home.certs) + list(objects.certs)
    prelim = build_trust(cert_roots, cert_objects, {}, {})

    def keys(kid: str):
        if kid in roots:
            return roots[kid]
        cert = prelim.key(kid)
        return cert.pub if cert else None

    chains = verify_chains({k: v for k, v in objects.advisories.items() if k not in roots}, keys)
    chains.update(root_chains)
    cut = {kid: (Chain(kid, tuple(a for a in c.advisories if a.seq <= rotated[kid]), c.stopped)
                 if kid in rotated else c) for kid, c in chains.items()}
    revoked, retirements = trust_statements(cut, roots)
    retired = {kid: Retirement(through, retire_list_from_bytes(objects.retire_lists.get(kid, b""), digest)
                               if digest else None)
               for kid, (through, digest) in retirements.items()}
    trust = build_trust(cert_roots, cert_objects, revoked, retired)
    trust.roots = roots
    trust.rotated = rotated
    effective = fold(chains, trust, now)
    policy, warnings = apply_local(effective.policy, config.local_policy)
    min_suite = SUITES[max(SUITES.index(effective.min_suite), SUITES.index(policy.min_suite))]
    effective = replace(effective, policy=policy, min_suite=min_suite)

    feed_present = (home.feed / ".git").exists()
    newest = _newest_signed(objects, trust, effective, now)
    age = (now - newest) if newest is not None else None
    feed_stale = feed_present and (age is None or age > policy.max_feed_age_days * DAY)

    sign_pub = None
    if (home.keys / SIGN_FILE).exists():
        sign_kid = kid_in_file(home.keys / SIGN_FILE)
        if trust.standing(sign_kid, now) == "live":
            sign_pub = trust.key(sign_kid).pub
    state = State(True, trust, effective,
                  local_releases=_local_objects(home, "local_release", "releases", "sha256", sign_pub),
                  overrides=_local_objects(home, "override", "overrides", "keyed_hash", sign_pub),
                  feed_stale=feed_stale)
    return state, {"chains": chains, "objects": objects, "warnings": warnings, "feed_present": feed_present,
                   "feed_age_days": (age // DAY) if age is not None else None,
                   "pin_update": order if current_root.kid != pin.kid else None}


def apply_pin_update(home: Home, order: list, now: int) -> str:
    """After a pull showed a valid root rotation: keep the old pins, pin the newest root, log root_rotated."""
    from .keys import pin_object
    from .schema import canonical
    old_dir = home.trust / "old_roots"
    old_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    for pub in order[:-1]:
        path = old_dir / f"{pub.kid}.json"
        if not path.exists():
            path.write_bytes(canonical(pin_object(pub)))
            os.chmod(path, 0o600)
    newest = order[-1]
    tmp = home.pin_file.with_name("root.json.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, canonical(pin_object(newest, [p.kid for p in order[:-1]])))
    finally:
        os.close(fd)
    os.replace(tmp, home.pin_file)
    service = home.keys / SERVICE_FILE
    if service.exists():
        Log(home.log_dir, kid_in_file(service)).append(now, "root_rotated", actor="gate",
                                                      detail={"root": newest.kid, "previous": order[-2].kid})
    return newest.kid


def _newest_signed(objects: FeedObjects, trust: TrustState, effective: Effective, now: int) -> int | None:
    """The newest validly signed time in the feed: advisories, manifests and certificates (spec §7.6)."""
    times = [effective.newest_signed_at] if effective.newest_signed_at is not None else []
    for issuer, manifests in objects.manifests.items():
        cert = trust.key(issuer)
        for m in manifests:
            if cert is not None and isinstance(m, dict) and verify_object(cert.pub, m) \
                    and isinstance(m.get("issued_at"), int):
                times.append(m["issued_at"])
    newest_root = list(trust.roots.items())[-1:] if trust.roots else []
    for c in objects.certs:
        parsed = cert_from_object(c, dict(newest_root))
        if parsed is not None:
            times.append(parsed.not_before)
    times = [t for t in times if t <= now + CLOCK_SKEW]
    return max(times) if times else None


def _hash_file(path: Path) -> tuple[str, int]:
    import hashlib
    digest, size = hashlib.sha256(), 0
    with open(path, "rb") as fh:
        while block := fh.read(CHUNK):
            digest.update(block)
            size += len(block)
    return digest.hexdigest(), size


def _as_path(gate: "Gate", content: Path | bytes, name: str):
    """Document checkers stream files; bytes go through a private temporary file in run/."""
    if not isinstance(content, (bytes, bytearray)):
        return Path(content), None
    gate.home.run.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=gate.home.run)
    with os.fdopen(fd, "wb") as fh:
        fh.write(content)
    return Path(tmp), Path(tmp)


def _check_in_document(gate: "Gate", request: Request, content) -> tuple[tuple[Finding, ...], bool]:
    path, tmp = _as_path(gate, content, request.subject)
    try:
        with open(path, "rb") as fh:
            head = fh.read(512)
        found = builtin_findings(request.subject, head, path) + threat_findings(request.subject, path,
                                                                               gate.state.effective)
        return found, is_known_document(request.subject, head)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def _check_out_document(gate: "Gate", request: Request, content) -> tuple[tuple[Finding, ...], bool]:
    path, tmp = _as_path(gate, content, request.subject)
    try:
        return scan_path(path, name=request.subject, key=gate.override_key(), limits=gate.config.scan), True
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def _no_findings(gate: "Gate", request: Request, content) -> tuple[tuple[Finding, ...], bool]:
    return (), True


CHECKERS: dict[tuple[str, str], Callable] = {
    ("in", "document"): _check_in_document,
    ("out", "document"): _check_out_document,
    ("in", "code"): _no_findings,
}


def _default_config(home: Home) -> Config:
    from .checks.secrets import ScanLimits
    from .home import DEFAULT_INTERPRETERS
    return Config(None, None, home.inbox, dict(DEFAULT_INTERPRETERS), ScanLimits(), True, False, None, "uv", {})


def _finding_dict(f: Finding) -> dict:
    out = {"rule": f.rule, "severity": f.severity, "location": f.location, "source": f.source, "keyed": f.keyed,
           "overridable": f.overridable}
    if f.advisories:
        out["advisories"] = list(f.advisories)
    return out


class Gate:
    def __init__(self, home: Home, config: Config, now: int, state: State, log: Log | None, machine: str | None,
                 sign_kid: str | None, service_kid: str | None, mode: str, extra: dict) -> None:
        self.home, self.config, self.now, self.state, self.log = home, config, now, state, log
        self.machine, self.sign_kid, self.service_kid, self.mode, self.extra = (machine, sign_kid, service_kid,
                                                                                mode, extra)

    @classmethod
    def open(cls, home: Home, now: int) -> Gate:
        problems: list[str] = []
        try:
            config, warnings = home.load_config()
        except ConfigError:
            config, warnings = _default_config(home), []
            problems.append("config_error")
        extra: dict = {"warnings": warnings}
        service_kid = sign_kid = None
        log = None
        try:
            if (home.keys / SERVICE_FILE).exists():
                service_kid = kid_in_file(home.keys / SERVICE_FILE)
                log = Log(home.log_dir, genesis=service_kid)
            if (home.keys / SIGN_FILE).exists():
                sign_kid = kid_in_file(home.keys / SIGN_FILE)
        except Exception:
            problems.append("keys_unreadable")
        try:
            state, loaded = load_state(home, config, now)
            extra.update(loaded)
            extra["warnings"] = warnings + loaded.get("warnings", [])
        except Exception:
            state = State(False, TrustState({}, {}, {}, {}), Effective())
            problems.append("internal_error" if home.pin_file.exists() else "pin_missing")
        pin_kid = None
        try:
            pin_kid = read_pin(home.pin_file)[0].kid if home.pin_file.exists() else None
        except Exception:
            problems.append("pin_unreadable")
        try:
            more, mode = selfcheck.health(home, config, now, log, pin_kid, state.effective)
        except Exception:
            more, mode = ["internal_error"], "dev"
        problems.extend(p for p in more if p not in problems)
        machine = config.machine
        if sign_kid and state.trust.key(sign_kid):
            machine = state.trust.key(sign_kid).machine
        state = replace(state, healthy=not problems, health=tuple(problems))
        gate = cls(home, config, now, state, log, machine, sign_kid, service_kid, mode, extra)
        if state.feed_stale:
            gate.alert("stale_feed", machine or "unknown", machine=machine, age_days=extra.get("feed_age_days"))
        gate._key_alerts()
        gate._release_alert()
        return gate

    def _release_alert(self) -> None:
        """A release the root has revoked: said in status and alerted once a day; the gate keeps working."""
        try:
            from . import __version__, release
            if self.mode == "release" and release.is_revoked(self.state.effective, __version__):
                self.extra["release_revoked"] = True
                alerts.queue_daily(self.home, "release_revoked", __version__,
                                   {"machine": self.machine, "version": __version__}, self.now)
        except Exception:
            pass

    def _key_alerts(self) -> None:
        """An own certificate within cert_warn_days of expiry, or an own key lapsed: each at most once a day."""
        try:
            warn = self.state.effective.policy.cert_warn_days * DAY
            for role, kid in (("sign", self.sign_kid), ("service", self.service_kid)):
                cert = self.state.trust.key(kid) if kid else None
                if cert is None:
                    continue
                standing = self.state.trust.standing(kid, self.now)
                summary = {"machine": self.machine, "role": role,
                           "until": time.strftime("%Y-%m-%d", time.gmtime(cert.not_after))}
                if standing == "live" and cert.not_after - self.now <= warn:
                    alerts.queue_daily(self.home, "cert_expiring", kid, summary, self.now)
                elif standing == "lapsed":
                    alerts.queue_daily(self.home, "key_lapsed", kid, summary, self.now)
        except Exception:
            pass

    # --- keys ---------------------------------------------------------------------------------------------------

    def sign_key(self, prompt: str = "Sign key passphrase: ") -> PrivateKey:
        return read_wrapped(self.home.keys / SIGN_FILE, "sign", prompts.ask_secret(prompt))

    def service_key(self) -> PrivateKey:
        return read_service(self.home.keys / SERVICE_FILE)

    def override_key(self) -> bytes:
        return read_override_key(self.home.keys / OVERRIDE_FILE)

    # --- measuring, deciding, logging ---------------------------------------------------------------------------

    def measure(self, request: Request) -> Facts:
        try:
            content = request.content
            if isinstance(content, (bytes, bytearray)):
                sha, size = sha256_hex(bytes(content)), len(content)
            else:
                sha, size = _hash_file(Path(content))
            bundle = None
            files = request.context.get("bundle_files") if request.context else None
            if files:
                bundle = {p: (len(b), sha256_hex(b)) for p, b in files.items()}
            checker = CHECKERS.get((request.direction, request.kind))
            findings, known = checker(self, request, content) if checker else ((), True)
            return Facts(sha, size, tuple(findings), bundle, None, known)
        except Exception as exc:
            return Facts(None, None, unreadable=type(exc).__name__)

    def check(self, request: Request, *, facts: Facts | None = None, actor: str = "owner") -> Decision:
        try:
            measured = facts if facts is not None else self.measure(request)
            decision = decide(request, measured, self.state, self.now)
            try:
                seq = self._log_decision(request, measured, decision, actor)
            except Exception:
                seq = None
                if decision.verdict == "allow":
                    decision = replace(decision, verdict="deny", reasons=("log_failed",))
            decision = replace(decision, log_seq=seq)
            self._queue_alerts(request, decision)
            if decision.evidence:
                try:
                    from . import advise
                    advise.issue_auto_block(self, decision, measured, request.signature)
                except Exception as exc:
                    self.log_event("advisory_failed", actor="gate", sha256=decision.sha256,
                                   detail={"error": type(exc).__name__})
            return decision
        except Exception:
            return Decision("deny", ("internal_error",))

    def _log_decision(self, request: Request, facts: Facts, d: Decision, actor: str) -> int:
        if self.log is None:
            raise OSError("this machine has no log: it is not enrolled")
        subject = request.subject if isinstance(request.subject, str) else repr(request.subject)
        return self.log.append(
            self.now, "decision", boundary=str(request.boundary), direction=str(request.direction),
            kind=str(request.kind), subject=subject, sha256=d.sha256, size=facts.size, verdict=d.verdict,
            reasons=list(d.reasons), actor=actor, sig_id=d.sig_id,
            detail={"findings": [_finding_dict(f) for f in d.findings], "evidence": d.evidence,
                    "claimed": d.claimed, "signer": d.signer, "sig_status": d.sig_status})

    def _queue_alerts(self, request: Request, d: Decision) -> None:
        name = request.subject if isinstance(request.subject, str) else None
        for reason in d.reasons:
            if reason in _ALERT_REASONS:
                self.alert(reason, d.sha256 or "none", machine=self.machine, name=name, signer=d.signer)
        if d.verdict == "quarantine":
            self.alert("quarantine", d.sha256 or "none", machine=self.machine, name=name,
                       reasons=",".join(d.reasons))
            matched = sorted({a for f in d.findings for a in f.advisories})
            if matched:
                self._wide_match(matched)
        if "unhealthy" in d.reasons:
            self.alert("unhealthy", self.machine or "unknown", machine=self.machine,
                       problems=",".join(self.state.health))

    def _wide_match(self, advisory_ids: list[str]) -> None:
        """A machine's advisory that quarantined more than WIDE_MATCH different files today, counted from the log."""
        if self.log is None:
            return
        start = self.now - self.now % DAY
        digests: dict[str, set[str]] = {a: set() for a in advisory_ids}
        for e in self.log.entries():
            if e["ts"] < start or e["event"] != "decision" or e["verdict"] != "quarantine" or not e["sha256"]:
                continue
            for f in (e["detail"] or {}).get("findings", ()):
                for a in f.get("advisories", ()):
                    if a in digests:
                        digests[a].add(e["sha256"])
        for adv_id, seen in digests.items():
            if len(seen) > WIDE_MATCH:
                self.alert("wide_match", adv_id, machine=self.machine, files=len(seen),
                           day=time.strftime("%Y-%m-%d", time.gmtime(self.now)))

    def log_event(self, event: str, **fields) -> int | None:
        if self.log is None:
            return None
        try:
            return self.log.append(self.now, event, **fields)
        except Exception:
            return None

    def alert(self, kind: str, key: str, **summary) -> None:
        try:
            alerts.queue_alert(self.home, kind, key, summary)
        except Exception:
            pass
