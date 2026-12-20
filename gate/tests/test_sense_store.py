"""The sense record: creation, waiting, migration, recovery. Everything here lives under tmp_path."""

import contextlib
import errno
import fcntl
import hashlib
import os
import signal
import sqlite3
import stat
import subprocess
import sys
import threading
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
import sqlite3, sys
conn = sqlite3.connect(sys.argv[1], isolation_level=None, timeout=0)
if sys.argv[2] == "file":                  # the whole file, readers too: exclusive locking mode
    conn.execute("PRAGMA locking_mode = EXCLUSIVE")
    conn.execute("BEGIN EXCLUSIVE")
    conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES ('held', '1')")
    conn.execute("COMMIT")
else:                                      # the write lock: an open exclusive transaction
    conn.execute("BEGIN EXCLUSIVE")
print("held", flush=True)
sys.stdin.readline()
if sys.argv[2] != "file":
    conn.execute("COMMIT")
conn.close()
"""


class Holder:
    """Another process holding a lock on the record until the test releases it."""

    def __init__(self, child):
        self.child = child
        self.released_at = None
        self.timer = None

    def release(self):
        if self.released_at is None:
            self.released_at = time.monotonic()
            self.child.stdin.write("\n")
            self.child.stdin.flush()

    def release_after(self, seconds):
        self.timer = threading.Timer(seconds, self.release)
        self.timer.start()


@contextlib.contextmanager
def held(db, how="write"):
    child = subprocess.Popen([sys.executable, "-c", HOLD, str(db), how], stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, text=True)
    holder = Holder(child)
    try:
        assert child.stdout.readline().strip() == "held"
        yield holder
    finally:
        if holder.timer is not None:
            holder.timer.cancel()
        holder.release()
        child.wait(timeout=10)
        child.stdin.close()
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


def test_narrowing_never_adds_a_bit(folder):
    Store.open(folder).close()
    os.chmod(folder / "sense.db", 0o440)
    try:
        record = Store.open(folder)
    except sqlite3.OperationalError:
        record = None
    assert mode(folder / "sense.db") == 0o400
    if record is not None:                    # the record was not made writable
        with pytest.raises(sqlite3.OperationalError):
            record.add_event(event(1))
        record.close()
    os.chmod(folder / "sense.db", 0o600)
    os.chmod(folder, 0o550)
    try:
        with pytest.raises((sqlite3.OperationalError, OSError)):
            Store.open(folder)
        assert mode(folder) == 0o500
    finally:
        os.chmod(folder, 0o700)


LOCK_STATE = r"""
import fcntl, os, sys
fd = os.open(sys.argv[1], os.O_RDWR)
try:
    fcntl.lockf(fd, fcntl.LOCK_EX | fcntl.LOCK_NB, 510, 0x40000002, 0)   # SQLite's shared-lock range
    print("free")
except OSError:
    print("held")
"""


def lock_state(db):
    """Ask the kernel, from another process, whether anyone holds SQLite's shared lock on the file."""
    child = subprocess.run([sys.executable, "-c", LOCK_STATE, str(db)], capture_output=True, text=True, timeout=5)
    return child.stdout.strip() or child.stderr


def test_a_second_open_keeps_the_first_ones_lock(folder):
    first = Store.open(folder)
    first.add_event(event(1))
    db = folder / "sense.db"
    assert lock_state(db) == "held"
    os.chmod(db, 0o644)                       # the second open narrows it, and must not open the file by hand
    second = Store.open(folder)
    assert mode(db) == 0o600
    assert lock_state(db) == "held"
    second.close()
    assert lock_state(db) == "held"
    first.close()
    assert lock_state(db) == "free"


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
    with alarm(5), held(folder / "sense.db") as holder:
        holder.release_after(0.5)
        record = Store.open(folder, wait=5)
        opened_at = time.monotonic()
    record.add_event(event(1))
    record.close()
    assert holder.released_at is not None and opened_at >= holder.released_at, "the open did not wait for the lock"


def test_busy_past_the_wait_is_operational_error_not_broken(folder):
    Store.open(folder).close()
    with alarm(5), held(folder / "sense.db") as holder:
        started = time.monotonic()
        with pytest.raises(sqlite3.OperationalError, match="locked") as caught:
            Store.open(folder, wait=0.5)
        waited = time.monotonic() - started
        assert holder.released_at is None
    assert not isinstance(caught.value, StoreBroken)
    assert waited >= 0.5
    Store.open(folder).close()                    # nothing was harmed


def test_a_write_waits_for_a_busy_record(folder):
    record = Store.open(folder, wait=5)
    with alarm(5), held(folder / "sense.db") as holder:
        holder.release_after(0.3)
        record.add_event(event(1))
        written_at = time.monotonic()
    assert holder.released_at is not None and written_at >= holder.released_at
    assert [e.ts for e in record.events()] == [1]
    record.close()


def test_a_reader_waits_for_a_busy_record(folder):
    record = Store.open(folder)
    record.add_event(event(1))
    record.close()
    with alarm(5), held(folder / "sense.db", "file") as holder:
        holder.release_after(0.3)
        reader = Store.open_readonly(folder)
        seen = [e.ts for e in reader.events()]
        read_at = time.monotonic()
    reader.close()
    assert holder.released_at is not None and read_at >= holder.released_at
    assert seen == [1]


def test_a_held_creation_lock_is_waited_for_then_operational_error(folder):
    Store.open(folder).close()
    fd = os.open(folder / "create.lock", os.O_RDWR)
    fcntl.flock(fd, fcntl.LOCK_EX)
    try:
        with alarm(5):
            started = time.monotonic()
            with pytest.raises(sqlite3.OperationalError, match="locked"):
                Store.open(folder, wait=0.3)
            waited = time.monotonic() - started
    finally:
        os.close(fd)
    assert waited >= 0.3
    Store.open(folder, wait=0.3).close()


def test_the_creation_lock_is_held_through_the_migration(folder, monkeypatch):
    Store.open(folder).close()
    tried = []

    def try_the_lock(conn):
        fd = os.open(folder / "create.lock", os.O_RDWR)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            tried.append("taken")
        except BlockingIOError:
            tried.append("refused")
        finally:
            os.close(fd)

    monkeypatch.setattr(store, "SCHEMA", 2)
    monkeypatch.setitem(store.MIGRATIONS, 2, try_the_lock)
    Store.open(folder).close()
    assert tried == ["refused"]


def test_lock_files_are_never_followed(tmp_path, folder):
    Store.open(folder).close()
    calls = [("create.lock", lambda: Store.open(folder, wait=0.3)),
             ("create.lock", lambda: store.move_aside(folder, 1)),
             ("run.lock", lambda: store.run_lock(folder))]
    for number, (name, call) in enumerate(calls):
        target = tmp_path / f"target{number}"
        lock = folder / name
        if os.path.lexists(lock):
            lock.unlink()
        lock.symlink_to(target)
        with pytest.raises(OSError):
            call()
        assert not os.path.lexists(target)
        lock.unlink()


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


def set_header(folder, *pragmas):
    conn = sqlite3.connect(folder / "sense.db", isolation_level=None)
    for pragma in pragmas:
        conn.execute(pragma).fetchall()
    conn.close()


def test_newer_schema_is_store_broken(folder):
    Store.open(folder).close()
    set_header(folder, f"PRAGMA user_version = {store.SCHEMA + 1}")
    with pytest.raises(StoreBroken):
        Store.open(folder)
    with pytest.raises(StoreBroken):
        Store.open_readonly(folder)
    assert peek(folder, "PRAGMA user_version") == [(store.SCHEMA + 1,)]


def test_a_negative_schema_is_store_broken(folder):
    Store.open(folder).close()
    set_header(folder, "PRAGMA user_version = -1")
    with pytest.raises(StoreBroken):
        Store.open(folder)
    with pytest.raises(StoreBroken):
        Store.open_readonly(folder)


def test_a_refused_record_is_not_changed(folder):
    record = Store.open(folder)
    record.add_event(event(1))
    record.close()
    set_header(folder, "PRAGMA journal_mode = DELETE", f"PRAGMA user_version = {store.SCHEMA + 1}")
    before = digest(folder / "sense.db")
    with pytest.raises(StoreBroken):
        Store.open(folder)
    assert digest(folder / "sense.db") == before
    assert peek(folder, "PRAGMA journal_mode") == [("delete",)]


def test_the_record_has_an_identity(folder):
    Store.open(folder).close()
    assert peek(folder, "PRAGMA application_id") == [(store.APPLICATION_ID,)]


def test_a_database_that_is_not_the_record_is_store_broken(folder):
    folder.mkdir(mode=0o700)
    db = folder / "sense.db"
    conn = sqlite3.connect(db, isolation_level=None)  # someone else's database, version 0, rollback mode
    conn.execute("CREATE TABLE photos(name TEXT)")
    conn.execute("INSERT INTO photos VALUES ('cat')")
    conn.close()
    before = digest(db)
    for opener in (Store.open, Store.open_readonly):
        with pytest.raises(StoreBroken):
            opener(folder)
    assert digest(db) == before
    assert peek(folder, "SELECT name FROM sqlite_master") == [("photos",)]

    set_header(folder, "PRAGMA user_version = 1")     # the right number does not make it the record
    for opener in (Store.open, Store.open_readonly):
        with pytest.raises(StoreBroken):
            opener(folder)


class RefusesWal:
    """A connection on a file system that answers the WAL request with another journal mode."""

    def __init__(self, conn):
        object.__setattr__(self, "_conn", conn)

    def __getattr__(self, name):
        return getattr(self._conn, name)

    def __setattr__(self, name, value):
        setattr(self._conn, name, value)

    def execute(self, sql, *args):
        if sql.replace(" ", "").upper().startswith("PRAGMAJOURNAL_MODE="):
            return self._conn.execute("PRAGMA journal_mode")
        return self._conn.execute(sql, *args)


def test_a_record_that_cannot_use_wal_is_operational_error(folder, monkeypatch):
    connect = sqlite3.connect
    monkeypatch.setattr(store.sqlite3, "connect", lambda *a, **k: RefusesWal(connect(*a, **k)))
    with pytest.raises(sqlite3.OperationalError, match="WAL") as caught:
        Store.open(folder)
    assert not isinstance(caught.value, StoreBroken)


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
    names = ("sense.db", "sense.db-wal", "sense.db-shm", "sense.db-journal")
    for name in names:
        (folder / name).write_bytes(f"first {name}".encode())
    moved = store.move_aside(folder, 1_700_000_000)
    assert moved == folder / "sense.db.broken-1700000000"
    assert records(folder) == ["sense.db.broken-1700000000", "sense.db.broken-1700000000-journal",
                               "sense.db.broken-1700000000-shm", "sense.db.broken-1700000000-wal"]
    for name in names:
        assert (folder / name.replace("sense.db", "sense.db.broken-1700000000")).read_bytes() == f"first {name}".encode()

    for name in names:                              # the same second again: the taken name is not overwritten
        (folder / name).write_bytes(f"second {name}".encode())
    again = store.move_aside(folder, 1_700_000_000)
    assert again == folder / "sense.db.broken-1700000000.1"
    assert len(records(folder)) == 8
    for name in names:
        assert (folder / name.replace("sense.db", "sense.db.broken-1700000000")).read_bytes() == f"first {name}".encode()
        assert (folder / name.replace("sense.db", "sense.db.broken-1700000000.1")).read_bytes() == \
            f"second {name}".encode()

    (folder / "sense.db").write_bytes(b"third")    # no side files: only the main file moves
    assert store.move_aside(folder, 1_700_000_001) == folder / "sense.db.broken-1700000001"
    assert not (folder / "sense.db").exists()
    assert len(records(folder)) == 9


def test_move_aside_without_the_main_file_takes_the_side_files(folder):
    folder.mkdir(mode=0o700)
    assert store.move_aside(folder, 5) is None            # nothing there: nothing moved
    for number, suffix in enumerate(("-wal", "-shm", "-journal")):
        side = folder / f"sense.db{suffix}"
        side.write_bytes(b"an old log")
        for opener in (Store.open, Store.open_readonly):  # a side file without its record is a broken record
            with pytest.raises(StoreBroken):
                opener(folder)
        assert not os.path.lexists(folder / "sense.db")
        moved = store.move_aside(folder, 100 + number)
        assert moved == folder / f"sense.db.broken-{100 + number}"
        assert (folder / f"sense.db.broken-{100 + number}{suffix}").read_bytes() == b"an old log"
        assert not os.path.lexists(side)
    os.mkfifo(folder / "sense.db-wal")
    assert attempt(folder, "open") == "StoreBroken"
    assert store.move_aside(folder, 200) == folder / "sense.db.broken-200"
    assert stat.S_ISFIFO(os.lstat(folder / "sense.db.broken-200-wal").st_mode)
    record = Store.open(folder)
    record.add_event(event(1))
    record.close()


def test_move_aside_leaves_a_record_that_opens(folder):
    record = Store.open(folder)
    record.add_event(event(1))
    record.close()
    assert store.move_aside(folder, 5) is None            # another process already recovered it
    record = Store.open(folder)
    assert [e.ts for e in record.events()] == [1]
    record.close()
    assert records(folder) == ["sense.db"]


def test_move_aside_moves_the_main_file_last(tmp_path, monkeypatch):
    sides = ("-wal", "-shm", "-journal")
    for fail_at in (1, 2, 3, 4):
        folder = tmp_path / f"fail{fail_at}"
        folder.mkdir(mode=0o700)
        (folder / "sense.db").write_bytes(b"not a database")
        for suffix in sides:
            (folder / f"sense.db{suffix}").write_bytes(b"an old log")
        rename, calls = os.rename, []

        def failing(source, target):
            calls.append(source)
            if len(calls) == fail_at:
                raise OSError(errno.EIO, "planted failure")
            return rename(source, target)

        with monkeypatch.context() as patch:
            patch.setattr(store.os, "rename", failing)
            with pytest.raises(OSError, match="planted"):
                store.move_aside(folder, 1)
        live = [suffix for suffix in sides if os.path.lexists(folder / f"sense.db{suffix}")]
        assert os.path.lexists(folder / "sense.db") or not live, (fail_at, live)
        with pytest.raises(StoreBroken):                  # a fresh record never meets the old log
            Store.open(folder)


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


class FailsHalfWay:
    """A connection whose insert of the new rows fails after the old rows were deleted."""

    def __init__(self, conn):
        self._conn = conn

    def execute(self, sql, *args):
        return self._conn.execute(sql, *args)

    def executemany(self, sql, *args):
        raise sqlite3.OperationalError("disk I/O error (planted)")


def test_snapshot_replaces_one_organ_only(folder):
    record = Store.open(folder)
    record.snapshot_set("startup", {"a": "1", "b": "2"})
    record.snapshot_set("self", {"a": "x"})
    record.snapshot_set("startup", {"c": "3"})
    assert record.snapshot_get("startup") == {"c": "3"}
    assert record.snapshot_get("self") == {"a": "x"}
    assert record.snapshot_get("signins") == {}
    real, record._conn = record._conn, FailsHalfWay(record._conn)
    try:
        with pytest.raises(sqlite3.OperationalError, match="planted"):
            record.snapshot_set("startup", {"d": "4"})
    finally:
        record._conn = real
    assert record.snapshot_get("startup") == {"c": "3"}
    with pytest.raises(ValueError):
        record.snapshot_set("startup", {"d": "4", "e": object()})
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


def test_pruned_events_leave_no_trace_in_the_folder(folder):
    record = Store.open(folder)
    for ts in range(50):
        record.add_event(event(ts, secret=f"SECRET-{ts:04d}-pruned"))
    record.add_event(event(100 * DAY, secret="KEPT-recent"))
    assert record.prune(100 * DAY) == 50
    record.close()
    files = b"".join(p.read_bytes() for p in folder.iterdir() if p.is_file())
    assert b"KEPT-recent" in files
    assert b"SECRET-" not in files


def test_a_row_that_cannot_be_read_is_skipped_and_counted(folder):
    record = Store.open(folder)
    record.add_event(event(1))
    conn = sqlite3.connect(folder / "sense.db", isolation_level=None)
    for ts, kind, attrs in ((2, "future_kind", "{}"), (3, "exec_start", "not json"), (4, "exec_start", "[1]"),
                            (5, "exec_start", '{"nested": {"a": 1}}')):
        conn.execute("INSERT INTO events(ts, kind, subject, attrs) VALUES (?, ?, 'program:x', ?)", (ts, kind, attrs))
    conn.close()
    record.add_event(event(6))
    assert record.bad_rows == 0
    assert [e.ts for e in record.events()] == [1, 6]
    assert record.bad_rows == 4
    record.close()


def test_a_value_that_cannot_be_stored_is_value_error(folder):
    record = Store.open(folder)
    with pytest.raises(ValueError):
        record.add_event(event(2 ** 63))
    with pytest.raises(ValueError):
        record.add_verdict(1, "program:a", 2 ** 64, "quiet", [], "r")
    with pytest.raises(ValueError):
        record.add_verdict(1, "program:a", 1, "quiet", ["\ud800"], "r")
    with pytest.raises(ValueError):
        record.touch("program:\ud800", "program", 1)
    with pytest.raises(ValueError):
        record.touch("program:a", "program", -2 ** 63 - 1)
    with pytest.raises(ValueError):
        record.snapshot_set("startup", {"a": "\udcff"})
    with pytest.raises(ValueError):
        record.meta_set("started", "\ud800")
    with pytest.raises(ValueError):
        record.meta_set("started", 5)
    assert list(record.events()) == []
    assert record.verdicts(-2 ** 63, 2 ** 63 - 1) == []
    assert record.first_seen("program:a") is None
    assert record.snapshot_get("startup") == {}
    assert record.meta_get("started") is None
    record.close()


def test_drop_old_aside_removes_only_old_copies(tmp_path, folder):
    folder.mkdir(mode=0o700)
    now = 100 * DAY
    old, edge, future = now - RETAIN_DAYS * DAY - 1, now - RETAIN_DAYS * DAY, now + DAY
    for t in (old, edge, future):
        for n in ("", ".1"):
            for suffix in ("", "-wal", "-shm", "-journal"):
                (folder / f"sense.db.broken-{t}{n}{suffix}").write_bytes(b"x")
    kept = ["sense.db", "sense.db-wal", "create.lock", f"sense.db.broken-{old}.x", f"sense.db.broken-{old}-log",
            f"xsense.db.broken-{old}", f"sense.db.broken-{old}.1.2", f"sense.db.broken-{old}-wal-shm"]
    for name in kept:
        (folder / name).write_bytes(b"x")
    outside = tmp_path / "outside"
    outside.write_bytes(b"x")
    (folder / f"sense.db.broken-{old}.2").symlink_to(outside)
    (folder / f"sense.db.broken-{old}.3").mkdir()
    assert store.drop_old_aside(folder, now) == 8
    left = {p.name for p in folder.iterdir()}
    assert not any(name.startswith(f"sense.db.broken-{old}") and name[len(f"sense.db.broken-{old}"):] in
                   ("", "-wal", "-shm", "-journal", ".1", ".1-wal", ".1-shm", ".1-journal") for name in left)
    assert len([name for name in left if name.startswith(f"sense.db.broken-{edge}")]) == 8
    assert len([name for name in left if name.startswith(f"sense.db.broken-{future}")]) == 8
    assert set(kept) <= left
    assert {f"sense.db.broken-{old}.2", f"sense.db.broken-{old}.3"} <= left
    assert outside.read_bytes() == b"x"
    assert store.drop_old_aside(folder, now) == 0


def test_move_aside_run_lock_and_drop_old_aside_refuse_a_linked_folder(tmp_path):
    real = tmp_path / "real"
    real.mkdir(mode=0o700)
    (real / "sense.db").write_bytes(b"not a database")
    (real / f"sense.db.broken-{DAY}").write_bytes(b"old")
    linked = tmp_path / "linked"
    linked.symlink_to(real)
    before = sorted(p.name for p in real.iterdir())
    for call in (lambda: store.move_aside(linked, 1), lambda: store.run_lock(linked),
                 lambda: store.drop_old_aside(linked, 1000 * DAY)):
        with pytest.raises(NotADirectoryError):
            call()
    assert sorted(p.name for p in real.iterdir()) == before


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


def test_a_reader_beside_a_live_writer_sees_its_commits(folder):
    writer = Store.open(folder)
    writer.add_event(event(1))
    writer.add_event(event(2))
    reader = Store.open_readonly(folder)
    assert reader is not None
    assert [e.ts for e in reader.events()] == [1, 2]
    writer.add_event(event(3))
    assert [e.ts for e in reader.events()] == [1, 2, 3]
    reader.close()
    writer.close()


def test_a_link_or_fifo_in_a_side_files_place_is_refused(tmp_path, folder):
    record = Store.open(folder)
    record.add_event(event(1))
    record.close()
    outside = tmp_path / "outside"
    outside.write_bytes(b"")
    for suffix in ("-wal", "-shm", "-journal"):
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


def test_temporary_storage_stays_in_memory(folder):
    writer = Store.open(folder)
    writer.add_event(event(1))
    reader = Store.open_readonly(folder)
    for record in (writer, reader):              # 2 is MEMORY: SQLite writes no temporary file anywhere
        assert record._conn.execute("PRAGMA temp_store").fetchone()[0] == 2
        assert record._conn.execute("PRAGMA secure_delete").fetchone()[0] == 1
    reader.close()
    writer.close()
