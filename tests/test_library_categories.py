"""Synthetic category/lifecycle/order reference-model tests, with no HA or I/O."""

import json
import unittest
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch
from uuid import UUID

from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.library import LibraryError, MemoryLibrary
from custom_components.vestahome.domain.library_names import LibraryNameError, restored_name
from custom_components.vestahome.domain.message import LogicalMessage


class LibraryCategoryTests(unittest.TestCase):
    def setUp(self):
        identities = iter(UUID(int=index) for index in range(1, 200))
        self.library = MemoryLibrary(
            new_id=lambda: next(identities), now=lambda: datetime(2026, 1, 1, tzinfo=UTC)
        )
        self.blank = LogicalMessage.blank()
        self.category = self.library.add_category("Holiday")

    def test_shared_user_category_lifecycle_traces(self):
        path = (
            Path(__file__).resolve().parents[1]
            / "contracts/spec/test-vectors/library-categories-v1.json"
        )
        vectors = json.loads(path.read_text(encoding="utf-8"))
        for case in vectors["cases"]:
            with self.subTest(case=case["id"]):
                library = MemoryLibrary()
                identities = {"saved": SAVED_CATEGORY_ID}
                for step in case["steps"]:
                    self.execute_step(library, identities, step)
                self.assertEqual(
                    [(category.id, category.name) for category in library.categories()],
                    [(identities[alias], name) for alias, name in case["categories"]],
                )
                for trashed, key in ((False, "active"), (True, "deleted")):
                    self.assertEqual(
                        [
                            (item.id, item.name, item.category_id)
                            for item in library.items(trashed=trashed)
                        ],
                        [
                            (identities[alias], name, identities[category])
                            for alias, name, category in case[key]
                        ],
                    )
                self.assertEqual(library.generation, case["generation"])

    def execute_step(self, library, identities, step):
        action, alias, *args = step
        if action == "category":
            identities[alias] = library.add_category(args[0]).id
        elif action == "save":
            identities[alias] = library.create(args[0], identities[args[1]], self.blank).id
        elif action == "renameCategory":
            category = next(
                value for value in library.categories() if value.id == identities[alias]
            )
            library.rename_category(category.id, category.revision, args[0])
        elif action == "deleteCategory":
            category = next(
                value for value in library.categories() if value.id == identities[alias]
            )
            library.delete_category(
                category.id, category.revision, library.generation, disposition=args[0]
            )
        elif action in {"delete", "restore"}:
            item = library.get(identities[alias])
            changed = getattr(library, action)(item.id, item.revision)
            self.assertEqual(changed.id, item.id)
            self.assertEqual(changed.message, item.message)
            self.assertEqual(changed.captured_utc, item.captured_utc)
        elif action == "orderCategories":
            library.reorder_categories([identities[value] for value in alias], library.generation)
        elif action == "orderItems":
            library.reorder_items(
                identities[alias], [identities[value] for value in args[0]], library.generation
            )
        elif action == "overwrite":
            item = library.get(identities[alias])
            bits = [list(row) for row in self.blank.bits]
            bits[0][0] = "Red"
            replacement, backup = library.overwrite(item.id, item.revision, LogicalMessage(bits))
            identities[args[0]] = backup.id
            self.assertEqual(replacement.message.bits[0][0], "Red")
            self.assertEqual(backup.message, item.message)
            self.assertEqual((replacement.id, replacement.order), (item.id, item.order))
        else:
            self.fail("Unknown shared scenario action")

    def state(self):
        return (
            self.library.categories(),
            self.library.items(),
            self.library.items(trashed=True),
            self.library.generation,
            dict(self.library._removed_categories),
            dict(self.library._markers),
            self.library._order,
        )

    def test_rename_keeps_identity_order_and_active_and_deleted_references(self):
        active = self.library.create("First", self.category.id, self.blank)
        item = self.library.create("Second", self.category.id, self.blank)
        deleted = self.library.delete(item.id, item.revision)
        renamed = self.library.rename_category(
            self.category.id, self.category.revision, " Festive "
        )
        self.assertEqual(renamed, replace(self.category, name="Festive", revision=2))
        self.assertEqual(self.library.get(active.id), active)
        self.assertEqual(self.library.get(item.id), deleted)
        self.assertEqual(deleted.deleted_category_name, "Holiday")
        restored = self.library.restore(item.id, deleted.revision)
        self.assertEqual(restored.category_id, renamed.id)
        self.assertIsNone(restored.deleted_category_name)
        self.assertEqual(self.library.categories(), (renamed, self.library.categories()[-1]))

    def test_protected_and_duplicate_category_edits_are_atomic_and_noops_stay_noops(self):
        before = self.state()
        for action in (
            lambda: self.library.rename_category(SAVED_CATEGORY_ID, 1, "Other"),
            lambda: self.library.delete_category(SAVED_CATEGORY_ID, 1, self.library.generation),
            lambda: self.library.reorder_categories(
                [SAVED_CATEGORY_ID, self.category.id], self.library.generation
            ),
        ):
            with self.assertRaisesRegex(LibraryError, "protected_category"):
                action()
            self.assertEqual(self.state(), before)
        with self.assertRaisesRegex(LibraryError, "duplicate_category"):
            self.library.rename_category(self.category.id, 1, " saved ")
        with self.assertRaises(LibraryNameError):
            self.library.rename_category(self.category.id, 1, " ")
        self.assertEqual(
            self.library.rename_category(self.category.id, 1, " Holiday "), self.category
        )
        self.library.reorder_categories(
            [self.category.id, SAVED_CATEGORY_ID], self.library.generation
        )
        self.assertEqual(self.state(), before)

    def test_keep_moves_only_active_items_and_recovery_recreates_missing_category_identity(self):
        active = self.library.create("First", self.category.id, self.blank)
        old = self.library.create("Second", self.category.id, self.blank)
        deleted = self.library.delete(old.id, old.revision)
        before = self.library.generation
        changed = self.library.delete_category(self.category.id, 1, before, disposition="keep")
        self.assertEqual(len(changed), 1)
        self.assertEqual(changed[0].category_id, SAVED_CATEGORY_ID)
        self.assertEqual(changed[0].id, active.id)
        self.assertEqual(changed[0].order, active.order)
        self.assertEqual(self.library.get(old.id), deleted)
        self.assertEqual(self.library.generation, before + 1)
        newer = self.library.add_category("Holiday")
        restored = self.library.restore(deleted.id, deleted.revision)
        categories = {category.id: category for category in self.library.categories()}
        self.assertEqual(restored.category_id, self.category.id)
        self.assertEqual(categories[self.category.id].name, "Holiday (restored 1)")
        self.assertEqual(categories[self.category.id].revision, 3)
        self.assertEqual(categories[newer.id], newer)
        self.assertEqual(self.library.categories()[-1].id, SAVED_CATEGORY_ID)
        with self.assertRaisesRegex(LibraryError, "stale_revision"):
            self.library.rename_category(self.category.id, 1, "Stale")

    def test_archive_category_is_one_generation_and_restores_names_without_touching_newer_items(
        self,
    ):
        first = self.library.create("First", self.category.id, self.blank)
        second = self.library.create("Second", self.category.id, self.blank)
        before = self.library.generation
        deleted = self.library.delete_category(self.category.id, 1, before, disposition="delete")
        self.assertEqual(self.library.generation, before + 1)
        self.assertEqual({item.id for item in deleted}, {first.id, second.id})
        self.assertTrue(
            all(item.trashed and item.deleted_category_name == "Holiday" for item in deleted)
        )
        self.assertEqual(len({item.deleted_utc for item in deleted}), 1)
        newer = self.library.create("FIRST", SAVED_CATEGORY_ID, self.blank)
        one = self.library.restore(first.id, 2)
        two = self.library.restore(second.id, 2)
        self.assertEqual((one.name, two.name), ("First (restored 1)", "Second"))
        self.assertEqual(one.category_id, self.category.id)
        self.assertEqual(two.category_id, self.category.id)
        self.assertEqual(self.library.get(newer.id), newer)
        self.assertEqual(self.library.categories()[0].name, "Holiday")

    def test_nonempty_stale_and_invalid_category_deletes_preserve_every_record(self):
        captured = self.library.generation
        self.library.create("First", self.category.id, self.blank)
        before = self.state()
        for generation, revision, disposition, code in (
            (captured, 1, "delete", "stale_generation"),
            (True, 1, "delete", "stale_generation"),
            (self.library.generation, True, "delete", "stale_revision"),
            (self.library.generation, 1, "empty", "category_not_empty"),
            (self.library.generation, 1, [], "invalid_disposition"),
        ):
            with self.subTest(code=code), self.assertRaisesRegex(LibraryError, code):
                self.library.delete_category(
                    self.category.id, revision, generation, disposition=disposition
                )
            self.assertEqual(self.state(), before)
        self.library._now = lambda: datetime(2026, 1, 1)
        with self.assertRaisesRegex(LibraryError, "invalid_clock"):
            self.library.delete_category(
                self.category.id, 1, self.library.generation, disposition="delete"
            )
        self.assertEqual(self.state(), before)

    def test_empty_category_removal_needs_no_clock_and_removed_identity_cannot_be_reallocated(self):
        self.library._now = lambda: None
        self.assertEqual(
            self.library.delete_category(self.category.id, 1, self.library.generation), ()
        )
        self.library._new_id = lambda: UUID(self.category.id)
        before = self.state()
        with self.assertRaisesRegex(LibraryError, "identity_collision"):
            self.library.add_category("Different")
        self.assertEqual(self.state(), before)

    def test_category_recreation_and_item_restore_commit_together_after_full_validation(self):
        item = self.library.create("First", self.category.id, self.blank)
        self.library.delete_category(
            self.category.id, 1, self.library.generation, disposition="delete"
        )
        before = self.state()
        calls = []

        def fail_item_name(name, occupied):
            calls.append(name)
            if len(calls) == 2:
                raise LibraryNameError()
            return restored_name(name, occupied)

        with patch("custom_components.vestahome.domain.library.restored_name", fail_item_name):
            with self.assertRaises(LibraryNameError):
                self.library.restore(item.id, 2)
        self.assertEqual(self.state(), before)

    def test_category_order_requires_exact_stable_id_permutation_and_current_generation(self):
        other = self.library.add_category("Other")
        item = self.library.create("First", self.category.id, self.blank)
        before = self.library.generation
        order = [other.id, self.category.id, SAVED_CATEGORY_ID]
        self.library.reorder_categories(order, before)
        self.assertEqual([category.id for category in self.library.categories()], order)
        self.assertEqual(self.library.get(item.id), item)
        state = self.state()
        self.library.reorder_categories(order, self.library.generation)
        self.assertEqual(self.state(), state)
        for invalid in ([other.id, other.id, SAVED_CATEGORY_ID], order[:-1], "invalid", [True] * 3):
            with self.assertRaises(LibraryError):
                self.library.reorder_categories(invalid, self.library.generation)
            self.assertEqual(self.state(), state)
        with self.assertRaisesRegex(LibraryError, "stale_generation"):
            self.library.reorder_categories(order, before)

    def test_item_reorder_stale_membership_and_overwrite_preserve_explicit_position(self):
        first = self.library.create("First", self.category.id, self.blank)
        second = self.library.create("Second", self.category.id, self.blank)
        unrelated = self.library.create("Other", SAVED_CATEGORY_ID, self.blank)
        order = [first.id, second.id]
        self.library.reorder_items(self.category.id, order, self.library.generation)
        self.assertEqual(
            [item.id for item in self.library.items() if item.category_id == self.category.id],
            order,
        )
        self.assertEqual(self.library.get(unrelated.id), unrelated)
        item = self.library.get(first.id)
        replacement, backup = self.library.overwrite(first.id, item.revision, self.blank)
        self.assertEqual(replacement.order, item.order)
        self.assertEqual(backup.order, item.order)
        self.assertEqual(backup.deleted_category_name, self.category.name)
        before = self.state()
        for invalid in (order[:-1], [first.id, first.id], [first.id, unrelated.id]):
            with self.assertRaisesRegex(LibraryError, "invalid_order"):
                self.library.reorder_items(self.category.id, invalid, self.library.generation)
            self.assertEqual(self.state(), before)
        self.library.reorder_items(self.category.id, order, self.library.generation)
        self.assertEqual(self.state(), before)
        captured = self.library.generation
        self.library.move(second.id, self.library.get(second.id).revision, SAVED_CATEGORY_ID)
        state = self.state()
        with self.assertRaisesRegex(LibraryError, "stale_generation"):
            self.library.reorder_items(self.category.id, order, captured)
        self.assertEqual(self.state(), state)

    def test_reordering_restored_recovery_copy_assigns_unique_ranks_and_preserves_capture(self):
        item = self.library.create("First", self.category.id, self.blank)
        replacement, backup = self.library.overwrite(item.id, 1, self.blank)
        restored = self.library.restore(backup.id, 1)
        self.assertEqual(restored.order, replacement.order)
        self.library.reorder_items(
            self.category.id, [restored.id, replacement.id], self.library.generation
        )
        members = [item for item in self.library.items() if item.category_id == self.category.id]
        self.assertEqual([item.id for item in members], [restored.id, replacement.id])
        self.assertEqual(len({item.order for item in members}), 2)
        self.assertTrue(all(item.captured_utc == replacement.captured_utc for item in members))

    def test_unicode_category_recreation_keeps_complete_scalars_and_clamps_before_saved(self):
        category = self.library.add_category("😀" * 40)
        item = self.library.create("First", category.id, self.blank)
        self.library.delete_category(category.id, 1, self.library.generation, disposition="delete")
        self.library.delete_category(self.category.id, 1, self.library.generation)
        newer = self.library.add_category(category.name)
        restored = self.library.restore(item.id, 2)
        categories = self.library.categories()
        recreated = next(value for value in categories if value.id == category.id)
        self.assertEqual(recreated.name, "😀" * 33 + " (restored 1)")
        self.assertEqual(recreated.name.encode("utf-16-le").decode("utf-16-le"), recreated.name)
        self.assertEqual(
            [value.id for value in categories], [newer.id, category.id, SAVED_CATEGORY_ID]
        )
        self.assertEqual(restored.category_id, category.id)

    def test_absent_recovery_metadata_does_not_attach_to_saved_or_same_named_category(self):
        item = self.library.create("First", self.category.id, self.blank)
        self.library.delete_category(
            self.category.id, 1, self.library.generation, disposition="delete"
        )
        self.library.add_category(self.category.name)
        self.library._removed_categories = {}
        before = self.state()
        with self.assertRaisesRegex(LibraryError, "category_missing"):
            self.library.restore(item.id, 2)
        self.assertEqual(self.state(), before)

    def test_reordered_item_revision_invalidates_old_overwrite_and_delete_confirmations(self):
        first = self.library.create("First", self.category.id, self.blank)
        second = self.library.create("Second", self.category.id, self.blank)
        self.library.reorder_items(self.category.id, [first.id, second.id], self.library.generation)
        before = self.state()
        for action in (
            lambda: self.library.overwrite(first.id, first.revision, self.blank),
            lambda: self.library.delete(second.id, second.revision),
        ):
            with self.assertRaisesRegex(LibraryError, "stale_revision"):
                action()
            self.assertEqual(self.state(), before)

    def test_capture_and_archive_metadata_distinguish_overwrite_from_lifecycle_edits(self):
        item = self.library.create("First", self.category.id, self.blank)
        self.library._now = lambda: datetime(2026, 2, 1, tzinfo=UTC)
        replacement, backup = self.library.overwrite(item.id, 1, self.blank)
        self.assertNotEqual(replacement.captured_utc, item.captured_utc)
        self.assertEqual(backup.captured_utc, item.captured_utc)
        self.assertEqual(backup.deleted_utc, replacement.captured_utc)
        self.library.rename_category(self.category.id, 1, "Festive")
        self.library.delete_category(
            self.category.id, 2, self.library.generation, disposition="delete"
        )
        self.assertEqual(self.library.get(backup.id), backup)
        archived = self.library.get(item.id)
        self.assertEqual(archived.captured_utc, replacement.captured_utc)
        self.assertEqual(archived.deleted_category_name, "Festive")
        recovered = self.library.restore(item.id, archived.revision)
        self.assertEqual(recovered.captured_utc, replacement.captured_utc)
