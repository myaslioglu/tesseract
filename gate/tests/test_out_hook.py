import io
import json
import os
import re
import subprocess
from pathlib import Path

import pytest

from conftest import SIGN_PASS
from tesseract_gate.cli import EXIT_DENIED, EXIT_UNHEALTHY, EXIT_USAGE, main
from tesseract_gate.adapters.git_hook import HOOK_MARK
from tesseract_gate.keys import kid_in_file
from tesseract_gate.log import Log

AWS = b"AKIAIOSFODNN7EXAMPLE"
SECRET_FILE = b"one\ntwo\nkey = " + AWS + b"\n"


def decisions(home):
    return [e for e in Log(home.log_dir, "").entries() if e["event"] == "decision"]


def out(gate_home, *args, answers=()):
    gate_home.scripted.answers = list(answers)
    return main(["out", *map(str, args)])


def test_out_clean_signs_provenance(gate_home, tmp_path):
    f = tmp_path / "clean.txt"
    f.write_bytes(b"nothing to hide")
    assert out(gate_home, f, answers=[SIGN_PASS]) == 0
    sig = json.loads((tmp_path / "clean.txt.gsig").read_bytes())
    assert sig["purpose"] == "provenance" and sig["issuer"] == kid_in_file(gate_home.home.keys / "sign.key")
    dest = tmp_path / "outbox"
    dest.mkdir()
    g = tmp_path / "second.txt"
    g.write_bytes(b"also fine")
    assert out(gate_home, g, "--to", dest, answers=[SIGN_PASS]) == 0
    assert (dest / "second.txt").read_bytes() == b"also fine" and (dest / "second.txt.gsig").exists()
    assert [e for e in Log(gate_home.home.log_dir, "").entries() if e["event"] == "sign"][-1]["detail"][
        "purpose"] == "provenance"


def test_out_secret_is_20_names_rule_and_line_not_secret(gate_home, tmp_path, capsys):
    f = tmp_path / "config.txt"
    f.write_bytes(SECRET_FILE)
    capsys.readouterr()
    assert out(gate_home, f) == EXIT_DENIED
    text = "".join(capsys.readouterr())
    assert "aws-access-key-id" in text and "line 3" in text and "AKIA" not in text and "gate out --override" in text
    assert not (tmp_path / "config.txt.gsig").exists()


def test_override_flow(gate_home, tmp_path, capsys):
    f = tmp_path / "config.txt"
    f.write_bytes(SECRET_FILE)
    capsys.readouterr()
    out(gate_home, f)
    display_id = re.search(r"\[id ([0-9a-f]{16})\]", "".join(capsys.readouterr())).group(1)
    assert out(gate_home, "--override", display_id, answers=["a documentation example", SIGN_PASS]) == 0
    assert out(gate_home, f, answers=[SIGN_PASS]) == 0
    assert "overridden" in decisions(gate_home.home)[-1]["reasons"]
    for path in gate_home.home.root.rglob("*"):
        if path.is_file():
            assert AWS not in path.read_bytes(), path
    assert out(gate_home, "--override", "0" * 16) == EXIT_USAGE


def test_root_key_cannot_be_overridden(gate_home, tmp_path, capsys):
    f = tmp_path / "leak.json"
    f.write_bytes(b'{"marker":"TESSERACT-GATE-KEY-ROOT"}')
    capsys.readouterr()
    assert out(gate_home, f) == EXIT_DENIED
    display_id = re.search(r"\[id ([0-9a-f]{16})\]", "".join(capsys.readouterr())).group(1)
    assert out(gate_home, "--override", display_id) == EXIT_DENIED


def test_out_opaque_reports_not_scanned(gate_home, tmp_path, capsys):
    f = tmp_path / "report.pdf"
    f.write_bytes(b"%PDF-1.7\n" + AWS)
    capsys.readouterr()
    assert out(gate_home, f, answers=[SIGN_PASS]) == 0
    text = "".join(capsys.readouterr())
    assert "opaque: not scanned" in text and "no secrets" not in text


def test_out_odd_name_and_empty_file(gate_home, tmp_path):              # Review Focus 2
    odd = tmp_path / "a\nb ‮.txt"
    odd.write_bytes(b"x")
    empty = tmp_path / "empty.txt"
    empty.write_bytes(b"")
    assert out(gate_home, odd, empty, answers=[SIGN_PASS]) in (0, EXIT_DENIED)
    log = Log(gate_home.home.log_dir, kid_in_file(gate_home.home.keys / "service.key"))
    assert log.verify() == (True, None)


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@invalid", *args],
                          check=True, capture_output=True).stdout.decode().strip()


@pytest.fixture
def repo(tmp_path):
    bare = tmp_path / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)
    work = tmp_path / "work"
    subprocess.run(["git", "init", "-q", "-b", "main", str(work)], check=True)
    git(work, "remote", "add", "origin", str(bare))
    (work / "README").write_text("hello\n")
    git(work, "add", "README")
    git(work, "commit", "-q", "-m", "first")
    git(work, "push", "-q", "origin", "main")
    return work


def commit(repo, name, data, message="change"):
    (repo / name).write_bytes(data)
    git(repo, "add", name)
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD")


def push_hook(repo, monkeypatch, lines):
    monkeypatch.chdir(repo)
    monkeypatch.setattr("sys.stdin", io.StringIO(lines))
    return main(["hook", "pre-push", "origin", str(repo.parent / "remote.git")])


def line_for(repo, sha=None, remote_sha=None):
    sha = sha or git(repo, "rev-parse", "HEAD")
    remote_sha = remote_sha or git(repo, "rev-parse", "origin/main")
    return f"refs/heads/main {sha} refs/heads/main {remote_sha}\n"


def test_hook_install_and_foreign_hook(gate_home, repo):
    assert main(["hook", "install", str(repo)]) == 0
    hook = repo / ".git" / "hooks" / "pre-push"
    assert HOOK_MARK in hook.read_text() and hook.stat().st_mode & 0o777 == 0o755
    assert main(["hook", "install", str(repo)]) == 0
    hook.write_text("#!/bin/sh\necho mine\n")
    assert main(["hook", "install", str(repo)]) == EXIT_USAGE and "mine" in hook.read_text()


def test_pre_push_clean_passes(gate_home, repo, monkeypatch):
    commit(repo, "a.txt", b"fine\n")
    assert push_hook(repo, monkeypatch, line_for(repo)) == 0


def test_pre_push_secret_blocks_and_prints_override(gate_home, repo, monkeypatch, capsys):
    commit(repo, "settings.py", b"x = 1\nKEY = '" + AWS + b"'\n")
    capsys.readouterr()
    assert push_hook(repo, monkeypatch, line_for(repo)) == EXIT_DENIED
    text = "".join(capsys.readouterr())
    assert "aws-access-key-id" in text and "settings.py line 2" in text and "gate out --override" in text
    assert "AKIA" not in text


def test_pre_push_secret_added_then_removed_still_blocks(gate_home, repo, monkeypatch):
    commit(repo, "settings.py", b"KEY = '" + AWS + b"'\n")
    commit(repo, "settings.py", b"KEY = None\n")
    assert push_hook(repo, monkeypatch, line_for(repo)) == EXIT_DENIED


def test_pre_push_new_branch_and_key_file_name(gate_home, repo, monkeypatch):
    git(repo, "checkout", "-q", "-b", "topic")
    sha = commit(repo, ".env", b"debug=1\n")
    assert push_hook(repo, monkeypatch, f"refs/heads/topic {sha} refs/heads/topic {'0' * 40}\n") == EXIT_DENIED


def test_pre_push_deleted_branch_passes(gate_home, repo, monkeypatch):
    assert push_hook(repo, monkeypatch, f"(delete) {'0' * 40} refs/heads/old {'1' * 40}\n") == 0


def test_pre_push_unhealthy_blocks(gate_home, repo, monkeypatch):
    commit(repo, "a.txt", b"fine\n")
    os.chmod(gate_home.home.root, 0o755)
    assert push_hook(repo, monkeypatch, line_for(repo)) == EXIT_UNHEALTHY


def test_pre_push_one_log_entry_per_push(gate_home, repo, monkeypatch):
    commit(repo, "a.txt", b"one\n")
    commit(repo, "b.txt", b"two\n")
    before = len(decisions(gate_home.home))
    push_hook(repo, monkeypatch, line_for(repo))
    after = decisions(gate_home.home)
    assert len(after) == before + 1 and after[-1]["kind"] == "commits" and after[-1]["actor"] == "hook"


def test_out_sends_the_bytes_it_scanned(gate_home, tmp_path, monkeypatch):           # final review I3
    from tesseract_gate import prompts
    f = tmp_path / "notes.txt"
    f.write_bytes(b"clean notes\n")

    def autosave_while_typing(prompt):
        f.write_bytes(b"clean notes\nkey = " + AWS + b"\n")
        return SIGN_PASS

    monkeypatch.setattr(prompts, "ask_secret", autosave_while_typing)
    outbox = tmp_path / "outbox"
    assert main(["out", str(f), "--to", str(outbox)]) == 0
    assert (outbox / "notes.txt").read_bytes() == b"clean notes\n"
    f.write_bytes(b"clean notes\n")
    assert main(["out", str(f)]) == EXIT_DENIED                    # in place, the file changed after its scan
    assert not (tmp_path / "notes.txt.gsig").exists()


def test_out_keeps_a_code_signature_beside_the_file(gate_home, tmp_path):            # final review I4
    import sys
    s = tmp_path / "s.py"
    s.write_bytes(b"print('S')\n")
    gate_home.scripted.answers = [SIGN_PASS]
    assert main(["sign", str(s)]) == 0
    assert out(gate_home, s, answers=[SIGN_PASS]) == 0
    assert json.loads((tmp_path / "s.py.gsig").read_bytes())["purpose"] == "code"
    gate_home.scripted.tty = False
    assert main(["run", "--with", sys.executable, str(s)]) == 0
    (tmp_path / "s.py.gsig").unlink()
    assert main(["run", "--with", sys.executable, str(s)]) == 0    # the store's code signature wins


def test_pre_push_scans_a_merge_resolution(gate_home, repo, monkeypatch):           # final review I8
    commit(repo, "a.txt", b"base\n")
    git(repo, "push", "-q", "origin", "main")
    git(repo, "checkout", "-q", "-b", "topic")
    commit(repo, "a.txt", b"topic side\n")
    git(repo, "checkout", "-q", "main")
    commit(repo, "a.txt", b"main side\n")
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@invalid", "merge", "-q",
                    "topic"], capture_output=True)
    (repo / "a.txt").write_bytes(b"resolved\nkey = " + AWS + b"\n")
    git(repo, "add", "a.txt")
    git(repo, "commit", "-q", "--no-edit")
    assert push_hook(repo, monkeypatch, line_for(repo)) == EXIT_DENIED


def test_pre_push_with_a_remote_tip_never_fetched(gate_home, repo, monkeypatch, capsys):   # open item M3
    commit(repo, "a.txt", b"fine\n")
    head = git(repo, "rev-parse", "HEAD")
    unknown = "ab" * 20
    capsys.readouterr()
    assert push_hook(repo, monkeypatch, f"refs/heads/main {head} refs/heads/main {unknown}\n") == 0
    commit(repo, "b.txt", b"KEY = '" + AWS + b"'\n")
    head = git(repo, "rev-parse", "HEAD")
    assert push_hook(repo, monkeypatch, f"refs/heads/main {head} refs/heads/main {unknown}\n") == EXIT_DENIED
    assert "Traceback" not in "".join(capsys.readouterr())


def test_pre_push_scans_an_added_line_that_looks_like_a_header(gate_home, repo, monkeypatch):   # open item M3
    commit(repo, "x.txt", b"++ key = " + AWS + b"\n")
    assert push_hook(repo, monkeypatch, line_for(repo)) == EXIT_DENIED
