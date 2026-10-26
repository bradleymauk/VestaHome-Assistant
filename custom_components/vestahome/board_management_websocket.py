"""Admin-only full board editor; same settings admission and shutdown owner."""

import asyncio

import probatio
from homeassistant.components import websocket_api

from .board_settings_host import DATA_KEY
from .board_settings_websocket import LEASE, _error, _Lease
from .const import DOMAIN
from .domain.board_settings import BoardSettingsError, parse_request


@websocket_api.websocket_command(
    {probatio.Required("type"): f"{DOMAIN}/board_management", str: object}
)
@websocket_api.require_admin
@websocket_api.async_response
async def websocket_board_management(hass, connection, msg):
    action = msg.get("action")
    if action not in ("read", "save", "finish", "keep_current") or set(msg) != (
        {"id", "type", "action"} | ({"settings"} if action != "read" else set())
    ):
        _error(connection, msg["id"], "invalid_board_settings")
        return
    owner = hass.data.get(DATA_KEY)
    if owner is None or owner.management is None:
        _error(connection, msg["id"], "settings_unavailable")
        return
    if LEASE in connection.subscriptions:
        _error(connection, msg["id"], "settings_busy")
        return
    lease, user, management = _Lease(), connection.user, owner.management
    connection.subscriptions[LEASE] = lease

    def admission():
        if not lease.active or connection.user is not user or user is None or not user.is_admin:
            raise BoardSettingsError("unauthorized")
        if (
            hass.data.get(DATA_KEY) is not owner
            or owner.closed
            or owner.management is not management
        ):
            raise BoardSettingsError("settings_closed")

    try:
        admission()
        request = None if action == "read" else parse_request(msg["settings"])
        result = await owner.run_management(
            lambda: management.dispatch(action, request, admission), admission
        )
        if action == "save":
            from .action_attribution import record_board_edit
            from .library_host import DATA_KEY as LIBRARY_KEY

            await record_board_edit(hass.data.get(LIBRARY_KEY), user, request, result)
        admission()
        connection.send_result(msg["id"], result)
    except asyncio.CancelledError:
        raise
    except Exception as error:
        if lease.active:
            _error(
                connection,
                msg["id"],
                error.code if isinstance(error, BoardSettingsError) else "settings_unavailable",
            )
    finally:
        if connection.subscriptions.get(LEASE) is lease:
            connection.subscriptions.pop(LEASE)
        lease()
