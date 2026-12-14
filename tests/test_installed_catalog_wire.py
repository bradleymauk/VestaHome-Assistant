"""Role-bound original variants, replacement and category readback on schema 17."""

import unittest
from unittest.mock import patch

from custom_components.vestahome.connected_library_wire import dispatch
from custom_components.vestahome.domain.connected_access import COLOR_FIELD
from custom_components.vestahome.domain.graphic_catalog import parse_catalog
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.library_installation import InstallationRepository
from custom_components.vestahome.library_records import LibraryRecords
from tests.test_connected_library import CANDLE, ConnectedLibraryFixture, Fence


class InstalledCatalogWireTests(ConnectedLibraryFixture, unittest.TestCase):
    def create_repository(self, path, _text):
        self.path = path.parent / "content" / path.name
        return self.reopen()

    def reopen(self):
        owner = InstallationRepository.for_catalog_fixture(self.path)
        owner.validate_startup()
        return owner.repository

    def read(self, op, **values):
        return self.request("controller", op, **values)

    def reserve(self, command, **arguments):
        prepared, generation = self.prepare("controller", command, arguments)
        return dict(
            command=command,
            generation=generation,
            arguments=arguments,
            token=prepared["token"],
            confirmed=prepared["confirmation_required"],
        )

    def mutate(self, command, **arguments):
        request = self.reserve(command, **arguments)
        result = self.read("execute", **request)
        self.assertEqual(self.read("reconcile", token=request["token"]), result)
        return result

    def test_variants_match_frozen_frames_without_writes(self):
        before = self.path.read_bytes()
        variants = 0
        for asset in parse_catalog(self.text).assets:
            item = self.read("get", identity=asset.identity, expected_revision="1")
            self.assertEqual(item["message"], asset.message.to_data())
            self.assertEqual(item["name"], asset.name)
            self.assertEqual(item["category_id"], asset.category_id)
            for color, frame in asset.variants:
                variant = self.read("get_original_variant", identity=asset.identity, color=color)
                self.assertEqual(variant["color"], color)
                self.assertEqual(variant["message"], frame.to_data())
                self.assertEqual(variant["revision"], item["revision"])
                variants += 1
        self.assertEqual(variants, 48)
        self.assertEqual(self.path.read_bytes(), before)

    def test_bad_variant_and_review_requests_are_read_only(self):
        fixed = next(asset for asset in parse_catalog(self.text).assets if not asset.variants)
        before = self.path.read_bytes()
        for color in (None, True, 1, "red", "Blank", "", [], {}):
            with (
                self.subTest(color=color),
                self.assertRaisesRegex(LibraryError, "invalid_library_request"),
            ):
                self.read("get_original_variant", identity=CANDLE, color=color)
        with self.assertRaises(LibraryError):
            self.read("get_original_variant", identity=fixed.identity, color="Red")
        with self.assertRaises(LibraryError):
            self.read("get_original_variant", identity=CANDLE)
        with self.assertRaises(LibraryError):
            self.read("get", identity=CANDLE, color="Red")
        invalid = '{"version":2,"op":"review_original","identity":{"id":1,"id":2}}'
        with self.assertRaises(LibraryError):
            dispatch(self.repository, self.authority, self.actors["controller"], invalid, Fence())
        self.assertEqual(self.path.read_bytes(), before)

    def test_replacement_preserves_original_and_reconciles_lost_reply(self):
        original = self.read("get", identity=CANDLE)
        review = self.read("review_original", identity=CANDLE)
        bits = [list(row) for row in LogicalMessage.blank().bits]
        bits[0][0] = "Blue"
        frame = LogicalMessage(bits).to_data()
        request = self.reserve("replace_original", review=review, message=frame)
        before = self.path.read_bytes()
        for invalid in ({"review": review | {"message": frame}}, {"message": original["message"]}):
            with self.assertRaisesRegex(LibraryError, "operation_mismatch"):
                self.read("execute", **(request | {"arguments": request["arguments"] | invalid}))
        self.assertEqual(self.path.read_bytes(), before)
        with (
            patch.object(
                self.repository, "_before_commit", side_effect=OSError("fixture rollback")
            ),
            self.assertRaises(LibraryStorageError),
        ):
            self.read("execute", **request)
        self.assertEqual(self.path.read_bytes(), before)
        with (
            patch.object(
                self.repository, "_after_commit", side_effect=OSError("fixture lost reply")
            ),
            self.assertRaises(LibraryStorageError),
        ):
            self.read("execute", **request)
        self.repository = self.reopen()
        before = self.path.read_bytes()
        outcome = self.read("reconcile", token=request["token"])
        self.assertEqual(self.read("execute", **request), outcome)
        identity = outcome["references"][0][0]
        self.assertEqual(self.read("get", identity=identity)["message"], frame)
        hidden = self.read("get", identity=CANDLE)
        self.assertEqual(hidden["message"], original["message"])
        self.assertTrue(hidden["hidden"])
        self.assertEqual(hidden["replacement_id"], identity)
        self.assertEqual(self.path.read_bytes(), before)
        self.mutate(
            "restore_original",
            identity=CANDLE,
            revision=hidden["revision"],
            generation=outcome["generation"],
        )
        self.repository = self.reopen()
        restored = self.read("get", identity=CANDLE)
        self.assertFalse(restored["hidden"])
        self.assertEqual(restored["message"], original["message"])
        self.assertEqual(self.read("get", identity=identity)["message"], frame)

    def test_catalog_windows_and_counts_do_not_load_frames(self):
        page = self.read("items", presentation=True, limit=1)
        self.assertIsNotNone(page["next_cursor"])
        self.mutate("hide_original", identity=CANDLE, revision="1", generation=self.generation())
        hidden = self.read("get", identity=CANDLE)
        with self.assertRaisesRegex(LibraryError, "stale_page"):
            self.read("items", presentation=True, cursor=page["next_cursor"])
        before = self.path.read_bytes()
        with patch.object(LibraryRecords, "item", side_effect=AssertionError("Frame read")):
            counts = self.read("categories", presentation=True)["counts"]
            self.assertEqual((counts["active"], counts["deleted"]), ("29", "1"))
            self.assertEqual(
                [
                    row["id"]
                    for row in self.read("items", presentation=True, trashed=True)["entries"]
                ],
                [CANDLE],
            )
            active = self.read("items", presentation=True)["entries"]
            self.assertIn(COLOR_FIELD, [row["id"] for row in active])
            self.assertNotIn(CANDLE, [row["id"] for row in active])
        self.assertEqual(self.path.read_bytes(), before)
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.reserve(
                "purge_original",
                identity=CANDLE,
                revision=hidden["revision"],
                generation=self.generation(),
            )
        self.assertEqual(self.path.read_bytes(), before)
        self.mutate(
            "restore_original",
            identity=CANDLE,
            revision=hidden["revision"],
            generation=self.generation(),
        )
        self.assertEqual(self.read("categories", presentation=True)["counts"]["deleted"], "0")

    def test_retired_category_archives_remain_pageable_after_reopen(self):
        original = self.read("get", identity=CANDLE)
        category = original["category_id"]
        active = self.read("items", presentation=True, category_id=category)["entries"]
        boards = []
        for name in ("Active member", "Previously archived member"):
            result = self.mutate("create", name=name, category_id=category, message=self.message)
            boards.append(result["references"][0][0])
        self.mutate("delete", identity=boards[-1], revision="1")
        category_row = self.read("get_category", identity=category)
        receipt = self.mutate(
            "delete_category",
            identity=category,
            revision=category_row["revision"],
            generation=self.generation(),
            disposition="delete",
        )
        self.repository = self.reopen()
        rail = self.read("categories", presentation=True)
        self.assertEqual(rail["generation"], receipt["generation"])
        self.assertNotIn(category, [row["id"] for row in rail["entries"]])
        self.assertEqual(int(rail["counts"]["deleted"]), len(active) + len(boards))
        entries, cursor = [], None
        while True:
            page = self.read(
                "items",
                presentation=True,
                category_id=category,
                trashed=True,
                limit=1,
                cursor=cursor,
            )
            entries.extend(row["id"] for row in page["entries"])
            cursor = page["next_cursor"]
            if cursor is None:
                break
        self.assertCountEqual(entries, [*(row["id"] for row in active), *boards])
