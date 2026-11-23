"""Saved-rotation records and derived indexes inside the existing Library transaction."""

from dataclasses import replace
from uuid import UUID

from .domain.library import LibraryError
from .domain.library_names import comparison_key, normalize_name
from .domain.saved_rotation import ROOT_ID, SavedRotation
from .library_database import LibraryStorageError


def schema_statements():
    from .rotation_run_records import schema_statements as execution_schema

    return (
        *execution_schema(),
        "CREATE TABLE rotation_categories(id TEXT PRIMARY KEY,name TEXT NOT NULL,name_key BLOB NOT NULL,parent_id TEXT REFERENCES rotation_categories(id),revision INTEGER NOT NULL CHECK(revision>0)) STRICT",
        "CREATE UNIQUE INDEX rotation_category_names ON rotation_categories(parent_id,name_key)",
        "CREATE TABLE rotations(id TEXT PRIMARY KEY,category_id TEXT NOT NULL REFERENCES rotation_categories(id),revision INTEGER NOT NULL CHECK(revision>0),owner_group TEXT,private INTEGER NOT NULL CHECK(private IN (0,1)),created_utc TEXT NOT NULL,payload TEXT NOT NULL CHECK(length(CAST(payload AS BLOB))<=3145728),creator TEXT,lineage TEXT NOT NULL,name_key BLOB NOT NULL,deleted INTEGER NOT NULL CHECK(deleted IN (0,1)),CHECK(private=0 OR owner_group IS NOT NULL)) STRICT",
        "CREATE UNIQUE INDEX rotation_names ON rotations(COALESCE(owner_group,''),name_key) WHERE deleted=0",
        "CREATE TABLE rotation_sources(rotation_id TEXT NOT NULL REFERENCES rotations(id) ON DELETE CASCADE,entry_id TEXT NOT NULL,source_id TEXT NOT NULL,PRIMARY KEY(rotation_id,entry_id)) STRICT",
        "CREATE INDEX rotation_source_lookup ON rotation_sources(source_id,rotation_id)",
        "CREATE TABLE rotation_tag_keys(rotation_id TEXT NOT NULL REFERENCES rotations(id) ON DELETE CASCADE,tag_key TEXT NOT NULL,display TEXT NOT NULL,PRIMARY KEY(rotation_id,tag_key)) STRICT",
        "CREATE INDEX rotation_tag_lookup ON rotation_tag_keys(tag_key,rotation_id)",
    )


def initialize(connection):
    connection.execute(
        "INSERT INTO rotation_categories VALUES(?,?,?,NULL,1)",
        (ROOT_ID, "Rotations", comparison_key("Rotations").encode("utf-8")),
    )


def read(records, identity):
    row = records.connection.execute(
        "SELECT id,category_id,revision,owner_group,private,created_utc,payload,deleted FROM rotations WHERE id=?",
        (identity,),
    ).fetchone()
    if row is None:
        raise LibraryError("unknown_rotation")
    try:
        value = SavedRotation.from_json(row[6])
        if row[7] != int(value.deleted) or row[:6] != (
            value.id,
            value.category_id,
            value.revision,
            value.owner_group,
            int(value.private),
            value.created_utc,
        ):
            raise ValueError()
        return value
    except ValueError, TypeError:
        raise LibraryStorageError("invalid_library_store") from None


def write(records, value, *, creator, lineage):
    if type(value) is not SavedRotation or value.revision < 1:
        raise LibraryError("invalid_saved_rotation")
    encoded = value.to_json()
    SavedRotation.from_json(encoded)
    connection = records.connection
    connection.execute(
        "INSERT INTO rotations(id,category_id,revision,owner_group,private,created_utc,payload,creator,lineage,name_key,deleted) VALUES(?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET category_id=excluded.category_id,revision=excluded.revision,owner_group=excluded.owner_group,private=excluded.private,created_utc=excluded.created_utc,payload=excluded.payload,name_key=excluded.name_key,deleted=excluded.deleted",
        (
            value.id,
            value.category_id,
            value.revision,
            value.owner_group,
            int(value.private),
            value.created_utc,
            encoded,
            creator,
            lineage,
            comparison_key(value.name).encode("utf-8"),
            int(value.deleted),
        ),
    )
    connection.execute("DELETE FROM rotation_sources WHERE rotation_id=?", (value.id,))
    connection.executemany(
        "INSERT INTO rotation_sources VALUES(?,?,?)",
        ((value.id, str(entry.id), str(entry.board_id)) for entry in value.definition.entries),
    )
    connection.execute("DELETE FROM rotation_tag_keys WHERE rotation_id=?", (value.id,))
    connection.executemany(
        "INSERT INTO rotation_tag_keys VALUES(?,?,?)",
        ((value.id, tag.key, tag.display) for tag in value.tags.tags),
    )
    records.changed = True
    return value


def move_category(records, previous, category):
    value = replace(previous, category_id=category, revision=previous.revision + 1)
    encoded = value.to_json()
    if len(encoded.encode("utf-8")) > 240 * 1024:
        raise LibraryError("rotation_too_large")
    records.connection.execute(
        "UPDATE rotations SET category_id=?,revision=?,payload=? WHERE id=?",
        (category, value.revision, encoded, value.id),
    )
    records.changed = True
    return value


def write_lifecycle(records, previous, value):
    """Update lifecycle metadata without rewriting unchanged occurrence/tag indexes."""
    if (
        type(previous) is not SavedRotation
        or type(value) is not SavedRotation
        or value.revision != previous.revision + 1
        or value.definition is not previous.definition
        or value.tags is not previous.tags
        or any(
            getattr(value, key) != getattr(previous, key)
            for key in ("id", "category_id", "owner_group", "private", "created_utc")
        )
    ):
        raise LibraryError("invalid_saved_rotation")
    # The previous payload was strictly decoded from this transaction. Do not
    # silently retain corrupt derived indexes merely because they are unchanged.
    sources = set(
        records.connection.execute(
            "SELECT entry_id,source_id FROM rotation_sources WHERE rotation_id=?", (value.id,)
        )
    )
    tags = set(
        records.connection.execute(
            "SELECT tag_key,display FROM rotation_tag_keys WHERE rotation_id=?", (value.id,)
        )
    )
    if sources != {
        (str(entry.id), str(entry.board_id)) for entry in previous.definition.entries
    } or tags != {(tag.key, tag.display) for tag in previous.tags.tags}:
        raise LibraryStorageError("invalid_library_store")
    encoded = value.to_json()
    if len(encoded.encode("utf-8")) > 240 * 1024:
        raise LibraryError("rotation_too_large")
    # Creator/lineage, sources and tags are retained byte-for-byte. The metadata
    # value is immutable and already validated; serializing it needs no second
    # parse of every captured board snapshot. SQLite still owns the same receipt,
    # generation, attribution and durable commit/rollback transaction.
    changed = records.connection.execute(
        "UPDATE rotations SET revision=?,payload=?,name_key=?,deleted=? "
        "WHERE id=? AND revision=? AND name_key=?",
        (
            value.revision,
            encoded,
            comparison_key(value.name).encode("utf-8"),
            int(value.deleted),
            value.id,
            previous.revision,
            comparison_key(previous.name).encode("utf-8"),
        ),
    )
    if changed.rowcount != 1:
        raise LibraryStorageError("invalid_library_store")
    records.changed = True
    return value


def remove_source(records, identity):
    from .domain.rotation_sources import is_blank_source

    if is_blank_source(identity):
        return
    from .rotation_run_records import remove_source as remove_run_source

    remove_run_source(records, identity)
    rows = records.connection.execute(
        "SELECT DISTINCT rotation_id FROM rotation_sources WHERE source_id=?", (identity,)
    ).fetchall()
    for (rotation_id,) in rows:
        value = read(records, rotation_id)
        creator, lineage = records.connection.execute(
            "SELECT creator,lineage FROM rotations WHERE id=?", (rotation_id,)
        ).fetchone()
        write(
            records,
            replace(
                value,
                definition=value.definition.without_board(UUID(identity)),
                revision=value.revision + 1,
            ),
            creator=creator,
            lineage=lineage,
        )


def validate(records, check):
    from .rotation_run_records import validate as validate_runs

    validate_runs(records, check)
    # Lifecycle/private changes share the same SQL owner; playback owners will
    # fence their captured runs separately rather than replay these edits.
    from .domain.connected_ownership import Ownership

    connection = records.connection
    root = connection.execute(
        "SELECT name,name_key,parent_id,revision FROM rotation_categories WHERE id=?", (ROOT_ID,)
    ).fetchone()
    if root != ("Rotations", comparison_key("Rotations").encode("utf-8"), None, 1):
        raise LibraryStorageError("invalid_library_store")
    for identity, name, key, parent in connection.execute(
        "SELECT id,name,name_key,parent_id FROM rotation_categories"
    ):
        check()
        from .domain.rotation_json import identity as validate_identity

        validate_identity(identity)
        if (
            normalize_name(name) != name
            or key != comparison_key(name).encode("utf-8")
            or (identity != ROOT_ID and parent is None)
        ):
            raise LibraryStorageError("invalid_library_store")
        visited = {identity}
        while parent is not None:
            check()
            if parent in visited:
                raise LibraryStorageError("invalid_library_store")
            visited.add(parent)
            row = connection.execute(
                "SELECT parent_id FROM rotation_categories WHERE id=?", (parent,)
            ).fetchone()
            if row is None:
                raise LibraryStorageError("invalid_library_store")
            parent = row[0]
    for (identity,) in connection.execute("SELECT id FROM rotations"):
        check()
        value = read(records, identity)
        name_key = connection.execute(
            "SELECT name_key FROM rotations WHERE id=?", (identity,)
        ).fetchone()[0]
        if name_key != comparison_key(value.name).encode("utf-8"):
            raise LibraryStorageError("invalid_library_store")
        creator, lineage = connection.execute(
            "SELECT creator,lineage FROM rotations WHERE id=?", (identity,)
        ).fetchone()
        Ownership(value.owner_group, creator, value.private, lineage)
        expected = {(str(entry.id), str(entry.board_id)) for entry in value.definition.entries}
        actual = set(
            connection.execute(
                "SELECT entry_id,source_id FROM rotation_sources WHERE rotation_id=?", (identity,)
            )
        )
        tags = set(
            connection.execute(
                "SELECT tag_key,display FROM rotation_tag_keys WHERE rotation_id=?", (identity,)
            )
        )
        if actual != expected or tags != {(tag.key, tag.display) for tag in value.tags.tags}:
            raise LibraryStorageError("invalid_library_store")


def source_became_private(records, identity, owner):
    rows = records.connection.execute(
        "SELECT DISTINCT rotation_id FROM rotation_sources WHERE source_id=?", (identity,)
    ).fetchall()
    for (rotation_id,) in rows:
        value = read(records, rotation_id)
        same = records.resolve_owner(value.owner_group) == records.resolve_owner(owner)
        if same and value.private:
            continue
        creator, lineage = records.connection.execute(
            "SELECT creator,lineage FROM rotations WHERE id=?", (rotation_id,)
        ).fetchone()
        changed = (
            replace(value, private=True, revision=value.revision + 1)
            if same
            else replace(
                value,
                definition=value.definition.without_board(UUID(identity)),
                revision=value.revision + 1,
            )
        )
        write(records, changed, creator=creator, lineage=lineage)
