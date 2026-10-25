"""Atomic explicit recovery in disposable legacy/catalog SQL, never live HA."""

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


class BulkRecoveryTests(CatalogMutationFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.path = self.fresh()
        self.store = self.reopen()

    def reopen(self):
        store = CatalogRepository(self.path, self.text, new_id=self.new_id, now=self.now)
        store.validate_startup()
        return store

    def execute(self, command, *args, **kwargs):
        token = self.store.prepare(command, *args, **kwargs)
        result = self.store.execute(token, command, *args, **kwargs)
        self.assertEqual(self.store.reconcile(token), result)
        self.assertEqual(self.store.execute(token, command, *args, **kwargs), result)
        return result

    def create_deleted(self, name):
        result = self.execute("create", name, SAVED_CATEGORY_ID, board("Blue"))
        identity, revision = result.references[0]
        self.execute("delete", identity, revision)
        return identity

    def test_selected_user_copies_keep_content_ids_and_allocate_names_once(self):
        first, second = self.create_deleted("Same"), self.create_deleted("Same")
        self.execute("create", "Same", SAVED_CATEGORY_ID, board("Red"))
        generation = self.store.page_items().generation
        result = self.execute("restore_selected", [first, second], generation)
        self.assertEqual(
            (result.generation, result.affected, result.references), (generation + 1, 2, ())
        )
        self.store = self.reopen()
        for identity, suffix in ((first, 1), (second, 2)):
            item = self.store.get(identity)
            self.assertEqual(item.name, f"Same (restored {suffix})")
            self.assertEqual(item.message, board("Blue"))
            self.assertFalse(item.trashed)

    def test_mixed_linked_selection_restores_original_before_user_even_when_requested_last(self):
        result = self.execute("replace_original", self.store.review_original(CANDLE), board("Blue"))
        identity, revision = result.references[0]
        self.execute("delete", identity, revision)
        generation = self.store.page_items().generation
        result = self.execute("restore_selected", [identity, CANDLE], generation)
        self.assertEqual(result.affected, 2)
        self.assertEqual(result.generation, generation + 1)
        self.assertFalse(self.store.get_original(CANDLE)[1].hidden)
        item = self.store.get(identity)
        self.assertFalse(item.trashed)
        self.assertEqual(item.name, "Candle (restored 1)")
        self.assertEqual(item.message, board("Blue"))

    def test_original_batch_keeps_revised_replacement_and_preserves_unselected_deletion(self):
        unselected = self.create_deleted("Untouched")
        replacement = self.execute(
            "replace_original", self.store.review_original(CANDLE), board("Red")
        )
        identity = replacement.references[0][0]
        self.execute("restore_selected", [CANDLE], replacement.generation)
        self.assertFalse(self.store.get(identity).trashed)
        self.assertEqual(self.store.get(identity).name, "Candle - revised")
        self.assertEqual(self.store.get(identity).message, board("Red"))
        self.assertTrue(self.store.get(unselected).trashed)

    def test_invalid_or_stale_selections_never_partially_restore(self):
        identity = self.create_deleted("Deleted")
        generation = self.store.page_items().generation
        for identities, expected_generation in (
            ([], generation),
            ([identity, identity], generation),
            ([identity] * 65, generation),
            ([identity, CANDLE], generation),
            ([identity], generation - 1),
        ):
            token = self.store.prepare("restore_selected", identities, expected_generation)
            before = self.path.read_bytes()
            with self.assertRaises(LibraryError):
                self.store.execute(token, "restore_selected", identities, expected_generation)
            self.assertEqual(self.path.read_bytes(), before)
            self.assertIsNone(self.store.reconcile(token))
            self.assertTrue(self.store.get(identity).trashed)

    def test_late_failure_rolls_back_original_link_archive_and_prior_user_recovery(self):
        identity = self.create_deleted("Deleted")
        replacement = self.execute(
            "replace_original", self.store.review_original(CANDLE), board("Red")
        )
        arguments = ([CANDLE, identity], replacement.generation)
        token = self.store.prepare("restore_selected", *arguments)
        before = self.path.read_bytes()
        with patch.object(
            CatalogMutations, "restore", side_effect=LibraryError("synthetic_failure")
        ):
            with self.assertRaises(LibraryError):
                self.store.execute(token, "restore_selected", *arguments)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertTrue(self.store.get_original(CANDLE)[1].hidden)
        self.assertFalse(self.store.get(replacement.references[0][0]).trashed)
        self.assertIsNone(self.store.reconcile(token))
        self.assertEqual(self.store.execute(token, "restore_selected", *arguments).affected, 2)

    def test_lost_commit_reply_reconciles_original_count_without_second_restore(self):
        identity = self.create_deleted("Deleted")
        arguments = ([identity], self.store.page_items().generation)
        token = self.store.prepare("restore_selected", *arguments)
        with patch.object(self.store, "_after_commit", side_effect=OSError("synthetic reply loss")):
            with self.assertRaises(LibraryStorageError):
                self.store.execute(token, "restore_selected", *arguments)
        self.store = self.reopen()
        result = self.store.reconcile(token)
        self.assertEqual(result.affected, 1)
        before = self.path.read_bytes()
        self.assertEqual(self.store.execute(token, "restore_selected", *arguments), result)
        self.assertEqual(self.path.read_bytes(), before)

    def test_bundled_snapshot_is_fixed_bounded_metadata_and_excludes_purged(self):
        self.execute("replace_original", self.store.review_original(CANDLE), board("Red"))
        before = self.path.read_bytes()
        # Even a linked replacement must not cause this list read to load a board.
        with patch(
            "custom_components.vestahome.library_records.LibraryRecords.item",
            side_effect=AssertionError("No payload read"),
        ):
            value = json.loads(dispatch(self.store, '{"op":"deleted_originals"}'))
        self.assertEqual(len(value["entries"]), 1)
        self.assertEqual(
            set(value["entries"][0]), {"id", "name", "revision", "category_id", "is_original"}
        )
        self.assertEqual(self.path.read_bytes(), before)
        self.execute("purge_original", CANDLE, 2, 1)
        self.assertEqual(
            json.loads(dispatch(self.store, '{"op":"deleted_originals"}'))["entries"], []
        )

    def test_bundled_availability_tracks_hidden_originals_not_deleted_user_saves(self):
        self.create_deleted("Deleted user board")
        self.assertEqual(self.store.deleted_originals()[1], ())
        replacement = self.execute(
            "replace_original", self.store.review_original(CANDLE), board("Red")
        )
        generation, originals = self.store.deleted_originals()
        self.assertEqual(generation, replacement.generation)
        self.assertEqual([entry[0] for entry in originals], [CANDLE])
        restored = self.execute("restore_selected", [CANDLE], generation)
        self.store = self.reopen()
        generation, originals = self.store.deleted_originals()
        self.assertEqual(generation, restored.generation)
        self.assertEqual(originals, ())
        retained = self.store.get(replacement.references[0][0])
        self.assertFalse(retained.trashed)
        self.assertEqual(retained.name, "Candle - revised")
        self.assertEqual(retained.message, board("Red"))

    def test_sixty_four_is_an_atomic_request_bound_not_a_library_capacity_limit(self):
        identities = [self.create_deleted(f"Board {index}") for index in range(64)]
        generation = self.store.page_items().generation
        result = self.execute("restore_selected", identities, generation)
        self.assertEqual((result.affected, result.generation), (64, generation + 1))
        self.assertEqual(len(self.store.page_items(limit=64).entries), 64)
        self.assertTrue(all(not self.store.get(identity).trashed for identity in identities))

    def test_legacy_wire_uses_same_atomic_batch_without_catalog_or_schema_change(self):
        from custom_components.vestahome.library_wire import dispatch as legacy_dispatch

        path = self.root / "legacy.sqlite3"
        LibraryDatabase(path).create()
        store = SqliteLibrary(path, new_id=self.new_id, now=self.now)
        items = [store.create(name, SAVED_CATEGORY_ID, board("Green")) for name in ("One", "Two")]
        for item in items:
            store.delete(item.id, item.revision)
        arguments = {"identities": [item.id for item in items], "generation": str(store.generation)}
        request = {"command": "restore_selected", "arguments": arguments}
        token = json.loads(legacy_dispatch(store, json.dumps({"op": "prepare", **request})))
        result = json.loads(
            legacy_dispatch(store, json.dumps({"op": "execute", "token": token, **request}))
        )
        self.assertEqual(result["affected"], "2")
        self.assertEqual(result["references"], [])
        store.validate_startup()
        for item in items:
            self.assertFalse(store.get(item.id).trashed)
            self.assertEqual(store.get(item.id).message, board("Green"))
