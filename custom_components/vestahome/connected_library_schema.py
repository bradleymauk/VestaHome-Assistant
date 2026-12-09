"""Schema definitions for the role-bound Library and its product extension."""

from .domain.connected_access import COLOR_FIELD, group_identity
from .domain.connected_ownership import Ownership
from .library_catalog_schema import initialize_catalog_candidate
from .library_database import LibraryStorageError
from .library_records import _timestamp
from .library_validation_pages import metadata_rows

SCHEMA_VERSION = 7
PRODUCT_SCHEMA_VERSION = 9
OPERATION_PRODUCT_VERSION = 10
OPERATION_PRODUCT_COLUMN = (
    "product TEXT NOT NULL DEFAULT 'Flagship' CHECK(product IN ('Flagship','Note'))"
)
NOTE_OPERATION_TABLE = (
    "CREATE TABLE note_library_operations (sequence INTEGER PRIMARY KEY "
    "REFERENCES connected_operations(sequence) ON DELETE CASCADE) STRICT"
)


def product_items_statement():
    """Match SQLite's canonical spelling after the checked table rename."""
    from .library_schema import schema_statements

    return next(
        statement.replace("CREATE TABLE items ", 'CREATE TABLE "items" ', 1)
        for statement in schema_statements(products=True)
        if statement.startswith("CREATE TABLE items ")
    )


def scoped_name_index():
    # Uniqueness is checked in the owning IMMEDIATE transaction over stable
    # ownership. A global unique index cannot represent lossless link collisions.
    return "CREATE INDEX active_item_names ON items(device_type,name_key) WHERE trashed=0"


def connected_statements(*, operation_product=False):
    return (
        "CREATE TABLE item_ownership (id TEXT PRIMARY KEY REFERENCES items(id) ON DELETE CASCADE, "
        "owner_group TEXT,creator_computer TEXT,private INTEGER NOT NULL CHECK(private IN (0,1)),"
        "lineage TEXT NOT NULL,CHECK((owner_group IS NULL AND creator_computer IS NULL AND private=0) "
        "OR (owner_group IS NOT NULL AND creator_computer IS NOT NULL))) STRICT",
        "CREATE INDEX ownership_groups ON item_ownership(owner_group,private,id)",
        "CREATE INDEX ownership_lineage ON item_ownership(lineage,id)",
        "CREATE TABLE connected_operations (sequence INTEGER PRIMARY KEY REFERENCES receipts(sequence) ON DELETE CASCADE,"
        "actor BLOB NOT NULL CHECK(length(actor)=32),policy_revision INTEGER NOT NULL CHECK(policy_revision>=0),"
        "generation INTEGER NOT NULL CHECK(generation>=0),warning INTEGER NOT NULL CHECK(warning IN (0,1))"
        + (", " + OPERATION_PRODUCT_COLUMN if operation_product else "")
        + ") STRICT",
    )


def initialize(connection, text, collection_id, *, products=False, operation_product=False):
    """Only an empty, explicitly owned transaction; caller owns rollback/commit."""
    initialize_catalog_candidate(connection, text, collection_id, products=products)
    connection.execute("DROP INDEX active_item_names")
    connection.execute(scoped_name_index())
    for statement in connected_statements(operation_product=operation_product):
        connection.execute(statement)
    if products and not operation_product:
        connection.execute(NOTE_OPERATION_TABLE)
    version = (
        OPERATION_PRODUCT_VERSION
        if operation_product
        else (PRODUCT_SCHEMA_VERSION if products else SCHEMA_VERSION)
    )
    connection.execute(f"PRAGMA user_version={version}")


def validate_connected(records, check_deadline):
    connection = records.connection

    def require(condition):
        if not condition:
            raise LibraryStorageError("invalid_library_store")

    require(
        connection.execute(
            "SELECT 1 FROM items i LEFT JOIN item_ownership o ON o.id=i.id WHERE o.id IS NULL LIMIT 1"
        ).fetchone()
        is None
    )
    for identity, owner, creator, private, lineage in metadata_rows(
        connection,
        "item_ownership",
        ("id", "owner_group", "creator_computer", "private", "lineage"),
    ):
        check_deadline()
        require(group_identity(identity) and private in (0, 1))
        # Ownership freshly validates lineage, owner and creator together. Do not
        # parse those same canonical identities twice inside this row admission.
        Ownership(owner, creator, bool(private), lineage)
    require(
        connection.execute(
            # Per-column equality within each lineage is equivalent to the
            # previous pairwise IS NOT check, including mixtures with NULL.
            "SELECT 1 FROM item_ownership GROUP BY lineage HAVING "
            "MIN(owner_group) IS NOT MAX(owner_group) OR COUNT(owner_group) NOT IN (0,COUNT(*)) OR "
            "MIN(creator_computer) IS NOT MAX(creator_computer) "
            "OR COUNT(creator_computer) NOT IN (0,COUNT(*)) LIMIT 1"
        ).fetchone()
        is None
    )
    require(
        connection.execute(
            "SELECT 1 FROM receipts r LEFT JOIN connected_operations o ON o.sequence=r.sequence "
            "WHERE o.sequence IS NULL LIMIT 1"
        ).fetchone()
        is None
    )
    for _sequence, actor, revision, generation, warning in connection.execute(
        "SELECT sequence,actor,policy_revision,generation,warning FROM connected_operations"
    ):
        check_deadline()
        require(
            type(actor) is bytes
            and len(actor) == 32
            and revision >= 0
            and generation >= 0
            and warning in (0, 1)
        )
    row = connection.execute(
        "SELECT o.category_id,o.hidden,o.purged,o.replacement_id,a.category_id "
        "FROM catalog_overlays o JOIN catalog_assets a ON a.id=o.id WHERE o.id=?",
        (COLOR_FIELD,),
    ).fetchone()
    require(row is not None and row[0] == row[4] and row[1:4] == (0, 0, None))
    for (timestamp,) in connection.execute("SELECT deleted_utc FROM catalog_deletions"):
        _timestamp(timestamp)
