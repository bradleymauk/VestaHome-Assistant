"""Admin-only bounded History reads and explicit first use; never publish/append."""

import asyncio

import probatio
from homeassistant.components import websocket_api

from .domain.history import HistoryError
from .gateway_approvals import ApprovalError
from .gateway_commit_fence import CommitFence
from .library_database import LibraryStorageError
from .library_host import DATA_KEY
from .library_websocket import _RequestLease

COMMAND = "vestahome/history"
LEASE = "vestahome_history_request"
ERRORS = frozenset(
    {
        "invalid_history_request",
        "history_unavailable",
        "history_not_admitted",
        "history_not_configured",
        "stale_history",
        "history_missing",
        "history_already_exists",
        "history_registration_exists",
        "invalid_history_registration",
        "history_store_changed",
        "unsupported_history_schema",
        "invalid_history_store",
        "history_upgrade_required",
        "history_operation_reused",
        "history_original_missing",
        "history_exhausted",
        "library_busy",
        "library_not_ready",
        "library_closed",
        "unauthorized",
    }
)


@websocket_api.websocket_command(
    {probatio.Required("type"): COMMAND, probatio.Optional("payload"): object, str: object}
)
@websocket_api.require_admin
@websocket_api.async_response
async def websocket_history(hass, connection, msg):
    owner, user = hass.data.get(DATA_KEY), connection.user
    if set(msg) != {"id", "type", "payload"} or type(msg.get("payload")) is not str:
        connection.send_error(msg["id"], "invalid_history_request", "Invalid History request.")
        return
    if owner is None or LEASE in connection.subscriptions:
        connection.send_error(msg["id"], "library_busy", "History is unavailable or busy.")
        return
    lease = _RequestLease()
    connection.subscriptions[LEASE] = lease
    result, failure = None, None

    def check():
        if not lease.active or connection.user is not user or user is None or not user.is_admin:
            raise HistoryError("unauthorized")
        if hass.data.get(DATA_KEY) is not owner or owner.service.state in ("closing", "closed"):
            raise HistoryError("library_closed")

    fence = CommitFence(check)

    def claim():
        try:
            fence.claim()
        except ApprovalError:
            raise HistoryError("unauthorized") from None

    try:
        try:
            check()
            result = await owner.service.async_history_request(msg["payload"], before_commit=claim)
        except (HistoryError, LibraryStorageError) as error:
            failure = error.code if error.code in ERRORS else "history_unavailable"
        except asyncio.CancelledError:
            if asyncio.current_task().cancelling():
                raise
            failure = "history_unavailable"
        except Exception:
            failure = "history_unavailable"
        if not lease.active:
            return
        if connection.user is not user or user is None or not user.is_admin:
            connection.send_error(msg["id"], "unauthorized", "Administrator access is required.")
            return
        if hass.data.get(DATA_KEY) is not owner or owner.service.state in ("closing", "closed"):
            failure = "library_closed"
        if failure:
            connection.send_error(
                msg["id"], failure, "History is unavailable. No board was published."
            )
        else:
            connection.send_result(msg["id"], {"payload": result})
    finally:
        fence.retire()
        if connection.subscriptions.get(LEASE) is lease:
            connection.subscriptions.pop(LEASE)
        lease()
