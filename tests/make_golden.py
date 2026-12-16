#!/usr/bin/env python3
"""Record the small runs that tests/test_golden.py compares against.

    python3 tests/make_golden.py

tests/golden/cases.json names each run and its flags. For each, this writes
<name>.jsonl (one record per generation) and <name>.organisms.jsonl (one
record per organism per generation) into tests/golden/.

Nine of the records kept there were made with the code of version 2.0.0,
before any change the tests guard; grow and line were recorded when those two
controls were added, exact and floor (--rank exact with --questions, and
--control floor) when those were, and the imm-* records, one for each arm of
--immune, when evolve-4's immune system was added. They hold the neural world
to its word: the same flags and seed give the same organisms, generation by
generation. Run this again only when a change to what a seed produces is
intended, and say so in the commit. Otherwise a difference is a bug in the
change, not in the record. One is not: on a machine whose exp() rounds
differently from the one that made a record (see helpers.same), a few learning
rates come out different in their last bit. Keep the record as it was.

The runs are small so the test is quick, and chosen to cover the code: each
survival rule, every control, eras, growth and loss of layers and width, a
brain that learns, hunts (hunt), refusals of kin (score) and of clones
(clone), and every event of the immune world: breaches and the self-check that
finds them, offers made and starved, cassettes installed and reverted,
forgeries taken and refused, and trapdoored cassettes (ImmuneCoverage in
tests/test_golden.py checks that each happens).
"""
import json
import os
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import GOLDEN, neural_run                 # noqa: E402


def main():
    cases = json.loads((GOLDEN / "cases.json").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as tmp:
        with ThreadPoolExecutor(os.cpu_count() or 2) as pool:
            runs = {name: pool.submit(neural_run, args, Path(tmp) / name) for name, args in cases.items()}
        for name, run in runs.items():
            gens, orgs = run.result()
            for records, suffix in ((gens, ".jsonl"), (orgs, ".organisms.jsonl")):
                with open(GOLDEN / (name + suffix), "w", encoding="utf-8") as fh:
                    fh.writelines(json.dumps(r) + "\n" for r in records)
            print("%-7s %2d generations, %3d organism records, %d hunts, refused: %d kin, %d clone"
                  % (name, len(gens), len(orgs), sum(g["hunts"] for g in gens),
                     sum(g["refused_kin"] for g in gens), sum(g["refused_clone"] for g in gens)))


if __name__ == "__main__":
    main()
