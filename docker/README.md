# Running the world in a locked-down container

The organisms are already fenced in software: an expression must pass an AST
whitelist, each one runs in a subprocess under a wall-clock timeout and a
512 MB address-space limit, and no organism's code is given a socket
([Containment](../README.md#27-containment)). This directory adds a second,
operating-system-level cage around the whole simulation, so that even a bug in
the first fence cannot reach the network, the host filesystem, or anything the
run was not handed.

It is defence in depth, nothing more. It does not change what the organisms do;
it narrows what the process they run in is able to touch.

## What the cage guarantees

`docker/run.sh` starts the container with:

| flag | effect | checked |
|---|---|---|
| `--network none` | no network interface but loopback; sockets to the outside fail | reaching `1.1.1.1:53` → `Network is unreachable` |
| `--read-only` | the image filesystem cannot be written | writing `/app` or `/usr` → `Read-only file system` |
| non-root user (`life`, uid 1000) | the process holds no root in the container | `id` → `uid=1000(life)` |
| `--cap-drop ALL`, `--security-opt no-new-privileges` | no Linux capabilities, no setuid escalation | |
| `--pids-limit 256` | a mutated child cannot fork-bomb the host | `pids.max` = 256 |
| `--memory 2g --memory-swap 2g` | a hard memory cap, no swap | `memory.max` ≈ 2 GiB |
| `--cpus 2` | a CPU cap | |
| `/work` on a RAM `tmpfs` (`nosuid,nodev,noexec`) | the only writable place; thrown away when the container exits | a run's `net_pop/`, `*.jsonl` are gone in the next container |

Each world script writes its population, logs and children next to its own file,
so the entrypoint copies the read-only code from `/app` into the writable `/work`
and runs there. `/app` is never modified; `/work` is fresh RAM on every run.

## Build

```bash
docker build -t tesseract-life:latest -f docker/Dockerfile .
```

The image is `python:3.12-slim-bookworm` plus NumPy and Pillow, installed at
build time. The running container has no network, so nothing is installed or
fetched at run time.

## Run

```bash
# a world that deepens (the version-2 run), fully contained
docker/run.sh python3 world_net.py --gens 30 --eras 3,12,15 --momentum 0.9 \
                                   --arch-mu 0.3 --max-layers 6 --rank score

# the expression world
docker/run.sh python3 world.py --gens 80 --K 60

# the spore's self-test (the default if you give no command)
docker/run.sh
```

By default the run is **ephemeral**: everything the organisms write lives in RAM
and disappears when the container exits. To keep a run's output, point
`TESSERACT_OUT` at a host directory; it is bind-mounted at `/work` and holds the
code plus that run's logs:

```bash
TESSERACT_OUT=./run-01 docker/run.sh python3 world_net.py --gens 30 --eras 3,12,15 \
  --momentum 0.9 --arch-mu 0.3 --max-layers 6 --rank score
ls run-01/net_world.jsonl
```

### Knobs (environment variables)

| variable | meaning | default |
|---|---|---|
| `TESSERACT_IMAGE` | image tag | `tesseract-life:latest` |
| `TESSERACT_MEM` | memory cap | `2g` |
| `TESSERACT_CPUS` | CPU cap | `2` |
| `TESSERACT_PIDS` | max processes | `256` |
| `TESSERACT_WORK` | tmpfs size for `/work` | `512m` |
| `TESSERACT_OUT` | host directory to keep output in | none (ephemeral) |

## Building behind a TLS-intercepting proxy

If your network inspects TLS (a corporate proxy, or a sandbox like the one this
was developed in), `pip` inside the build cannot verify PyPI's certificate.
**Trust the proxy's CA; never disable verification.** Two clean options:

- Point pip at the proxy's CA bundle, verification still on:
  `--build-arg PIP_EXTRA_ARGS="--cert /path/inside/build/ca.crt"` (the CA has to
  be in the build context so pip can read it), or set `PIP_CERT`/`REQUESTS_CA_BUNDLE`.
- Pre-download the wheels where pip already trusts the CA, then build offline:
  ```bash
  pip download --only-binary=:all: --python-version 3.12 --implementation cp \
    --abi cp312 --platform manylinux2014_x86_64 numpy==2.2.6 pillow==12.2.0 -d wheels
  # then install in the Dockerfile with: --no-index --find-links=/wheels
  ```

Do not pass `--trusted-host`: it turns certificate checking off.
