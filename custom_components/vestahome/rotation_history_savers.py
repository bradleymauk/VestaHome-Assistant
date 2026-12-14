"""Capture saver identity for an admitted rotation occurrence."""

from .attribution_store import valid_actor
from .domain.library import _identity
from .domain.message import decode_board_frame
from .domain.rotation_sources import is_blank_source
from .domain.saved_rotation import _timestamp
from .library_database import LibraryStorageError
from .library_validation_pages import metadata_rows
from .publication_author import resolve

TABLE = "rotation_history_savers"
STATEMENT = (
    "CREATE TABLE rotation_history_savers(run TEXT NOT NULL REFERENCES rotation_runs(id)"
    " ON DELETE CASCADE, occurrence TEXT NOT NULL, actor TEXT NOT NULL, saved_utc TEXT NOT NULL,"
    " PRIMARY KEY(run,occurrence)) STRICT"
)


def validate(connection, check):
    for run, occurrence, actor, saved in metadata_rows(
        connection, TABLE, ("run", "occurrence", "actor", "saved_utc")
    ):
        check()
        _identity(run)
        _identity(occurrence)
        if not valid_actor(actor):
            raise LibraryStorageError("invalid_library_store")
        _timestamp(saved)


def _current_savers(connection, product, identities):
    if not identities:
        return {}
    placeholders = ",".join("?" for _ in identities)
    # The runtime catalog may be scoped to the other product. Join the base
    # records and decode each admitted source only once, including repeat slots.
    rows = connection.execute(
        "SELECT i.id,i.payload,s.actor,s.saved_utc FROM main.items i "
        "JOIN main.connected_board_savers s ON s.id=i.id "
        f"WHERE i.device_type=? AND i.trashed=0 AND i.id IN ({placeholders})",
        (product, *identities),
    )
    return {
        identity: (decode_board_frame(product, payload), actor, saved)
        for identity, payload, actor, saved in rows
    }


def capture(records, run, available, captured=None):
    connection = records.connection
    entries = [
        entry
        for entry in run.definition.entries
        if entry.board_id in available and not is_blank_source(entry.board_id)
    ]
    if captured is None:
        sources = _current_savers(
            connection, run.definition.product, {str(entry.board_id) for entry in entries}
        )
        captured = {}
        for entry in entries:
            source = sources.get(str(entry.board_id))
            if source is not None and source[0] == entry.message:
                captured[str(entry.id)] = source[1:]
    rows = [
        (str(run.id), str(entry.id), *saver)
        for entry in entries
        if (saver := captured.get(str(entry.id))) is not None
    ]
    if rows:
        connection.executemany("INSERT INTO rotation_history_savers VALUES(?,?,?,?)", rows)


def project(connection, run, slots, profiles):
    saved = dict(
        (occurrence, (actor, timestamp))
        for occurrence, actor, timestamp in connection.execute(
            "SELECT occurrence,actor,saved_utc FROM rotation_history_savers WHERE run=?",
            (str(run.id),),
        )
    )
    result = []
    for slot in slots:
        source = saved.get(str(run.definition.entries[slot.entry_index].id))
        if source is None:
            result.append(None)
            continue
        actor, timestamp = source
        profile = resolve(actor, profiles)
        result.append(
            dict(
                name=profile["name"] if profile else None,
                accent=profile["accent"] if profile else None,
                saved_utc=timestamp,
            )
        )
    return result
