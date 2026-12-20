"""The sense record: creation, waiting, migration, recovery. Everything here lives under tmp_path."""

import contextlib
import hashlib
import os
import signal
import sqlite3
import stat
import subprocess
import sys
import time

import pytest

from tesseract_gate.sense import RETAIN_DAYS, store
from tesseract_gate.sense.model import Event
from tesseract_gate.sense.store import Store, StoreBroken

DAY = 86_400


@contextlib.contextmanager
def alarm(seconds=5):
    """Fail the test instead of hanging when something blocks."""
    def fired(signum, frame):
        raise TimeoutError("the alarm fired: something hung")

    previous = signal.signal(signal.SIGALRM, fired)
    signal.alarm(seconds)
    try:
        yield
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)


HOLD = r"""
import sqlite3, sys, time
conn = sqlite3.connect(sys.argv[1], isolation_level=None, timeout=0)
conn.execute("BEGIN EXCLUSIVE")
print("held", flush=True)
time.sleep(float(sys.argv[2]))
conn.execute("COMMIT")
conn.close()
"""


@contextlib.contextmanager
def held(db, seconds):
    """Another process holds an exclusive transaction on the database for a while."""
    child = subprocess.Popen([sys.executable, "-c", HOLD, str(db), str(seconds)], stdout=subprocess.PIPE, text=True)
    try:
        assert child.stdout.readline().strip() == "held"
        yield child
    finally:
        child.wait(timeout=10)
        child.stdout.close()


def mode(path):
    return stat.S_IMODE(os.lstat(path).st_mode)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def peek(folder, sql, *params):
    """Read the record through a connection of the test's own, past the Store's interface."""
    conn = sqlite3.connect(f"file:{folder / 'sense.db'}?mode=ro", uri=True)
    try:
        return conn.execute(sql, params).fetchall()
    finally:
        conn.close()


def event(ts, kind="exec_start", subject="program:platform:com.apple.ls", **attrs):
    return Event(ts, kind, subject, attrs)


@pytest.fixture
def folder(tmp_path):
    return tmp_path / "sense"


def test_store_is_private(folder):
    previous = os.umask(0)
    try:
        record = Store.open(folder)
        record.add_event(event(1))
        assert mode(folder) == 0o700
        assert mode(folder / "sense.db") == 0o600
        assert mode(folder / "create.lock") == 0o600
        assert mode(folder / "sense.db-wal") == 0o600
        assert mode(folder / "sense.db-shm") == 0o600
        record.close()
        lock = store.run_lock(folder)
        assert mode(folder / "run.lock") == 0o600
        os.close(lock)
    finally:
        os.umask(previous)


def test_a_wider_folder_and_file_are_narrowed(folder):
    Store.open(folder).close()
    os.chmod(folder, 0o755)
    os.chmod(folder / "sense.db", 0o644)
    Store.open(folder).close()
    assert mode(folder) == 0o700
    assert mode(folder / "sense.db") == 0o600


OPEN = "import sys; from pathlib import Path; from tesseract_gate.sense.store import Store; Store.open(Path(sys.argv[1])).close()"


def test_two_processes_create_together(tmp_path):
    for round_ in range(8):
        folder = tmp_path / f"round{round_}" / "sense"
        folder.parent.mkdir()
        children = []
        try:
            with alarm(5):
                children = [subprocess.Popen([sys.executable, "-c", OPEN, str(folder)], stderr=subprocess.PIPE)
                            for _ in range(4)]
                results = [(child.wait(), child.stderr.read().decode()) for child in children]
        finally:
            for child in children:
                if child.poll() is None:
                    child.terminate()
                    child.wait()
                child.stderr.close()
        assert [code for code, _ in results] == [0, 0, 0, 0], results
        assert peek(folder, "PRAGMA user_version") == [(store.SCHEMA,)]
        assert peek(folder, "PRAGMA journal_mode") == [("wal",)]


def test_busy_is_waited_for_not_broken(folder):
    Store.open(folder).close()
    with alarm(5), held(folder / "sense.db", 1.0):
        started = time.monotonic()
        record = Store.open(folder, wait=5)
        waited = time.monotonic() - started
    record.add_event(event(1))
    record.close()
    assert waited >= 0.5, "the open did not meet the other process's lock"


def test_busy_past_the_wait_is_operational_error_not_broken(folder):
    Store.open(folder).close()
    with alarm(5), held(folder / "sense.db", 2.5):
        started = time.monotonic()
        with pytest.raises(sqlite3.OperationalError, match="locked") as caught:
            Store.open(folder, wait=0.5)
        waited = time.monotonic() - started
    assert not isinstance(caught.value, StoreBroken)
    assert 0.4 <= waited < 2.0
    Store.open(folder).close()                    # nothing was harmed


def test_garbage_file_is_store_broken(folder):
    folder.mkdir(mode=0o700)
    (folder / "sense.db").write_bytes(b"not a database")
    with pytest.raises(StoreBroken):
        Store.open(folder)
    with pytest.raises(StoreBroken):
        Store.open_readonly(folder)
    assert (folder / "sense.db").read_bytes() == b"not a database"


def test_a_malformed_file_is_store_broken(folder):
    record = Store.open(folder)
    record.add_event(event(1))
    record.close()
    data = bytearray((folder / "sense.db").read_bytes())
    data[100:4096] = b"\xa5" * (4096 - 100)       # page 1 past the header: the schema itself
    (folder / "sense.db").write_bytes(bytes(data))
    with pytest.raises(StoreBroken):
        Store.open(folder)
    with pytest.raises(StoreBroken):
        Store.open_readonly(folder)


def test_newer_schema_is_store_broken(folder):
    Store.open(folder).close()
    conn = sqlite3.connect(folder / "sense.db")
    conn.execute(f"PRAGMA user_version = {store.SCHEMA + 1}")
    conn.commit()
    conn.close()
    with pytest.raises(StoreBroken):
        Store.open(folder)
    with pytest.raises(StoreBroken):
        Store.open_readonly(folder)
    assert peek(folder, "PRAGMA user_version") == [(store.SCHEMA + 1,)]


def test_migration_keeps_the_data(folder, monkeypatch):
    first = event(5, path="/bin/ls")
    record = Store.open(folder)
    record.add_event(first)
    record.touch("program:a", "program", 5)
    record.close()

    def add_notes(conn):
        conn.execute("CREATE TABLE notes(note TEXT)")

    monkeypatch.setattr(store, "SCHEMA", 2)
    monkeypatch.setitem(store.MIGRATIONS, 2, add_notes)
    record = Store.open(folder)
    assert list(record.events()) == [first]
    assert record.first_seen("program:a") == 5
    record.close()
    assert peek(folder, "PRAGMA user_version") == [(2,)]
    assert peek(folder, "SELECT name FROM sqlite_master WHERE name = 'notes'") == [("notes",)]


def test_a_failed_migration_changes_nothing(folder, monkeypatch):
    Store.open(folder).close()

    def add_notes(conn):
        conn.execute("CREATE TABLE notes(note TEXT)")

    def fail(conn):
        raise RuntimeError("step 3 failed")

    monkeypatch.setattr(store, "SCHEMA", 3)
    monkeypatch.setitem(store.MIGRATIONS, 2, add_notes)
    monkeypatch.setitem(store.MIGRATIONS, 3, fail)
    with pytest.raises(RuntimeError):
        Store.open(folder)
    assert peek(folder, "PRAGMA user_version") == [(1,)]
    assert peek(folder, "SELECT name FROM sqlite_master WHERE name = 'notes'") == []


def records(folder):
    return sorted(p.name for p in folder.iterdir() if p.name.startswith("sense.db"))


def test_move_aside_takes_the_side_files(folder):
    folder.mkdir(mode=0o700)
    names = ("sense.db", "sense.db-wal", "sense.db-shm")
    for name in names:
        (folder / name).write_bytes(f"first {name}".encode())
    moved = store.move_aside(folder, 1_700_000_000)
    assert moved == folder / "sense.db.broken-1700000000"
    assert records(folder) == ["sense.db.broken-1700000000",
                                                        "sense.db.broken-1700000000-shm",
                                                        "sense.db.broken-1700000000-wal"]
    for name in names:
        assert (folder / name.replace("sense.db", "sense.db.broken-1700000000")).read_bytes() == f"first {name}".encode()

    for name in names:                              # the same second again: the taken name is not overwritten
        (folder / name).write_bytes(f"second {name}".encode())
    again = store.move_aside(folder, 1_700_000_000)
    assert again == folder / "sense.db.broken-1700000000.1"
    assert len(records(folder)) == 6
    for name in names:
        assert (folder / name.replace("sense.db", "sense.db.broken-1700000000")).read_bytes() == f"first {name}".encode()
        assert (folder / name.replace("sense.db", "sense.db.broken-1700000000.1")).read_bytes() == \
            f"second {name}".encode()

    (folder / "sense.db").write_bytes(b"third")    # no side files: only the main file moves
    assert store.move_aside(folder, 1_700_000_001) == folder / "sense.db.broken-1700000001"
    assert not (folder / "sense.db").exists()
    assert len(records(folder)) == 7


def test_events_round_trip_in_order(folder):
    record = Store.open(folder)
    given = [
        event(30, path="/bin/ls", count=3, ok=True, gone=None, names=["a", "ü"]),
        event(10, kind="connection", subject="program:code:ab", remote="[::1]:443"),
        event(30, subject="script:path:/tmp/x\\xff.sh"),
        event(20, kind="organ_failure", subject="organ:startup", why="listing failed"),
    ]
    ids = [record.add_event(e) for e in given]
    assert ids == sorted(ids) and len(set(ids)) == 4
    in_order = [given[1], given[3], given[0], given[2]]
    assert list(record.events()) == in_order
    assert list(record.events(since=20)) == in_order[1:]
    assert list(record.events(until=30)) == in_order[:2]
    assert list(record.events(since=20, until=30)) == [given[3]]
    assert list(record.events(kinds=["exec_start"])) == [given[0], given[2]]
    assert list(record.events(kinds=["connection", "organ_failure"])) == [given[1], given[3]]
    assert list(record.events(kinds=[])) == []
    record.close()
    reopened = Store.open(folder)
    got = list(reopened.events())
    assert got == in_order
    assert got[2].attrs["names"] == ["a", "ü"] and got[2].attrs["ok"] is True and got[2].attrs["gone"] is None
    reopened.close()


def test_touch_counts_distinct_days_and_ignores_a_clock_moving_back(folder):
    record = Store.open(folder)

    def row():
        return peek(folder, "SELECT first_seen, last_seen, days_seen FROM entities WHERE key = 'program:a'")[0]

    start = 10 * DAY + 10
    assert record.touch("program:a", "program", start) is True
    assert record.touch("program:a", "program", 10 * DAY + 86_000) is False     # the same UTC day
    assert row() == (start, 10 * DAY + 86_000, 1)
    assert record.touch("program:a", "program", 11 * DAY) is False              # a new UTC day, 400 s later
    assert row() == (start, 11 * DAY, 2)
    assert record.touch("program:a", "program", 5 * DAY) is False               # the clock moved back
    assert row() == (start, 11 * DAY, 2)
    assert record.touch("program:a", "program", 6 * DAY) is False               # still behind
    assert row() == (start, 11 * DAY, 2)
    assert record.touch("program:a", "program", 11 * DAY + 5) is False
    assert row() == (start, 11 * DAY + 5, 2)
    assert record.touch("program:a", "program", 14 * DAY) is False
    assert row() == (start, 14 * DAY, 3)
    assert record.touch("startup:/x.plist", "startup", 12 * DAY) is True
    assert record.first_seen("program:a") == start
    assert record.first_seen("program:none") is None
    assert record.entities_before(start) == {}
    assert record.entities_before(start + 1) == {"program:a": start}
    assert record.entities_before(15 * DAY) == {"program:a": start, "startup:/x.plist": 12 * DAY}
    record.close()


def test_snapshot_replaces_one_organ_only(folder):
    record = Store.open(folder)
    record.snapshot_set("startup", {"a": "1", "b": "2"})
    record.snapshot_set("self", {"a": "x"})
    record.snapshot_set("startup", {"c": "3"})
    assert record.snapshot_get("startup") == {"c": "3"}
    assert record.snapshot_get("self") == {"a": "x"}
    assert record.snapshot_get("signins") == {}
    with pytest.raises(sqlite3.Error):
        record.snapshot_set("startup", {"d": "4", "e": object()})              # fails half way
    assert record.snapshot_get("startup") == {"c": "3"}
    record.snapshot_set("startup", {})
    assert record.snapshot_get("startup") == {}
    assert record.snapshot_get("self") == {"a": "x"}
    record.close()


def test_meta_round_trip(folder):
    record = Store.open(folder)
    assert record.meta_get("started") is None
    record.meta_set("started", "1")
    record.meta_set("started", "2")
    assert record.meta_get("started") == "2"
    record.close()


def test_verdicts_round_trip(folder):
    record = Store.open(folder)
    record.add_verdict(20, "program:b", 3, "would_alert", ["new_identity", "new_destination"], "rules-1")
    record.add_verdict(10, "program:a", 1, "quiet", [], "rules-1")
    rows = record.verdicts(0, 100)
    assert [(r["ts"], r["subject"], r["score"], r["verdict"], r["rules_id"]) for r in rows] == [
        (10, "program:a", 1, "quiet", "rules-1"), (20, "program:b", 3, "would_alert", "rules-1")]
    assert rows[1]["facts"] == '["new_identity","new_destination"]'
    assert [r["ts"] for r in record.verdicts(10, 20)] == [10]
    record.close()


def test_prune_removes_old_events_and_keeps_entities(folder):
    record = Store.open(folder)
    now = 100 * DAY
    edge = now - RETAIN_DAYS * DAY
    old = edge - 1
    for ts in (old, edge, now):
        record.add_event(event(ts))
    record.add_verdict(old, "program:a", 1, "quiet", [], "r")
    record.add_verdict(now, "program:a", 1, "quiet", [], "r")
    record.touch("program:a", "program", old)
    assert record.prune(now) == 2
    assert [e.ts for e in record.events()] == [edge, now]
    assert [r["ts"] for r in record.verdicts(0, now + 1)] == [now]
    assert record.first_seen("program:a") == old
    assert record.entities_before(now) == {"program:a": old}
    assert record.prune(now) == 0
    record.close()


LOCK = "import sys; from pathlib import Path; from tesseract_gate.sense import store; print(store.run_lock(Path(sys.argv[1])))"


def test_run_lock_is_exclusive(folder):
    Store.open(folder).close()
    with alarm(5):
        first = store.run_lock(folder)
        assert isinstance(first, int)
        assert store.run_lock(folder) is None
        other = subprocess.run([sys.executable, "-c", LOCK, str(folder)], capture_output=True, text=True, timeout=5)
        assert other.stdout.strip() == "None", other.stderr
        os.close(first)
        second = store.run_lock(folder)
        assert isinstance(second, int)
        os.close(second)


def test_open_readonly_never_creates_or_writes(folder):
    assert Store.open_readonly(folder) is None
    assert not os.path.lexists(folder)
    folder.mkdir(mode=0o700)
    assert Store.open_readonly(folder) is None
    assert list(folder.iterdir()) == []

    (folder / "sense.db").write_bytes(b"")        # created, never set up: not yet a record
    assert Store.open_readonly(folder) is None
    assert sorted(p.name for p in folder.iterdir()) == ["sense.db"]
    (folder / "sense.db").unlink()

    seen = event(7, path="/bin/ls")
    record = Store.open(folder)
    record.add_event(seen)
    record.close()
    before = digest(folder / "sense.db")
    names = {p.name for p in folder.iterdir()}
    reader = Store.open_readonly(folder)
    assert list(reader.events()) == [seen]
    with pytest.raises(sqlite3.OperationalError):
        reader.add_event(event(8))
    with pytest.raises(sqlite3.OperationalError):
        reader.meta_set("k", "v")
    reader.close()
    assert digest(folder / "sense.db") == before
    # SQLite needs the shared-memory index to read a WAL database safely; it may create it and an empty log.
    created = {p.name for p in folder.iterdir()} - names
    assert created <= {"sense.db-wal", "sense.db-shm"}
    if (folder / "sense.db-wal").exists():
        assert (folder / "sense.db-wal").stat().st_size == 0
    for name in created:
        assert mode(folder / name) == 0o600


ATTEMPT = r"""
import sys
from pathlib import Path
from tesseract_gate.sense.store import Store, StoreBroken
try:
    getattr(Store, sys.argv[2])(Path(sys.argv[1]))
except StoreBroken:
    print("StoreBroken")
except Exception as error:
    print(type(error).__name__)
else:
    print("opened")
"""


def attempt(folder, opener):
    """Open in a child process: a FIFO blocks inside SQLite's C code, which retries EINTR, so no alarm reaches it."""
    with alarm(5):
        child = subprocess.run([sys.executable, "-c", ATTEMPT, str(folder), opener], capture_output=True, text=True,
                               timeout=4)
    return child.stdout.strip() or child.stderr


def test_a_link_or_fifo_in_the_stores_place_is_refused(tmp_path, folder):
    outside = tmp_path / "outside.db"
    outside.write_bytes(b"")
    folder.mkdir(mode=0o700)
    db = folder / "sense.db"
    with alarm(5):
        db.symlink_to(outside)
        for opener in (Store.open, Store.open_readonly):
            with pytest.raises(StoreBroken):
                opener(folder)
        assert outside.read_bytes() == b""
        assert sorted(p.name for p in tmp_path.iterdir()) == ["outside.db", "sense"]
        db.unlink()

        db.symlink_to(tmp_path / "nowhere.db")      # a dangling link is not followed into a new file
        for opener in (Store.open, Store.open_readonly):
            with pytest.raises(StoreBroken):
                opener(folder)
        assert not os.path.lexists(tmp_path / "nowhere.db")
        db.unlink()

        os.mkfifo(db)
        assert attempt(folder, "open") == "StoreBroken"
        assert attempt(folder, "open_readonly") == "StoreBroken"
        assert stat.S_ISFIFO(os.lstat(db).st_mode)
        db.unlink()

        db.mkdir()
        for opener in (Store.open, Store.open_readonly):
            with pytest.raises(StoreBroken):
                opener(folder)
        db.rmdir()

    real = tmp_path / "real"
    real.mkdir(mode=0o700)
    linked = tmp_path / "linked"
    linked.symlink_to(real)
    for opener in (Store.open, Store.open_readonly):
        with pytest.raises(NotADirectoryError):
            opener(linked)
    assert list(real.iterdir()) == []
    afile = tmp_path / "afile"
    afile.write_bytes(b"x")
    for opener in (Store.open, Store.open_readonly):
        with pytest.raises(NotADirectoryError):
            opener(afile)
    assert afile.read_bytes() == b"x"


def test_a_link_or_fifo_in_a_side_files_place_is_refused(tmp_path, folder):
    record = Store.open(folder)
    record.add_event(event(1))
    record.close()
    outside = tmp_path / "outside"
    outside.write_bytes(b"")
    for suffix in ("-wal", "-shm"):
        side = folder / f"sense.db{suffix}"
        assert not os.path.lexists(side)
        side.symlink_to(outside)
        with alarm(5):
            for opener in (Store.open, Store.open_readonly):
                with pytest.raises(StoreBroken):
                    opener(folder)
        assert outside.read_bytes() == b""
        side.unlink()
        os.mkfifo(side)
        assert attempt(folder, "open") == "StoreBroken"
        assert attempt(folder, "open_readonly") == "StoreBroken"
        side.unlink()
    record = Store.open(folder)
    assert [e.ts for e in record.events()] == [1]
    record.close()
