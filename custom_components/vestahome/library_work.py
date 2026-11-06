"""Loop-owned bounded FIFO reader/writer scheduling; no paths or SQL connections."""

import asyncio
from collections import deque
from dataclasses import dataclass

from .domain.library import LibraryError
from .library_database import LibraryStorageError

MAX_READERS = 4
MAX_WORK = 32
WAIT_SECONDS = 30


@dataclass(eq=False, slots=True, repr=False)
class _Job:
    call: object
    ready: object
    result: object
    read: bool
    timer: object = None


class LibraryWork:
    """Readers share a lane; a queued writer fences later readers against starvation."""

    def __init__(self, perform, rejected, completed, idle):
        self.perform, self.rejected = perform, rejected
        self.completed, self.idle = completed, idle
        self.pending = deque()
        self.active = {}

    @property
    def full(self):
        return len(self.pending) + len(self.active) >= MAX_WORK

    def full_for(self, maintenance):
        # One reserved writer slot lets backup fencing join a full ordinary queue.
        return len(self.pending) + len(self.active) >= MAX_WORK + int(maintenance)

    def submit(self, call, ready, *, read=False, maintenance=False):
        if self.full_for(maintenance):
            raise LibraryStorageError("library_busy")
        loop = asyncio.get_running_loop()
        job = _Job(call, ready, loop.create_future(), read)
        self.pending.append(job)
        job.timer = loop.call_later(WAIT_SECONDS, self._expire, job)
        self._pump()
        return job.result

    def cancel_queued(self, future):
        for job in self.pending:
            if job.result is future:
                self.pending.remove(job)
                job.timer.cancel()
                future.cancel()
                self._pump()
                return

    def _expire(self, job):
        if job not in self.pending:
            return
        self.pending.remove(job)
        job.result.set_result(self.rejected("library_busy"))
        self._pump()

    def _pump(self):
        while self.pending:
            first = self.pending[0]
            if self.active and (
                not first.read
                or any(not job.read for job in self.active.values())
                or len(self.active) >= MAX_READERS
            ):
                break
            job = self.pending.popleft()
            job.timer.cancel()
            try:
                job.ready()
            except LibraryStorageError as error:
                job.result.set_result(self.rejected(error.code))
                continue
            except LibraryError as error:
                job.result.set_result(self.rejected(error.code, storage=False))
                continue
            task = asyncio.create_task(
                self.perform(job.call), name="vestahome-library", eager_start=False
            )
            self.active[task] = job
            task.add_done_callback(self._finish)
        if not self.active and not self.pending:
            self.idle()

    def _finish(self, task):
        job = self.active[task]
        if task.cancelled():
            # Cancellation of the executor coroutine cannot prove that its SQL
            # stopped. Retain ownership; shutdown must report incomplete drainage.
            self.completed(None)
            if not job.result.done():
                job.result.set_result(self.rejected("library_closed"))
            return
        outcome = task.result()
        del self.active[task]
        self.completed(outcome)
        if not job.result.done():
            job.result.set_result(outcome)
        self._pump()
