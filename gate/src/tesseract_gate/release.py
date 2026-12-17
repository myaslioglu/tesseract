"""Releases (spec §10, §11): what a gate's code is, the root's statement of it, the start-up check, and updating.

A release is a root advisory naming a version, its wheel (name, size, sha256), the digest of every file of the
package, their code_digest and the exact dependency versions. A gate whose version has such a statement runs in
release mode and checks itself against it at every start; one without runs in dev mode and says so. gate update
installs the highest unrevoked release above the running one, after checking the downloaded wheel against the
statement with the running gate. Nothing calls update but the gate update command.
"""

from __future__ import annotations

import importlib.metadata
import os
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path
from typing import Mapping

from . import __version__, prompts
from .schema import canonical, sha256_hex

PACKAGE = "tesseract_gate"
REQUIRES = ("cryptography", "argon2-cffi")
TIMEOUT = 600


def _counted(rel_parts: tuple[str, ...], name: str) -> bool:
    return "__pycache__" not in rel_parts and not name.endswith(".pyc")


def installed_files() -> dict[str, str]:
    """tesseract_gate/<relpath> -> SHA-256 for every file of the running package, without caches."""
    root = Path(__file__).resolve().parent
    out = {}
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root)
        if path.is_file() and _counted(rel.parts, path.name):
            out[f"{PACKAGE}/{rel.as_posix()}"] = sha256_hex(path.read_bytes())
    return out


def wheel_files(wheel: Path) -> dict[str, str]:
    """The same map, read from a wheel: every file under tesseract_gate/, without caches or the dist-info."""
    out = {}
    with zipfile.ZipFile(wheel) as zf:
        for info in zf.infolist():
            parts = tuple(info.filename.split("/"))
            if info.is_dir() or parts[0] != PACKAGE or not _counted(parts, parts[-1]):
                continue
            out[info.filename] = sha256_hex(zf.read(info))
    return out


def code_digest(files: Mapping[str, str]) -> str:
    return sha256_hex(canonical(dict(sorted(files.items()))))


def wheel_version(wheel: Path) -> str | None:
    """The Version: line of the wheel's METADATA, or None."""
    with zipfile.ZipFile(wheel) as zf:
        for name in zf.namelist():
            if name.count("/") == 1 and name.endswith(".dist-info/METADATA"):
                for line in zf.read(name).decode("utf-8", "replace").splitlines():
                    if line.startswith("Version:"):
                        return line.split(":", 1)[1].strip()
    return None


def parse_version(v: str) -> tuple[int, int, int]:
    parts = v.split(".")
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        raise ValueError(f"not a version like 1.2.3: {v!r}")
    major, minor, patch = (int(p) for p in parts)
    return major, minor, patch


def dist_version(name: str) -> str | None:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return None


def pinned_requires() -> list[dict]:
    """The exact versions of the dependencies installed here, as a release pins them."""
    return [{"name": name, "version": dist_version(name) or "missing"} for name in REQUIRES]


def release_args(wheel: Path, version: str) -> dict:
    wheel = Path(wheel)
    data = wheel.read_bytes()
    files = wheel_files(wheel)
    return {"version": version, "artifacts": [{"name": wheel.name, "size": len(data), "sha256": sha256_hex(data)}],
            "files": files, "code_digest": code_digest(files), "requires": pinned_requires()}


def running_mode(effective, version: str) -> tuple[str, list[str]]:
    """('release', problems) when a release names this version, else ('dev', []).

    A release the root has revoked is still a release: the gate checks its files against it as before, keeps
    working, and says it is revoked (is_revoked) in gate status and an alert, until gate update installs a newer
    one. Revoking a release never locks a gate, the root's own included, out of anything.
    """
    statement = effective.releases.get(version) or effective.revoked_releases.get(version)
    problems = []
    if statement is None:
        return "dev", []
    have, want = installed_files(), statement["files"]
    problems += [f"file_mismatch:{path}" for path in sorted(set(have) | set(want)) if have.get(path) != want.get(path)]
    problems += [f"dependency:{r['name']}" for r in statement["requires"] if dist_version(r["name"]) != r["version"]]
    return "release", problems


# --- gate update -------------------------------------------------------------------------------------------------


def _refuse(message: str) -> int:
    prompts.say(f"update refused: {message}")
    return 20


def is_revoked(effective, version: str) -> bool:
    """True when the root has revoked the release this version runs, and has not released it again."""
    return version not in effective.releases and version in effective.revoked_releases


def _wheel_artifact(statement: dict) -> dict | None:
    for artifact in statement["artifacts"]:
        name = artifact["name"]
        if name.endswith(".whl"):
            return artifact
    return None


def update(gate) -> int:
    """Install the highest unrevoked release above the running version, checked first by the running gate."""
    from . import clock
    from .gate import Gate
    config = gate.config
    if config.feed_remote and gate.state.healthy:
        from .feed import Feed
        result = Feed(gate.home, config.feed_remote).pull()
        if not result.ok:
            return _refuse("the feed pull was refused: " + ", ".join(result.problems))
        gate = Gate.open(gate.home, clock.now())
    if not gate.state.healthy:
        return _refuse(f"this gate is unhealthy ({', '.join(gate.state.health)}); reinstall by hand, after "
                       "comparing the wheel's digest with the root's release statement")
    releases = gate.state.effective.releases
    newest = max(releases, key=parse_version, default=None)
    if newest is None or parse_version(newest) <= parse_version(__version__):
        if is_revoked(gate.state.effective, __version__):
            return _refuse(f"release {__version__} is revoked and the root has published nothing newer; run gate "
                           "update again once it has")
        print(f"up to date: no release newer than {__version__}")
        return 0
    statement = releases[newest]
    artifact = _wheel_artifact(statement)
    if artifact is None:
        return _refuse(f"release {newest} names no wheel")
    name = artifact["name"]
    if "/" in name or "\\" in name or name.startswith("."):
        return _refuse(f"release {newest} names a wheel outside its download folder")
    if not config.release_repo:
        return _refuse("no release repository: set feed_remote to a GitHub repository, or release_repo")
    gh = shutil.which("gh")
    installer = shutil.which(config.installer)
    if not gh or not installer:
        return _refuse(f"{'gh' if not gh else config.installer} is not installed")
    gate.home.run.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=gate.home.run) as tmp:
        if not _run([gh, "release", "download", f"v{newest}", "-R", config.release_repo, "-p", name, "-D", tmp]):
            return _refuse(f"could not download {name}")
        wheel = Path(tmp) / name
        try:
            data = wheel.read_bytes()
            matches = len(data) == artifact["size"] and sha256_hex(data) == artifact["sha256"]
            matches = matches and code_digest(wheel_files(wheel)) == statement["code_digest"]
        except (OSError, zipfile.BadZipFile, ValueError):
            matches = False
        if not matches:
            return _refuse(f"{name} does not match the root's release statement for {newest}")
        constraints = Path(tmp) / "constraints.txt"
        constraints.write_text("".join(f"{r['name']}=={r['version']}\n" for r in statement["requires"]))
        if config.installer == "uv":
            argv = [installer, "tool", "install", "--force", "--constraints", str(constraints), str(wheel)]
        else:
            argv = [installer, "install", "--force", str(wheel), f"--pip-args=--constraint {constraints}"]
        if not _run(argv):
            return _refuse(f"{config.installer} could not install {name}")
    gate.log_event("update", actor="owner", detail={"from": __version__, "to": newest})
    print(f"updated {__version__} -> {newest}")
    return 0


def _run(argv: list[str]) -> bool:
    env = dict(os.environ, GH_PROMPT_DISABLED="1", GH_NO_UPDATE_NOTIFIER="1")
    try:
        return subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, env=env,
                              timeout=TIMEOUT).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False
