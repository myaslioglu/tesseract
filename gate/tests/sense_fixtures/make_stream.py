"""Makes `stream.json`: ten days of a Mac that does not exist, as the events that the cell's organs would give.

    python tests/sense_fixtures/make_stream.py        writes the file beside this one

The people, the programs and the hashes are made up, and the addresses are those kept for documentation. There is no
chance in it: the same code writes the same bytes. `events(40)` goes on for a month more; the test that needs that one
makes it anew.

What happens, by day, the first being day 0:

- every day: the owner signs in at the desk, a terminal and an updater start, a tool of the owner's own sends some
  notes, launchd runs a backup script, and from day 3 on an editor is used. All of it is new once, on days 0 to 3;
- days 2, 5 and 7: a package is installed and used; on day 2 a visitor comes to a local web server;
- day 3: the listing of the connections fails once;
- day 4: a script from the downloads folder is run by the system's Python and connects out;
- day 5: a sign-in from a place never seen;
- day 6: a program from the downloads folder is started and connects out, launchd starts it once more, and a minute
  after that its startup item is noticed;
- day 7: the owner removes that program and its item; the gate is upgraded;
- day 8: a new startup item that cannot be read;
- day 10: a new program is started in the morning and connects out only in the evening;
- day 36: the updater, whose startup item is as old as the record, is replaced by code that nobody signed.

The observer asks each organ again when its interval has passed, counted from the morning's start: the executions every
2 seconds, the connections every 15, the startup items every 60, the gate's files every 300 and the sign-ins every 600.
So an event stands at a time at which its organ is asked, and what several organs say in one second stands in the order
in which they are asked.
"""

from __future__ import annotations

import calendar
import hashlib
import json
import time
from pathlib import Path

FILE = Path(__file__).with_name("stream.json")
DAY, HOUR, MINUTE = 86_400, 3600, 60
DAY0 = calendar.timegm((2027, 3, 1, 0, 0, 0))              # a Monday
DAYS = 10
HOME = "/Users/alice"
ORDER = ("exec_end", "exec_start", "connection", "startup_item", "gate_file", "signin", "organ_failure")


def _hash(name: str, digits: int) -> str:
    return hashlib.sha256(name.encode()).hexdigest()[:digits]


def _program(cls: str, name: str, location: str, path: str, *, own: bool = True) -> dict:
    """Local code is known by its hash; what it calls itself is no more than a claim."""
    subject = {"platform": f"program:platform:com.example.{name}", "local": f"program:code:{_hash(name, 40)}",
               "team": f"program:team:EXAMPLE123:com.example.{name}"}[cls]
    return {"subject": subject, "cls": cls, "cdhash": _hash(name, 40), "location": location, "path": path, "own": own,
            "claimed_identifier": name if cls == "local" else None}


def _script(path: str, location: str, *, read: bool) -> dict:
    """A script as the organ tells it: one that the cell may not open is known by its path, and its place is not."""
    return {"script": f"script:sha256:{_hash(path, 64)}" if read else f"script:path:{path}", "script_how": "identifier",
            "script_path": path, "script_location": location, "script_checked": read}


NO_SCRIPT = {"script": None, "script_how": None, "script_path": None, "script_location": None, "script_checked": False}
LAUNCHD = _program("platform", "launchd", "system", "/sbin/launchd", own=False)
TERMINAL = _program("platform", "terminal", "system", "/System/Applications/Terminal.app/Contents/MacOS/Terminal")
PYTHON = _program("platform", "python", "system", "/usr/bin/python3")
UPDATER = _program("team", "updater", "applications", "/Applications/Editor.app/Contents/Helpers/updater")
UNSIGNED_UPDATER = _program("local", "updater from elsewhere", UPDATER["location"], UPDATER["path"])
EDITOR = _program("team", "editor", "applications", "/Applications/Editor.app/Contents/MacOS/Editor")
NOTES = _program("local", "send-notes", "user_writable", f"{HOME}/bin/send-notes")
CONVERTER = _program("local", "converter", "downloads", f"{HOME}/Downloads/converter/converter")
GAME = _program("local", "game", "user_writable", f"{HOME}/games/game")
BACKUP = _script(f"{HOME}/bin/backup.py", "user_writable", read=True)
CONVERT = _script(f"{HOME}/Downloads/convert.py", "unknown", read=False)


class Mac:
    """What the organs notice, in the order in which it is written down here."""

    def __init__(self) -> None:
        self.events: list[dict] = []
        self.pids: dict[str, tuple[int, int]] = {}         # what runs: subject -> pid, start
        self.last_pid = 500

    def say(self, ts: int, kind: str, subject: str, /, **attrs: object) -> None:
        self.events.append({"ts": ts, "kind": kind, "subject": subject, "attrs": attrs})

    def start(self, ts: int, program: dict, parent: dict = LAUNCHD, script: dict = NO_SCRIPT) -> None:
        self.last_pid += 1
        self.pids[program["subject"]] = pid, _ = (1 if program is LAUNCHD else self.last_pid), ts
        ppid = 0 if program is LAUNCHD else self.pids[parent["subject"]][0]
        self.say(ts, "exec_start", program["subject"], exec=f"{pid}.{ts}000000.1", cls=program["cls"],
                 cdhash=program["cdhash"], claimed_identifier=program["claimed_identifier"],
                 location=program["location"], path=program["path"], ppid=ppid,
                 parent=parent["subject"] if ppid else None, own=program["own"], launchd_child=ppid == 1,
                 responsible=(program if ppid == 1 else parent)["subject"] if program["own"] else None,
                 self=False, **script)

    def _execution(self, program: dict) -> str:
        pid, started = self.pids[program["subject"]]
        return f"{pid}.{started}000000.1"

    def end(self, ts: int, program: dict) -> None:
        self.say(ts, "exec_end", program["subject"], exec=self._execution(program), while_down=False)
        del self.pids[program["subject"]]

    def connect(self, ts: int, program: dict, remote: str, direction: str = "out", script: dict = NO_SCRIPT) -> None:
        """A connection belongs to the script, when the program runs one."""
        self.say(ts, "connection", script["script"] or program["subject"], exec=self._execution(program), remote=remote,
                 proto="TCP", direction=direction)

    def item(self, ts: int, path: str, change: str, program: str | None, *, scope: str = "user-agent",
             script: str | None = None, location: str = "unknown", why: str | None = None) -> None:
        """`followed` is false for a program in a folder that the system guards: the cell does not look there."""
        self.say(ts, "startup_item", f"startup:{path}", change=change, scope=scope, readable=why is None, why=why,
                 label=None if program is None else path.rpartition("/")[2].removesuffix(".plist"), program=program,
                 program_location=location, script=script, inline=False,
                 followed=program is None or not program.startswith(f"{HOME}/Downloads/"))

    def sign_in(self, ts: int, source: str = "(local)", tty: str = "console") -> None:
        """Noticed two minutes later. The tool prints the minute of the sign-in, in UTC and without a year."""
        at = time.gmtime(ts - 2 * MINUTE)
        when = f"{time.strftime('%a %b', at)} {at.tm_mday:2d} {time.strftime('%H:%M', at)}"
        self.say(ts, "signin", f"signin:alice@{source}", tty=tty, when=when)

    def one_run(self, ts: int, program: dict, remote: str, parent: dict = LAUNCHD, script: dict = NO_SCRIPT) -> None:
        """It starts, connects out and ends."""
        self.start(ts, program, parent, script)
        self.connect(ts + 15, program, remote, script=script)
        self.end(ts + 30, program)


UPDATER_ITEM = "/Library/LaunchAgents/com.example.updater.plist"
BACKUP_ITEM = f"{HOME}/Library/LaunchAgents/com.example.backup.plist"
CONVERTER_ITEM = f"{HOME}/Library/LaunchAgents/com.example.converter.plist"


def _a_day(mac: Mac, day: int) -> None:
    """The ordinary day, and what it has of its own between noon and evening. No two begin at quite the same minute."""
    morning = DAY0 + day * DAY + 7 * HOUR + (30 + day * 7 % 20) * MINUTE

    def at(hours: int, minutes: int = 0) -> int:
        """So long after the morning's start: a time at which every organ is asked."""
        assert minutes % 10 == 0
        return morning + hours * HOUR + minutes * MINUTE

    updater, server = (UPDATER, "192.0.2.10:443") if day < 36 else (UNSIGNED_UPDATER, "203.0.113.36:443")
    if day == 0:
        mac.start(morning, LAUNCHD)
        mac.item(morning, UPDATER_ITEM, "new", UPDATER["path"], scope="system-agent", location=UPDATER["location"])
        mac.item(morning, BACKUP_ITEM, "new", PYTHON["path"], script=BACKUP["script_path"], location=PYTHON["location"])
    mac.sign_in(morning)
    mac.start(morning, updater)
    mac.start(morning + 2, TERMINAL)
    mac.connect(morning + 15, updater, server)
    mac.one_run(at(1, 30), NOTES, "192.0.2.25:443", TERMINAL)
    if day >= 3:
        mac.start(at(2, 10), EDITOR)
        mac.connect(at(2, 10) + 15, EDITOR, "[2001:db8::40]:443")
    mac.start(at(4, 40), PYTHON, script=BACKUP)
    mac.end(at(4, 40) + 90, PYTHON)
    _of_its_own(mac, day, at)
    for program in (updater, TERMINAL, *[EDITOR] * (day >= 3)):
        mac.end(at(12, 10), program)


def _of_its_own(mac: Mac, day: int, at) -> None:
    """What a day has that the others have not."""
    if day in (2, 5, 7):
        name = f"package-{day}"
        package = _program("local", name, "package_store", f"/opt/homebrew/Cellar/{name}/1.0/bin/{name}")
        mac.one_run(at(7, 30), package, f"198.51.100.{day}:443", TERMINAL)
    if day == 2:
        mac.start(at(8, 30), PYTHON, TERMINAL)
        mac.connect(at(8, 30) + 30, PYTHON, "192.0.2.77:50123", "in")
        mac.end(at(8, 30) + 60, PYTHON)
    if day == 3:
        mac.say(at(9, 30), "organ_failure", "organ:connections", why="lsof gave no answer")
    if day == 4:
        mac.one_run(at(8, 30), PYTHON, "203.0.113.44:443", TERMINAL, CONVERT)
    if day == 5:
        mac.sign_in(at(10, 30), "198.51.100.23", "ttys001")
    if day == 6:
        begun = at(6, 30)
        mac.one_run(begun, CONVERTER, "203.0.113.80:443", TERMINAL)
        mac.start(begun + 120, CONVERTER)
        mac.connect(begun + 135, CONVERTER, "203.0.113.80:443")
        mac.item(begun + 180, CONVERTER_ITEM, "new", CONVERTER["path"])
    if day == 7:
        mac.end(at(3), CONVERTER)
        mac.item(at(3) + 60, CONVERTER_ITEM, "removed", CONVERTER["path"])
        mac.say(at(3, 30), "gate_file", "gatefile:package", change="changed")
    if day == 8:
        mac.item(at(3), f"{HOME}/Library/LaunchAgents/com.example.menu.plist", "new", None, why="not_a_plist")
    if day == 10:
        mac.start(at(0, 10), GAME, TERMINAL)
        mac.connect(at(9, 30), GAME, "203.0.113.10:443")
        mac.end(at(9, 30) + 30, GAME)


def events(days: int = DAYS) -> list[dict]:
    mac = Mac()
    for day in range(days):
        _a_day(mac, day)
    return sorted(mac.events, key=lambda event: (event["ts"], ORDER.index(event["kind"])))


def text() -> str:
    """The file, an event on each line."""
    lines = ",\n".join(json.dumps(event, separators=(", ", ": ")) for event in events())
    return f'{{"day0": {DAY0}, "events": [\n{lines}\n]}}\n'


if __name__ == "__main__":
    FILE.write_text(text(), encoding="utf-8")
