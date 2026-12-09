"""Admin-only Library commands, independent of board entries and provider I/O."""

import asyncio

import probatio
from homeassistant.components import websocket_api

from .const import DOMAIN
from .domain.library import LibraryError
from .library_database import LibraryStorageError
from .library_host import DATA_KEY
from .library_read_timing import log_browser_bulk_timing

COMMAND = f"{DOMAIN}/library"
_LEASE = "vestahome_library_request"
_ERRORS = frozenset(
    {
        "unauthorized",
        "connected_unauthorized",
        "connected_policy_changed",
        "connected_confirmation_required",
        "unsupported_connected_library",
        "invalid_library_request",
        "invalid_operation",
        "operation_too_large",
        "invalid_identity",
        "invalid_message",
        "invalid_library_name",
        "duplicate_name",
        "duplicate_category",
        "stale_revision",
        "stale_generation",
        "stale_page",
        "invalid_page",
        "invalid_page_cursor",
        "invalid_operation_token",
        "operation_expired",
        "operation_mismatch",
        "protected_category",
        "protected_name",
        "category_not_empty",
        "invalid_disposition",
        "invalid_order",
        "invalid_recovery_selection",
        "invalid_deleted_selection",
        "invalid_saved_selection",
        "item_missing",
        "item_gone",
        "category_missing",
        "catalog_confirmation_required",
        "catalog_reconciliation_required",
        "stale_catalog_review",
        "invalid_catalog_review",
        "original_missing",
        "original_gone",
        "invalid_lifecycle",
        "library_busy",
        "library_not_ready",
        "library_closed",
        "library_store_missing",
        "library_upgrade_failed",
        "invalid_library_store",
        "unsupported_library_schema",
        "library_unavailable",
        "library_shutdown_incomplete",
    }
)


class _RequestLease:
    """Connection-close notification without cancelling an admitted SQL worker."""

    def __init__(self):
        self.active = True

    def __call__(self):
        self.active = False


class _RequestGroup:
    """Bound native socket multiplexing; SQL scheduling belongs to LibraryService."""

    def __init__(self):
        self.active = True
        self.leases = set()

    def reserve(self):
        if not self.active or len(self.leases) >= 4:
            return None
        lease = _RequestLease()
        self.leases.add(lease)
        return lease

    def __call__(self):
        self.active = False
        for lease in self.leases:
            lease()


def _code(value):
    if value == "stale_rotation_cursor":
        return "stale_page"
    return value if type(value) is str and value in _ERRORS else "library_unavailable"


def _error(connection, message_id, code):
    connection.send_error(
        message_id,
        _code(code),
        "Library operation not confirmed. Reconcile the original operation before retrying.",
    )


@websocket_api.websocket_command(
    {
        probatio.Required("type"): COMMAND,
        probatio.Optional("action"): object,
        probatio.Optional("payload"): object,
        # Unknown outer fields are rejected below with a constant error. Letting HA's
        # schema humanizer process them can interpolate private submitted values.
        str: object,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def websocket_library(hass, connection, msg):
    """Read/status/retry or one receipted action; never infer a board or retry."""
    if len(msg) > 4 or set(msg) - {"id", "type", "action", "payload"}:
        _error(connection, msg["id"], "invalid_library_request")
        return
    action = msg.get("action")
    if action == "bulk_timing":
        if log_browser_bulk_timing(msg.get("payload")):
            connection.send_result(msg["id"], {})
        else:
            _error(connection, msg["id"], "invalid_library_request")
        return
    if action not in ("status", "retry", "request", "storage_diagnostics") or (
        action != "request" and "payload" in msg
    ):
        _error(connection, msg["id"], "invalid_library_request")
        return
    owner = hass.data.get(DATA_KEY)
    if owner is None:
        _error(connection, msg["id"], "library_not_ready")
        return
    if action == "status":
        from .frontend_targets import shared_execution_required

        connected = (
            getattr(owner, "connected_required", False)
            or getattr(owner, "connected_library", None) is not None
        )
        connection.send_result(
            msg["id"],
            {
                "state": owner.service.state,
                "error": _code(owner.error) if owner.error else None,
                "catalog": owner.service.catalog_supported,
                **({"connected": True} if connected else {}),
                **(
                    {"shared_execution": False}
                    if connected and not shared_execution_required(owner)
                    else {}
                ),
            },
        )
        return
    group = connection.subscriptions.get(_LEASE)
    if group is None:
        group = _RequestGroup()
        connection.subscriptions[_LEASE] = group
    lease = group.reserve() if type(group) is _RequestGroup else None
    if lease is None:
        _error(connection, msg["id"], "library_busy")
        return
    user = connection.user
    result, failure = None, None
    try:
        try:
            if action == "retry":
                if (
                    not getattr(owner, "connected_required", False)
                    or getattr(owner, "connected_library", None) is not None
                ):
                    await owner.async_start()
                result = {
                    "state": owner.service.state,
                    "error": _code(owner.error) if owner.error else None,
                    "catalog": owner.service.catalog_supported,
                    **(
                        {"connected": True}
                        if getattr(owner, "connected_required", False)
                        or getattr(owner, "connected_library", None) is not None
                        else {}
                    ),
                }
            elif action == "storage_diagnostics":
                result = await owner.service.async_storage_diagnostics()
            else:
                if getattr(owner, "connected_library", None) is not None:
                    from .connected_library_browser import request as connected_request

                    payload = await connected_request(
                        hass, connection, owner, msg.get("payload"), lease
                    )
                elif getattr(owner, "connected_required", False):
                    raise LibraryError("connected_unauthorized")
                else:
                    from .publication_author import ASSISTANT_ACTOR

                    payload = await owner.service.async_request(
                        msg.get("payload"), actor=ASSISTANT_ACTOR
                    )
                result = {"payload": payload}
        except (LibraryError, LibraryStorageError) as error:
            failure = _code(error.code)
        except asyncio.CancelledError:
            if asyncio.current_task().cancelling():
                raise
            failure = "library_unavailable"
        except Exception:
            failure = "library_unavailable"
        # HA's closed-connection fallback debug-logs the attempted response. Never
        # hand it a private item/result after disconnect, even if COMMIT succeeded.
        if not lease.active:
            return
        if connection.user is not user or user is None or not user.is_admin:
            connection.send_error(msg["id"], "unauthorized", "Administrator access is required.")
            return
        if hass.data.get(DATA_KEY) is not owner or owner.service.state in ("closing", "closed"):
            failure = "library_closed"
        if failure is not None:
            _error(connection, msg["id"], failure)
        else:
            connection.send_result(msg["id"], result)
    finally:
        group.leases.discard(lease)
        if not group.leases and connection.subscriptions.get(_LEASE) is group:
            connection.subscriptions.pop(_LEASE)
        lease()
