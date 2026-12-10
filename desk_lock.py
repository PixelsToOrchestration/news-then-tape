"""One lock for everything that reads-modifies-writes state.json / journal / orders.

Holders: run_daily.py (waits up to 10 min), monitor.py, intraday.py and options.py (each waits a short
time, longer in their critical windows). flock is released by the kernel when a process dies, so a crashed
holder can never leave a stale lock. The lock file records who holds it (name, pid, since) so a busy lock
is reported with the real holder, and stale labels can't mislead.
"""
from __future__ import annotations
import fcntl, os, time
import datetime as dt
from contextlib import contextmanager
from pathlib import Path

LOCK = Path(__file__).resolve().parent / "desk.lock"
HOLDER = LOCK.with_suffix(".holder")


class LockBusy(Exception):
    pass


def current_holder() -> str:
    try:
        txt = HOLDER.read_text().strip()
        pid = int(txt.split()[1])
        alive = Path(f"/proc/{pid}").exists()
        return txt + ("" if alive else " (process gone: label stale)")
    except Exception:
        return "unknown"


@contextmanager
def desk_lock(blocking: bool = True, timeout: float = 600.0, holder: str = ""):
    f = open(LOCK, "a+")
    t0 = time.time()
    while True:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            break
        except BlockingIOError:
            if not blocking or time.time() - t0 > timeout:
                f.close()
                raise LockBusy(f"desk lock busy after {time.time() - t0:.0f}s; holder: {current_holder()}")
            time.sleep(0.5)
    try:
        name = holder or Path(os.sys.argv[0]).name or "python"
        HOLDER.write_text(f"{name} {os.getpid()} since {dt.datetime.now().strftime('%H:%M:%S')}\n")
        yield
    finally:
        try:
            HOLDER.write_text("")
        except OSError:
            pass
        fcntl.flock(f, fcntl.LOCK_UN)
        f.close()
