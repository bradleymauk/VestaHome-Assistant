"""Trusted independent review owner; no production paths or automatic approval."""

import asyncio
import time
from dataclasses import dataclass
from uuid import uuid4

from .gateway_approvals import ApprovalError
from .gateway_checkpoint_management import CheckpointManagement
from .gateway_exchange import read_document
from .gateway_reviewer import HaReviewer
from .gateway_trusted_review import PairingReviewOwner


@dataclass(repr=False)
class _Pending:
    identity: str
    client: object
    submission: object
    lease: object
    deadline: float
    state: str = "requested"
    reviewer: object = None
    reviews: object = None
    captured: object = None
    confirmation: str | None = None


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
        self.pending = _Pending(uuid4().hex, client, submission, lease, time.monotonic() + 120)
        return self.pending.identity

    def _request(self, identity):
        pending = self.pending
        if pending is None or type(identity) is not str or identity != pending.identity:
            raise ApprovalError()
        if pending.state in ("committing", "uncertain"):
            raise ApprovalError()
        if time.monotonic() >= pending.deadline:
            self._discard()
            raise ApprovalError()
        pending.client.check()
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
        if reviewer.token_id == pending.client.principal.token_id:
            raise ApprovalError()
        ledger = await self.host.snapshot(pending.client.principal)
        self.check(reviewer)
        if self._request(identity) is not pending:
            raise ApprovalError()
        reviews = PairingReviewOwner(self.host.coordinator, self.owner, self.host.expected)
        try:
            captured = reviews.capture(
                pending.client.principal,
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
        try:
            await self.host.commit(
                pending.reviews,
                pending.client.principal,
                pending.captured,
                pending.submission,
                reviewer=reviewer,
            )
            self.check(reviewer)
            if self.computers is not None and pending.submission.request.operation == "pair":
                await self.computers.approved(
                    pending.submission.request.client, pending.client.principal
                )
                self.check(reviewer)
            elif self.computers is not None and pending.submission.request.operation == "unpair":
                await self.computers.unpaired(pending.client.principal.token_id)
                self.check(reviewer)
            self._discard()
            return {"state": "committed", "pending": None}
        except BaseException:
            pending.state = "uncertain"
            pending.confirmation = None
            raise

    def reject(self, reviewer, identity):
        self.check(reviewer)
        self._pairing()
        self._request(identity)
        self._discard()
        return {"state": "rejected", "pending": None}

    def _discard(self):
        pending, self.pending = self.pending, None
        if pending is not None and pending.reviews is not None:
            pending.reviews.close()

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
