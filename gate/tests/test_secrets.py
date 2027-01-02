import io
import tarfile
import zipfile
from pathlib import Path

import pytest

from tesseract_gate.checks import Finding
from tesseract_gate.checks.secrets import STOP_RULES, WARN_RULES, ScanLimits, keyed_hash, scan_bytes, scan_path

KEY = b"k" * 32
STOP = {
    "private-key-block": ([b"-----BEGIN OPENSSH PRIVATE KEY-----", b"-----BEGIN RSA PRIVATE KEY-----",
                           b"-----BEGIN PRIVATE KEY-----", b"-----BEGIN PGP PRIVATE KEY BLOCK-----"],
                          [b"-----BEGIN PUBLIC KEY-----", b"-----BEGIN CERTIFICATE-----"]),
    "gate-root-key": ([b'"marker":"TESSERACT-GATE-KEY-ROOT"'], [b"TESSERACT-GATE"]),
    "gate-key": ([b"TESSERACT-GATE-KEY-SIGN", b"TESSERACT-GATE-KEY-SERVICE"], [b"TESSERACT-GATE-KEY-"]),
    "aws-access-key-id": ([b"AKIAIOSFODNN7EXAMPLE", b"ASIA" + b"Z" * 16], [b"AKIAIOSFODNN7EXAMPL", b"AKIA" + b"z" * 16]),
    "github-token": ([b"ghp_" + b"a" * 36, b"github_pat_" + b"B" * 82], [b"ghp_" + b"a" * 35]),
    "google-api-key": ([b"AIza" + b"B" * 35], [b"AIza" + b"B" * 34]),
    "slack-token": ([b"xoxb-1234567890-abcdefghij"], [b"xoxz-1234567890-abcdefghij"]),
    "stripe-live-key": ([b"sk_live_" + b"a" * 24], [b"sk_test_" + b"a" * 24]),
    "anthropic-key": ([b"sk-ant-api03-" + b"x" * 40], [b"sk-ant-"]),
    "openai-key": ([b"sk-proj-" + b"y" * 40, b"sk-" + b"Z" * 48], [b"sk-short", b"sk-ant-api03-" + b"x" * 40]),
    "service-account-json": ([b'{"type": "service_account", "private_key": "x"}'], [b'{"type": "authorized_user"}']),
    "url-credentials": ([b"https://user:pa55word@example.com/x"], [b"https://example.com/user@x", b"mailto:a@b.c"]),
    "wallet-private-key": ([b"private_key = 0x" + b"ab" * 32], [b"sha256: " + b"ab" * 32]),
    "seed-phrase": ([b"abandon " * 11 + b"about"], [b"abandon " * 10 + b"about"]),
}
WARN = {
    "password-assignment": ([b'password = "hunter2hunter2"'], [b'password = ""']),
    "jwt": ([b"eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U"],
            [b"eyJhbGciOiJIUzI1NiJ9"]),
    "high-entropy": ([b"yvaDjPEHSpFV7kllcLPBuKWMZoP+T5pwsaaSIfKZ1pA"],
                     [b"a" * 40, b"abcdefghijklmnopqrstuvwxyzabcdefghijklmn"]),
}


def rules(findings):
    return {f.rule for f in findings}


def test_rule_tables_cover_the_vectors():
    assert set(STOP_RULES) == set(STOP) | {"key-file-name"} and set(WARN_RULES) == set(WARN)


@pytest.mark.parametrize("rule,hit,miss", [(r, h, m) for r, (h, m) in (STOP | WARN).items()])
def test_rule_vectors(rule, hit, miss):
    for text in hit:
        found = scan_bytes(b"x = 1\n" + text + b"\n", name="a.txt", key=KEY)
        f = [x for x in found if x.rule == rule]
        assert f and f[0].location == "line 2" and f[0].severity == ("stop" if rule in STOP else "warn")
        assert f[0].source == "secret" and f[0].keyed is not None
        assert text not in repr(found).encode()
    for text in miss:
        assert rule not in rules(scan_bytes(text, name="a.txt", key=KEY))


def test_anthropic_key_is_not_also_openai():
    assert rules(scan_bytes(b"sk-ant-api03-" + b"x" * 40, name="a", key=KEY)) & {"openai-key"} == set()


@pytest.mark.parametrize("name,hit", [("id_ed25519", True), ("id_rsa", True), (".env", True), ("server.pem", True),
                                      ("cert.p12", True), ("b.pfx", True), (".netrc", True),
                                      ("id_ed25519.pub", False), ("env.txt", False), ("talk.key", False)])
def test_key_file_names(name, hit):
    found = scan_bytes(b"", name=name, key=KEY)
    assert ("key-file-name" in rules(found)) is hit
    if hit:
        assert [f.location for f in found if f.rule == "key-file-name"] == ["name"]


def test_root_key_not_overridable():
    f = [x for x in scan_bytes(b"TESSERACT-GATE-KEY-ROOT", name="a", key=KEY) if x.rule == "gate-root-key"][0]
    assert f.overridable is False


def test_keyed_ids():
    a = scan_bytes(b"AKIAIOSFODNN7EXAMPLE", name="a", key=KEY)[0]
    b = scan_bytes(b"AKIAIOSFODNN7EXAMPLE", name="a", key=b"j" * 32)[0]
    assert a.keyed == keyed_hash(KEY, "aws-access-key-id", b"AKIAIOSFODNN7EXAMPLE") != b.keyed
    assert a.display_id == a.keyed[:16]
    assert Finding("opaque", "opaque", "file", "secret").display_id is None


def _zip(path, members, *, encrypted=False):
    with zipfile.ZipFile(path, "w") as zf:
        for name, data in members.items():
            zf.writestr(zipfile.ZipInfo(name), data)
    if encrypted:                    # zipfile clears the flag when writing: set bit 0 in both header kinds by hand
        raw = bytearray(Path(path).read_bytes())
        for sig, offset in ((b"PK\x03\x04", 6), (b"PK\x01\x02", 8)):
            at = raw.find(sig)
            while at != -1:
                raw[at + offset] |= 1
                at = raw.find(sig, at + 4)
        Path(path).write_bytes(bytes(raw))


def test_archives(tmp_path):
    secret = b"hello\nAKIAIOSFODNN7EXAMPLE\n"
    _zip(tmp_path / "a.zip", {"a.txt": secret})
    found = scan_path(tmp_path / "a.zip", name="a.zip", key=KEY, limits=ScanLimits())
    assert [(f.rule, f.location) for f in found] == [("aws-access-key-id", "member a.txt line 2")]
    with tarfile.open(tmp_path / "a.tar.gz", "w:gz") as tf:
        info = tarfile.TarInfo("dir/a.txt")
        info.size = len(secret)
        tf.addfile(info, io.BytesIO(secret))
    found = scan_path(tmp_path / "a.tar.gz", name="a.tar.gz", key=KEY, limits=ScanLimits())
    assert [(f.rule, f.location) for f in found] == [("aws-access-key-id", "member dir/a.txt line 2")]


def test_plain_file(tmp_path):
    (tmp_path / "notes.txt").write_bytes(b"x\ny\nAKIAIOSFODNN7EXAMPLE")
    found = scan_path(tmp_path / "notes.txt", name="notes.txt", key=KEY, limits=ScanLimits())
    assert [(f.rule, f.location) for f in found] == [("aws-access-key-id", "line 3")]
    (tmp_path / "clean.txt").write_bytes(b"nothing to see")
    assert scan_path(tmp_path / "clean.txt", name="clean.txt", key=KEY, limits=ScanLimits()) == ()


def _opaque_only(found):
    return len(found) == 1 and found[0].severity == "opaque" and found[0].keyed is None


def test_opaque_cases(tmp_path):
    pdf = tmp_path / "r.pdf"
    pdf.write_bytes(b"%PDF-1.7\nAKIAIOSFODNN7EXAMPLE")
    assert _opaque_only(scan_path(pdf, name="r.pdf", key=KEY, limits=ScanLimits()))
    big = tmp_path / "big.txt"
    big.write_bytes(b"a" * 11)
    assert _opaque_only(scan_path(big, name="big.txt", key=KEY, limits=ScanLimits(max_bytes=10)))
    inner = tmp_path / "inner.zip"
    _zip(inner, {"x.txt": b"x"})
    _zip(tmp_path / "outer.zip", {"inner.zip": inner.read_bytes()})
    assert _opaque_only(scan_path(tmp_path / "outer.zip", name="outer.zip", key=KEY, limits=ScanLimits()))
    _zip(tmp_path / "enc.zip", {"s.txt": b"AKIAIOSFODNN7EXAMPLE"}, encrypted=True)
    assert _opaque_only(scan_path(tmp_path / "enc.zip", name="enc.zip", key=KEY, limits=ScanLimits()))
    _zip(tmp_path / "many.zip", {f"{i}.txt": b"x" for i in range(3)})
    assert _opaque_only(scan_path(tmp_path / "many.zip", name="many.zip", key=KEY,
                                  limits=ScanLimits(archive_members=2)))
    gz = tmp_path / "x.gz"
    import gzip
    gz.write_bytes(gzip.compress(b"AKIAIOSFODNN7EXAMPLE"))
    assert _opaque_only(scan_path(gz, name="x.gz", key=KEY, limits=ScanLimits()))


def test_scan_never_raises_on_odd_bytes():
    assert isinstance(scan_bytes(bytes(range(256)) * 4, name="bin", key=KEY), tuple)
