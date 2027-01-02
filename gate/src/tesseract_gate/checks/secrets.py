"""The secret scan (spec §9): fixed rules shipped in the code, keyed findings, archives one level deep.

A finding names its rule and where it is, never the matched text: what it carries instead is an HMAC of the
rule and the match under a machine-local key, which overrides are stored as.
"""

from __future__ import annotations

import hmac
import math
import re
import tarfile
import zipfile
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
from importlib import resources
from pathlib import Path

from . import Finding

STOP_RULES = ("private-key-block", "gate-root-key", "gate-key", "aws-access-key-id", "github-token",
              "google-api-key", "slack-token", "stripe-live-key", "anthropic-key", "openai-key",
              "service-account-json", "url-credentials", "wallet-private-key", "seed-phrase", "key-file-name")
WARN_RULES = ("password-assignment", "jwt", "high-entropy")

_PATTERNS: tuple[tuple[str, str, re.Pattern], ...] = (
    ("private-key-block", "stop", re.compile(rb"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----")),
    ("gate-root-key", "stop", re.compile(rb"TESSERACT-GATE-KEY-ROOT")),
    ("gate-key", "stop", re.compile(rb"TESSERACT-GATE-KEY-(?:SIGN|SERVICE)")),
    ("aws-access-key-id", "stop", re.compile(rb"(?<![A-Z0-9])(?:AKIA|ASIA)[0-9A-Z]{16}(?![0-9A-Z])")),
    ("github-token", "stop", re.compile(
        rb"(?<![A-Za-z0-9_])(?:gh[pousr]_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{82})(?![A-Za-z0-9_])")),
    ("google-api-key", "stop", re.compile(rb"(?<![A-Za-z0-9_-])AIza[0-9A-Za-z_-]{35}(?![0-9A-Za-z_-])")),
    ("slack-token", "stop", re.compile(rb"xox[baprs]-[0-9A-Za-z-]{10,}")),
    ("stripe-live-key", "stop", re.compile(rb"(?:sk|rk)_live_[0-9A-Za-z]{24,}")),
    ("anthropic-key", "stop", re.compile(rb"sk-ant-[A-Za-z0-9_-]{20,}")),
    ("openai-key", "stop", re.compile(rb"(?<![A-Za-z0-9_-])sk-(?!ant-)(?:proj-)?[A-Za-z0-9_-]{20,}")),
    ("url-credentials", "stop", re.compile(rb"\b[a-zA-Z][a-zA-Z0-9+.-]*://[^/\s:@]+:[^/\s@]+@")),
    ("wallet-private-key", "stop", re.compile(rb"(?i)(?:priv(?:ate)?[_ ]?key|secret)\W{0,5}(?:0x)?[0-9a-f]{64}\b")),
    ("password-assignment", "warn", re.compile(
        rb"(?i)\b(?:password|passwd|pwd|secret|token|api[_-]?key)\s*[:=]\s*['\"]?[^\s'\"]{6,}")),
    ("jwt", "warn", re.compile(rb"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}")),
)
_SERVICE_ACCOUNT = re.compile(rb'"type"\s*:\s*"service_account"')
_ENTROPY_TOKEN = re.compile(rb"[A-Za-z0-9+/_-]{32,}")
_WORD = re.compile(rb"\S+")
ENTROPY_BITS = 4.7
SEED_WORDS = 12
KEY_FILE_NAMES = frozenset({"id_rsa", "id_ed25519", "id_ecdsa", "id_dsa", ".env", ".netrc"})
KEY_FILE_SUFFIXES = (".pem", ".p12", ".pfx")
_ARCHIVE_MAGIC = (b"PK\x03\x04", b"\x1f\x8b", b"BZh", b"\xfd7zXZ\x00", b"7z\xbc\xaf\x27\x1c", b"Rar!\x1a\x07")


@dataclass(frozen=True)
class ScanLimits:
    max_bytes: int = 64 << 20
    archive_members: int = 1000
    archive_total: int = 64 << 20
    member_bytes: int = 16 << 20


@lru_cache(maxsize=1)
def _bip39() -> frozenset[bytes]:
    text = resources.files("tesseract_gate.checks").joinpath("bip39_english.txt").read_text(encoding="ascii")
    return frozenset(w.encode("ascii") for w in text.split())


def keyed_hash(key: bytes, rule: str, matched: bytes) -> str:
    return hmac.new(key, rule.encode("ascii") + b"\0" + matched, sha256).hexdigest()


def _line(data: bytes, offset: int) -> int:
    return data.count(b"\n", 0, offset) + 1


def _entropy(token: bytes) -> float:
    counts = Counter(token)
    n = len(token)
    return -sum(c / n * math.log2(c / n) for c in counts.values())


def _seed_phrases(data: bytes) -> list[tuple[int, bytes]]:
    words, found, run = _bip39(), [], []
    for m in _WORD.finditer(data):
        if m.group() in words:
            run.append(m)
            continue
        if len(run) >= SEED_WORDS:
            found.append((run[0].start(), data[run[0].start():run[-1].end()]))
        run = []
    if len(run) >= SEED_WORDS:
        found.append((run[0].start(), data[run[0].start():run[-1].end()]))
    return found


def _name_findings(name: str, key: bytes, where: str) -> list[Finding]:
    base = name.replace("\\", "/").rsplit("/", 1)[-1]
    lowered = base.lower()
    if base in KEY_FILE_NAMES or lowered.endswith(KEY_FILE_SUFFIXES):
        location = f"{where} name".strip() if where else "name"
        return [Finding("key-file-name", "stop", location, "secret",
                        keyed_hash(key, "key-file-name", base.encode("utf-8", "surrogateescape")))]
    return []


def scan_bytes(data: bytes, *, name: str, key: bytes, where: str = "") -> tuple[Finding, ...]:
    """Every rule over these bytes and this name. Locations are 1-based lines, prefixed by `where`."""
    hits: list[tuple[int, str, str, bytes]] = []
    for rule, severity, pattern in _PATTERNS:
        for m in pattern.finditer(data):
            hits.append((m.start(), rule, severity, m.group()))
    sa = _SERVICE_ACCOUNT.search(data)
    if sa and b'"private_key"' in data:
        hits.append((sa.start(), "service-account-json", "stop", sa.group()))
    for start, phrase in _seed_phrases(data):
        hits.append((start, "seed-phrase", "stop", phrase))
    for m in _ENTROPY_TOKEN.finditer(data):
        if _entropy(m.group()) >= ENTROPY_BITS:
            hits.append((m.start(), "high-entropy", "warn", m.group()))
    prefix = f"{where} " if where else ""
    findings = [Finding(rule, severity, f"{prefix}line {_line(data, start)}", "secret",
                        keyed_hash(key, rule, matched), rule != "gate-root-key")
                for start, rule, severity, matched in sorted(hits, key=lambda h: (h[0], h[1]))]
    return tuple(_name_findings(name, key, where) + findings)


def _opaque(location: str) -> tuple[Finding, ...]:
    return (Finding("opaque", "opaque", location, "secret"),)


def _is_archive(head: bytes) -> bool:
    return head.startswith(_ARCHIVE_MAGIC) or (len(head) > 262 and head[257:262] == b"ustar")


def _scan_members(members: list[tuple[str, bytes | None]], key: bytes) -> tuple[Finding, ...]:
    out: list[Finding] = []
    for member_name, content in members:
        where = f"member {member_name}"
        if content is None:
            return _opaque(f"{where} (cannot be read)")
        if _is_archive(content[:512]):
            return _opaque(f"{where} (nested archive)")
        out.extend(scan_bytes(content, name=member_name, key=key, where=where))
    return tuple(out)


def _zip_members(path: Path, limits: ScanLimits) -> tuple[list, tuple[Finding, ...] | None]:
    with zipfile.ZipFile(path) as zf:
        infos = [i for i in zf.infolist() if not i.is_dir()]
        if len(infos) > limits.archive_members or sum(i.file_size for i in infos) > limits.archive_total:
            return [], _opaque("archive (over its limits)")
        members = []
        for info in infos:
            if info.flag_bits & 1:
                return [], _opaque(f"member {info.filename} (encrypted)")
            if info.file_size > limits.member_bytes:
                return [], _opaque(f"member {info.filename} (over the size limit)")
            with zf.open(info) as fh:
                content = fh.read(limits.member_bytes + 1)
            if len(content) > limits.member_bytes:
                return [], _opaque(f"member {info.filename} (over the size limit)")
            members.append((info.filename, content))
        return members, None


def _tar_members(path: Path, limits: ScanLimits) -> tuple[list, tuple[Finding, ...] | None]:
    with tarfile.open(path) as tf:
        infos = [m for m in tf.getmembers() if m.isfile()]
        if len(infos) > limits.archive_members or sum(m.size for m in infos) > limits.archive_total:
            return [], _opaque("archive (over its limits)")
        members = []
        for info in infos:
            if info.size > limits.member_bytes:
                return [], _opaque(f"member {info.name} (over the size limit)")
            fh = tf.extractfile(info)
            members.append((info.name, fh.read(limits.member_bytes + 1) if fh else None))
        return members, None


def scan_path(path: Path, *, name: str, key: bytes, limits: ScanLimits) -> tuple[Finding, ...]:
    """Scan a file: plain bytes, or ZIP/tar members one level deep; anything unreadable is one opaque finding."""
    path = Path(path)
    names = tuple(_name_findings(name, key, ""))
    try:
        if path.stat().st_size > limits.max_bytes:
            return names + _opaque("file (over the size limit)")
        with open(path, "rb") as fh:
            head = fh.read(512)
        if head.startswith(b"%PDF-"):
            return names + _opaque("file (PDF)")
        members = None
        if zipfile.is_zipfile(path):
            members, opaque = _zip_members(path, limits)
        elif _is_archive(head) or (head[:2] == b"\x1f\x8b" or head[:3] == b"BZh" or head[:6] == b"\xfd7zXZ\x00"):
            if tarfile.is_tarfile(path):
                members, opaque = _tar_members(path, limits)
            else:
                return names + _opaque("file (compressed or archived in a form that cannot be read)")
        if members is not None:
            return names + (opaque if opaque else _scan_members(members, key))
        data = path.read_bytes()
        return scan_bytes(data, name=name, key=key)
    except (OSError, zipfile.BadZipFile, tarfile.TarError, EOFError, ValueError):
        return names + _opaque("file (cannot be read)")
