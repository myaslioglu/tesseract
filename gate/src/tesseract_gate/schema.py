"""Canonical bytes, strict parsing, and the one schema table every producer and validator uses.

Everything signed in tesseract-gate is a JSON object. Its signed bytes are rebuilt from checked values
(spec §6.1, §6.4): the bytes that arrived are never trusted as they are. A validator either returns the
object unchanged or raises ParseError; it never raises anything else.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import re
from typing import Any, Callable, Iterable

__all__ = [
    "ACTIONS", "LABEL_RE", "MAX_BYTES", "MAX_DEPTH", "MLDSA_PUB_BYTES", "POLICY_FIELDS", "PREFIX", "ROLES",
    "SUITES", "TYPES", "ParseError", "b64d", "b64e", "canonical", "is_hex64", "is_int", "object_id",
    "parse_strict", "sha256_hex", "signed_bytes", "validate", "validate_args",
]


class ParseError(ValueError):
    """Input that does not match the schema. Verifiers turn it into a refusal."""


MAX_BYTES = 1 << 20
MAX_DEPTH = 32
PREFIX = b"tesseract-gate/v1/"
SUITES = ("ed25519+mldsa65", "ed25519+mldsa87")
ROLES = ("sign", "service", "external")
ACTIONS = ("block_hash", "quarantine_name", "quarantine_literal", "raise_min_suite", "revoke_self", "revoke_key",
           "retire_key", "cancel", "set_policy", "release", "revoke_release", "rotate_root")
LABEL_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")
MLDSA_PUB_BYTES = {"ed25519+mldsa65": 1952, "ed25519+mldsa87": 2592}

_HEX = frozenset("0123456789abcdef")
_VERSION_RE = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+")

Check = Callable[[Any, str], None]


# --- canonical bytes and strict parsing -------------------------------------------------------------------------


def _check_plain(obj: object, depth: int = 0) -> None:
    if depth > 4 * MAX_DEPTH:
        raise ParseError("value nested too deeply")
    if obj is None or isinstance(obj, (str, bool, int)):
        return
    if isinstance(obj, float):
        raise ParseError("floats are not allowed")
    if isinstance(obj, (list, tuple)):
        for item in obj:
            _check_plain(item, depth + 1)
        return
    if isinstance(obj, dict):
        for key, value in obj.items():
            if not isinstance(key, str):
                raise ParseError("object keys must be strings")
            _check_plain(value, depth + 1)
        return
    raise ParseError(f"{type(obj).__name__} is not a JSON value")


def canonical(obj: object) -> bytes:
    """JSON with sorted keys, no spaces, ASCII-escaped; no floats."""
    _check_plain(obj)
    try:
        text = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)
    except (TypeError, ValueError, RecursionError) as exc:
        raise ParseError(f"cannot encode: {exc}") from None
    return text.encode("ascii")


def _no_duplicates(pairs: list[tuple[str, Any]]) -> dict:
    out: dict = {}
    for key, value in pairs:
        if key in out:
            raise ParseError(f"duplicate key {key!r}")
        out[key] = value
    return out


def _no_float(text: str) -> None:
    raise ParseError(f"number {text!r} is not an integer")


def _check_depth(value: object) -> None:
    stack = [(value, 1)]
    while stack:
        item, depth = stack.pop()
        if isinstance(item, (dict, list)):
            if depth > MAX_DEPTH:
                raise ParseError(f"nested deeper than {MAX_DEPTH}")
            children = item.values() if isinstance(item, dict) else item
            stack.extend((child, depth + 1) for child in children if isinstance(child, (dict, list)))


def parse_strict(data: bytes, *, max_bytes: int = MAX_BYTES) -> object:
    """Parse JSON refusing duplicate keys, floats, NaN, extra data, bad UTF-8, oversize or deep input."""
    if not isinstance(data, (bytes, bytearray)):
        raise ParseError("input must be bytes")
    if len(data) > max_bytes:
        raise ParseError(f"input over {max_bytes} bytes")
    try:
        text = bytes(data).decode("utf-8")
        value = json.loads(text, object_pairs_hook=_no_duplicates, parse_float=_no_float, parse_constant=_no_float)
    except ParseError:
        raise
    except (UnicodeDecodeError, ValueError, RecursionError) as exc:
        raise ParseError(f"not strict JSON: {type(exc).__name__}") from None
    _check_depth(value)
    return value


# --- small helpers ----------------------------------------------------------------------------------------------


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def is_int(x: object) -> bool:
    return type(x) is int


def is_hex64(x: object) -> bool:
    return isinstance(x, str) and len(x) == 64 and set(x) <= _HEX


def b64e(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def b64d(value: object, *, length: int | None = None) -> bytes:
    """Strict standard base64: alphabet only, canonical padding, optional exact decoded length."""
    if not isinstance(value, str):
        raise ParseError("base64 value must be a string")
    try:
        raw = base64.b64decode(value.encode("ascii"), validate=True)
    except (binascii.Error, ValueError, UnicodeEncodeError):
        raise ParseError("bad base64") from None
    if base64.b64encode(raw).decode("ascii") != value:
        raise ParseError("non-canonical base64")
    if length is not None and len(raw) != length:
        raise ParseError(f"expected {length} bytes, got {len(raw)}")
    return raw


def signed_bytes(obj: dict) -> bytes:
    """The bytes both signatures cover: prefix, type, newline, canonical object without sig and cert."""
    if not isinstance(obj, dict):
        raise ParseError("a signed object must be a JSON object")
    type_name = obj.get("type")
    if not isinstance(type_name, str) or not type_name or not type_name.isascii() or "\n" in type_name:
        raise ParseError("a signed object needs an ASCII type")
    body = {k: v for k, v in obj.items() if k not in ("sig", "cert")}
    return PREFIX + type_name.encode("ascii") + b"\n" + canonical(body)


def object_id(obj: dict) -> str:
    return sha256_hex(signed_bytes(obj))


# --- validator combinators --------------------------------------------------------------------------------------


def _fail(path: str, message: str) -> None:
    raise ParseError(f"{path}: {message}")


def _hex(n: int) -> Check:
    def check(v: Any, path: str) -> None:
        if not (isinstance(v, str) and len(v) == n and set(v) <= _HEX):
            _fail(path, f"expected {n} lowercase hex characters")
    return check


HEX64 = _hex(64)
HEX32 = _hex(32)


def _b64(*lengths: int) -> Check:
    def check(v: Any, path: str) -> None:
        try:
            raw = b64d(v)
        except ParseError as exc:
            _fail(path, str(exc))
        if lengths and len(raw) not in lengths:
            _fail(path, f"expected {' or '.join(map(str, lengths))} bytes")
    return check


def _int(lo: int = 0, hi: int | None = None) -> Check:
    def check(v: Any, path: str) -> None:
        if not is_int(v) or v < lo or (hi is not None and v > hi):
            _fail(path, f"expected an integer in [{lo}, {hi if hi is not None else '...'}]")
    return check


def _const(value: object) -> Check:
    def check(v: Any, path: str) -> None:
        if type(v) is not type(value) or v != value:
            _fail(path, f"expected {value!r}")
    return check


def _enum(*values: str) -> Check:
    def check(v: Any, path: str) -> None:
        if not isinstance(v, str) or v not in values:
            _fail(path, f"expected one of {values}")
    return check


def _text(lo: int, hi: int) -> Check:
    def check(v: Any, path: str) -> None:
        if not isinstance(v, str) or not lo <= len(v) <= hi or "\x00" in v:
            _fail(path, f"expected a string of {lo} to {hi} characters")
    return check


def _label(v: Any, path: str) -> None:
    if not isinstance(v, str) or not LABEL_RE.fullmatch(v):
        _fail(path, "expected a machine label")


def _nullable(inner: Check) -> Check:
    def check(v: Any, path: str) -> None:
        if v is not None:
            inner(v, path)
    return check


def _any(v: Any, path: str) -> None:
    """Placeholder for a field a post-check validates."""


def _obj(fields: dict[str, Check], optional: Iterable[str] = ()) -> Check:
    optional = frozenset(optional)
    required = frozenset(fields) - optional

    def check(v: Any, path: str) -> None:
        if not isinstance(v, dict):
            _fail(path, "expected an object")
        keys = set(v)
        if not required <= keys or not keys <= set(fields):
            _fail(path, f"fields {sorted(map(str, keys))} do not match {sorted(fields)}")
        for key in v:
            fields[key](v[key], f"{path}.{key}")
    return check


def _list(inner: Check, lo: int = 0, hi: int | None = None, *, sorted_by: Callable[[Any], Any] | None = None) -> Check:
    def check(v: Any, path: str) -> None:
        if not isinstance(v, list) or len(v) < lo or (hi is not None and len(v) > hi):
            _fail(path, f"expected a list of {lo} to {hi if hi is not None else 'any'} items")
        for i, item in enumerate(v):
            inner(item, f"{path}[{i}]")
        if sorted_by is not None:
            keys = [sorted_by(item) for item in v]
            if any(a >= b for a, b in zip(keys, keys[1:])):
                _fail(path, "items must be sorted and unique")
    return check


def _map(key: Check, value: Check, lo: int = 0, hi: int | None = None) -> Check:
    def check(v: Any, path: str) -> None:
        if not isinstance(v, dict) or len(v) < lo or (hi is not None and len(v) > hi):
            _fail(path, f"expected an object of {lo} to {hi if hi is not None else 'any'} entries")
        for k, item in v.items():
            key(k, f"{path}<key>")
            value(item, f"{path}.{k}")
    return check


def _one_of(*options: Check) -> Check:
    def check(v: Any, path: str) -> None:
        for option in options:
            try:
                option(v, path)
                return
            except ParseError:
                continue
        _fail(path, "matches none of the allowed forms")
    return check


def _path(v: Any, path: str) -> None:
    if not isinstance(v, str) or not 1 <= len(v) <= 1024 or "\x00" in v:
        _fail(path, "expected a relative path")
    if any(part in ("", ".", "..") for part in v.split("/")):
        _fail(path, "a path may not have an empty, '.' or '..' part")


def _version(v: Any, path: str) -> None:
    if not isinstance(v, str) or len(v) > 32 or not _VERSION_RE.fullmatch(v):
        _fail(path, "expected a version like 1.2.3")


def _literal_hex(v: Any, path: str) -> None:
    if not isinstance(v, str) or not 2 <= len(v) <= 8192 or len(v) % 2 or not set(v) <= _HEX:
        _fail(path, "expected 1 to 4096 bytes as lowercase hex")


SIG = _obj({"ed25519": _b64(64), "mldsa": _b64()})
PUB = _obj({"ed25519": _b64(32), "mldsa": _b64(*MLDSA_PUB_BYTES.values())})


def _pub_matches_suite(suite: str, pub: dict, path: str) -> None:
    if len(b64d(pub["mldsa"])) != MLDSA_PUB_BYTES[suite]:
        _fail(path, f"the ML-DSA public key does not match {suite}")


POLICY_FIELDS: dict[str, Check] = {
    "min_suite": _enum(*SUITES),
    "max_feed_age_days": _int(1, 365),
    "stale_feed": _enum("warn", "deny_code"),
    "opaque_out": _enum("allow", "ask", "deny"),
    "unknown_document": _enum("allow", "quarantine"),
    "cert_days": _int(1, 3650),
    "cert_warn_days": _int(1, 365),
    "machine_advisory_days": _int(1, 365),
    "advisory_renew_days": _int(0, 365),
    "auto_advisories_per_day": _int(0, 1000),
}

_SUBJECT = _one_of(
    _obj({"kind": _const("file"), "name": _text(1, 1024), "size": _int(), "sha256": HEX64}),
    _obj({"kind": _const("bundle"),
          "files": _list(_obj({"path": _path, "size": _int(), "sha256": HEX64}), 1, 10_000,
                         sorted_by=lambda f: f["path"])}),
)


def _rotate_root(v: Any, path: str) -> None:
    _obj({"suite": _enum(*SUITES), "pub": PUB, "new_sig": SIG})(v, path)
    _pub_matches_suite(v["suite"], v["pub"], f"{path}.pub")


ACTION_ARGS: dict[str, Check] = {
    "block_hash": _obj({"sha256": HEX64, "evidence": _enum("false_signature", "manual"), "claimed": _nullable(HEX64)}),
    "quarantine_name": _one_of(_obj({"name": _text(1, 255)}), _obj({"glob": _text(1, 255)})),
    "quarantine_literal": _obj({"hex": _literal_hex}),
    "raise_min_suite": _obj({"suite": _enum(*SUITES)}),
    "revoke_self": _obj({}),
    "revoke_key": _obj({"kid": HEX64, "through_seq": _int()}),
    "retire_key": _obj({"kid": HEX64, "through_seq": _int(), "list_sha256": _nullable(HEX64)}),
    "cancel": _one_of(_obj({"ids": _list(HEX64, 1, 1000)}), _obj({"issuer": HEX64, "through_seq": _int()})),
    "set_policy": _obj({"policy": _obj(POLICY_FIELDS)}),
    "release": _obj({
        "version": _version,
        "artifacts": _list(_obj({"name": _text(1, 255), "size": _int(), "sha256": HEX64}), 1, 10),
        "files": _map(_path, HEX64, 1, 2000),
        "code_digest": HEX64,
        "requires": _list(_obj({"name": _text(1, 64), "version": _text(1, 64)}), 0, 20),
    }),
    "revoke_release": _obj({"version": _version}),
    "rotate_root": _rotate_root,
}


def validate_args(action: str, args: object) -> dict:
    """Check an advisory's args against its action's exact key set; return them unchanged."""
    if not isinstance(action, str) or action not in ACTION_ARGS:
        raise ParseError(f"unknown action {action!r}")
    ACTION_ARGS[action](args, f"args[{action}]")
    return args  # type: ignore[return-value]


# --- the schema table -------------------------------------------------------------------------------------------


def _envelope(type_name: str, fields: dict[str, Check], optional: Iterable[str] = (),
              post: Callable[[dict, str], None] | None = None) -> Check:
    base = _obj({"v": _const(1), "type": _const(type_name), **fields}, optional)

    def check(v: Any, path: str) -> None:
        base(v, path)
        if post is not None:
            post(v, path)
    return check


def _cert_post(v: dict, path: str) -> None:
    _pub_matches_suite(v["suite"], v["pub"], f"{path}.pub")
    if v["not_after"] <= v["not_before"]:
        _fail(path, "not_after must be later than not_before")


def _embedded_cert(v: Any, path: str) -> None:
    TYPES["cert"](v, path)


def _advisory_post(v: dict, path: str) -> None:
    try:
        validate_args(v["action"], v["args"])
    except ParseError as exc:
        _fail(f"{path}.args", str(exc))


def _request_post(v: dict, path: str) -> None:
    if sorted(key["role"] for key in v["keys"]) != ["service", "sign"]:
        _fail(f"{path}.keys", "needs exactly one sign key and one service key")
    for i, key in enumerate(v["keys"]):
        _pub_matches_suite(key["suite"], key["pub"], f"{path}.keys[{i}].pub")


_SIGNED = {"issuer": HEX64, "sig": SIG, "cert": _embedded_cert}

TYPES: dict[str, Check] = {
    "root_pin": _envelope("root_pin", {
        "suite": _const("ed25519+mldsa87"),
        "pub": _obj({"ed25519": _b64(32), "mldsa": _b64(2592)}),
        "previous": _list(HEX64, 0, 64),
    }),
    "cert": _envelope("cert", {
        "serial": HEX32, "kid": HEX64, "suite": _enum(*SUITES), "pub": PUB, "machine": _label,
        "role": _enum(*ROLES), "not_before": _int(), "not_after": _int(), "issuer": HEX64, "sig": SIG,
    }, post=_cert_post),
    "sig": _envelope("sig", {
        "purpose": _enum("code", "provenance"), "basis": _enum("authored", "inspected"), "subject": _SUBJECT,
        "signed_at": _int(), **_SIGNED,
    }, optional=("cert",)),
    "advisory": _envelope("advisory", {
        "seq": _int(1), "prev": HEX64, "issued_at": _int(), "expires_at": _nullable(_int()),
        "action": _enum(*ACTIONS), "args": _any, **_SIGNED,
    }, optional=("cert",), post=_advisory_post),
    "manifest": _envelope("manifest", {
        "machine": _label, "gate_version": _text(1, 32), "mode": _enum("release", "dev"),
        "code_digest": HEX64, "policy_digest": HEX64, "trust_digest": HEX64,
        "seqs": _map(HEX64, _int(), 0, 100_000),
        "log_tip": _nullable(_obj({"seq": _int(), "hash": HEX64})),
        "platform": _text(1, 64), "issued_at": _int(), **_SIGNED,
    }, optional=("cert",)),
    "override": _envelope("override", {
        "rule": _text(1, 64), "keyed_hash": HEX64, "created_at": _int(), **_SIGNED,
    }, optional=("cert",)),
    "local_release": _envelope("local_release", {
        "sha256": HEX64, "created_at": _int(), **_SIGNED,
    }, optional=("cert",)),
    "wrapped_key": _envelope("wrapped_key", {
        "marker": _text(1, 64), "kid": HEX64, "suite": _enum(*SUITES), "role": _enum("root", "sign"),
        "kdf": _obj({"alg": _const("argon2id"), "version": _const(19), "salt": _b64(16),
                     "t": _int(1, 64), "m_kib": _int(8, 4 << 20), "p": _int(1, 64)}),
        "aead": _obj({"alg": _const("chacha20poly1305"), "nonce": _b64(12)}),
        "ct": _b64(),
    }),
    "service_key": _envelope("service_key", {
        "marker": _text(1, 64), "kid": HEX64, "suite": _enum(*SUITES), "role": _const("service"),
        "seed": _obj({"ed25519": _b64(32), "mldsa": _b64(32)}),
    }),
    "cert_request": _envelope("cert_request", {
        "machine": _label, "made_at": _int(),
        "keys": _list(_obj({"role": _enum("sign", "service"), "suite": _enum(*SUITES), "pub": PUB}), 2, 2),
    }, post=_request_post),
    "retire_request": _envelope("retire_request", {
        "machine": _label, "made_at": _int(),
        "keys": _list(_obj({"kid": HEX64, "role": _enum("sign", "service"), "through_seq": _int()}), 1, 2),
        "sig_ids": _list(HEX64, 0, 1_000_000, sorted_by=lambda x: x),
    }),
}


def validate(obj: object, type_name: str) -> dict:
    """Return obj unchanged if it matches the named type exactly; raise ParseError otherwise."""
    checker = TYPES.get(type_name) if isinstance(type_name, str) else None
    if checker is None:
        raise ParseError(f"unknown type {type_name!r}")
    checker(obj, type_name)
    return obj  # type: ignore[return-value]
