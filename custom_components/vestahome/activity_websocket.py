"""Administrator-only native-entry preferences with exact optimistic baselines."""

import probatio
from homeassistant.components import websocket_api

from .activity import DEFAULTS, NOTE_OPTION, OPTION, baseline, note_activity_entry, preferences
from .note_playground import TARGET_ID


def activity_board(entry, identity, option):
    return dict(
        entry_id=identity, baseline=baseline(entry, option), preferences=preferences(entry, option)
    )


def snapshot(hass):
    entries = hass.config_entries.async_entries("vestahome")
    note_entry = note_activity_entry(hass)
    if len(entries) + int(note_entry is not None) > 256:
        raise ValueError("Board limit.")
    return {
        "version": 1,
        "defaults": dict(DEFAULTS),
        "boards": [activity_board(entry, entry.entry_id, OPTION) for entry in entries]
        + ([activity_board(note_entry, TARGET_ID, NOTE_OPTION)] if note_entry is not None else []),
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
            captured = {}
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
                note = identity == TARGET_ID
                option = NOTE_OPTION if note else OPTION
                entry = (
                    note_activity_entry(hass)
                    if note
                    else hass.config_entries.async_get_entry(identity)
                )
                if (
                    entry is None
                    or entry.domain != "vestahome"
                    or baseline(entry, option) != board["baseline"]
                ):
                    raise ValueError("Stale preferences.")
                _, options = captured.setdefault(entry.entry_id, (entry, dict(entry.options)))
                options[option] = dict(values)
            # HA's native update is synchronous: no await separates this complete
            # preflight from the bounded updates. An exceptional partial update
            # is reported as unconfirmed and requires a fresh read, never replay.
            admitted()
            for entry, options in captured.values():
                hass.config_entries.async_update_entry(entry, options=options)
        admitted()
        connection.send_result(msg["id"], snapshot(hass))
    except Exception:
        connection.send_error(
            msg["id"],
            "activity_settings_unconfirmed",
            "Activity settings were not confirmed. Refresh before saving again.",
        )
