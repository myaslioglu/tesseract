"""The alert queue (spec §11). Alerts hold kinds, digests, names and counts, never content or a secret.

Task 21 sends them as gh issues; until then, and whenever gh is missing, they wait here and show in status.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Mapping

from . import clock
from .schema import ParseError, canonical, parse_strict

_SAFE = re.compile(r"[^A-Za-z0-9_-]")


def _queue_dir(home) -> Path:
    return Path(home.alerts) / "queue"


def queue_alert(home, kind: str, key: str, summary: Mapping[str, object]) -> None:
    queue = _queue_dir(home)
    queue.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = queue / f"{_SAFE.sub('_', kind)}-{_SAFE.sub('_', str(key))[:16]}.json"
    now = clock.now()
    clean = {k: v for k, v in summary.items() if v is None or isinstance(v, (str, int, bool))}
    try:
        current = parse_strict(path.read_bytes())
        current = dict(current, count=current["count"] + 1, last_at=now, summary=clean)
    except (OSError, ParseError, KeyError, TypeError):
        current = {"kind": kind, "key": str(key), "count": 1, "first_at": now, "last_at": now, "summary": clean}
    tmp = path.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, canonical(current))
    finally:
        os.close(fd)
    os.replace(tmp, path)


def pending(home) -> list[dict]:
    out = []
    for path in sorted(_queue_dir(home).glob("*.json")):
        try:
            out.append(parse_strict(path.read_bytes()))
        except (OSError, ParseError):
            continue
    return out
