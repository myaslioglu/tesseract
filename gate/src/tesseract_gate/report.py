"""The daily report (spec §11): what this gate decided and did on one UTC day, from its log.

It lists decisions by verdict, every inspected signature, override, quarantine release and advisory issued, the
feed's age and each own key's expiry. It names files, never their content; with redact_names it gives digests
instead of names. Typed reasons and advisory arguments stay in this machine's log.
"""

from __future__ import annotations

import calendar
import re
import time
from collections import Counter

DAY = 86_400
_UNSAFE = re.compile(r"[\x00-\x1f\x7f`]")


def _code(value: object) -> str:
    """Inline code, so a file name never renders as Markdown or breaks out of its line."""
    return "`" + _UNSAFE.sub("?", str(value))[:200] + "`"


def _clock(ts: int) -> str:
    return time.strftime("%H:%M", time.gmtime(ts))


def _date(ts: int) -> str:
    return time.strftime("%Y-%m-%d", time.gmtime(ts))


def _section(title: str, lines: list[str]) -> list[str]:
    return [f"## {title}", ""] + (lines or ["- none"]) + [""]


def daily_report(gate, day: str) -> str:
    """Markdown for the UTC day `day` (YYYY-MM-DD)."""
    start = calendar.timegm(time.strptime(day, "%Y-%m-%d"))
    redact = gate.config.redact_names

    def name(entry: dict) -> str:
        if redact:
            return _code(entry["sha256"] or "name withheld")
        return _code(entry["subject"] if entry["subject"] is not None else "-")

    verdicts: Counter[str] = Counter()
    inspected, overrides, releases, issued = [], [], [], []
    entries = gate.log.entries() if gate.log is not None else ()
    for e in entries:
        if not start <= e["ts"] < start + DAY:
            continue
        detail = e["detail"] if isinstance(e["detail"], dict) else {}
        at = _clock(e["ts"])
        if e["event"] == "decision" and e["verdict"]:
            verdicts[e["verdict"]] += 1
        elif e["event"] == "sign" and detail.get("basis") == "inspected":
            inspected.append(f"- {at} {name(e)} sha256 {_code(e['sha256'] or '-')}")
        elif e["event"] == "override":
            overrides.append(f"- {at} {_code(detail.get('rule'))} id {_code(detail.get('id'))}")
        elif e["event"] == "quarantine_release":
            releases.append(f"- {at} {name(e)} sha256 {_code(e['sha256'] or '-')}")
        elif e["event"] == "advisory_issued":
            adv_id = str(detail.get("id") or "")
            issued.append(f"- {at} {_code(detail.get('action'))} by {_code(e['actor'])} id {_code(adv_id[:16])}")

    feed = ["- none"]
    if gate.extra.get("feed_present"):
        age = gate.extra.get("feed_age_days")
        feed = [f"- {age} days old" if age is not None else "- no signed time yet"]
        if gate.state.feed_stale:
            feed.append(f"- stale (max {gate.state.effective.policy.max_feed_age_days} days)")
    keys = []
    for role, kid in (("sign", gate.sign_kid), ("service", gate.service_kid)):
        if kid:
            cert = gate.state.trust.key(kid)
            until = _date(cert.not_after) if cert else "-"
            keys.append(f"- {role} {kid[:16]}: {gate.state.trust.standing(kid, gate.now)}, certified until {until}")

    lines = [f"# tesseract-gate daily report: {gate.machine or 'machine'}, {day}", ""]
    lines += _section("Decisions", [f"- {v}: {n}" for v, n in sorted(verdicts.items())])
    lines += _section("Inspected signatures", inspected)
    lines += _section("Overrides", overrides)
    lines += _section("Quarantine releases", releases)
    lines += _section("Advisories issued", issued)
    lines += _section("Feed", feed)
    lines += _section("Keys", keys)
    return "\n".join(lines)
