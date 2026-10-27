"""Administrator-only cached reads and explicit atomic board-settings saves."""

import asyncio

import probatio
from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntryState

from .board_settings_host import DATA_KEY, ERRORS, settings_snapshot
from .const import CONF_PLAYGROUND, DOMAIN
from .domain.board_settings import MAX_BOARDS, BoardSettingsError, identity, parse_request

COMMAND = f"{DOMAIN}/board_settings"
LEASE = "vestahome_board_settings_request"


def configured_boards(hass):
    from .board_native import setup_appearance

    entries = hass.config_entries.async_entries(DOMAIN)
    if len(entries) > MAX_BOARDS:
        raise BoardSettingsError("board_settings_limit")
    return [
        {
            "entry_id": identity(entry.entry_id),
            "name": entry.title
            if type(entry.title) is str and len(entry.title) <= 256
            else "Configured board",
            "virtual": entry.data.get(CONF_PLAYGROUND) is True,
            "available": entry.state is ConfigEntryState.LOADED,
            "appearance": setup_appearance(entry),
            **(
                {"special_bit": "Degree"}
                if getattr(entry, "options", {}).get("special_bit") == "Degree"
                else {}
            ),
        }
        for entry in entries
    ]


class _Lease:
    def __init__(self):
        self.active = True

    def __call__(self):
        self.active = False


def _error(connection, message_id, code):
    connection.send_error(
        message_id,
        code if code in ERRORS else "settings_unavailable",
        "Board settings were not confirmed. Reload Settings before saving again.",
    )


@websocket_api.websocket_command({probatio.Required("type"): COMMAND, str: object})
@websocket_api.require_admin
@websocket_api.async_response
async def websocket_board_settings(hass, connection, msg):
    """Fence auth, connection, owner and board membership at write dispatch."""
    action = msg.get("action")
    expected = {"id", "type", "action"} | ({"settings"} if action == "save" else set())
    if action not in ("read", "save") or set(msg) != expected:
        _error(connection, msg["id"], "invalid_board_settings")
        return
    owner = hass.data.get(DATA_KEY)
    if owner is None:
        _error(connection, msg["id"], "settings_unavailable")
        return
    if LEASE in connection.subscriptions:
        _error(connection, msg["id"], "settings_busy")
        return
    lease, user = _Lease(), connection.user
    connection.subscriptions[LEASE] = lease

    def admission():
        if not lease.active or connection.user is not user or user is None or not user.is_admin:
            raise BoardSettingsError("unauthorized")
        if hass.data.get(DATA_KEY) is not owner or owner.closed:
            raise BoardSettingsError("settings_closed")

    try:
        admission()
        boards = configured_boards(hass)
        keys = {row["entry_id"] for row in boards}

        def save_admission():
            admission()
            if {row["entry_id"] for row in configured_boards(hass)} != keys:
                raise BoardSettingsError("board_settings_changed")

        if action == "read":
            state = await owner.read(admission)
        else:
            from .attribution_store import NATIVE_ACTOR

            token = NATIVE_ACTOR.set(getattr(user, "id", None))
            try:
                state = await owner.save(parse_request(msg["settings"]), keys, save_admission)
            finally:
                NATIVE_ACTOR.reset(token)
        admission()
        if lease.active:
            connection.send_result(msg["id"], settings_snapshot(state, configured_boards(hass)))
    except asyncio.CancelledError:
        raise
    except Exception as error:
        if lease.active:
            code = error.code if isinstance(error, BoardSettingsError) else "settings_unavailable"
            if connection.user is not user or user is None or not user.is_admin:
                code = "unauthorized"
            _error(connection, msg["id"], code)
    finally:
        if connection.subscriptions.get(LEASE) is lease:
            connection.subscriptions.pop(LEASE)
        lease()
