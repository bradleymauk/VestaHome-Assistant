"""Schema-six repository selected only by explicit version/installation admission.

Admit an existing candidate read-only before use. Only SQLite's guarded native
hot-journal rollback may write during startup. No creation, migration or reset.
"""

import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from uuid import uuid4

from . import (
    attribution_store,
    library_adoption_receipts,
    library_catalog_pages,
    library_catalog_receipts,
    library_playground,
    library_receipts,
)
from .domain.catalog_mutations import CatalogMutations
from .domain.library import LibraryError, _identity
from .domain.library_names import comparison_key, normalize_name
from .library_catalog_records import CatalogRecords
from .library_catalog_schema import CATALOG_SCHEMA_VERSION
from .library_database import (
    BACKUP_TIMEOUT_SECONDS,
    LibraryDatabase,
    LibraryStorageError,
    _off_loop,
)
from .library_read_timing import policy_stage
from .library_records import LibraryRecords
from .library_validation import validate
from .setup_work import validation_section


class CatalogRepository:
    """Same-thread per-operation transactions with explicit startup admission."""

    schema_version = CATALOG_SCHEMA_VERSION

    def _records(self, connection, generation):
        return LibraryRecords(connection, generation)

    def __init__(self, path, text, *, new_id=uuid4, now=lambda: datetime.now(UTC)):
        self.database, self.text = LibraryDatabase(path), text
        self.new_id, self.now = new_id, now
        self._admitted = False

    def _refresh_scope(self):
        return "library"

    def _transaction(
        self, operation, *, write=False, startup=False, recover=False, before_commit=None
    ):
        _off_loop()
        if not startup and not self._admitted:
            raise LibraryStorageError("catalog_startup_required")
        if before_commit is not None and not write:
            raise LibraryError("invalid_operation")
        try:
            with policy_stage("sql_open"), validation_section("sql_open"):
                connection = self.database._connect(readonly=not (write or recover))
            with closing(connection):
                with policy_stage("transaction_setup"):
                    if write:
                        attribution_store.prepare(connection)
                    library_adoption_receipts.prepare(connection, write=write)
                    connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                try:
                    with policy_stage("metadata"):
                        metadata = self.database._metadata(
                            connection, integrity=False, expected_version=self.schema_version
                        )
                    if recover:
                        connection.execute("PRAGMA query_only=ON")
                    records = self._records(connection, metadata.generation)
                    with policy_stage("catalog_setup"):
                        catalog = (
                            records
                            if startup
                            else CatalogRecords(
                                records, self.text, now=self.now, schema_version=self.schema_version
                            )
                        )
                    result = operation(catalog)
                    if records.changed:
                        connection.execute(
                            "UPDATE collection SET generation=generation+1 WHERE singleton=1"
                        )
                    if write:
                        if records.changed:
                            attribution_store.commit(connection, metadata.collection_id, result)
                        self._before_commit(connection)
                        if before_commit is not None:
                            before_commit()
                    with policy_stage("commit"):
                        connection.execute("COMMIT")
                    if records.changed:
                        from .refresh_changes import changed

                        changed(self, self._refresh_scope())
                    if write:
                        self._after_commit()
                    return result
                except BaseException:
                    if connection.in_transaction:
                        connection.execute("ROLLBACK")
                    raise
        except sqlite3.Error as error:
            if (
                startup
                and not recover
                and getattr(error, "sqlite_errorcode", None) == sqlite3.SQLITE_READONLY_ROLLBACK
            ):
                self.database._admit_journal_recovery(expected_version=self.schema_version)
                return self._transaction(operation, startup=True, recover=True)
            raise LibraryStorageError("library_unavailable") from None
        except OSError:
            raise LibraryStorageError("library_unavailable") from None

    def _before_commit(self, _connection):
        """Private synthetic failure seam, not a production callback."""

    def _after_commit(self):
        """Private synthetic lost-reply seam, only after COMMIT."""

    def validate_startup(self):
        self._admitted = False
        metadata = self._transaction(
            lambda records: validate(
                records, catalog_text=self.text, catalog_version=self.schema_version
            ),
            startup=True,
        )
        self._admitted = True
        return metadata

    def _validate_connection(self, connection):
        metadata = self.database._metadata(
            connection, integrity=False, expected_version=self.schema_version
        )
        return validate(
            self._records(connection, metadata.generation),
            catalog_text=self.text,
            catalog_version=self.schema_version,
        )

    def backup(self, destination, *, timeout=BACKUP_TIMEOUT_SECONDS):
        """Verify an exclusively reserved copy; never replace source or destination."""
        _off_loop()
        if not self._admitted:
            raise LibraryStorageError("catalog_startup_required")
        return self.database._backup(
            destination,
            timeout=timeout,
            expected_version=self.schema_version,
            validator=self._validate_connection,
        )

    def prepare(self, command, *args, **kwargs):
        _, fingerprint = library_catalog_receipts.request(command, args, kwargs)
        return self._transaction(
            lambda catalog: library_receipts.reserve(catalog.records, fingerprint), write=True
        )

    def execute(self, token, command, *args, **kwargs):
        arguments, fingerprint = library_catalog_receipts.request(command, args, kwargs)
        return self._transaction(
            lambda catalog: library_catalog_receipts.execute(
                catalog, token, command, arguments, fingerprint, new_id=self.new_id, now=self.now
            ),
            write=True,
        )

    def reconcile(self, token):
        def read(catalog):
            _, payload = library_receipts.lookup(catalog.records, token)
            return library_receipts.decode_result(payload) if payload is not None else None

        return self._transaction(read)

    def review_original(self, identity):
        return self._transaction(
            lambda catalog: CatalogMutations(
                catalog, new_id=self.new_id, now=self.now
            ).review_original(identity)
        )

    def get(self, identity):
        identity = _identity(identity)
        return self._transaction(lambda catalog: catalog.records.item(identity))

    def get_original(self, identity):
        identity = _identity(identity)

        def read(catalog):
            state = catalog.get(identity)
            return catalog.catalog.asset(identity), state

        return self._transaction(read)

    def deleted_originals(self):
        """Read at most the fixed thirty original overlays, never user payloads."""

        def read(catalog):
            rows = catalog.connection.execute(
                "SELECT CASE WHEN length(id)=36 THEN id END,revision,"
                "CASE WHEN length(category_id)=36 THEN category_id END "
                "FROM catalog_overlays WHERE hidden=1 AND purged=0 LIMIT 31"
            ).fetchall()
            known = {asset.identity for asset in catalog.catalog.assets}
            if len(rows) > 30 or any(row[0] not in known for row in rows):
                raise LibraryStorageError("invalid_library_store")
            states = {identity: (revision, category) for identity, revision, category in rows}
            entries = []
            for asset in catalog.catalog.assets:
                if asset.identity in states:
                    revision, category = states[asset.identity]
                    if type(revision) is not int or revision < 1:
                        raise LibraryStorageError("invalid_library_store")
                    catalog.records.category_state(_identity(category))
                    entries.append((asset.identity, asset.name, revision, category))
            return catalog.records.generation, tuple(entries)

        return self._transaction(read)

    def page_items(
        self,
        *,
        category_id=None,
        trashed=False,
        limit=32,
        cursor=None,
        users_only=False,
        include_details=False,
        backwards=False,
        recent=False,
    ):
        return self._transaction(
            lambda catalog: library_catalog_pages.items(
                catalog,
                category_id=category_id,
                trashed=trashed,
                limit=limit,
                cursor=cursor,
                users_only=users_only,
                include_details=include_details,
                backwards=backwards,
                recent=recent,
            )
        )

    def page_categories(self, *, limit=32, cursor=None, include_counts=False, users_only=False):
        return self._transaction(
            lambda catalog: library_catalog_pages.categories(
                catalog,
                limit=limit,
                cursor=cursor,
                include_counts=include_counts,
                users_only=users_only,
            )
        )

    def get_category(self, identity):
        identity = _identity(identity)
        return self._transaction(lambda catalog: catalog.records.category(identity))

    def find_name(self, name):
        key = comparison_key(normalize_name(name)).encode("utf-8")

        def read(catalog):
            rows = catalog.connection.execute(
                "SELECT CASE WHEN length(id)=36 THEN id END FROM items "
                "WHERE trashed=0 AND device_type='Flagship' AND name_key=? LIMIT 2",
                (key,),
            ).fetchall()
            if len(rows) > 1 or (rows and rows[0][0] is None):
                raise LibraryStorageError("invalid_library_store")
            return catalog.records.item(rows[0][0]) if rows else None

        return self._transaction(read)

    def find_original(self, name):
        key = comparison_key(normalize_name(name))

        def read(catalog):
            original = next(
                (asset for asset in catalog.catalog.assets if comparison_key(asset.name) == key),
                None,
            )
            if original is None:
                return None
            if original.preset_key == "FullColorSolid":
                raise LibraryError("protected_name")
            return CatalogMutations(catalog, new_id=self.new_id, now=self.now).review_original(
                original.identity
            )

        return self._transaction(read)

    def get_playground(self):
        return self._transaction(lambda catalog: library_playground.read(catalog.records))

    def publish_playground(self, message, revision):
        return self._transaction(
            lambda catalog: library_playground.publish(
                catalog.records, message, revision, self.now
            ),
            write=True,
        )
