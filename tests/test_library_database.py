"""Temporary SQLite ownership tests; no HA, keys, user data or provider calls."""

import asyncio
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from uuid import UUID

from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.library_database import (
    APPLICATION_ID,
    BACKUP_TIMEOUT_SECONDS,
    SCHEMA_VERSION,
    LibraryDatabase,
    LibraryStorageError,
)


class LibraryDatabaseTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.path = self.root / "library.sqlite3"
        self.store = LibraryDatabase(self.path)

    def create(self):
        return self.store.create(new_id=lambda: UUID(int=1))

    def test_create_reopen_identity_and_protected_saved_are_durable(self):
        metadata = self.create()
        self.assertEqual(metadata.collection_id, str(UUID(int=1)))
        self.assertEqual(metadata.generation, 0)
        self.assertEqual(LibraryDatabase(self.path).inspect(), metadata)
        with closing(sqlite3.connect(self.path, autocommit=True)) as connection:
            self.assertEqual(
                connection.execute("PRAGMA application_id").fetchone()[0], APPLICATION_ID
            )
            self.assertEqual(
                connection.execute("PRAGMA user_version").fetchone(), (SCHEMA_VERSION,)
            )
            self.assertEqual(
                connection.execute("SELECT id,name,revision,position FROM categories").fetchall(),
                [(SAVED_CATEGORY_ID, "Saved", 1, 0)],
            )
        self.assertNotIn(metadata.collection_id, repr(metadata))

    def test_missing_read_does_not_create_and_existing_create_never_replaces(self):
        with self.assertRaises(LibraryStorageError):
            self.store.inspect()
        self.assertFalse(self.path.exists())
        self.create()
        before = self.path.read_bytes()
        with self.assertRaisesRegex(LibraryStorageError, "library_already_exists"):
            self.create()
        self.assertEqual(self.path.read_bytes(), before)

    def test_corrupt_empty_foreign_and_future_files_fail_without_rewrite(self):
        for content in (b"", b"synthetic corrupt store"):
            self.path.write_bytes(content)
            with self.assertRaises(LibraryStorageError):
                self.store.inspect()
            self.assertEqual(self.path.read_bytes(), content)
            self.path.unlink()
        self.create()
        for pragma in ("PRAGMA user_version=99", "PRAGMA application_id=0"):
            with closing(sqlite3.connect(self.path, autocommit=True)) as connection:
                connection.execute(pragma)
            before = self.path.read_bytes()
            with self.assertRaises(LibraryStorageError):
                self.store.inspect()
            self.assertEqual(self.path.read_bytes(), before)

    def test_backup_is_reopenable_and_never_overwrites_source_or_target(self):
        metadata = self.create()
        before = self.path.read_bytes()
        destination = self.root / "private-backup.sqlite3"
        self.assertEqual(self.store.backup(destination), metadata)
        self.assertEqual(LibraryDatabase(destination).inspect(), metadata)
        self.assertEqual(self.path.read_bytes(), before)
        backup = destination.read_bytes()
        with self.assertRaisesRegex(LibraryStorageError, "backup_already_exists"):
            self.store.backup(destination)
        with self.assertRaisesRegex(LibraryStorageError, "backup_already_exists"):
            self.store.backup(self.path)
        self.assertEqual(destination.read_bytes(), backup)
        self.assertEqual(self.path.read_bytes(), before)

    def test_invalid_source_does_not_create_a_backup(self):
        self.path.write_bytes(b"not a Library")
        destination = self.root / "backup.sqlite3"
        with self.assertRaises(LibraryStorageError):
            self.store.backup(destination)
        self.assertFalse(destination.exists())

    def test_backup_captures_committed_wal_pages_not_just_the_main_file(self):
        self.create()
        destination = self.root / "wal-backup.sqlite3"
        with closing(sqlite3.connect(self.path, autocommit=True)) as writer:
            writer.execute("PRAGMA journal_mode=WAL")
            writer.execute("CREATE TABLE synthetic_payload (value TEXT)")
            writer.execute("INSERT INTO synthetic_payload VALUES ('synthetic')")
            self.assertTrue(Path(str(self.path) + "-wal").exists())
            self.store.backup(destination)
            with closing(sqlite3.connect(destination)) as copied:
                self.assertEqual(
                    copied.execute("SELECT value FROM synthetic_payload").fetchall(),
                    [("synthetic",)],
                )

    def test_backup_deadline_never_reports_a_partial_destination_as_success(self):
        self.create()
        destination = self.root / "interrupted-backup.sqlite3"
        with patch(
            "custom_components.vestahome.library_database.time.monotonic", side_effect=(0, 3)
        ):
            with self.assertRaisesRegex(LibraryStorageError, "backup_incomplete"):
                self.store.backup(destination, timeout=2)
        self.assertTrue(destination.exists())
        self.assertEqual(self.store.inspect().collection_id, str(UUID(int=1)))

    def test_default_backup_budget_still_fails_and_preserves_unacknowledged_target(self):
        self.create()
        destination = self.root / "default-budget.sqlite3"
        with patch(
            "custom_components.vestahome.library_database.time.monotonic",
            side_effect=(0, BACKUP_TIMEOUT_SECONDS + 1),
        ):
            with self.assertRaisesRegex(LibraryStorageError, "backup_incomplete"):
                self.store.backup(destination)
        self.assertTrue(destination.exists())
        self.assertEqual(self.store.inspect().collection_id, str(UUID(int=1)))

    def test_invalid_backup_budget_is_rejected_before_destination_creation(self):
        self.create()
        destination = self.root / "invalid-budget.sqlite3"
        for timeout in (True, 0, -1, 61, 2**10000, float("nan"), float("inf"), "30"):
            with self.assertRaisesRegex(LibraryStorageError, "invalid_backup_timeout"):
                self.store.backup(destination, timeout=timeout)
            self.assertFalse(destination.exists())

    def test_busy_store_fails_safely_and_can_be_retried_after_lock_release(self):
        metadata = self.create()
        with closing(sqlite3.connect(self.path, autocommit=True)) as writer:
            writer.execute("BEGIN EXCLUSIVE")
            try:
                with self.assertRaisesRegex(LibraryStorageError, "library_unavailable"):
                    self.store.inspect()
            finally:
                writer.execute("ROLLBACK")
        self.assertEqual(self.store.inspect(), metadata)

    def test_connections_close_and_failed_initialization_is_not_accepted(self):
        with patch.object(
            LibraryDatabase, "_metadata", side_effect=LibraryStorageError("synthetic")
        ):
            with self.assertRaisesRegex(LibraryStorageError, "synthetic"):
                self.create()
        with closing(sqlite3.connect(self.path, autocommit=True)) as connection:
            self.assertEqual(connection.execute("SELECT name FROM sqlite_master").fetchall(), [])
            self.assertEqual(connection.execute("PRAGMA user_version").fetchone(), (0,))
        with self.assertRaises(LibraryStorageError):
            self.store.inspect()
        with self.assertRaisesRegex(LibraryStorageError, "library_already_exists"):
            self.create()

    def test_paths_and_event_loop_calls_are_rejected_before_file_io(self):
        with self.assertRaisesRegex(LibraryStorageError, "invalid_library_path"):
            LibraryDatabase("relative.sqlite3")
        # No loop/socket creation: test the explicit active-loop guard directly.
        with patch.object(asyncio, "get_running_loop", return_value=object()):
            for action in (
                self.create,
                self.store.inspect,
                lambda: self.store.backup(self.root / "b"),
            ):
                with self.assertRaisesRegex(LibraryStorageError, "blocking_library_call"):
                    action()
        self.assertFalse(self.path.exists())

    def test_errors_do_not_include_private_paths_or_sql(self):
        with self.assertRaises(LibraryStorageError) as caught:
            self.store.inspect()
        self.assertNotIn(str(self.path), str(caught.exception))
        self.assertEqual(str(caught.exception), "library_unavailable")
