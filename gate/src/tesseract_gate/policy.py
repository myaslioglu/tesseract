"""The security policy: the root's set_policy, defaults in code, and stricter-only local values (spec §12)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, fields
from typing import Mapping

from .schema import POLICY_FIELDS, SUITES, ParseError

CLOCK_SKEW = 300
STRICT_ORDER = {"stale_feed": ("warn", "deny_code"), "opaque_out": ("allow", "ask", "deny"),
                "unknown_document": ("allow", "quarantine")}
LOCAL_KEYS = ("min_suite", "max_feed_age_days", "stale_feed", "opaque_out", "unknown_document")


@dataclass(frozen=True)
class Policy:
    min_suite: str = "ed25519+mldsa65"
    max_feed_age_days: int = 7
    stale_feed: str = "warn"
    opaque_out: str = "allow"
    unknown_document: str = "allow"
    cert_days: int = 365
    cert_warn_days: int = 30
    machine_advisory_days: int = 30
    advisory_renew_days: int = 10
    auto_advisories_per_day: int = 20


DEFAULT_POLICY = Policy()


def policy_to_dict(p: Policy) -> dict:
    return asdict(p)


def policy_from_dict(d: object) -> Policy:
    if not isinstance(d, dict) or set(d) != set(POLICY_FIELDS):
        raise ParseError("a policy names every policy key exactly once")
    for name, check in POLICY_FIELDS.items():
        check(d[name], f"policy.{name}")
    return Policy(**{f.name: d[f.name] for f in fields(Policy)})


def _stricter_or_equal(name: str, value: object, current: object) -> bool | None:
    """True if value is at least as strict as current, False if looser, None if not a valid value."""
    try:
        POLICY_FIELDS[name](value, name)
    except ParseError:
        return None
    if name == "min_suite":
        return SUITES.index(value) >= SUITES.index(current)
    if name == "max_feed_age_days":
        return value <= current
    order = STRICT_ORDER[name]
    return order.index(value) >= order.index(current)


def apply_local(p: Policy, local: Mapping[str, object]) -> tuple[Policy, list[str]]:
    """Take only stricter local values of the five keys that have a strict direction; warn about the rest."""
    changes: dict = {}
    warnings: list[str] = []
    for name, value in local.items():
        if name not in LOCAL_KEYS:
            warnings.append(f"policy.{name}: a machine cannot set it; ignored")
            continue
        verdict = _stricter_or_equal(name, value, getattr(p, name))
        if verdict is None:
            warnings.append(f"policy.{name}: {value!r} is not a valid value; ignored")
        elif verdict is False:
            warnings.append(f"policy.{name}: {value!r} is looser than the root's {getattr(p, name)!r}; ignored")
        else:
            changes[name] = value
    return (Policy(**{**asdict(p), **changes}), warnings)
