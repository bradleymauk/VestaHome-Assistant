"""Independent shared catalog lifecycle consumer; synthetic memory, no HA/SQL."""

import json
import unittest
from dataclasses import FrozenInstanceError, replace
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.catalog_library import MemoryCatalogLibrary
from custom_components.vestahome.domain.graphic_catalog import parse_catalog
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage

ROOT = Path(__file__).resolve().parents[1]
CANDLE = "b34fa6e0-4d76-4fcb-9f82-51dad74b0002"


def board(color):
    bits = [list(row) for row in LogicalMessage.blank().bits]
    bits[0][0] = color
    return LogicalMessage(bits)


class CatalogLibraryTests(unittest.TestCase):
    def setUp(self):
        self.catalog = parse_catalog((ROOT / "contracts/spec/graphic-catalog-v1.json").read_text())
        self.library = self.new_library()

    def new_library(self, **kwargs):
        identities = iter(UUID(int=index) for index in range(1, 200))
        options = {
            "new_id": lambda: next(identities),
            "now": lambda: datetime(2026, 1, 1, tzinfo=UTC),
        }
        return MemoryCatalogLibrary(self.catalog, **(options | kwargs))

    def snapshot(self, library=None):
        library = library or self.library
        return (
            library.generation,
            library.categories(),
            library.items(),
            library.items(trashed=True),
            tuple(library.overlay(asset.identity) for asset in self.catalog.assets),
            tuple(sorted(library._markers.items())),
            tuple(sorted(library._removed_categories.items())),
            library._order,
        )

    def original_action(self, action, library=None):
        library = library or self.library
        state = library.overlay(CANDLE)
        return getattr(library, action)(CANDLE, state.revision, library.generation)

    def test_shared_lifecycle_traces_compare_full_payloads_and_identity_links(self):
        fixture = json.loads(
            (ROOT / "contracts/spec/test-vectors/library-catalog-lifecycle-v1.json").read_text()
        )
        self.assertEqual(fixture["schemaVersion"], 1)
        self.assertEqual(fixture["originalId"], CANDLE)
        self.assertEqual(fixture["originalPreset"], self.catalog.asset(CANDLE).preset_key)
        self.assertEqual(len(fixture["cases"]), 4)
        self.assertEqual(sum(len(case["steps"]) for case in fixture["cases"]), 21)
        for case in fixture["cases"]:
            library, aliases, payloads = self.new_library(), {}, {}
            for index, step in enumerate(case["steps"]):
                with self.subTest(case=case["id"], step=index):
                    self.execute_step(library, aliases, payloads, step)
                    state = library.overlay(CANDLE)
                    lifecycle = (
                        "purged" if state.purged else "recoverable" if state.hidden else "visible"
                    )
                    self.assertEqual(lifecycle, step["original"])
                    self.assertEqual(state.replacement_id, aliases.get(step["link"]))
                    for key, trashed in (("active", False), ("deleted", True)):
                        expected = {
                            aliases[alias]: (name, color) for alias, name, color in step[key]
                        }
                        actual = library.items(trashed=trashed)
                        self.assertEqual(
                            {item.id: (item.name, item.message.bits[0][0]) for item in actual},
                            expected,
                        )
                        for item in actual:
                            self.assertEqual(item.message, payloads[item.id])
                            self.assertEqual(
                                item.category_id, self.catalog.asset(CANDLE).category_id
                            )

    def execute_step(self, library, aliases, payloads, step):
        operation = step["op"]
        if operation in {"save", "cancelSave"}:
            review = library.review_original(CANDLE)
            self.assertEqual(review.message.bits[0][0], step["previewCell"])
            if operation == "cancelSave":
                return
            item, backup = library.replace_original(review, board(step["color"]))
            if step["alias"] in aliases:
                self.assertEqual(aliases[step["alias"]], item.id)
            else:
                aliases[step["alias"]] = item.id
            if backup is not None:
                self.assertEqual(backup.message, payloads[item.id])
                aliases[step["backup"]] = backup.id
                payloads[backup.id] = backup.message
            payloads[item.id] = item.message
        elif operation in {"hideOriginal", "purgeOriginal", "restoreOriginal"}:
            action = {
                "hideOriginal": "hide_original",
                "purgeOriginal": "purge_original",
                "restoreOriginal": "restore_original",
            }[operation]
            self.original_action(action, library)
        else:
            item = library.get(aliases[step["alias"]])
            if operation == "rename":
                library.rename(item.id, item.revision, step["name"])
            elif operation in {"delete", "recover", "purgeUser"}:
                action = {"delete": "delete", "recover": "restore", "purgeUser": "purge"}[operation]
                getattr(library, action)(item.id, item.revision)
            else:
                self.fail("Unknown shared catalog operation")

    def test_reserved_names_across_categories_even_when_hidden_or_purged(self):
        ordinary = self.library.create("Ordinary", SAVED_CATEGORY_ID, board("Blue"))
        another = self.library.add_category("Another category")
        for state in ("visible", "hidden", "purged"):
            if state == "hidden":
                self.original_action("hide_original")
            elif state == "purged":
                self.original_action("purge_original")
            before = self.snapshot()
            for category in (SAVED_CATEGORY_ID, another.id):
                with self.assertRaisesRegex(LibraryError, "catalog_confirmation_required"):
                    self.library.create(" candle ", category, board("Red"))
            with self.assertRaisesRegex(LibraryError, "duplicate_name"):
                self.library.rename(ordinary.id, ordinary.revision, "CANDLE")
            self.assertEqual(before, self.snapshot())
        with self.assertRaisesRegex(LibraryError, "duplicate_category"):
            self.library.add_category(" birthday ")

    def test_overwrite_keeps_slot_identity_and_archives_prior_capture_and_message(self):
        first, backup = self.library.replace_original(
            self.library.review_original(CANDLE), board("Blue")
        )
        self.assertIsNone(backup)
        self.library._now = lambda: datetime(2026, 2, 1, tzinfo=UTC)
        generation = self.library.generation
        second, backup = self.library.replace_original(
            self.library.review_original(CANDLE), board("Red")
        )
        self.assertEqual(
            (second.id, second.category_id, second.order),
            (first.id, first.category_id, first.order),
        )
        self.assertEqual(backup.message, first.message)
        self.assertEqual(backup.captured_utc, first.captured_utc)
        self.assertNotEqual(backup.id, second.id)
        self.assertNotEqual(first.captured_utc, second.captured_utc)
        self.assertEqual(self.library.generation, generation + 1)
        self.assertNotEqual(self.library.overlay(CANDLE).replacement_id, backup.id)
        before = self.snapshot()
        with self.assertRaisesRegex(LibraryError, "catalog_confirmation_required"):
            self.library.overwrite(second.id, second.revision, board("Green"))
        self.assertEqual(before, self.snapshot())

    def test_stale_or_malformed_review_cannot_change_content_link_or_generation(self):
        review = self.library.review_original(CANDLE)
        self.library.create("Unrelated", SAVED_CATEGORY_ID, board("Blue"))
        before = self.snapshot()
        with self.assertRaisesRegex(LibraryError, "stale_catalog_review"):
            self.library.replace_original(review, board("Red"))
        self.assertEqual(before, self.snapshot())
        review = self.library.review_original(CANDLE)
        for changes in (
            {"generation": True},
            {"overlay_revision": True},
            {"catalog_revision": True},
            {"linked_revision": 1},
            {"message": None},
        ):
            with self.subTest(changes=tuple(changes)), self.assertRaises(LibraryError):
                replace(review, **changes)
        with self.assertRaises(FrozenInstanceError):
            review.message = board("Green")
        with self.assertRaises(LibraryError):
            self.library.replace_original(replace(review, message=board("White")), board("Red"))
        self.assertEqual(before, self.snapshot())
        self.assertNotIn("Blank", repr(review))

    def test_changed_link_fences_confirmation_and_old_user_recovers_with_suffix(self):
        item, _ = self.library.replace_original(self.library.review_original(CANDLE), board("Blue"))
        old = self.library.review_original(CANDLE)
        deleted = self.library.delete(item.id, item.revision)
        before = self.snapshot()
        with self.assertRaisesRegex(LibraryError, "stale_catalog_review"):
            self.library.replace_original(old, board("Red"))
        self.assertEqual(before, self.snapshot())
        newer, _ = self.library.replace_original(self.library.review_original(CANDLE), board("Red"))
        self.assertNotEqual(item.id, newer.id)
        recovered = self.library.restore(deleted.id, deleted.revision)
        self.assertEqual(recovered.name, "Candle (restored 1)")
        self.assertEqual(recovered.message, item.message)
        self.assertEqual(self.library.overlay(CANDLE).replacement_id, newer.id)

    def test_failed_clock_and_identity_admission_leave_every_record_unchanged(self):
        options = (
            {"now": lambda: datetime(2026, 1, 1)},
            {"new_id": lambda: CANDLE},
            {"new_id": lambda: self.catalog.categories[0].identity},
        )
        for option in options:
            library = self.new_library(**option)
            before = self.snapshot(library)
            with self.assertRaises(LibraryError):
                library.replace_original(library.review_original(CANDLE), board("Blue"))
            self.assertEqual(before, self.snapshot(library))
        item, _ = self.library.replace_original(self.library.review_original(CANDLE), board("Blue"))
        self.library._now = lambda: datetime(2026, 1, 1)
        before = self.snapshot()
        with self.assertRaises(LibraryError):
            self.original_action("restore_original")
        self.assertEqual(before, self.snapshot())
        self.assertEqual(self.library.get(item.id), item)

    def test_case_only_rename_keeps_link_and_other_reserved_rename_is_rejected(self):
        item, _ = self.library.replace_original(self.library.review_original(CANDLE), board("Blue"))
        renamed = self.library.rename(item.id, item.revision, "CANDLE")
        self.assertEqual(self.library.overlay(CANDLE).replacement_id, item.id)
        before = self.snapshot()
        with self.assertRaisesRegex(LibraryError, "duplicate_name"):
            self.library.rename(item.id, renamed.revision, "Cake")
        self.assertEqual(before, self.snapshot())
        detached = self.library.rename(item.id, renamed.revision, "Personal")
        self.assertEqual(
            (detached.id, detached.message, detached.order), (item.id, item.message, item.order)
        )
        self.assertFalse(self.library.overlay(CANDLE).hidden)
        self.assertIsNone(self.library.overlay(CANDLE).replacement_id)

    def test_noops_and_exact_non_boolean_revision_generation_fences(self):
        before = self.snapshot()
        self.original_action("restore_original")
        self.assertEqual(before, self.snapshot())
        self.original_action("hide_original")
        before = self.snapshot()
        self.original_action("hide_original")
        self.assertEqual(before, self.snapshot())
        state = self.library.overlay(CANDLE)
        for revision, generation in (
            (state.revision, True),
            (True, self.library.generation),
            (state.revision - 1, self.library.generation),
        ):
            with self.assertRaises(LibraryError):
                self.library.purge_original(CANDLE, revision, generation)
        self.assertEqual(before, self.snapshot())
        self.original_action("purge_original")
        before = self.snapshot()
        self.original_action("purge_original")
        self.assertEqual(before, self.snapshot())
        with self.assertRaisesRegex(LibraryError, "original_gone"):
            self.original_action("restore_original")
        self.assertEqual(before, self.snapshot())

    def test_purged_user_cannot_be_recovered_by_stale_undo(self):
        item, _ = self.library.replace_original(self.library.review_original(CANDLE), board("Blue"))
        item = self.library.delete(item.id, item.revision)
        self.library.purge(item.id, item.revision)
        before = self.snapshot()
        with self.assertRaisesRegex(LibraryError, "item_gone"):
            self.library.restore(item.id, item.revision)
        self.assertEqual(before, self.snapshot())
        self.assertIsNone(self.library.overlay(CANDLE).replacement_id)
        self.assertTrue(self.library.overlay(CANDLE).hidden)

    def test_nonempty_original_category_requires_explicit_disposition(self):
        category = self.library.categories()[0]
        before = self.snapshot()
        operations = (
            lambda: self.library.delete_category(
                category.id, category.revision, self.library.generation
            ),
        )
        for operation in operations:
            with self.assertRaisesRegex(LibraryError, "category_not_empty"):
                operation()
            self.assertEqual(before, self.snapshot())

    def test_combined_reference_has_each_original_once_and_immutable_payloads(self):
        originals = [
            graphic
            for category in self.library.categories()
            for graphic in self.library.graphics(category.id)
        ]
        self.assertEqual(len(originals), 30)
        self.assertEqual(
            {graphic.id for graphic in originals}, {asset.identity for asset in self.catalog.assets}
        )
        self.assertTrue(all(graphic.is_original for graphic in originals))
        for graphic in originals:
            self.assertEqual(graphic.message, self.catalog.asset(graphic.id).message)
        with self.assertRaises(FrozenInstanceError):
            originals[0].name = "Mutated"

    def test_original_move_category_rename_and_replacement_keep_current_placement(self):
        category = self.library.add_category("Custom")
        original = self.catalog.asset(CANDLE)
        state = self.library.overlay(CANDLE)
        self.library.move_original(CANDLE, state.revision, self.library.generation, category.id)
        category = self.library.rename_category(category.id, category.revision, "Renamed")
        self.assertEqual([graphic.id for graphic in self.library.graphics(category.id)], [CANDLE])
        self.assertNotIn(
            CANDLE, [graphic.id for graphic in self.library.graphics(original.category_id)]
        )
        item, _ = self.library.replace_original(self.library.review_original(CANDLE), board("Blue"))
        self.assertEqual(item.category_id, category.id)
        self.assertEqual([graphic.id for graphic in self.library.graphics(category.id)], [item.id])
        self.original_action("restore_original")
        self.assertEqual([graphic.id for graphic in self.library.graphics(category.id)], [CANDLE])
        self.assertEqual(self.library.get(item.id).deleted_category_name, "Renamed")
        self.assertEqual(self.catalog.asset(CANDLE), original)

    def test_combined_reorder_keeps_custom_original_slot_through_replace_and_restore(self):
        category = self.catalog.asset(CANDLE).category_id
        initial = self.library.graphics(category)
        expected = [graphic.id for graphic in initial if graphic.id != CANDLE] + [CANDLE]
        generation = self.library.generation
        self.library.reorder_items(category, expected, generation)
        self.assertEqual(self.library.generation, generation + 1)
        self.assertEqual([graphic.id for graphic in self.library.graphics(category)], expected)
        item, _ = self.library.replace_original(self.library.review_original(CANDLE), board("Blue"))
        replaced = [item.id if identity == CANDLE else identity for identity in expected]
        self.assertEqual([graphic.id for graphic in self.library.graphics(category)], replaced)
        self.original_action("restore_original")
        self.assertEqual([graphic.id for graphic in self.library.graphics(category)], expected)
        self.assertEqual(self.library.get(item.id).message, board("Blue"))

    def test_mixed_reorder_rejects_hidden_deleted_duplicate_missing_and_foreign_ids(self):
        category = self.catalog.asset(CANDLE).category_id
        item, _ = self.library.replace_original(self.library.review_original(CANDLE), board("Blue"))
        other = self.library.create("Ordinary", category, board("Red"))
        current = [graphic.id for graphic in self.library.graphics(category)]
        reversed_order = list(reversed(current))
        review = self.library.review_original(CANDLE)
        self.library.reorder_items(category, reversed_order, self.library.generation)
        self.assertEqual(
            [graphic.id for graphic in self.library.graphics(category)], reversed_order
        )
        self.assertEqual(self.library.get(other.id).message, other.message)
        before = self.snapshot()
        with self.assertRaisesRegex(LibraryError, "stale_catalog_review"):
            self.library.replace_original(review, board("Green"))
        foreign = self.library.graphics(self.library.categories()[0].id)[0].id
        invalid_orders = (
            current[:-1],
            current + [item.id],
            [CANDLE, *current[1:]],
            [foreign, *current[1:]],
        )
        for identities in invalid_orders:
            with self.assertRaises(LibraryError):
                self.library.reorder_items(category, identities, self.library.generation)
            self.assertEqual(before, self.snapshot())
        with self.assertRaises(LibraryError):
            self.library.reorder_items(category, current, True)
        self.assertEqual(before, self.snapshot())

    def test_moving_replacement_does_not_move_the_installed_original_assignment(self):
        item, _ = self.library.replace_original(self.library.review_original(CANDLE), board("Blue"))
        original_category = item.category_id
        moved = self.library.move(item.id, item.revision, SAVED_CATEGORY_ID)
        self.assertEqual(moved.id, item.id)
        self.assertEqual(moved.message, item.message)
        self.assertEqual(moved.order, item.order)
        self.original_action("restore_original")
        self.assertIn(CANDLE, [graphic.id for graphic in self.library.graphics(original_category)])
        self.assertEqual(self.library.get(item.id).category_id, SAVED_CATEGORY_ID)
        self.assertEqual(self.library.get(item.id).deleted_category_name, "Saved")

    def test_drag_to_new_category_validates_then_changes_both_once(self):
        state = self.library.overlay(CANDLE)
        before = self.snapshot()
        for name in ("", " Birthday ", "x" * 81):
            with self.assertRaises(ValueError):
                self.library.move_graphic_to_new_category(
                    CANDLE, state.revision, self.library.generation, name
                )
            self.assertEqual(before, self.snapshot())
        generation = self.library.generation
        category, moved = self.library.move_graphic_to_new_category(
            CANDLE, state.revision, generation, " New "
        )
        self.assertEqual(self.library.generation, generation + 1)
        self.assertEqual(moved.original_id, CANDLE)
        self.assertEqual(moved.category_id, category.id)
        self.assertEqual(category.name, "New")
        self.assertEqual(self.library.categories()[-1].id, SAVED_CATEGORY_ID)
        self.assertEqual(
            self.library.graphics(category.id)[0].message, self.catalog.asset(CANDLE).message
        )
        user = self.library.create("User", SAVED_CATEGORY_ID, board("Red"))
        generation = self.library.generation
        user_category, moved_user = self.library.move_graphic_to_new_category(
            user.id, user.revision, generation, "User category"
        )
        self.assertEqual(self.library.generation, generation + 1)
        self.assertEqual(
            (moved_user.id, moved_user.message, moved_user.order),
            (user.id, user.message, user.order),
        )
        self.assertEqual(moved_user.category_id, user_category.id)

    def test_new_category_identity_failure_or_stale_source_creates_nothing(self):
        state = self.library.overlay(CANDLE)
        self.library._new_id = lambda: CANDLE
        before = self.snapshot()
        with self.assertRaisesRegex(LibraryError, "identity_collision"):
            self.library.move_graphic_to_new_category(
                CANDLE, state.revision, self.library.generation, "New"
            )
        self.assertEqual(before, self.snapshot())
        with self.assertRaises(LibraryError):
            self.library.move_graphic_to_new_category(
                CANDLE, state.revision + 1, self.library.generation, "New"
            )
        self.assertEqual(before, self.snapshot())
        with self.assertRaises(LibraryError):
            self.library.move_graphic_to_new_category(
                [], state.revision, self.library.generation, "New"
            )
        self.assertEqual(before, self.snapshot())

    def test_category_order_is_complete_identity_sequence_with_saved_last_and_noop(self):
        order = [category.id for category in self.library.categories()]
        before = self.snapshot()
        self.library.reorder_categories(order, self.library.generation)
        self.assertEqual(before, self.snapshot())
        changed = list(reversed(order[:-1])) + [SAVED_CATEGORY_ID]
        self.library.reorder_categories(changed, self.library.generation)
        self.assertEqual([category.id for category in self.library.categories()], changed)
        before = self.snapshot()
        for invalid in (changed[:-1], [SAVED_CATEGORY_ID, *changed[:-1]], changed + [changed[0]]):
            with self.assertRaises(LibraryError):
                self.library.reorder_categories(invalid, self.library.generation)
            self.assertEqual(before, self.snapshot())

    def test_hidden_original_recreates_removed_category_identity_without_merging_reused_name(self):
        category = self.library.add_category("Moved")
        state = self.library.overlay(CANDLE)
        self.library.move_original(CANDLE, state.revision, self.library.generation, category.id)
        self.original_action("hide_original")
        self.library.delete_category(
            category.id, category.revision, self.library.generation, disposition="delete"
        )
        unrelated = self.library.add_category("Moved")
        generation = self.library.generation
        self.original_action("restore_original")
        restored = next(value for value in self.library.categories() if value.id == category.id)
        self.assertEqual(restored.name, "Moved (restored 1)")
        self.assertGreater(restored.revision, category.revision)
        self.assertNotEqual(restored.id, unrelated.id)
        self.assertEqual([item.id for item in self.library.graphics(restored.id)], [CANDLE])
        self.assertEqual(self.library.graphics(unrelated.id), ())
        self.assertEqual(self.library.generation, generation + 1)
        self.assertEqual(self.library.categories()[-1].id, SAVED_CATEGORY_ID)

    def test_keep_category_moves_all_original_assignments_but_only_active_user_records(self):
        category_id = self.catalog.asset(CANDLE).category_id
        category = next(value for value in self.library.categories() if value.id == category_id)
        item, _ = self.library.replace_original(self.library.review_original(CANDLE), board("Blue"))
        old = self.library.create("Already deleted", category_id, board("Red"))
        old = self.library.delete(old.id, old.revision)
        originals = tuple(
            asset for asset in self.catalog.assets if asset.category_id == category_id
        )
        generation = self.library.generation
        self.library.delete_category(category_id, category.revision, generation, disposition="keep")
        self.assertEqual(self.library.generation, generation + 1)
        for asset in originals:
            self.assertEqual(self.library.overlay(asset.identity).category_id, SAVED_CATEGORY_ID)
            self.assertEqual(self.catalog.asset(asset.identity), asset)
        moved = self.library.get(item.id)
        self.assertEqual(
            (moved.category_id, moved.message, moved.order, moved.captured_utc),
            (SAVED_CATEGORY_ID, item.message, item.order, item.captured_utc),
        )
        self.assertEqual(self.library.get(old.id), old)
        self.assertNotIn(category_id, [value.id for value in self.library.categories()])
        self.original_action("restore_original")
        self.assertIn(CANDLE, [value.id for value in self.library.graphics(SAVED_CATEGORY_ID)])

    def test_delete_category_stages_original_visibility_and_one_shared_user_archive_timestamp(self):
        category_id = self.catalog.asset(CANDLE).category_id
        category = next(value for value in self.library.categories() if value.id == category_id)
        replacement, _ = self.library.replace_original(
            self.library.review_original(CANDLE), board("Blue")
        )
        user = self.library.create("User", category_id, board("Red"))
        already = self.library.create("Prior", category_id, board("White"))
        already = self.library.delete(already.id, already.revision)
        self.library._now = lambda: datetime(2026, 2, 1, tzinfo=UTC)
        generation = self.library.generation
        changed = self.library.delete_category(
            category_id, category.revision, generation, disposition="delete"
        )
        self.assertEqual(self.library.generation, generation + 1)
        self.assertEqual({value.id for value in changed}, {replacement.id, user.id})
        self.assertEqual(len({value.deleted_utc for value in changed}), 1)
        for value in changed:
            self.assertEqual(value.deleted_category_name, "Birthday")
            original = replacement if value.id == replacement.id else user
            self.assertEqual(
                (value.message, value.captured_utc, value.order),
                (original.message, original.captured_utc, original.order),
            )
        self.assertEqual(self.library.get(already.id), already)
        for asset in self.catalog.assets:
            if asset.category_id == category_id:
                self.assertTrue(self.library.overlay(asset.identity).hidden)
        restored = self.library.restore(replacement.id, self.library.get(replacement.id).revision)
        self.assertEqual(restored.name, "Candle")
        self.assertEqual(restored.category_id, category_id)
        self.assertEqual(self.library.overlay(CANDLE).replacement_id, replacement.id)

    def test_empty_removal_moves_hidden_original_to_saved_and_preserves_archived_user_reference(
        self,
    ):
        state = self.library.overlay(CANDLE)
        category, _ = self.library.move_graphic_to_new_category(
            CANDLE, state.revision, self.library.generation, "Only hidden"
        )
        item = self.library.create("Archived", category.id, board("Blue"))
        item = self.library.delete(item.id, item.revision)
        self.original_action("hide_original")
        self.library.delete_category(category.id, category.revision, self.library.generation)
        self.assertEqual(self.library.overlay(CANDLE).category_id, SAVED_CATEGORY_ID)
        self.assertEqual(self.library.get(item.id), item)
        self.original_action("restore_original")
        self.assertIn(CANDLE, [value.id for value in self.library.graphics(SAVED_CATEGORY_ID)])
        restored = self.library.restore(item.id, item.revision)
        self.assertEqual(restored.category_id, category.id)

    def test_restore_original_archives_elsewhere_replacement_and_recreates_original_category_atomically(
        self,
    ):
        category_id = self.catalog.asset(CANDLE).category_id
        category = next(value for value in self.library.categories() if value.id == category_id)
        item, _ = self.library.replace_original(self.library.review_original(CANDLE), board("Blue"))
        item = self.library.move(item.id, item.revision, SAVED_CATEGORY_ID)
        self.library.delete_category(
            category.id, category.revision, self.library.generation, disposition="delete"
        )
        self.library._now = lambda: datetime(2026, 1, 1)
        before = self.snapshot()
        with self.assertRaises(LibraryError):
            self.original_action("restore_original")
        self.assertEqual(before, self.snapshot())
        self.library._now = lambda: datetime(2026, 2, 1, tzinfo=UTC)
        generation = self.library.generation
        self.original_action("restore_original")
        self.assertEqual(self.library.generation, generation + 1)
        self.assertIn(CANDLE, [value.id for value in self.library.graphics(category_id)])
        archived = self.library.get(item.id)
        self.assertTrue(archived.trashed)
        self.assertEqual(archived.deleted_category_name, "Saved")
        self.assertEqual(archived.message, item.message)

    def test_new_replacement_after_removed_category_does_not_leave_empty_category_on_failure(self):
        category_id = self.catalog.asset(CANDLE).category_id
        category = next(value for value in self.library.categories() if value.id == category_id)
        self.library.delete_category(
            category.id, category.revision, self.library.generation, disposition="delete"
        )
        self.library._now = lambda: datetime(2026, 1, 1)
        before = self.snapshot()
        with self.assertRaises(LibraryError):
            self.library.replace_original(self.library.review_original(CANDLE), board("Blue"))
        self.assertEqual(before, self.snapshot())
        self.library._now = lambda: datetime(2026, 2, 1, tzinfo=UTC)
        generation = self.library.generation
        item, _ = self.library.replace_original(self.library.review_original(CANDLE), board("Blue"))
        self.assertEqual(self.library.generation, generation + 1)
        self.assertEqual(item.category_id, category_id)
        self.assertEqual([value.id for value in self.library.graphics(category_id)], [item.id])

    def test_rename_away_recreates_missing_original_category_without_changing_user_payload(self):
        category_id = self.catalog.asset(CANDLE).category_id
        category = next(value for value in self.library.categories() if value.id == category_id)
        item, _ = self.library.replace_original(self.library.review_original(CANDLE), board("Blue"))
        item = self.library.move(item.id, item.revision, SAVED_CATEGORY_ID)
        self.library.delete_category(
            category.id, category.revision, self.library.generation, disposition="delete"
        )
        renamed = self.library.rename(item.id, item.revision, "Personal candle")
        self.assertEqual(
            (renamed.id, renamed.message, renamed.order, renamed.category_id),
            (item.id, item.message, item.order, SAVED_CATEGORY_ID),
        )
        self.assertIn(CANDLE, [value.id for value in self.library.graphics(category_id)])
        self.assertIsNone(self.library.overlay(CANDLE).replacement_id)

    def test_failed_or_stale_group_removal_changes_no_category_user_or_original(self):
        category_id = self.catalog.asset(CANDLE).category_id
        category = next(value for value in self.library.categories() if value.id == category_id)
        self.library.create("User", category_id, board("Red"))
        before = self.snapshot()
        for revision, generation, disposition in (
            (True, self.library.generation, "delete"),
            (category.revision, True, "keep"),
            (category.revision + 1, self.library.generation, "delete"),
            (category.revision, self.library.generation, "invalid"),
        ):
            with self.assertRaises(LibraryError):
                self.library.delete_category(
                    category_id, revision, generation, disposition=disposition
                )
            self.assertEqual(before, self.snapshot())
        self.library._now = lambda: datetime(2026, 1, 1)
        with self.assertRaises(LibraryError):
            self.library.delete_category(
                category_id, category.revision, self.library.generation, disposition="delete"
            )
        self.assertEqual(before, self.snapshot())
        with self.assertRaisesRegex(LibraryError, "protected_category"):
            self.library.delete_category(
                SAVED_CATEGORY_ID, 1, self.library.generation, disposition="keep"
            )
        self.assertEqual(before, self.snapshot())

    def test_missing_recovery_metadata_never_silently_attaches_original_to_saved(self):
        category_id = self.catalog.asset(CANDLE).category_id
        category = next(value for value in self.library.categories() if value.id == category_id)
        self.library.delete_category(
            category.id, category.revision, self.library.generation, disposition="delete"
        )
        self.library._removed_categories.pop(category_id)
        before = self.snapshot()
        with self.assertRaisesRegex(LibraryError, "category_missing"):
            self.original_action("restore_original")
        self.assertEqual(before, self.snapshot())
        with self.assertRaisesRegex(LibraryError, "category_missing"):
            self.library.replace_original(self.library.review_original(CANDLE), board("Blue"))
        self.assertEqual(before, self.snapshot())
