"""Advisory chains, the bounds on machine keys, and the fold into one effective policy (spec §7).

Each issuer's advisories form a chain: seq rises by one and prev is the id of the one before (the issuer's
kid for seq 1). A chain stops at its first gap or bad link. The fold is a pure function of the chains, the
trust state and now; it does not depend on the order of its input.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass, field
from typing import Callable, Mapping

from .crypto import PrivateKey, PublicKey, sign_object, suite_rank, verify, verify_object
from .policy import CLOCK_SKEW, DEFAULT_POLICY, Policy, policy_from_dict
from .schema import PREFIX, SUITES, ParseError, canonical, object_id, validate, validate_args
from .trust import TrustState

DAY = 86_400
PERMANENT_ROOT_ACTIONS = frozenset({"revoke_key", "retire_key", "cancel", "set_policy", "release", "revoke_release",
                                    "rotate_root"})
SIGN_ACTIONS = frozenset({"block_hash", "quarantine_name", "quarantine_literal", "raise_min_suite", "revoke_self"})
SERVICE_ACTIONS = frozenset({"block_hash", "revoke_self"})


@dataclass(frozen=True)
class Advisory:
    id: str
    issuer: str
    seq: int
    issued_at: int
    expires_at: int | None
    action: str
    args: dict
    obj: dict = field(compare=False, repr=False)


@dataclass(frozen=True)
class Chain:
    issuer: str
    advisories: tuple[Advisory, ...]
    stopped: str | None


@dataclass(frozen=True)
class BlockSource:
    cls: str            # "root", "manual" (a sign key) or "auto" (a service key)
    issuer: str
    machine: str | None


@dataclass(frozen=True)
class Effective:
    policy: Policy = DEFAULT_POLICY
    blocks: Mapping[str, frozenset[BlockSource]] = field(default_factory=dict)
    names: Mapping[str, str] = field(default_factory=dict)
    globs: tuple[str, ...] = ()
    literals: tuple[tuple[bytes, str], ...] = ()
    machine_names: Mapping[str, tuple[str, ...]] = field(default_factory=dict)      # name -> machine advisory ids
    machine_literals: Mapping[bytes, tuple[str, ...]] = field(default_factory=dict)  # literal -> machine advisory ids
    min_suite: str = SUITES[0]
    releases: Mapping[str, dict] = field(default_factory=dict)
    revoked_releases: Mapping[str, dict] = field(default_factory=dict)   # statements the root has revoked
    ignored: tuple[tuple[str, str], ...] = ()
    newest_signed_at: int | None = None


def normalize_name(name: str) -> str:
    return unicodedata.normalize("NFC", name).casefold()


def make_advisory(key: PrivateKey, *, seq: int, prev: str, action: str, args: dict, issued_at: int,
                  expires_at: int | None, cert: dict | None = None) -> dict:
    validate_args(action, args)
    body = {"v": 1, "type": "advisory", "seq": seq, "prev": prev, "issued_at": issued_at, "expires_at": expires_at,
            "action": action, "args": args}
    if cert is not None:
        body["cert"] = cert
    return sign_object(key, body)


def verify_chains(objects: Mapping[str, Mapping[int, object]],
                  keys: Callable[[str], PublicKey | None]) -> dict[str, Chain]:
    """Each issuer's valid prefix: seq 1, 2, ... linked by prev, every one signed by the issuer."""
    chains: dict[str, Chain] = {}
    for issuer, slots in objects.items():
        pub = keys(issuer)
        valid: list[Advisory] = []
        stopped = None
        prev = issuer
        highest = max((s for s in slots if isinstance(s, int)), default=0)
        for seq in range(1, highest + 1):
            obj = slots.get(seq)
            if obj is None:
                stopped = f"gap@{seq}"
                break
            if isinstance(obj, ParseError):
                stopped = f"parse@{seq}"
                break
            try:
                validate(obj, "advisory")
            except ParseError:
                stopped = f"parse@{seq}"
                break
            if obj["seq"] != seq:
                stopped = f"bad_seq@{seq}"
                break
            if obj["prev"] != prev:
                stopped = f"bad_prev@{seq}"
                break
            if pub is None or not verify_object(pub, obj):
                stopped = f"bad_signature@{seq}"
                break
            adv_id = object_id(obj)
            valid.append(Advisory(adv_id, issuer, seq, obj["issued_at"], obj["expires_at"], obj["action"],
                                  obj["args"], obj))
            prev = adv_id
        chains[issuer] = Chain(issuer, tuple(valid), stopped)
    return chains


def rotation_message(old_kid: str, suite: str, pub: dict) -> bytes:
    """What the new root signs inside rotate_root (spec §6.5)."""
    return PREFIX + b"rotate_root\n" + canonical({"old": old_kid, "suite": suite, "pub": pub})


def follow_rotations(anchors: list[PublicKey], objects: Mapping[str, Mapping[int, object]]
                     ) -> tuple[list[PublicKey], dict[str, Chain], dict[str, int]]:
    """Follow valid rotate_root statements from the oldest anchor: (roots oldest first, their chains, rotated).

    Each root's chain is verified with that root's own key. If the pinned root (the last anchor) is not on the
    path, only the pin is trusted (a person re-rooted by hand).
    """
    order = [anchors[0]]
    chains: dict[str, Chain] = {}
    rotated: dict[str, int] = {}
    current = anchors[0]
    while True:
        kid = current.kid
        chain = verify_chains({kid: objects.get(kid, {})}, lambda k, pub=current: pub if k == pub.kid else None)[kid]
        chains[kid] = chain
        successor = None
        for a in chain.advisories:
            if a.action != "rotate_root" or a.expires_at is not None:
                continue
            try:
                new_pub = PublicKey.from_json(a.args["suite"], a.args["pub"])
            except ParseError:
                continue
            if new_pub.suite != SUITES[-1] or any(r.kid == new_pub.kid for r in order):
                continue
            if verify(new_pub, rotation_message(kid, a.args["suite"], a.args["pub"]), a.args["new_sig"]):
                successor, rotated[kid] = new_pub, a.seq
                break
        if successor is None:
            break
        order.append(successor)
        current = successor
    if len(anchors) > 1 and anchors[-1].kid not in {r.kid for r in order}:
        return follow_rotations([anchors[-1]], objects)
    return order, chains, rotated


def trust_statements(chains: Mapping[str, Chain],
                     roots: Mapping[str, PublicKey]) -> tuple[dict[str, int], dict[str, tuple[int, str | None]]]:
    """Revocations {kid: through_seq} and retirements {kid: (through_seq, list_sha256)}; lowest through_seq wins."""
    revoked: dict[str, int] = {}
    retired: dict[str, tuple[int, str | None]] = {}
    for issuer in sorted(chains):
        for a in chains[issuer].advisories:
            if a.expires_at is not None:
                continue                       # these statements are permanent; one with an expiry is out of bounds
            if issuer in roots and a.action == "revoke_key":
                kid, through = a.args["kid"], a.args["through_seq"]
                revoked[kid] = min(revoked.get(kid, through), through)
            elif issuer in roots and a.action == "retire_key":
                kid, through = a.args["kid"], a.args["through_seq"]
                if kid not in retired or through < retired[kid][0]:
                    retired[kid] = (through, a.args["list_sha256"])
            elif issuer not in roots and a.action == "revoke_self":
                revoked[issuer] = min(revoked.get(issuer, a.seq), a.seq)
    return revoked, retired


def bounds_problem(adv: Advisory, role: str, trust: TrustState, now: int, policy: Policy) -> str | None:
    """None if this issuer role may sign this advisory as it is; else the reason code (spec §7.1)."""
    if adv.issued_at > now + CLOCK_SKEW:
        return "issued_in_future"
    action, args = adv.action, adv.args
    if role == "root":
        if action == "revoke_self":
            return "action_not_allowed"
        if action in PERMANENT_ROOT_ACTIONS and adv.expires_at is not None:
            return "expiry"
        return None
    allowed = {"sign": SIGN_ACTIONS, "service": SERVICE_ACTIONS}.get(role)
    if allowed is None:
        return "issuer_role"
    if action not in allowed:
        return "action_not_allowed"
    if action == "block_hash":
        if role == "sign" and (args["evidence"] != "manual" or args["claimed"] is not None):
            return "evidence"
        if role == "service" and args["evidence"] != "false_signature":
            return "evidence"
    elif action == "quarantine_name":
        if "glob" in args:
            return "glob_from_machine"
        if any(c in args["name"] for c in "*?["):
            return "wildcard_in_name"
    elif action == "quarantine_literal":
        if not 16 <= len(args["hex"]) // 2 <= 4096:
            return "literal_size"
    if action == "revoke_self":
        if adv.expires_at is not None:
            return "expiry"
    else:
        life = None if adv.expires_at is None else adv.expires_at - adv.issued_at
        if life is None or not 0 < life <= policy.machine_advisory_days * DAY:
            return "expiry"
    if not trust.has_cert_at(adv.issuer, adv.issued_at):
        return "issued_outside_cert"
    return None


def _role(issuer: str, trust: TrustState) -> tuple[str | None, str | None]:
    if issuer in trust.roots:
        return "root", None
    cert = trust.key(issuer)
    if cert is None or cert.role not in ("sign", "service"):
        return None, None
    return cert.role, cert.machine


def _root_order(trust: TrustState) -> dict[str, int]:
    return {kid: i for i, kid in enumerate(trust.roots)}


def fold(chains: Mapping[str, Chain], trust: TrustState, now: int) -> Effective:
    """The effective policy from the active advisories (spec §7.3). Never depends on input order."""
    issuers = sorted(chains)
    root_rank = _root_order(trust)
    root_issuers = sorted((i for i in issuers if i in trust.roots), key=lambda i: root_rank[i])

    def expired(a: Advisory) -> bool:
        return a.expires_at is not None and a.expires_at < now

    # Pass 1a: the root's cancellations. A cancel is permanent and cannot itself be cancelled.
    cancel_ids: set[str] = set()
    cancel_through: dict[str, int] = {}
    def after_rotation(a: Advisory) -> bool:
        return a.issuer in trust.rotated and a.seq > trust.rotated[a.issuer]

    for issuer in root_issuers:
        for a in chains[issuer].advisories:
            if a.action != "cancel" or after_rotation(a) or bounds_problem(a, "root", trust, now, DEFAULT_POLICY) \
                    or expired(a):
                continue
            if "ids" in a.args:
                cancel_ids.update(a.args["ids"])
            else:
                target, through = a.args["issuer"], a.args["through_seq"]
                cancel_through[target] = max(cancel_through.get(target, -1), through)

    def cancelled(a: Advisory) -> bool:
        return a.id in cancel_ids or cancel_through.get(a.issuer, -1) >= a.seq

    # Pass 1b: the policy (the last active set_policy, in root order then seq) and the releases.
    policy = DEFAULT_POLICY
    releases: dict[str, dict] = {}
    revoked_versions: set[str] = set()
    for issuer in root_issuers:
        for a in chains[issuer].advisories:
            if after_rotation(a) or bounds_problem(a, "root", trust, now, DEFAULT_POLICY) or expired(a) \
                    or cancelled(a):
                continue
            if a.action == "set_policy":
                try:
                    policy = policy_from_dict(a.args["policy"])
                except ParseError:
                    continue
            elif a.action == "release":
                releases[a.args["version"]] = a.args
            elif a.action == "revoke_release":
                revoked_versions.add(a.args["version"])

    # Pass 2: every chain, its bounds, and the effects of the active advisories.
    blocks: dict[str, set[BlockSource]] = {}
    names: dict[str, str] = {}
    globs: set[str] = set()
    literals: set[tuple[bytes, str]] = set()
    machine_names: dict[str, list[str]] = {}
    machine_literals: dict[bytes, list[str]] = {}
    ignored: list[tuple[str, str]] = []
    root_min: int | None = None
    machine_max: int | None = None
    newest: int | None = None
    for issuer in issuers:
        role, machine = _role(issuer, trust)
        stop = None
        if issuer in trust.revoked:
            stop = trust.revoked[issuer]
        if issuer in trust.retired:
            through = trust.retired[issuer].through_seq
            stop = through if stop is None else min(stop, through)
        per_day: dict[int, int] = {}
        for a in chains[issuer].advisories:
            if a.issued_at <= now + CLOCK_SKEW:
                newest = a.issued_at if newest is None else max(newest, a.issued_at)
            if role is None:
                ignored.append((a.id, "issuer_role"))
                continue
            if stop is not None and a.seq > stop:
                ignored.append((a.id, "past_through_seq"))
                continue
            if role == "root" and after_rotation(a):
                ignored.append((a.id, "after_rotation"))
                continue
            problem = bounds_problem(a, role, trust, now, policy)
            if problem:
                ignored.append((a.id, problem))
                continue
            if expired(a) or cancelled(a):
                continue
            if role == "service" and a.action == "block_hash":
                day = a.issued_at // DAY
                per_day[day] = per_day.get(day, 0) + 1
                if per_day[day] > policy.auto_advisories_per_day:
                    ignored.append((a.id, "over_cap"))
                    continue
            source = "root" if role == "root" else "machine"
            if a.action == "block_hash":
                cls = {"root": "root", "sign": "manual", "service": "auto"}[role]
                blocks.setdefault(a.args["sha256"], set()).add(BlockSource(cls, issuer, machine))
            elif a.action == "quarantine_name":
                if "glob" in a.args:
                    globs.add(a.args["glob"])
                else:
                    name = normalize_name(a.args["name"])
                    if names.get(name) != "root":
                        names[name] = source
                    if role != "root":
                        machine_names.setdefault(name, []).append(a.id)
            elif a.action == "quarantine_literal":
                literal = bytes.fromhex(a.args["hex"])
                literals.add((literal, source))
                if role != "root":
                    machine_literals.setdefault(literal, []).append(a.id)
            elif a.action == "raise_min_suite":
                rank = suite_rank(a.args["suite"])
                if role == "root":
                    root_min = rank if root_min is None else max(root_min, rank)
                else:
                    machine_max = rank if machine_max is None else max(machine_max, rank)

    ranks = [suite_rank(policy.min_suite)]
    if root_min is not None:
        ranks.append(root_min)
    live = trust.live_suites(now)
    if machine_max is not None and live:
        ranks.append(min(machine_max, min(suite_rank(s) for s in live)))

    return Effective(
        policy=policy,
        blocks={sha: frozenset(sources) for sha, sources in blocks.items()},
        names=names,
        globs=tuple(sorted(globs)),
        literals=tuple(sorted(literals)),
        machine_names={n: tuple(sorted(ids)) for n, ids in machine_names.items()},
        machine_literals={lit: tuple(sorted(ids)) for lit, ids in machine_literals.items()},
        min_suite=SUITES[max(ranks)],
        releases={v: args for v, args in releases.items() if v not in revoked_versions},
        revoked_releases={v: args for v, args in releases.items() if v in revoked_versions},
        ignored=tuple(sorted(ignored)),
        newest_signed_at=newest,
    )
