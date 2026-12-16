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
records the commit and the four programs' hashes. Before every launch it checks again: the seven files still
unchanged, the branch the one it began on, and HEAD the commit it began from (with --backup HEAD moves on, but
only by commits that change nothing outside data/evolve4/, its own backups). If not, it notes why, and no run
starts after that; a git status or git diff that fails counts as such a change. One runner works at a time: it
holds runs/evolve4/runner.lock while it runs, and refuses to start if a runner that is alive holds it, or if
pgrep finds a world at work whose --out is inside runs/evolve4/. A lock left by a runner that is no longer alive
is noted, cleared and taken.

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
without its batch.done mark, nothing is analysed, and what is done is reported as a deviation. Anything
unexpected in a run's job (an OSError on a full disk, say) and an interrupt stop the batch the same way, each
noted with its reason. A run whose generation log is in data/evolve4/ is skipped, so a batch cut short is
resumed by starting this again: the other runs start from scratch with the same seed.

With --backup each kept run is committed at once, its five files and nothing else, under a message no
environment variable can change, marked [skip ci]; the commits are pushed when fifteen minutes have passed since
the last push, when the batch starts (commits left unpushed by a batch cut short) and when it ends. git never
waits for a terminal; a commit is cut off after two minutes, and so is each try of a push, which runs outside
every other lock. A push that fails or is cut off is tried again at the next fifteen-minute mark. At the end one
more commit takes the kept runs' files (ARM-sSEED with one of the five kinds) that no commit holds yet, and
nothing else in data/evolve4/. batch.done is written only when every run is kept and, with --backup, the last
push succeeded and data/evolve4/ holds nothing uncommitted; a git status that fails counts as uncommitted.

On the terminal it says one line when the batch starts, one for each run kept (its arm, seed, minutes, and how
many of the runs are kept), one for any git command that failed or was cut off, one for whatever stops the
batch, and its end. It prints no result.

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
GIT_TIMEOUT, PUSH_TIMEOUT = 120, 120                            # seconds a git command, and a push, may take
PUSH_WAITS = (0, 2, 4, 8, 16)                                   # seconds before each try of a push that fails
LOCK = "runner.lock"                                            # in runs/evolve4/: one runner at a time
SWEEP_MESSAGE = ("evolve-4: backup of kept logs left uncommitted (not analysed) [skip ci]\n\n"
                 "At the end of the batch, the files of data/evolve4/ that no commit holds yet.\n"
                 "Copied without analysis.")


def workers(env):
    """Runs at a time: eight, as the plan says, unless EVOLVE4_WORKERS says another number; never fewer than one."""
    return max(1, int(env.get("EVOLVE4_WORKERS") or "8"))


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def git_in(root, *args, timeout=GIT_TIMEOUT):
    """git in `root`. It never waits for a terminal (nothing on its input, no prompt for a password), and never more
    than `timeout` seconds: then it raises subprocess.TimeoutExpired."""
    return subprocess.run(["git", "-C", str(root)] + list(args), capture_output=True, text=True,
                          stdin=subprocess.DEVNULL, env=dict(os.environ, GIT_TERMINAL_PROMPT="0"), timeout=timeout)


def kept_file(path):
    """Whether a path in the repository is a kept run's file: data/evolve4/ARM-sSEED with one of the five kinds."""
    path = Path(path)
    m = re.fullmatch(r"([a-z]+)-s(\d+)(\..+)", path.name)
    return (path.parent == Path("data", "evolve4") and m is not None and m.group(1) in ARMS
            and m.group(3) in {suffix for _, suffix in KEPT})


def backup_message(name, have, total):
    """The message of a kept run's backup commit: this text, and nothing the environment could add."""
    return ("evolve-4: backup of a kept run's logs (not analysed) [skip ci]\n\n"
            "%s is complete (exit 0, its report written); %d of %d runs are now in\n"
            "data/evolve4/. Copied without analysis." % (name, have, total))


def refusal(root=ROOT):
    """Why the runs may not start, or None: the seven files of PLAN must be in git and unchanged (git status
    --porcelain empty for them, git ls-files --error-unmatch passing)."""
    try:
        changed = git_in(root, "status", "--porcelain", "--", *PLAN)
        tracked = git_in(root, "ls-files", "--error-unmatch", "--", *PLAN)
    except (OSError, subprocess.SubprocessError) as error:      # no git on this machine, or it hung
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


def alive(pid):
    """Whether a process with this id is alive: os.kill(pid, 0) finds it, or finds it is another user's."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:                                             # PermissionError: alive, and not ours
        return True
    return True


def take_lock(runs):
    """One runner at a time: runs/evolve4/runner.lock, made only if it is not there (O_CREAT | O_EXCL), holding this
    process's id. None once it is held; otherwise why not. A lock whose process is no longer alive is stale: it is
    noted in the status file, said on the terminal, and cleared, and the lock taken. One whose process is alive,
    or whose content names no process, refuses; the check for worlds at work still guards against orphans."""
    runs.mkdir(parents=True, exist_ok=True)
    lock = runs / LOCK
    for _ in range(2):                                          # once more after a stale lock is cleared
        try:
            handle = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
        except FileExistsError:
            try:
                holder = lock.read_text(encoding="utf-8").strip()
            except OSError:
                holder = "unknown"
            if not holder.isdigit() or alive(int(holder)):
                return ("another runner holds %s (process %s): one runner at a time. If no runner is at work, "
                        "remove that file and start again" % (lock, holder))
            with open(runs / "status.jsonl", "a", encoding="utf-8") as fh:
                fh.write(json.dumps({"lock": "stale, cleared", "pid": int(holder), "at": now()}) + "\n")
            print("%s  cleared a stale %s: process %s is not alive" % (time.strftime("%H:%M:%S"), lock, holder),
                  flush=True)
            try:
                if lock.read_text(encoding="utf-8").strip() == holder:   # still the dead one's, not a new runner's
                    lock.unlink()
            except OSError:
                pass
            continue
        with os.fdopen(handle, "w", encoding="utf-8") as fh:
            fh.write("%d\n" % os.getpid())
        return None
    return "another runner took %s while this one cleared a stale lock: one runner at a time" % lock


def drop_lock(runs):
    """Remove runs/evolve4/runner.lock if this process holds it; another's is left alone."""
    try:
        if (runs / LOCK).read_text(encoding="utf-8").strip() == str(os.getpid()):
            (runs / LOCK).unlink()
    except OSError:
        pass


def worlds_running(runs):
    """World processes at work in `runs`, as (process id, command line): those pgrep -f world_net.py finds whose
    --out is inside `runs`. Empty if there are none, or if the processes cannot be listed."""
    try:
        listed = subprocess.run(["pgrep", "-f", "world_net.py"], capture_output=True, text=True, timeout=30)
        pids = [pid for pid in listed.stdout.split() if pid.isdigit() and int(pid) != os.getpid()]
        if not pids:
            return []
        shown = subprocess.run(["ps", "-ww", "-o", "pid=,command=", "-p", ",".join(pids)], capture_output=True,
                               text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return []
    inside, home = [], Path(runs).resolve()
    for line in shown.stdout.splitlines():
        pid, _, command_line = line.strip().partition(" ")
        args = command_line.split()
        if "world_net.py" not in command_line or "--out" not in args or args.index("--out") + 1 >= len(args):
            continue
        out = Path(args[args.index("--out") + 1]).resolve()
        if out == home or home in out.parents:
            inside.append((int(pid), command_line.strip()))
    return inside


def stay_awake():
    """On macOS, caffeinate -i -w with this process's id: the machine does not sleep while the batch runs, and
    caffeinate ends when it does. The process started, or None elsewhere."""
    if sys.platform != "darwin" or shutil.which("caffeinate") is None:
        return None
    return subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())], stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL)


class Batch:
    """The study's runs under `root`: runs/evolve4/ for their folders and the status file, data/evolve4/ for what is
    kept. `launch(arm, seed, out)` makes one run and returns its exit status: world() unless told otherwise. What the
    batch says on the terminal goes to `out` (sys.stdout unless told otherwise): its state, never a result."""

    def __init__(self, root=ROOT, backup=False, launch=None):
        self.root = Path(root)
        self.runs, self.data = self.root / "runs" / "evolve4", self.root / "data" / "evolve4"
        self.status = self.runs / "status.jsonl"
        self.backup, self.launch, self.out = backup, launch or world, None
        self.lock = threading.Lock()                            # the status file, and the reason for stopping
        self.keeping = threading.Lock()                         # data/evolve4/, git's index and HEAD
        self.pushing = threading.Lock()                         # one push at a time, outside the other two
        self.printing = threading.Lock()
        self.stopping, self.why = threading.Event(), None
        self.pushed_at = 0.0
        self.branch = self.head = None
        self.total = len(JOBS)

    def git(self, *args, timeout=GIT_TIMEOUT):
        return git_in(self.root, *args, timeout=timeout)

    def note(self, **fields):
        with self.lock, open(self.status, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(dict(fields, at=now())) + "\n")

    def say(self, text):
        """One line on the terminal."""
        with self.printing:
            print("%s  %s" % (time.strftime("%H:%M:%S"), text), file=self.out or sys.stdout, flush=True)

    def stop(self, why):
        """No run starts after this. The first reason given is the one kept and shown."""
        with self.lock:
            if not self.stopping.is_set():
                self.why = why
            self.stopping.set()

    def where(self):
        """The branch and the commit HEAD is at; None for what git cannot say."""
        try:
            branch, head = self.git("rev-parse", "--abbrev-ref", "HEAD"), self.git("rev-parse", "HEAD")
        except subprocess.TimeoutExpired:
            return None, None
        return (branch.stdout.strip() if branch.returncode == 0 else None,
                head.stdout.strip() if head.returncode == 0 else None)

    def begin(self):
        """Note the branch and the commit the batch starts from: every run is launched from them."""
        self.branch, self.head = self.where()

    def unready(self):
        """Why no run may start now, or None. The plan's seven files must still be committed as they stand, the
        branch must be the one the batch began on, and HEAD the commit it began from; with --backup HEAD may have
        moved on by commits that change nothing outside data/evolve4/, the batch's own backups."""
        why = refusal(self.root)
        if why:
            return why
        branch, head = self.where()
        if branch != self.branch:
            return "the branch is %s, and the batch began on %s" % (branch, self.branch)
        if head == self.head:
            return None
        if head is None or not self.backup:
            return "HEAD is %s, and the batch began from %s" % (head, self.head)
        try:
            descends = self.git("merge-base", "--is-ancestor", self.head, head)
            changed = self.git("diff", "--no-renames", "--name-only", self.head, head)   # a move shows both paths
        except subprocess.TimeoutExpired:
            return "git could not say what HEAD changed since %s" % self.head
        for asked, done in (("merge-base", descends), ("diff", changed)):
            if done.returncode not in ((0, 1) if asked == "merge-base" else (0,)):
                return "git %s exited %s (%s): what HEAD changed since %s cannot be read" % (
                    asked, done.returncode, done.stderr.strip(), self.head)
        if descends.returncode == 0 and all(path.startswith("data/evolve4/") for path in changed.stdout.split()):
            return None
        return "HEAD is %s, which changed more than data/evolve4/ since %s, where the batch began" % (head, self.head)

    def push(self):
        """Push the backup commits, up to len(PUSH_WAITS) tries, each cut off after PUSH_TIMEOUT seconds. A try cut
        off ends the push, as a failed one; the next is made at the next fifteen-minute mark. Only one push runs at a
        time, and no other lock is held meanwhile. The exit status of the last try, or "timeout"."""
        with self.pushing:
            return self._push()

    def push_if_due(self):
        """push(), if fifteen minutes have passed since the last one and no other push is under way; else None."""
        if time.time() - self.pushed_at < PUSH_EVERY or not self.pushing.acquire(blocking=False):
            return None
        try:
            return self._push()
        finally:
            self.pushing.release()

    def _push(self):
        result = None
        for wait in PUSH_WAITS:
            time.sleep(wait)
            try:
                result = self.git("push", "-q", "origin", "HEAD", timeout=PUSH_TIMEOUT).returncode
            except subprocess.TimeoutExpired:
                result = "timeout"
                break
            if result == 0:
                break
        self.pushed_at = time.time()
        if result == "timeout":
            self.say("git push timed out after %d s; it is tried again at the next fifteen-minute mark"
                     % PUSH_TIMEOUT)
        elif result != 0:
            self.say("git push exited %s; it is tried again at the next fifteen-minute mark" % result)
        return result

    def folder(self, arm, seed):
        """runs/evolve4/ARM-sSEED, for an arm of the study and a whole-number seed."""
        if arm not in ARMS or not isinstance(seed, int):
            raise ValueError("not a run of the study: %r, %r" % (arm, seed))
        return self.runs / ("%s-s%d" % (arm, seed))

    def kept(self, arm, seed):
        """Whether a run is kept whole: its generation log, copied last, is in data/evolve4/."""
        return (self.data / ("%s-s%d.jsonl" % (arm, seed))).exists()

    def count(self):
        """How many runs are kept: their generation logs in data/evolve4/."""
        return sum(1 for p in self.data.glob("*.jsonl") if re.fullmatch(r"[a-z]+-s\d+\.jsonl", p.name))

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
        """With --backup, under self.keeping: commit a kept run's files and nothing else, its message exactly
        backup_message()'s. The exit status of the commit (or of the add that failed), or "timeout"."""
        paths = [str(p.relative_to(self.root)) for p in kept]
        try:
            result = self.git("add", "--", *paths).returncode
            if result == 0:
                result = self.git("commit", "-q", "-m", backup_message(name, self.count(), self.total),
                                  "--", *paths).returncode
        except subprocess.TimeoutExpired:
            result = "timeout"
        if result != 0:
            self.say("git commit for %s %s; the files are kept, and the end of the batch commits what is left"
                     % (name, "timed out after %d s" % GIT_TIMEOUT if result == "timeout" else "exited %s" % result))
        return result

    def sweep(self):
        """With --backup, at the end: one commit of the files of data/evolve4/ that no commit holds yet, new or
        changed (nothing removed), marked [skip ci]. Its exit status, None with nothing to commit, or "timeout"."""
        with self.keeping:
            try:
                listed = self.git("status", "--porcelain", "-z", "--untracked-files=all", "--", "data/evolve4")
                if listed.returncode != 0:
                    self.say("git status of data/evolve4/ exited %s (%s); nothing is swept"
                             % (listed.returncode, listed.stderr.strip()))
                    return listed.returncode
                paths = [entry[3:] for entry in listed.stdout.split("\0")
                         if entry and "D" not in entry[:2] and kept_file(entry[3:])]
                if not paths:
                    return None
                result = self.git("add", "--", *paths).returncode
                if result == 0:
                    result = self.git("commit", "-q", "-m", SWEEP_MESSAGE, "--", *paths).returncode
            except subprocess.TimeoutExpired:
                result = "timeout"
        if result != 0:
            self.say("git commit of what was left in data/evolve4/ %s"
                     % ("timed out after %d s" % GIT_TIMEOUT if result == "timeout" else "exited %s" % result))
        return result

    def job(self, arm, seed):
        """One run: skipped if kept; else made from scratch, up to three times, until it is complete; then kept,
        committed with --backup, and its bulk deleted. Three failures, a change to the code or to where HEAD is,
        and anything unexpected stop the batch: it is noted, and no run starts after it."""
        name = "%s-s%d" % (arm, seed)
        try:
            self._job(arm, seed, name, self.folder(arm, seed))
        except Exception as error:                              # noqa: BLE001: whatever it is, the batch stops
            why = "%s: %s" % (type(error).__name__, error)
            self.stop("%s met an unexpected %s" % (name, why))  # first: a note or a line that fails stops nothing
            for tell in (lambda: self.note(job=name, error="unexpected: " + why),
                         lambda: self.say("%s: unexpected %s; no run starts after it" % (name, why))):
                try:
                    tell()
                except Exception:                               # noqa: BLE001: a full disk, a closed terminal
                    pass

    def _job(self, arm, seed, name, out):
        if self.kept(arm, seed):
            return
        for attempt in range(1, ATTEMPTS + 1):
            if self.stopping.is_set():
                self.note(job=name, skipped="not made: the batch stops (%s)" % self.why)
                return
            with self.keeping:
                why = self.unready()
            if why:
                self.stop(why)
                self.note(job=name, stopped=why)
                self.say("%s: no run starts: %s" % (name, why))
                return
            if out.exists():
                shutil.rmtree(out)                              # from scratch: nothing of an earlier try is left
            out.mkdir(parents=True)
            started, clock = now(), time.monotonic()
            code = self.launch(arm, seed, out)
            minutes = (time.monotonic() - clock) / 60
            files = complete(out, arm, code)
            self.note(job=name, attempt=attempt, exit=code, report=(out / (NAMES["net_report"] % arm)).is_file(),
                      files=found(out), started=started)
            if files:
                with self.keeping:
                    kept = self.keep(name, files)
                    have = self.count()
                    committed = self.commit(name, kept) if self.backup else None
                pushed = self.push_if_due() if self.backup else None
                try:
                    gone = self.drop_bulk(out, arm)
                except OSError as error:                        # the run is kept: a folder left over stops nothing
                    gone = "not deleted: %s" % error
                self.note(job=name, kept=len(kept), commit_exit=committed, push_exit=pushed, deleted=gone)
                self.say("%-10s s%-2d kept after %.1f min; %d of %d runs kept" % (arm, seed, minutes, have,
                                                                                  self.total))
                return
        self.stop("%s was not complete three times" % name)
        self.note(job=name, error="not complete three times: the study stops")
        self.say("%s: not complete three times; no run starts after it" % name)

    def run_all(self, jobs=JOBS, workers=8):
        """Every run of `jobs` not kept yet, `workers` at a time. None once every run is kept (and, with --backup,
        committed and pushed), with runs/evolve4/batch.done written; otherwise, why not."""
        self.runs.mkdir(parents=True, exist_ok=True)
        self.data.mkdir(parents=True, exist_ok=True)
        (self.runs / "batch.done").unlink(missing_ok=True)
        self.total = len(jobs)
        self.begin()
        todo = [job for job in jobs if not self.kept(*job)]
        info = machine()
        self.note(batch="started", commit=self.head, branch=self.branch, workers=workers, to_run=len(todo),
                  of=len(jobs), backup=self.backup, push_exit=self.push() if self.backup else None, **info)
        self.say("evolve-4: %d of %d runs to make, %d at a time%s; commit %s on %s, %s; notes in %s"
                 % (len(todo), len(jobs), workers, " with --backup" if self.backup else "", (self.head or "?")[:10],
                    self.branch, info["cpu"] or info["machine"], self.status))
        pool = ThreadPoolExecutor(workers)
        try:
            for future in [pool.submit(self.job, *job) for job in todo]:
                future.result()
        except KeyboardInterrupt:                               # no run starts after this, and none is retried
            self.stop("interrupted")
            self.note(batch="interrupted")
            self.say("interrupted; no run starts after this, and those under way finish")
            raise
        finally:
            pool.shutdown(wait=True, cancel_futures=True)
        left = ["%s-s%d" % job for job in jobs if not self.kept(*job)]
        swept = self.sweep() if self.backup else None
        pushed = self.push() if self.backup else None
        dirty = ""
        if self.backup:
            try:
                status = self.git("status", "--porcelain", "--", "data/evolve4")
                if status.returncode == 0:
                    dirty = status.stdout.strip()
                else:
                    dirty = "git status exited %s (%s)" % (status.returncode, status.stderr.strip())
            except subprocess.TimeoutExpired:
                dirty = "git status timed out after %d s" % GIT_TIMEOUT
            if dirty.startswith("git status"):
                self.say("%s: whether data/evolve4/ is all committed cannot be read" % dirty)
        self.note(batch="finished", not_kept=left, sweep_exit=swept, push_exit=pushed, uncommitted=dirty or None,
                  stopped=self.why)
        if left:
            why = "%d runs are not kept; the study waits until the cause is found (%s)" % (len(left), self.status)
        elif self.backup and pushed != 0:
            why = "every run is kept, but the last backups could not be pushed"
        elif dirty:
            why = "every run is kept, but data/evolve4/ holds changes not committed:\n  %s" % dirty
        else:
            (self.runs / "batch.done").write_text(now() + "\n", encoding="utf-8")
            self.say("evolve-4: every run is kept; batch.done written")
            return None
        self.say("evolve-4: %s; no batch.done" % why.splitlines()[0])
        return why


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
    batch = Batch(ROOT, backup=opt.backup)
    why = take_lock(batch.runs)
    if why:
        sys.exit(why)
    awake = None
    try:
        busy = worlds_running(batch.runs)
        if busy:
            sys.exit("worlds are already at work in %s, and two batches may not write there at once:\n  %s"
                     % (batch.runs, "\n  ".join("process %d: %s" % pair for pair in busy)))
        awake = stay_awake()
        why = batch.run_all(JOBS, workers(os.environ))
    finally:
        drop_lock(batch.runs)
        if awake is not None:
            awake.terminate()
    if why:
        sys.exit(why)
    return 0


if __name__ == "__main__":
    sys.exit(main())
