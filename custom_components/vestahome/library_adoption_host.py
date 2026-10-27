"""Explicit process-local enablement of an existing canonical receipt participant."""

import asyncio

from .domain.library import LibraryError
from .library_adoption_receipts import FILENAME, AdoptionReceiptStore


class AdoptionControl:
    """Loop-owned enablement; restart/disable never erase or replay originals."""

    def __init__(self, host):
        self.host = host
        self._revision = 0
        self._task = None

    def status(self):
        return {
            "enabled": self.host.adoption_receipts is not None,
            "changing": self._task is not None,
        }

    def disable(self):
        self.host.service._on_loop()
        self._revision += 1
        self.host.adoption_receipts = None
        self.host.service.retire_adoption_commits()

    async def enable(self, check):
        check()
        if self._task is not None:
            raise LibraryError("library_busy")
        self.host.service._admit()
        self.disable()
        revision = self._revision
        store = AdoptionReceiptStore(self.host.service._repository.database._path.parent / FILENAME)
        task = self._task = asyncio.create_task(
            self._enable(store, revision, check), name="vestahome-adoption-enable"
        )
        task.add_done_callback(self._finished)
        try:
            if not await asyncio.shield(task):
                raise LibraryError("adoption_unavailable")
        except asyncio.CancelledError:
            self.disable()
            raise

    async def _enable(self, store, revision, check):
        try:
            await self.host.service.async_validate_adoption(store)
            check()
            if revision != self._revision or self.host.service.state != "ready":
                return False
            self.host.adoption_receipts = store
            return True
        except Exception:
            return False

    def _finished(self, task):
        # The retained child returns only a fixed boolean, never private failures.
        if not task.cancelled():
            task.result()
        if self._task is task:
            self._task = None

    async def drain(self):
        if self._task is not None:
            await asyncio.shield(self._task)
