"""Native SQLite quota failures, never a filled OS volume or production store."""

import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.domain.values import LOGICAL_VALUES
from custom_components.vestahome.library_database import LibraryDatabase, LibraryStorageError
from custom_components.vestahome.library_repository import SqliteLibrary
from tools.library_storage_probe import seed


class ObservedConnection:
    """Forward to the real SQLite connection and record native failure codes only."""

    def __init__(self, connection, errors):
        self.connection, self.errors = connection, errors

    def __getattr__(self, name):
        return getattr(self.connection, name)

    def execute(self, *args):
        try:
            return self.connection.execute(*args)
        except sqlite3.Error as error:
            self.errors.append(error.sqlite_errorcode)
            raise

    def backup(self, *args, **kwargs):
        try:
            return self.connection.backup(*args, **kwargs)
        except sqlite3.Error as error:
            self.errors.append(error.sqlite_errorcode)
            raise


class StorageFaultTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="vestahome-library-probe-")
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "library.sqlite3"
        self.store = SqliteLibrary(self.path)

    def test_native_full_during_overwrite_rolls_back_archive_rank_receipt_and_generation(self):
        self.store.database.create()
        longest = max(LOGICAL_VALUES, key=lambda value: (len(value), value))
        original = self.store.create(
            "Original", SAVED_CATEGORY_ID, LogicalMessage([[longest] * 22 for _ in range(6)])
        )
        args = ("overwrite", original.id, original.revision, LogicalMessage.blank())
        token = self.store.prepare(*args)
        generation, codes = self.store.generation, []
        connect = self.store.database._connect

        def limited(*, readonly):
            connection = connect(readonly=readonly)
            if not readonly:
                pages = connection.execute("PRAGMA page_count").fetchone()[0]
                connection.execute(f"PRAGMA max_page_count={pages}")
            return ObservedConnection(connection, codes)

        with patch.object(self.store.database, "_connect", side_effect=limited):
            with self.assertRaisesRegex(LibraryStorageError, "^library_unavailable$"):
                self.store.execute(token, *args)
        self.assertIn(sqlite3.SQLITE_FULL, codes)
        self.store.validate_startup()
        self.assertEqual(self.store.get(original.id), original)
        self.assertEqual(self.store.generation, generation)
        self.assertEqual(self.store.page_items(trashed=True).entries, ())
        self.assertIsNone(self.store.reconcile(token))
        result = self.store.execute(token, *args)
        self.assertEqual(len(result.references), 2)
        self.assertEqual(self.store.execute(token, *args), result)
        self.assertEqual(len(self.store.page_items(trashed=True).entries), 1)

    def test_native_full_during_backup_preserves_source_and_unacknowledged_target(self):
        seed(self.path, 1000)
        before = self.path.read_bytes()
        destination = self.path.with_name("limited.sqlite3")
        codes = []
        connect = LibraryDatabase._connect

        def limited(database, *, readonly):
            connection = connect(database, readonly=readonly)
            if database._path == destination:
                connection.execute("PRAGMA max_page_count=1")
                return connection
            return ObservedConnection(connection, codes)

        with patch.object(LibraryDatabase, "_connect", limited):
            with self.assertRaisesRegex(LibraryStorageError, "^library_unavailable$"):
                self.store.database.backup(destination)
        self.assertIn(sqlite3.SQLITE_FULL, codes)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertTrue(destination.exists())
        self.store.validate_startup()
        with self.assertRaisesRegex(LibraryStorageError, "backup_already_exists"):
            self.store.database.backup(destination)
        recovered = self.path.with_name("verified.sqlite3")
        self.store.database.backup(recovered)
        SqliteLibrary(recovered).validate_startup()
