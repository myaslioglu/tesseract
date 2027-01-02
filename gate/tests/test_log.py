import json
import multiprocessing
import os
from pathlib import Path

import pytest

from factory import T0
from tesseract_gate.log import FIELDS, Log, LogError, entry_hash

G = "g" * 64


def three(tmp_path):
    log = Log(tmp_path, genesis=G)
    for verdict in ("allow", "deny", "ask"):
        log.append(T0, "decision", verdict=verdict)
    return log


def test_chain(tmp_path):
    log = Log(tmp_path, genesis=G)
    assert log.tip() is None and log.verify() == (True, None)
    assert log.append(T0, "enroll") == 1 and log.append(T0, "decision", verdict="allow") == 2
    e1, e2 = list(log.entries())
    assert e1["prev"] == G and e2["prev"] == entry_hash(e1) and set(e2) == set(FIELDS)
    assert e2["verdict"] == "allow" and e2["ts"] == T0 and e2["sha256"] is None
    assert log.verify() == (True, None) and log.tip() == log.remembered_tip() == (2, entry_hash(e2))


def test_nested_detail_and_unknown_fields(tmp_path):
    log = Log(tmp_path, genesis=G)
    log.append(T0, "decision", detail={"findings": [{"rule": "jwt", "keyed": "k" * 64}]})
    assert list(log.entries())[0]["detail"]["findings"][0]["rule"] == "jwt"
    with pytest.raises(LogError):
        log.append(T0, "decision", colour="red")
    with pytest.raises(LogError):
        log.append(T0, "decision", detail={"x": 1.5})


def _lines(log_dir):
    return (Path(log_dir) / "log.jsonl").read_bytes().splitlines(keepends=True)


@pytest.mark.parametrize("damage,first_bad", [("edit", 3), ("delete_middle", 2), ("reorder", 2), ("truncate_last", 3)])
def test_verify_detects(tmp_path, damage, first_bad):
    three(tmp_path)
    lines = _lines(tmp_path)
    if damage == "edit":
        entry = json.loads(lines[1])
        entry["verdict"] = "allow"
        lines[1] = json.dumps(entry, sort_keys=True, separators=(",", ":")).encode() + b"\n"
    elif damage == "delete_middle":
        del lines[1]
    elif damage == "reorder":
        lines[1], lines[2] = lines[2], lines[1]
    else:
        del lines[2]
    (tmp_path / "log.jsonl").write_bytes(b"".join(lines))
    assert Log(tmp_path, genesis=G).verify() == (False, first_bad)


def test_verify_detects_a_missing_tip(tmp_path):
    three(tmp_path)
    (tmp_path / "tip.json").unlink()
    assert Log(tmp_path, genesis=G).verify() == (False, 3)


def test_subject_cut_and_one_line_per_entry(tmp_path):
    log = Log(tmp_path, G)
    log.append(T0, "decision", subject="a\nb" + "x" * 2000)
    (e,) = log.entries()
    assert len(e["subject"]) == 1024
    assert (tmp_path / "log.jsonl").read_bytes().count(b"\n") == 1


def test_surrogate_name(tmp_path):
    log = Log(tmp_path, G)
    log.append(T0, "decision", subject=os.fsdecode(b"bad\xffname"))
    assert log.verify() == (True, None) and list(log.entries())[0]["subject"] == os.fsdecode(b"bad\xffname")


def test_files_are_private(tmp_path):
    three(tmp_path)
    assert (tmp_path / "log.jsonl").stat().st_mode & 0o777 == 0o600


def _worker(d):
    log = Log(Path(d), G)
    for _ in range(50):
        log.append(T0, "decision")


def test_concurrent_appends_keep_chain(tmp_path):            # Review Focus 4
    ctx = multiprocessing.get_context("spawn")
    ps = [ctx.Process(target=_worker, args=(str(tmp_path),)) for _ in range(2)]
    for p in ps:
        p.start()
    for p in ps:
        p.join()
    log = Log(tmp_path, G)
    assert [e["seq"] for e in log.entries()] == list(range(1, 101)) and log.verify() == (True, None)
