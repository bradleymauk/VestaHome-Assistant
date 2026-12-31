"""Common scheduler/rotation owners publish through the actual virtual coordinator."""

import asyncio
import unittest
from datetime import timedelta
from uuid import UUID, uuid4

from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.rotation_execution import RunStatus, SlotOutcome
from custom_components.vestahome.domain.rotation_json import to_data
from custom_components.vestahome.domain.rotations import TICKS_PER_MINUTE
from custom_components.vestahome.domain.scheduling import ScheduleError
from custom_components.vestahome.gateway_shared_settings import BoardBindings
from tests import test_connected_playground_publication as virtual_tests
from tests import test_connected_rotation_host as rotation_tests
from tests import test_connected_scheduling as schedule_tests
from tests.test_connected_library import ConnectedLibraryFixture, live
from tests.test_gateway_guarded_ledger import PollingWorkerLoop
from tests.test_scheduling import definition, request
from tests.test_shared_settings import BOARD


class ConnectedPlaygroundExecutionTests(ConnectedLibraryFixture, unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop
    asyncSetUp = schedule_tests.ConnectedScheduleTests.asyncSetUp
    worker = schedule_tests.ConnectedScheduleTests.worker
    send = schedule_tests.ConnectedScheduleTests.send
    check_destination_retired = schedule_tests.ConnectedScheduleTests.check_destination_retired
    rotation = rotation_tests.ConnectedRotationTests.rotation
    enable_quiet = schedule_tests.ConnectedScheduleTests.enable_quiet

    async def virtual(self):
        self.host = self.library.connected_library.publications
        target = await virtual_tests.ConnectedPlaygroundPublicationTests.virtual(
            self, history=self.store.history
        )
        self.library.scheduler.resolve = self.host.resolve
        rotations = self.library.connected_rotations
        rotations.resolve = self.host.resolve
        rotations.publications.context.resolve = self.host.resolve
        rotations.clock = lambda: self.now
        provider = self.library.assistant_playground

        def on_loop():
            asyncio.get_running_loop()  # A worker invocation must fail this test.
            return provider()

        self.library.assistant_playground = on_loop
        return target

    async def schedule(self):
        state = await self.worker(self.store.snapshot)
        fields = definition(target=self.descriptor.identity)
        return await self.send(
            "alice",
            "schedule_change",
            change=request(state, id=str(uuid4()), definition=fields),
            private=True,
            confirmed=False,
        )

    async def test_virtual_flagship_schedule_requires_current_visibility_at_commit(self):
        await self.virtual()
        fields = definition(target=self.descriptor.identity)
        await self.check_destination_retired(
            "alice",
            "schedule_change",
            change=request(self.snapshot, id=str(uuid4()), definition=fields),
            private=False,
            confirmed=False,
        )
        self.assertEqual((await self.library.service.async_get_playground()).revision, 0)

    async def test_scheduled_virtual_publication_uses_the_single_existing_executor(self):
        self.library.target_presentation = lambda: {
            "synthetic": ("physical", "", None, None, "Kitchen")
        }
        physical = await self.send("alice", "schedules")
        self.assertEqual(
            [(row["id"], row["name"]) for row in physical["targets"]], [(BOARD, "Kitchen")]
        )
        target = await self.virtual()
        page = await self.schedule()
        self.assertIn(
            dict(id=self.descriptor.identity, name="Playground Assistant", special_bit="Heart"),
            page["targets"],
        )
        self.library.target_presentation = lambda: {
            self.descriptor.native: ("playground", "", None, None, "Gallery"),
        }
        reread = await self.send("alice", "schedules")
        self.assertEqual(reread["entries"], page["entries"])
        self.assertEqual(
            {row["id"]: row["name"] for row in reread["targets"]},
            {self.descriptor.identity: "Gallery"},
        )
        self.assertEqual((await self.library.service.async_get_playground()).revision, 0)
        await self.library.scheduler.tick()
        self.now += timedelta(minutes=1)
        await self.library.scheduler.tick()
        self.assertTrue(target.last_update_success)
        self.assertEqual((await self.library.service.async_get_playground()).revision, 1)
        self.assertEqual(len((await self.library.service.async_history_metadata())[1]), 1)
        await self.library.scheduler.tick()
        self.assertEqual((await self.library.service.async_get_playground()).revision, 1)

    async def test_retired_virtual_target_never_falls_back_to_a_physical_target(self):
        await self.virtual()
        await self.schedule()
        await self.library.scheduler.tick()
        self.library.assistant_playground = lambda: None
        self.now += timedelta(minutes=1)
        await self.library.scheduler.tick()
        self.assertEqual((await self.library.service.async_get_playground()).revision, 0)
        self.assertEqual(self.sends, [])

    async def test_virtual_schedules_apply_shared_quiet_hours(self):
        await self.virtual()
        await self.enable_quiet()
        with self.assertRaises((ScheduleError, LibraryError)):
            await self.schedule()
        self.assertEqual((await self.library.service.async_get_playground()).revision, 0)

    async def test_linked_native_virtual_publish_guard_applies_shared_quiet_hours(self):
        await self.virtual()
        await self.enable_quiet()
        with self.assertRaises(ScheduleError):
            await self.library.scheduler.publication_guard("native_virtual")
        guard = await self.library.scheduler.publication_guard("native_virtual", override=True)
        guard()
        self.library.assistant_playground = lambda: None
        with self.assertRaises(ScheduleError):
            guard()

    async def test_rotation_slots_use_the_same_virtual_target_and_delivery_evidence(self):
        await self.virtual()
        rotations = self.library.connected_rotations
        ticks = [0]
        rotations.runtime.clock = lambda: ticks[0]
        rotation, _, _ = await self.rotation()
        collection = (await self.send("alice", "policy"))["collection"]
        baseline = await self.send(
            "bob",
            "rotation_deliveries",
            collection=collection,
            after=None,
            epoch=None,
            token=None,
        )
        prepared = await self.send(
            "alice",
            "rotation_publish_prepare",
            collection=collection,
            operation=str(uuid4()),
            target=self.descriptor.identity,
            name="Virtual rotation",
            definition=to_data(rotation),
        )
        result = await self.send(
            "alice",
            "rotation_publish_execute",
            collection=collection,
            operation=prepared["operation"],
            permit=prepared["permit"],
            confirmed=False,
        )
        self.assertEqual(result["state"], "running")
        await self.check_publication_readback("alice", result, rotation=True)
        self.assertEqual((await self.library.service.async_get_playground()).revision, 1)
        ticks[0] = 5 * TICKS_PER_MINUTE
        await rotations.tick()
        self.assertEqual((await self.library.service.async_get_playground()).revision, 2)
        # Slots retain rotation evidence, not duplicate single-board History rows.
        self.assertEqual((await self.library.service.async_history_metadata())[1], ())
        original = await rotations.call(rotations.store.original, UUID(prepared["operation"]))
        self.assertEqual([slot.outcome for slot in original.slots], [SlotOutcome.PUBLISHED] * 2)
        deliveries = await self.send(
            "bob",
            "rotation_deliveries",
            collection=collection,
            after=baseline["position"],
            epoch=baseline["epoch"],
            token=baseline["token"],
        )
        self.assertEqual(len(deliveries["deliveries"]), 2)
        self.assertEqual([row["first"] for row in deliveries["deliveries"]], [True, False])
        self.assertEqual(str(original.target), self.descriptor.identity)
        await rotations.tick()
        self.assertEqual((await self.library.service.async_get_playground()).revision, 2)

    async def test_hide_retires_prepared_and_running_rotations_on_only_one_target(self):
        await self.virtual()
        rotations = self.library.connected_rotations
        ticks = [0]
        rotations.runtime.clock = lambda: ticks[0]
        self.binding = BoardBindings({BOARD: "synthetic"}, frozenset({BOARD}))
        virtual_resolve = rotations.resolve
        rotations.resolve = lambda native: (
            self.target if native == "synthetic" else virtual_resolve(native)
        )
        scheduler = self.library.scheduler
        visible, generation = True, 0
        scheduler.target_visible = lambda native: native != "native_virtual" or visible
        scheduler.target_visibility_stamp = lambda native: (
            generation if native == "native_virtual" else 0
        )
        rotation, access, _ = await self.rotation()
        collection = (await self.send("alice", "policy"))["collection"]

        async def prepare():
            return await self.send(
                "alice",
                "rotation_publish_prepare",
                collection=collection,
                operation=str(uuid4()),
                target=self.descriptor.identity,
                name="Virtual rotation",
                definition=to_data(rotation),
            )

        async def execute(receipt):
            return await self.send(
                "alice",
                "rotation_publish_execute",
                collection=collection,
                operation=receipt["operation"],
                permit=receipt["permit"],
                confirmed=False,
            )

        stale = await prepare()
        visible = False
        generation += 1
        visible = True
        with self.assertRaisesRegex(LibraryError, "publication_changed"):
            await execute(stale)
        self.assertIsNone(
            await self.send(
                "alice",
                "rotation_publish_original",
                collection=collection,
                operation=stale["operation"],
            )
        )
        self.assertEqual((await self.library.service.async_get_playground()).revision, 0)

        fresh = await prepare()
        self.assertEqual((await execute(fresh))["state"], "running")
        other = await rotations.start(access, BOARD, rotation, "Other rotation", str(uuid4()), live)
        self.assertEqual(other.last.outcome, SlotOutcome.PUBLISHED)
        self.assertEqual((await self.library.service.async_get_playground()).revision, 1)

        visible = False
        generation += 1
        ticks[0] = 5 * TICKS_PER_MINUTE
        await rotations.tick()
        self.assertEqual(len(self.sends), 2)
        self.assertEqual((await self.library.service.async_get_playground()).revision, 1)
        visible = True
        ticks[0] = 10 * TICKS_PER_MINUTE
        await rotations.tick()
        stopped = await rotations.call(rotations.store.original, UUID(fresh["operation"]))
        self.assertEqual(stopped.status, RunStatus.BLOCKED)
        self.assertEqual((await self.library.service.async_get_playground()).revision, 1)

    async def test_scheduled_rotation_retains_the_shared_virtual_target(self):
        await self.virtual()
        rotations = self.library.connected_rotations
        ticks = [0]
        rotations.runtime.clock = lambda: ticks[0]
        rotation, _, _ = await self.rotation()
        collection = (await self.send("bob", "policy"))["collection"]
        baseline = await self.send(
            "bob", "rotation_deliveries", collection=collection, after=None, epoch=None, token=None
        )
        fields = definition(target=self.descriptor.identity)
        fields["message"] = dict(version=1, kind="rotation", definition=to_data(rotation))
        state = await self.worker(self.store.snapshot)
        await self.send(
            "alice",
            "schedule_rotation_change",
            change=request(state, id=str(uuid4()), definition=fields),
            private=True,
            confirmed=False,
        )
        await self.library.scheduler.tick()
        self.now += timedelta(minutes=1)
        await self.library.scheduler.tick()
        self.assertEqual((await self.library.service.async_get_playground()).revision, 1)
        ticks[0] = 5 * TICKS_PER_MINUTE
        await self.library.scheduler.tick()
        self.assertEqual((await self.library.service.async_get_playground()).revision, 2)
        # Slots retain rotation evidence, not duplicate single-board History rows.
        self.assertEqual((await self.library.service.async_history_metadata())[1], ())
        await rotations.tick()
        self.assertEqual((await self.library.service.async_get_playground()).revision, 2)
        page = await self.send(
            "bob",
            "rotation_deliveries",
            collection=collection,
            after=baseline["position"],
            epoch=baseline["epoch"],
            token=baseline["token"],
        )
        self.assertFalse(page["gap"])
        self.assertEqual([row["first"] for row in page["deliveries"]], [True, False])
        self.assertEqual(len({row["run"] for row in page["deliveries"]}), 1)
