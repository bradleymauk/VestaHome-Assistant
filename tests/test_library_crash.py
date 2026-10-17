"""Real abrupt child-process exits against owned temporary SQLite stores."""

import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch

from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.library_database import (
    APPLICATION_ID,
    SCHEMA_VERSION,
    LibraryDatabase,
    LibraryStorageError,
)
from custom_components.vestahome.library_repository import SqliteLibrary
from tools.library_storage_probe import seed

ROOT = Path(__file__).resolve().parents[1]


class LibraryCrashTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="vestahome-library-probe-")
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "library.sqlite3"
        self.store = SqliteLibrary(self.path)
        self.blank = LogicalMessage.blank()
        self.red = LogicalMessage([["Red"] * 22 for _ in range(6)])

    def run_child(self, phase, **request):
        environment = {
            key: os.environ[key] for key in ("SystemRoot", "WINDIR") if key in os.environ
        }
        environment.update(TEMP=self.directory.name, TMP=self.directory.name)
        child = subprocess.run(
            [
                sys.executable,
                "-I",
                "-S",
                "-B",
                "-W",
                "error",
                str(ROOT / "tools/library_crash_child.py"),
                phase,
                self.directory.name,
            ],
            input=json.dumps(request).encode("utf-8"),
            capture_output=True,
            timeout=20,
            env=environment,
            cwd=ROOT,
        )
        self.assertEqual(child.returncode, 73, child.stderr.decode("utf-8"))
        self.assertEqual(child.stdout, b"")
        self.assertEqual(child.stderr, b"")

    def initialize(self):
        LibraryDatabase(self.path).create()

    def test_exit_before_commit_rolls_back_hot_journal_and_same_token_retries(self):
        self.initialize()
        args = ("create", "Crash create", SAVED_CATEGORY_ID, self.blank)
        token = self.store.prepare(*args)
        self.run_child("before", token=asdict(token), operation="create")
        journal = self.path.with_name("library.sqlite3-journal")
        self.assertGreater(journal.stat().st_size, 512)
        self.assertNotEqual(journal.read_bytes()[:8], bytes(8))
        self.store.validate_startup()
        self.assertEqual(self.store.generation, 0)
        self.assertIsNone(self.store.reconcile(token))
        self.assertEqual(self.store.execute(token, *args).generation, 1)

    def test_exit_after_commit_reopens_original_receipt_and_no_duplicate_create(self):
        self.initialize()
        args = ("create", "Crash create", SAVED_CATEGORY_ID, self.blank)
        token = self.store.prepare(*args)
        self.run_child("after", token=asdict(token), operation="create")
        self.store.validate_startup()
        result = self.store.reconcile(token)
        self.assertEqual(self.store.execute(token, *args), result)
        self.assertEqual(len(self.store.page_items().entries), 1)

    def test_exit_between_archive_and_replacement_has_no_orphan_recovery(self):
        self.initialize()
        original = self.store.create("Original", SAVED_CATEGORY_ID, self.blank)
        args = ("overwrite", original.id, original.revision, self.red)
        token = self.store.prepare(*args)
        self.run_child(
            "archive",
            token=asdict(token),
            operation="overwrite",
            id=original.id,
            revision=original.revision,
        )
        self.store.validate_startup()
        self.assertEqual(self.store.get(original.id), original)
        self.assertEqual(self.store.page_items(trashed=True).entries, ())
        self.assertIsNone(self.store.reconcile(token))
        result = self.store.execute(token, *args)
        self.assertEqual(len(result.references), 2)
        self.assertEqual(len(self.store.page_items(trashed=True).entries), 1)

    def test_exit_after_overwrite_commit_keeps_exactly_one_recovery_copy(self):
        self.initialize()
        original = self.store.create("Original", SAVED_CATEGORY_ID, self.blank)
        args = ("overwrite", original.id, original.revision, self.red)
        token = self.store.prepare(*args)
        self.run_child(
            "after",
            token=asdict(token),
            operation="overwrite",
            id=original.id,
            revision=original.revision,
        )
        self.store.validate_startup()
        result = self.store.reconcile(token)
        self.assertEqual(self.store.execute(token, *args), result)
        self.assertEqual(self.store.get(original.id).message, self.red)
        self.assertEqual(len(self.store.page_items(trashed=True).entries), 1)

    def test_exit_during_category_archive_restores_all_members_and_category(self):
        self.initialize()
        category = self.store.add_category("Category")
        items = [self.store.create(f"Item {index}", category.id, self.blank) for index in range(8)]
        generation = self.store.generation
        args = ("delete_category", category.id, category.revision, generation)
        token = self.store.prepare(*args, disposition="delete")
        self.run_child(
            "category",
            token=asdict(token),
            operation="category",
            id=category.id,
            revision=category.revision,
            generation=generation,
        )
        self.store.validate_startup()
        self.assertEqual(self.store.get_category(category.id), category)
        self.assertEqual(self.store.generation, generation)
        for item in items:
            self.assertEqual(self.store.get(item.id), item)
        self.assertEqual(self.store.page_items(trashed=True).entries, ())
        self.assertEqual(self.store.execute(token, *args, disposition="delete").affected, 8)

    def test_exit_during_initialization_preserves_partial_file_not_empty_success(self):
        self.run_child("initialization")
        self.assertTrue(self.path.exists())
        before = self.path.read_bytes()
        with self.assertRaises(LibraryStorageError):
            self.store.validate_startup()
        with self.assertRaisesRegex(LibraryStorageError, "library_already_exists"):
            LibraryDatabase(self.path).create()
        self.assertEqual(self.path.read_bytes(), before)

    def test_exit_between_category_recreation_and_item_restore_leaves_neither_half(self):
        self.initialize()
        category = self.store.add_category("Category")
        original = self.store.create("Original", category.id, self.blank)
        deleted = self.store.delete(original.id, original.revision)
        self.store.delete_category(category.id, category.revision, self.store.generation)
        newer = self.store.create("Original", SAVED_CATEGORY_ID, self.red)
        generation = self.store.generation
        args = ("restore", deleted.id, deleted.revision)
        token = self.store.prepare(*args)
        self.run_child(
            "restore_category",
            token=asdict(token),
            operation="restore",
            id=deleted.id,
            revision=deleted.revision,
        )
        self.store.validate_startup()
        self.assertEqual(self.store.generation, generation)
        self.assertEqual(self.store.get(deleted.id), deleted)
        self.assertEqual(self.store.get(newer.id), newer)
        self.assertEqual(len(self.store.page_categories().entries), 1)
        self.assertIsNone(self.store.reconcile(token))
        restored = self.store.execute(token, *args)
        self.assertEqual(self.store.get(restored.references[0][0]).name, "Original (restored 1)")
        self.assertEqual(self.store.get_category(category.id).id, category.id)

    def test_exit_after_item_restore_commit_replays_original_receipt(self):
        self.initialize()
        original = self.store.create("Original", SAVED_CATEGORY_ID, self.blank)
        deleted = self.store.delete(original.id, original.revision)
        args = ("restore", deleted.id, deleted.revision)
        token = self.store.prepare(*args)
        self.run_child(
            "after",
            token=asdict(token),
            operation="restore",
            id=deleted.id,
            revision=deleted.revision,
        )
        self.store.validate_startup()
        result = self.store.reconcile(token)
        self.assertEqual(self.store.execute(token, *args), result)
        self.assertEqual(len(self.store.page_items().entries), 1)
        self.assertEqual(self.store.page_items(trashed=True).entries, ())

    def test_virtual_current_survives_before_and_after_commit_process_exits(self):
        self.initialize()
        token = self.store.prepare("add_category", "Unused reservation")
        self.run_child("before", token=asdict(token), operation="playground")
        self.store.validate_startup()
        self.assertEqual(self.store.get_playground().message, self.blank)
        self.assertEqual(self.store.get_playground().revision, 0)
        self.run_child("after", token=asdict(token), operation="playground")
        self.store.validate_startup()
        self.assertEqual(self.store.get_playground().message, self.red)
        self.assertEqual(self.store.get_playground().revision, 1)
        self.assertEqual(self.store.generation, 0)
        self.assertIsNone(self.store.reconcile(token))

    def test_exit_during_backup_preserves_source_and_unacknowledged_destination(self):
        seed(self.path, 1000)
        before = self.path.read_bytes()
        self.run_child("backup")
        destination = self.path.with_name("backup.sqlite3")
        self.assertTrue(destination.exists())
        self.assertEqual(self.path.read_bytes(), before)
        self.store.validate_startup()
        with self.assertRaisesRegex(LibraryStorageError, "backup_already_exists"):
            self.store.database.backup(destination)
        self.store.database.backup(self.path.with_name("verified.sqlite3"))

    def test_non_rollback_readonly_failure_never_reopens_writable(self):
        self.initialize()
        error = sqlite3.OperationalError("synthetic private failure")
        error.sqlite_errorcode = sqlite3.SQLITE_READONLY
        with patch.object(self.store.database, "_connect", side_effect=error) as connect:
            with self.assertRaisesRegex(LibraryStorageError, "library_unavailable"):
                self.store.validate_startup()
        self.assertEqual(connect.call_count, 1)
        self.assertTrue(connect.call_args.kwargs["readonly"])

    def test_native_recovery_does_not_allow_application_dml_during_admission(self):
        self.initialize()
        args = ("create", "Crash create", SAVED_CATEGORY_ID, self.blank)
        token = self.store.prepare(*args)
        self.run_child("before", token=asdict(token), operation="create")

        def invalid_validator(records):
            records.connection.execute("UPDATE collection SET generation=generation+99")

        with patch(
            "custom_components.vestahome.library_validation.validate", side_effect=invalid_validator
        ):
            with self.assertRaisesRegex(LibraryStorageError, "library_unavailable"):
                self.store.validate_startup()
        self.store.validate_startup()
        self.assertEqual(self.store.generation, 0)
        self.assertIsNone(self.store.reconcile(token))

    def test_hot_journal_foreign_identity_or_old_schema_never_recovers(self):
        self.initialize()
        error = sqlite3.OperationalError("synthetic rollback needed")
        error.sqlite_errorcode = sqlite3.SQLITE_READONLY_ROLLBACK
        for pragma, value, code in (
            ("application_id", 0, "invalid_library_store"),
            ("user_version", 2, "unsupported_library_schema"),
        ):
            with self.subTest(pragma=pragma):
                # Restore the canonical header between independent admissions.
                with closing(sqlite3.connect(self.path, autocommit=True)) as connection:
                    connection.execute(f"PRAGMA application_id={APPLICATION_ID}")
                    connection.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
                    connection.execute(f"PRAGMA {pragma}={value}")
                before = self.path.read_bytes()
                with patch.object(self.store.database, "_connect", side_effect=error) as connect:
                    with self.assertRaisesRegex(LibraryStorageError, code):
                        self.store.validate_startup()
                self.assertEqual(connect.call_count, 1)
                self.assertEqual(self.path.read_bytes(), before)
