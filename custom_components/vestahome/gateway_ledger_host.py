"""Unregistered retained ledger owner; no endpoints, Resume or runtime grants."""

import asyncio

from .gateway_approvals import ApprovalError
from .gateway_ledger import LedgerState


class LedgerHost:
    """Explicit executor and trusted installation/history predicate only.

    Never compose beside an active ApprovalHost: runtime retirement/activation
    and executor precommit fencing still require a reviewed production adapter.
    Cancellation retains actual I/O; a late commit is not a private reply.
    """

    def __init__(self, store, execute, installation_owner, is_current):
        self.store, self.execute = store, execute
        self._owner, self._is_current = installation_owner, is_current
        self._identity = (store._initial.coordinator, store._initial.history)
        self._loop = asyncio.get_running_loop()
        self.state = None
        self.ready = False
        self.closed = False
        self._pending = None
        self._deadline = None

    @property
    def busy(self):
        return self._pending is not None and not self._pending.done()

    def _check(self, principal=None, *, ready=False):
        try:
            task = asyncio.current_task()
            if (
                asyncio.get_running_loop() is not self._loop
                or self.closed
                or (task is not None and task.cancelling())
                or (ready and not self.ready)
                or self._is_current(self._owner, *self._identity) is not True
            ):
                raise ApprovalError()
            if principal is not None:
                principal.check_owner(self._owner)
        except Exception:
            self.ready = False
            raise ApprovalError() from None

    async def _run(self, call, principal=None):
        self._check(principal)
        if self.busy:
            raise ApprovalError()
        self.ready = False

        async def retained():
            try:
                self._check(principal)
                state = await self.execute(call)
                if (
                    type(state) is not LedgerState
                    or (state.coordinator, state.history) != self._identity
                ):
                    raise ApprovalError()
                self.state = state
                self._check(principal)
                self.ready = True
                return state
            except Exception, asyncio.CancelledError:
                self.ready = False
                return None

        self._pending = asyncio.create_task(retained(), name="vestahome-gateway-ledger")
        state = await asyncio.shield(self._pending)
        self._check(principal)
        if state is None:
            raise ApprovalError()
        return state

    async def read(self):
        """Revalidate the entire file, never activate an approval."""
        return await self._run(self.store.load)

    async def commit(self, principal, operation_id, review):
        """Offline trusted-review seam, not a network submission handler."""
        self._check(principal, ready=True)
        expected = self.state
        proposed = expected.commit(operation_id, principal.user_id, principal.token_id, review)
        state = await self._run(lambda: self.store.save(expected, proposed), principal)
        # The complete ledger belongs to this host, never a caller's private reply.
        return next(item.result for item in state.receipts if item.operation_id == operation_id)

    async def lookup(self, principal, query):
        """Re-read, then filter by live original principal; no active grant required."""
        state = await self._run(self.store.load, principal)
        self._check(principal)
        return state.lookup(principal.user_id, principal.token_id, query)

    async def async_stop(self):
        if asyncio.get_running_loop() is not self._loop:
            raise ApprovalError()
        self.closed, self.ready = True, False
        if self._deadline is None:
            self._deadline = self._loop.time() + 60
        if self.busy:
            try:
                async with asyncio.timeout_at(self._deadline):
                    await asyncio.shield(self._pending)
            except TimeoutError:
                pass
