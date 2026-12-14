"""Native SQLite quota failures, never a filled OS volume or production store."""

import sqlite3
import unittest
from unittest.mock import patch

from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.library_database import LibraryDatabase, LibraryStorageError
from tools.connected_storage_probe import StorageFixture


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
        self.fixture = StorageFixture(100, "Flagship", concentrated=True)
        self.addCleanup(self.fixture.close)
        self.store = self.fixture.repository
        self.path = self.store.database._path

    def test_native_full_during_overwrite_rolls_back_archive_rank_receipt_and_generation(self):
        original = self.fixture.request("get", identity=self.fixture.ids[-1])
        intent = self.fixture.intent(
            "overwrite",
            dict(
                identity=original["id"],
                revision=original["revision"],
                message=LogicalMessage.blank().to_data(),
            ),
        )
        token = self.fixture.request("prepare", **intent)
        generation, codes = self.fixture.request("policy")["generation"], []
        connect = self.store.database._connect

        def limited(*, readonly):
            connection = connect(readonly=readonly)
            if not readonly:
                pages = connection.execute("PRAGMA page_count").fetchone()[0]
                connection.execute(f"PRAGMA max_page_count={pages}")
            return ObservedConnection(connection, codes)

        with patch.object(self.store.database, "_connect", side_effect=limited):
            with self.assertRaisesRegex(LibraryStorageError, "^library_unavailable$"):
                self.fixture.commit(intent, token)
        self.assertIn(sqlite3.SQLITE_FULL, codes)
        self.store.validate_startup()
        self.assertEqual(self.fixture.request("get", identity=original["id"]), original)
        self.assertEqual(self.fixture.request("policy")["generation"], generation)
        self.assertEqual(self.fixture.request("items", trashed=True)["entries"], [])
        self.assertIsNone(self.fixture.request("reconcile", token=token["token"]))
        result = self.fixture.commit(intent, token)
        self.assertEqual(len(result["references"]), 2)
        self.assertEqual(self.fixture.commit(intent, token), result)
        self.assertEqual(len(self.fixture.request("items", trashed=True)["entries"]), 1)

    def test_native_full_during_backup_preserves_source_and_unacknowledged_target(self):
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
                self.store.backup(destination)
        self.assertIn(sqlite3.SQLITE_FULL, codes)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertTrue(destination.exists())
        self.store.validate_startup()
        with self.assertRaisesRegex(LibraryStorageError, "backup_already_exists"):
            self.store.backup(destination)
        self.assertGreater(self.fixture.copy_and_reopen(), 0)
