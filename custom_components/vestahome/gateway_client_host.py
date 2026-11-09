"""Retained dedicated-client adapter; no provider construction or automatic replay."""

import asyncio
import json

from .connected_library_authority import ServerActor
from .connected_library_wire import is_request as is_connected_library_request
from .gateway_adoption_negotiation import read_request as read_adoption_negotiation
from .gateway_approvals import ApprovalError
from .gateway_board_provisioning import request as read_credential_request
from .gateway_client_connection import GatewayClientConnection
from .gateway_client_frame import read_resume
from .gateway_exchange import MAX_BYTES, read_document, read_unpair_review_recovery
from .gateway_identity import CoordinatorIdentity
from .gateway_ledger import _document
from .gateway_library_adoption_wire import read_request as read_adoption_request
from .gateway_library_mutation_wire import read_request as read_mutation_request
from .gateway_library_request import read_request as read_library_request
from .gateway_management import GatewayManagement
from .gateway_management_host import STATE_KEY
from .gateway_pairing_context import client_context
from .gateway_pairing_context import read_request as read_context_request
from .gateway_reconciliation import read_document as receipt_document
from .gateway_sessions import _encode
from .gateway_shared_settings import request as read_settings_request
from .library_host import DATA_KEY as LIBRARY_KEY
from .library_host import LibraryHost

COMMAND = "vestahome/gateway/client"
_CLIENT_KEY = "vestahome_gateway_client"


class _Client:
    def __init__(self, manager, connection):
        self.manager, self.connection = manager, connection
        self.client = None
        self.active, self.busy = True, False
        self.loop = asyncio.get_running_loop()
        manager.clients.add(self)

    def __call__(self):
        # HA traverses subscriptions during disconnect; retire now, remove later.
        self.active = False
        self.loop.call_soon(self.close)

    def close(self):
        if asyncio.get_running_loop() is not self.loop:
            raise ApprovalError()
        self.active = False
        if self.connection.subscriptions.get(_CLIENT_KEY) is self:
            self.connection.subscriptions.pop(_CLIENT_KEY)
        if self.client is not None:
            self.client.close()
        self.manager.clients.discard(self)


async def _dispatch(manager, client, payload, library=None, check_current=None):
    from .gateway_execution_policy import request as policy_request
    from .gateway_execution_policy import response as policy_response

    if is_connected_library_request(payload):
        if (
            type(library) is not LibraryHost
            or library.connected_library is None
            or check_current is None
        ):
            raise ApprovalError()
        grant = client.sessions.admit(client.principal, client._resumed_client, "content")

        def connected_current():
            client.check()
            grant.check()
            check_current()

        connected_current()
        actor = ServerActor(
            client._resumed_client, client.principal.user_id, client.principal.token_id
        )
        result = await library.connected_library.request(
            actor, payload.decode("utf-8"), connected_current
        )
        connected_current()
        return result.encode("utf-8")

    credential = read_credential_request(payload)
    if credential is not None:
        if (
            type(library) is not LibraryHost
            or library.board_provisioning is None
            or check_current is None
        ):
            raise ApprovalError()
        participant = library.board_provisioning

        def credential_current():
            check_current()
            if library.board_provisioning is not participant:
                raise ApprovalError()

        effective = participant
        if library.connected_library is not None:
            from .connected_settings_policy import ConnectedCredentialGateway

            effective = ConnectedCredentialGateway(participant, library.connected_library)
        return await client.exchange_shared_settings(effective, credential, credential_current)

    settings = read_settings_request(payload)
    if settings is not None:
        if (
            type(library) is not LibraryHost
            or library.shared_settings is None
            or check_current is None
        ):
            raise ApprovalError()
        participant = library.shared_settings

        def settings_current():
            check_current()
            if library.shared_settings is not participant:
                raise ApprovalError()

        effective = participant
        if library.connected_library is not None:
            from .connected_settings_policy import ConnectedSettingsGateway

            effective = ConnectedSettingsGateway(participant, library.connected_library)
        return await client.exchange_shared_settings(effective, settings, settings_current)

    execution = policy_request(payload)
    if execution is not None:
        return policy_response(manager, client, execution)
    context_request = read_context_request(payload)
    if context_request is not None:
        return await client_context(manager, client.principal, context_request)
    mutation = read_mutation_request(payload)
    negotiation = read_adoption_negotiation(payload)
    if negotiation is not None:
        if check_current is None:
            raise ApprovalError()
        configured = type(library) is LibraryHost
        return await client.negotiate_adoption(
            library.service if configured else None,
            library.adoption_receipts if configured else None,
            negotiation,
            check_current,
        )
    adoption = read_adoption_request(payload)
    if adoption is not None:
        if (
            type(library) is not LibraryHost
            or library.adoption_receipts is None
            or check_current is None
        ):
            raise ApprovalError()
        return await client.adopt_library_portable(
            library.service, library.adoption_receipts, adoption, check_current
        )
    if mutation is not None:
        if type(library) is not LibraryHost or check_current is None:
            raise ApprovalError()
        return await client.mutate_library_portable(library.service, mutation, check_current)
    read = read_library_request(payload)
    if read is not None:
        if type(library) is not LibraryHost:
            raise ApprovalError()
        return await client.read_library_page(library.service, read)
    recovery = read_unpair_review_recovery(payload) if b"recover-unpair-review" in payload else None
    if recovery is not None:
        original, submission = recovery
        await manager.recover_unpair_review(client, original, submission)
        return _encode(
            {
                "version": 1,
                "kind": "failure",
                "client": submission.client,
                "challenge": submission.challenge,
                "operation": "unpair",
                "operationId": submission.operation_id,
                "code": "uncertain",
            },
            read_document,
        )
    submission = read_document(payload)
    if submission is not None and submission.kind == "mutation-request":
        if submission.request.operation == "unpair":
            await manager.recover_unpair_review(client, payload, submission)
        else:
            identity = manager.stage(client, payload)
            if manager.computers is not None and not await manager.computers.approve_guided(
                manager, identity
            ):
                await manager.computers.auto_approve(manager, identity)
        # Admission is not approval or proof of rollback. The durable original
        # outcome is obtained only by explicit authorized receipt lookup later.
        return _encode(
            {
                "version": 1,
                "kind": "failure",
                "client": submission.client,
                "challenge": submission.challenge,
                "operation": submission.request.operation,
                "operationId": submission.operation_id,
                "code": "uncertain",
            },
            read_document,
        )
    frame = read_resume(payload)
    if frame is not None and frame.kind == "resume-request":
        if manager.computers is not None:
            from .computer_policy import allows

            if not allows(
                manager.computers.snapshot, client.principal.token_id, client.principal.user_id
            ):
                raise ApprovalError()
        lease = manager.host.coordinator.capture_read(manager.owner)
        # The request asserts saved context, not a new trusted origin or identity.
        # Exact comparison in sessions.resume denies any changed incarnation.
        identity = CoordinatorIdentity(
            lease.identity.origin, frame.coordinator, frame.history, int(frame.identity_revision)
        )
        result = await client.dispatch(
            json.dumps(_document(frame.message)).encode("utf-8"),
            reviewed_identity=identity,
        )
        lease.check()
        return _encode(
            {
                "version": 1,
                "kind": "resume-result",
                "client": frame.client,
                "challenge": frame.challenge,
                "coordinator": frame.coordinator,
                "history": frame.history,
                "identityRevision": frame.identity_revision,
                "result": json.loads(result),
            },
            read_resume,
        )
    # Bare Resume has no history binding and is deliberately not a wire command.
    if submission is not None and submission.kind == "describe-request":
        return await client.dispatch(payload)
    query = receipt_document(payload)
    if query is not None and query.kind == "reconcile-request":
        return await client.dispatch(payload)
    raise ApprovalError()


async def async_client(hass, connection, message, *, bind):
    """Exact opaque string carrier; one live principal and serialized owner per socket."""
    request_id = message.get("id")
    if type(request_id) is not int or not 1 <= request_id <= 2147483647:
        return

    def error(code):
        connection.send_error(request_id, code, "Gateway client exchange was not confirmed.")

    payload = message.get("payload")
    if (
        set(message) != {"id", "type", "payload"}
        or message.get("type") != COMMAND
        or type(payload) is not str
        or len(payload) > MAX_BYTES
    ):
        error("invalid_format")
        return
    try:
        payload = payload.encode("utf-8", errors="strict")
    except UnicodeError:
        error("invalid_format")
        return
    if len(payload) > MAX_BYTES:
        error("invalid_format")
        return
    manager = hass.data.get(STATE_KEY)
    if type(manager) is not GatewayManagement or manager.closed or hass.is_stopping is not False:
        error("unavailable")
        return

    def current(owner):
        return (
            owner is manager.owner
            and hass.data.get(STATE_KEY) is manager
            and not manager.closed
            and hass.is_stopping is False
        )

    holder = connection.subscriptions.get(_CLIENT_KEY)
    library = (
        hass.data.get(LIBRARY_KEY)
        if (
            read_library_request(payload) is not None
            or read_mutation_request(payload) is not None
            or read_adoption_request(payload) is not None
            or read_adoption_negotiation(payload) is not None
            or read_settings_request(payload) is not None
            or read_credential_request(payload) is not None
            or is_connected_library_request(payload)
        )
        else None
    )
    negotiated_store = library.adoption_receipts if type(library) is LibraryHost else None
    adoption_frame = (
        read_adoption_request(payload) is not None or read_adoption_negotiation(payload) is not None
    )
    if holder is not None and (type(holder) is not _Client or holder.manager is not manager):
        if type(holder) is not _Client:
            error("denied")
            return
        holder.close()
        holder = None
    if holder is not None and (holder.busy or holder.client is None):
        error("busy")
        return
    acquired = False
    try:
        if holder is None:
            if len(manager.clients) >= 8:
                error("busy")
                return
            holder = _Client(manager, connection)
            connection.subscriptions[_CLIENT_KEY] = holder
            holder.busy = acquired = True
            holder.client = await GatewayClientConnection.open(
                hass, connection, manager.sessions, current, bind=bind
            )
        else:
            holder.busy = acquired = True

        def check():
            if not holder.active or not current(manager.owner):
                raise ApprovalError()
            if library is not None and (
                hass.data.get(LIBRARY_KEY) is not library
                or type(library) is not LibraryHost
                or library.service.state != "ready"
            ):
                raise ApprovalError()
            holder.client.check()
            if (
                adoption_frame
                and type(library) is LibraryHost
                and library.adoption_receipts is not negotiated_store
            ):
                raise ApprovalError()

        check()
        result = await _dispatch(manager, holder.client, payload, library, check)
        check()
        connection.send_result(request_id, result.decode("utf-8", errors="strict"))
    except asyncio.CancelledError:
        if holder is not None:
            holder.close()
        raise
    except Exception:
        if holder is not None and holder.active and current(manager.owner):
            error("unconfirmed")
        if holder is not None:
            holder.close()
    finally:
        if holder is not None:
            if acquired:
                holder.busy = False
            if holder.client is None or not holder.active or not current(manager.owner):
                holder.close()
