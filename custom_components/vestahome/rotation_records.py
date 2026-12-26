"""Saved-rotation records and derived indexes inside the existing Library transaction."""

from dataclasses import replace
from uuid import UUID

from .domain import rotation_json
from .domain.library import LibraryError
from .domain.library_names import comparison_key, normalize_name
from .domain.saved_rotation import ROOT_ID, RotationMetadata, SavedRotation, SavedRotationDecoder
from .library_database import LibraryStorageError
from .library_recent import rotation_ticks
from .library_records import metadata_assignments
from .library_tag_records import checked_tags, read_rotation_tags, tag_table, write_rotation_tags

MUTATION_LIMIT = 240 * 1024
METADATA_COLUMNS = (
    "r.id,r.category_id,r.revision,r.owner_group,r.private,r.created_utc,r.name,r.deleted,"
    "r.product,r.deleted_utc,r.entry_count,r.definition_bytes,r.name_key"
)
SAVED_ROWS = (
    "rotations r LEFT JOIN rotation_definitions d ON d.rotation_id=r.id AND d.product=r.product"
)
SAVED_ROW_COLUMNS = METADATA_COLUMNS + ",d.payload"


class ActiveRotationNames:
    """One product and effective owner, including aliases, in the caller's transaction."""

    def __init__(self, connection, product, groups):
        self.connection = connection
        owners = tuple(group or "" for group in groups)
        self.parameters = (product, *owners)
        placeholders = ",".join("?" for _ in owners)
        # Match the partial unique index, including the unowned namespace.
        self.scope = f"deleted=0 AND product=? AND COALESCE(owner_group,'') IN ({placeholders})"

    def matches(self, key, *, excluding=None):
        # A second match across aliases prevents disclosing an ambiguous overwrite target.
        rows = self.connection.execute(
            f"SELECT id FROM rotations WHERE {self.scope} AND name_key=? AND id IS NOT ? LIMIT 2",
            (*self.parameters, key.encode("utf-8"), excluding),
        )
        return tuple(identity for (identity,) in rows)

    def occupied(self, key):
        return bool(self.matches(key))

    def count(self):
        return self.connection.execute(
            f"SELECT COUNT(*) FROM rotations WHERE {self.scope}", self.parameters
        ).fetchone()[0]


def schema_statements():
    from .rotation_run_records import SOURCE_RETIREMENTS

    recent = rotation_ticks("COALESCE(deleted_utc,created_utc)")
    # A changed source index or replaced definition retires the content proof.
    # Only the complete content writer can re-establish it, in the same transaction.
    invalidate = tuple(
        f"CREATE TRIGGER invalidate_{table}_{action} AFTER {action} ON {table} "
        f"BEGIN UPDATE rotations SET definition_bytes=0 WHERE id IN ({keys}) "
        "AND definition_bytes<>0; END"
        for table in ("rotation_sources", "rotation_definitions")
        for action, keys in (
            ("INSERT", "NEW.rotation_id"),
            ("DELETE", "OLD.rotation_id"),
            ("UPDATE", "OLD.rotation_id,NEW.rotation_id"),
        )
    )
    return (
        SOURCE_RETIREMENTS,
        "CREATE INDEX rotation_retirement_generation ON rotation_source_retirements(generation)",
        "CREATE TABLE rotation_history_registration(singleton INTEGER PRIMARY KEY CHECK(singleton=1),store_id TEXT NOT NULL CHECK(length(store_id)=36)) STRICT",
        "CREATE TABLE rotation_categories(id TEXT PRIMARY KEY,name TEXT NOT NULL,name_key BLOB NOT NULL,parent_id TEXT REFERENCES rotation_categories(id),revision INTEGER NOT NULL CHECK(revision>0)) STRICT",
        "CREATE UNIQUE INDEX rotation_category_names ON rotation_categories(parent_id,name_key)",
        "CREATE TABLE rotations(id TEXT PRIMARY KEY,category_id TEXT NOT NULL REFERENCES rotation_categories(id),"
        "revision INTEGER NOT NULL CHECK(revision>0),owner_group TEXT,private INTEGER NOT NULL CHECK(private IN (0,1)),"
        "created_utc TEXT NOT NULL,name TEXT NOT NULL CHECK(length(CAST(name AS BLOB)) BETWEEN 1 AND 320),"
        "creator TEXT,lineage TEXT NOT NULL,name_key BLOB NOT NULL,deleted INTEGER NOT NULL CHECK(deleted IN (0,1)),"
        "deleted_utc TEXT,entry_count INTEGER NOT NULL CHECK(entry_count>=0),"
        f"definition_bytes INTEGER NOT NULL CHECK(definition_bytes BETWEEN 0 AND {rotation_json.MAX_CHARACTERS}),"
        "product TEXT NOT NULL CHECK(product IN ('Flagship','Note')),"
        f"recent_ticks INTEGER GENERATED ALWAYS AS ({recent}) STORED NOT NULL,"
        "CHECK(private=0 OR owner_group IS NOT NULL),CHECK(deleted=(deleted_utc IS NOT NULL)),"
        "UNIQUE(id,product)) STRICT",
        "CREATE TABLE rotation_definitions(rotation_id TEXT PRIMARY KEY,product TEXT NOT NULL,"
        "payload TEXT NOT NULL CHECK(json_type(payload,'$.tags') IS NULL) "
        f"CHECK(length(CAST(payload AS BLOB)) BETWEEN 1 AND {rotation_json.MAX_CHARACTERS}) "
        "CHECK(json_type(payload,'$.entries') IS 'array'),"
        "CHECK((product='Flagship' AND json_type(payload,'$.product') IS NULL) OR "
        "(product='Note' AND json_extract(payload,'$.product') IS 'Note')),"
        "FOREIGN KEY(rotation_id,product) REFERENCES rotations(id,product) ON DELETE CASCADE) STRICT",
        "CREATE INDEX rotation_product_members ON rotations(product,deleted,id)",
        "CREATE INDEX rotation_category_members ON rotations(category_id,product,deleted,id)",
        "CREATE INDEX rotation_product_recent ON rotations(product,deleted,recent_ticks DESC,id)",
        "CREATE INDEX rotation_category_recent ON rotations(category_id,product,deleted,recent_ticks DESC,id)",
        "CREATE UNIQUE INDEX rotation_names ON rotations(product,COALESCE(owner_group,''),name_key) WHERE deleted=0",
        "CREATE TABLE rotation_sources(rotation_id TEXT NOT NULL REFERENCES rotations(id) ON DELETE CASCADE,entry_id TEXT NOT NULL,source_id TEXT NOT NULL,PRIMARY KEY(rotation_id,entry_id)) STRICT",
        "CREATE INDEX rotation_source_lookup ON rotation_sources(source_id,rotation_id)",
        *invalidate,
        tag_table("rotation_tag_keys", "rotation_id", "rotations"),
        "CREATE INDEX rotation_tag_lookup ON rotation_tag_keys(tag_key,rotation_id)",
    )


def initialize(connection):
    connection.execute(
        "INSERT INTO rotation_categories VALUES(?,?,?,NULL,1)",
        (ROOT_ID, "Rotations", comparison_key("Rotations").encode("utf-8")),
    )


def read(records, identity, *, product="Flagship"):
    scope = " AND r.product=?" if product is not None else ""
    row = records.connection.execute(
        f"SELECT {SAVED_ROW_COLUMNS} FROM {SAVED_ROWS} WHERE r.id=?{scope}",
        (identity,) if product is None else (identity, product),
    ).fetchone()
    if row is None:
        raise LibraryError("unknown_rotation")
    return decode_saved_row(row, read_rotation_tags(records.connection, identity))


def read_metadata(records, identity, *, product):
    return read_metadata_batch(records, (identity,), product=product)[0]


def read_metadata_batch(records, identities, *, product):
    """Check the entire bounded selection before its first update, in review order."""
    marks = ",".join("?" for _ in identities)
    rows = {
        row[0]: row
        for row in records.connection.execute(
            f"SELECT {METADATA_COLUMNS} FROM rotations r WHERE r.id IN ({marks}) AND r.product=?",
            (*identities, product),
        )
    }
    if len(rows) != len(identities):
        raise LibraryError("unknown_rotation")
    tags = {identity: [] for identity in identities}
    for identity, key, display, slot in records.connection.execute(
        f"SELECT rotation_id,tag_key,display,slot FROM rotation_tag_keys WHERE rotation_id IN ({marks})",
        identities,
    ):
        tags[identity].append((key, display, slot))
    return [decode_metadata(rows[key], checked_tags(tags[key])) for key in identities]


def decode_metadata(row, tags):
    try:
        if (
            row[2] < 1
            or row[4] not in (0, 1)
            or row[7] not in (0, 1)
            or comparison_key(row[6]).encode("utf-8") != row[12]
        ):
            raise ValueError()
        return RotationMetadata(
            row[0],
            row[6],
            row[1],
            tags,
            bool(row[4]),
            row[3],
            row[2],
            row[5],
            bool(row[7]),
            row[9],
            row[8],
            row[10],
            row[11],
        )
    except ValueError, TypeError:
        raise LibraryStorageError("invalid_library_store") from None


def decode_saved_row(row, tags, *, decoder=None):
    metadata = decode_metadata(row, tags)
    try:
        payload = row[13]
        if type(payload) is not str or len(payload.encode("utf-8")) != metadata.definition_bytes:
            raise ValueError()
        decoder = decoder or SavedRotationDecoder(product=metadata.product)
        definition = decoder.definition(payload)
        if (
            definition.product != metadata.product
            or len(definition.entries) != metadata.entry_count
        ):
            raise ValueError()
        return SavedRotation(
            metadata.id,
            metadata.name,
            definition,
            metadata.category_id,
            tags,
            metadata.private,
            metadata.owner_group,
            metadata.revision,
            metadata.created_utc,
            metadata.deleted,
            metadata.deleted_utc,
        )
    except ValueError, TypeError, KeyError, RecursionError, OverflowError:
        raise LibraryStorageError("invalid_library_store") from None


def write(records, value, *, creator, lineage):
    """Replace admitted content and its source evidence inside the Library transaction."""
    if type(value) is not SavedRotation or value.revision < 1:
        raise LibraryError("invalid_saved_rotation")
    product = value.definition.product
    encoded = rotation_json.to_json(value.definition)
    # Validate the nested document bound also enforced by portable content readers.
    if (
        rotation_json.from_data(rotation_json.object_from_json(encoded), product=product)
        != value.definition
    ):
        raise LibraryStorageError("invalid_library_store")
    connection = records.connection
    changed = connection.execute(
        "INSERT INTO rotations(id,category_id,revision,owner_group,private,created_utc,name,creator,lineage,"
        "name_key,deleted,deleted_utc,product,entry_count,definition_bytes) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,0) ON CONFLICT(id) DO UPDATE SET "
        "category_id=excluded.category_id,revision=excluded.revision,owner_group=excluded.owner_group,"
        "private=excluded.private,created_utc=excluded.created_utc,name=excluded.name,name_key=excluded.name_key,"
        "deleted=excluded.deleted,deleted_utc=excluded.deleted_utc,entry_count=excluded.entry_count,"
        "definition_bytes=0 WHERE rotations.product=excluded.product",
        (
            value.id,
            value.category_id,
            value.revision,
            value.owner_group,
            int(value.private),
            value.created_utc,
            value.name,
            creator,
            lineage,
            comparison_key(value.name).encode("utf-8"),
            int(value.deleted),
            value.deleted_utc,
            product,
            len(value.definition.entries),
        ),
    )
    if changed.rowcount != 1:
        raise LibraryStorageError("invalid_library_store")
    changed = connection.execute(
        "INSERT INTO rotation_definitions(rotation_id,product,payload) VALUES(?,?,?) "
        "ON CONFLICT(rotation_id) DO UPDATE SET payload=excluded.payload "
        "WHERE rotation_definitions.product=excluded.product",
        (value.id, product, encoded),
    )
    if changed.rowcount != 1:
        raise LibraryStorageError("invalid_library_store")
    connection.execute("DELETE FROM rotation_sources WHERE rotation_id=?", (value.id,))
    sources = connection.executemany(
        "INSERT INTO rotation_sources VALUES(?,?,?)",
        ((value.id, str(entry.id), str(entry.board_id)) for entry in value.definition.entries),
    )
    if sources.rowcount != len(value.definition.entries):
        raise LibraryStorageError("invalid_library_store")
    write_rotation_tags(connection, value.id, value.tags)
    sealed = connection.execute(
        "UPDATE rotations SET definition_bytes=? WHERE id=? AND revision=? AND definition_bytes=0",
        (len(encoded), value.id, value.revision),
    )
    if sealed.rowcount != 1:
        raise LibraryStorageError("invalid_library_store")
    records.changed = True
    return value


def write_metadata(records, previous, value, *, limit=MUTATION_LIMIT):
    """Edit the exact reviewed row, leaving content and source evidence untouched."""
    if (
        type(previous) is not RotationMetadata
        or type(value) is not RotationMetadata
        or value.revision != previous.revision + 1
        or any(
            getattr(value, key) != getattr(previous, key)
            for key in (
                "id",
                "owner_group",
                "private",
                "created_utc",
                "product",
                "entry_count",
                "definition_bytes",
            )
        )
    ):
        raise LibraryError("invalid_saved_rotation")
    if value.wire_size() > limit:
        raise LibraryError("rotation_too_large")
    previous_key = comparison_key(previous.name).encode("utf-8")
    assignments, parameters = metadata_assignments(previous, value, previous_key=previous_key)
    if value.deleted != previous.deleted:
        assignments.append("deleted=?")
        parameters.append(int(value.deleted))
    if value.deleted_utc != previous.deleted_utc:
        assignments.append("deleted_utc=?")
        parameters.append(value.deleted_utc)
    changed = records.connection.execute(
        f"UPDATE rotations SET {','.join(assignments)} "
        "WHERE id=? AND revision=? AND name_key=? AND category_id=? AND product=? AND definition_bytes=?",
        (
            *parameters,
            value.id,
            previous.revision,
            previous_key,
            previous.category_id,
            previous.product,
            previous.definition_bytes,
        ),
    )
    if changed.rowcount != 1:
        raise LibraryStorageError("invalid_library_store")
    if previous.tags != value.tags:
        write_rotation_tags(records.connection, value.id, value.tags)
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
        value = read(records, rotation_id, product=None)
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
    from .domain.rotation_json import identity as validate_identity
    from .rotation_run_records import validate_source_retirements

    validate_source_retirements(records, check)
    registration = records.connection.execute(
        "SELECT store_id FROM rotation_history_registration WHERE singleton=1"
    ).fetchone()
    if registration is not None:
        validate_identity(registration[0])
    # Lifecycle/private changes share the same SQL owner; playback owners will
    # fence their captured runs separately rather than replay these edits.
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
    from .rotation_validation import validate_rows

    validate_rows(records, check)


def source_became_private(records, identity, owner):
    rows = records.connection.execute(
        "SELECT DISTINCT rotation_id FROM rotation_sources WHERE source_id=?", (identity,)
    ).fetchall()
    for (rotation_id,) in rows:
        value = read(records, rotation_id, product=None)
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
