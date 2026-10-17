"""Synchronous record-level SQLite candidate; no installed HA command or UI.

No receipts or implicit retries exist yet: a returned result follows COMMIT;
an unknown/lost acknowledgement must not be blindly retried as a new operation.
Async admission/drain, receipts and bounded list pages precede runtime wiring.
"""

import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from uuid import uuid4

from .domain.library import _identity
from .domain.library_mutations import LibraryMutations
from .library_database import LibraryDatabase, LibraryStorageError, _off_loop
from .library_records import LibraryRecords


class SqliteLibrary:
    """Apply one operation per same-thread connection/transaction, without caching."""

    def __init__(self, path, *, new_id=uuid4, now=lambda: datetime.now(UTC)):
        self.database = LibraryDatabase(path)
        self.new_id, self.now = new_id, now

    def _transaction(self, operation, *, write):
        _off_loop()
        try:
            with closing(self.database._connect(readonly=not write)) as connection:
                connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                try:
                    metadata = self.database._metadata(connection, integrity=False)
                    records = LibraryRecords(connection, metadata.generation)
                    result = operation(records)
                    if records.changed:
                        connection.execute(
                            "UPDATE collection SET generation=generation+1 WHERE singleton=1"
                        )
                    if write:
                        self._before_commit(connection)
                        connection.execute("COMMIT")
                    return result
                except BaseException:
                    if connection.in_transaction:
                        connection.execute("ROLLBACK")
                    raise
        except sqlite3.Error, OSError:
            raise LibraryStorageError("library_unavailable") from None

    def _before_commit(self, _connection):
        """Private fault-injection seam; no production callback or side effect."""

    def _write(self, operation):
        return self._transaction(
            lambda records: operation(LibraryMutations(records, new_id=self.new_id, now=self.now)),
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
