"""The three minors the review of the open items deferred (PR #32): m2, how quarantine takes a file; m3, what a
failure after the take leaves; m6, feed files written whole and read within the size limit. Then the
write-through follow-ups found on the way: a release, a feed write and gate out --to never land through a planted
link."""

import errno
import json
import os
import signal
import stat
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path

import pytest

from conftest import ROOT_PASS, SIGN_PASS
from factory import T0, adv, cert, file_sig, key
from tesseract_gate import newfile, quarantine
from tesseract_gate.adapters.git_hook import HOOK_MARK
from tesseract_gate.cli import EXIT_DENIED, EXIT_QUARANTINED, main
from tesseract_gate.feed import Feed
from tesseract_gate.feedfiles import object_path, read_objects, write_object, write_retire_list
from tesseract_gate.keys import ROOT_KEY, read_wrapped
from tesseract_gate.log import Log
from tesseract_gate.quarantine import list_held
from tesseract_gate.schema import MAX_BYTES, canonical, sha256_hex

EXE = b"MZ\x90\x00 pretend executable"


def files_in_quarantine(home):
    return [p for p in home.quarantine.rglob("*") if p.is_file() or p.is_symlink()]


def before_hold(monkeypatch, change):
    """quarantine.hold, with `change(path)` done to the file between its check and its hold."""
    real_hold = quarantine.hold

    def hold(home, path, decision, *args, **kwargs):
        change(Path(path))
        return real_hold(home, path, decision, *args, **kwargs)

    monkeypatch.setattr(quarantine, "hold", hold)


def fail_after_take(monkeypatch, meanwhile=lambda path: None):
    """quarantine.hold, with its first os.replace failing as a full disk would; by then the file has been taken.
    `meanwhile(path)` runs just before that failure."""
    real_hold = quarantine.hold

    def hold(home, path, decision, *args, **kwargs):
        real_replace, calls = os.replace, []

        def replace(src, dst, *a, **kw):
            calls.append(dst)
            if len(calls) == 1:
                meanwhile(Path(path))
                raise OSError(errno.ENOSPC, "No space left on device")
            return real_replace(src, dst, *a, **kw)

        with monkeypatch.context() as m:
            m.setattr(os, "replace", replace)
            return real_hold(home, path, decision, *args, **kwargs)

    monkeypatch.setattr(quarantine, "hold", hold)


# --- m2: hold copies what it takes, through a descriptor --------------------------------------------------------

def test_m2_a_symlink_swapped_in_after_the_check_is_left_alone(gate_home, tmp_path, monkeypatch, capsys):
    other = tmp_path / "other.txt"
    other.write_bytes(b"someone else's file")
    os.chmod(other, 0o644)

    def swap(path):
        path.unlink()
        path.symlink_to(other)

    before_hold(monkeypatch, swap)
    f = tmp_path / "invoice.pdf.exe"
    f.write_bytes(EXE)
    capsys.readouterr()
    assert main(["in", str(f)]) == EXIT_DENIED
    err = capsys.readouterr().err
    assert "symbolic link" in err and "Traceback" not in err
    assert f.is_symlink() and other.read_bytes() == b"someone else's file"
    assert stat.S_IMODE(other.stat().st_mode) == 0o644
    assert list_held(gate_home.home) == [] and files_in_quarantine(gate_home.home) == []


def test_m2_a_hard_linked_file_is_denied_and_left_alone(gate_home, tmp_path, capsys):
    f = tmp_path / "invoice.pdf.exe"
    f.write_bytes(EXE)
    os.chmod(f, 0o644)
    other = tmp_path / "another-name"
    os.link(f, other)
    capsys.readouterr()
    assert main(["in", str(f)]) == EXIT_DENIED
    err = capsys.readouterr().err
    assert "hard link" in err and "Traceback" not in err
    assert f.read_bytes() == EXE and os.stat(f).st_nlink == 2 and stat.S_IMODE(other.stat().st_mode) == 0o644
    assert list_held(gate_home.home) == [] and files_in_quarantine(gate_home.home) == []
    entries = list(Log(gate_home.home.log_dir, "").entries())
    assert entries[-1]["event"] == "quarantine_failed" and entries[-1]["subject"] == "invoice.pdf.exe"


def test_m2_a_fifo_swapped_in_after_the_check_is_left_alone(gate_home, tmp_path, monkeypatch, capsys):
    def swap(path):
        path.unlink()
        os.mkfifo(path)

    def blocked(signum, frame):
        raise TimeoutError("hold blocked on a FIFO")

    before_hold(monkeypatch, swap)
    f = tmp_path / "invoice.pdf.exe"
    f.write_bytes(EXE)
    capsys.readouterr()
    previous = signal.signal(signal.SIGALRM, blocked)
    signal.alarm(10)
    try:
        assert main(["in", str(f)]) == EXIT_DENIED
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)
    err = capsys.readouterr().err
    assert "not a regular file" in err and stat.S_ISFIFO(os.lstat(f).st_mode)
    assert files_in_quarantine(gate_home.home) == []


def test_m2_a_writer_holding_the_file_open_cannot_change_what_is_held(gate_home, tmp_path):
    f = tmp_path / "invoice.pdf.exe"
    f.write_bytes(EXE)
    with open(f, "r+b") as writer:
        assert main(["in", str(f)]) == EXIT_QUARANTINED and not f.exists()
        writer.seek(0)
        writer.write(b"written after the hold")
        writer.flush()
    (held,) = list_held(gate_home.home)
    assert held.payload.read_bytes() == EXE and held.sha256 == sha256_hex(EXE)
    assert stat.S_IMODE(held.payload.stat().st_mode) == 0o400


# --- m3: a failure after the take ---------------------------------------------------------------------------------

def test_m3_a_failure_after_the_take_puts_the_file_back(gate_home, tmp_path, monkeypatch, capsys):
    fail_after_take(monkeypatch)
    f = tmp_path / "invoice.pdf.exe"
    f.write_bytes(EXE)
    os.chmod(f, 0o640)
    mtime = f.stat().st_mtime_ns
    capsys.readouterr()
    assert main(["in", str(f)]) == EXIT_DENIED
    err = capsys.readouterr().err
    assert "put back" in err and "No space left on device" in err and "Traceback" not in err
    assert f.read_bytes() == EXE and stat.S_IMODE(f.stat().st_mode) == 0o640 and f.stat().st_mtime_ns == mtime
    assert list_held(gate_home.home) == [] and files_in_quarantine(gate_home.home) == []


def test_m3_a_failure_while_copying_leaves_the_file_where_it_was(gate_home, tmp_path, monkeypatch, capsys):
    real_hold = quarantine.hold

    def hold(home, path, decision, *args, **kwargs):
        def read(fd, n):
            raise OSError(errno.EIO, "Input/output error")

        with monkeypatch.context() as m:
            m.setattr(os, "read", read)                          # the copy hashes what it reads: here it fails
            return real_hold(home, path, decision, *args, **kwargs)

    monkeypatch.setattr(quarantine, "hold", hold)
    f = tmp_path / "invoice.pdf.exe"
    f.write_bytes(EXE)
    capsys.readouterr()
    assert main(["in", str(f)]) == EXIT_DENIED
    err = capsys.readouterr().err
    assert "Input/output error" in err and "left where it was" in err and "Traceback" not in err
    assert f.read_bytes() == EXE and files_in_quarantine(gate_home.home) == []


def test_m3_a_file_whose_name_was_taken_waits_in_incoming(gate_home, tmp_path, monkeypatch, capsys):
    def a_new_file_takes_the_name(path):
        path.write_bytes(b"a new file under the same name")

    fail_after_take(monkeypatch, a_new_file_takes_the_name)
    f = tmp_path / "invoice.pdf.exe"
    f.write_bytes(EXE)
    capsys.readouterr()
    assert main(["in", str(f)]) == EXIT_DENIED
    err = capsys.readouterr().err
    assert ".incoming" in err and "gate quarantine list" in err and "Traceback" not in err
    assert f.read_bytes() == b"a new file under the same name"
    (waiting,) = quarantine.list_incoming(gate_home.home)
    assert waiting.path.read_bytes() == EXE and waiting.name == "invoice.pdf.exe" and waiting.size == len(EXE)
    record = json.loads(waiting.path.with_name(waiting.path.name + ".json").read_bytes())
    assert record["original_path"] == str(f) and record["sha256"] == sha256_hex(EXE)
    assert main(["quarantine", "list"]) == 0
    out = capsys.readouterr().out
    assert "incoming (not filed)" in out and "invoice.pdf.exe" in out and f"{len(EXE)} bytes" in out
    assert main(["status"]) == 0
    assert "waiting in quarantine/.incoming, not filed: 1" in capsys.readouterr().out


def test_m3_a_later_arrival_keeps_its_signature(gate_home, tmp_path):
    sigs = []
    for folder in ("first", "second"):
        (tmp_path / folder).mkdir()
        f = tmp_path / folder / "invoice.pdf.exe"
        f.write_bytes(EXE)
        sigs.append(file_sig(key(), EXE, name="invoice.pdf.exe", purpose="provenance"))
        Path(str(f) + ".gsig").write_bytes(canonical(sigs[-1]))
        assert main(["in", str(f)]) == EXIT_QUARANTINED and not f.exists()
        assert not Path(str(f) + ".gsig").exists()
    (held,) = list_held(gate_home.home)
    assert json.loads((held.folder / "signature.json").read_bytes()) == sigs[0]
    assert "signature" not in held.meta
    (arrival,) = [json.loads(p.read_bytes()) for p in (held.folder / "arrivals").glob("*.json")]
    assert arrival["signature"] == sigs[1]
    assert arrival["original_path"] == str(tmp_path / "second" / "invoice.pdf.exe")


# --- m6: feed files written whole, and read within the size limit -----------------------------------------------

def _half_then_crash(m):
    from tesseract_gate import feedfiles
    real_write = os.write

    def half_then_crash(fd, data):
        real_write(fd, data[: len(data) // 2])
        raise OSError(errno.ENOSPC, "No space left on device")

    m.setattr(feedfiles.os, "write", half_then_crash)


def _own_copies(home, feed):
    copies = {feed.dir / "certs" / c.relative_to(home.certs): c.read_bytes()
              for c in sorted(home.certs.rglob("*.json"))}
    copies[feed.dir / "root.pub.json"] = home.pin_file.read_bytes()
    return copies


def test_m6_publish_own_writes_each_copy_whole(gate_home, monkeypatch):
    home = gate_home.home
    feed = Feed(home, None)
    with monkeypatch.context() as m, pytest.raises(OSError):
        _half_then_crash(m)
        feed.publish_own()
    copies = _own_copies(home, feed)
    assert not [p for p in copies if p.exists()]
    assert not [p for p in feed.dir.rglob("*") if p.name.endswith(".tmp")]
    feed.publish_own()
    assert all(p.read_bytes() == data for p, data in copies.items())


def test_m6_publish_own_rewrites_only_a_copy_a_crash_cut_short(gate_home):
    home = gate_home.home
    feed = Feed(home, None)
    feed.publish_own()
    copies = _own_copies(home, feed)
    (cut, cut_data), (other, _), (pub, pub_data) = list(copies.items())
    cut.write_bytes(cut_data[:40])                               # half-written by a crash: not JSON
    other.write_bytes(b'{"another":"object"}')                    # whole JSON, but not these bytes
    pub.write_bytes(pub_data[: len(pub_data) // 2])
    feed.publish_own()
    assert cut.read_bytes() == cut_data and pub.read_bytes() == pub_data
    assert other.read_bytes() == b'{"another":"object"}'
    assert not [p for p in feed.dir.rglob("*") if p.name.endswith(".tmp")]


def test_m6_the_daily_report_is_replaced_whole(gate_home):
    from tesseract_gate.cli import _write_report
    home = gate_home.home
    report = home.feed / "reports" / "laptop" / f"{time.strftime('%Y-%m-%d', time.gmtime(T0))}.md"
    report.parent.mkdir(parents=True)
    report.write_bytes(b"an earlier report\n")
    with open(report, "rb") as reader:
        _write_report(home)
        assert reader.read() == b"an earlier report\n"          # replaced, not cut short and rewritten in place
    assert report.read_text().startswith("# tesseract-gate daily report: laptop")
    assert [p.name for p in report.parent.iterdir()] == [report.name]


def _no_reading(monkeypatch, refuse):
    real = Path.read_bytes

    def read_bytes(self):
        if refuse(self):
            pytest.fail(f"read {self.name}")
        return real(self)

    monkeypatch.setattr(Path, "read_bytes", read_bytes)


def test_m6_own_chain_reads_neither_an_oversized_file_nor_a_link(gate_home, monkeypatch):
    from tesseract_gate.advise import _own_chain
    home = gate_home.home
    big_kid, link_kid = "ab" * 32, "cd" * 32
    big = home.feed / "advisories" / big_kid / "00000001.json"
    big.parent.mkdir(parents=True)
    with open(big, "wb") as fh:
        fh.truncate(MAX_BYTES + 1)
    link = home.feed / "advisories" / link_kid / "00000001.json"
    link.parent.mkdir(parents=True)
    link.symlink_to("/dev/zero")                                  # its size says 0; reading it never ends
    _no_reading(monkeypatch, lambda p: p.name == "00000001.json")
    assert _own_chain(home, big_kid) == [] and _own_chain(home, link_kid) == []


def test_m6_publishing_where_an_oversized_file_lies_does_not_read_it(gate_home, monkeypatch):
    root = read_wrapped(gate_home.root_dir / ROOT_KEY, "root", ROOT_PASS)
    obj = cert(root, key(), machine="other")
    path = object_path(gate_home.home.feed, obj)
    path.parent.mkdir(parents=True)
    with open(path, "wb") as fh:
        fh.truncate(MAX_BYTES + 1)
    _no_reading(monkeypatch, lambda p: p == path)
    with pytest.raises(ValueError, match="different object"):
        write_object(gate_home.home.feed, obj)
    assert path.stat().st_size == MAX_BYTES + 1


def test_m6_the_same_object_again_is_fine_and_other_bytes_are_refused(gate_home):
    root = read_wrapped(gate_home.root_dir / ROOT_KEY, "root", ROOT_PASS)
    obj = cert(root, key(), machine="other")
    path = write_object(gate_home.home.feed, obj)
    assert write_object(gate_home.home.feed, obj) == path
    path.write_bytes(path.read_bytes().replace(b'"other"', b'"OTHER"'))     # the same size, other bytes
    with pytest.raises(ValueError, match="different object"):
        write_object(gate_home.home.feed, obj)


# --- follow-ups: nothing is written through a planted link -------------------------------------------------------

def _held_exe(gate_home, tmp_path):
    f = tmp_path / "invoice.pdf.exe"
    f.write_bytes(EXE)
    assert main(["in", str(f)]) == EXIT_QUARANTINED and not f.exists()
    return f, sha256_hex(EXE)


def _still_held(gate_home, sha):
    return (len(list_held(gate_home.home)) == 1
            and not (gate_home.home.local / "releases" / f"{sha}.json").exists())


def test_release_never_writes_through_a_link_at_the_original_path(gate_home, tmp_path, capsys):
    f, sha = _held_exe(gate_home, tmp_path)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    f.symlink_to(elsewhere / "planted.exe")                         # broken: nothing is there yet
    gate_home.scripted.answers = [sha, SIGN_PASS]
    capsys.readouterr()
    assert main(["quarantine", "release", sha[:12]]) == 2
    assert "symbolic link" in capsys.readouterr().err
    assert not (elsewhere / "planted.exe").exists() and f.is_symlink() and _still_held(gate_home, sha)


def test_release_to_a_folder_never_writes_through_a_link_there(gate_home, tmp_path, capsys):
    f, sha = _held_exe(gate_home, tmp_path)
    f.write_bytes(b"a new file under the old name")
    to, elsewhere = tmp_path / "released", tmp_path / "elsewhere"
    to.mkdir()
    elsewhere.mkdir()
    (to / "invoice.pdf.exe").symlink_to(elsewhere / "planted.exe")
    gate_home.scripted.answers = [sha, SIGN_PASS]
    capsys.readouterr()
    assert main(["quarantine", "release", sha[:12], "--to", str(to)]) == 2
    assert "symbolic link" in capsys.readouterr().err
    assert not (elsewhere / "planted.exe").exists() and _still_held(gate_home, sha)


def test_release_refuses_a_link_planted_while_it_asks(gate_home, tmp_path, monkeypatch, capsys):
    from tesseract_gate import prompts
    f, sha = _held_exe(gate_home, tmp_path)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()

    def passphrase(prompt):
        f.symlink_to(elsewhere / "planted.exe")                     # after the check, before the write
        return SIGN_PASS

    gate_home.scripted.answers = [sha]
    monkeypatch.setattr(prompts, "ask_secret", passphrase)
    capsys.readouterr()
    assert main(["quarantine", "release", sha[:12]]) == 2
    err = capsys.readouterr().err
    assert "taken meanwhile" in err and "stays in quarantine" in err
    assert not (elsewhere / "planted.exe").exists() and f.is_symlink() and _still_held(gate_home, sha)


def _refused(call):
    """The exception `call` raised: a FeedPathError is the refusal these tests want."""
    with pytest.raises(Exception) as caught:
        call()
    return type(caught.value).__name__


def test_feed_objects_are_not_written_through_a_symlinked_folder(gate_home, tmp_path):
    feed = gate_home.home.feed
    root = read_wrapped(gate_home.root_dir / ROOT_KEY, "root", ROOT_PASS)
    outside = tmp_path / "outside"
    outside.mkdir()
    obj = cert(root, key(), machine="other")
    folder = object_path(feed, obj).parent                         # certs/<kid>
    folder.parent.mkdir(parents=True)
    folder.symlink_to(outside, target_is_directory=True)
    assert _refused(lambda: write_object(feed, obj)) == "FeedPathError" and list(outside.iterdir()) == []
    (feed / "advisories").symlink_to(outside, target_is_directory=True)       # a whole top folder
    advisory = adv(root, 1, "quarantine_name", {"name": "x.pdf"}, expires_at=None)
    assert _refused(lambda: write_object(feed, advisory)) == "FeedPathError" and list(outside.iterdir()) == []
    (feed / "retired").write_bytes(b"not a folder")
    assert _refused(lambda: write_retire_list(feed, "ab" * 32, [])) == "FeedPathError"


def test_publish_own_is_not_written_through_a_symlinked_folder(gate_home, tmp_path):
    feed = Feed(gate_home.home, None)
    outside = tmp_path / "outside"
    outside.mkdir()
    (feed.dir / "certs").symlink_to(outside, target_is_directory=True)
    assert _refused(feed.publish_own) == "FeedPathError" and list(outside.iterdir()) == []


def test_the_daily_report_is_not_written_through_a_symlinked_folder(gate_home, tmp_path):
    from tesseract_gate.cli import _write_report
    home = gate_home.home
    outside = tmp_path / "outside"
    outside.mkdir()
    (home.feed / "reports").mkdir()
    (home.feed / "reports" / "laptop").symlink_to(outside, target_is_directory=True)
    assert _refused(lambda: _write_report(home)) == "FeedPathError" and list(outside.iterdir()) == []


def test_feed_push_report_refuses_a_symlinked_folder(fleet, tmp_path, capsys):
    fleet.use(fleet.laptop.root)
    outside = tmp_path / "outside"
    outside.mkdir()
    reports = fleet.laptop.feed / "reports"
    reports.mkdir(exist_ok=True)
    (reports / "laptop").symlink_to(outside, target_is_directory=True)
    capsys.readouterr()
    assert main(["feed", "push", "--report"]) == EXIT_DENIED
    err = capsys.readouterr().err
    assert "reports/laptop" in err and "symbolic link" in err and "Traceback" not in err
    assert list(outside.iterdir()) == []


def test_feed_readers_skip_what_writers_refuse(gate_home, tmp_path):
    from tesseract_gate.advise import _own_chain
    home = gate_home.home
    root = read_wrapped(gate_home.root_dir / ROOT_KEY, "root", ROOT_PASS)
    k = key()
    c = cert(root, k, machine="other")
    certs_elsewhere = tmp_path / "certs-elsewhere"
    (certs_elsewhere / c["kid"]).mkdir(parents=True)
    (certs_elsewhere / c["kid"] / f"{c['serial']}.json").write_bytes(canonical(c))
    (home.feed / "certs").symlink_to(certs_elsewhere, target_is_directory=True)  # a whole top folder
    assert read_objects(home.feed).certs == []
    chain_elsewhere = tmp_path / "chain-elsewhere"
    chain_elsewhere.mkdir()
    (chain_elsewhere / "00000001.json").write_bytes(canonical(adv(k, 1, "quarantine_name", {"name": "x.pdf"})))
    (home.feed / "advisories").mkdir()
    (home.feed / "advisories" / k.public.kid).symlink_to(chain_elsewhere, target_is_directory=True)
    assert read_objects(home.feed).advisories == {}                 # read_objects already skipped this one
    assert _own_chain(home, k.public.kid) == []


@pytest.mark.parametrize("size", [10, 40])                          # under and over a scan limit of 16 bytes
def test_out_to_never_writes_through_a_link_there(gate_home, tmp_path, capsys, size):
    gate_home.home.config_file.write_text("[scan]\nmax_bytes = 16\n")
    f = tmp_path / "notes.txt"
    f.write_bytes(b"n" * size)
    to, elsewhere = tmp_path / "outbox", tmp_path / "elsewhere"
    to.mkdir()
    elsewhere.mkdir()
    (to / "notes.txt").symlink_to(elsewhere / "planted.txt")        # broken: nothing is there yet
    gate_home.scripted.answers = [SIGN_PASS]
    capsys.readouterr()
    assert main(["out", str(f), "--to", str(to)]) == 2
    err = capsys.readouterr().err
    assert f"{to / 'notes.txt'} already exists" in err and "Traceback" not in err
    assert not (elsewhere / "planted.txt").exists() and (to / "notes.txt").is_symlink()
    assert not (to / "notes.txt.gsig").exists()


def test_out_to_still_writes_a_file_over_the_scan_limit(gate_home, tmp_path):
    gate_home.home.config_file.write_text("[scan]\nmax_bytes = 16\n")
    f = tmp_path / "notes.txt"
    f.write_bytes(b"n" * 40)
    to = tmp_path / "outbox"
    to.mkdir()
    gate_home.scripted.answers = [SIGN_PASS]
    with umask(0o022):
        assert main(["out", str(f), "--to", str(to)]) == 0
    sent = to / "notes.txt"
    assert sent.read_bytes() == f.read_bytes() and stat.S_IMODE(sent.stat().st_mode) == 0o644
    assert json.loads((to / "notes.txt.gsig").read_bytes())["subject"]["sha256"] == sha256_hex(b"n" * 40)


@contextmanager
def umask(mask):
    previous = os.umask(mask)
    try:
        yield
    finally:
        os.umask(previous)


@pytest.mark.parametrize("size", [10, 40])                          # under and over a scan limit of 16 bytes
def test_out_to_honours_the_umask(gate_home, tmp_path, size):
    gate_home.home.config_file.write_text("[scan]\nmax_bytes = 16\n")
    f = tmp_path / "notes.txt"
    f.write_bytes(b"n" * size)
    to = tmp_path / "outbox"
    to.mkdir()
    gate_home.scripted.answers = [SIGN_PASS]
    with umask(0o077):
        assert main(["out", str(f), "--to", str(to)]) == 0
    assert stat.S_IMODE((to / "notes.txt").stat().st_mode) == 0o600
    assert stat.S_IMODE((to / "notes.txt.gsig").stat().st_mode) == 0o600


def _signed(gate_home, f, capsys):
    gate_home.scripted.answers = [SIGN_PASS]
    capsys.readouterr()
    assert main(["sign", str(f)]) == 0
    return capsys.readouterr().err


def test_a_signature_is_never_written_through_a_link_at_its_old_temporary_name(gate_home, tmp_path, capsys):
    f = tmp_path / "notes.txt"
    f.write_bytes(b"signed by hand")
    victim = tmp_path / "victim.txt"
    victim.write_bytes(b"keep me")
    trap = tmp_path / "notes.txt.gsig.tmp"
    trap.symlink_to(victim)
    _signed(gate_home, f, capsys)
    gsig = tmp_path / "notes.txt.gsig"
    assert victim.read_bytes() == b"keep me" and trap.is_symlink()
    assert not gsig.is_symlink() and json.loads(gsig.read_bytes())["subject"]["sha256"] == sha256_hex(b"signed by hand")


def test_a_signature_is_never_written_through_a_link_at_any_temporary_name(gate_home, tmp_path, monkeypatch,
                                                                            capsys):
    f = tmp_path / "notes.txt"
    f.write_bytes(b"signed by hand")
    victims = [tmp_path / "victim-1.txt", tmp_path / "victim-2.txt"]
    for victim in victims:
        victim.write_bytes(b"keep me")
    (tmp_path / "notes.txt.gsig.tmp").symlink_to(victims[0])
    guessed = tmp_path / ".guessed.tmp"                              # as if someone guessed the random name
    guessed.symlink_to(victims[1])
    monkeypatch.setattr(newfile, "_temp_name", lambda target: guessed, raising=False)
    err = _signed(gate_home, f, capsys)
    assert all(victim.read_bytes() == b"keep me" for victim in victims)
    assert "cannot write" in err and "kept in the gate's store" in err and not (tmp_path / "notes.txt.gsig").exists()


def test_a_signature_that_cannot_be_put_in_place_leaves_no_temporary_file(gate_home, tmp_path, capsys):
    f = tmp_path / "notes.txt"
    f.write_bytes(b"signed by hand")
    (tmp_path / "notes.txt.gsig").mkdir()                            # the rename onto it fails
    err = _signed(gate_home, f, capsys)
    assert "cannot write" in err and "kept in the gate's store" in err
    assert sorted(p.name for p in tmp_path.iterdir() if p.name.endswith(".tmp")) == []


def test_hook_install_never_writes_through_a_link_at_its_temporary_name(gate_home, tmp_path):
    repo = tmp_path / "work"
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    hooks = repo / ".git" / "hooks"
    hooks.mkdir(exist_ok=True)
    victim = tmp_path / "victim.txt"
    victim.write_bytes(b"keep me")
    os.chmod(victim, 0o600)
    (hooks / "pre-push.tmp").symlink_to(victim)
    assert main(["hook", "install", str(repo)]) == 0
    hook = hooks / "pre-push"
    assert victim.read_bytes() == b"keep me" and stat.S_IMODE(victim.stat().st_mode) == 0o600
    assert not hook.is_symlink() and HOOK_MARK in hook.read_text() and stat.S_IMODE(hook.stat().st_mode) == 0o755
