"""Canonical HA-local appearance and visibility rows for every board target."""

from .domain.board_settings import VIRTUAL_NOTE_STARTUP_ENTRY_ID

TABLE = (
    "CREATE TABLE target_preferences (target_id TEXT PRIMARY KEY,appearance TEXT "
    "CHECK(appearance IN ('Black','White')),hidden INTEGER NOT NULL CHECK(hidden IN (0,1)),"
    "history_id TEXT CHECK(length(history_id)=36),schedule_id TEXT CHECK(length(schedule_id)=36),"
    "revision INTEGER CHECK(revision>=0),schedule_revision INTEGER "
    "CHECK(schedule_revision BETWEEN 0 AND revision),hidden_revision INTEGER "
    "CHECK(hidden_revision BETWEEN 0 AND revision),published_utc TEXT CHECK(length(published_utc)<=32),"
    "digest BLOB CHECK(length(digest)=32),"
    f"CHECK(CASE WHEN target_id='{VIRTUAL_NOTE_STARTUP_ENTRY_ID}' THEN history_id IS NOT NULL AND "
    "revision IS NOT NULL AND schedule_revision IS NOT NULL AND hidden_revision IS NOT NULL "
    "AND digest IS NOT NULL ELSE appearance IS NOT NULL "
    "AND history_id IS NULL AND schedule_id IS NULL AND revision IS NULL AND schedule_revision IS NULL "
    "AND hidden_revision IS NULL AND published_utc IS NULL AND digest IS NULL END)) STRICT, WITHOUT ROWID"
)
_NOTE_FIELDS = (
    "history_id",
    "schedule_id",
    "revision",
    "schedule_revision",
    "hidden_revision",
    "published_utc",
    "digest",
)
_FIELDS = ("appearance", "hidden", *_NOTE_FIELDS)
_COLUMN_LIST = ",".join(_FIELDS)
_UPDATES = ",".join(f"{key}=excluded.{key}" for key in _FIELDS)
_EXCLUDED_VALUES = ",".join(f"excluded.{key}" for key in _FIELDS)


def read_native(connection, limit):
    """Native registry-backed boards leave their area and startup selection to their owners."""
    return connection.execute(
        "SELECT target_id,appearance,hidden FROM main.target_preferences WHERE target_id<>?"
        " ORDER BY target_id LIMIT ?",
        (VIRTUAL_NOTE_STARTUP_ENTRY_ID, limit),
    ).fetchall()


def read_note(connection):
    """Read the virtual Note projection from the same exact target relation."""
    return connection.execute(
        f"SELECT {_COLUMN_LIST} FROM main.target_preferences WHERE target_id=?",
        (VIRTUAL_NOTE_STARTUP_ENTRY_ID,),
    ).fetchone()


def remove(connection, targets):
    connection.executemany(
        "DELETE FROM main.target_preferences WHERE target_id=?", ((key,) for key in targets)
    )


def save(connection, targets):
    """Update newly added or changed target values only."""
    connection.executemany(
        "INSERT INTO main.target_preferences VALUES(?,?,?,?,?,?,?,?,?,?) "
        f"ON CONFLICT(target_id) DO UPDATE SET {_UPDATES} "
        f"WHERE ({_COLUMN_LIST}) IS NOT ({_EXCLUDED_VALUES})",
        targets,
    )


def save_native(connection, targets):
    default_lineage = (None,) * len(_NOTE_FIELDS)
    save(connection, ((*row, *default_lineage) for row in targets))
