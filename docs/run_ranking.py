#!/usr/bin/env python3
"""Run the ranking study (docs/RANKING_STUDY.md): 140 new runs of fifteen generations.

    python3 docs/run_ranking.py            # four runs at a time; safe to start again
    python3 docs/run_ranking.py --backup   # also commit each finished run's logs, unopened, and push

Four runs go at a time, as the plan says; RANKING_WORKERS=N sets another number
(a run does not depend on how many others are going: its own folder, its seed,
one BLAS thread).

It refuses to start unless the plan, the planned analysis, this script and the
two programs are committed as they stand: the plan comes before the runs.

Each run goes in a folder of its own, runs/ranking/<arm>-s<seed> (not kept in
git), with one BLAS thread. When it exits 0 its settings and logs are copied,
unopened, to data/ranking/, the generation log last and in one move, so that a
run whose generation log is there is a run kept whole. A run that exits with
an error is run again with the same seed, up to three times; one that fails
three times stops the study (the batch ends without its "done" mark) until the
cause is found. Only exit statuses are read; they are noted in
runs/ranking/status.jsonl. A run whose generation log is already in
data/ranking/ is skipped, so a batch cut short is resumed by starting this
again: unfinished runs start from scratch with the same seed.

With --backup every finished run is committed at once, and the commits are
pushed when fifteen minutes have passed since the last push, when the batch
starts (commits left unpushed by a batch cut short) and when it ends. A backup
commit holds logs only and is marked [skip ci]: the tests have nothing new to
check in it.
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
RUNS, DATA = ROOT / "runs" / "ranking", ROOT / "data" / "ranking"
STATUS = RUNS / "status.jsonl"
PLAN = ["pill.py", "world_net.py", "docs/RANKING_STUDY.md", "docs/make_ranking.py", "docs/run_ranking.py"]
SHARED = ["--gens", "15", "--K", "12", "--steps", "800", "--eras", "3,12,15", "--momentum", "0.9",
          "--arch-mu", "0.3", "--max-layers", "6"]
ARMS = {"evolve": (range(27, 47), ["--rank", "score"]),                      # seeds 7 to 26 are evolve-3's runs
        "exact": (range(7, 47), ["--rank", "exact", "--questions", "1024"]),
        "exact128": (range(7, 47), ["--rank", "exact", "--questions", "128"]),
        "floor": (range(7, 47), ["--control", "floor", "--rank", "score"])}
JOBS = [(arm, seed) for seed in range(7, 47) for arm, (seeds, _) in ARMS.items() if seed in seeds]   # arms advance together
ONE_THREAD = {"OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}
BACKUP = "--backup" in sys.argv
WORKERS = max(1, int(os.environ.get("RANKING_WORKERS") or "4"))   # runs at a time; the plan says four
PUSH_EVERY = 15 * 60                                    # seconds a push waits after the last one
lock = threading.Lock()
pushed_at = [0.0]


def git(*args):
    return subprocess.run(["git", "-C", str(ROOT)] + list(args), capture_output=True, text=True)


def note(**fields):
    with lock, open(STATUS, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(dict(fields, at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))) + "\n")


def machine():
    """The processor, and the kernels the linear-algebra library picks for it. A seed fixes a run on one kind of
    processor; on another kind the same seed can go another way, so the kind is noted each time the script starts."""
    cpu, flags = "unknown", []
    try:
        for line in open("/proc/cpuinfo", encoding="utf-8"):
            if line.startswith("model name") and cpu == "unknown":
                cpu = line.split(":", 1)[1].strip()
            if line.startswith("flags") and not flags:
                flags = line.split(":", 1)[1].split()
    except OSError:
        pass
    probe = subprocess.run([sys.executable, "-c", "import numpy; numpy.ones((8, 8)) @ numpy.ones((8, 8))"],
                           capture_output=True, text=True, env=dict(os.environ, OPENBLAS_VERBOSE="2", **ONE_THREAD))
    core = [line.split(":", 1)[1].strip() for line in probe.stderr.splitlines() if line.startswith("Core:")]
    return {"cpu": cpu, "avx2": "avx2" in flags, "avx512f": "avx512f" in flags, "blas_core": core[0] if core else "unknown"}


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
    """Copy a finished run's logs and settings to data/ranking/, unopened; with --backup, commit (and push)."""
    kept = []
    with lock:
        for prefix, suffix in (("net_config", ".config.json"), ("net_organisms", ".organisms.jsonl"),
                               ("net_world", ".jsonl")):                    # the generation log last
            made = [p for p in (RUNS / name).glob(prefix + "*") if p.is_file()]
            if len(made) != 1:
                return len(kept), "no single %s file" % prefix, None
            shutil.copy(made[0], DATA / (name + suffix + ".part"))
            os.replace(DATA / (name + suffix + ".part"), DATA / (name + suffix))
            kept.append("data/ranking/" + name + suffix)
        if not BACKUP:
            return len(kept), None, None
        git("add", *kept)
        have = len(list(DATA.glob("*-s*.config.json")))
        done = git("commit", "-q", "-m",
                   "Ranking study: backup of a finished run's logs (not analysed) [skip ci]\n\n"
                   "%s finished (exit 0); %d of %d runs are now in data/ranking/. Copied\n"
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
            done = subprocess.run([sys.executable, str(ROOT / "world_net.py")] + SHARED + ARMS[arm][1]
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
    note(batch="started", commit=git("rev-parse", "HEAD").stdout.strip(), to_run=len(todo), of=len(JOBS),
         push_exit=push() if BACKUP else None, workers=WORKERS, **machine())
    with ThreadPoolExecutor(WORKERS) as pool:                # four, unless RANKING_WORKERS says another number
        list(pool.map(lambda j: job(*j), todo))
    left = [j for j in JOBS if not (DATA / ("%s-s%d.jsonl" % j)).exists()]
    pushed = push() if BACKUP else None
    note(batch="finished", not_kept=["%s-s%d" % j for j in left], push_exit=pushed)
    if left:
        sys.exit("%d runs are not kept; the study waits until the cause is found" % len(left))
    if pushed:
        sys.exit("every run is kept, but the last backups could not be pushed")
    (RUNS / "batch.done").write_text(time.strftime("%Y-%m-%dT%H:%M:%SZ\n", time.gmtime()))
