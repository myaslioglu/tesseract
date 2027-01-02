"""Shared by the tests: where the repository is, and how to run a world."""
import json
import math
import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
GOLDEN = REPO / "tests" / "golden"

# Several worlds run side by side in these tests. Left alone, each one's
# linear-algebra library starts a thread per core and they fight over them.
# One thread each is faster, and a run's records are the same either way.
ONE_THREAD = {"OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}


def jsonl(path):
    with open(path, encoding="utf-8") as fh:
        return [json.loads(line) for line in fh]


def run(script, args=(), cwd=None, stdin=None, timeout=1800, env=None):
    """Run a program with this interpreter; returns the finished process, whatever its exit code."""
    return subprocess.run([sys.executable, str(script)] + [str(a) for a in args], cwd=cwd, input=stdin,
                          capture_output=True, text=True, timeout=timeout,
                          env=dict(os.environ, **ONE_THREAD, **(env or {})))


def own_folder(folder, *programs):
    """Copy programs into `folder`: a world started without --out writes next to itself."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    for name in programs:
        shutil.copy(REPO / name, folder / name)
    return folder


def neural_run(args, folder):
    """One run of world_net.py in a folder of its own: its generation records and its organism records.

    The folder holds pill.py and world_net.py, all a run needs, as the
    reproduction notes say; an --immune run also gets the two modules it imports.
    """
    immune = ("immune.py", "immune_world.py") if "--immune" in args else ()
    folder = own_folder(folder, "pill.py", "world_net.py", *immune)
    done = run(folder / "world_net.py", args, cwd=folder)
    if done.returncode != 0:
        raise AssertionError("world_net.py %s failed:\n%s" % (" ".join(args), done.stderr[-2000:]))
    return jsonl(next(folder.glob("net_world*.jsonl"))), jsonl(next(folder.glob("net_organisms*.jsonl")))


def same(a, b):
    """Equal, except that floats may differ in their last bits.

    A library's exp() rounds differently from one processor to the next: with
    NumPy's AVX-512 kernels off, a learning rate came out as ...637 where the
    record says ...635. A relative difference under 1e-9 is that; anything a
    changed draw or formula produces is far larger. Counts, names and the
    shape of a record must match exactly.
    """
    if isinstance(a, bool) or isinstance(b, bool):
        return a is b
    if isinstance(a, float) or isinstance(b, float):
        return isinstance(a, (int, float)) and isinstance(b, (int, float)) and math.isclose(a, b, rel_tol=1e-9)
    if isinstance(b, dict):
        return isinstance(a, dict) and a.keys() == b.keys() and all(same(a[k], b[k]) for k in b)
    if isinstance(b, list):
        return isinstance(a, list) and len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    return a == b


def first_difference(fresh, kept):
    """None if `fresh` reproduces every kept record, key for key; otherwise a sentence naming the first that differs.

    Only the keys of the kept record are compared, so a log may gain a field
    without invalidating older records. It may not lose or change one.
    """
    for i, (a, b) in enumerate(zip(fresh, kept)):
        diff = {k: (a.get(k, "<missing>"), b[k]) for k in b if k not in a or not same(a[k], b[k])}
        if diff:
            where = "generation %s" % b.get("gen", "?") + (", organism %s" % b["id"] if "id" in b else "")
            return "record %d (%s) differs, as (now, kept): %s" % (i, where, diff)
    if len(fresh) != len(kept):
        return "%d records now, %d kept; the first %d agree" % (len(fresh), len(kept), min(len(fresh), len(kept)))
    return None
