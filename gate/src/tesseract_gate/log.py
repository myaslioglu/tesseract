"""The append-only, hash-chained log (spec §6.6, §11).

Each line is one entry's canonical JSON. prev is the SHA-256 of the previous entry's canonical bytes; the first
entry's prev is the service key's kid. The tip is also remembered in tip.json and published in every manifest,
so truncating or rewriting the log is visible. Appends hold an exclusive lock, so concurrent gates keep one chain.
"""

from __future__ import annotations

import fcntl
import os
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from .schema import ParseError, canonical, parse_strict, sha256_hex

FIELDS = ("seq", "ts", "prev", "event", "boundary", "direction", "kind", "subject", "sha256", "size", "verdict",
          "reasons", "actor", "sig_id", "detail")
_SETTABLE = frozenset(FIELDS) - {"seq", "ts", "prev", "event"}
SUBJECT_MAX = 1024


class LogError(Exception):
    """A log that cannot be appended to as asked, or read back."""


def entry_hash(entry: dict) -> str:
    return sha256_hex(canonical(entry))


def _last_line(path: Path) -> bytes | None:
    try:
        with open(path, "rb") as fh:
            fh.seek(0, os.SEEK_END)
            end = fh.tell()
            if end == 0:
                return None
            block, pos, buf = 4096, end, b""
            while pos > 0:
                step = min(block, pos)
                pos -= step
                fh.seek(pos)
                buf = fh.read(step) + buf
                stripped = buf.rstrip(b"\n")
                if b"\n" in stripped:
                    return stripped.rsplit(b"\n", 1)[1]
            return buf.rstrip(b"\n") or None
    except FileNotFoundError:
        return None


class Log:
    def __init__(self, directory: Path, genesis: str) -> None:
        self.directory = Path(directory)
        self.genesis = genesis
        self.path = self.directory / "log.jsonl"
        self.tip_path = self.directory / "tip.json"
        self.lock_path = self.directory / "lock"

    @contextmanager
    def _locked(self):
        fd = os.open(self.lock_path, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
            os.close(fd)

    def _parse_line(self, line: bytes) -> dict:
        entry = parse_strict(line)
        if not isinstance(entry, dict) or set(entry) != set(FIELDS):
            raise ParseError("not a log entry")
        return entry

    def tip(self) -> tuple[int, str] | None:
        line = _last_line(self.path)
        if line is None:
            return None
        try:
            entry = self._parse_line(line)
        except ParseError:
            raise LogError("the last log entry cannot be read") from None
        return entry["seq"], entry_hash(entry)

    def remembered_tip(self) -> tuple[int, str] | None:
        try:
            tip = parse_strict(self.tip_path.read_bytes())
            return tip["seq"], tip["hash"]
        except (OSError, ParseError, KeyError, TypeError):
            return None

    def append(self, ts: int, event: str, **fields) -> int:
        unknown = set(fields) - _SETTABLE
        if unknown:
            raise LogError(f"unknown log fields {sorted(unknown)}")
        entry = {name: None for name in FIELDS}
        entry.update(fields)
        if isinstance(entry["subject"], str):
            entry["subject"] = entry["subject"][:SUBJECT_MAX]
        with self._locked():
            last = self.tip()
            if last != self.remembered_tip():
                # a log cut short or rewritten, or a crash between an entry and its tip: appending would anchor the
                # chain on whatever the file holds now and hide it, so the log takes nothing until it is repaired
                raise LogError("the log does not end at its remembered tip: see gate log verify and gate log repair")
            entry.update(seq=(last[0] + 1) if last else 1, ts=ts, prev=last[1] if last else self.genesis, event=event)
            try:
                line = canonical(entry) + b"\n"
            except ParseError as exc:
                raise LogError(f"this entry cannot be logged: {exc}") from None
            fd = os.open(self.path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
            try:
                os.write(fd, line)
                os.fsync(fd)
            finally:
                os.close(fd)
            self._write_tip(entry)
        return entry["seq"]

    def _write_tip(self, entry: dict) -> None:
        tmp = self.tip_path.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            os.write(fd, canonical({"seq": entry["seq"], "hash": entry_hash(entry)}))
            os.fsync(fd)
        finally:
            os.close(fd)
        os.replace(tmp, self.tip_path)

    def crash_gap(self) -> tuple[int, int] | None:
        """(remembered tip, last entry) when the log shows what a crash between an append and its tip leaves: a
        whole chain whose last entry is exactly one past the remembered tip. None for anything else."""
        try:
            entries = list(self.entries())
        except LogError:
            return None
        expected_seq, expected_prev = 1, self.genesis
        for entry in entries:
            if entry["seq"] != expected_seq or entry["prev"] != expected_prev:
                return None
            expected_prev, expected_seq = entry_hash(entry), expected_seq + 1
        if len(entries) < 2 or self.remembered_tip() != (entries[-2]["seq"], entry_hash(entries[-2])):
            return None
        return entries[-2]["seq"], entries[-1]["seq"]

    def repair_tip(self) -> tuple[int, int]:
        """Accept the one entry past the remembered tip as the tip, under the log's lock (see crash_gap)."""
        with self._locked():
            gap = self.crash_gap()
            if gap is None:
                raise LogError("the log is not in the state a crash leaves; it cannot be repaired here")
            self._write_tip(list(self.entries())[-1])
            return gap

    def entries(self) -> Iterator[dict]:
        try:
            data = self.path.read_bytes()
        except FileNotFoundError:
            return
        for line in data.splitlines():
            try:
                yield self._parse_line(line)
            except ParseError:
                raise LogError("a log entry cannot be read") from None

    def verify(self) -> tuple[bool, int | None]:
        """(True, None) if the chain is whole and ends at the remembered tip; else (False, first bad seq)."""
        try:
            data = self.path.read_bytes()
        except FileNotFoundError:
            data = b""
        expected_seq, expected_prev = 1, self.genesis
        for line in data.splitlines():
            try:
                entry = self._parse_line(line)
            except ParseError:
                return False, expected_seq
            if entry["seq"] != expected_seq or entry["prev"] != expected_prev:
                return False, expected_seq
            expected_prev = entry_hash(entry)
            expected_seq += 1
        last_seq = expected_seq - 1
        remembered = self.remembered_tip()
        if last_seq == 0:
            return (True, None) if remembered is None else (False, 1)
        if remembered is None:
            return False, last_seq
        if remembered == (last_seq, expected_prev):
            return True, None
        tip_seq = remembered[0] if isinstance(remembered[0], int) else 0
        if tip_seq < last_seq:            # entries past the remembered tip
            return False, max(tip_seq, 0) + 1
        if tip_seq > last_seq:            # entries cut off the end
            return False, last_seq + 1
        return False, last_seq            # the last entry was rewritten
