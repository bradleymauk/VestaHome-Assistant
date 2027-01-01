"""Library operations on disposable installed-schema stores with durable readback."""

import json
import unittest
from dataclasses import FrozenInstanceError
from datetime import datetime
from uuid import UUID

from test_catalog_mutations import CatalogMutationFixture, board
from test_catalog_storage import ROOT

from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.catalog_mutations import CatalogMutations
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.library_names import LibraryNameError, normalize_name
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.library_installation import packaged_catalog


class UserMutationFixture(CatalogMutationFixture):
    def setUp(self):
        super().setUp()
        self.text = packaged_catalog()
        self.blank = LogicalMessage.blank()
        self.red = board("Red")
        self.path = self.fresh()
        self.color = self.categories()[0].id

    def run_command(self, operation, *args, **kwargs):
        return self.act(self.path, lambda commands: operation(commands, *args, **kwargs))

    def item(self, identity):
        return self.transact(self.path, lambda catalog: catalog.records.item(identity), write=False)

    def categories(self):
        return self.transact(
            self.path,
            lambda catalog: tuple(
                catalog.records.category(row[0])
                for row in catalog.connection.execute(
                    "SELECT id FROM categories WHERE active=1 ORDER BY position"
                )
            ),
            write=False,
        )

    def items(self, *, trashed=False):
        return tuple(
            sorted(
                (item for item in self.users(self.path) if item.trashed == trashed),
                key=lambda item: (-item.order, item.id),
            )
        )

    @property
    def generation(self):
        return self.inspect(self.path).generation


class LibraryTests(UserMutationFixture, unittest.TestCase):
    def test_shared_recovery_names_through_the_domain_restore_path(self):
        vectors = json.loads(
            (ROOT / "contracts/spec/test-vectors/library-recovery-v1.json").read_text(
                encoding="utf-8"
            )
        )

        def expand(parts):
            return "".join(text * count for text, count in parts)

        for case in vectors["cases"]:
            with self.subTest(case=case["id"]):
                self.path = self.fresh()
                category = self.run_command(CatalogMutations.add_category, "Original category")
                item = self.run_command(
                    CatalogMutations.create,
                    expand(case["name"]),
                    category.id,
                    LogicalMessage.blank(),
                )
                deleted = self.run_command(CatalogMutations.delete, item.id, item.revision)
                occupied = tuple(
                    self.run_command(
                        CatalogMutations.create,
                        expand(parts),
                        SAVED_CATEGORY_ID,
                        LogicalMessage.blank(),
                    )
                    for parts in case["occupied"]
                )
                restored = self.run_command(CatalogMutations.restore, item.id, deleted.revision)
                self.assertEqual(restored.name, expand(case["expected"]))
                self.assertEqual(restored.id, item.id)
                self.assertEqual(restored.category_id, item.category_id)
                self.assertEqual(restored.message, item.message)
                self.assertEqual(normalize_name(restored.name), restored.name)
                for original in occupied:
                    self.assertEqual(self.item(original.id), original)

    def test_create_is_trimmed_unique_across_categories_and_immutable(self):
        category = self.run_command(CatalogMutations.add_category, " Birthday ")
        item = self.run_command(CatalogMutations.create, " Candle ", category.id, self.red)
        self.assertEqual(item.name, "Candle")
        with self.assertRaisesRegex(LibraryError, "duplicate_name"):
            self.run_command(CatalogMutations.create, "CANDLE", SAVED_CATEGORY_ID, self.blank)
        self.assertEqual(self.item(item.id), item)
        self.assertNotIn("Candle", repr(item))
        with self.assertRaises(FrozenInstanceError):
            item.name = "Changed"
        self.assertEqual(self.categories()[-1].id, SAVED_CATEGORY_ID)
        with self.assertRaisesRegex(LibraryError, "duplicate_category"):
            self.run_command(CatalogMutations.add_category, " saved ")

    def test_overwrite_preserves_identity_category_order_and_archives_prior_content(self):
        item = self.run_command(CatalogMutations.create, "Candle", SAVED_CATEGORY_ID, self.red)
        replacement, backup = self.run_command(
            CatalogMutations.overwrite, item.id, item.revision, self.blank
        )
        self.assertEqual(
            (replacement.id, replacement.category_id, replacement.order),
            (item.id, item.category_id, item.order),
        )
        self.assertEqual(replacement.revision, 2)
        self.assertEqual(backup.message, self.red)
        self.assertNotEqual(backup.id, item.id)
        self.assertTrue(backup.trashed)
        before = (self.items(), self.items(trashed=True), self.generation)
        with self.assertRaisesRegex(LibraryError, "stale_revision"):
            self.run_command(CatalogMutations.overwrite, item.id, item.revision, self.red)
        self.assertEqual(
            before,
            (self.items(), self.items(trashed=True), self.generation),
        )

    def test_rename_move_delete_and_collision_safe_restore_keep_content(self):
        item = self.run_command(CatalogMutations.create, "Candle", SAVED_CATEGORY_ID, self.red)
        category = self.run_command(CatalogMutations.add_category, "Holiday")
        moved = self.run_command(
            CatalogMutations.edit_saved_metadata, item.id, item.revision, category_id=category.id
        )
        renamed = self.run_command(
            CatalogMutations.edit_saved_metadata, item.id, moved.revision, name=" Lantern "
        )
        deleted = self.run_command(CatalogMutations.delete, item.id, renamed.revision)
        newer = self.run_command(CatalogMutations.create, "LANTERN", SAVED_CATEGORY_ID, self.blank)
        restored = self.run_command(CatalogMutations.restore, item.id, deleted.revision)
        self.assertEqual(restored.name, "Lantern (restored 1)")
        self.assertEqual(
            (restored.id, restored.category_id, restored.message), (item.id, category.id, self.red)
        )
        self.assertEqual(self.item(newer.id), newer)

    def test_purged_items_cannot_be_restored_by_stale_identity_or_name(self):
        item = self.run_command(CatalogMutations.create, "Candle", SAVED_CATEGORY_ID, self.red)
        deleted = self.run_command(CatalogMutations.delete, item.id, item.revision)
        self.run_command(CatalogMutations.purge, item.id, deleted.revision)
        newer = self.run_command(CatalogMutations.create, "Candle", SAVED_CATEGORY_ID, self.blank)
        with self.assertRaisesRegex(LibraryError, "item_gone"):
            self.run_command(CatalogMutations.restore, item.id, deleted.revision)
        self.assertEqual(self.items(), (newer,))

    def test_invalid_inputs_or_factories_cannot_partially_mutate(self):
        before = self.generation
        for name in (" ", "A" * 81, "\ud800"):
            with self.assertRaises(LibraryNameError):
                self.run_command(CatalogMutations.create, name, SAVED_CATEGORY_ID, self.blank)
        for category, message in (("not-an-id", self.blank), (SAVED_CATEGORY_ID, [[1]])):
            with self.assertRaises(LibraryError):
                self.run_command(CatalogMutations.create, "Candle", category, message)
        self.assertEqual(self.generation, before)
        self.assertEqual(self.items(), ())
        self.now = lambda: datetime(2026, 1, 1)
        with self.assertRaisesRegex(LibraryError, "invalid_clock"):
            self.run_command(CatalogMutations.create, "Candle", SAVED_CATEGORY_ID, self.blank)
        self.assertEqual(self.generation, before)

    def test_repeated_recovery_copies_do_not_overwrite_each_other(self):
        item = self.run_command(CatalogMutations.create, "Candle", SAVED_CATEGORY_ID, self.red)
        replacement, first = self.run_command(
            CatalogMutations.overwrite, item.id, item.revision, self.blank
        )
        _, second = self.run_command(
            CatalogMutations.overwrite, replacement.id, replacement.revision, self.red
        )
        one = self.run_command(CatalogMutations.restore, first.id, first.revision)
        two = self.run_command(CatalogMutations.restore, second.id, second.revision)
        self.assertEqual((one.name, two.name), ("Candle (restored 1)", "Candle (restored 2)"))
        self.assertEqual((one.message, two.message), (self.red, self.blank))

    def test_noops_boolean_revisions_and_failed_backup_identity_preserve_state(self):
        item = self.run_command(CatalogMutations.create, "Candle", SAVED_CATEGORY_ID, self.red)
        before = self.generation
        self.assertEqual(
            self.run_command(
                CatalogMutations.edit_saved_metadata, item.id, item.revision, name=" Candle "
            ).revision,
            item.revision,
        )
        self.assertEqual(
            self.run_command(
                CatalogMutations.edit_saved_metadata,
                item.id,
                item.revision,
                category_id=SAVED_CATEGORY_ID,
            ).revision,
            item.revision,
        )
        self.assertEqual(self.generation, before)
        with self.assertRaisesRegex(LibraryError, "stale_revision"):
            self.run_command(CatalogMutations.delete, item.id, True)
        self.new_id = lambda: UUID(item.id)
        with self.assertRaisesRegex(LibraryError, "identity_collision"):
            self.run_command(CatalogMutations.overwrite, item.id, item.revision, self.blank)
        self.assertEqual(self.items(), (item,))
        self.assertEqual(self.items(trashed=True), ())
        self.assertEqual(self.generation, before)

    def test_blank_is_available_as_category_but_never_as_board_identity(self):
        from custom_components.vestahome.domain.rotation_sources import BLANK_SOURCE_ID

        self.assertEqual(self.run_command(CatalogMutations.add_category, "blank").name, "blank")
        self.new_id = lambda: BLANK_SOURCE_ID
        with self.assertRaisesRegex(LibraryError, "protected_name"):
            self.run_command(CatalogMutations.create, "Ordinary", SAVED_CATEGORY_ID, self.blank)
        self.assertEqual(self.items(), ())
