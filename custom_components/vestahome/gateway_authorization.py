"""Unregistered, loop-owned pairing authority; never a WebSocket command.

Approval is a trusted host action, not a request-body assertion. Runtime grants
remain session-only; the separate approval host owns durable approval intents.
No current product command constructs this owner or grants synchronization.
"""

import asyncio
import re
from dataclasses import dataclass

SCOPES = frozenset({"content", "board-profile", "credential"})


class GatewayAuthorizationError(Exception):
    """Do not carry identities, submitted values or upstream exception text."""

    def __init__(self):
        super().__init__("gateway_unauthorized")


def _identity(value):
    if type(value) is not str or re.fullmatch(r"[A-Za-z0-9_-]{1,128}", value) is None:
        raise GatewayAuthorizationError()
    return value


@dataclass(frozen=True, repr=False)
class Registration:
    """Server-owned grant, never deserialized from an operation request."""

    client: str
    user: str
    token: str
    epoch: int
    scopes: frozenset[str]
    boards: frozenset[str]


@dataclass(frozen=True, repr=False)
class ReceiptAuthority:
    """Original committed receipt metadata, supplied only by its storage owner."""

    client: str
    scope: str
    board: str | None


class PairingAuthority:
    """One registration per dedicated token and client, on one HA event loop.

    Every approval/replacement/unpair invalidates captured work. The owner itself
    is the installation generation: replacement/restart cannot reuse a lease.
    These local defensive bounds are not sync wire limits or product capacity.
    """

    def __init__(self, installation_owner):
        self._installation_owner = installation_owner
        self._loop = asyncio.get_running_loop()
        self._registrations = {}
        self.generation = 0
        self.closed = False
        self._commit_fences = set()

    def approve(self, principal, client, scopes, boards):
        """Trusted explicit approval only; authentication alone never calls this."""
        self._check_loop()
        principal.check_owner(self._installation_owner)
        _identity(client)
        if (
            self.closed
            or type(scopes) is not frozenset
            or not scopes
            or not scopes <= SCOPES
            or type(boards) is not frozenset
            or len(boards) > 1024
        ):
            raise GatewayAuthorizationError()
        for board in boards:
            _identity(board)
        if any(row.client == client for row in self._registrations.values()):
            raise GatewayAuthorizationError()
        if principal.token_id in self._registrations or len(self._registrations) >= 256:
            raise GatewayAuthorizationError()
        self._advance()
        registration = Registration(
            client, principal.user_id, principal.token_id, self.generation, scopes, boards
        )
        self._registrations[principal.token_id] = registration
        return registration

    def unpair(self, client):
        """Host-only removal; queued leases cannot regain authority after re-pair."""
        self._check_loop()
        _identity(client)
        matches = [key for key, row in self._registrations.items() if row.client == client]
        for key in matches:
            del self._registrations[key]
        self._advance()

    def resume(self, principal, registration):
        """Trusted host activates a validated durable row after fresh identity proof.

        Loading a store alone must never call this. No token bytes or advertised
        coordinator ID establishes authority. Durable snapshot validation remains
        owned by the approval host; the runtime owner still checks every grant.
        """
        from .gateway_approvals import MAX_REVISION, ApprovalError, validate_row

        self._check_loop()
        principal.check_owner(self._installation_owner)
        try:
            validate_row(registration, MAX_REVISION)
        except ApprovalError:
            raise GatewayAuthorizationError() from None
        if (
            self.closed
            or registration.user != principal.user_id
            or registration.token != principal.token_id
            or registration.token in self._registrations
            or any(row.client == registration.client for row in self._registrations.values())
            or len(self._registrations) >= 256
        ):
            raise GatewayAuthorizationError()
        self._advance()
        self._registrations[registration.token] = registration

    def admit(self, principal, asserted_client, scope, board=None, *, receipt=None):
        """Resolve by trusted token, not by the client's asserted identity."""
        self._check_loop()
        principal.check_owner(self._installation_owner)
        row = self._registrations.get(principal.token_id)
        if self.closed or row is None or row.user != principal.user_id:
            raise GatewayAuthorizationError()
        if type(asserted_client) is not str or row.client != asserted_client:
            raise GatewayAuthorizationError()
        if receipt is not None:
            if type(receipt) is not ReceiptAuthority or receipt.client != row.client:
                raise GatewayAuthorizationError()
            scope, board = receipt.scope, receipt.board
        if type(scope) is not str or scope not in row.scopes:
            raise GatewayAuthorizationError()
        if scope in {"board-profile", "credential"} and (
            type(board) is not str or board not in row.boards
        ):
            raise GatewayAuthorizationError()
        return AuthorizationLease(self, principal, row, self.generation)

    def close(self):
        """Close admission synchronously before the host starts draining work."""
        self._check_loop()
        self.closed = True
        self._advance()
        self._registrations.clear()

    def _advance(self):
        for fence in self._commit_fences:
            fence.retire()
        self.generation += 1

    def _check_loop(self):
        try:
            current = asyncio.get_running_loop()
        except RuntimeError:
            raise GatewayAuthorizationError() from None
        if current is not self._loop:
            raise GatewayAuthorizationError()


class AuthorizationLease:
    """Recheck immediately before commit/read and before private delivery.

    No await may separate check from the protected loop-owned boundary. Executor
    transactions need a separate host/worker commit fence before integration.
    A check is not a bearer capability and never schedules or replays work.
    """

    def __init__(self, owner, principal, registration, generation):
        self._owner = owner
        self._principal = principal
        self._registration = registration
        self._generation = generation

    def check(self):
        owner, row = self._owner, self._registration
        owner._check_loop()
        self._principal.check_owner(owner._installation_owner)
        if (
            owner.closed
            or owner.generation != self._generation
            or owner._registrations.get(row.token) is not row
        ):
            raise GatewayAuthorizationError()

    @property
    def scopes(self):
        """Current immutable grant metadata; individual board checks remain mandatory."""
        self.check()
        return self._registration.scopes

    @property
    def receipt_binding(self):
        """Server-owned actor/approval epoch, never caller-supplied authority."""
        self.check()
        row = self._registration
        return row.client, row.user, row.token, row.epoch

    def watch_commit(self, fence):
        """Retire a memory permit on any registration-generation change."""
        self.check()
        self._owner._commit_fences.add(fence)
        return lambda: self._owner._commit_fences.discard(fence)
