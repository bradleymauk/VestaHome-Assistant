"""Bounded payload-free Saved display metadata in disposable storage owners."""

import json
import sqlite3
import unittest
from contextlib import closing
from datetime import UTC, datetime
from unittest.mock import patch

import test_library_edit as edits
from test_catalog_mutations import CatalogMutationFixture, board

from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.library_database import LibraryDatabase, LibraryStorageError


class SavedDetailsTests(CatalogMutationFixture, unittest.TestCase):
    stores = edits.LibraryEditTests.stores
    execute = staticmethod(edits.LibraryEditTests.execute)

    @staticmethod
    def options(store):
        return {"users_only": True} if type(store).__name__ == "CatalogRepository" else {}

    def test_bounded_details_wire_cursor_and_reads_never_load_payloads_or_mutate_store(self):
        for store, path, dispatch in self.stores():
            for index in range(3):
                self.execute(store, "create", f"Item {index}", SAVED_CATEGORY_ID, board("Blue"))
            connect = LibraryDatabase._connect

            def guarded(database, *, readonly, connect=connect):
                connection = connect(database, readonly=readonly)

                def authorize(action, table, column, _database, _source):
                    if action == sqlite3.SQLITE_READ and (
                        column == "payload" or table == "catalog_overlays"
                    ):
                        return sqlite3.SQLITE_DENY
                    return sqlite3.SQLITE_OK

                connection.set_authorizer(authorize)
                return connection

            before = path.read_bytes()
            with patch.object(LibraryDatabase, "_connect", guarded):
                options = {"include_details": True, **self.options(store)}
                first = store.page_items(limit=2, **options)
                self.assertEqual(len(first.entries), 2)
                self.assertEqual(first.entries[0].captured_utc, "2026-01-01T00:00:00Z")
                self.assertEqual(first.entries[0].category_name, "Saved")
                last = store.page_items(limit=2, cursor=first.next_cursor, **options)
                self.assertEqual(len(last.entries), 1)
                self.assertIsNone(last.next_cursor)
                wire = json.loads(
                    dispatch(store, json.dumps({"op": "page_items", "limit": 2, **options}))
                )
                self.assertEqual(len(wire["entries"]), 2)
                self.assertEqual(wire["entries"][0]["category_name"], "Saved")
                self.assertNotIn("message", wire["entries"][0])
                plain = json.loads(
                    dispatch(store, json.dumps({"op": "page_items", **self.options(store)}))
                )
                self.assertNotIn("captured_utc", plain["entries"][0])
                self.assertEqual(plain["generation"], wire["generation"])
            self.assertEqual(path.read_bytes(), before)

    def test_name_category_and_capture_changes_follow_current_generation_without_payload_reads(
        self,
    ):
        for store, _, _ in self.stores():
            category = self.execute(store, "add_category", "Before").references[0][0]
            identity = self.execute(store, "create", "Item", category, board("Red")).references[0][
                0
            ]
            original = store.get(identity)
            options = {"include_details": True, **self.options(store)}
            first = store.page_items(**options)
            self.execute(store, "rename_category", category, 1, "After")
            renamed = store.page_items(**options)
            self.assertEqual(renamed.entries[0].category_name, "After")
            self.assertEqual(renamed.entries[0].captured_utc, original.captured_utc)
            self.assertEqual(renamed.generation, first.generation + 1)
            self.execute(store, "edit", identity, 1, "Renamed", SAVED_CATEGORY_ID)
            moved = store.page_items(**options)
            self.assertEqual(
                (moved.entries[0].name, moved.entries[0].category_name), ("Renamed", "Saved")
            )
            self.assertEqual(moved.entries[0].captured_utc, original.captured_utc)
            store.now = lambda: datetime(2026, 2, 3, 4, 5, 6, 123456, tzinfo=UTC)
            self.execute(store, "overwrite", identity, 2, board("Green"))
            overwritten = store.page_items(**options)
            self.assertEqual(overwritten.entries[0].captured_utc, "2026-02-03T04:05:06.123456Z")

    def test_flags_are_exact_and_category_queries_reject_details(self):
        for store, path, dispatch in self.stores():
            before = path.read_bytes()
            for flag in (None, 0, 1, "true", []):
                with self.assertRaises(LibraryError):
                    store.page_items(include_details=flag, **self.options(store))
            for request in (
                {"op": "page_categories", "include_details": False},
                *([{"op": "page_items", "include_details": True}] if self.options(store) else []),
            ):
                with self.assertRaises(LibraryError):
                    dispatch(store, json.dumps(request))
            self.assertEqual(path.read_bytes(), before)

    def test_deleted_details_preserve_archived_category_without_reading_board_payloads(self):
        for store, path, dispatch in self.stores():
            category = self.execute(store, "add_category", "Original category").references[0][0]
            identity = self.execute(
                store, "create", "Archived board", category, board("Blue")
            ).references[0][0]
            self.execute(store, "delete", identity, 1)
            self.execute(store, "rename_category", category, 1, "New category name")
            connect = LibraryDatabase._connect

            def guarded(database, *, readonly, connect=connect):
                connection = connect(database, readonly=readonly)
                connection.set_authorizer(
                    lambda action, table, column, _database, _source: (
                        sqlite3.SQLITE_DENY
                        if action == sqlite3.SQLITE_READ and column == "payload"
                        else sqlite3.SQLITE_OK
                    )
                )
                return connection

            before = path.read_bytes()
            with patch.object(LibraryDatabase, "_connect", guarded):
                value = json.loads(
                    dispatch(
                        store,
                        json.dumps({"op": "page_items", "trashed": True, "include_details": True}),
                    )
                )
            self.assertEqual(value["entries"][0]["category_name"], "Original category")
            self.assertNotIn("message", value["entries"][0])
            self.assertEqual(path.read_bytes(), before)

    def test_oversized_or_malformed_details_fail_closed_without_repair(self):
        for store, path, _ in self.stores():
            identity = self.execute(
                store, "create", "Item", SAVED_CATEGORY_ID, board("Blue")
            ).references[0][0]
            for table, column, value in (
                ("items", "captured_utc", "x" * 10000),
                ("items", "captured_utc", "2026-02-30T00:00:00Z"),
                ("categories", "name", "x" * 10000),
                ("categories", "name_key", b"wrong"),
            ):
                with closing(sqlite3.connect(path, autocommit=True)) as connection:
                    target = identity if table == "items" else SAVED_CATEGORY_ID
                    saved = connection.execute(
                        f"SELECT {column} FROM {table} WHERE id=?", (target,)
                    ).fetchone()[0]
                    connection.execute(f"UPDATE {table} SET {column}=? WHERE id=?", (value, target))
                before = path.read_bytes()
                with self.assertRaises(LibraryStorageError):
                    store.page_items(include_details=True, **self.options(store))
                self.assertEqual(path.read_bytes(), before)
                with closing(sqlite3.connect(path, autocommit=True)) as connection:
                    connection.execute(f"UPDATE {table} SET {column}=? WHERE id=?", (saved, target))
