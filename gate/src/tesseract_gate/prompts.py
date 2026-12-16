"""Terminal prompts. Everything that asks the owner goes through here, so tests can script the answers."""

from __future__ import annotations

import getpass
import sys


def interactive() -> bool:
    """True when both stdin and stdout are terminals: only then may the gate ask the owner (spec §6.3)."""
    try:
        return bool(sys.stdin and sys.stdin.isatty() and sys.stdout and sys.stdout.isatty())
    except (ValueError, OSError):
        return False


def ask(prompt: str) -> str:
    return input(prompt)


def ask_secret(prompt: str) -> str:
    return getpass.getpass(prompt)


def say(text: str) -> None:
    print(text, file=sys.stderr)
