"""Role-bound shared profile controls over actual disposable participants."""

import asyncio
import json
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from custom_components.vestahome.connected_board_settings import ConnectedBoardSettings
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.library_database import LibraryStorageError
from tests import test_connected_library_host as host_tests
from tests.test_connected_library import ConnectedLibraryFixture
from tests.test_gateway_guarded_ledger import PollingWorkerLoop


class ConnectedBoardSettingsTests(ConnectedLibraryFixture, unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop
    asyncSetUp = host_tests.ConnectedLibraryHostTests.asyncSetUp
    worker = host_tests.ConnectedLibraryHostTests.worker
    send = host_tests.ConnectedLibraryHostTests.send

    def setup_settings(self, product="Flagship"):
        self.native_revision = 1
        self.native = [
            dict(
                native="native-board",
                board_id="hardware-board",
                name="Shared board",
                location="Living room",
                endpoint="http://192.0.2.1",
                device_type=product,
                provider="Local",
                appearance="Black",
                special_bit="Heart",
            )
        ]
        self.library.connected_board_settings = ConnectedBoardSettings(
            self.library,
            self.directory,
            lambda: list(self.native),
            lambda: ("test-coordinator", "test-history"),
            {"UTC"},
            native_revision=lambda: self.native_revision,
        )

    async def test_room_catalog_is_current_admin_metadata_without_initializing_settings(self):
        self.forbid_collection_policy()
        self.setup_settings()
        owner = self.library.connected_board_settings
        data = dict(
            floors=[dict(id="upstairs", name="Upstairs", level=1, icon="mdi:home-floor-1")],
            rooms=[dict(id="office", name="Office", floor="upstairs", icon="mdi:desk")],
        )
        owner.rooms = lambda: data
        collection = (await self.send("admin", "policy"))["collection"]

        def files():
            return {
                path.name: path.read_bytes() for path in self.directory.iterdir() if path.is_file()
            }

        before = await self.worker(files)
        result = await self.send("admin", "board_settings_rooms", collection=collection)
        self.assertEqual(result["format"], 1)
        self.assertEqual(result["collection"], collection)
        self.assertEqual(result["rooms"], data["rooms"])
        self.assertEqual(result["floors"], data["floors"])
        self.assertRegex(result["revision"], "^[a-f0-9]{64}$")
        self.assertEqual(before, await self.worker(files))
        self.assertFalse((self.directory / "shared-settings").exists())
        self.assertFalse((self.directory / "board-provisioning").exists())
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            await self.send("alice", "board_settings_rooms", collection=collection)
        self.assertEqual(self.library.service.state, "ready")

    async def test_room_catalog_turnover_is_refused_without_adopting_a_mixed_snapshot(self):
        self.setup_settings()
        reads = 0

        def rooms():
            nonlocal reads
            reads += 1
            return dict(
                floors=[],
                rooms=[
                    dict(
                        id="office", name="Before" if reads == 1 else "After", floor=None, icon=None
                    )
                ],
            )

        self.library.connected_board_settings.rooms = rooms
        collection = (await self.send("admin", "policy"))["collection"]
        with self.assertRaisesRegex(LibraryError, "shared_board_registry_changed"):
            await self.send("admin", "board_settings_rooms", collection=collection)
        self.assertEqual(self.library.service.state, "ready")

    async def test_normal_settings_initialization_composes_rotation_execution_on_the_existing_timer(
        self,
    ):
        from custom_components.vestahome.schedule_runtime import ScheduleRuntime
        from custom_components.vestahome.schedule_store import ScheduleStore

        self.setup_settings()
        schedules = ScheduleStore(self.directory / "publication.sqlite3")
        await self.worker(schedules.initialize)
        self.library.service._schedules = schedules
        scheduler = ScheduleRuntime(
            self.library.service,
            lambda _: None,
            lambda: "UTC",
            prepare_shared_settings=self.library.connected_board_settings.load_existing,
        )
        self.library.scheduler = scheduler
        self.assertIsNone(self.library.connected_rotations)
        await self.initialize()
        rotation = self.library.connected_rotations
        self.assertIsNotNone(rotation)
        self.assertIs(self.library.scheduler, scheduler)
        self.assertIs(scheduler.start_rotation.__self__, rotation)
        self.assertIs(self.library.service.connected_schedules, self.library.connected_schedules)
        await self.library.connected_board_settings.load_existing()
        self.assertIs(self.library.connected_rotations, rotation)
        self.assertEqual((await self.send("alice", "policy"))["rotation_execution"], 1)

    async def test_running_legacy_pass_is_fenced_and_composition_retries_after_its_drain(self):
        from custom_components.vestahome.schedule_runtime import ScheduleRuntime
        from custom_components.vestahome.schedule_store import ScheduleStore

        self.setup_settings()
        await self.initialize()
        schedules = ScheduleStore(self.directory / "publication.sqlite3")
        await self.worker(schedules.initialize)
        self.library.service._schedules = schedules
        scheduler = ScheduleRuntime(
            self.library.service,
            lambda _: None,
            lambda: "UTC",
            prepare_shared_settings=self.library.connected_board_settings.load_existing,
        )
        self.library.scheduler = scheduler
        scheduler.running = True
        await self.library.connected_board_settings.load_existing()
        self.assertIsNone(self.library.connected_rotations)
        self.assertEqual(scheduler.epoch, 1)
        scheduler.running = False
        await scheduler.tick()
        self.assertIsNotNone(self.library.connected_rotations)
        self.assertIs(self.library.scheduler, scheduler)

    async def test_shutdown_drains_metadata_composition_and_blocks_another_clock_pass(self):
        from custom_components.vestahome.schedule_runtime import ScheduleRuntime

        entered, release = asyncio.Event(), asyncio.Event()

        async def prepare():
            entered.set()
            await release.wait()

        scheduler = ScheduleRuntime(
            self.library.service, lambda _: None, lambda: "UTC", prepare_shared_settings=prepare
        )

        async def finish():
            scheduler._begin_pass()
            await scheduler._finish_pass()

        task = asyncio.create_task(finish())
        try:
            await entered.wait()
            self.assertTrue(scheduler.composing)
            await scheduler.tick()
            retained = scheduler.begin_close()
            self.assertIn(task, retained)
            self.assertFalse(task.done())
        finally:
            release.set()
            await scheduler.wait_closed({task})
        self.assertFalse(scheduler.composing)
        self.assertTrue(scheduler.idle.is_set())

    async def call(self, actor="controller", op="board_settings", **values):
        collection = (await self.send(actor, "policy"))["collection"]
        return await self.send(actor, op, collection=collection, **values)

    async def initialize(self):
        before = await self.call()
        return await self.call(
            op="board_settings_initialize", confirmed=True, review=before["review"]
        )

    async def test_reads_do_not_initialize_and_only_reviewed_controller_can_enable(self):
        self.setup_settings()
        before = await self.call()
        self.assertEqual(before["state"], "uninitialized")
        self.assertFalse((self.directory / "shared-settings").exists())
        for actor in ("alice", "admin"):
            self.assertFalse((await self.call(actor))["can_initialize"])
            with self.assertRaises(LibraryError):
                await self.call(
                    actor, "board_settings_initialize", confirmed=True, review=before["review"]
                )
        ready = await self.initialize()
        self.assertEqual(ready["state"], "ready")
        self.assertEqual(ready["snapshot"]["boards"][0]["name"], "Shared board")
        self.assertNotIn("native", ready["snapshot"]["boards"][0])
        self.assertEqual(ready["snapshot"]["preferred"], None)
        quiet = ready["snapshot"]["quiet_hours"]
        self.assertFalse(quiet["enabled"])
        self.assertTrue(
            all(
                not day["enabled"] and day["start_minute"] == 1380 and day["end_minute"] == 360
                for day in quiet["days"]
            )
        )

    async def test_stale_initialization_review_and_partial_stores_are_held(self):
        self.setup_settings()
        before = await self.call()
        self.native[0] = self.native[0] | dict(name="Changed locally")
        with self.assertRaises(LibraryError):
            await self.call(op="board_settings_initialize", confirmed=True, review=before["review"])
        self.assertFalse((self.directory / "shared-settings").exists())
        (self.directory / "shared-settings").mkdir()
        with self.assertRaises(LibraryStorageError):
            await self.call()

    async def test_quiet_hours_read_reopens_existing_participants_without_initializing(self):
        self.setup_settings()
        with self.assertRaisesRegex(LibraryError, "quiet_hours_unavailable"):
            await self.send("alice", "quiet_hours")
        self.assertFalse((self.directory / "shared-settings").exists())
        ready = await self.initialize()
        await self.library.shared_settings.host.stop()
        await self.library.board_provisioning.host.stop()
        self.library.shared_settings = None
        self.library.board_provisioning = None
        result = await self.send("alice", "quiet_hours")
        self.assertEqual(result["revision"], "1")
        self.assertEqual(result["quiet_hours"], ready["snapshot"]["quiet_hours"])

    async def test_native_policy_reopens_from_admitted_startup_collection_without_creating_stores(
        self,
    ):
        self.setup_settings()
        adapter = self.library.connected_board_settings
        context = adapter.context

        def forbidden_context():
            raise AssertionError("Unset shared policy does not require a gateway identity")

        adapter.context = forbidden_context
        self.assertIsNone(await adapter.load_existing())
        adapter.context = context
        self.assertFalse((self.directory / "shared-settings").exists())
        ready = await self.initialize()
        await self.library.shared_settings.host.stop()
        await self.library.board_provisioning.host.stop()
        self.library.shared_settings = None
        self.library.board_provisioning = None
        participant = await adapter.load_existing()
        current = await participant.host.read(lambda: None)
        self.assertEqual(current.document(), ready["snapshot"])
        self.library.board_configuration.backup_held = True
        try:
            with self.assertRaisesRegex(LibraryError, "shared_settings_unavailable"):
                await adapter.load_existing()
        finally:
            self.library.board_configuration.backup_held = False
        with patch.object(Path, "lstat", side_effect=PermissionError("Synthetic denied path")):
            with self.assertRaises(LibraryStorageError):
                await adapter.load_existing()

    async def test_late_native_editor_cannot_replace_the_newer_shared_name(self):
        self.setup_settings()
        ready = await self.initialize()
        before = ready["snapshot"]["boards"][0]
        first = before | dict(name="Earlier editor")
        second = before | dict(name="Later editor")
        self.native_revision = 2
        self.native[0]["name"] = second["name"]
        await self.call(
            op="board_settings_update",
            entry_id="native-board",
            native_revision="2",
            operation=str(uuid4()),
            revision="1",
            profile=second,
            confirmed=True,
        )
        # The first browser refreshes shared state only after the second write landed.
        refreshed = await self.call()
        for binding in (
            {},
            dict(entry_id="native-board", native_revision="1"),
            dict(entry_id="native-board", native_revision="2"),
            dict(entry_id="different-board", native_revision="2"),
        ):
            with self.assertRaisesRegex(LibraryError, "shared_board_registry_changed"):
                await self.call(
                    op="board_settings_update",
                    operation=str(uuid4()),
                    revision=refreshed["snapshot"]["revision"],
                    profile=first,
                    confirmed=True,
                    **binding,
                )
        self.assertEqual(await self.call(), refreshed)

    async def test_native_profile_preview_is_bound_to_review_and_current_registry(self):
        self.setup_settings()
        ready = await self.initialize()
        profile = ready["snapshot"]["boards"][0]
        request = dict(entry_id="native-board", native_revision="1", revision="1")
        self.native[0]["name"] = "First name"
        first = await self.call(op="board_settings_native", board=profile["board"], **request)
        self.assertEqual(first, profile | dict(name="First name"))
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            await self.call("admin", "board_settings_native", board=profile["board"], **request)
        self.native[0]["name"] = "Second name"
        with self.assertRaisesRegex(LibraryError, "shared_board_registry_changed"):
            await self.call(
                op="board_settings_update",
                operation=str(uuid4()),
                profile=first,
                confirmed=True,
                **request,
            )
        self.assertEqual(await self.call(), ready)

    async def test_controller_edit_preserves_quiet_hours_and_original_lookup_never_replays(self):
        await self.verify_controller_edit_original("Flagship")

    async def test_note_controller_edit_uses_same_policy_and_original(self):
        await self.verify_controller_edit_original("Note")

    async def verify_controller_edit_original(self, product):
        self.setup_settings(product)
        ready = await self.initialize()
        current = ready["snapshot"]
        profile = current["boards"][0] | dict(
            name="New name", special_bit="Heart" if product == "Note" else "Degree"
        )
        operation = str(uuid4())
        with self.assertRaises(LibraryError):
            await self.call(
                "alice",
                "board_settings_update",
                operation=operation,
                revision="1",
                profile=profile,
                confirmed=True,
            )
        self.native[0].update(name=profile["name"], special_bit=profile["special_bit"])
        result = await self.call(
            op="board_settings_update",
            entry_id="native-board",
            native_revision="1",
            operation=operation,
            revision="1",
            profile=profile,
            confirmed=True,
        )
        self.assertEqual(result["snapshot"]["boards"][0], profile)
        self.assertEqual(result["snapshot"]["quiet_hours"], current["quiet_hours"])
        self.assertEqual(result["snapshot"]["preferred"], current["preferred"])
        self.native_revision += 1
        self.assertEqual(result, await self.call(op="board_settings_original", operation=operation))
        self.assertEqual((await self.call())["snapshot"]["revision"], "2")
        with self.assertRaises(LibraryError):
            await self.call(
                op="board_settings_update",
                operation=str(uuid4()),
                revision="1",
                profile=profile,
                confirmed=True,
            )

    async def test_only_admin_or_controller_can_edit_and_board_identity_is_immutable(self):
        self.setup_settings()
        ready = await self.initialize()
        profile = ready["snapshot"]["boards"][0] | dict(name="Another name")
        for actor in ("alice", "bob", "owner"):
            self.assertEqual((await self.call(actor))["state"], "ready")
            with self.assertRaises(LibraryError):
                await self.call(
                    actor,
                    "board_settings_update",
                    operation=str(uuid4()),
                    revision="1",
                    profile=profile,
                    confirmed=True,
                )
        for change in (dict(board_id="different-hardware"), dict(api_key="forbidden")):
            with self.assertRaises(LibraryError):
                await self.call(
                    op="board_settings_update",
                    operation=str(uuid4()),
                    revision="1",
                    profile=profile | change,
                    confirmed=True,
                )

    async def test_current_admin_role_admits_one_metadata_edit_and_unavailable_target_denies(self):
        self.setup_settings()
        ready = await self.initialize()
        profile = ready["snapshot"]["boards"][0] | dict(name="Admin edit")
        payload = dict(
            version=2,
            op="board_settings_update",
            collection=ready["collection"],
            operation=str(uuid4()),
            revision="1",
            profile=profile,
            confirmed=True,
        )
        result = json.loads(
            await self.library.connected_library.request(
                self.actors["admin"],
                json.dumps(payload),
                lambda: None,
            )
        )["result"]
        self.assertEqual(result["snapshot"]["boards"][0]["name"], "Admin edit")
        self.native = []
        self.assertEqual((await self.call())["available"], [])
        with self.assertRaises(LibraryError):
            await self.call(
                op="board_settings_update",
                operation=str(uuid4()),
                revision="2",
                profile=profile | dict(name="Unavailable"),
                confirmed=True,
            )
