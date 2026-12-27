"""Background worker. Runs inside the API process by default, or on its own with `lumenos worker`."""

import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from .config import get_settings
from .services import generation

log = logging.getLogger("lumenos.worker")


class Worker:
    def __init__(self, idle_seconds: float = 0.5):
        self.idle = idle_seconds
        self.stop = threading.Event()
        self.slots = threading.Semaphore(get_settings().worker_concurrency)
        self.pool = ThreadPoolExecutor(get_settings().worker_concurrency, thread_name_prefix="lumenos-job")

    def _job(self, gid: str) -> None:
        try:
            generation.run(gid)
        except Exception:
            # The lease runs out and recover() decides what is safe to do.
            log.exception("job %s crashed", gid)
        finally:
            self.slots.release()

    def _take(self) -> str | None:
        if not self.slots.acquire(timeout=self.idle):
            return None
        gid = None
        try:
            gid = generation.claim()
        finally:
            if gid is None:
                self.slots.release()
        if gid:
            self.pool.submit(self._job, gid)
        return gid

    def loop(self) -> None:
        checked = 0.0
        while not self.stop.is_set():
            gid = None
            try:
                if time.monotonic() - checked > 10:
                    checked = time.monotonic()
                    if count := generation.recover():
                        log.warning("recovered %d jobs from a stopped worker", count)
                gid = self._take()
            except Exception:
                log.exception("worker loop error")
            if gid is None:
                self.stop.wait(self.idle)
        self.pool.shutdown(wait=True)

    def start(self) -> threading.Thread:
        thread = threading.Thread(target=self.loop, name="lumenos-worker", daemon=True)
        thread.start()
        return thread


def drain(limit: int = 200) -> None:
    """Run queued jobs in this thread until none are left. For the CLI and for tests."""
    for _ in range(limit):
        gid = generation.claim()
        if gid:
            generation.run(gid)
            continue
        if not _open_jobs():
            return
        time.sleep(0.2)


def _open_jobs() -> bool:
    from sqlalchemy import func, select

    from .db import session_scope
    from .models import Generation

    with session_scope() as db:
        return bool(db.scalar(select(func.count()).select_from(Generation).where(Generation.status == "queued")))
