#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""How others can tell by its rest that something is wrong with a being (evolve-7, part D): two ways of looking, compared.

In sixteen tuning hives in which nobody looks at itself and nobody speaks, who rested on which day is written down, and
beside it who was deceived. Then each of the two mirrors is asked what it would have said, day by day: once going by how many
days ago a being last rested, once as in mirrors.py, by how long it goes without rest over its last three rests.

Usage: python3 docs/see_rest.py       # some two minutes on an eight-core machine; prints the two lines of docs/MIRRORS.md
"""
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

for _name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(_name, "1")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import numpy as np                                        # noqa: E402

from mirrors import RESTS, Mirrors, Numbers, Seen, off    # noqa: E402

SEEDS, WITHIN = tuple(range(2031, 2047)), 10


class LastRest(Seen):
    """The way that was given up: only how many days ago it last rested."""
    def another_day(self, rested):
        super().another_day(rested)
        self.now = float(self.awake)


def lived(seed):
    """For every being its days: (day, whether it rested, 0 when well, 1 when lied to, 2 when born with a lie)."""
    born = json.loads((ROOT / "data" / "evolve7" / "ancestors.json").read_text(encoding="utf-8"))
    w = Mirrors(Numbers(), seed, "blind", ancestors=born["genes"], doubt=born["doubt"]["all"])
    days, decide = {}, w.decide

    def decides(b, s, possible):
        choice, why = decide(b, s, possible)
        days.setdefault(b.id, []).append((w.today, choice == "rest", 0 if b.truth.lied is None else 2 if b.deep_at_birth else 1))
        return choice, why
    w.decide = decides
    w.run(400)
    return days


def spoken(hive, way, far):
    """What each mirror would have said: for every being and day, which of the two."""
    seen = {who: way() for who in hive}
    by_day = {}
    for who, days in hive.items():
        for day, rested, _ in days:
            by_day.setdefault(day, []).append((who, rested))
    words = {}
    for day in sorted(by_day):
        for who, rested in by_day[day]:
            seen[who].another_day(rested)
        now = {who: seen[who].now for who, _ in by_day[day]}
        for who, _ in by_day[day]:
            s, usual = seen[who], float(np.median([v for other, v in now.items() if other != who] or [now[who]]))
            words[who, day] = (len(s.between) == RESTS and off(s.now, s.usual) > far,
                               bool(s.between or s.now >= usual) and off(s.now, usual) > far)
        for who, _ in by_day[day]:
            seen[who].remember(Numbers().remembers)
    return words


def main():
    with ProcessPoolExecutor(max(1, (os.cpu_count() or 2) - 2)) as pool:
        hives = list(pool.map(lived, SEEDS))
    for name, way, far in (("how many days ago it last rested, 1.5 doublings off", LastRest, 1.5),
                           ("over its last three rests, 1 doubling off", Seen, Numbers().too_far)):
        well, soon = [], {(mirror, kind): [] for mirror in (0, 1) for kind in (1, 2)}
        for hive in hives:
            words = spoken(hive, way, far)
            for who, days in hive.items():
                well += [words[who, day] for day, _, kind in days if kind == 0]
                for kind in (1, 2):
                    mine = [day for day, _, k in days if k == kind]
                    if len(mine) >= WITHIN:
                        for mirror in (0, 1):
                            soon[mirror, kind].append(any(words[who, day][mirror] for day in mine[:WITHIN]))
        print("%s: to the well, remembers on %.1f %% of the days, compares on %.1f %%" % (name, *(100 * np.mean(well, axis=0))))
        for kind, said in ((1, "lied to"), (2, "born with a lie")):
            print("    %-16s spoken to within %d days: remembers %.0f %%, compares %.0f %% (of %d)" % (
                said, WITHIN, *(100 * np.mean(soon[mirror, kind]) for mirror in (0, 1)), len(soon[0, kind])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
