"""The alert queue and its sender (spec §11). Alerts hold kinds, digests, names and counts, never content or a secret.

Each queued alert becomes a gh issue in the feed repository, so it reaches the owner's phone. Repeats are merged:
in the queue by kind and key, and after sending, by not sending the same kind and key again within 24 hours (the
repeat is counted in alerts/sent.json). Without gh, a GitHub repository or with alerts switched off, alerts wait
here and show in gate status. Issues inform people; no gate ever acts on one.
"""

from __future__ import annotations

import fcntl
import os
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Mapping

from . import clock
from .schema import ParseError, canonical, is_hex64, parse_strict, sha256_hex

_SAFE = re.compile(r"[^A-Za-z0-9_-]")
_UNSAFE_TEXT = re.compile(r"[\x00-\x1f\x7f`]")
DAY = 86_400
SEND_TIMEOUT = 30
SENT_KEEP = 2 * DAY
DAILY_ISSUES = 25                  # issues of one kind a gate opens in a UTC day; past it, one overflow issue a day
_BUDGET = "_issues_today"


def _queue_dir(home) -> Path:
    return Path(home.alerts) / "queue"


def _queue_path(home, kind: str, key: str) -> Path:
    """One queue file per kind and whole key (hashed, so keys that share a prefix never merge)."""
    digest = sha256_hex(f"{kind}/{key}".encode("utf-8", "surrogateescape"))[:32]
    return _queue_dir(home) / f"{_SAFE.sub('_', kind)}-{digest}.json"


def _write(path: Path, data: bytes) -> None:
    tmp = path.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, data)
    finally:
        os.close(fd)
    os.replace(tmp, path)


def queue_alert(home, kind: str, key: str, summary: Mapping[str, object]) -> None:
    queue = _queue_dir(home)
    queue.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = _queue_path(home, kind, key)
    now = clock.now()
    clean = {k: v for k, v in summary.items() if v is None or isinstance(v, (str, int, bool))}
    try:
        current = parse_strict(path.read_bytes())
        current = dict(current, count=current["count"] + 1, last_at=now, summary=clean)
    except (OSError, ParseError, KeyError, TypeError):
        current = {"kind": kind, "key": str(key), "count": 1, "first_at": now, "last_at": now, "summary": clean}
    _write(path, canonical(current))


def queue_daily(home, kind: str, key: str, summary: Mapping[str, object], now: int) -> None:
    """Queue an alert at most once per UTC day: not if it was queued or sent already today."""
    today = now // DAY
    try:
        if parse_strict(_queue_path(home, kind, key).read_bytes())["last_at"] // DAY == today:
            return
    except (OSError, ParseError, KeyError, TypeError):
        pass
    entry = _read_sent(home).get(_ident(kind, key))
    if entry is not None and entry["at"] // DAY == today:
        return
    queue_alert(home, kind, key, summary)


def pending(home) -> list[dict]:
    out = []
    for path in sorted(_queue_dir(home).glob("*.json")):
        try:
            out.append(parse_strict(path.read_bytes()))
        except (OSError, ParseError):
            continue
    return out


def _ident(kind: str, key: str) -> str:
    return f"{kind}/{key}"


def _sent_path(home) -> Path:
    return Path(home.alerts) / "sent.json"


def _read_sent(home) -> dict[str, dict]:
    try:
        data = parse_strict(_sent_path(home).read_bytes())
        return {k: v for k, v in data.items() if isinstance(v, dict) and isinstance(v.get("at"), int)
                and isinstance(v.get("count"), int)}
    except (OSError, ParseError, AttributeError):
        return {}


def _text(value: object) -> str:
    """One line of plain text: no control characters and no backticks, so nothing in a value renders or breaks out."""
    return _UNSAFE_TEXT.sub("?", str(value))[:200]


def _this_machine(home, config) -> str:
    if config.machine:
        return config.machine
    for path in sorted(Path(home.certs).rglob("*.json")):
        try:
            machine = parse_strict(path.read_bytes())["machine"]
            if isinstance(machine, str):
                return _text(machine)
        except (OSError, ParseError, KeyError, TypeError):
            continue
    return "machine"


def _issue(alert: dict, machine: str, redact: bool) -> tuple[str, str]:
    key = str(alert.get("key", ""))
    summary = dict(alert.get("summary") or {})
    if redact and "name" in summary:
        summary["name"] = key if is_hex64(key) else "(name withheld)"
    lines = [f"kind: {_text(alert.get('kind'))}", f"key: {_text(key)}", f"count: {alert.get('count', 1)}",
             f"first: {_utc(alert.get('first_at'))}", f"last: {_utc(alert.get('last_at'))}"]
    lines += [f"{_text(field)}: {_text(value)}" for field, value in sorted(summary.items())]
    title = f"[gate] {_text(machine)}: {_text(alert.get('kind'))} {_text(key[:12])}"
    return title, "```\n" + "\n".join(lines) + "\n```\n"


def _utc(ts: object) -> str:
    return time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(ts)) if isinstance(ts, int) else "-"


def _gh(gh: str, repo: str, title: str, body: str) -> bool:
    env = dict(os.environ, GH_PROMPT_DISABLED="1", GH_NO_UPDATE_NOTIFIER="1")
    try:
        result = subprocess.run([gh, "issue", "create", "-R", repo, "--title", title, "--body", body],
                                stdin=subprocess.DEVNULL, capture_output=True, env=env, timeout=SEND_TIMEOUT)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0


def send_pending(home, config, repo: str | None) -> int:
    """Send the queued alerts as gh issues in owner/repo (by default the feed's GitHub repository: release_repo, which
    is read from feed_remote unless set); the number sent.

    A kind and key sent within 24 hours is not sent again: it is counted in alerts/sent.json and dropped from the
    queue. The first failure stops the run, and what is left stays queued for the next command.
    """
    from .home import github_repo
    repo = repo or config.release_repo or github_repo(config.feed_remote)
    gh = shutil.which("gh")
    if not config.alerts or not repo or not gh or not any(_queue_dir(home).glob("*.json")):
        return 0
    lock = os.open(Path(home.alerts) / "send.lock", os.O_RDWR | os.O_CREAT, 0o600)
    try:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return 0                                     # another gate is sending right now
        return _send_locked(home, config, repo, gh)
    finally:
        os.close(lock)


def _send_locked(home, config, repo: str, gh: str) -> int:
    """Oldest alerts first, and each kind with its own daily number of issues, so a flood of one kind (junk files
    in the inbox) never holds back another (a revoked key, a rollback)."""
    now = clock.now()
    today = now // DAY
    sent = {k: v for k, v in _read_sent(home).items() if now - v["at"] < SENT_KEEP}
    machine, count = _this_machine(home, config), 0
    queued = []
    for path in _queue_dir(home).glob("*.json"):
        try:
            alert = parse_strict(path.read_bytes())
            kind, key = str(alert["kind"]), str(alert["key"])
        except (OSError, ParseError, KeyError, TypeError):
            continue
        first = alert.get("first_at") if isinstance(alert.get("first_at"), int) else 0
        queued.append((first, path.name, path, alert, kind, key))
    queued.sort(key=lambda q: (q[0], q[1]))
    held_back: dict[str, int] = {}
    for _, _, path, alert, kind, key in queued:
        ident = _ident(kind, key)
        last = sent.get(ident)
        if last is not None and now - last["at"] < DAY:
            sent[ident] = {"at": last["at"], "count": last["count"] + int(alert.get("count", 1))}
        else:
            budget_key = f"{_BUDGET}/{kind}"
            budget = sent.get(budget_key)
            if budget is None or budget["at"] // DAY != today:
                budget = {"at": today * DAY, "count": 0}
            if budget["count"] >= DAILY_ISSUES:
                held_back[kind] = held_back.get(kind, 0) + 1
                continue                                     # this kind waits for tomorrow; the others go on
            if not _gh(gh, repo, *_issue(alert, machine, config.redact_names)):
                break
            sent[ident] = {"at": now, "count": int(alert.get("count", 1))}
            budget["count"] += 1
            sent[budget_key] = budget
            count += 1
        _write(_sent_path(home), canonical(sent))
        path.unlink(missing_ok=True)
    for kind, waiting in sorted(held_back.items()):
        count += _overflow(gh, repo, sent, machine, now, kind=kind, waiting=waiting)
    _write(_sent_path(home), canonical(sent))
    return count


def _overflow(gh: str, repo: str, sent: dict, machine: str, now: int, *, kind: str, waiting: int) -> int:
    """Once a day for a kind past its daily number of issues: one issue that says how many of it wait."""
    key = f"{kind}-day{now // DAY}"
    ident = _ident("alert_overflow", key)
    if ident in sent:
        return 0
    alert = {"kind": "alert_overflow", "key": key, "count": 1, "first_at": now, "last_at": now,
             "summary": {"held_back": kind, "waiting": waiting, "daily_limit": DAILY_ISSUES}}
    if not _gh(gh, repo, *_issue(alert, machine, False)):
        return 0
    sent[ident] = {"at": now, "count": 1}
    return 1
