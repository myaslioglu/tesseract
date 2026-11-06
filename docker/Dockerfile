# A locked-down box for running the evolving world.
#
# The image carries a pristine, read-only copy of the code at /app. At run time
# the entrypoint copies it into an ephemeral, writable workspace (/work, a RAM
# tmpfs by default) and runs there, because each script writes its population,
# logs and children next to its own file. Nothing the organisms do can touch
# /app, the host, or the network. See docker/README.md and docker/run.sh for
# the runtime flags that complete the sandbox (--network none, --read-only,
# non-root, capped processes/memory/CPU).
FROM python:3.12-slim-bookworm

# The world needs NumPy; fractal.py (the drawing) needs Pillow. Installed at
# build time only; the running container has no network to install anything.
# PIP_EXTRA_ARGS is empty for a normal build; behind a TLS-intercepting proxy
# pass e.g. --build-arg PIP_EXTRA_ARGS="--trusted-host pypi.org --trusted-host files.pythonhosted.org".
ARG PIP_EXTRA_ARGS=""
RUN pip install --no-cache-dir $PIP_EXTRA_ARGS numpy==2.2.6 pillow==12.2.0

# A plain non-root user. It owns nothing in the image and cannot change it.
RUN useradd --create-home --uid 1000 --shell /usr/sbin/nologin life

# The pristine code, owned by root and never written to at run time.
WORKDIR /app
COPY --chown=root:root pill.py world.py world_net.py spore.py fractal.py ./
COPY --chown=root:root LICENSE README.md ./
COPY --chown=root:root docker/entrypoint.sh /usr/local/bin/entrypoint.sh
RUN chmod 0555 /usr/local/bin/entrypoint.sh

USER life
WORKDIR /work
ENV HOME=/work PYTHONDONTWRITEBYTECODE=1
ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
# Default: prove the organism lives, without touching anything outside /work.
CMD ["python3", "spore.py", "--selftest"]
