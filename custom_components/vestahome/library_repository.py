"""Synchronous record-level SQLite candidate; no installed HA command or UI.

Reserved operation tokens reconcile lost replies without repeating committed work.
The host supplies the private path/executor; this module does not register commands.
"""

import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from uuid import uuid4

from . import attribution_store, library_pages, library_playground, library_receipts
from .domain.library import _identity
from .domain.library_mutations import LibraryMutations
from .domain.library_names import comparison_key, normalize_name
from .library_database import LibraryDatabase, LibraryStorageError, _off_loop
from .library_records import LibraryRecords


class SqliteLibrary:
    """Apply one operation per same-thread connection/transaction, without caching."""

    def __init__(self, path, *, new_id=uuid4, now=lambda: datetime.now(UTC)):
        self.database = LibraryDatabase(path)
        self.new_id, self.now = new_id, now

    def _transaction(self, operation, *, write, startup=False, recover=False):
        _off_loop()
        try:
            with closing(self.database._connect(readonly=not (write or recover))) as connection:
                if write:
                    attribution_store.prepare(connection)
                connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                try:
                    metadata = self.database._metadata(connection, integrity=False)
                    if recover:
                        # Native rollback has completed on the writable handle;
                        # semantic admission itself must still be read-only.
                        connection.execute("PRAGMA query_only=ON")
                    records = LibraryRecords(connection, metadata.generation)
                    result = operation(records)
                    if records.changed:
                        connection.execute(
                            "UPDATE collection SET generation=generation+1 WHERE singleton=1"
                        )
                    if write:
                        if records.changed:
                            attribution_store.commit(connection, metadata.collection_id, result)
                        self._before_commit(connection)
                        connection.execute("COMMIT")
                        if records.changed:
                            from .refresh_changes import changed

                            changed(self, "library")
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
                # The failed read-only connection is already closed. Let SQLite
                # acquire its recovery locks and restore the hot journal using
                # mode=rw (never create). No application DML, reset or migration.
                self.database.admit_journal_recovery()
                return self._transaction(operation, write=False, startup=True, recover=True)
            raise LibraryStorageError("library_unavailable") from None
        except OSError:
            raise LibraryStorageError("library_unavailable") from None

    def _before_commit(self, _connection):
        """Private fault-injection seam; no production callback or side effect."""

    def _after_commit(self):
        """Private lost-acknowledgement test seam, after the transaction is durable."""

    def _write(self, operation):
        return self._transaction(
            lambda records: operation(LibraryMutations(records, new_id=self.new_id, now=self.now)),
            write=True,
        )

    def validate_startup(self):
        """Semantic admission; only SQLite's hot-journal rollback may write pages."""
        from .library_validation import validate

        return self._transaction(validate, write=False, startup=True)

    def prepare(self, command, *args, **kwargs):
        """Reserve a bounded retry token before submitting an explicit new action."""
        _off_loop()
        _, fingerprint = library_receipts.request(command, args, kwargs)
        return self._transaction(
            lambda records: library_receipts.reserve(records, fingerprint), write=True
        )

    def execute(self, token, command, *args, **kwargs):
        """Commit once or return original metadata; never replay an expired token."""
        _off_loop()
        arguments, fingerprint = library_receipts.request(command, args, kwargs)
        return self._transaction(
            lambda records: library_receipts.execute(
                records, token, command, arguments, fingerprint, new_id=self.new_id, now=self.now
            ),
            write=True,
        )

    def reconcile(self, token):
        """Return original committed metadata, or None for a still-pending token."""

        def read(records):
            _, payload = library_receipts.lookup(records, token)
            return library_receipts.decode_result(payload) if payload is not None else None

        return self._transaction(read, write=False)

    def page_items(
        self,
        *,
        category_id=None,
        trashed=False,
        limit=32,
        cursor=None,
        include_details=False,
        backwards=False,
        recent=False,
    ):
        """Read a stable bounded metadata page, rejecting changed generations."""
        return self._transaction(
            lambda records: library_pages.page(
                records,
                category_id=category_id,
                trashed=trashed,
                limit=limit,
                cursor=cursor,
                include_details=include_details,
                backwards=backwards,
                recent=recent,
            ),
            write=False,
        )

    def page_categories(self, *, limit=32, cursor=None, include_counts=False):
        """Page active categories in persisted order, with protected Saved last."""
        return self._transaction(
            lambda records: library_pages.page(
                records, categories=True, limit=limit, cursor=cursor, include_counts=include_counts
            ),
            write=False,
        )

    def get_playground(self):
        """Read the one committed virtual Current board, not saved-item content."""
        return self._transaction(library_playground.read, write=False)

    def publish_playground(self, message, revision):
        """Commit an explicit virtual publication fenced by its prior revision."""
        return self._transaction(
            lambda records: library_playground.publish(records, message, revision, self.now),
            write=True,
        )

    @property
    def generation(self):
        return self._transaction(lambda records: records.generation, write=False)

    def get(self, identity):
        identity = _identity(identity)
        return self._transaction(lambda records: records.item(identity), write=False)

    def get_category(self, identity):
        identity = _identity(identity)
        return self._transaction(lambda records: records.category(identity), write=False)

    def find_name(self, name):
        """Read at most one active collision across all Flagship categories."""
        key = comparison_key(normalize_name(name)).encode("utf-8")

        def read(records):
            rows = records.connection.execute(
                "SELECT id FROM items WHERE trashed=0 AND device_type='Flagship' "
                "AND name_key=? LIMIT 2",
                (key,),
            ).fetchall()
            if len(rows) > 1:
                raise LibraryStorageError("invalid_library_store")
            return records.item(rows[0][0]) if rows else None

        return self._transaction(read, write=False)

    def create(self, name, category_id, message):
        return self._write(lambda commands: commands.create(name, category_id, message))

    def add_category(self, name):
        return self._write(lambda commands: commands.add_category(name))

    def rename_category(self, identity, revision, name):
        return self._write(lambda commands: commands.rename_category(identity, revision, name))

    def delete_category(self, identity, revision, generation, *, disposition="empty"):
        return self._write(
            lambda commands: commands.delete_category(
                identity, revision, generation, disposition=disposition
            )
        )

    def overwrite(self, identity, revision, message):
        return self._write(lambda commands: commands.overwrite(identity, revision, message))

    def rename(self, identity, revision, name):
        return self._write(lambda commands: commands.rename(identity, revision, name))

    def move(self, identity, revision, category_id):
        return self._write(lambda commands: commands.move(identity, revision, category_id))

    def delete(self, identity, revision):
        return self._write(lambda commands: commands.delete(identity, revision))

    def restore(self, identity, revision):
        return self._write(lambda commands: commands.restore(identity, revision))

    def purge(self, identity, revision):
        return self._write(lambda commands: commands.purge(identity, revision))

    def reorder_categories(self, identities, generation):
        return self._write(lambda commands: commands.reorder_categories(identities, generation))

    def reorder_items(self, category_id, identities, generation):
        return self._write(
            lambda commands: commands.reorder_items(category_id, identities, generation)
        )
