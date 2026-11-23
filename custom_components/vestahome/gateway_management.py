"""Trusted independent review owner; no production paths or automatic approval."""

import asyncio
import logging
from dataclasses import dataclass, field
from uuid import uuid4

from .gateway_approvals import ApprovalError
from .gateway_authorization import GatewayAuthorizationError
from .gateway_checkpoint_management import CheckpointManagement
from .gateway_exchange import read_document
from .gateway_principal import HaPrincipal
from .gateway_reviewer import HaReviewer
from .gateway_trusted_review import PairingReviewOwner
from .refresh_changes import changed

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
    decision: asyncio.Event = field(default_factory=asyncio.Event)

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
        self.unpair_store = None
        self.activate_after_commit = None
        self._saving_unpair = False
        self._denial_generation = 0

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

    def stage(self, client, payload, *, publish=True):
        self.check()
        if self._saving_unpair:
            raise ApprovalError()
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
            if publish:
                self._notify_unpair(True)
        return self.pending.identity

    async def recover_pair_review(self, client, payload, submission):
        """Restore a repeat-pair review for its original computer and live principal."""
        self.check()
        self._pairing()
        client.check()
        principal = client.principal
        ledger = await self.host.snapshot(principal)
        self.check()
        self._pairing()
        client.check()
        request = submission.request
        binding = (request.client, principal.user_id, principal.token_id)
        computers = self.computers
        state = computers.snapshot if computers is not None else None
        row = state["computers"].get(request.client) if state is not None else None
        if (
            row is None
            or state["restore_pending"]
            or (request.client, row["user"], row["token"]) != binding
            or (submission.coordinator, submission.history) != (ledger.coordinator, ledger.history)
            or request.operation != "pair"
            or request.revision != str(ledger.approvals.revision)
            or request.scopes != ("content",)
            or request.boards
            or any(
                row.client == request.client or row.token == principal.token_id
                for row in ledger.approvals.rows
            )
            or any(row.operation_id == submission.operation_id for row in ledger.receipts)
            or not any(
                (row.client, row.user, row.token) == binding
                and row.result is not None
                and row.result.state == "unpaired"
                for row in ledger.receipts
            )
        ):
            raise ApprovalError()
        pending = self.pending
        if pending is not None and pending.submission == submission:
            try:
                self._request(pending.identity)
            except ApprovalError:
                if pending.state not in ("requested", "reviewed"):
                    raise
            else:
                if (pending.principal.user_id, pending.principal.token_id) != binding[1:]:
                    raise ApprovalError()
                changed(computers.store, "computers")
                return
        self.stage(client, payload)
        changed(computers.store, "computers")

    async def recover_unpair_review(self, client, payload, submission):
        """Restore an exact outstanding review without committing or replaying a mutation."""
        self.check()
        client.check()
        ledger = await self.host.snapshot(client.principal)
        self.check()
        client.check()
        self._validate_unpair(ledger, submission, client.principal)
        denial_generation = self._denial_generation
        if self.unpair_store is not None and await self.unpair_store.async_is_denied(
            submission, client.principal
        ):
            raise ApprovalError()
        self.check()
        client.check()
        if denial_generation != self._denial_generation or self._saving_unpair:
            raise ApprovalError()
        pending = self.pending
        if pending is not None and pending.submission == submission:
            if self._saving_unpair or pending.state not in ("requested", "reviewed"):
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
        self.stage(client, payload, publish=self.unpair_store is None)
        if self.unpair_store is None:
            return
        pending = self.pending
        self._saving_unpair = True
        try:
            await self.unpair_store.async_save(
                {
                    "request": payload.decode("utf-8"),
                    "user": pending.principal.user_id,
                    "token": pending.principal.token_id,
                }
            )
            self.check()
        except BaseException:
            if self.pending is pending:
                self._discard()
            raise
        finally:
            self._saving_unpair = False
        self._notify_unpair(True)

    @staticmethod
    def _validate_unpair(ledger, submission, principal):
        request = submission.request
        row = next((row for row in ledger.approvals.rows if row.client == request.client), None)
        if (
            any(item.operation_id == submission.operation_id for item in ledger.receipts)
            or row is None
            or (row.user, row.token) != (principal.user_id, principal.token_id)
            or str(row.epoch) != request.epoch
            or row.scopes != frozenset(request.scopes)
            or row.boards != frozenset(request.boards)
            or str(ledger.approvals.revision) != request.revision
        ):
            raise ApprovalError()

    async def restore_pending_unpair(self, hass, is_current):
        stored = await self.unpair_store.async_load()
        if stored is None:
            return
        principal = None
        try:
            self.check()
            self._pairing()
            if (
                type(stored) is not dict
                or set(stored) != {"request", "user", "token"}
                or any(type(value) is not str for value in stored.values())
                or self.pending is not None
                or self.computers is not None
                and (self.computers.snapshot is None or self.computers.snapshot["restore_pending"])
            ):
                return
            submission = read_document(stored["request"].encode("utf-8"))
            if submission is None or submission.kind != "mutation-request":
                return
            if submission.request.operation != "unpair":
                return
            lease = self.host.coordinator.capture_read(self.owner)
            if (submission.coordinator, submission.history) != (
                lease.identity.coordinator,
                lease.identity.history,
            ):
                return
            principal = HaPrincipal.restore_unpair(
                hass, self.owner, is_current, stored["user"], stored["token"]
            )
            ledger = await self.host.snapshot(principal)
            self.check()
            principal.check_owner(self.owner)
            lease.check()
            self._validate_unpair(ledger, submission, principal)
            if await self.unpair_store.async_is_denied(submission, principal):
                return
            self.check()
            principal.check_owner(self.owner)
            lease.check()
            if self.pending is not None:
                return
            self.pending = _Pending(uuid4().hex, None, submission, lease, principal)
            principal = None  # Ownership passed to the pending review.
            self._notify_unpair(True)
        except ApprovalError, GatewayAuthorizationError, UnicodeError:
            return
        finally:
            if principal is not None:
                principal.close()

    def _request(self, identity):
        pending = self.pending
        if (
            self._saving_unpair
            or pending is None
            or type(identity) is not str
            or identity != pending.identity
        ):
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
        if pending is None or self._saving_unpair:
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
            if operation == "unpair" and self.unpair_store is not None:
                await self.unpair_store.async_remove()
            await self.activate_settled()
            self.check(reviewer)
            self._discard()
            return {"state": "committed", "pending": None}
        except BaseException:
            pending.state = "uncertain"
            pending.confirmation = None
            pending.decision.set()
            if pending.unpair_principal is not None:
                self._notify_unpair(False)
            raise
        finally:
            if pending.unpair_principal is not None:
                pending.unpair_principal.close()

    async def activate_settled(self):
        if self.activate_after_commit is None:
            return
        record, _ = self.host.capture_record()
        if record.pending is not None or record.enrollment is not None:
            raise ApprovalError()
        await self.activate_after_commit()

    async def wait_for_unpair(self, client, query, closed):
        """Hold the exact original request until review finishes or the watcher retires."""
        pending = self.pending
        if pending is None:
            return
        original = pending.submission
        requested = query.coordinator, query.history, query.client, query.operation_id
        retained = original.coordinator, original.history, original.client, original.operation_id
        requester = client.principal.user_id, client.principal.token_id
        owner = pending.principal.user_id, pending.principal.token_id
        if requested != retained or requester != owner:
            return
        retired = asyncio.Event()

        class RetireWatch:
            def retire(self):
                retired.set()

        unwatch = client.principal.watch_commit(RetireWatch())
        try:
            async with asyncio.TaskGroup() as tasks:
                waits = [
                    tasks.create_task(event.wait()) for event in (pending.decision, closed, retired)
                ]
                try:
                    await asyncio.wait(waits, return_when=asyncio.FIRST_COMPLETED)
                finally:
                    for wait in waits:
                        wait.cancel()
        finally:
            unwatch()
        if closed.is_set() or retired.is_set():
            raise ApprovalError()
        self.check()
        client.check()

    async def reject(self, reviewer, identity):
        self.check(reviewer)
        self._pairing()
        pending = self._request(identity)
        if pending.unpair_principal is not None and self.unpair_store is not None:
            self._saving_unpair = True
            self._denial_generation += 1
            try:
                write = asyncio.create_task(
                    self.unpair_store.async_deny(pending.submission, pending.principal)
                )
                try:
                    await asyncio.shield(write)
                except asyncio.CancelledError:
                    await write
                    self._discard()
                    raise
            finally:
                self._saving_unpair = False
        self._discard()
        return {"state": "rejected", "pending": None}

    def _notify_unpair(self, pending):
        changed(getattr(self.computers, "store", None), "computers")
        if self.notify_unpair is not None:
            try:
                self.notify_unpair(pending)
            except Exception:
                _LOGGER.warning("Could not update the unpair review notification.")

    def _discard(self):
        pending, self.pending = self.pending, None
        if pending is not None:
            pending.decision.set()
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
