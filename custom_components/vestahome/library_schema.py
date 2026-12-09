"""Private user-only candidate schema; not a sync or installed HA contract."""

from .domain._library_names import SAVED_CATEGORY_ID
from .domain.library_names import comparison_key
from .domain.message import LogicalMessage

SCHEMA_VERSION = 4
PRODUCT_SCHEMA_VERSION = 8


def schema_statements(*, products=False):
    """Canonical private schema objects, also checked before runtime admission."""
    return (
        "CREATE TABLE collection (singleton INTEGER PRIMARY KEY CHECK(singleton=1), "
        "collection_id TEXT NOT NULL, generation INTEGER NOT NULL CHECK(generation>=0), "
        "next_order INTEGER NOT NULL CHECK(next_order>=0), "
        "category_count INTEGER NOT NULL CHECK(category_count>=1), "
        "operation_sequence INTEGER NOT NULL CHECK(operation_sequence>=0)) STRICT",
        "CREATE TABLE receipts (sequence INTEGER PRIMARY KEY, nonce TEXT NOT NULL, "
        "fingerprint BLOB NOT NULL CHECK(length(fingerprint)=32), result TEXT "
        "CHECK(result IS NULL OR length(CAST(result AS BLOB))<=2048)) STRICT",
        "CREATE TABLE playground (singleton INTEGER PRIMARY KEY CHECK(singleton=1), "
        "payload TEXT NOT NULL CHECK(length(CAST(payload AS BLOB))<=8192), "
        "revision INTEGER NOT NULL CHECK(revision>=0), published_utc TEXT, "
        "CHECK((revision=0 AND published_utc IS NULL) OR "
        "(revision>0 AND published_utc IS NOT NULL))) STRICT",
        "CREATE TABLE categories (id TEXT PRIMARY KEY, name TEXT NOT NULL, name_key BLOB NOT NULL, "
        "revision INTEGER NOT NULL CHECK(revision>0), position INTEGER NOT NULL CHECK(position>=0), "
        "active INTEGER NOT NULL CHECK(active IN (0,1))) STRICT",
        "CREATE UNIQUE INDEX category_names ON categories(name_key) WHERE active=1",
        "CREATE UNIQUE INDEX category_positions ON categories(position) WHERE active=1",
        "CREATE TABLE items (id TEXT PRIMARY KEY, name TEXT NOT NULL, name_key BLOB NOT NULL, "
        "category_id TEXT NOT NULL REFERENCES categories(id), payload TEXT NOT NULL "
        "CHECK(length(CAST(payload AS BLOB))<=8192), captured_utc TEXT NOT NULL, "
        "rank INTEGER NOT NULL CHECK(rank>0), revision INTEGER NOT NULL CHECK(revision>0), "
        "trashed INTEGER NOT NULL CHECK(trashed IN (0,1)), deleted_utc TEXT, "
        + (
            "device_type TEXT NOT NULL CHECK(device_type IN ('Flagship','Note')), "
            if products
            else "device_type TEXT NOT NULL CHECK(device_type='Flagship'), "
        )
        + "deleted_category_name TEXT, "
        "CHECK((trashed=0 AND deleted_utc IS NULL AND deleted_category_name IS NULL) OR "
        "(trashed=1 AND deleted_utc IS NOT NULL AND deleted_category_name IS NOT NULL))) STRICT",
        "CREATE UNIQUE INDEX active_item_names ON items(device_type,name_key) WHERE trashed=0",
        "CREATE INDEX category_members ON items(category_id,trashed,rank DESC,id)",
        "CREATE INDEX item_lifecycle_order ON items(trashed,rank DESC,id)",
        "CREATE TABLE markers (id TEXT PRIMARY KEY, revision INTEGER NOT NULL CHECK(revision>0)) STRICT",
    )


def create_schema(connection, identity, *, products=False, connected_products=False):
    """Create record-oriented tables inside the caller's explicit transaction."""
    from .library_tag_records import schema_statements as tag_schema

    statements = schema_statements(products=products) + tag_schema()
    if connected_products:
        from .connected_library_schema import product_items_statement

        statements = tuple(
            product_items_statement() if statement.startswith("CREATE TABLE items ") else statement
            for statement in statements
        )
    for statement in statements:
        connection.execute(statement)
    connection.execute("INSERT INTO collection VALUES (1, ?, 0, 0, 1, 0)", (identity,))
    connection.execute("INSERT INTO library_metadata_schema VALUES(1,1)")
    from .rotation_records import initialize as initialize_rotations

    initialize_rotations(connection)
    connection.execute(
        "INSERT INTO playground VALUES (1, ?, 0, NULL)", (LogicalMessage.blank().to_json(),)
    )
    connection.execute(
        "INSERT INTO categories VALUES (?, 'Saved', ?, 1, 0, 1)",
        (SAVED_CATEGORY_ID, comparison_key("Saved").encode("utf-8")),
    )
