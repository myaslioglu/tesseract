#!/usr/bin/env bash
# Run a command inside the locked-down Tesseract container.
#
#   docker/run.sh python3 world_net.py --gens 30 --eras 3,12,15 --momentum 0.9 \
#                                      --arch-mu 0.3 --max-layers 6 --rank score
#   docker/run.sh python3 world.py --gens 80 --K 60
#   docker/run.sh python3 spore.py --selftest      # the default if no command
#
# The container has no network, a read-only image, a non-root user, and caps on
# processes, memory and CPU. The world runs in /work, a RAM tmpfs that is thrown
# away when the container exits, so nothing the organisms write persists or
# escapes. To keep the output of a run, point TESSERACT_OUT at a host directory;
# it is bind-mounted at /work instead of the tmpfs and holds the code plus that
# run's logs.
#
# Knobs (environment variables):
#   TESSERACT_IMAGE   image tag               (default tesseract-life:latest)
#   TESSERACT_MEM     memory cap              (default 2g)
#   TESSERACT_CPUS    CPU cap                 (default 2)
#   TESSERACT_PIDS    max processes           (default 256)
#   TESSERACT_WORK    tmpfs size for /work    (default 512m)
#   TESSERACT_OUT     host dir to keep output (default none: ephemeral tmpfs)
set -euo pipefail

IMAGE="${TESSERACT_IMAGE:-tesseract-life:latest}"
MEM="${TESSERACT_MEM:-2g}"
CPUS="${TESSERACT_CPUS:-2}"
PIDS="${TESSERACT_PIDS:-256}"
WORK="${TESSERACT_WORK:-512m}"

args=(
    --rm
    --network none                       # no sockets, for the world or its children
    --read-only                          # the image filesystem cannot be changed
    --cap-drop ALL                       # no Linux capabilities
    --security-opt no-new-privileges     # no setuid escalation
    --pids-limit "$PIDS"                 # a mutated child cannot fork-bomb the host
    --memory "$MEM" --memory-swap "$MEM" # hard memory cap, no swap
    --cpus "$CPUS"
    --tmpfs /tmp:rw,nosuid,nodev,noexec,size=64m,uid=1000,gid=1000
)

if [ -n "${TESSERACT_OUT:-}" ]; then
    mkdir -p "$TESSERACT_OUT"
    args+=(-v "$(cd "$TESSERACT_OUT" && pwd):/work")
else
    # Ephemeral workspace in RAM. noexec: a child may write a file but cannot
    # execve it; running python3 on a .py reads it as data, so the world is fine.
    args+=(--tmpfs "/work:rw,nosuid,nodev,noexec,size=$WORK,uid=1000,gid=1000")
fi

[ -t 0 ] && [ -t 1 ] && args+=(-it)

exec docker run "${args[@]}" "$IMAGE" "$@"
