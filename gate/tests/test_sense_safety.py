import os
import signal
import stat
import subprocess
import sys
import unicodedata
from pathlib import Path

import pytest
import sense_touch

from tesseract_gate.home import Home
from tesseract_gate.sense import safety
from tesseract_gate.sense.model import LOCATIONS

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
        calls.append(os.fsdecode(path))
        if os.fsdecode(path) == locked:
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

    def swapping_open(path, flags, *args, **kwargs):
        if os.fsdecode(path).startswith(str(sub) + "/"):
            sub.rename(root / "sub.old")
            sub.symlink_to(home / "Downloads")
        return _REAL["open"](path, flags, *args, **kwargs)

    monkeypatch.setattr(os, "open", swapping_open)
    got = None
    with pytest.raises(OSError):
        got = guard.read(sub / "secret.plist", [root])
    assert got is None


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


def test_limits_are_pinned(): assert (safety.MAX_READ, safety.MAX_HOPS, safety.MAX_LIST) == (1_048_576, 40, 10_000)


# --- text helpers -------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("path,cls", [("/usr/bin/python3", "system"), ("/bin/ls", "system"), ("/sbin/ping", "system"), ("/Library/Apple/x", "system"),
    ("/usr/local/bin/x", "package_store"), ("/opt/homebrew/bin/git", "package_store"), ("/nix/store/x", "package_store"),
    ("/Applications/X.app/Contents/MacOS/X", "applications"), ("HOME/Applications/X.app/x", "applications"),
    ("/private/tmp/x", "temporary"), ("/tmp/x", "temporary"), ("/System/Volumes/Data/private/tmp/x", "temporary"), ("/TMP/x", "temporary"),
    ("/private/var/folders/ab/cd/T/x", "temporary"), ("/private/var/tmp/x", "temporary"), ("HOME/Downloads/x", "downloads"), ("HOME/downloads/x", "downloads"),
    ("HOME/src/x", "user_writable"), ("HOME/Library/Application Support/X/x", "user_writable"), ("/Users/Shared/x", "user_writable"),
    ("/Volumes/Image/x", "volume"), ("/Library/Foo/x", "other"), (None, "unknown"),
    ("relative/x", "unknown"), ("/a\x00b", "unknown"), ("/a\udcffb", "unknown")])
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
