#!/usr/bin/env python3
"""Run the single-brain study (docs/SINGLE_BRAIN_STUDY.md): nine arms, seeds 7 to 26.

    python3 docs/run_single_brain.py            # four runs at a time; safe to start again
    python3 docs/run_single_brain.py --backup   # also commit each finished run's logs, unopened, and push

It refuses to start unless the plan, the planned analysis, this script and the
two programs are committed as they stand: the plan comes before the runs.

Each run goes in a folder of its own, runs/single_brain/<arm>-s<seed> (not kept
in git), with one BLAS thread. When it exits 0 its settings and logs are
copied, unopened, to data/single_brain/, the generation log last and in one
move, so that a run whose generation log is there is a run kept whole. A run
that exits with an error is run again with the same seed, up to three times;
one that fails three times stops the study (the batch ends without its
"done" mark) until the cause is found. Only exit statuses are read; they are
noted in runs/single_brain/status.jsonl. A run whose generation log is already
in data/single_brain/ is skipped, so a batch cut short is resumed by starting
this again: unfinished runs start from scratch with the same seed.

With --backup every finished run is committed at once and the commits are
pushed at most every fifteen minutes and when the batch ends. A backup commit
holds logs only and is marked [skip ci]: the tests have nothing new to check
in it.
"""
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNS, DATA = ROOT / "runs" / "single_brain", ROOT / "data" / "single_brain"
STATUS = RUNS / "status.jsonl"
PLAN = ["pill.py", "world_net.py", "docs/SINGLE_BRAIN_STUDY.md", "docs/make_single_brain.py",
        "docs/run_single_brain.py"]
SHARED = ["--gens", "30", "--K", "12", "--steps", "800", "--eras", "3,12,15", "--momentum", "0.9",
          "--max-layers", "6"]
ARMS = {"train1": ["--control", "train", "--layers", "1", "--arch-mu", "0.3"],
        "train3": ["--control", "train", "--layers", "3", "--arch-mu", "0.3"],
        "train5": ["--control", "train", "--layers", "5", "--arch-mu", "0.3"],
        "train6": ["--control", "train", "--layers", "6", "--arch-mu", "0.3"],
        "grow": ["--control", "grow", "--patience", "2", "--arch-mu", "0.3"],
        "grow1": ["--control", "grow", "--patience", "1", "--arch-mu", "0.3"],
        "grow4": ["--control", "grow", "--patience", "4", "--arch-mu", "0.3"],
        "line4": ["--control", "line", "--layers", "4", "--arch-mu", "0"],
        "line4a": ["--control", "line", "--layers", "4", "--arch-mu", "0.3"]}
SEEDS = range(7, 27)
JOBS = [(arm, seed) for seed in SEEDS for arm in ARMS]          # every arm advances together
ONE_THREAD = {"OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}
BACKUP = "--backup" in sys.argv
PUSH_EVERY = 15 * 60                                    # seconds between two pushes of backups
lock = threading.Lock()
pushed_at = [0.0]


def git(*args):
    return subprocess.run(["git", "-C", str(ROOT)] + list(args), capture_output=True, text=True)


def note(**fields):
    with lock, open(STATUS, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(dict(fields, at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))) + "\n")


def push():
    """Push the backup commits; the exit status of the last of up to five tries."""
    for wait in (0, 2, 4, 8, 16):
        time.sleep(wait)
        done = git("push", "-q", "origin", "HEAD")
        if done.returncode == 0:
            break
    pushed_at[0] = time.time()
    return done.returncode


def keep(name):
    """Copy a finished run's logs and settings to data/single_brain/, unopened; with --backup, commit (and push)."""
    kept = []
    with lock:
        for prefix, suffix in (("net_config", ".config.json"), ("net_organisms", ".organisms.jsonl"),
                               ("net_world", ".jsonl")):                    # the generation log last
            made = [p for p in (RUNS / name).glob(prefix + "*") if p.is_file()]
            if len(made) != 1:
                return len(kept), "no single %s file" % prefix, None
            shutil.copy(made[0], DATA / (name + suffix + ".part"))
            os.replace(DATA / (name + suffix + ".part"), DATA / (name + suffix))
            kept.append("data/single_brain/" + name + suffix)
        if not BACKUP:
            return len(kept), None, None
        git("add", *kept)
        have = len(list(DATA.glob("*-s*.config.json")))
        done = git("commit", "-q", "-m",
                   "Single-brain study: backup of a finished run's logs (not analysed) [skip ci]\n\n"
                   "%s finished (exit 0); %d of %d runs are now in data/single_brain/. Copied\n"
                   "without analysis.%s" % (name, have, len(JOBS), os.environ.get("COMMIT_TRAILER", "")))
        pushed = push() if time.time() - pushed_at[0] >= PUSH_EVERY else None
        return len(kept), done.returncode, pushed


def job(arm, seed):
    name = "%s-s%d" % (arm, seed)
    if (DATA / (name + ".jsonl")).exists():
        return
    for attempt in (1, 2, 3):
        out = RUNS / name
        shutil.rmtree(out, ignore_errors=True)
        started = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        out.mkdir(parents=True)
        with open(out / "run.log", "w", encoding="utf-8") as log:
            done = subprocess.run([sys.executable, str(ROOT / "world_net.py")] + SHARED + ARMS[arm]
                                  + ["--seed", str(seed), "--out", str(out)],
                                  stdout=log, stderr=subprocess.STDOUT, env=dict(os.environ, **ONE_THREAD))
        note(job=name, attempt=attempt, exit=done.returncode, started=started)
        if done.returncode == 0:
            files, committed, pushed = keep(name)
            note(job=name, kept=files, commit_exit=committed, push_exit=pushed)
            return
    note(job=name, error="exited with an error three times")


if __name__ == "__main__":
    changed = git("status", "--porcelain", "--", *PLAN).stdout.strip()
    untracked = git("ls-files", "--error-unmatch", "--", *PLAN).returncode != 0
    if changed or untracked:
        sys.exit("the plan comes before the runs: commit these as they stand first\n  %s"
                 % (changed or "one of %s is not in git" % ", ".join(PLAN)))
    RUNS.mkdir(parents=True, exist_ok=True)
    DATA.mkdir(parents=True, exist_ok=True)
    todo = [j for j in JOBS if not (DATA / ("%s-s%d.jsonl" % j)).exists()]
    note(batch="started", commit=git("rev-parse", "HEAD").stdout.strip(), to_run=len(todo), of=len(JOBS))
    with ThreadPoolExecutor(4) as pool:                # four at a time
        list(pool.map(lambda j: job(*j), todo))
    left = [j for j in JOBS if not (DATA / ("%s-s%d.jsonl" % j)).exists()]
    pushed = push() if BACKUP else None
    note(batch="finished", not_kept=["%s-s%d" % j for j in left], push_exit=pushed)
    if left:
        sys.exit("%d runs are not kept; the study waits until the cause is found" % len(left))
    if pushed:
        sys.exit("every run is kept, but the last backups could not be pushed")
    (RUNS / "batch.done").write_text(time.strftime("%Y-%m-%dT%H:%M:%SZ\n", time.gmtime()))
