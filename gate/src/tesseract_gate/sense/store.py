"""The cell's record: one SQLite file, 0600 in a 0700 folder. Busy is waited for; only a broken file is StoreBroken."""

from __future__ import annotations

import contextlib
import errno
import fcntl
import json
import os
import sqlite3
import stat
import time
import urllib.parse
from collections.abc import Callable, Iterator, Mapping, Sequence
from pathlib import Path

from tesseract_gate.sense import RETAIN_DAYS
from tesseract_gate.sense.model import Event

DB_NAME = "sense.db"
SIDE_SUFFIXES = ("-wal", "-shm")
CREATE_LOCK = "create.lock"
RUN_LOCK = "run.lock"
DAY = 86_400
WAIT = 30.0
_POLL = 0.05
_SQLITE_BUSY, _SQLITE_LOCKED, _SQLITE_CORRUPT, _SQLITE_NOTADB = 5, 6, 11, 26


class StoreBroken(Exception):
    """The file is not a database, is malformed, or was written by a newer schema. Never raised for busy or locked."""


def _create_tables(conn: sqlite3.Connection) -> None:
    # One statement per execute: executescript would commit the open migration transaction.
    conn.execute("CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    conn.execute("CREATE TABLE events(id INTEGER PRIMARY KEY AUTOINCREMENT, ts INTEGER NOT NULL, kind TEXT NOT NULL,"
                 " subject TEXT NOT NULL, attrs TEXT NOT NULL)")
    conn.execute("CREATE INDEX events_ts ON events(ts, id)")
    conn.execute("CREATE TABLE entities(key TEXT PRIMARY KEY, kind TEXT NOT NULL, first_seen INTEGER NOT NULL,"
                 " last_seen INTEGER NOT NULL, days_seen INTEGER NOT NULL, last_day INTEGER NOT NULL)")
    conn.execute("CREATE TABLE verdicts(id INTEGER PRIMARY KEY AUTOINCREMENT, ts INTEGER NOT NULL,"
                 " subject TEXT NOT NULL, score INTEGER NOT NULL, verdict TEXT NOT NULL, facts TEXT NOT NULL,"
                 " rules_id TEXT NOT NULL)")
    conn.execute("CREATE INDEX verdicts_ts ON verdicts(ts, id)")
    conn.execute("CREATE TABLE snapshots(organ TEXT NOT NULL, key TEXT NOT NULL, value TEXT NOT NULL,"
                 " PRIMARY KEY (organ, key))")


SCHEMA = 1
MIGRATIONS: dict[int, Callable[[sqlite3.Connection], None]] = {1: _create_tables}


def _code(error: sqlite3.Error) -> int:
    return getattr(error, "sqlite_errorcode", 0) & 0xFF


def _busy(error: sqlite3.Error) -> bool:
    return isinstance(error, sqlite3.OperationalError) and _code(error) in (_SQLITE_BUSY, _SQLITE_LOCKED)


@contextlib.contextmanager
def _broken_is_store_broken() -> Iterator[None]:
    """Turn "not a database" and "malformed" into StoreBroken; every other error passes through unchanged."""
    try:
        yield
    except sqlite3.DatabaseError as error:
        if _code(error) in (_SQLITE_CORRUPT, _SQLITE_NOTADB):
            raise StoreBroken(f"the record is broken: {error}") from error
        raise


def _folder_is_real(folder: Path) -> os.stat_result:
    """A real folder by lstat: a link or a file in its place is refused, nothing is followed."""
    st = os.lstat(folder)
    if not stat.S_ISDIR(st.st_mode):
        raise NotADirectoryError(errno.ENOTDIR, "the record's place is not a real folder", str(folder))
    return st


def _make_folder(folder: Path) -> None:
    """Create the folder (one level, 0700) when missing; narrow an existing one to 0700."""
    try:
        os.mkdir(folder, 0o700)
    except FileExistsError:
        pass
    st = _folder_is_real(folder)
    if stat.S_IMODE(st.st_mode) != 0o700:
        fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        try:
            os.fchmod(fd, 0o700)
        finally:
            os.close(fd)


def _lock_file(path: Path) -> int:
    """Open (or create, 0600) a lock file without following a link and without blocking on a FIFO."""
    fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, 0o600)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise OSError(errno.EINVAL, "the lock is not a regular file", str(path))
        if stat.S_IMODE(st.st_mode) != 0o600:
            os.fchmod(fd, 0o600)
    except BaseException:
        os.close(fd)
        raise
    return fd


def _take(fd: int, deadline: float) -> None:
    """Take an exclusive flock, polling until the deadline; past it, the same error SQLite gives for a busy file."""
    while True:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return
        except BlockingIOError:
            if time.monotonic() >= deadline:
                raise sqlite3.OperationalError("database is locked: another process holds the record's lock") from None
            time.sleep(_POLL)


def _file_is_regular(path: Path) -> os.stat_result | None:
    """lstat the record's file and its side files: None when the file is missing; StoreBroken for a link, a FIFO
    or a folder in any of their places. Nothing is followed and nothing is opened: SQLite would block on a FIFO."""
    found = None
    for suffix in ("", *SIDE_SUFFIXES):
        try:
            st = os.lstat(f"{path}{suffix}")
        except FileNotFoundError:
            continue
        if not stat.S_ISREG(st.st_mode):
            raise StoreBroken(f"{path.name}{suffix} is not a regular file")
        if not suffix:
            found = st
    return found


def _prepare_file(path: Path) -> None:
    """Under the creation lock: create the file 0600, or narrow an existing regular file to 0600."""
    st = _file_is_regular(path)
    if st is None:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        try:
            os.fchmod(fd, 0o600)
        finally:
            os.close(fd)
    elif stat.S_IMODE(st.st_mode) != 0o600:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise StoreBroken(f"{path.name} is not a regular file")
            os.fchmod(fd, 0o600)
        finally:
            os.close(fd)


def _set_busy_timeout(conn: sqlite3.Connection, seconds: float) -> None:
    conn.execute(f"PRAGMA busy_timeout = {max(0, int(seconds * 1000))}")


def _version(conn: sqlite3.Connection) -> int:
    conn.execute("SELECT count(*) FROM sqlite_master").fetchone()     # loads the schema: a malformed one fails here
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    if version > SCHEMA:
        raise StoreBroken(f"the record's schema {version} is newer than this code's {SCHEMA}")
    return version


def _connect_and_migrate(path: Path, timeout: float) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path), timeout=timeout, isolation_level=None)
    try:
        with _broken_is_store_broken():
            _set_busy_timeout(conn, timeout)
            conn.execute("PRAGMA journal_mode = WAL").fetchone()
            conn.execute("BEGIN IMMEDIATE")
            try:
                version = _version(conn)
                for step in range(version + 1, SCHEMA + 1):
                    MIGRATIONS[step](conn)
                if version != SCHEMA:
                    conn.execute(f"PRAGMA user_version = {SCHEMA}")
                conn.execute("COMMIT")
            except BaseException:
                with contextlib.suppress(sqlite3.Error):
                    conn.execute("ROLLBACK")
                raise
    except BaseException:
        conn.close()
        raise
    return conn


class Store:
    """An open record. Writes go through short transactions; reads see what is committed."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        conn.row_factory = sqlite3.Row
        self._conn = conn

    @classmethod
    def open(cls, folder: Path, *, wait: float = WAIT) -> Store:
        """Open the record for writing, creating or migrating it under folder/create.lock.

        "database is locked" is retried until `wait` seconds have passed, then raised as sqlite3.OperationalError.
        """
        folder = Path(folder)
        deadline = time.monotonic() + wait
        _make_folder(folder)
        lock = _lock_file(folder / CREATE_LOCK)
        try:
            _take(lock, deadline)
            path = folder / DB_NAME
            _prepare_file(path)
            while True:
                try:
                    conn = _connect_and_migrate(path, max(0.0, deadline - time.monotonic()))
                    break
                except sqlite3.OperationalError as error:
                    if not _busy(error) or time.monotonic() >= deadline:
                        raise
                    time.sleep(_POLL)
        finally:
            os.close(lock)                       # closing the descriptor releases the flock
        _set_busy_timeout(conn, wait)
        return cls(conn)

    @classmethod
    def open_readonly(cls, folder: Path) -> Store | None:
        """Open an existing record with mode=ro. Never creates, migrates or locks; None when there is no record.

        The main file's bytes never change. To read a WAL database safely SQLite may create the shared-memory index
        (sense.db-shm) and an empty log (sense.db-wal) beside it, with the main file's mode.
        """
        folder = Path(folder)
        try:
            _folder_is_real(folder)
        except FileNotFoundError:
            return None
        path = folder / DB_NAME
        if _file_is_regular(path) is None:
            return None
        uri = f"file:{urllib.parse.quote(str(path))}?mode=ro"
        conn = sqlite3.connect(uri, uri=True, timeout=WAIT, isolation_level=None)
        try:
            with _broken_is_store_broken():
                _set_busy_timeout(conn, WAIT)
                version = _version(conn)
        except BaseException:
            conn.close()
            raise
        if version == 0:                          # created but never set up: not yet a record
            conn.close()
            return None
        return cls(conn)

    def close(self) -> None:
        self._conn.close()

    @contextlib.contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        with _broken_is_store_broken():
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                yield self._conn
                self._conn.execute("COMMIT")
            except BaseException:
                with contextlib.suppress(sqlite3.Error):
                    self._conn.execute("ROLLBACK")
                raise

    def _query(self, sql: str, params: Sequence[object] = ()) -> list[sqlite3.Row]:
        with _broken_is_store_broken():
            return self._conn.execute(sql, params).fetchall()

    # events

    def add_event(self, event: Event) -> int:
        attrs = json.dumps(dict(event.attrs), ensure_ascii=False, separators=(",", ":"))
        with self._transaction() as conn:
            cursor = conn.execute("INSERT INTO events(ts, kind, subject, attrs) VALUES (?, ?, ?, ?)",
                                  (event.ts, event.kind, event.subject, attrs))
            return cursor.lastrowid

    def events(self, since: int | None = None, until: int | None = None,
               kinds: Sequence[str] | None = None) -> Iterator[Event]:
        """Events with since <= ts < until (either bound optional), of the given kinds, in (ts, id) order."""
        where, params = [], []
        if since is not None:
            where.append("ts >= ?")
            params.append(since)
        if until is not None:
            where.append("ts < ?")
            params.append(until)
        if kinds is not None:
            kinds = list(kinds)
            if not kinds:
                return
            where.append(f"kind IN ({', '.join('?' for _ in kinds)})")
            params.extend(kinds)
        sql = "SELECT ts, kind, subject, attrs FROM events"
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY ts, id"
        with _broken_is_store_broken():
            cursor = self._conn.execute(sql, params)
        while True:
            with _broken_is_store_broken():
                rows = cursor.fetchmany(256)
            if not rows:
                return
            for row in rows:
                yield Event(row["ts"], row["kind"], row["subject"], json.loads(row["attrs"]))

    # entities

    def touch(self, key: str, kind: str, ts: int) -> bool:
        """Record that key was seen at ts; true when it was never seen before.

        days_seen counts distinct UTC days moving forward: a day at or before the last counted one adds nothing,
        so a clock moving back never changes first_seen, last_seen or days_seen downward.
        """
        day = ts // DAY
        with self._transaction() as conn:
            row = conn.execute("SELECT last_seen, days_seen, last_day FROM entities WHERE key = ?", (key,)).fetchone()
            if row is None:
                conn.execute("INSERT INTO entities(key, kind, first_seen, last_seen, days_seen, last_day)"
                             " VALUES (?, ?, ?, ?, 1, ?)", (key, kind, ts, ts, day))
                return True
            days_seen, last_day = row["days_seen"], row["last_day"]
            if day > last_day:
                days_seen, last_day = days_seen + 1, day
            conn.execute("UPDATE entities SET last_seen = ?, days_seen = ?, last_day = ? WHERE key = ?",
                         (max(row["last_seen"], ts), days_seen, last_day, key))
            return False

    def first_seen(self, key: str) -> int | None:
        rows = self._query("SELECT first_seen FROM entities WHERE key = ?", (key,))
        return rows[0]["first_seen"] if rows else None

    def entities_before(self, ts: int) -> dict[str, int]:
        """Every entity first seen before ts, with its first_seen."""
        rows = self._query("SELECT key, first_seen FROM entities WHERE first_seen < ?", (ts,))
        return {row["key"]: row["first_seen"] for row in rows}

    # verdicts

    def add_verdict(self, ts: int, subject: str, score: int, verdict: str, facts: Sequence[str],
                    rules_id: str) -> None:
        with self._transaction() as conn:
            conn.execute("INSERT INTO verdicts(ts, subject, score, verdict, facts, rules_id) VALUES (?, ?, ?, ?, ?, ?)",
                         (ts, subject, score, verdict, json.dumps(list(facts), separators=(",", ":")), rules_id))

    def verdicts(self, since: int, until: int) -> list[sqlite3.Row]:
        """Verdicts with since <= ts < until, in (ts, id) order."""
        return self._query("SELECT id, ts, subject, score, verdict, facts, rules_id FROM verdicts"
                           " WHERE ts >= ? AND ts < ? ORDER BY ts, id", (since, until))

    # snapshots and meta

    def snapshot_get(self, organ: str) -> dict[str, str]:
        rows = self._query("SELECT key, value FROM snapshots WHERE organ = ?", (organ,))
        return {row["key"]: row["value"] for row in rows}

    def snapshot_set(self, organ: str, values: Mapping[str, str]) -> None:
        """Replace this organ's rows, and only this organ's, in one transaction."""
        with self._transaction() as conn:
            conn.execute("DELETE FROM snapshots WHERE organ = ?", (organ,))
            conn.executemany("INSERT INTO snapshots(organ, key, value) VALUES (?, ?, ?)",
                             [(organ, key, value) for key, value in values.items()])

    def meta_get(self, key: str) -> str | None:
        rows = self._query("SELECT value FROM meta WHERE key = ?", (key,))
        return rows[0]["value"] if rows else None

    def meta_set(self, key: str, value: str) -> None:
        with self._transaction() as conn:
            conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?)", (key, value))

    def prune(self, now: int) -> int:
        """Delete events and verdicts older than RETAIN_DAYS; entities are kept. Returns the number of rows removed."""
        cutoff = now - RETAIN_DAYS * DAY
        with self._transaction() as conn:
            removed = conn.execute("DELETE FROM events WHERE ts < ?", (cutoff,)).rowcount
            removed += conn.execute("DELETE FROM verdicts WHERE ts < ?", (cutoff,)).rowcount
        return removed


def _taken(path: Path) -> bool:
    return os.path.lexists(path)


def move_aside(folder: Path, now: int) -> Path:
    """Rename sense.db and its -wal and -shm to sense.db.broken-<now> (adding .1, .2, ... when taken).

    Nothing is overwritten and nothing is deleted. Done under the creation lock, so no open starts in between.
    """
    folder = Path(folder)
    _folder_is_real(folder)
    lock = _lock_file(folder / CREATE_LOCK)
    try:
        _take(lock, time.monotonic() + WAIT)
        main = folder / DB_NAME
        if not _taken(main):
            raise FileNotFoundError(errno.ENOENT, "there is no record to move aside", str(main))
        base, n = f"{DB_NAME}.broken-{now}", 0
        while True:
            name = base if n == 0 else f"{base}.{n}"
            if not any(_taken(folder / (name + suffix)) for suffix in ("", *SIDE_SUFFIXES)):
                break
            n += 1
        for suffix in (*SIDE_SUFFIXES, ""):      # side files first: the main file never stands alone with a stale log
            source = folder / (DB_NAME + suffix)
            if _taken(source):
                os.rename(source, folder / (name + suffix))
    finally:
        os.close(lock)
    return folder / name


def run_lock(folder: Path) -> int | None:
    """Take folder/run.lock exclusively without waiting: the descriptor, or None when another holder has it."""
    folder = Path(folder)
    _folder_is_real(folder)
    fd = _lock_file(folder / RUN_LOCK)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(fd)
        return None
    except BaseException:
        os.close(fd)
        raise
    return fd
