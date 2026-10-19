"""Read-only user projection over disposable catalog stores; no live HA/data."""

import json
import sqlite3
import unittest
from dataclasses import replace
from unittest.mock import patch

from test_catalog_mutations import CatalogMutationFixture, board
from test_catalog_storage import CANDLE

from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.library_catalog_repository import CatalogRepository
from custom_components.vestahome.library_catalog_wire import dispatch
from custom_components.vestahome.library_database import LibraryDatabase
from custom_components.vestahome.library_repository import SqliteLibrary
from custom_components.vestahome.library_wire import dispatch as legacy_dispatch


class SavedProjectionTests(CatalogMutationFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.path = self.fresh()
        self.store = CatalogRepository(self.path, self.text, new_id=self.new_id, now=self.now)
        self.store.validate_startup()

    def execute(self, command, *args):
        return self.store.execute(self.store.prepare(command, *args), command, *args)

    def call(self, op, **args):
        return json.loads(dispatch(self.store, json.dumps({"op": op, **args})))

    def test_fresh_saved_is_empty_but_graphics_and_category_registry_are_unchanged(self):
        before = self.path.read_bytes()
        self.assertEqual(self.call("page_items", users_only=True)["entries"], [])
        self.assertEqual(len(self.call("page_items")["entries"]), 30)
        page = self.call("page_categories", include_counts=True, users_only=True)
        self.assertEqual(len(page["entries"]), 8)
        self.assertTrue(all(entry["active_count"] == "0" for entry in page["entries"]))
        self.assertEqual(set(page["counts"].values()), {"0"})
        self.assertEqual(page["entries"][-1]["id"], SAVED_CATEGORY_ID)
        self.assertEqual(self.path.read_bytes(), before)

    def test_filtering_precedes_keyset_limit_even_when_originals_sort_before_users(self):
        birthday = self.store.get_original(CANDLE)[1].category_id
        users = []
        for index in range(70):
            users.append(
                self.execute("create", f"User {index:02}", birthday, board("Blue")).references[0][0]
            )
        originals = [
            entry.id
            for entry in self.store.page_items(category_id=birthday).entries
            if entry.is_original
        ]
        # The first combined page is full of users; read the bounded continuation for originals.
        cursor = self.store.page_items(category_id=birthday).next_cursor
        while cursor:
            page = self.store.page_items(category_id=birthday, cursor=cursor)
            originals.extend(entry.id for entry in page.entries if entry.is_original)
            cursor = page.next_cursor
        self.execute(
            "reorder_items",
            birthday,
            originals + list(reversed(users)),
            self.store.page_items().generation,
        )
        before = self.path.read_bytes()
        actual, cursor = [], None
        while True:
            page = self.store.page_items(
                users_only=True, category_id=birthday, limit=17, cursor=cursor
            )
            self.assertTrue(all(not entry.is_original for entry in page.entries))
            actual.extend(entry.id for entry in page.entries)
            cursor = page.next_cursor
            if cursor is None:
                break
            self.assertEqual(len(page.entries), 17)
            self.assertEqual(cursor.scope[0], "catalog-user-items")
        self.assertEqual(actual, list(reversed(users)))
        self.assertEqual(len(set(actual)), 70)
        counts = self.store.page_categories(include_counts=True, users_only=True)
        self.assertEqual(counts.counts.active, 70)
        self.assertEqual(sum(entry.active_count for entry in counts.entries), 70)
        self.assertEqual(self.path.read_bytes(), before)

    def test_replacement_delete_restore_and_purge_never_expose_an_original_as_saved(self):
        identity, revision = self.execute(
            "replace_original", self.store.review_original(CANDLE), board("Red")
        ).references[0]
        page = self.call("page_items", users_only=True)
        self.assertEqual(
            [(entry["id"], entry["is_original"]) for entry in page["entries"]], [(identity, False)]
        )
        self.execute("delete", identity, revision)
        self.assertEqual(self.call("page_items", users_only=True)["entries"], [])
        deleted = self.call("page_items", users_only=True, trashed=True)
        self.assertEqual([entry["id"] for entry in deleted["entries"]], [identity])
        self.assertEqual(len(self.call("page_items", trashed=True)["entries"]), 2)
        state = self.store.get_original(CANDLE)[1]
        self.execute("restore_original", CANDLE, state.revision, self.store.page_items().generation)
        self.assertEqual(self.call("page_items", users_only=True)["entries"], [])
        self.assertIn(CANDLE, [entry["id"] for entry in self.call("page_items")["entries"]])
        self.execute("purge", identity, self.store.get(identity).revision)
        counts = self.store.page_categories(users_only=True, include_counts=True).counts
        self.assertEqual((counts.active, counts.deleted), (0, 0))
        self.store.validate_startup()

    def test_cursor_projection_collection_category_lifecycle_and_generation_are_fenced(self):
        for name in ("One", "Two"):
            self.execute("create", name, SAVED_CATEGORY_ID, board("Blue"))
        combined = self.store.page_items(limit=1).next_cursor
        saved = self.store.page_items(users_only=True, limit=1).next_cursor
        for users_only, cursor in ((True, combined), (False, saved)):
            with self.assertRaisesRegex(LibraryError, "invalid_page_cursor"):
                self.store.page_items(users_only=users_only, cursor=cursor)
        for cursor in (replace(saved, collection_id=CANDLE), replace(saved, position=0)):
            with self.assertRaisesRegex(LibraryError, "invalid_page_cursor"):
                self.store.page_items(users_only=True, cursor=cursor)
        for scope in ({"category_id": SAVED_CATEGORY_ID}, {"trashed": True}):
            with self.assertRaisesRegex(LibraryError, "invalid_page_cursor"):
                self.store.page_items(users_only=True, cursor=saved, **scope)
        categories = self.store.page_categories(users_only=True, limit=1).next_cursor
        self.assertEqual((categories.scope[0], categories.position), ("catalog-user-categories", 0))
        self.store.page_categories(users_only=True, cursor=categories)
        with self.assertRaisesRegex(LibraryError, "invalid_page_cursor"):
            self.store.page_categories(cursor=categories)
        self.execute("create", "Three", SAVED_CATEGORY_ID, board("Green"))
        for call in (
            lambda: self.store.page_items(users_only=True, cursor=saved),
            lambda: self.store.page_categories(users_only=True, cursor=categories),
        ):
            with self.assertRaisesRegex(LibraryError, "stale_page"):
                call()

    def test_user_pages_and_counts_read_neither_board_payloads_nor_original_overlays(self):
        self.execute("create", "User", SAVED_CATEGORY_ID, board("Blue"))
        connect = LibraryDatabase._connect

        def guarded(database, *, readonly):
            connection = connect(database, readonly=readonly)

            def authorize(action, table, column, _database, _source):
                if action == sqlite3.SQLITE_READ and (
                    column == "payload" or table == "catalog_overlays"
                ):
                    return sqlite3.SQLITE_DENY
                return sqlite3.SQLITE_OK

            connection.set_authorizer(authorize)
            return connection

        before = self.path.read_bytes()
        with patch.object(LibraryDatabase, "_connect", guarded):
            self.assertEqual(len(self.call("page_items", users_only=True)["entries"]), 1)
            counts = self.call("page_categories", users_only=True, include_counts=True)["counts"]
            self.assertEqual((counts["active"], counts["saved_active"]), ("1", "1"))
        self.assertEqual(self.path.read_bytes(), before)

    def test_projection_is_strictly_boolean_catalog_read_only_and_not_a_legacy_option(self):
        before = self.path.read_bytes()
        for value in (None, 0, 1, "true", []):
            for op in ("page_items", "page_categories"):
                with self.assertRaises(LibraryError):
                    self.call(op, users_only=value)
        with self.assertRaises(LibraryError):
            self.call("get_original", identity=CANDLE, users_only=True)
        legacy = self.root / "legacy.sqlite3"
        LibraryDatabase(legacy).create()
        with self.assertRaises(LibraryError):
            legacy_dispatch(
                SqliteLibrary(legacy), json.dumps({"op": "page_items", "users_only": True})
            )
        self.assertEqual(self.path.read_bytes(), before)
