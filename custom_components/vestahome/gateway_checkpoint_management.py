"""Explicit browser-owned checkpoint maintenance; no first-use or restore blessing."""

import time
from types import SimpleNamespace
from uuid import uuid4

from .gateway_approvals import ApprovalError
from .gateway_identity import ExpectedCheckpoint
from .gateway_principal import HaPrincipal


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
                "enrollmentPending": record is not None and record.enrollment is not None,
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
            and (
                self.record.pending is not None
                or self.record.enrollment is not None
                or self.manager.pending is not None
            )
        ):
            raise ApprovalError()
        self.review = (
            operation,
            reviewer,
            uuid4().hex,
            time.monotonic() + 120,
            self.manager.pending,
            self.retirement_revision()
            if self.record.enrollment is not None and self.record.enrollment.get("kind") == "unpair"
            else None,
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
                if record.enrollment is not None:
                    if record.enrollment.get("kind") == "unpair":
                        await self.recover_unpair(record, reviewer, review[5])
                    else:
                        await self._recover_enrollment(record, reviewer)
                    await self.host.finish_enrollment()
                    self.manager.check(reviewer)
                    self.manager._discard()
                # Only a known exact proposed hash proves this original request
                # committed. Old/foreign hashes never close an uncertain marker.
                pending = review[4]
                if (
                    record.enrollment is None
                    and pending is not None
                    and pending.captured is not None
                    and record.checkpoint
                    == ExpectedCheckpoint.capture(
                        pending.lease.identity, pending.captured.proposed_ledger
                    )
                ):
                    computers = self.manager.computers
                    request = pending.submission.request
                    if computers is not None and request.operation == "pair":
                        principal = pending.client.principal
                        snapshot = computers.snapshot
                        if snapshot is None or snapshot["restore_pending"]:
                            raise ApprovalError()
                        previous = snapshot["computers"].get(request.client)
                        if previous is None:

                            def check_enrollment():
                                self.manager.check(reviewer)
                                principal.check()

                            check_enrollment()
                            await computers.approved(
                                request.client,
                                principal,
                                check=check_enrollment,
                                **pending.enrollment,
                            )
                            self.manager.check(reviewer)
                        elif not previous["approved"] or (previous["user"], previous["token"]) != (
                            principal.user_id,
                            principal.token_id,
                        ):
                            raise ApprovalError()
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

    def retirement_revision(self):
        computers = self.manager.computers
        snapshot = computers.snapshot if computers is not None else None
        return (
            snapshot["revision"]
            if snapshot is not None and not snapshot["restore_pending"]
            else None
        )

    async def recover_unpair(self, record, reviewer, revision):
        computers = self.manager.computers
        if computers is None or revision is None or self.retirement_revision() != revision:
            raise ApprovalError()
        receipt = await self.host.enrollment_receipt(record)
        self.manager.check(reviewer)
        captured = self.host.capture_record()
        stopped_generation = self.host.coordinator._generation
        if self.retirement_revision() != revision or captured[0] != record:
            raise ApprovalError()
        binding = (receipt.user, receipt.token)
        row = computers.snapshot["computers"].get(receipt.client)
        if row is None or (row["user"], row["token"]) != binding or not row["approved"]:
            return

        def update(document):
            current = document["computers"].get(receipt.client)
            if (
                document["restore_pending"]
                or current is None
                or (current["user"], current["token"]) != binding
                or not current["approved"]
            ):
                raise ApprovalError()
            current["approved"] = False

        def check():
            self.manager.check(reviewer)
            if (
                self.manager.computers is not computers
                or self.host.capture_record() != captured
                or self.host.coordinator._generation != stopped_generation
                or self.host.coordinator._active is not None
            ):
                raise ApprovalError()

        await computers.change(revision, update, check)
        computers.tokens = computers.tokens - {receipt.token}
        self.manager.check(reviewer)

    async def _recover_enrollment(self, record, reviewer):
        computers = self.manager.computers
        if computers is None:
            raise ApprovalError()
        receipt = await self.host.enrollment_receipt(record)
        self.manager.check(reviewer)
        snapshot = computers.snapshot
        if snapshot is None or snapshot["restore_pending"]:
            raise ApprovalError()
        binding = (receipt.user, receipt.token)
        previous = snapshot["computers"].get(receipt.client)
        if previous is not None:
            if not previous["approved"] or (previous["user"], previous["token"]) != binding:
                raise ApprovalError()
            return

        principal = SimpleNamespace(user_id=receipt.user, token_id=receipt.token)

        def check():
            self.manager.check(reviewer)
            HaPrincipal.check_retained_binding(computers.hass, *binding)

        check()
        await computers.approved(
            receipt.client, principal, check=check, **record.enrollment["details"]
        )
        self.manager.check(reviewer)

    def close(self):
        self.review = self.record = None
        self.phase = "unknown"
