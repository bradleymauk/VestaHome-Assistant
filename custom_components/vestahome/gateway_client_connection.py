"""Retained trusted connection dispatch; no command registration or auto-resume."""

import asyncio

from .gateway_approvals import ApprovalError
from .gateway_exchange import read_document as exchange_document
from .gateway_pairing_json import read_document as pairing_document
from .gateway_reconciliation import read_document as reconciliation_document


class GatewayClientConnection:
    """One actual authenticated connection owns its principal until explicit close.

    Do not bind/close a temporary principal for each command: that would either
    retire Resume immediately or let another connection inherit its grants.
    A future HA adapter must retain this owner through the socket lifecycle,
    close outside notification traversal, and recheck before synchronous send.
    No production path or command/capability is enabled by construction.
    """

    @classmethod
    async def open(cls, hass, connection, sessions, is_current, *, bind):
        principal = await bind(hass, connection, sessions.owner, is_current)
        try:
            principal.check_owner(sessions.owner)
            return cls(sessions, principal)
        except BaseException:
            principal.close()
            raise

    def __init__(self, sessions, principal):
        sessions._check(principal)
        self.sessions, self.principal = sessions, principal
        self._closed = self._busy = False
        self._resumed_client = None

    def check(self):
        if self._closed:
            raise ApprovalError()
        self.sessions._check(self.principal)

    async def dispatch(self, payload, *, reviewed_identity=None):
        """Strict original bytes; only Describe, receipt lookup and explicit Resume.

        Pair/Unpair submissions are never treated as approvals. Resume requires
        a separately confirmed full identity/history from trusted composition;
        Describe alone cannot populate that argument. Its eventual wire framing
        and management confirmation remain explicit adapter/UI gates.
        """
        self.check()
        if self._busy:
            raise ApprovalError()
        self._busy = True
        try:
            exchange = exchange_document(payload)
            if exchange is not None and exchange.kind == "describe-request":
                result = self.sessions.describe(self.principal, payload)
            else:
                query = reconciliation_document(payload)
                if query is not None and query.kind == "reconcile-request":
                    result = await self.sessions.reconcile(self.principal, payload)
                else:
                    request = pairing_document(payload)
                    if (
                        request is None
                        or request.kind != "request"
                        or request.operation != "resume"
                    ):
                        raise ApprovalError()
                    result = await self.sessions.resume(
                        self.principal, payload, reviewed_identity=reviewed_identity
                    )
                    self._resumed_client = request.client
            self.check()
            return result
        finally:
            self._busy = False

    async def exchange_shared_settings(self, participant, request, check_current):
        """Serialize settings against every other use of the exact resumed socket."""
        self.check()
        if self._busy or self._resumed_client is None:
            raise ApprovalError()
        self._busy = True
        try:
            async with asyncio.timeout(15):
                result = await participant.exchange(self, request, check_current)
            self.check()
            check_current()
            return result
        finally:
            self._busy = False

    def close(self):
        self.sessions._check_loop()
        if not self._closed:
            self._closed = True
            try:
                self.sessions.release(self.principal)
            finally:
                self.principal.close()

    async def negotiate_adoption(self, request, check_current):
        """Return a bounded refusal to clients that still probe the retired protocol."""
        from .gateway_adoption_negotiation import response

        self.check()
        if self._busy or self._resumed_client is None:
            raise ApprovalError()
        self._busy = True
        try:
            authority = self.sessions.admit(self.principal, self._resumed_client, "content")
            identity = self.sessions.host.coordinator.capture_read(self.sessions.owner)
            authority.check()
            identity.check()
            check_current()
            payload, _ = response(request, configured=False)
            authority.check()
            identity.check()
            check_current()
            return payload
        finally:
            self._busy = False
