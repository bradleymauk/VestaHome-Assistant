"""Unregistered retained approval I/O owner; durable intents are not live grants."""

import asyncio

from .gateway_approvals import ApprovalError, ApprovalState
from .gateway_authorization import GatewayAuthorizationError, PairingAuthority


class ApprovalHost:
    """Explicit paths/executor only; never composed by setup or a UI command.

    Cancellation does not abandon a worker or report a late durable write as
    rolled back. Failure closes admission until successful revalidation. Loading
    and all writes retire runtime grants; only explicit live-identity resume can
    activate one saved registration. No worker performs an HA principal check.
    """

    def __init__(self, store, execute, installation_owner):
        self.store, self.execute = store, execute
        self._owner = installation_owner
        self._loop = asyncio.get_running_loop()
        self._authority = PairingAuthority(installation_owner)
        self.state = None
        self.ready = False
        self.closed = False
        self._pending = None
        self._stop_deadline = None

    @property
    def busy(self):
        return self._pending is not None and not self._pending.done()

    def _check(self, *, ready=False):
        try:
            current = asyncio.get_running_loop()
        except RuntimeError:
            raise ApprovalError() from None
        if current is not self._loop or self.closed or self.busy or (ready and not self.ready):
            raise ApprovalError()
        task = asyncio.current_task()
        if task is not None and task.cancelling():
            raise ApprovalError()

    def _retire(self):
        self.ready = False
        self._authority.close()
        self._authority = PairingAuthority(self._owner)

    async def _run(self, call, admission):
        self._check()
        admission()
        self._retire()
        authority = self._authority

        async def retained():
            try:
                admission()
                state = await self.execute(call)
                if type(state) is not ApprovalState:
                    raise ApprovalError()
                self.state = state
                self.ready = not self.closed
                return state
            except Exception, asyncio.CancelledError:
                # Payload-free owning boundary: worker faults never escape as
                # unobserved task failures, including after a caller leaves.
                self.ready = False
                return None

        self._pending = asyncio.create_task(retained(), name="vestahome-gateway-approval")
        confirmed = await asyncio.shield(self._pending)
        if confirmed is None or self.closed or self._authority is not authority:
            raise ApprovalError()
        admission()
        return confirmed

    async def read(self):
        """Always revalidate; a successful load still leaves every grant inactive."""
        return await self._run(self.store.load, lambda: None)

    async def approve(self, principal, client, scopes, boards):
        self._check(ready=True)
        principal.check_owner(self._owner)
        expected = self.state
        proposed = expected.approve(principal.user_id, principal.token_id, client, scopes, boards)
        return await self._run(
            lambda: self.store.save(expected, proposed), lambda: principal.check_owner(self._owner)
        )

    async def unpair(self, client, epoch, admission):
        """Host-authorized removal of the exact reviewed durable incarnation."""
        self._check(ready=True)
        admission()
        expected = self.state
        proposed = expected.unpair(client, epoch)
        return await self._run(lambda: self.store.save(expected, proposed), admission)

    def resume(self, principal, client, epoch):
        self._check(ready=True)
        principal.check_owner(self._owner)
        rows = [row for row in self.state.rows if row.token == principal.token_id]
        if (
            type(epoch) is not int
            or len(rows) != 1
            or rows[0].epoch != epoch
            or rows[0].client != client
        ):
            raise GatewayAuthorizationError()
        self._authority.resume(principal, rows[0])

    def admit(self, principal, client, scope, board=None, *, receipt=None):
        self._check(ready=True)
        return self._authority.admit(principal, client, scope, board, receipt=receipt)

    async def async_stop(self):
        """Close before the first await; repeated callers share one drain deadline."""
        if asyncio.get_running_loop() is not self._loop:
            raise ApprovalError()
        self.closed = True
        self.ready = False
        self._authority.close()
        if self._stop_deadline is None:
            self._stop_deadline = self._loop.time() + 60
        if self.busy:
            try:
                async with asyncio.timeout_at(self._stop_deadline):
                    await asyncio.shield(self._pending)
            except TimeoutError:
                # The retained task still owns actual completion after timeout.
                pass
