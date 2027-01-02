"""The one place the gate reads the time; tests replace now() through the frozen_now fixture."""

from __future__ import annotations

import time


def now() -> int:
    return int(time.time())
