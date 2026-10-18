"""Explicit bounded permanent deletion in disposable SQL; no live HA or board."""

import json
import unittest
from unittest.mock import patch

from test_catalog_mutations import CatalogMutationFixture, board
from test_catalog_storage import CANDLE

from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.catalog_mutations import CatalogMutations
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.library_catalog_repository import CatalogRepository
from custom_components.vestahome.library_catalog_wire import dispatch
from custom_components.vestahome.library_database import LibraryDatabase, LibraryStorageError
from custom_components.vestahome.library_repository import SqliteLibrary


class BulkPurgeTests(CatalogMutationFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.path = self.fresh()
        self.store = self.reopen()

    def reopen(self):
        store = CatalogRepository(self.path, self.text, new_id=self.new_id, now=self.now)
        store.validate_startup()
        return store

    def execute(self, command, *args):
        token = self.store.prepare(command, *args)
        result = self.store.execute(token, command, *args)
        self.assertEqual(self.store.reconcile(token), result)
        self.assertEqual(self.store.execute(token, command, *args), result)
        return result

    def deleted(self, name):
        identity, revision = self.execute(
            "create", name, SAVED_CATEGORY_ID, board("Blue")
        ).references[0]
        self.execute("delete", identity, revision)
        return identity

    def test_mixed_purge_preserves_unselected_data_reserved_names_and_reopen(self):
        untouched = self.deleted("Keep me")
        replacement = self.execute(
            "replace_original", self.store.review_original(CANDLE), board("Red")
        )
        identity, revision = replacement.references[0]
        deleted = self.execute("delete", identity, revision)
        result = self.execute("purge_selected", [identity, CANDLE], deleted.generation)
        self.assertEqual(
            (result.affected, result.references, result.generation), (2, (), deleted.generation + 1)
        )
        self.store = self.reopen()
        with self.assertRaisesRegex(LibraryError, "item_gone"):
            self.store.get(identity)
        state = self.store.get_original(CANDLE)[1]
        self.assertTrue(state.purged)
        self.assertIsNone(state.replacement_id)
        self.assertEqual(self.store.get(untouched).message, board("Blue"))
        self.assertEqual(
            [entry.id for entry in self.store.page_items(trashed=True).entries], [untouched]
        )
        with self.assertRaisesRegex(LibraryError, "catalog_confirmation_required"):
            self.execute("create", "Candle", SAVED_CATEGORY_ID, board("Green"))

    def test_original_only_never_purges_its_active_saved_replacement(self):
        result = self.execute("replace_original", self.store.review_original(CANDLE), board("Red"))
        identity = result.references[0][0]
        self.execute("purge_selected", [CANDLE], result.generation)
        self.store = self.reopen()
        self.assertTrue(self.store.get_original(CANDLE)[1].purged)
        item = self.store.get(identity)
        self.assertFalse(item.trashed)
        self.assertEqual(item.message, board("Red"))

    def test_invalid_or_stale_batch_never_purges_an_earlier_valid_member(self):
        identity = self.deleted("Deleted")
        active = self.execute("create", "Active", SAVED_CATEGORY_ID, board("White")).references[0][
            0
        ]
        generation = self.store.page_items().generation
        for selection, expected in (
            ([], generation),
            ([identity, identity], generation),
            ([identity] * 65, generation),
            ([identity, active], generation),
            ([identity, CANDLE], generation),
            ([identity], generation - 1),
        ):
            with self.subTest(selection=selection, generation=expected):
                token = self.store.prepare("purge_selected", selection, expected)
                before = self.path.read_bytes()
                with self.assertRaises(LibraryError):
                    self.store.execute(token, "purge_selected", selection, expected)
                self.assertEqual(self.path.read_bytes(), before)
                self.assertIsNone(self.store.reconcile(token))
                self.assertTrue(self.store.get(identity).trashed)

    def test_late_failure_rolls_back_original_overlay_and_preserves_retry(self):
        identity = self.deleted("Deleted")
        generation = self.execute(
            "hide_original", CANDLE, 1, self.store.page_items().generation
        ).generation
        args = ([CANDLE, identity], generation)
        token = self.store.prepare("purge_selected", *args)
        before = self.path.read_bytes()
        with patch.object(CatalogMutations, "purge", side_effect=LibraryError("synthetic_failure")):
            with self.assertRaises(LibraryError):
                self.store.execute(token, "purge_selected", *args)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertFalse(self.store.get_original(CANDLE)[1].purged)
        self.assertTrue(self.store.get(identity).trashed)
        self.assertIsNone(self.store.reconcile(token))
        self.assertEqual(self.store.execute(token, "purge_selected", *args).affected, 2)

    def test_lost_reply_reconciles_count_without_repeating_irrecoverable_deletion(self):
        identity = self.deleted("Deleted")
        args = ([identity], self.store.page_items().generation)
        token = self.store.prepare("purge_selected", *args)
        with patch.object(self.store, "_after_commit", side_effect=OSError("synthetic reply loss")):
            with self.assertRaises(LibraryStorageError):
                self.store.execute(token, "purge_selected", *args)
        self.store = self.reopen()
        result = self.store.reconcile(token)
        self.assertEqual(result.affected, 1)
        before = self.path.read_bytes()
        self.assertEqual(self.store.execute(token, "purge_selected", *args), result)
        self.assertEqual(self.path.read_bytes(), before)

    def test_sixty_four_is_batch_limit_not_content_limit(self):
        identities = [self.deleted(f"Board {index}") for index in range(64)]
        untouched = self.deleted("Beyond batch")
        generation = self.store.page_items().generation
        result = self.execute("purge_selected", identities, generation)
        self.assertEqual((result.affected, result.generation), (64, generation + 1))
        self.store = self.reopen()
        self.assertEqual(
            [entry.id for entry in self.store.page_items(trashed=True).entries], [untouched]
        )

    def test_wire_rejects_oversized_batch_before_reserving_a_receipt(self):
        before = self.path.read_bytes()
        request = {
            "op": "prepare",
            "command": "purge_selected",
            "arguments": {"identities": [CANDLE] * 65, "generation": "0"},
        }
        with self.assertRaisesRegex(LibraryError, "invalid_deleted_selection"):
            dispatch(self.store, json.dumps(request))
        self.assertEqual(self.path.read_bytes(), before)

    def test_legacy_wire_purges_atomically_and_replays_count_only_receipt(self):
        from custom_components.vestahome.library_wire import dispatch as legacy_dispatch

        path = self.root / "legacy.sqlite3"
        LibraryDatabase(path).create()
        store = SqliteLibrary(path, new_id=self.new_id, now=self.now)
        items = [store.create(name, SAVED_CATEGORY_ID, board("Green")) for name in ("One", "Two")]
        for item in items:
            store.delete(item.id, item.revision)
        request = {
            "command": "purge_selected",
            "arguments": {
                "identities": [item.id for item in items],
                "generation": str(store.generation),
            },
        }
        token = json.loads(legacy_dispatch(store, json.dumps({"op": "prepare", **request})))
        execute = json.dumps({"op": "execute", "token": token, **request})
        result = json.loads(legacy_dispatch(store, execute))
        self.assertEqual((result["affected"], result["references"]), ("2", []))
        self.assertEqual(json.loads(legacy_dispatch(store, execute)), result)
        store.validate_startup()
        self.assertEqual(store.page_items(trashed=True).entries, ())
