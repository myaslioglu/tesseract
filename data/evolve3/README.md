# data/evolve3

Twenty seeds (7 to 26) per arm, thirty generations, eras of 1, 2 and 3 hops
(3/12/15 generations), K = 12, 800 SGD steps per life, momentum 0.9,
architecture mutation 0.3, up to 6 layers. Analysis: `docs/make_evolve3.py`;
write-up: `docs/EVOLVE3.md`.

For each run, `<arm>-s<seed>`:

- `.jsonl`: one record per generation (`net_world*.jsonl`);
- `.organisms.jsonl`: one record per organism per generation, with where its
  energy came from (inherited, habitat fertility, this life's gain) and
  whether it survived;
- `.config.json`: the run's settings.

The commits named here are those of the author's working repository, which is not
public.

| arm | flags | code |
|---|---|---|
| `evolve` | `--rank score` | commit 0d72f5c |
| `evolveE`, seeds 12-26 | `--rank energy` | commit 0d72f5c |
| `evolveE`, seeds 7-11 | the evolve-2 runs, read from `data/evolve2/` (no organism logs) | commit d82eb7b |
| `drift` | `--control drift` | commit 2d7043c |
| `train2` | `--control train --layers 2` | commit 2d7043c |
| `train4` | `--control train --layers 4` | commit 2d7043c |

The control arms' organism logs predate the `pts` field; points can be
recomputed as `round(24 * acc) + round(4 * ret)`, times 0.6 for a hunter. The
configs of the control runs predate the `rank` key; those runs rank nothing.
Runs that end before generation 30 died out (`EXTINCTION` in the run's output):
`evolve` seeds 11 and 23, `evolveE` seeds 22 and 26.

One child is missing from `evolveE` seed 24. Thirteen were born in generation
5; two of them drew the same id, the second file replaced the first, and
generation 6 has twelve brains (parent `006-2099`, brood 3, has two children
there). It is the only such loss in these runs: in every other change of
generation, the next generation has as many brains as were born. The code now
draws a new id instead. With it this run matches
the archive up to generation 5 and has thirteen brains in generation 6; the
code the run was made with (commit 0d72f5c) reproduces it as it is here.

`diagnosis/evolve2-s9-rerun.*` is seed 9 of evolve-2 (energy rule) rerun for 25
generations with every organism logged, code of commit 2d7043c. Its
per-generation log matches `data/evolve2/evolve-s9.jsonl` exactly over those
generations; `docs/EVOLVE3.md` uses it to explain why that run lost its best
brains.
