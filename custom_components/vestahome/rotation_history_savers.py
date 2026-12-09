"""Capture saver identity for an admitted rotation occurrence."""

from . import connected_board_savers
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


def present(connection):
    return (
        connection.execute("SELECT 1 FROM sqlite_schema WHERE name=?", (TABLE,)).fetchone()
        is not None
    )


def validate(connection, check):
    if connection.execute("SELECT sql FROM sqlite_schema WHERE name=?", (TABLE,)).fetchone() != (
        STATEMENT,
    ):
        raise LibraryStorageError("invalid_library_store")
    for run, occurrence, actor, saved in metadata_rows(
        connection, TABLE, ("run", "occurrence", "actor", "saved_utc")
    ):
        check()
        _identity(run)
        _identity(occurrence)
        if not valid_actor(actor):
            raise LibraryStorageError("invalid_library_store")
        _timestamp(saved)


def capture(records, run, available, captured=None):
    connection = records.connection
    if captured is None and not connected_board_savers.present(connection):
        return
    rows = []
    for entry in run.definition.entries:
        if is_blank_source(entry.board_id):
            continue
        if entry.board_id not in available:
            continue
        identity = str(entry.board_id)
        if captured is not None:
            saver = captured.get(str(entry.id))
        else:
            saver = connected_board_savers.read(connection, identity)
            if saver is not None:
                # Execution reads both products in this transaction. The Library
                # item view may be scoped to the other product.
                payload = connection.execute(
                    "SELECT payload FROM main.items WHERE id=? AND device_type=? AND trashed=0",
                    (identity, run.definition.product),
                ).fetchone()
                if (
                    payload is None
                    or decode_board_frame(run.definition.product, payload[0]) != entry.message
                ):
                    saver = None
        if saver is not None:
            rows.append((str(run.id), str(entry.id), *saver))
    if rows:
        if not present(connection):
            connection.execute(STATEMENT)
        connection.executemany("INSERT INTO rotation_history_savers VALUES(?,?,?,?)", rows)


def project(connection, run, slots, profiles):
    if not present(connection):
        return [None for _ in slots]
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
