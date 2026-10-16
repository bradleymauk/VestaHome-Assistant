"""Synthetic atomic Library operations; no storage, HA, provider or credentials."""

import unittest
from dataclasses import FrozenInstanceError
from datetime import UTC, datetime
from uuid import UUID

from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.library import LibraryError, MemoryLibrary
from custom_components.vestahome.domain.library_names import LibraryNameError
from custom_components.vestahome.domain.message import LogicalMessage


class LibraryTests(unittest.TestCase):
    def setUp(self):
        self.sequence = iter(UUID(int=index) for index in range(1, 200))
        self.library = MemoryLibrary(
            new_id=lambda: next(self.sequence), now=lambda: datetime(2026, 1, 1, tzinfo=UTC)
        )
        self.blank = LogicalMessage.blank()
        bits = [list(row) for row in self.blank.bits]
        bits[0][0] = "Red"
        self.red = LogicalMessage(bits)

    def test_create_is_trimmed_unique_across_categories_and_immutable(self):
        category = self.library.add_category(" Birthday ")
        item = self.library.create(" Candle ", category.id, self.red)
        self.assertEqual(item.name, "Candle")
        with self.assertRaisesRegex(LibraryError, "duplicate_name"):
            self.library.create("CANDLE", SAVED_CATEGORY_ID, self.blank)
        self.assertEqual(self.library.get(item.id), item)
        self.assertNotIn("Candle", repr(item))
        with self.assertRaises(FrozenInstanceError):
            item.name = "Changed"
        self.assertEqual(self.library.categories()[-1].id, SAVED_CATEGORY_ID)
        with self.assertRaisesRegex(LibraryError, "duplicate_category"):
            self.library.add_category(" saved ")

    def test_overwrite_preserves_identity_category_order_and_archives_prior_content(self):
        item = self.library.create("Candle", SAVED_CATEGORY_ID, self.red)
        replacement, backup = self.library.overwrite(item.id, item.revision, self.blank)
        self.assertEqual(
            (replacement.id, replacement.category_id, replacement.order),
            (item.id, item.category_id, item.order),
        )
        self.assertEqual(replacement.revision, 2)
        self.assertEqual(backup.message, self.red)
        self.assertNotEqual(backup.id, item.id)
        self.assertTrue(backup.trashed)
        before = (self.library.items(), self.library.items(trashed=True), self.library.generation)
        with self.assertRaisesRegex(LibraryError, "stale_revision"):
            self.library.overwrite(item.id, item.revision, self.red)
        self.assertEqual(
            before,
            (self.library.items(), self.library.items(trashed=True), self.library.generation),
        )

    def test_rename_move_delete_and_collision_safe_restore_keep_content(self):
        item = self.library.create("Candle", SAVED_CATEGORY_ID, self.red)
        category = self.library.add_category("Holiday")
        moved = self.library.move(item.id, item.revision, category.id)
        renamed = self.library.rename(item.id, moved.revision, " Lantern ")
        deleted = self.library.delete(item.id, renamed.revision)
        newer = self.library.create("LANTERN", SAVED_CATEGORY_ID, self.blank)
        restored = self.library.restore(item.id, deleted.revision)
        self.assertEqual(restored.name, "Lantern (restored 1)")
        self.assertEqual(
            (restored.id, restored.category_id, restored.message), (item.id, category.id, self.red)
        )
        self.assertEqual(self.library.get(newer.id), newer)

    def test_purged_items_cannot_be_restored_by_stale_identity_or_name(self):
        item = self.library.create("Candle", SAVED_CATEGORY_ID, self.red)
        deleted = self.library.delete(item.id, item.revision)
        self.library.purge(item.id, deleted.revision)
        newer = self.library.create("Candle", SAVED_CATEGORY_ID, self.blank)
        with self.assertRaisesRegex(LibraryError, "item_gone"):
            self.library.restore(item.id, deleted.revision)
        self.assertEqual(self.library.items(), (newer,))

    def test_invalid_inputs_or_factories_cannot_partially_mutate(self):
        before = self.library.generation
        for name in (" ", "A" * 81, "\ud800"):
            with self.assertRaises(LibraryNameError):
                self.library.create(name, SAVED_CATEGORY_ID, self.blank)
        for category, message in (("not-an-id", self.blank), (SAVED_CATEGORY_ID, [[1]])):
            with self.assertRaises(LibraryError):
                self.library.create("Candle", category, message)
        self.assertEqual(self.library.generation, before)
        self.assertEqual(self.library.items(), ())
        self.library._now = lambda: datetime(2026, 1, 1)
        with self.assertRaisesRegex(LibraryError, "invalid_clock"):
            self.library.create("Candle", SAVED_CATEGORY_ID, self.blank)
        self.assertEqual(self.library.generation, before)

    def test_repeated_recovery_copies_do_not_overwrite_each_other(self):
        item = self.library.create("Candle", SAVED_CATEGORY_ID, self.red)
        replacement, first = self.library.overwrite(item.id, item.revision, self.blank)
        _, second = self.library.overwrite(replacement.id, replacement.revision, self.red)
        one = self.library.restore(first.id, first.revision)
        two = self.library.restore(second.id, second.revision)
        self.assertEqual((one.name, two.name), ("Candle (restored 1)", "Candle (restored 2)"))
        self.assertEqual((one.message, two.message), (self.red, self.blank))

    def test_noops_boolean_revisions_and_failed_backup_identity_preserve_state(self):
        item = self.library.create("Candle", SAVED_CATEGORY_ID, self.red)
        before = self.library.generation
        self.assertEqual(self.library.rename(item.id, item.revision, " Candle "), item)
        self.assertEqual(self.library.move(item.id, item.revision, SAVED_CATEGORY_ID), item)
        self.assertEqual(self.library.generation, before)
        with self.assertRaisesRegex(LibraryError, "stale_revision"):
            self.library.delete(item.id, True)
        self.library._new_id = lambda: UUID(item.id)
        with self.assertRaisesRegex(LibraryError, "identity_collision"):
            self.library.overwrite(item.id, item.revision, self.blank)
        self.assertEqual(self.library.items(), (item,))
        self.assertEqual(self.library.items(trashed=True), ())
        self.assertEqual(self.library.generation, before)
