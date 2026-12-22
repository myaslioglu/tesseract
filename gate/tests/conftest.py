"""Shared fixtures and strategies for the tesseract-gate tests."""

import base64

import pytest
from hypothesis import strategies as st

SIGNED_TYPES = ("cert", "sig", "advisory", "manifest", "override", "local_release")


def _b64(n: int) -> str:
    return base64.b64encode(bytes(n)).decode("ascii")


def _sig() -> dict:
    return {"ed25519": _b64(64), "mldsa": _b64(3309)}


def json_values():
    """JSON values without floats: None, bools, ints, short text, and lists and dicts of those."""
    scalars = st.none() | st.booleans() | st.integers() | st.text(max_size=16)
    return st.recursive(
        scalars,
        lambda inner: st.lists(inner, max_size=4) | st.dictionaries(st.text(max_size=8), inner, max_size=4),
        max_leaves=24,
    )


@pytest.fixture
def valid_cert() -> dict:
    return {"v": 1, "type": "cert", "serial": "0a" * 16, "kid": "a" * 64, "suite": "ed25519+mldsa65",
            "pub": {"ed25519": _b64(32), "mldsa": _b64(1952)}, "machine": "laptop", "role": "sign",
            "not_before": 1, "not_after": 2, "issuer": "b" * 64, "sig": _sig()}


@pytest.fixture
def valid_sig() -> dict:
    return {"v": 1, "type": "sig", "purpose": "code", "basis": "authored",
            "subject": {"kind": "file", "name": "tool.py", "size": 3, "sha256": "c" * 64},
            "signed_at": 1, "issuer": "a" * 64, "sig": _sig()}


@pytest.fixture
def valid_advisory() -> dict:
    return {"v": 1, "type": "advisory", "seq": 1, "prev": "a" * 64, "issued_at": 1, "expires_at": None,
            "action": "revoke_self", "args": {}, "issuer": "a" * 64, "sig": _sig()}


@pytest.fixture
def valid_manifest() -> dict:
    return {"v": 1, "type": "manifest", "machine": "laptop", "gate_version": "0.1.0", "mode": "dev",
            "code_digest": "c" * 64, "policy_digest": "d" * 64, "trust_digest": "e" * 64,
            "seqs": {"a" * 64: 1}, "log_tip": {"seq": 1, "hash": "f" * 64}, "platform": "darwin-arm64",
            "issued_at": 1, "issuer": "a" * 64, "sig": _sig()}


@pytest.fixture
def valid_override() -> dict:
    return {"v": 1, "type": "override", "rule": "aws-access-key-id", "keyed_hash": "c" * 64,
            "created_at": 1, "issuer": "a" * 64, "sig": _sig()}


@pytest.fixture
def valid_local_release() -> dict:
    return {"v": 1, "type": "local_release", "sha256": "c" * 64, "created_at": 1, "issuer": "a" * 64,
            "sig": _sig()}


@pytest.fixture(autouse=True)
def quick_checkpoints(monkeypatch):
    """Without the full flush of the sense record, for tests only: a Mac takes milliseconds for each, and a record that
    is closed has one. The tests make thousands of them. (The flush itself is tested in test_sense_store.)"""
    from tesseract_gate.sense import store
    settings = store._settings

    def quick(conn, busy):
        settings(conn, busy)
        conn.execute("PRAGMA checkpoint_fullfsync = OFF")

    monkeypatch.setattr(store, "_settings", quick)


@pytest.fixture
def fast_kdf(monkeypatch):
    """Light Argon2 parameters for tests only (spec §14): profiles and floor both lowered, never via config."""
    from tesseract_gate import crypto
    light = crypto.KdfParams(1, 8, 1)
    monkeypatch.setattr(crypto, "KDF_PROFILES", {"root": light, "sign": light})
    monkeypatch.setattr(crypto, "KDF_FLOOR", light)
    return light


class Script:
    """Scripted terminal answers for the prompts module."""

    def __init__(self) -> None:
        self.tty = True
        self.answers: list[str] = []
        self.asked: list[str] = []


@pytest.fixture
def scripted(monkeypatch):
    from tesseract_gate import prompts
    script = Script()

    def take(prompt: str) -> str:
        script.asked.append(prompt)
        if not script.answers:
            pytest.fail(f"no scripted answer for {prompt!r}")
        return script.answers.pop(0)

    monkeypatch.setattr(prompts, "interactive", lambda: script.tty)
    monkeypatch.setattr(prompts, "ask", take)
    monkeypatch.setattr(prompts, "ask_secret", take)
    return script


@pytest.fixture
def frozen_now(monkeypatch):
    """clock.now() returns T0 until the returned setter moves it."""
    from factory import T0
    from tesseract_gate import clock
    current = {"t": T0}
    monkeypatch.setattr(clock, "now", lambda: current["t"])

    def set_now(t: int) -> None:
        current["t"] = t
    return set_now


ROOT_PASS = "root passphrase that is long enough"
SIGN_PASS = "sign passphrase that is long enough"


@pytest.fixture
def root_dir(tmp_path):
    return tmp_path / "rootdev"


@pytest.fixture
def gate_home(tmp_path, monkeypatch, fast_kdf, frozen_now, scripted, root_dir):
    """An enrolled machine 'laptop' with its root device at root_dir."""
    from types import SimpleNamespace
    from tesseract_gate.cli import main
    from tesseract_gate.home import Home
    home_dir = tmp_path / "home"
    monkeypatch.setenv("GATE_HOME", str(home_dir))
    scripted.answers = [ROOT_PASS, ROOT_PASS]
    assert main(["init", "--root-dir", str(root_dir), "--force"]) == 0
    scripted.answers = [SIGN_PASS, SIGN_PASS, ROOT_PASS]
    assert main(["enroll", "--machine", "laptop", "--root-dir", str(root_dir), "--force"]) == 0
    return SimpleNamespace(home=Home(home_dir), root_dir=root_dir, root_pass=ROOT_PASS, sign_pass=SIGN_PASS,
                           scripted=scripted, set_now=frozen_now)


def _git(*args, cwd=None):
    import subprocess
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@invalid", *args], cwd=cwd, check=True,
                          capture_output=True).stdout.decode().strip()


@pytest.fixture
def fleet(tmp_path, monkeypatch, fast_kdf, frozen_now, scripted, root_dir):
    """Two enrolled machines, laptop and desktop, one root, one bare feed remote; the laptop pushed once."""
    from types import SimpleNamespace
    from tesseract_gate.cli import main
    from tesseract_gate.home import Home
    from tesseract_gate.keys import read_pin
    remote = tmp_path / "remote.git"
    _git("init", "-q", "--bare", "-b", "main", str(remote))
    laptop, desktop = tmp_path / "laptop", tmp_path / "desktop"

    def use(home_dir):
        monkeypatch.setenv("GATE_HOME", str(home_dir))

    use(laptop)
    scripted.answers = [ROOT_PASS, ROOT_PASS]
    assert main(["init", "--root-dir", str(root_dir), "--force"]) == 0
    for home_dir, label in ((laptop, "laptop"), (desktop, "desktop")):
        home_dir.mkdir(parents=True, exist_ok=True)
        (home_dir / "config.toml").write_text(f'machine = "{label}"\nfeed_remote = "{remote}"\n')
    scripted.answers = [SIGN_PASS, SIGN_PASS, ROOT_PASS]
    assert main(["enroll", "--machine", "laptop", "--root-dir", str(root_dir), "--force"]) == 0
    root_kid = read_pin(Home(laptop).pin_file)[0].kid
    use(desktop)
    scripted.answers = [root_kid[:16], SIGN_PASS, SIGN_PASS, ROOT_PASS]
    assert main(["enroll", "--machine", "desktop", "--root-dir", str(root_dir), "--force"]) == 0
    use(laptop)
    assert main(["feed", "push"]) == 0
    return SimpleNamespace(laptop=Home(laptop), desktop=Home(desktop), root_dir=root_dir, remote=remote, use=use,
                           scripted=scripted, set_now=frozen_now, git=_git)


@pytest.fixture
def fake_gh(tmp_path, monkeypatch):
    """A gh on PATH that appends its argv as one JSON line to a file and exits 0; returns that file's path."""
    import os
    import sys
    bin_dir = tmp_path / "fake-bin"
    bin_dir.mkdir()
    calls = tmp_path / "gh-calls.jsonl"
    gh = bin_dir / "gh"
    gh.write_text(f"#!{sys.executable}\nimport json, sys\n"
                  f"with open({str(calls)!r}, 'a', encoding='utf-8') as fh:\n"
                  "    fh.write(json.dumps(sys.argv[1:]) + '\\n')\n")
    gh.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}")
    return calls
