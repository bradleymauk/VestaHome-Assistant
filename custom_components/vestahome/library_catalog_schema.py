"""Fresh-file schema-six catalog initialization, never migration or registration.

The caller owns a fresh file, same-thread connection and explicit transaction.
Original logical payloads remain package-owned; SQL stores only the authenticated
registry and local overlays. The standalone schema-four owner remains unchanged.
"""

import hashlib
from functools import lru_cache

from .domain._library_names import SAVED_CATEGORY_ID
from .domain.graphic_catalog import parse_catalog
from .domain.library_names import comparison_key
from .library_database import APPLICATION_ID, LibraryStorageError, _identity, _off_loop
from .library_schema import create_schema

CATALOG_SCHEMA_VERSION = 6
CATALOG_ID = "vestahome-flagship-graphics"


def catalog_statements(*, version=CATALOG_SCHEMA_VERSION):
    """Exact candidate extension; original payloads are deliberately not columns."""
    if type(version) is not int or version not in (5, CATALOG_SCHEMA_VERSION, 7):
        raise LibraryStorageError("unsupported_library_schema")
    statements = (
        "CREATE TABLE catalog_state (singleton INTEGER PRIMARY KEY CHECK(singleton=1), "
        "catalog_id TEXT NOT NULL, revision INTEGER NOT NULL CHECK(revision>0), "
        "manifest_sha256 BLOB NOT NULL CHECK(length(manifest_sha256)=32)) STRICT",
        "CREATE TABLE catalog_assets (id TEXT PRIMARY KEY, preset_key TEXT NOT NULL UNIQUE, "
        "name TEXT NOT NULL, name_key BLOB NOT NULL, category_id TEXT NOT NULL REFERENCES categories(id), "
        "default_rank INTEGER NOT NULL CHECK(default_rank>0)) STRICT",
        "CREATE UNIQUE INDEX catalog_names ON catalog_assets(name_key)",
        "CREATE TABLE catalog_overlays (id TEXT PRIMARY KEY REFERENCES catalog_assets(id), "
        "revision INTEGER NOT NULL CHECK(revision>0), category_id TEXT NOT NULL REFERENCES categories(id), "
        "rank INTEGER NOT NULL CHECK(rank>0), hidden INTEGER NOT NULL CHECK(hidden IN (0,1)), "
        "purged INTEGER NOT NULL CHECK(purged IN (0,1)), replacement_id TEXT UNIQUE REFERENCES items(id), "
        "CHECK(purged<=hidden AND (replacement_id IS NULL OR hidden=1))) STRICT",
        "CREATE INDEX catalog_category_order ON catalog_overlays(category_id,hidden,rank DESC,id)",
        "CREATE TABLE catalog_deletions (id TEXT PRIMARY KEY REFERENCES catalog_assets(id), deleted_utc TEXT NOT NULL) STRICT",
    )
    return statements if version >= CATALOG_SCHEMA_VERSION else statements[:-1]


def baseline(text):
    """Parse the complete logical baseline before deriving any registry metadata."""
    if type(text) is not str:
        # Preserve the parser's safe error for unhashable/non-string inputs.
        return parse_catalog(text)
    return _immutable_baseline(text)


@lru_cache(maxsize=2)
def _immutable_baseline(text):
    # The admitted graph is deeply immutable. Never cache overlays, database
    # generations or access decisions; bound retained source texts as well.
    catalog = parse_catalog(text)
    return catalog, hashlib.sha256(text.encode("utf-8")).digest()


def asset_row(asset, rank):
    return (
        asset.identity,
        asset.preset_key,
        asset.name,
        comparison_key(asset.name).encode("utf-8"),
        asset.category_id,
        rank,
    )


def initialize_catalog_candidate(connection, text, collection_id, *, products=False):
    """Initialize only an empty explicitly owned transaction, never an old store.

    No COMMIT, path creation, upgrade, reset or fallback is performed here. The
    caller must roll back after any failure and verify before committing.
    """
    _off_loop()
    catalog, digest = baseline(text)
    identity = _identity(collection_id)
    if (
        not connection.in_transaction
        or connection.execute("PRAGMA application_id").fetchone() != (0,)
        or connection.execute("PRAGMA user_version").fetchone() != (0,)
        or connection.execute("SELECT 1 FROM sqlite_schema LIMIT 1").fetchone() is not None
        or connection.execute("PRAGMA foreign_keys").fetchone() != (1,)
        or connection.execute("PRAGMA trusted_schema").fetchone() != (0,)
    ):
        raise LibraryStorageError("catalog_candidate_requires_fresh_transaction")
    create_schema(connection, identity, products=products, connected_products=products)
    for statement in catalog_statements():
        connection.execute(statement)
    count = len(catalog.categories)
    connection.execute("UPDATE categories SET position=? WHERE id=?", (count, SAVED_CATEGORY_ID))
    for position, category in enumerate(catalog.categories):
        connection.execute(
            "INSERT INTO categories VALUES (?,?,?,1,?,1)",
            (
                category.identity,
                category.name,
                comparison_key(category.name).encode("utf-8"),
                position,
            ),
        )
    connection.execute(
        "INSERT INTO catalog_state VALUES (1,?,?,?)", (CATALOG_ID, catalog.revision, digest)
    )
    for index, asset in enumerate(catalog.assets):
        rank = len(catalog.assets) - index
        connection.execute(
            "INSERT INTO catalog_assets VALUES (?,?,?,?,?,?)", asset_row(asset, rank)
        )
        connection.execute(
            "INSERT INTO catalog_overlays VALUES (?,1,?,?,0,0,NULL)",
            (asset.identity, asset.category_id, rank),
        )
    connection.execute(
        "UPDATE collection SET category_count=?,next_order=? WHERE singleton=1",
        (count + 1, len(catalog.assets)),
    )
    connection.execute(f"PRAGMA application_id={APPLICATION_ID}")
    connection.execute(f"PRAGMA user_version={CATALOG_SCHEMA_VERSION}")


def validate_catalog_records(records, text, check_deadline, *, version=CATALOG_SCHEMA_VERSION):
    """Extend the full existing read-only validator; fixed-size registry only."""
    catalog, digest = baseline(text)
    connection = records.connection
    from .library_records import _timestamp

    if version >= CATALOG_SCHEMA_VERSION:
        for identity, timestamp in connection.execute(
            "SELECT id,deleted_utc FROM catalog_deletions"
        ):
            check_deadline()
            _identity(identity)
            _timestamp(timestamp)

    def require(condition):
        if not condition:
            raise LibraryStorageError("invalid_library_store")

    require(
        connection.execute(
            "SELECT 1 FROM catalog_state WHERE length(catalog_id)>80 OR length(manifest_sha256)!=32 LIMIT 1"
        ).fetchone()
        is None
    )
    require(
        connection.execute(
            "SELECT 1 FROM catalog_overlays WHERE length(id)!=36 OR length(category_id)!=36 OR (replacement_id IS NOT NULL AND length(replacement_id)!=36) LIMIT 1"
        ).fetchone()
        is None
    )
    require(
        connection.execute("SELECT * FROM catalog_state LIMIT 2").fetchall()
        == [(1, CATALOG_ID, catalog.revision, digest)]
    )
    require(
        connection.execute("SELECT count(*) FROM catalog_assets").fetchone()
        == (len(catalog.assets),)
    )
    require(
        connection.execute("SELECT count(*) FROM catalog_overlays").fetchone()
        == (len(catalog.assets),)
    )
    for table in ("categories", "items", "markers"):
        require(
            connection.execute(
                f"SELECT 1 FROM catalog_assets a JOIN {table} b ON a.id=b.id LIMIT 1"
            ).fetchone()
            is None
        )
    require(
        connection.execute(
            "SELECT 1 FROM catalog_assets WHERE length(id)!=36 OR length(preset_key)>80 OR "
            "length(CAST(name AS BLOB))>320 OR length(name_key)>640 OR length(category_id)!=36 LIMIT 1"
        ).fetchone()
        is None
    )
    rank_limit = connection.execute("SELECT next_order FROM collection").fetchone()[0]
    # Both registries have already passed their fixed manifest cardinality check.
    # Read the same scalar rows together; the per-asset and link checks stay below.
    rows = {
        row[0]: (row[:6], row[6:])
        for row in connection.execute(
            "SELECT a.id,a.preset_key,a.name,a.name_key,a.category_id,a.default_rank,"
            "o.revision,o.category_id,o.rank,o.hidden,o.purged,o.replacement_id "
            "FROM catalog_assets a JOIN catalog_overlays o ON o.id=a.id"
        )
    }
    for index, asset in enumerate(catalog.assets):
        check_deadline()
        stored_asset, overlay = rows.get(asset.identity, (None, None))
        require(stored_asset == asset_row(asset, len(catalog.assets) - index))
        revision, category, rank, hidden, purged, linked = overlay
        require(
            revision >= 1
            and 1 <= rank <= rank_limit
            and hidden in (0, 1)
            and purged in (0, 1)
            and purged <= hidden
        )
        _, _, active = records.category_state(category)
        require(hidden or active)
        if linked is not None:
            item = records.item(linked)
            require(hidden == 1 and comparison_key(item.name) == comparison_key(asset.name))
    require(
        connection.execute(
            "SELECT 1 FROM items i JOIN catalog_assets a ON i.name_key=a.name_key "
            "JOIN catalog_overlays o ON o.id=a.id WHERE i.trashed=0 AND "
            "(o.replacement_id IS NULL OR o.replacement_id!=i.id) LIMIT 1"
        ).fetchone()
        is None
    )
