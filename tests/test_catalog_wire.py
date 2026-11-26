"""Actual catalog wire admission over disposable SQL, never live HA or boards."""

import asyncio
import json
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from test_catalog_mutations import CatalogMutationFixture, board
from test_catalog_storage import CANDLE

from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.library_catalog_repository import CatalogRepository
from custom_components.vestahome.library_catalog_wire import dispatch
from custom_components.vestahome.library_host import LibraryHost
from custom_components.vestahome.library_wire import arguments as user_arguments
from custom_components.vestahome.library_wire import cursor as user_cursor
from tests.queued_work import assert_queued
from tests.test_animation_player import SocketFreeTestLoop


class CatalogWireTests(CatalogMutationFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.path = self.fresh()
        self.store = CatalogRepository(self.path, self.text, new_id=self.new_id, now=self.now)
        self.store.validate_startup()
        self.message = json.loads(board("Blue").to_json())

    def test_service_capability_follows_owner_not_requested_commands(self):
        from custom_components.vestahome.library_service import LibraryService

        self.assertTrue(LibraryService(self.store, None).catalog_supported)
        self.assertFalse(LibraryService(object(), None).catalog_supported)

    def test_variant_point_reads_match_all_frozen_boards_without_writing(self):
        from custom_components.vestahome.domain.graphic_catalog import parse_catalog

        catalog = parse_catalog(self.text)
        before = self.path.read_bytes()
        variants = 0
        for asset in catalog.assets:
            original = self.call("get_original", identity=asset.identity)
            self.assertEqual(original["id"], asset.identity)
            self.assertEqual(original["category_id"], asset.category_id)
            self.assertEqual(original["name"], asset.name)
            self.assertEqual(original["message"], json.loads(asset.message.to_json()))
            self.assertTrue(original["is_original"])
            self.assertFalse(original["hidden"])
            self.assertIsNone(original["replacement_id"])
            self.assertEqual(original["colors"], [color for color, _ in asset.variants])
            self.assertEqual(original["color_pattern"], asset.preset_key == "FullColorSolid")
            self.assertEqual(original["color"], asset.default_color if asset.variants else None)
            for color, message in asset.variants:
                result = self.call("get_original_variant", identity=asset.identity, color=color)
                self.assertEqual(
                    result, original | {"color": color, "message": json.loads(message.to_json())}
                )
                variants += 1
        self.assertEqual(variants, 48)
        self.assertEqual(self.path.read_bytes(), before)

    def test_variant_rejects_unknown_shapes_colors_and_non_color_assets_without_writing(self):
        from custom_components.vestahome.domain.graphic_catalog import parse_catalog

        fixed = next(asset for asset in parse_catalog(self.text).assets if not asset.variants)
        before = self.path.read_bytes()
        for color in (None, True, 1, "red", "Blank", "", [], {}):
            with self.assertRaisesRegex(LibraryError, "invalid_library_request"):
                self.call("get_original_variant", identity=CANDLE, color=color)
        for request in (
            {"op": "get_original_variant", "identity": CANDLE},
            {"op": "get_original", "identity": CANDLE, "color": "Red"},
            {"op": "get_original_variant", "identity": fixed.identity, "color": "Red"},
            {"op": "get_original_variant", "identity": CANDLE, "color": "Red", "message": {}},
        ):
            with self.assertRaises(LibraryError):
                dispatch(self.store, json.dumps(request))
        self.assertEqual(self.path.read_bytes(), before)

    def test_every_original_keeps_identity_and_payload_through_hidden_replacement_and_restore(self):
        from custom_components.vestahome.domain.graphic_catalog import parse_catalog

        replacements = set()
        for asset in parse_catalog(self.text).assets:
            with self.subTest(asset=asset.preset_key):
                original = self.call("get_original", identity=asset.identity)
                review = self.call("review_original", identity=asset.identity)
                if asset.preset_key == "FullColorSolid":
                    with self.assertRaisesRegex(LibraryError, "protected_name"):
                        self.mutate("replace_original", review=review, message=self.message)
                    self.assertEqual(self.call("get_original", identity=asset.identity), original)
                    continue
                created = self.mutate("replace_original", review=review, message=self.message)
                identity = created["references"][0]["id"]
                self.assertNotEqual(identity, asset.identity)
                self.assertNotIn(identity, replacements)
                replacements.add(identity)
                hidden = self.call("get_original", identity=asset.identity)
                self.assertEqual(hidden["id"], asset.identity)
                self.assertEqual(hidden["replacement_id"], identity)
                self.assertTrue(hidden["hidden"])
                self.assertEqual(hidden["message"], original["message"])
                replacement = self.call("get", identity=identity)
                self.assertFalse(replacement["is_original"])
                self.assertEqual(replacement["message"], self.message)
                self.mutate(
                    "restore_original",
                    identity=asset.identity,
                    revision=hidden["revision"],
                    generation=created["generation"],
                )
                restored = self.call("get_original", identity=asset.identity)
                self.assertEqual(restored["id"], original["id"])
                self.assertEqual(restored["message"], original["message"])
                self.assertFalse(restored["hidden"])
                self.assertIsNone(restored["replacement_id"])
                retained = self.call("get", identity=identity)
                self.assertEqual(retained["message"], replacement["message"])
                self.assertFalse(retained["trashed"])
        self.assertEqual(len(replacements), 29)
        self.store.validate_startup()

    def call(self, op, **values):
        return json.loads(dispatch(self.store, json.dumps({"op": op, **values})))

    def mutate(self, command, **arguments):
        token = self.call("prepare", command=command, arguments=arguments)
        result = self.call("execute", command=command, arguments=arguments, token=token)
        self.assertEqual(self.call("reconcile", token=token), result)
        self.assertEqual(
            self.call("execute", command=command, arguments=arguments, token=token), result
        )
        return result

    def test_review_replace_and_restore_keep_original_type_payload_and_user_history(self):
        original = self.call("get_original", identity=CANDLE)
        self.assertTrue(original["is_original"])
        review = self.call("find_original", name=" candle ")
        self.assertEqual(review, self.call("review_original", identity=CANDLE))
        self.assertIsNone(self.call("find_original", name="Not a catalog original"))
        result = self.mutate("replace_original", review=review, message=self.message)
        item = self.call("get", identity=result["references"][0]["id"])
        self.assertFalse(item["is_original"])
        self.assertEqual(item["message"], self.message)
        self.assertEqual(self.call("find_name", name="CANDLE"), item)
        current = self.call("get_original", identity=CANDLE)
        self.assertTrue(current["hidden"])
        self.assertEqual(current["message"], original["message"])
        active = self.call("page_items", category_id=current["category_id"])
        self.assertNotIn(CANDLE, [entry["id"] for entry in active["entries"]])
        self.assertIn(item["id"], [entry["id"] for entry in active["entries"]])
        self.mutate(
            "restore_original",
            identity=CANDLE,
            revision=current["revision"],
            generation=result["generation"],
        )
        retained = self.call("get", identity=item["id"])
        self.assertFalse(retained["trashed"])
        self.assertEqual(retained["name"], "Candle - revised")
        self.assertEqual(retained["category_id"], item["category_id"])
        self.assertEqual(retained["message"], self.message)
        self.assertFalse(self.call("get_original", identity=CANDLE)["hidden"])
        self.store.validate_startup()

    def test_catalog_cursors_round_trip_and_legacy_adapter_rejects_new_shapes(self):
        first = self.call("page_items", limit=1)
        self.assertEqual(first["next_cursor"]["scope"][0], "catalog-items")
        second = self.call("page_items", limit=1, cursor=first["next_cursor"])
        self.assertNotEqual(first["entries"][0]["id"], second["entries"][0]["id"])
        with self.assertRaises(LibraryError):
            user_cursor(first["next_cursor"])
        with self.assertRaises(LibraryError):
            user_arguments(
                "hide_original", {"identity": CANDLE, "revision": "1", "generation": "0"}
            )
        categories = self.call("page_categories", limit=1, include_counts=True)
        self.assertEqual(categories["counts"]["active"], "30")
        self.call("page_categories", cursor=categories["next_cursor"])

    def test_invalid_review_envelopes_and_stale_confirmation_preserve_state(self):
        review = self.call("review_original", identity=CANDLE)
        before = self.path.read_bytes()
        for altered in (
            review | {"unexpected": True},
            review | {"generation": True},
            review | {"overlay_revision": "01"},
            review | {"linked_revision": "1"},
        ):
            with self.assertRaises(LibraryError):
                self.call(
                    "prepare",
                    command="replace_original",
                    arguments={"review": altered, "message": self.message},
                )
            self.assertEqual(self.path.read_bytes(), before)
        pending = self.call(
            "prepare",
            command="replace_original",
            arguments={"review": review, "message": self.message},
        )
        self.mutate("hide_original", identity=CANDLE, revision="1", generation="0")
        before = self.path.read_bytes()
        with self.assertRaisesRegex(LibraryError, "stale_catalog_review"):
            self.call(
                "execute",
                command="replace_original",
                arguments={"review": review, "message": self.message},
                token=pending,
            )
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.call("reconcile", token=pending), {"status": "pending"})

    def test_reject_duplicate_nested_members_and_unrelated_calls_before_sql(self):
        before = self.path.read_bytes()
        for payload in (
            '{"op":"review_original","op":"get"}',
            '{"op":"backup","identity":"private"}',
            '{"op":"prepare","command":"replace_original","arguments":{"review":{},"review":{},"message":{}}}',
        ):
            with self.assertRaises(LibraryError):
                dispatch(self.store, payload)
            self.assertEqual(self.path.read_bytes(), before)

    def test_decimal_counters_and_new_category_move_keep_exact_generation(self):
        generation = 2**53 + 1
        self.corrupt(self.path, "UPDATE collection SET generation=?", (generation,))
        self.assertEqual(self.call("page_items")["generation"], str(generation))
        result = self.mutate(
            "move_graphic_to_new_category",
            identity=CANDLE,
            revision="1",
            generation=str(generation),
            name="Moved",
        )
        self.assertEqual(result["generation"], str(generation + 1))
        category = result["references"][0]["id"]
        self.assertEqual(self.call("get_category", identity=category)["name"], "Moved")
        self.assertEqual(self.call("get_original", identity=CANDLE)["category_id"], category)
        with self.assertRaises(LibraryError):
            self.mutate(
                "create", name="Candle", category_id=SAVED_CATEGORY_ID, message=self.message
            )


class CatalogAsyncWireTests(CatalogMutationFixture, unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    async def run_worker(self, call):
        future = self.pool.submit(call)
        while not future.done():
            await asyncio.sleep(0.001)
        return future.result()

    async def asyncSetUp(self):
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.addCleanup(self.pool.shutdown, wait=True)
        self.path = await self.run_worker(self.fresh)
        self.store = CatalogRepository(self.path, self.text, new_id=self.new_id, now=self.now)
        self.host = LibraryHost(self.store, self.run_worker)
        self.service = self.host.service
        self.addAsyncCleanup(self.service.async_close)
        await self.host.async_start()

    async def call(self, op, **values):
        return json.loads(await self.service.async_request(json.dumps({"op": op, **values})))

    async def test_host_injection_keeps_parse_and_catalog_sql_off_loop(self):
        from custom_components.vestahome import library_wire

        thread, observed = threading.get_ident(), []
        original = library_wire.parse

        def parse(payload):
            observed.append(threading.get_ident())
            return original(payload)

        with patch.object(library_wire, "parse", side_effect=parse):
            review = await self.call("review_original", identity=CANDLE)
            args = {"review": review, "message": json.loads(board("Blue").to_json())}
            token = await self.call("prepare", command="replace_original", arguments=args)
            result = await self.call(
                "execute", command="replace_original", arguments=args, token=token
            )
        self.assertTrue(observed)
        self.assertNotIn(thread, observed)
        self.assertEqual(result["status"], "committed")
        self.assertEqual(
            (await self.call("page_categories", include_counts=True))["counts"]["deleted"], "1"
        )
        current = await self.service.async_get_playground()
        await self.service.async_publish_playground(board("Red"), current.revision)
        self.assertEqual((await self.service.async_get_playground()).message, board("Red"))
        self.assertEqual((await self.call("page_items"))["generation"], result["generation"])
        await self.host.async_stop(None)
        self.assertEqual(self.service.state, "closed")

    async def test_cancelled_catalog_request_retains_worker_and_committed_receipt(self):
        review = await self.call("review_original", identity=CANDLE)
        args = {"review": review, "message": json.loads(board("Blue").to_json())}
        token = await self.call("prepare", command="replace_original", arguments=args)
        started, release = threading.Event(), threading.Event()

        def block(_connection):
            started.set()
            if not release.wait(3):
                raise RuntimeError("synthetic release timeout")

        with patch.object(self.store, "_before_commit", side_effect=block):
            task = asyncio.create_task(
                self.call("execute", command="replace_original", arguments=args, token=token)
            )
            try:
                async with asyncio.timeout(2):
                    while not started.is_set():
                        await asyncio.sleep(0.001)
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
                await assert_queued(self, self.call("page_items"))
            finally:
                release.set()
            async with asyncio.timeout(2):
                while self.service._worker is not None:
                    await asyncio.sleep(0.001)
        result = await self.call("reconcile", token=token)
        self.assertEqual(result["status"], "committed")
        self.assertEqual(
            await self.call("execute", command="replace_original", arguments=args, token=token),
            result,
        )
        page = await self.call("page_items")
        self.assertEqual(sum(not entry["is_original"] for entry in page["entries"]), 1)
