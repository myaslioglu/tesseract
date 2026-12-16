"""Making the root, enrolling a machine, and the root device's own chores (spec §6.5, §8)."""

from __future__ import annotations

import os
import secrets
from pathlib import Path

from . import clock
from .crypto import PrivateKey, PublicKey, sign_object
from .errors import UsageError
from .home import Home
from .keys import (OVERRIDE_FILE, ROOT_KEY, ROOT_PUB, SERVICE_FILE, SIGN_FILE, kid_in_file, new_override_key,
                   pin_object, read_pin, read_wrapped, same_volume, write_new, write_service, write_wrapped)
from .log import Log
from .schema import LABEL_RE, ParseError, canonical, object_id, sha256_hex, validate
from .trust import cert_from_object

MACHINE_SUITE = "ed25519+mldsa65"
ROOT_SUITE = "ed25519+mldsa87"


def fingerprint_ok(typed: str, full: str) -> bool:
    return isinstance(typed, str) and len(typed.strip()) == 16 and typed.strip().lower() == full[:16]


def grouped(hex_digest: str) -> str:
    return " ".join(hex_digest[i:i + 4] for i in range(0, len(hex_digest), 4))


def _private_dir(path: Path) -> None:
    path.mkdir(mode=0o700, parents=True, exist_ok=True)


def init_root(home: Home, root_dir: Path, *, force: bool, passphrase: str) -> str:
    root_dir = Path(root_dir)
    if not force and same_volume(root_dir, home.root):
        raise UsageError("the root directory is on the same volume as the gate's home; use a separate device "
                         "(or --force)")
    if home.pin_file.exists():
        raise UsageError("this gate already has a root pinned")
    if (root_dir / ROOT_KEY).exists():
        raise UsageError(f"{root_dir / ROOT_KEY} already exists")
    _private_dir(root_dir)
    key = PrivateKey.generate(ROOT_SUITE)
    write_wrapped(root_dir / ROOT_KEY, key, "root", passphrase)
    pin = canonical(pin_object(key.public))
    write_new(root_dir / ROOT_PUB, pin, mode=0o644)
    home.ensure()
    write_new(home.pin_file, pin)
    return key.public.kid


def pin_from_file(home: Home, pub_file: Path) -> PublicKey:
    """Read a root's public file (for the person to confirm its fingerprint) without pinning it yet."""
    return read_pin(pub_file)[0]


def write_pin(home: Home, pub: PublicKey) -> None:
    home.ensure()
    write_new(home.pin_file, canonical(pin_object(pub)))


def make_request(home: Home, machine: str, sign_passphrase: str) -> tuple[dict, str]:
    if not isinstance(machine, str) or not LABEL_RE.fullmatch(machine):
        raise UsageError("a machine label is lowercase letters, digits and '-' (e.g. 'laptop')")
    home.ensure()
    for name in (SIGN_FILE, SERVICE_FILE, OVERRIDE_FILE):
        if (home.keys / name).exists():
            raise UsageError(f"keys/{name} already exists: this machine is enrolled; enroll again only in a "
                             "fresh home")
    sign, service = PrivateKey.generate(MACHINE_SUITE), PrivateKey.generate(MACHINE_SUITE)
    write_wrapped(home.keys / SIGN_FILE, sign, "sign", sign_passphrase)
    write_service(home.keys / SERVICE_FILE, service)
    new_override_key(home.keys / OVERRIDE_FILE)
    request = {"v": 1, "type": "cert_request", "machine": machine, "made_at": clock.now(),
               "keys": [{"role": "sign", "suite": MACHINE_SUITE, "pub": sign.public.to_json()},
                        {"role": "service", "suite": MACHINE_SUITE, "pub": service.public.to_json()}]}
    validate(request, "cert_request")
    return request, sha256_hex(canonical(request))


def request_fingerprint(request: dict) -> str:
    return sha256_hex(canonical(request))


def certify_request(root: PrivateKey, request: dict, now: int, days: int) -> list[dict]:
    try:
        validate(request, "cert_request")
    except ParseError as exc:
        raise UsageError(f"not a certification request: {exc}") from None
    certs = []
    for entry in request["keys"]:
        pub = PublicKey.from_json(entry["suite"], entry["pub"])
        certs.append(sign_object(root, {
            "v": 1, "type": "cert", "serial": secrets.token_hex(16), "kid": pub.kid, "suite": pub.suite,
            "pub": pub.to_json(), "machine": request["machine"], "role": entry["role"], "not_before": now,
            "not_after": now + days * 86400}))
    return certs


def cert_path(certs_dir: Path, cert: dict) -> Path:
    return certs_dir / cert["kid"] / f"{cert['serial']}.json"


def store_cert(certs_dir: Path, cert: dict) -> None:
    path = cert_path(certs_dir, cert)
    _private_dir(path.parent)
    if path.exists():
        if path.read_bytes() != canonical(cert):
            raise UsageError(f"a different certificate with serial {cert['serial']} is already installed")
        return
    write_new(path, canonical(cert))


def install_certs(home: Home, certs: list[dict], now: int) -> None:
    pin, _ = read_pin(home.pin_file)
    roots = {pin.kid: pin}
    sign_kid, service_kid = kid_in_file(home.keys / SIGN_FILE), kid_in_file(home.keys / SERVICE_FILE)
    if not isinstance(certs, list) or not certs:
        raise UsageError("not a certificate file")
    parsed = [cert_from_object(c, roots) for c in certs]
    if any(c is None for c in parsed):
        raise UsageError("a certificate does not chain to the pinned root")
    by_kid = {c.kid: c for c in parsed}
    if by_kid.get(sign_kid) is None or by_kid[sign_kid].role != "sign" \
            or by_kid.get(service_kid) is None or by_kid[service_kid].role != "service":
        raise UsageError("the certificates are not for this machine's keys")
    machines = {c.machine for c in parsed}
    if len(machines) != 1:
        raise UsageError("the certificates name different machines")
    for cert in certs:
        store_cert(home.certs, cert)
    log = Log(home.log_dir, genesis=service_kid)
    event = "certs_installed" if log.tip() is not None else "enroll"
    log.append(now, event, actor="owner", detail={"root": pin.kid, "machine": machines.pop()})


def backup_root(src_dir: Path, dst_dir: Path, src_passphrase: str, dst_passphrase: str, *, force: bool) -> str:
    src_dir, dst_dir = Path(src_dir), Path(dst_dir)
    if src_dir.resolve() == dst_dir.resolve():
        raise UsageError("the backup must go to a different device")
    if (dst_dir / ROOT_KEY).exists():
        raise UsageError(f"{dst_dir / ROOT_KEY} already exists")
    key = read_wrapped(src_dir / ROOT_KEY, "root", src_passphrase)
    _private_dir(dst_dir)
    write_wrapped(dst_dir / ROOT_KEY, key, "root", dst_passphrase)
    if not (dst_dir / ROOT_PUB).exists():
        write_new(dst_dir / ROOT_PUB, (src_dir / ROOT_PUB).read_bytes(), mode=0o644)
    if read_wrapped(dst_dir / ROOT_KEY, "root", dst_passphrase).public.kid != key.public.kid:
        os.remove(dst_dir / ROOT_KEY)
        raise UsageError("the backup did not read back as the same key; nothing was kept")
    return key.public.kid


def check_root(root_dir: Path, passphrase: str) -> str:
    return read_wrapped(Path(root_dir) / ROOT_KEY, "root", passphrase).public.kid


def log_root_signed(home: Home, what: str, ids: list[str]) -> None:
    """Every gate root command leaves a line in the machine's log when the machine is enrolled."""
    service = home.keys / SERVICE_FILE
    if not service.exists():
        return
    Log(home.log_dir, genesis=kid_in_file(service)).append(clock.now(), "root_signed", actor="owner",
                                                          detail={"what": what, "ids": ids})


def cert_ids(certs: list[dict]) -> list[str]:
    return [object_id(c) for c in certs]
