"""Semantic startup admission never repairs or resets disposable Library files."""

import hashlib
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.library_database import LibraryDatabase, LibraryStorageError
from custom_components.vestahome.library_repository import SqliteLibrary


class StartupValidationTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.index = 0
        self.blank = LogicalMessage.blank()

    def fresh(self):
        self.index += 1
        path = Path(self.directory.name) / f"library{self.index}.sqlite3"
        LibraryDatabase(path).create()
        store = SqliteLibrary(path)
        category = store.add_category("Private birthday")
        args = ("create", "Private candle", category.id, self.blank)
        token = store.prepare(*args)
        result = store.execute(token, *args)
        return path, store, category, token, result.references[0]

    def corrupt(self, path, statement, args=()):
        with closing(sqlite3.connect(path, autocommit=True)) as connection:
            connection.execute(statement, args)

    def assert_preserved_rejection(self, path, store, code="invalid_library_store"):
        before = hashlib.sha256(path.read_bytes()).digest()
        with self.assertRaisesRegex(LibraryStorageError, code) as error:
            store.validate_startup()
        self.assertNotIn("Private", str(error.exception))
        self.assertEqual(hashlib.sha256(path.read_bytes()).digest(), before)

    def test_valid_populated_recovery_markers_pending_and_reopened_receipts(self):
        path, store, category, _, item = self.fresh()
        _, recovery = store.overwrite(*item, self.blank)
        store.delete_category(
            category.id, category.revision, store.generation, disposition="delete"
        )
        store.restore(recovery.id, recovery.revision)
        store.prepare("add_category", "Unused")
        purged = store.create("Purge", SAVED_CATEGORY_ID, self.blank)
        purged = store.delete(purged.id, purged.revision)
        store.purge(purged.id, purged.revision)
        before = path.read_bytes()
        report = SqliteLibrary(path).validate_startup()
        self.assertEqual(report.generation, store.generation)
        self.assertNotIn("Private", repr(report))
        self.assertEqual(path.read_bytes(), before)

    def test_semantic_record_corruption_is_rejected_without_changes(self):
        statements = (
            "UPDATE items SET payload='invalid'",
            "UPDATE items SET name_key=x'00'",
            "UPDATE categories SET name_key=x'00' WHERE name='Private birthday'",
            "UPDATE items SET captured_utc='2026-01-01'",
            "UPDATE items SET category_id='00000000-0000-0000-0000-000000000099'",
            "UPDATE collection SET next_order=0",
            "UPDATE collection SET category_count=3",
            "UPDATE categories SET position=position+10",
            "UPDATE categories SET active=0 WHERE name='Private birthday'",
            "UPDATE items SET name=printf('%1000s','x')",
            "UPDATE items SET id='not-an-identity'",
            "INSERT INTO markers SELECT id,revision FROM items",
        )
        for statement in statements:
            with self.subTest(statement=statement):
                path, store, *_ = self.fresh()
                self.corrupt(path, statement)
                self.assert_preserved_rejection(path, store)

    def test_missing_index_extra_object_and_schema_version_fail_closed(self):
        for statement in (
            "DROP INDEX active_item_names",
            "CREATE TABLE unexpected(value TEXT)",
            "PRAGMA user_version=2",
        ):
            with self.subTest(statement=statement):
                path, store, *_ = self.fresh()
                self.corrupt(path, statement)
                self.assert_preserved_rejection(
                    path,
                    store,
                    "unsupported_library_schema"
                    if "user_version" in statement
                    else "invalid_library_store",
                )

    def test_receipt_window_nonce_fingerprint_and_outcome_corruption(self):
        statements = (
            "DELETE FROM receipts",
            "UPDATE receipts SET sequence=2",
            "UPDATE receipts SET nonce='invalid'",
            "UPDATE receipts SET result='[999,[],null]'",
            "UPDATE receipts SET result='[0,[],true]'",
            "UPDATE receipts SET result='[0,[],null,0]'",
            "UPDATE receipts SET result='[0,[[\"00000000-0000-0000-0000-000000000099\",1]],null]'",
            "UPDATE receipts SET result='[0,[[\"not-an-identity\",1]],null]'",
        )
        for statement in statements:
            with self.subTest(statement=statement):
                path, store, *_ = self.fresh()
                self.corrupt(path, statement)
                self.assert_preserved_rejection(path, store)

    def test_receipt_revision_cannot_be_ahead_of_referenced_record(self):
        path, store, _, _, (identity, _) = self.fresh()
        self.corrupt(path, "UPDATE receipts SET result=?", (f'[1,[["{identity}",999]],null]',))
        self.assert_preserved_rejection(path, store)

    def test_removed_category_and_minimal_marker_validation(self):
        for table, column in (("categories", "id"), ("markers", "id")):
            path, store, category, _, item = self.fresh()
            deleted = store.delete(*item)
            store.purge(deleted.id, deleted.revision)
            store.delete_category(category.id, category.revision, store.generation)
            self.corrupt(
                path, f"UPDATE {table} SET {column}='bad' WHERE id!=?", (SAVED_CATEGORY_ID,)
            )
            self.assert_preserved_rejection(path, store)

    def test_missing_file_is_not_initialized(self):
        path = Path(self.directory.name) / "missing.sqlite3"
        with self.assertRaises(LibraryStorageError):
            SqliteLibrary(path).validate_startup()
        self.assertFalse(path.exists())

    def test_deadline_fails_incomplete_without_repair(self):
        path, store, *_ = self.fresh()
        with patch(
            "custom_components.vestahome.library_validation.time.monotonic",
            side_effect=[0] + [31] * 100,
        ):
            self.assert_preserved_rejection(path, store, "library_validation_incomplete")

    def test_pending_receipt_and_reordered_records_validate(self):
        _, store, category, _, _ = self.fresh()
        second = store.add_category("Second")
        store.reorder_categories([second.id, category.id, SAVED_CATEGORY_ID], store.generation)
        store.prepare("delete", str(uuid4()), 1)
        store.validate_startup()

    def test_sqlite_owned_planner_statistics_are_not_an_unknown_user_table(self):
        path, store, *_ = self.fresh()
        self.corrupt(path, "ANALYZE")
        store.validate_startup()
