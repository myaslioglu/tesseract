"""Signatures on disk: beside a file, at a bundle's root, or in the gate's store under the digest (spec §6.6)."""

from __future__ import annotations

import os
from pathlib import Path

from .home import Home
from .schema import ParseError, canonical, object_id, parse_strict, sha256_hex, validate

BUNDLE_SIG = ".bundle.gsig"
MAX_UP = 8


def gsig_path(path: Path) -> Path:
    return Path(path).with_name(Path(path).name + ".gsig")


def is_file(path: Path) -> bool:
    """Path.is_file without raising: on Python 3.11 a name over NAME_MAX raises ENAMETOOLONG."""
    try:
        return Path(path).is_file()
    except OSError:
        return False


def exists(path: Path) -> bool:
    try:
        return Path(path).exists()
    except OSError:
        return False


def _load(path: Path) -> object | None:
    try:
        return parse_strict(path.read_bytes())
    except (OSError, ParseError):
        return None


def _listed(sig: object) -> list[str] | None:
    try:
        subject = sig["subject"]
        if subject["kind"] != "bundle":
            return None
        return [entry["path"] for entry in subject["files"] if isinstance(entry["path"], str)]
    except (KeyError, TypeError):
        return None


def _purpose(sig: object) -> str | None:
    return sig.get("purpose") if isinstance(sig, dict) else None


def find_signature(home: Home, path: Path, data: bytes) -> tuple[object | None, dict[str, bytes] | None, str]:
    """(signature, the bundle's files read once or None, the name to classify with).

    A code signature wins: one beside the file, then the bundle that lists it, then one in the store for these
    bytes. A provenance signature beside the file is used only when there is no code signature anywhere, so a
    provenance signature from gate out never hides the code signature of the same bytes.
    """
    path = Path(path).absolute()
    beside = gsig_path(path)
    fallback = None
    if is_file(beside):
        sig = _load(beside)
        if sig is not None:
            if _purpose(sig) == "code":
                return sig, None, path.name
            fallback = sig
    directory = path.parent
    for _ in range(MAX_UP):
        candidate = directory / BUNDLE_SIG
        if is_file(candidate):
            sig = _load(candidate)
            listed = _listed(sig) if sig is not None else None
            rel = path.relative_to(directory).as_posix()
            if listed and rel in listed:
                files: dict[str, bytes] = {}
                for item in listed:
                    if item == rel:
                        files[item] = data
                        continue
                    try:
                        files[item] = (directory / item).read_bytes()
                    except OSError:
                        continue
                return sig, files, rel
        if directory.parent == directory:
            break
        directory = directory.parent
    stored = stored_for(home, sha256_hex(data))
    code = [s for s in stored if _purpose(s) == "code"]
    if code:
        return code[0], None, path.name
    if fallback is not None:
        return fallback, None, path.name
    return (stored[0] if stored else None), None, path.name


def store(home: Home, sig: dict) -> Path:
    validate(sig, "sig")
    if sig["subject"]["kind"] == "file":
        target = home.sigs / sig["subject"]["sha256"] / f"{object_id(sig)}.json"
    else:
        target = home.sigs / "bundles" / f"{object_id(sig)}.json"
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    data = canonical(sig)
    if not target.exists():
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            os.write(fd, data)
        finally:
            os.close(fd)
    return target


def stored_for(home: Home, sha256: str) -> list[object]:
    folder = home.sigs / sha256
    if not folder.is_dir():
        return []
    paths = sorted(folder.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    return [s for s in (_load(p) for p in paths) if s is not None]
