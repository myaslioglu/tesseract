"""The sense record: creation, waiting, migration, recovery. Everything here lives under tmp_path."""

import contextlib
import errno
import fcntl
import hashlib
import json
import os
import shutil
import signal
import sqlite3
import stat
import subprocess
import sys
import threading
import time
import types

import pytest
from sense_helpers import events_held

from tesseract_gate.sense import RETAIN_DAYS, store
from tesseract_gate.sense.model import Event
from tesseract_gate.sense.store import Store, StoreBroken

DAY = 86_400
SETTINGS = store._settings                       # as they are: the tests' own records do without the full flush (conftest)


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


def test_the_writer_sets_its_own_files_to_0600(folder):
    record = Store.open(folder)
    record.add_event(event(1))
    record.close()
    lock = store.run_lock(folder)
    os.close(lock)
    for name, bits in (("sense.db", 0o440), ("create.lock", 0o400), ("run.lock", 0o640)):
        os.chmod(folder / name, bits)
    reader = Store.open_readonly(folder)         # a reader of a 0440 record leaves 0440 side files
    assert [e.ts for e in reader.events()] == [1]
    reader.close()
    assert mode(folder / "sense.db-shm") == 0o440 and (folder / "sense.db-shm").stat().st_size > 0
    record = Store.open(folder)
    record.add_event(event(2))                   # healed: the record can be written again
    for name in ("sense.db", "sense.db-shm", "sense.db-wal", "create.lock"):
        assert mode(folder / name) == 0o600, name
    record.close()
    lock = store.run_lock(folder)
    assert mode(folder / "run.lock") == 0o600
    os.close(lock)


@pytest.mark.parametrize("mask", [0o277, 0o222])
def test_what_the_store_creates_has_its_mode_whatever_the_umask(tmp_path, mask):
    previous = os.umask(mask)
    try:
        fresh = tmp_path / "fresh"               # the store makes the folder itself
        record = Store.open(fresh)
        record.add_event(event(1))
        modes = {p.name: mode(p) for p in fresh.iterdir()}
        record.close()
        lock = store.run_lock(fresh)
        modes["run.lock"] = mode(fresh / "run.lock")
        os.close(lock)
        given = tmp_path / "given"               # the folder exists already, as safety.cell_folder makes it
        os.mkdir(given)
        os.chmod(given, 0o700)
        record = Store.open(given)
        record.add_event(event(1))
        record.close()
        Store.open(given).close()
    finally:
        os.umask(previous)
    assert mode(fresh) == 0o700
    assert modes == {"sense.db": 0o600, "sense.db-wal": 0o600, "sense.db-shm": 0o600, "create.lock": 0o600,
                     "run.lock": 0o600}
    assert mode(given / "sense.db") == 0o600 and mode(given / "create.lock") == 0o600


def test_the_reader_changes_no_mode(folder):
    record = Store.open(folder)
    record.add_event(event(1))
    record.close()
    os.chmod(folder, 0o750)
    os.chmod(folder / "sense.db", 0o640)
    reader = Store.open_readonly(folder)
    assert [e.ts for e in reader.events()] == [1]
    reader.close()
    assert mode(folder) == 0o750
    assert mode(folder / "sense.db") == 0o640


def test_narrowing_an_existing_folder_never_adds_a_bit(folder):
    Store.open(folder).close()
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


@pytest.mark.parametrize("number", [sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED], ids=["busy", "locked"])
def test_a_locked_record_is_not_a_broken_one(number):
    """Global Constraints: locked is waited for. A record that is called broken is moved aside."""
    error = sqlite3.OperationalError("database is locked")
    error.sqlite_errorcode = number
    with pytest.raises(sqlite3.OperationalError), store._broken_is_store_broken():
        raise error


def test_a_record_that_others_hold_is_not_a_broken_one(folder):
    """Held against readers too, so that the first look at it finds it locked, before the one that writes."""
    Store.open(folder).close()
    with alarm(5), held(folder / "sense.db", "file"):
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            Store.open(folder, wait=0.2)
    Store.open(folder).close()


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


CRASH = r"""
import os, sys
from pathlib import Path
from tesseract_gate.sense.model import Event
from tesseract_gate.sense.store import Store
record = Store.open(Path(sys.argv[1]))
for ts in range(20):
    record.add_event(Event(ts, "exec_start", "program:x", {"n": ts}))
record._conn.execute(f"PRAGMA user_version = {int(sys.argv[2])}")
os._exit(0)                                        # no close: the log keeps the record's newest pages
"""


def test_a_refused_record_in_wal_mode_with_its_log_is_not_changed(folder):
    Store.open(folder).close()
    subprocess.run([sys.executable, "-c", CRASH, str(folder), str(store.SCHEMA + 1)], check=True, timeout=10)
    assert (folder / "sense.db-wal").stat().st_size > 0
    before = (digest(folder / "sense.db"), digest(folder / "sense.db-wal"))
    with pytest.raises(StoreBroken):
        Store.open(folder)
    assert (digest(folder / "sense.db"), digest(folder / "sense.db-wal")) == before


def test_a_reader_during_the_set_up_gets_none(folder, monkeypatch):
    seen = []

    def create_and_look(conn):
        seen.append(Store.open_readonly(folder))
        store._create_tables(conn)

    monkeypatch.setitem(store.MIGRATIONS, 1, create_and_look)
    record = Store.open(folder)
    record.close()
    assert seen == [None]


def test_a_failed_set_up_leaves_no_file(folder, monkeypatch):
    connect = sqlite3.connect
    with monkeypatch.context() as patch:
        patch.setattr(store.sqlite3, "connect", lambda *a, **k: RefusesWal(connect(*a, **k)))
        for _ in range(2):                         # the same cause at every start, never "broken"
            with pytest.raises(sqlite3.OperationalError, match="WAL") as caught:
                Store.open(folder)
            assert not isinstance(caught.value, StoreBroken)
            assert records(folder) == []

    def fail(conn):
        raise RuntimeError("the first step failed")

    with monkeypatch.context() as patch:
        patch.setitem(store.MIGRATIONS, 1, fail)
        with pytest.raises(RuntimeError):
            Store.open(folder)
    assert records(folder) == []
    record = Store.open(folder)
    record.add_event(event(1))
    record.close()


def test_a_record_set_up_is_kept_when_a_later_step_fails(folder, monkeypatch):
    settings = store._settings

    def fails_after_the_set_up(conn, busy):
        if busy == 7.0:                            # only the settings applied after the record was committed
            raise sqlite3.OperationalError("planted failure after the set-up")
        return settings(conn, busy)

    monkeypatch.setattr(store, "_settings", fails_after_the_set_up)
    with pytest.raises(sqlite3.OperationalError, match="planted"):
        Store.open(folder, wait=7.0)
    assert peek(folder, "PRAGMA application_id") == [(store.APPLICATION_ID,)]


HOT_JOURNAL = r"""
import os, sqlite3, sys
conn = sqlite3.connect(sys.argv[1], isolation_level=None)
conn.execute("PRAGMA cache_size = 2")
conn.execute("BEGIN IMMEDIATE")
for i in range(3000):
    conn.execute("INSERT INTO events(ts, kind, subject, attrs) VALUES (?, 'exec_start', 'program:x', ?)",
                 (i, '{"pad":"%s"}' % ("y" * 300)))
os._exit(0)                                        # dies inside the transaction: a hot journal stays
"""


def test_a_newer_record_with_a_waiting_journal_is_refused_by_the_writer_unswitched(folder):
    Store.open(folder).close()
    set_header(folder, "PRAGMA journal_mode = DELETE", f"PRAGMA user_version = {store.SCHEMA + 1}")
    subprocess.run([sys.executable, "-c", HOT_JOURNAL, str(folder / "sense.db")], check=True, timeout=30)
    assert (folder / "sense.db-journal").stat().st_size > 0
    with pytest.raises(StoreBroken):
        Store.open(folder, wait=2)
    assert (folder / "sense.db").read_bytes()[18:20] == b"\x01\x01"   # still rollback mode: not switched to WAL


def test_a_refusal_never_removes_a_file_this_call_did_not_create(folder):
    folder.mkdir(mode=0o700)
    conn = sqlite3.connect(folder / "sense.db", isolation_level=None)
    conn.execute("PRAGMA journal_mode = WAL").fetchall()   # the 4096 bytes a writer killed in its set-up leaves
    conn.close()
    assert (folder / "sense.db").stat().st_size == 4096
    with pytest.raises(StoreBroken):
        Store.open(folder)
    assert (folder / "sense.db").exists()
    assert store.move_aside(folder, 7) == folder / "sense.db.broken-7"   # a file never set up is moved aside
    record = Store.open(folder)
    record.close()


def test_a_look_that_fails_after_a_failed_set_up_leaves_everything(folder, monkeypatch):
    connect = sqlite3.connect
    monkeypatch.setattr(store.sqlite3, "connect", lambda *a, **k: RefusesWal(connect(*a, **k)))

    def look_fails(conn):
        raise sqlite3.OperationalError("disk I/O error (planted)")

    monkeypatch.setattr(store, "_unset", look_fails)
    with pytest.raises(sqlite3.OperationalError, match="WAL"):
        Store.open(folder)
    assert records(folder) == ["sense.db"]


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


def test_a_record_malformed_below_its_first_page_is_moved_aside(folder):
    record = Store.open(folder)
    for ts in range(3000):
        record.add_event(event(ts, path=f"/usr/bin/tool-{ts:05d}"))
    record.close()
    data = bytearray((folder / "sense.db").read_bytes())
    pages = len(data) // 4096
    assert pages > 60
    for page in range(45, 51):                    # data pages of the events table; page 1 is untouched
        data[page * 4096:(page + 1) * 4096] = b"\xa5" * 4096
    (folder / "sense.db").write_bytes(bytes(data))
    record = Store.open(folder)                    # the schema page is fine, so it opens
    with pytest.raises(StoreBroken):
        list(record.events())
    record.close()
    moved = store.move_aside(folder, 1_000)
    assert moved == folder / "sense.db.broken-1000"
    record = Store.open(folder)
    assert list(record.events()) == []
    record.close()


def test_check_finds_damage_that_opening_does_not_see(folder):
    record = Store.open(folder)
    record.check()
    for ts in range(300):
        record.add_event(event(ts, path=f"/usr/bin/tool-{ts:05d}"))
    record.touch("program:a", "program", 1)
    record.check()                                 # a sound record passes, also with its newest pages in the log
    record.close()
    db = folder / "sense.db"
    sound = db.read_bytes()
    (sequence,), = peek(folder, "SELECT rootpage FROM sqlite_master WHERE name = 'sqlite_sequence'")
    middle = len(sound) // 4096 // 2
    zeros = bytes(4096)
    for title, data in (("the page that numbers new events", sound[:(sequence - 1) * 4096] + b"\xff" * 4096
                         + sound[sequence * 4096:]),
                        ("a page of zeros", sound[:middle * 4096] + zeros + sound[(middle + 1) * 4096:]),
                        ("its last page cut in half", sound[:-2048])):
        db.write_bytes(data)
        record = Store.open(folder)                # the schema page is fine, so it opens
        with pytest.raises(StoreBroken, match="damaged inside"):
            record.check()
        record.close()
    db.write_bytes(sound)
    record = Store.open(folder)
    record.check()
    conn = sqlite3.connect(db, isolation_level=None)
    conn.execute("UPDATE events SET attrs = 'not json' WHERE id = 1")
    conn.execute("UPDATE events SET subject = CAST(X'41FF' AS TEXT) WHERE id = 2")
    conn.close()
    record.check()                                 # one value that cannot be read is no damage: it is skipped
    record.close()


def test_check_compares_every_index_with_its_table(folder):
    """One bit in an index entry leads to another row. Only the write that meets it would fail, at every tick."""
    record = Store.open(folder)
    record.snapshot_set("startup", {f"/Library/LaunchAgents/{n}.plist": "x" for n in range(9)})
    record.close()
    db = folder / "sense.db"
    data = db.read_bytes()
    (page,), = peek(folder, "SELECT rootpage FROM sqlite_master WHERE name = 'sqlite_autoindex_snapshots_1'")
    entry = b"startup/Library/LaunchAgents/4.plist"
    at = data.index(entry, (page - 1) * 4096) + len(entry)
    assert at < page * 4096 and data[at] == 5              # the row it leads to follows its text
    db.write_bytes(data[:at] + bytes([data[at] ^ 1]) + data[at + 1:])
    record = Store.open(folder)
    with pytest.raises(StoreBroken, match="damaged inside"):
        record.check()
    record.close()
    assert store.move_aside(folder, 5) == folder / "sense.db.broken-5"         # it finds the same


def test_the_tables_are_written_down_as_sqlite_spells_them(folder):
    """A schema that is not written down could not be compared with the record's."""
    Store.open(folder).close()
    rows = peek(folder, "SELECT type, name, tbl_name, sql FROM sqlite_master")
    assert sorted(rows, key=str) == sorted(store.MADE[store.SCHEMA], key=str) and len(rows) == 11


@pytest.mark.parametrize("text, damaged", [
    (b"first_event INTEGER", b"first_evenu INTEGER"), (b"value TEXT NOT NULL)", b"valua TEXT NOT NULL)"),
    (b"CREATE INDEX events_ts ON events(ts, id)", b"CREATE INDEX events_ts ON events(id, id)"),
    (b"CREATE TABLE sqlite_sequence(name,seq)", b"CREATE TABLE sqlite_sequence(name,saq)"),
    (b"ts INTEGER NOT NULL, kind", b"ts INTEGER NOT\xceNULL, kind"), (b"last_seen INTEGER", b"last_seen\xccINTEGER"),
    (b"ON verdicts(ts, id)", b"ON verdi\xccts(ts, id)")])
def test_tables_that_this_code_does_not_make_are_store_broken(folder, text, damaged):
    """SQLite reads most of these without a word, and a later statement fails. The last one it does notice, and says so
    with the damaged name in its words, which are no text then."""
    record = Store.open(folder)
    record.add_event(event(1))
    record.close()
    db = folder / "sense.db"
    data = db.read_bytes()
    assert len(text) == len(damaged) and data.count(text) == 1
    db.write_bytes(data.replace(text, damaged))
    for opener in (Store.open, Store.open_readonly):
        with pytest.raises(StoreBroken) as caught:
            opener(folder)
        assert str(caught.value).startswith("the record") and "verd" not in str(caught.value)
    assert store.move_aside(folder, 5) == folder / "sense.db.broken-5"
    Store.open(folder).close()


@pytest.mark.parametrize("table, column", [("events", "ts"), ("verdicts", "ts"), ("entities", "first_seen"),
                                           ("entities", "last_seen")])
@pytest.mark.parametrize("damaged", ["CAST(X'6B2A41DE' AS TEXT)", "'soon'", "X'6B2A41DE'", "1.5"])
def test_a_stored_time_that_is_no_whole_number_is_damage(folder, table, column, damaged):
    """One wrong byte in a row's header makes a time a text, and one that is not UTF-8 ends the read of all others."""
    record = Store.open(folder)
    record.record(event(10, subject="program:a"), [("program:a", "program")], [VERDICT])
    record.check()
    record.close()
    conn = sqlite3.connect(folder / "sense.db", isolation_level=None)
    conn.execute(f"UPDATE {table} SET {column} = {damaged}")
    conn.close()
    record = Store.open(folder)
    with pytest.raises(StoreBroken, match="damaged inside"):
        record.check()
    record.close()
    assert store.move_aside(folder, 5) == folder / "sense.db.broken-5"


def test_move_aside_holds_the_creation_lock(folder, monkeypatch):
    folder.mkdir(mode=0o700)
    (folder / "sense.db").write_bytes(b"not a database")
    fd = os.open(folder / "create.lock", os.O_RDWR | os.O_CREAT, 0o600)
    fcntl.flock(fd, fcntl.LOCK_EX)
    monkeypatch.setattr(store, "WAIT", 0.2)
    try:
        with alarm(5), pytest.raises(sqlite3.OperationalError, match="locked"):
            store.move_aside(folder, 1)
    finally:
        os.close(fd)
    assert records(folder) == ["sense.db"]
    assert store.move_aside(folder, 1) == folder / "sense.db.broken-1"


@pytest.mark.parametrize("now", [-5, True, 1.5, "1", None])
def test_move_aside_and_drop_old_aside_take_a_whole_non_negative_now(folder, now):
    folder.mkdir(mode=0o700)
    (folder / "sense.db").write_bytes(b"not a database")
    with pytest.raises(ValueError):
        store.move_aside(folder, now)
    with pytest.raises(ValueError):
        store.drop_old_aside(folder, now)
    assert records(folder) == ["sense.db"]


def test_move_aside_leaves_a_record_that_opens(folder):
    record = Store.open(folder)
    record.add_event(event(1))
    record.close()
    assert store.move_aside(folder, 5) is None            # another process already recovered it
    record = Store.open(folder)
    assert [e.ts for e in record.events()] == [1]
    record.close()
    assert records(folder) == ["sense.db"]


def test_move_aside_moves_no_record_that_somebody_holds(folder, monkeypatch):
    Store.open(folder).close()
    monkeypatch.setattr(store, "WAIT", 0.2)
    other = sqlite3.connect(folder / "sense.db", isolation_level=None)
    try:
        for statement in ("PRAGMA locking_mode = EXCLUSIVE", "BEGIN EXCLUSIVE",
                          "INSERT INTO meta(key, value) VALUES ('held', '1')", "COMMIT"):
            other.execute(statement)
        with alarm(5), pytest.raises(sqlite3.OperationalError, match="locked"):
            store.move_aside(folder, 1)
    finally:
        other.close()
    assert not any("broken" in name for name in records(folder))
    assert store.move_aside(folder, 1) is None            # and it opens


def test_move_aside_moves_an_empty_record_with_the_log_beside_it(folder):
    folder.mkdir(mode=0o700)
    for name in ("sense.db", "sense.db-wal"):
        (folder / name).write_bytes(b"an old log" if name.endswith("-wal") else b"")
    assert store.move_aside(folder, 5) == folder / "sense.db.broken-5"
    assert sorted(records(folder)) == ["sense.db.broken-5", "sense.db.broken-5-wal"]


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
    in_order = given                               # stored order, whatever the clock said
    assert list(record.events()) == in_order
    assert list(record.events(since=20)) == [given[0], given[2], given[3]]
    assert list(record.events(until=30)) == [given[1], given[3]]
    assert list(record.events(since=20, until=30)) == [given[3]]
    assert list(record.events(kinds=["exec_start"])) == [given[0], given[2]]
    assert list(record.events(kinds=["connection", "organ_failure"])) == [given[1], given[3]]
    assert list(record.events(kinds=[])) == []
    record.close()
    reopened = Store.open(folder)
    got = list(reopened.events())
    assert got == in_order
    assert got[0].attrs["names"] == ["a", "ü"] and got[0].attrs["ok"] is True and got[0].attrs["gone"] is None
    reopened.close()


def test_touch_counts_distinct_days_forward_and_a_lower_stamp_lowers_only_first_seen(folder):
    record = Store.open(folder)

    def row():
        return peek(folder, "SELECT first_seen, last_seen, days_seen FROM entities WHERE key = 'program:a'")[0]

    start = 10 * DAY + 10
    assert record.touch("program:a", "program", start) is True
    assert record.touch("program:a", "program", 10 * DAY + 86_000) is False     # the same UTC day
    assert row() == (start, 10 * DAY + 86_000, 1)
    assert record.touch("program:a", "program", 11 * DAY) is False              # a new UTC day, 400 s later
    assert row() == (start, 11 * DAY, 2)
    assert record.touch("program:a", "program", 5 * DAY) is False               # stamped earlier: the clock ran ahead
    assert row() == (5 * DAY, 11 * DAY, 2)
    assert record.touch("program:a", "program", 6 * DAY) is False               # still behind: nothing moves
    assert row() == (5 * DAY, 11 * DAY, 2)
    assert record.touch("program:a", "program", 11 * DAY + 5) is False
    assert row() == (5 * DAY, 11 * DAY + 5, 2)
    assert record.touch("program:a", "program", 14 * DAY) is False
    assert row() == (5 * DAY, 14 * DAY, 3)
    assert record.touch("startup:/x.plist", "startup", 12 * DAY) is True
    assert record.first_seen("program:a") == 5 * DAY
    assert record.first_seen("program:none") is None
    assert record.entities_before(5 * DAY) == {}
    assert record.entities_before(5 * DAY + 1) == {"program:a": 5 * DAY}
    assert record.entities_before(15 * DAY) == {"program:a": 5 * DAY, "startup:/x.plist": 12 * DAY}
    record.close()


def test_a_damaged_number_in_an_entity_stops_no_touch(folder):
    record = Store.open(folder)
    record.touch("program:a", "program", 5)
    conn = sqlite3.connect(folder / "sense.db", isolation_level=None)
    conn.execute("UPDATE entities SET last_day = 'x', last_seen = 'y', days_seen = 'z'")
    conn.close()
    assert record.touch("program:a", "program", 3 * DAY) is False
    assert record.first_seen("program:a") == 5
    record.close()


def first_event(folder, key):
    return peek(folder, "SELECT first_event FROM entities WHERE key = ?", key)[0][0]


def test_touch_keeps_the_event_that_first_showed_the_key(folder):
    record = Store.open(folder)
    record.touch("program:before", "program", 5)          # a key touched before any event
    ids = [record.add_event(event(ts)) for ts in (10, 20)]
    record.touch("program:a", "program", 20)
    ids.append(record.add_event(event(30)))
    record.touch("program:a", "program", 30)              # seen again: the first event stays
    record.touch("program:b", "program", 30)
    assert first_event(folder, "program:before") == 0
    assert first_event(folder, "program:a") == ids[1]
    assert first_event(folder, "program:b") == ids[2]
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


def test_snapshot_set_writes_only_the_rows_that_differ(folder):
    record = Store.open(folder)
    values = {f"{n}.1.1": f"program:platform:com.example.tool{n}" for n in range(700)}
    record.snapshot_set("executions", values)
    record.snapshot_set("startup", {"0.1.1": "of another organ"})

    def written_by(new):
        before = record._conn.total_changes
        record.snapshot_set("executions", new)
        assert record.snapshot_get("executions") == new
        assert record.snapshot_get("startup") == {"0.1.1": "of another organ"}
        return record._conn.total_changes - before

    assert written_by(dict(reversed(values.items()))) == 0
    del values["5.1.1"]
    values["701.1.1"] = "a program that started"
    assert written_by(dict(values)) == 2                    # one row out, one in
    values["7.1.1"] = "ü"
    assert written_by(dict(values)) == 2                    # the old value out, the new one in
    record._conn.execute("UPDATE snapshots SET value = CAST(X'FF' AS TEXT) WHERE organ = 'executions' AND key = '9.1.1'")
    record._conn.execute("UPDATE snapshots SET key = CAST(X'FE' AS TEXT) WHERE organ = 'executions' AND key = '11.1.1'")
    assert written_by(dict(values)) == 4                    # two damaged rows out, two sound ones in
    assert record.bad_rows == 0
    assert written_by({}) == 700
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


def test_prune_keeps_the_newest_startup_item_of_every_subject(folder):
    record = Store.open(folder)
    now = 100 * DAY
    old = now - RETAIN_DAYS * DAY - 1
    a1 = record.add_event(event(old - 10, kind="startup_item", subject="startup:/a.plist", change="new"))
    a2 = record.add_event(event(old - 20, kind="startup_item", subject="startup:/a.plist", change="changed"))
    b1 = record.add_event(event(old, kind="startup_item", subject="startup:/b.plist", change="new"))
    b2 = record.add_event(event(now, kind="startup_item", subject="startup:/b.plist", change="changed"))
    record.add_event(event(old))
    assert record.prune(now) == 2                  # a1 and the old execution; b1 is b's state before b2
    kept = list(record.events())
    assert [(e.subject, e.attrs["change"]) for e in kept] == [("startup:/a.plist", "changed"),
                                                              ("startup:/b.plist", "new"),
                                                              ("startup:/b.plist", "changed")]
    assert a1 < a2 and b1 < b2
    assert record.prune(now) == 0
    record.close()


def test_prune_keeps_the_last_word_on_how_often_the_cell_looked(folder):
    """As the state of a startup item: a page of the days after the cutoff needs what was said before it, once."""
    record = Store.open(folder)
    now = 100 * DAY
    old = now - RETAIN_DAYS * DAY - 1
    ids = [record.add_event(event(ts, kind="pace", subject="observer", stretch=stretch))
           for ts, stretch in ((old - 30, 2), (old - 10, 4), (old - 20, 2), (now, 1))]     # the third: the clock was set
    record.add_event(event(old, kind="gap", subject="observer"))
    item = record.add_event(event(old, kind="startup_item", subject="startup:/a.plist", change="new"))
    assert record.prune(now) == 3
    assert peek(folder, "SELECT id FROM events ORDER BY id") == [(ids[2],), (ids[3],), (item,)]
    assert [e.kind for e in record.warmup(now + 1, DAY)[1]] == ["startup_item"]            # the engine has no use for it
    record.close()


def test_prune_keeps_what_was_stored_from_an_event_on_whatever_its_stamp(folder):
    """What a clock that was behind has stamped looks old and is not; the observer says from which event on."""
    record = Store.open(folder)
    now = 100 * DAY
    old, behind, later = event(5, subject="program:a"), event(7, subject="program:b"), event(8, subject="program:c")
    ids = [record.record(e, [], [(e.ts, e.subject, 80, "would_alert", (), "r")]) for e in (old, behind, later)]
    record.record(event(now, subject="program:d"), [], [])
    assert record.prune(now, ids[1]) == 2                  # the first event and its verdict
    assert [e.ts for e in record.events()] == [7, 8, now]
    assert [r["ts"] for r in record.verdicts(0, now)] == [7, 8]
    assert record.meta_get("pruned_before") == str(now - RETAIN_DAYS * DAY)
    assert record.prune(now, ids[2]) == 2 and [e.ts for e in record.events()] == [8, now]
    assert record.prune(now) == 2 and [e.ts for e in record.events()] == [now]
    assert record.verdicts(0, now) == []
    record.close()


def test_pruned_events_leave_no_trace_while_the_store_stays_open(folder):
    record = Store.open(folder)
    for ts in range(50):
        record.add_event(event(ts, secret=f"SECRET-{ts:04d}-pruned"))
    record.add_event(event(100 * DAY, secret="KEPT-recent"))
    assert record.prune(100 * DAY) == 50
    files = b"".join(p.read_bytes() for p in folder.iterdir() if p.is_file())
    assert b"SECRET-" not in files
    assert record.add_event(event(100 * DAY + 1)) > 0
    record.close()


def test_prune_beside_a_busy_reader_is_not_an_error(folder):
    record = Store.open(folder, wait=3)
    for ts in range(300):
        record.add_event(event(ts))
    record.add_event(event(100 * DAY))
    reader = Store.open_readonly(folder)
    reading = reader.events()
    next(reading)                                  # 256 rows fetched of 301: the reader's statement holds the log
    with alarm(5):
        started = time.monotonic()
        assert record.prune(100 * DAY) == 300
        assert time.monotonic() - started < 2.0     # the checkpoint does not wait for the reader
    assert (folder / "sense.db-wal").stat().st_size > 0
    reading.close()
    reader.close()
    record.close()


def test_prune_with_an_unfinished_iterator_of_the_same_store_returns_its_count(folder):
    record = Store.open(folder)
    for ts in range(600):
        record.add_event(event(ts))
    record.add_event(event(100 * DAY))
    reading = record.events()
    next(reading)                                  # this Store's own statement is still open
    assert record.prune(100 * DAY) == 600
    assert record.prune(100 * DAY) == 0
    reading.close()
    assert [e.ts for e in record.events()] == [100 * DAY]
    record.close()


def test_a_later_prune_truncates_what_an_earlier_one_could_not(folder):
    record = Store.open(folder)
    for ts in range(300):
        record.add_event(event(ts, secret=f"SECRET-{ts:04d}"))
    record.add_event(event(100 * DAY))
    reader = Store.open_readonly(folder)
    reading = reader.events()
    next(reading)                                  # the reader holds the log through the first prune
    assert record.prune(100 * DAY) == 300
    assert (folder / "sense.db-wal").stat().st_size > 0
    reading.close()
    reader.close()
    assert record.prune(100 * DAY) == 0            # nothing to remove, and still the checkpoint
    assert (folder / "sense.db-wal").stat().st_size == 0
    record.close()


def test_the_busy_timeout_is_restored_after_the_checkpoint(folder):
    record = Store.open(folder, wait=5)
    record.add_event(event(1))
    record.prune(100 * DAY)
    with alarm(5), held(folder / "sense.db") as holder:
        holder.release_after(0.3)
        record.add_event(event(2))                 # still waits for a busy record
        written_at = time.monotonic()
    assert holder.released_at is not None and written_at >= holder.released_at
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
                            (5, "exec_start", '{"nested": {"a": 1}}'), (6, "exec_start", "[" * 100_000 + "]" * 100_000),
                            (7, "exec_start", 5)):
        conn.execute("INSERT INTO events(ts, kind, subject, attrs) VALUES (?, ?, 'program:x', ?)", (ts, kind, attrs))
    conn.close()
    record.add_event(event(8))
    assert record.bad_rows == 0
    assert [e.ts for e in record.events()] == [1, 8]
    assert record.bad_rows == 6
    assert [e.ts for e in record.events()] == [1, 8]
    assert record.bad_rows == 12                   # counted each time one is read
    record.close()


def test_a_row_the_decoder_fails_on_in_any_way_is_skipped(folder, monkeypatch):
    record = Store.open(folder)
    for marker in ("recursion", "type", "value"):
        record.add_event(event(1, marker=marker))
    record.add_event(event(2))
    failures = {"recursion": RecursionError, "type": TypeError, "value": ValueError}
    loads = json.loads

    def failing_loads(text):
        value = loads(text)
        if "marker" in value:
            raise failures[value["marker"]]("planted")
        return value

    monkeypatch.setattr(store, "json", types.SimpleNamespace(loads=failing_loads, dumps=json.dumps))
    assert [e.ts for e in record.events()] == [2]
    assert record.bad_rows == 3
    record.close()


def test_text_that_is_not_utf8_is_skipped_and_counted(folder):
    record = Store.open(folder)
    for ts in range(300):
        record.add_event(event(ts))
    conn = sqlite3.connect(folder / "sense.db", isolation_level=None)
    conn.execute("INSERT INTO events(ts, kind, subject, attrs) VALUES (300, 'exec_start', CAST(X'41FF42' AS TEXT),"
                 " '{}')")
    conn.execute("INSERT INTO events(ts, kind, subject, attrs) VALUES (301, 'exec_start', 'program:x',"
                 " CAST(X'7BFF7D' AS TEXT))")
    conn.execute("INSERT INTO events(ts, kind, subject, attrs) VALUES (301, CAST(X'657865FF' AS TEXT), 'program:x',"
                 " '{}')")
    conn.close()
    for ts in range(302, 305):
        record.add_event(event(ts))
    assert [e.ts for e in record.events()] == list(range(300)) + [302, 303, 304]
    assert record.bad_rows == 3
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
    bad_int, bad_text = 2 ** 63, "\ud800"
    calls = [
        lambda: record.add_verdict(bad_int, "s", 1, "quiet", [], "r"),
        lambda: record.add_verdict(1, bad_text, 1, "quiet", [], "r"),
        lambda: record.add_verdict(1, "s", 1, bad_text, [], "r"),
        lambda: record.add_verdict(1, "s", 1, "quiet", [], bad_text),
        lambda: record.touch("program:a", bad_text, 1),
        lambda: record.snapshot_set(bad_text, {"a": "1"}),
        lambda: record.snapshot_set("startup", {bad_text: "1"}),
        lambda: record.meta_set(bad_text, "1"),
        lambda: record.prune(bad_int),
        lambda: list(record.events(since=bad_int)),
        lambda: list(record.events(until=bad_int)),
        lambda: list(record.events(kinds=[bad_text])),
        lambda: record.first_seen(bad_text),
        lambda: record.entities_before(bad_int),
        lambda: record.verdicts(bad_int, 1),
        lambda: record.verdicts(1, bad_int),
        lambda: record.snapshot_get(bad_text),
        lambda: record.meta_get(bad_text),
        lambda: record.warmup(bad_int, 10),
        lambda: record.warmup(100, bad_int),
        lambda: tail(record, bad_int, ["exec_start"]),
        lambda: tail(record, 10, [bad_text]),
        lambda: record.tail_start(bad_int, ["exec_start"]),
        lambda: record.tail_start(10, [bad_text]),
        lambda: record.prune(1, bad_int),
        lambda: record.entities_between(bad_int, 1),
        lambda: record.entities_between(1, bad_int),
        lambda: record.record(event(1), [(bad_text, "program")], []),
        lambda: record.record(event(1), [], [(1, "s", 1, "quiet", [], bad_text)]),
    ]
    not_text = 5                                   # sqlite would store it silently
    calls += [
        lambda: record.add_verdict(1, not_text, 1, "quiet", [], "r"),
        lambda: record.add_verdict(1, "s", 1, not_text, [], "r"),
        lambda: record.add_verdict(1, "s", 1, "quiet", [not_text], "r"),
        lambda: record.add_verdict(1, "s", 1, "quiet", [], not_text),
        lambda: record.touch(not_text, "program", 1),
        lambda: record.touch("program:a", not_text, 1),
        lambda: record.snapshot_set(not_text, {"a": "1"}),
        lambda: record.snapshot_set("startup", {not_text: "1"}),
        lambda: record.snapshot_set("startup", {"a": not_text}),
        lambda: record.meta_set(not_text, "1"),
        lambda: list(record.events(kinds=[not_text])),
        lambda: record.first_seen(not_text),
        lambda: record.snapshot_get(not_text),
        lambda: record.meta_get(not_text),
        lambda: tail(record, 10, [not_text]),
    ]
    for number, call in enumerate(calls):
        with pytest.raises(ValueError):
            call()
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


def test_a_checkpoint_is_flushed_to_the_disk_itself(folder, monkeypatch):
    """A Mac's plain fsync ends in the disk's own memory. A power cut while the log goes into the main file could take
    pages of both from there, and with them the record. It is a setting of the connection: the one that makes the record
    has it, and one that opens it later."""
    monkeypatch.setattr(store, "_settings", SETTINGS)
    for _ in range(2):
        record = Store.open(folder)
        assert record._conn.execute("PRAGMA checkpoint_fullfsync").fetchone()[0] == 1
        record.close()


def test_warmup_gives_what_an_engine_needs_to_start(folder):
    record = Store.open(folder)
    at, window = 100 * DAY, DAY
    start = at - window
    record.touch("program:old", "program", start - 5)
    record.touch("program:edge", "program", start)
    record.add_event(event(start - 300, kind="startup_item", subject="startup:/a.plist", change="new"))
    record.add_event(event(start - 200, kind="startup_item", subject="startup:/a.plist", change="changed"))
    record.add_event(event(start - 100, kind="startup_item", subject="startup:/b.plist", change="new"))
    record.add_event(event(start + 10, kind="startup_item", subject="startup:/b.plist", change="changed"))
    record.add_event(event(start - 50, kind="startup_item", subject="startup:/c.plist", change="new"))
    record.add_event(event(start - 1))                                  # outside the window, not a startup item
    record.add_event(event(start + 20, subject="program:second"))
    record.add_event(event(start, subject="program:first"))             # stored later, earlier ts: a clock step back
    record.add_event(event(at - 1, subject="program:last"))
    record.add_event(event(at, subject="program:too-late"))
    conn = sqlite3.connect(folder / "sense.db", isolation_level=None)
    conn.execute("INSERT INTO events(ts, kind, subject, attrs) VALUES (?, 'exec_start', 'program:bad', 'not json')",
                 (start + 30,))
    conn.execute("INSERT INTO events(ts, kind, subject, attrs) VALUES (?, 'startup_item', 'startup:/d.plist', '[')",
                 (start - 30,))
    conn.close()
    entities, startup, recent = record.warmup(at, window)
    assert entities == {"program:old": start - 5}
    assert [(e.subject, e.attrs["change"]) for e in startup] == [("startup:/a.plist", "changed"),
                                                                 ("startup:/b.plist", "new"),
                                                                 ("startup:/c.plist", "new")]
    assert [(e.ts, e.subject) for e in recent] == [(start + 10, "startup:/b.plist"), (start + 20, "program:second"),
                                                   (start, "program:first"), (at - 1, "program:last")]
    assert record.bad_rows == 2
    record.close()


def test_warmup_refuses_a_window_start_outside_64_bits(folder):
    record = Store.open(folder)
    for at, window in ((-2 ** 63, 5), (2 ** 63 - 1, -5)):
        with pytest.raises(ValueError, match="at - window"):
            record.warmup(at, window)
    record.close()


def test_warmup_takes_the_newest_by_stored_order_strictly_before_the_window(folder):
    record = Store.open(folder)
    at, window = 100 * DAY, DAY
    start = at - window
    record.add_event(event(start - 10, kind="startup_item", subject="startup:/e.plist", change="new"))
    # stored later and stamped earlier: the clock stepped back; it is still e's newest state
    record.add_event(event(start - 500, kind="startup_item", subject="startup:/e.plist", change="changed"))
    record.add_event(event(start - 5, kind="startup_item", subject="startup:/f.plist", change="new"))
    record.add_event(event(start, kind="startup_item", subject="startup:/f.plist", change="changed"))
    entities, startup, recent = record.warmup(at, window)
    assert [(e.subject, e.attrs["change"]) for e in startup] == [("startup:/e.plist", "changed"),
                                                                 ("startup:/f.plist", "new")]
    assert [(e.subject, e.attrs["change"]) for e in recent] == [("startup:/f.plist", "changed")]
    record.add_event(event(at + 1))                # the read transaction of warmup has ended
    assert [e.ts for e in record.events(since=at)] == [at + 1]
    record.close()


def test_warmup_then_events_gives_each_event_once_after_the_state_at_the_start(folder):
    record = Store.open(folder)
    at, window = 100 * DAY, DAY
    start = at - window
    # a: only old events; b: an old state, then changes inside the window; c: an old state, then changes after at
    stamps = [start - 900, start + 50, start - 3, start - 30, start - 400, at - 1, at, at + 30, start - 1, start - 60,
              start - 2000, at + 1, start - 7, start + 700]
    subjects = ["startup:/a.plist", "startup:/b.plist", "program:x", "startup:/c.plist"]
    stored = []
    for number, ts in enumerate(stamps):
        subject = subjects[number % len(subjects)]
        kind = "startup_item" if subject.startswith("startup:") else "exec_start"
        stored.append(event(ts, kind=kind, subject=subject, n=number))
        record.add_event(stored[-1])
    entities, startup, recent = record.warmup(at, window)
    later = list(record.events(since=at))
    expected_state = {}
    for e in stored:                               # stored order: the last one before the window wins
        if e.kind == "startup_item" and e.ts < start:
            expected_state[e.subject] = e
    assert sorted(startup, key=lambda e: e.attrs["n"]) == sorted(expected_state.values(), key=lambda e: e.attrs["n"])
    assert [e.attrs["n"] for e in startup] == sorted(e.attrs["n"] for e in startup)
    replayed = [e.attrs["n"] for e in recent + later]
    assert sorted(replayed) == [e.attrs["n"] for e in stored if e.ts >= start]
    assert len(replayed) == len(set(replayed))
    record.close()


def test_warmup_skips_an_entity_key_that_is_not_utf8(folder):
    record = Store.open(folder)
    record.touch("program:good", "program", 10)
    conn = sqlite3.connect(folder / "sense.db", isolation_level=None)
    conn.execute("INSERT INTO entities(key, kind, first_seen, last_seen, days_seen, last_day, first_event)"
                 " VALUES (CAST(X'70726FFF' AS TEXT), 'program', 11, 11, 1, 0, 0)")
    conn.close()
    entities, startup, recent = record.warmup(100 * DAY, DAY)
    assert entities == {"program:good": 10}
    assert record.bad_rows == 1
    assert record.entities_before(100 * DAY) == {"program:good": 10}
    assert record.bad_rows == 2
    record.close()


def test_a_count_of_rows_reads_none(folder):
    record = Store.open(folder)
    assert record.count() == (0, 0)
    record.record(event(30), [("program:a", "program")], [(30, "program:a", 80, "would_alert", ("new_code",), "r")])
    record.add_event(event(40))
    conn = sqlite3.connect(folder / "sense.db", isolation_level=None)
    conn.execute("INSERT INTO events(ts, kind, subject, attrs) VALUES (50, 'exec_start', 'program:bad', 'not json')")
    conn.close()
    assert record.count() == (3, 1) and record.bad_rows == 0
    record.close()


def test_first_ts_is_the_lowest_stamp_of_any_event(folder):
    record = Store.open(folder)
    assert record.first_ts() is None
    for ts in (50, 10, 30):                        # the first stored is not the earliest
        record.add_event(event(ts))
    assert record.first_ts() == 10
    record.close()
    reader = Store.open_readonly(folder)
    assert reader.first_ts() == 10
    reader.close()


# --- one transaction for what belongs together -----------------------------------------------------------------------

VERDICT = (30, "program:a", 80, "would_alert", ("new_code", "new_destination"), "rules-1")


def everything(folder):
    """What the record holds, table by table, read by another connection."""
    return {table: peek(folder, f"SELECT * FROM {table}")
            for table in ("events", "entities", "verdicts", "snapshots", "meta")}


class FailsOn:
    """A connection on which the n-th writing statement fails."""

    def __init__(self, conn, n):
        self._conn, self._left = conn, n

    def _count(self, sql):
        if sql.startswith(("INSERT", "UPDATE", "DELETE")):
            self._left -= 1
            if self._left == 0:
                raise sqlite3.OperationalError("database or disk is full")

    def execute(self, sql, *args):
        self._count(sql)
        return self._conn.execute(sql, *args)

    def executemany(self, sql, *args):
        self._count(sql)
        return self._conn.executemany(sql, *args)


@contextlib.contextmanager
def failing_write(record, n):
    real, record._conn = record._conn, FailsOn(record._conn, n)
    try:
        with pytest.raises(sqlite3.OperationalError, match="full"):
            yield
    finally:
        record._conn = real


def test_record_stores_an_event_with_its_keys_and_verdicts_in_one_transaction(folder):
    record = Store.open(folder)
    record.add_event(event(10))
    seen = event(30, subject="program:a")
    keys = [("program:a", "program"), ("dest:program:a:203.0.113.7:443", "dest")]
    said = []
    record._conn.set_trace_callback(said.append)
    ident = record.record(seen, keys, [VERDICT])
    record._conn.set_trace_callback(None)
    assert [s for s in said if s.startswith(("BEGIN", "COMMIT"))] == ["BEGIN IMMEDIATE", "COMMIT"]
    assert list(record.events())[-1] == seen
    assert record.entities_before(31) == {key: 30 for key, _ in keys}          # each at the event's own time
    assert [first_event(folder, key) for key, _ in keys] == [ident, ident]
    (row,) = record.verdicts(0, 100)
    assert tuple(row)[1:] == (30, "program:a", 80, "would_alert", '["new_code","new_destination"]', "rules-1")
    record.close()


def test_record_stores_all_of_it_or_nothing(folder):
    record = Store.open(folder)
    record.record(event(10, subject="program:a"), [("program:a", "program")], [])
    before = everything(folder)
    second = event(30, subject="program:b")
    keys = [("program:a", "program"), ("program:b", "program")]
    for n in range(1, 6):                          # the event, the known key, the new one (two), the verdict
        with failing_write(record, n):
            record.record(second, keys, [VERDICT])
        assert everything(folder) == before, n
    for bad_keys, bad_verdicts in ((keys + [("program:\ud800", "program")], []), (keys, [(2 ** 63, *VERDICT[1:])])):
        with pytest.raises(ValueError):
            record.record(second, bad_keys, bad_verdicts)
        assert everything(folder) == before
    record.record(second, keys, [VERDICT])         # and the record is not left inside a transaction
    assert [e.ts for e in record.events()] == [10, 30] and len(record.verdicts(0, 100)) == 1
    record.close()


def test_a_transaction_holds_what_is_written_inside_together(folder):
    record = Store.open(folder)
    record.meta_set("last_tick", "1")
    before = everything(folder)

    def write(tick):
        record.add_event(event(5))
        record.snapshot_set("startup", {"a": "1"})
        record.meta_set("last_tick", tick)

    with pytest.raises(RuntimeError, match="planted"):
        with record.transaction():
            write("2")
            assert everything(folder) == before    # nobody sees half of it
            raise RuntimeError("planted")
    assert everything(folder) == before
    with record.transaction():
        write("2")
    assert (record.meta_get("last_tick"), record.snapshot_get("startup")) == ("2", {"a": "1"})
    record.meta_set("last_tick", "3")              # a write of its own again
    assert peek(folder, "SELECT value FROM meta") == [("3",)]
    record.close()


# --- what a start needs, cut by the engine's own clock ---------------------------------------------------------------

USED = ("exec_start", "connection", "startup_item", "signin", "gate_file")
HOUR = 3600


def tail(record, window, kinds):
    """All that `Store.tail` hands out one by one, as lists."""
    with record.tail(window, kinds) as (entities, startup, recent):
        return entities, list(startup), list(recent)


def keep(record, ts, subject, kind="exec_start", **attrs):
    """One event as the observer stores it: with its own subject as the key it shows."""
    return record.record(event(ts, kind=kind, subject=subject, **attrs), [(subject, subject.partition(":")[0])], [])


def test_tail_is_cut_in_stored_order_by_the_forward_steps(folder):
    record = Store.open(folder)
    assert tail(record, DAY, USED) == ({}, [], [])
    t = 100 * DAY
    stamps = [t, t + 10 * HOUR, t + 8 * HOUR, t + 20 * HOUR, t + 30 * HOUR]     # a step back of two hours in it
    for number, ts in enumerate(stamps):
        keep(record, ts, f"program:{number}")
    # from the newest back: 10 h, 12 h, nothing for the step back, 10 h
    for window, first in ((25 * HOUR, 1), (22 * HOUR + 1, 1), (22 * HOUR, 3), (10 * HOUR + 1, 3), (10 * HOUR, 4),
                          (32 * HOUR, 1), (32 * HOUR + 1, 0)):
        entities, startup, recent = tail(record, window, USED)
        assert [e.subject for e in recent] == [f"program:{n}" for n in range(first, 5)], window
        assert entities == {f"program:{n}": stamps[n] for n in range(first)}, window
        assert startup == []
    record.add_event(event(t + 31 * HOUR))         # the read has ended: the store can write again
    record.close()


def test_the_tail_is_read_event_by_event(folder, monkeypatch):
    """The owner's rules may look back for a month, which on a busy Mac is millions of events: no two are held at once."""
    record = Store.open(folder)
    with record.transaction():
        for n in range(1500):
            keep(record, 1000 + n, f"startup:/{n % 700}.plist" if n < 800 else f"program:{n}",
                 "startup_item" if n < 800 else "exec_start")
    held = events_held(monkeypatch)
    with record.tail(600, USED) as (entities, startup, recent):
        assert held.most == 0 and len(entities) == 700 + 100              # nothing is read before it is asked for
        assert sum(1 for _ in startup) == 700 and sum(1 for _ in recent) == 600
    assert held.most <= 2 and held.now == 0
    record.close()


def test_the_tail_is_one_state_of_the_record_and_ends_with_its_block(folder):
    """The observer writes and prunes between two reads elsewhere: here it cannot. Whoever stops half-way, or raises,
    leaves the record free."""
    record, other = Store.open(folder), Store.open(folder)
    ids = [keep(record, 10 + n, f"program:{n}") for n in range(600)]
    with record.tail(DAY, USED) as (entities, startup, recent):
        first = next(recent)
        other.prune(40 * DAY)                      # all of it is deleted
        keep(other, 40 * DAY, "program:later")
        assert [first.subject, *(e.subject for e in recent)] == [f"program:{n}" for n in range(600)]
        assert list(startup) == [] and entities == {}
    assert [e.subject for e in record.events()] == ["program:later"] and record.last_id() == ids[-1] + 1
    with record.tail(DAY, USED) as (_, _, recent):
        next(recent)
    with pytest.raises(RuntimeError, match="planted"):
        with record.tail(DAY, USED) as (_, _, recent):
            next(recent)
            raise RuntimeError("planted")
    keep(record, 41 * DAY, "program:last")         # and it can be written again
    assert record.prune(80 * DAY) == 2             # with a checkpoint that nothing holds back
    assert not (folder / "sense.db-wal").stat().st_size
    other.close()
    record.close()


def test_the_tails_start_is_the_id_of_its_first_event(folder):
    record = Store.open(folder)
    assert record.last_id() == 0 and record.tail_start(DAY, USED) > 10 ** 18       # nothing to spare: above every id
    t = 100 * DAY
    ids = [keep(record, ts, f"program:{n}") for n, ts in enumerate((t, t + 10 * HOUR, t + 8 * HOUR, t + 30 * HOUR))]
    ids.append(record.add_event(event(t + 31 * HOUR, kind="gap", subject="observer")))
    assert ids == sorted(ids) and record.last_id() == ids[-1]
    for window in (HOUR, 22 * HOUR, 22 * HOUR + 1, 32 * HOUR + 1):
        first = tail(record, window, USED)[2][0]
        assert ids[int(first.subject[-1])] == record.tail_start(window, USED), window
    assert [record.tail_start(window, USED) for window in (HOUR, 32 * HOUR + 1)] == [ids[3], ids[0]]
    last = record.add_event(event(t + 32 * HOUR))  # the read has ended: the store can write again
    assert record.prune(t + 30 * DAY + 20 * HOUR) == 3 and record.last_id() == last
    record.close()


def test_tail_counts_only_the_steps_the_engine_takes(folder):
    record = Store.open(folder)
    t = 100 * DAY
    keep(record, t, "program:a")
    record.add_event(event(t + 365 * DAY, kind="gap", subject="observer"))      # one tick a year ahead
    record.add_event(event(t + 365 * DAY, kind="exec_end", subject="program:a"))
    keep(record, t + 10, "program:b")
    entities, _, recent = tail(record, DAY, USED)
    assert entities == {}
    assert [(e.kind, e.ts) for e in recent] == [("exec_start", t), ("gap", t + 365 * DAY), ("exec_end", t + 365 * DAY),
                                                ("exec_start", t + 10)]
    entities, _, recent = tail(record, DAY, (*USED, "gap"))                      # counted, the year cuts the start off
    assert entities == {"program:a": t} and [e.ts for e in recent] == [t + 365 * DAY, t + 365 * DAY, t + 10]
    record.close()


def test_tail_takes_the_keys_and_the_startup_items_by_stored_order(folder):
    record = Store.open(folder)
    t, year = 100 * DAY, 365 * DAY
    keep(record, t + year, "program:ahead")        # shown only in a tick stamped a year ahead: known all the same
    keep(record, t + year, "startup:/c.plist", "startup_item", change="new")
    keep(record, t, "startup:/a.plist", "startup_item", change="new")
    keep(record, t - 50, "startup:/a.plist", "startup_item", change="changed")  # stored later, stamped earlier
    keep(record, t, "startup:/b.plist", "startup_item", change="new")
    keep(record, t + 2 * DAY, "startup:/b.plist", "startup_item", change="changed")
    entities, startup, recent = tail(record, DAY, USED)
    assert set(entities) == {"program:ahead", "startup:/a.plist", "startup:/b.plist", "startup:/c.plist"}
    assert [(e.subject, e.attrs["change"]) for e in startup] == [
        ("startup:/c.plist", "new"), ("startup:/a.plist", "changed"), ("startup:/b.plist", "new")]
    assert [(e.subject, e.attrs["change"]) for e in recent] == [("startup:/b.plist", "changed")]
    record.close()


def test_tail_knows_every_key_when_no_event_the_engine_uses_is_left(folder):
    record = Store.open(folder)
    keep(record, 5 * DAY, "program:a")
    record.add_event(event(100 * DAY, kind="gap", subject="observer"))
    record.prune(100 * DAY)                        # the start is gone; the key is kept
    assert [e.kind for e in record.events()] == ["gap"]
    assert tail(record, DAY, USED) == ({"program:a": 5 * DAY}, [], [])
    record.close()


def test_tail_skips_and_counts_what_cannot_be_read(folder):
    record = Store.open(folder)
    keep(record, 10, "program:a")
    keep(record, 20 + DAY, "program:b")
    conn = sqlite3.connect(folder / "sense.db", isolation_level=None)
    conn.execute("INSERT INTO events(ts, kind, subject, attrs) VALUES (?, 'exec_start', 'program:c', 'not json')",
                 (30 + DAY,))
    conn.execute("INSERT INTO events(ts, kind, subject, attrs) VALUES ('soon', 'exec_start', 'program:d', '{}')")
    conn.execute("UPDATE entities SET key = CAST(X'70FF' AS TEXT) WHERE key = 'program:a'")
    conn.close()
    entities, startup, recent = tail(record, DAY, USED)
    assert entities == {} and startup == []
    assert [e.subject for e in recent] == ["program:b"]
    assert record.bad_rows == 3                    # one key, two events
    record.close()


# --- values that cannot be read, and words that quote nothing --------------------------------------------------------

def test_a_snapshot_or_meta_value_that_is_not_utf8_is_skipped_and_counted(folder):
    record = Store.open(folder)
    record.snapshot_set("startup", {"a": "1", "b": "2", "c": "3", "d": "ü"})
    record.snapshot_set("self", {"b": "other"})
    record.meta_set("last_tick", "5")
    record.meta_set("stretch", "2")
    conn = sqlite3.connect(folder / "sense.db", isolation_level=None)
    conn.execute("UPDATE snapshots SET value = CAST(X'32FF' AS TEXT) WHERE organ = 'startup' AND key = 'b'")
    conn.execute("UPDATE snapshots SET key = CAST(X'63FF' AS TEXT) WHERE organ = 'startup' AND key = 'c'")
    conn.execute("UPDATE meta SET value = CAST(X'35FF' AS TEXT) WHERE key = 'last_tick'")
    conn.close()
    assert record.snapshot_get("startup") == {"a": "1", "d": "ü"} and record.bad_rows == 2
    assert record.snapshot_get("self") == {"b": "other"} and record.bad_rows == 2
    assert record.meta_get("last_tick") is None and record.bad_rows == 3
    assert record.meta_get("stretch") == "2" and record.bad_rows == 3
    record.snapshot_set("startup", {"a": "1"})     # written again: the damage is gone
    record.meta_set("last_tick", "6")
    assert record.snapshot_get("startup") == {"a": "1"} and record.meta_get("last_tick") == "6"
    assert record.bad_rows == 3
    record.close()


def test_an_error_in_words_quotes_nothing_of_the_record(folder):
    full = sqlite3.OperationalError("database or disk is full")
    assert store.in_words(full) == "OperationalError: database or disk is full"
    assert store.in_words(sqlite3.OperationalError("Could not decode to UTF-8 column 'value' with text 'MARKER'")) == \
        "OperationalError"
    assert store.in_words(sqlite3.IntegrityError("UNIQUE constraint failed: MARKER.key")) == "IntegrityError"
    Store.open(folder).close()
    with alarm(5), held(folder / "sense.db"):
        with pytest.raises(sqlite3.OperationalError) as caught:
            Store.open(folder, wait=0.1)
    assert store.in_words(caught.value) == "OperationalError: database is locked"
    fd = os.open(folder / "create.lock", os.O_RDWR)
    fcntl.flock(fd, fcntl.LOCK_EX)
    try:
        with alarm(5), pytest.raises(sqlite3.OperationalError) as caught:
            Store.open(folder, wait=0.1)
    finally:
        os.close(fd)
    assert store.in_words(caught.value).startswith("OperationalError: database is locked: another process")


def test_a_broken_record_is_reported_without_a_word_of_it(folder):
    Store.open(folder).close()
    conn = sqlite3.connect(folder / "sense.db", isolation_level=None)
    conn.execute("PRAGMA writable_schema = ON")
    conn.execute("UPDATE sqlite_master SET name = 'MARKERNAME', sql = 'CREATE TABLE verdicts(MARKERTEXT'"
                 " WHERE name = 'verdicts'")
    conn.close()
    with pytest.raises(StoreBroken) as caught:     # SQLite names the damaged table in its message
        Store.open(folder)
    assert "MARKER" not in str(caught.value) and str(caught.value).startswith("the record is broken")
    (folder / "sense.db").write_bytes(b"MARKER, not a database " * 300)
    with pytest.raises(StoreBroken) as caught:
        Store.open(folder)
    assert str(caught.value) == "the record is broken: DatabaseError: file is not a database"


# --- for the reports, and for the observer's look at its own file ----------------------------------------------------

def test_prune_notes_the_cutoff_it_used_and_never_lowers_it(folder):
    record = Store.open(folder)
    record.add_event(event(1))
    assert record.meta_get("pruned_before") is None
    assert record.prune((RETAIN_DAYS + 9) * DAY) == 1
    assert record.meta_get("pruned_before") == str(9 * DAY)
    record.prune((RETAIN_DAYS + 70) * DAY)         # a longer number: compared as numbers, not as text
    assert record.meta_get("pruned_before") == str(70 * DAY)
    record.prune((RETAIN_DAYS + 69) * DAY)         # the clock stepped back
    assert record.meta_get("pruned_before") == str(70 * DAY)
    record.meta_set("pruned_before", "not a number")
    record.prune((RETAIN_DAYS + 69) * DAY)
    assert record.meta_get("pruned_before") == str(69 * DAY)
    record.close()


def test_prune_removes_nothing_when_the_cutoff_cannot_be_noted(folder):
    record = Store.open(folder)
    record.add_event(event(1))
    record.add_verdict(1, "program:a", 1, "quiet", [], "r")
    before = everything(folder)
    with failing_write(record, 3):                 # after the two deletions
        record.prune(100 * DAY)
    assert everything(folder) == before
    assert record.prune(100 * DAY) == 2
    record.close()


def test_started_is_the_lowest_first_seen_of_the_entities(folder):
    record = Store.open(folder)
    record.add_event(event(3))
    assert record.started() is None                # without entities there is no start
    record.touch("program:b", "program", 50)
    record.touch("program:a", "program", 20)
    assert record.started() == 20
    record.touch("program:b", "program", 10)       # a later sighting with a lower stamp
    record.prune(1000 * DAY)                       # entities are kept
    assert record.started() == 10
    record.close()
    reader = Store.open_readonly(folder)
    assert reader.started() == 10
    reader.close()


def test_started_is_what_the_observer_has_noted(folder):
    record = Store.open(folder)
    record.touch("program:a", "program", 20)
    record.meta_set("started_at", "15")
    assert record.started() == 15
    record.close()
    reader = Store.open_readonly(folder)
    assert reader.started() == 15
    reader.close()
    record = Store.open(folder)
    for damaged in ("", "then", "1.5"):
        record.meta_set("started_at", damaged)
        assert record.started() == 20              # without it, the lowest first_seen
    record.close()


def test_a_sighting_from_before_the_record_began_does_not_make_a_key_older(folder):
    """One tick under a clock that is years behind: the key is still new on the day on which it was."""
    record = Store.open(folder)
    record.meta_set("started_at", str(100 * DAY))
    record.touch("program:a", "program", 103 * DAY)
    for ts in (5, 100 * DAY - 1):
        assert record.touch("program:a", "program", ts) is False
        assert record.first_seen("program:a") == 103 * DAY
    assert record.entities_between(103 * DAY, 104 * DAY) == {"program:a": 103 * DAY}
    record.touch("program:a", "program", 102 * DAY)        # the clock had only run ahead
    assert record.first_seen("program:a") == 102 * DAY
    record.touch("program:a", "program", 100 * DAY)
    assert record.first_seen("program:a") == 100 * DAY == record.started()
    record.close()


def test_size_bytes_is_the_size_of_the_record(folder):
    record = Store.open(folder)
    empty = record.size_bytes()
    for ts in range(300):
        record.add_event(event(ts, pad="x" * 200))
    assert record.size_bytes() > empty > 0         # what is only in the log yet is counted
    record.close()
    reader = Store.open_readonly(folder)
    assert reader.size_bytes() == (folder / "sense.db").stat().st_size
    reader.close()


def test_entities_between_takes_the_start_and_leaves_the_end(folder):
    record = Store.open(folder)
    for key, ts in (("program:a", 19), ("program:b", 20), ("program:c", 29), ("program:d", 30)):
        record.touch(key, "program", ts)
    assert record.entities_between(20, 30) == {"program:b": 20, "program:c": 29}
    assert record.entities_between(30, 20) == {}
    conn = sqlite3.connect(folder / "sense.db", isolation_level=None)
    conn.execute("UPDATE entities SET key = CAST(X'70FF' AS TEXT) WHERE key = 'program:c'")
    conn.close()
    assert record.entities_between(20, 30) == {"program:b": 20}
    assert record.bad_rows == 1
    record.close()


def test_the_store_says_whether_its_file_is_still_in_its_place(folder, tmp_path):
    record = Store.open(folder)
    db, elsewhere = folder / "sense.db", tmp_path / "elsewhere"
    record.add_event(event(1))
    record.prune(100 * DAY)
    assert record.in_place() is True
    os.rename(db, elsewhere)
    assert record.in_place() is False
    db.write_bytes(b"another file at the same name")
    assert record.in_place() is False
    db.unlink()
    db.symlink_to(elsewhere)                       # a link to it is not the file in its place
    assert record.in_place() is False
    db.unlink()
    os.rename(elsewhere, db)
    assert record.in_place() is True
    shutil.rmtree(folder)
    assert record.in_place() is False
    record.close()


def test_newest_aside_is_the_time_of_the_latest_copy(folder):
    folder.mkdir(mode=0o700)
    assert store.newest_aside(folder) is None
    for name in ("sense.db", "sense.db.broken-70", "sense.db.broken-500.1-wal", "sense.db.broken-9000x",
                 "sense.db.broken-", "xsense.db.broken-8000"):
        (folder / name).write_bytes(b"x")
    assert store.newest_aside(folder) == 500
