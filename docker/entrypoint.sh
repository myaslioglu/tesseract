#!/bin/sh
# Copy the read-only code at /app into the writable workspace /work, then run
# the requested command there. Each world script writes its population, logs
# and children beside its own file (ROOT = the script's directory), so the code
# has to sit in a writable place; /app stays read-only and untouched.
#
# /work is a fresh RAM tmpfs on every run (see docker/run.sh), so nothing the
# organisms write survives the container unless you deliberately mount a
# directory there. The .synced guard means a mounted, persistent /work keeps
# its outputs across runs instead of being overwritten.
set -eu

if [ ! -e /work/.synced ]; then
    cp -a /app/. /work/
    : > /work/.synced
fi

exec "$@"
