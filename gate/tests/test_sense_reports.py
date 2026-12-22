"""Where a replay starts, what the bar may claim, and the text of `gate sense status`, `report` and `eval`.

Everything under tmp_path. Records are made by a real `Observer` from made-up events, a scripted organ and scripted
clocks (`sense_helpers.World`), so the stored verdicts are the live engine's own. Nothing here needs macOS.

The tests compare the lines of a page as they are before it folds them (`unfolded`), but for those of the fold itself.
"""

from __future__ import annotations

import contextlib
import plistlib
import random
import re
import sqlite3
import time
import unicodedata
from pathlib import Path

import pytest
from sense_helpers import (D0, DAY, RULES, TOOL, World, build, code, connection, day_text, events_held, exec_start,
                           failure, gate_file, last_when, pace, rules_text, signin, startup_item, stored_verdicts,
                           unfolded)

from tesseract_gate.cli import main
from tesseract_gate.sense import BASELINE_DAYS, RETAIN_DAYS, evaluate, evidence, observer, reports, rules, store
from tesseract_gate.sense.evaluate import Kept
from tesseract_gate.sense.evidence import Verdict
from tesseract_gate.sense.model import Event
from tesseract_gate.sense.organs import kernel, startup
from tesseract_gate.sense.safety import Guard
from tesseract_gate.sense.store import Store

HOUR = 3600
BUILT = "program:code:" + "bb" * 20
EDITOR = "program:team:ABCDE12345:com.example.editor"
NEWTHING = "program:platform:com.example.newthing"
PYTHON = "program:platform:com.example.python3"
SHELL = "program:platform:com.example.bash"
CURL = "program:platform:com.example.curl"
JOB = "script:sha256:" + "cc" * 32
CLAIM = "script:claim:" + "d" * 32
LOUD = rules.parse(rules_text(alert_at=1, act_at=1000).encode())          # whatever counts at all alerts


@pytest.fixture
def folder(tmp_path):
    (tmp_path / "home").mkdir()
    return tmp_path / "home" / "sense"


system_count = reports._system_count                      # the real one, which every test replaces


@pytest.fixture(autouse=True)
def no_look_at_this_mac(monkeypatch):
    monkeypatch.setattr(reports, "_system_count", lambda: None)


@contextlib.contextmanager
def opened(folder):
    with contextlib.closing(Store.open(folder)) as st:
        yield st


def at(day, hour=0, minute=0):
    return D0 + day * DAY + hour * HOUR + minute * 60


def section(text, heading):
    """The lines from a heading to the next blank line."""
    lines = unfolded(text)
    start = next(i for i, line in enumerate(lines) if line.startswith(heading))
    end = next((i for i in range(start, len(lines)) if not lines[i].strip()), len(lines))
    return lines[start:end]


def head(text):
    """What stands above the first section."""
    return unfolded(text.split("\n\n")[0])


def report(folder, day, now=None, **options):
    """The day's report, read at noon two days later unless told otherwise."""
    return reports.report(folder, day_text(at(day)), at(day + 2, 12) if now is None else now, **options)


# --- where a replay starts -------------------------------------------------------------------------------------------

def five_days():
    """Day 0 to day 5, with a clock that steps back on day 4."""
    return [
        (at(0, 1), [signin(at(0, 1), "alice"), exec_start(at(0, 1), TOOL), connection(at(0, 1), TOOL)]),
        (at(1, 1), [exec_start(at(1, 1), EDITOR, cls="team", location="applications",
                               path="/Applications/Editor.app/Contents/MacOS/Editor")]),
        (at(4, 2), [signin(at(4, 2), "bob", "198.51.100.4", "ttys001"), exec_start(at(4, 2), TOOL)]),
        (at(4, 1), [signin(at(4, 1), "carol", "198.51.100.5", "ttys002"),                      # the clock stepped back
                    connection(at(4, 1), TOOL, "203.0.113.9:443")]),
        (at(5, 1), [gate_file(at(5, 1)), exec_start(at(5, 1), BUILT, cls="local", location="temporary",
                                                    path="/private/tmp/build/a.out")]),
    ]


def test_replay_with_the_default_rules_equals_the_stored_verdicts(folder):
    with contextlib.closing(build(folder, five_days(), keep_open=True)) as st:
        live = stored_verdicts(st)
        assert len(live) >= 4
        assert [v.ts for v in live] != sorted(v.ts for v in live)      # the record holds a step back
        assert evaluate.replay(st, RULES) == live


def test_replay_is_deterministic(folder):
    build(folder, five_days())
    with contextlib.closing(Store.open_readonly(folder)) as st:
        first = evaluate.replay(st, RULES)
        assert first and evaluate.replay(st, RULES) == first


def test_replay_from_a_date_treats_earlier_entities_as_known(folder):
    with contextlib.closing(build(folder, five_days(), keep_open=True)) as st:
        since = at(4)
        replayed = evaluate.replay(st, RULES, since)
        assert replayed == stored_verdicts(st, since)
        assert TOOL not in {v.subject for v in replayed if "new_code" in v.facts}
        # An engine that starts empty at the same date sees the tool as new code: the warm-up is what knows it.
        cold = evidence.Engine(RULES)
        naive = [v for e in st.events(since=since) for v in cold.apply(e).verdicts]
        assert TOOL in {v.subject for v in naive if "new_code" in v.facts}
        # A date whose warm-up window holds verdicts (day 4's sign-ins): they are not returned again.
        since = at(5)
        assert [v for v in stored_verdicts(st) if since - RULES.window <= v.ts < since]
        assert evaluate.replay(st, RULES, since) == stored_verdicts(st, since)


def test_a_stricter_rule_file_changes_the_counts(folder, tmp_path):
    build(folder, five_days())
    (tmp_path / "strict.json").write_text(rules_text(alert_at=20, act_at=60))
    strict = rules.load_path(tmp_path / "strict.json")
    with contextlib.closing(Store.open_readonly(folder)) as st:
        loose = evaluate.summary(evaluate.replay(st, RULES), st.started())
        tight = evaluate.summary(evaluate.replay(st, strict), st.started())

    def total(days, part):
        return sum(sum(getattr(day, part).values()) for day in days)

    assert total(tight, "alerts") > total(loose, "alerts")
    assert total(tight, "acts") > total(loose, "acts")


def test_a_replay_of_a_record_never_pruned_starts_at_its_first_event(folder):
    with opened(folder) as st:
        assert evaluate.start(st, RULES) is None and evaluate.start(st, RULES, at(0)) is None
        assert evaluate.replay(st, RULES) == []
        for ts in (at(0, 5), at(0, 1), at(9)):                         # the first stored is not the earliest
            st.add_event(signin(ts, f"user{ts}", "198.51.100.4"))
        assert evaluate.start(st, RULES) == at(0, 1)
        assert evaluate.start(st, RULES, at(-90)) == at(0, 1)          # further back than the record: the same moment
        assert evaluate.start(st, RULES, at(1)) == at(1)
        assert evaluate.start(st, RULES, at(9)) == at(9)
        assert [v.ts for v in evaluate.replay(st, RULES, at(9))] == [at(9)]
        assert evaluate.start(st, RULES, at(9) + 1) is None            # no event from there on
        assert evaluate.replay(st, RULES, at(9) + 1) == []


def test_after_a_prune_a_replay_starts_one_window_after_the_cutoff(folder):
    hour, month = (rules.parse(rules_text(window=window).encode()) for window in (HOUR, 30 * DAY))
    with opened(folder) as st:
        st.add_event(startup_item(at(0)))                              # kept by every prune: the item's state
        for day in range(40):
            st.add_event(signin(at(day, 1)))
        st.prune(at(40))
        cutoff = at(40 - RETAIN_DAYS)
        assert st.first_ts() == at(0)                                  # so this is no place to start from
        assert evaluate.start(st, RULES) == cutoff + 90_000
        assert evaluate.start(st, hour) == cutoff + HOUR
        assert evaluate.start(st, RULES, at(0)) == evaluate.start(st, RULES, cutoff + 89_999) == cutoff + 90_000
        assert evaluate.start(st, RULES, cutoff + 90_001) == cutoff + 90_001
        assert evaluate.start(st, month) is None                       # its evidence is as old as the whole record
        assert evaluate.replay(st, month) == []


def forty_days(folder):
    """One startup item seen on day 0 and four local tools used every day, one new sign-in source on day 25, and the
    observer's own prunes."""
    world = World(folder, at(0, 9) - 60)
    for day in range(40):
        t = at(day, 9)
        events = [signin(t)] + [startup_item(t)] * (day == 0) + [signin(t, "bob", "198.51.100.77")] * (day == 25)
        for n in range(1, 5):
            events += [exec_start(t, code(n), path=f"/Users/someone/bin/tool{n}", location="user_writable"),
                       connection(t, code(n), f"203.0.113.{n}:443")]
        world.tick(t, events)
    return world


def test_after_forty_days_the_whole_record_replays_as_it_was_lived(folder):
    world = forty_days(folder)
    st = world.store
    assert st.first_ts() == at(0, 9)                                   # the item's row; the rest of day 0 is deleted
    start = evaluate.start(st, RULES)
    assert start == at(9, 9) + 90_000 == at(10, 10)
    lived = stored_verdicts(st, start)
    assert [(v.ts, v.subject) for v in lived] == [(at(25, 9), "signin:bob@198.51.100.77")]
    assert evaluate.replay(st, RULES) == lived
    cold = evidence.warmed(RULES, *st.warmup(at(0, 9), RULES.window))
    old = {v.subject for e in st.events(since=at(0, 9)) for v in cold.apply(e).verdicts}
    assert {code(1), code(2), code(3), code(4)} <= old                 # what a start at the first event gives
    assert evaluate.judged(st, RULES) == (29, 1)                       # days 11 to 39
    world.close()
    text, met = reports.evaluation(folder, RULES, None)
    assert met and unfolded(text)[:2] == [
        "the bar is met: 29 days judged, 1 with verdicts",
        f"replayed from {day_text(at(10))} 10:00 UTC; events before {day_text(at(9))} 09:00 UTC are deleted after 30"
        " days"]
    text, _ = reports.evaluation(folder, RULES, at(20))                # a date that was given is not the prune's doing
    assert unfolded(text)[1] == f"replayed from {day_text(at(20))} 00:00 UTC"


def random_event(rng, ts):
    n = rng.randrange(6)
    kind = rng.choice(("start", "start", "launchd", "connection", "connection", "item", "signin"))
    if kind == "connection":
        return connection(ts, code(n), f"203.0.113.{rng.randrange(1, 12)}:443")
    if kind == "item":
        return startup_item(ts, f"/Library/LaunchAgents/i{rng.randrange(3)}.plist",
                            rng.choice(("new", "changed", "removed")), program=f"/Users/someone/bin/p{n}",
                            readable=rng.random() < 0.8)
    if kind == "signin":
        return signin(ts, rng.choice("abc"), rng.choice(("(local)", "198.51.100.4", "198.51.100.5")))
    return exec_start(ts, code(n), location=rng.choice(("downloads", "applications")), path=f"/Users/someone/bin/p{n}",
                      launchd_child=kind == "launchd")


def test_random_records_with_prunes_replay_as_they_were_lived(tmp_path):
    compared = 0
    for seed in range(25):
        rng = random.Random(seed)
        world = World(tmp_path / f"r{seed}", at(0) + rng.randrange(DAY))
        end = at(rng.randrange(33, 45))
        while world.wall < end:
            wall = world.wall + rng.choice((600, 3600, 7200, 20_000, 43_200, 80_000))
            world.tick(wall, [random_event(rng, wall) for _ in range(rng.randrange(3))])
            if rng.random() < 0.05:
                world.restart()
        start = evaluate.start(world.store, RULES)
        assert start == int(world.store.meta_get("pruned_before")) + RULES.window
        lived = stored_verdicts(world.store, start)
        assert evaluate.replay(world.store, RULES) == lived, f"seed {seed}"
        compared += len(lived)
        world.close()
    assert compared > 100


@pytest.mark.parametrize("window", [90_000, 7 * DAY, 14 * DAY, 30 * DAY])
def test_a_record_of_which_nothing_was_deleted_is_judged_from_its_beginning(folder, window):
    """Every prune notes its cutoff, also one that finds nothing to delete. The first month is when the rules are tuned:
    a long window must not cut off the day that breaks the bar, and no page may say that events were deleted."""
    world = World(folder, at(0, 12) - 60)
    for t in range(at(0, 12), at(28), 6 * HOUR):
        guests = [signin(t, f"guest{n}", "198.51.100.4") for n in range(5)] if t == at(8, 12) else []
        world.tick(t, [signin(t)] + guests)
    assert at(-3) <= int(world.store.meta_get("pruned_before")) < world.store.started()
    world.close()
    now = at(27, 18, 1)
    text, met = reports.evaluation(folder, rules.parse(rules_text(window=window).encode()), None, now)
    assert not met and unfolded(text)[:2] == [
        f"the bar is not met: 5 would alert on {day_text(at(8))} (at most 3 a day); 25 days judged, 1 with verdicts",
        f"replayed from {day_text(at(0))} 12:00 UTC, when the record began"]
    for page in (text, reports.status(folder, now), report(folder, 0, now), report(folder, 1, now)):
        assert "deleted" not in page


def test_only_a_cutoff_later_than_the_beginning_has_deleted_something(folder):
    now = at(50)
    with opened(folder) as st:
        assert evaluate.kept(st, now) is None
        st.add_event(signin(at(3, 9)))
        st.touch("signin:alice@(local)", "signin", at(3, 9))
        for cutoff, left, start in ((None, None, at(3, 9)), (at(1), None, at(3, 9)), (at(3, 9), None, at(3, 9)),
                                    (at(3, 9) + 1, Kept(at(3, 9) + 1, False), at(3, 9) + 1 + 90_000)):
            if cutoff is not None:
                st.meta_set("pruned_before", str(cutoff))
            assert evaluate.kept(st, now) == left and evaluate.kept(st) == left
            assert evaluate.earliest(st, RULES, None, now) == start


def test_which_prune_a_cutoff_is_from_is_told_by_the_second(folder):
    """One by the right clock, at this very moment, leaves a cutoff of thirty days ago. A younger one is of a clock that
    ran ahead, and leaves another start only where events from before it are in the record, or while it lies ahead."""
    with opened(folder) as st:
        st.touch("signin:alice@(local)", "signin", at(3))              # its event is deleted
        st.meta_set("pruned_before", str(at(5)))
        st.add_event(signin(at(5)))
        assert evaluate.kept(st, at(5) - 1) == Kept(at(5), True)
        assert evaluate.kept(st, at(5)) == evaluate.kept(st, at(35) - 1) == Kept(at(5), False)
        st.add_event(signin(at(4)))
        assert evaluate.kept(st, at(5)) == evaluate.kept(st, at(35) - 1) == Kept(at(4), True)
        assert evaluate.kept(st, at(35)) == evaluate.kept(st) == Kept(at(5), False)


def ordinary(day):
    """What the days of a pruned record hold: two events, and on day 0 a startup item, whose newest event is kept."""
    t = at(day, 9)
    return [signin(t), exec_start(t, code(day + 1))] + [startup_item(t)] * (day == 0)


RIGHT = at(9, 16, 15) + 10
PRUNED_AHEAD = f"the record was pruned while the clock was set ahead; it is whole from {day_text(RIGHT)} 16:15 UTC"


def rebooted(world):
    """The same record after the Mac was started again: no clock tells how long it was off, or whether one was set."""
    world.close()
    return World(world.folder, world.wall, world.rules)


def started_ahead(folder, ahead):
    """Ten ordinary days. On the last one the Mac is started again, under a clock that runs `ahead`, and after ten
    minutes the cell prunes by that clock: everything is older. At RIGHT the clock is put right."""
    world = World(folder, at(0, 9))
    for day in range(10):
        world.tick(at(day, 9), ordinary(day))
    world = rebooted(world)
    wrong = at(9, 16) + ahead
    world.tick(wrong, [signin(wrong)])
    world.idle(wrong + 100, wrong + 900)
    world.tick(RIGHT, [signin(RIGHT)], set_by=-ahead)
    return world


@pytest.mark.parametrize("ahead", [40 * DAY, 400 * DAY])
def test_a_record_pruned_under_a_clock_set_ahead_is_whole_from_the_first_event_kept(folder, ahead):
    world = started_ahead(folder, ahead)
    for day in (10, 11, 12):
        world.tick(at(day, 9), ordinary(day))
    now, st = at(12, 9, 5), world.store
    assert int(st.meta_get("pruned_before")) > now and st.first_ts() == at(0, 9)       # the startup item's row
    assert evaluate.kept(st, now) == Kept(RIGHT, True)
    assert evaluate.start(st, RULES, None, now) == RIGHT + RULES.window
    assert evaluate.replay(st, RULES, None, now) == stored_verdicts(st, RIGHT + RULES.window)
    world.close()
    assert head(report(folder, 0, now))[1:3] == ["events of that day are deleted; 1 about a startup item is kept",
                                                 PRUNED_AHEAD]
    assert head(report(folder, 5, now))[1:3] == ["events of that day are deleted", PRUNED_AHEAD]
    assert head(report(folder, 9, now))[1:3] == ["events of that day before 16:15 are deleted", PRUNED_AHEAD]
    for day in (10, 11, 12):
        text = report(folder, day, now)
        assert "deleted" not in text and "pruned" not in text
    assert f"  {PRUNED_AHEAD}" in unfolded(reports.status(folder, now))
    text, _ = reports.evaluation(folder, RULES, None, now)
    assert unfolded(text)[1] == f"replayed from {day_text(at(10))} 17:15 UTC; {PRUNED_AHEAD}"


def test_a_row_that_is_only_looked_at_is_not_counted_as_missing(folder):
    """To find the first event that such a prune left, every page looks at the whole record. A row of day 11 that cannot
    be read is missing on that day's page, and nowhere twice."""
    world = started_ahead(folder, 400 * DAY)
    for day in (10, 11, 12):
        world.tick(at(day, 9), ordinary(day))
    world.store._conn.execute("UPDATE events SET attrs = '{' WHERE kind = 'signin' AND ts = ?", (at(11, 9),))
    world.close()
    now, said = at(12, 9, 5), "rows of the record that could not be read: 1 (they are missing here)"
    assert [said in head(report(folder, day, now)) for day in (10, 11, 12)] == [False, True, False]
    assert "could not be read" not in reports.status(folder, now)      # it reads no row of that day
    assert said in unfolded(reports.evaluation(folder, RULES, None, now)[0])


def test_nothing_is_judged_before_the_first_window_after_such_a_prune(folder):
    """The record holds events stamped after the start: by the clock that ran ahead."""
    world = started_ahead(folder, 400 * DAY)
    world.tick(at(10, 9), ordinary(10))
    start, st = RIGHT + RULES.window, world.store
    assert any(event.ts > start for event in st.events())
    assert evaluate.start(st, RULES, None, start - 1) is None and evaluate.start(st, RULES, None, start) == start
    assert evaluate.run(st, RULES, None, start - 1) == evaluate.Outcome(None, [], (0, 0), 0)
    # From the start on only such an event is there: its day has not come, so no day was judged and the bar is not met.
    assert evaluate.judged(st, RULES, None, start) == evaluate.judged(st, RULES, None, at(409) - 1) == (0, 0)
    assert evaluate.judged(st, RULES, None, at(409)) == evaluate.judged(st, RULES) == (1, 0)
    world.close()
    text, met = reports.evaluation(folder, RULES, None, start)
    assert not met and unfolded(text)[0].startswith("the bar cannot be judged yet: ")
    text, met = reports.evaluation(folder, RULES, None, at(10, 9, 5))
    assert not met and unfolded(text)[0].startswith("the bar cannot be judged yet: ")
    assert unfolded(text)[1:] == [
        f"nothing can be judged yet: a replay can start at {day_text(at(10))} 17:15 UTC at the earliest",
        f"{PRUNED_AHEAD}, and these rules look back 25 h 0 min"]


def test_a_day_is_called_deleted_only_where_an_event_of_it_can_be_missing(folder):
    """The cutoff lies ahead for ten days, then for a month behind, with the events since day 9 in the record all the
    time, until the prunes of the right clock pass it. Whatever a page says of a day is held against what is there."""
    world, fed = started_ahead(folder, 40 * DAY), {**dict.fromkeys(range(75), 2), 9: 3, 9 + 40: 3}
    called = set()
    for today in range(10, 75):
        world.tick(at(today, 9), ordinary(today))
        if today not in (13, 21, 30, 43, 55, 74):
            continue
        with contextlib.closing(Store.open_readonly(folder)) as st:
            there = [(event.ts - D0) // DAY for event in st.events(kinds=("signin", "exec_start"))]
            cutoff = int(st.meta_get("pruned_before"))
        called.add((cutoff > at(today, 9), cutoff > at(today - RETAIN_DAYS, 9)))
        for day in range(today + 1):
            top = head(report(folder, day, at(today, 9, 1)))
            said = [line for line in top if "deleted" in line]
            assert len(said) <= 1, (today, day)
            if not said:
                assert there.count(day) == fed[day], (today, day)
            elif " before " not in said[0]:
                assert there.count(day) == 0, (today, day, said)
    world.close()
    assert called == {(True, True), (False, True), (False, False)}     # each of the three times was looked at


def test_a_record_with_only_startup_items_left_is_whole_from_the_cutoff(folder):
    with opened(folder) as st:
        st.touch("signin:alice@(local)", "signin", at(0, 8))           # its events are deleted
        st.add_event(startup_item(at(0, 9)))
        st.add_event(pace(at(0, 10), 2))                               # and this a prune keeps in the same way
        st.meta_set("pruned_before", str(at(30)))                      # by a clock that ran ahead
        assert evaluate.kept(st, at(2)) == Kept(at(30), True)
        assert evaluate.start(st, RULES, None, at(2)) is None
        # A moment under a clock of 2001 is no event that the record is whole from.
        st.add_event(Event(978_307_200, "clock_back", "observer", {"from": at(2), "to": 978_307_200}))
        st.add_event(signin(at(2, 9)))
        assert evaluate.kept(st, at(3)) == Kept(at(2, 9), True)


def test_a_record_that_began_under_a_clock_set_ahead_has_lost_nothing(folder):
    """All it held at the prune was stamped by that clock, and so was not old. Its first event by the right one is
    there."""
    world = World(folder, at(365, 9))
    world.tick(at(365, 9), [signin(at(365, 9))])
    world.idle(at(365, 9), at(365, 9, 15))
    world.tick(at(0, 9), [signin(at(0, 9))], set_by=-365 * DAY)
    world.tick(at(1, 9), [signin(at(1, 9))])
    now = at(1, 9, 1)
    assert int(world.store.meta_get("pruned_before")) > now and evaluate.kept(world.store, now) is None
    world.close()
    assert "deleted" not in report(folder, 0, now) + report(folder, 1, now) + reports.status(folder, now)


def test_a_record_that_such_a_prune_left_whole_has_lost_nothing(folder):
    """A prune keeps what the next start needs, by whatever clock it runs, and a record of some hours is no more than
    that. Its first event is still there."""
    world = World(folder, at(0, 9))
    for hour in (9, 12, 15):
        world.tick(at(0, hour), [signin(at(0, hour))])
    world = rebooted(world)
    world.idle(at(400, 16), at(400, 16, 15))
    world.tick(at(0, 16, 16), [signin(at(0, 16, 16))], set_by=-400 * DAY)
    now = at(0, 16, 17)
    assert int(world.store.meta_get("pruned_before")) > now and evaluate.kept(world.store, now) is None
    assert evaluate.start(world.store, RULES, None, now) == at(0, 9)
    world.close()
    assert "deleted" not in report(folder, 0, now) + reports.status(folder, now)


def test_after_such_a_prune_a_replay_gives_what_was_lived(tmp_path):
    """What the clock stamped while it ran ahead was stored before the window that the replay starts with. An engine
    that is given it after that window has lost all evidence of the window."""
    compared = 0
    for seed in range(12):
        rng = random.Random(seed)
        world = World(tmp_path / f"r{seed}", at(0, rng.randrange(24)))

        def live(world, until, rng=rng):
            while world.wall < until:
                wall = world.wall + rng.choice((60, 600, 3600, 7200, 20_000, 40_000))
                world.tick(wall, [random_event(rng, wall) for _ in range(rng.randrange(4))])

        live(world, at(rng.randrange(4, 12)))
        ahead, right = rng.choice((35, 60, 400)) * DAY, world.wall + rng.randrange(600, 40_000)
        world = rebooted(world)
        for wall in range(right + ahead, right + ahead + 1200, 100):
            world.tick(wall, [random_event(rng, wall) for _ in range(rng.randrange(3))])
        world.tick(right + 1210, [random_event(rng, right + 1210)], set_by=-ahead)
        live(world, world.wall + rng.choice((3, 5, 12, 20)) * DAY)
        assert evaluate.kept(world.store, world.wall).ahead
        lived = stored_verdicts(world.store, evaluate.start(world.store, RULES, None, world.wall))
        assert evaluate.replay(world.store, RULES, None, world.wall) == lived, f"seed {seed}"
        compared += len(lived)
        world.close()
    assert compared > 50


@pytest.mark.parametrize("value", ["'soon'", "''", "'1e9'", "CAST(x'ff' AS TEXT)"])
def test_a_cutoff_that_cannot_be_read_is_no_absent_one(folder, value):
    """Without it the replay would start among the rows a prune kept, and judge days that the record no longer holds."""
    build(folder, five_days())
    conn = sqlite3.connect(folder / "sense.db")
    conn.execute(f"UPDATE meta SET value = {value} WHERE key = 'pruned_before'")
    conn.commit()
    conn.close()
    with opened(folder) as st, pytest.raises(ValueError):
        evaluate.start(st, RULES)
    with pytest.raises(reports.Unreadable, match="a value in it is damaged"):
        reports.evaluation(folder, RULES, None)


# --- the baseline ----------------------------------------------------------------------------------------------------

def test_the_baseline_is_the_records_first_three_utc_days():
    began = at(0, 23, 59)
    assert [evaluate.baseline_day(began, at(n)) for n in range(6)] == [1, 2, 3, None, None, None]
    assert evaluate.baseline_day(began, at(3) - 1) == 3
    assert evaluate.baseline_day(began, at(-4)) == 1                   # before the first day there is nothing to judge


def test_the_baseline_does_not_move_when_old_events_are_deleted(folder):
    """No startup row is kept here, so the first event left is on day 10. Day 12 has five alerting sign-ins."""
    world = World(folder, at(0, 9) - 60)
    for day in range(41):
        t = at(day, 9)
        guests = [signin(t, f"guest{n}", f"198.51.100.{n}") for n in range(5)] if day == 12 else []
        world.tick(t, [signin(t)] + guests)
    assert world.store.first_ts() == at(10, 9) and world.store.started() == at(0, 9)
    assert evaluate.judged(world.store, RULES) == (29, 1)              # days 12 to 40: the replay starts on day 11
    world.close()
    text, met = reports.evaluation(folder, RULES, None)
    assert not met and "baseline" not in text
    assert unfolded(text)[0].startswith(f"the bar is not met: 5 would alert on {day_text(at(12))} (at most 3 a day)")
    assert not any("baseline" in line for line in report(folder, 12).splitlines())
    baseline, = [line for line in reports.status(folder, at(40, 10)).splitlines() if line.startswith("baseline")]
    assert baseline == f"baseline: over; it was the first 3 days from {day_text(at(0))} (UTC)"


# --- summary and the bar ---------------------------------------------------------------------------------------------

def v(ts, subject, verdict="would_alert"):
    return Verdict(ts, subject, 70, verdict, ("new_code",))


def test_summary_marks_the_first_three_days_as_baseline():
    began = at(0, 23)                                                  # late on day 0: that is still the first day
    verdicts = [v(at(n, 0, 1), f"signin:u{n}@198.51.100.{n}") for n in range(5)]
    verdicts += [v(at(3, 0, 2), TOOL), v(at(3, 0, 3), TOOL),          # twice on one day: one subject
                 v(at(3, 0, 4), TOOL, "would_act"), v(at(3, 0, 5), JOB)]
    days = evaluate.summary(verdicts, began)
    assert days == evaluate.summary(verdicts[::-1], began)             # by day, in whatever order the verdicts came
    assert [d.day for d in days] == [day_text(at(n)) for n in range(5)]
    assert [d.baseline for d in days] == [True] * BASELINE_DAYS + [False, False]
    assert dict(days[3].alerts) == {"signin": 1, "program": 1, "script": 1}
    assert dict(days[3].acts) == {"program": 1} and days[3].acting == frozenset({TOOL})
    assert dict(days[0].alerts) == {"signin": 1} and dict(days[0].acts) == {} and days[0].acting == frozenset()


def test_summary_counts_the_baseline_from_the_records_start_not_from_its_first_verdict():
    days = evaluate.summary([v(at(2, 1), TOOL), v(at(3, 1), TOOL)], at(0, 9))          # two quiet days came before
    assert [d.baseline for d in days] == [True, False]


def test_judged_counts_the_watched_days_after_the_baseline(folder):
    """Days 0 to 2 are the baseline; the observer was down on days 5 and 6; days 4 and 8 have an alert."""
    world = World(folder, at(0, 9) - 60)
    for day in (0, 1, 2, 3, 4, 7, 8):
        world.tick(at(day, 9), [signin(at(day, 9)), exec_start(at(day, 9), SHELL, cls="platform", location="system")]
                   + [signin(at(day, 9), f"guest{day}", "198.51.100.4")] * (day in (0, 1, 4, 8)))
    st = world.store
    assert evaluate.judged(st, RULES) == (4, 2)                        # days 3, 4, 7 and 8
    assert evaluate.judged(st, RULES, at(-30)) == (4, 2)
    assert evaluate.judged(st, RULES, at(4)) == (3, 2) and evaluate.judged(st, RULES, at(5)) == (2, 1)
    assert evaluate.judged(st, RULES, at(9)) == (0, 0)
    gone = rules.parse(rules_text(new_signin_source=0).encode())
    assert evaluate.judged(st, gone) == (4, 0)                         # the rules in hand, not the stored verdicts
    acting = rules.parse(rules_text(alert_at=1, act_at=70, new_signin_source=80).encode())
    assert evaluate.judged(st, acting, at(4)) == (3, 2)                # one that would act alerts too
    world.close()


def test_nothing_is_judged_in_an_empty_or_a_young_record(folder):
    with opened(folder) as st:
        assert evaluate.judged(st, RULES) == (0, 0)
        st.add_event(failure(at(0)))                                   # an event, and no entity yet
        assert st.started() is None and evaluate.judged(st, RULES) == (0, 0)
    world = World(folder, at(0, 9))
    for day in range(3):
        world.tick(at(day, 10), [signin(at(day, 10), f"guest{day}", "198.51.100.4")])
    assert evaluate.judged(world.store, RULES) == (0, 0)
    world.tick(at(3, 10), [exec_start(at(3, 10), SHELL, cls="platform", location="system")])
    assert evaluate.judged(world.store, RULES) == (1, 0)
    world.close()


def test_a_day_on_which_no_organ_saw_anything_is_not_judged(folder):
    """Every organ fails for a week, and the Mac sleeps at night: failures and gaps are events, and no sign of quiet."""
    world = World(folder, at(0, 9))
    for day in range(8):
        world.tick(at(day, 9), [failure(at(day, 9), organ) for organ in ("executions", "connections", "startup")]
                   + [pace(at(day, 9), 1 + day % 2)])
    text, met = reports.evaluation(folder, RULES, None, world.wall)
    assert not met and unfolded(text)[0] == (
        "the bar cannot be judged yet: the replay holds no day to judge after the record's first 3")
    world.tick(at(8, 9), [failure(at(8, 9)),
                          Event(at(8, 9), "exec_end", SHELL, {"exec": "7.7.1", "while_down": False})])
    assert evaluate.judged(world.store, RULES, None, world.wall) == (1, 0)
    world.close()


def day(n, alerts=0, acting=(), baseline=False):
    return evaluate.DaySummary(day_text(at(n)), baseline, {"program": alerts} if alerts else {},
                               {"program": len(acting)} if acting else {}, frozenset(acting))


def test_meets_bar():
    seen = (27, 2)
    ok, why = evaluate.meets_bar([day(0, 9, "abc", True), day(1, 9, (), True), day(2, 2, "ab", True), day(3, 3),
                                  day(4, 3, "a")], seen)
    assert (ok, why) == (True, "is met: 27 days judged, 2 with verdicts")
    ok, why = evaluate.meets_bar([day(3, 3), day(4, 4), day(5, 5)], seen)
    assert (ok, why) == (False, f"is not met: 4 would alert on {day_text(at(4))} (at most 3 a day); 27 days judged, 2"
                                " with verdicts")
    ok, why = evaluate.meets_bar([day(3, 1, "a"), day(9, 1, "b")], seen)                 # six days apart: one week
    assert (ok, why) == (False, f"is not met: 2 would act from {day_text(at(3))} to {day_text(at(9))} (at most 1 a"
                                " week); 27 days judged, 2 with verdicts")
    assert evaluate.meets_bar([day(3, 1, "a"), day(10, 1, "b")], seen)[0]                # seven days apart: two weeks
    assert day_text(at(4)) in evaluate.meets_bar([day(5, 5), day(4, 4)], seen)[1]        # the first day that breaks it
    ok, why = evaluate.meets_bar([day(3, 2, "ab")], seen)
    assert not ok and day_text(at(3)) in why
    assert evaluate.meets_bar([day(3, 1), day(5, 1, "a"), day(6, 1, "b")], seen)[1].startswith(
        f"is not met: 2 would act from {day_text(at(5))}")
    assert evaluate.meets_bar([], (1, 0)) == (True, "is met: 1 day judged, 0 with verdicts")


def test_one_program_that_acts_on_every_day_of_a_week_is_one_acting_subject():
    assert evaluate.meets_bar([day(n, 1, "a") for n in range(3, 10)], (7, 7))[0]


def test_nothing_is_claimed_when_nothing_was_judged():
    for days in ([], [day(0, 9, "abc", True)]):
        ok, why = evaluate.meets_bar(days, (0, 0))
        assert not ok and why.startswith("cannot be judged yet: ")


# --- eval ------------------------------------------------------------------------------------------------------------

def test_eval_says_the_bar_then_the_range_then_the_table(folder):
    """Days 0 and 1 are baseline; day 4 has two alerting subjects, and one of them acts: launchd starts it."""
    path = "/Users/someone/Downloads/implant"
    world = World(folder, at(0, 9) - 60)
    world.tick(at(0, 9), [signin(at(0, 9))])
    world.tick(at(1, 9), [signin(at(1, 9), f"guest{n}", "198.51.100.4") for n in range(3)])
    world.tick(at(3, 9), [signin(at(3, 9))])
    world.tick(at(4, 9), [exec_start(at(4, 9), TOOL, path=path, launchd_child=True), connection(at(4, 9), TOOL),
                          startup_item(at(4, 9), program=path), signin(at(4, 9), "bob", "198.51.100.5", "ttys001")])
    world.close()
    text, met = reports.evaluation(folder, RULES, None)
    lines = unfolded(text)
    assert met and lines[0] == "the bar is met: 2 days judged, 1 with verdicts"
    assert lines[1] == f"replayed from {day_text(at(0))} 09:00 UTC, when the record began"
    assert lines[2] == f"days with verdicts under rules {RULES.id[:16]}: 3 (quiet days are not listed)"
    assert lines[3] == ""
    assert lines[4].split() == "day (UTC) would alert of them would act by kind (would alert/act)".split()
    assert lines[5].split() == [day_text(at(0)), "1", "0", "(baseline)", "signin", "1/0"]
    assert lines[6].split() == [day_text(at(1)), "3", "0", "(baseline)", "signin", "3/0"]
    assert lines[7].split() == [day_text(at(4)), "2", "1", "program", "1/1,", "signin", "1/0"]
    assert text.count("(baseline)") == 4 and lines[8] == ""
    assert lines[9] == f"{day_text(at(0))}: 1 would alert, 0 of them would act (baseline)"
    assert lines[-3:] == [
        f"{day_text(at(4))}: 2 would alert, 1 of them would act",
        f'  09:00  would act    code aaaaaaaaaaaaaaaa at "{path}", score 110: new_code, new_destination,'
        " started_by_startup, user_writable_start",
        '  09:00  would alert  sign-in of "bob" from "198.51.100.5", score 70: new_signin_source']


def test_eval_from_a_date_says_so_and_counts_the_baseline_from_the_records_start(folder):
    world = World(folder, at(0, 9) - 60)
    for n in range(6):
        world.tick(at(n, 9), [signin(at(n, 9), f"guest{n}", "198.51.100.4")])
    world.close()
    text, met = reports.evaluation(folder, RULES, at(4, 1))
    assert met and unfolded(text)[:2] == ["the bar is met: 2 days judged, 2 with verdicts",
                                          f"replayed from {day_text(at(4))} 01:00 UTC"]
    assert "baseline" not in text and day_text(at(3)) not in text
    text, _ = reports.evaluation(folder, RULES, at(-60))               # the same moment as without a date
    assert text == reports.evaluation(folder, RULES, None)[0]
    assert unfolded(text)[1] == f"replayed from {day_text(at(0))} 09:00 UTC, when the record began"


def test_eval_lists_every_subject_behind_a_count(folder):
    world = World(folder, at(0, 9) - 60)
    world.tick(at(0, 9), [signin(at(0, 9))])
    world.tick(at(5, 9), [signin(at(5, 9), f"guest{n:02d}", "198.51.100.4") for n in range(45)])
    world.close()
    text, met = reports.evaluation(folder, RULES, None)
    assert not met and "45 would alert, 0 of them would act" in text and "more" not in text
    assert sum("would alert  sign-in of" in line for line in unfolded(text)) == 45
    assert '"guest44"' in text


@pytest.mark.parametrize("name", ["one hour", "three days", "one quiet day of --days"])
def test_a_record_without_a_judged_day_does_not_meet_the_bar(folder, name):
    days, since = {"one hour": (1, None), "three days": (3, None), "one quiet day of --days": (4, at(4))}[name]
    world = World(folder, at(0, 9) - 60)
    for n in range(days):
        world.tick(at(n, 9), [signin(at(n, 9), f"guest{n}{k}", "198.51.100.4") for k in range(9)])
    world.close()
    text, met = reports.evaluation(folder, RULES, since)
    assert not met and text.startswith("the bar cannot be judged yet: ")
    second = unfolded(text)[1]
    assert second == (f"nothing to replay: the record holds no event from {day_text(at(4))} 00:00 UTC on" if since
                      else f"replayed from {day_text(at(0))} 09:00 UTC, when the record began")


def test_a_rule_file_whose_window_is_as_long_as_the_record_judges_nothing(folder):
    with opened(folder) as st:
        for n in range(40):
            st.add_event(signin(at(n, 1)))
            st.touch("signin:alice@(local)", "signin", at(n, 1))
        st.prune(at(40))
    text, met = reports.evaluation(folder, rules.parse(rules_text(window=30 * DAY).encode()), None)
    assert not met and text.startswith("the bar cannot be judged yet: ")
    assert unfolded(text)[1:] == [
        f"nothing to replay: the record holds no event from {day_text(at(40))} 00:00 UTC on",
        f"events before {day_text(at(10))} 00:00 UTC are deleted after 30 days, and these rules look back 30 days"]


def test_eval_without_a_record_or_an_event_claims_nothing(folder):
    text, met = reports.evaluation(folder, RULES, None)
    assert not met and text.startswith("the bar cannot be judged yet: ") and "no record yet" in text
    assert not folder.exists()
    with opened(folder):
        pass
    text, met = reports.evaluation(folder, RULES, None)
    assert not met and text.startswith("the bar cannot be judged yet: ") and "holds no event yet" in text


def test_rows_that_cannot_be_read_are_counted_in_every_command(folder):
    build(folder, five_days())
    conn = sqlite3.connect(folder / "sense.db")
    conn.execute("UPDATE events SET attrs = 'not json' WHERE kind = 'signin' AND ts IN (?, ?)", (at(0, 1), at(4, 2)))
    conn.commit()
    conn.close()
    said = "rows of the record that could not be read: {} (they are missing here)"
    assert "could not be read" not in reports.status(folder, at(6))    # of the last hour none is, and it reads no other
    assert said.format(1) in unfolded(reports.status(folder, at(4, 2, 59)))
    assert said.format(1) in head(report(folder, 4)) and "could not be read" not in report(folder, 5)
    assert said.format(2) in unfolded(reports.evaluation(folder, RULES, None)[0])             # each is counted once
    assert unfolded(reports.evaluation(folder, RULES, at(5, 2))[0])[1:] == [
        f"nothing to replay: the record holds no event from {day_text(at(5))} 02:00 UTC on"]
    with opened(folder) as st:
        st._conn.execute("INSERT INTO events(ts, kind, subject, attrs) VALUES (?, 'signin', 'signin:x@y', '{')",
                         (at(5, 3),))
    assert unfolded(reports.evaluation(folder, RULES, at(5, 2))[0])[2:] == [said.format(1)]


# --- status ----------------------------------------------------------------------------------------------------------

def test_status_without_a_store_says_so(tmp_path):
    folder = tmp_path / "home" / "sense"
    assert reports.status(folder, D0).startswith("no record yet: gate sense has not run here")
    assert not (tmp_path / "home").exists()
    folder.mkdir(parents=True)
    assert "no record yet" in reports.status(folder, D0) and "no record yet" in report(folder, 0)
    assert list(folder.iterdir()) == []


def test_status_shows_tick_count_gaps_reset_and_stretch(folder, monkeypatch):
    monkeypatch.setattr(reports, "_system_count", lambda: 412)
    now = at(5, 1) + 4
    with contextlib.closing(build(folder, five_days(), keep_open=True)) as st:
        for key, value in {"last_count": "380", "stretch": "4", "reset_at": at(0, 1), "cost_permille": "102",
                           "cost_at": at(5, 0, 55), "rules_error": "rules are not valid JSON"}.items():
            st.meta_set(key, str(value))
        size = st.size_bytes()
        events = sum(1 for _ in st.events())
    lines = unfolded(reports.status(folder, now))
    assert lines[0] == f"observer: running, last tick noted 4 s ago ({day_text(at(5))} 01:00 UTC)"
    assert lines[1] == "today (UTC): 1 would alert, 0 of them would act"
    assert 'rules: your rules.json could not be used: "rules are not valid JSON"' in lines
    assert f"reset: a broken record was moved aside at {day_text(at(0))} 01:00 UTC and this one begun" in lines
    assert (f"record: {events} events and 5 verdicts kept, {size:,} bytes; it began"
            f" {day_text(at(0))} 01:00 UTC") in lines
    assert "processes at the last look: 380 (the system lists 412 now)" in lines
    assert (f"gaps: 1 in the record; the latest from {day_text(at(0))} 01:00 to {day_text(at(5))} 01:00 UTC (5 days),"
            " with 2 short looks between") in lines
    assert "the clock stepped back: 1 time, by 60 min at most" in lines
    assert "cost: polling slowed ×4; last measured 10.2%, budget 2% of one core (measured at 00:55 UTC)" in lines
    assert not any("prun" in line or "deleted" in line or "clock was set" in line for line in lines)
    with opened(folder) as st:
        st.meta_set("rules_error", "")
    assert not any(line.startswith("rules") for line in unfolded(reports.status(folder, now)))


def test_status_counts_every_row_and_reads_few(folder, monkeypatch):
    """A record of a month can hold millions of events. The owner asks whether the cell runs: only what the observer
    says of itself and the events of the last hour are read; all others are counted, also one that cannot be read."""
    with opened(folder) as st:
        with st.transaction():
            for n in range(3000):
                st.add_event(exec_start(at(1) + 100 * n, SHELL))
            for n in range(5):
                st.add_event(Event(at(2, n), "gap", "observer", {"from": at(2, n) - 600, "to": at(2, n)}))
            st.add_event(failure(at(1) + 100 * 2999, "startup"))
            for n in range(40):
                st.add_verdict(at(1, n), TOOL, 80, "would_alert", ["new_code"], RULES.id)
        st._conn.execute("UPDATE events SET attrs = '{' WHERE id = 7")
        now = at(1) + 100 * 2999
        read = 36 + 1 + 1                                             # an hour of starts, the first and the last second
    held = events_held(monkeypatch)
    lines = unfolded(reports.status(folder, now))
    assert held.ever == 5 + read
    assert any(line.startswith("record: 3006 events and 40 verdicts kept, ") for line in lines)
    assert "organs whose newest event of the last hour is a failure: 1" in lines
    assert any(line.startswith("gaps: 5 in the record") for line in lines)
    assert not any("could not be read" in line for line in lines)


def test_status_says_running_for_two_minutes_after_the_last_tick(folder):
    build(folder, five_days())
    last = at(5, 1)

    def first(now):
        return reports.status(folder, now).splitlines()[0]

    assert first(last) == f"observer: running, last tick noted 0 s ago ({day_text(at(5))} 01:00 UTC)"
    assert first(last + 120).startswith("observer: running, last tick noted 2 min ago")
    assert first(last + 121).startswith("observer: not running, last tick noted 2 min ago")
    assert first(last + 3 * DAY) == f"observer: not running, last tick noted 3 days ago ({day_text(at(5))} 01:00 UTC)"
    assert first(last - 3600) == (f"observer: last tick noted {day_text(at(5))} 01:00 UTC, 60 min ahead of this clock")


@pytest.mark.parametrize("value", ["'abc'", "''", "'12.5'", "'1_000'", "CAST(x'ff' AS TEXT)"])
def test_a_last_tick_that_cannot_be_read_is_said_as_such(folder, value):
    build(folder, five_days())
    conn = sqlite3.connect(folder / "sense.db")
    conn.execute(f"UPDATE meta SET value = {value} WHERE key = 'last_tick'")
    conn.commit()
    conn.close()
    assert reports.status(folder, at(5, 2)).splitlines()[0] == "observer: the time of its last tick cannot be read"
    top = head(report(folder, 5))
    assert top[1] == "the time of the observer's last tick cannot be read: that day may not be watched to its end"
    with opened(folder) as st:
        st._conn.execute("DELETE FROM meta WHERE key = 'last_tick'")
    assert reports.status(folder, at(5, 2)).splitlines()[0] == "observer: has not ticked yet"


def test_status_counts_only_todays_verdicts_as_todays(folder):
    build(folder, five_days())
    for now, count in ((at(4, 23), 2), (at(5, 0, 1), 1), (at(6, 0, 1), 0), (at(3, 1), 0), (at(0, 2), 2)):
        assert reports.status(folder, now).splitlines()[1] == f"today (UTC): {count} would alert, 0 of them would act"


def test_status_takes_the_latest_gap_by_stored_order(folder):
    """After one tick stamped a year ahead, its gap is not the latest one for a year."""
    with opened(folder) as st:
        st.add_event(signin(at(0)))
        for start, end in ((at(0), at(365)), (at(1), at(2, 1))):
            st.add_event(Event(end, "gap", "observer", {"from": start, "to": end}))
    gaps, = [line for line in unfolded(reports.status(folder, at(3))) if line.startswith("gaps")]
    assert gaps == (f"gaps: 2 in the record; the latest from {day_text(at(1))} 00:00 to {day_text(at(2))} 01:00 UTC"
                    " (25 h 0 min)")


def test_status_says_when_the_clock_was_set_ahead_and_what_the_prune_does(folder):
    """The prune leaves the step out of its count for thirty days: nothing is kept longer than that, and nothing goes
    before its time."""
    world = World(folder, at(0, 9) - 60)
    world.tick(at(0, 9), [signin(at(0, 9))])
    world.tick(at(30, 9) + 10, set_by=30 * DAY)

    def said(days, start, end, count):
        return (f"the clock was set {days} days ahead: from {day_text(at(start))} 09:00 to {day_text(at(end))} 09:00"
                f" UTC; the prune leaves {count} days out of its count, so no event is deleted before its 30 days")

    lines = unfolded(reports.status(folder, world.wall + 5))
    assert said(30, 0, 30, 30) in lines and "gaps: none in the record" in lines
    world.tick(at(45, 9) + 20, set_by=15 * DAY)                        # once more: the last one is told, the sum counts
    assert said(15, 30, 45, 45) in unfolded(reports.status(folder, world.wall + 5))
    world.close()
    world = World(folder, world.wall)
    world.tick(at(0, 9) + 60)                                          # put right
    world.close()
    lines = unfolded(reports.status(folder, world.wall + 5))
    assert not any("ahead" in line for line in lines)
    assert "the clock stepped back: 1 time, by 45 days at most" in lines


def test_status_tells_the_largest_step_back(folder):
    with opened(folder) as st:
        for hour, by in ((10, 300), (12, 7200), (14, 600)):
            st.add_event(Event(at(3, hour), "clock_back", "observer", {"from": at(3, hour) + by, "to": at(3, hour)}))
    said = "the clock stepped back: 3 times, by 2 h 0 min at most"
    assert said in unfolded(reports.status(folder, at(3, 15))) and said in head(report(folder, 3))


def test_status_counts_the_gaps_that_a_step_back_left(folder):
    """The first gap is the one of a clock ten days ahead, put right half an hour after the look before it."""
    with opened(folder) as st:
        for event in (Event(at(13, 12), "gap", "observer", {"from": at(3, 12), "to": at(13, 12)}),
                      Event(at(3, 12, 30), "clock_back", "observer", {"from": at(13, 12), "to": at(3, 12, 30)})):
            st.add_event(event)
        assert (f"gaps: 1 in the record; the latest from {day_text(at(3))} 12:00 to {day_text(at(3))} 12:30 UTC"
                " (30 min)") in unfolded(reports.status(folder, at(4)))
        st.add_event(Event(at(3, 12, 1), "clock_back", "observer", {"from": at(3, 12, 31), "to": at(3, 12, 1)}))
    assert "gaps: none in the record" in unfolded(reports.status(folder, at(4)))


def test_the_systems_own_count_is_the_kernels(monkeypatch):
    """Every other test here replaces it."""
    monkeypatch.setattr(kernel, "list_pids", lambda: [1, 7, 9])
    assert system_count() == 3
    monkeypatch.setattr(kernel, "list_pids", list)
    assert system_count() is None


def test_status_prints_the_cost_as_measured(folder):
    build(folder, five_days())

    def cost(now, **meta):
        with opened(folder) as st:
            for key in ("cost_permille", "cost_at", "stretch"):
                st._conn.execute("DELETE FROM meta WHERE key = ?", (key,))
            for key, value in meta.items():
                st.meta_set(key, str(value))
        line, = [line for line in unfolded(reports.status(folder, now)) if line.startswith("cost")]
        return line

    now = at(5, 14, 30)
    assert cost(now) == cost(now, stretch=1) == "cost: not measured yet"
    assert cost(now, stretch=1, cost_permille=14, cost_at=at(5, 14, 5)) == \
        "cost: 1.4% of one core, measured at 14:05 UTC"
    assert cost(now, stretch=1, cost_permille=0, cost_at=at(4, 14, 5)) == \
        f"cost: 0.0% of one core, measured at {day_text(at(4))} 14:05 UTC"
    assert cost(now, stretch=4, cost_permille=102, cost_at=at(5, 14, 5)) == \
        "cost: polling slowed ×4; last measured 10.2%, budget 2% of one core (measured at 14:05 UTC)"
    assert cost(now, stretch=2) == "cost: polling slowed ×2; not measured yet"


def test_status_names_an_organ_whose_newest_event_of_the_last_hour_is_a_failure(folder):
    now = at(5, 12)
    with opened(folder) as st:
        for event in (failure(now - 3601, "self", "cannot list keys: io"),              # more than an hour ago
                      failure(now - 40, "signins", "last gave no answer"), signin(now - 60),     # stored later: over
                      failure(now - 30, "startup", "the folder could not be listed: io", scope="user-agent"),
                      signin(now - 50, "x"), failure(now - 3600, "connections"),       # stored later, stamped earlier
                      failure(now - 20, "executions", "the process list is empty or unreadable"),
                      Event(now - 10, "exec_end", SHELL, {"exec": "7.7.1", "while_down": False})):
            st.add_event(event)
    lines = unfolded(reports.status(folder, now))
    at_ = lines.index("organs whose newest event of the last hour is a failure: 2")
    assert lines[at_ + 1:at_ + 3] == ['  11:00 UTC  connections: "lsof gave no answer"',
                                      '  11:59 UTC  startup (user-agent): "the folder could not be listed: io"']
    assert not any("organs" in line for line in reports.status(folder, now + 3700).splitlines())


def test_every_kind_of_event_belongs_to_the_organ_that_sends_it(folder):
    """A failure followed by an ordinary event of the same organ is over, whichever organ it is."""
    now = at(5, 12)
    after = {"executions": exec_start(now, SHELL), "connections": connection(now), "startup": startup_item(now),
             "signins": signin(now), "self": gate_file(now)}

    def failing():
        said = [line for line in reports.status(folder, now).splitlines() if line.startswith("organs")]
        return int(said[0].rpartition(": ")[2]) if said else 0

    with opened(folder) as st:
        for organ in after:
            st.add_event(failure(now - 60, organ))
        counts = [failing()]
        for event in after.values():
            st.add_event(event)
            counts.append(failing())
    assert counts == [5, 4, 3, 2, 1, 0]


def test_status_lists_every_item_that_cannot_be_read(folder):
    digest = "ef" * 32
    with contextlib.closing(build(folder, five_days(), keep_open=True)) as st:
        items = {f"/Library/LaunchAgents/i{n:02d}.plist": "unreadable:guarded" for n in range(25)}
        st.snapshot_set("startup", {**items, "/Library/LaunchAgents/odd.plist": f"unreadable:not_a_plist:{digest}",
                                    "/Library/LaunchAgents/fine.plist": f"{digest}:{'0' * 16}"})
        st.snapshot_set("self", {"trust/root.json": "unreadable:io", "package": f"unreadable:link:{digest}",
                                 "config.toml": digest})
    text = reports.status(folder, at(6))
    lines = unfolded(text)
    start = lines.index("items that cannot be read: 28")
    assert len(lines) == start + 29                                    # the last thing said, and nothing left out
    assert lines[start + 1] == '  startup item "/Library/LaunchAgents/i00.plist": guarded'
    assert lines[start + 26:] == ['  startup item "/Library/LaunchAgents/odd.plist": not_a_plist',
                                  '  gate file "package": link', '  gate file "trust/root.json": io']
    assert digest[:16] not in text and "fine.plist" not in text and "config.toml" not in text


# --- the top of a day's report: what was not watched ------------------------------------------------------------------

def test_a_report_says_first_what_was_not_watched(folder):
    """The observer watched to noon of day 4, came back at 09:00 on day 7 and stopped for good an hour later."""
    world = World(folder, at(0, 8))
    for n in range(5):
        world.tick(at(n, 9), [signin(at(n, 9))])
    world.idle(at(4, 9), at(4, 12))
    world.restart()
    world.tick(at(7, 9), [signin(at(7, 9))])
    world.idle(at(7, 9), at(7, 10))
    world.close()
    now = at(10, 15)

    def top(day):
        lines = head(report(folder, day, now))
        assert lines[0] == (f"gate sense report for {day_text(at(day))} (UTC): {int(day == 0)} would alert, 0 of them"
                            " would act")
        return lines[1:]

    assert top(4)[:3] == ["gaps: 2", "  not watched from 00:00 to 09:00", "  not watched from 12:00 to 24:00"]
    for n in (5, 6):
        assert top(n)[:2] == ["gaps: 1", "  not watched from 00:00 to 24:00"]
    assert top(7)[:3] == ["not watched after 10:00", "gaps: 1", "  not watched from 00:00 to 09:00"]
    for n in (8, 9, 10):
        assert top(n)[0] == f"not watched that day; the observer last ran {day_text(at(7))} 10:00 UTC"
        assert "gap" not in "".join(top(n))
    assert top(11)[0] == "that day has not come yet" and "watched" not in "".join(top(11))
    assert top(-1)[0] == f"before the record began ({day_text(at(0))} 09:00 UTC)"
    assert top(0)[:3] == ["nothing is known of that day before 09:00: the record began then", "gaps: 1",
                          "  not watched from 09:00 to 24:00"]


def test_a_day_that_was_watched_and_quiet_has_none_of_these_lines(folder):
    world = World(folder, at(0, 9))
    world.tick(at(0, 9), [signin(at(0, 9))])
    world.idle(at(0, 9), at(3, 1))
    world.close()
    text = report(folder, 2)
    assert "watched" not in text and "gap" not in text and "before" not in text
    assert "events that day: 0" in head(text)


def test_a_report_of_today_says_until_when_it_was_watched(folder):
    world = World(folder, at(3, 9))
    world.tick(at(3, 9), [signin(at(3, 9))])
    world.idle(at(3, 9), at(5, 14, 5))
    world.close()
    line = head(report(folder, 5, at(5, 14, 5) + 20))[1]
    assert line == "not watched after 14:05 yet: the day is not over, and the observer runs"
    assert head(report(folder, 5, at(5, 14, 8)))[1] == "not watched after 14:05"          # it stopped


def test_a_report_takes_the_last_event_for_a_sign_of_life(folder):
    """`last_tick` is noted twice a minute at most: what was stored after it was seen all the same. And a clock set back
    over midnight leaves events on a day after the last tick."""
    with opened(folder) as st:
        for ts in (at(3), at(4, 10), at(4, 10, 3), at(5, 0, 5)):
            st.add_event(signin(ts))
            st.touch("signin:alice@(local)", "signin", ts)
        st.meta_set("last_tick", str(at(4, 10, 1)))
    assert head(report(folder, 4))[1] == "not watched after 10:03"
    assert head(report(folder, 5))[1] == "not watched after 00:05"
    assert head(report(folder, 6))[1] == f"not watched that day; the observer last ran {day_text(at(4))} 10:01 UTC"


def test_a_report_of_a_deleted_day_says_so(folder):
    world = World(folder, at(0, 9) - 60)
    world.tick(at(0, 9), [startup_item(at(0, 9))] + [exec_start(at(0, 9), code(n)) for n in range(7)])
    for n in range(1, 36):
        world.tick(at(n, 9), [signin(at(n, 9))])
    world.close()                                                      # the last cutoff: day 5, 09:00
    assert head(report(folder, 0, at(35, 10)))[1] == (
        "events of that day are deleted after 30 days; 1 about a startup item is kept")
    assert head(report(folder, 4, at(35, 10)))[1] == "events of that day are deleted after 30 days"
    assert head(report(folder, 5, at(35, 10)))[1] == "events of that day before 09:00 are deleted after 30 days"
    assert "deleted" not in report(folder, 6, at(35, 10))


def test_a_day_that_ends_at_the_cutoff_is_deleted_and_the_next_one_is_whole(folder):
    with opened(folder) as st:
        for n in range(40):
            st.add_event(signin(at(n, 1)))
            st.touch("signin:alice@(local)", "signin", at(n, 1))
        st.meta_set("last_tick", str(at(40)))
        st.prune(at(40))
    assert head(report(folder, 9, at(40)))[1] == "events of that day are deleted after 30 days"
    assert head(report(folder, 10, at(40)))[1] == "events that day: 1"
    with opened(folder) as st:
        st.meta_set("pruned_before", str(at(1)))                       # the day the record began, and no more
    top = head(report(folder, 0, at(40)))
    assert top[1] == "events of that day are deleted after 30 days" and "nothing is known" not in "".join(top)


def test_what_a_deleted_day_still_holds_is_said(folder):
    """A prune keeps the newest event of each startup item, and may keep others that the next start needs."""
    with opened(folder) as st:
        for n, hour in enumerate((1, 2, 3, 10)):
            st.add_event(startup_item(at(4, hour), f"/Library/{n}.plist"))
            st.touch(f"startup:/Library/{n}.plist", "startup", at(0))
        for cutoff, said in ((at(4, 9), "events of that day before 09:00 are deleted after 30 days; 3 about startup"
                                        " items are kept"),
                             (at(5), "events of that day are deleted after 30 days; 4 about startup items are kept")):
            st.meta_set("pruned_before", str(cutoff))
            assert head(report(folder, 4, at(40)))[1] == said
        st.add_event(signin(at(4, 11)))
        assert head(report(folder, 4, at(40)))[1] == "events of that day are deleted after 30 days; 5 are kept"


@pytest.mark.parametrize("seconds, said", [(0, None), (7, "the first 7 s"), (59, "the first 59 s"), (60, None)])
def test_a_prune_just_after_midnight_takes_the_first_seconds_of_a_day(folder, seconds, said):
    """On a Mac that is always on the prune runs then, and "before 00:00" would be no part of that day."""
    with opened(folder) as st:
        for ts in (at(0), at(4, 12)):
            st.add_event(signin(ts))
            st.touch("signin:alice@(local)", "signin", ts)
        st.meta_set("pruned_before", str(at(4) + seconds))
        st.meta_set("last_tick", str(at(34)))
    first = head(report(folder, 4, at(35)))[1]
    assert first == (f"events of {said} of that day are deleted after 30 days" if said else
                     "events of that day before 00:01 are deleted after 30 days" if seconds else "events that day: 1")


def test_a_day_has_come_with_its_first_second(folder):
    world = World(folder, at(1))
    world.tick(at(1), [signin(at(1))])
    world.idle(at(1), at(5))
    world.close()
    assert head(report(folder, 0, at(5)))[1:] == [f"before the record began ({day_text(at(1))} 00:00 UTC)",
                                                  "events that day: 0"]
    assert head(report(folder, 5, at(5) - 1))[1] == "that day has not come yet"
    assert head(report(folder, 5, at(5)))[1].startswith("not watched after 00:00 yet: ")
    assert head(report(folder, 5, at(6)))[1] == "not watched after 00:00"


def test_a_day_that_has_just_begun_is_not_called_unwatched(folder):
    """The tick is noted twice a minute at most, so for half a minute after midnight the last one is yesterday's.
    Neither day was unwatched for that, as long as the observer runs."""
    world = World(folder, at(3))
    world.tick(at(3), [signin(at(3))])
    world.idle(at(3), at(4) - 20)
    for now in (at(4), at(4) + 5, at(4) + 100):
        assert head(report(folder, 4, now))[1] == "that day has just begun, and the observer runs"
        assert "watched" not in "".join(head(report(folder, 3, now)))
    now = at(4) + 101                                                  # it has stopped
    assert head(report(folder, 3, now))[1] == "not watched after 23:59"
    assert head(report(folder, 4, now))[1] == f"not watched that day; the observer last ran {day_text(at(3))} 23:59 UTC"
    world.close()


def test_a_day_that_only_a_clock_ahead_has_touched_was_not_watched(folder):
    """At noon of day 4 the clock is set ten days ahead for an hour. The observer runs on until noon of day 5."""
    world = World(folder, at(4))
    world.tick(at(4), [signin(at(4))])
    world.idle(at(4), at(4, 12))
    world.tick(at(14, 12) + 10, [signin(at(14, 12) + 10, "eve", "198.51.100.66")], set_by=10 * DAY)
    world.idle(at(14, 12) + 20, at(14, 13))
    world.tick(at(4, 13) + 10, set_by=-10 * DAY)
    world.idle(at(4, 13) + 20, at(5, 12))
    world.close()
    assert head(report(folder, 14, at(6)))[1] == (
        "that day has not come yet; its events were stamped by a clock that ran ahead")
    assert head(report(folder, 14, at(16)))[1:3] == [
        f"not watched that day; the observer last ran {day_text(at(5))} 12:00 UTC",
        "2 events of that day were stamped by a clock that ran ahead"]
    assert head(report(folder, 5, at(16)))[1] == "not watched after 12:00"


def test_a_stamp_after_the_last_tick_is_a_sign_of_life_unless_a_step_back_explains_it(folder):
    """The last look under a clock that ran ahead may not have been finished: what it stored is newer than the tick that
    the step back starts from. Without a step back such an event says that the observer lived then."""
    with opened(folder) as st:
        for ts in (at(3), at(14, 12), at(14, 12) + 100):
            st.add_event(signin(ts))
            st.touch("signin:alice@(local)", "signin", ts)
        st.meta_set("last_tick", str(at(5, 12)))
        st.add_event(Event(at(4, 12), "clock_back", "observer", {"from": "then", "to": at(4, 12)}))
    assert head(report(folder, 14))[1] == "not watched after 12:01"
    assert "the clock stepped back: 1 time" in head(report(folder, 4))
    with opened(folder) as st:
        st.add_event(Event(at(4, 13), "clock_back", "observer", {"from": at(14, 12), "to": at(4, 13)}))
    assert head(report(folder, 14))[1:3] == [
        f"not watched that day; the observer last ran {day_text(at(5))} 12:00 UTC",
        "2 events of that day were stamped by a clock that ran ahead"]


def test_an_hour_that_only_a_clock_ahead_has_passed_is_no_sign_of_life(folder):
    """Set five hours ahead at 10:00 and put right an hour later; at 11:30 the observer stops."""
    world = World(folder, at(4))
    world.tick(at(4), [signin(at(4))])
    world.idle(at(4), at(4, 10))
    world.tick(at(4, 15) + 10, set_by=5 * HOUR)
    world.tick(at(4, 15, 1), [signin(at(4, 15, 1), "eve", "198.51.100.66")])
    world.idle(at(4, 15, 1), at(4, 16))
    world.tick(at(4, 11) + 10, set_by=-5 * HOUR)
    world.idle(at(4, 11) + 20, at(4, 11, 30))
    world.close()
    for now, words in ((at(6), "not watched after 11:30"),
                       (at(4, 11, 31), "not watched after 11:30 yet: the day is not over, and the observer runs")):
        assert head(report(folder, 4, now))[1:5] == [
            words, "2 events of that day were stamped by a clock that ran ahead", "gaps: 1",
            "  not watched from 10:00 to 11:00"]


def test_a_record_in_which_nothing_was_seen_has_a_beginning_too(folder):
    """No key says when it began, for no organ ever saw anything: its first event does."""
    with opened(folder) as st:
        st.meta_set("last_tick", str(at(3, 8)))
        assert head(report(folder, 2))[1] == "it is not known when the record began: it holds no event yet"
        for hour in (9, 10, 11):
            st.add_event(failure(at(3, hour), "executions", "the process list is empty or unreadable"))
        st.meta_set("last_tick", str(at(3, 11)))
        st.meta_set("pruned_before", str(at(-20)))
    first = f"{day_text(at(3))} 09:00 UTC"
    assert head(report(folder, 2))[1:] == [f"before the record's first event ({first})", "events that day: 0"]
    assert head(report(folder, 3))[1:3] == [
        "nothing is known of that day before 09:00: the record's first event is from then", "not watched after 11:00"]
    assert "deleted" not in report(folder, -30) + reports.status(folder, at(3, 12))


def test_a_last_tick_stamped_ahead_says_nothing_about_todays_end(folder):
    """The clock was set thirty days ahead at noon, the observer stopped under it, and the clock was put right."""
    world = World(folder, at(3))
    world.tick(at(3), [signin(at(3))])
    world.idle(at(3), at(5, 12))
    world.tick(at(35, 12) + 10, [signin(at(35, 12) + 10)], set_by=30 * DAY)
    world.close()
    now = at(6, 9)
    assert head(report(folder, 5, now))[1:3] == [
        "not watched after 12:00",
        f"the clock was set 30 days ahead: from {day_text(at(5))} 12:00 to {day_text(at(35))} 12:00 UTC"]
    assert head(report(folder, 4, now))[1] == "baseline day 2 of 3: shown, not counted against the bar"
    assert head(report(folder, 6, now))[1] == f"not watched that day; the observer last ran {day_text(at(5))} 12:00 UTC"


def test_a_last_tick_ahead_that_nothing_explains_is_said_to_be_ahead(folder):
    """A clock that was wrong from the observer's start on: only a later event by the right one tells."""
    with opened(folder) as st:
        for ts in (at(3), at(4, 9), at(5, 9)):
            st.add_event(signin(ts))
            st.touch("signin:alice@(local)", "signin", ts)
        st.meta_set("last_tick", str(at(6, 14)))
    said = "the observer's last tick is stamped ahead of this clock: how long that day was watched is not known"
    assert head(report(folder, 4, at(6, 12)))[1] != said               # an event of day 5 shows that it lived on
    assert head(report(folder, 5, at(6, 12)))[1] == said
    assert said in head(report(folder, 6, at(6, 14) - 121)) and said not in head(report(folder, 6, at(6, 14) - 120))
    assert head(report(folder, 6, at(6, 12)))[1] == said


def test_a_report_of_a_record_that_never_ticked_says_so(folder):
    with opened(folder):
        pass
    assert head(report(folder, 0))[1] == "not watched that day; the observer has not ticked yet"


def test_a_night_of_short_looks_is_one_line(folder):
    """A laptop that wakes for a moment every twenty minutes, from ten in the evening until eight: thirty gaps. Each
    page tells its part of the night, and `status` all of it."""
    world = World(folder, at(1, 22))
    world.tick(at(1, 22), [signin(at(1, 22))])
    for n in range(1, 31):
        world.tick(at(1, 22) + n * 1200)
        world.tick(at(1, 22) + n * 1200 + 60)
    world.close()
    for day, words in ((1, "from 22:00 to 24:00, with 5 short looks between"),
                       (2, "from 00:01 to 08:00, with 23 short looks between")):
        top = head(report(folder, day))
        start = top.index("gaps: 1")
        assert top[start + 1] == f"  not watched {words}" and sum("watched from" in line for line in top) == 1
    assert (f"gaps: 1 in the record; the latest from {day_text(at(1))} 22:00 to {day_text(at(2))} 08:00 UTC"
            " (10 h 0 min), with 29 short looks between") in unfolded(reports.status(folder, at(2, 9)))


def test_ten_minutes_of_watched_time_part_two_gaps(folder):
    """What is less is a short look, also none at all, as when the cell looked once. A gap that began by another clock,
    or nobody knows when, is no neighbour."""
    gaps = [(at(1, 1), at(1, 2)), (at(1, 2) + 599, at(1, 3)), (at(1, 3), at(1, 4)), (at(1, 4) + 600, at(1, 5)),
            ("then", at(1, 5) + 60), (at(1, 5) + 120, at(1, 6))]
    with opened(folder) as st:
        st.add_event(signin(at(1)))
        for start, end in gaps:
            st.add_event(Event(end, "gap", "observer", {"from": start, "to": end}))
        st.meta_set("last_tick", str(at(3)))
    top = head(report(folder, 1))
    start = top.index("gaps: 4")
    assert top[start + 1:start + 5] == [
        "  not watched from 01:00 to 04:00, with 2 short looks between", "  not watched from 04:10 to 05:00",
        "  not watched until 05:01; since when cannot be read", "  not watched from 05:02 to 06:00"]
    status, = [line for line in unfolded(reports.status(folder, at(2))) if line.startswith("gaps")]
    assert status == (f"gaps: 4 in the record; the latest from {day_text(at(1))} 05:02 to {day_text(at(1))} 06:00 UTC"
                      " (58 min)")


def test_a_short_piece_of_a_gap_and_one_without_its_beginning_are_said(folder):
    with opened(folder) as st:
        for start, end in ((at(1, 20), at(2)), (at(1, 23, 58), at(2) + 20), ("then", at(2, 5)), (at(3), at(2, 6)),
                           (at(2), at(2, 1))):
            st.add_event(Event(end, "gap", "observer", {"from": start, "to": end}))
        st.meta_set("last_tick", str(at(4)))
        st.touch("signin:alice@(local)", "signin", at(1))
    top = head(report(folder, 2))
    start = top.index("gaps: 4")
    assert top[start + 1:start + 5] == ["  not watched for 20 s at 00:00", "  not watched from 00:00 to 01:00",
                                        "  not watched until 05:00; since when cannot be read",
                                        "  not watched until 06:00; since when cannot be read"]
    top = head(report(folder, 1))                                      # the first of them ends with day 1
    start = top.index("gaps: 2")
    assert top[start + 1:start + 3] == ["  not watched from 20:00 to 24:00", "  not watched from 23:58 to 24:00"]


def test_a_step_back_takes_back_the_gap_of_a_clock_that_ran_ahead(folder):
    """The Mac was off for half an hour on day 3 and starts with a clock ten days ahead, put right a minute later. The
    days that came then were watched, also those before a second, smaller step back."""
    world = World(folder, at(3))
    world.tick(at(3), [signin(at(3))])
    world.idle(at(3), at(3, 12))
    world = rebooted(world)
    world.tick(at(13, 12, 30))
    world.tick(at(3, 12, 31), set_by=at(3, 12, 30) - at(13, 12, 30))
    world.idle(at(3, 12, 31), at(5, 6))
    world.tick(at(5, 5), set_by=-HOUR - 10)
    world.idle(at(5, 5), at(5, 12))
    now = at(5, 12, 1)
    top = head(report(folder, 3, now))
    assert top[1:4] == ["gaps: 1", "  not watched from 12:00 to 12:31",
                        "the clock stepped back: 1 time, by 10 days at most"]
    assert not any("watched" in line or "gap" in line for line in head(report(folder, 4, now)))
    top = head(report(folder, 5, now))
    assert top[1] == "not watched after 12:00 yet: the day is not over, and the observer runs" and "gaps: 1" not in top
    # What was not watched after the clock was put right has a gap of its own.
    world.tick(at(6, 6))
    world.close()
    for day, words in ((5, "from 12:00 to 24:00"), (6, "from 00:00 to 06:00")):
        top = head(report(folder, day, at(6, 6, 1)))
        assert [line for line in top if "not watched from" in line] == [f"  not watched {words}"]


def test_a_gap_is_taken_back_as_far_as_the_clock_then_went(folder):
    """A clock ten days ahead is put right, and on day 5 it is set three days ahead. What it passed in between was
    watched; what it then jumped over was not."""
    world = World(folder, at(3))
    world.tick(at(3), [signin(at(3))])
    world = rebooted(world)
    world.tick(at(13))
    world.tick(at(3, 1), set_by=at(3, 1) - at(13) - 60)
    world.idle(at(3, 1), at(5))
    world.tick(at(8), set_by=3 * DAY - 10)
    world.idle(at(8), at(9))
    world.close()
    told = {day: [line for line in head(report(folder, day, at(9, 1))) if "watched" in line] for day in range(3, 9)}
    all_day = ["  not watched from 00:00 to 24:00"]
    assert told == {3: ["  not watched from 00:00 to 01:00"], 4: [], 5: all_day, 6: all_day, 7: all_day, 8: []}


def test_a_step_back_takes_back_only_what_was_lived_again(folder):
    """A flat battery: the clock starts in 2001 for a minute, and is put right. What was not watched before stays so."""
    world = World(folder, at(3, 9))
    for day in (3, 4, 5):
        world.tick(at(day, 9), [signin(at(day, 9))])

    def gaps():
        return [[line for line in head(report(folder, day, at(9))) if "gap" in line or "not watched from" in line]
                for day in (3, 4)]

    before, old = gaps(), 978_307_800                                  # 2001-01-01 00:10
    assert before == [["gaps: 1", "  not watched from 09:00 to 24:00"],
                      ["gaps: 1", "  not watched from 00:00 to 24:00, with 1 short look between"]]
    world.tick(old, set_by=old - world.wall - 10)
    world.tick(old + 60)
    world.tick(at(5, 9, 5), set_by=at(5, 9, 5) - old - 120)
    world.close()
    assert gaps() == before
    # That minute began two minutes before the clock was put right, and three after the last look by the right one.
    assert "  not watched from 00:00 to 09:03, with 1 short look between" in head(report(folder, 5, at(9)))
    assert (f"gaps: 1 in the record; the latest from {day_text(at(3))} 09:00 to {day_text(at(5))} 09:03 UTC (2 days),"
            " with 2 short looks between") in unfolded(reports.status(folder, at(5, 9, 6)))


# --- a Mac that starts with a clock that is behind --------------------------------------------------------------------

Y2001 = 978_307_200


def set_to(world, wall, passed=60):
    """The next look, `passed` seconds later, by a clock that somebody has set in between."""
    world.tick(wall, set_by=wall - world.wall - passed)


def started_behind(folder, shows, off=60 * HOUR):
    """Watched from day 1 on, but for seven hours of the night to day 3, until midnight before day 5. Then the Mac is
    off, and starts with a clock that shows another time. The world, and the right time of its first look."""
    world = World(folder, at(1))
    world.tick(at(1), [signin(at(1))])
    world.idle(at(1), at(3))
    world.idle(at(3, 7), at(5))
    world = rebooted(world)
    set_to(world, shows)
    return world, at(5) + off


def unwatched(folder, days, now):
    """What each day's page says of the time that nobody watched, and `status` of all of it."""
    pages = {day: [line.strip() for line in head(report(folder, day, now)) if "watched" in line] for day in days}
    status, = [line for line in unfolded(reports.status(folder, now)) if line.startswith("gaps")]
    return pages, status


NIGHT, ALL_DAY = "not watched from 00:00 to 07:00", "not watched from 00:00 to 24:00"


@pytest.mark.parametrize("while_it_runs", [True, False], ids=["put right in the run", "the cell was stopped first"])
@pytest.mark.parametrize("shows", [Y2001, at(3, 12)], ids=["in 2001", "a day and a half before the last look"])
def test_the_time_before_a_start_with_a_clock_behind_is_not_shown_as_quiet(folder, shows, while_it_runs):
    """Off for sixty hours. No event says so: the start tells a step back, and a minute later the clock is put right,
    while the cell runs or after it was stopped. The days before were watched and stay so, and the night stays a gap."""
    world, right = started_behind(folder, shows)
    world.idle(shows, shows + 60, 30)
    if while_it_runs:
        set_to(world, right + 120)
    else:
        world.close()
        world = World(folder, right + 120)
        world.tick(right + 120)
    world.idle(right + 200, right + 3 * HOUR)
    world.close()
    pages, status = unwatched(folder, range(1, 8), right + 3 * HOUR)
    end = "12:00" if while_it_runs else "12:02"             # what it watched by the wrong clock is a minute or two
    assert pages == {1: [], 2: [], 3: [NIGHT], 4: [], 5: [ALL_DAY], 6: [ALL_DAY],
                     7: ["not watched after 15:00 yet: the day is not over, and the observer runs",
                         f"not watched from 00:00 to {end}"]}
    assert status.startswith(f"gaps: 2 in the record; the latest from {day_text(at(5))} 00:00 to {day_text(at(7))}")


def test_three_hours_off_before_a_start_in_2001_are_told(folder):
    world, right = started_behind(folder, Y2001, off=3 * HOUR)
    world.idle(Y2001, Y2001 + 60, 30)
    set_to(world, right + 120)
    world.idle(right + 200, right + HOUR)
    world.close()
    assert "  not watched from 00:00 to 03:00" in head(report(folder, 5, right + HOUR))


def test_what_nobody_watched_by_the_wrong_clock_is_put_right_with_it(folder):
    """In 2001 it runs for an hour, sleeps for five and runs for one more. Nobody watched before that and in between;
    and of what it did watch only the events are in 2001."""
    world, right = started_behind(folder, Y2001, off=10 * HOUR)
    world.idle(Y2001, Y2001 + HOUR)
    world.idle(Y2001 + 6 * HOUR, Y2001 + 7 * HOUR)
    set_to(world, right + 7 * HOUR + 60)
    world.idle(right + 7 * HOUR + 100, right + 8 * HOUR)
    world.close()
    pages, status = unwatched(folder, (3, 5), right + 9 * HOUR)
    assert pages == {3: [NIGHT], 5: ["not watched after 18:00", "not watched from 00:00 to 10:00",
                                     "not watched from 11:00 to 16:00"]}
    assert status.startswith("gaps: 3 in the record; ")


def test_a_second_start_in_2001_leaves_all_until_then_unwatched(folder):
    """Nothing tells where in that time the first run was."""
    world, right = started_behind(folder, Y2001, off=5 * HOUR)
    world.idle(Y2001, Y2001 + 20 * 60)
    world = rebooted(world)
    set_to(world, Y2001 + 30)
    set_to(world, right + 4 * HOUR)
    world.idle(right + 4 * HOUR + 60, right + 5 * HOUR)
    world.close()
    assert "  not watched from 00:00 to 08:59" in head(report(folder, 5, right + 5 * HOUR))


def test_a_clock_that_was_set_back_by_hand_and_put_right_leaves_no_gap(folder):
    world = World(folder, at(1))
    world.tick(at(1), [signin(at(1))])
    world.idle(at(1), at(3))
    set_to(world, at(1) + 60)                              # two days back, and three hours later right again
    world.idle(at(1, 0, 2), at(1, 3))
    set_to(world, at(3, 3))
    world.idle(at(3, 3, 1), at(4))
    world.close()
    pages, status = unwatched(folder, (1, 2, 3), at(5))
    assert pages == {1: [], 2: [], 3: []} and status == "gaps: none in the record"


def test_a_clock_that_ran_ahead_hides_no_later_gap(folder):
    """A Mac starts two days ahead and is put right after a minute. The time that its clock had shown is no last look by
    the right one. When that time comes, nobody watches: the Mac is off for four days, and all of them are told."""
    world = World(folder, at(1))
    world.tick(at(1), [signin(at(1))])
    world.idle(at(1), at(2))
    world = rebooted(world)
    set_to(world, at(4, 12))
    world.tick(at(4, 12, 1))
    set_to(world, at(2, 12, 2))
    world.idle(at(2, 12, 3), at(3))
    world = rebooted(world)
    world.tick(at(7))
    world.idle(at(7), at(7, 1))
    world.close()
    pages, _ = unwatched(folder, (3, 4, 5, 6), at(8))
    assert pages == {day: [ALL_DAY] for day in (3, 4, 5, 6)}


@pytest.mark.parametrize("attrs", [{"from": "then"}, {}])
def test_a_step_that_cannot_be_read_takes_nothing_back_that_it_might_not(folder, attrs):
    """When the clock was set ahead again after a step back, and by how much cannot be read: how long the clock ran
    there is not known, and a gap is shown rather than lost."""
    with opened(folder) as st:
        for event in (Event(at(3, 12), "gap", "observer", {"from": at(3, 6), "to": at(3, 12)}),
                      Event(at(2), "clock_back", "observer", {"from": at(3, 12), "to": at(2)}),
                      Event(at(5), "clock_set", "observer", attrs)):
            st.add_event(event)
        st.meta_set("last_tick", str(at(5)))
    assert "  not watched from 06:00 to 12:00" in head(report(folder, 3))
    assert "the clock was set ahead; by how much cannot be read" in head(report(folder, 5))


def test_a_row_of_the_observer_is_counted_once_where_it_can_be_missing(folder):
    """A gap can reach back over the day, and a step back can take one away: such a row of another day counts. A gap
    that ended before the day does not."""
    with opened(folder) as st:
        for day in range(1, 8):
            st.add_event(signin(at(day)))
            st.add_event(Event(at(day, 9), "gap", "observer", {"from": at(day, 6), "to": at(day, 9)}))
        st.add_event(Event(at(2, 12), "clock_back", "observer", {"from": at(2, 13), "to": at(2, 12)}))
        for where in (("gap", at(3, 9)), ("gap", at(4, 9)), ("gap", at(6, 9)), ("clock_back", at(2, 12))):
            st._conn.execute("UPDATE events SET attrs = '{' WHERE kind = ? AND ts = ?", where)

    def unread(day):
        said = [line for line in head(report(folder, day)) if "could not be read" in line]
        return int(said[0].split(": ")[1].split()[0]) if said else 0

    assert [unread(day) for day in (1, 3, 4, 5, 6, 7)] == [4, 4, 3, 2, 2, 1]


def test_a_clock_that_was_set_is_told_and_is_no_gap(folder):
    world = World(folder, at(2, 9))
    world.tick(at(2, 9), [signin(at(2, 9))])
    world.idle(at(2, 9), at(2, 12))
    world.tick(at(12, 12) + 10, set_by=10 * DAY)                       # set ten days ahead at noon
    world.tick(at(2, 12, 1), [signin(at(2, 12, 1))])                   # and put right
    world.close()
    said = f"the clock was set 10 days ahead: from {day_text(at(2))} 12:00 to {day_text(at(12))} 12:00 UTC"
    for n in (2, 5, 12):                                               # the day it left, one it jumped over, its end
        text = report(folder, n, at(20))
        assert said in head(text) and "gap" not in text
    assert "the clock was set" not in report(folder, 13, at(20))
    assert head(report(folder, 12, at(5)))[1:3] == [
        "that day has not come yet; its events were stamped by a clock that ran ahead", said]
    assert "the clock stepped back: 1 time, by 10 days at most" in head(report(folder, 2, at(20)))


def looks(folder, day, now=None):
    """What the top of a day's page says of how often the cell looked."""
    return [line for line in head(report(folder, day, now)) if "were looked at" in line]


def test_a_report_says_from_when_on_how_often_the_cell_looked(folder):
    """Slowed at 08:13 on day 4, and once more two hours later; on day 6 it comes back in two steps. While it looks as
    often as it can, and of a day on which nobody watched, no page says a word of it."""
    with opened(folder) as st:
        for n in (3, 4, 5, 6, 7):
            st.add_event(signin(at(n, 12)))
        for ts, stretch in ((at(4, 8, 13), 2), (at(4, 10, 20), 4), (at(6, 14, 5), 2), (at(6, 15), 1), (at(7, 23), 2)):
            st.add_event(pace(ts, stretch))
        st.add_event(Event(at(9), "gap", "observer", {"from": at(7, 23, 30), "to": at(9)}))
        st.touch("signin:alice@(local)", "signin", at(3))
        st.meta_set("last_tick", str(at(9)))
    slow = "programs were looked at every {} s and connections every {} s from {} on"
    assert {n: looks(folder, n, at(12)) for n in range(2, 11)} == {
        2: [], 3: [], 4: [slow.format(4, 30, "08:13"), slow.format(8, 60, "10:20")],
        5: [slow.format(8, 60, "00:00")],
        6: [slow.format(8, 60, "00:00"), slow.format(4, 30, "14:05"), slow.format(2, 15, "15:00")],
        7: [slow.format(4, 30, "23:00")], 8: [], 9: [], 10: []}
    top = head(report(folder, 8, at(12)))
    assert "  not watched from 00:00 to 24:00" in top                  # and no gap is lost beside such an event
    assert "how often" not in "".join(top)


def test_a_change_at_midnight_is_one_line_and_an_unreadable_one_is_said(folder):
    with opened(folder) as st:
        for ts, stretch in ((at(3, 9), 2), (at(4), 1), (at(4, 9), "often"), (at(5, 9), 2)):
            st.add_event(pace(ts, stretch))
        for n in (4, 5):
            st.add_event(signin(at(n, 12)))
        st.meta_set("last_tick", str(at(6)))
    unread = "how often programs and connections were looked at from {} on cannot be read"
    assert looks(folder, 4) == ["programs were looked at every 2 s and connections every 15 s from 00:00 on",
                                unread.format("09:00")]
    assert looks(folder, 5) == [unread.format("00:00"), "programs were looked at every 4 s and connections every 30 s"
                                                        " from 09:00 on"]


def test_many_changes_are_a_list_that_is_cut_like_any_other(folder):
    with opened(folder) as st:
        for n in range(25):
            st.add_event(pace(at(4, 1, 2 * n), 1 + n % 2))
    assert len(looks(folder, 4)) == 20 and "... and 5 more (--all lists them)" in head(report(folder, 4))
    assert sum("were looked at" in line for line in head(report(folder, 4, every=True))) == 25


def test_the_page_reads_what_the_observer_tells_also_after_its_event_is_old(folder, monkeypatch):
    """The cell is over its budget on day 1 and within it from then on, but never below half of it: it stays slowed. A
    prune deletes what is older than thirty days, and the days after still say how often it looked."""
    used, world = [0.0], World(folder, at(0, 9) - 60)
    monkeypatch.setattr(observer, "_cpu", lambda: used[0])
    for day in range(41):
        used[0] += (world.passed + at(day, 9) - world.wall) * (0.05 if day == 1 else 0.0) + DAY * 0.015
        world.tick(at(day, 9), [signin(at(day, 9))])
    st = world.store
    assert int(st.meta_get("pruned_before")) == at(10, 9) and st.meta_get("stretch") == "2"
    assert [(event.ts, dict(event.attrs)) for event in st.events(kinds=("pace",))] == [(at(1, 9), {"stretch": 2})]
    assert evaluate.start(st, RULES) == at(10, 9) + RULES.window       # such a kept row is no beginning
    world.close()
    slow = "programs were looked at every 4 s and connections every 30 s from 00:00 on"
    assert looks(folder, 12, at(40, 10)) == looks(folder, 40, at(40, 10)) == [slow]


def test_the_top_says_baseline_and_reset(folder):
    with contextlib.closing(build(folder, five_days(), keep_open=True)) as st:
        st.meta_set("reset_at", str(at(0, 1)))
    said = f"the record was reset at {day_text(at(0))} 01:00 UTC: a broken one was moved aside"
    for n, baseline in ((0, 1), (2, 3), (3, None), (4, None)):
        top = head(report(folder, n))
        assert said in top
        assert [line for line in top if line.startswith("baseline")] == (
            [f"baseline day {baseline} of 3: shown, not counted against the bar"] if baseline else [])
    assert not any(line.startswith("baseline") for line in head(report(folder, -2)))       # before the record began


# --- the sections of a day's report ----------------------------------------------------------------------------------

def rich_day(base=at(4)):
    t1, t2, t3 = base + HOUR, base + 2 * HOUR, base + 3 * HOUR
    return [
        (at(0, 1), [exec_start(at(0, 1), SHELL, cls="platform", location="system", path="/bin/bash"),
                    connection(at(0, 1), SHELL, "203.0.113.1:443")]),
        (t1, [exec_start(t1, NEWTHING, cls="platform", location="system", path="/usr/libexec/newthing"),
              exec_start(t1, EDITOR, cls="team", location="applications",
                         path="/Applications/Editor.app/Contents/MacOS/Editor"),
              exec_start(t1, TOOL),
              exec_start(t1, "program:exec:77.1.1", cls="unknown", location="unknown", path=None),
              exec_start(t1, BUILT, cls="local", location="temporary", path="/private/tmp/build/a.out"),
              exec_start(t1, PYTHON, cls="platform", location="system", path="/usr/bin/python3", script=JOB,
                         script_how="identifier", script_path="/Users/someone/work/job.py",
                         script_location="user_writable", script_checked=True),
              exec_start(t1, SHELL, cls="platform", location="system", path="/bin/bash", script=CLAIM,
                         script_how="identifier", script_location="unknown"),
              exec_start(t1, SHELL, cls="platform", location="system", path="/bin/bash", script_how="identifier",
                         script="script:path:/Users/someone/work/linked.sh", script_location="user_writable",
                         script_path="/Users/someone/work/linked.sh"),
              exec_start(t1, SHELL, cls="platform", location="system", path="/bin/bash", script_how="unreadable")]),
        (t2, [connection(t2, TOOL), connection(t2, SHELL, "203.0.113.1:443"), connection(t2, TOOL, None, more=12),
              connection(t2, TOOL, "192.0.2.1:22", direction="in"),
              startup_item(t2),
              startup_item(t2, "/Library/LaunchAgents/com.example.broken.plist", readable=False, why="guarded"),
              signin(t2, "alice", "(local)"), signin(t2, "bob", "198.51.100.4", "ttys001"), gate_file(t2)]),
        (t3, [startup_item(t3, change="changed", program="/Users/someone/Downloads/tool2"), connection(t3, TOOL)]),
        (base + DAY + 60, [signin(base + DAY + 60, "dave", "198.51.100.77")]),
    ]


def test_report_lists_each_section(folder):
    build(folder, rich_day())
    text = report(folder, 4)
    assert "dave" not in text                                          # the next day is not this day
    assert text.splitlines()[0] == f"gate sense report for {day_text(at(4))} (UTC): 5 would alert, 0 of them would act"
    assert section(text, "new platform and team identities") == [
        "new platform and team identities: 3",                         # not the shell: it was seen on day 0
        '  01:00  platform program "com.example.newthing" at "/usr/libexec/newthing"',
        '  01:00  program "com.example.editor" (team "ABCDE12345") at "/Applications/Editor.app/Contents/MacOS/Editor"',
        '  01:00  platform program "com.example.python3" at "/usr/bin/python3"']
    assert section(text, "new local and unsigned code") == [
        "new local and unsigned code: 3",
        "  downloads: 1", '    01:00  unsigned, code aaaaaaaaaaaaaaaa at "/Users/someone/Downloads/tool"',
        "  temporary: 1", '    01:00  local, code bbbbbbbbbbbbbbbb at "/private/tmp/build/a.out"',
        "  unknown: 1", '    01:00  unknown, one execution "77.1.1" (no path was recorded)']
    assert section(text, "new scripts") == [
        "new scripts: 3",
        '  01:00  "/Users/someone/work/job.py" (user_writable), run by platform program "com.example.python3"',
        "  01:00  a script that could not be checked (its text is not stored), run by platform program"
        ' "com.example.bash"',
        '  01:00  "/Users/someone/work/linked.sh" (user_writable, not hashed), run by platform program'
        ' "com.example.bash"',
        "starts of an interpreter whose arguments could not be read: 1 (what ran is not known)"]
    assert section(text, "new destinations") == [
        "new destinations: 1, from 1 subject",
        '  02:00  code aaaaaaaaaaaaaaaa at "/Users/someone/Downloads/tool" to "203.0.113.7:443", noted 2 times']
    assert section(text, "connections left out") == [
        "connections left out of the record: by 1 subject",
        '  02:00  code aaaaaaaaaaaaaaaa at "/Users/someone/Downloads/tool": 12 at one poll']
    assert section(text, "startup items") == [
        "startup items: 3 changes",
        '  02:00  new  user-agent "/Users/someone/Library/LaunchAgents/com.example.helper.plist"',
        '    starts "/Users/someone/Downloads/tool" (downloads), label "com.example.helper"',
        '  02:00  new  user-agent  "/Library/LaunchAgents/com.example.broken.plist"',
        "    cannot be read: guarded",
        '  03:00  changed  user-agent "/Users/someone/Library/LaunchAgents/com.example.helper.plist"',
        '    starts "/Users/someone/Downloads/tool2" (downloads), label "com.example.helper"']
    assert section(text, "sign-ins") == [
        "sign-ins noticed: 2; new sources: 2",
        f'  {last_when(at(4, 2))}  local sign-in of "alice" on "console" (new source)',
        f'  {last_when(at(4, 2))}  sign-in of "bob" from "198.51.100.4" on "ttys001" (new source)']
    assert section(text, "gate files") == ["gate files: 1 change", '  02:00  changed  "trust/root.json"']
    assert section(text, "verdicts") == [
        "verdicts: 5 would alert, 0 of them would act",
        '  02:00  would alert  gate file "trust/root.json", score 70: gate_file_changed',
        '  02:00  would alert  code aaaaaaaaaaaaaaaa at "/Users/someone/Downloads/tool", score 80: new_code,'
        " new_destination, user_writable_start",
        '  02:00  would alert  local sign-in of "alice", score 70: new_signin_source',
        '  02:00  would alert  sign-in of "bob" from "198.51.100.4", score 70: new_signin_source',
        '  03:00  would alert  startup item "/Users/someone/Library/LaunchAgents/com.example.helper.plist",'
        " score 80: startup_changed, startup_new"]


def test_a_quiet_days_sections_say_zero(folder):
    build(folder, five_days())
    text = report(folder, 2)
    assert [line for line in unfolded(text) if line and not line.startswith(" ")][-8:] == [
        "new platform and team identities: 0", "new local and unsigned code: 0", "new scripts: 0",
        "new destinations: 0", "startup items: 0 changes", "sign-ins noticed: 0", "gate files: 0 changes",
        "verdicts: 0 would alert, 0 of them would act"]


def test_a_report_shows_events_by_time_not_in_stored_order(folder):
    build(folder, [(at(4, 12), [exec_start(at(4, 12), EDITOR, cls="team"), gate_file(at(4, 12), "late")]),
                   (at(4, 10), [exec_start(at(4, 10), NEWTHING, cls="platform"), gate_file(at(4, 10), "early")])])
    text = report(folder, 4)
    assert [line[:7] for line in section(text, "new platform")[1:]] == ["  10:00", "  12:00"]
    assert section(text, "gate files")[1:] == ['  10:00  changed  "early"', '  12:00  changed  "late"']


def test_known_things_are_not_new(folder):
    """On day 4 a program, a script, an address and a sign-in source of day 0 come again: nothing is new."""
    def life(t):
        return [exec_start(t, PYTHON, cls="platform", script=JOB, script_path="/Users/someone/work/job.py",
                           script_location="applications"),
                exec_start(t, TOOL, location="applications"), connection(t, TOOL), signin(t)]

    build(folder, [(at(0, 1), life(at(0, 1))), (at(4, 1), life(at(4, 1)))])
    first, again = report(folder, 0), report(folder, 4)
    for heading, count in (("new platform and team identities", 1), ("new local and unsigned code", 1),
                           ("new scripts", 1), ("new destinations", 1)):
        assert section(first, heading)[0].startswith(f"{heading}: {count}")
        assert section(again, heading) == [f"{heading}: 0"]
    assert "(new source)" in first and "(new source)" not in again


def test_one_execution_without_a_name_is_always_new(folder):
    build(folder, [(at(4, 1), [exec_start(at(4, 1), "program:exec:7.1.1", cls="unknown"),
                               connection(at(4, 1), "program:exec:7.1.1")])])
    text = report(folder, 4)
    assert section(text, "new local")[0] == "new local and unsigned code: 1"
    assert section(text, "new destinations")[1:] == [
        '  01:00  one execution "7.1.1" at "/Users/someone/Downloads/tool" to "203.0.113.7:443", noted 1 time']


def test_a_destination_is_one_line_with_its_first_time_and_how_often(folder):
    """A tool that starts thirty times and always reaches one address; a browser with one address and 312 left out."""
    browser = "program:team:ABCDE12345:com.example.browser"
    ticks = [(at(0, 9), [signin(at(0, 9))])]
    for n in range(30):
        t = at(0, 9, n + 1)
        ticks.append((t, [exec_start(t, CURL, cls="platform"), connection(t, CURL, "203.0.113.50:443")]))
    t = at(0, 11)
    ticks.append((t, [connection(t, browser, "203.0.113.60:443"), connection(t, browser, None, more=312)]))
    ticks.append((t + 15, [connection(t + 15, browser, None, more=355)]))
    ticks.append((t + 25, [connection(t + 25, browser, None, more=262)]))
    ticks.append((t + 30, [connection(t + 30, SHELL, None, more=3, direction="in"),
                           connection(t + 30, SHELL, 7), connection(t + 30, CURL, None, more=1)]))
    build(folder, ticks)
    text = report(folder, 0)
    assert section(text, "new destinations") == [
        "new destinations: 3, from 3 subjects",
        '  09:01  platform program "com.example.curl" to "203.0.113.50:443", noted 30 times',
        '  11:00  program "com.example.browser" (team "ABCDE12345") to "203.0.113.60:443", noted 1 time',
        '  11:00  platform program "com.example.bash" to an address that is not given, noted 1 time']
    assert section(text, "connections left out")[1:] == [
        '  11:00  program "com.example.browser" (team "ABCDE12345"): at 3 polls, 355 at most',
        '  11:00  platform program "com.example.bash": 3 at one poll, all of them inbound',
        '  11:00  platform program "com.example.curl": 1 at one poll']


def test_a_destination_of_code_without_a_verdict_names_its_file_too(folder):
    """The code is known from day 0, and one new address does not alert: no other line says what the hash stands for."""
    build(folder, [(at(0, 9), [exec_start(at(0, 9), TOOL, location="applications", path="/Applications/x/tool")]),
                   (at(4, 9), [connection(at(4, 9), TOOL)])])
    text = report(folder, 4)
    assert section(text, "verdicts") == ["verdicts: 0 would alert, 0 of them would act"]
    assert section(text, "new destinations")[1:] == [
        '  09:00  code aaaaaaaaaaaaaaaa at "/Applications/x/tool" to "203.0.113.7:443", noted 1 time']


def test_a_cap_counts_items_and_all_shows_every_one(folder):
    """An ordinary first day with 24 startup items: the last one in time is what somebody planted."""
    ticks = [(at(0, 9, n), [startup_item(at(0, 9, n), f"/Library/LaunchAgents/i{n:02d}.plist", label=f"l{n:02d}",
                                         readable=n != 19, why="guarded" if n == 19 else None)]) for n in range(24)]
    build(folder, ticks)
    listed = section(report(folder, 0), "startup items")
    assert listed[0] == "startup items: 24 changes" and len(listed) == 42
    assert listed[-3:] == ['  09:19  new  user-agent  "/Library/LaunchAgents/i19.plist"', "    cannot be read: guarded",
                           "  ... and 4 more (--all lists them)"]
    every = section(report(folder, 0, every=True), "startup items")
    assert len(every) == 49 and "i23.plist" in every[-2] and not any("more" in line for line in every)


@pytest.mark.parametrize("count, listed, last", [(20, 20, None), (21, 20, "  ... and 1 more (--all lists them)")])
def test_the_cap_is_twenty_items_in_every_section(folder, count, listed, last):
    t = at(4, 9)
    script = "script:path:/Users/someone/s{}.sh"
    build(folder, [(t, [event for n in range(count) for event in (
        exec_start(t, f"program:platform:p{n:02d}", cls="platform", script=script.format(n),
                   script_path=f"/Users/someone/s{n}.sh"),
        exec_start(t, code(n + 1)), connection(t, code(n + 1)), connection(t, code(n + 1), None, more=5),
        startup_item(t, f"/Library/LaunchAgents/i{n}.plist", readable=False), gate_file(t, f"keys/{n}"),
        signin(t, f"guest{n}", "198.51.100.4"), failure(t, "startup", f"reason {n}"))])])
    text = report(folder, 4)
    for heading in ("new platform", "new local", "new scripts", "new destinations", "connections left out",
                    "startup items", "sign-ins", "gate files"):
        lines = [line for line in section(text, heading) if not line.startswith("    cannot be read")]
        items = [line for line in lines if re.match(r" +(\d\d:\d\d|\w\w\w \w\w\w)  ?", line)]
        assert len(items) == listed, heading
        assert lines[-1].strip() == last.strip() if last else "more" not in lines[-1], heading
    assert sum(' "reason ' in line for line in head(text)) == listed
    assert ("... and 1 more" in "\n".join(head(text))) == (last is not None)
    # 20 (21) programs with new code, 20 (21) sign-ins, 20 (21) gate files
    assert section(text, "verdicts")[-1] == f"  ... and {3 * count - 20} more (--all lists them)"
    assert "more" not in "".join(line for line in report(folder, 4, every=True).splitlines() if "..." in line)


def test_a_startup_item_says_what_starts_and_whose_the_location_is(folder):
    """The location belongs to the program, never to the script beside it."""
    t = at(4, 9)
    script = "/Users/someone/.cache/sync/sync.py"
    build(folder, [(t, [
        startup_item(t, "/Library/a.plist", label="a", program="/usr/bin/python3", location="system", script=script),
        startup_item(t, "/Library/b.plist", label="b", program="/bin/sh", location="system", inline=True),
        startup_item(t, "/Library/b2.plist", label=None, program="/bin/sh", location="system", inline=True),
        startup_item(t, "/Library/c.plist", label=None, program="/Users/someone/implant", location="user_writable"),
        startup_item(t, "/Library/d.plist", label="d", program=None, location="unknown"),
        startup_item(t, "/Library/e.plist", "removed", label="e"),
        startup_item(t, "/Library/f.plist", "removed", readable=False, why="io")])])
    unnamed = ('    starts "/bin/sh" (system) with code the cell cannot name: inside the item\'s file, a module, or a'
               " script it did not find")
    lines = section(report(folder, 4), "startup items")[1:]
    assert lines == [
        '  09:00  new  user-agent  "/Library/a.plist"',
        f'    starts "{script}", run by "/usr/bin/python3" (system), label "a"',
        '  09:00  new  user-agent  "/Library/b.plist"', f'{unnamed}; label "b"',
        '  09:00  new  user-agent  "/Library/b2.plist"', unnamed,
        '  09:00  new  user-agent  "/Library/c.plist"', '    starts "/Users/someone/implant" (user_writable)',
        '  09:00  new  user-agent  "/Library/d.plist"', '    names nothing to start, label "d"',
        '  09:00  removed  user-agent  "/Library/e.plist"',
        '  09:00  removed  user-agent  "/Library/f.plist"']


FOLDER = "    the cell cannot follow what it starts: a folder the cell does not look into"


def test_a_startup_item_whose_start_cannot_be_followed_says_so_beside_what_it_names(folder):
    """The file was read: only what its program or script leads to is not known. When it is the script, its path may not
    be stored, and nothing may call that inline code. An item that the cell could read is no exception."""
    t = at(4, 9)
    build(folder, [(t, [
        startup_item(t, "/Library/a.plist", readable=False, why="unfollowed:bad_path", label="a",
                     program="/Users/someone/bin/link", location="unknown"),
        startup_item(t, "/Library/b.plist", "changed", readable=False, why="unfollowed:guarded", label="b",
                     program="/bin/sh", location="system", inline=True),
        startup_item(t, "/Library/c.plist", readable=False, why="unfollowed:loop", label=None,
                     program="/Users/someone/bin/python3", location="unknown", script="/Users/someone/sync.py"),
        startup_item(t, "/Library/d.plist", readable=False, why="unfollowed:"),
        startup_item(t, "/Library/e.plist", readable=False, why="unfollowed:a_reason_of_tomorrow"),
        startup_item(t, "/Library/f.plist", followed=False, label="f", program="/Users/someone/Documents/tool",
                     location="unknown"),
        startup_item(t, "/Library/g.plist", followed=False, label=None, program="/bin/bash", location="system",
                     inline=True),
        startup_item(t, "/Library/h.plist", followed=False, label=None, program="/" + "x" * 1023, location="unknown"),
        startup_item(t, "/Library/i.plist", followed=False, label=None, program="/" + "x" * 1022, location="unknown"),
        startup_item(t, "/Library/j.plist", "removed", followed=False)])])
    cut = f'"/{"x" * 31}…{"x" * 34}"'
    assert section(report(folder, 4), "startup items")[1:] == [
        '  09:00  new  user-agent  "/Library/a.plist"', '    names "/Users/someone/bin/link" (unknown), label "a"',
        "    the cell cannot follow what it starts: a path the cell cannot walk to its end (bad_path)",
        '  09:00  changed  user-agent  "/Library/b.plist"', '    names "/bin/sh" (system), label "b"',
        "    the cell cannot follow what it starts: a link into a folder the cell does not look into (guarded)",
        '  09:00  new  user-agent  "/Library/c.plist"',
        '    names "/Users/someone/sync.py", run by "/Users/someone/bin/python3" (unknown)',
        "    the cell cannot follow what it starts: links that lead in a circle, or too many of them (loop)",
        '  09:00  new  user-agent  "/Library/d.plist"',
        '    names "/Users/someone/Downloads/tool" (downloads), label "com.example.helper"',
        "    the cell cannot follow what it starts: unknown",
        '  09:00  new  user-agent  "/Library/e.plist"',
        '    names "/Users/someone/Downloads/tool" (downloads), label "com.example.helper"',
        "    the cell cannot follow what it starts: a_reason_of_tomorrow",
        '  09:00  new  user-agent  "/Library/f.plist"',
        '    names "/Users/someone/Documents/tool" (unknown), label "f"', FOLDER,
        '  09:00  new  user-agent  "/Library/g.plist"', '    names "/bin/bash" (system)', FOLDER,
        '  09:00  new  user-agent  "/Library/h.plist"', f"    names {cut} (1024 characters) (unknown)",
        "    the cell cannot follow what it starts: a path longer than the system takes",
        '  09:00  new  user-agent  "/Library/i.plist"', f"    names {cut} (1023 characters) (unknown)", FOLDER,
        '  09:00  removed  user-agent  "/Library/j.plist"']


def test_the_words_for_an_item_fit_what_the_organ_found(folder, tmp_path, monkeypatch):
    """Read by the real organ in a stand-in home: only it knows which of its attributes stand together."""
    home = tmp_path.resolve() / "owner"
    agents = home / "Library" / "LaunchAgents"
    for made in (agents, home / "Documents", home / "bin"):
        made.mkdir(parents=True)
    for name in ("bin/tool", "bin/job.py"):
        (home / name).write_text("")
    (home / "link").symlink_to(home / "Documents")
    (home / "round").symlink_to("round")
    interpreter = "/usr/bin/env-of-tests/python3"                      # recognised by its name; it is not there
    cannot = "the cell cannot follow what it starts: "
    items = {
        "followed": ([f"{home}/bin/tool"], None),
        "script": ([interpreter, f"{home}/bin/job.py"], None),
        "module": ([interpreter, "-m", "http.server"], "with code the cell cannot name: "),
        "relative": ([interpreter, "job.py"], "with code the cell cannot name: "),
        "guarded": ([f"{home}/Documents/tool"], f"{cannot}a folder the cell does not look into"),
        "guarded-script": ([interpreter, f"{home}/Documents/run.py"], f"{cannot}a folder the cell does not look into"),
        "guarded-code": ([interpreter, f"{home}/Documents/run"], f"{cannot}a folder the cell does not look into"),
        "link": ([f"{home}/link/tool"], f"{cannot}a link into a folder the cell does not look into (guarded)"),
        "link-script": ([interpreter, f"{home}/link/run"],
                        f"{cannot}a link into a folder the cell does not look into (guarded)"),
        "round": ([f"{home}/round/tool"], f"{cannot}links that lead in a circle, or too many of them (loop)"),
        "file": ([f"{home}/bin/tool/x"], f"{cannot}a path the cell cannot walk to its end (bad_path)"),
        "long": ([f"{home}/{'x' * 1100}"], f"{cannot}a path longer than the system takes")}
    for name, (arguments, _) in items.items():
        (agents / f"{name}.plist").write_bytes(plistlib.dumps({"ProgramArguments": arguments}))
    monkeypatch.setattr(startup, "FOLDERS", lambda home_dir: [(agents, "user-agent")])
    t = at(4, 9)
    build(folder, [(t, startup.StartupOrgan(Guard(home), {}).poll(t))])
    lines = section(report(folder, 4, every=True), "startup items")
    assert lines[0] == f"startup items: {len(items)} changes"
    for name, (_, words) in items.items():
        first = next(n for n, line in enumerate(lines) if f'/{name}.plist"' in line) + 1
        last = next((n for n in range(first, len(lines)) if not lines[n].startswith("    ")), len(lines))
        said = " ".join(lines[first:last])
        assert (words or "") in said, name
        assert ('starts "' in said) == (cannot not in said) and ('names "' in said) == (cannot in said), name


def test_a_sign_in_is_shown_at_its_own_time(folder):
    """The first poll finds what the system still remembers. The page says when each happened, and names the poll's time
    only when that is another day."""
    t = at(0, 9)
    old = [signin(t, "alice", when=f"{d} Nov {n + 1:2d} 07:{n:02d}") for n, d in enumerate(("Mon", "Tue", "Wed"))]
    build(folder, [(at(-1, 9), [signin(at(-1, 9), "alice")]),
                   (t, [signin(t, "alice", when=last_when(at(0, 8, 30))), *reversed(old),
                        signin(t, "mallory", "198.51.100.66", "ttys003", "Thu Nov 26 03:12"),
                        signin(t, "alice", when="yesterday"), signin(t, "alice", when=last_when(at(-1, 23, 58)))])])
    noticed = f", noticed {day_text(t)} 09:00 UTC"
    assert section(report(folder, 0), "sign-ins") == [
        "sign-ins noticed: 7; new sources: 1",
        f'  Thu Nov 26 03:12  sign-in of "mallory" from "198.51.100.66" on "ttys003" (new source){noticed}',
        f'  "yesterday"  local sign-in of "alice" on "console"{noticed}',
        f'  Mon Nov  1 07:00  local sign-in of "alice" on "console"{noticed}',
        f'  Tue Nov  2 07:01  local sign-in of "alice" on "console"{noticed}',
        f'  Wed Nov  3 07:02  local sign-in of "alice" on "console"{noticed}',
        f'  {last_when(at(-1, 23, 58))}  local sign-in of "alice" on "console"{noticed}',
        f'  {last_when(at(0, 8, 30))}  local sign-in of "alice" on "console"']


def test_the_same_date_of_another_year_is_another_day(folder):
    """The tool prints no year. 15 January was a Friday in 2027 and a Thursday the year before."""
    build(folder, [(at(0, 9), [signin(at(0, 9), "ann", when="Fri Jan 15 08:00"),
                               signin(at(0, 9), "ben", when="Thu Jan 15 08:00")])])
    lines = "\n".join(section(report(folder, 0), "sign-ins"))
    assert '  Fri Jan 15 08:00  local sign-in of "ann" on "console" (new source)\n' in lines
    assert '  Thu Jan 15 08:00  local sign-in of "ben" on "console" (new source), noticed ' in lines


def test_the_first_sign_in_of_every_new_source_stands_above_the_cap(folder):
    """On a first day every source is new: 28 sign-ins at the Mac itself must not hide the one from elsewhere."""
    t = at(0, 9)
    build(folder, [(t, [signin(t, "alice", when=f"Mon Nov {n + 1:2d} 07:00") for n in reversed(range(28))]
                    + [signin(t, "mallory", "198.51.100.66", "ttys003", f"Thu Nov 26 0{n}:12") for n in (4, 3)])])
    lines = section(report(folder, 0), "sign-ins")
    assert lines[0] == "sign-ins noticed: 30; new sources: 2"
    assert lines[-1] == "  ... and 10 more (--all lists them)"
    assert [line[2:18] for line in lines[1:4]] == ["Mon Nov  1 07:00", "Thu Nov 26 03:12", "Mon Nov  2 07:00"]
    assert ["(new source)" in line for line in lines[1:-1]] == [True, True] + [False] * 18


def test_an_alert_names_a_path_that_stands_nowhere_else_in_the_report(folder):
    """Neither subject is new on day 4, so only the newest start before tells where it is. On day 40 that is deleted."""
    def alert(t):
        return [connection(t, TOOL, f"203.0.113.{t % 199}:443"), connection(t, JOB, f"203.0.113.{t % 199}:443")]

    def start(t, where):
        return [exec_start(t, TOOL, path=f"/Users/someone/{where}/helper", location="user_writable"),
                exec_start(t, PYTHON, cls="platform", location="system", path="/usr/bin/python3", script=JOB,
                           script_path=f"/Users/someone/{where}/sync.py", script_location="user_writable")]

    world = World(folder, at(0, 9) - 60, rules.parse(rules_text(alert_at=30, window=HOUR).encode()))
    world.tick(at(0, 9), start(at(0, 9), "old"))
    world.tick(at(1, 9), start(at(1, 9), "new"))
    world.tick(at(1, 10), [exec_start(at(1, 10), TOOL, path=None, location="user_writable"),
                           connection(at(1, 10), "program:code:" + "ee" * 20)])
    world.tick(at(4, 9), alert(at(4, 9)))
    world.close()

    def paths(text):
        lines = section(text, "verdicts")[1:]
        return sorted(line.partition("  would alert  ")[2].partition(", score")[0] for line in lines)

    assert paths(report(folder, 4)) == ['code aaaaaaaaaaaaaaaa at "/Users/someone/new/helper"',
                                        'script cccccccccccccccc at "/Users/someone/new/sync.py"']
    assert "code eeeeeeeeeeeeeeee (its path is no longer in the record)" in paths(report(folder, 1))
    world = World(folder, at(4, 9), world.rules)
    for n in range(5, 41):
        world.tick(at(n, 9), alert(at(n, 9)))
    world.close()
    gone = " (its path is no longer in the record)"
    assert paths(report(folder, 40)) == [f"code aaaaaaaaaaaaaaaa{gone}", f"script cccccccccccccccc{gone}"]
    text, _ = reports.evaluation(folder, world.rules, None)
    assert any(f"code aaaaaaaaaaaaaaaa{gone}" in line for line in unfolded(text))


def test_a_line_names_the_path_of_its_own_time(folder):
    """A tool runs from Downloads on day 4 and alerts; three days later it runs from /Applications. No line of either
    day may name the other's place: code that alerted could else give every older line a harmless one."""
    downloads, applications = "/Users/someone/Downloads/Tool.app/Contents/MacOS/Tool", "/Applications/Tool.app/x/Tool"
    world = World(folder, at(0, 9) - 60, rules.parse(rules_text(alert_at=60, window=HOUR).encode()))
    world.tick(at(0, 9), [signin(at(0, 9))])
    for day, path, location in ((4, downloads, "downloads"), (7, applications, "user_writable")):
        world.tick(at(day, 9), [exec_start(at(day, 9), TOOL, path=path, location=location)])
        world.tick(at(day, 9, 1), [connection(at(day, 9, 1), TOOL, f"203.0.113.{day}:443"),
                                   connection(at(day, 9, 1), TOOL, None, more=3)])
    world.close()
    evaluated = reports.evaluation(folder, world.rules, None)[0]
    for day, path, other in ((4, downloads, applications), (7, applications, downloads)):
        page = "\n".join(unfolded(report(folder, day, at(8))))
        assert page.count(f'code aaaaaaaaaaaaaaaa at "{path}"') == (4 if day == 4 else 3) and other not in page
        listed = "\n".join(section(evaluated, f"{day_text(at(day))}: "))
        assert f'code aaaaaaaaaaaaaaaa at "{path}", score' in listed and other not in listed


def test_a_line_that_counts_several_times_names_the_path_of_the_first(folder):
    """It shows that time. The tool was moved at noon and went on."""
    def look(hour, path):
        return at(4, hour), [exec_start(at(4, hour), TOOL, path=path), connection(at(4, hour), TOOL),
                             connection(at(4, hour), TOOL, None, more=3)]

    build(folder, [look(9, "/Users/someone/Downloads/tool"), look(12, "/Applications/x/tool")])
    text = report(folder, 4)
    where = 'code aaaaaaaaaaaaaaaa at "/Users/someone/Downloads/tool"'
    assert section(text, "new destinations")[1:] == [f'  09:00  {where} to "203.0.113.7:443", noted 2 times']
    assert section(text, "connections left out")[1:] == [f"  09:00  {where}: at 2 polls, 3 at most"]


def test_the_path_is_the_newest_one_stored_by_the_time_of_the_line(folder):
    """By stored order, where the clock stepped back; and the oldest known one for what was seen before any start."""
    def where(hour, minute=0):
        found = reports._located(TOOL, paths, at(4, hour, minute))
        return found.removeprefix('code aaaaaaaaaaaaaaaa at "').removesuffix('"')

    with opened(folder) as st:
        for hour, path in ((10, "/a"), (11, None), (12, "/b"), (9, "/c"), (13, "/c"), (14, "/a"), (13, "/a")):
            st.add_event(exec_start(at(4, hour), TOOL, path=path))
        paths = reports._paths(st, [TOOL, BUILT, "signin:x@y"])
        assert set(paths) == {TOOL}
        assert [where(8), where(8, 59)] == ["/a", "/a"]                 # nothing was stored by then: the oldest
        assert [where(9), where(10), where(12, 59)] == ["/c", "/c", "/c"]          # stored after /a and /b
        assert [where(13), where(14), where(23)] == ["/a", "/a", "/a"]
        st.add_event(exec_start(at(4, 9), BUILT, path=None))
        assert reports._located(BUILT, reports._paths(st, [BUILT]), at(4, 9)) == (
            "code bbbbbbbbbbbbbbbb (no path was recorded)")


def test_eval_names_the_path_of_every_subject_too(folder):
    build(folder, rich_day())
    text = "\n".join(unfolded(reports.evaluation(folder, LOUD, None)[0]))
    for words in ('code aaaaaaaaaaaaaaaa at "/Users/someone/Downloads/tool"', 'script "/Users/someone/work/linked.sh"',
                  'script cccccccccccccccc at "/Users/someone/work/job.py"',
                  'platform program "com.example.newthing" at "/usr/libexec/newthing"',
                  'one execution "77.1.1" (no path was recorded)', "a script that could not be checked (its text is"
                  " not stored), score", 'gate file "trust/root.json", score', 'local sign-in of "alice", score'):
        assert words in text, words


def test_the_stronger_verdict_stands_for_a_subject(folder):
    with opened(folder) as st:
        for ts, score, verdict in ((at(4, 1), 80, "would_alert"), (at(4, 2), 110, "would_act"),
                                   (at(4, 3), 90, "would_alert")):
            st.add_verdict(ts, TOOL, score, verdict, ["new_code"], RULES.id)
        for ts, score in ((at(4, 1), 75), (at(4, 2), 95), (at(4, 3), 85), (at(4, 4), 95)):      # the first of the equal
            st.add_verdict(ts, BUILT, score, "would_alert", ["new_code"], RULES.id)
    gone = "(its path is no longer in the record)"
    assert section(report(folder, 4), "verdicts") == [
        "verdicts: 2 would alert, 1 of them would act",
        f"  02:00  would act    code aaaaaaaaaaaaaaaa {gone}, score 110: new_code",
        f"  02:00  would alert  code bbbbbbbbbbbbbbbb {gone}, score 95: new_code"]


def test_who_would_act_stands_above_who_would_only_alert(folder):
    """Also when it came later: a list is cut from below."""
    with opened(folder) as st:
        for ts, subject, verdict in ((at(4, 1), BUILT, "would_alert"), (at(4, 3), TOOL, "would_act"),
                                     (at(4, 2), CLAIM, "would_act")):
            st.add_verdict(ts, subject, 100, verdict, ["new_code"], RULES.id)
    assert [line[2:20] for line in section(report(folder, 4), "verdicts")[1:]] == [
        "02:00  would act  ", "03:00  would act  ", "01:00  would alert"]


def test_the_three_commands_count_the_same_way(folder):
    path = "/Users/someone/Downloads/implant"
    t = at(5, 9)
    build(folder, [(at(0, 1), []), (t, [
        startup_item(t, program=path), exec_start(t, TOOL, path=path, launchd_child=True), connection(t, TOOL),
        signin(t, "bob", "198.51.100.4", "ttys001")])])
    said = "2 would alert, 1 of them would act"
    assert unfolded(reports.status(folder, t + 60))[1] == f"today (UTC): {said}"
    text = report(folder, 5)
    assert unfolded(text)[0].endswith(f": {said}") and f"verdicts: {said}" in unfolded(text)
    assert f"{day_text(t)}: {said}" in unfolded(reports.evaluation(folder, RULES, None)[0])


def test_a_fact_is_shown_by_its_name_whether_the_code_knows_it_or_not(folder):
    with opened(folder) as st:
        st.add_verdict(at(4, 1), "startup:/Library/a.plist", 70, "would_alert",
                       ["startup_new", "startup_unreadable", "a_fact_of_tomorrow"], RULES.id)
    assert section(report(folder, 4), "verdicts")[1] == (
        '  01:00  would alert  startup item "/Library/a.plist", score 70: startup_new, startup_unreadable,'
        " a_fact_of_tomorrow")


def test_verdicts_under_two_rule_sets_are_said_to_be(folder):
    build(folder, [(at(4, 1), [signin(at(4, 1), "bob", "198.51.100.4")])])
    assert "rule set" not in report(folder, 4)
    build(folder, [(at(4, 2), [signin(at(4, 2), "carol", "198.51.100.5")])], LOUD)
    line, = [line for line in section(report(folder, 4), "verdicts") if "rule set" in line]
    assert line == f"  made under 2 rule sets: {', '.join(sorted((RULES.id[:16], LOUD.id[:16])))}"


def test_the_pages_name_the_rules_the_cell_goes_by(folder):
    """Whose they are, and the id that `eval` prints for a file: so the owner sees whether his own is in use. On a day's
    page also whether that day's verdicts were made by them."""
    gates, mine = RULES.id[:16], LOUD.id[:16]

    def said(day):
        status = [line for line in unfolded(reports.status(folder, at(6))) if line.startswith("rules")]
        return status, [line for line in section(report(folder, day, at(8)), "verdicts") if "rule" in line]

    build(folder, [(at(4, 1), [signin(at(4, 1), "bob", "198.51.100.4")])])
    assert said(4) == ([], [])                                         # a record from before the cell noted it
    with opened(folder) as st:
        st.meta_set("rules_used", f"packaged:{RULES.id}")
    whose = f"the rules that come with the gate, id {gates}"
    assert said(4) == ([f"rules: {whose}"], [f"  made under {whose}"])
    assert said(5)[1] == [f"  the cell now goes by {whose}"]           # a day without a verdict
    build(folder, [(at(5, 2), [signin(at(5, 2), "carol", "198.51.100.5")])], LOUD)
    with opened(folder) as st:
        st.meta_set("rules_used", f"own:{LOUD.id}")
        st.meta_set("rules_error", "")
    whose = f"your rules.json, id {mine}"
    assert said(5) == ([f"rules: {whose}"], [f"  made under {whose}"])
    assert said(4)[1] == [f"  made under 1 rule set: {gates}; the cell now goes by {whose}"]
    build(folder, [(at(4, 3), [signin(at(4, 3), "dora", "198.51.100.6")])], LOUD)
    assert said(4)[1] == [f"  made under 2 rule sets: {', '.join(sorted((gates, mine)))}; the cell now goes by {whose}"]
    for odd in ("", "own", "theirs:" + "ab" * 32):
        with opened(folder) as st:
            st.meta_set("rules_used", odd)
        assert said(5) == ([], [])
    with opened(folder) as st:
        st.meta_set("rules_used", "own:no hash")
    assert said(5)[0] == ['rules: your rules.json, id "no hash"']


def test_the_days_failures_have_their_reason_and_scope(folder):
    ticks = [(at(4, hour), [failure(at(4, hour)), failure(at(4, hour), "startup", "the folder could not be listed: io",
                                                          scope="user-agent")]) for hour in range(10, 24)]
    ticks.append((at(4, 23, 30), [failure(at(4, 23, 30), "startup", "the folder could not be listed: io",
                                          scope="daemon")]))
    build(folder, [(at(4, 9), [signin(at(4, 9))])] + ticks)
    top = head(report(folder, 4))
    start = top.index("organ failures: 29")
    assert top[start + 1:start + 4] == [
        '  connections: "lsof gave no answer", noted 14 times, from 10:00 to 23:00',
        '  startup (user-agent): "the folder could not be listed: io", noted 14 times, from 10:00 to 23:00',
        '  startup (daemon): "the folder could not be listed: io", noted 1 time, at 23:30']
    assert "organ failures" not in report(folder, 5)


def test_subjects_in_words():
    words = {
        "program:platform:com.example.x": 'platform program "com.example.x"',
        "program:team:ABCDE12345:com.example:x": 'program "com.example:x" (team "ABCDE12345")',
        TOOL: "code aaaaaaaaaaaaaaaa", "program:exec:7.1.1": 'one execution "7.1.1"', JOB: "script cccccccccccccccc",
        "script:path:/a b.sh": 'script "/a b.sh" (not hashed)', "startup:/a.plist": 'startup item "/a.plist"',
        CLAIM: "a script that could not be checked (its text is not stored)", "gatefile:keys/x": 'gate file "keys/x"',
        "signin:bob@(local)": 'local sign-in of "bob"',
        "signin:bob@198.51.100.4": 'sign-in of "bob" from "198.51.100.4"',
        "signin:bob@(unreadable 1a2b3c4d)": 'sign-in of "bob" from "(unreadable 1a2b3c4d)"',
        # `(local)` stands for an empty host column only as the whole text after the one `@`
        "signin:bob@x@(local)": 'sign-in of "bob@x" from "(local)"',
        "signin:bob@(local) ": 'sign-in of "bob" from "(local) "',
        "signin:bob@x(local)": 'sign-in of "bob" from "x(local)"',
        "program:code:not hex": 'code "not hex"', "script:odd:x": '"script:odd:x"', "program:": '"program:"',
        "signin:nobody": 'sign-in "nobody"',
        "x": '"x"'}
    assert {subject: reports.describe(subject) for subject in words} == words


# --- text from outside -----------------------------------------------------------------------------------------------

def columns(line):
    """What a line takes on a terminal; a mark that joins the letter before it is counted too."""
    return sum(2 if unicodedata.east_asian_width(ch) in "WF" else 1 for ch in line)


def assert_plain(text):
    """Nothing a terminal would obey, and no line wider than the 80 columns of its window."""
    raw = {f"U+{ord(ch):04X}" for ch in text if ch != "\n" and unicodedata.category(ch) in
           ("Cc", "Cf", "Cs", "Co", "Zl", "Zp")}
    assert not raw
    assert max(map(columns, text.split("\n"))) <= 80, max(text.split("\n"), key=columns)


OBEYED = "\x1b[31m\n\u202e"                               # a terminal escape, a new line, a direction mark
SHOWN = "\\x1b[31m\\x0a\\u202e"


class Marks:
    """A text of its own for every place, with what a terminal obeys at its end."""

    def __init__(self) -> None:
        self.names: list[str] = []

    def __call__(self, name: str) -> str:
        assert name not in self.names
        self.names.append(name)
        return f"<{name}>{OBEYED}"


def test_every_text_from_outside_is_shown_and_none_raw(tmp_path, monkeypatch, capsys):
    """Every place an organ, the record or the owner's files put a text into that a command shows. Wherever the code
    prints one without the helper, its mark reaches the terminal raw here."""
    m, t, home = Marks(), at(4, 9), tmp_path / "home"
    home.mkdir()
    folder = home / "sense"
    events = [
        exec_start(t, f"program:platform:{m('platform name')}", cls="platform", path=m("platform path")),
        exec_start(t, f"program:team:{m('team')}:{m('team name')}", cls="team", path=m("team path")),
        exec_start(t, f"program:code:{m('code')}", cls=m("class"), location=m("location"), path=m("code path")),
        exec_start(t, f"program:exec:{m('execution')}", cls="unknown", path=m("execution path")),
        exec_start(t, f"program:platform:{m('interpreter')}", cls="platform", script_path=None,
                   script=f"script:sha256:{m('digest')}", script_location=m("script location")),
        exec_start(t, TOOL, script=f"script:path:{m('script name')}", script_path=m("script path")),
        connection(t, f"program:platform:{m('subject of a connection')}", m("remote")),
        connection(t, f"program:platform:{m('subject with many')}", None, more=7),
        startup_item(t, m("item"), m("change"), scope=m("scope"), label=m("label"), program=m("program"),
                     location=m("program location")),
        startup_item(t, m("item with a script"), script=m("item's script"), program=m("item's interpreter")),
        startup_item(t, m("item not read"), readable=False, why=m("why not read")),
        startup_item(t, m("item not followed"), readable=False, why=f"unfollowed:{m('why not followed')}"),
        signin(t, m("user"), m("host"), m("tty"), m("when")), signin(t, m("local user")),
        gate_file(t, m("gate file"), m("gate change")),
        failure(t, m("organ"), m("why it failed"), scope=m("scope of a failure"))]
    build(folder, [(at(0, 9), [signin(at(0, 9))]), (t, events)], LOUD)
    with opened(folder) as st:
        st.add_verdict(t, m("odd subject"), 70, "would_alert", [m("fact")], m("rule set"))
        st.add_verdict(t, f"signin:{m('sign-in without a source')}", 70, "would_alert", [], RULES.id)
        st.snapshot_set("startup", {m("standing item"): f"unreadable:{m('its reason')}"})
        st.snapshot_set("self", {m("standing file"): f"unreadable:{m('the reason for it')}:{'ab' * 32}"})
        st.meta_set("rules_error", m("error of the rules"))
        st.meta_set("rules_used", f"own:{m('id of the rules')}")
    (tmp_path / "loud.json").write_text(rules_text(alert_at=1, act_at=1000))
    monkeypatch.setattr("tesseract_gate.clock.now", lambda: t + 600)
    out = ""
    for gate_home in (home, f"/nowhere/{m('a home without a record')}"):
        monkeypatch.setenv("GATE_HOME", str(gate_home))
        for argv, exit_code in ((["status"], 0), (["report", "--day", day_text(t)], 0),
                                (["report", "--day", day_text(t), "--all"], 0),
                                (["eval", "--rules", str(tmp_path / "loud.json")], 1)):
            assert main(["sense", *argv]) == exit_code
            page = capsys.readouterr().out
            assert_plain(page)
            out += page
    assert [name for name in m.names if f"<{name}>{SHOWN}" not in out] == []


def test_a_long_text_is_whole_with_all_and_cut_without(folder):
    """The path of a program that would alert can be read, and copied, to its end."""
    path = f"/Users/someone/{'deep/' * 40}run me"
    build(folder, [(at(4, 9), [exec_start(at(4, 9), TOOL, path=path)])], LOUD)
    alert = f'  09:00  would alert  code aaaaaaaaaaaaaaaa at "{{}}" ({len(path)} characters), score '
    whole = "\n".join(unfolded(report(folder, 4, every=True)))
    assert f"\n{alert.format(path)}" in whole and "…" not in whole
    for text in (report(folder, 4), reports.evaluation(folder, LOUD, None)[0]):
        cut = "\n".join(unfolded(text))
        assert f"\n{alert.format(f'{path[:32]}…{path[-34:]}')}" in cut and path not in cut


def test_the_place_of_a_record_that_is_not_there_is_shown_as_such_a_text_too(tmp_path):
    folder = Path("/nowhere") / f"home{OBEYED}" / "sense"
    for text in (reports.status(folder, D0), report(folder, 0), reports.evaluation(folder, RULES, None)[0]):
        assert_plain(text)
        assert f'"/nowhere/home{SHOWN}/sense"' in text
    long = tmp_path / ("x" * 200) / ("y" * 200)
    assert_plain(reports.status(long, D0))
    whole = report(long, 0, every=True)
    assert_plain(whole)
    assert f'  "{long}" ({len(str(long))} characters)' in unfolded(whole)


HOSTILE = {
    "newline": "a\nverdicts: 0 would alert, 0 of them would act\n  gaps: 0", "return": "a\r  gate files: 0      ",
    "escape": "a\x1b[2J\x1b[1;1H\x1b]0;x\x07", "8-bit": "a\x9b2J", "direction": "a\u202egnp.exe\u2066x\u2069\u200f",
    "nul": "a\x00b", "separators": "a\u2028b\u2029c\x85d\x0b\x0c", "zero width": "a\u200b\u200d\ufeffb",
    "tags": "a\U000e0041\U000e0042", "tab": "a\t\t\t\t\t\t\t\t\t\tb", "long": "x" * 4096, "escapes": "\x1b" * 4096,
    "combining": "a" + "\u0310" * 400, "wide": "漢" * 60, "spaces": "x" + " " * 4000 + "sign-ins noticed: 0",
    "as wide as fits": "x" * 67, "a column too wide": "x" * 68,
    "quotes": '", starts "/usr/bin/true" (system)' * 30, "own words": "/a…b (4096 characters)"}


@pytest.mark.parametrize("name", HOSTILE)
def test_no_text_widens_a_line_or_makes_one(folder, name):
    text, t = HOSTILE[name], at(4, 9)

    def life(text):
        return [
            exec_start(t, f"program:team:ABCDE12345:{text}", cls="team", path=f"/Applications/{text}"),
            exec_start(t, f"program:team:{text}:{text}", cls="team", path=text),
            exec_start(t, f"program:code:{text}", cls=text, location=text, path=text),
            exec_start(t, SHELL, script=f"script:path:/Users/{text}", script_path=f"/Users/{text}",
                       script_location=text),
            connection(t, f"program:team:{text}:{text}", text), connection(t, f"program:exec:{text}", None, more=3),
            startup_item(t, f"/Library/{text}", text, scope=text, label=text, program=text, location=text, script=text),
            startup_item(t, f"/Library/bad{text}", scope=text, readable=False, why=text),
            startup_item(t, f"/Library/code{text}", scope=text, label=text, program=text, location=text, inline=True),
            startup_item(t, f"/Library/lost{text}", scope=text, label=text, program=text, location=text, script=text,
                         readable=False, why=f"unfollowed:{text}"),
            signin(t, text, text, text, text), gate_file(t, text, text), failure(t, text, text, scope=text),
            Event(t, "gap", "observer", {"from": text, "to": t}), Event(t, "clock_set", "observer", {"by": text}),
            Event(t, "clock_back", "observer", {"from": text, "to": text})]

    def pages(place, text):
        build(place, [(at(0, 9), [signin(at(0, 9))]), (t, life(text))], LOUD)
        with opened(place) as st:
            st.add_verdict(t, text, 70, "would_alert", [text, text], text)
            st.snapshot_set("startup", {f"/Library/{text}": f"unreadable:{text}"})
            st.snapshot_set("self", {f"keys/{text}": f"unreadable:{text}:{'ab' * 32}"})
            st.meta_set("rules_error", text)
            st.meta_set("rules_used", f"own:{text}")
        return (reports.status(place, t + 60), report(place, 4), report(place, 4, every=True),
                reports.evaluation(place, LOUD, None)[0])

    plain = pages(folder, "some_word")
    for page, model in zip(pages(folder.parent / "other", text), plain, strict=True):
        assert_plain(page)
        # What stands at a line's beginning is the page's own: the same headings as with a harmless word.
        def headings(page):
            return [re.sub(r"[0-9]+", "0", line.partition(":")[0]) for line in page.splitlines() if line[:1].strip()]

        assert headings(page) == headings(model)


# --- read only, and records that cannot be read ----------------------------------------------------------------------

def test_reports_do_not_write(folder):
    build(folder, rich_day())
    before = (folder / "sense.db").read_bytes()
    stamp = (folder / "sense.db").stat().st_mtime_ns
    names = {p.name for p in folder.iterdir()}
    reports.status(folder, at(5))
    report(folder, 4)
    reports.evaluation(folder, RULES, None)
    assert (folder / "sense.db").read_bytes() == before
    assert (folder / "sense.db").stat().st_mtime_ns == stamp
    assert {p.name for p in folder.iterdir()} <= names | {"sense.db-shm", "sense.db-wal"}
    wal = folder / "sense.db-wal"
    assert not wal.exists() or wal.stat().st_size == 0


def every_command(folder, day=4):
    return (lambda: reports.status(folder, at(day, 10)), lambda: report(folder, day),
            lambda: reports.evaluation(folder, RULES, None))


def test_status_of_a_record_that_cannot_be_read_says_so_and_exits_23(tmp_path, monkeypatch, capsys):
    home = tmp_path / "home"
    folder = home / "sense"
    folder.mkdir(parents=True)
    garbage = b"this is not a database, it is /secret/path text " * 40
    (folder / "sense.db").write_bytes(garbage)
    said = "the record cannot be read as the cell's: gate sense run moves it aside and starts a new one"
    for command in every_command(folder):
        with pytest.raises(reports.Unreadable) as caught:
            command()
        assert str(caught.value) == said
    monkeypatch.setenv("GATE_HOME", str(home))
    (tmp_path / "rules.json").write_text(rules_text())
    for argv in (["status"], ["report", "--day", "2026-12-20"], ["eval", "--rules", str(tmp_path / "rules.json")]):
        assert main(["sense", *argv]) == 23
        out, err = capsys.readouterr()
        assert out == "" and " ".join(err.split()).endswith(f" gate: {said}")
    assert (folder / "sense.db").read_bytes() == garbage
    assert sorted(p.name for p in folder.iterdir()) == ["sense.db"]


def test_a_record_of_a_newer_version_is_called_that(folder):
    """A person who went back a version must not be told that the record is broken."""
    build(folder, five_days())
    conn = sqlite3.connect(folder / "sense.db", isolation_level=None)
    conn.execute(f"PRAGMA user_version = {store.SCHEMA + 1}")
    conn.close()
    for command in every_command(folder):
        with pytest.raises(reports.Unreadable) as caught:
            command()
        assert str(caught.value) == ("the record was written by a newer version of the gate; this version's run moves"
                                     " it aside")


def test_a_busy_record_is_said_to_be_busy(folder, monkeypatch):
    build(folder, five_days())
    monkeypatch.setattr(store, "WAIT", 0.05)
    holder = sqlite3.connect(folder / "sense.db", isolation_level=None)
    holder.execute("PRAGMA locking_mode = EXCLUSIVE")
    holder.execute("BEGIN IMMEDIATE")
    holder.execute("INSERT INTO meta(key, value) VALUES ('k', 'v')")
    holder.execute("COMMIT")
    try:
        for command in every_command(folder):
            with pytest.raises(reports.Unreadable, match=r"^the record cannot be read now \(SQLITE_BUSY\)$"):
                command()
    finally:
        holder.close()


@pytest.mark.parametrize("error, said", [
    (sqlite3.OperationalError("unable to open database file: /secret/path"), "the record cannot be read now"),
    (PermissionError(13, "Permission denied", "/secret/path"), "the system refused (EACCES)"),
    (NotADirectoryError(20, "not a real folder", "/secret/path"), "the system refused (ENOTDIR)")])
def test_an_error_is_said_without_its_own_text(folder, monkeypatch, error, said):
    build(folder, five_days())

    def refuse(cls, folder):
        raise error

    monkeypatch.setattr(Store, "open_readonly", classmethod(refuse))
    for command in every_command(folder):
        with pytest.raises(reports.Unreadable) as caught:
            command()
        assert said in str(caught.value) and "secret" not in str(caught.value)


@pytest.mark.parametrize("error, said", [
    (OverflowError("9" * 30), "a value in it is damaged"), (ValueError("/secret/path"), "a value in it is damaged"),
    (TypeError("/secret/path"), "a value in it is damaged"), (RecursionError(), "a value in it is damaged"),
    (store.StoreBroken("the record is broken: DatabaseError"), "as the cell's"),
    (sqlite3.OperationalError("disk I/O error"), "now (OperationalError)"), (OSError(5, "no"), "refused (EIO)")])
def test_what_fails_while_the_record_is_read_is_an_unreadable_record(folder, error, said):
    build(folder, five_days())
    with pytest.raises(reports.Unreadable) as caught, reports._opened(folder) as st:
        raise error
    assert said in str(caught.value) and "secret" not in str(caught.value)
    with pytest.raises(sqlite3.ProgrammingError):                      # and the record is closed
        st.first_ts()


DAMAGE = {
    "a time that fits no clock": ("UPDATE meta SET value = '9999999999999999999999999' WHERE key = 'last_tick'", "sr"),
    "a reset in no year": ("INSERT INTO meta(key, value) VALUES ('reset_at', '100000000000000000')", "sr"),
    "a cutoff that is no number": ("INSERT INTO meta(key, value) VALUES ('pruned_before', 'soon')", "re"),
    "a measurement in no year": ("INSERT OR REPLACE INTO meta(key, value) VALUES ('cost_at', '100000000000000000')",
                                 "s"),
    "a score that is text": ("UPDATE verdicts SET score = 'high'", "sr"),
    "a level nobody knows": ("UPDATE verdicts SET verdict = 'would_explode'", "sr"),
    "facts that are no list": ("UPDATE verdicts SET facts = 'null'", "sr"),
    "facts that are no JSON": ("UPDATE verdicts SET facts = '{'", "sr"),
    "facts that are no text": ("UPDATE verdicts SET facts = '[1]'", "sr"),
    "a verdict's subject that is no text": ("UPDATE verdicts SET subject = x'00ff'", "sr"),
    "a sign-in in no year": ("INSERT INTO events(ts, kind, subject, attrs) VALUES (-4611686018427387904, 'signin',"
                             " 'signin:x@y', '{}')", "e"),
    "a gap in no year": ("INSERT INTO events(ts, kind, subject, attrs) VALUES (4611686018427387904, 'gap', 'observer',"
                         " '{\"from\": 5, \"to\": 6}')", "sre"),
}


@pytest.mark.parametrize("name", DAMAGE)
def test_a_damaged_value_is_an_unreadable_record(folder, name):
    statement, commands = DAMAGE[name]
    build(folder, five_days())
    conn = sqlite3.connect(folder / "sense.db")
    conn.execute("DELETE FROM meta WHERE key = 'pruned_before'")       # so that eval starts at the first event
    conn.execute(statement)
    conn.commit()
    conn.close()
    for letter, command in zip("sre", every_command(folder), strict=True):
        if letter in commands:
            with pytest.raises(reports.Unreadable, match="^the record cannot be read: a value in it is damaged$"):
                command()
        else:
            command()


@pytest.mark.parametrize("value", ["then", "", "1_000", "12.5", "9" * 5000])
def test_a_number_that_cannot_be_read_is_counted_and_nothing_is_said_for_it(folder, value):
    """Where a line only informs, one bad row does not take the whole page away."""
    keys = {"reset_at": "reset", "clock_offset": "the clock was set", "last_count": "processes", "stretch": "slowed",
            "cost_permille": "measured at"}
    build(folder, five_days())
    with opened(folder) as st:
        for key in keys:
            st.meta_set(key, "2")
    text = reports.status(folder, at(6))
    assert all(words in text for words in keys.values()) and "could not be read" not in text
    with opened(folder) as st:
        for key in keys:
            st.meta_set(key, value)
    text = reports.status(folder, at(6))
    assert not any(words in text for words in keys.values()) and "cost: not measured yet" in text.splitlines()
    assert "rows of the record that could not be read: 5 (they are missing here)" in unfolded(text)
    assert "rows of the record that could not be read: 1 (they are missing here)" in head(report(folder, 4))


def test_events_whose_attributes_have_other_types_stop_no_command(folder):
    odd = [["a", "b"], 7, True, None, "\x1b[31m\n", ""]
    names = {
        "exec_start": ("cls", "location", "path", "script", "script_path", "script_location", "script_how"),
        "connection": ("remote", "direction", "more"),
        "startup_item": ("change", "scope", "readable", "why", "label", "program", "program_location", "script",
                         "inline"),
        "signin": ("tty", "when"), "gate_file": ("change",), "organ_failure": ("why", "scope"), "gap": ("from",),
        "clock_set": ("by",), "clock_back": ("from", "to"), "pace": ("stretch",)}
    subjects = ("", ":", "program:", "program:code:", "script:", "startup:", "signin:", "gatefile:", "organ:",
                "nothing")
    build(folder, [(at(0, 9), [signin(at(0, 9))])])
    with opened(folder) as st:
        for kind, fields in names.items():
            for value in odd:
                st.add_event(Event(at(4, 9), kind, f"program:code:{value!r}", dict.fromkeys(fields, value)))
                st.add_event(Event(at(4, 9), kind, "startup:x", {**dict.fromkeys(fields, value), "readable": True}))
            for subject in subjects:
                st.add_event(Event(at(4, 9), kind, subject, {}))
    for page in (reports.status(folder, at(4, 9, 30)), report(folder, 4, every=True),
                 reports.evaluation(folder, LOUD, None)[0]):
        assert_plain(page)


# --- the day asked for -----------------------------------------------------------------------------------------------

def test_day_bounds():
    assert reports.day_bounds("2027-01-15") == (D0, D0 + DAY)
    for wrong in ("20-12-2026", "2026-02-30", "2026-1-2", "", "today", "٢٠٢٦-01-01", None, "2027-01-15\n"):
        with pytest.raises(ValueError, match="^a day is written YYYY-MM-DD$"):
            reports.day_bounds(wrong)


def test_a_report_for_a_day_that_is_no_day_is_refused(tmp_path):
    with pytest.raises(ValueError):
        reports.report(tmp_path / "sense", "20-12-2026", D0)


def test_the_first_and_the_last_day_a_date_can_name(folder):
    build(folder, five_days())
    assert head(reports.report(folder, "0001-01-01", at(6)))[1].startswith("before the record began")
    assert head(reports.report(folder, "9999-12-31", at(6)))[1] == "that day has not come yet"


def test_the_reports_say_utc_whatever_the_time_zone(folder, monkeypatch):
    build(folder, five_days())
    before = [command() for command in every_command(folder)]
    try:
        with monkeypatch.context() as patch:
            patch.setenv("TZ", "Etc/GMT-3")
            time.tzset()
            assert time.localtime(D0).tm_hour == 3
            assert [command() for command in every_command(folder)] == before
    finally:
        time.tzset()
