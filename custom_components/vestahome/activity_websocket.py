"""Administrator-only native-entry preferences with exact optimistic baselines."""

import probatio
from homeassistant.components import websocket_api

from .activity import DEFAULTS, OPTION, baseline, preferences


def snapshot(hass):
    entries = hass.config_entries.async_entries("vestahome")
    if len(entries) > 256:
        raise ValueError("Board limit.")
    return {
        "version": 1,
        "defaults": dict(DEFAULTS),
        "boards": [
            dict(entry_id=entry.entry_id, baseline=baseline(entry), preferences=preferences(entry))
            for entry in entries
        ],
    }


@websocket_api.websocket_command(
    {probatio.Required("type"): "vestahome/activity_settings", str: object}
)
@websocket_api.require_admin
@websocket_api.async_response
async def websocket_activity_settings(hass, connection, msg):
    user = connection.user

    def admitted():
        if user is None or connection.user is not user or not user.is_admin:
            raise ValueError("Unauthorized.")

    try:
        admitted()
        fields = {"id", "type", "action"}
        if msg.get("action") == "save":
            fields |= {"boards"}
        if set(msg) != fields or msg.get("action") not in {"read", "save"}:
            raise ValueError("Invalid request.")
        if msg["action"] == "save":
            boards = msg["boards"]
            if type(boards) is not list or not 1 <= len(boards) <= 256:
                raise ValueError("Invalid preferences.")
            captured = []
            seen = set()
            for board in boards:
                if type(board) is not dict or set(board) != {"entry_id", "baseline", "preferences"}:
                    raise ValueError("Invalid board.")
                values = board["preferences"]
                if (
                    type(values) is not dict
                    or set(values) != set(DEFAULTS)
                    or any(type(value) is not bool for value in values.values())
                ):
                    raise ValueError("Invalid preferences.")
                identity = board["entry_id"]
                if type(identity) is not str or identity in seen:
                    raise ValueError("Invalid identity.")
                seen.add(identity)
                entry = hass.config_entries.async_get_entry(identity)
                if (
                    entry is None
                    or entry.domain != "vestahome"
                    or baseline(entry) != board["baseline"]
                ):
                    raise ValueError("Stale preferences.")
                captured.append((entry, dict(values)))
            # HA's native update is synchronous: no await separates this complete
            # preflight from the bounded updates. An exceptional partial update
            # is reported as unconfirmed and requires a fresh read, never replay.
            admitted()
            for entry, values in captured:
                hass.config_entries.async_update_entry(
                    entry, options={**entry.options, OPTION: dict(values)}
                )
        admitted()
        connection.send_result(msg["id"], snapshot(hass))
    except Exception:
        connection.send_error(
            msg["id"],
            "activity_settings_unconfirmed",
            "Activity settings were not confirmed. Refresh before saving again.",
        )
