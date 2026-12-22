"""The text layer of the reports by itself (`page`): quotes, words, folds, lists, times.

What becomes of a text from outside in every place where a command shows one is tested in test_sense_reports.py.
"""

from __future__ import annotations

import random
import unicodedata

import pytest
from sense_helpers import D0, unfolded

from tesseract_gate.sense import page

HOUR, DAY = 3600, 86_400


def rows(lines, whole=False):
    """Lines as the page prints them."""
    return page.folded(lines, whole).splitlines()


def columns(row):
    return sum(2 if unicodedata.east_asian_width(ch) in "WF" else 1 for ch in row)


def test_a_long_text_is_cut_in_the_middle_and_its_end_stays_visible():
    path = "/Users/someone/" + "deep/" * 60 + "tool"
    assert rows([page.quoted(path)]) == [f'"{path[:32]}…{path[-34:]}"', f"    ({len(path)} characters)"]
    assert rows([page.quoted("y" * 67)]) == [f'"{"y" * 67}"']                         # sixty-seven columns are not cut
    assert rows([page.quoted("y" * 67 + "z")]) == [f'"{"y" * 32}…{"y" * 33}z"', "    (68 characters)"]
    assert rows([page.quoted("漢" * 34)]) == [f'"{"漢" * 16}…{"漢" * 17}"', "    (34 characters)"]   # two columns each
    assert rows([page.quoted("漢" * 33)]) == [f'"{"漢" * 33}"']
    escapes = rows([page.quoted("ab" + "\x1b" * 40)])                    # one is not cut in two, at either end
    assert escapes == ['"ab' + "\\x1b" * 7 + "…" + "\\x1b" * 8 + '"', "    (42 characters)"]
    assert rows([page.quoted("\\x1b" * 20)])[1] == "    (80 characters)"          # a text that looks like one is counted so


def test_a_whole_page_cuts_no_text():
    """It goes on over as many rows as it needs, one column behind its quote, and its length stands behind it as on a
    page that cuts it."""
    path = "/Users/someone/" + "deep/" * 40 + "tool"
    line = f"  09:00  would alert  code 0123456789abcdef at {page.quoted(path)}, score 80: new_code"
    assert rows([line], whole=True) == [
        "  09:00  would alert  code 0123456789abcdef at", f'      "{path[:70]}', f"       {path[70:140]}",
        f"       {path[140:210]}", f'       {path[210:]}" ({len(path)} characters), score 80: new_code']
    assert rows([page.quoted("y" * 67)], whole=True) == [f'"{"y" * 67}"']
    assert rows([page.quoted("y" * 78)], whole=True) == [f'"{"y" * 78}"', "    (78 characters)"]          # a row is enough
    assert rows([f"    names ({page.quoted('z' * 90)}), label"], whole=True) == [
        "    names", f'        ("{"z" * 67}', f'         {"z" * 23}" (90 characters)), label']


def test_a_break_inside_a_text_hides_nothing_of_it():
    """No escape is broken, and no row ends or begins with a space of the text: nobody would see it there. Between two
    words it goes a letter or two back; a longer run of spaces shows the one at the break as an escape."""
    escapes = "a" * 66 + "\x1b" * 20
    assert rows([page.quoted(escapes)], whole=True) == [
        '"' + "a" * 66 + "\\x1b" * 2, "     " + "\\x1b" * 18 + '"', "    (86 characters)"]
    for before in range(70, 78):
        first, *rest = rows([page.quoted("b" * before + " " + "c" * 40)], whole=True)
        assert first[-1] != " " and rest[0][:6] == "     " + rest[0][5] and "\\x20" not in first + rest[0]
    wide = rows([page.quoted("d" * 60 + " " * 60 + "e")], whole=True)
    assert wide == ['"' + "d" * 60 + " " * 15 + "\\x20", "     \\x20" + " " * 43 + 'e" (121 characters)']


def test_a_whole_text_can_be_put_together_again():
    dice, letters = random.Random(4), "ab/. -漢é\x1b\u202e\U000e0041\"\t"
    for _ in range(2000):
        text = page.quoted("".join(dice.choices(letters, k=dice.randrange(68, 400))))
        line = f"{dice.choice(['', '  ', '    names ', '    x ('])}{text}, label {page.quoted('short')}"
        shown = rows([line], whole=True)
        assert max(map(columns, shown)) <= 80 and [row.rstrip() for row in shown] == shown
        assert [row.replace("\\x20", " ") for row in unfolded("\n".join(shown))] == [line]


def test_a_quoted_text_cannot_end_its_own_quotes():
    label = 'com.example.sync", starts "/usr/libexec/syncd" (system)'                       # as if it were the page's
    assert rows([f'    starts "/Users/someone/implant" (user_writable), label {page.quoted(label)}']) == [
        '    starts "/Users/someone/implant" (user_writable),',
        '        label "com.example.sync\\x22, starts \\x22/usr/libexec/syncd\\x22 (system)"']


def test_a_row_ends_where_the_line_may_be_read_on():
    """After a comma or a semicolon when the rest then fits, else at the last space; never inside a text from outside, a
    time or the page's own words in parentheses. What goes on stands four columns further in."""
    path = "/Users/someone/Library/LaunchAgents/com.example.helper.plist"
    assert rows([f'  09:00  would alert  startup item "{path}", score 80: startup_new, startup_unreadable']) == [
        "  09:00  would alert  startup item",
        f'      "{path}",', "      score 80: startup_new, startup_unreadable"]
    assert rows(['  09:00  would alert  code 0123456789abcdef at "/Applications/Tool", score 80: new_code']) == [
        '  09:00  would alert  code 0123456789abcdef at "/Applications/Tool",', "      score 80: new_code"]
    assert rows(["x" * 60 + " (new source, noticed)"]) == ["x" * 60, "    (new source, noticed)"]
    assert rows(["x" * 60 + " 2027-01-15 09:00 UTC"]) == ["x" * 60, "    2027-01-15 09:00 UTC"]
    assert rows([f'    names "{"a b " * 16}" (unknown)']) == [f'    names "{"a b " * 16}"', "        (unknown)"]
    assert rows(["x" * 80, "x" * 39 + " " + "y" * 40]) == ["x" * 80, "x" * 39 + " " + "y" * 40]    # eighty columns fit
    assert rows(["x" * 39 + " " + "y" * 41]) == ["x" * 39, "    " + "y" * 41]
    assert rows(["x" * 39 + " " + "y" * 40 + " z"]) == ["x" * 39 + " " + "y" * 40, "    z"]


def test_what_a_terminal_obeys_is_shown_as_an_escape():
    assert page.quoted('a\tb\x1b[2J\n\u202e"') == '"a\\x09b\\x1b[2J\\x0a\\u202e\\x22"'
    assert page.quoted(7) == '"7"' and page.quoted(["a", "b"]) == '"[\'a\', \'b\']"'             # whatever was stored


def test_only_a_short_name_and_a_hash_go_without_quotes():
    assert [page.word(value) for value in ("user_writable", "not-a-plist", "a" * 32)] == [
        "user_writable", "not-a-plist", "a" * 32]
    assert [page.word(value) for value in (None, "")] == ["unknown", "unknown"]                    # never a quiet value
    for value in ("a" * 33, "Downloads", "two words", "a\n", "1st", "(system)", 7, True, ["guarded"]):
        assert page.word(value) == page.quoted(value) != str(value)
    assert page.digest("0123456789abcdef" * 4) == page.digest("0123456789abcdef") == "0123456789abcdef"
    for value in ("0123456789abcde", "0123456789ABCDEF", "0123456789abcdef\n", "not hex, but long enough"):
        assert page.digest(value) == page.quoted(value)


def test_a_list_counts_items_and_says_how_many_it_left_out():
    items = [[f"  item {n}", "    its second line"] for n in range(21)]
    assert page.listed(items, every=True) == [line for item in items for line in item]
    assert page.listed(items[:20], every=False) == page.listed(items[:20], every=True)
    assert page.listed(items, every=False)[-2:] == ["    its second line", "  ... and 1 more (--all lists them)"]
    assert page.listed([["    deeper"]] * 30, every=False)[-1] == "    ... and 10 more (--all lists them)"
    assert page.listed([], every=False) == []


def test_a_count_agrees_with_its_noun():
    assert [page.counted(n, "event") for n in (0, 1, 2)] == ["0 events", "1 event", "2 events"]


def test_a_time_is_utc_to_the_minute():
    ts = D0 + 9 * HOUR + 5 * 60 + 59
    assert (page.clock(ts), page.date(ts), page.when(ts)) == ("09:05", "2027-01-15 09:05", "2027-01-15 09:05 UTC")
    for tell in (page.clock, page.date, page.when):
        with pytest.raises(ValueError):
            tell(10 ** 17)                                             # a stamp that fits no clock


@pytest.mark.parametrize("seconds, words", [
    (0, "0 s"), (119, "119 s"), (120, "2 min"), (119 * 60, "119 min"), (2 * HOUR, "2 h 0 min"), (90_000, "25 h 0 min"),
    (2 * DAY - 60, "47 h 59 min"), (2 * DAY, "2 days"), (2 * DAY + HOUR, "2 days 1 h"), (10 * DAY - 60, "10 days")])
def test_a_span_is_told_as_a_person_would(seconds, words):
    assert page.span(seconds) == words
