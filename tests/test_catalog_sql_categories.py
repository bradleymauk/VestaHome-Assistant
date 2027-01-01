"""Shared mixed-category/order cases through SQL candidate commands and reopen."""

import json
import unittest
from contextlib import closing
from datetime import UTC, datetime
from unittest.mock import patch

from test_catalog_mutations import CatalogMutationFixture, board
from test_catalog_storage import CANDLE, ROOT

from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.library_database import LibraryDatabase


class CatalogSqlCategoryTests(CatalogMutationFixture, unittest.TestCase):
    def graphics(self, path, category):
        with closing(LibraryDatabase(path)._connect(readonly=True)) as connection:
            return connection.execute(
                "SELECT o.id,a.name,o.rank FROM catalog_overlays o JOIN catalog_assets a ON a.id=o.id "
                "WHERE o.hidden=0 AND o.category_id=? UNION ALL SELECT id,name,rank FROM items "
                "WHERE trashed=0 AND category_id=? ORDER BY 3 DESC,1",
                (category, category),
            ).fetchall()

    def category(self, path):
        return self.transact(
            path, lambda catalog: catalog.catalog.asset(CANDLE).category_id, write=False
        )

    def remove(self, path, category_id, disposition):
        def action(commands):
            category = commands.records.category(category_id)
            return commands.delete_category(
                category.id, category.revision, commands.records.generation, disposition=disposition
            )

        return self.act(path, action)

    def test_all_four_shared_category_cases_preserve_payloads_and_identity(self):
        fixture = json.loads(
            (ROOT / "contracts/spec/test-vectors/library-catalog-categories-v1.json").read_text()
        )
        cases = [case for case in fixture["cases"] if "python" in case["consumers"]]
        self.assertEqual((fixture["schemaVersion"], len(cases)), (1, 4))
        self.assertEqual(len({case["id"] for case in cases}), 4)
        for case in cases:
            with self.subTest(case=case["id"]):
                path = self.fresh()
                if "orderedNames" in case:
                    self.check_slot(path, case)
                elif "disposition" in case:
                    self.check_removal(path, case)
                else:
                    self.check_reused_category(path, case)

    def check_slot(self, path, case):
        category = self.category(path)
        identities = {name: identity for identity, name, _ in self.graphics(path, category)}
        order = [identities[name] for name in case["orderedNames"]]
        self.act(
            path,
            lambda commands: commands.reorder_items(category, order, commands.records.generation),
        )
        before = path.read_bytes()
        self.act(
            path,
            lambda commands: commands.reorder_items(category, order, commands.records.generation),
        )
        self.assertEqual(path.read_bytes(), before)
        item, _ = self.save(path, "Blue")
        self.assertEqual(
            [name for _, name, _ in self.graphics(path, category)], case["orderedNames"]
        )
        self.original(path, "restore_original")
        self.assertCountEqual(
            [name for _, name, _ in self.graphics(path, category)],
            [*case["orderedNames"], "Candle - revised"],
        )
        retained = next(user for user in self.users(path) if user.id == item.id)
        self.assertEqual((retained.message, retained.trashed), (board("Blue"), False))
        self.assertEqual(retained.name, "Candle - revised")

    def check_removal(self, path, case):
        category = self.category(path)
        self.save(path, "Blue")
        self.act(path, lambda commands: commands.create("User", category, board("Red")))
        prior = self.act(path, lambda commands: commands.create("Prior", category, board("White")))
        self.act(path, lambda commands: commands.delete(prior.id, prior.revision))
        retained = {item.id: item for item in self.users(path)}
        generation = self.inspect(path).generation
        self.assertEqual(self.remove(path, category, case["disposition"]), 2)
        self.assertEqual(self.inspect(path).generation, generation + 1)
        for key, trashed in (("activeNames", False), ("deletedNames", True)):
            self.assertEqual(
                sorted(item.name for item in self.users(path) if item.trashed == trashed),
                sorted(case[key]),
            )
        prior_after = next(item for item in self.users(path) if item.id == prior.id)
        self.assertEqual(prior_after, retained[prior.id])
        self.original(path, "restore_original")
        state = self.transact(path, lambda catalog: catalog.get(CANDLE), write=False)
        name = self.transact(
            path, lambda catalog: catalog.records.category(state.category_id).name, write=False
        )
        self.assertEqual(name, case["expectedOriginalCategory"])
        for item in self.users(path):
            original = retained[item.id]
            self.assertEqual(
                (item.message, item.captured_utc, item.order),
                (original.message, original.captured_utc, original.order),
            )

    def check_reused_category(self, path, case):
        category, _ = self.act(
            path,
            lambda commands: commands.move_graphic_to_new_category(
                CANDLE, 1, commands.records.generation, case["categoryName"]
            ),
        )
        self.remove(path, category.id, "delete")
        unrelated = self.act(path, lambda commands: commands.add_category(case["categoryName"]))
        self.original(path, "restore_original")
        restored = self.transact(
            path, lambda catalog: catalog.records.category(category.id), write=False
        )
        self.assertEqual(restored.name, case["restoredCategoryName"])
        self.assertNotEqual(restored.id, unrelated.id)
        self.assertEqual(self.graphics(path, unrelated.id), [])
        self.assertEqual(self.graphics(path, category.id)[0][0], CANDLE)

    def test_mixed_reorder_fences_hidden_duplicate_missing_and_foreign_ids(self):
        path = self.fresh()
        category = self.category(path)
        self.save(path, "Blue")
        members = [identity for identity, _, _ in self.graphics(path, category)]
        before = path.read_bytes()
        for order in (
            members[:-1],
            [members[0]] * len(members),
            [CANDLE, *members[1:]],
            [SAVED_CATEGORY_ID, *members[1:]],
        ):
            with self.assertRaises(LibraryError):
                self.act(
                    path,
                    lambda commands, order=order: commands.reorder_items(
                        category, order, commands.records.generation
                    ),
                )
            self.assertEqual(path.read_bytes(), before)
        self.act(
            path,
            lambda commands: commands.reorder_items(
                category, list(reversed(members)), commands.records.generation
            ),
        )
        self.assertEqual(
            [identity for identity, _, _ in self.graphics(path, category)], list(reversed(members))
        )

    def test_late_order_failure_and_category_failure_roll_back_all_metadata(self):
        path = self.fresh()
        category = self.category(path)
        before = path.read_bytes()
        members = [identity for identity, _, _ in self.graphics(path, category)]

        def fail_order(catalog):
            commands = self.commands(catalog)
            original = catalog.update
            calls = 0

            def update(*args, **kwargs):
                nonlocal calls
                calls += 1
                if calls == 2:
                    raise RuntimeError("synthetic order failure")
                return original(*args, **kwargs)

            with patch.object(catalog, "update", side_effect=update):
                commands.reorder_items(
                    category, list(reversed(members)), catalog.records.generation
                )

        with self.assertRaisesRegex(RuntimeError, "synthetic"):
            self.transact(path, fail_order)
        self.assertEqual(path.read_bytes(), before)

        def fail_category(catalog):
            commands = self.commands(catalog)
            record = commands.records.category(category)
            with patch.object(
                commands.records,
                "deactivate_category",
                side_effect=RuntimeError("synthetic category failure"),
            ):
                commands.delete_category(
                    category, record.revision, commands.records.generation, disposition="delete"
                )

        with self.assertRaisesRegex(RuntimeError, "synthetic"):
            self.transact(path, fail_category)
        self.assertEqual(path.read_bytes(), before)
        self.inspect(path)

    def test_new_category_failure_rolls_back_category_and_original_assignment(self):
        path = self.fresh()
        before = path.read_bytes()

        def fail(catalog):
            with patch.object(
                catalog, "move_original", side_effect=RuntimeError("synthetic move failure")
            ):
                self.commands(catalog).move_graphic_to_new_category(CANDLE, 1, 0, "New")

        with self.assertRaisesRegex(RuntimeError, "synthetic"):
            self.transact(path, fail)
        self.assertEqual(path.read_bytes(), before)
        self.inspect(path)

    def test_empty_removal_moves_hidden_purged_assignment_and_bad_clock_is_atomic(self):
        path = self.fresh()
        category, _ = self.act(
            path,
            lambda commands: commands.move_graphic_to_new_category(CANDLE, 1, 0, "Only original"),
        )
        self.original(path, "hide_original")
        self.original(path, "purge_original")
        self.now = lambda: None
        self.assertEqual(self.remove(path, category.id, "empty"), 0)
        state = self.transact(path, lambda catalog: catalog.get(CANDLE), write=False)
        self.assertEqual(
            (state.category_id, state.hidden, state.purged), (SAVED_CATEGORY_ID, True, True)
        )
        self.now = lambda: datetime(2026, 1, 1, tzinfo=UTC)
        self.save(path, "Blue")
        birthday = self.category(path)
        self.act(path, lambda commands: commands.create("Unrelated", birthday, board("Red")))
        before = path.read_bytes()
        self.now = lambda: None
        with self.assertRaisesRegex(LibraryError, "invalid_clock"):
            self.remove(path, birthday, "delete")
        self.assertEqual(path.read_bytes(), before)
        with self.assertRaisesRegex(LibraryError, "protected_category"):
            self.remove(path, SAVED_CATEGORY_ID, "delete")
        self.assertEqual(path.read_bytes(), before)

    def test_recovering_an_original_recreates_its_category_and_preserves_moved_replacement(self):
        for action in ("restore", "rename"):
            with self.subTest(action=action):
                path = self.fresh()
                category = self.category(path)
                item, _ = self.save(path, "Blue")
                moved = self.act(
                    path,
                    lambda commands, item=item: commands.edit_saved_metadata(
                        item.id, item.revision, category_id=SAVED_CATEGORY_ID
                    ),
                )
                self.remove(path, category, "delete")
                generation = self.inspect(path).generation
                if action == "restore":
                    self.original(path, "restore_original")
                    expected = "Candle - revised"
                else:
                    expected = "Personal candle"
                    self.act(
                        path,
                        lambda commands, moved=moved, expected=expected: (
                            commands.edit_saved_metadata(moved.id, moved.revision, name=expected)
                        ),
                    )
                self.assertEqual(self.inspect(path).generation, generation + 1)
                (retained,) = self.users(path)
                self.assertEqual(
                    (retained.name, retained.category_id), (expected, SAVED_CATEGORY_ID)
                )
                self.assertEqual(
                    (retained.id, retained.message, retained.order, retained.captured_utc),
                    (item.id, item.message, item.order, item.captured_utc),
                )
                self.assertIn(CANDLE, [row[0] for row in self.graphics(path, category)])
                self.assertIsNone(
                    self.transact(
                        path, lambda catalog: catalog.get(CANDLE).replacement_id, write=False
                    )
                )

    def test_allocation_failure_or_stale_drag_and_failed_replacement_leave_no_category(self):
        path = self.fresh()
        self.new_id = lambda: CANDLE
        before = path.read_bytes()
        for identity, revision in ((CANDLE, 1), (CANDLE, 2), ([], 1)):
            with self.assertRaises(LibraryError):
                self.act(
                    path,
                    lambda commands, i=identity, r=revision: commands.move_graphic_to_new_category(
                        i, r, 0, "New"
                    ),
                )
            self.assertEqual(path.read_bytes(), before)
        self.new_id = lambda: next(self.ids)
        category = self.category(path)
        self.remove(path, category, "delete")
        before = path.read_bytes()
        self.now = lambda: datetime(2026, 1, 1)
        with self.assertRaisesRegex(LibraryError, "invalid_clock"):
            self.save(path, "Blue")
        self.assertEqual(path.read_bytes(), before)
        self.now = lambda: datetime(2026, 2, 1, tzinfo=UTC)
        item, _ = self.save(path, "Blue")
        self.assertEqual(item.category_id, category)
        self.assertEqual([row[0] for row in self.graphics(path, category)], [item.id])
