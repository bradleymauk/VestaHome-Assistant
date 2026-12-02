"""Retained dedicated-client adapter; no provider construction or automatic replay."""

import asyncio
import json
import logging
from dataclasses import replace

from .connected_library_authority import ServerActor
from .connected_library_wire import is_request as is_connected_library_request
from .connected_library_wire import is_rotation_preview_request
from .gateway_adoption_negotiation import read_request as read_adoption_negotiation
from .gateway_approvals import ApprovalError
from .gateway_board_provisioning import request as read_credential_request
from .gateway_client_connection import GatewayClientConnection
from .gateway_client_frame import read_resume
from .gateway_exchange import MAX_BYTES, read_document, read_pairing_review_recovery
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
from .gateway_sessions import ResumeAuthorizationRejected, ResumeRejected, _encode
from .gateway_shared_settings import request as read_settings_request
from .library_host import DATA_KEY as LIBRARY_KEY
from .library_host import LibraryHost

COMMAND = "vestahome/gateway/client"
_CLIENT_KEY = "vestahome_gateway_client"
_LOGGER = logging.getLogger(__name__)


class _ComputerApprovalRequired(ApprovalError):
    """The current saved computer is known, but its access is disabled."""


class _Client:
    def __init__(self, manager, connection):
        self.manager, self.connection = manager, connection
        self.client = None
        self.active, self.busy, self.preview_busy = True, False, False
        self.closed = asyncio.Event()
        self.loop = asyncio.get_running_loop()
        manager.clients.add(self)

    def __call__(self):
        # HA traverses subscriptions during disconnect; retire now, remove later.
        self.active = False
        self.closed.set()
        self.loop.call_soon(self.close)

    def close(self):
        if asyncio.get_running_loop() is not self.loop:
            raise ApprovalError()
        self.active = False
        self.closed.set()
        if self.connection.subscriptions.get(_CLIENT_KEY) is self:
            self.connection.subscriptions.pop(_CLIENT_KEY)
        if self.client is not None:
            self.client.close()
        self.manager.clients.discard(self)


def _require_computer_access(manager, client, frame):
    from .computer_policy import allows

    snapshot = manager.computers.snapshot
    principal = client.principal
    if allows(snapshot, principal.token_id, principal.user_id):
        return
    lease = manager.host.coordinator.capture_read(manager.owner)
    row = snapshot["computers"].get(frame.client) if snapshot is not None else None
    if row is None:
        raise ResumeRejected("computer_record_missing")
    if snapshot["restore_pending"]:
        raise ResumeRejected("computer_restore_pending")
    if row["approved"] is not False:
        raise ResumeRejected("computer_access_not_verified")
    if (row["user"], row["token"]) != (principal.user_id, principal.token_id):
        raise ResumeRejected("computer_principal_mismatch")
    if (frame.coordinator, frame.history, frame.identity_revision) != (
        lease.identity.coordinator,
        lease.identity.history,
        str(lease.identity.revision),
    ):
        raise ResumeRejected("installation_context_mismatch")
    raise _ComputerApprovalRequired()


async def _wait_for_computer_approval(manager, client, frame, closed):
    from .computer_policy import allows

    computers = manager.computers
    changes = getattr(getattr(computers, "library", None), "refresh_changes", None)
    if changes is None or closed is None:
        raise ApprovalError()
    principal = client.principal
    lease = manager.host.coordinator.capture_read(manager.owner)
    if (frame.coordinator, frame.history, frame.identity_revision) != (
        lease.identity.coordinator,
        lease.identity.history,
        str(lease.identity.revision),
    ):
        raise ApprovalError()
    wake = asyncio.Event()

    def changed(scopes):
        if scopes is None or "computers" in scopes:
            wake.set()

    class RetireWatch:
        def retire(self):
            wake.set()

    remove = changes.add(changed)
    unwatch = None
    try:
        unwatch = principal.watch_commit(RetireWatch())
        async with asyncio.TaskGroup() as tasks:

            async def wake_on_close():
                await closed.wait()
                wake.set()

            closing = tasks.create_task(wake_on_close())
            try:
                while True:
                    if closed.is_set() or changes.closed:
                        raise ApprovalError()
                    client.check()
                    lease.check()
                    snapshot = computers.snapshot
                    row = snapshot["computers"].get(frame.client) if snapshot is not None else None
                    if (
                        row is None
                        or snapshot["restore_pending"]
                        or (row["user"], row["token"]) != (principal.user_id, principal.token_id)
                    ):
                        raise ApprovalError()
                    if row["approved"] and allows(snapshot, principal.token_id, principal.user_id):
                        return b'{"kind":"approval-ready"}'
                    await wake.wait()
                    wake.clear()
            finally:
                closing.cancel()
    finally:
        if unwatch is not None:
            unwatch()
        remove()


async def _dispatch(manager, client, payload, library=None, check_current=None, closed=None):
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
    recovery = (
        read_pairing_review_recovery(payload)
        if b"recover-pair-review" in payload or b"recover-unpair-review" in payload
        else None
    )
    if recovery is not None:
        original, submission = recovery
        if submission.request.operation == "pair":
            await manager.recover_pair_review(client, original, submission)
        else:
            await manager.recover_unpair_review(client, original, submission)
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
    submission = read_document(payload)
    if submission is not None and submission.kind == "mutation-request":
        if submission.request.operation == "unpair":
            await manager.recover_unpair_review(client, payload, submission)
        else:
            identity = manager.stage(client, payload)
            if manager.computers is not None and not await manager.computers.approve_guided(
                manager, identity, payload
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
    if frame is not None and frame.kind == "approval-watch":
        return await _wait_for_computer_approval(manager, client, frame, closed)
    if frame is not None and frame.kind == "resume-request":
        if manager.computers is not None:
            _require_computer_access(manager, client, frame)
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
    if query is not None and query.kind in ("reconcile-request", "reconcile-watch"):
        if query.kind == "reconcile-watch":
            if closed is None:
                raise ApprovalError()
            await manager.wait_for_unpair(client, query, closed)
            query = replace(query, kind="reconcile-request")
            result = await client.sessions.reconcile_request(client.principal, query)
        else:
            result = await client.dispatch(payload)
        response = receipt_document(result)
        if (
            response is not None
            and response.status == "unknown"
            and manager.unpair_store is not None
            and await manager.unpair_store.async_is_denied(query, client.principal)
        ):
            client.check()
            value = json.loads(result)
            value["status"] = "denied"
            return _encode(value, receipt_document)
        return result
    raise ApprovalError()


async def async_client(hass, connection, message, *, bind):
    """One live principal, one primary exchange and one optional Rotation preview."""
    request_id = message.get("id")
    if type(request_id) is not int or not 1 <= request_id <= 2147483647:
        return

    def error(code, *, resume_reason=None):
        frame = read_resume(payload) if type(payload) is bytes else None
        if frame is not None and frame.kind == "resume-request":
            _LOGGER.warning("Saved Resume rejected: %s", resume_reason or code)
        connection.send_error(request_id, code, "Gateway client exchange was not confirmed.")

    payload = message.get("payload")
    rotation_preview = message.get("rotation_preview") is True
    fields = {"id", "type", "payload"}
    if rotation_preview:
        fields.add("rotation_preview")
    if (
        set(message) != fields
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
    if rotation_preview and not is_rotation_preview_request(payload):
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
    preview_client = None
    if rotation_preview:
        if holder is None or holder.client is None or holder.client._resumed_client is None:
            error("denied")
            return
        preview_client = holder.client._resumed_client
    if holder is not None:
        if holder.client is None or (holder.preview_busy if rotation_preview else holder.busy):
            error("busy")
            return
    acquired = False
    failure_phase = "admission"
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
        elif preview_client is not None:
            holder.preview_busy = acquired = True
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
            if preview_client is not None and holder.client._resumed_client != preview_client:
                raise ApprovalError()
            if (
                adoption_frame
                and type(library) is LibraryHost
                and library.adoption_receipts is not negotiated_store
            ):
                raise ApprovalError()

        check()
        failure_phase = "dispatch"
        result = await _dispatch(manager, holder.client, payload, library, check, holder.closed)
        failure_phase = "delivery"
        check()
        connection.send_result(request_id, result.decode("utf-8", errors="strict"))
    except asyncio.CancelledError:
        if holder is not None:
            holder.close()
        raise
    except Exception as failure:
        from .gateway_request_diagnostics import failure as trace_failure

        trace_failure(payload, failure, failure_phase)
        if holder is not None and holder.active and current(manager.owner):
            if isinstance(failure, _ComputerApprovalRequired):
                error("computer_approval_required")
            else:
                reason = (
                    failure.reason
                    if isinstance(failure, (ResumeRejected, ResumeAuthorizationRejected))
                    else "client_verification_failed"
                )
                error("unconfirmed", resume_reason=reason)
        if holder is not None:
            holder.close()
    finally:
        if holder is not None:
            if acquired and preview_client is not None:
                holder.preview_busy = False
            elif acquired:
                holder.busy = False
            if holder.client is None or not holder.active or not current(manager.owner):
                holder.close()
