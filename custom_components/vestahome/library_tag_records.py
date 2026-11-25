"""Transaction-local authoritative tag metadata and replaceable exact-key indexes."""

from .domain.hashtags import HashtagSet
from .domain.library import LibraryError
from .library_database import LibraryStorageError


def schema_statements():
    from .rotation_records import schema_statements as rotation_schema

    return (
        "CREATE TABLE library_metadata_schema(singleton INTEGER PRIMARY KEY CHECK(singleton=1),version INTEGER NOT NULL CHECK(version=1)) STRICT",
        "CREATE TABLE item_tags(id TEXT PRIMARY KEY REFERENCES items(id) ON DELETE CASCADE,payload TEXT NOT NULL CHECK(length(CAST(payload AS BLOB))<=8192)) STRICT",
        "CREATE TABLE item_tag_keys(id TEXT NOT NULL REFERENCES item_tags(id) ON DELETE CASCADE,tag_key TEXT NOT NULL,display TEXT NOT NULL,PRIMARY KEY(id,tag_key)) STRICT",
        "CREATE INDEX item_tag_lookup ON item_tag_keys(tag_key,id)",
        *rotation_schema(),
    )


def read(records, identity):
    row = records.connection.execute(
        "SELECT payload FROM item_tags WHERE id=?", (identity,)
    ).fetchone()
    try:
        return HashtagSet() if row is None else HashtagSet.from_json(row[0])
    except ValueError:
        raise LibraryStorageError("invalid_library_store") from None


def eligible(records, identity):
    has_catalog = records.connection.execute(
        "SELECT 1 FROM sqlite_schema WHERE name='catalog_overlays'"
    ).fetchone()
    return (
        has_catalog is None
        or records.connection.execute(
            "SELECT 1 FROM catalog_overlays WHERE replacement_id=?", (identity,)
        ).fetchone()
        is None
    )


def write(records, identity, tags):
    if not isinstance(tags, HashtagSet):
        raise LibraryError("invalid_hashtags")
    tags = HashtagSet(tags.display)
    if tags.tags and not eligible(records, identity):
        raise LibraryError("protected_catalog_tags")
    connection = records.connection
    connection.execute(
        "INSERT INTO item_tags VALUES(?,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload",
        (identity, tags.to_json()),
    )
    connection.execute("DELETE FROM item_tag_keys WHERE id=?", (identity,))
    connection.executemany(
        "INSERT INTO item_tag_keys VALUES(?,?,?)",
        ((identity, tag.key, tag.display) for tag in tags.tags),
    )


def validate(records, check_deadline):
    from .rotation_records import validate as validate_rotations
    from .setup_work import validation_section

    if records.connection.execute(
        "SELECT version FROM library_metadata_schema WHERE singleton=1"
    ).fetchone() != (1,):
        raise LibraryStorageError("invalid_library_store")
    for identity, payload in records.connection.execute("SELECT id,payload FROM item_tags"):
        check_deadline()
        tags = HashtagSet.from_json(payload)
        expected = {(tag.key, tag.display) for tag in tags.tags}
        actual = set(
            records.connection.execute(
                "SELECT tag_key,display FROM item_tag_keys WHERE id=?", (identity,)
            )
        )
        if actual != expected or (tags.tags and not eligible(records, identity)):
            raise LibraryStorageError("invalid_library_store")
    with validation_section("rotations"):
        validate_rotations(records, check_deadline)
