"""Key files on disk: created once, never overwritten, mode 0600 (spec §6.5)."""

from __future__ import annotations

import os
from pathlib import Path

from .crypto import KeyFileError, PrivateKey, load_service_key, service_key_json, unwrap_key, wrap_key
from .schema import ParseError, canonical, is_hex64, parse_strict

SIGN_FILE = "sign.key"
SERVICE_FILE = "service.key"
OVERRIDE_FILE = "override.key"
ROOT_KEY = "tesseract-gate-root.key"
ROOT_PUB = "tesseract-gate-root.pub.json"


def write_new(path: Path, data: bytes, mode: int = 0o600) -> None:
    """Create a file that must not exist yet, with exactly this mode, and flush it to disk."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    try:
        os.fchmod(fd, mode)
        os.write(fd, data)
        os.fsync(fd)
    finally:
        os.close(fd)


def _read_json(path: Path) -> object:
    try:
        return parse_strict(Path(path).read_bytes())
    except ParseError as exc:
        raise KeyFileError(f"{path}: not a key file ({exc})") from None


def write_wrapped(path: Path, key: PrivateKey, role: str, passphrase: str) -> None:
    write_new(path, canonical(wrap_key(key, role, passphrase)))


def read_wrapped(path: Path, role: str, passphrase: str) -> PrivateKey:
    obj = _read_json(path)
    if not isinstance(obj, dict) or obj.get("role") != role:
        raise KeyFileError(f"{path}: not a {role} key")
    return unwrap_key(obj, passphrase)


def write_service(path: Path, key: PrivateKey) -> None:
    write_new(path, canonical(service_key_json(key)))


def read_service(path: Path) -> PrivateKey:
    return load_service_key(_read_json(path))


def new_override_key(path: Path) -> bytes:
    key = os.urandom(32)
    write_new(path, key)
    return key


def read_override_key(path: Path) -> bytes:
    data = Path(path).read_bytes()
    if len(data) != 32:
        raise KeyFileError(f"{path}: an override key is 32 bytes")
    return data


def kid_in_file(path: Path) -> str:
    obj = _read_json(path)
    kid = obj.get("kid") if isinstance(obj, dict) else None
    if not is_hex64(kid):
        raise KeyFileError(f"{path}: no key id")
    return kid


def same_volume(a: Path, b: Path) -> bool:
    def device(p: Path) -> int:
        p = Path(p).expanduser().absolute()
        while not p.exists():
            p = p.parent
        return p.stat().st_dev
    return device(a) == device(b)


def pin_object(pub, previous: list[str] | None = None) -> dict:
    """The local trust anchor: the root's public key, and the kids of the roots it replaced."""
    return {"v": 1, "type": "root_pin", "suite": pub.suite, "pub": pub.to_json(), "previous": list(previous or [])}


def read_pin(path: Path):
    """(PublicKey, pin object) from a root_pin file; KeyFileError if it is not one."""
    from .crypto import PublicKey
    from .schema import validate
    obj = _read_json(path)
    try:
        validate(obj, "root_pin")
        return PublicKey.from_json(obj["suite"], obj["pub"]), obj
    except ParseError as exc:
        raise KeyFileError(f"{path}: not a root pin ({exc})") from None
