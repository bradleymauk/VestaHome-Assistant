"""Retained trusted management I/O, not installed approval or checkpoint activation."""

import asyncio
import os
from dataclasses import dataclass
from threading import Lock
from weakref import WeakValueDictionary

from .gateway_approvals import ApprovalError
from .gateway_checkpoint import CheckpointRecord

_OWNERS = WeakValueDictionary()
_OWNERS_LOCK = Lock()


@dataclass(frozen=True, repr=False)
class CheckpointReview:
    """One host-owned review object, not an ID accepted from a request body."""

    expected: CheckpointRecord
    proposed: CheckpointRecord


class CheckpointHost:
    """Supplies cached synchronous expectations only after explicit off-loop reads.

    All I/O first retires coordinator admission. Cancellation retains actual
    writes and suppresses late publication; recovery requires a fresh read.
    No checkpoint is automatically captured from a ledger or trusted on startup.
    """

    def __init__(self, store, execute, retire, *, identity_directory, ledger_directory):
        store.require_separate_paths(identity_directory, ledger_directory)
        self.store, self.execute, self.retire = store, execute, retire
        self._loop = asyncio.get_running_loop()
        self._record = self._review = self._pending = None
        self._generation = 0
        self._closed = False
        self._deadline = None
        self._key = os.path.normcase(os.path.abspath(store.directory))
        with _OWNERS_LOCK:
            if self._key in _OWNERS:
                raise ApprovalError()
            _OWNERS[self._key] = self

    @property
    def busy(self):
        return self._pending is not None and not self._pending.done()

    def _check(self):
        try:
            task = asyncio.current_task()
            if (
                asyncio.get_running_loop() is not self._loop
                or self._closed
                or (task is not None and task.cancelling())
            ):
                raise ApprovalError()
        except RuntimeError:
            raise ApprovalError() from None

    def expected(self):
        """Compatible with CoordinatorOwner; unreadable/unknown is never fresh absence."""
        self._check()
        if self.busy or self._record is None:
            raise ApprovalError()
        return self._record.checkpoint

    def review(self, checkpoint):
        """Explicit trusted management decision only; no remote request can call this."""
        self.expected()
        self._review = CheckpointReview(self._record, self._record.advance(checkpoint))
        return self._review

    async def read(self):
        """Loading metadata creates no files or grants, and discards any open review."""
        return await self._run(self.store.load)

    async def confirm(self, review):
        """Consume the exact captured review once; a copied/equal object is not approval."""
        self.expected()
        if review is not self._review or review is None or review.expected != self._record:
            raise ApprovalError()
        return await self._run(lambda: self.store.save(review.expected, review.proposed))

    async def _run(self, call):
        self._check()
        if self.busy:
            raise ApprovalError()
        self._generation += 1
        generation = self._generation
        self._record = self._review = None
        try:
            self.retire()
        except Exception:
            raise ApprovalError() from None

        async def retained():
            try:
                return await self.execute(call)
            except Exception, asyncio.CancelledError:
                return None
            finally:
                if self._closed:
                    self._release()

        self._pending = asyncio.create_task(retained(), name="vestahome-gateway-checkpoint")
        try:
            result = await asyncio.shield(self._pending)
            self._check()
            if generation != self._generation or type(result) is not CheckpointRecord:
                raise ApprovalError()
            self._record = result
            return result
        except BaseException:
            self._generation += 1
            self._record = None
            raise

    async def async_stop(self):
        if asyncio.get_running_loop() is not self._loop:
            raise ApprovalError()
        self._closed = True
        self._record = self._review = None
        self._generation += 1
        try:
            self.retire()
        except Exception:
            pass  # Admission is already retired; cleanup must still drain retained I/O.
        if self._deadline is None:
            self._deadline = self._loop.time() + 60
        if self.busy:
            try:
                async with asyncio.timeout_at(self._deadline):
                    await asyncio.shield(self._pending)
            except TimeoutError:
                return
        self._release()

    def _release(self):
        with _OWNERS_LOCK:
            if _OWNERS.get(self._key) is self:
                del _OWNERS[self._key]
