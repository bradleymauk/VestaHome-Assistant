"""Explicit browser-owned checkpoint maintenance; no first-use or restore blessing."""

import time
from uuid import uuid4

from .gateway_approvals import ApprovalError
from .gateway_identity import ExpectedCheckpoint


class CheckpointManagement:
    """Inspect retires admission; separately reviewed recovery/activation never replay approval."""

    def __init__(self, manager):
        self.manager, self.host = manager, manager.host
        self.busy = False
        self.record = self.generation = self.stopped_generation = None
        self.review = None
        self.phase = "unknown"

    @property
    def occupied(self):
        return self.busy or self.review is not None

    def _admit(self, reviewer):
        self.manager.check(reviewer)
        pending = self.manager.pending
        if (
            self.busy
            or self.host.busy
            or self.host.coordinator.busy
            or pending is not None
            and pending.state != "uncertain"
        ):
            raise ApprovalError()

    def _pin(self):
        if (
            self.record is None
            or self.host.capture_record() != (self.record, self.generation)
            or self.host.coordinator._generation != self.stopped_generation
            or self.host.coordinator._active is not None
        ):
            raise ApprovalError()

    def status(self, reviewer):
        self.manager.check(reviewer)
        record = self.record
        checkpoint = record.checkpoint if record is not None else None
        pending = record.pending if record is not None else None
        review = self.review
        return {
            "state": "checkpoint",
            "checkpoint": {
                "phase": self.phase,
                "origin": record.origin if record is not None else None,
                "coordinator": record.coordinator if record is not None else None,
                "history": checkpoint.identity.history if checkpoint is not None else None,
                "identityRevision": str(checkpoint.identity.revision)
                if checkpoint is not None
                else None,
                "checkpointRevision": str(record.revision) if record is not None else None,
                "generation": str(checkpoint.ledger_generation) if checkpoint is not None else None,
                "digest": checkpoint.ledger_digest if checkpoint is not None else None,
                "pendingGeneration": str(pending.ledger_generation)
                if pending is not None
                else None,
                "pendingDigest": pending.ledger_digest if pending is not None else None,
                "operation": review[0] if review is not None else None,
                "confirmation": review[2] if review is not None and review[1] is reviewer else None,
            },
        }

    async def inspect(self, reviewer):
        self._admit(reviewer)
        self.busy, self.review, self.record = True, None, None
        self.phase = "working"
        try:
            record = await self.host.read()
            self.manager.check(reviewer)
            self.record, self.generation = self.host.capture_record()
            if self.record is not record:
                raise ApprovalError()
            self.stopped_generation = self.host.coordinator._generation
            self.phase = "inspected"
            return self.status(reviewer)
        except BaseException:
            self.phase, self.record = "uncertain", None
            raise
        finally:
            self.busy = False

    def capture(self, reviewer, operation):
        self._admit(reviewer)
        self._pin()
        if (
            self.phase != "inspected"
            or self.review is not None
            or operation not in ("recover", "activate")
            or self.record.checkpoint is None
            or operation == "activate"
            and self.record.pending is not None
        ):
            raise ApprovalError()
        self.review = (
            operation,
            reviewer,
            uuid4().hex,
            time.monotonic() + 120,
            self.manager.pending,
        )
        self.phase = "reviewed"
        return self.status(reviewer)

    async def confirm(self, reviewer, operation, confirmation):
        self._admit(reviewer)
        self._pin()
        review = self.review
        if (
            review is None
            or review[0] != operation
            or review[1] is not reviewer
            or type(confirmation) is not str
            or review[2] != confirmation
            or time.monotonic() >= review[3]
            or self.manager.pending is not review[4]
        ):
            raise ApprovalError()
        self.review, self.busy, self.phase = None, True, "working"
        try:
            if operation == "recover":
                record = await self.host.recover(reviewer=reviewer)
                self.manager.check(reviewer)
                # Only a known exact proposed hash proves this original request
                # committed. Old/foreign hashes never close an uncertain marker.
                pending = review[4]
                if (
                    pending is not None
                    and pending.captured is not None
                    and record.checkpoint
                    == ExpectedCheckpoint.capture(
                        pending.lease.identity, pending.captured.proposed_ledger
                    )
                ):
                    self.manager._discard()
                self.phase = "recovered"
            else:
                await self.host.coordinator.activate()
                self.manager.check(reviewer)
                self.phase = "active"
            self.record, self.generation = self.host.capture_record()
            return self.status(reviewer)
        except BaseException:
            self.phase = "uncertain"
            # Activation can finish just before revocation is observed. Retire it
            # before another loop turn; cancellation never adopts the late worker.
            self.manager.sessions.retire()
            try:
                self.host.coordinator.suspend()
            except ApprovalError:
                pass
            raise
        finally:
            self.busy = False

    def close(self):
        self.review = self.record = None
        self.phase = "unknown"
