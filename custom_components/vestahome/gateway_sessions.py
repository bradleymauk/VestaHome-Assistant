"""Trusted session dispatch, not an installed command family or approval UI."""

import asyncio
import json
from contextlib import ExitStack
from dataclasses import replace

from .gateway_approvals import ApprovalError
from .gateway_authorization import GatewayAuthorizationError, PairingAuthority
from .gateway_exchange import read_document as exchange_document
from .gateway_identity import CoordinatorIdentity
from .gateway_ledger import _document
from .gateway_pairing_json import read_document as pairing_document
from .gateway_principal import HaPrincipal
from .gateway_reconciliation import read_document as reconciliation_document


class ResumeRejected(ApprovalError):
    """A fixed diagnostic reason for the server log, never a wire response."""

    def __init__(self, reason):
        super().__init__()
        self.reason = reason


class ResumeAuthorizationRejected(GatewayAuthorizationError):
    """A saved approval did not match the authenticated Resume request."""

    def __init__(self, reason):
        super().__init__()
        self.reason = reason


def _encode(value, reader):
    payload = json.dumps(value, ensure_ascii=True, separators=(",", ":")).encode("utf-8")
    if reader(payload) is None:
        raise ApprovalError()
    return payload


class GatewaySessions:
    """Compose dedicated principals, validated identity, durable rows and live grants.

    Trusted composition MUST install retire as GuardedLedgerHost.retire_grants
    before any I/O/activation. Resume's reviewed_identity is the separately
    confirmed full installation/history, not a Describe echo used as approval.
    A future wire adapter must preserve that binding; no Resume envelope is
    invented or command registered here. Mutation approval remains host-only.
    """

    def __init__(self, host):
        self.host = host
        self.owner = host.owner
        self._loop = asyncio.get_running_loop()
        self._authority = PairingAuthority(self.owner)
        self._sessions = {}
        self._generation = 0
        self._closed = False

    def _check(self, principal=None):
        try:
            task = asyncio.current_task()
            if (
                asyncio.get_running_loop() is not self._loop
                or self._closed
                or (task is not None and task.cancelling())
            ):
                raise ApprovalError()
            if principal is not None:
                if type(principal) is not HaPrincipal:
                    raise GatewayAuthorizationError()
                principal.check_owner(self.owner)
        except RuntimeError:
            raise ApprovalError() from None

    def _check_loop(self):
        try:
            if asyncio.get_running_loop() is not self._loop:
                raise ApprovalError()
        except RuntimeError:
            raise ApprovalError() from None

    def retire(self):
        """Synchronous grant retirement before management/commit I/O."""
        self._check_loop()
        self._generation += 1
        self._authority.close()
        self._sessions.clear()
        if not self._closed:
            self._authority = PairingAuthority(self.owner)

    def close(self):
        self._check_loop()
        self._closed = True
        self.retire()

    def describe(self, principal, payload):
        self._check(principal)
        request = exchange_document(payload)
        if request is None or request.kind != "describe-request":
            raise ApprovalError()
        lease = self.host.coordinator.capture_read(self.owner)
        identity = lease.identity
        result = _encode(
            {
                "version": 1,
                "kind": "describe-result",
                "client": request.client,
                "challenge": request.challenge,
                "coordinator": identity.coordinator,
                "history": identity.history,
            },
            exchange_document,
        )
        self._check(principal)
        lease.check()
        return result

    async def reconcile(self, principal, payload):
        self._check(principal)
        request = reconciliation_document(payload)
        if request is None or request.kind != "reconcile-request":
            raise ApprovalError()
        return await self.reconcile_request(principal, request)

    async def reconcile_request(self, principal, request):
        self._check(principal)
        generation = self._generation
        if self.host.coordinator._active is None:
            response = await self.host.settled_unpair_receipt(principal, request)
        else:
            lease = self.host.coordinator.capture_read(self.owner)
            if (request.coordinator, request.history) != (
                lease.identity.coordinator,
                lease.identity.history,
            ):
                raise ApprovalError()
            ledger = await self.host.snapshot(principal)
            response = ledger.lookup(principal.user_id, principal.token_id, request)
            lease.check()
        value = {
            "version": 1,
            "kind": response.kind,
            "client": response.client,
            "challenge": response.challenge,
            "coordinator": response.coordinator,
            "history": response.history,
            "operationId": response.operation_id,
            "status": response.status,
        }
        if response.status == "committed":
            value.update(
                revision=response.revision,
                review=_document(response.review),
                result=_document(response.result),
            )
        result = _encode(value, reconciliation_document)
        self._check(principal)
        if generation != self._generation:
            raise ApprovalError()
        return result

    async def resume(self, principal, payload, *, reviewed_identity):
        """Explicit activation only; never create, repair or advance a durable row."""
        self._check(principal)
        request = pairing_document(payload)
        if request is None or request.kind != "request" or request.operation != "resume":
            raise ResumeRejected("invalid_resume_request")
        lease = self.host.coordinator.capture_read(self.owner)
        if (
            type(reviewed_identity) is not CoordinatorIdentity
            or reviewed_identity != lease.identity
            or request.coordinator != reviewed_identity.coordinator
        ):
            raise ResumeRejected("installation_context_mismatch")
        generation = self._generation
        ledger = await self.host.snapshot(principal)
        rows = [row for row in ledger.approvals.rows if row.token == principal.token_id]
        if len(rows) != 1:
            raise ResumeAuthorizationRejected("token_approval_lookup_mismatch")
        row = rows[0]
        if row.user != principal.user_id or row.client != request.client:
            raise ResumeAuthorizationRejected("approval_owner_mismatch")
        if row.epoch != int(request.epoch):
            raise ResumeAuthorizationRejected("approval_epoch_mismatch")
        if frozenset(request.scopes) != row.scopes or frozenset(request.boards) != row.boards:
            raise ResumeAuthorizationRejected("approval_grants_mismatch")
        if int(request.revision) > ledger.approvals.revision:
            raise ResumeAuthorizationRejected("approval_revision_ahead")
        result = _encode(
            _document(replace(request, kind="result", state="resumed")), pairing_document
        )
        self._check(principal)
        lease.check()
        if generation != self._generation:
            raise ResumeRejected("session_generation_changed")
        # A newly authenticated connection must explicitly resume, even if it
        # uses the same token as a retired connection. Replace only its exact row.
        if row.token in self._sessions:
            self._authority.unpair(row.client)
            del self._sessions[row.token]
        try:
            self._authority.resume(principal, row)
            self._check(principal)
            lease.check()
            self._sessions[row.token] = (principal, lease, row.client)
            self._generation += 1
        except Exception:
            self.retire()
            raise ResumeRejected("session_activation_failed") from None
        return result

    def release(self, principal):
        """Release only this resumed connection, not a replacement using its token."""
        self._check_loop()
        session = self._sessions.get(principal.token_id)
        if session is not None and session[0] is principal:
            del self._sessions[principal.token_id]
            self._authority.unpair(session[2])
            self._generation += 1

    def admit(self, principal, client, scope, board=None, *, receipt=None):
        self._check(principal)
        session = self._sessions.get(principal.token_id)
        if session is None or session[0] is not principal:
            raise GatewayAuthorizationError()
        session[1].check()
        grant = self._authority.admit(principal, client, scope, board, receipt=receipt)
        return SessionGrant(grant, session[1])


class SessionGrant:
    """A live grant also expires across coordinator suspension/reactivation."""

    def __init__(self, grant, lease):
        self._grant, self._lease = grant, lease

    def check(self):
        self._grant.check()
        self._lease.check()

    @property
    def scopes(self):
        self.check()
        return self._grant.scopes

    @property
    def receipt_binding(self):
        self.check()
        return self._grant.receipt_binding

    def watch_commit(self, fence):
        self.check()
        cleanup = ExitStack()
        try:
            cleanup.callback(self._grant.watch_commit(fence))
            cleanup.callback(self._lease.watch_commit(fence))
            return cleanup.close
        except BaseException:
            cleanup.close()
            raise
