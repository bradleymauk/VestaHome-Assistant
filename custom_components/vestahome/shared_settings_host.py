"""Opt-in retained backend owner; no WebSocket endpoint or runtime activation."""

import asyncio
from functools import partial

from .domain.shared_settings import SharedSettingsError


class SharedSettingsHost:
    """One event loop and one retained worker, including cancelled/lost replies."""

    def __init__(self, store, execute):
        self.store, self.execute = store, execute
        self.closed = False
        self.execution_epoch = 0
        self.paused = False
        self._pending = None
        self._fence = None
        self._loop = None

    def _check_loop(self):
        current = asyncio.get_running_loop()
        if self._loop is None:
            self._loop = current
        if self._loop is not current:
            raise SharedSettingsError("shared_settings_unavailable")

    async def _run(self, call, admission, fence=None, *, peer=None):
        owners = (self,) if peer is None else (self, peer)
        for owner in owners:
            owner._check_loop()
            if (
                owner.closed
                or owner.paused
                or owner._pending is not None
                and not owner._pending.done()
            ):
                raise SharedSettingsError("shared_settings_busy")
        admission()
        self._fence = fence
        if peer is not None:
            peer._fence = fence

        async def retained():
            try:
                admission()
                return await self.execute(call), None
            except SharedSettingsError as error:
                return None, error.code
            except Exception, asyncio.CancelledError:
                return None, "shared_settings_unavailable"

        self._pending = asyncio.create_task(retained(), name="vestahome-shared-settings")
        if peer is not None:
            peer._pending = self._pending
        try:
            result, error = await asyncio.shield(self._pending)
            if any(owner.closed or owner.paused for owner in owners):
                raise SharedSettingsError("shared_settings_closed")
            admission()
            if error:
                raise SharedSettingsError(error)
            return result
        except BaseException:
            if fence is not None:
                fence.retire()
            raise

    async def read(self, admission):
        return await self._run(self.store.read, admission)

    async def update(
        self, operation, trusted_actor, expected, proposed, available, zones, fence, admission
    ):
        self.execution_epoch += 1
        # Capture caller-owned sets before the worker; HA APIs never run off-loop.
        return await self._run(
            partial(
                self.store.update,
                operation,
                trusted_actor,
                expected,
                proposed,
                frozenset(available),
                frozenset(zones),
                fence,
            ),
            admission,
            fence,
        )

    async def lookup(self, operation, trusted_actor, admission):
        return await self._run(partial(self.store.lookup, operation, trusted_actor), admission)

    async def backup(self, destination, admission):
        return await self._run(partial(self.store.backup, destination), admission)

    async def pause_for_backup(self):
        """Retire admission and drain the actual worker before HA copies configuration."""
        self._check_loop()
        self.paused = True
        if self._fence is not None:
            self._fence.retire()
        if self._pending is not None:
            await asyncio.shield(self._pending)

    def resume_after_backup(self):
        self._check_loop()
        if self.closed:
            raise SharedSettingsError("shared_settings_closed")
        self.paused = False

    def begin_close(self):
        """Retire worker commit admission synchronously before retained drain."""
        self._check_loop()
        self.closed = True
        if self._fence is not None:
            self._fence.retire()

    async def stop(self):
        self.begin_close()
        if self._pending is not None:
            await asyncio.shield(self._pending)
