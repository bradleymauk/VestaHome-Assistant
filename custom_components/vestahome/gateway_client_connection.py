"""Retained trusted connection dispatch; no command registration or auto-resume."""

import asyncio

from .domain.library import LibraryError
from .gateway_approvals import ApprovalError
from .gateway_exchange import read_document as exchange_document
from .gateway_library_mutation_session import LibraryMutationSession
from .gateway_library_mutation_wire import encode_response
from .gateway_library_mutations import LibraryMutationRequest
from .gateway_library_read import LibraryReadSession
from .gateway_pairing_json import read_document as pairing_document
from .gateway_reconciliation import read_document as reconciliation_document
from .library_database import LibraryStorageError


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
        self._library = None
        self._library_service = None
        self._mutation = None
        self._resumed_client = None
        self._adoption = None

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
                    if self._library is not None:
                        self._library.close()
                        self._library = None
                    self._resumed_client = request.client
                    self._adoption = None
                    if self._mutation is not None:
                        self._mutation.close()
                        self._mutation = None
            self.check()
            return result
        finally:
            self._busy = False

    async def read_library_page(self, service, request):
        """Borrow the same resumed principal; every page rechecks content/coordinator authority."""
        self.check()
        if self._busy or self._resumed_client is None:
            raise ApprovalError()
        self._busy = True
        try:
            if request.stamp is None:
                if self._library is not None:
                    self._library.close()
                self._library = LibraryReadSession(
                    self.principal,
                    self.sessions,
                    self.sessions.host.coordinator,
                    self.sessions.owner,
                    self._resumed_client,
                )
                self._library_service = service
            elif (
                self._library is None
                or self._library_service is not service
                or self._library.stamp != request.stamp
            ):
                raise ApprovalError()
            pages = []
            async with asyncio.timeout(15):
                await self._library.read_portable(service, request.page, pages.append)
            self.check()
            if len(pages) != 1:
                raise ApprovalError()
            return pages[0].payload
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

    async def mutate_library(self, service, request, phase, token=None, *, check_current=None):
        """Host-only saved edits; no network decoder or automatic replay is installed."""
        self.check()
        if (
            self._busy
            or self._resumed_client is None
            or type(request) is not LibraryMutationRequest
        ):
            raise ApprovalError()
        if phase != "reconcile" and (
            self._library is None
            or self._library_service is not service
            or self._library.stamp != request.stamp
        ):
            raise ApprovalError()
        if phase != "reconcile":
            self._library._check()
        self._busy = True
        try:
            if self._mutation is None:
                self._mutation = LibraryMutationSession(
                    self.principal,
                    self.sessions,
                    self.sessions.host.coordinator,
                    self.sessions.owner,
                    self._resumed_client,
                )
            async with asyncio.timeout(15):
                result = await self._mutation.perform(
                    service, request, phase, token, check_current=check_current
                )
            self.check()
            return result
        finally:
            self._busy = False

    async def mutate_library_portable(self, service, request, check_current):
        """Typed route with fixed failures and fresh private-delivery authority."""
        try:
            outcome = await self.mutate_library(
                service, request.proposal, request.phase, request.token, check_current=check_current
            )
            failure = None
        except (LibraryError, LibraryStorageError) as error:
            outcome = None
            failure = _mutation_failure(error.code)
        self.check()
        if self._mutation is None:
            raise ApprovalError()
        self._mutation._check()
        check_current()
        return encode_response(request, outcome, failure=failure)

    async def adopt_library_portable(self, service, store, envelope, check_current):
        """Explicit candidate route; loading recovery never calls this method."""
        from .gateway_library_adoption import inspect
        from .gateway_library_adoption_wire import encode_response as encode_adoption

        self.check()
        value, stamp, _ = inspect(envelope)
        if self._busy or self._resumed_client is None or self._adoption != (service, store):
            raise ApprovalError()
        if value["phase"] != "reconcile":
            if (
                self._library is None
                or self._library_service is not service
                or self._library.stamp != stamp
            ):
                raise ApprovalError()
            self._library._check()
        self._busy = True
        try:
            if self._mutation is None:
                self._mutation = LibraryMutationSession(
                    self.principal,
                    self.sessions,
                    self.sessions.host.coordinator,
                    self.sessions.owner,
                    self._resumed_client,
                )
            try:
                async with asyncio.timeout(15):
                    outcome = await self._mutation.perform_adoption(
                        service,
                        store,
                        envelope,
                        check_current=check_current,
                    )
                failure = None
            except (LibraryError, LibraryStorageError) as error:
                outcome, failure = None, _mutation_failure(error.code)
            self.check()
            self._mutation._check()
            check_current()
            return encode_adoption(envelope, outcome, failure=failure)
        finally:
            self._busy = False

    def close(self):
        self.sessions._check_loop()
        if not self._closed:
            self._closed = True
            self._adoption = None
            if self._mutation is not None:
                self._mutation.close()
            if self._library is not None:
                self._library.close()
            try:
                self.sessions.release(self.principal)
            finally:
                self.principal.close()

    async def negotiate_adoption(self, service, store, request, check_current):
        """Retain compatibility only for the exact live principal/connection/owners."""
        from .gateway_adoption_negotiation import response
        from .library_adoption_receipts import AdoptionReceiptStore

        self.check()
        if self._busy or self._resumed_client is None:
            raise ApprovalError()
        self._busy, self._adoption = True, None
        try:
            if self._mutation is not None:
                self._mutation.close()
            self._mutation = LibraryMutationSession(
                self.principal,
                self.sessions,
                self.sessions.host.coordinator,
                self.sessions.owner,
                self._resumed_client,
            )
            self._mutation._check()
            check_current()
            payload, status = response(
                request, configured=service is not None and type(store) is AdoptionReceiptStore
            )
            self._mutation._check()
            check_current()
            if status == "supported":
                self._adoption = (service, store)
            return payload
        finally:
            self._busy = False


def _mutation_failure(code):
    if code in {
        "stale_revision",
        "stale_library_snapshot",
        "stale_generation",
        "duplicate_name",
        "duplicate_category",
    }:
        return "conflict"
    if code in {"gateway_unauthorized", "protected_name", "protected_category"}:
        return "denied"
    if code == "operation_expired":
        return "expired"
    if code in {
        "invalid_operation_token",
        "operation_mismatch",
        "invalid_library_mutation",
        "invalid_operation",
    }:
        return "invalid"
    return "unavailable"
