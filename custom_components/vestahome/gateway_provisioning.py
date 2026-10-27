"""Reviewed first-use backend; no UI, implicit initialization or grant activation."""

import asyncio
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path
from time import monotonic
from uuid import uuid4

from .const import DOMAIN
from .domain.library import LibraryError
from .gateway_approvals import ApprovalError
from .gateway_commit_fence import CommitFence
from .gateway_provisioning_store import (
    ProvisionTarget,
    inspect,
    library_collection,
    provision,
    reconcile,
)
from .gateway_reviewer import HaReviewer
from .library_adoption_receipts import FILENAME, AdoptionReceiptStore
from .library_host import DATA_KEY, LibraryHost


def _safe(call):
    try:
        return call()
    except Exception:
        raise LibraryError("gateway_provisioning_unavailable") from None


@dataclass(frozen=True, slots=True, repr=False)
class _Review:
    connection: object
    user: str
    token: str
    target: ProvisionTarget
    library: object
    operation: str
    confirmation: str
    revision: int
    expires: float


class ProvisioningOwner:
    def __init__(self, runtime):
        self.runtime = runtime
        self._review = self._task = self._fence = None
        self._generation = 0

    def retire(self):
        self._generation += 1
        self._review = None
        if self._fence is not None:
            self._fence.retire()

    def _check(self, principal, library):
        runtime = self.runtime
        if (
            type(principal) is not HaReviewer
            or runtime.configuration is None
            or not runtime._current(runtime._revision)
            or runtime._task is not None
            or runtime.hass.data.get(DATA_KEY) is not library
            or type(library) is not LibraryHost
            or library.service.state != "ready"
        ):
            raise ApprovalError()
        principal.check_owner(runtime)

    async def _target(self, library):
        config = self.runtime.configuration
        collection = await library.service._call(
            lambda: _safe(lambda: library_collection(library.service._repository))
        )
        return ProvisionTarget(
            Path(self.runtime.hass.config.path(DOMAIN, "gateway")),
            config.checkpoint_directory,
            config.origin,
            collection,
        )

    async def run(self, principal, action, *, operation=None, confirmation=None):
        library = self.runtime.hass.data.get(DATA_KEY)
        self._check(principal, library)
        if self._task is not None:
            raise ApprovalError()
        generation = self._generation
        task = self._task = asyncio.create_task(
            self._perform(principal, library, action, operation, confirmation, generation),
            name="vestahome-gateway-provision",
        )
        task.add_done_callback(self._finished)
        try:
            result = await asyncio.shield(task)
            self._check(principal, library)
            if result is None or generation != self._generation:
                raise ApprovalError()
            return result
        except asyncio.CancelledError:
            self.retire()
            raise

    async def _perform(self, principal, library, action, operation, confirmation, generation):
        try:
            target = await self._target(library)
            self._check(principal, library)
            if generation != self._generation:
                raise ApprovalError()
            service = library.service
            receipts = AdoptionReceiptStore(service._repository.database._path.parent / FILENAME)
            if action == "status":
                return await service._call(
                    lambda: _safe(lambda: inspect(target, receipts, operation))
                )
            if action == "review":
                self._review = None
                if self.runtime._provider is not None:
                    raise ApprovalError()
                state = await service._call(lambda: _safe(lambda: inspect(target, receipts)))
                self._check(principal, library)
                if generation != self._generation or state["state"] != "fresh":
                    raise ApprovalError()
                review = self._review = _Review(
                    principal._connection,
                    principal.user_id,
                    principal.token_id,
                    target,
                    library,
                    str(uuid4()),
                    str(uuid4()),
                    generation,
                    monotonic() + 30,
                )
                return {
                    "state": "review",
                    "operation": review.operation,
                    "confirmation": review.confirmation,
                    "origin": target.origin,
                }
            if action == "confirm":
                review = self._review
                if (
                    review is None
                    or review.connection is not principal._connection
                    or review.user != principal.user_id
                    or review.token != principal.token_id
                    or review.target != target
                    or review.library is not library
                    or review.operation != operation
                    or review.confirmation != confirmation
                    or review.revision != generation
                    or monotonic() >= review.expires
                    or self.runtime._provider is not None
                ):
                    raise ApprovalError()
                self._review = None
            elif action != "reconcile":
                raise ApprovalError()
            if self.runtime._provider is not None:
                raise ApprovalError()
            return await self._write(
                principal, library, target, receipts, action, operation, generation
            )
        except Exception:
            return None

    async def _write(self, principal, library, target, receipts, action, operation, generation):
        def check():
            self._check(principal, library)
            if generation != self._generation:
                raise ApprovalError()

        check()
        service = library.service
        service._admit()
        service._adoption_receipts = receipts
        actor = principal.user_id
        fence = self._fence = CommitFence(check, deadline=principal.commit_deadline())
        try:
            with ExitStack() as cleanup:
                cleanup.callback(fence.retire)
                cleanup.callback(principal.watch_commit(fence))
                cleanup.callback(service.watch_gateway_commit(fence))
                call = (
                    (
                        lambda: provision(
                            target,
                            service._repository,
                            receipts,
                            operation,
                            actor,
                            fence,
                        )
                    )
                    if action == "confirm"
                    else (
                        lambda: reconcile(target, service._repository, receipts, operation, fence)
                    )
                )
                return await service._call(lambda: _safe(call))
        finally:
            self._fence = None

    def _finished(self, task):
        if not task.cancelled():
            task.result()
        if self._task is task:
            self._task = None

    async def drain(self):
        if self._task is not None:
            await asyncio.shield(self._task)
