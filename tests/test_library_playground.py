"""Virtual publishing commits only one bounded logical Current board."""

import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.library_database import LibraryDatabase, LibraryStorageError
from custom_components.vestahome.library_repository import SqliteLibrary


class PlaygroundStorageTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "library.sqlite3"
        self.store = SqliteLibrary(self.path)
        self.store.database.create()
        self.blank = LogicalMessage.blank()
        self.target = LogicalMessage([["Heart"] * 22 for _ in range(6)])

    def test_publish_reopen_backup_keep_virtual_state_without_saved_items_or_generations(self):
        original = self.store.get_playground()
        self.assertEqual(
            (original.message, original.revision, original.published_utc), (self.blank, 0, None)
        )
        result = self.store.publish_playground(self.target, 0)
        self.assertEqual((result.message, result.revision), (self.target, 1))
        self.assertEqual(SqliteLibrary(self.path).get_playground(), result)
        self.assertEqual(self.store.generation, 0)
        self.assertEqual(self.store.page_items().entries, ())
        self.store.validate_startup()
        destination = self.path.with_name("backup.sqlite3")
        LibraryDatabase(self.path).backup(destination)
        self.assertEqual(SqliteLibrary(destination).get_playground(), result)

    def test_failure_rolls_back_and_lost_reply_can_be_reconciled_by_refresh(self):
        with patch.object(self.store, "_before_commit", side_effect=OSError("synthetic")):
            with self.assertRaises(LibraryStorageError):
                self.store.publish_playground(self.target, 0)
        self.assertEqual(self.store.get_playground().revision, 0)
        with patch.object(self.store, "_after_commit", side_effect=OSError("synthetic")):
            with self.assertRaises(LibraryStorageError):
                self.store.publish_playground(self.target, 0)
        self.assertEqual(self.store.get_playground().message, self.target)
        with self.assertRaisesRegex(LibraryError, "stale_playground"):
            self.store.publish_playground(self.blank, 0)
        self.assertEqual(self.store.get_playground().revision, 1)

    def test_malformed_or_missing_virtual_state_blocks_admission_unchanged(self):
        for sql in (
            "UPDATE playground SET payload='invalid'",
            "DELETE FROM playground",
        ):
            with self.subTest(sql=sql):
                with closing(sqlite3.connect(self.path, autocommit=True)) as connection:
                    connection.execute(sql)
                before = self.path.read_bytes()
                with self.assertRaisesRegex(LibraryStorageError, "invalid_library_store"):
                    self.store.validate_startup()
                self.assertEqual(self.path.read_bytes(), before)
        with self.assertRaises(LibraryStorageError):
            self.store.get_playground()

    def test_prior_undeployed_schema_is_preserved_not_implicitly_upgraded(self):
        with closing(sqlite3.connect(self.path, autocommit=True)) as connection:
            connection.execute("PRAGMA user_version=3")
        before = self.path.read_bytes()
        with self.assertRaisesRegex(LibraryStorageError, "unsupported_library_schema"):
            self.store.validate_startup()
        self.assertEqual(self.path.read_bytes(), before)
