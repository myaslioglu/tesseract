"""Checkers: the secret scan for what leaves, the document rules and threat lists for what arrives."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Finding:
    rule: str
    severity: str            # "stop", "warn", "opaque" or "threat"
    location: str            # "line N", "name", "member PATH line N", "offset N", ...
    source: str              # "secret", "builtin", "root" or "machine"
    keyed: str | None = None  # HMAC of the rule and the matched bytes; never the bytes themselves
    overridable: bool = True
    advisories: tuple[str, ...] = ()  # the machine advisories whose name or literal matched, for the wide-match alert

    @property
    def display_id(self) -> str | None:
        return self.keyed[:16] if self.keyed else None
