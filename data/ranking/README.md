# data/ranking

The ranking study: populations at evolve-3's settings, cut to its first
fifteen generations (three of one hop, twelve of two; K = 12, 800 SGD steps
per life, momentum 0.9, architecture mutation 0.3, up to 6 layers). Plan and
results: `docs/RANKING_STUDY.md`; analysis: `docs/make_ranking.py`; the script
that makes the runs: `docs/run_ranking.py`.

For each run, `<arm>-s<seed>`:

- `.jsonl`: one record per generation (`net_world*.jsonl`);
- `.organisms.jsonl`: one record per organism per generation; `acc` is the
  accuracy survival saw, `acc_by_hop` the accuracy at each depth on 128
  questions of its own, which survival does not see;
- `.config.json`: the run's settings, and the code that made it.

| arm | seeds | flags, besides the shared ones |
|---|---|---|
| `evolve` | 27 to 46 | `--rank score` (seeds 7 to 26 of this arm are the first fifteen generations of `data/evolve3/evolve-s*`) |
| `exact` | 7 to 46 | `--rank exact --questions 1024` |
| `exact128` | 7 to 46 | `--rank exact --questions 128` |
| `floor` | 7 to 46 | `--control floor --rank score` |

The shared flags are `--gens 15 --K 12 --steps 800 --eras 3,12,15 --momentum
0.9 --arch-mu 0.3 --max-layers 6`.

`pilot/` holds the pilot runs the plan describes, on seeds 101 and 102, which
are not the study's.
