"""The gate's home and its config.toml (spec §12). The config holds local facts and only stricter policy."""

from __future__ import annotations

import os
import re
import stat
import tomllib
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Mapping

from .checks.secrets import ScanLimits
from .schema import LABEL_RE

DEFAULT_INTERPRETERS: dict[str, tuple[str, ...]] = {".py": ("python3",), ".sh": ("/bin/sh",), ".bash": ("bash",),
                                                    ".zsh": ("zsh",)}
_DIRS = ("trust", "trust/certs", "trust/local", "keys", "feed", "log", "quarantine", "inbox", "inbox/accepted", "sigs",
         "alerts", "run")
_KNOWN = {"machine", "feed_remote", "inbox", "alerts", "redact_names", "release_repo", "installer", "interpreters",
          "scan", "policy"}
_GITHUB = re.compile(r"^(?:git@github\.com:|https://github\.com/|ssh://git@github\.com/)([^/\s]+)/([^/\s]+?)(?:\.git)?/?$")


class ConfigError(Exception):
    """config.toml cannot be used as written."""


@dataclass(frozen=True)
class Config:
    machine: str | None
    feed_remote: str | None
    inbox: Path
    interpreters: Mapping[str, tuple[str, ...]]
    scan: ScanLimits
    alerts: bool
    redact_names: bool
    release_repo: str | None
    installer: str
    local_policy: Mapping[str, object] = field(default_factory=dict)


def github_repo(remote: str | None) -> str | None:
    """owner/repo of a GitHub remote URL, else None."""
    if not isinstance(remote, str):
        return None
    m = _GITHUB.match(remote.strip())
    return f"{m.group(1)}/{m.group(2)}" if m else None


def _expect(value: object, kind: type, name: str) -> object:
    if not isinstance(value, kind) or (kind is int and isinstance(value, bool)):
        raise ConfigError(f"{name} must be a {kind.__name__}")
    return value


@dataclass(frozen=True)
class Home:
    root: Path

    @classmethod
    def locate(cls, environ: Mapping[str, str] = os.environ) -> Home:
        value = environ.get("GATE_HOME")
        return cls(Path(value).expanduser() if value else Path.home() / ".tesseract-gate")

    config_file = property(lambda self: self.root / "config.toml")
    trust = property(lambda self: self.root / "trust")
    certs = property(lambda self: self.root / "trust" / "certs")
    local = property(lambda self: self.root / "trust" / "local")
    pin_file = property(lambda self: self.root / "trust" / "root.json")
    keys = property(lambda self: self.root / "keys")
    feed = property(lambda self: self.root / "feed")
    log_dir = property(lambda self: self.root / "log")
    quarantine = property(lambda self: self.root / "quarantine")
    inbox = property(lambda self: self.root / "inbox")
    accepted = property(lambda self: self.root / "inbox" / "accepted")
    sigs = property(lambda self: self.root / "sigs")
    alerts = property(lambda self: self.root / "alerts")
    run = property(lambda self: self.root / "run")

    def ensure(self) -> None:
        for rel in ("",) + _DIRS:
            path = self.root / rel
            path.mkdir(mode=0o700, parents=True, exist_ok=True)
            os.chmod(path, 0o700)

    def permission_problems(self) -> list[str]:
        """What is wrong with the home's modes, owners and links; nothing is fixed silently (spec §11)."""
        problems: list[str] = []
        for name in ("", "keys", "trust", "log"):
            if (self.root / name).is_symlink():
                problems.append(f"symlink:{name or 'home'}")
        try:
            st = self.root.lstat()
        except FileNotFoundError:
            return ["home_missing"]
        if stat.S_IMODE(st.st_mode) != 0o700:
            problems.append("home_mode")
        if st.st_uid != os.getuid():
            problems.append("home_owner")
        if self.keys.is_dir() and not self.keys.is_symlink():
            for entry in sorted(self.keys.iterdir()):
                rel = f"keys/{entry.name}"
                info = entry.lstat()
                if stat.S_ISLNK(info.st_mode):
                    problems.append(f"symlink:{rel}")
                    continue
                if stat.S_IMODE(info.st_mode) != 0o600:
                    problems.append(f"mode:{rel}")
                if info.st_uid != os.getuid():
                    problems.append(f"owner:{rel}")
        return problems

    def load_config(self) -> tuple[Config, list[str]]:
        warnings: list[str] = []
        data: dict = {}
        if self.config_file.exists():
            try:
                data = tomllib.loads(self.config_file.read_text(encoding="utf-8"))
            except (tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
                raise ConfigError(f"config.toml: {exc}") from None
            except OSError as exc:
                raise ConfigError(f"config.toml cannot be read: {exc.strerror or exc}") from None
        for name in sorted(set(data) - _KNOWN):
            warnings.append(f"config.toml: unknown key {name!r} ignored")

        machine = data.get("machine")
        if machine is not None and (not isinstance(machine, str) or not LABEL_RE.fullmatch(machine)):
            raise ConfigError("machine must be a label like 'laptop' (lowercase letters, digits, '-')")
        feed_remote = data.get("feed_remote")
        if feed_remote is not None:
            _expect(feed_remote, str, "feed_remote")
        inbox = Path(_expect(data["inbox"], str, "inbox")).expanduser() if "inbox" in data else self.inbox
        alerts = _expect(data.get("alerts", True), bool, "alerts")
        redact = _expect(data.get("redact_names", False), bool, "redact_names")
        release_repo = data.get("release_repo")
        if release_repo is not None:
            _expect(release_repo, str, "release_repo")
        else:
            release_repo = github_repo(feed_remote)
        installer = data.get("installer", "uv")
        if installer not in ("uv", "pipx"):
            raise ConfigError("installer must be 'uv' or 'pipx'")

        interpreters = dict(DEFAULT_INTERPRETERS)
        for ext, argv in _expect(data.get("interpreters", {}), dict, "interpreters").items():
            if not ext.startswith(".") or not isinstance(argv, list) or not argv \
                    or not all(isinstance(a, str) and a for a in argv):
                raise ConfigError(f"interpreters: {ext!r} must map an extension like '.py' to a list of strings")
            interpreters[ext] = tuple(argv)

        scan_values = {}
        known_scan = {f.name for f in fields(ScanLimits)}
        for name, value in _expect(data.get("scan", {}), dict, "scan").items():
            if name not in known_scan:
                warnings.append(f"config.toml: unknown scan key {name!r} ignored")
                continue
            if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
                raise ConfigError(f"scan.{name} must be a positive integer")
            scan_values[name] = value

        policy = dict(_expect(data.get("policy", {}), dict, "policy"))
        return (Config(machine, feed_remote, inbox, interpreters, ScanLimits(**scan_values), alerts, redact,
                       release_repo, installer, policy), warnings)
