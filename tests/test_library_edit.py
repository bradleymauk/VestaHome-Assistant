"""Captured name/category edits in disposable stores; never live HA or content."""

import json
import unittest
from datetime import UTC, datetime
from unittest.mock import patch

from test_catalog_mutations import CatalogMutationFixture, board
from test_catalog_storage import CANDLE

from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.library_mutations import LibraryMutations
from custom_components.vestahome.library_catalog_repository import CatalogRepository
from custom_components.vestahome.library_catalog_wire import dispatch as catalog_dispatch
from custom_components.vestahome.library_database import LibraryDatabase, LibraryStorageError
from custom_components.vestahome.library_repository import SqliteLibrary
from custom_components.vestahome.library_wire import dispatch as legacy_dispatch


class LibraryEditTests(CatalogMutationFixture, unittest.TestCase):
    def test_saved_edit_updates_date_once_without_recapturing_organization_commands(self):
        for store, path, _ in self.stores():
            category = self.execute(store, "add_category", "Destination").references[0][0]
            identity, revision = self.execute(
                store, "create", "Before", SAVED_CATEGORY_ID, board("Blue")
            ).references[0]
            before = store.get(identity)
            timestamp = "2026-10-19T13:45:00Z"
            args = (identity, revision, "After", category)
            token = store.prepare("edit", *args)
            with patch.object(LibraryMutations, "_timestamp", return_value=timestamp):
                result = store.execute(token, "edit", *args)
            after = store.get(identity)
            self.assertEqual(after.captured_utc, timestamp)
            self.assertNotEqual(after.captured_utc, before.captured_utc)
            self.assertEqual((after.message, after.order), (before.message, before.order))
            committed = path.read_bytes()
            with patch.object(LibraryMutations, "_timestamp", side_effect=AssertionError):
                self.assertEqual(store.execute(token, "edit", *args), result)
                self.assertEqual(path.read_bytes(), committed)
                self.execute(store, "rename", identity, 2, "Renamed")
                self.execute(store, "move", identity, 3, SAVED_CATEGORY_ID)
            self.assertEqual(store.get(identity).captured_utc, timestamp)
            later = "2026-10-19T14:00:00Z"
            with patch.object(LibraryMutations, "_timestamp", return_value=later):
                self.execute(store, "edit", identity, 4, "Renamed", SAVED_CATEGORY_ID)
            store.validate_startup()
            self.assertEqual(store.get(identity).captured_utc, later)

    def test_edit_date_clock_failure_rolls_back_name_category_and_catalog_link(self):
        for store, path, _ in self.stores():
            identity, revision = self.execute(
                store, "create", "Before", SAVED_CATEGORY_ID, board("Blue")
            ).references[0]
            args = (identity, revision, "After", SAVED_CATEGORY_ID)
            token = store.prepare("edit", *args)
            before = path.read_bytes()
            with patch.object(store, "now", return_value=datetime(2026, 1, 1)):
                with self.assertRaisesRegex(LibraryError, "invalid_clock"):
                    store.execute(token, "edit", *args)
            self.assertEqual(path.read_bytes(), before)
            self.assertIsNone(store.reconcile(token))
            with patch.object(store, "now", return_value=datetime(2026, 10, 19, tzinfo=UTC)):
                store.execute(token, "edit", *args)
            self.assertEqual(store.get(identity).captured_utc, "2026-10-19T00:00:00Z")

    def stores(self):
        legacy = self.root / "legacy.sqlite3"
        LibraryDatabase(legacy).create()
        yield SqliteLibrary(legacy, new_id=self.new_id, now=self.now), legacy, legacy_dispatch
        path = self.fresh()
        store = CatalogRepository(path, self.text, new_id=self.new_id, now=self.now)
        store.validate_startup()
        yield store, path, catalog_dispatch

    @staticmethod
    def execute(store, command, *args):
        return store.execute(store.prepare(command, *args), command, *args)

    def test_edit_has_one_revision_generation_payload_and_replay_safe_receipt(self):
        for store, path, dispatch in self.stores():
            category = self.execute(store, "add_category", "Destination").references[0][0]
            identity, revision = self.execute(
                store, "create", "Before", SAVED_CATEGORY_ID, board("Blue")
            ).references[0]
            before = store.get(identity)
            generation = store.page_items().generation
            arguments = {
                "identity": identity,
                "revision": str(revision),
                "name": " After ",
                "category_id": category,
            }
            descriptor = {"command": "edit", "arguments": arguments}
            token = json.loads(dispatch(store, json.dumps({"op": "prepare", **descriptor})))
            request = json.dumps({"op": "execute", "token": token, **descriptor})
            result = json.loads(dispatch(store, request))
            after = store.get(identity)
            self.assertEqual(
                (after.name, after.category_id, after.revision), ("After", category, 2)
            )
            self.assertEqual(
                (after.message, after.captured_utc, after.order),
                (before.message, before.captured_utc, before.order),
            )
            self.assertEqual(result["generation"], str(generation + 1))
            committed = path.read_bytes()
            self.assertEqual(json.loads(dispatch(store, request)), result)
            self.assertEqual(path.read_bytes(), committed)
            store.validate_startup()
            unchanged = self.execute(store, "edit", identity, 2, "After", category)
            self.assertEqual(unchanged.generation, generation + 1)
            self.assertEqual(store.get(identity), after)

    def test_invalid_edit_never_partially_renames_or_moves(self):
        for store, path, _ in self.stores():
            category = self.execute(store, "add_category", "Destination").references[0][0]
            identity, revision = self.execute(
                store, "create", "Before", SAVED_CATEGORY_ID, board("Green")
            ).references[0]
            self.execute(store, "create", "Taken", category, board("Red"))
            for expected, name, destination in (
                (revision + 1, "After", category),
                (revision, "Taken", category),
                (revision, "After", "00000000-0000-4000-8000-000000000099"),
            ):
                token = store.prepare("edit", identity, expected, name, destination)
                before = path.read_bytes()
                with self.assertRaises(LibraryError):
                    store.execute(token, "edit", identity, expected, name, destination)
                self.assertEqual(path.read_bytes(), before)
                self.assertEqual(store.get(identity).name, "Before")
                self.assertEqual(store.get(identity).category_id, SAVED_CATEGORY_ID)
                self.assertIsNone(store.reconcile(token))

    def test_lost_reply_reopens_and_replays_original_edit_without_second_revision(self):
        for store, path, _ in self.stores():
            identity, revision = self.execute(
                store, "create", "Before", SAVED_CATEGORY_ID, board("Blue")
            ).references[0]
            args = (identity, revision, "After", SAVED_CATEGORY_ID)
            token = store.prepare("edit", *args)
            with patch.object(store, "_after_commit", side_effect=OSError("synthetic reply loss")):
                with self.assertRaises(LibraryStorageError):
                    store.execute(token, "edit", *args)
            store.validate_startup()
            before = path.read_bytes()
            result = store.reconcile(token)
            self.assertEqual(store.execute(token, "edit", *args), result)
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(store.get(identity).revision, revision + 1)

    def test_catalog_rename_away_move_and_overlay_failure_roll_back_together(self):
        path = self.fresh()
        store = CatalogRepository(path, self.text, new_id=self.new_id, now=self.now)
        store.validate_startup()
        replaced = self.execute(
            store, "replace_original", store.review_original(CANDLE), board("Red")
        )
        identity, revision = replaced.references[0]
        args = (identity, revision, "Personal candle", SAVED_CATEGORY_ID)
        token = store.prepare("edit", *args)
        before = path.read_bytes()
        with patch.object(
            LibraryMutations, "_write", side_effect=LibraryError("synthetic_failure")
        ):
            with self.assertRaises(LibraryError):
                store.execute(token, "edit", *args)
        self.assertEqual(path.read_bytes(), before)
        self.assertTrue(store.get_original(CANDLE)[1].hidden)
        result = store.execute(token, "edit", *args)
        self.assertEqual(result.references, ((identity, revision + 1),))
        store.validate_startup()
        original = store.get_original(CANDLE)[1]
        self.assertFalse(original.hidden)
        self.assertIsNone(original.replacement_id)
        self.assertEqual(store.get(identity).category_id, SAVED_CATEGORY_ID)

    def test_catalog_edit_retains_own_reserved_name_and_rejects_another_original(self):
        path = self.fresh()
        store = CatalogRepository(path, self.text, new_id=self.new_id, now=self.now)
        store.validate_startup()
        identity, revision = self.execute(
            store, "replace_original", store.review_original(CANDLE), board("Red")
        ).references[0]
        self.execute(store, "edit", identity, revision, "CANDLE", SAVED_CATEGORY_ID)
        self.assertEqual(store.get(identity).revision, revision + 1)
        self.assertEqual(store.get_original(CANDLE)[1].replacement_id, identity)
        args = (identity, revision + 1, "Color field", SAVED_CATEGORY_ID)
        token = store.prepare("edit", *args)
        before = path.read_bytes()
        with self.assertRaisesRegex(LibraryError, "duplicate_name"):
            store.execute(token, "edit", *args)
        self.assertEqual(path.read_bytes(), before)
