"""Explicit board deletion attribution, independent of content-save evidence."""

from .attribution_store import valid_actor
from .domain.library import _identity
from .library_database import LibraryStorageError
from .library_validation_pages import metadata_rows
from .publication_author import ASSISTANT_ACTOR, computer_actor

TABLE = "connected_board_deletions"
STATEMENT = (
    "CREATE TABLE connected_board_deletions(id TEXT PRIMARY KEY REFERENCES items(id)"
    " ON DELETE CASCADE,actor TEXT NOT NULL) STRICT"
)


def validate(connection, check):
    for identity, actor in metadata_rows(connection, TABLE, ("id", "actor")):
        check()
        _identity(identity)
        if not valid_actor(actor):
            raise LibraryStorageError("invalid_library_store")


def read(connection, identity):
    row = connection.execute(
        "SELECT actor FROM connected_board_deletions WHERE id=?", (identity,)
    ).fetchone()
    return row[0] if row else None


def read_many(connection, identities):
    """Read deletion evidence only for authorized Deleted members of this batch."""
    if not identities:
        return {}
    placeholders = ",".join("?" for _ in identities)
    return dict(
        connection.execute(
            "SELECT id,actor FROM connected_board_deletions WHERE id IN (" + placeholders + ")",
            identities,
        )
    )


def record(connection, identities, actor):
    if not identities:
        return
    deleter = ASSISTANT_ACTOR if actor.controller else computer_actor(actor.client)
    connection.executemany(
        "INSERT INTO connected_board_deletions VALUES(?,?) ON CONFLICT(id) DO UPDATE "
        "SET actor=excluded.actor WHERE actor IS NOT excluded.actor",
        ((identity, deleter) for identity in identities),
    )
