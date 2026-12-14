"""Virtual Note lineage over the common target preference row."""

import hashlib
import json

from . import target_preferences
from .domain.board_settings import VIRTUAL_NOTE_STARTUP_ENTRY_ID
from .domain.history import HistoryError, identity


def _digest(values, preferences):
    return hashlib.sha256(
        json.dumps((values, preferences), ensure_ascii=True, separators=(",", ":")).encode("ascii")
    ).digest()


def read_target(connection, schema):
    """Check the participant binding and scalars before projection."""
    row = target_preferences.read_note(connection, schema)
    if row is None:
        return None
    if row[-1] != _digest(row[4:-1], row[:4]):
        raise HistoryError("invalid_history_store")
    history, schedule, revision, schedule_revision, hidden_revision, utc = row[4:-1]
    color, hidden, area, favorite = row[:4]
    identity(history)
    data = {
        "revision": revision,
        "schedule_revision": schedule_revision,
        "visible": not hidden,
        "favorite": bool(favorite),
        "startup_hidden_revision": hidden_revision,
    }
    if schedule is not None:
        data["schedule_ledger"] = identity(schedule)
    if color is not None:
        data["profile"] = {"appearance": color, "area_id": area}
    if utc is not None:
        data["published_utc"] = utc
    return history, data


def write_target(connection, schema, history_id, data):
    """Settle common target preferences and Note lineage."""
    profile = data.get("profile", {})
    visible = data.get("visible", True)
    values = (
        history_id,
        data.get("schedule_ledger"),
        data["revision"],
        data.get("schedule_revision", data["revision"]),
        data.get("startup_hidden_revision", 0 if visible else data["revision"]),
        data.get("published_utc"),
    )
    preferences = (
        profile.get("appearance"),
        int(not visible),
        profile.get("area_id"),
        int(data.get("favorite", False)),
    )
    target = (VIRTUAL_NOTE_STARTUP_ENTRY_ID, *preferences, *values)
    target_preferences.save(connection, schema, ((*target, _digest(values, preferences)),))
