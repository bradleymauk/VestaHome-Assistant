"""Admin-only starter parameters and lifecycle; no source editor or device I/O."""

import asyncio

import probatio
from homeassistant.components import websocket_api

from .connected_mixed_recovery import templates_request
from .domain.library import LibraryError
from .library_database import LibraryStorageError
from .library_host import DATA_KEY
from .library_websocket import _RequestLease

COMMAND = "vestahome/templates"
LEASE = "vestahome_templates_request"
ERRORS = frozenset(
    {
        "invalid_template_request",
        "invalid_template_parameters",
        "template_missing",
        "templates_unavailable",
        "stale_templates",
        "template_store_changed",
        "template_operation_reused",
        "template_confirmation_required",
        "text_overflow",
        "invalid_library_request",
        "library_busy",
        "library_not_ready",
        "library_closed",
        "invalid_mixed_recovery",
        "mixed_recovery_confirmation_required",
        "mixed_recovery_not_ready",
        "mixed_recovery_unavailable",
        "unsafe_mixed_recovery_journal",
        "invalid_identity",
        "invalid_operation",
        "operation_too_large",
        "invalid_operation_token",
        "operation_mismatch",
        "operation_expired",
        "stale_generation",
        "stale_revision",
        "connected_unauthorized",
        "connected_policy_changed",
        "connected_confirmation_required",
        "invalid_lifecycle",
        "invalid_recovery_selection",
        "invalid_deleted_selection",
        "item_missing",
        "item_gone",
        "original_missing",
        "original_gone",
        "category_missing",
        "invalid_library_store",
        "unsupported_library_schema",
        "library_unavailable",
    }
)


@websocket_api.websocket_command(
    {probatio.Required("type"): COMMAND, probatio.Optional("payload"): object, str: object}
)
@websocket_api.require_admin
@websocket_api.async_response
async def websocket_templates(hass, connection, msg):
    owner, user = hass.data.get(DATA_KEY), connection.user
    if set(msg) != {"id", "type", "payload"} or type(msg.get("payload")) is not str:
        connection.send_error(msg["id"], "invalid_template_request", "Invalid Templates request.")
        return
    if owner is None or LEASE in connection.subscriptions:
        connection.send_error(msg["id"], "library_busy", "Templates is unavailable or busy.")
        return
    lease = _RequestLease()
    connection.subscriptions[LEASE] = lease
    try:
        result, failure = None, None
        try:
            result = await templates_request(hass, connection, owner, lease, msg["payload"])
        except (LibraryError, LibraryStorageError) as error:
            failure = error.code if error.code in ERRORS else "templates_unavailable"
        except asyncio.CancelledError:
            if asyncio.current_task().cancelling():
                raise
            failure = "templates_unavailable"
        except Exception:
            failure = "templates_unavailable"
        if not lease.active:
            return
        if connection.user is not user or user is None or not user.is_admin:
            connection.send_error(msg["id"], "unauthorized", "Administrator access is required.")
            return
        if hass.data.get(DATA_KEY) is not owner or owner.service.state in ("closing", "closed"):
            failure = "library_closed"
        if failure:
            connection.send_error(
                msg["id"], failure, "Templates is unavailable. Nothing published."
            )
        else:
            connection.send_result(msg["id"], {"payload": result})
    finally:
        if connection.subscriptions.get(LEASE) is lease:
            connection.subscriptions.pop(LEASE)
        lease()
