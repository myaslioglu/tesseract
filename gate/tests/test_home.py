import os
from pathlib import Path

import pytest

from tesseract_gate import prompts
from tesseract_gate.checks.secrets import ScanLimits
from tesseract_gate.crypto import KeyFileError, PrivateKey
from tesseract_gate.home import DEFAULT_INTERPRETERS, ConfigError, Home, github_repo
from tesseract_gate.keys import (kid_in_file, new_override_key, read_override_key, read_service, read_wrapped,
                                 same_volume, write_new, write_service, write_wrapped)

PASS = "correct horse battery staple of the gate"
DIRS = ("trust", "trust/certs", "trust/local", "keys", "feed", "log", "quarantine", "inbox", "inbox/accepted", "sigs",
        "alerts", "run")


def test_locate_env_and_default(tmp_path):
    assert Home.locate({"GATE_HOME": str(tmp_path)}).root == tmp_path
    assert Home.locate({}).root == Path.home() / ".tesseract-gate"
    h = Home(tmp_path)
    assert (h.pin_file, h.accepted, h.certs) == (tmp_path / "trust/root.json", tmp_path / "inbox/accepted",
                                                 tmp_path / "trust/certs")


def test_ensure_makes_0700_dirs(tmp_path):
    h = Home(tmp_path / "home")
    h.ensure()
    for d in ("",) + DIRS:
        assert (h.root / d).is_dir() and (h.root / d).stat().st_mode & 0o777 == 0o700, d


def test_permission_problems(tmp_path):
    h = Home(tmp_path / "home")
    h.ensure()
    write_new(h.keys / "service.key", b"{}")
    assert h.permission_problems() == []
    os.chmod(h.root, 0o755)
    assert "home_mode" in h.permission_problems()
    os.chmod(h.root, 0o700)
    (h.keys / "sign.key").write_bytes(b"{}")
    os.chmod(h.keys / "sign.key", 0o644)
    assert h.permission_problems() == ["mode:keys/sign.key"]
    real = tmp_path / "elsewhere"
    (h.keys).rename(real)
    os.symlink(real, h.keys)
    assert "symlink:keys" in h.permission_problems()


def test_config_defaults_types_and_unknown_keys(tmp_path):
    h = Home(tmp_path)
    config, warnings = h.load_config()
    assert (config.machine, config.feed_remote, config.alerts, config.redact_names, config.installer) == \
        (None, None, True, False, "uv")
    assert config.inbox == tmp_path / "inbox" and config.scan == ScanLimits() and config.local_policy == {}
    assert dict(config.interpreters) == DEFAULT_INTERPRETERS and warnings == [] and config.release_repo is None
    h.config_file.write_text('machine = "desk"\ncolour = "red"\nfeed_remote = "git@github.com:me/feed.git"\n'
                             '[interpreters]\n".py" = ["python3.15"]\n[scan]\nmax_bytes = 1000\n')
    config, warnings = h.load_config()
    assert config.machine == "desk" and config.interpreters[".py"] == ("python3.15",)
    assert config.interpreters[".sh"] == ("/bin/sh",) and config.scan.max_bytes == 1000
    assert config.release_repo == "me/feed" and len(warnings) == 1 and "colour" in warnings[0]
    for bad in ('alerts = "yes"', 'machine = "Bad Label"', 'installer = "pip"', "this is not toml",
                '[interpreters]\n"py" = ["python3"]', "[scan]\nmax_bytes = -1"):
        h.config_file.write_text(bad)
        with pytest.raises(ConfigError):
            h.load_config()


def test_github_repo():
    assert github_repo("git@github.com:me/tesseract-gate-feed.git") == "me/tesseract-gate-feed"
    assert github_repo("https://github.com/me/feed") == "me/feed"
    assert github_repo("/tmp/remote.git") is None and github_repo(None) is None


def test_config_local_policy_passed_through(tmp_path):
    h = Home(tmp_path)
    h.config_file.write_text('[policy]\nstale_feed = "deny_code"\ncert_days = 1\n')
    assert h.load_config()[0].local_policy == {"stale_feed": "deny_code", "cert_days": 1}


def test_wrapped_and_service_key_files(tmp_path, fast_kdf):
    k, sv = PrivateKey.generate("ed25519+mldsa65"), PrivateKey.generate("ed25519+mldsa65")
    write_wrapped(tmp_path / "sign.key", k, "sign", PASS)
    write_service(tmp_path / "service.key", sv)
    for name, marker in (("sign.key", b"TESSERACT-GATE-KEY-SIGN"), ("service.key", b"TESSERACT-GATE-KEY-SERVICE")):
        assert (tmp_path / name).stat().st_mode & 0o777 == 0o600 and marker in (tmp_path / name).read_bytes()
    assert kid_in_file(tmp_path / "sign.key") == k.public.kid and kid_in_file(tmp_path / "service.key") == sv.public.kid
    assert read_wrapped(tmp_path / "sign.key", "sign", PASS).public == k.public
    assert read_service(tmp_path / "service.key").public == sv.public
    with pytest.raises(KeyFileError):
        read_wrapped(tmp_path / "sign.key", "root", PASS)
    key = new_override_key(tmp_path / "override.key")
    assert len(key) == 32 and read_override_key(tmp_path / "override.key") == key


def test_write_new_refuses_existing(tmp_path):
    write_new(tmp_path / "f", b"a")
    with pytest.raises(FileExistsError):
        write_new(tmp_path / "f", b"b")
    assert (tmp_path / "f").read_bytes() == b"a"


def test_same_volume(tmp_path):
    assert same_volume(tmp_path, tmp_path / "x" / "y")


def test_scripted_prompts(scripted):
    scripted.answers = ["a", "b"]
    assert prompts.interactive() is True and prompts.ask("q") == "a" and prompts.ask_secret("p") == "b"
    assert scripted.asked == ["q", "p"]


def test_frozen_now(frozen_now):
    from factory import T0
    from tesseract_gate import clock
    assert clock.now() == T0
    frozen_now(T0 + 5)
    assert clock.now() == T0 + 5
