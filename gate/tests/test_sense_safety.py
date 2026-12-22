import contextlib
import errno
import io
import os
import plistlib
import signal
import stat
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

import pytest
import sense_touch

from tesseract_gate.home import Home
from tesseract_gate.sense import safety
from tesseract_gate.sense.model import LOCATIONS, Identity
from tesseract_gate.sense.organs import executions, startup

TEXT_HOME = Path("/Users/tester")
SECRET = b"GUARDED"
_REAL = sense_touch.REAL
_ident = sense_touch._ident


def _home(tmp_path, name="home"):
    """A stand-in home with a guarded Downloads, a startup root and an ordinary src folder."""
    home = tmp_path / name
    root = home / "Library" / "LaunchAgents"
    root.mkdir(parents=True)
    (home / "Downloads").mkdir()
    (home / "Downloads" / "secret.plist").write_bytes(SECRET)
    (home / "src").mkdir()
    return home, root


def _plain(text):
    """A path the walk gave the kernel, without the /.nofollow spelling it uses on macOS."""
    return text[len("/.nofollow"):] if text.startswith("/.nofollow/") else text


@contextlib.contextmanager
def _within(seconds):
    """Fail, instead of hanging, when the block does not end in time (a walk that lost its hop count)."""
    def alarm(signum, frame):
        pytest.fail(f"did not end within {seconds} s")

    previous = signal.signal(signal.SIGALRM, alarm)
    signal.alarm(seconds)
    try:
        yield
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)


def _refused(reason, fn, *args, **kwargs):
    with pytest.raises(safety.Refused) as e:
        fn(*args, **kwargs)
    assert e.value.reason == reason, e.value.reason
    return e.value


def _spellings(home):
    """Other spellings of the stand-in Downloads/secret.plist (or Downloads itself) the kernel may accept."""
    target = str(home / "Downloads" / "secret.plist")
    st = _REAL["lstat"](target)
    nfd_home = str(home.parent / unicodedata.normalize("NFD", home.name))
    return {
        "nofollow": "/.nofollow" + target,
        "vol": f"/.vol/{st.st_dev}/{st.st_ino}",
        "resolve": "/.resolve/1" + target,
        "ligature_system_volumes_data": "/Sy\ufb06em/Volumes/Data" + target,
        "upper_case": str(home) + "/DOWNLOADS/SECRET.PLIST",
        "nfd_home": nfd_home + "/Downloads/secret.plist",
        "trailing_slash": str(home / "Downloads") + "/",
        "dotdot_into_guarded": str(home / "src") + "/../Downloads/secret.plist",
    }


# --- resolve and the guard --------------------------------------------------------------------------------------

def test_read_inside_a_root(tmp_path):
    home, root = _home(tmp_path)
    (root / "a.plist").write_bytes(b"<plist/>")
    (root / "link.plist").symlink_to("a.plist")
    guard = safety.Guard(home)
    assert guard.read(root / "a.plist", [root]) == b"<plist/>"
    assert guard.read(root / "link.plist", (root,)) == b"<plist/>"


def test_read_refuses_outside_roots(tmp_path):
    home, root = _home(tmp_path)
    (home / "src" / "x").write_bytes(b"x")
    (root / "out").symlink_to(home / "src" / "x")
    guard = safety.Guard(home)
    for path in (home / "src" / "x", root / "out", Path(f"{root}/../../src/x")):
        _refused("outside_roots", guard.read, path, [root])
    _refused("outside_roots", guard.read, home / "src" / "x", [])


def test_read_refuses_a_link_into_a_guarded_folder(tmp_path):
    home = tmp_path / "home"; (home / "Downloads").mkdir(parents=True); root = home / "Library" / "LaunchAgents"; root.mkdir(parents=True)
    (home / "Downloads" / "secret.plist").write_bytes(b"GUARDED"); (root / "a.plist").symlink_to(home / "Downloads" / "secret.plist")
    with pytest.raises(safety.Refused) as e: safety.Guard(home).read(root / "a.plist", [root, home])   # home is a root too: only the guard refuses
    assert e.value.reason == "guarded"


def test_missing_name_then_dotdot_is_refused(tmp_path):
    home, root = _home(tmp_path)
    guard = safety.Guard(home)
    path = Path(f"{root}/nope/../../../Downloads/secret.plist")
    (root / "link").symlink_to(home / "Downloads")
    via_link = Path(f"{root}/nope/../link/secret.plist")
    for p in (path, via_link):
        assert guard.is_guarded(p)
        with pytest.raises(safety.Refused):
            guard.read(p, [root, home, Path("/")])
    _refused("bad_path", guard.resolve, Path(f"{root}/nope/../a.plist"))


def test_a_link_hiding_dotdot_after_a_missing_name_is_refused(tmp_path):
    home, root = _home(tmp_path)
    (root / "x.plist").symlink_to("nope/../../../Downloads/secret.plist")
    (root / "folder").symlink_to(home / "Downloads")
    (root / "y.plist").symlink_to("nope/../folder/secret.plist")
    guard = safety.Guard(home)
    assert guard.is_guarded(root / "x.plist") and guard.is_guarded(root / "y.plist")
    with pytest.raises(safety.Refused):
        guard.read(root / "y.plist", [root, home, Path("/")])
    with pytest.raises(safety.Refused):
        guard.read(root / "x.plist", [root, home, Path("/")])


def test_read_refuses_a_missing_file(tmp_path):
    home, root = _home(tmp_path)
    guard = safety.Guard(home)
    _refused("missing", guard.read, root / "none.plist", [root])
    _refused("missing", guard.resolve, root / "none" / "x", must_exist=True)
    assert guard.resolve(root / "none" / "x") == root / "none" / "x"


KERNEL_SPELLINGS = ("nofollow", "vol", "resolve", "ligature_system_volumes_data", "upper_case", "nfd_home")


@pytest.mark.parametrize("spelling", ["nofollow", "vol", "resolve", "ligature_system_volumes_data", "upper_case", "nfd_home", "trailing_slash", "dotdot_into_guarded"])
def test_alternate_spellings_are_guarded(spelling, tmp_path):
    home, root = _home(tmp_path, unicodedata.normalize("NFC", "jos\u00e9"))
    text = _spellings(home)[spelling]
    guard = safety.Guard(home)
    if sys.platform == "darwin" and spelling in KERNEL_SPELLINGS:      # the spelling is real: it reaches the stand-in
        assert _ident(_REAL["stat"], text) == _ident(_REAL["stat"], home / "Downloads" / "secret.plist")
    assert guard.lexically_guarded(text) or guard.is_guarded(Path(text))
    assert guard.is_guarded(Path(text))
    with pytest.raises(safety.Refused):
        guard.read(Path(text), [Path("/"), home, root])


def test_a_home_reached_through_a_link_guards_both_spellings(tmp_path):
    home, root = _home(tmp_path)
    alias = tmp_path / "alias"
    alias.symlink_to(home)
    for given, path in ((alias, home / "Downloads" / "secret.plist"), (home, alias / "Downloads" / "secret.plist"),
                        (alias, alias / "Downloads" / "secret.plist")):
        guard = safety.Guard(given)
        assert guard.is_guarded(path)
        with pytest.raises(safety.Refused):
            guard.read(path, [Path("/"), home, alias])
    guard = safety.Guard(alias)
    assert guard.lexically_guarded(str(home / "Downloads" / "x")) and guard.lexically_guarded(str(alias / "Music"))
    assert guard.location_class(str(home / "Downloads" / "x")) == "downloads"


def test_nothing_inside_a_guarded_folder_is_touched(tmp_path, monkeypatch):
    home, root = _home(tmp_path, unicodedata.normalize("NFC", "jos\u00e9"))
    (home / "Downloads" / "deeper").mkdir()
    (home / "Downloads" / "deeper" / "x").write_bytes(SECRET)
    (home / "Library" / "Mail").mkdir()
    (home / "Library" / "Mail" / "m").write_bytes(SECRET)
    (root / "link.plist").symlink_to(home / "Downloads" / "secret.plist")
    (root / "chain1").symlink_to(home / "src" / "chain2")
    (home / "src" / "chain2").symlink_to(home / "Downloads" / "deeper" / "x")
    (root / "relative.plist").symlink_to("../Mail/m")
    (root / "folder").symlink_to(home / "Downloads")
    (root / "hidden.plist").symlink_to("nope/../../../Downloads/secret.plist")
    guarded_ids = sense_touch.guarded_ids([home / "Downloads", home / "Library" / "Mail"])

    cases = [home / "Downloads" / "secret.plist", root / "link.plist", root / "chain1", root / "relative.plist",
             root / "folder" / "secret.plist", root / "folder" / "missing", Path(f"{root}/nope/../folder/secret.plist"),
             root / "hidden.plist"] + [Path(text) for text in _spellings(home).values()]
    seen: list[tuple[str, str | None]] = []
    guard = safety.Guard(home)
    sense_touch.record(monkeypatch, seen)
    for path in cases:
        assert guard.is_guarded(path), path
        with pytest.raises(safety.Refused):
            guard.resolve(path)
        with pytest.raises(safety.Refused):
            guard.read(path, [Path("/"), home, root])
        with pytest.raises(safety.Refused):
            guard.listdir(path, [Path("/"), home, root])
    monkeypatch.undo()

    assert any(name == "lstat" and path and path.endswith("chain2") for name, path in seen)   # the recorder saw the walk
    assert sense_touch.touches(seen, guarded_ids) == []


def test_relative_link_targets_resolve_like_the_kernel(tmp_path):
    home, root = _home(tmp_path)
    (home / "src" / "a" / "b").mkdir(parents=True)
    (home / "src" / "a" / "b" / "f").write_bytes(b"f")
    (home / "src" / "up").symlink_to("a/b/../b/./f")
    (home / "src" / "a" / "to_b").symlink_to("b")
    (home / "src" / "dirlink").symlink_to("a/to_b")
    (root / "rel").symlink_to("../../src/up")
    (root / "chain").symlink_to("../LaunchAgents/rel")
    guard = safety.Guard(home)
    for path in (home / "src" / "up", root / "rel", root / "chain", home / "src" / "dirlink" / "f",
                 Path(f"{home}/src/dirlink/../b/f"), Path(f"{home}/src/a/to_b/../to_b/f")):
        assert guard.resolve(path) == Path(os.path.realpath(path)), path


def test_an_lstat_error_other_than_missing_is_refused(tmp_path, monkeypatch):
    home, root = _home(tmp_path)
    (home / "src" / "locked" / "inner").mkdir(parents=True)
    locked = str(home / "src" / "locked")
    calls = []

    def lstat(path, *args, **kwargs):
        calls.append(_plain(os.fsdecode(path)))
        if _plain(os.fsdecode(path)) == locked:
            raise PermissionError(13, "denied")
        return _REAL["lstat"](path, *args, **kwargs)

    guard = safety.Guard(home)
    monkeypatch.setattr(os, "lstat", lstat)
    _refused("bad_path", guard.resolve, home / "src" / "locked" / "inner" / "x")
    assert guard.is_guarded(home / "src" / "locked" / "inner")
    assert calls[-1] == locked and not any(c.startswith(locked + "/") for c in calls)


def test_resolve_never_calls_realpath(tmp_path, monkeypatch):
    home, root = _home(tmp_path)
    (root / "l").symlink_to("../LaunchAgents")

    called = []
    real = os.path.realpath

    def recording(*args, **kwargs):       # records and answers: failing here would break pytest's own reporting
        called.append(args)
        return real(*args, **kwargs)

    guard = safety.Guard(home)
    monkeypatch.setattr(os.path, "realpath", recording)
    assert guard.resolve(root / "nope" / "x") == root / "nope" / "x"
    assert guard.resolve(root / "l" / "l" / "nope") == root / "nope"
    _refused("missing", guard.read, root / "nope", [root])
    monkeypatch.undo()
    assert called == []


def test_a_link_loop_is_refused(tmp_path):
    home, root = _home(tmp_path)
    (root / "a").symlink_to("b")
    (root / "b").symlink_to("a")
    guard = safety.Guard(home)
    with _within(5):
        _refused("loop", guard.resolve, root / "a")
        assert guard.is_guarded(root / "a")


def test_bad_text_is_refused_not_raised(tmp_path):
    home, root = _home(tmp_path)
    guard = safety.Guard(home)
    for text in (f"{root}/a\0b", f"{root}/\ud800", "Library/LaunchAgents/a.plist"):
        assert guard.lexically_guarded(text)
        assert guard.is_guarded(Path(text))
        with pytest.raises(safety.Refused) as e:
            guard.read(Path(text), [root])
        assert e.value.reason in ("bad_path", "guarded")
        assert str(root) not in str(e.value)


def test_guard_keeps_the_home_as_given(tmp_path):
    home, root = _home(tmp_path)
    alias = tmp_path / "alias"
    alias.symlink_to(home)
    guard = safety.Guard(alias)
    assert guard.home_dir == alias
    with pytest.raises(AttributeError):
        guard.home_dir = home


def test_the_touch_oracle_sees_every_spelling(tmp_path, monkeypatch):
    home, root = _home(tmp_path)
    (root / "link").symlink_to(home / "Downloads" / "secret.plist")
    ids = sense_touch.guarded_ids([home / "Downloads"])
    target = home / "Downloads" / "secret.plist"
    st = _REAL["lstat"](target)
    cases = [("lstat", target), ("lstat", home / "Downloads" / "missing"), ("stat", root / "link")]
    if sys.platform == "darwin":
        cases.append(("stat", Path(f"/.vol/{st.st_dev}/{st.st_ino}")))
    for name, path in cases:
        seen: list = []
        sense_touch.record(monkeypatch, seen)
        try:
            getattr(os, name)(path)
        except FileNotFoundError:
            pass
        monkeypatch.undo()
        assert sense_touch.touches(seen, ids) == [(name, str(path))], (name, path)
    seen = []
    sense_touch.record(monkeypatch, seen)
    os.lstat(root / "link")
    monkeypatch.undo()
    assert seen == [("lstat", str(root / "link"))] and sense_touch.touches(seen, ids) == []


def test_guard_rejects_an_empty_or_relative_home():
    for bad in ("", Path(""), Path("home"), "relative/home"):
        with pytest.raises(ValueError):
            safety.Guard(bad)


# --- read and listdir --------------------------------------------------------------------------------------------

@pytest.mark.skipif(not hasattr(os, "O_NOFOLLOW_ANY"), reason="needs O_NOFOLLOW_ANY")
def test_read_refuses_when_a_folder_is_swapped_for_a_link_after_resolving(tmp_path, monkeypatch):
    home, root = _home(tmp_path)
    sub = root / "sub"
    sub.mkdir()
    (sub / "secret.plist").write_bytes(b"ordinary")
    guard = safety.Guard(home)
    ids = sense_touch.guarded_ids([home / "Downloads"])
    seen: list = []
    at_call = sense_touch.record(monkeypatch, seen, ids)
    inner = os.open

    def swapping_open(path, flags, *args, **kwargs):
        if os.fsdecode(path).startswith(str(sub) + "/"):
            sub.rename(root / "sub.old")
            sub.symlink_to(home / "Downloads")
        return inner(path, flags, *args, **kwargs)

    monkeypatch.setattr(os, "open", swapping_open)
    got = None
    with pytest.raises(OSError):
        got = guard.read(sub / "secret.plist", [root])
    monkeypatch.undo()
    assert got is None and at_call == []
    assert any(name == "open" for name, _ in seen)


def test_read_refuses_a_file_replaced_after_resolving(tmp_path, monkeypatch):
    home, root = _home(tmp_path)
    (root / "a.plist").write_bytes(b"checked")
    (root / "other").write_bytes(b"swapped")
    guard = safety.Guard(home)

    def replacing_open(path, flags, *args, **kwargs):
        if os.fsdecode(path) == str(root / "a.plist"):
            os.replace(root / "other", root / "a.plist")
        return _REAL["open"](path, flags, *args, **kwargs)

    monkeypatch.setattr(os, "open", replacing_open)
    _refused("not_regular", guard.read, root / "a.plist", [root])


def test_the_no_follow_flag_is_passed_to_open(tmp_path, monkeypatch):
    home, root = _home(tmp_path)
    (root / "a.plist").write_bytes(b"x")
    (root / "d").mkdir()
    flags_seen = []

    def recording_open(path, flags, *args, **kwargs):
        flags_seen.append(flags)
        return _REAL["open"](path, flags, *args, **kwargs)

    guard = safety.Guard(home)
    monkeypatch.setattr(os, "open", recording_open)
    guard.read(root / "a.plist", [root])
    guard.listdir(root / "d", [root])
    expected = getattr(os, "O_NOFOLLOW_ANY", None) or os.O_NOFOLLOW
    assert len(flags_seen) == 2
    for flags in flags_seen:
        assert flags & expected == expected
        assert flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND) == 0
    assert flags_seen[0] & os.O_NONBLOCK and flags_seen[1] & os.O_DIRECTORY


def test_read_is_bounded_even_when_the_file_grows(tmp_path, monkeypatch):
    home, root = _home(tmp_path)
    (root / "exact").write_bytes(b"x" * safety.MAX_READ)
    (root / "big").write_bytes(b"x" * (3 * safety.MAX_READ))
    guard = safety.Guard(home)
    assert len(guard.read(root / "exact", [root])) == safety.MAX_READ
    real_fstat = os.fstat

    def small_fstat(fd):
        st = list(real_fstat(fd))
        st[stat.ST_SIZE] = 10
        return os.stat_result(st)

    monkeypatch.setattr(os, "fstat", small_fstat)
    _refused("too_large", guard.read, root / "big", [root])


def test_read_never_opens_a_fifo_a_folder_or_a_device(tmp_path, monkeypatch):
    home, root = _home(tmp_path)
    os.mkfifo(root / "fifo")
    (root / "folder").mkdir()
    opened = []

    def recording_open(path, *args, **kwargs):
        opened.append(os.fsdecode(path))
        return _REAL["open"](path, *args, **kwargs)

    def alarm(signum, frame):
        pytest.fail("read blocked")

    guard = safety.Guard(home)
    monkeypatch.setattr(os, "open", recording_open)
    previous = signal.signal(signal.SIGALRM, alarm)
    signal.alarm(5)
    try:
        for path, roots in ((root / "fifo", [root]), (root / "folder", [root]), (Path("/dev/null"), [Path("/dev")])):
            _refused("not_regular", guard.read, path, roots)
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)
    assert opened == []


def test_listdir_lists_an_allowed_folder_sorted(tmp_path):
    home, root = _home(tmp_path)
    for name in ("b.plist", "a.plist", "C.plist"):
        (root / name).write_bytes(b"x")
    (root / "sub").mkdir()
    (home / "src" / "agents").symlink_to(root)
    guard = safety.Guard(home)
    assert guard.listdir(root, [root]) == ["C.plist", "a.plist", "b.plist", "sub"]
    assert guard.listdir(home / "src" / "agents", [root]) == ["C.plist", "a.plist", "b.plist", "sub"]


def test_listdir_refuses_a_guarded_folder_a_link_into_one_and_a_file(tmp_path):
    home, root = _home(tmp_path)
    (root / "into").symlink_to(home / "Downloads")
    (root / "a.plist").write_bytes(b"x")
    guard = safety.Guard(home)
    _refused("guarded", guard.listdir, home / "Downloads", [home, Path("/")])
    _refused("guarded", guard.listdir, root / "into", [root, home])
    _refused("not_a_folder", guard.listdir, root / "a.plist", [root])
    _refused("missing", guard.listdir, root / "none", [root])
    _refused("outside_roots", guard.listdir, home / "src", [root])


def test_roots_given_as_a_string_are_refused(tmp_path):
    home, root = _home(tmp_path)
    (root / "a.plist").write_bytes(b"x")
    guard = safety.Guard(home)
    for roots in (str(root), "/", root):
        _refused("bad_arguments", guard.read, root / "a.plist", roots)
        _refused("bad_arguments", guard.listdir, root, roots)


def test_a_root_that_refuses_is_skipped(tmp_path):
    home, root = _home(tmp_path)
    (root / "a.plist").write_bytes(b"ok")
    guard = safety.Guard(home)
    assert guard.read(root / "a.plist", [home / "Downloads", root]) == b"ok"
    _refused("outside_roots", guard.read, root / "a.plist", [home / "Downloads"])


def test_listdir_refuses_more_names_than_the_limit(tmp_path, monkeypatch):
    home, root = _home(tmp_path)
    monkeypatch.setattr(safety, "MAX_LIST", 3)
    for name in ("a", "b", "c"):
        (root / name).write_bytes(b"x")
    guard = safety.Guard(home)
    assert guard.listdir(root, [root]) == ["a", "b", "c"]
    (root / "d").write_bytes(b"x")
    _refused("too_large", guard.listdir, root, [root])


# --- lists and limits ---------------------------------------------------------------------------------------------

def test_guarded_list_is_pinned(tmp_path):
    assert safety.GUARDED_HOME == ("Desktop", "Documents", "Downloads", "Pictures", "Movies", "Music", ".Trash")
    guard = safety.Guard(TEXT_HOME)
    for name in safety.GUARDED_HOME:
        assert guard.lexically_guarded(f"/Users/tester/{name}") and guard.lexically_guarded(f"/Users/tester/{name}/x")
    for text in ("/Users/tester/Library/Mail/x", "/Users/tester/Library/Application Support/x", "/Users/tester/.Trash/x",
                 "/Users/tester/Library/Containers/x", "/Volumes/X/y", "/Users/other/x", "/Users/other",
                 "/.vol/1/2", "/.nofollow/Users/tester/src", "/.resolve/1/Users/tester/src",
                 "/System/Volumes/Data/.nofollow/x", "/System/Volumes/Data/System/Volumes/Data/Users/tester/Desktop"):
        assert guard.lexically_guarded(text), text
    for text in ("/Users/tester/Library/LaunchAgents/x", "/Users/tester/Library/LaunchAgents", "/Users/tester/Library",
                 "/Users/Shared/x", "/Users/tester/src/x", "/Users/tester/Desktopper", "/Users/tester", "/usr/bin/x",
                 "/Library/LaunchDaemons/x", "/"):
        assert not guard.lexically_guarded(text), text


def test_limits_are_pinned():
    assert (safety.MAX_READ, safety.MAX_HOPS, safety.MAX_LIST, safety.MAX_NAMES) == (1_048_576, 40, 10_000, 128)


# --- text helpers -------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("path,cls", [("/usr/bin/python3", "system"), ("/bin/ls", "system"), ("/sbin/ping", "system"), ("/Library/Apple/x", "system"),
    ("/usr/local/bin/x", "package_store"), ("/opt/homebrew/bin/git", "package_store"), ("/nix/store/x", "package_store"),
    ("/Applications/X.app/Contents/MacOS/X", "applications"), ("HOME/Applications/X.app/x", "applications"),
    ("/private/tmp/x", "temporary"), ("/tmp/x", "temporary"), ("/System/Volumes/Data/private/tmp/x", "temporary"), ("/TMP/x", "temporary"),
    ("/private/var/folders/ab/cd/T/x", "temporary"), ("/private/var/tmp/x", "temporary"), ("HOME/Downloads/x", "downloads"), ("HOME/downloads/x", "downloads"),
    ("HOME/src/x", "user_writable"), ("HOME/Library/Application Support/X/x", "user_writable"), ("/Users/Shared/x", "user_writable"),
    ("/Volumes/Image/x", "volume"), ("/Library/Foo/x", "other"), (None, "unknown"),
    ("relative/x", "unknown"), ("/a\x00b", "unknown"), ("/a\udcffb", "unknown"),
    ("/.nofollow/Users/tester/src/evil.sh", "user_writable"), ("/.resolve/1/Users/tester/src/evil.sh", "user_writable"),
    ("/.vol/16777234/62505083", "unknown"), ("/.nofollow/.resolve/2/System/Volumes/Data/tmp/x", "temporary"),
    ("/.resolve/x/Users/tester/src/x", "unknown"), ("/Users/other/x", "user_writable"), ("/Users/other/Downloads/x", "user_writable"),
    ("/Library/Caches/x", "temporary"), ("/Library/Caches", "temporary"), ("HOME/Library/Caches/x", "user_writable"),
    ("/" + "a/" * 600 + "x", "unknown")])
def test_location_class(path, cls, tmp_path, monkeypatch):
    guard = safety.Guard(TEXT_HOME)
    if path is not None:
        path = path.replace("HOME", str(TEXT_HOME))
    seen: list = []
    sense_touch.record(monkeypatch, seen)
    got = guard.location_class(path)
    monkeypatch.undo()
    assert got == cls and cls in LOCATIONS
    assert seen == []


def test_location_class_folds_case_and_normal_form():
    home = Path("/Users/" + unicodedata.normalize("NFC", "jos\u00e9"))
    guard = safety.Guard(home)
    nfd = "/users/" + unicodedata.normalize("NFD", "JOS\u00c9") + "/DOWNLOADS/x"
    assert guard.location_class(nfd) == "downloads"
    assert guard.location_class("/Sy\ufb06em/Volumes/Data/Users/Shared/x") == "user_writable"


def test_canonical_hint_and_join_key():
    assert safety.canonical_hint("/tmp/a/../x") == "/private/tmp/x" and safety.canonical_hint("/var/x") == "/private/var/x" and safety.canonical_hint("/etc/x") == "/private/etc/x"
    assert safety.canonical_hint("/System/Volumes/Data/Users/A/x") == "/Users/A/x"            # the rest keeps its spelling
    assert safety.canonical_hint("/Sy\ufb06em/Volumes/Data/Users/a/x") == "/Users/a/x"       # a ligature spelling is not mis-sliced
    assert safety.join_key("/BIN/Sleep") == safety.join_key("/bin/sleep")


def test_norm_matches_what_apfs_treats_as_one_name():
    assert safety.norm("Jos\u00e9") == safety.norm("jose\u0301") == safety.norm("JOSE\u0301")
    assert safety.norm("Sy\ufb06em") == safety.norm("SYSTEM")
    assert safety.norm("\u01f0\u0323x") == safety.norm("J\u0323\u030cx")     # NFC then casefold misses this pair
    assert safety.canonical_hint("/System/Volumes/Data/System/Volumes/Data/tmp/./x/") == "/private/tmp/x"


# --- the cell's folder and the runner -----------------------------------------------------------------------------

def test_cell_folder_is_private_and_refuses_a_link_or_file(tmp_path):
    home = Home(tmp_path / "gatehome")
    folder = safety.cell_folder(home)
    assert folder == home.root / "sense"
    assert (folder.stat().st_mode & 0o777, home.root.stat().st_mode & 0o777) == (0o700, 0o700)
    os.chmod(folder, 0o755)
    assert safety.cell_folder(home) == folder and folder.stat().st_mode & 0o777 == 0o700
    for make in (lambda p: p.symlink_to(tmp_path), lambda p: p.write_bytes(b"x")):
        other = Home(tmp_path / f"h{len(list(tmp_path.iterdir()))}")
        other.root.mkdir(mode=0o700)
        make(other.root / "sense")
        _refused("not_a_folder", safety.cell_folder, other)


def test_run_tool_refuses_before_starting(monkeypatch):               # subprocess.run replaced by a function that fails the test
    monkeypatch.setattr(safety.subprocess, "run", lambda *a, **k: pytest.fail("started"))
    for name, args in (("sudo", ["x"]), ("launchctl", ["kickstart", "gui/501/local.tesseract-gate.sense"]), ("launchctl", ["bootout", "system/local.tesseract-gate.sense"]),
                       ("launchctl", ["bootout", "gui/501/com.other.agent"]), ("launchctl", ["bootstrap", "gui/501", "/tmp/other.plist"]),
                       ("launchctl", ["print", "gui/501/local.tesseract-gate.sense", "extra"]), ("lsof", "-nP")):
        with pytest.raises(safety.Refused): safety.run_tool(name, args)
    for name, args, reason in (("sudo", ["x"], "unknown_tool"), ("/usr/sbin/lsof", [], "unknown_tool"),
                               ("lsof", "-nP", "bad_arguments"), ("lsof", [b"-n"], "bad_arguments"),
                               ("launchctl", ["print", "gui/x/local.tesseract-gate.sense"], "bad_arguments"),
                               ("launchctl", ["print", "gui/501/local.tesseract-gate.sense2"], "bad_arguments"),
                               ("launchctl", ["bootstrap", "gui/501", "/Users/a/Library/LaunchAgents/local.tesseract-gate.sense.plist.x"], "bad_arguments"),
                               ("launchctl", ["bootstrap", "gui/501/x", "/Users/a/Library/LaunchAgents/local.tesseract-gate.sense.plist"], "bad_arguments"),
                               ("launchctl", [], "bad_arguments")):
        _refused(reason, safety.run_tool, name, args)


def test_run_tool_allows_the_three_launchctl_shapes(monkeypatch):
    calls = []

    def fake_run(argv, **kwargs):
        calls.append((argv, kwargs))
        return subprocess.CompletedProcess(argv, 0, b"out", None)

    monkeypatch.setattr(safety.subprocess, "run", fake_run)
    plist = "/Users/a/Library/LaunchAgents/local.tesseract-gate.sense.plist"
    assert safety.AGENT_LABEL == "local.tesseract-gate.sense"
    for args in (["bootstrap", "gui/501", plist], ("bootout", "gui/501/local.tesseract-gate.sense"),
                 ["print", "gui/501/local.tesseract-gate.sense"]):
        assert safety.run_tool("launchctl", args) == (0, b"out")
    assert safety.run_tool("last", [], env={"LC_ALL": "C"}, timeout=5) == (0, b"out")
    assert [argv[0] for argv, _ in calls] == ["/bin/launchctl"] * 3 + ["/usr/bin/last"]
    assert calls[0][0] == ["/bin/launchctl", "bootstrap", "gui/501", plist]
    for _, kwargs in calls:
        assert kwargs["check"] is False and kwargs.get("shell", False) is False
    assert calls[3][1]["env"] == {"LC_ALL": "C"} and calls[3][1]["timeout"] == 5


def test_run_tool_reports_a_timeout_and_a_missing_tool_as_failure(monkeypatch):
    def timeout(argv, **kwargs):
        raise subprocess.TimeoutExpired(argv, kwargs.get("timeout"))

    monkeypatch.setattr(safety.subprocess, "run", timeout)
    assert safety.run_tool("lsof", ["-n"]) == (-1, b"")

    def missing(argv, **kwargs):
        raise FileNotFoundError(argv[0])

    monkeypatch.setattr(safety.subprocess, "run", missing)
    assert safety.run_tool("lsof", ["-n"]) == (-1, b"")


def test_refusal_text_holds_no_path(tmp_path):
    home, root = _home(tmp_path)
    guard = safety.Guard(home)
    for path in (home / "Downloads" / "secret.plist", root / "none", home / "src"):
        with pytest.raises(safety.Refused) as e:
            guard.read(path, [root])
        assert str(tmp_path) not in str(e.value) and e.value.reason in safety.REASONS



# --- fix round 2 ----------------------------------------------------------------------------------------------------

needs_nofollow = pytest.mark.skipif(sys.platform != "darwin", reason="the kernel's /.nofollow spelling is macOS only")


@needs_nofollow
def test_a_folder_swapped_during_the_walk_is_refused(tmp_path, monkeypatch):
    home, root = _home(tmp_path)
    sub = root / "sub"
    sub.mkdir()
    (sub / "secret.plist").write_bytes(b"ordinary")
    (home / "Downloads" / "inner").symlink_to("secret.plist")
    ids = sense_touch.guarded_ids([home / "Downloads"])
    for target in ("secret.plist", "inner"):
        if sub.is_symlink():
            sub.unlink()
            (root / "sub.old").rename(sub)
        guard = safety.Guard(home)
        seen: list = []
        at_call = sense_touch.record(monkeypatch, seen, ids)
        inner_lstat = os.lstat

        def swapping_lstat(path, *args, _target=target, **kwargs):
            if _plain(os.fsdecode(path)) == str(sub / _target) and not sub.is_symlink():
                sub.rename(root / "sub.old")
                sub.symlink_to(home / "Downloads")
            return inner_lstat(path, *args, **kwargs)

        monkeypatch.setattr(os, "lstat", swapping_lstat)
        _refused("bad_path", guard.resolve, sub / target)
        monkeypatch.undo()
        assert at_call == [], at_call
        assert any(_plain(p or "") == str(sub / target) for _, p in seen)
        assert guard.is_guarded(sub / target)


def test_off_macos_the_walk_uses_plain_paths(tmp_path, monkeypatch):
    home, root = _home(tmp_path)
    (root / "a.plist").write_bytes(b"x")
    monkeypatch.setattr(safety, "_nofollow_works", lambda: False)
    guard = safety.Guard(home)
    seen: list = []
    sense_touch.record(monkeypatch, seen)
    assert guard.read(root / "a.plist", [root]) == b"x"
    monkeypatch.undo()
    assert seen and not any((p or "").startswith("/.") for _, p in seen)


@needs_nofollow
def test_on_macos_the_walk_asks_through_nofollow(tmp_path, monkeypatch):
    home, root = _home(tmp_path)
    (root / "l.plist").symlink_to("a.plist")
    (root / "a.plist").write_bytes(b"x")
    guard = safety.Guard(home)
    seen: list = []
    sense_touch.record(monkeypatch, seen)
    assert guard.read(root / "l.plist", [root]) == b"x"
    monkeypatch.undo()
    walked = [p for name, p in seen if name in ("lstat", "readlink")]
    assert walked and all(p.startswith("/.nofollow/") for p in walked)
    assert ("readlink", "/.nofollow" + str(root / "l.plist")) in seen


def test_text_longer_than_a_path_is_refused_before_any_work(tmp_path, monkeypatch):
    assert safety.MAX_PATH == 1024
    home, root = _home(tmp_path)
    guard = safety.Guard(home)
    long_text = "/nonexistent" + "/a" * 32_768
    edge = "/" + "a" * (safety.MAX_PATH - 2)          # 1,023 bytes: the most the kernel takes
    at_bound = "/" + "a" * (safety.MAX_PATH - 1)      # 1,024 bytes: refused
    wide = "/" + "é" * 600                      # 1201 bytes, 601 characters
    seen: list = []
    sense_touch.record(monkeypatch, seen)
    started = time.monotonic()
    for text in (long_text, wide):
        assert guard.lexically_guarded(text) and guard.is_guarded(Path(text))
        _refused("bad_path", guard.resolve, Path(text))
        assert guard.location_class(text) == "unknown"
        assert safety.canonical_hint(text) == text and safety.join_key(text) == text
        with pytest.raises(safety.Refused):
            guard.read(Path(text), [Path("/")])
    elapsed = time.monotonic() - started
    monkeypatch.undo()
    assert seen == [] and elapsed < 1.0
    assert not guard.lexically_guarded(edge) and guard.location_class(edge) == "other"
    assert guard.lexically_guarded(at_bound) and guard.location_class(at_bound) == "unknown"
    wide_bound = "/" + "\u00e9" * 511 + "a"                # 1,024 bytes in 513 characters
    assert guard.lexically_guarded(wide_bound) and guard.location_class(wide_bound) == "unknown"
    _refused("bad_path", guard.resolve, Path(at_bound))
    assert safety.canonical_hint(at_bound) == at_bound
    assert safety.canonical_hint("/tmp/" + "b" * 1100) == "/tmp/" + "b" * 1100


def test_the_kernel_spellings_join_and_stay_refused(tmp_path):
    assert safety.join_key("/.nofollow/bin/sleep") == safety.join_key("/bin/sleep")
    assert safety.join_key("/.resolve/1/bin/sleep") == safety.join_key("/BIN/sleep")
    assert safety.canonical_hint("/.nofollow/.resolve/12/System/Volumes/Data/tmp/x") == "/private/tmp/x"
    assert safety.canonical_hint("/.resolve/x/y") == "/.resolve/x/y"
    assert safety.canonical_hint("/.vol/1/2") == "/.vol/1/2"
    guard = safety.Guard(TEXT_HOME)
    for text in ("/.nofollow/bin/sleep", "/.resolve/1/bin/sleep", "/.vol/1/2", "/System/Volumes/Data/.resolve/1/bin"):
        assert guard.lexically_guarded(text), text
        _refused("guarded", guard.resolve, Path(text))


def test_guard_answers_safely_for_what_is_not_a_path(tmp_path):
    for bad in (None, 5, b"/Users/tester", ["/Users/tester"]):
        with pytest.raises(ValueError):
            safety.Guard(bad)
    home, root = _home(tmp_path)
    (root / "a.plist").write_bytes(b"ok")
    guard = safety.Guard(home)
    for bad in (None, 5, 1.5, b"/x"):
        assert guard.is_guarded(bad) and guard.lexically_guarded(bad)
        _refused("bad_path", guard.resolve, bad)
        assert guard.location_class(bad) == "unknown"
    assert guard.read(root / "a.plist", [None, 5, root]) == b"ok"
    _refused("outside_roots", guard.read, root / "a.plist", [None, 5])


def test_a_home_that_cannot_be_walked_is_refused(tmp_path):
    (tmp_path / "a").symlink_to("b")
    (tmp_path / "b").symlink_to("a")
    with _within(5), pytest.raises(ValueError):
        safety.Guard(tmp_path / "a" / "home")
    assert safety.Guard(tmp_path / "missing" / "home").home_dir == tmp_path / "missing" / "home"


def test_a_home_below_a_users_folder_guards_the_rest_of_it():
    guard = safety.Guard(Path("/Users/tester/standin/home"))
    for text in ("/Users/tester/Documents/x", "/Users/tester/x", "/Users/tester/standin/other", "/Users/bob/x",
                 "/Users/tester/standin/home/Desktop/x"):
        assert guard.lexically_guarded(text), text
    for text in ("/Users/tester/standin/home/src/x", "/Users/tester/standin/home", "/Users/tester/standin",
                 "/Users/tester", "/Users/Shared/x"):
        assert not guard.lexically_guarded(text), text
    assert safety.Guard(TEXT_HOME).lexically_guarded("/Users/tester/standin/x") is False


def test_a_home_outside_users_guards_every_users_folder(tmp_path):
    home, root = _home(tmp_path)
    guard = safety.Guard(home)
    for text in ("/Users/anyone/x", "/Users/tester/src", "/users/BOB", "/System/Volumes/Data/Users/x/y"):
        assert guard.lexically_guarded(text), text
    assert not guard.lexically_guarded("/Users/Shared/x")


@pytest.mark.parametrize("tail", ["/", "/.", "/..", "/x", "/../a.plist", "/./"])
def test_after_a_regular_file_the_walk_answers_like_the_kernel(tail, tmp_path):
    home, root = _home(tmp_path)
    (root / "a.plist").write_bytes(b"x")
    (root / "slash").symlink_to("a.plist/")
    guard = safety.Guard(home)
    text = str(root / "a.plist") + tail
    with pytest.raises(OSError):
        os.stat(text)
    _refused("bad_path", guard.resolve, text)          # text, not Path: Path drops a trailing "/" and "/."
    assert guard.is_guarded(text)
    with pytest.raises(safety.Refused):
        guard.read(text, [root])
    _refused("bad_path", guard.resolve, root / "slash")
    assert guard.resolve(str(root) + "/") == root and guard.resolve(str(root) + "/./") == root


def test_cell_folder_narrows_through_a_descriptor(tmp_path, monkeypatch):
    home = Home(tmp_path / "gatehome")
    folder = safety.cell_folder(home)
    os.chmod(folder, 0o755)
    outside = tmp_path / "outside"
    outside.mkdir(mode=0o755)
    os.chmod(outside, 0o755)
    by_path = []
    real_chmod = os.chmod
    monkeypatch.setattr(os, "chmod", lambda p, *a, **k: (by_path.append(p), real_chmod(p, *a, **k)))
    assert safety.cell_folder(home) == folder and folder.stat().st_mode & 0o777 == 0o700
    folder.rmdir()
    folder.symlink_to(outside)
    _refused("not_a_folder", safety.cell_folder, home)
    monkeypatch.undo()
    assert by_path == [] and outside.stat().st_mode & 0o777 == 0o755


def test_run_tool_refuses_a_name_or_env_that_is_not_text(monkeypatch):
    monkeypatch.setattr(safety.subprocess, "run", lambda *a, **k: pytest.fail("started"))
    for name in (["lsof"], None, 5, b"lsof"):
        _refused("unknown_tool", safety.run_tool, name, [])
    for env in ({"LC_ALL": 1}, {1: "C"}, {"LC_ALL": b"C"}, ["LC_ALL=C"], "LC_ALL=C"):
        _refused("bad_arguments", safety.run_tool, "last", [], env=env)


def test_listdir_lists_through_the_descriptor(tmp_path, monkeypatch):
    home, root = _home(tmp_path)
    (root / "a").write_bytes(b"x")
    guard = safety.Guard(home)
    args = []
    for name in ("scandir", "listdir"):
        real = getattr(os, name)
        monkeypatch.setattr(os, name, lambda p=".", _real=real, _name=name: (args.append((_name, p)), _real(p))[1])
    assert guard.listdir(root, [root]) == ["a"]
    monkeypatch.undo()
    assert args and all(isinstance(p, int) for _, p in args)


def test_after_a_missing_name_each_prefix_is_still_checked():
    guard = safety.Guard(TEXT_HOME)
    for text in ("/Users/tester/Desktop/x", "/Users/tester/nope/../Documents", "/Users/tester/nope/Desktop/../x"):
        with pytest.raises(safety.Refused):
            guard.resolve(Path(text))
    _refused("guarded", guard.resolve, Path("/Users/tester/Desktop/x"))
    _refused("guarded", guard.resolve, Path("/Users/tester/Library/Mail/x"))


def test_read_and_listdir_stop_at_a_missing_name(tmp_path, monkeypatch):
    home, root = _home(tmp_path)
    guard = safety.Guard(home)
    seen: list = []
    sense_touch.record(monkeypatch, seen)
    _refused("missing", guard.read, root / "nope" / "x", [root])
    _refused("missing", guard.listdir, root / "nope" / "x", [root])
    monkeypatch.undo()
    assert not any(_plain(p or "").startswith(str(root / "nope") + "/") for _, p in seen), seen


def test_roots_given_as_a_link_or_another_spelling_work(tmp_path):
    home, root = _home(tmp_path)
    (root / "a.plist").write_bytes(b"ok")
    alias = tmp_path / "agents"
    alias.symlink_to(root)
    guard = safety.Guard(home)
    assert guard.read(root / "a.plist", [alias]) == b"ok"
    assert guard.read(alias / "a.plist", [root]) == b"ok"
    assert guard.listdir(root, [alias]) == ["a.plist"]
    if str(root).startswith("/private/"):                # macOS: /var and /tmp are links into /private
        spelled = Path(str(root)[len("/private"):])
        assert guard.read(root / "a.plist", [spelled]) == b"ok"
        assert guard.read(spelled / "a.plist", [root]) == b"ok"


def test_the_hop_limit_is_exact(tmp_path):
    home, root = _home(tmp_path)
    (root / "f").write_bytes(b"x")
    previous = "f"
    for i in range(safety.MAX_HOPS + 1):
        (root / f"l{i}").symlink_to(previous)
        previous = f"l{i}"
    guard = safety.Guard(home)
    assert guard.resolve(root / f"l{safety.MAX_HOPS - 1}") == root / "f"      # 40 links
    _refused("loop", guard.resolve, root / f"l{safety.MAX_HOPS}")              # 41 links


def test_a_link_loop_ends_under_an_alarm(tmp_path):
    home, root = _home(tmp_path)
    (root / "a").symlink_to("b")
    (root / "b").symlink_to("a")
    guard = safety.Guard(home)
    with _within(5):
        _refused("loop", guard.resolve, root / "a")


def test_is_guarded_is_false_for_ordinary_places(tmp_path):
    home, root = _home(tmp_path)
    (root / "a.plist").write_bytes(b"x")
    guard = safety.Guard(home)
    for path in (root, root / "a.plist", home / "src", home / "src" / "missing", home, Path("/usr/bin")):
        assert guard.is_guarded(path) is False, path


def test_read_closes_its_descriptor_on_every_way_out(tmp_path, monkeypatch):
    home, root = _home(tmp_path)
    (root / "a.plist").write_bytes(b"x")
    (root / "big").write_bytes(b"x" * (safety.MAX_READ + 1))
    (root / "other").write_bytes(b"y")
    guard = safety.Guard(home)
    opened, closed = [], []
    real_open, real_close = os.open, os.close
    monkeypatch.setattr(os, "open", lambda *a, **k: opened.append(real_open(*a, **k)) or opened[-1])
    monkeypatch.setattr(os, "close", lambda fd: (closed.append(fd), real_close(fd))[1])
    assert guard.read(root / "a.plist", [root]) == b"x"
    _refused("too_large", guard.read, root / "big", [root])
    a, late, recording_open = root / "a.plist", root / "late", os.open
    monkeypatch.setattr(os, "open", lambda *args, **k: (os.link(a, late), recording_open(*args, **k))[1])
    _refused("link", guard.read, a, [root], exact=True)      # a second name made just before the open
    monkeypatch.setattr(os, "open", recording_open)
    os.unlink(late)
    real_fstat = os.fstat
    monkeypatch.setattr(os, "fstat", lambda fd: os.stat(root / "other"))
    _refused("not_regular", guard.read, root / "a.plist", [root])
    monkeypatch.setattr(os, "fstat", real_fstat)
    monkeypatch.setattr(os, "read", lambda *a: (_ for _ in ()).throw(OSError(5, "io")))
    with pytest.raises(OSError):
        guard.read(root / "a.plist", [root])
    monkeypatch.undo()
    assert len(opened) == 5 and sorted(opened) == sorted(closed)


def test_tools_start_from_their_absolute_paths_with_the_default_timeout(monkeypatch):
    calls = []
    monkeypatch.setattr(safety.subprocess, "run",
                        lambda argv, **k: (calls.append((argv, k)), subprocess.CompletedProcess(argv, 0, b"", None))[1])
    safety.run_tool("lsof", ["-n"])
    safety.run_tool("last", [])
    safety.run_tool("launchctl", ["print", "gui/501/local.tesseract-gate.sense"])
    assert [argv[0] for argv, _ in calls] == ["/usr/sbin/lsof", "/usr/bin/last", "/bin/launchctl"]
    assert all(k["timeout"] == 20 for _, k in calls)
    assert safety.TOOLS == {"lsof": "/usr/sbin/lsof", "last": "/usr/bin/last", "launchctl": "/bin/launchctl"}
    for reason in safety.REASONS:
        assert safety.Refused(reason).reason == reason
    for bad in ("Guarded", "nope", "", None):
        with pytest.raises(ValueError):
            safety.Refused(bad)


def test_small_rules_are_pinned(tmp_path, monkeypatch):
    assert safety.join_key("/Users/José/X") == safety.join_key("/users/josé/x")
    assert safety.join_key("/Users/Straße") == safety.join_key("/users/STRASSE")
    guard = safety.Guard(TEXT_HOME)
    assert guard.lexically_guarded("/Users/tester/Library/LaunchAgentsX/y")
    assert guard.lexically_guarded("/Users/tester/Library/LaunchAgentsX")
    assert not guard.lexically_guarded("/Users/tester/Library/LaunchAgents/y")
    monkeypatch.setattr(safety.subprocess, "run", lambda *a, **k: pytest.fail("started"))
    _refused("bad_arguments", safety.run_tool, "launchctl",
             ["bootstrap", "gui/501", "Users/a/Library/LaunchAgents/local.tesseract-gate.sense.plist"])
    monkeypatch.undo()
    home, root = _home(tmp_path)
    (root / "l").symlink_to("a.plist")
    guard = safety.Guard(home)
    real_lstat, real_readlink = os.lstat, os.readlink

    def enotdir(path, *a, **k):
        if _plain(os.fsdecode(path)) == str(home / "src"):
            raise NotADirectoryError(20, "not a directory")
        return real_lstat(path, *a, **k)

    monkeypatch.setattr(os, "lstat", enotdir)
    _refused("bad_path", guard.resolve, home / "src" / "x")
    monkeypatch.setattr(os, "lstat", real_lstat)
    monkeypatch.setattr(os, "readlink", lambda p, *a, **k: "" if _plain(os.fsdecode(p)) == str(root / "l") else real_readlink(p, *a, **k))
    _refused("bad_path", guard.resolve, root / "l")


def test_the_recorder_sees_builtin_open_and_access(tmp_path, monkeypatch):
    home, root = _home(tmp_path)
    ids = sense_touch.guarded_ids([home / "Downloads"])
    target = home / "Downloads" / "secret.plist"
    for name, call in (("builtins.open", lambda: open(target, "rb").close()), ("io.open", lambda: io.open(target, "rb").close()),
                       ("io.open", lambda: target.read_bytes()), ("access", lambda: os.access(target, os.R_OK))):
        seen: list = []
        sense_touch.record(monkeypatch, seen)
        call()
        monkeypatch.undo()
        assert (name, str(target)) in seen, (name, seen)
        assert sense_touch.touches(seen, ids), name


def test_the_recorder_judges_at_the_moment_of_the_call(tmp_path, monkeypatch):
    home, root = _home(tmp_path)
    sub = root / "sub"
    sub.mkdir()
    (sub / "secret.plist").write_bytes(b"ordinary")
    (root / "into").symlink_to(home / "Downloads" / "secret.plist")
    ids = sense_touch.guarded_ids([home / "Downloads"])
    seen: list = []
    at_call = sense_touch.record(monkeypatch, seen, ids)
    os.lstat(sub / "secret.plist")                        # not a touch at the time
    sub.rename(root / "sub.old")
    sub.symlink_to(home / "Downloads")
    os.stat(sub / "secret.plist")                         # a touch at the time
    with pytest.raises(OSError):
        os.open(root / "into", os.O_RDONLY | os.O_NOFOLLOW)       # ELOOP: refused by the kernel, not a touch
    sub.unlink()
    (root / "sub.old").rename(sub)
    monkeypatch.undo()
    assert at_call == [("stat", str(sub / "secret.plist"))]
    # judged afterwards, the swap is gone and the refused open looks like a touch: why call-time judging exists
    assert sense_touch.touches(seen, ids) == [("open", str(root / "into"))]



# --- fix round 3 ----------------------------------------------------------------------------------------------------

@needs_nofollow
def test_the_final_lstat_of_a_walk_cannot_be_redirected(tmp_path, monkeypatch):
    home, root = _home(tmp_path)
    (root / "a" / "sub" / "inner").mkdir(parents=True)
    (home / "Downloads" / "sub" / "inner").mkdir(parents=True)          # what the swapped `a` would lead into
    ids = sense_touch.guarded_ids([home / "Downloads"])
    guard = safety.Guard(home)
    seen: list = []
    at_call = sense_touch.record(monkeypatch, seen, ids)
    inner_lstat = os.lstat
    asked = []

    def swapping_lstat(path, *args, **kwargs):
        if _plain(os.fsdecode(path)) == str(root / "a" / "sub"):
            asked.append(path)
            if len(asked) == 2 and not (root / "a").is_symlink():       # the final lstat, after the walk's own
                (root / "a").rename(root / "a.old")
                (root / "a").symlink_to(home / "Downloads")
        return inner_lstat(path, *args, **kwargs)

    monkeypatch.setattr(os, "lstat", swapping_lstat)
    with pytest.raises(safety.Refused) as e:
        guard.listdir(Path(f"{root}/a/sub/inner/.."), [root])
    monkeypatch.undo()
    assert len(asked) == 2 and e.value.reason == "bad_path"
    assert at_call == [], at_call


def test_canonical_hint_drops_the_kernel_prefix_before_folding():
    assert safety.canonical_hint("/.resolve/1/../bin/sleep") == "/bin/sleep"
    assert safety.join_key("/.resolve/1/../bin/sleep") == safety.join_key("/bin/sleep")
    assert safety.canonical_hint("/.nofollow/../bin/sleep") == "/bin/sleep"
    assert safety.canonical_hint("/System/Volumes/Data/../x") == "/System/Volumes/x"


def test_the_recorder_keeps_a_refused_call_that_looked_inside(tmp_path, monkeypatch):
    home, root = _home(tmp_path)
    downloads = home / "Downloads"
    (downloads / "alink").symlink_to("secret.plist")
    (downloads / "dir").mkdir()
    (downloads / "dirlink").symlink_to("dir")
    (downloads / "loop").symlink_to("loop")
    ids = sense_touch.guarded_ids([downloads])
    calls = [lambda: os.open(downloads / "alink", os.O_RDONLY | os.O_NOFOLLOW), lambda: os.stat(downloads / "loop")]
    if sys.platform == "darwin":
        calls.append(lambda: os.lstat("/.nofollow" + str(downloads / "dirlink" / "x")))
    for call in calls:
        seen: list = []
        at_call = sense_touch.record(monkeypatch, seen, ids)
        with pytest.raises(OSError) as e:
            call()
        monkeypatch.undo()
        assert e.value.errno == errno.ELOOP
        assert at_call == seen, (at_call, seen)


def test_the_recorder_keeps_other_failures_and_follows_final_links(tmp_path, monkeypatch):
    home, root = _home(tmp_path)
    (root / "into").symlink_to(home / "Downloads" / "secret.plist")
    ids = sense_touch.guarded_ids([home / "Downloads"])
    seen: list = []
    at_call = sense_touch.record(monkeypatch, seen, ids)
    with pytest.raises(FileNotFoundError):
        os.lstat(home / "Downloads" / "missing")                         # fails, still looked inside
    monkeypatch.undo()
    assert at_call == [("lstat", str(home / "Downloads" / "missing"))]
    link = root / "into"
    for name, call in (("builtins.open", lambda: open(link, "rb").close()), ("io.open", lambda: io.open(link, "rb").close()),
                       ("access", lambda: os.access(link, os.R_OK))):
        seen = []
        at_call = sense_touch.record(monkeypatch, seen, ids)
        call()
        monkeypatch.undo()
        assert at_call == [(name, str(link))], name                      # a final link is followed
        assert sense_touch.touches(seen, ids) == [(name, str(link))], name
    seen = []
    sense_touch.record(monkeypatch, seen, ids)
    os.lstat(link)
    monkeypatch.undo()
    assert sense_touch.touches(seen, ids) == []                          # lstat does not follow it


@pytest.mark.parametrize("mode", [0o300, 0o000])
def test_cell_folder_repairs_a_folder_it_cannot_read(mode, tmp_path, monkeypatch):
    home = Home(tmp_path / "gatehome")
    folder = safety.cell_folder(home)
    os.chmod(folder, mode)
    try:
        assert safety.cell_folder(home) == folder
    finally:
        if folder.stat().st_mode & 0o777 != 0o700:
            os.chmod(folder, 0o700)
    assert folder.stat().st_mode & 0o777 == 0o700


def test_cell_folder_works_under_any_umask(tmp_path):
    for mask in (0o477, 0o777, 0o022):
        home = Home(tmp_path / f"gatehome{mask:o}")
        previous = os.umask(mask)
        try:
            folder = safety.cell_folder(home)
        finally:
            os.umask(previous)
            for p in (home.root, home.root / "sense"):
                if p.exists() and p.stat().st_mode & 0o700 != 0o700:
                    os.chmod(p, 0o700)
        assert (home.root.stat().st_mode & 0o777, folder.stat().st_mode & 0o777) == (0o700, 0o700), oct(mask)


def test_cell_folder_does_not_follow_a_link_to_an_unreadable_folder(tmp_path, monkeypatch):
    home = Home(tmp_path / "gatehome")
    home.root.mkdir(mode=0o700)
    outside = tmp_path / "outside"
    outside.mkdir()
    os.chmod(outside, 0o300)
    (home.root / "sense").symlink_to(outside)
    try:
        with pytest.raises(safety.Refused) as e:
            safety.cell_folder(home)
        assert e.value.reason == "not_a_folder"
        assert outside.stat().st_mode & 0o777 == 0o300
    finally:
        os.chmod(outside, 0o700)


def test_a_prefix_that_grows_too_long_during_the_walk_is_bad_path(tmp_path):
    home, root = _home(tmp_path)
    long_target = "/nonexistent" + ("/" + "m" * 200) * 5                    # 1,017 bytes in six names
    (root / "LONG").symlink_to(long_target)
    guard = safety.Guard(home)
    assert guard.resolve(root / "LONG" / "b" / "c" / "d") == Path(long_target) / "b" / "c" / "d"      # 1,023 bytes
    _refused("bad_path", guard.resolve, root / "LONG" / "b" / "c" / "d" / "e")


def test_listdir_closes_its_descriptor_on_every_way_out(tmp_path, monkeypatch):
    home, root = _home(tmp_path)
    (root / "d").mkdir()
    for name in ("a", "b"):
        (root / "d" / name).write_bytes(b"x")
    (root / "other").mkdir()
    guard = safety.Guard(home)
    opened, closed = [], []
    real_open, real_close = os.open, os.close
    monkeypatch.setattr(os, "open", lambda *a, **k: opened.append(real_open(*a, **k)) or opened[-1])
    monkeypatch.setattr(os, "close", lambda fd: (closed.append(fd), real_close(fd))[1])
    assert guard.listdir(root / "d", [root]) == ["a", "b"]
    monkeypatch.setattr(safety, "MAX_LIST", 1)
    _refused("too_large", guard.listdir, root / "d", [root])
    monkeypatch.setattr(safety, "MAX_LIST", 10_000)
    real_fstat = os.fstat
    monkeypatch.setattr(os, "fstat", lambda fd: os.stat(root / "other"))
    _refused("not_a_folder", guard.listdir, root / "d", [root])
    monkeypatch.setattr(os, "fstat", real_fstat)
    monkeypatch.setattr(os, "scandir", lambda *a: (_ for _ in ()).throw(OSError(5, "io")))
    with pytest.raises(OSError):
        guard.listdir(root / "d", [root])
    monkeypatch.undo()
    assert len(opened) == 4 and sorted(opened) == sorted(closed)


# --- exact: follow no link below the root ----------------------------------------------------------------------------

def _exact_tree(tmp_path):
    home, root = _home(tmp_path)
    (root / "a.plist").write_bytes(b"A")
    (root / "sub").mkdir()
    (root / "sub" / "b.plist").write_bytes(b"B")
    (root / "l.plist").symlink_to("a.plist")
    (root / "dl").symlink_to("sub")
    return home, root


def test_exact_refuses_a_link_at_the_last_name(tmp_path):
    home, root = _exact_tree(tmp_path)
    guard = safety.Guard(home)
    _refused("link", guard.read, root / "l.plist", [root], exact=True)
    assert guard.read(root / "l.plist", [root]) == b"A"                  # the default is unchanged
    assert guard.read(root / "a.plist", [root], exact=True) == b"A"
    assert guard.read(root / "sub" / "b.plist", [root], exact=True) == b"B"


def test_exact_refuses_a_link_in_the_middle(tmp_path):
    home, root = _exact_tree(tmp_path)
    guard = safety.Guard(home)
    _refused("link", guard.read, root / "dl" / "b.plist", [root], exact=True)
    _refused("link", guard.listdir, root / "dl", [root], exact=True)
    assert guard.read(root / "dl" / "b.plist", [root]) == b"B"


def test_exact_allows_a_root_reached_through_a_link(tmp_path):
    home, root = _exact_tree(tmp_path)
    alias = tmp_path / "agents"
    alias.symlink_to(root)
    guard = safety.Guard(home)
    assert guard.read(alias / "a.plist", [alias], exact=True) == b"A"    # the root's given spelling
    assert guard.read(root / "a.plist", [alias], exact=True) == b"A"     # the root's resolved spelling
    _refused("outside_roots", guard.read, alias / "a.plist", [root], exact=True)    # text under neither spelling
    _refused("outside_roots", guard.read, home / "src", [root], exact=True)
    _refused("bad_path", guard.read, Path(f"{root}/sub/../a.plist"), [root], exact=True)
    _refused("missing", guard.read, root / "none", [root], exact=True)
    _refused("not_regular", guard.read, root / "sub", [root], exact=True)
    _refused("bad_path", guard.read, f"{root}/a.plist/", [root], exact=True)


def test_exact_listdir_lists_and_refuses(tmp_path):
    home, root = _exact_tree(tmp_path)
    guard = safety.Guard(home)
    assert guard.listdir(root / "sub", [root], exact=True) == ["b.plist"]
    assert guard.listdir(root, [root], exact=True) == ["a.plist", "dl", "l.plist", "sub"]
    _refused("not_a_folder", guard.listdir, root / "a.plist", [root], exact=True)
    (root / "into").symlink_to(home / "Downloads")
    with pytest.raises(safety.Refused) as e:
        guard.listdir(root / "into", [root, home], exact=True)
    assert e.value.reason in ("link", "guarded")


@needs_nofollow
def test_exact_refuses_a_link_swapped_in_after_the_walk(tmp_path, monkeypatch):
    home, root = _exact_tree(tmp_path)
    (root / "sub2").mkdir()
    (root / "sub2" / "b.plist").write_bytes(b"other")
    guard = safety.Guard(home)
    real_open = os.open

    def swapping_open(path, flags, *args, **kwargs):
        if os.fsdecode(path) == str(root / "sub" / "b.plist"):
            (root / "sub").rename(root / "sub.old")
            (root / "sub").symlink_to("sub2")
        return real_open(path, flags, *args, **kwargs)

    monkeypatch.setattr(os, "open", swapping_open)
    _refused("link", guard.read, root / "sub" / "b.plist", [root], exact=True)


def test_link_is_a_reason():
    assert "link" in safety.REASONS and safety.Refused("link").reason == "link"


def test_kernel_nofollow_is_a_read_only_property(tmp_path, monkeypatch):
    home, root = _home(tmp_path)
    guard = safety.Guard(home)
    assert guard.kernel_nofollow is (sys.platform == "darwin")
    with pytest.raises(AttributeError):
        guard.kernel_nofollow = False
    monkeypatch.setattr(safety, "_nofollow_works", lambda: False)
    assert safety.Guard(home).kernel_nofollow is False


def test_cell_folder_repair_never_follows_a_link_swapped_in(tmp_path, monkeypatch):
    home = Home(tmp_path / "gatehome")
    folder = safety.cell_folder(home)
    os.chmod(folder, 0o000)
    outside = tmp_path / "outside"
    outside.mkdir()
    os.chmod(outside, 0o300)
    real_lstat = os.lstat
    swapped = []

    def swapping_lstat(path, *args, **kwargs):
        result = real_lstat(path, *args, **kwargs)
        if os.fsdecode(path) == str(folder) and not swapped:
            swapped.append(True)
            os.rename(folder, home.root / "sense.old")           # swapped for a link right after it was looked at
            os.symlink(outside, folder)
        return result

    monkeypatch.setattr(os, "lstat", swapping_lstat)
    try:
        with pytest.raises(safety.Refused) as e:
            safety.cell_folder(home)
        assert swapped and e.value.reason == "not_a_folder"
        assert outside.stat().st_mode & 0o777 == 0o300
    finally:
        monkeypatch.undo()
        os.chmod(outside, 0o700)
        if (home.root / "sense.old").exists():
            os.chmod(home.root / "sense.old", 0o700)


# --- round 4: the exact walk is pinned --------------------------------------------------------------------------------

def _guarded_tree(tmp_path):
    home, root = _home(tmp_path)
    (home / "Downloads" / "deeper").mkdir()
    (home / "Downloads" / "deeper" / "f.plist").write_bytes(SECRET)
    (home / "Library" / "Mail").mkdir()
    (home / "Library" / "Mail" / "m").write_bytes(SECRET)
    return home, root


@pytest.mark.parametrize("rel,root_rel", [
    ("home/Downloads/secret.plist", "home"),                 # the guarded folder one name below the root
    ("home/Downloads/deeper/f.plist", "home"),               # the file deeper inside it
    ("home/Library/Mail/m", "home"),                         # the guarded folder two names below the root
    ("home/Downloads/secret.plist", "."),                    # the root two names above the guarded folder
])
def test_exact_refuses_a_guarded_path_at_every_depth_and_touches_nothing(rel, root_rel, tmp_path, monkeypatch):
    home, root = _guarded_tree(tmp_path)
    ids = sense_touch.guarded_ids([home / "Downloads", home / "Library" / "Mail"])
    guard = safety.Guard(home)
    path = tmp_path / rel
    top = tmp_path / root_rel
    seen: list = []
    at_call = sense_touch.record(monkeypatch, seen, ids)
    _refused("guarded", guard.read, path, [top], exact=True)
    _refused("guarded", guard.listdir, path.parent, [top], exact=True)
    monkeypatch.undo()
    assert at_call == [] and sense_touch.touches(seen, ids) == []
    assert any(name == "lstat" for name, _ in seen)          # the walk to the root was recorded


@needs_nofollow
@pytest.mark.parametrize("op", ["read", "listdir"])
def test_exact_walk_cannot_be_redirected_by_a_swap(op, tmp_path, monkeypatch):
    home, root = _home(tmp_path)
    (root / "sub" / "deep").mkdir(parents=True)
    (root / "sub" / "deep" / "b.plist").write_bytes(b"ordinary")
    (home / "Downloads" / "deep").mkdir()
    (home / "Downloads" / "deep" / "b.plist").write_bytes(SECRET)
    ids = sense_touch.guarded_ids([home / "Downloads"])
    guard = safety.Guard(home)
    target = root / "sub" / "deep" / "b.plist" if op == "read" else root / "sub" / "deep"
    seen: list = []
    at_call = sense_touch.record(monkeypatch, seen, ids)
    inner = os.lstat
    swapped = []

    def swapping_lstat(path, *args, **kwargs):
        if _plain(os.fsdecode(path)) == str(root / "sub" / "deep") and not swapped:
            swapped.append(True)                                 # `sub` becomes a link just before the walk asks below it
            os.rename(root / "sub", root / "sub.old")
            os.symlink(home / "Downloads", root / "sub")
        return inner(path, *args, **kwargs)

    monkeypatch.setattr(os, "lstat", swapping_lstat)
    with pytest.raises(safety.Refused) as e:
        getattr(guard, op)(target, [root], exact=True)
    monkeypatch.undo()
    assert swapped and e.value.reason == "link"
    assert at_call == [], at_call


@needs_nofollow
def test_exact_listdir_refuses_a_link_swapped_in_after_the_walk(tmp_path, monkeypatch):
    home, root = _exact_tree(tmp_path)
    (root / "sub2").mkdir()
    guard = safety.Guard(home)
    real_open = os.open

    def swapping_open(path, flags, *args, **kwargs):
        if os.fsdecode(path) == str(root / "sub"):
            (root / "sub").rename(root / "sub.old")
            (root / "sub").symlink_to("sub2")
        return real_open(path, flags, *args, **kwargs)

    monkeypatch.setattr(os, "open", swapping_open)
    _refused("link", guard.listdir, root / "sub", [root], exact=True)


def test_exact_matches_the_root_by_whole_names(tmp_path):
    home, root = _exact_tree(tmp_path)
    sibling = root.parent / (root.name + "X")
    sibling.mkdir()
    (sibling / "a.plist").write_bytes(b"sibling")
    (root / "subX").mkdir()
    (root / "subX" / "c.plist").write_bytes(b"C")
    guard = safety.Guard(home)
    _refused("outside_roots", guard.read, sibling / "a.plist", [root], exact=True)
    _refused("outside_roots", guard.listdir, sibling, [root], exact=True)
    _refused("outside_roots", guard.read, root / "subX" / "c.plist", [root / "sub"], exact=True)
    assert guard.read(root / "subX" / "c.plist", [root / "subX"], exact=True) == b"C"


def test_the_recorder_keeps_a_refused_call_that_passed_a_link_into_the_folder(tmp_path, monkeypatch):
    home, root = _home(tmp_path)
    downloads = home / "Downloads"
    (downloads / "alink").symlink_to("secret.plist")
    (downloads / "loop").symlink_to("loop")
    (root / "into_dir").symlink_to(downloads)
    ids = sense_touch.guarded_ids([downloads])
    for call, name in ((lambda: os.open(root / "into_dir" / "alink", os.O_RDONLY | os.O_NOFOLLOW), "open"),
                       (lambda: os.stat(root / "into_dir" / "loop"), "stat")):
        seen: list = []
        at_call = sense_touch.record(monkeypatch, seen, ids)
        with pytest.raises(OSError) as e:
            call()
        monkeypatch.undo()
        assert e.value.errno == errno.ELOOP
        assert [n for n, _ in at_call] == [name], (name, at_call)


def test_exact_refuses_a_file_with_a_second_name_before_opening_it(tmp_path, monkeypatch):
    home, root = _exact_tree(tmp_path)
    os.link(root / "a.plist", home / "src" / "second")              # a hard link: the same file under another name
    guard = safety.Guard(home)
    seen: list = []
    sense_touch.record(monkeypatch, seen)
    _refused("link", guard.read, root / "a.plist", [root], exact=True)
    monkeypatch.undo()
    assert not any(name in ("open", "builtins.open", "io.open") for name, _ in seen), seen
    assert guard.read(root / "a.plist", [root]) == b"A"            # the default is unchanged
    assert guard.listdir(root / "sub", [root], exact=True) == ["b.plist"]
    assert guard.listdir(root, [root], exact=True) == ["a.plist", "dl", "l.plist", "sub"]


def test_exact_refuses_a_second_name_made_just_before_the_open(tmp_path, monkeypatch):
    home, root = _exact_tree(tmp_path)
    guard = safety.Guard(home)
    real_open = os.open

    def linking_open(path, flags, *args, **kwargs):
        if os.fsdecode(path) == str(root / "a.plist"):
            os.link(root / "a.plist", home / "src" / "late")
        return real_open(path, flags, *args, **kwargs)

    monkeypatch.setattr(os, "open", linking_open)
    _refused("link", guard.read, root / "a.plist", [root], exact=True)


# --- round 5: an error that is no link, and where the kernel looked -------------------------------------------------

def test_exact_answers_bad_path_when_the_kernel_refuses_a_name_that_is_no_link(tmp_path):
    home, root = _exact_tree(tmp_path)
    guard = safety.Guard(home)
    long_name = root / ("n" * 300)                           # ENAMETOOLONG
    with pytest.raises(OSError) as e:
        os.lstat(long_name)
    assert e.value.errno == errno.ENAMETOOLONG
    for op in (guard.read, guard.listdir):
        _refused("bad_path", op, long_name, [root], exact=True)
        _refused("bad_path", op, long_name / "x", [root], exact=True)


@pytest.mark.skipif(os.geteuid() == 0, reason="root may search every folder")
def test_exact_answers_bad_path_below_a_folder_without_search_permission(tmp_path):
    home, root = _exact_tree(tmp_path)
    locked = root / "locked"
    (locked / "deeper").mkdir(parents=True)
    (locked / "f.plist").write_bytes(b"x")
    guard = safety.Guard(home)
    os.chmod(locked, 0)
    try:
        with pytest.raises(PermissionError):
            os.lstat(locked / "f.plist")
        _refused("bad_path", guard.read, locked / "f.plist", [root], exact=True)
        _refused("bad_path", guard.listdir, locked / "deeper", [root], exact=True)
    finally:
        os.chmod(locked, 0o700)
    assert guard.read(locked / "f.plist", [root], exact=True) == b"x"


def _vol(folder):
    st = _REAL["lstat"](folder)
    return f"/.vol/{st.st_dev}/{st.st_ino}"


_LAST = os.O_RDONLY | os.O_NOFOLLOW                          # refuses a link at the last name
_ANY = os.O_RDONLY | getattr(os, "O_NOFOLLOW_ANY", 0)        # refuses a link at any name
# Calls the kernel refuses with ELOOP, given the folder outside and `g`, the stand-in guarded one: whether it had looked
# a name up in `g` until then.
LOOKED_INSIDE = {
    "a loop in g": lambda out, g: os.stat(g / "loop"),
    "a loop in g, through a link": lambda out, g: os.stat(out / "into" / "loop"),
    "a loop in g as a middle name": lambda out, g: os.stat(out / "into" / "loop" / "x"),
    "a loop in g as a middle name, lstat": lambda out, g: os.lstat(out / "into" / "loop" / "x"),
    "a last name that leads to a loop in g": lambda out, g: os.stat(out / "to_loop"),
    "the same, by a relative link": lambda out, g: os.stat(out / "to_loop_too"),
    "the same, behind a second link": lambda out, g: os.stat(out / "chain"),
    "the same, os.open": lambda out, g: os.open(out / "to_loop", os.O_RDONLY),
    "the same, open": lambda out, g: open(out / "to_loop", "rb"),
    "the same, io.open": lambda out, g: (out / "to_loop").read_bytes(),
    "the same, listdir": lambda out, g: os.listdir(out / "to_loop"),
    "the same, scandir": lambda out, g: os.scandir(out / "to_loop"),
    "a link in g, the last name refused": lambda out, g: os.open(out / "into" / "alink", _LAST),
    "through g and out, the last name refused": lambda out, g: os.open(out / "through" / "alink", _LAST),
}
LOOKED_OUTSIDE = {
    "a loop outside": lambda out, g: os.stat(out / "loop"),
    "a loop outside as a middle name": lambda out, g: os.stat(out / "loop" / "x"),
    "a link into g, the last name refused": lambda out, g: os.open(out / "final", _LAST),
}
LOOKED_INSIDE_MACOS = {
    "a link in g, any link refused": lambda out, g: os.open(g / "alink", _ANY),
    "a middle link in g, any link refused": lambda out, g: os.lstat("/.nofollow" + str(g / "dirlink" / "x")),
    "a loop in g, by /.vol": lambda out, g: os.stat(_vol(g) + "/loop"),
}
LOOKED_OUTSIDE_MACOS = {
    "a link into g, any link refused": lambda out, g: os.open(out / "into" / "alink", _ANY),
    "the same, the flags by keyword": lambda out, g: os.open(out / "into" / "alink", flags=_ANY),
    "the same, by /.nofollow": lambda out, g: os.lstat("/.nofollow" + str(out / "into" / "alink")),
    "a loop outside, by /.vol": lambda out, g: os.stat(_vol(out) + "/loop"),
}


def _links_in_and_out(tmp_path):
    """A stand-in guarded folder and a folder outside, with links and loops in both. Returns (outside, guarded)."""
    home, out = _home(tmp_path)
    g = home / "Downloads"
    (g / "dir").mkdir()
    (out / "file").write_bytes(b"x")
    for folder, links in ((g, {"alink": "secret.plist", "dirlink": "dir", "loop": "loop", "leave": out}),
                          (out, {"into": g, "final": g / "secret.plist", "to_loop": g / "loop", "loop": "loop",
                                 "to_loop_too": "../../Downloads/loop", "chain": "to_loop", "alink": "file",
                                 "through": g / "leave", "to_nothing": g / "nothing",
                                 "to_the_file": g / "leave" / "file"})):
        for name, target in links.items():
            (folder / name).symlink_to(target)
    return out, g


_ON_MACOS = pytest.mark.skipif(sys.platform != "darwin", reason="macOS spellings and flags")
REFUSED_CALLS = [pytest.param(call, touch, id=name, marks=marks)
                 for calls, touch, marks in ((LOOKED_INSIDE, True, ()), (LOOKED_OUTSIDE, False, ()),
                                             (LOOKED_INSIDE_MACOS, True, _ON_MACOS),
                                             (LOOKED_OUTSIDE_MACOS, False, _ON_MACOS))
                 for name, call in calls.items()]


@pytest.mark.parametrize("call,touch", REFUSED_CALLS)
def test_the_recorder_judges_a_refused_call_by_where_the_kernel_looked(call, touch, tmp_path, monkeypatch):
    out, g = _links_in_and_out(tmp_path)
    ids = sense_touch.guarded_ids([g])
    seen: list = []
    at_call = sense_touch.record(monkeypatch, seen, ids)
    with pytest.raises(OSError) as e:
        call(out, g)
    monkeypatch.undo()
    assert e.value.errno == errno.ELOOP and len(seen) == 1
    assert at_call == (seen if touch else [])


@pytest.mark.parametrize("name,call,touch", [
    ("stat", lambda out: os.stat(out / "to_nothing"), True),                        # a link to a missing name in g
    ("access", lambda out: os.access(out / "to_nothing", os.R_OK), True),
    ("access", lambda out: os.access(out / "to_loop", os.R_OK), True),              # it gives False and raises nothing
    ("stat", lambda out: os.stat(out / "to_the_file"), True),                       # through g to a file outside
    ("stat", lambda out: os.stat(out / "into" / "leave" / "file"), True),
    ("stat", lambda out: os.stat(f"{out}/into/../src"), True),                      # `..` is a name looked up in g
    ("lstat", lambda out: os.lstat(out / "to_nothing"), False),                     # the link itself, not followed
    ("lstat", lambda out: os.lstat(f"{out}/to_nothing/"), True),                    # a slash after it: followed
    ("readlink", lambda out: os.readlink(out / "to_loop"), False),
    ("stat", lambda out: os.stat(out / "alink"), False),
    ("stat", lambda out: os.stat(out / "missing" / "x"), False),
    ("stat", lambda out: os.stat(f"{out}/file/../into/alink"), False),              # the kernel stops at the file
], ids=["stat, to nothing", "access, to nothing", "access, to a loop", "through g and out", "through g by its folders",
        "through g by its parent", "lstat", "lstat with a slash", "readlink", "a link outside", "missing outside",
        "a name after a file"])
def test_the_recorder_judges_any_other_call_by_where_the_kernel_looked(name, call, touch, tmp_path, monkeypatch):
    out, g = _links_in_and_out(tmp_path)
    ids = sense_touch.guarded_ids([g])
    seen: list = []
    at_call = sense_touch.record(monkeypatch, seen, ids)
    with contextlib.suppress(FileNotFoundError, NotADirectoryError):
        call(out)
    monkeypatch.undo()
    assert [n for n, _ in seen] == [name]
    assert at_call == (seen if touch else [])
    assert sense_touch.touches(seen, ids) == at_call         # judged afterwards, with nothing moved: the same


# --- round 6: the names one walk takes ------------------------------------------------------------------------------

MOST = safety.MAX_NAMES + safety.MAX_HOPS                    # an lstat for each name, and a readlink for each link


def _down(folder, names):
    """A folder below `folder`, made so deep that its path holds `names` names."""
    deep = folder.joinpath(*["a"] * (names - len(folder.parts) + 1))
    deep.mkdir(parents=True)
    return deep


def _walks(monkeypatch):
    """From now on, the lstat and readlink calls of each walk the guard makes."""
    walks: list[int] = []
    real_walk = safety.Guard._walk

    def walk(self, *args, **kwargs):
        walks.append(0)
        return real_walk(self, *args, **kwargs)

    monkeypatch.setattr(safety.Guard, "_walk", walk)
    for name in ("lstat", "readlink"):
        def call(path, *args, _real=getattr(os, name), **kwargs):
            walks[-1] += 1
            return _real(path, *args, **kwargs)
        monkeypatch.setattr(os, name, call)
    return walks


# How a link in `folder` can spell the way to its neighbour. The last two put as many `x/..` into a link's target as it
# holds: names without depth.
SPELLINGS = {
    "straight": lambda folder, name: f"{folder}/{name}",
    "to and fro": lambda folder, name: f"{folder}{'/x/..' * ((1022 - len(f'{folder}/{name}')) // 5)}/{name}",
    "to and fro, relative": lambda folder, name: "x/../" * ((1023 - len(name)) // 5) + name,
}


def _behind_links(folder, spell, suffix=""):
    """The first of 39 links in `folder`, each leading to the next one, the last one to nothing."""
    (folder / "x").mkdir(exist_ok=True)
    for i in range(39):
        (folder / f"n{i}{suffix}").symlink_to(spell(folder, f"n{i + 1}{suffix}"))
    return folder / f"n0{suffix}"


def test_a_walk_takes_at_most_128_names(tmp_path, monkeypatch):
    home, root = _home(tmp_path)
    deep = _down(tmp_path / "d", safety.MAX_NAMES)
    (deep / "a").mkdir()
    guard = safety.Guard(home)
    walks = _walks(monkeypatch)
    assert guard.resolve(deep) == deep and walks == [safety.MAX_NAMES]
    for tail in ("/a", "/a/a", "/..", "/.", "/", "/none"):
        walks.clear()
        _refused("bad_path", guard.resolve, str(deep) + tail)
        assert guard.is_guarded(str(deep) + tail) and walks == [safety.MAX_NAMES] * 2, tail


@pytest.mark.parametrize("piece", ["/x/..", "/.", "/link/..", "/far/.."])
def test_every_name_counts_wherever_it_comes_from(piece, tmp_path):
    """The last repeat that fits is walked and the next one refused, however little depth it adds."""
    home, root = _home(tmp_path)
    folder = _down(root, 60)                                 # so deep that the names end before the 40 links do
    (folder / "x").mkdir()
    (folder / "link").symlink_to("x")
    (folder / "far").symlink_to(folder / "x")
    takes = {"/x/..": 2, "/.": 1, "/link/..": 3, "/far/..": 1 + 61 + 1}[piece]               # the target's names too
    fits = (safety.MAX_NAMES - 60) // takes
    guard = safety.Guard(home)
    assert guard.resolve(str(folder) + piece * fits) == folder
    _refused("bad_path", guard.resolve, str(folder) + piece * (fits + 1))


def test_names_after_a_missing_one_count_too(monkeypatch):
    guard = safety.Guard(TEXT_HOME)
    most = "/none" + "/a" * (safety.MAX_NAMES - 1)
    walks = _walks(monkeypatch)
    assert guard.resolve(most) == Path(most)
    _refused("bad_path", guard.resolve, most + "/a")
    assert walks == [1, 1]                                   # only the missing name was asked for


def test_the_most_a_walk_costs(tmp_path, monkeypatch):
    """Forty links of one name each, then folders up to the last name allowed."""
    home, root = _home(tmp_path)
    left = safety.MAX_NAMES - (len(root.parts) - 1) - 1 - safety.MAX_HOPS
    below = root.joinpath("end", *["a"] * left)
    (below / "a").mkdir(parents=True)
    for i in range(safety.MAX_HOPS):
        (root / f"n{i}").symlink_to(f"n{i + 1}" if i + 1 < safety.MAX_HOPS else "end")
    guard = safety.Guard(home)
    path = root.joinpath("n0", *["a"] * left)
    walks = _walks(monkeypatch)
    assert guard.resolve(path) == below and walks == [MOST]
    _refused("bad_path", guard.resolve, path / "a")
    assert walks == [MOST, MOST]


@pytest.mark.parametrize("spelling", list(SPELLINGS))
@pytest.mark.parametrize("names", [40, 120, 200, 400])
def test_links_cannot_make_a_walk_long(spelling, names, tmp_path, monkeypatch):
    """The re-review's 39 links in one deep folder. Without the bound these walks take 1,700 to 17,500 calls."""
    home, root = _home(tmp_path)
    first = _behind_links(_down(tmp_path / "d", names), SPELLINGS[spelling])
    guard = safety.Guard(home)
    walks = _walks(monkeypatch)
    _refused("bad_path", guard.resolve, first)
    assert len(walks) == 1 and walks[0] <= safety.MAX_NAMES + 3


@pytest.mark.parametrize("spelling", list(SPELLINGS))
def test_a_startup_item_behind_many_links_costs_a_few_hundred_calls(spelling, tmp_path, monkeypatch):
    """Its program and its script both lie behind 39 links, below the depth at which a limit on depth would help."""
    home, root = _home(tmp_path)
    folder, spell = _down(tmp_path / "d", 100), SPELLINGS[spelling]
    script = _behind_links(folder, spell)
    (folder / "sh").symlink_to(spell(folder, "n0"))
    (root / "a.plist").write_bytes(plistlib.dumps({"Program": f"{folder}/sh", "ProgramArguments": ["sh", str(script)]}))
    monkeypatch.setattr(startup, "FOLDERS", lambda home_dir: [(root, "user-agent")])
    guard = safety.Guard(home)
    walks = _walks(monkeypatch)
    (event,) = startup.StartupOrgan(guard, {}).poll(1)
    assert (event.attrs["readable"], event.attrs["why"]) == (False, "unfollowed:bad_path")
    assert event.attrs["followed"] is False                  # so it alerts when new
    assert event.attrs["program"] == safety.canonical_hint(f"{folder}/sh")
    assert event.attrs["inline"] is True                     # an interpreter whose script cannot be told
    assert max(walks) <= MOST and sum(walks) < 3 * MOST


def test_the_worst_argument_a_process_can_choose_costs_four_walks(tmp_path, monkeypatch):
    """node's: when nothing is there, three more names are tried; each leads through 39 links to the last name allowed.
    """
    home, root = _home(tmp_path)
    folder = _down(tmp_path / "d", safety.MAX_NAMES - 40)
    for suffix in ("", ".js", ".mjs", ".cjs"):
        _behind_links(folder, lambda folder, name: name, suffix)
    guard = safety.Guard(home)
    node = Identity("team", "TEAM", "node", None)
    walks = _walks(monkeypatch)
    assert executions.recognise_script(node, "/x/node", ["node", f"{folder}/n0"], "/", guard) is None
    assert walks == [MOST - 1] * 4


@pytest.mark.parametrize("spelling", list(SPELLINGS))
def test_an_argument_behind_many_links_costs_one_walk(spelling, tmp_path, monkeypatch):
    home, root = _home(tmp_path)
    folder = _down(tmp_path / "d", 100)
    claim = _behind_links(folder, SPELLINGS[spelling])
    guard = safety.Guard(home)
    node = Identity("team", "TEAM", "node", None)
    walks = _walks(monkeypatch)
    found = executions.recognise_script(node, "/x/node", ["node", str(claim)], "/", guard)
    assert found.subject.startswith("script:claim:") and found.path is None              # known by its digest alone
    assert len(walks) == 1 and walks[0] <= MOST


def test_an_exact_walk_takes_no_more_names_either(tmp_path, monkeypatch):
    home, root = _home(tmp_path)
    deep = _down(root, safety.MAX_NAMES - 1)
    (deep / "f").write_bytes(b"x")
    (deep / "d").mkdir()
    (deep / "d" / "f").write_bytes(b"x")
    guard = safety.Guard(home)
    assert guard.read(deep / "f", [root], exact=True) == b"x"
    assert guard.listdir(deep / "d", [root], exact=True) == ["f"]
    walks = _walks(monkeypatch)
    _refused("bad_path", guard.read, deep / "d" / "f", [root], exact=True)
    _refused("bad_path", guard.listdir, deep / "d" / "f", [root], exact=True)
    assert walks == []                                       # decided from the text


def test_a_home_of_too_many_names_is_refused():
    assert safety.Guard(Path("/none" + "/a" * (safety.MAX_NAMES - 1))).home_dir
    with pytest.raises(ValueError):
        safety.Guard(Path("/none" + "/a" * safety.MAX_NAMES))
