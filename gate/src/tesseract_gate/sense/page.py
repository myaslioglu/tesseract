"""The text layer of the reports: how a line is written, folded and listed, and how times and numbers read.

Nothing here knows the record or an event. A page is a list of lines, and `folded` folds one that is wider than WIDTH at
a space, never inside a quoted text. A text from outside (a path, a name, an address, a reason) reaches a page only
through `quoted`: escaped, cut in the middle, and in quotes that it cannot end itself. `word` and `digest` let through
without quotes what was found to be a short lower-case name, as the code's own sets have them, or a hash. Days and times
are UTC.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Iterator, Sequence

from tesseract_gate.prompts import visible

from .evaluate import day_of, utc

HOUR = 3600
WIDTH = 80                      # columns of a line: a terminal window as it opens
TEXT = WIDTH - 13               # columns of a text from outside, before it is cut: what stands beside it at most is an
                                # indentation of 8, its quotes, and `(`, `)` and `,`
LIST_AT_MOST = 20               # items a list of `report` shows before it says how many more there are
_WORD = re.compile(r"[a-z][a-z_-]{0,31}")
_DIGEST = re.compile(r"[0-9a-f]{16,}")
# What a fold keeps whole: a word, a quoted text with its spaces, a time, and the page's own words in parentheses.
_TOKEN = re.compile(r'(\s*)((?:"[^"]*"|\([^()"]{1,40}\)|[0-9-]{10} [0-9:]{5} UTC|[^\s"])+)')


def _columns(text: str) -> int:
    """What a text takes on a terminal, at most: a mark that joins the letter before it is counted too."""
    return sum(2 if unicodedata.east_asian_width(ch) in "WF" else 1 for ch in text)


def _marks(letters: Iterable[str]) -> Iterator[str]:
    """Each letter as it is shown: what a terminal would obey as an escape (tabs too), and a quote as one."""
    for letter in letters:
        yield visible(letter).replace("\t", "\\x09").replace('"', "\\x22")


def _fitting(marks: Iterable[str], room: int) -> list[str]:
    taken = []
    for mark in marks:
        room -= _columns(mark)
        if room < 0:
            break
        taken.append(mark)
    return taken


def quoted(value: object) -> str:
    """The one way a text from outside is printed: escaped, in quotes, and with its own quotes as escapes, so that its
    end is visible. One wider than TEXT columns keeps its head and its tail, and its full length stands behind the
    quotes. The tail says which file a path leads to, and gets a little more room. No escape is cut in two."""
    text = str(value)
    marks = list(_marks(text[:TEXT + 1]))                  # a letter takes a column at least: no more can fit
    if _columns("".join(marks)) <= TEXT:
        return f'"{"".join(marks)}"'
    head = _fitting(marks, TEXT // 2 - 1)
    tail = _fitting(_marks(reversed(text)), TEXT - TEXT // 2)
    return f'"{"".join(head)}…{"".join(reversed(tail))}" ({len(text)} characters)'


def word(value: object) -> str:
    """A name from one of the code's own sets (a class, a location, a change, a reason, a fact, also one this version
    does not know) as it is, `unknown` for none, and anything else as a text from outside."""
    if value is None or value == "":
        return "unknown"
    return value if isinstance(value, str) and _WORD.fullmatch(value) else quoted(value)


def digest(text: str) -> str:
    """The beginning of a hash, which is enough to compare; anything else as a text from outside."""
    return text[:16] if _DIGEST.fullmatch(text) else quoted(text)


def _fold(line: str) -> list[str]:
    """A line as rows no wider than WIDTH. A row ends after a comma or a semicolon when what follows then fits, else at
    the last space, and the next one stands four columns further in."""
    if _columns(line) <= WIDTH:
        return [line]
    hang = " " * (len(line) - len(line.lstrip()) + 4)
    rows, row, comma = [], "", 0
    for space, token in _TOKEN.findall(line):
        if row and _columns(row + space + token) > WIDTH:
            rest = hang + (row[comma:] + space + token).lstrip()
            cut = comma if comma > WIDTH // 3 and _columns(rest) <= WIDTH else len(row)
            rows.append(row[:cut])
            row, comma = hang + (row[cut:] + space + token).lstrip(), 0
        else:
            row += space + token
        if token.endswith((",", ";")):
            comma = len(row)
    return [*rows, row]


def folded(lines: Iterable[str]) -> str:
    return "\n".join(row for line in lines for row in _fold(line))


def counted(count: int, noun: str) -> str:
    return f"{count} {noun}" if count == 1 else f"{count} {noun}s"


def listed(items: Sequence[Sequence[str]], every: bool) -> list[str]:
    """The lines of a list. An item is a line with the lines that belong to it: LIST_AT_MOST counts items."""
    shown = items if every else items[:LIST_AT_MOST]
    lines = [line for item in shown for line in item]
    if len(shown) < len(items):
        indent = " " * (len(items[0][0]) - len(items[0][0].lstrip()))
        lines.append(f"{indent}... and {len(items) - len(shown)} more (--all lists them)")
    return lines


# --- times and numbers -----------------------------------------------------------------------------------------------

def clock(ts: int) -> str:
    at = utc(ts)
    return f"{at.tm_hour:02d}:{at.tm_min:02d}"


def date(ts: int) -> str:
    return f"{day_of(ts)} {clock(ts)}"


def when(ts: int) -> str:
    return f"{date(ts)} UTC"


def span(seconds: int) -> str:
    minutes, hours = round(seconds / 60), round(seconds / HOUR)
    if seconds < 120:
        return f"{seconds} s"
    if minutes < 120:
        return f"{minutes} min"
    if minutes < 2 * 24 * 60:
        return f"{minutes // 60} h {minutes % 60} min"
    return f"{hours // 24} days" + (f" {hours % 24} h" if hours % 24 else "")
