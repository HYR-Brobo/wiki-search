import os
import time
from contextlib import contextmanager


@contextmanager
def locked(data, timeout=30.0, poll=0.1):
    data.mkdir(parents=True, exist_ok=True)
    if os.name == 'nt':
        import msvcrt
        busy = PermissionError
    else:
        import fcntl
        busy = BlockingIOError
    deadline = time.monotonic() + max(0.0, float(timeout))
    with (data/'.index.lock').open('a+b') as f:
        while True:
            f.seek(0)
            try:
                if os.name == 'nt':
                    msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except busy as exc:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError('Index lock busy') from exc
                time.sleep(min(poll, remaining))
        yield  # Closing the handle releases the lock on both platforms.
