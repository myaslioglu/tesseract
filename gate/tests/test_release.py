import ast
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from conftest import ROOT_PASS
from factory import T0
from tesseract_gate import release
from tesseract_gate.cli import EXIT_DENIED, EXIT_UNHEALTHY, EXIT_USAGE, main
from tesseract_gate.gate import Gate
from tesseract_gate.keys import ROOT_KEY, read_wrapped
from tesseract_gate.log import Log
from tesseract_gate.rootcmds import root_advise
from tesseract_gate.schema import sha256_hex

GATE_DIR = Path(__file__).resolve().parents[1]
PACKAGE_DIR = GATE_DIR / "src" / "tesseract_gate"
REPO = "owner/gate-feed"
FAKE = '''#!{python}
import json, os, shutil, sys
argv = sys.argv[1:]
record = {{"tool": os.path.basename(sys.argv[0]), "argv": argv}}
if "--constraints" in argv:
    record["constraints"] = open(argv[argv.index("--constraints") + 1]).read()
for a in argv:
    if a.startswith("--pip-args=--constraint "):
        record["constraints"] = open(a.split(" ", 1)[1]).read()
with open(os.environ["FAKE_LOG"], "a") as fh:
    fh.write(json.dumps(record) + "\\n")
if argv[:2] == ["release", "download"]:
    name, dest = argv[argv.index("-p") + 1], argv[argv.index("-D") + 1]
    src = os.path.join(os.environ["FAKE_RELEASES"], name)
    if not os.path.exists(src):
        sys.exit(1)
    shutil.copyfile(src, os.path.join(dest, name))
'''


@pytest.fixture(scope="session")
def wheel(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("dist")
    code = "import sys\nfrom hatchling.build import build_wheel\nprint(build_wheel(sys.argv[1]))"
    done = subprocess.run([sys.executable, "-c", code, str(out)], cwd=GATE_DIR, check=True, capture_output=True,
                          text=True)
    return out / done.stdout.strip().splitlines()[-1]


@pytest.fixture
def tools(tmp_path, monkeypatch):
    """Fake gh, uv and pipx on PATH: each records its argv; gh serves release downloads from a folder."""
    bin_dir, published, log = tmp_path / "tools", tmp_path / "published", tmp_path / "tools.jsonl"
    bin_dir.mkdir()
    published.mkdir()
    for name in ("gh", "uv", "pipx"):
        script = bin_dir / name
        script.write_text(FAKE.format(python=sys.executable))
        script.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}")
    monkeypatch.setenv("FAKE_LOG", str(log))
    monkeypatch.setenv("FAKE_RELEASES", str(published))
    return SimpleNamespace(published=published, calls=lambda: [json.loads(line) for line in
                                                                log.read_text().splitlines()] if log.exists() else [])


def root_key(gate_home):
    return read_wrapped(gate_home.root_dir / ROOT_KEY, "root", ROOT_PASS)


def root_signs(gate_home, action, args):
    g = Gate.open(gate_home.home, T0)
    return root_advise(g, gate_home.root_dir, action, args, expires_days=None, key=root_key(gate_home))


def publish(wheel, tools, version) -> Path:
    """The checkout's wheel bytes under another version's file name, served by the fake gh."""
    copy = tools.published / wheel.name.replace(f"-{release.__version__}-", f"-{version}-")
    shutil.copyfile(wheel, copy)
    return copy


def expected_constraints() -> str:
    return "".join(f"{r['name']}=={r['version']}\n" for r in release.pinned_requires())


def test_code_digest_matches_between_wheel_and_checkout(wheel):
    files = release.wheel_files(wheel)
    assert files == release.installed_files()
    assert "tesseract_gate/__init__.py" in files and "tesseract_gate/checks/bip39_english.txt" in files
    assert not any("dist-info" in p or "__pycache__" in p or p.endswith(".pyc") for p in files)
    assert release.code_digest(files) == release.code_digest(release.installed_files())
    assert release.wheel_version(wheel) == release.__version__
    assert release.parse_version("1.10.0") > release.parse_version("1.9.3") == (1, 9, 3)


def test_release_statement_and_release_mode(gate_home, wheel, tools, capsys):
    home = gate_home.home
    home.config_file.write_text(f'release_repo = "{REPO}"\n')
    gate_home.scripted.answers = [ROOT_PASS]
    assert main(["root", "release", str(wheel), "--version", "0.1.0", "--root-dir", str(gate_home.root_dir)]) == 0
    g = Gate.open(home, T0)
    rel = g.state.effective.releases["0.1.0"]
    assert rel["artifacts"] == [{"name": wheel.name, "size": wheel.stat().st_size,
                                 "sha256": sha256_hex(wheel.read_bytes())}]
    assert rel["files"] == release.installed_files()
    assert rel["code_digest"] == release.code_digest(release.installed_files())
    assert [r["name"] for r in rel["requires"]] == ["cryptography", "argon2-cffi"]
    assert g.mode == "release" and g.state.healthy
    assert release.running_mode(g.state.effective, "0.1.0") == ("release", [])
    (create,) = [c["argv"] for c in tools.calls() if c["argv"][:2] == ["release", "create"]]
    assert create[2] == "v0.1.0" and str(wheel) in create and create[create.index("-R") + 1] == REPO
    capsys.readouterr()
    assert main(["status"]) == 0
    out, err = capsys.readouterr()
    assert "mode: release" in out and "dev mode" not in err
    gate_home.scripted.answers = []
    assert main(["root", "release", str(wheel), "--version", "0.2.0", "--root-dir",
                 str(gate_home.root_dir)]) == EXIT_USAGE                   # the wheel itself says 0.1.0


def test_changed_file_makes_release_mode_unhealthy(gate_home, wheel, monkeypatch):
    root_signs(gate_home, "release", release.release_args(wheel, "0.1.0"))
    base, real_version = release.installed_files(), release.dist_version
    changed = dict(base, **{"tesseract_gate/decide.py": "0" * 64})
    monkeypatch.setattr(release, "installed_files", lambda: changed)
    g = Gate.open(gate_home.home, T0)
    assert g.mode == "release" and not g.state.healthy
    assert "file_mismatch:tesseract_gate/decide.py" in g.state.health
    added = dict(base, **{"tesseract_gate/extra.py": "1" * 64})
    monkeypatch.setattr(release, "installed_files", lambda: added)
    assert "file_mismatch:tesseract_gate/extra.py" in Gate.open(gate_home.home, T0).state.health
    monkeypatch.undo()
    monkeypatch.setattr(release, "dist_version", lambda name: "0.0.1" if name == "cryptography" else
                        real_version(name))
    health = Gate.open(gate_home.home, T0).state.health
    assert health == ("dependency:cryptography",)


def test_dev_mode_without_statement(gate_home, wheel, tools, capsys):
    g = Gate.open(gate_home.home, T0)
    assert g.mode == "dev" and g.state.healthy
    other = publish(wheel, tools, "0.0.9")
    root_signs(gate_home, "release", release.release_args(other, "0.0.9"))
    g = Gate.open(gate_home.home, T0)
    assert g.mode == "dev" and g.state.healthy and "0.0.9" in g.state.effective.releases
    assert release.running_mode(g.state.effective, "0.1.0") == ("dev", [])
    capsys.readouterr()
    assert main(["status"]) == 0
    assert "tesseract-gate: dev mode (no release statement for 0.1.0)" in capsys.readouterr().err


def test_update_takes_highest_unrevoked_and_refuses_lower(gate_home, wheel, tools, monkeypatch):
    home = gate_home.home
    home.config_file.write_text(f'release_repo = "{REPO}"\n')
    names = {}
    for version in ("0.2.0", "0.3.0"):
        names[version] = publish(wheel, tools, version).name
        root_signs(gate_home, "release", release.release_args(tools.published / names[version], version))
    root_signs(gate_home, "revoke_release", {"version": "0.3.0"})
    assert main(["update"]) == 0
    downloads = [c["argv"] for c in tools.calls() if c["argv"][:2] == ["release", "download"]]
    assert [d[:8] for d in downloads] == [["release", "download", "v0.2.0", "-R", REPO, "-p", names["0.2.0"], "-D"]]
    (install,) = [c for c in tools.calls() if c["tool"] == "uv"]
    assert install["argv"][:4] == ["tool", "install", "--force", "--constraints"]
    assert install["argv"][-1].endswith(names["0.2.0"]) and install["constraints"] == expected_constraints()
    last = list(Log(home.log_dir, "").entries())[-1]
    assert last["event"] == "update" and last["detail"] == {"from": "0.1.0", "to": "0.2.0"}
    count = len(tools.calls())
    for installed in ("0.2.0", "0.5.0"):                  # equal or higher than every unrevoked release
        monkeypatch.setattr(release, "__version__", installed)
        assert main(["update"]) == 0 and len(tools.calls()) == count
    monkeypatch.setattr(release, "__version__", "0.1.0")
    home.config_file.write_text(f'release_repo = "{REPO}"\ninstaller = "pipx"\n')
    assert main(["update"]) == 0
    (pipx,) = [c for c in tools.calls() if c["tool"] == "pipx"]
    assert pipx["argv"][:3] == ["install", "--force", pipx["argv"][2]] and pipx["argv"][2].endswith(names["0.2.0"])
    assert pipx["argv"][3].startswith("--pip-args=--constraint ") and pipx["constraints"] == expected_constraints()


def test_update_refuses_tampered_wheel(gate_home, wheel, tools, capsys):
    home = gate_home.home
    home.config_file.write_text(f'release_repo = "{REPO}"\n')
    tampered = publish(wheel, tools, "0.2.0")
    root_signs(gate_home, "release", release.release_args(tampered, "0.2.0"))
    tampered.write_bytes(tampered.read_bytes() + b"x")               # the published file is not the signed one
    assert main(["update"]) == EXIT_DENIED
    inconsistent = publish(wheel, tools, "0.3.0")                   # the right bytes, the wrong file list
    args = release.release_args(inconsistent, "0.3.0")
    args["files"] = dict(args["files"], **{"tesseract_gate/decide.py": "0" * 64})
    args["code_digest"] = release.code_digest(args["files"])
    root_signs(gate_home, "release", args)
    assert main(["update"]) == EXIT_DENIED
    escaping = publish(wheel, tools, "0.4.0")                       # a name that leaves the download folder
    args = release.release_args(escaping, "0.4.0")
    args["artifacts"][0]["name"] = "../" + escaping.name
    root_signs(gate_home, "release", args)
    assert main(["update"]) == EXIT_DENIED
    assert not [c for c in tools.calls() if c["tool"] in ("uv", "pipx")]
    assert "refused" in capsys.readouterr().err


def test_update_never_runs_by_itself():
    defined, called = [], []
    for path in sorted(PACKAGE_DIR.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.FunctionDef) and node.name == "update":
                defined.append(path.name)
            elif isinstance(node, ast.Call):
                f = node.func
                if (isinstance(f, ast.Name) and f.id == "update") or (
                        isinstance(f, ast.Attribute) and f.attr == "update" and isinstance(f.value, ast.Name)
                        and f.value.id == "release"):
                    called.append(path.name)
            elif isinstance(node, ast.ImportFrom) and any(a.name == "update" for a in node.names):
                called.append(path.name)
    assert defined == ["release.py"] and called == ["cli.py"]


def test_update_refuses_when_unhealthy(gate_home, wheel, tools, monkeypatch, capsys):
    home = gate_home.home
    home.config_file.write_text(f'release_repo = "{REPO}"\n')
    root_signs(gate_home, "release", release.release_args(wheel, "0.1.0"))
    newer = publish(wheel, tools, "0.2.0")
    root_signs(gate_home, "release", release.release_args(newer, "0.2.0"))
    changed = dict(release.installed_files(), **{"tesseract_gate/decide.py": "0" * 64})
    monkeypatch.setattr(release, "installed_files", lambda: changed)
    capsys.readouterr()
    assert main(["update"]) == EXIT_UNHEALTHY                              # final review I2: 23, like every action
    assert not [c for c in tools.calls() if c["tool"] in ("uv", "pipx") or c["argv"][:2] == ["release", "download"]]
    assert "unhealthy" in capsys.readouterr().err


def test_revoked_release_is_reported_and_the_gate_keeps_working(gate_home, wheel, tools, capsys):  # M5, review I2
    from tesseract_gate.alerts import pending
    home = gate_home.home
    home.config_file.write_text(f'release_repo = "{REPO}"\n')
    root_signs(gate_home, "release", release.release_args(wheel, "0.1.0"))
    root_signs(gate_home, "revoke_release", {"version": "0.1.0"})
    g = Gate.open(home, T0)
    assert g.mode == "release" and g.state.healthy and g.extra.get("release_revoked")
    assert release.running_mode(g.state.effective, "0.1.0") == ("release", [])
    assert "release_revoked" in {a["kind"] for a in pending(home)}
    capsys.readouterr()
    assert main(["status"]) == 0 and "revoked" in capsys.readouterr().out
    assert main(["update"]) == EXIT_DENIED                    # revoked, and nothing newer to install
    assert "revoked" in capsys.readouterr().err
    gate_home.scripted.answers = [ROOT_PASS]                  # the root machine is not locked out
    assert main(["root", "advise", "block", "ab" * 32, "--root-dir", str(gate_home.root_dir)]) == 0
    newer = publish(wheel, tools, "0.2.0")
    root_signs(gate_home, "release", release.release_args(newer, "0.2.0"))
    assert main(["update"]) == 0
    assert [c for c in tools.calls() if c["tool"] == "uv"]
