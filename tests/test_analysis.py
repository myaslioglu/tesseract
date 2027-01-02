"""The numbers in the write-ups still come out of the archived runs.

docs/make_evolve2.py, docs/make_evolve3.py and paper/make_figure.py print the
numbers the write-ups quote and then draw the figures. Each is run here on a
copy, in a folder of its own, so the figures kept in the repository are not
redrawn. tests/expected/ holds what each printed when the notes in docs/ and
the paper were last checked against it: a change there means the data or the
analysis changed, and the write-ups with them.

docs/seen_before_single_brain.py is checked the same way: it prints the two
counts from evolve-3's logs that the single-brain study's plan cites, and
draws nothing. So is docs/make_single_brain.py, that study's planned analysis:
tests/expected/make_single_brain.txt is what it printed the one time it was
run for the study (its random splits are seeded). docs/seen_before_ranking.py
does for the ranking study's plan what the first of these does for the
single-brain study's, and docs/make_ranking.py is that study's planned
analysis: tests/expected/make_ranking.txt is what it printed the one time it
was run for the study. docs/make_evolve4.py is evolve-4's planned analysis, and
tests/expected/make_evolve4.txt is what it printed the one time it was run for
the study; it imports matplotlib before it reads a record, so without matplotlib
it prints nothing and is compared only where matplotlib is installed.

The planned analyses of evolve-6, of the two studies of evolve-7 and of evolve-8
(docs/make_evolve6.py, make_evolve7.py, make_mirrors.py, make_memory.py) and the
paper's figures of the hives are run the same way, from the rows of measures
alone: the programs that made those rows are not in this repository.
"""
import importlib.util
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from helpers import REPO, run

EXPECTED = REPO / "tests" / "expected"
SCRIPTS = {"docs/make_evolve2.py": ["docs/img/evolve2.png", "docs/img/evolve2_s8.png"],
           "docs/make_evolve3.py": ["docs/img/evolve3.png"],
           "paper/make_figure.py": ["paper/fig_arms.pdf", "paper/fig_hops.pdf", "paper/fig_evolve3.pdf",
                                    "docs/img/arms.png"],
           "docs/seen_before_single_brain.py": [],
           "docs/seen_before_ranking.py": [],
           "docs/make_single_brain.py": ["docs/img/single_brain.png"],
           "docs/make_ranking.py": ["docs/img/ranking.png"],
           "docs/make_evolve4.py": ["docs/img/evolve4.png"],
           # the later studies, in this order: each takes its statistics from the ones before it
           "docs/make_evolve6.py": ["docs/img/evolve6_whole_instinct.png", "docs/img/evolve6_shelter.png"],
           "docs/make_evolve7.py": ["docs/img/evolve7_arms.png", "docs/img/evolve7_worth.png"],
           "docs/make_mirrors.py": ["docs/img/mirrors_worth.png", "docs/img/mirrors_shared.png"],
           "docs/make_memory.py": ["docs/img/memory_worth.png", "docs/img/memory_ready.png"],
           "paper/make_figure_hives.py": ["paper/fig_evolve8.pdf", "paper/fig_evolve10.pdf"]}
WRITTEN_TO = {"evolve6", "evolve7", "evolve8"}   # of data/: these studies' scripts write their results beside the rows
STOPS_FIRST = {"docs/make_evolve4.py"}   # imports matplotlib before it reads a record: without it, prints nothing
CAN_DRAW = importlib.util.find_spec("matplotlib") is not None


def numbers(stdout):
    """What a script printed, without the lines that only say which figure it wrote."""
    return [line for line in stdout.splitlines() if not line.startswith("wrote ")]


class WriteUps(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        for folder in ("docs/img", "paper"):
            (self.dir / folder).mkdir(parents=True)
        (self.dir / "data").mkdir()                    # the scripts find data/ next to their own folder
        for kept in sorted((REPO / "data").iterdir()):
            try:
                if kept.name in WRITTEN_TO:
                    raise OSError                      # a copy, so that nothing is written into the repository
                os.symlink(kept, self.dir / "data" / kept.name)
            except OSError:                            # no right to make links (Windows): a copy will do
                shutil.copytree(kept, self.dir / "data" / kept.name)

    def printed(self, script):
        copy = self.dir / script
        copy.write_text((REPO / script).read_text(encoding="utf-8"), encoding="utf-8")
        done = run(copy, cwd=self.dir)
        if CAN_DRAW or not SCRIPTS[script]:
            self.assertEqual(done.returncode, 0, done.stderr)
            for figure in SCRIPTS[script]:
                self.assertTrue((self.dir / figure).exists(), "%s did not draw %s" % (script, figure))
        else:                                          # the numbers are printed before the first figure
            self.assertIn("No module named 'matplotlib'", done.stderr)
        return numbers(done.stdout)

    def test_the_numbers_of_each_write_up_are_the_ones_recorded(self):
        for script in SCRIPTS:
            with self.subTest(script=script):
                if script in STOPS_FIRST and not CAN_DRAW:
                    continue                           # it prints no number without matplotlib; CI has it
                kept = (EXPECTED / (Path(script).stem + ".txt")).read_text(encoding="utf-8").splitlines()
                self.assertEqual(self.printed(script), kept)


if __name__ == "__main__":
    unittest.main()
