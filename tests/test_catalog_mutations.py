"""Independent shared lifecycle consumer over temporary SQL records and reopen."""

import json
import unittest
from contextlib import closing
from dataclasses import FrozenInstanceError, replace
from datetime import UTC, datetime
from unittest.mock import patch
from uuid import UUID

from test_catalog_storage import CANDLE, ROOT, CatalogStorageFixture

from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.catalog_mutations import CatalogMutations
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.library_database import LibraryDatabase


def board(color):
    bits = [list(row) for row in LogicalMessage.blank().bits]
    bits[0][0] = color
    return LogicalMessage(bits)


class CatalogMutationFixture(CatalogStorageFixture):
    def setUp(self):
        super().setUp()
        self.ids = iter(UUID(int=index) for index in range(1, 100))
        self.now = lambda: datetime(2026, 1, 1, tzinfo=UTC)
        self.new_id = lambda: next(self.ids)

    def commands(self, catalog):
        return CatalogMutations(catalog, new_id=self.new_id, now=self.now)

    def act(self, path, action):
        result = self.transact(path, lambda catalog: action(self.commands(catalog)))
        self.inspect(path)
        return result

    def save(self, path, color):
        return self.act(
            path,
            lambda commands: commands.replace_original(
                commands.review_original(CANDLE), board(color)
            ),
        )

    def original(self, path, method):
        def action(catalog):
            state = catalog.get(CANDLE)
            owner = catalog if method == "hide_original" else self.commands(catalog)
            return getattr(owner, method)(CANDLE, state.revision, catalog.records.generation)

        result = self.transact(path, action)
        self.inspect(path)
        return result

    def users(self, path):
        with closing(LibraryDatabase(path)._connect(readonly=True)) as connection:
            identities = [row[0] for row in connection.execute("SELECT id FROM items")]
        return self.transact(
            path,
            lambda catalog: tuple(catalog.records.item(identity) for identity in identities),
            write=False,
        )


class CatalogMutationTests(CatalogMutationFixture, unittest.TestCase):
    def test_color_field_cannot_be_replaced_even_while_deleted(self):
        identity = "b34fa6e0-4d76-4fcb-9f82-51dad74b0001"
        path = self.fresh()
        for deleted in (False, True):
            if deleted:
                with self.assertRaisesRegex(LibraryError, "protected_name"):
                    self.transact(
                        path,
                        lambda catalog: catalog.hide_original(
                            identity, catalog.get(identity).revision, catalog.records.generation
                        ),
                    )
            before = path.read_bytes()
            with self.assertRaises(LibraryError) as caught:
                self.act(
                    path,
                    lambda commands: commands.replace_original(
                        commands.review_original(identity), board("Blue")
                    ),
                )
            self.assertEqual(caught.exception.code, "protected_name")
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(self.users(path), ())

    def test_restore_keeps_unique_revised_copies_and_capture_identity_placement(self):
        path = self.fresh()
        for number in range(1, 4):
            item, _ = self.save(path, "Blue")
            self.original(path, "restore_original")
            revised = next(value for value in self.users(path) if value.id == item.id)
            self.assertEqual(
                revised.name, "Candle - revised" if number == 1 else f"Candle - revised {number}"
            )
            self.assertFalse(revised.trashed)
            self.assertEqual(
                (
                    revised.id,
                    revised.message,
                    revised.category_id,
                    revised.order,
                    revised.captured_utc,
                ),
                (item.id, item.message, item.category_id, item.order, item.captured_utc),
            )
            self.inspect(path)

    def test_all_shared_lifecycle_steps_reopen_and_preserve_complete_payloads(self):
        fixture = json.loads((ROOT / "tests/library-catalog-lifecycle-revised-v1.json").read_text())
        self.assertEqual((fixture["schemaVersion"], fixture["originalId"]), (1, CANDLE))
        self.assertEqual(sum(len(case["steps"]) for case in fixture["cases"]), 21)
        for case in fixture["cases"]:
            path, aliases, payloads = self.fresh(), {}, {}
            for index, step in enumerate(case["steps"]):
                with self.subTest(case=case["id"], step=index):
                    operation = step["op"]
                    if operation in {"save", "cancelSave"}:
                        review = self.transact(
                            path,
                            lambda catalog: self.commands(catalog).review_original(CANDLE),
                            write=False,
                        )
                        self.assertEqual(review.message.bits[0][0], step["previewCell"])
                        if operation == "save":
                            item, backup = self.act(
                                path,
                                lambda commands, review=review, step=step: (
                                    commands.replace_original(review, board(step["color"]))
                                ),
                            )
                            self.assertEqual(aliases.setdefault(step["alias"], item.id), item.id)
                            if backup is not None:
                                self.assertEqual(backup.message, payloads[item.id])
                                aliases[step["backup"]] = backup.id
                                payloads[backup.id] = backup.message
                            payloads[item.id] = item.message
                    elif operation.endswith("Original"):
                        self.original(
                            path,
                            {
                                "hideOriginal": "hide_original",
                                "purgeOriginal": "purge_original",
                                "restoreOriginal": "restore_original",
                            }[operation],
                        )
                    else:
                        identity = aliases[step["alias"]]
                        item = self.transact(
                            path,
                            lambda catalog, identity=identity: catalog.records.item(identity),
                            write=False,
                        )
                        if operation == "rename":
                            self.act(
                                path,
                                lambda commands, identity=identity, item=item, step=step: (
                                    commands.edit_saved_metadata(
                                        identity, item.revision, name=step["name"]
                                    )
                                ),
                            )
                        else:
                            method = {
                                "delete": "delete",
                                "recover": "restore",
                                "purgeUser": "purge",
                            }[operation]
                            self.act(
                                path,
                                lambda commands, method=method, identity=identity, item=item: (
                                    getattr(commands, method)(identity, item.revision)
                                ),
                            )
                    state = self.transact(path, lambda catalog: catalog.get(CANDLE), write=False)
                    self.assertEqual(
                        "purged" if state.purged else "recoverable" if state.hidden else "visible",
                        step["original"],
                    )
                    self.assertEqual(state.replacement_id, aliases.get(step["link"]))
                    users = self.users(path)
                    for key, trashed in (("active", False), ("deleted", True)):
                        self.assertEqual(
                            {
                                item.id: (item.name, item.message.bits[0][0])
                                for item in users
                                if item.trashed == trashed
                            },
                            {aliases[alias]: (name, color) for alias, name, color in step[key]},
                        )
                    for item in users:
                        self.assertEqual(item.message, payloads[item.id])
                        self.assertEqual(
                            item.category_id,
                            self.transact(
                                path,
                                lambda catalog: catalog.catalog.asset(CANDLE).category_id,
                                write=False,
                            ),
                        )

    def test_stale_reviews_and_reserved_names_preserve_bytes(self):
        path = self.fresh()
        review = self.transact(
            path, lambda catalog: self.commands(catalog).review_original(CANDLE), write=False
        )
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
        self.assertNotIn("Blank", repr(review))
        before = path.read_bytes()
        with self.assertRaises(LibraryError):
            self.act(
                path,
                lambda commands: commands.replace_original(
                    replace(review, message=board("White")), board("Red")
                ),
            )
        self.assertEqual(path.read_bytes(), before)
        self.save(path, "Blue")
        before = path.read_bytes()
        for action in (
            lambda commands: commands.replace_original(review, board("Red")),
            lambda commands: commands.create(" candle ", SAVED_CATEGORY_ID, board("Red")),
        ):
            with self.assertRaises(LibraryError):
                self.act(path, action)
            self.assertEqual(path.read_bytes(), before)
        item = next(item for item in self.users(path) if not item.trashed)
        with self.assertRaisesRegex(LibraryError, "catalog_confirmation_required"):
            self.act(
                path, lambda commands: commands.overwrite(item.id, item.revision, board("Red"))
            )
        self.assertEqual(path.read_bytes(), before)

    def test_failures_after_archive_or_link_change_roll_back_every_record(self):
        path = self.fresh()
        first, _ = self.save(path, "Blue")
        before = path.read_bytes()
        for method in ("replace_original", "restore_original", "rename", "purge"):
            if method == "purge":
                first = self.act(
                    path, lambda commands, first=first: commands.delete(first.id, first.revision)
                )
                before = path.read_bytes()

            def fail(catalog, method=method, first=first):
                commands = self.commands(catalog)
                with patch.object(
                    catalog, "update", side_effect=RuntimeError("synthetic overlay failure")
                ):
                    if method == "replace_original":
                        commands.replace_original(commands.review_original(CANDLE), board("Red"))
                    elif method == "restore_original":
                        state = catalog.get(CANDLE)
                        commands.restore_original(
                            CANDLE, state.revision, catalog.records.generation
                        )
                    elif method == "rename":
                        commands.edit_saved_metadata(first.id, first.revision, name="Detached")
                    else:
                        commands.purge(first.id, first.revision)

            with self.assertRaisesRegex(RuntimeError, "synthetic"):
                self.transact(path, fail)
            self.assertEqual(path.read_bytes(), before)
            self.inspect(path)

    def test_replacement_archive_metadata_and_case_only_rename_and_move(self):
        path = self.fresh()
        first, _ = self.save(path, "Blue")
        self.now = lambda: datetime(2026, 2, 1, tzinfo=UTC)
        second, backup = self.save(path, "Red")
        self.assertEqual((first.id, first.order), (second.id, second.order))
        self.assertEqual(
            (backup.message, backup.captured_utc, backup.order),
            (first.message, first.captured_utc, first.order),
        )
        self.assertTrue(backup.trashed)
        renamed = self.act(
            path,
            lambda commands: commands.edit_saved_metadata(
                second.id, second.revision, name="CANDLE"
            ),
        )

        def move(item):
            return self.act(
                path,
                lambda commands: commands.edit_saved_metadata(
                    item.id, item.revision, category_id=SAVED_CATEGORY_ID
                ),
            )

        moved = move(renamed)
        review = self.transact(
            path, lambda catalog: self.commands(catalog).review_original(CANDLE), write=False
        )
        self.assertEqual((review.target_id, review.message), (moved.id, board("Red")))
        before = path.read_bytes()
        move(moved)
        self.assertEqual(path.read_bytes(), before)

    def test_bad_clock_and_original_identity_allocation_never_leave_new_records(self):
        path = self.fresh()
        before = path.read_bytes()
        self.now = lambda: None
        with self.assertRaisesRegex(LibraryError, "invalid_clock"):
            self.save(path, "Blue")
        self.assertEqual(path.read_bytes(), before)
        self.now = lambda: datetime(2026, 1, 1, tzinfo=UTC)
        self.new_id = lambda: UUID(CANDLE)
        with self.assertRaisesRegex(LibraryError, "identity_collision"):
            self.save(path, "Blue")
        self.assertEqual(path.read_bytes(), before)

    def test_failure_after_detaching_link_restores_link_and_user_name(self):
        path = self.fresh()
        item, _ = self.save(path, "Blue")
        before = path.read_bytes()

        def fail(catalog):
            with patch.object(
                catalog.records,
                "write_item_metadata",
                side_effect=RuntimeError("synthetic user write"),
            ):
                self.commands(catalog).edit_saved_metadata(item.id, item.revision, name="Detached")

        with self.assertRaisesRegex(RuntimeError, "synthetic"):
            self.transact(path, fail)
        self.assertEqual(path.read_bytes(), before)
        self.inspect(path)

    def test_original_noops_stale_revision_and_reserved_name_after_purge(self):
        path = self.fresh()
        for operation in ("restore_original", "hide_original", "purge_original"):
            state = self.original(path, operation)
            before = path.read_bytes()
            self.original(path, operation)
            if operation == "hide_original":
                generation = self.inspect(path).generation
                for revision, expected in (
                    (True, generation),
                    (state.revision, True),
                    (state.revision - 1, generation),
                ):
                    with self.assertRaises(LibraryError):
                        self.act(
                            path,
                            lambda commands, r=revision, g=expected: commands.purge_original(
                                CANDLE, r, g
                            ),
                        )
            if operation != "restore_original":
                with self.assertRaisesRegex(LibraryError, "catalog_confirmation_required"):
                    self.act(
                        path,
                        lambda commands: commands.create("Candle", SAVED_CATEGORY_ID, board("Red")),
                    )
            self.assertEqual(path.read_bytes(), before)
        with self.assertRaisesRegex(LibraryError, "original_gone"):
            self.original(path, "restore_original")
        self.assertEqual(path.read_bytes(), before)
