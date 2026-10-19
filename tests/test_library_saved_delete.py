"""Reviewed user-only batch archival in disposable legacy/catalog stores."""

import json
import unittest
from unittest.mock import patch
from uuid import uuid4

import test_library_edit as edits
from test_catalog_mutations import CatalogMutationFixture, board
from test_catalog_storage import CANDLE

from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.library_mutations import LibraryMutations
from custom_components.vestahome.library_catalog_records import CatalogRecords
from custom_components.vestahome.library_catalog_repository import CatalogRepository
from custom_components.vestahome.library_database import LibraryStorageError


class SavedDeletionTests(CatalogMutationFixture, unittest.TestCase):
    stores = edits.LibraryEditTests.stores
    execute = staticmethod(edits.LibraryEditTests.execute)

    def seed(self, store):
        return [
            self.execute(store, "create", name, SAVED_CATEGORY_ID, board("Blue")).references[0][0]
            for name in ("First", "Second", "Unselected")
        ]

    def test_exact_sixty_four_user_selection_is_admitted(self):
        self.new_id = uuid4
        for store, _, _ in self.stores():
            identities = [
                self.execute(
                    store, "create", f"Item {i}", SAVED_CATEGORY_ID, board("Blue")
                ).references[0][0]
                for i in range(64)
            ]
            generation = store.page_items().generation
            result = self.execute(store, "delete_selected", identities, generation)
            self.assertEqual(result.affected, 64)
            self.assertEqual(result.generation, generation + 1)
            self.assertTrue(all(store.get(identity).trashed for identity in identities))
            store.validate_startup()

    def test_wire_batch_one_generation_count_receipt_replay_and_recovery_collision(self):
        for store, path, dispatch in self.stores():
            first, second, untouched = self.seed(store)
            before = [store.get(identity) for identity in (first, second, untouched)]
            generation = store.page_items().generation
            descriptor = {
                "command": "delete_selected",
                "arguments": {"identities": [first, second], "generation": str(generation)},
            }
            token = json.loads(dispatch(store, json.dumps({"op": "prepare", **descriptor})))
            request = json.dumps({"op": "execute", "token": token, **descriptor})
            result = json.loads(dispatch(store, request))
            self.assertEqual(result["affected"], "2")
            self.assertEqual(result["references"], [])
            self.assertEqual(result["generation"], str(generation + 1))
            committed = path.read_bytes()
            self.assertEqual(json.loads(dispatch(store, request)), result)
            self.assertEqual(path.read_bytes(), committed)
            self.assertEqual(store.get(untouched), before[2])
            for identity, old in zip((first, second), before[:2], strict=True):
                item = store.get(identity)
                self.assertTrue(item.trashed)
                self.assertEqual(item.revision, old.revision + 1)
                self.assertEqual(item.message, old.message)
                self.assertEqual(item.captured_utc, old.captured_utc)
                self.assertEqual(item.deleted_category_name, "Saved")
                self.assertIsNotNone(item.deleted_utc)
            self.execute(store, "create", "First", SAVED_CATEGORY_ID, board("Red"))
            self.execute(store, "restore", first, store.get(first).revision)
            self.assertNotEqual(store.get(first).name, "First")
            store.validate_startup()

    def test_whole_selection_admission_and_wire_budget_never_partially_delete(self):
        for store, path, dispatch in self.stores():
            first, second, _ = self.seed(store)
            self.execute(store, "delete", second, store.get(second).revision)
            generation = store.page_items().generation
            for identities, expected_generation in (
                ([first, first], generation),
                ([first, second], generation),
                ([first, CANDLE], generation),
                ([], generation),
                ([first] * 65, generation),
                ([first], generation - 1),
            ):
                token = store.prepare("delete_selected", identities, expected_generation)
                before = path.read_bytes()
                with self.assertRaises(LibraryError):
                    store.execute(token, "delete_selected", identities, expected_generation)
                self.assertEqual(path.read_bytes(), before)
                self.assertFalse(store.get(first).trashed)
                self.assertIsNone(store.reconcile(token))
            before = path.read_bytes()
            for identities in ([], [first] * 65, "not a list"):
                with self.assertRaisesRegex(LibraryError, "invalid_saved_selection"):
                    dispatch(
                        store,
                        json.dumps(
                            {
                                "op": "prepare",
                                "command": "delete_selected",
                                "arguments": {
                                    "identities": identities,
                                    "generation": str(generation),
                                },
                            }
                        ),
                    )
                self.assertEqual(path.read_bytes(), before)

    def test_mid_batch_failure_rolls_back_items_and_receipt(self):
        for store, path, _ in self.stores():
            identities = self.seed(store)[:2]
            args = (identities, store.page_items().generation)
            token = store.prepare("delete_selected", *args)
            before = path.read_bytes()
            original = LibraryMutations.delete
            calls = 0

            def fail_second(commands, *values, original=original):
                nonlocal calls
                calls += 1
                if calls == 2:
                    raise LibraryError("invalid_saved_selection")
                return original(commands, *values)

            with patch.object(LibraryMutations, "delete", fail_second):
                with self.assertRaises(LibraryError):
                    store.execute(token, "delete_selected", *args)
            self.assertEqual(path.read_bytes(), before)
            self.assertIsNone(store.reconcile(token))
            self.assertEqual(store.execute(token, "delete_selected", *args).affected, 2)

    def test_lost_reply_reconciles_without_deleting_twice(self):
        for store, path, _ in self.stores():
            identities = self.seed(store)[:2]
            args = (identities, store.page_items().generation)
            token = store.prepare("delete_selected", *args)
            with patch.object(store, "_after_commit", side_effect=OSError("synthetic reply loss")):
                with self.assertRaises(LibraryStorageError):
                    store.execute(token, "delete_selected", *args)
            store.validate_startup()
            before = path.read_bytes()
            result = store.reconcile(token)
            self.assertEqual(result.affected, 2)
            self.assertEqual(store.execute(token, "delete_selected", *args), result)
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual([store.get(i).revision for i in identities], [2, 2])

    def test_catalog_linked_overlay_failure_rolls_back_and_original_stays_hidden(self):
        path = self.fresh()
        store = CatalogRepository(path, self.text, new_id=self.new_id, now=self.now)
        store.validate_startup()
        first = self.seed(store)[0]
        linked = self.execute(
            store, "replace_original", store.review_original(CANDLE), board("Red")
        )
        identity = linked.references[0][0]
        state = store.get_original(CANDLE)
        args = ([first, identity], linked.generation)
        token = store.prepare("delete_selected", *args)
        before = path.read_bytes()
        with patch.object(CatalogRecords, "update", side_effect=LibraryError("stale_generation")):
            with self.assertRaises(LibraryError):
                store.execute(token, "delete_selected", *args)
        self.assertEqual(path.read_bytes(), before)
        result = store.execute(token, "delete_selected", *args)
        self.assertEqual(result.affected, 2)
        after = store.get_original(CANDLE)
        self.assertEqual(after[1].hidden, state[1].hidden)
        self.assertEqual(after[1].replacement_id, identity)
        self.assertEqual(after[1].revision, state[1].revision + 1)
        store.validate_startup()
