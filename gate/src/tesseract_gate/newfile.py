"""A new file under a name that someone else may have planted: created exclusively and never through a link, its
mode set through the descriptor, never through a path. Quarantine uses it to release a file or put one back, and
gate out to write a copy with --to."""

from __future__ import annotations

import os
from pathlib import Path

CHUNK = 1 << 20


def write_all(fd: int, data: bytes) -> None:
    """os.write until every byte is written."""
    view = memoryview(data)
    while view:
        view = view[os.write(fd, view):]


def write_new(target: Path, mode: int, *, data: bytes | None = None, source: Path | None = None,
              times: tuple[int, int] | None = None) -> None:
    """Write `data`, or a copy of the file at `source`, into a new file at target. The name is created exclusively
    and without following a link, so a file or a link already there, live or broken, raises FileExistsError. The
    mode, and the times if given, are set through the descriptor. A file that cannot be finished is removed."""
    out = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        try:
            if source is None:
                write_all(out, data)
            else:
                with open(source, "rb") as fh:
                    while block := fh.read(CHUNK):
                        write_all(out, block)
            os.fchmod(out, mode)
            if times is not None and os.utime in os.supports_fd:
                os.utime(out, ns=times)
            os.fsync(out)
        finally:
            os.close(out)
    except BaseException:
        Path(target).unlink(missing_ok=True)
        raise
