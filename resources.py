"""One accelerator lease per Linux user across CLI, review and Portable workers."""

import fcntl
import os
import time
from contextlib import contextmanager
from pathlib import Path


def available():
    try:
        for row in Path("/proc/meminfo").read_text().splitlines():
            if row.startswith("MemAvailable:"):
                return int(row.split()[1]) // 1024
    except OSError:
        pass
    return None


@contextmanager
def lease(progress=None):
    root = Path(
        os.getenv("KINETIC_LOCK_DIR", Path.home() / ".cache" / "kinetic-director")
    )
    root.mkdir(parents=True, exist_ok=True)
    with (root / "accelerator.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            if progress:
                progress(phase="Waiting for local accelerator")
            fcntl.flock(lock, fcntl.LOCK_EX)
        deadline = time.monotonic() + 90
        while (mb := available()) is not None and mb < 1536:
            if progress:
                progress(phase=f"Waiting for memory · {mb} MB available")
            if time.monotonic() >= deadline:
                raise RuntimeError(
                    "Insufficient free memory. Retry when 1.5 GiB is available."
                )
            time.sleep(3)
        yield
