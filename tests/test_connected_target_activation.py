"""Post-pairing activation retains native HA schedules without copying or replay."""

import asyncio
import copy
import unittest
from datetime import timedelta
from functools import partial
from unittest.mock import patch
from uuid import uuid4

from custom_components.vestahome.domain.assistant_playground import assistant_playground_identity
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.history_installation import HistoryInstallation
from custom_components.vestahome.playground_presentation import AssistantPlaygroundTarget
from custom_components.vestahome.publication_author import ASSISTANT_ACTOR
from custom_components.vestahome.schedule_runtime import ScheduleRuntime
from custom_components.vestahome.schedule_store import ScheduleStore
from tests import test_connected_board_settings as settings_tests
from tests import test_connected_library_host as host_tests
from tests.test_connected_library import ConnectedLibraryFixture, live
from tests.test_connected_playground_publication import playground_type
from tests.test_gateway_guarded_ledger import PollingWorkerLoop
from tests.test_scheduling import NOW, definition, request


class ConnectedTargetActivationTests(ConnectedLibraryFixture, unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop
    asyncSetUp = host_tests.ConnectedLibraryHostTests.asyncSetUp
    worker = host_tests.ConnectedLibraryHostTests.worker
    send = host_tests.ConnectedLibraryHostTests.send
    setup_settings = settings_tests.ConnectedBoardSettingsTests.setup_settings

    async def setup_native(self):
        self.setup_settings()
        history_path = self.directory / "publication.sqlite3"
        history = HistoryInstallation(history_path)
        self.store = ScheduleStore(history_path, history=history)
        state = await self.worker(self.store.initialize)
        await self.worker(
            partial(
                self.store.mutate,
                request(state, id=str(uuid4()), definition=definition(target="native_virtual")),
                NOW,
                "UTC",
            )
        )
        self.before = await self.worker(self.store.snapshot)
        self.library.service._schedules = self.store
        self.library.service._history = history
        self.target = playground_type()(self.library, target_id="native_virtual")
        await self.target.async_start()
        self.addAsyncCleanup(self.target.async_shutdown)
        self.scheduler = ScheduleRuntime(
            self.library.service,
            lambda native: self.target if native == "native_virtual" else None,
            lambda: "UTC",
            clock=lambda: NOW,
        )
        self.library.scheduler = self.scheduler
        self.library.connected_library.publications.resolve = self.scheduler.resolve
        descriptor = AssistantPlaygroundTarget(
            assistant_playground_identity("test-coordinator"), "native_virtual", "Heart"
        )
        self.library.assistant_playground = lambda: descriptor
        self.collection = (await self.send("alice", "policy"))["collection"]

    async def activate(self):
        return await self.send("alice", "targets_activate", collection=self.collection)

    async def test_standalone_controller_activates_without_any_paired_computer_or_publication(self):
        self.forbid_collection_policy()
        await self.setup_native()
        roles = await self.worker(self.roles.read)
        await self.worker(
            partial(
                self.roles.change,
                roles["revision"],
                lambda value: value["computers"].clear(),
                live,
            )
        )
        result = await self.send("controller", "targets_activate", collection=self.collection)
        state = await self.worker(self.store.snapshot)
        self.assertEqual(len(result["targets"]), 1)
        self.assertEqual(state["store_id"], self.before["store_id"])
        self.assertEqual(state["entries"][0]["id"], self.before["entries"][0]["id"])
        self.assertIs(self.library.scheduler, self.scheduler)
        self.assertEqual((await self.library.service.async_get_playground()).revision, 0)
        self.assertEqual((await self.worker(self.roles.read))["computers"], {})

    async def test_approved_user_activation_retains_jobs_receipts_and_native_ownership(self):
        await self.setup_native()
        handoff = NOW + timedelta(minutes=2)
        self.scheduler.clock = lambda: handoff
        result = await self.activate()
        state = await self.worker(self.store.snapshot)
        self.assertEqual(
            result["targets"],
            [
                dict(
                    id=assistant_playground_identity("test-coordinator"),
                    name="Playground Assistant",
                    special_bit="Heart",
                )
            ],
        )
        self.assertEqual(state["store_id"], self.before["store_id"])
        before, after = copy.deepcopy(self.before["entries"][0]), copy.deepcopy(state["entries"][0])
        self.assertEqual(after.pop("target_id"), result["targets"][0]["id"])
        before.pop("target_id")
        self.assertEqual(after.pop("ownership")["creator"], ASSISTANT_ACTOR)
        self.assertEqual(before, after)
        self.assertEqual(
            [
                {key: value for key, value in receipt.items() if key != "actor"}
                for receipt in state["receipts"]
            ],
            self.before["receipts"],
        )
        self.assertIs(self.library.scheduler, self.scheduler)
        self.assertEqual(self.scheduler.started_at, handoff)
        self.assertEqual((await self.library.service.async_get_playground()).revision, 0)
        self.scheduler.clock = lambda: handoff + timedelta(minutes=1)
        await self.activate()
        self.assertEqual(self.scheduler.started_at, handoff)
        self.assertEqual(await self.worker(self.store.snapshot), state)
        self.assertEqual((await self.library.service.async_get_playground()).revision, 0)

    async def test_activation_waits_for_legacy_pass_without_starting_another_executor(self):
        await self.setup_native()
        self.scheduler.running = True
        self.scheduler.idle.clear()
        activation = asyncio.create_task(self.activate())
        try:
            while not self.scheduler.activation_pending:
                await asyncio.sleep(0)
            await self.scheduler.tick()
            self.assertFalse(activation.done())
            self.scheduler.running = False
            self.scheduler.idle.set()
            await activation
            self.assertEqual((await self.library.service.async_get_playground()).revision, 0)
        finally:
            self.scheduler.running = False
            self.scheduler.idle.set()
            await activation

    async def test_revocation_at_schedule_commit_rolls_back_and_a_fresh_peer_can_retry(self):
        await self.setup_native()
        roles = await self.worker(self.roles.read)

        def revoke(_connection):
            self.roles.change(
                roles["revision"],
                lambda value: value["computers"]["alice"].update(approved=False),
                live,
            )

        with patch.object(self.store, "_before_commit", side_effect=revoke):
            with self.assertRaises(LibraryError):
                await self.activate()
        self.assertEqual(await self.worker(self.store.snapshot), self.before)
        self.assertFalse(self.scheduler.activation_pending)
        await self.send("bob", "targets_activate", collection=self.collection)
        state = await self.worker(self.store.snapshot)
        self.assertEqual(len(state["entries"]), 1)
        self.assertEqual(state["entries"][0]["id"], self.before["entries"][0]["id"])
