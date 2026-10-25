"""Host-only pairing review capture; no request self-approval, commit or runtime grant."""

import asyncio
from dataclasses import dataclass, replace

from .gateway_approvals import ApprovalError
from .gateway_exchange import ExchangeDocument, _read
from .gateway_identity import ExpectedCheckpoint
from .gateway_ledger import LedgerState, _document
from .gateway_pairing_json import PairingDocument


@dataclass(frozen=True, repr=False)
class TrustedPairingReview:
    """Exact host decision including outer operation/history and independent checkpoint."""

    submission: ExchangeDocument
    review: PairingDocument
    checkpoint: ExpectedCheckpoint
    user: str
    token: str
    expected_ledger: LedgerState
    proposed_ledger: LedgerState


class PairingReviewOwner:
    """One synchronous pending review under the coordinator's generation lease.

    The trusted management handler supplies approved permissions independently,
    never copies client assertions as approval. Consuming a review only hands a
    snapshot to future guarded commit orchestration; it activates nothing.
    """

    def __init__(self, coordinator, installation_owner, expected):
        self._loop = asyncio.get_running_loop()
        self.coordinator, self.owner, self.expected = coordinator, installation_owner, expected
        self._pending = self._lease = self._principal = None
        self._closed = False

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

    def _expectation(self):
        try:
            checkpoint = self.expected()
            if type(checkpoint) is not ExpectedCheckpoint:
                raise ApprovalError()
            return checkpoint
        except Exception:
            raise ApprovalError() from None

    def capture(self, principal, submission, *, scopes, boards, ledger):
        """Called only after explicit trusted host review, not by a network decoder."""
        self._check()
        self.retire()
        principal.check_owner(self.owner)
        lease = self.coordinator.capture_read(self.owner)
        checkpoint = self._expectation()
        if (
            type(submission) is not ExchangeDocument
            or submission.kind != "mutation-request"
            or type(submission.request) is not PairingDocument
            or type(checkpoint) is not ExpectedCheckpoint
            or checkpoint.identity != lease.identity
            or type(ledger) is not LedgerState
            or not checkpoint.matches(lease.identity, ledger)
            or (submission.coordinator, submission.history)
            != (lease.identity.coordinator, lease.identity.history)
            or type(scopes) is not frozenset
            or type(boards) is not frozenset
            or not all(type(value) is str for value in scopes | boards)
            or tuple(sorted(scopes)) != submission.request.scopes
            or tuple(sorted(boards)) != submission.request.boards
        ):
            raise ApprovalError()
        request = submission.request
        # A dataclass manually assembled by a host is not automatically valid wire metadata.
        value = {
            "version": 1,
            "kind": submission.kind,
            "client": submission.client,
            "challenge": submission.challenge,
            "coordinator": submission.coordinator,
            "history": submission.history,
            "operationId": submission.operation_id,
            "request": _document(request),
        }
        if _read(value) != submission:
            raise ApprovalError()
        approved = replace(request, kind="review")
        proposed = ledger.commit(
            submission.operation_id, principal.user_id, principal.token_id, approved
        )
        principal.check_owner(self.owner)
        lease.check()
        self._lease, self._principal = lease, principal
        self._pending = TrustedPairingReview(
            submission,
            approved,
            checkpoint,
            principal.user_id,
            principal.token_id,
            ledger,
            proposed,
        )
        return self._pending

    def consume(self, review, principal, submission):
        """Reject stale, copied, permission-changed and retargeted reviews, consuming once."""
        self._check()
        pending, lease, captured_principal = self._pending, self._lease, self._principal
        self.retire()
        if pending is None or review is not pending or principal is not captured_principal:
            raise ApprovalError()
        principal.check_owner(self.owner)
        lease.check()
        if (
            submission != pending.submission
            or self._expectation() != pending.checkpoint
            or (principal.user_id, principal.token_id) != (pending.user, pending.token)
        ):
            raise ApprovalError()
        principal.check_owner(self.owner)
        lease.check()
        return pending

    def retire(self):
        try:
            if asyncio.get_running_loop() is not self._loop:
                raise ApprovalError()
        except RuntimeError:
            raise ApprovalError() from None
        self._pending = self._lease = self._principal = None

    def close(self):
        if self._closed:
            return
        self.retire()
        self._closed = True
