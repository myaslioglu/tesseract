# data/single_brain

The single-brain study: nine arms of one brain or one lineage, twenty seeds
each (7 to 26), at evolve-3's settings (thirty generations, eras of 1, 2 and 3
hops over 3/12/15 generations, K = 12, 800 SGD steps per life, momentum 0.9,
up to 6 layers). Plan and results: `docs/SINGLE_BRAIN_STUDY.md`; analysis:
`docs/make_single_brain.py`; the script that made the runs:
`docs/run_single_brain.py`.

For each run, `<arm>-s<seed>`:

- `.jsonl`: one record per generation (`net_world*.jsonl`); `"grew": 1` marks
  a generation after which the brain added a layer;
- `.organisms.jsonl`: the brain, every generation;
- `.config.json`: the run's settings, and the code that made it.

| arm | flags, besides the shared ones |
|---|---|
| `train1`, `train3`, `train5`, `train6` | `--control train --layers 1`, `3`, `5`, `6` |
| `grow` | `--control grow --patience 2` |
| `grow1`, `grow4` | `--control grow --patience 1`, `--patience 4` |
| `line4` | `--control line --layers 4 --arch-mu 0` |
| `line4a` | `--control line --layers 4 --arch-mu 0.3` |

The shared flags are `--gens 30 --K 12 --steps 800 --eras 3,12,15 --momentum
0.9 --max-layers 6`; the arms of the first three rows were also given
`--arch-mu 0.3`, which a brain that is never mutated does not read. The
study's other three arms are evolve-3's `evolve`, `train2` and `train4`, in
`data/evolve3/`.

All 180 runs were made with the same two programs (`pill.py` 29be97d5,
`world_net.py` 2241a91e, as git hashes them), on 13 and 14 November 2026. The
settings files name many commits, because each finished run was committed as
a backup while the others ran: every one of them is commit 3d9c50c, which
holds the plan, or a backup made after it. (These are commits of the author's
working repository, which is not public.)

`pilot/` holds the pilot runs the plan describes, on seeds 101 to 108, which
are not the study's. The eight `train3` pilots were made before a run
recorded its code.
