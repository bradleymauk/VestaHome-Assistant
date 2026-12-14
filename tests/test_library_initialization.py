"""First-use proof and recovery preservation in owned disposable directories."""

import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.library_installation import InstallationRepository


def current_installation(path):
    return InstallationRepository(path)


class InitializationTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "vestahome" / "library.sqlite3"
        self.store = current_installation(self.path)

    def test_fresh_directory_creates_once_and_reopen_preserves_collection_and_roles(self):
        metadata = self.store.validate_startup()
        role_path = self.path.with_name("roles.sqlite3")
        original_roles = role_path.read_bytes()
        reopened = current_installation(self.path)
        self.assertEqual(reopened.validate_startup().collection_id, metadata.collection_id)
        self.assertEqual(role_path.read_bytes(), original_roles)
        if os.name == "posix":
            self.assertEqual(self.path.parent.stat().st_mode & 0o777, 0o700)
            self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)

    def test_preexisting_empty_directory_or_deleted_store_never_becomes_fresh(self):
        self.path.parent.mkdir()
        for _ in range(2):
            with self.assertRaisesRegex(LibraryStorageError, "library_store_missing"):
                self.store.validate_startup()
            self.assertFalse(self.path.exists())
        self.store._create_catalog()
        self.path.unlink()
        with self.assertRaisesRegex(LibraryStorageError, "library_store_missing"):
            self.store.validate_startup()
        self.assertFalse(self.path.exists())

    def test_interrupted_first_initialization_retains_directory_and_partial_bytes(self):
        with patch.object(
            self.store, "_create_catalog", side_effect=LibraryStorageError("library_unavailable")
        ):
            with self.assertRaises(LibraryStorageError):
                self.store.validate_startup()
        self.assertTrue(self.path.parent.is_dir())
        with self.assertRaisesRegex(LibraryStorageError, "library_store_missing"):
            self.store.validate_startup()
        self.path.touch()
        before = self.path.read_bytes()
        with self.assertRaises(LibraryStorageError):
            self.store.validate_startup()
        self.assertEqual(self.path.read_bytes(), before)

    def test_foreign_and_future_store_preserved_without_recreation(self):
        self.path.parent.mkdir()
        with closing(sqlite3.connect(self.path)) as connection:
            connection.execute("CREATE TABLE unrelated (id INTEGER)")
        before = self.path.read_bytes()
        with self.assertRaisesRegex(LibraryStorageError, "invalid_library_store"):
            self.store.validate_startup()
        self.assertEqual(self.path.read_bytes(), before)
        self.path.unlink()
        self.store._create_catalog()
        with closing(sqlite3.connect(self.path)) as connection:
            connection.execute("PRAGMA user_version=999")
        before = self.path.read_bytes()
        with self.assertRaisesRegex(LibraryStorageError, "unsupported_library_schema"):
            self.store.validate_startup()
        self.assertEqual(self.path.read_bytes(), before)

    def test_directory_and_file_type_checks_reject_redirects_without_sql(self):
        with patch.object(self.store, "_create_catalog", side_effect=AssertionError("created")):
            with patch.object(Path, "mkdir", side_effect=FileExistsError):
                with patch.object(Path, "lstat", return_value=os.stat_result((0o120777,) * 10)):
                    with self.assertRaisesRegex(LibraryStorageError, "invalid_library_store"):
                        self.store.validate_startup()
        self.path.parent.mkdir()
        with patch.object(
            Path,
            "lstat",
            side_effect=[os.stat_result((0o040700,) * 10), os.stat_result((0o120777,) * 10)],
        ):
            with self.assertRaisesRegex(LibraryStorageError, "invalid_library_store"):
                self.store.validate_startup()
        self.path.mkdir()
        with self.assertRaisesRegex(LibraryStorageError, "invalid_library_store"):
            self.store.validate_startup()

    def test_access_failure_and_active_loop_never_create_or_reset(self):
        with patch.object(Path, "mkdir", side_effect=PermissionError("private path")):
            with self.assertRaisesRegex(LibraryStorageError, "^library_unavailable$"):
                self.store.validate_startup()
        with patch("asyncio.get_running_loop", return_value=object()):
            with self.assertRaisesRegex(LibraryStorageError, "blocking_library_call"):
                self.store.validate_startup()
        self.assertFalse(self.path.parent.exists())
