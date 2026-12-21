"""The text of `gate sense status`, `gate sense report` and `gate sense eval`: what the owner reads.

Every report opens the record with `Store.open_readonly`: it never creates, writes or moves anything, and makes no
file-system call of its own. Every text that came from outside (a path, a label, a program, a user or host name, a
subject) is printed through `prompts.visible`, one per line. Events come in stored order and are sorted by time for
display. A record that cannot be read raises `Unreadable` with a plain line that holds no exception text.
"""

from __future__ import annotations

import calendar
import contextlib
import errno
import json
import re
import sqlite3
import time
from collections.abc import Iterator, Sequence
from pathlib import Path

from tesseract_gate.home import Home
from tesseract_gate.prompts import visible

from . import BASELINE_DAYS, BUDGET, evaluate
from .evidence import Verdict
from .model import Event
from .observer import GAP
from .organs import kernel
from .rules import Rules
from .store import Store, StoreBroken

DAY = 86_400
LIST_AT_MOST = 20               # lines a section lists before it says how many more there are
UNREADABLE = "unreadable:"
_DAY_TEXT = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", re.ASCII)
_ALL = (-2 ** 62, 2 ** 62)


class Unreadable(Exception):
    """The record is there but cannot be read; the text says so plainly, without paths."""


def folder_of(home: Home) -> Path:
    """`<gate home>/sense`, the folder `safety.cell_folder` creates; found here without creating anything."""
    return home.root / "sense"


def _system_count() -> int | None:
    """How many processes the kernel lists now; None where it cannot be asked (off macOS, or on failure)."""
    return len(kernel.list_pids()) or None


# --- opening ---------------------------------------------------------------------------------------------------------

def _plain(error: BaseException) -> str:
    if isinstance(error, StoreBroken):
        return "the record cannot be read: it is broken or is not the cell's record (gate sense run moves it aside" \
               " and starts a new one)"
    if isinstance(error, sqlite3.Error):
        name = getattr(error, "sqlite_errorname", None) or type(error).__name__
        return f"the record cannot be read now ({name})"
    if isinstance(error, OSError) and error.errno is not None:
        return f"the record cannot be read: the system refused ({errno.errorcode.get(error.errno, 'error')})"
    return f"the record cannot be read ({type(error).__name__})"


@contextlib.contextmanager
def _opened(folder: Path) -> Iterator[Store | None]:
    """The record, read only, or None when there is none yet. Every read error becomes `Unreadable`."""
    try:
        st = Store.open_readonly(folder)
    except (StoreBroken, sqlite3.Error, OSError) as error:
        raise Unreadable(_plain(error)) from None
    try:
        yield st
    except (StoreBroken, sqlite3.Error, OSError) as error:
        raise Unreadable(_plain(error)) from None
    finally:
        if st is not None:
            st.close()


def _no_record(folder: Path) -> str:
    return f"no record yet: gate sense has not run here ({visible(folder)})"


def _events(st: Store, since: int | None = None, until: int | None = None,
            kinds: Sequence[str] | None = None) -> list[Event]:
    with contextlib.closing(st.events(since, until, kinds)) as events:
        return list(events)


# --- text helpers ----------------------------------------------------------------------------------------------------

def _when(ts: int) -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime(ts))


def _hhmm(ts: int) -> str:
    return time.strftime("%H:%M", time.gmtime(ts))


def _span(seconds: int) -> str:
    seconds = abs(seconds)
    if seconds < 120:
        return f"{seconds} s"
    if seconds < 7200:
        return f"{seconds // 60} min"
    if seconds < 2 * DAY:
        return f"{seconds // 3600} h {seconds % 3600 // 60} min"
    return f"{seconds // DAY} days"


def _since(ts: object, day_start: int) -> str:
    """A time on the reported day as HH:MM; one before it with its date."""
    if not isinstance(ts, int) or isinstance(ts, bool):
        return "?"
    return _hhmm(ts) if ts >= day_start else time.strftime("%Y-%m-%d %H:%M", time.gmtime(ts))


def _int(value: str | None) -> int | None:
    try:
        return int(value) if value is not None and value != "" else None
    except ValueError:
        return None


def _text(value: object) -> str | None:
    return value if isinstance(value, str) and value else None


def _capped(lines: list[str], indent: str = "  ") -> list[str]:
    if len(lines) <= LIST_AT_MOST:
        return lines
    return lines[:LIST_AT_MOST] + [f"{indent}... and {len(lines) - LIST_AT_MOST} more"]


def describe(subject: str) -> str:
    """A subject in words, escaped."""
    kind, _, rest = subject.partition(":")
    if kind == "program":
        cls, _, name = rest.partition(":")
        if cls == "platform":
            return f"platform program {visible(name)}"
        if cls == "team":
            team, _, ident = name.partition(":")
            return f"{visible(ident)} (team {visible(team)})"
        if cls == "code":
            return f"code {visible(name[:16])}"
        if cls == "exec":
            return f"one execution {visible(name)}"
    if kind == "script":
        how, _, name = rest.partition(":")
        if how == "claim":
            return "a script that could not be checked (its text is not stored)"
        if how == "sha256":
            return f"script {visible(name[:16])}"
        if how == "path":
            return f"script {visible(name)} (not hashed)"
    if kind == "startup":
        return f"startup item {visible(rest)}"
    if kind == "signin":
        user, _, source = rest.rpartition("@")
        return f"local sign-in of {visible(user)}" if source == "(local)" else \
            f"sign-in of {visible(user)} from {visible(source)}"
    if kind == "gatefile":
        return f"gate file {visible(rest)}"
    return visible(subject)


def _baseline_day(first: int | None, day_number: int) -> int | None:
    """1 to BASELINE_DAYS for a baseline day, else None."""
    if first is None:
        return None
    index = day_number - first // DAY
    return index + 1 if 0 <= index < BASELINE_DAYS else None


def _strongest(rows: Sequence[Verdict]) -> dict[str, Verdict]:
    """Per subject, its highest verdict (acting over alerting, then the highest score)."""
    best: dict[str, Verdict] = {}
    for verdict in rows:
        old = best.get(verdict.subject)
        if old is None or (verdict.verdict == "would_act", verdict.score) > (old.verdict == "would_act", old.score):
            best[verdict.subject] = verdict
    return best


def _stored_verdicts(st: Store, since: int, until: int) -> list[Verdict]:
    out = []
    for row in st.verdicts(since, until):
        try:
            facts = tuple(str(fact) for fact in json.loads(row["facts"]))
        except (ValueError, TypeError):
            facts = ()
        out.append(Verdict(row["ts"], row["subject"], row["score"], row["verdict"], facts))
    return out


def _verdict_lines(rows: Sequence[Verdict], indent: str = "  ") -> list[str]:
    best = _strongest(rows)
    lines = []
    for level, words in (("would_act", "would act"), ("would_alert", "would alert")):
        chosen = sorted((v for v in best.values() if v.verdict == level), key=lambda v: (v.ts, v.subject))
        lines.append(f"{indent}{words}: {len(chosen)}")
        lines += _capped([f"{indent}  {_hhmm(v.ts)}  {describe(v.subject)}, score {v.score}: "
                          f"{', '.join(visible(f) for f in v.facts)}" for v in chosen], indent + "  ")
    return lines


def _reason(value: str) -> str:
    """The reason of a standing `unreadable:<why>`, `unreadable:not_a_plist:<sha256>` or `unreadable:<why>:<sha256>`
    value: the text between `unreadable:` and the next colon. The digest is never shown."""
    return value[len(UNREADABLE):].partition(":")[0] or "unknown"


# --- status ----------------------------------------------------------------------------------------------------------

def status(folder: Path, now: int) -> str:
    """Is the observer alive, what has it seen, and what is wrong with the record. Reads only."""
    with _opened(folder) as st:
        if st is None:
            return _no_record(folder)
        return "\n".join(_status_lines(st, now))


def _status_lines(st: Store, now: int) -> list[str]:
    meta = {key: st.meta_get(key) for key in ("last_tick", "last_count", "stretch", "clock_high", "reset_at",
                                              "prune_hold", "rules_error")}
    last = _int(meta["last_tick"])
    if last is None:
        lines = ["observer: has not ticked yet"]
    elif now < last:
        lines = [f"observer: last tick {_when(last)}, {_span(last - now)} ahead of this clock"]
    elif now - last <= GAP:
        lines = [f"observer: running, last tick {_span(now - last)} ago ({_when(last)})"]
    else:
        lines = [f"observer: not running, last tick {_span(now - last)} ago ({_when(last)})"]

    count, gaps, backs, first_event = 0, [], 0, None
    bad_before = st.bad_rows
    with contextlib.closing(st.events()) as events:          # one full pass
        for event in events:
            count += 1
            if event.kind == "gap":
                gaps.append(event)
            elif event.kind == "clock_back":
                backs += 1
    bad = st.bad_rows - bad_before
    first = st.first_ts()
    verdicts = _stored_verdicts(st, *_ALL)

    if bad:
        lines.append(f"record: rows that could not be read: {bad} (they were skipped)")
    rules_error = _text(meta["rules_error"])
    if rules_error is not None:
        lines.append(f"rules: the local rules file cannot be used, the packaged rules are used: {visible(rules_error)}")
    reset = _int(meta["reset_at"])
    if reset is not None:
        lines.append(f"reset: a broken record was moved aside and a new one started at {_when(reset)}")

    seen = _int(meta["last_count"])
    system = _system_count()
    if seen is not None:
        lines.append(f"processes seen: {seen}" + (f" (the system lists {system} now)" if system is not None else ""))
    lines.append(f"record: {count} events and {len(verdicts)} verdicts kept"
                 + (f", since {_when(first)}" if first is not None else ""))
    if first is not None:
        number = _baseline_day(first, now // DAY)
        lines.append(f"baseline: day {number} of {BASELINE_DAYS}, not counted against the bar" if number is not None
                     else f"baseline: over (the first {BASELINE_DAYS} days from {evaluate.day_of(first)})")
    if gaps:
        latest = max(gaps, key=lambda e: e.ts)
        start = latest.attrs.get("from")
        span = f" to {_when(latest.ts)} ({_span(latest.ts - start)})" if isinstance(start, int) else ""
        lines.append(f"gaps: {len(gaps)} in the record; the latest from "
                     f"{_when(start) if isinstance(start, int) else '?'}{span}")
    else:
        lines.append("gaps: none in the record")
    if backs:
        lines.append(f"clock stepped back: {backs} time(s)")
    if _int(meta["prune_hold"]) == now // DAY:
        lines.append("pruning is held today: the clock jumped ahead by more than a day")
    stretch = _int(meta["stretch"])
    if stretch is not None and stretch > 1:
        lines.append(f"cost: polling slowed x{stretch} to stay within {BUDGET:.0%} of one core")
    elif stretch is not None:
        lines.append(f"cost: within {BUDGET:.0%} of one core, polling at normal speed")

    standing = [f"  startup item {visible(path)}: {visible(_reason(value))}"
                for path, value in sorted(st.snapshot_get("startup").items()) if value.startswith(UNREADABLE)]
    standing += [f"  gate file {visible(name)}: {visible(_reason(value))}"
                 for name, value in sorted(st.snapshot_get("self").items()) if value.startswith(UNREADABLE)]
    if standing:
        lines.append(f"items that cannot be read: {len(standing)}")
        lines += _capped(standing, "  ")

    today = [v for v in verdicts if v.ts // DAY == now // DAY]
    best = _strongest(today)
    acts = sum(1 for v in best.values() if v.verdict == "would_act")
    lines.append(f"today: {len(best)} subject(s) would alert, {acts} of them would act")
    return lines


# --- the day's report ------------------------------------------------------------------------------------------------

def day_bounds(day: str) -> tuple[int, int]:
    if not isinstance(day, str) or not _DAY_TEXT.fullmatch(day):
        raise ValueError("a day is written YYYY-MM-DD")
    try:
        start = calendar.timegm(time.strptime(day, "%Y-%m-%d"))
    except ValueError:
        raise ValueError("a day is written YYYY-MM-DD") from None
    return start, start + DAY


def report(folder: Path, day: str) -> str:
    """What was new on one UTC day, what would have alerted or acted and why. Reads only. `ValueError` for a day
    not written YYYY-MM-DD."""
    start, end = day_bounds(day)
    with _opened(folder) as st:
        if st is None:
            return _no_record(folder)
        return "\n".join(_report_lines(st, day, start, end))


def _new_keys(st: Store, start: int, end: int) -> set[str]:
    return set(st.entities_before(end)) - set(st.entities_before(start))


def _report_lines(st: Store, day: str, start: int, end: int) -> list[str]:
    events = sorted(_events(st, start, end), key=lambda e: e.ts)       # stored order, shown by time
    new = _new_keys(st, start, end)
    first = st.first_ts()
    lines = [f"gate sense report for {day} (UTC)"]

    # the top: baseline, the record reset, gaps, failures
    number = _baseline_day(first, start // DAY)
    if number is not None:
        lines.append(f"baseline day {number} of {BASELINE_DAYS}: shown, not counted against the bar")
    reset = _int(st.meta_get("reset_at"))
    if reset is not None:
        lines.append(f"the record was reset at {_when(reset)}: a broken record was moved aside")
    gaps = [e for e in events if e.kind == "gap"]
    if gaps:
        spans = ", ".join(f"{_since(e.attrs.get('from'), start)} to {_hhmm(e.ts)}" for e in gaps)
        lines.append(f"the observer was down: {len(gaps)} gap(s): {spans}")
    backs = sum(1 for e in events if e.kind == "clock_back")
    if backs:
        lines.append(f"the clock stepped back {backs} time(s)")
    failures: dict[str, int] = {}
    for e in events:
        if e.kind == "organ_failure":
            failures[e.subject] = failures.get(e.subject, 0) + 1
    if failures:
        lines.append("organ failures: " + ", ".join(f"{visible(s.partition(':')[2])} {n}"
                                                    for s, n in sorted(failures.items())))
    lines.append(f"events that day: {len(events)}")

    starts = [e for e in events if e.kind == "exec_start"]
    first_start: dict[str, Event] = {}
    for e in starts:
        first_start.setdefault(e.subject, e)

    def is_new(key: str) -> bool:
        return key.startswith("program:exec:") or key.startswith("dest:program:exec:") or key in new

    # identities
    ids = [e for s, e in first_start.items() if is_new(s) and e.attrs.get("cls") in ("platform", "team")]
    lines += ["", f"new platform and team identities: {len(ids)}"]
    lines += _capped([f"  {_hhmm(e.ts)}  {describe(e.subject)}  {visible(e.attrs.get('path') or '(no path)')}"
                      for e in ids])

    # local and unsigned code, by location
    code = [e for s, e in first_start.items() if is_new(s) and e.attrs.get("cls") not in ("platform", "team")]
    lines += ["", f"new local and unsigned code: {len(code)}"]
    by_location: dict[str, list[Event]] = {}
    for e in code:
        by_location.setdefault(_text(e.attrs.get("location")) or "unknown", []).append(e)
    for location in sorted(by_location):
        lines.append(f"  {visible(location)}: {len(by_location[location])}")
        lines += _capped([f"    {_hhmm(e.ts)}  {visible(e.attrs.get('cls') or 'unknown')}  "
                          f"{visible(e.attrs.get('path') or '(no path)')}  ({describe(e.subject)})"
                          for e in by_location[location]], "    ")

    # scripts
    scripts: dict[str, Event] = {}
    for e in starts:
        script = _text(e.attrs.get("script"))
        if script is not None and script in new:
            scripts.setdefault(script, e)
    lines += ["", f"new scripts: {len(scripts)}"]
    script_lines = []
    for script, e in scripts.items():
        path = _text(e.attrs.get("script_path"))
        where = visible(e.attrs.get("script_location") or "unknown")
        if script.startswith("script:claim:"):
            text = f"{describe(script)}, run by {describe(e.subject)}"
        else:
            text = f"{visible(path) if path else describe(script)}  ({where}, run by {describe(e.subject)})"
            if script.startswith("script:path:"):
                text += ", not hashed"
        script_lines.append(f"  {_hhmm(e.ts)}  {text}")
    lines += _capped(script_lines)

    # destinations, by subject
    by_subject: dict[str, list[str]] = {}
    for e in events:
        if e.kind != "connection" or e.attrs.get("direction") in ("in", "loopback"):
            continue
        remote, more = e.attrs.get("remote"), e.attrs.get("more")
        if isinstance(more, int) and more > 0:
            by_subject.setdefault(e.subject, []).append(f"    {_hhmm(e.ts)}  {more} more connections left out")
        elif isinstance(remote, str):
            if is_new(f"dest:{e.subject}:{remote}"):
                by_subject.setdefault(e.subject, []).append(f"    {_hhmm(e.ts)}  {visible(remote)}")
        else:
            by_subject.setdefault(e.subject, []).append(f"    {_hhmm(e.ts)}  a connection without an address")
    lines += ["", f"new destinations: {sum(len(v) for v in by_subject.values())}, from {len(by_subject)} subject(s)"]
    for subject in sorted(by_subject):
        lines.append(f"  {describe(subject)}")
        lines += _capped(by_subject[subject], "    ")

    # startup items: every event, a second change inside the window raises no second verdict
    items = [e for e in events if e.kind == "startup_item"]
    lines += ["", f"startup items: {len(items)} change(s)"]
    item_lines = []
    for e in items:
        a = e.attrs
        item_lines.append(f"  {_hhmm(e.ts)}  {visible(a.get('change') or '?')}  {visible(a.get('scope') or '?')}"
                          f"  {visible(e.subject.partition(':')[2])}")
        if a.get("readable") is not True:
            item_lines.append(f"    cannot be read: {visible(a.get('why') or 'unknown')}")
        elif a.get("change") != "removed":
            what = "an inline script" if a.get("inline") is True else \
                visible(_text(a.get("script")) or a.get("program") or "nothing named")
            label = f"label {visible(a['label'])}, " if _text(a.get("label")) else ""
            item_lines.append(f"    {label}starts {what}"
                              + (f" ({visible(a['program_location'])})" if _text(a.get("program_location")) else ""))
    lines += _capped(item_lines)

    # sign-ins: every one, new sources marked
    signins = [e for e in events if e.kind == "signin"]
    lines += ["", f"sign-ins: {len(signins)}"]
    lines += _capped([f"  {_hhmm(e.ts)}  {describe(e.subject)}"
                      + (f" on {visible(e.attrs['tty'])}" if _text(e.attrs.get("tty")) else "")
                      + ("  (new source)" if e.subject in new else "") for e in signins])

    # the gate's own files
    gate = [e for e in events if e.kind == "gate_file"]
    lines += ["", f"gate files: {len(gate)} change(s)"]
    lines += _capped([f"  {_hhmm(e.ts)}  {visible(e.attrs.get('change') or '?')}  {visible(e.subject.partition(':')[2])}"
                      for e in gate])

    # verdicts, as the observer stored them
    verdicts = _stored_verdicts(st, start, end)
    lines += ["", f"verdicts: {len(_strongest(verdicts))} subject(s)"]
    lines += _verdict_lines(verdicts)
    return lines


# --- eval ------------------------------------------------------------------------------------------------------------

def evaluation(folder: Path, rules: Rules, since: int | None) -> tuple[str, bool]:
    """Replay the record under `rules` from `since` (default: the whole record): the day table, the subjects behind
    each count and the bar's line, and whether the bar is met. Reads only."""
    with _opened(folder) as st:
        if st is None:
            return _no_record(folder), True
        first = st.first_ts()
        verdicts = evaluate.replay(st, rules, since)
    start = since if since is not None else first
    head = f"replay under rules {rules.id[:16]}, " + (f"from {_when(start)}" if start is not None else "empty record")
    if first is None:
        return head + "\nthe record holds no event yet", True
    days = evaluate.summary(verdicts, first)
    ok, why = evaluate.meets_bar(days)
    lines = [head, f"days with verdicts: {len(days)} (quiet days are not listed)", "",
             f"{'day':<12}{'alert':>6}{'act':>6}  by kind (alert/act)"]
    for d in days:
        kinds = sorted(set(d.alerts) | set(d.acts))
        by_kind = ", ".join(f"{visible(k)} {d.alerts.get(k, 0)}/{d.acts.get(k, 0)}" for k in kinds)
        lines.append(f"{d.day:<12}{sum(d.alerts.values()):>6}{sum(d.acts.values()):>6}  {by_kind}"
                     + ("  (baseline)" if d.baseline else ""))
    by_day: dict[str, list[Verdict]] = {}
    for verdict in verdicts:
        by_day.setdefault(evaluate.day_of(verdict.ts), []).append(verdict)
    for d in days:
        lines += ["", d.day + ("  (baseline)" if d.baseline else "")]
        best = _strongest(by_day[d.day])
        for level, words in (("would_act", "would act"), ("would_alert", "would alert")):
            chosen = sorted(s for s, v in best.items() if v.verdict == level)
            lines += _capped([f"  {words}  {visible(s)}" + (f"  ({describe(s)})" if s.startswith("script:claim:")
                                                             else "") for s in chosen])
    lines += ["", why]
    return "\n".join(lines), ok
