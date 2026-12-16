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


def visible(text: object) -> str:
    """Text that is safe to show: whatever a terminal would obey (control characters, bidi and other format
    characters, the lone surrogates of a name that is not UTF-8) is shown as an escape such as \\x1b. Tabs stay."""
    out = []
    for ch in str(text):
        if ch == "\t" or ch.isprintable():
            out.append(ch)
        else:
            code = ord(ch)
            out.append(f"\\x{code:02x}" if code < 0x100 else f"\\u{code:04x}" if code < 0x10000 else f"\\U{code:08x}")
    return "".join(out)
