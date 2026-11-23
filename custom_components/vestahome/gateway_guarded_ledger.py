"""Unregistered trusted management composition; no endpoint or automatic grant."""

import asyncio
import os
from contextlib import ExitStack
from threading import Lock
from weakref import WeakValueDictionary

from .gateway_approvals import ApprovalError
from .gateway_commit_checkpoint import CommitCheckpoint
from .gateway_commit_fence import CommitFence
from .gateway_identity import ExpectedCheckpoint
from .gateway_ledger import LedgerState

_OWNERS = WeakValueDictionary()
_OWNER_LOCK = Lock()


class GuardedLedgerHost:
    """One retained worker, independently prepared checkpoint and exact review.

    All three paths and the executor are injected by trusted management. This
    owner replaces, rather than runs beside, CheckpointHost/LedgerHost for those
    paths. The coordinator's expectation callback must use this owner's expected.
    Reads/recovery/commits never activate the coordinator or runtime grants.
    """

    def __init__(self, checkpoints, ledger, coordinator, execute, owner, retire_grants):
        checkpoints.require_separate_paths(coordinator.store.directory, ledger.directory)
        if (
            coordinator._owner is not owner
            or os.path.normcase(os.path.abspath(coordinator._ledger_directory))
            != os.path.normcase(os.path.abspath(ledger.directory))
            or (checkpoints._initial.origin, checkpoints._initial.coordinator)
            != (ledger._initial.origin, ledger._initial.coordinator)
        ):
            raise ApprovalError()
        self.checkpoints, self.ledger, self.coordinator = checkpoints, ledger, coordinator
        self.execute, self.owner, self.retire_grants = execute, owner, retire_grants
        self._loop = asyncio.get_running_loop()
        self._record = self._initial_review = self._pending = self._fence = None
        self._generation = 0
        self._closed = False
        self._deadline = None
        self._key = os.path.normcase(os.path.abspath(checkpoints.directory))
        with _OWNER_LOCK:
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
        """Unknown/mutating/prepared state is unavailable, never fresh absence."""
        self._check()
        record = self._record
        # Writes/management I/O clear the record before dispatch. A read-only
        # snapshot keeps its pinned record visible so concurrent lease checks
        # do not accidentally suspend the valid coordinator merely by observing.
        if record is None or record.pending is not None:
            raise ApprovalError()
        return record.checkpoint

    def review_initial(self, checkpoint):
        self.expected()
        self._initial_review = self._record.seed(checkpoint)
        return self._initial_review

    def capture_record(self):
        """Pin cached management metadata; it is not a validated grant expectation."""
        self._check()
        if self.busy or self._record is None:
            raise ApprovalError()
        return self._record, self._generation

    async def confirm_initial(self, review):
        """Explicit exact host review only; never infer first use from missing files."""
        self.expected()
        captured, self._initial_review = self._initial_review, None
        if captured is None or review is not captured:
            raise ApprovalError()
        expected = self._record
        return await self._run(lambda: self.checkpoints.save(expected, captured))

    def _retire(self):
        self._generation += 1
        self._record = self._initial_review = None
        if self._fence is not None:
            self._fence.retire()

    async def _run(self, call, *, principal=None, lease=None, fence=None):
        self._check()
        if self.busy:
            raise ApprovalError()
        self._retire()
        self._fence = fence
        generation = self._generation
        try:
            if lease is None:
                self.coordinator.suspend()
            self.retire_grants()
            if lease is None and fence is not None:
                self.coordinator._commit_fences.add(fence)
        except Exception:
            if fence is not None:
                self.coordinator._commit_fences.discard(fence)
            self._retire()
            raise ApprovalError() from None

        async def retained():
            try:
                return await self.execute(call)
            except Exception, asyncio.CancelledError:
                return None
            finally:
                if self._closed:
                    self._release()

        self._pending = asyncio.create_task(retained(), name="vestahome-guarded-ledger")
        try:
            result = await asyncio.shield(self._pending)
            self._check()
            if generation != self._generation or type(result) is not CommitCheckpoint:
                raise ApprovalError()
            if principal is not None:
                principal.check_owner(self.owner)
                lease.check()
            self._record = result
            return result
        except BaseException:
            self._retire()
            raise
        finally:
            if fence is not None:
                fence.retire()
                self.coordinator._commit_fences.discard(fence)
            self._fence = None

    async def read(self):
        """Read only, including pending state; creates and activates nothing."""
        return await self._run(self.checkpoints.load)

    async def snapshot(self, principal):
        """Private read for management/session dispatch, never a network result.

        A read does not suspend a valid coordinator. Its complete immutable
        ledger must still match the pinned independent checkpoint at delivery.
        Failure/cancellation retires admission; actual I/O remains retained.
        """
        self._check()
        if self.busy:
            raise ApprovalError()
        expected = self.expected()
        if expected is None:
            raise ApprovalError()
        principal.check_owner(self.owner)
        lease = self.coordinator.capture_read(self.owner)
        generation = self._generation

        def load():
            identity = self.coordinator.store.load()
            ledger = self.ledger.load()
            if not expected.matches(identity, ledger):
                raise ApprovalError()
            return ledger

        async def retained():
            try:
                return await self.execute(load)
            except Exception, asyncio.CancelledError:
                return None
            finally:
                if self._closed:
                    self._release()

        self._pending = asyncio.create_task(retained(), name="vestahome-gateway-snapshot")
        try:
            result = await asyncio.shield(self._pending)
            self._check()
            principal.check_owner(self.owner)
            lease.check()
            if (
                type(result) is not LedgerState
                or generation != self._generation
                or self.expected() != expected
            ):
                raise ApprovalError()
            return result
        except BaseException:
            self._retire()
            for retire in (self.coordinator.suspend, self.retire_grants):
                try:
                    retire()
                except Exception:
                    pass
            raise

    async def settled_unpair_receipt(self, principal, query):
        """Read one exact historical unpair while live grant admission is suspended."""
        from .gateway_identity_owner import CoordinatorCommitLease

        record, generation = self.capture_record()
        checkpoint = record.checkpoint
        if (
            checkpoint is None
            or record.pending is not None
            or record.enrollment is not None
            or self.coordinator.busy
            or (query.coordinator, query.history)
            != (checkpoint.identity.coordinator, checkpoint.identity.history)
        ):
            raise ApprovalError()
        lease = CoordinatorCommitLease(
            self.coordinator, checkpoint.identity, self.coordinator._generation
        )
        lease.check()
        principal.check_owner(self.owner)
        user, token = principal.user_id, principal.token_id

        def load():
            identity = self.coordinator.store.load()
            ledger = self.ledger.load()
            if self.checkpoints.load() != record or not checkpoint.matches(identity, ledger):
                raise ApprovalError()
            return ledger.lookup(user, token, query)

        async def retained():
            try:
                return await self.execute(load)
            except Exception:
                return None
            finally:
                if self._closed:
                    self._release()

        self._pending = asyncio.create_task(retained(), name="vestahome-unpair-receipt")
        response = await asyncio.shield(self._pending)
        principal.check_owner(self.owner)
        lease.check()
        if (
            self.capture_record() != (record, generation)
            or response is None
            or response.status != "committed"
            or response.result.operation != "unpair"
        ):
            raise ApprovalError()
        return response

    def _observe(self):
        identity = self.coordinator.store.load()
        if identity is None:
            raise ApprovalError()
        return ExpectedCheckpoint.capture(identity, self.ledger.load())

    async def recover(self, *, reviewer=None):
        """Explicit inspection under a writer lock, with no mutation replay/reply.

        Only the exact prepared successor hash settles as committed. The old
        hash is ambiguous with restore, so it too stays blocked for management.
        Foreign, missing and altered states stay blocked.
        Recovery does not approve, resume, return a private receipt or activate.
        """

        fence = None

        def recover():
            record = self.checkpoints.load()
            if record.pending is None:
                if record.checkpoint is None or self._observe() != record.checkpoint:
                    raise ApprovalError()
                return record
            if fence is None:
                return self.checkpoints.settle(record, self._observe)
            return self.checkpoints.settle(record, self._observe, before_commit=fence.claim)

        if reviewer is None:
            return await self._run(recover)
        self._check()
        reviewer.check_owner(self.owner)
        generation = self._generation + 1
        coordinator_generation = self.coordinator._generation + 1

        def recheck():
            self._check()
            reviewer.check_owner(self.owner)
            if (
                self._generation != generation
                or self.coordinator._active is not None
                or self.coordinator._generation != coordinator_generation
            ):
                raise ApprovalError()
            fence.limit(reviewer.commit_deadline())

        fence = CommitFence(recheck, deadline=reviewer.commit_deadline())
        with ExitStack() as cleanup:
            cleanup.callback(fence.retire)
            cleanup.callback(reviewer.watch_commit(fence))
            result = await self._run(recover, fence=fence)
            reviewer.check_owner(self.owner)
            if (
                self.coordinator._generation != coordinator_generation
                or self.coordinator._active is not None
            ):
                raise ApprovalError()
            return result

    async def commit(
        self, reviews, principal, review, submission, *, reviewer=None, enrollment=None
    ):
        """Consume the original trusted review once, then prepare and commit once."""
        self._check()
        if self.busy:
            raise ApprovalError()
        if reviewer is not None:
            reviewer.check_owner(self.owner)
        expected = self.expected()
        if reviews.coordinator is not self.coordinator or reviews.owner is not self.owner:
            raise ApprovalError()
        captured = reviews.consume(review, principal, submission)
        if captured.checkpoint != expected:
            raise ApprovalError()
        lease = self.coordinator.begin_commit(self.owner)
        after = ExpectedCheckpoint.capture(lease.identity, captured.proposed_ledger)
        record = self._record
        intent = (
            None
            if enrollment is None
            else dict(operation=submission.operation_id, details=enrollment)
        )
        if intent is not None and submission.request.operation == "unpair":
            intent["kind"] = "unpair"
        prepared = record.prepare(expected, after, intent)
        generation = self._generation + 1

        def recheck():
            self._check()
            principal.check_owner(self.owner)
            lease.check()
            if self._generation != generation:
                raise ApprovalError()
            fence.limit(principal.commit_deadline())
            if reviewer is not None:
                reviewer.check_owner(self.owner)
                fence.limit(reviewer.commit_deadline())

        fence = CommitFence(recheck, deadline=principal.commit_deadline())

        def write():
            # This is one retained worker invocation. A failure at any boundary
            # leaves either the old checkpoint or a recoverable prepared intent.
            if self.checkpoints.load() != record:
                raise ApprovalError()
            self.checkpoints.save(record, prepared)

            def observe_and_commit():
                if self._observe() != expected:
                    raise ApprovalError()
                self.ledger.save(
                    captured.expected_ledger,
                    captured.proposed_ledger,
                    before_commit=fence.claim,
                )
                return self._observe()

            return self.checkpoints.settle(prepared, observe_and_commit)

        with ExitStack() as cleanup:
            cleanup.callback(fence.retire)
            cleanup.callback(principal.watch_commit(fence))
            cleanup.callback(lease.watch_commit(fence))
            if reviewer is not None:
                cleanup.callback(reviewer.watch_commit(fence))
            await self._run(write, principal=principal, lease=lease, fence=fence)
            principal.check_owner(self.owner)
            lease.check()
            if reviewer is not None:
                reviewer.check_owner(self.owner)
            return next(
                item.result
                for item in captured.proposed_ledger.receipts
                if item.operation_id == submission.operation_id
            )

    async def finish_enrollment(self):
        record, _ = self.capture_record()

        def finish():
            if self._observe() != record.checkpoint:
                raise ApprovalError()
            return self.checkpoints.save(record, record.finish_enrollment())

        await self._run(finish)

    async def enrollment_receipt(self, record):
        """Read the original computer-policy receipt at the exact checkpoint."""
        if record.enrollment is None or record.pending is not None:
            raise ApprovalError()

        kind = record.enrollment.get("kind", "pair")
        state = "unpaired" if kind == "unpair" else "approved"
        receipt = None

        def load():
            nonlocal receipt
            identity = self.coordinator.store.load()
            ledger = self.ledger.load()
            if not record.checkpoint.matches(identity, ledger):
                raise ApprovalError()
            for original in ledger.receipts:
                if (
                    original.operation_id == record.enrollment["operation"]
                    and original.revision == ledger.revision
                    and original.result is not None
                    and original.result.operation == kind
                    and original.result.state == state
                ):
                    rows = [row for row in ledger.approvals.rows if row.client == original.client]
                    if kind == "unpair":
                        if rows:
                            raise ApprovalError()
                    elif len(rows) != 1 or (rows[0].user, rows[0].token, str(rows[0].epoch)) != (
                        original.user,
                        original.token,
                        original.result.epoch,
                    ):
                        raise ApprovalError()
                    receipt = original
                    return record
            raise ApprovalError()

        if self.capture_record()[0] != record:
            raise ApprovalError()
        await self._run(load)
        return receipt

    def _release(self):
        with _OWNER_LOCK:
            if _OWNERS.get(self._key) is self:
                del _OWNERS[self._key]

    async def async_stop(self):
        if asyncio.get_running_loop() is not self._loop:
            raise ApprovalError()
        self._closed = True
        self._retire()
        # Cleanup must still drain if cancellation/retirement callbacks fail.
        for retire in (self.coordinator.suspend, self.retire_grants):
            try:
                retire()
            except Exception:
                pass
        if self._deadline is None:
            self._deadline = self._loop.time() + 60
        if self.busy:
            try:
                async with asyncio.timeout_at(self._deadline):
                    await asyncio.shield(self._pending)
            except TimeoutError:
                return
        self._release()
