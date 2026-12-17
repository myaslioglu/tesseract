"""A new file under a name that someone else may have planted: created exclusively and never through a link, its
mode set through the descriptor, never through a path. Quarantine uses it to release a file or put one back, and
gate out to write a copy with --to; a signature beside a file and the pre-push hook replace their file through a
new one under a random name (replace_whole)."""

from __future__ import annotations

import os
import secrets
from pathlib import Path

CHUNK = 1 << 20


def write_all(fd: int, data: bytes) -> None:
    """os.write until every byte is written."""
    view = memoryview(data)
    while view:
        view = view[os.write(fd, view):]


def write_new(target: Path, mode: int, *, data: bytes | None = None, source: Path | None = None,
              times: tuple[int, int] | None = None, umask: bool = False) -> None:
    """Write `data`, or a copy of the file at `source`, into a new file at target. The name is created exclusively
    and without following a link, so a file or a link already there, live or broken, raises FileExistsError. The
    mode, and the times if given, are set through the descriptor; with `umask`, the mode is given at creation
    instead, so the process umask reduces it as it does for any file the owner makes. A file that cannot be
    finished is removed."""
    out = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, mode if umask else 0o600)
    try:
        try:
            if source is None:
                write_all(out, data)
            else:
                with open(source, "rb") as fh:
                    while block := fh.read(CHUNK):
                        write_all(out, block)
            if not umask:
                os.fchmod(out, mode)
            if times is not None and os.utime in os.supports_fd:
                os.utime(out, ns=times)
            os.fsync(out)
        finally:
            os.close(out)
    except BaseException:
        Path(target).unlink(missing_ok=True)
        raise


def _temp_name(target: Path) -> Path:
    """A fresh name beside target that nobody can know ahead, and short enough for any folder."""
    return target.with_name(f".gate-{secrets.token_hex(8)}.tmp")


def replace_whole(target: Path, data: bytes, mode: int, *, umask: bool = False) -> None:
    """Put data under target, whole, replacing what is there: a new file under a random name beside it (write_new:
    exclusive, never through a link), then renamed onto target. A rename replaces a link at target; it never
    writes through one. The temporary file is removed if the rename fails."""
    tmp = _temp_name(Path(target))
    write_new(tmp, mode, data=data, umask=umask)
    try:
        os.replace(tmp, target)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
