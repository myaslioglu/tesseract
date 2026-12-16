#!/usr/bin/env python3
"""Make evolve-4's runs (docs/EVOLVE4.md, Procedure): seven arms, seeds 7 to 26, 140 runs of thirty generations.

    python3 docs/run_evolve4.py            # eight runs at a time; safe to start again
    python3 docs/run_evolve4.py --backup   # also commit each kept run's logs, unopened, and push
    python3 docs/run_evolve4.py --verify   # every kept file against its run folder's, byte for byte; no run starts

Modelled on docs/run_ranking.py. Eight runs go at a time; EVOLVE4_WORKERS=N sets another number (a run does not
depend on how many others are going: its own folder, its seed, one thread). The queue goes seed by seed, so the
seven arms advance together.

It refuses to start unless pill.py, world_net.py, immune.py, immune_world.py, docs/EVOLVE4.md,
docs/make_evolve4.py and this script are in git and unchanged: the plan comes before the runs. Every run's config
records the commit and the four programs' hashes.

Each run is the plan's line,

    world_net.py --gens 30 --K 12 --steps 800 --eras 30 --momentum 0.9 --arch-mu 0.3 --max-layers 6 --rank score
        --attack-rate 0.9 --breach-loss 0.4 --bits-mu 0.5 --scheme-mu 0.2 --quantum-ramp 15
        --immune-upkeep 0.0494792 --immune ARM --seed SEED --out runs/evolve4/ARM-sSEED

in a folder of its own (not kept in git), its output in run.log there, with one thread for its linear algebra
(OMP_NUM_THREADS, OPENBLAS_NUM_THREADS, MKL_NUM_THREADS and VECLIB_MAXIMUM_THREADS at 1). On macOS the machine
is kept awake by caffeinate -i -w on this script's own process. Each time the script starts it notes the commit,
the workers, the processor (platform, and sysctl's machdep.cpu.brand_string on macOS), Python and numpy in
runs/evolve4/status.jsonl.

A run is complete when it exits 0 and its report file, net_report-immune-ARM.md, is there, with exactly one each
of its config, organism log, trapdoor ledger and generation log. The world writes the report last, also after
an extinction, so a killed run has none: it is never kept, and never read as an extinction. A complete run's
five files are copied, unopened, to data/evolve4/ as ARM-sSEED.config.json, .organisms.jsonl, .trapdoors.jsonl,
.report.md and .jsonl, each through a .part file and a rename, the generation log last: a run whose generation
log is there is a run kept whole. Its net_pop and net_dead folders (about 108 MB a run) are then deleted; the
logs stay in its folder, to be compared with the kept files byte for byte before the analysis (--verify).

Only exit statuses and the existence of files are read; they are noted in the status file. A run that is not
complete is made again from scratch with the same seed, three attempts in all. A run that fails three times
stops the study: no run starts after it (those under way finish, and are kept if complete), the batch ends
without its batch.done mark, nothing is analysed, and what is done is reported as a deviation. A run whose
generation log is in data/evolve4/ is skipped, so a batch cut short is resumed by starting this again: the
other runs start from scratch with the same seed.

With --backup each kept run is committed at once, its five files and nothing else, the message marked
[skip ci]; the commits are pushed when fifteen minutes have passed since the last push, when the batch starts
(commits left unpushed by a batch cut short) and when it ends.

--verify is the check made before the analysis, which reads no result: each kept run's five files in
data/evolve4/ are compared, byte for byte, with the files they were copied from in its run folder. No record is
read, and only which files match, differ or are missing is printed, one line each, then the counts. It exits 1
if any file differs or is missing, or if nothing is kept, and 0 otherwise. It starts no run, so it needs
neither the refusal above nor caffeinate.
"""
import argparse
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLAN = ["pill.py", "world_net.py", "immune.py", "immune_world.py", "docs/EVOLVE4.md", "docs/make_evolve4.py",
        "docs/run_evolve4.py"]
ARMS = ("none", "vertical", "horizontal", "both", "sham", "fixed", "peace")
SEEDS = range(7, 27)
WORLD = ["--gens", "30", "--K", "12", "--steps", "800", "--eras", "30", "--momentum", "0.9", "--arch-mu", "0.3",
         "--max-layers", "6", "--rank", "score", "--attack-rate", "0.9", "--breach-loss", "0.4", "--bits-mu", "0.5",
         "--scheme-mu", "0.2", "--quantum-ramp", "15", "--immune-upkeep", "0.0494792"]
JOBS = [(arm, seed) for seed in SEEDS for arm in ARMS]          # seed by seed: the seven arms advance together
ONE_THREAD = {"OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "MKL_NUM_THREADS": "1",
              "VECLIB_MAXIMUM_THREADS": "1"}
# What a run leaves, by the start of each file's name, and what it is kept as: the generation log last.
KEPT = (("net_config", ".config.json"), ("net_organisms", ".organisms.jsonl"), ("net_trapdoors", ".trapdoors.jsonl"),
        ("net_report", ".report.md"), ("net_world", ".jsonl"))
NAMES = {"net_config": "net_config-immune-%s.json", "net_organisms": "net_organisms-immune-%s.jsonl",
         "net_trapdoors": "net_trapdoors-immune-%s.jsonl", "net_report": "net_report-immune-%s.md",
         "net_world": "net_world-immune-%s.jsonl"}
BULK = ("net_pop-immune-%s", "net_dead-immune-%s")             # a run's population folders, deleted once it is kept
ATTEMPTS = 3
PUSH_EVERY = 15 * 60                                            # seconds a push waits after the last one


def workers(env):
    """Runs at a time: eight, as the plan says, unless EVOLVE4_WORKERS says another number; never fewer than one."""
    return max(1, int(env.get("EVOLVE4_WORKERS") or "8"))


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def git_in(root, *args):
    return subprocess.run(["git", "-C", str(root)] + list(args), capture_output=True, text=True)


def refusal(root=ROOT):
    """Why the runs may not start, or None: the seven files of PLAN must be in git and unchanged (git status
    --porcelain empty for them, git ls-files --error-unmatch passing)."""
    try:
        changed = git_in(root, "status", "--porcelain", "--", *PLAN)
        tracked = git_in(root, "ls-files", "--error-unmatch", "--", *PLAN)
    except OSError as error:                                    # no git on this machine
        return "the plan comes before the runs, and git cannot say it was committed: %s" % error
    if changed.returncode != 0 or tracked.returncode != 0 or changed.stdout.strip():
        return ("the plan comes before the runs: commit these as they stand first\n  %s"
                % (changed.stdout.strip() or tracked.stderr.strip() or changed.stderr.strip()
                   or "one of %s is not in git" % ", ".join(PLAN)))
    return None


def command(arm, seed, out):
    """The plan's line for a run of `arm` with `seed`, written into `out`."""
    return [sys.executable, str(ROOT / "world_net.py")] + WORLD + ["--immune", arm, "--seed", str(seed),
                                                                   "--out", str(out)]


def world(arm, seed, out):
    """Run one world into `out`, with one thread, its output in out/run.log; its exit status."""
    with open(Path(out) / "run.log", "w", encoding="utf-8") as log:
        return subprocess.run(command(arm, seed, out), stdout=log, stderr=subprocess.STDOUT,
                              env=dict(os.environ, **ONE_THREAD)).returncode


def found(out):
    """How many files of each kind a run folder holds, by the start of their names."""
    return {prefix: sum(1 for p in Path(out).glob(prefix + "*") if p.is_file()) for prefix, _ in KEPT}


def complete(out, arm, exit_code):
    """A run's five files in the order they are kept (the generation log last), if the run is complete; else None.

    Complete: it exited 0, and its folder holds exactly one each of its config, organism log, trapdoor ledger,
    report and generation log, each under the name a world of `arm` gives it. Only their existence is read.
    """
    if exit_code != 0:
        return None
    files = []
    for prefix, _ in KEPT:
        made = [p for p in Path(out).glob(prefix + "*") if p.is_file()]
        if len(made) != 1 or made[0].name != NAMES[prefix] % arm:
            return None
        files.append(made[0])
    return files


def same_bytes(a, b, chunk=1 << 20):
    """Whether two files hold the same bytes. They are compared as bytes; nothing in them is read as a record."""
    if os.path.getsize(a) != os.path.getsize(b):
        return False
    with open(a, "rb") as fa, open(b, "rb") as fb:
        while True:
            x, y = fa.read(chunk), fb.read(chunk)
            if x != y:
                return False
            if not x:
                return True


def verify(root=ROOT):
    """--verify: each kept run's five files in data/evolve4/ against the files they were copied from, in its run
    folder runs/evolve4/ARM-sSEED/, byte for byte. A kept run is one with any of its files in data/evolve4/.
    Returns (status, the kept file's name) for each, in the order of the runs and of their files; the status is
    "match", "differs", "missing in data/evolve4/" or "missing in runs/evolve4/ARM-sSEED/". No record is read."""
    data, runs = Path(root) / "data" / "evolve4", Path(root) / "runs" / "evolve4"
    suffixes, kept = {suffix for _, suffix in KEPT}, set()
    if data.is_dir():
        for p in data.iterdir():
            m = re.fullmatch(r"([a-z]+)-s(\d+)(\..+)", p.name)
            if m and m.group(1) in ARMS and m.group(3) in suffixes and p.is_file():
                kept.add((m.group(1), int(m.group(2))))
    found = []
    for arm, seed in sorted(kept, key=lambda k: (ARMS.index(k[0]), k[1])):
        name = "%s-s%d" % (arm, seed)
        for prefix, suffix in KEPT:
            copy, source = data / (name + suffix), runs / name / (NAMES[prefix] % arm)
            if not copy.is_file():
                status = "missing in data/evolve4/"
            elif not source.is_file():
                status = "missing in runs/evolve4/%s/" % name
            else:
                status = "match" if same_bytes(copy, source) else "differs"
            found.append((status, name + suffix))
    return found


def machine():
    """The processor, Python and numpy, noted each time the batch starts: a seed fixes a run on one kind of
    processor, and on another kind the same seed can go another way."""
    cpu = None
    try:
        if sys.platform == "darwin":
            done = subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True)
            cpu = done.stdout.strip() if done.returncode == 0 else None
        else:
            with open("/proc/cpuinfo", encoding="utf-8") as fh:
                cpu = next((line.split(":", 1)[1].strip() for line in fh if line.startswith("model name")), None)
    except OSError:
        pass
    try:
        probe = subprocess.run([sys.executable, "-c", "import numpy; print(numpy.__version__)"], capture_output=True,
                               text=True, env=dict(os.environ, **ONE_THREAD))
        numpy = probe.stdout.strip() if probe.returncode == 0 else None
    except OSError:
        numpy = None
    return {"platform": platform.platform(), "machine": platform.machine(), "processor": platform.processor() or None,
            "cpu": cpu or None, "python": platform.python_version(), "numpy": numpy}


def stay_awake():
    """On macOS, caffeinate -i -w with this process's id: the machine does not sleep while the batch runs, and
    caffeinate ends when it does. The process started, or None elsewhere."""
    if sys.platform != "darwin" or shutil.which("caffeinate") is None:
        return None
    return subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())], stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL)


class Batch:
    """The study's runs under `root`: runs/evolve4/ for their folders and the status file, data/evolve4/ for what is
    kept. `launch(arm, seed, out)` makes one run and returns its exit status: world() unless told otherwise."""

    def __init__(self, root=ROOT, backup=False, launch=None):
        self.root = Path(root)
        self.runs, self.data = self.root / "runs" / "evolve4", self.root / "data" / "evolve4"
        self.status = self.runs / "status.jsonl"
        self.backup, self.launch = backup, launch or world
        self.lock, self.stopping = threading.Lock(), threading.Event()
        self.pushed_at = 0.0

    def git(self, *args):
        return git_in(self.root, *args)

    def note(self, **fields):
        with self.lock, open(self.status, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(dict(fields, at=now())) + "\n")

    def push(self):
        """Push the backup commits; the exit status of the last of up to five tries."""
        for wait in (0, 2, 4, 8, 16):
            time.sleep(wait)
            done = self.git("push", "-q", "origin", "HEAD")
            if done.returncode == 0:
                break
        self.pushed_at = time.time()
        return done.returncode

    def folder(self, arm, seed):
        """runs/evolve4/ARM-sSEED, for an arm of the study and a whole-number seed."""
        if arm not in ARMS or not isinstance(seed, int):
            raise ValueError("not a run of the study: %r, %r" % (arm, seed))
        return self.runs / ("%s-s%d" % (arm, seed))

    def kept(self, arm, seed):
        """Whether a run is kept whole: its generation log, copied last, is in data/evolve4/."""
        return (self.data / ("%s-s%d.jsonl" % (arm, seed))).exists()

    def keep(self, name, files):
        """Copy a complete run's five files, unopened, to data/evolve4/ as NAME.config.json, .organisms.jsonl,
        .trapdoors.jsonl, .report.md and .jsonl, each through a .part file and a rename, the generation log last.
        Returns the paths kept."""
        kept = []
        for (_, suffix), source in zip(KEPT, files):
            part, target = self.data / (name + suffix + ".part"), self.data / (name + suffix)
            shutil.copy(source, part)
            os.replace(part, target)
            kept.append(target)
        return kept

    def drop_bulk(self, out, arm):
        """Delete a kept run's net_pop and net_dead folders; its logs stay. Only the two folders a world of `arm`
        makes are deleted, and only directly inside a run folder of runs/evolve4/ named for `arm`: anything else is
        refused with ValueError. Returns the names of the folders deleted."""
        out = Path(out).resolve()
        if arm not in ARMS or out.parent != self.runs.resolve() or not re.fullmatch(re.escape(arm) + r"-s\d+",
                                                                                   out.name):
            raise ValueError("not a run folder of %s for arm %r: %s" % (self.runs, arm, out))
        gone = []
        for pattern in BULK:
            target = out / (pattern % arm)
            if target.is_dir() and not target.is_symlink():
                shutil.rmtree(target)
                gone.append(target.name)
        return gone

    def commit(self, name, kept):
        """With --backup: commit a kept run's files and nothing else, marked [skip ci]; push if fifteen minutes have
        passed since the last push. The exit statuses of the commit and of the push (None if none was made)."""
        paths = [str(p.relative_to(self.root)) for p in kept]
        self.git("add", "--", *paths)
        have = sum(1 for p in self.data.glob("*.jsonl") if re.fullmatch(r"[a-z]+-s\d+\.jsonl", p.name))
        done = self.git("commit", "-q", "-m",
                        "evolve-4: backup of a kept run's logs (not analysed) [skip ci]\n\n"
                        "%s is complete (exit 0, its report written); %d of %d runs are now in\n"
                        "data/evolve4/. Copied without analysis.%s"
                        % (name, have, len(JOBS), os.environ.get("COMMIT_TRAILER", "")), "--", *paths)
        pushed = self.push() if time.time() - self.pushed_at >= PUSH_EVERY else None
        return done.returncode, pushed

    def job(self, arm, seed):
        """One run: skipped if kept; else made from scratch, up to three times, until it is complete; then kept,
        committed with --backup, and its bulk deleted. Three failures stop the batch."""
        name, out = "%s-s%d" % (arm, seed), self.folder(arm, seed)
        if self.kept(arm, seed):
            return
        for attempt in range(1, ATTEMPTS + 1):
            if self.stopping.is_set():
                self.note(job=name, skipped="a run failed three times: the batch stops, and this run is not made")
                return
            if out.exists():
                shutil.rmtree(out)                              # from scratch: nothing of an earlier try is left
            out.mkdir(parents=True)
            started = now()
            code = self.launch(arm, seed, out)
            files = complete(out, arm, code)
            self.note(job=name, attempt=attempt, exit=code, report=(out / (NAMES["net_report"] % arm)).is_file(),
                      files=found(out), started=started)
            if files:
                with self.lock:
                    kept = self.keep(name, files)
                    committed, pushed = self.commit(name, kept) if self.backup else (None, None)
                try:
                    gone = self.drop_bulk(out, arm)
                except OSError as error:                        # the run is kept: a folder left over stops nothing
                    gone = "not deleted: %s" % error
                self.note(job=name, kept=len(kept), commit_exit=committed, push_exit=pushed, deleted=gone)
                return
        self.note(job=name, error="not complete three times: the study stops")
        self.stopping.set()

    def run_all(self, jobs=JOBS, workers=8):
        """Every run of `jobs` not kept yet, `workers` at a time. None once every run is kept (and, with --backup,
        pushed), with runs/evolve4/batch.done written; otherwise, why not."""
        self.runs.mkdir(parents=True, exist_ok=True)
        self.data.mkdir(parents=True, exist_ok=True)
        (self.runs / "batch.done").unlink(missing_ok=True)
        todo = [job for job in jobs if not self.kept(*job)]
        commit = self.git("rev-parse", "HEAD")
        self.note(batch="started", commit=commit.stdout.strip() if commit.returncode == 0 else None, workers=workers,
                  to_run=len(todo), of=len(jobs), backup=self.backup, push_exit=self.push() if self.backup else None,
                  **machine())
        pool = ThreadPoolExecutor(workers)
        try:
            for future in [pool.submit(self.job, *job) for job in todo]:
                future.result()
        except KeyboardInterrupt:                               # no run starts after this, and none is retried
            self.stopping.set()
            self.note(batch="interrupted")
            raise
        finally:
            pool.shutdown(wait=True, cancel_futures=True)
        left = ["%s-s%d" % job for job in jobs if not self.kept(*job)]
        pushed = self.push() if self.backup else None
        self.note(batch="finished", not_kept=left, push_exit=pushed, stopped=self.stopping.is_set())
        if left:
            return "%d runs are not kept; the study waits until the cause is found (%s)" % (len(left), self.status)
        if pushed:
            return "every run is kept, but the last backups could not be pushed"
        (self.runs / "batch.done").write_text(now() + "\n", encoding="utf-8")
        return None


def main(argv=None):
    p = argparse.ArgumentParser(allow_abbrev=False, description="Make evolve-4's 140 runs (docs/EVOLVE4.md, "
                                "Procedure). Safe to start again: runs kept in data/evolve4/ are skipped.")
    how = p.add_mutually_exclusive_group()
    how.add_argument("--backup", action="store_true",
                     help="commit each kept run's logs at once, marked [skip ci], and push every fifteen minutes")
    how.add_argument("--verify", action="store_true",
                     help="compare every kept file with the file in its run folder, byte for byte, and start no run")
    opt = p.parse_args(sys.argv[1:] if argv is None else argv)
    if opt.verify:                                              # starts no run: no refusal check, no caffeinate
        found = verify(ROOT)
        if not found:
            sys.exit("no kept file in data/evolve4/: nothing is verified")
        for status, name in found:
            print("%-40s %s" % (status, name))
        differ = sum(status == "differs" for status, _ in found)
        missing = sum(status.startswith("missing") for status, _ in found)
        print("%d kept files: %d match, %d differ, %d missing" % (len(found), len(found) - differ - missing, differ,
                                                                   missing))
        return 1 if differ or missing else 0
    why = refusal(ROOT)
    if why:
        sys.exit(why)
    awake = stay_awake()
    try:
        why = Batch(ROOT, backup=opt.backup).run_all(JOBS, workers(os.environ))
    finally:
        if awake is not None:
            awake.terminate()
    if why:
        sys.exit(why)
    return 0


if __name__ == "__main__":
    sys.exit(main())
