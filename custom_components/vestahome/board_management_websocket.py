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
    read = action in ("read", "read_workspace")
    if action not in (
        "read",
        "read_workspace",
        "save",
        "finish",
        "keep_current",
        "check_address",
    ) or set(msg) != ({"id", "type", "action"} | ({"settings"} if not read else set())):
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
        request = None if read else parse_request(msg["settings"])
        operation = "read" if read else action
        token = NATIVE_ACTOR.set(getattr(user, "id", None))
        try:
            result = await owner.run_management(
                lambda: management.dispatch(operation, request, admission), admission
            )
        finally:
            NATIVE_ACTOR.reset(token)
        admission()
        if action == "read_workspace":
            from .note_playground import STORAGE_KEY

            target = hass.data.get(STORAGE_KEY)
            note = None
            if target is not None:
                try:
                    note = await target.snapshot()
                except OSError, ValueError:
                    # The independent target can be unavailable while Flagship is healthy.
                    pass
            admission()
            if hass.data.get(STORAGE_KEY) is not target:
                raise BoardSettingsError("settings_closed")
            result = {"boards": result, "note": note}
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
