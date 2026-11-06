"""Normal HA administrator's initial virtual room choice; no device I/O."""

import asyncio

import probatio
from homeassistant.components import websocket_api

from .board_settings_host import DATA_KEY
from .board_settings_websocket import LEASE, _error, _Lease
from .const import DOMAIN
from .domain.board_settings import BoardSettingsError, parse_request
from .playground_room_setup import assign, read


@websocket_api.websocket_command(
    {probatio.Required("type"): f"{DOMAIN}/playground_room_setup", str: object}
)
@websocket_api.require_admin
@websocket_api.async_response
async def websocket_playground_room_setup(hass, connection, msg):
    action = msg.get("action")
    if action not in ("read", "assign") or set(msg) != (
        {"id", "type", "action"} | ({"settings"} if action == "assign" else set())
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
        from .attribution_store import NATIVE_ACTOR

        admission()
        request = parse_request(msg["settings"]) if action == "assign" else None
        actor = NATIVE_ACTOR.set(getattr(user, "id", None))
        try:
            result = await owner.run_management(
                lambda: (
                    assign(hass, management, request, admission)
                    if action == "assign"
                    else read(hass, management, admission)
                ),
                admission,
            )
        finally:
            NATIVE_ACTOR.reset(actor)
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
