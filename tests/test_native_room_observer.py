"""Native registry signals over actual NativeBoards and isolated Library SQL."""

import asyncio
import contextvars
import sys
import threading
import unittest
from contextlib import closing
from functools import partial
from types import SimpleNamespace
from unittest.mock import patch

from custom_components.vestahome import attribution_store, backup
from custom_components.vestahome.board_management import BoardManagement
from custom_components.vestahome.board_save_transaction import CombinedBoardSave
from custom_components.vestahome.board_settings_host import DATA_KEY as SETTINGS_KEY
from custom_components.vestahome.board_settings_host import BoardSettingsHost
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.library_host import DATA_KEY
from custom_components.vestahome.native_room_observer import (
    NativeRoomObserver,
    attach,
    native_snapshot,
)
from tests import test_connected_library_host as host_fixture
from tests.test_board_management import native_fixture
from tests.test_board_settings import MemoryStore
from tests.test_connected_library import ConnectedLibraryFixture
from tests.test_gateway_guarded_ledger import PollingWorkerLoop

EVENTS = ("device", "entity", "area", "floor")


class NativeRoomObserverTests(ConnectedLibraryFixture, unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop
    worker = host_fixture.ConnectedLibraryHostTests.worker
    send = host_fixture.ConnectedLibraryHostTests.send

    async def asyncSetUp(self):
        await host_fixture.ConnectedLibraryHostTests.asyncSetUp(self)
        self.repository = self.library.connected_library.repository
        self.native, self.entries, self.devices = native_fixture()
        self.listeners = {}
        self.overrides = [("sensor.synthetic", "device-a", None)]
        self.floor = dict(id="floor-a", name="Main floor", icon=None, level=0)
        self.floors = [self.floor]
        self.room_floors, self.room_icons = {}, {}
        self.observer = self.library.native_room_observer = NativeRoomObserver(
            self.library, self.capture, self.listen, EVENTS
        )
        self.observer.start()
        self.addAsyncCleanup(self.observer.stop)

    def rooms(self):
        return dict(
            floors=self.floors,
            rooms=[
                dict(
                    id=row.id,
                    name=row.name,
                    floor=self.room_floors.get(row.id, "floor-a"),
                    icon=self.room_icons.get(row.id),
                )
                for row in self.native.area_registry.async_list_areas()
            ],
        )

    def capture(self):
        return native_snapshot(self.native, self.rooms(), self.collection(), self.overrides)

    def collection(self):
        return self.library.service._startup_collection

    def listen(self, event, listener):
        self.listeners[event] = listener
        return lambda: self.listeners.pop(event, None)

    async def generation(self):
        return int((await self.send("alice", "policy"))["generation"])

    async def fire(self, event="device", payload=None):
        self.listeners[event](payload)
        await self.observer.drain()

    async def contents(self):
        def read():
            with closing(self.repository.database._connect(readonly=True)) as connection:
                return connection.execute("SELECT * FROM items ORDER BY id").fetchall()

        return await self.worker(read)

    async def wait_thread(self, event):
        async with asyncio.timeout(3):
            while not event.is_set():
                await asyncio.sleep(0.001)

    async def test_start_and_irrelevant_or_forged_events_do_not_write(self):
        generation = await self.generation()
        before = self.repository.database._path.read_bytes()
        for event in EVENTS:
            await self.fire(event, {"area_id": "forged", "new_name": "not authoritative"})
        self.assertEqual(await self.generation(), generation)
        self.assertEqual(self.repository.database._path.read_bytes(), before)
        self.assertEqual(self.devices.writes, [])
        self.assertEqual(self.entries.writes, [])

    async def test_unchanged_signals_and_catalog_edits_do_not_reinspect_combined_save(self):
        observed = []

        async def observe(before, after, admission):
            admission()
            observed.append((before, after))

        self.observer.observe = observe
        generation = await self.generation()
        for _ in range(100):
            await self.fire()
        self.assertEqual(observed, [])
        self.assertEqual(await self.generation(), generation)
        self.floor["name"] = "Renamed floor"
        await self.fire("floor")
        self.assertEqual(observed, [])
        self.assertEqual(await self.generation(), generation + 1)
        self.devices.device.area_id = "area-b"
        await self.fire()
        self.assertEqual(len(observed), 1)
        self.assertNotEqual(*observed[0])
        self.assertEqual(await self.generation(), generation + 2)
        await self.fire()
        self.assertEqual(len(observed), 1)

    async def test_completed_native_save_then_external_room_remains_healthy_and_invalidates(self):
        async def execute(call):
            return call()

        store = MemoryStore()
        owner = BoardSettingsHost(store)
        transaction = CombinedBoardSave(store, execute, self.native)
        manager = owner.management = BoardManagement(owner, transaction, self.native)
        self.observer.observe = manager.observe_external_rooms
        reviewed = await owner.run_management(lambda: manager.dispatch("read", None, lambda: None))
        await owner.run_management(
            lambda: manager.dispatch(
                "set_startup",
                {
                    "preferred_entry_id": "board-a",
                    "revision": reviewed["revision"],
                    "baseline": reviewed["baseline"],
                },
                lambda: None,
            )
        )
        self.assertTrue(store.intent.completed)
        await self.fire()
        self.assertTrue(store.intent.completed)
        generation = await self.generation()
        self.devices.device.area_id = "area-b"
        await self.fire(payload={"area_id": "forged"})
        self.assertIsNone(store.intent)
        self.assertTrue(owner.ready)
        self.assertEqual(await self.generation(), generation + 1)
        self.assertIsNone(
            (await owner.run_management(lambda: manager.snapshot(lambda: None)))["recovery"]
        )

    async def test_external_device_move_advances_policy_without_rewriting_content_or_authority(
        self,
    ):
        generation, contents = await self.generation(), await self.contents()
        roles = self.roles.path.read_bytes()
        files = set(self.directory.rglob("*"))
        native_id, device_id = self.entries.entry.entry_id, self.devices.device.id
        self.devices.device.area_id = "area-b"
        await self.fire(payload={"area_id": "forged"})
        self.assertEqual(await self.generation(), generation + 1)
        self.assertEqual(await self.contents(), contents)
        self.assertEqual(self.roles.path.read_bytes(), roles)
        self.assertEqual(set(self.directory.rglob("*")), files)
        self.assertEqual(self.native.capture()[0].area_id, "area-b")
        self.assertEqual(self.native.capture()[0].entry_id, native_id)
        self.assertEqual(self.native.capture()[0].device_id, device_id)
        self.assertEqual(self.devices.writes, [])
        self.assertEqual(self.entries.writes, [])

    async def test_event_storm_coalesces_and_room_floor_changes_are_fresh(self):
        generation = await self.generation()
        self.native.area_registry.async_get_area("area-a").name = "Renamed room"
        self.floor["icon"] = "mdi:home"
        for _index in range(100):
            self.listeners["area"]({"name": "ignored"})
            self.listeners["floor"]({"icon": "ignored"})
        await self.observer.drain()
        self.assertEqual(await self.generation(), generation + 1)
        self.assertEqual(self.observer.snapshot[1], self.capture()[1])
        await self.fire("floor")
        self.assertEqual(await self.generation(), generation + 1)

    async def test_device_display_rename_advances_generation_without_rewriting_settings(self):
        original = self.native.capture()
        before = await self.generation()
        self.devices.device.name_by_user = "  Synthetic alias  "
        await self.fire()
        self.assertEqual(self.observer.snapshot[0][0].name, "Synthetic alias")
        self.assertEqual(await self.generation(), before + 1)
        self.assertEqual(self.observer.snapshot[0], tuple(self.native.capture()))
        self.assertEqual(self.devices.writes, [])
        self.assertEqual(self.entries.writes, [])
        await self.fire()
        self.assertEqual(await self.generation(), before + 1)
        self.devices.device.name_by_user = None
        await self.fire()
        self.assertEqual(await self.generation(), before + 2)
        self.assertEqual(self.observer.snapshot[0], tuple(original))

    async def test_no_room_and_explicit_entity_override_stay_independent(self):
        generation = await self.generation()
        self.devices.device.area_id = "area-a"
        await self.fire()
        self.overrides[:] = [("sensor.synthetic", "device-a", "area-b")]
        await self.fire("entity")
        self.devices.device.area_id = None
        await self.fire()
        self.assertEqual(await self.generation(), generation + 3)
        self.assertIsNone(self.native.capture()[0].area_id)
        self.assertEqual(self.overrides[0][2], "area-b")
        self.assertEqual(self.devices.writes, [])
        self.assertEqual(self.entries.writes, [])

    async def test_room_floor_remap_and_floor_room_names_icons_keep_assigned_ids(self):
        self.devices.device.area_id = "area-a"
        await self.fire()
        generation = await self.generation()
        floor = dict(id="floor-b", name="Upper floor", icon=None, level=1)
        self.floors.append(floor)
        self.room_floors["area-a"] = "floor-b"
        await self.fire("area")
        floor["name"] = "Renamed floor"
        await self.fire("floor")
        floor["icon"] = "mdi:home-floor-1"
        await self.fire("floor")
        self.room_icons["area-a"] = "mdi:chair-rolling"
        self.native.area_registry.async_get_area("area-a").name = "Renamed room"
        await self.fire("area")
        self.assertEqual(await self.generation(), generation + 4)
        self.assertEqual(self.native.capture()[0].area_id, "area-a")
        self.assertEqual(self.native.capture()[0].device_id, self.devices.device.id)
        self.assertEqual(self.devices.writes, [])
        self.assertEqual(self.entries.writes, [])

    async def test_global_room_changes_are_irrelevant_without_any_vestahome_entries(self):
        self.entries.rows.clear()
        await self.fire()
        generation = await self.generation()
        self.floor["name"] = "Global floor rename"
        self.native.area_registry.async_get_area("area-a").name = "Global room rename"
        await self.fire("area")
        await self.fire("floor")
        self.assertEqual(await self.generation(), generation)
        self.assertEqual(self.observer.snapshot, ((), None, ()))

    async def test_signal_task_drops_unrelated_caller_attribution(self):
        inherited = contextvars.ContextVar("private-caller-context", default=None)
        observed = []
        original = self.repository._invalidate_native_metadata

        def invalidate(fence):
            observed.append((inherited.get(), attribution_store._CURRENT.get()))
            return original(fence)

        with patch.object(self.repository, "_invalidate_native_metadata", side_effect=invalidate):
            token = inherited.set("synthetic-private-data")
            actor = attribution_store._CURRENT.set(("must-not-be-attached",))
            try:
                self.devices.device.area_id = "area-a"
                self.observer.signal()
            finally:
                inherited.reset(token)
                attribution_store._CURRENT.reset(actor)
            await self.observer.drain()
        self.assertEqual(observed, [(None, None)])

    async def test_pause_defers_changes_until_resume_and_close_unsubscribes(self):
        generation = await self.generation()
        await self.observer.pause_for_backup()
        self.devices.device.area_id = "area-a"
        await self.fire()
        self.assertIsNone(self.observer.task)
        self.assertEqual(await self.generation(), generation)
        self.observer.resume_after_backup()
        await self.observer.drain()
        self.assertEqual(await self.generation(), generation + 1)
        await self.observer.stop()
        self.assertEqual(self.listeners, {})
        self.devices.device.area_id = "area-b"
        self.observer.signal()
        self.assertIsNone(self.observer.task)
        self.assertEqual(await self.generation(), generation + 1)

    async def test_native_backup_hooks_resume_one_deferred_change(self):
        generation = await self.generation()
        hass = SimpleNamespace(data={DATA_KEY: self.library})
        await backup.async_pre_backup(hass)
        try:
            self.assertTrue(self.observer.paused)
            self.devices.device.area_id = "area-a"
            await self.fire()
            self.assertIsNone(self.observer.task)
        finally:
            await backup.async_post_backup(hass)
        await self.observer.drain()
        self.assertFalse(self.observer.paused)
        self.assertEqual(await self.generation(), generation + 1)

    async def test_failed_native_backup_preparation_releases_the_observer_pause(self):
        hass = SimpleNamespace(data={DATA_KEY: self.library})
        from custom_components.vestahome.domain.shared_settings import SharedSettingsError

        with patch.object(
            self.library.board_configuration, "begin_backup", side_effect=SharedSettingsError()
        ):
            with self.assertRaises(SharedSettingsError):
                await backup.async_pre_backup(hass)
        self.assertFalse(self.observer.paused)
        self.assertFalse(self.library.service.backup_paused)
        generation = await self.generation()
        self.devices.device.area_id = "area-a"
        await self.fire()
        self.assertEqual(await self.generation(), generation + 1)

    async def test_full_queue_retains_dirty_state_until_existing_work_drains(self):
        generation = await self.generation()
        entered, release = threading.Event(), threading.Event()

        def hold():
            entered.set()
            if not release.wait(5):
                raise AssertionError("Synthetic barrier was not released.")

        active = asyncio.create_task(self.library.service._scheduled(hold))
        queued = []
        try:
            await self.wait_thread(entered)
            queued = [
                asyncio.create_task(self.library.service._scheduled(lambda: None))
                for _index in range(31)
            ]
            await asyncio.sleep(0)
            self.assertTrue(self.library.service._work.full)
            self.devices.device.area_id = "area-a"
            self.observer.signal()
            await asyncio.sleep(0)
            self.assertIsNotNone(self.observer.task)
            release.set()
            await asyncio.gather(active, *queued)
            await self.observer.drain()
        finally:
            release.set()
            await asyncio.gather(active, *queued, return_exceptions=True)
        self.assertEqual(await self.generation(), generation + 1)

    async def test_cancelled_stop_waiter_does_not_cancel_sql_and_shutdown_retains_drain(self):
        generation = await self.generation()
        entered, release = threading.Event(), threading.Event()

        def hold(_connection):
            entered.set()
            if not release.wait(5):
                raise AssertionError("Synthetic barrier was not released.")

        waiter = None
        with patch.object(self.repository, "_before_commit", side_effect=hold):
            try:
                self.devices.device.area_id = "area-a"
                self.observer.signal()
                await self.wait_thread(entered)
                pending = self.observer.task
                waiter = asyncio.create_task(self.observer.stop())
                await asyncio.sleep(0)
                waiter.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await waiter
                self.assertIs(self.observer.task, pending)
                self.assertFalse(pending.done())
                release.set()
                await self.observer.drain()
            finally:
                release.set()
                if waiter is not None:
                    await asyncio.gather(waiter, return_exceptions=True)
        self.assertEqual(await self.generation(), generation)
        self.assertEqual(self.library.service.state, "ready")

    async def test_an_event_during_the_writer_is_not_lost_at_completion(self):
        generation = await self.generation()
        entered, release = threading.Event(), threading.Event()
        calls = 0

        def hold(_connection):
            nonlocal calls
            calls += 1
            if calls == 1:
                entered.set()
                if not release.wait(5):
                    raise AssertionError("Synthetic barrier was not released.")

        with patch.object(self.repository, "_before_commit", side_effect=hold):
            try:
                self.devices.device.area_id = "area-a"
                self.observer.signal()
                await self.wait_thread(entered)
                pending = self.observer.task
                self.floor["name"] = "Later floor name"
                self.observer.signal()
                self.assertIs(self.observer.task, pending)
                release.set()
                await self.observer.drain()
            finally:
                release.set()
        self.assertEqual(await self.generation(), generation + 2)
        self.assertEqual(self.observer.snapshot, self.capture())

    async def test_library_shutdown_unsubscribes_before_waiting_and_drains_the_actual_writer(self):
        entered, release = threading.Event(), threading.Event()

        def hold(_connection):
            entered.set()
            if not release.wait(5):
                raise AssertionError("Synthetic barrier was not released.")

        closing = None
        with patch.object(self.repository, "_before_commit", side_effect=hold):
            try:
                self.devices.device.area_id = "area-a"
                self.observer.signal()
                await self.wait_thread(entered)
                pending = self.observer.task
                closing = asyncio.create_task(self.library.async_stop(None))
                await asyncio.sleep(0)
                self.assertTrue(self.observer.closed)
                self.assertEqual(self.listeners, {})
                self.assertFalse(closing.done())
                self.assertFalse(pending.done())
                release.set()
                await closing
            finally:
                release.set()
                if closing is not None:
                    await closing
        self.assertEqual(self.library.service.state, "closed")

    async def test_listener_failure_is_observed_and_cannot_skip_other_unsubscriptions(self):
        calls = []

        def failed():
            calls.append("failed")
            raise RuntimeError("private listener data")

        self.observer.removers.insert(0, failed)
        self.observer.removers.append(lambda: calls.append("last"))
        with self.assertLogs("custom_components.vestahome.native_room_observer", "ERROR") as logs:
            await self.observer.stop()
        self.assertEqual(calls, ["failed", "last"])
        self.assertEqual(self.listeners, {})
        self.assertNotIn("private listener data", " ".join(logs.output))

    async def test_connected_composition_registers_exact_events_once_and_uses_fresh_native_state(
        self,
    ):
        await self.observer.stop()
        self.library.native_room_observer = None
        owner = SimpleNamespace(closed=False, management=SimpleNamespace(native=self.native))
        registry = SimpleNamespace(
            entities={
                "sensor.synthetic": SimpleNamespace(
                    entity_id="sensor.synthetic",
                    device_id=self.devices.device.id,
                    area_id="area-b",
                    config_entry_id=self.entries.entry.entry_id,
                )
            },
            async_get=lambda _hass: registry,
            EVENT_ENTITY_REGISTRY_UPDATED="entity",
        )
        helpers = SimpleNamespace(
            area_registry=SimpleNamespace(EVENT_AREA_REGISTRY_UPDATED="area"),
            device_registry=SimpleNamespace(EVENT_DEVICE_REGISTRY_UPDATED="device"),
            floor_registry=SimpleNamespace(EVENT_FLOOR_REGISTRY_UPDATED="floor"),
            entity_registry=registry,
        )
        hass = SimpleNamespace(
            data={SETTINGS_KEY: owner}, bus=SimpleNamespace(async_listen=self.listen)
        )
        with patch.dict(
            sys.modules,
            {
                "homeassistant": SimpleNamespace(),
                "homeassistant.core": SimpleNamespace(callback=lambda fn: fn),
                "homeassistant.helpers": helpers,
            },
        ):
            attach(hass, self.library, self.native, self.rooms)
            self.observer = self.library.native_room_observer
            self.addAsyncCleanup(self.observer.stop)
            attach(hass, self.library, self.native, self.rooms)
            self.assertEqual(set(self.listeners), set(EVENTS))
            generation = await self.generation()
            self.devices.device.area_id = "area-a"
            await self.fire()
            self.assertEqual(await self.generation(), generation + 1)
            self.assertEqual(self.observer.snapshot[2][0][2], "area-b")
            notifications = []
            owner._refresh_notify = notifications.append

            async def observe(before, after, admission):
                admission()
                self.assertNotEqual(before, after)
                return not after[0].virtual

            owner.management.observe_external_rooms = observe
            self.devices.device.name_by_user = "Gallery"
            await self.fire()
            self.assertEqual(notifications, [("boards",)])
            self.entries.entry.data = {"playground": True}
            self.devices.note_device = SimpleNamespace(id="note", area_id=None)
            await self.fire()
            notifications.clear()
            self.devices.note_device.name_by_user = "Note"
            await self.fire()
            await self.fire()
            self.assertEqual(notifications, [("boards", "note_current")])

    async def test_entity_reference_budget_rejects_excess_without_silent_truncation(self):
        rows = ((f"sensor.{index}", "device-a", None) for index in range(4097))
        with self.assertRaisesRegex(LibraryError, "shared_board_registry_changed"):
            native_snapshot(self.native, self.rooms(), self.collection(), rows)

    async def test_unavailable_snapshot_invalidates_once_and_recovers_without_guessing(self):
        generation = await self.generation()
        self.devices.device.area_id = "missing-room"
        with self.assertLogs("custom_components.vestahome.native_room_observer", "WARNING") as logs:
            await self.fire()
            await self.fire()
        self.assertEqual(len(logs.output), 1)
        self.assertNotIn("missing-room", " ".join(logs.output))
        self.assertEqual(await self.generation(), generation + 1)
        self.assertEqual(self.native.capture()[0].area_id, "missing-room")
        self.devices.device.area_id = None
        await self.fire()
        self.assertEqual(await self.generation(), generation + 2)

    async def test_genuine_storage_fault_is_observed_without_private_exception_text(self):
        with (
            patch.object(self.repository, "_before_commit", side_effect=OSError("private")),
            self.assertLogs("custom_components.vestahome.native_room_observer", "ERROR") as logs,
        ):
            self.devices.device.area_id = "area-a"
            await self.fire()
        self.assertEqual(
            logs.output,
            [
                "ERROR:custom_components.vestahome.native_room_observer:Native room metadata invalidation was not confirmed"
            ],
        )
        self.assertEqual(self.library.service.state, "failed")
        self.assertTrue(self.observer.dirty)

    async def test_internal_invalidation_is_not_a_wire_operation_or_first_use_initializer(self):
        with self.assertRaises(LibraryError):
            await self.send("alice", "_invalidate_native_metadata")
        from custom_components.vestahome.connected_library_repository import (
            ConnectedLibraryRepository,
        )

        missing = ConnectedLibraryRepository(self.directory / "missing.sqlite3", self.text)
        with self.assertRaisesRegex(LibraryStorageError, "catalog_startup_required"):
            await self.worker(partial(missing._invalidate_native_metadata, lambda: None))
        self.assertFalse(missing.database._path.exists())

    async def test_unconnected_or_unready_composition_has_no_registry_or_sql_effects(self):
        for connected, state in ((None, "ready"), (self.library.connected_library, "failed")):
            library = SimpleNamespace(
                connected_library=connected, service=SimpleNamespace(state=state)
            )
            attach(None, library, None, None)
            self.assertFalse(hasattr(library, "native_room_observer"))
