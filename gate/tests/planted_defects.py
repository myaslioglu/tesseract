"""Planted defects: each breaks one rule of the watching cell, and the tests it names must fail with it.

    python tests/planted_defects.py              every defect, as CI runs them
    python tests/planted_defects.py cap clock    only those whose name holds one of these texts

`src/` is copied to a temporary folder, once for each of up to WORKERS processes. A defect replaces one text in one file
of a copy, and pytest runs the tests it names against that copy; then the file is put back. Nothing in the checkout is
changed.

The exit code is 0 when every defect is caught, that is when every test it names fails. It is 1 when one survives, when
the text of one does not stand in its file exactly once, and when a test fails without any defect, for that test would
catch anything. When the code has moved on, change the defect's `old` text; a defect goes only when its rule goes.

Off macOS the defects whose tests need it are left out, and the last line says how many.
"""

from __future__ import annotations

import contextlib
import os
import queue
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import NamedTuple

GATE = Path(__file__).resolve().parents[1]
SENSE = Path("tesseract_gate") / "sense"
WORKERS = min(4, os.cpu_count() or 1)
TIMEOUT = 120                   # seconds for the tests of one defect


class Defect(NamedTuple):
    name: str                   # what the code then does
    file: str                   # under src/tesseract_gate/sense
    old: str                    # stands in the file exactly once
    new: str
    test: tuple[str, ...]       # node ids under tests/, each of which must fail
    macos: bool = False         # the tests need macOS


DEFECTS: list[Defect] = [
    # --- what the discarded code's tests let through ---------------------------------------------------------------
    Defect("the process list loop uses the returned count divided by 4", "organs/kernel.py",
           "for i in range(written) if", "for i in range(written // 4) if",
           ("test_sense_kernel.py::test_a_full_pid_buffer_is_asked_for_again",
            "test_sense_kernel.py::test_this_process_and_its_ancestors_are_listed"), macos=True),
    Defect("the exec generation is left out of the execution key", "model.py",
           '{self.pid}.{self.start_us}.{self.gen}', '{self.pid}.{self.start_us}',
           ("test_sense_executions.py::test_an_exec_is_an_end_and_a_start_in_one_poll",)),
    Defect("local code is named by its signing identifier", "model.py",
           'return f"program:code:{self.cdhash}"', 'return f"program:code:{self.identifier}"',
           ("test_sense_kernel.py::test_compiled_binary_is_local_named_by_code_hash",
            "test_sense_model.py::test_identity_subjects"), macos=True),
    Defect("a failed csops status gives platform", "organs/kernel.py",
           "    if status is None:\n        return Identity.unknown()\n",
           "    if status is None:\n        return Identity(\"platform\", \"platform\", None, None)\n",
           ("test_sense_kernel.py::test_class_follows_decision_two",), macos=True),
    Defect("Guard.read decides from the given text only and follows no link itself", "safety.py",
           "            real, info = self._walk(_path_text(path), must_exist=True)\n",
           "            real, info = Path(_path_text(path)), os.stat(_path_text(path))\n",
           ("test_sense_safety.py::test_read_refuses_a_link_into_a_guarded_folder",
            "test_sense_safety.py::test_nothing_inside_a_guarded_folder_is_touched")),
    Defect("StoreBroken is raised for a locked record", "store.py",
           "in (_SQLITE_CORRUPT, _SQLITE_NOTADB):", "in (_SQLITE_BUSY, _SQLITE_CORRUPT, _SQLITE_NOTADB):",
           ("test_sense_store.py::test_busy_past_the_wait_is_operational_error_not_broken",)),
    Defect("a record that SQLite calls locked, not busy, is broken", "store.py",
           "in (_SQLITE_CORRUPT, _SQLITE_NOTADB):", "in (_SQLITE_LOCKED, _SQLITE_CORRUPT, _SQLITE_NOTADB):",
           ("test_sense_store.py::test_a_locked_record_is_not_a_broken_one",)),
    Defect("a record that is busy at the first look is broken", "store.py",
           "        if _code(error) != _SQLITE_READONLY:\n            raise\n        return    ",
           "        if _busy(error):\n            raise StoreBroken(\"the record is busy\") from None\n"
           "        if _code(error) != _SQLITE_READONLY:\n            raise\n        return    ",
           ("test_sense_store.py::test_a_record_that_others_hold_is_not_a_broken_one",)),
    Defect("move_aside deletes the side files", "store.py",
           "            if suffix in present:\n                os.rename(",
           "            if suffix in present and suffix:\n                os.unlink(folder / (DB_NAME + suffix))\n"
           "            elif suffix in present:\n                os.rename(",
           ("test_sense_store.py::test_move_aside_takes_the_side_files",)),
    Defect("the alert threshold compares with >", "evidence.py",
           "1 if value >= self._rules.alert_at else 0", "1 if value > self._rules.alert_at else 0",
           ("test_sense_evidence.py::test_exactly_the_threshold_alerts_and_acts",)),
    Defect("inbound connections count as outbound", "evidence.py",
           'if attrs.get("direction") in ("in", "loopback"):', 'if attrs.get("direction") == "loopback":',
           ("test_sense_evidence.py::test_inbound_and_loopback_connections_add_nothing",)),
    Defect("a startup item joins by path without launchd as the parent", "evidence.py",
           'if not exempt and attrs.get("launchd_child") is not False and text is not None:',
           "if not exempt and text is not None:",
           ("test_sense_evidence.py::test_a_startup_item_joins_its_program_only_through_launchd",
            "test_sense_evidence.py::test_a_start_not_by_launchd_is_not_joined_later")),
    Defect("Program is read after ProgramArguments", "organs/startup.py",
           "raw = program if program is not None else (arguments[0] if arguments else None)",
           "raw = arguments[0] if arguments else program",
           ("test_sense_startup.py::test_program_wins_over_program_arguments",)),
    Defect("last is run without LC_ALL=C", "organs/signins.py",
           '{"LC_ALL": "C", "TZ": "UTC",', '{"TZ": "UTC",',
           ("test_sense_signins.py::test_last_runs_in_the_c_locale_and_utc",)),
    Defect("arguments are added to the event attributes", "organs/executions.py",
           "if script is not None else subject, attrs, ppid,",
           "if script is not None else subject,\n"
           "                      {**attrs, \"args\": list((kernel.args_cwd(key.pid) or ((), None))[0])}, ppid,",
           ("test_sense_executions.py::test_no_argument_text_in_any_event_body",
            "test_sense_rules_hold.py::test_no_stored_event_holds_arguments_or_content",
            "test_sense_rules_hold.py::test_a_living_cell_keeps_no_argument_and_no_content")),
    Defect("the arguments of a program are kept after the look", "organs/executions.py",
           "            read = kernel.args_cwd(key.pid)\n",
           "            read = self._last_read = kernel.args_cwd(key.pid)\n",
           ("test_sense_rules_hold.py::test_code_given_to_an_interpreter_is_forgotten",)),
    Defect("a known execution from the snapshot is announced again", "organs/executions.py",
           "            if text not in self._open:\n",
           "            if text not in self._open or text in self._unseen:\n",
           ("test_sense_executions.py::test_known_executions_from_the_snapshot_are_not_announced_again_body",)),
    Defect("a missing name makes Guard.resolve fall back to os.path.realpath", "safety.py",
           "                    raise Refused(\"missing\") from None\n                missing = True\n",
           "                    raise Refused(\"missing\") from None\n"
           "                return Path(os.path.realpath(text)), None\n",
           ("test_sense_safety.py::test_resolve_never_calls_realpath",)),
    Defect("`..` after a missing name is accepted", "safety.py",
           "                if missing:\n                    raise Refused(\"bad_path\")\n"
           "                if current:\n",
           "                if current:\n",
           ("test_sense_safety.py::test_missing_name_then_dotdot_is_refused",)),
    Defect("the no-follow flag is left out of Guard.read's open", "safety.py",
           "os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC | _NOFOLLOW, exact)",
           "os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC, exact)",
           ("test_sense_safety.py::test_the_no_follow_flag_is_passed_to_open",)),
    Defect("an lstat error other than \"does not exist\" is treated as a missing name", "safety.py",
           "            except FileNotFoundError:\n                if must_exist:\n",
           "            except OSError:\n                if must_exist:\n",
           ("test_sense_safety.py::test_an_lstat_error_other_than_missing_is_refused",)),
    Defect("location_class of a missing path is other", "safety.py",
           "is never the quiet class\n            return \"unknown\"\n",
           "is never the quiet class\n            return \"other\"\n",
           ("test_sense_safety.py::test_location_class[None-unknown]",)),
    Defect("a startup item that cannot be read is skipped", "organs/startup.py",
           "                item = read_item(folder / name, scope, self._guard)\n",
           "                item = read_item(folder / name, scope, self._guard)\n"
           "                if why_of(item.fingerprint):\n                    continue\n",
           ("test_sense_startup.py::test_an_item_that_cannot_be_read_is_still_reported",)),
    Defect("a startup folder that cannot be listed reports its items removed", "organs/startup.py",
           'could not be listed: {refused.reason}"))\n                    continue\n',
           'could not be listed: {refused.reason}"))\n',
           ("test_sense_startup.py::test_a_listing_failure_is_reported_and_removes_nothing",)),
    Defect("the walk's own calls leave out the /.nofollow spelling", "safety.py",
           '"_prefix", _NOFOLLOW_PREFIX if _nofollow_works() else "")', '"_prefix", "")',
           ("test_sense_safety.py::test_on_macos_the_walk_asks_through_nofollow",
            "test_sense_safety.py::test_a_folder_swapped_during_the_walk_is_refused"), macos=True),
    Defect("sense.db-journal is not among the checked side files", "store.py",
           '("-wal", "-shm", "-journal")', '("-wal", "-shm")',
           ("test_sense_store.py::test_a_link_or_fifo_in_a_side_files_place_is_refused",)),
    Defect("the listing is split on every Unicode line boundary", "organs/connections.py",
           'for line in text.split("\\n"):', "for line in text.splitlines():",
           ("test_sense_connections.py::test_a_command_name_cannot_add_a_line",)),
    Defect("lsof inherits the caller's locale", "organs/connections.py",
           'LSOF_ENV = {"LC_ALL": "C"}', "LSOF_ENV = None",
           ("test_sense_connections.py::test_the_tool_runs_in_the_c_locale_with_a_short_timeout",)),
    Defect("a half-closed connection is not reported", "organs/connections.py",
           '_NOT_CONNECTED = ("LISTEN", "CLOSED")',
           '_NOT_CONNECTED = ("LISTEN", "CLOSED", "CLOSE_WAIT", "FIN_WAIT_2")',
           ("test_sense_connections.py::"
            "test_tcp_with_a_remote_end_is_a_connection_in_every_state_but_listen_and_closed",)),
    # --- what the reviews of the new code found missing or broken --------------------------------------------------
    Defect("an organ is built without its snapshot", "observer.py",
           'SigninOrgan(store.snapshot_get("signins"))', "SigninOrgan({})",
           ("test_sense_rules_hold.py::test_every_organ_starts_from_its_snapshot",)),
    Defect("a snapshot is written before its events", "observer.py",
           "            for event in events + failed:\n",
           "            if values is not None:\n                self._store.snapshot_set(name, values)\n"
           "            for event in events + failed:\n",
           ("test_sense_observer.py::test_snapshots_are_saved_after_the_events",)),
    Defect("a snapshot is written after a failing tick", "observer.py",
           "        if self._incomplete or self._last is None:\n", "        if self._last is None:\n",
           ("test_sense_observer.py::test_a_tick_that_fails_moves_nothing_and_the_next_one_repeats_it",)),
    Defect("the prune cuts by a clock that was set ahead", "observer.py",
           "        at = look.now - look.offset\n", "        at = look.now\n",
           ("test_sense_observer.py::test_a_jump_of_one_tick_erases_nothing_also_after_a_larger_one",)),
    Defect("the copy of a broken record goes by a clock that was set ahead", "observer.py",
           "        store.drop_old_aside(self._folder, max(0, at))\n",
           "        store.drop_old_aside(self._folder, look.now)\n",
           ("test_sense_observer.py::test_a_broken_record_grows_old_by_the_time_that_passed",)),
    Defect("an event, its keys and its verdicts are not stored in one transaction", "store.py",
           "        with self.transaction():\n            ident = self.add_event(event)\n",
           "        with contextlib.nullcontext():\n            ident = self.add_event(event)\n",
           ("test_sense_store.py::test_record_stores_all_of_it_or_nothing",)),
    Defect("a start warms its engine by time instead of by Store.tail", "observer.py",
           "        with self._store.tail(self._rules.window, tuple(evidence.SUBJECT_KINDS)) as needed:\n",
           "        with contextlib.nullcontext(self._store.warmup(int(self._clock.wall()) + 1, self._rules.window)) as"
           " needed:\n",
           ("test_sense_observer.py::test_a_restart_changes_no_verdict"
            "[A1 step back of two hours; start before it, connection after it]",)),
    Defect("a start takes its whole window into memory", "store.py",
           "                yield entities, startup, recent\n",
           "                yield entities, list(startup), list(recent)\n",
           ("test_sense_store.py::test_the_tail_is_read_event_by_event",
            "test_sense_observer.py::test_a_start_holds_one_event_of_its_window_at_a_time")),
    Defect("a start reads its window from more than one state of the record", "store.py",
           "        with self._one_state():\n            first = self._tail_start(window, kinds)\n",
           "        with contextlib.nullcontext():\n            first = self._tail_start(window, kinds)\n",
           ("test_sense_store.py::test_the_tail_is_one_state_of_the_record_and_ends_with_its_block",)),
    Defect("a record damaged past its first page is not moved aside at a start", "observer.py",
           "        st.check()\n", "",
           ("test_sense_observer.py::test_a_record_damaged_on_any_kind_of_page_is_put_right_at_the_first_start",),
           macos=True),
    Defect("the certificates are looked for one folder too high", "organs/selfwatch.py",
           "        serials, refused = _listed(home, guard, folder)\n",
           '        serials, refused = [], "not_a_folder"\n',
           ("test_sense_selfwatch.py::test_every_file_of_a_gate_that_the_core_made_is_watched",
            "test_sense_selfwatch.py::test_a_certificate_that_is_changed_added_or_removed_is_one_event")),
    Defect("a startup item that cannot be read gives no startup_unreadable", "evidence.py",
           'if attrs.get("readable") is not True or attrs.get("inline") is True or attrs.get("followed") is False:',
           'if attrs.get("inline") is True or attrs.get("followed") is False:',
           ("test_sense_evidence.py::test_an_item_not_known_to_be_readable_alerts_alone",)),
    Defect("a startup item that runs inline code gives no startup_unreadable", "evidence.py",
           'if attrs.get("readable") is not True or attrs.get("inline") is True or attrs.get("followed") is False:',
           'if attrs.get("readable") is not True or attrs.get("followed") is False:',
           ("test_sense_evidence.py::test_an_item_that_runs_code_from_inside_its_own_file_alerts_alone",)),
    Defect("a startup item whose program was not followed to its end gives no startup_unreadable", "evidence.py",
           'if attrs.get("readable") is not True or attrs.get("inline") is True or attrs.get("followed") is False:',
           'if attrs.get("readable") is not True or attrs.get("inline") is True:',
           ("test_sense_evidence.py::test_an_item_whose_path_was_not_followed_alerts_alone_and_joins_what_it_names",)),
    Defect("the organ says that it followed a path it was refused", "organs/startup.py",
           "                program_refused is None and script_refused is None, unfollowed)\n",
           "                True, unfollowed)\n",
           ("test_sense_startup.py::test_an_item_whose_program_is_not_followed_is_not_read_and_keeps_its_names",
            "test_sense_startup.py::test_an_item_whose_script_is_not_followed_is_not_read_and_keeps_its_names")),
    Defect("a startup event that sets no entry still joins an earlier launchd start", "evidence.py",
           "            key = self._item_program.get(subject)\n",
           "            key = join_key(text) if isinstance(text, str) else None\n",
           ("test_sense_rules_hold.py::test_an_item_that_joins_nothing_joins_no_earlier_start_either",)),
    Defect("a startup item that was not followed to its end does not join by the text it holds", "evidence.py",
           'understood = attrs.get("readable") is True or attrs.get("followed") is False',
           'understood = attrs.get("readable") is True',
           ("test_sense_evidence.py::test_an_item_that_was_not_followed_joins_by_the_text_it_holds",
            "test_sense_rules_hold.py::test_an_item_that_joins_nothing_joins_no_earlier_start_either")),
    Defect("an XML attribute on a plist element is accepted", "organs/startup.py",
           r"|<(string|integer|real)>[^<]*+</\1>", r"|<(string|integer|real)(?: [^<>]*+)?>[^<]*+</\1>",
           ("test_sense_startup.py::test_everything_outside_the_subset_is_not_understood[an attribute on <string>]",)),
    Defect("a comment inside an element's text is accepted", "organs/startup.py",
           r"|<(string|integer|real)>[^<]*+</\1>", r"|<(string|integer|real)>(?:[^<]|<!--[^<>&]*?-->)*</\1>",
           ("test_sense_startup.py::test_a_comment_is_read_where_a_tag_may_stand_and_nowhere_else",)),
    Defect("a binary item whose program is reached by two ways is accepted", "organs/startup.py",
           "                if named in reached:\n                    return False\n",
           "                if named in reached:\n                    continue\n",
           ("test_sense_startup.py::test_a_binary_file_is_understood_only_when_it_is_one_tree",)),
    Defect("bash's one-dash long names are read letter by letter", "organs/executions.py",
           "one_dash = _ONE_DASH.get(family, {})", "one_dash = {}",
           ("test_sense_executions.py::test_the_long_names_of_bash",)),
    Defect("waiting connections may take the whole cap", "organs/connections.py",
           "line = waiting[:MAX_NEW - min(len(new), MAX_NEW // 2)]", "line = waiting[:MAX_NEW]",
           ("test_sense_connections.py::test_a_renewed_connection_behind_a_full_waiting_line_is_named",)),
    Defect("a connection does not say which execution it belongs to", "organs/connections.py",
           '{"exec": execution, "remote": remote, "proto": proto,', '{"exec": None, "remote": remote, "proto": proto,',
           ("test_sense_connections.py::test_a_connection_names_the_execution_it_belongs_to",
            "test_sense_observer.py::test_every_listed_connection_is_told_with_the_execution_it_belongs_to")),
    Defect("connections are looked at without a look at what runs", "observer.py",
           '        if "connections" in due:\n            due.add("executions")\n', "",
           ("test_sense_observer.py::test_connections_that_are_due_bring_the_look_at_what_runs_forward",
            "test_sense_observer.py::test_every_listed_connection_is_told_with_the_execution_it_belongs_to")),
    Defect("a sign-in whose host cannot be read is dropped", "organs/signins.py",
           "    return SignIn(user, tty, _source(line[host_at:host_end]), when.group()), taken\n",
           "    source = _source(line[host_at:host_end])\n"
           "    return None if source.startswith(UNREADABLE) else SignIn(user, tty, source, when.group()), taken\n",
           ("test_sense_signins.py::test_a_signin_from_a_host_that_cannot_be_read_is_a_signin",)),
    Defect("a regular file with two names is opened with exact=True", "safety.py",
           "        if exact and kind == \"file\" and info.st_nlink > 1:", "        if False:",
           ("test_sense_safety.py::test_exact_refuses_a_file_with_a_second_name_before_opening_it",)),
    Defect("a second name made just before the open is not seen with exact=True", "safety.py",
           "            if exact and opened.st_nlink > 1:\n", "            if False:\n",
           ("test_sense_safety.py::test_exact_refuses_a_second_name_made_just_before_the_open",)),
    Defect("a walk has no bound on the names it takes", "safety.py",
           "            if taken > MAX_NAMES:", "            if False:",
           ("test_sense_safety.py::test_a_walk_takes_at_most_128_names",)),
    Defect("a whole-record replay starts at first_ts() after a prune", "evaluate.py",
           "    first = store.first_ts() if left is None else left.since + rules.window\n",
           "    first = store.first_ts()\n",
           ("test_sense_reports.py::test_after_a_prune_a_replay_starts_one_window_after_the_cutoff",)),
    Defect("the bar is met when no day was judged", "evaluate.py",
           "    if not total:\n        return False, ", "    if not total:\n        return True, ",
           ("test_sense_reports.py::test_nothing_is_claimed_when_nothing_was_judged",
            "test_sense_reports.py::test_a_record_without_a_judged_day_does_not_meet_the_bar")),
    Defect("outside text reaches the owner without the one helper that cuts and quotes it", "reports.py",
           'return f" at {page.quoted(path)}" if path else', 'return f" at {path}" if path else',
           ("test_sense_reports.py::test_every_text_from_outside_is_shown_and_none_raw",)),
    Defect("a day the observer was down is reported without saying so", "reports.py",
           "        return [said]\n", "        return [said] if alive >= day.start else []\n",
           ("test_sense_reports.py::test_a_report_takes_the_last_event_for_a_sign_of_life",)),
    Defect("a gap is told only on the day it ended", "reports.py",
           "    own = _events(st, None, None, _ITSELF)\n", "    own = _events(st, None, end, _ITSELF)\n",
           ("test_sense_reports.py::test_a_short_piece_of_a_gap_and_one_without_its_beginning_are_said",)),
    Defect("the time before a start with a clock that is behind is shown as quiet", "reports.py",
           '        if still and event.kind == "clock_set" and behind.began + by > behind.last - GAP:\n',
           "        if False:\n",
           ("test_sense_reports.py::test_the_time_before_a_start_with_a_clock_behind_is_not_shown_as_quiet",
            "test_sense_reports.py::test_three_hours_off_before_a_start_in_2001_are_told",
            "test_sense_reports.py::test_what_nobody_watched_by_the_wrong_clock_is_put_right_with_it")),
    Defect("a later gap begins at a time that only a clock which ran ahead has shown", "reports.py",
           "before - event.ts > max(DAY, jumped))", "before - event.ts > DAY)",
           ("test_sense_reports.py::test_a_clock_that_ran_ahead_hides_no_later_gap",)),
    Defect("uninstall says removed before launchd has answered that nothing is loaded", "install.py",
           "        return None if cell.gone else f\"the startup item is gone, but {MAY_RUN}\"\n",
           "        return None\n",
           ("test_sense_install.py::test_uninstall_never_says_removed_while_the_cell_is_loaded",)),
    Defect("the new agent file takes its name before the earlier cell is gone", "install.py",
           "        self.asked = True\n        self.earlier.stop()\n",
           "        self.asked = True\n"
           "        os.rename(self.temporary.name, target.name, src_dir_fd=self.folder, dst_dir_fd=self.folder)\n"
           "        self.file = _write(self.folder, self.temporary.name, data)\n"
           "        self.earlier.stop()\n",
           ("test_sense_install.py::test_a_cell_that_does_not_stop_keeps_its_item",
            "test_sense_install.py::test_a_second_install_waits_until_the_earlier_cell_is_gone")),
    # --- the rules of the whole cell (test_sense_rules_hold.py) ----------------------------------------------------
    Defect("the observer sends a signal", "observer.py",
           "        self._measure(look)\n", "        self._measure(look)\n        os.kill(os.getpid(), 0)\n",
           ("test_sense_rules_hold.py::test_sense_sends_no_signal",
            "test_sense_rules_hold.py::test_a_living_cell_starts_only_its_tools_and_sends_nothing")),
    Defect("an organ could start a command by itself", "organs/connections.py",
           "import random\n", "import random\nimport subprocess\n",
           ("test_sense_rules_hold.py::test_subprocess_is_imported_only_in_safety",)),
    Defect("an organ could connect by itself", "organs/connections.py",
           "import ipaddress\n", "import ipaddress\nimport socket\n",
           ("test_sense_rules_hold.py::test_sense_imports_nothing_that_acts_or_sends",)),
    Defect("an organ asks the file system itself", "organs/executions.py",
           "    if _has_script_ext(real.name):  ", "    if _has_script_ext(real.name) and real.is_file():  ",
           ("test_sense_rules_hold.py::test_organs_make_no_file_system_call_of_their_own",)),
    Defect("an organ looks at every program with the guard's check off", "organs/executions.py",
           "        own = None if row is None else row.uid == self._my_uid\n",
           "        own = None if row is None else row.uid == self._my_uid\n"
           "        try:\n            self._guard._walk(path or \"\", must_exist=True, guarded=False)\n"
           "        except safety.Refused:\n            pass\n",
           ("test_sense_rules_hold.py::test_a_living_cell_touches_nothing_the_system_guards",
            "test_sense_rules_hold.py::test_no_module_reaches_into_another")),
    Defect("the observer reads the gate's configuration without the guard", "observer.py",
           "        folder = safety.cell_folder(home)\n",
           "        home.load_config()\n        folder = safety.cell_folder(home)\n",
           ("test_sense_rules_hold.py::test_a_living_cell_touches_nothing_the_system_guards",
            "test_sense_rules_hold.py::test_of_the_gate_sense_uses_only_what_acts_on_nothing")),
    Defect("a report makes the folder it looks for", "reports.py",
           '    return home.root / "sense"\n',
           '    (home.root / "sense").mkdir(exist_ok=True)\n    return home.root / "sense"\n',
           ("test_sense_rules_hold.py::test_files_are_written_only_in_the_cell_folder_or_the_plist",)),
    Defect("the record's lock is made beside the cell's folder", "store.py",
           "        _make_folder(folder)\n        lock = _lock_file(folder / CREATE_LOCK)\n",
           "        _make_folder(folder)\n        lock = _lock_file(folder.parent / CREATE_LOCK)\n",
           ("test_sense_rules_hold.py::test_a_living_cell_changes_files_only_in_its_folder_and_at_its_plist",)),
    Defect("a body module cannot be imported without a name that macOS alone has", "safety.py",
           '_NOFOLLOW = getattr(os, "O_NOFOLLOW_ANY", None) or os.O_NOFOLLOW\n', "_NOFOLLOW = os.O_NOFOLLOW_ANY\n",
           ("test_sense_rules_hold.py::test_body_modules_import_off_macos",), macos=True),
]


# --- running them ----------------------------------------------------------------------------------------------------

class Tests:
    """Runs named tests with pytest against a copy of the package, each time in a process group of its own. `stop` ends
    what still runs, and nothing starts after it."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._running: set[subprocess.Popen] = set()
        self._stopped = False

    def run(self, copy: Path, tests: Iterable[str]) -> tuple[int, str]:
        """pytest's exit code and all it said. What it keeps of a run goes into the copy, not into the checkout."""
        env = {**os.environ, "PYTHONPATH": str(copy / "src"), "PYTHONDONTWRITEBYTECODE": "1", "PYTEST_ADDOPTS": "",
               "HYPOTHESIS_STORAGE_DIRECTORY": str(copy / "hypothesis")}
        command = [sys.executable, "-m", "pytest", "-rf", "--tb=short", "-p", "no:cacheprovider",
                   f"--basetemp={copy / 't'}", *(f"tests/{test}" for test in tests)]
        with self._lock:
            if self._stopped:
                return -1, "stopped"
            child = subprocess.Popen(command, cwd=GATE, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, text=True, errors="replace", start_new_session=True)
            self._running.add(child)
        with child:
            try:
                said, _ = child.communicate(timeout=TIMEOUT)
            except subprocess.TimeoutExpired:
                _end(child)
                said = f"{child.communicate()[0]}\nended after {TIMEOUT} s"
            finally:
                _end(child)
                with self._lock:
                    self._running.discard(child)
        return child.returncode, said

    def stop(self) -> None:
        with self._lock:
            self._stopped, running = True, list(self._running)
        for child in running:
            _end(child)


def _end(child: subprocess.Popen) -> None:
    """An interrupt first: pytest then ends what its tests have started. After that the whole group goes."""
    if child.poll() is not None:
        return
    with contextlib.suppress(ProcessLookupError):
        child.send_signal(signal.SIGINT)
    with contextlib.suppress(subprocess.TimeoutExpired):
        child.wait(timeout=10)
    with contextlib.suppress(ProcessLookupError, PermissionError):          # an empty group, or one of the dead only
        os.killpg(child.pid, signal.SIGKILL)


def _failed(test: str, said: str) -> bool:
    """Whether pytest counts this test among the failed. A test that it does not find, or that breaks before it begins,
    has not failed. A name without a case stands for all its cases, and one of them is enough."""
    return re.search(rf"^FAILED tests/{re.escape(test)}(\[| - |$)", said, re.MULTILINE) is not None


def _planted(tests: Tests, copies: queue.Queue[Path], defect: Defect) -> tuple[bool, str]:
    """Plants a defect in a free copy and runs its tests: whether all of them failed, and what to print."""
    copy, begun = copies.get(), time.monotonic()
    file = copy / "src" / SENSE / defect.file
    sound = file.read_text(encoding="utf-8")
    try:
        file.write_text(sound.replace(defect.old, defect.new), encoding="utf-8")
        _, said = tests.run(copy, defect.test)
    finally:
        file.write_text(sound, encoding="utf-8")
        copies.put(copy)
    passed = [test for test in defect.test if not _failed(test, said)]
    line = f"{'SURVIVED' if passed else 'caught':<9}{time.monotonic() - begun:5.1f} s  {defect.file}: {defect.name}"
    return not passed, "\n".join([line, *(f"    did not fail: {test}" for test in passed), said]) if passed else line


def _sound(tests: Tests, copies: queue.Queue[Path], named: tuple[str, ...]) -> tuple[bool, str]:
    """The control: where nothing is planted, all of these tests run and pass."""
    copy = copies.get()
    try:
        code, said = tests.run(copy, named)
    finally:
        copies.put(copy)
    good = code == 0 and " skipped" not in said.splitlines()[-1]
    return good, "" if good else f"NOT SOUND: with nothing planted, not all of these tests pass\n{said}"


def main(words: list[str]) -> int:
    chosen = [defect for defect in DEFECTS if not words or any(word in defect.name for word in words)]
    moved = False
    for defect in chosen:
        times = (GATE / "src" / SENSE / defect.file).read_text(encoding="utf-8").count(defect.old)
        if times != 1:
            print(f"NO MATCH  {defect.file}: {defect.name}: its text stands there {times} times, not once")
            moved = True
    if moved:
        return 1
    planted = [defect for defect in chosen if sys.platform == "darwin" or not defect.macos]
    named = tuple(dict.fromkeys(test for defect in planted for test in defect.test))
    signal.signal(signal.SIGTERM, lambda number, frame: sys.exit(128 + number))        # through every `finally` below
    begun, wrong, tests, copies = time.monotonic(), 0, Tests(), queue.Queue()
    with tempfile.TemporaryDirectory(prefix="planted-") as scratch, ThreadPoolExecutor(WORKERS) as pool:
        for number in range(WORKERS):
            copy = Path(scratch).resolve() / str(number)
            shutil.copytree(GATE / "src", copy / "src", ignore=shutil.ignore_patterns("__pycache__"))
            copies.put(copy)
        try:
            jobs = [pool.submit(_sound, tests, copies, named[number::WORKERS]) for number in range(WORKERS)
                    if named[number::WORKERS]]
            jobs += [pool.submit(_planted, tests, copies, defect) for defect in planted]
            for job in jobs:
                good, line = job.result()
                wrong += not good
                if line:
                    print(line, flush=True)
        finally:
            tests.stop()
            pool.shutdown(cancel_futures=True)
    left_out = len(chosen) - len(planted)
    print(f"planted defects: {len(planted)}, {f'wrong: {wrong}, see above' if wrong else 'all caught'};"
          f" {time.monotonic() - begun:.0f} s{f'; left out, their tests need macOS: {left_out}' if left_out else ''}")
    return 1 if wrong or not planted else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
