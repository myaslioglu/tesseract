"""Helpers for the sense tests: a small compiled program and a bounded wait."""

import subprocess
import time
from pathlib import Path

SLEEPER = "int main(){sleep(30);return 0;}"


def compile_c(tmp_path, name, source=SLEEPER) -> Path:
    """Build `source` with `cc` into `tmp_path/name`. `unistd.h` is included, so the default sleeper compiles."""
    src = Path(tmp_path) / f"{name}.c"
    exe = Path(tmp_path) / name
    src.write_text(source)
    subprocess.run(["/usr/bin/cc", "-include", "unistd.h", "-o", str(exe), str(src)], check=True, timeout=60)
    return exe


def wait_for(predicate, timeout=5.0):
    """Poll `predicate` until it is true; fail the test when `timeout` seconds pass first."""
    deadline = time.monotonic() + timeout
    while True:
        if predicate():
            return True
        if time.monotonic() > deadline:
            raise AssertionError(f"condition not met within {timeout} s")
        time.sleep(0.02)
