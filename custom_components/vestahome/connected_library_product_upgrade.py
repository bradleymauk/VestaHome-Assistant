"""Schema-nine Library owner and verified copy upgrade from schema seven."""

import os
import sqlite3
import tempfile
from contextlib import closing, contextmanager
from contextvars import ContextVar
from pathlib import Path

from .connected_library_records import ConnectedRecords
from .connected_library_repository import ConnectedLibraryRepository
from .connected_library_schema import (
    NOTE_OPERATION_TABLE,
    OPERATION_PRODUCT_COLUMN,
    OPERATION_PRODUCT_VERSION,
    PRODUCT_SCHEMA_VERSION,
    product_items_statement,
)
from .domain.library import LibraryError
from .library_database import (
    BACKUP_TIMEOUT_SECONDS,
    LibraryDatabase,
    LibraryStorageError,
    _off_loop,
)

_product_scope = ContextVar("connected_library_product_scope", default="Flagship")


class ProductConnectedLibraryCandidate(ConnectedLibraryRepository):
    """Role-bound owner with product-scoped reads and mutations."""

    def __init__(self, path, text, *, operation_product=False):
        super().__init__(path, text)
        self.operation_product = operation_product
        self.schema_version = (
            OPERATION_PRODUCT_VERSION if operation_product else PRODUCT_SCHEMA_VERSION
        )

    def _records(self, connection, generation):
        return ConnectedRecords(connection, generation, products=True)

    def create_fresh(self):
        raise LibraryStorageError("unsupported_library_schema")

    def _refresh_scope(self):
        return "note_library" if _product_scope.get() == "Note" else super()._refresh_scope()

    @contextmanager
    def note_scope(self):
        scope = _product_scope.set("Note")
        try:
            yield
        finally:
            _product_scope.reset(scope)

    def _run_authorized_transaction(self, operation, access, *, write, before_commit):
        product = _product_scope.get()

        def scoped(catalog):
            connection = catalog.connection
            catalog.records.product_scope = product
            connection.create_function(
                "shared_category", 0, lambda: catalog.records.shared_category
            )
            connection.execute(
                f"CREATE TEMP VIEW items AS SELECT * FROM main.items WHERE device_type='{product}'"
                " UNION ALL SELECT * FROM main.items"
                f" WHERE category_id=shared_category() AND device_type<>'{product}'"
            )
            connection.execute(
                "CREATE TEMP VIEW item_ownership AS SELECT o.* FROM main.item_ownership o "
                "JOIN temp.items i ON i.id=o.id"
            )
            if write:
                _protect_product_writes(connection, product)
            try:
                return operation(catalog)
            except sqlite3.IntegrityError as error:
                if str(error) == "library_product_boundary":
                    raise LibraryError("invalid_operation") from None
                raise

        return super()._run_authorized_transaction(
            scoped, access, write=write, before_commit=before_commit
        )


def _protect_product_writes(connection, product):
    # The view scopes every unqualified read, including mutation reviews and
    # deltas. Main-table writes keep native SQL semantics and have a separate
    # guard for bulk statements and shared categories.
    for table, predicate in (
        ("items", "{row}.device_type<>'" + product + "'"),
        (
            "item_ownership",
            "EXISTS (SELECT 1 FROM main.items i WHERE i.id={row}.id AND i.device_type<>'"
            + product
            + "')",
        ),
    ):
        for action, rows in (
            ("INSERT", ("NEW",)),
            ("UPDATE", ("OLD", "NEW")),
            ("DELETE", ("OLD",)),
        ):
            condition = " OR ".join(predicate.format(row=row) for row in rows)
            if table == "items" and action == "UPDATE":
                condition = (
                    f"({condition}) AND (OLD.category_id IS NOT shared_category() "
                    "OR OLD.device_type<>NEW.device_type)"
                )
            connection.execute(
                f"CREATE TEMP TRIGGER protect_{table}_{action} BEFORE {action} ON main.{table} "
                f"WHEN {condition} BEGIN SELECT RAISE(ABORT,'library_product_boundary'); END"
            )
    connection.execute(
        "CREATE TEMP TRIGGER protect_product_category "
        "BEFORE UPDATE OF active ON main.categories WHEN NEW.active=0 "
        "AND OLD.id IS NOT shared_category() AND EXISTS ("
        f"SELECT 1 FROM main.items i WHERE i.category_id=OLD.id AND i.device_type<>'{product}') "
        "BEGIN SELECT RAISE(ABORT,'library_product_boundary'); END"
    )


def copy_product_candidate(
    source, destination, text, *, _before_commit=None, operation_product=False
):
    """Verify, upgrade and publish a separate copy without changing the source."""
    _off_loop()
    source_owner = (
        ProductConnectedLibraryCandidate if operation_product else ConnectedLibraryRepository
    )
    original = source_owner(source, text)
    target = LibraryDatabase(destination)
    destination = target._path
    try:
        with tempfile.TemporaryDirectory(dir=destination.parent) as directory:
            workspace = Path(directory) / "library.sqlite3"
            original.database._backup(
                workspace,
                timeout=BACKUP_TIMEOUT_SECONDS,
                expected_version=original.schema_version,
                validator=original._validate_connection,
            )
            candidate = ProductConnectedLibraryCandidate(
                workspace, text, operation_product=operation_product
            )
            rewrite = _move_operation_product if operation_product else _scope_items_by_product
            _upgrade(
                candidate, original, rewrite, _before_commit, replace_items=not operation_product
            )
            candidate.validate_startup()
            # Publish the validated file atomically with exclusive destination
            # ownership. A failed copy can be retried without a partial target.
            if os.name == "nt":
                os.rename(workspace, destination)
            else:
                os.link(workspace, destination)
    except FileExistsError:
        raise LibraryStorageError("library_already_exists") from None
    except OSError:
        raise LibraryStorageError("library_unavailable") from None
    return destination


def _upgrade(candidate, original, rewrite, before_commit, *, replace_items):
    with closing(candidate.database._connect(readonly=False)) as connection:
        if replace_items:
            # Dependent tables keep referring to items across the swap. Exact
            # validation checks the candidate and foreign keys before commit.
            connection.execute("PRAGMA foreign_keys=OFF")
        connection.execute("BEGIN IMMEDIATE")
        try:
            original._validate_connection(connection)
            rewrite(connection)
            connection.execute("UPDATE collection SET generation=generation+1 WHERE singleton=1")
            connection.execute(f"PRAGMA user_version={candidate.schema_version}")
            candidate._validate_connection(connection)
            if before_commit is not None:
                before_commit()
            connection.execute("COMMIT")
        except BaseException:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise


def _scope_items_by_product(connection):
    connection.execute(
        product_items_statement().replace(
            'CREATE TABLE "items" ', "CREATE TABLE items_product_upgrade ", 1
        )
    )
    connection.execute("INSERT INTO items_product_upgrade SELECT * FROM items")
    indexes = connection.execute(
        "SELECT sql FROM sqlite_schema WHERE tbl_name='items' AND type='index' AND sql IS NOT NULL"
    ).fetchall()
    connection.execute("DROP TABLE items")
    connection.execute("ALTER TABLE items_product_upgrade RENAME TO items")
    for (statement,) in indexes:
        connection.execute(statement)
    connection.execute(NOTE_OPERATION_TABLE)


def _move_operation_product(connection):
    connection.execute(f"ALTER TABLE connected_operations ADD COLUMN {OPERATION_PRODUCT_COLUMN}")
    connection.execute(
        "UPDATE connected_operations SET product='Note' "
        "WHERE sequence IN (SELECT sequence FROM note_library_operations)"
    )
    connection.execute("DROP TABLE note_library_operations")
