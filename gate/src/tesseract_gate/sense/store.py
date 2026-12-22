"""The cell's record: one SQLite file, 0600 in a 0700 folder. Busy is waited for; only a broken file is StoreBroken."""

from __future__ import annotations

import contextlib
import errno
import fcntl
import json
import os
import re
import sqlite3
import stat
import time
import urllib.parse
from collections.abc import Callable, Iterator, Mapping, Sequence
from pathlib import Path

from tesseract_gate.sense import RETAIN_DAYS
from tesseract_gate.sense.model import Event

DB_NAME = "sense.db"
SIDE_SUFFIXES = ("-wal", "-shm", "-journal")
CREATE_LOCK = "create.lock"
RUN_LOCK = "run.lock"
APPLICATION_ID = 0x54475345                  # "TGSE": the cell's record, set when the file is set up
DAY = 86_400
WAIT = 30.0
_POLL = 0.05
_INT_MIN, _INT_MAX = -2 ** 63, 2 ** 63 - 1
_SQLITE_BUSY, _SQLITE_LOCKED, _SQLITE_READONLY, _SQLITE_CORRUPT, _SQLITE_NOTADB = 5, 6, 8, 11, 26
_ASIDE = re.compile(r"sense\.db\.broken-([0-9]+)(?:\.[0-9]+)?(?:-wal|-shm|-journal)?", re.ASCII)
_HELD = "database is locked: another process holds the record's lock"
_NO_WAL = "the record cannot use WAL here"
# SQLite's own sentence for a whole class of errors quotes nothing. Its other messages can: a value that is not UTF-8,
# the name of a damaged table.
_FIXED_WORDS = frozenset((_HELD, "database is locked", "database table is locked", "database or disk is full",
                          "disk I/O error", "unable to open database file", "attempt to write a readonly database",
                          "access permission denied", "database disk image is malformed", "file is not a database",
                          "out of memory", "interrupted"))


class StoreBroken(Exception):
    """The file is not a database, is malformed, is not the cell's record, or has a schema this code cannot read.

    Never raised for busy or locked."""


def in_words(error: sqlite3.Error) -> str:
    """The error's class, with its message only when that is one of SQLite's fixed sentences or this module's own: no
    text from the record is ever in it."""
    text = str(error)
    return f"{type(error).__name__}: {text}" if text in _FIXED_WORDS or text.startswith(_NO_WAL) \
        else type(error).__name__


# What sqlite_master holds in a record of schema 1, in SQLite's own spelling: type, name, table and sql. What is named
# sqlite_ SQLite makes by itself. An entity's `first_event` is the id of the event that first showed the key.
_TABLES = (
    ("table", "meta", "meta", "CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT NOT NULL)"),
    ("index", "sqlite_autoindex_meta_1", "meta", None),
    ("table", "events", "events", "CREATE TABLE events(id INTEGER PRIMARY KEY AUTOINCREMENT, ts INTEGER NOT NULL,"
                                  " kind TEXT NOT NULL, subject TEXT NOT NULL, attrs TEXT NOT NULL)"),
    ("table", "sqlite_sequence", "sqlite_sequence", "CREATE TABLE sqlite_sequence(name,seq)"),
    ("index", "events_ts", "events", "CREATE INDEX events_ts ON events(ts, id)"),
    ("table", "entities", "entities", "CREATE TABLE entities(key TEXT PRIMARY KEY, kind TEXT NOT NULL,"
                                      " first_seen INTEGER NOT NULL, last_seen INTEGER NOT NULL,"
                                      " days_seen INTEGER NOT NULL, last_day INTEGER NOT NULL,"
                                      " first_event INTEGER NOT NULL)"),
    ("index", "sqlite_autoindex_entities_1", "entities", None),
    ("table", "verdicts", "verdicts", "CREATE TABLE verdicts(id INTEGER PRIMARY KEY AUTOINCREMENT, ts INTEGER NOT NULL,"
                                      " subject TEXT NOT NULL, score INTEGER NOT NULL, verdict TEXT NOT NULL,"
                                      " facts TEXT NOT NULL, rules_id TEXT NOT NULL)"),
    ("index", "verdicts_ts", "verdicts", "CREATE INDEX verdicts_ts ON verdicts(ts, id)"),
    ("table", "snapshots", "snapshots", "CREATE TABLE snapshots(organ TEXT NOT NULL, key TEXT NOT NULL,"
                                        " value TEXT NOT NULL, PRIMARY KEY (organ, key))"),
    ("index", "sqlite_autoindex_snapshots_1", "snapshots", None),
)


def _create_tables(conn: sqlite3.Connection) -> None:
    for _, name, _, sql in _TABLES:              # one by one: executescript would commit the open migration transaction
        if not name.startswith("sqlite_"):
            conn.execute(sql)


SCHEMA = 1
MIGRATIONS: dict[int, Callable[[sqlite3.Connection], None]] = {1: _create_tables}
MADE = {1: _TABLES}                              # what a record of each schema holds: compared at every open
_TIMES = (("events", "ts"), ("verdicts", "ts"), ("entities", "first_seen"), ("entities", "last_seen"))


# For every subject, its newest startup_item event (by stored order) stamped before a time, or stored before an event:
# the item's state then.
_STATE_BEFORE = "SELECT max(id) FROM events WHERE kind = 'startup_item' AND ts < ? GROUP BY subject"
_STATE_BEFORE_ID = "SELECT max(id) FROM events WHERE kind = 'startup_item' AND id < ? GROUP BY subject"
# What a prune leaves of the events before a time: those states, and the last word on how often the cell looked.
_KEPT_BEFORE = "SELECT max(id) FROM events WHERE kind IN ('startup_item', 'pace') AND ts < ? GROUP BY subject"


def _decode(value: object) -> str:
    if not isinstance(value, bytes):
        raise ValueError("a stored text column holds no text")
    return value.decode("utf-8")


def _code(error: sqlite3.Error) -> int:
    return getattr(error, "sqlite_errorcode", 0) & 0xFF


def _busy(error: sqlite3.Error) -> bool:
    return isinstance(error, sqlite3.OperationalError) and _code(error) in (_SQLITE_BUSY, _SQLITE_LOCKED)


@contextlib.contextmanager
def _broken_is_store_broken() -> Iterator[None]:
    """Turn "not a database" and "malformed" into StoreBroken, and an error whose words are no text, for they quote a
    damaged name. Every other error passes through unchanged."""
    try:
        yield
    except UnicodeDecodeError as error:
        raise StoreBroken("the record is broken: a name in it is not text") from error
    except sqlite3.DatabaseError as error:
        if _code(error) in (_SQLITE_CORRUPT, _SQLITE_NOTADB):
            raise StoreBroken(f"the record is broken: {in_words(error)}") from error
        raise


def _int(value: object, what: str) -> int:
    if not isinstance(value, int) or not _INT_MIN <= value <= _INT_MAX:
        raise ValueError(f"{what} must be an integer that fits in 64 bits")
    return value


def _text(value: object, what: str) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{what} must be text")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise ValueError(f"{what} is not UTF-8 text") from None
    return value


def _narrow(path: Path, st: os.stat_result) -> None:
    """For a folder found in place: clear the group and other bits, never add one."""
    bits = stat.S_IMODE(st.st_mode)
    if bits & 0o077:
        os.chmod(path, bits & ~0o077)


def _own_file(path: Path | str, st: os.stat_result) -> None:
    """One of the record's own files: exactly 0600. chmod opens nothing, so no lock SQLite holds is dropped."""
    if stat.S_IMODE(st.st_mode) != 0o600:
        os.chmod(path, 0o600)


def _now(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= _INT_MAX:
        raise ValueError("now must be a whole number of seconds, not negative")
    return value


def _folder_is_real(folder: Path) -> os.stat_result:
    """A real folder by lstat: a link or a file in its place is refused, nothing is followed."""
    st = os.lstat(folder)
    if not stat.S_ISDIR(st.st_mode):
        raise NotADirectoryError(errno.ENOTDIR, "the record's place is not a real folder", str(folder))
    return st


def _make_folder(folder: Path) -> None:
    """Create the folder (one level) with exactly 0700, whatever the umask; narrow one that is already there."""
    try:
        os.mkdir(folder, 0o700)
    except FileExistsError:
        _narrow(folder, _folder_is_real(folder))
        return
    if stat.S_IMODE(_folder_is_real(folder).st_mode) != 0o700:
        os.chmod(folder, 0o700)


def _lock_file(path: Path) -> int:
    """Open (or create) a lock file, exactly 0600, without following a link and without blocking on a FIFO."""
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        pass
    else:
        if stat.S_ISREG(st.st_mode):
            _own_file(path, st)                  # a lock that lost its owner bits could not be opened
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
                raise sqlite3.OperationalError(_HELD) from None
            time.sleep(_POLL)


def _file_of(path: Path) -> tuple[int, int]:
    """Which file stands at the name itself: a link there is another file than the one it leads to."""
    st = os.lstat(path)
    return st.st_dev, st.st_ino


def _file_is_regular(path: Path) -> os.stat_result | None:
    """lstat the record's file and its side files. None when none of them exists.

    StoreBroken for a link, a FIFO or a folder in any of their places (nothing is followed and nothing is opened:
    SQLite would block on a FIFO), and for side files without the main file: an old log is never replaced silently.
    """
    found, sides = None, False
    for suffix in ("", *SIDE_SUFFIXES):
        try:
            st = os.lstat(f"{path}{suffix}")
        except FileNotFoundError:
            continue
        if not stat.S_ISREG(st.st_mode):
            raise StoreBroken(f"{path.name}{suffix} is not a regular file")
        if suffix:
            sides = True
        else:
            found = st
    if found is None and sides:
        raise StoreBroken(f"side files of {path.name} are there without it")
    return found


def _prepare_file(path: Path) -> bool:
    """Under the creation lock: create the file with exactly 0600 (True), or set an existing record's file and its
    side files to exactly 0600 (False). The new file is a new inode: no lock of this process can be on it."""
    st = _file_is_regular(path)
    if st is None:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        try:
            os.fchmod(fd, 0o600)
        finally:
            os.close(fd)
        return True
    _own_file(path, st)
    for suffix in SIDE_SUFFIXES:
        try:
            _own_file(f"{path}{suffix}", os.lstat(f"{path}{suffix}"))
        except FileNotFoundError:
            continue
    return False


def _set_busy_timeout(conn: sqlite3.Connection, busy: float) -> None:
    conn.execute(f"PRAGMA busy_timeout = {max(0, int(busy * 1000))}")


def _settings(conn: sqlite3.Connection, busy: float) -> None:
    """Connection settings only; none of them writes to the file."""
    _set_busy_timeout(conn, busy)
    conn.execute("PRAGMA temp_store = MEMORY")       # no temporary file anywhere outside the cell's folder
    conn.execute("PRAGMA secure_delete = ON")        # a pruned row leaves no bytes behind
    conn.execute("PRAGMA checkpoint_fullfsync = ON")            # through the disk's own memory, where a Mac's fsync ends


def _header(conn: sqlite3.Connection) -> tuple[int, int]:
    conn.execute("SELECT count(*) FROM sqlite_master").fetchone()     # loads the schema: a malformed one fails here
    return conn.execute("PRAGMA application_id").fetchone()[0], conn.execute("PRAGMA user_version").fetchone()[0]


def _unset(conn: sqlite3.Connection) -> bool:
    """A file that is being set up, or whose set-up failed: no identity, no version, no schema."""
    return _header(conn) == (0, 0) and conn.execute("SELECT count(*) FROM sqlite_master").fetchone()[0] == 0


def _check(conn: sqlite3.Connection) -> int:
    """Read only: the file must be the cell's record, with a schema from 1 to SCHEMA. Returns the version."""
    application_id, version = _header(conn)
    if application_id != APPLICATION_ID:
        raise StoreBroken("the file is not the cell's record")
    if version > SCHEMA:
        raise StoreBroken(f"the record's schema {version} is newer than this code's {SCHEMA}")
    if version < 1:
        raise StoreBroken(f"the record's schema {version} is not valid")
    if version in MADE and _tables(conn) != {tuple(None if text is None else text.encode() for text in row)
                                             for row in MADE[version]}:
        raise StoreBroken("the record's tables are not those this code makes")
    return version


def _tables(conn: sqlite3.Connection) -> set[tuple[bytes | None, ...]]:
    """sqlite_master as bytes: a byte that is wrong in it need not be text."""
    return set(map(tuple, conn.execute("SELECT CAST(type AS BLOB), CAST(name AS BLOB), CAST(tbl_name AS BLOB),"
                                       " CAST(sql AS BLOB) FROM sqlite_master")))


def _sound(conn: sqlite3.Connection) -> bool:
    """Look at every page, at every index against its table, and at every stored time: a whole number."""
    return [tuple(row) for row in conn.execute("PRAGMA integrity_check(1)")] == [("ok",)] and not any(
        conn.execute(f"SELECT 1 FROM {table} WHERE typeof({column}) <> 'integer' LIMIT 1").fetchone()
        for table, column in _TIMES)


def _connect_readonly(path: Path, busy: float) -> sqlite3.Connection | None:
    """A mode=ro connection to a checked record; None while the file is not set up. SQLite may create sense.db-shm
    and an empty sense.db-wal. A read-only connection never checkpoints, so it changes neither file."""
    uri = f"file:{urllib.parse.quote(str(path))}?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=busy, isolation_level=None)
    try:
        with _broken_is_store_broken():
            _settings(conn, busy)
            if _unset(conn):
                conn.close()
                return None
            _check(conn)
    except BaseException:
        conn.close()
        raise
    return conn


def _accept_readonly(path: Path, busy: float) -> None:
    """Decide through a read-only connection whether an existing file is the record, before a writing connection
    touches it: a refused record is not changed (a writing connection would checkpoint its log on close)."""
    try:
        probe = _connect_readonly(path, busy)
    except sqlite3.OperationalError as error:
        if _code(error) != _SQLITE_READONLY:
            raise
        return                                   # a rollback journal waits: the writer recovers it, then checks
    if probe is None:
        raise StoreBroken("the file was never set up as the cell's record")
    probe.close()


def _remove_unset(path: Path) -> None:
    """After a failed set-up of a file this call created: remove it and its side files, but only while it is still
    empty of the record's identity. Any doubt leaves everything in place."""
    with contextlib.suppress(sqlite3.Error, OSError, StoreBroken):
        conn = sqlite3.connect(f"file:{urllib.parse.quote(str(path))}?mode=ro", uri=True, timeout=0,
                               isolation_level=None)
        try:
            unset = _unset(conn)
        finally:
            conn.close()
        if not unset:
            return
        for suffix in (*SIDE_SUFFIXES, ""):
            name = f"{path}{suffix}"
            try:
                if stat.S_ISREG(os.lstat(name).st_mode):
                    os.unlink(name)
            except FileNotFoundError:
                continue


def _connect_and_migrate(path: Path, created: bool, timeout: float) -> sqlite3.Connection:
    """Connect for writing. An existing file is accepted through a read-only connection first and checked again
    before anything is written; only a file this code has just created empty, under the creation lock, is set up."""
    if not created:
        _accept_readonly(path, timeout)
    conn = sqlite3.connect(str(path), timeout=timeout, isolation_level=None)
    try:
        with _broken_is_store_broken():
            _settings(conn, timeout)
            if not created:
                _check(conn)
            mode = conn.execute("PRAGMA journal_mode = WAL").fetchone()[0]
            if str(mode).lower() != "wal":
                raise sqlite3.OperationalError(f"{_NO_WAL} (journal mode {mode})")
            conn.execute("BEGIN IMMEDIATE")
            try:
                if created and _header(conn) == (0, 0):
                    conn.execute(f"PRAGMA application_id = {APPLICATION_ID}")
                    version = 0
                else:
                    version = _check(conn)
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
    """An open record. Writes go through short transactions; reads see what is committed.

    `bad_rows` counts the stored rows that could not be read back (events, entity keys, snapshot rows and meta values)
    and were skipped, each time one is read: take the difference around one pass."""

    def __init__(self, conn: sqlite3.Connection, busy: float = WAIT, path: Path | None = None) -> None:
        conn.row_factory = sqlite3.Row
        self._conn = conn
        self._busy = busy
        self._writing = False                    # inside `transaction`
        self._place = None if path is None else (path, _file_of(path))
        self.bad_rows = 0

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
            created = _prepare_file(path)
            conn = None
            try:
                while True:
                    try:
                        conn = _connect_and_migrate(path, created, max(0.0, deadline - time.monotonic()))
                        break
                    except sqlite3.OperationalError as error:
                        if not _busy(error) or time.monotonic() >= deadline:
                            raise
                        time.sleep(_POLL)
                _settings(conn, wait)
                record = cls(conn, wait, path)
            except BaseException:
                if conn is not None:
                    conn.close()
                if created:                      # a failed first start must not look like a broken record
                    _remove_unset(path)
                raise
        finally:
            os.close(lock)                       # closing the descriptor releases the flock
        return record

    @classmethod
    def open_readonly(cls, folder: Path) -> Store | None:
        """Open an existing record with mode=ro. Never creates, migrates, locks or changes a mode.

        None when there is no record: no folder, no file, or a file not set up yet (0 bytes, or no identity, version
        or schema: a writer is setting it up). The main
        file's bytes never change. To read a WAL database safely SQLite may create the shared-memory index
        (sense.db-shm) and an empty log (sense.db-wal) beside it, with the main file's mode.
        """
        folder = Path(folder)
        try:
            _folder_is_real(folder)
        except FileNotFoundError:
            return None
        path = folder / DB_NAME
        st = _file_is_regular(path)
        if st is None or st.st_size == 0:
            return None
        conn = _connect_readonly(path, WAIT)
        return None if conn is None else cls(conn)

    def close(self) -> None:
        self._conn.close()

    def check(self) -> None:
        """Look at the whole record once: StoreBroken when it is damaged inside. Opening reads the first page only, and
        what nothing reads at a start would fail the first write that needs it."""
        with _broken_is_store_broken():
            if not _sound(self._conn):
                raise StoreBroken("the record is damaged inside")

    def in_place(self) -> bool:
        """Whether the record's name still leads to the file this Store opened. False once the file was deleted, moved
        or replaced: what is written after that goes to a file nobody finds. Only a Store that `open` made knows its
        file; any other says True."""
        if self._place is None:
            return True
        path, opened = self._place
        try:
            return _file_of(path) == opened
        except (FileNotFoundError, NotADirectoryError):
            return False

    @contextlib.contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """What is written inside is stored together or not at all. Every write below is a transaction of its own, and
        takes part in the open one when there is one."""
        if self._writing:
            yield self._conn
            return
        with _broken_is_store_broken():
            self._conn.execute("BEGIN IMMEDIATE")
            self._writing = True
            try:
                yield self._conn
                self._conn.execute("COMMIT")
            except BaseException:
                with contextlib.suppress(sqlite3.Error):
                    self._conn.execute("ROLLBACK")
                raise
            finally:
                self._writing = False

    @contextlib.contextmanager
    def _one_state(self) -> Iterator[None]:
        """Several reads that see one state of the record."""
        with _broken_is_store_broken():
            self._conn.execute("BEGIN")
            try:
                yield
            finally:
                with contextlib.suppress(sqlite3.Error):
                    self._conn.execute("COMMIT")

    def _query(self, sql: str, params: Sequence[object] = ()) -> list[sqlite3.Row]:
        with _broken_is_store_broken():
            return self._conn.execute(sql, params).fetchall()

    # events

    def record(self, event: Event, keys: Sequence[tuple[str, str]], verdicts: Sequence[tuple]) -> int:
        """One event with what the engine made of it: the `(key, kind)` pairs it touched, each seen at the event's own
        ts, and the verdicts it raised, each the arguments of `add_verdict`. All of it is stored, or none of it.
        Returns the event's id."""
        with self.transaction():
            ident = self.add_event(event)
            for key, kind in keys:
                self.touch(key, kind, event.ts)
            for verdict in verdicts:
                self.add_verdict(*verdict)
        return ident

    def add_event(self, event: Event) -> int:
        ts = _int(event.ts, "ts")
        attrs = json.dumps(dict(event.attrs), ensure_ascii=False, separators=(",", ":"))
        with self.transaction() as conn:
            cursor = conn.execute("INSERT INTO events(ts, kind, subject, attrs) VALUES (?, ?, ?, ?)",
                                  (ts, event.kind, event.subject, attrs))
            return cursor.lastrowid

    def _read_events(self, where: str, params: Sequence[object]) -> Iterator[Event]:
        """Events matching `where`, in stored order. The text columns are read as bytes and decoded per row, so a row
        that cannot be read as an Event (bad UTF-8, bad JSON, an unknown kind) is skipped and counted in bad_rows."""
        sql = ("SELECT ts, CAST(kind AS BLOB), CAST(subject AS BLOB), CAST(attrs AS BLOB) FROM events"
               f"{' WHERE ' + where if where else ''} ORDER BY id")
        with _broken_is_store_broken():
            cursor = self._conn.execute(sql, params)
        while True:
            with _broken_is_store_broken():
                rows = cursor.fetchmany(256)
            if not rows:
                return
            for ts, kind, subject, attrs in rows:
                try:
                    event = Event(ts, _decode(kind), _decode(subject), json.loads(_decode(attrs)))
                except (ValueError, TypeError, RecursionError):
                    self.bad_rows += 1
                    continue
                yield event

    def events(self, since: int | None = None, until: int | None = None,
               kinds: Sequence[str] | None = None) -> Iterator[Event]:
        """Events with since <= ts < until (either bound optional), of the given kinds, in the order they were stored.

        After the clock stepped back, stored order is the order the live engine saw. A stored row that cannot be read
        as an Event is skipped and counted in bad_rows."""
        where, params = [], []
        if since is not None:
            where.append("ts >= ?")
            params.append(_int(since, "since"))
        if until is not None:
            where.append("ts < ?")
            params.append(_int(until, "until"))
        if kinds is not None:
            kinds = [_text(kind, "kind") for kind in kinds]
            if not kinds:
                return
            where.append(f"kind IN ({', '.join('?' for _ in kinds)})")
            params.extend(kinds)
        yield from self._read_events(" AND ".join(where), params)

    def warmup(self, at: int, window: int) -> tuple[dict[str, int], list[Event], list[Event]]:
        """What an engine needs to start at `at`, read in one snapshot: the entities first seen before at - window;
        for every subject, its newest startup_item event with ts < at - window (its state at the start of the window,
        whatever came later); and every event with at - window <= ts < at. Both lists are in stored order (newest is
        by stored order too); unreadable rows are skipped and counted."""
        at, window = _int(at, "at"), _int(window, "window")
        start = _int(at - window, "at - window")
        with self._one_state():
            entities = self.entities_before(start)
            startup = list(self._read_events(f"id IN ({_STATE_BEFORE})", (start,)))
            recent = list(self._read_events("ts >= ? AND ts < ?", (start, at)))
        return entities, startup, recent

    @contextlib.contextmanager
    def tail(self, window: int, kinds: Sequence[str]) -> Iterator[tuple[dict[str, int], Iterator[Event],
                                                                        Iterator[Event]]]:
        """What an engine needs to go on where the last one stopped, cut in stored order by that engine's own clock and
        by no other: from the newest event of `kinds` (the kinds the engine uses) back, adding the forward steps
        between neighbours (a step back adds nothing), until one window is covered. Then the three parts of `warmup`:
        the entities first shown before the tail, for every subject its newest startup_item event before it, and the
        tail's events. Unreadable rows are skipped and counted.

        All of it is one state of the record. The events are read one by one, as they are asked for and no later than
        the `with` ends: a window can hold a month of a busy Mac, which is more than its memory does."""
        window, kinds = _int(window, "window"), [_text(kind, "kind") for kind in kinds]
        with self._one_state():
            first = self._tail_start(window, kinds)
            entities = self._entities("first_event < ?", (first,))
            with contextlib.closing(self._read_events(f"id IN ({_STATE_BEFORE_ID})", (first,))) as startup, \
                    contextlib.closing(self._read_events("id >= ?", (first,))) as recent:
                yield entities, startup, recent

    def tail_start(self, window: int, kinds: Sequence[str]) -> int:
        """The id of the first event that `tail(window, kinds)` gives: what a start needs begins there."""
        with _broken_is_store_broken():
            return self._tail_start(_int(window, "window"), [_text(kind, "kind") for kind in kinds])

    def last_id(self) -> int:
        """The id of the newest event; 0 without one."""
        return self._query("SELECT coalesce(max(id), 0) FROM events")[0][0]

    def _tail_start(self, window: int, kinds: Sequence[str]) -> int:
        """The id of the tail's first event; without any event of `kinds`, a bound that every stored id is below."""
        first, later, covered = _INT_MAX, None, 0
        with contextlib.closing(self._conn.execute(
                f"SELECT id, ts FROM events WHERE kind IN ({', '.join('?' for _ in kinds)}) ORDER BY id DESC",
                kinds)) as rows:
            for ident, ts in rows:
                if not isinstance(ts, int):      # a damaged stamp is no step; the row is counted when it is read
                    continue
                covered += max(0, later - ts) if later is not None else 0
                if later is not None and covered >= window:
                    break
                first, later = ident, ts
        return first

    # entities

    def touch(self, key: str, kind: str, ts: int) -> bool:
        """Record that key was seen at ts, the time of the event that shows it; true when it was never seen before.
        That event is the newest one stored: a new key keeps its id.

        days_seen counts distinct UTC days moving forward: a day at or before the last counted one adds nothing. A
        lower ts than any before lowers first_seen (the clock ran ahead when the key was first seen) and nothing else;
        one from before the record began (meta `started_at`: the clock is behind) lowers not even that.
        """
        key, kind, ts = _text(key, "key"), _text(kind, "kind"), _int(ts, "ts")
        day = ts // DAY
        with self.transaction() as conn:
            known = conn.execute("UPDATE entities SET first_seen = CASE WHEN ? < (SELECT CAST(value AS INTEGER)"
                                 " FROM meta WHERE key = 'started_at') THEN first_seen ELSE min(first_seen, ?) END,"
                                 " last_seen = max(last_seen, ?), days_seen = days_seen + (last_day < ?),"
                                 " last_day = max(last_day, ?) WHERE key = ?", (ts, ts, ts, day, day, key)).rowcount
            if not known:
                conn.execute("INSERT INTO entities(key, kind, first_seen, last_seen, days_seen, last_day, first_event)"
                             " VALUES (?, ?, ?, ?, 1, ?, (SELECT coalesce(max(id), 0) FROM events))",
                             (key, kind, ts, ts, day))
            return not known

    def first_seen(self, key: str) -> int | None:
        rows = self._query("SELECT first_seen FROM entities WHERE key = ?", (_text(key, "key"),))
        return rows[0]["first_seen"] if rows else None

    def entities_before(self, ts: int) -> dict[str, int]:
        """Every entity first seen before ts, with its first_seen."""
        return self._entities("first_seen < ?", (_int(ts, "ts"),))

    def entities_between(self, start: int, end: int) -> dict[str, int]:
        """Every entity first seen in [start, end), with its first_seen."""
        return self._entities("first_seen >= ? AND first_seen < ?", (_int(start, "start"), _int(end, "end")))

    def started(self) -> int | None:
        """When the record began: meta `started_at`, which the observer notes at its first complete tick. Without it, or
        when it is no whole number, the lowest first_seen of the entities, which are never pruned; None without any."""
        with contextlib.suppress(TypeError, ValueError):
            return int(self.meta_get("started_at"))
        lowest = self._query("SELECT min(first_seen) FROM entities")[0][0]
        return lowest if isinstance(lowest, int) else None

    def _entities(self, where: str, params: Sequence[object]) -> dict[str, int]:
        """A key that cannot be read as text is skipped and counted in bad_rows."""
        rows = self._query(f"SELECT CAST(key AS BLOB), first_seen FROM entities WHERE {where}", params)
        entities = {}
        for key, first_seen in rows:
            try:
                entities[_decode(key)] = _int(first_seen, "first_seen")
            except ValueError:
                self.bad_rows += 1
        return entities

    def count(self) -> tuple[int, int]:
        """How many events and how many verdicts are stored, with those that cannot be read: none of them is."""
        return tuple(self._query("SELECT (SELECT count(*) FROM events), (SELECT count(*) FROM verdicts)")[0])

    def first_ts(self) -> int | None:
        """The lowest ts of any stored event, or None for an empty record: where a replay of the whole record starts
        (the first stored event is not always the earliest one after the clock ran ahead)."""
        return self._query("SELECT min(ts) FROM events")[0][0]

    # verdicts

    def add_verdict(self, ts: int, subject: str, score: int, verdict: str, facts: Sequence[str],
                    rules_id: str) -> None:
        values = (_int(ts, "ts"), _text(subject, "subject"), _int(score, "score"), _text(verdict, "verdict"),
                  json.dumps([_text(fact, "a fact") for fact in facts], separators=(",", ":")),
                  _text(rules_id, "rules_id"))
        with self.transaction() as conn:
            conn.execute("INSERT INTO verdicts(ts, subject, score, verdict, facts, rules_id) VALUES (?, ?, ?, ?, ?, ?)",
                         values)

    def verdicts(self, since: int, until: int) -> list[sqlite3.Row]:
        """Verdicts with since <= ts < until, in (ts, id) order."""
        return self._query("SELECT id, ts, subject, score, verdict, facts, rules_id FROM verdicts"
                           " WHERE ts >= ? AND ts < ? ORDER BY ts, id", (_int(since, "since"), _int(until, "until")))

    # snapshots and meta

    def snapshot_get(self, organ: str) -> dict[str, str]:
        """An organ's rows. One that cannot be read as text is skipped and counted in bad_rows: to the organ it is then
        something new, which is the loud side."""
        rows = self._query("SELECT CAST(key AS BLOB), CAST(value AS BLOB) FROM snapshots WHERE organ = ?",
                           (_text(organ, "organ"),))
        values = {}
        for key, value in rows:
            try:
                values[_decode(key)] = _decode(value)
            except ValueError:
                self.bad_rows += 1
        return values

    def snapshot_set(self, organ: str, values: Mapping[str, str]) -> None:
        """Make this organ's rows, and only this organ's, exactly these, in one transaction. Only the rows that differ
        are written: the open executions are hundreds, and on a busy machine a few of them change at every poll."""
        organ = _text(organ, "organ")
        missing = {_text(key, "a snapshot key").encode(): (organ, key, _text(value, "a snapshot value"))
                   for key, value in values.items()}
        with self.transaction() as conn:
            stored = conn.execute("SELECT rowid, CAST(key AS BLOB), CAST(value AS BLOB) FROM snapshots WHERE organ = ?",
                                  (organ,)).fetchall()
            outdated = []
            for row, key, value in stored:
                if key in missing and missing[key][2].encode() == value:
                    del missing[key]
                else:
                    outdated.append((row,))
            conn.executemany("DELETE FROM snapshots WHERE rowid = ?", outdated)
            conn.executemany("INSERT INTO snapshots(organ, key, value) VALUES (?, ?, ?)", list(missing.values()))

    def meta_get(self, key: str) -> str | None:
        """The value, or None without one. One that cannot be read as text counts in bad_rows and is None too."""
        rows = self._query("SELECT CAST(value AS BLOB) FROM meta WHERE key = ?", (_text(key, "key"),))
        try:
            return _decode(rows[0][0]) if rows else None
        except ValueError:
            self.bad_rows += 1
            return None

    def meta_set(self, key: str, value: str) -> None:
        values = (_text(key, "key"), _text(value, "value"))
        with self.transaction() as conn:
            conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?)", values)

    def size_bytes(self) -> int:
        """The record's size, with what is still in its log: its pages times their size."""
        return self._query("PRAGMA page_count")[0][0] * self._query("PRAGMA page_size")[0][0]

    def prune(self, now: int, keep_from: int = _INT_MAX) -> int:
        """Delete events and verdicts older than RETAIN_DAYS, except, for every subject, the newest startup_item event
        among those older than the cutoff: the item's state at the cutoff (the startup map is rebuilt from the record).
        The newest pace event is kept in the same way: a report says how often the cell looked on the days after it.
        From the event with the id `keep_from` on all are kept, whatever their stamps, and the verdicts they raised.
        Entities are kept. The cutoff goes into meta `pruned_before`, in the same transaction and never downward: every
        event stamped from there on is still in the record. Returns the number of rows removed.

        Ends with a truncating checkpoint, so pruned text does not stay in the log; when a reader holds the log the
        checkpoint cannot truncate, and that is not an error."""
        cutoff, keep_from = max(_INT_MIN, _int(now, "now") - RETAIN_DAYS * DAY), _int(keep_from, "keep_from")
        with self.transaction() as conn:
            removed = conn.execute(f"DELETE FROM events WHERE ts < ? AND id < ? AND id NOT IN ({_KEPT_BEFORE})",
                                   (cutoff, keep_from, cutoff)).rowcount
            removed += conn.execute("DELETE FROM verdicts WHERE ts < ? AND ts NOT IN"       # it has its event's ts
                                    " (SELECT ts FROM events WHERE ts < ? AND id >= ?)",
                                    (cutoff, cutoff, keep_from)).rowcount
            conn.execute("INSERT INTO meta(key, value) VALUES ('pruned_before', ?) ON CONFLICT(key) DO UPDATE"
                         " SET value = excluded.value"
                         " WHERE CAST(meta.value AS INTEGER) < CAST(excluded.value AS INTEGER)", (str(cutoff),))
        self._checkpoint()
        return removed

    def _checkpoint(self) -> None:
        with _broken_is_store_broken():
            _set_busy_timeout(self._conn, 0)     # never wait for a reader
            try:                                 # a reader's log answers with a row, not an error
                self._conn.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchall()
            except sqlite3.OperationalError as error:
                if not _busy(error):             # this Store's own open statement: "database table is locked"
                    raise
            finally:
                _set_busy_timeout(self._conn, self._busy)


def _record_opens(path: Path) -> bool:
    """Whether the record at path passes the readers' checks and the look of `Store.check` now, read only. A record not
    set up, or one that cannot be checked without writing (a rollback journal waiting beside it), does not count as
    opening. Busy and other errors are raised."""
    try:
        st = _file_is_regular(path)
        if st is None or st.st_size == 0:
            return False
        conn = _connect_readonly(path, WAIT)
        if conn is None:
            return False
        try:
            with _broken_is_store_broken():
                return _sound(conn)
        finally:
            conn.close()
    except StoreBroken:
        return False
    except sqlite3.OperationalError as error:
        if _code(error) == _SQLITE_READONLY:
            return False
        raise


def move_aside(folder: Path, now: int) -> Path | None:
    """Rename whichever of sense.db, -wal, -shm and -journal exist to sense.db.broken-<now> (adding .1, .2, ... when
    taken), and return the new main path.

    Done under the creation lock, so no open starts in between, and only when the record still fails to open or to
    pass the integrity check: if it passes, another process has recovered it already. None when nothing was moved.
    Nothing is overwritten or deleted.
    """
    now = _now(now)
    folder = Path(folder)
    _folder_is_real(folder)
    lock = _lock_file(folder / CREATE_LOCK)
    try:
        _take(lock, time.monotonic() + WAIT)
        main = folder / DB_NAME
        if _record_opens(main):
            return None
        present = [suffix for suffix in ("", *SIDE_SUFFIXES) if os.path.lexists(folder / (DB_NAME + suffix))]
        if not present:
            return None
        base, n = f"{DB_NAME}.broken-{now}", 0
        while True:
            name = base if n == 0 else f"{base}.{n}"
            if not any(os.path.lexists(folder / (name + suffix)) for suffix in ("", *SIDE_SUFFIXES)):
                break
            n += 1
        # Side files first, the main file last: if a rename fails part-way, the main file is still in its place, so
        # no fresh main file can be created beside a log that belongs to the old one.
        for suffix in (*SIDE_SUFFIXES, ""):
            if suffix in present:
                os.rename(folder / (DB_NAME + suffix), folder / (name + suffix))
    finally:
        os.close(lock)
    return folder / name


def newest_aside(folder: Path) -> int | None:
    """The <t> of the newest moved-aside copy in the folder, or None without one."""
    folder = Path(folder)
    _folder_is_real(folder)
    return max((int(match.group(1)) for match in map(_ASIDE.fullmatch, os.listdir(folder)) if match), default=None)


def drop_old_aside(folder: Path, now: int) -> int:
    """Remove the moved-aside copies (sense.db.broken-<t>, any .N, and their -wal, -shm, -journal) whose <t> is more
    than RETAIN_DAYS before now. Only regular files with exactly those names; a link is never followed or removed,
    the live record is never touched, and a <t> in the future is kept. Returns the number of files removed."""
    now = _now(now)
    folder = Path(folder)
    _folder_is_real(folder)
    cutoff = now - RETAIN_DAYS * DAY
    removed = 0
    for name in sorted(os.listdir(folder)):
        match = _ASIDE.fullmatch(name)
        if match is None or int(match.group(1)) >= cutoff:
            continue
        path = folder / name
        try:
            if not stat.S_ISREG(os.lstat(path).st_mode):
                continue
            os.unlink(path)
        except FileNotFoundError:
            continue
        removed += 1
    return removed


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
