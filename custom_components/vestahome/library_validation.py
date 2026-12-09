"""Read-only bounded-memory semantic admission for the private Library candidate."""

import json
import sqlite3
import time

from .domain.library import _identity
from .library_database import LibraryDatabase, LibraryMetadata, LibraryStorageError
from .library_playground import read as read_playground
from .library_receipts import RECEIPT_WINDOW, decode_result
from .library_schema import PRODUCT_SCHEMA_VERSION, SCHEMA_VERSION, schema_statements
from .library_validation_receipts import REFERENCE_BATCH, validate_references
from .setup_work import validation_section

VALIDATION_SECONDS = 30
BATCH_SIZE = 64


def _require(condition):
    if not condition:
        raise LibraryStorageError("invalid_library_store")


def _rows(connection, sql):
    """Stream a scan without keeping a collection-size identity/payload cache."""
    cursor = connection.execute(sql)
    try:
        while batch := cursor.fetchmany(BATCH_SIZE):
            yield from batch
    finally:
        cursor.close()


def validate(records, *, catalog_text=None, catalog_version=None):
    """Validate one coherent read snapshot; no reset, migration or content writes."""
    connection = records.connection
    deadline = time.monotonic() + VALIDATION_SECONDS

    def check_deadline():
        if time.monotonic() >= deadline:
            raise LibraryStorageError("library_validation_incomplete")

    connection.set_progress_handler(lambda: int(time.monotonic() >= deadline), 1000)
    try:
        from .library_tag_records import schema_statements as tag_schema

        products = records.products
        expected = schema_statements(products=products) + tag_schema()
        version = PRODUCT_SCHEMA_VERSION if products else SCHEMA_VERSION
        if catalog_text is not None:
            from .connected_library_schema import (
                OPERATION_PRODUCT_VERSION,
            )
            from .connected_library_schema import (
                PRODUCT_SCHEMA_VERSION as CONNECTED_PRODUCT_VERSION,
            )
            from .library_catalog_schema import CATALOG_SCHEMA_VERSION, catalog_statements

            version = CATALOG_SCHEMA_VERSION if catalog_version is None else catalog_version
            product_connected = version in (CONNECTED_PRODUCT_VERSION, OPERATION_PRODUCT_VERSION)
            expected += catalog_statements(
                version=CATALOG_SCHEMA_VERSION if product_connected else version
            )
            if product_connected:
                from .connected_library_schema import NOTE_OPERATION_TABLE, product_items_statement

                expected = tuple(
                    product_items_statement()
                    if statement.startswith("CREATE TABLE items ")
                    else statement
                    for statement in expected
                )
                if version == CONNECTED_PRODUCT_VERSION:
                    expected += (NOTE_OPERATION_TABLE,)
            if version == 7 or product_connected:
                from .connected_library_schema import connected_statements, scoped_name_index

                expected = tuple(
                    scoped_name_index()
                    if statement.startswith("CREATE UNIQUE INDEX active_item_names ")
                    else statement
                    for statement in expected
                ) + connected_statements(operation_product=version == OPERATION_PRODUCT_VERSION)
        elif catalog_version is not None:
            raise LibraryStorageError("unsupported_library_schema")
        else:
            product_connected = False
        if version == 7 or product_connected:
            from .owned_merge_schema import STATEMENTS, present
            from .owned_merge_schema import validate as validate_merge

            if present(connection):
                with validation_section("merge"):
                    validate_merge(connection)
                expected += STATEMENTS
        from . import rotation_delivery_feed

        if rotation_delivery_feed.present(connection):
            rotation_delivery_feed.validate(connection)
            expected += (rotation_delivery_feed.STATEMENT,)
        if version == 7 or product_connected:
            from . import connected_board_savers

            if connected_board_savers.present(connection):
                connected_board_savers.validate(connection, check_deadline)
                expected += (connected_board_savers.STATEMENT,)
            from . import connected_board_deletions, rotation_history_savers

            if connected_board_deletions.present(connection):
                connected_board_deletions.validate(connection, check_deadline)
                expected += (connected_board_deletions.STATEMENT,)

            if rotation_history_savers.present(connection):
                rotation_history_savers.validate(connection, check_deadline)
                expected += (rotation_history_savers.STATEMENT,)
        with validation_section("base"):
            result = _validate(records, check_deadline, expected, version)
        from .library_tag_records import validate as validate_tags

        validate_tags(records, check_deadline)
        if catalog_text is not None:
            from .library_catalog_schema import validate_catalog_records

            with validation_section("catalog"):
                validate_catalog_records(records, catalog_text, check_deadline, version=version)
            if version == 7 or product_connected:
                from .connected_library_schema import validate_connected

                with validation_section("connected"):
                    validate_connected(records, check_deadline)
        check_deadline()
        return result
    except ValueError, TypeError, OverflowError, RecursionError, sqlite3.Error:
        # Preserve only the deliberate safe deadline code; no names/SQL/payloads.
        check_deadline()
        raise LibraryStorageError("invalid_library_store") from None
    finally:
        connection.set_progress_handler(None, 0)


def _validate(records, check_deadline, expected, version):
    from .library_records import category_metadata_fields

    connection = records.connection
    _require(
        connection.execute("SELECT 1 FROM sqlite_schema WHERE length(sql)>65536 LIMIT 1").fetchone()
        is None
    )
    _require(0 < len(expected) <= 128)
    objects = connection.execute(
        "SELECT sql FROM sqlite_schema WHERE sql IS NOT NULL AND name NOT GLOB 'sqlite_*' LIMIT ?",
        (len(expected) + 1,),
    ).fetchall()
    _require(len(objects) == len(expected) and {row[0] for row in objects} == set(expected))
    LibraryDatabase._metadata(connection, expected_version=version)
    read_playground(records)
    singleton, collection, generation, rank, count, sequence = connection.execute(
        "SELECT * FROM collection"
    ).fetchone()
    _require(singleton == 1 and min(generation, rank, sequence) >= 0 and count >= 1)
    _identity(collection)
    # Reject oversized text in SQL before point decoders materialize private rows.
    for table in ("categories", "items", "markers"):
        _require(
            connection.execute(f"SELECT 1 FROM {table} WHERE length(id)!=36 LIMIT 1").fetchone()
            is None
        )
    for table in ("categories", "items"):
        _require(
            connection.execute(
                f"SELECT 1 FROM {table} WHERE length(CAST(name AS BLOB))>320 OR length(name_key)>640 LIMIT 1"
            ).fetchone()
            is None
        )
    _require(
        connection.execute(
            "SELECT 1 FROM items WHERE length(CAST(payload AS BLOB))>8192 OR length(category_id)!=36 OR length(captured_utc)>40 OR length(deleted_utc)>40 OR length(CAST(deleted_category_name AS BLOB))>320 LIMIT 1"
        ).fetchone()
        is None
    )
    for left, right in (("categories", "items"), ("categories", "markers"), ("items", "markers")):
        _require(
            connection.execute(
                f"SELECT 1 FROM {left} a JOIN {right} b ON a.id=b.id LIMIT 1"
            ).fetchone()
            is None
        )
    positions = connection.execute(
        "SELECT count(*),min(position),max(position) FROM categories WHERE active=1"
    ).fetchone()
    _require(positions == (count, 0, count - 1))
    for row in _rows(
        connection, "SELECT id,name,revision,position,active,name_key FROM categories"
    ):
        check_deadline()
        category, position, active = category_metadata_fields(row)
        _require(position >= 0 and (active or category.revision >= 2))
    _require(
        connection.execute(
            "SELECT 1 FROM items i JOIN categories c ON c.id=i.category_id WHERE i.trashed=0 AND c.active=0 LIMIT 1"
        ).fetchone()
        is None
    )
    from .library_validation_items import validate_items

    with validation_section("item_rows"):
        validate_items(records, check_deadline, rank)
    for identity, revision in _rows(connection, "SELECT id,revision FROM markers"):
        check_deadline()
        _identity(identity)
        _require(type(revision) is int and revision >= 1)
    _require(
        connection.execute(
            "SELECT 1 FROM receipts WHERE length(nonce)!=36 OR length(fingerprint)!=32 OR length(CAST(result AS BLOB))>2048 LIMIT 1"
        ).fetchone()
        is None
    )
    receipts = connection.execute(
        "SELECT sequence,nonce,fingerprint,result FROM receipts ORDER BY sequence LIMIT ?",
        (RECEIPT_WINDOW + 1,),
    ).fetchall()
    _require(len(receipts) == min(sequence, RECEIPT_WINDOW))
    references = []
    for expected, (actual, nonce, fingerprint, payload) in enumerate(
        receipts, max(1, sequence - RECEIPT_WINDOW + 1)
    ):
        check_deadline()
        _require(actual == expected and type(fingerprint) is bytes and len(fingerprint) == 32)
        _identity(nonce)
        if payload is not None:
            _require(type(payload) is str and len(payload.encode("utf-8")) <= 2048)
            outcome = decode_result(payload)
            _require(outcome.generation <= generation)
            _require(
                json.dumps(
                    [outcome.generation, outcome.references, outcome.affected],
                    separators=(",", ":"),
                )
                == payload
            )
            for identity, revision in outcome.references:
                references.append((identity, revision))
                if len(references) == REFERENCE_BATCH:
                    validate_references(connection, references, version, check_deadline)
                    references.clear()
    if references:
        validate_references(connection, references, version, check_deadline)
    return LibraryMetadata(collection, generation)
