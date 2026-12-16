"""Releases (spec §10): what a running gate's code is, measured the same way a root-signed release lists it."""

from __future__ import annotations

from pathlib import Path
from typing import Mapping

from .schema import canonical, sha256_hex

PACKAGE = "tesseract_gate"


def installed_files() -> dict[str, str]:
    """tesseract_gate/<relpath> -> SHA-256 for every file of the running package, without caches."""
    root = Path(__file__).resolve().parent
    out = {}
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root)
        if path.is_file() and "__pycache__" not in rel.parts and path.suffix != ".pyc":
            out[f"{PACKAGE}/{rel.as_posix()}"] = sha256_hex(path.read_bytes())
    return out


def code_digest(files: Mapping[str, str]) -> str:
    return sha256_hex(canonical(dict(sorted(files.items()))))
