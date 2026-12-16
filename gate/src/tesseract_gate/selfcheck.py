"""The gate's checks of itself at every start (spec §11). A failure makes it unhealthy: every check denies."""

from __future__ import annotations

from pathlib import Path

from . import __version__, crypto, release
from .home import Config, Home
from .log import Log, LogError
from .schema import ParseError, parse_strict

CLOCK_SKEW = 300
_PIN_EVENTS = (b'"event":"enroll"', b'"event":"reroot"', b'"event":"root_rotated"')


def expected_root(log: Log) -> str | None:
    """The root named by the latest enroll, reroot or root_rotated entry (read from the end)."""
    try:
        data = log.path.read_bytes()
    except OSError:
        return None
    for line in reversed(data.splitlines()):
        if any(marker in line for marker in _PIN_EVENTS):
            try:
                entry = parse_strict(line)
                return entry["detail"]["root"]
            except (ParseError, KeyError, TypeError):
                return None
    return None


def current_mode(home: Home) -> str:
    """'release' when an unrevoked root-signed release names this version, else 'dev' (also when unreadable)."""
    try:
        from . import clock
        from .gate import load_state
        config, _ = home.load_config()
        state, _ = load_state(home, config, clock.now())
        return release.running_mode(state.effective, __version__)[0]
    except Exception:
        return "dev"


def health(home: Home, config: Config, now: int, log: Log | None, pin_kid: str | None,
           effective=None) -> tuple[list[str], str]:
    problems: list[str] = []
    if not crypto.mldsa_available():
        problems.append("mldsa_missing")
    problems.extend(home.permission_problems())
    if not home.pin_file.exists():
        problems.append("pin_missing")
    if not (home.keys / "sign.key").exists() or not (home.keys / "service.key").exists() or log is None:
        problems.append("not_enrolled")
    if log is not None:
        try:
            tip = log.tip()
        except LogError:
            problems.append("log_broken")
            tip = None
        if tip is not None and tip != log.remembered_tip():
            problems.append("log_tip_mismatch")
        last_ts = _last_ts(log)
        if last_ts is not None and last_ts > now + CLOCK_SKEW:
            problems.append("clock_behind")
        expected = expected_root(log)
        if pin_kid is not None and expected is not None and expected != pin_kid:
            problems.append("pin_mismatch")
    mode = "dev"
    if effective is not None:
        try:
            mode, more = release.running_mode(effective, __version__)
        except Exception:
            mode, more = "release", ["release_check_failed"]
        problems.extend(more)
    return problems, mode


def _last_ts(log: Log) -> int | None:
    from .log import _last_line
    line = _last_line(Path(log.path))
    if line is None:
        return None
    try:
        ts = parse_strict(line)["ts"]
        return ts if isinstance(ts, int) else None
    except (ParseError, KeyError, TypeError):
        return None
