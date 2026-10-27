"""Explicit host-only content writer; read admission never creates this owner."""

import asyncio
from contextlib import ExitStack

from .gateway_approvals import ApprovalError
from .gateway_commit_fence import CommitFence


class LibraryMutationSession:
    """Borrow live owners, retaining no SQL handle and granting no wire capability."""

    def __init__(self, principal, pairings, coordinator, installation_owner, client):
        self._loop = asyncio.get_running_loop()
        self._principal, self._owner = principal, installation_owner
        self._authorization = pairings.admit(principal, client, "content")
        self._identity = coordinator.capture_read(installation_owner)
        self._binding = self._authorization.receipt_binding
        self._busy = self._closed = False
        self._service = self._fence = None
        self._check()

    def _check(self):
        task = asyncio.current_task()
        if (
            asyncio.get_running_loop() is not self._loop
            or self._closed
            or (task is not None and task.cancelling())
        ):
            raise ApprovalError()
        self._principal.check_owner(self._owner)
        self._authorization.check()
        self._identity.check()

    def close(self):
        """Retire commit/delivery immediately; the Library still drains its worker."""
        if asyncio.get_running_loop() is not self._loop:
            raise ApprovalError()
        self._closed = True
        if self._fence is not None:
            self._fence.retire()

    async def perform(self, service, request, phase, token=None, *, check_current=None):
        """One explicit prepare/execute/lookup; never retry or infer an outcome."""
        return await self._perform(
            service, "async_gateway_mutation", (request, phase, token), phase, check_current
        )

    async def perform_adoption(self, service, store, envelope, *, check_current=None):
        """Use the same live authority and commit fence for explicit whole-plan adoption."""
        from .gateway_library_adoption import inspect

        value, _, _ = inspect(envelope)
        return await self._perform(
            service, "async_gateway_adoption", (store, envelope), value["phase"], check_current
        )

    async def _perform(self, service, callback, arguments, phase, check_current):
        self._check()
        if check_current is not None:
            check_current()
        if self._busy:
            raise ApprovalError()
        if self._service is not None and self._service is not service:
            self.close()
            raise ApprovalError()
        self._service, self._busy = service, True
        try:
            with ExitStack() as cleanup:
                fence = None
                if phase != "reconcile":

                    def recheck():
                        self._check()
                        if check_current is not None:
                            check_current()
                        fence.limit(self._principal.commit_deadline())

                    fence = CommitFence(recheck, deadline=self._principal.commit_deadline())
                    self._fence = fence
                    cleanup.callback(fence.retire)
                    cleanup.callback(self._principal.watch_commit(fence))
                    cleanup.callback(self._authorization.watch_commit(fence))
                    cleanup.callback(self._identity.watch_commit(fence))
                    watch = (
                        service.watch_adoption_commit
                        if callback == "async_gateway_adoption"
                        else service.watch_gateway_commit
                    )
                    cleanup.callback(watch(fence))
                result = await getattr(service, callback)(
                    self._identity.identity, self._binding, *arguments, fence
                )
                self._check()
                if check_current is not None:
                    check_current()
                return result
        except asyncio.CancelledError:
            self.close()
            raise
        finally:
            self._fence = None
            self._busy = False
