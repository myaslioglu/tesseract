"""One story, told four ways. Ten days of a made-up Mac, `sense_fixtures/stream.json`, are scored by one engine; by the
real observer, which is started anew every morning and goes on from its record; by a replay of that record; and are read
by the owner in the report of day 6. All four must say the same. Then a record of forty days, whose oldest events a
prune has deleted, is replayed.

The rules are the shipped ones: what they make of this story is what they are for. Nothing here needs macOS.
"""

from __future__ import annotations

import contextlib
import dataclasses
import itertools
import json
import time
from collections import deque
from pathlib import Path

import pytest
from sense_fixtures import make_stream
from sense_fixtures.make_stream import CONVERTER, CONVERTER_ITEM, DAY, DAY0, GAME, MINUTE, UNSIGNED_UPDATER
from sense_helpers import stored_verdicts

from tesseract_gate.sense import INTERVALS, evaluate, evidence, reports, rules
from tesseract_gate.sense.model import CLASSES, LOCATIONS, Event
from tesseract_gate.sense.observer import Clock, Observer
from tesseract_gate.sense.store import Store

RULES = rules.load(None)
ORGAN_OF = {"exec_start": "executions", "exec_end": "executions", "connection": "connections", "gate_file": "self",
            "startup_item": "startup", "signin": "signins"}


def told(days: int = make_stream.DAYS) -> list[Event]:
    return [Event(**event) for event in make_stream.events(days)]


def day_of(ts: int) -> int:
    return (ts - DAY0) // DAY


def one_engine(events, rule_set=RULES) -> list[evidence.Verdict]:
    engine = evidence.Engine(rule_set)
    return [verdict for event in events for verdict in engine.apply(event).verdicts]


# --- the observer that was there -------------------------------------------------------------------------------------

class Organ:
    """Tells the story's events of one organ when it is asked. An event that it can tell only late, because the observer
    did not find it due, then stands in the record at another time than in the story."""

    def __init__(self, events) -> None:
        self.left = deque(events)

    def poll(self, now: int) -> list[Event]:
        due = []
        while self.left and self.left[0].ts <= now:
            due.append(dataclasses.replace(self.left.popleft(), ts=now))
        return due

    def snapshot(self) -> dict[str, str]:
        return {}


def ticks(events, watched: bool):
    """A day's ticks, from its first event on: one a second while something happens, and in a longer quiet one a minute,
    or none when nobody watches then. The minutes count from the first event, as the organs' intervals do."""
    for event, following in itertools.pairwise(events):
        yield event.ts
        if following.ts - event.ts < 10 * MINUTE:
            yield from range(event.ts + 1, following.ts)
        elif watched:
            yield from range(event.ts + MINUTE - (event.ts - events[0].ts) % MINUTE, following.ts, MINUTE)
    yield events[-1].ts


def lived(folder: Path, events, *, watched: bool = False, mornings: bool = True) -> Path:
    """The record of an observer over these events. With `mornings` it is stopped every evening and started again on its
    record with each day's first event."""
    organs = {name: Organ([event for event in events if ORGAN_OF.get(event.kind, event.subject[6:]) == name])
              for name in INTERVALS}
    wall = [0]
    clock = Clock(lambda: wall[0], lambda: wall[0] - DAY0, lambda: wall[0] - DAY0)
    record = watcher = None
    for _, its in itertools.groupby(events, key=lambda event: day_of(event.ts)):
        for wall[0] in ticks(list(its), watched):
            if watcher is None:
                record = Store.open(folder)
                record._conn.execute("PRAGMA synchronous = OFF")       # thousands of small writes, and no power cut
                watcher = Observer(folder, record, organs, RULES, clock)
            watcher.tick()
        if mornings:
            watcher.save()
            record.close()
            watcher = None
    if watcher is not None:
        watcher.save()
        record.close()
    assert not any(organ.left for organ in organs.values())
    return folder


@contextlib.contextmanager
def opened(folder: Path):
    with contextlib.closing(Store.open_readonly(folder)) as record:
        yield record


# --- the story -------------------------------------------------------------------------------------------------------

STORY = [                       # what the days after the baseline bring: day, time, verdict, on whom, for which facts
    (4, "16:08:15", "would_alert", "script:path:/Users/alice/Downloads/convert.py",
     ("new_code", "new_destination", "user_writable_start")),
    (5, "18:15:00", "would_alert", "signin:alice@198.51.100.23", ("new_signin_source",)),
    (6, "14:02:15", "would_alert", CONVERTER["subject"], ("new_code", "new_destination", "user_writable_start")),
    (6, "14:05:00", "would_act", CONVERTER["subject"],
     ("new_code", "new_destination", "started_by_startup", "user_writable_start")),
    (6, "14:05:00", "would_alert", f"startup:{CONVERTER_ITEM}", ("startup_new", "startup_unreadable")),
    (7, "11:09:00", "would_alert", "gatefile:package", ("gate_file_changed",)),
    (8, "10:46:00", "would_alert", "startup:/Users/alice/Library/LaunchAgents/com.example.menu.plist",
     ("startup_new", "startup_unreadable"))]


def in_words(verdicts) -> list[tuple]:
    return [(day_of(v.ts), time.strftime("%H:%M:%S", time.gmtime(v.ts)), v.verdict, v.subject, v.facts)
            for v in verdicts]


def test_the_stream_is_what_its_generator_makes():
    assert make_stream.FILE.read_text(encoding="utf-8") == make_stream.text()
    stream = json.loads(make_stream.text())
    assert stream["events"] == make_stream.events() and stream["day0"] == DAY0


def test_the_stream_has_only_values_the_organs_know():
    starts = [event for event in told(40) if event.kind == "exec_start"]
    assert {event.attrs["cls"] for event in starts} <= set(CLASSES)
    assert {event.attrs[name] for event in starts for name in ("location", "script_location")} <= {*LOCATIONS, None}
    begun = {event.attrs["exec"]: {event.subject, event.attrs["script"]} for event in starts}
    assert len(begun) == len(starts)                                                   # each execution starts once
    assert all(event.subject in begun[event.attrs["exec"]] for event in told(40) if event.kind == "connection")


@pytest.fixture(scope="module")
def every_morning(tmp_path_factory) -> Path:
    """The record of the observer that watched all ten days, started anew every morning."""
    return lived(tmp_path_factory.mktemp("lived") / "sense", told(), watched=True)


def test_recorded_stream_end_to_end(tmp_path, every_morning):
    events = told()
    verdicts = one_engine(events)                                                      # 1: one engine
    assert in_words(v for v in verdicts if day_of(v.ts) >= 3) == STORY
    assert [day_of(v.ts) for v in verdicts if v.verdict == "would_act"] == [6]         # none in the baseline either
    for folder in (every_morning, lived(tmp_path / "never stopped", events, mornings=False)):
        with opened(folder) as record:
            assert [event for event in record.events() if event.subject != "observer"] == events
            assert stored_verdicts(record) == verdicts                                 # 2: the observer that was there
            for since in (None, DAY0):                                                 # 3: a replay of its record
                assert evaluate.replay(record, RULES, since) == verdicts
            days, judged = evaluate.summary(verdicts, record.started()), evaluate.judged(record, RULES)
        assert evaluate.meets_bar(days, judged) == (True, "is met: 7 days judged, 5 with verdicts")
        assert reports.evaluation(folder, RULES, None)[1] is True


def test_the_report_of_day_six_names_the_program(every_morning):
    """4: what the owner reads. The nights apart, that day was watched from beginning to end."""
    now, that_day = DAY0 + 9 * DAY + 20 * 60 * MINUTE, sum(day_of(event.ts) == 6 for event in told())
    page = reports.report(every_morning, "2027-03-07", now)
    assert page.split("\n\n")[0].splitlines() == [
        "gate sense report for 2027-03-07 (UTC): 2 would alert, 1 of them would act", "gaps: 2",
        "  not watched from 00:00 to 07:32", "  not watched from 19:42 to 24:00",
        f"events that day: {that_day + 1}"]                                            # with the gap of the night
    words, path = " ".join(page.split()), "/Users/alice/Downloads/converter/converter"
    assert f'would act code {CONVERTER["subject"][13:29]} at "{path}", score 110: new_code, new_destination,' \
           " started_by_startup, user_writable_start" in words
    assert f'would alert startup item "{CONVERTER_ITEM}", score 70: startup_new, startup_unreadable' in words
    words = " ".join(reports.report(every_morning, "2027-03-05", now).split())         # the script of day 4
    assert "(UTC): 1 would alert, 0 of them would act" in words
    assert 'would alert script "/Users/alice/Downloads/convert.py" (not hashed)' in words


ADDED = {"exec_start": ("cdhash", "claimed_identifier"), "connection": ("exec",)}        # later than the first records


def test_an_older_record_and_one_that_says_more_are_scored_and_read_alike(tmp_path, every_morning):
    """What was added to the record is for whoever reads it later. The engine makes nothing of it, nor of how often the
    cell looked; and a record that was written before that gives the same pages."""
    older = [dataclasses.replace(event, attrs={name: value for name, value in event.attrs.items()
                                               if name not in ADDED.get(event.kind, ())}) for event in told()]
    slowed = [change for event in told() for change in (event, Event(event.ts, "pace", "observer", {"stretch": 2}))]
    assert older != told() and one_engine(older) == one_engine(slowed) == one_engine(told())
    folder, now = lived(tmp_path / "sense", older, watched=True), DAY0 + 9 * DAY + 20 * 60 * MINUTE
    with opened(folder) as record:
        assert list(record.events()) != list(told()) and record.bad_rows == 0
        assert stored_verdicts(record) == evaluate.replay(record, RULES) == one_engine(told())
    for day in range(10):
        date = time.strftime("%Y-%m-%d", time.gmtime(DAY0 + day * DAY))
        assert reports.report(folder, date, now, every=True) == reports.report(every_morning, date, now, every=True)
    assert reports.evaluation(folder, RULES, None, now) == reports.evaluation(every_morning, RULES, None, now)


@pytest.mark.parametrize("minutes", [-30, 30])
def test_the_story_does_not_hang_on_the_windows_edge(minutes):
    """What is repeated every day comes back an hour before its evidence expires; so a little more or less of a window
    changes nothing, and a failure of the tests above means another thing."""
    other = dataclasses.replace(RULES, window=RULES.window + minutes * 60)
    assert one_engine(told(40), other) == one_engine(told(40))


def test_a_record_of_forty_days_replays_as_it_was_lived(tmp_path):
    """The observer has deleted what is older than thirty days, all but the state of the startup items. Two verdicts of
    the days after need what lies before the replay's beginning: the first a start in the hours before it; the second,
    on day 36, an item that was noticed on day 0 and never again."""
    events = told(40)
    folder = lived(tmp_path / "sense", events)
    with opened(folder) as record:
        cutoff, start = evaluate.pruned_before(record), evaluate.start(record, RULES)
        assert day_of(cutoff) == 9 and start == cutoff + RULES.window
        assert {(event.kind, event.subject) for event in record.events(until=cutoff)} == {
            ("startup_item", event.subject) for event in events if event.kind == "startup_item" and event.ts < cutoff}
        replayed = evaluate.replay(record, RULES)
        assert replayed == stored_verdicts(record, start) == [v for v in one_engine(events) if v.ts >= start]
    assert [(day_of(v.ts), v.subject) for v in replayed] == [(10, GAME["subject"]), (36, UNSIGNED_UPDATER["subject"])]
    first, second = replayed
    began, = [event.ts for event in events if event.subject == first.subject and event.kind == "exec_start"]
    assert cutoff < began < start < first.ts and "new_code" in first.facts
    assert "started_by_startup" in second.facts
