"""Last content save attribution, independent of ownership and publication."""

from .attribution_store import valid_actor
from .domain.library import LibraryError, _identity
from .domain.rotation_sources import is_blank_source
from .domain.saved_rotation import _timestamp
from .library_database import LibraryStorageError
from .library_validation_pages import metadata_rows
from .publication_author import ASSISTANT_ACTOR, computer_actor

TABLE = "connected_board_savers"
STATEMENT = (
    "CREATE TABLE connected_board_savers(id TEXT PRIMARY KEY REFERENCES items(id)"
    " ON DELETE CASCADE,actor TEXT NOT NULL,saved_utc TEXT NOT NULL) STRICT"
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
    for identity, actor, saved in metadata_rows(connection, TABLE, ("id", "actor", "saved_utc")):
        check()
        _identity(identity)
        if not valid_actor(actor):
            raise LibraryStorageError("invalid_library_store")
        _timestamp(saved)


def read(connection, identity):
    if present(connection):
        return connection.execute(
            "SELECT actor,saved_utc FROM connected_board_savers WHERE id=?", (identity,)
        ).fetchone()
    return None


def read_many(connection, identities):
    """Read one already-authorized bounded batch, retaining scalar row semantics."""
    if not identities or not present(connection):
        return {}
    placeholders = ",".join("?" for _ in identities)
    return {
        identity: (actor, saved)
        for identity, actor, saved in connection.execute(
            "SELECT id,actor,saved_utc FROM connected_board_savers WHERE id IN ("
            + placeholders
            + ")",
            identities,
        )
    }


def capture(catalog, access, identity, message, *, require_public=False):
    from .domain.connected_access import evaluate

    if is_blank_source(identity) or identity in catalog._ranks:
        return None
    catalog.records.resolve_owner = access.owner
    try:
        resource = catalog.records.resource(catalog, identity)
    except LibraryError as error:
        if error.code in {"item_gone", "item_missing"} and not require_public:
            return None
        raise
    if (
        evaluate(access.principal, "View", resource) != "Allowed"
        or require_public
        and resource.private
    ):
        if require_public:
            raise LibraryError("connected_unauthorized")
        return None
    item = catalog.records.item(identity)
    if item.trashed or item.message != message:
        if require_public:
            raise LibraryError("publication_changed")
        return None
    return read(catalog.connection, identity)


def capture_rotation(catalog, access, rotation):
    return {
        str(entry.id): saver
        for entry in rotation.entries
        if (saver := capture(catalog, access, str(entry.board_id), entry.message)) is not None
    }


def validate_schedule_savers(entry):
    from .domain.scheduling import ScheduleError

    def validate_saver(saver):
        if type(saver) not in (tuple, list) or len(saver) != 2 or not valid_actor(saver[0]):
            raise ScheduleError("invalid_schedule_store")
        _timestamp(saver[1])

    if "board_saver" in entry:
        validate_saver(entry["board_saver"])
    if "rotation_savers" in entry:
        savers = entry["rotation_savers"]
        if "board_saver" in entry or type(savers) is not dict or len(savers) > 120:
            raise ScheduleError("invalid_schedule_store")
        for occurrence, saver in savers.items():
            _identity(occurrence)
            validate_saver(saver)


def record(connection, item, actor, archive=None, legacy_creator=None):
    if not present(connection):
        connection.execute(STATEMENT)
    if archive is not None:
        previous = read(connection, item.id)
        if previous is None and legacy_creator:
            previous = computer_actor(legacy_creator), archive.captured_utc
        if previous is not None:
            connection.execute(
                "INSERT INTO connected_board_savers VALUES(?,?,?)", (archive.id, *previous)
            )
    saver = ASSISTANT_ACTOR if actor.controller else computer_actor(actor.client)
    connection.execute(
        "INSERT INTO connected_board_savers VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET actor=excluded.actor,saved_utc=excluded.saved_utc",
        (item.id, saver, item.captured_utc),
    )


def saver_display(saver, roles):
    from .publication_author import resolve

    actor, saved = saver
    profile = resolve(actor, roles)
    return dict(
        name=profile["name"] if profile else None,
        accent=profile["accent"] if profile else None,
        saved_utc=saved,
    )
