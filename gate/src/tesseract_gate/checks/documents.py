"""What a document should not be (built-in rules) and the threat lists from advisories (spec §9).

Built-in findings quarantine locally and never spread (spec §7.2). Threat-list findings carry the source of
the advisory that named them, root or machine, because a local release never lifts a root's word.
"""

from __future__ import annotations

import fnmatch
import zipfile
from pathlib import Path

from . import Finding
from ..advisory import Effective, normalize_name

DOC_EXTS = frozenset({".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".odt", ".ods", ".odp", ".rtf",
                      ".txt", ".csv", ".md", ".jpg", ".jpeg", ".png", ".gif", ".heic", ".mp3", ".mp4", ".mov",
                      ".zip"})
EXEC_EXTS = frozenset({".exe", ".scr", ".bat", ".cmd", ".com", ".pif", ".js", ".jse", ".vbs", ".vbe", ".wsf",
                       ".ps1", ".sh", ".command", ".app", ".jar", ".msi", ".lnk", ".hta", ".py"})
MACRO_EXTS = frozenset({".docm", ".dotm", ".xlsm", ".xltm", ".xlam", ".pptm", ".potm", ".ppam", ".sldm"})
BIDI = frozenset({"‎", "‏", "‪", "‫", "‬", "‭", "‮", "⁦", "⁧",
                  "⁨", "⁩"})
EXEC_MAGIC = (b"\x7fELF", b"MZ", b"\xfe\xed\xfa\xce", b"\xfe\xed\xfa\xcf", b"\xce\xfa\xed\xfe", b"\xcf\xfa\xed\xfe",
              b"\xca\xfe\xba\xbe", b"#!")
KNOWN_MAGIC = (b"%PDF-", b"PK\x03\x04", b"\xff\xd8\xff", b"\x89PNG")


def _base(name: str) -> str:
    return name.replace("\\", "/").rsplit("/", 1)[-1]


def _extensions(name: str) -> list[str]:
    parts = _base(name).lower().split(".")
    return ["." + p for p in parts[1:]] if len(parts) > 1 else []


def _threat(rule: str, location: str, source: str = "builtin", advisories: tuple[str, ...] = ()) -> Finding:
    return Finding(rule, "threat", location, source, advisories=tuple(advisories))


def _zip_has_vba(path: Path) -> bool:
    try:
        with zipfile.ZipFile(path) as zf:
            return any(n.lower().endswith("vbaproject.bin") for n in zf.namelist())
    except (OSError, zipfile.BadZipFile, ValueError):
        return False


def builtin_findings(name: str, head: bytes, path: Path | None) -> tuple[Finding, ...]:
    exts = _extensions(name)
    last = exts[-1] if exts else ""
    out: list[Finding] = []
    if last in DOC_EXTS and head.startswith(EXEC_MAGIC):
        out.append(_threat("exec-as-document", "content"))
    if len(exts) >= 2 and last in EXEC_EXTS and exts[-2] in DOC_EXTS:
        out.append(_threat("double-extension", "name"))
    if last in MACRO_EXTS:
        out.append(_threat("macro-office", "name"))
    elif path is not None and head.startswith(b"PK\x03\x04") and _zip_has_vba(path):
        out.append(_threat("macro-office", "content"))
    if any(c in BIDI for c in name):
        out.append(_threat("bidi-name", "name"))
    return tuple(out)


def is_known_document(name: str, head: bytes) -> bool:
    exts = _extensions(name)
    if exts and exts[-1] in DOC_EXTS:
        return True
    if head.startswith(KNOWN_MAGIC):
        return True
    try:
        head.decode("utf-8")
        return True
    except UnicodeDecodeError:
        return False


def _literal_offsets(path: Path, literals: tuple[tuple[bytes, str], ...], chunk: int) -> dict[int, int]:
    """The first offset of each literal, streaming the file with an overlap of the longest literal minus one."""
    found: dict[int, int] = {}
    keep_len = max(len(lit) for lit, _ in literals) - 1
    tail, base = b"", 0
    with open(path, "rb") as fh:
        while len(found) < len(literals):
            block = fh.read(chunk)
            if not block:
                break
            buf = tail + block
            for i, (lit, _) in enumerate(literals):
                if i not in found:
                    at = buf.find(lit)
                    if at != -1:
                        found[i] = base + at
            keep = min(len(buf), keep_len)
            tail = buf[len(buf) - keep:] if keep else b""
            base += len(buf) - keep
    return found


def threat_findings(name: str, path: Path, effective: Effective, chunk: int = 1 << 20) -> tuple[Finding, ...]:
    out: list[Finding] = []
    normalized = normalize_name(_base(name))
    source = effective.names.get(normalized)
    if source is not None:
        out.append(_threat("threat-name", "name", source, effective.machine_names.get(normalized, ())))
    if any(fnmatch.fnmatchcase(normalized, normalize_name(g)) for g in effective.globs):
        out.append(_threat("threat-glob", "name", "root"))
    if effective.literals:
        try:
            offsets = _literal_offsets(Path(path), effective.literals, chunk)
        except OSError:
            offsets = {}
        for i in sorted(offsets, key=lambda i: (offsets[i], i)):
            literal, source = effective.literals[i]
            out.append(_threat("threat-literal", f"offset {offsets[i]}", source,
                               effective.machine_literals.get(literal, ())))
    return tuple(out)
