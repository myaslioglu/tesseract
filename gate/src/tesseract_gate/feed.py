"""The feed repository: git sync with rollback and fork refusal (spec §7.2, §7.5).

A gate remembers, per issuer, the length and tip of the chain it applied, and the last remote head it accepted.
A remote that no longer descends from that head (rewound or rewritten), a chain shorter than remembered
(rollback) or one that differs at a remembered seq (fork) is refused: the gate keeps its state and alerts.
"""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

from . import alerts, clock
from .feedfiles import write_copy
from .home import Home
from .keys import read_pin
from .schema import ParseError, canonical, parse_strict

TIMEOUT = 120


class FeedError(Exception):
    """A git step failed; the message is short and holds no content."""


@dataclass(frozen=True)
class PullResult:
    ok: bool
    problems: tuple[str, ...]


def remembered(home: Home) -> dict[str, tuple[int, str]]:
    try:
        data = parse_strict((home.trust / "chains.json").read_bytes())
        return {issuer: (entry[0], entry[1]) for issuer, entry in data.items()}
    except (OSError, ParseError, TypeError, IndexError, AttributeError):
        return {}


def accepted_head(home: Home) -> str | None:
    try:
        head = (home.trust / "feed_head").read_text().strip()
        return head or None
    except OSError:
        return None


def _write(path: Path, data: bytes) -> None:
    tmp = path.with_name(path.name + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, data)
    finally:
        os.close(fd)
    os.replace(tmp, path)


def _git_env() -> dict[str, str]:
    """git's environment for the feed: no prompts, and git's default pathspec rules whatever the shell sets."""
    env = {k: v for k, v in os.environ.items()
           if k not in ("GIT_GLOB_PATHSPECS", "GIT_NOGLOB_PATHSPECS", "GIT_LITERAL_PATHSPECS", "GIT_ICASE_PATHSPECS")}
    env["GIT_TERMINAL_PROMPT"] = "0"
    return env


class Feed:
    def __init__(self, home: Home, remote: str | None) -> None:
        self.home, self.remote, self.dir = home, remote, home.feed

    def git(self, *args: str, check: bool = True) -> str:
        env = _git_env()
        try:
            result = subprocess.run(["git", "-C", str(self.dir), "-c", "user.name=tesseract-gate",
                                     "-c", "user.email=gate@invalid", *args], capture_output=True, env=env,
                                    timeout=TIMEOUT)
        except subprocess.TimeoutExpired:
            raise FeedError(f"git {args[0]} timed out") from None
        if check and result.returncode != 0:
            message = result.stderr.decode("utf-8", "replace").strip().splitlines()
            raise FeedError(f"git {args[0]}: {message[-1] if message else 'failed'}"[:200])
        return result.stdout.decode("utf-8", "replace").strip()

    def _rev(self, ref: str) -> str | None:
        out = self.git("rev-parse", "--verify", "--quiet", ref, check=False)
        return out or None

    def _is_ancestor(self, older: str, newer: str) -> bool:
        return self._ok("merge-base", "--is-ancestor", older, newer)

    def ensure_repo(self) -> None:
        if not self.remote:
            from .errors import UsageError
            raise UsageError("no feed: set feed_remote in config.toml")
        self.dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not (self.dir / ".git").exists():
            self.git("init", "-q", "-b", "main")
            self.git("remote", "add", "origin", self.remote)
        elif self.git("remote", "get-url", "origin", check=False) != self.remote:
            self.git("remote", "set-url", "origin", self.remote)
        if self._rev("HEAD") is None:
            self.git("fetch", "-q", "origin")
            if self._rev("origin/main"):
                try:
                    self.git("checkout", "-q", "-B", "main", "origin/main")
                except FeedError:
                    raise FeedError("git:clash local files would be overwritten") from None

    def commit(self, message: str) -> bool:
        self.git("add", "-A", "--", ".", ":(exclude,glob)**/*.tmp")
        if self._ok("diff", "--cached", "--quiet"):
            return False
        self.git("commit", "-q", "-m", message)
        return True

    def _chains(self) -> tuple[dict, object, dict]:
        from .gate import load_state
        config, _ = self.home.load_config()
        state, extra = load_state(self.home, config, clock.now())
        return extra["chains"], state.effective, extra

    def _refuse(self, problems: list[str], reset_to: str | None) -> PullResult:
        if reset_to:
            self.git("reset", "-q", "--hard", reset_to, check=False)
        for problem in problems:
            kind = "fork" if problem.startswith("fork") else "feed_error" if problem.startswith("git:") else "rollback"
            alerts.queue_alert(self.home, kind, problem.split(":", 1)[-1], {"problem": problem.split(":", 1)[0]})
        return PullResult(False, tuple(problems))

    def pull(self) -> PullResult:
        try:
            self.ensure_repo()
            self.git("fetch", "-q", "origin")
        except FeedError as exc:
            return PullResult(False, (f"git:{exc}",))
        remote_head = self._rev("origin/main")
        before = self._rev("HEAD")
        last = accepted_head(self.home)
        if remote_head and last and self._rev(last) and not self._is_ancestor(last, remote_head):
            return self._refuse(["not_fast_forward"], None)
        try:
            if remote_head:
                if before is None:
                    self.git("checkout", "-q", "-B", "main", "origin/main")
                elif self._is_ancestor(before, remote_head):
                    self.git("merge", "-q", "--ff-only", "origin/main")
                elif not self._is_ancestor(remote_head, before):
                    try:
                        self.git("rebase", "-q", "origin/main")
                    except FeedError:
                        self.git("rebase", "--abort", check=False)
                        return self._refuse(["git:rebase"], before)
        except FeedError as exc:
            return self._refuse([f"git:{exc}"], before)
        chains, effective, extra = self._chains()
        problems = []
        for issuer, (length, tip) in sorted(remembered(self.home).items()):
            chain = chains.get(issuer)
            have = len(chain.advisories) if chain else 0
            if have < length:
                problems.append(f"rollback:{issuer}")
            elif chain.advisories[length - 1].id != tip:
                problems.append(f"fork:{issuer}")
        if problems:
            return self._refuse(problems, before)
        mem = {issuer: [len(c.advisories), c.advisories[-1].id] for issuer, c in chains.items() if c.advisories}
        _write(self.home.trust / "chains.json", canonical(mem))
        if remote_head:
            _write(self.home.trust / "feed_head", remote_head.encode())
        self._alert_ignored(effective)
        if extra.get("pin_update"):
            from .gate import apply_pin_update
            apply_pin_update(self.home, extra["pin_update"], clock.now())
        try:
            from .attest import alert_mismatches
            from .gate import Gate
            alert_mismatches(Gate.open(self.home, clock.now()))
        except Exception:
            pass
        return PullResult(True, ())

    def _alert_ignored(self, effective) -> None:
        seen_path = self.home.trust / "ignored_seen.json"
        try:
            seen = set(parse_strict(seen_path.read_bytes()))
        except (OSError, ParseError, TypeError):
            seen = set()
        new = [(adv_id, reason) for adv_id, reason in effective.ignored if adv_id not in seen]
        for adv_id, reason in new:
            alerts.queue_alert(self.home, "advisory_ignored", adv_id, {"reason": reason})
        if new:
            _write(seen_path, canonical(sorted(seen | {adv_id for adv_id, _ in new})))

    def publish_own(self) -> None:
        """Copy this machine's certificates into the feed, and the pin as root.pub.json (for reading only). Each copy
        is written whole, never through a folder that is a link; one already there with other bytes is rewritten
        only if it does not parse, as a copy that a crash cut short does not (feedfiles.write_copy)."""
        for cert_file in sorted(self.home.certs.rglob("*.json")):
            write_copy(self.dir, self.dir / "certs" / cert_file.relative_to(self.home.certs), cert_file.read_bytes())
        if self.home.pin_file.exists():
            read_pin(self.home.pin_file)                 # only a pin that reads as one is published
            write_copy(self.dir, self.dir / "root.pub.json", self.home.pin_file.read_bytes())

    def _ok(self, *args: str) -> bool:
        env = _git_env()
        try:
            return subprocess.run(["git", "-C", str(self.dir), *args], capture_output=True, env=env,
                                  timeout=TIMEOUT).returncode == 0
        except subprocess.TimeoutExpired:
            return False

    def push(self, message: str = "tesseract-gate: publish") -> PullResult:
        try:
            self.ensure_repo()
            self.publish_own()
            self.commit(message)
        except FeedError as exc:
            return PullResult(False, (f"git:{exc}",))
        for _ in range(2):
            result = self.pull()
            if not result.ok:
                return result
            if self._rev("HEAD") is None:
                return PullResult(True, ())
            if self._ok("push", "-q", "origin", "HEAD:main"):
                self.git("fetch", "-q", "origin")
                _write(self.home.trust / "feed_head", (self._rev("origin/main") or "").encode())
                return PullResult(True, ())
        return PullResult(False, ("git:push rejected twice",))
