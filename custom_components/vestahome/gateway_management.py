"""Trusted independent review owner; no production paths or automatic approval."""

import asyncio
import logging
from dataclasses import dataclass, field
from uuid import uuid4

from .gateway_approvals import ApprovalError
from .gateway_checkpoint_management import CheckpointManagement
from .gateway_exchange import read_document
from .gateway_reviewer import HaReviewer
from .gateway_trusted_review import PairingReviewOwner

_LOGGER = logging.getLogger(__name__)


@dataclass(repr=False)
class _Pending:
    identity: str
    client: object
    submission: object
    lease: object
    unpair_principal: object = None
    state: str = "requested"
    reviewer: object = None
    reviews: object = None
    captured: object = None
    confirmation: str | None = None
    enrollment: dict = field(default_factory=dict)

    @property
    def principal(self):
        return self.unpair_principal or self.client.principal


class GatewayManagement:
    """One staged request and exact browser-owned confirmation; no remote self-approval.

    Stage admits client assertions only; the adapter cannot approve or commit.
    A request ID/confirmation string is correlation, never approval authority.
    Production provider construction/paths and cross-platform acceptance stay gated.
    """

    def __init__(self, sessions):
        self.sessions, self.host = sessions, sessions.host
        self.owner = sessions.owner
        self._loop = asyncio.get_running_loop()
        self.pending = None
        self.closed = False
        self.browsers = set()
        self.clients = set()
        self.checkpoint = CheckpointManagement(self)
        self.computers = None
        self.notify_unpair = None

    def _pairing(self):
        if self.checkpoint.occupied:
            raise ApprovalError()

    def check(self, reviewer=None):
        try:
            task = asyncio.current_task()
            if (
                asyncio.get_running_loop() is not self._loop
                or self.closed
                or task is not None
                and task.cancelling()
            ):
                raise ApprovalError()
            if reviewer is not None:
                if type(reviewer) is not HaReviewer:
                    raise ApprovalError()
                reviewer.check_owner(self.owner)
        except RuntimeError:
            raise ApprovalError() from None

    def stage(self, client, payload):
        self.check()
        if self.computers is not None and (
            self.computers.snapshot is None or self.computers.snapshot["restore_pending"]
        ):
            raise ApprovalError()
        self._pairing()
        client.check()
        if self.pending is not None and self.pending.state in ("requested", "reviewed"):
            try:
                self._request(self.pending.identity)
            except ApprovalError:
                self._discard()
        if client.sessions is not self.sessions or self.pending is not None:
            raise ApprovalError()
        submission = read_document(payload)
        if submission is None or submission.kind != "mutation-request":
            raise ApprovalError()
        if submission.request.operation == "pair" and "content" not in submission.request.scopes:
            raise ApprovalError()
        lease = self.host.coordinator.capture_read(self.owner)
        if (submission.coordinator, submission.history) != (
            lease.identity.coordinator,
            lease.identity.history,
        ):
            raise ApprovalError()
        unpair = submission.request.operation == "unpair"
        self.pending = _Pending(uuid4().hex, client, submission, lease)
        if unpair:
            try:
                self.pending.unpair_principal = client.principal.retain_for_unpair()
            except BaseException:
                self._discard()
                raise
            self._notify_unpair(True)
        return self.pending.identity

    async def recover_unpair_review(self, client, payload, submission):
        """Restore an exact outstanding review without committing or replaying a mutation."""
        self.check()
        client.check()
        ledger = await self.host.snapshot(client.principal)
        self.check()
        client.check()
        request = submission.request
        row = next((row for row in ledger.approvals.rows if row.client == request.client), None)
        if (
            any(item.operation_id == submission.operation_id for item in ledger.receipts)
            or row is None
            or (row.user, row.token) != (client.principal.user_id, client.principal.token_id)
            or str(row.epoch) != request.epoch
            or row.scopes != frozenset(request.scopes)
            or row.boards != frozenset(request.boards)
            or str(ledger.approvals.revision) != request.revision
        ):
            raise ApprovalError()
        pending = self.pending
        if pending is not None and pending.submission == submission:
            if pending.state not in ("requested", "reviewed"):
                raise ApprovalError()
            try:
                pending = self._request(pending.identity)
            except ApprovalError:
                self._discard()
            else:
                if (pending.principal.user_id, pending.principal.token_id) != (
                    client.principal.user_id,
                    client.principal.token_id,
                ):
                    raise ApprovalError()
                return
        self.stage(client, payload)

    def _request(self, identity):
        pending = self.pending
        if pending is None or type(identity) is not str or identity != pending.identity:
            raise ApprovalError()
        if pending.state in ("committing", "uncertain"):
            raise ApprovalError()
        if pending.unpair_principal is None:
            pending.client.check()
        else:
            pending.unpair_principal.check_owner(self.owner)
        pending.lease.check()
        return pending

    def status(self, reviewer):
        self.check(reviewer)
        pending = self.pending
        if pending is None:
            return {"state": "ready", "pending": None}
        # Uncertain outcomes retain their marker and expose no approval action.
        if pending.state not in ("committing", "uncertain"):
            try:
                self._request(pending.identity)
            except Exception:
                self._discard()
                return {"state": "ready", "pending": None}
        request, identity = pending.submission.request, pending.lease.identity
        return {
            "state": "ready",
            "pending": {
                "id": pending.identity,
                "state": pending.state,
                "operation": request.operation,
                "client": request.client,
                "origin": identity.origin,
                "coordinator": identity.coordinator,
                "history": identity.history,
                "scopes": list(request.scopes),
                "boards": list(request.boards),
                # Only the reviewing browser can obtain/consume its confirmation.
                "confirmation": pending.confirmation if pending.reviewer is reviewer else None,
            },
        }

    async def review(self, reviewer, identity, *, scopes, boards):
        self.check(reviewer)
        self._pairing()
        pending = self._request(identity)
        if pending.state != "requested":
            raise ApprovalError()
        if reviewer.token_id == pending.principal.token_id:
            raise ApprovalError()
        ledger = await self.host.snapshot(pending.principal)
        self.check(reviewer)
        if self._request(identity) is not pending:
            raise ApprovalError()
        reviews = PairingReviewOwner(self.host.coordinator, self.owner, self.host.expected)
        try:
            captured = reviews.capture(
                pending.principal,
                pending.submission,
                scopes=scopes,
                boards=boards,
                ledger=ledger,
            )
        except BaseException:
            reviews.close()
            raise
        pending.reviews, pending.captured, pending.reviewer = reviews, captured, reviewer
        pending.confirmation, pending.state = uuid4().hex, "reviewed"
        return self.status(reviewer)

    async def approve(self, reviewer, identity, confirmation):
        self.check(reviewer)
        self._pairing()
        pending = self._request(identity)
        if (
            pending.state != "reviewed"
            or pending.reviewer is not reviewer
            or type(confirmation) is not str
            or confirmation != pending.confirmation
        ):
            raise ApprovalError()
        pending.state = "committing"
        operation = pending.submission.request.operation
        try:
            retirement_revision = (
                self.checkpoint.retirement_revision() if operation == "unpair" else None
            )
            await self.host.commit(
                pending.reviews,
                pending.principal,
                pending.captured,
                pending.submission,
                reviewer=reviewer,
                **(
                    {"enrollment": {}}
                    if self.computers is not None and operation in {"pair", "unpair"}
                    else {}
                ),
            )
            self.check(reviewer)
            if self.computers is not None and pending.submission.request.operation == "pair":
                await self.computers.approved(pending.submission.request.client, pending.principal)
                self.check(reviewer)
                await self.host.finish_enrollment()
                self.check(reviewer)
            elif self.computers is not None and operation == "unpair":
                record, _ = self.host.capture_record()
                await self.checkpoint.recover_unpair(record, reviewer, retirement_revision)
                await self.host.finish_enrollment()
                self.check(reviewer)
            self._discard()
            return {"state": "committed", "pending": None}
        except BaseException:
            pending.state = "uncertain"
            pending.confirmation = None
            if pending.unpair_principal is not None:
                self._notify_unpair(False)
            raise
        finally:
            if pending.unpair_principal is not None:
                pending.unpair_principal.close()

    def reject(self, reviewer, identity):
        self.check(reviewer)
        self._pairing()
        self._request(identity)
        self._discard()
        return {"state": "rejected", "pending": None}

    def _notify_unpair(self, pending):
        if self.notify_unpair is not None:
            try:
                self.notify_unpair(pending)
            except Exception:
                _LOGGER.warning("Could not update the unpair review notification.")

    def _discard(self):
        pending, self.pending = self.pending, None
        if pending is not None:
            if pending.reviews is not None:
                pending.reviews.close()
            if pending.unpair_principal is not None:
                pending.unpair_principal.close()
                self._notify_unpair(False)

    def close(self):
        if asyncio.get_running_loop() is not self._loop:
            raise ApprovalError()
        self.closed = True
        self.checkpoint.close()
        self.sessions.close()
        try:
            self.host.coordinator.suspend()
        except ApprovalError:
            pass
        for browser in tuple(self.browsers):
            browser.close()
        for client in tuple(self.clients):
            client.close()
        if self.pending is None or self.pending.state not in ("committing", "uncertain"):
            self._discard()
