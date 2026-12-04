"""Native admin commands for Playground Assistant Note."""

import logging
from datetime import UTC, datetime, timedelta

import probatio
from homeassistant.components import websocket_api
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import callback
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store

from .const import DOMAIN
from .domain.history import HistoryError
from .domain.message import NoteMessage, NoteMessageFormatError
from .domain.scheduling import ScheduleError
from .note_history_candidate import open_installed_note
from .note_playground import STORAGE_KEY, NotePlayground

_DATA_KEY = STORAGE_KEY
_LOGGER = logging.getLogger(__name__)


class UnavailableNoteStore:
    async def async_load(self):
        raise HistoryError("invalid_note_schedule_ledger")


async def setup_note_playground(hass, service):
    """Admit restored Note storage before registering the startup timer."""
    try:
        owner = await open_installed_note(service)
    except OSError, ValueError:
        _LOGGER.warning("Playground Assistant Note storage is unavailable.")
        owner = NotePlayground(UnavailableNoteStore())
    if owner is None:
        owner = NotePlayground(Store(hass, 1, _DATA_KEY, private=True))
    hass.data[_DATA_KEY] = owner
    websocket_api.async_register_command(hass, websocket_note_current)
    websocket_api.async_register_command(hass, websocket_note_publish)
    websocket_api.async_register_command(hass, websocket_note_preferences)
    websocket_api.async_register_command(hass, websocket_note_schedules)
    websocket_api.async_register_command(hass, websocket_note_change_schedule)
    started = datetime.now(UTC)
    reported_failure = False

    async def tick(now):
        nonlocal reported_failure
        try:
            await owner.dispatch_schedules(now, started=started)
            reported_failure = False
        except OSError, ValueError:
            if not reported_failure:
                _LOGGER.warning("Playground Assistant Note schedule storage is unavailable.")
                reported_failure = True

    remove = async_track_time_interval(hass, tick, timedelta(seconds=15))

    @callback
    def stop(_event):
        remove()

    hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, stop)
    return owner


@websocket_api.websocket_command({probatio.Required("type"): f"{DOMAIN}/note_current"})
@websocket_api.require_admin
@websocket_api.async_response
async def websocket_note_current(hass, connection, msg):
    """Read the independently persisted Note."""
    try:
        snapshot = await hass.data[_DATA_KEY].snapshot()
    except OSError, ValueError:
        connection.send_error(msg["id"], "note_unavailable", "Playground Note is unavailable.")
        return
    connection.send_result(msg["id"], snapshot)


@websocket_api.websocket_command(
    {
        probatio.Required("type"): f"{DOMAIN}/note_publish",
        probatio.Required("revision"): int,
        probatio.Required("frame"): dict,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def websocket_note_publish(hass, connection, msg):
    """Compare and commit a Note frame. Keep the original draft on a stale revision."""
    try:
        frame = NoteMessage.from_data(msg["frame"])
        if type(msg["revision"]) is not int or msg["revision"] < 0:
            raise NoteMessageFormatError()
    except NoteMessageFormatError:
        connection.send_error(msg["id"], "invalid_note", "Enter a valid Note frame.")
        return
    try:
        snapshot, committed = await hass.data[_DATA_KEY].publish_snapshot(
            msg["revision"], frame, publisher=connection.user.id
        )
    except OSError, ValueError:
        connection.send_error(msg["id"], "note_unavailable", "Playground Note is unavailable.")
        return
    connection.send_result(msg["id"], {**snapshot, "committed": committed})


@websocket_api.websocket_command(
    {
        probatio.Required("type"): f"{DOMAIN}/note_preferences",
        probatio.Required("revision"): int,
        probatio.Optional("visible"): bool,
        probatio.Optional("favorite"): bool,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def websocket_note_preferences(hass, connection, msg):
    """Update one preference at the revision checked by the administrator."""
    try:
        snapshot = await hass.data[_DATA_KEY].set_preferences(
            msg["revision"], visible=msg.get("visible"), favorite=msg.get("favorite")
        )
    except OSError, ValueError:
        connection.send_error(msg["id"], "note_unavailable", "Playground Note is unavailable.")
        return
    connection.send_result(msg["id"], snapshot)


@websocket_api.websocket_command(
    {
        probatio.Required("type"): f"{DOMAIN}/note_schedules",
        probatio.Optional("row_id"): str,
        probatio.Optional("revision"): int,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def websocket_note_schedules(hass, connection, msg):
    """List metadata or read one captured frame from a verified schedule revision."""
    try:
        owner = hass.data[_DATA_KEY]
        if "row_id" in msg and "revision" in msg:
            result = await owner.schedule_preview(msg["revision"], msg["row_id"])
        elif "row_id" in msg or "revision" in msg:
            raise ScheduleError("invalid_note_schedule")
        else:
            result = await owner.schedules()
    except ScheduleError as error:
        connection.send_error(msg["id"], error.code, "The Note schedule preview was refused.")
        return
    except OSError, ValueError:
        connection.send_error(msg["id"], "note_unavailable", "Note schedules are unavailable.")
        return
    connection.send_result(msg["id"], result)


@websocket_api.websocket_command(
    {
        probatio.Required("type"): f"{DOMAIN}/note_change_schedule",
        probatio.Required("revision"): int,
        probatio.Required("action"): probatio.In(("create", "edit", "resume", "delete")),
        probatio.Optional("row_id"): str,
        probatio.Optional("local"): str,
        probatio.Optional("repeat"): str,
        probatio.Optional("frame"): dict,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def websocket_note_change_schedule(hass, connection, msg):
    """Change the selected occurrence through the Assistant Note owner."""
    action = msg["action"]
    fields = set(msg) - {"id", "type", "revision", "action"}
    expected = {
        "create": {"local", "repeat", "frame"},
        "edit": {"row_id", "local", "repeat"},
        "resume": {"row_id"} | ({"local"} if "local" in msg else set()),
        "delete": {"row_id"},
    }
    try:
        if fields != expected[action] or type(msg["revision"]) is not int:
            raise ScheduleError("invalid_note_schedule")
        result = await hass.data[_DATA_KEY].change_schedule(
            msg["revision"],
            action,
            datetime.now(UTC),
            row_id=msg.get("row_id"),
            local=msg.get("local"),
            repeat=msg.get("repeat"),
            timezone=hass.config.time_zone,
            proposed=NoteMessage.from_data(msg["frame"]) if action == "create" else None,
        )
    except ScheduleError as error:
        connection.send_error(msg["id"], error.code, "The Note schedule change was refused.")
        return
    except OSError, ValueError:
        connection.send_error(msg["id"], "note_unavailable", "Note schedules are unavailable.")
        return
    connection.send_result(msg["id"], result)
