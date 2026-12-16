import zipfile

import pytest

from tesseract_gate.advisory import Effective
from tesseract_gate.checks.documents import builtin_findings, is_known_document, threat_findings


@pytest.mark.parametrize("name,head,rule", [
    ("report.pdf", b"\x7fELF\x02", "exec-as-document"), ("report.pdf", b"MZ\x90\x00", "exec-as-document"),
    ("notes.txt", b"#!/bin/sh\n", "exec-as-document"), ("invoice.pdf.exe", b"MZ", "double-extension"),
    ("photo.jpg.js", b"var a", "double-extension"), ("budget.xlsm", b"PK\x03\x04", "macro-office"),
    ("cod‮gnp.exe", b"MZ", "bidi-name")])
def test_builtin_flags(name, head, rule):
    found = builtin_findings(name, head, None)
    assert rule in {f.rule for f in found}
    assert all(f.severity == "threat" and f.source == "builtin" for f in found)


@pytest.mark.parametrize("name,head", [("report.pdf", b"%PDF-1.7"), ("archive.tar.gz", b"\x1f\x8b"),
                                       ("notes.txt", b"hi"), ("tool.py", b"#!/usr/bin/env python3")])
def test_builtin_clean(name, head):
    assert builtin_findings(name, head, None) == ()


def test_docx_with_vba_project(tmp_path):
    macro = tmp_path / "a.docx"
    with zipfile.ZipFile(macro, "w") as zf:
        zf.writestr("word/document.xml", "<w/>")
        zf.writestr("word/vbaProject.bin", b"\x00")
    assert {f.rule for f in builtin_findings("a.docx", macro.read_bytes()[:512], macro)} == {"macro-office"}
    plain = tmp_path / "b.docx"
    with zipfile.ZipFile(plain, "w") as zf:
        zf.writestr("word/document.xml", "<w/>")
    assert builtin_findings("b.docx", plain.read_bytes()[:512], plain) == ()


def test_known_documents():
    assert is_known_document("a.pdf", b"x") and is_known_document("blob", b"%PDF-1.4")
    assert is_known_document("blob", "plain text, é".encode()) and is_known_document("blob", b"\x89PNG\r\n")
    assert not is_known_document("blob", b"\x00\xff\xfe\x80" * 10)


def test_threat_name_and_glob(tmp_path):
    p = tmp_path / "f"
    p.write_bytes(b"content")
    eff = Effective(names={"invoice.pdf": "machine"}, globs=("*.scr",))
    assert {(f.rule, f.source) for f in threat_findings("INVOICE.PDF", p, eff)} == {("threat-name", "machine")}
    assert {(f.rule, f.source) for f in threat_findings("dir/x.SCR", p, eff)} == {("threat-glob", "root")}
    assert threat_findings("other.pdf", p, eff) == ()
    found = threat_findings("invoice.pdf", p, eff)
    assert found[0].severity == "threat" and found[0].location == "name"


def test_literal_across_chunk_boundary(tmp_path):
    lit = b"EVIL-PAYLOAD-0123456789"
    data = b"a" * (1024 - 5) + lit + b"b" * 100
    (tmp_path / "f").write_bytes(data)
    eff = Effective(literals=((lit, "machine"),))
    got = threat_findings("f", tmp_path / "f", eff, chunk=1024)
    assert [(f.rule, f.location, f.source) for f in got] == [("threat-literal", f"offset {1024 - 5}", "machine")]


def test_literal_reported_once_and_missing_file(tmp_path):
    lit = b"X" * 16
    (tmp_path / "f").write_bytes(lit + b"-" + lit)
    eff = Effective(literals=((lit, "root"),))
    assert [f.location for f in threat_findings("f", tmp_path / "f", eff)] == ["offset 0"]
    assert threat_findings("f", tmp_path / "missing", eff) == ()
