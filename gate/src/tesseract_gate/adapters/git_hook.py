"""The pre-push hook (spec §8): scan what each pushed commit adds, block a stopping finding, sign nothing."""

from __future__ import annotations

import os
import re
import subprocess
from dataclasses import replace
from pathlib import Path
from typing import Iterable

from .. import prompts
from ..checks import Finding
from ..checks.secrets import scan_bytes
from ..decide import Facts, Request
from ..errors import UsageError

HOOK_MARK = "# tesseract-gate pre-push hook v1"
EXIT_OK, EXIT_DENIED, EXIT_UNHEALTHY = 0, 20, 23
_HUNK = re.compile(rb"^@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
_ZEROS = re.compile(r"^0+$")


def _git(repo: Path, *args: str) -> bytes:
    return subprocess.run(["git", "-C", str(repo), "-c", "core.quotePath=false", *args], check=True,
                          capture_output=True).stdout


def _known(repo: Path, sha: str) -> bool:
    return subprocess.run(["git", "-C", str(repo), "cat-file", "-e", f"{sha}^{{commit}}"],
                          capture_output=True).returncode == 0


def install_hook(repo: Path) -> int:
    hooks = Path(_git(Path(repo), "rev-parse", "--git-path", "hooks").decode().strip())
    if not hooks.is_absolute():
        hooks = Path(repo) / hooks
    hooks.mkdir(parents=True, exist_ok=True)
    target = hooks / "pre-push"
    if target.exists() and HOOK_MARK not in target.read_text(errors="replace"):
        raise UsageError(f"{target} exists and is not the gate's hook; it was left alone")
    from ..newfile import replace_whole                  # a new file under a random name, then renamed onto the hook
    replace_whole(target, f'#!/bin/sh\n{HOOK_MARK}\nexec gate hook pre-push "$@"\n'.encode(), 0o755)
    print(f"installed {prompts.visible(target)}")
    return EXIT_OK


def _added_lines(diff: bytes) -> dict[str, list[tuple[int, bytes]]]:
    """path -> [(new line number, added line)] from a unified=0 patch.

    A hunk's header says how many old and new lines follow, and every one of them is read as a hunk line, so an
    added line whose text starts with "++ " is scanned rather than taken for a file header.
    """
    out: dict[str, list[tuple[int, bytes]]] = {}
    path, line_no, old_left, new_left = None, 0, 0, 0
    for raw in diff.split(b"\n"):
        if old_left > 0 or new_left > 0:
            if raw.startswith(b"\\"):                      # "\ No newline at end of file"
                continue
            if raw.startswith(b"-"):
                old_left -= 1
            elif raw.startswith(b"+"):
                new_left -= 1
                if path is not None:
                    out.setdefault(path, []).append((line_no, raw[1:]))
                line_no += 1
            else:                                           # a context line, should a patch carry any
                old_left, new_left, line_no = old_left - 1, new_left - 1, line_no + 1
            continue
        if raw.startswith(b"+++ "):
            target = raw[4:]
            path = None if target == b"/dev/null" else os.fsdecode(target[2:] if target.startswith(b"b/") else target)
            continue
        m = _HUNK.match(raw)
        if m:
            old_left = int(m.group(1)) if m.group(1) is not None else 1
            line_no = int(m.group(2))
            new_left = int(m.group(3)) if m.group(3) is not None else 1
    return out


def _commit_findings(repo: Path, commit: str, key: bytes) -> list[Finding]:
    short = commit[:7]
    found: list[Finding] = []
    seen: set[tuple[str, str, str | None]] = set()
    # -m: a merge commit is compared with each parent, so what its conflict resolution adds is scanned too
    patch = _git(repo, "diff-tree", "-r", "-m", "-p", "--unified=0", "--no-color", "--root", "--no-commit-id", commit)
    for path, lines in _added_lines(patch).items():
        joined = b"\n".join(text for _, text in lines)
        for f in scan_bytes(joined, name="", key=key):
            k = int(f.location.rsplit(" ", 1)[1])
            _add(found, seen, replace(f, location=f"commit {short} {path} line {lines[k - 1][0]}"))
    names = _git(repo, "diff-tree", "-r", "-m", "--name-only", "--diff-filter=A", "--root", "--no-commit-id", commit)
    for name in filter(None, names.decode("utf-8", "surrogateescape").split("\n")):
        for f in scan_bytes(b"", name=name, key=key):
            _add(found, seen, replace(f, location=f"commit {short} {name} name"))
    return found


def _add(found: list[Finding], seen: set, finding: Finding) -> None:
    """A merge compared with two parents shows the same added line twice; report it once."""
    mark = (finding.rule, finding.location, finding.keyed)
    if mark not in seen:
        seen.add(mark)
        found.append(finding)


def pre_push(gate, remote: str, url: str, lines: Iterable[str], repo: Path) -> int:
    repo = Path(repo)
    refs: list[str] = []
    findings: list[Finding] = []
    key = gate.override_key() if gate.state.healthy else b""
    for line in lines:
        parts = line.split()
        if len(parts) != 4:
            continue
        local_ref, local_sha, _, remote_sha = parts
        refs.append(local_ref)
        if _ZEROS.match(local_sha) or not gate.state.healthy:
            continue
        try:
            if _ZEROS.match(remote_sha) or not _known(repo, remote_sha):
                # a new branch, or a remote tip this clone never fetched: what no remote branch has yet
                listed = _git(repo, "rev-list", local_sha, "--not", f"--remotes={remote}")
            else:
                listed = _git(repo, "rev-list", f"{remote_sha}..{local_sha}")
            for commit in listed.decode().split():
                findings.extend(_commit_findings(repo, commit, key))
        except subprocess.CalledProcessError as exc:
            message = exc.stderr.decode("utf-8", "replace").strip().splitlines() if exc.stderr else []
            prompts.say("push blocked: git could not list what this push sends"
                        + (f" ({prompts.visible(message[-1][:160])})" if message else ""))
            return EXIT_DENIED
    request = Request("git", "out", "commits", f"{remote} {' '.join(refs)}".strip(), b"", None)
    decision = gate.check(request, facts=Facts(None, None, tuple(findings)), actor="hook")
    if decision.verdict == "allow":
        return EXIT_OK
    if "unhealthy" in decision.reasons:
        prompts.say("push blocked: the gate is unhealthy (" + ", ".join(gate.state.health) + ")")
        return EXIT_UNHEALTHY
    for f in decision.findings:
        if f.severity == "stop":
            prompts.say(f"{f.rule} at {prompts.visible(f.location)} [id {f.display_id}]")
            if f.overridable:
                prompts.say(f"  if it is not a secret: gate out --override {f.display_id}")
    prompts.say("push blocked: " + ", ".join(decision.reasons))
    return EXIT_DENIED
