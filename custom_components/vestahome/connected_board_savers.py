"""Last content save attribution, independent of ownership and publication."""

from contextlib import nullcontext

from .attribution_store import valid_actor
from .domain.library import LibraryError, _identity
from .domain.message import NoteMessage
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


def validate(connection, check):
    for identity, actor, saved in metadata_rows(connection, TABLE, ("id", "actor", "saved_utc")):
        check()
        _identity(identity)
        if not valid_actor(actor):
            raise LibraryStorageError("invalid_library_store")
        _timestamp(saved)


def read(connection, identity):
    return connection.execute(
        "SELECT actor,saved_utc FROM connected_board_savers WHERE id=?", (identity,)
    ).fetchone()


def read_many(connection, identities):
    """Read one already-authorized bounded batch, retaining scalar row semantics."""
    if not identities:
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


def capture_from_library(repository, access, identity, message):
    """Resolve a saved frame under the same typed Library, privacy and actor rules."""
    note = type(message) is NoteMessage
    if note and not hasattr(repository, "note_scope"):
        raise LibraryError("unsupported_connected_library")
    with repository.note_scope() if note else nullcontext():
        return repository._transaction(
            lambda catalog: capture(
                catalog, access, identity, message, require_public=access.actor.controller
            ),
            access=access,
        )


def validate_schedule_savers(entry):
    from .domain.scheduling import ScheduleError, validate_schedule_saver

    if "board_saver" in entry:
        validate_schedule_saver(entry["board_saver"])
    if "rotation_savers" in entry:
        savers = entry["rotation_savers"]
        if "board_saver" in entry or type(savers) is not dict or len(savers) > 120:
            raise ScheduleError("invalid_schedule_store")
        for occurrence, saver in savers.items():
            _identity(occurrence)
            validate_schedule_saver(saver)


def record(connection, item, actor, archive=None):
    if archive is not None:
        previous = read(connection, item.id)
        if previous is not None:
            connection.execute(
                "INSERT INTO connected_board_savers VALUES(?,?,?)", (archive.id, *previous)
            )
    saver = ASSISTANT_ACTOR if actor.controller else computer_actor(actor.client)
    connection.execute(
        "INSERT INTO connected_board_savers VALUES(?,?,?) ON CONFLICT(id) DO UPDATE "
        "SET actor=excluded.actor,saved_utc=excluded.saved_utc "
        "WHERE actor IS NOT excluded.actor OR saved_utc IS NOT excluded.saved_utc",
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
