"""Authoritative, bounded indexed rows for saved content tags."""

from itertools import groupby

from .domain.hashtags import MAXIMUM_TAGS, HashtagSet
from .domain.library import LibraryError
from .library_database import LibraryStorageError

BOARD_TAG_PROJECTION = "(SELECT json_group_array(k.display) FROM item_tag_keys k WHERE k.id=i.id)"
ROTATION_TAG_PROJECTION = (
    "(SELECT json_group_array(k.display) FROM rotation_tag_keys k WHERE k.rotation_id=r.id)"
)


def tag_table(table, identity, parent):
    return (
        f"CREATE TABLE {table}({identity} TEXT NOT NULL REFERENCES {parent}(id) ON DELETE CASCADE,"
        "tag_key TEXT NOT NULL,display TEXT NOT NULL,"
        f"slot INTEGER NOT NULL CHECK(slot>=0 AND slot<{MAXIMUM_TAGS}),"
        f"PRIMARY KEY({identity},tag_key),UNIQUE({identity},slot)) STRICT"
    )


def schema_statements():
    from .rotation_records import schema_statements as rotation_schema

    return (
        "CREATE TABLE library_metadata_schema(singleton INTEGER PRIMARY KEY CHECK(singleton=1),version INTEGER NOT NULL CHECK(version=1)) STRICT",
        tag_table("item_tag_keys", "id", "items"),
        "CREATE INDEX item_tag_lookup ON item_tag_keys(tag_key,id)",
        *rotation_schema(),
    )


def eligible(records, identity):
    return (
        records.connection.execute(
            "SELECT 1 FROM catalog_overlays WHERE replacement_id=?", (identity,)
        ).fetchone()
        is None
    )


def checked_tags(rows):
    try:
        slots = {slot for _, _, slot in rows}
        if len(slots) != len(rows) or any(
            type(slot) is not int or not 0 <= slot < MAXIMUM_TAGS for slot in slots
        ):
            raise ValueError()
        tags = HashtagSet([display for _, display, _ in rows])
        if len(rows) != len(tags.tags) or {(key, display) for key, display, _ in rows} != {
            (tag.key, tag.display) for tag in tags.tags
        }:
            raise ValueError()
        return tags
    except ValueError, TypeError:
        raise LibraryStorageError("invalid_library_store") from None


def _tag_rows(connection, identity, *, table, column):
    return connection.execute(
        f"SELECT tag_key,display,slot FROM {table} WHERE {column}=? LIMIT ?",
        (identity, MAXIMUM_TAGS + 1),
    ).fetchall()


def read_board_tags(connection, identity):
    return checked_tags(_tag_rows(connection, identity, table="item_tag_keys", column="id"))


def read_rotation_tags(connection, identity):
    return checked_tags(
        _tag_rows(connection, identity, table="rotation_tag_keys", column="rotation_id")
    )


def write(records, identity, tags):
    if not isinstance(tags, HashtagSet):
        raise LibraryError("invalid_hashtags")
    tags = HashtagSet(tags.display)
    if tags.tags and not eligible(records, identity):
        raise LibraryError("protected_catalog_tags")
    _write_tags(records.connection, identity, tags, table="item_tag_keys", column="id")


def write_rotation_tags(connection, identity, tags):
    _write_tags(connection, identity, tags, table="rotation_tag_keys", column="rotation_id")


def _write_tags(connection, identity, tags, *, table, column):
    rows = _tag_rows(connection, identity, table=table, column=column)
    checked_tags(rows)
    prior = {key: (display, slot) for key, display, slot in rows}
    desired = {tag.key: tag.display for tag in tags.tags}
    connection.executemany(
        f"DELETE FROM {table} WHERE {column}=? AND tag_key=?",
        ((identity, key) for key in prior.keys() - desired.keys()),
    )
    occupied = {prior[key][1] for key in desired.keys() & prior.keys()}
    slots = (slot for slot in range(MAXIMUM_TAGS) if slot not in occupied)
    connection.executemany(
        f"UPDATE {table} SET display=? WHERE {column}=? AND tag_key=?",
        (
            (display, identity, key)
            for key, display in desired.items()
            if key in prior and prior[key][0] != display
        ),
    )
    connection.executemany(
        f"INSERT INTO {table} VALUES(?,?,?,?)",
        (
            (identity, key, display, next(slots))
            for key, display in desired.items()
            if key not in prior
        ),
    )


def validate(records, check_deadline):
    from .rotation_records import validate as validate_rotations
    from .setup_work import validation_section

    with validation_section("tags"):
        if records.connection.execute(
            "SELECT version FROM library_metadata_schema WHERE singleton=1"
        ).fetchone() != (1,):
            raise LibraryStorageError("invalid_library_store")
        validate_item_tags(records, check_deadline)
    with validation_section("rotations"):
        validate_rotations(records, check_deadline)


def validate_item_tags(records, check_deadline):
    """Validate each bounded Board set and its catalog membership in one scan."""
    cursor = records.connection.execute(
        "SELECT k.id,k.tag_key,k.display,k.slot,o.replacement_id FROM item_tag_keys k "
        "LEFT JOIN catalog_overlays o ON o.replacement_id=k.id ORDER BY k.id,k.tag_key"
    )
    try:
        for _, group in groupby(cursor, key=lambda row: row[0]):
            check_deadline()
            rows = []
            for _, key, display, slot, replacement in group:
                check_deadline()
                if replacement is not None or len(rows) >= MAXIMUM_TAGS:
                    raise LibraryStorageError("invalid_library_store")
                rows.append((key, display, slot))
            checked_tags(rows)
    finally:
        cursor.close()
