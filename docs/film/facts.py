#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Is the story of the film true? This lives the hive of the film once more and checks every day and number it tells.

The film and the two-page summary (docs/media/) tell of one real run of the study of evolve-6: hive 1030, arm `whole`.
The drawings are drawings; names, days and numbers come from the run. What is asked here is what they say.

Usage: python3 docs/film/facts.py          # about a minute
On another kind of machine the last digits of the arithmetic differ, and the hive may take another course from the same
start (docs/EVOLVE6.md, "To see a hive"); then the names and days here belong to the course an Apple M4 took.
"""
import json
import os
import sys
from pathlib import Path

for _name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(_name, "1")                      # as in the study: with more threads the course is another
ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))
from beings import Params, World                          # noqa: E402

SEED, DAYS = 1030, 400
LINE = "Güneş Asya Beren Pelin Zuhal Eser Su Yıldız Sima Nehir".split()


class Watched(World):
    """The hive of the study, with two things written down that its records tell only a day later."""

    def __init__(self, *args, **kwargs):
        self.chose, self.struck, self.believed_at_birth = {}, [], {}
        super().__init__(*args, **kwargs)

    def decide(self, b, s, possible):
        choice, why = super().decide(b, s, possible)
        self.chose[b.id, self.today] = choice, why
        return choice, why

    def day(self):
        out = super().day()
        self.struck += [(self.today, who, "study" in works, kept > 0) for who, works, kept in self.board.tales]
        for b in self.alive:
            if b.id not in self.believed_at_birth:
                parent = next((p for p in self.alive + self.dead if p.id == b.parent), None)
                self.believed_at_birth[b.id] = (b.mind.born_with[1, 2], parent and parent.mind.believes("study", "danger"))
        return out


def main():
    genes = json.loads((ROOT / "data" / "evolve6" / "ancestors.json").read_text(encoding="utf-8"))["genes"]
    w = Watched(Params(), SEED, "whole", ancestors=genes)
    w.run(DAYS)
    every = {b.id: b for b in w.alive + w.dead}
    on = {r["day"]: r for r in w.records}
    storms = [d for d, r in on.items() if r["storm"]]
    wrong = []

    def true(what, got, said):
        print("%s  %s: %s%s" % ("yes" if got == said else "NO ", what, got, "" if got == said else ", but the film says %s" % (said,)))
        wrong.extend([what] if got != said else [])

    def attacks(being):
        return [(day, kept) for day, who, _, kept in w.struck if who == being.id]

    def lessons(being, work=None):
        return [day for (who, day), (choice, why) in sorted(w.chose.items()) if who == being.id and why.lesson
                and why.lesson[:2] == ("study", "danger") and choice == (work or choice)]

    def life(b):
        return b.generation, b.born, b.died

    true("what shelters in this hive", w.ways.shelter, "study")
    true("beings at the start, in all, generations", (12, len(every), max(b.generation for b in every.values())), (12, 373, 13))
    true("alive on days 33, 60, 92, 94, 140, 361, 400", tuple(on[d]["alive"] for d in (33, 60, 92, 94, 140, 361, 400)), (65, 37, 15, 18, 61, 81, 27))
    true("the most at once", max(r["alive"] for r in w.records), 81)
    first = [d for d in storms if d <= 51]
    true("the first storms", first, [24, 25, 33, 34, 35, 36, 37, 48, 49, 50, 51])
    true("their attacks, and how many got through", (sum(on[d]["attacks"] for d in first), sum(on[d]["breaches"] for d in first)), (245, 208))
    true("who studied on those days", sum(on[d]["choices"]["study"] for d in first), 0)

    pelin, ege, sun = every["b0035"], every["b0040"], every["b0050"]
    true("Pelin: name, generation, born, died", (pelin.name, *life(pelin)), ("Pelin", 2, 19, 99))
    true("Pelin studies, and for what", [(d, w.chose[pelin.id, d][0], w.chose[pelin.id, d][1].drive) for d in (67, 69, 71)], [(d, "study", "curiosity") for d in (67, 69, 71)])
    true("Pelin is attacked on days 68 to 73, and it is kept out", [a for a in attacks(pelin) if 68 <= a[0] <= 73], [(d, True) for d in (68, 69, 71, 72, 73)])
    true("the storm then", [d for d in storms if 64 <= d <= 80], list(range(68, 76)))
    true("the first to lean on it, and when", min((d, every[i].name, i) for (i, d), (_, why) in w.chose.items() if why.lesson and why.lesson[:2] == ("study", "danger")), (73, "Ege", ege.id))
    true("Güneş: name, generation, born, died", (sun.name, *life(sun)), ("Güneş", 2, 26, 97))
    true("Güneş is attacked from day 68 on, and it is kept out", [a for a in attacks(sun) if a[0] >= 68], [(69, False), (90, True), (93, True)])
    true("Güneş repairs itself", w.chose[sun.id, 70][0], "repair")
    true("Güneş first studies for safety", lessons(sun, "study")[0], 77)

    line = [sun]
    while line[-1].name != "Nehir":
        line.append(max((b for b in every.values() if b.parent == line[-1].id and (len(line) == 9 or any(c.parent == b.id and c.name == LINE[len(line) + 1] for c in every.values())) and b.name == LINE[len(line)]), key=lambda b: b.born))
    asya, star, river = line[1], line[7], line[9]
    true("the line", [b.name for b in line], LINE)
    true("its generations", [b.generation for b in line], list(range(2, 12)))
    true("the children of Güneş, and when", [(b.name, b.born) for b in every.values() if b.parent == sun.id], [("Asya", 94)])
    born, parent = w.believed_at_birth[asya.id]
    true("Asya is born believing what Güneş believes", abs(born - parent) < 0.02 and born > 0.5, True)
    true("Yıldız: generation, born, died", life(star), (9, 307, 348))
    true("storms in its life", [d for d in storms if star.born <= d <= star.died], [])
    true("Nehir: generation, born, died", life(river), (11, 349, 397))
    true("the first storm of its life", min(d for d in storms if d >= river.born), 361)
    true("Nehir studies for safety, born knowing it", (lessons(river)[0], w.chose[river.id, 362][0], w.chose[river.id, 362][1].lesson[3]), (362, "study", True))
    true("attacks on Nehir: the first, and which were kept out", (attacks(river)[0], [k for _, k in attacks(river)]), ((362, True), [True] * 10 + [False] * 3))

    parts = [[on[d] for d in range(a, a + 50)] for a in range(1, 400, 50)]
    share = [round(100 * sum(r["breaches"] for r in p) / sum(r["attacks"] for r in p)) if sum(r["attacks"] for r in p) else None for p in parts]
    true("of 100 attacks this many got through, by fifty days", share, [86, 72, 61, 58, 65, 47, None, 41])

    tests = {t["name"]: t for t in json.loads((ROOT / "data" / "evolve6" / "study" / "results.json").read_text(encoding="utf-8"))["tests"]}
    rows = [json.loads(line) for line in (ROOT / "data" / "evolve6" / "study" / "runs.jsonl").read_text(encoding="utf-8").splitlines()]
    for kind, said in (("study", (29, 49, 50)), ("guard", (5, 38, 50))):
        t = tests["whole - instinct, where %sing shelters" % {"study": "study", "guard": "guard"}[kind]]
        by_instinct = [r["main"] for r in rows if r["arm"] == "instinct" and r["shelter"] == kind]
        true("the study, where %sing shelters: %% more days of life, better in, of" % kind, (round(100 * t["mean"] / (sum(by_instinct) / len(by_instinct))), t["better"], t["hives"]), said)
    print("everything the film says is so" if not wrong else "%d things are not so: %s" % (len(wrong), "; ".join(wrong)))
    return bool(wrong)


if __name__ == "__main__":
    sys.exit(main())
