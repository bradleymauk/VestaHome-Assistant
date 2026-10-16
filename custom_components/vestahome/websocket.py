"""Authenticated explicit sends without service events or recorded message state."""

import asyncio

import probatio
from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntryState

from .const import DOMAIN
from .domain.message import LogicalMessage, MessageFormatError
from .errors import LocalApiError

SEND_COMMAND = f"{DOMAIN}/send"
_OPTIONS = ("strategy", "step_interval_ms", "step_size")
_FIELDS = {"id", "type", "entry_id", "message", *_OPTIONS}


@websocket_api.websocket_command(
    {
        probatio.Required("type"): SEND_COMMAND,
        # Admission below provides payload-free errors instead of schema error
        # descriptions that may interpolate private submitted message values.
        probatio.Optional("entry_id"): object,
        probatio.Optional("message"): object,
        probatio.Optional("strategy"): object,
        probatio.Optional("step_interval_ms"): object,
        probatio.Optional("step_size"): object,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def websocket_send(hass, connection, msg):
    """Send one immutable logical snapshot to one loaded entry, never retry."""
    entry_id = msg.get("entry_id")
    if set(msg) - _FIELDS or type(entry_id) is not str or not 1 <= len(entry_id) <= 128:
        connection.send_error(msg["id"], "invalid_request", "Invalid board send request.")
        return
    try:
        message = LogicalMessage.from_json(msg.get("message"))
    except MessageFormatError:
        connection.send_error(msg["id"], "invalid_message", "A complete logical board is required.")
        return
    entry = hass.config_entries.async_get_entry(entry_id)
    coordinator = getattr(entry, "runtime_data", None)
    if (
        entry is None
        or entry.domain != DOMAIN
        or entry.state is not ConfigEntryState.LOADED
        or coordinator is None
        or coordinator.closed
    ):
        connection.send_error(msg["id"], "board_unavailable", "The selected board is not loaded.")
        return
    options = {key: msg[key] for key in _OPTIONS if key in msg}
    try:
        await coordinator.async_publish(message, **options)
    except LocalApiError as error:
        connection.send_error(
            msg["id"], error.code, "Board send was not confirmed. Do not retry automatically."
        )
        return
    except asyncio.CancelledError:
        # Unload cancels the coordinator's child operation, not necessarily this
        # responder. Preserve actual responder cancellation; otherwise report the
        # conservative outcome without claiming cancellation prevented delivery.
        if asyncio.current_task().cancelling():
            raise
        connection.send_error(
            msg["id"], str(coordinator.publish_status), "Board send was interrupted."
        )
        return
    except Exception:
        # Never hand private exception text/locals to HA's generic WS logger.
        connection.send_error(
            msg["id"], "send_failed", "Board send failed. Delivery may be uncertain."
        )
        return
    if (
        hass.config_entries.async_get_entry(entry_id) is not entry
        or getattr(entry, "runtime_data", None) is not coordinator
        or coordinator.closed
        or entry.state is not ConfigEntryState.LOADED
    ):
        connection.send_error(
            msg["id"], "delivery_uncertain", "Board connection changed during send."
        )
        return
    connection.send_result(msg["id"], {"publish_status": "acknowledged"})
