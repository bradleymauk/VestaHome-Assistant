"""Shared catalog transaction engine for the installed Library schema.

Admit an existing candidate read-only before use. Only SQLite's guarded native
hot-journal rollback may write during startup. No creation, migration or reset.
"""

import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from uuid import uuid4

from . import attribution_store
from .connected_library_schema import OPERATION_PRODUCT_VERSION
from .domain.library import LibraryError
from .library_catalog_records import CatalogRecords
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

    schema_version = OPERATION_PRODUCT_VERSION

    def _records(self, connection, generation):
        return LibraryRecords(connection, generation)

    def __init__(self, path, text, *, new_id=uuid4, now=lambda: datetime.now(UTC)):
        from .history_installation import PUBLICATION_DATABASE, HistoryInstallation

        self.database, self.text = LibraryDatabase(path), text
        self.new_id, self.now = new_id, now
        self._admitted = False
        self._collection_id = None
        self._default_rotation_history = HistoryInstallation(
            self.database._path.with_name(PUBLICATION_DATABASE)
        )
        self._rotation_history_resolver = lambda: None

    def _rotation_history(self):
        return self._rotation_history_resolver() or self._default_rotation_history

    def _refresh_scopes(self, records):
        return ("library",)

    def _require_bound_collection(self, metadata, *, admission=False):
        if self._collection_id == metadata.collection_id:
            return
        if admission:
            if self._collection_id is not None:
                raise LibraryStorageError("invalid_library_store")
            return
        raise LibraryError("connected_library_changed")

    def _transaction(
        self,
        operation,
        *,
        write=False,
        before_commit=None,
        rotation=False,
    ):
        _off_loop()
        if not self._admitted:
            raise LibraryStorageError("catalog_startup_required")
        if before_commit is not None and not write:
            raise LibraryError("invalid_operation")
        try:
            from .rotation_storage import HISTORY_ALIAS, admit_history, attach_history

            with policy_stage("sql_open"), validation_section("sql_open"):
                connection = self.database._connect(readonly=not write)
            with closing(connection):
                rotation_history = self._rotation_history() if rotation else None
                marker_id = None
                with policy_stage("transaction_setup"):
                    if write:
                        attribution_store.prepare(connection)
                    if rotation_history is not None:
                        marker_id = attach_history(
                            connection,
                            rotation_history,
                            self.database._path,
                            required=rotation,
                            write=write,
                        )
                    connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                try:
                    if marker_id:
                        # Attached execution can write registration or retirement
                        # evidence before catalog admission.
                        with policy_stage("metadata"):
                            metadata = self.database._metadata(
                                connection, integrity=False, expected_version=self.schema_version
                            )
                        self._require_bound_collection(metadata)
                        records = self._records(connection, metadata.generation)
                        admit_history(
                            connection,
                            rotation_history,
                            marker_id,
                            metadata.collection_id,
                            register=rotation and write,
                        )
                        records.rotation_schema = HISTORY_ALIAS
                        if write:
                            from .rotation_run_records import reconcile_source_retirements

                            reconcile_source_retirements(records)
                        catalog = CatalogRecords.from_records(records, self.text, now=self.now)
                    else:
                        catalog = CatalogRecords(
                            connection, self.text, records_factory=self._records, now=self.now
                        )
                        metadata, records = catalog.metadata, catalog.records
                        self._require_bound_collection(metadata)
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

                        changed(self, *self._refresh_scopes(records))
                    if write:
                        self._after_commit()
                    return result
                except BaseException:
                    if connection.in_transaction:
                        connection.execute("ROLLBACK")
                    raise
        except sqlite3.Error, OSError:
            raise LibraryStorageError("library_unavailable") from None

    def _before_commit(self, _connection):
        """Private synthetic failure seam, not a production callback."""

    def _after_commit(self):
        """Private synthetic lost-reply seam, only after COMMIT."""

    def validate_startup(self):
        _off_loop()
        self._admitted = False
        metadata = self._validate_snapshot(startup=True)
        self._collection_id = metadata.collection_id
        self._admitted = True
        return metadata

    def validate_publication(self):
        """Verify the admitted collection without restarting it under other readers."""
        _off_loop()
        if not self._admitted:
            raise LibraryStorageError("catalog_startup_required")
        try:
            return self._validate_snapshot()
        except LibraryStorageError:
            self._admitted = False
            raise

    def _validate_snapshot(self, *, startup=False, recover=False):
        try:
            with policy_stage("sql_open"), validation_section("sql_open"):
                connection = self.database._connect(readonly=not recover)
            with closing(connection):
                if recover:
                    connection.execute("PRAGMA query_only=ON")
                connection.execute("BEGIN")
                metadata = self._validate_connection(connection)
                connection.execute("COMMIT")
                return metadata
        except sqlite3.Error as error:
            if (
                startup
                and getattr(error, "sqlite_errorcode", None) == sqlite3.SQLITE_READONLY_ROLLBACK
            ):
                self.database._admit_journal_recovery(expected_version=self.schema_version)
                return self._validate_snapshot(recover=True)
            raise LibraryStorageError("library_unavailable") from None
        except OSError:
            raise LibraryStorageError("library_unavailable") from None

    def _validate_connection(self, connection):
        with policy_stage("metadata"):
            metadata = self.database._metadata(
                connection, integrity=False, expected_version=self.schema_version
            )
        self._require_bound_collection(metadata, admission=True)
        return self._validate_records(self._records(connection, metadata.generation))

    def _validate_records(self, records):
        return validate(records, catalog_text=self.text)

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
