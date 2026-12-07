"""One lock for everything that reads-modifies-writes state.json / journal / orders:
run_daily.py (blocking, waits up to a few minutes) and monitor.py (non-blocking: skips its cycle)."""
from __future__ import annotations
import fcntl, os, time
from contextlib import contextmanager
from pathlib import Path

LOCK = Path(__file__).resolve().parent / "desk.lock"


class LockBusy(Exception):
    pass


@contextmanager
def desk_lock(blocking: bool = True, timeout: float = 600.0):
    f = open(LOCK, "a+")
    t0 = time.time()
    while True:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            break
        except BlockingIOError:
            if not blocking or time.time() - t0 > timeout:
                f.close()
                raise LockBusy("desk lock is held by another process")
            time.sleep(1)
    try:
        f.seek(0); f.truncate(); f.write(f"{os.getpid()}\n"); f.flush()
        yield
    finally:
        fcntl.flock(f, fcntl.LOCK_UN)
        f.close()
