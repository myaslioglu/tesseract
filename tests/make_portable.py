#!/usr/bin/env python3
"""Record the nine runs of tests/test_archive.py on the path every machine can take.

    python3 tests/make_portable.py

For each run this writes its first generations (and their organisms) into
tests/portable/, under the name its archive has in data/. The runs are made
with the environment test_archive.PORTABLE: OpenBLAS's kernels for AVX2 with
FMA, and NumPy's own loops without the wider instruction sets. On that path
the same seed gives the same records on any x86-64 processor of the last ten
years, which the path a machine takes by itself does not (see test_archive).

These records are not the archive: they say what this code produced on that
path on the day they were made, as tests/golden/ does for its small runs. Run
this again only when a change to what a seed produces is intended, and say so
in the commit.
"""
import json
import os
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_archive import KEPT_PORTABLE, PORTABLE, RUNS, again     # noqa: E402


def main():
    with tempfile.TemporaryDirectory() as tmp:
        with ThreadPoolExecutor(os.cpu_count() or 2) as pool:
            fresh = {name: pool.submit(again, name, Path(tmp) / str(i), PORTABLE) for i, name in enumerate(RUNS)}
        for name, (log, gens, _) in RUNS.items():
            generations, organisms = fresh[name].result()
            for records, path in ((generations, KEPT_PORTABLE / log),
                                  (organisms, KEPT_PORTABLE / log.replace(".jsonl", ".organisms.jsonl"))):
                path.parent.mkdir(parents=True, exist_ok=True)
                with open(path, "w", encoding="utf-8") as fh:
                    fh.writelines(json.dumps(r) + "\n" for r in records)
            print("%-42s %d generations, %3d organism records" % (name, len(generations), len(organisms)))


if __name__ == "__main__":
    main()
