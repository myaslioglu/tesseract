"""Running exactly the bytes the gate verified (spec §8, §15).

The verified bytes are written into a fresh private directory and that copy is executed, so a file changed
after verification is never what runs. A script that imports unsigned neighbours must be signed as a bundle.
"""

from __future__ import annotations

import os
import secrets
import shutil
import subprocess
from pathlib import Path
from typing import Mapping

from .home import Config, Home


def materialize(home: Home, files: Mapping[str, bytes]) -> Path:
    home.run.mkdir(mode=0o700, parents=True, exist_ok=True)
    root = home.run / secrets.token_hex(8)
    root.mkdir(mode=0o700)
    for rel, data in files.items():
        parts = Path(rel).parts
        if not parts or Path(rel).is_absolute() or any(p in ("..", ".", "") for p in parts):
            raise ValueError(f"unsafe path in a bundle: {rel!r}")
        target = root.joinpath(*parts)
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o700)
        try:
            os.write(fd, data)
        finally:
            os.close(fd)
        os.chmod(target, 0o500)
    return root


def remove(copy_root: Path) -> None:
    shutil.rmtree(copy_root, ignore_errors=True)


def before_exec(original: Path) -> None:
    """A hook between verification and execution; tests use it to change the original file."""


def interpreter_for(path: Path, config: Config, override: list[str] | None, data: bytes) -> list[str] | None:
    if override:
        return list(override)
    argv = config.interpreters.get(Path(path).suffix.lower())
    if argv:
        return list(argv)
    if data.startswith(b"#!"):
        return []
    return None


def execute(argv: list[str], env_extra: Mapping[str, str]) -> int:
    env = dict(os.environ)
    env.update(env_extra)
    code = subprocess.run(argv, env=env).returncode
    return 128 - code if code < 0 else code
