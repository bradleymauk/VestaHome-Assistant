"""Actual HA owner/worker/authority composition with disposable stores and fake providers."""

import asyncio
import unittest
from functools import partial
from uuid import UUID, uuid4

from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.domain.rotation_execution import RunStatus, SlotOutcome
from custom_components.vestahome.domain.rotations import (
    TICKS_PER_MINUTE,
    BoardRotation,
    RotationEntry,
)
from tests import test_connected_scheduling as fixture
from tests.test_connected_library import ConnectedLibraryFixture, live
from tests.test_gateway_guarded_ledger import PollingWorkerLoop
from tests.test_shared_settings import BOARD


class ConnectedRotationTests(ConnectedLibraryFixture, unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop
    worker = fixture.ConnectedScheduleTests.worker
    asyncSetUp = fixture.ConnectedScheduleTests.asyncSetUp
    send = fixture.ConnectedScheduleTests.send

    async def rotation(self, actor="alice", private=False):
        item = await self.worker(partial(self.create, actor, str(uuid4()), private=private))
        definition = BoardRotation(
            tuple(
                RotationEntry(uuid4(), UUID(item["id"]), LogicalMessage.blank()) for _ in range(2)
            )
        )
        access = await self.worker(
            partial(self.library.connected_library.authority.capture, self.actors[actor])
        )
        return definition, access, item

    async def test_actual_owner_runs_and_uses_the_existing_scheduler_clock(self):
        rotations = self.library.connected_rotations
        ticks = [0]
        rotations.clock = lambda: self.now
        rotations.runtime.clock = lambda: ticks[0]
        definition, access, _ = await self.rotation(private=True)
        run = await rotations.start(access, BOARD, definition, "Synthetic", str(uuid4()), live)
        self.assertEqual(run.last.outcome, SlotOutcome.PUBLISHED)
        self.assertEqual(len(self.sends), 1)
        ticks[0] = 5 * TICKS_PER_MINUTE
        await self.library.scheduler.tick()
        self.assertEqual(len(self.sends), 2)
        current = await rotations.call(rotations.store.original, run.id)
        self.assertEqual([slot.slot for slot in current.slots], [0, 1])

    async def test_assistant_identity_is_shared_across_authenticated_ha_administrators(self):
        from custom_components.vestahome.connected_library_authority import ServerActor
        from custom_components.vestahome.publication_author import ASSISTANT_ACTOR

        rotations = self.library.connected_rotations
        rotations.clock = lambda: self.now
        definition, first_access, _ = await self.rotation("controller")
        second_access = await self.worker(
            partial(
                self.library.connected_library.authority.capture,
                ServerActor(None, "another_ha_admin", "another_ha_token", True),
            )
        )
        first = await rotations.start(first_access, BOARD, definition, "First", str(uuid4()), live)
        second = await rotations.start(
            second_access, BOARD, definition, "Second", str(uuid4()), live
        )
        self.assertEqual(first.publisher, ASSISTANT_ACTOR)
        self.assertEqual(second.publisher, ASSISTANT_ACTOR)
        self.assertEqual(first.group, second.group)
        self.assertEqual(
            (await rotations.call(rotations.store.original, first.id)).status, RunStatus.REPLACED
        )
        self.assertEqual(len(self.sends), 2)

    async def test_private_peer_source_is_refused_before_admission(self):
        rotations = self.library.connected_rotations
        rotations.clock = lambda: self.now
        definition, _, _ = await self.rotation("alice", private=True)
        access = await self.worker(
            partial(self.library.connected_library.authority.capture, self.actors["admin"])
        )
        from custom_components.vestahome.domain.library import LibraryError

        with self.assertRaises(LibraryError):
            await rotations.start(access, BOARD, definition, "Forbidden", str(uuid4()), live)
        self.assertEqual(self.sends, [])
        self.assertEqual(await rotations.call(rotations.store.history, 100), ())

    async def test_binding_change_fences_a_running_rotation_without_replay(self):
        rotations = self.library.connected_rotations
        rotations.clock = lambda: self.now
        ticks = [0]
        rotations.runtime.clock = lambda: ticks[0]
        definition, access, _ = await self.rotation()
        run = await rotations.start(access, BOARD, definition, "Synthetic", str(uuid4()), live)
        from custom_components.vestahome.gateway_shared_settings import BoardBindings

        self.binding = BoardBindings({BOARD: "synthetic"}, frozenset({BOARD}))
        ticks[0] = 5 * TICKS_PER_MINUTE
        await rotations.tick()
        self.assertEqual(len(self.sends), 1)
        self.assertEqual(
            (await rotations.call(rotations.store.original, run.id)).status, RunStatus.BLOCKED
        )

    async def test_single_publish_uses_shared_target_gate_and_exact_other_user_override(self):
        from custom_components.vestahome.domain.library import LibraryError
        from custom_components.vestahome.publication_scope import (
            PUBLICATION_SCOPE,
            PublicationScope,
        )
        from custom_components.vestahome.rotation_run_records import RotationConflict

        rotations = self.library.connected_rotations
        rotations.clock = lambda: self.now
        definition, alice, _ = await self.rotation()
        _, bob, _ = await self.rotation("bob")
        run = await rotations.start(alice, BOARD, definition, "Synthetic", str(uuid4()), live)

        async def send():
            await self.target.async_publish(LogicalMessage.blank(), admission=live)

        token = PUBLICATION_SCOPE.set(PublicationScope(bob, scheduled=True))
        try:
            with self.assertRaises(RotationConflict):
                await rotations.publish_single(self.target, send, admission=live)
        finally:
            PUBLICATION_SCOPE.reset(token)
        self.assertEqual(len(self.sends), 1)

        def refused():
            raise LibraryError("synthetic_admission_refusal")

        token = PUBLICATION_SCOPE.set(PublicationScope(alice, preflight=refused))
        try:
            with self.assertRaises(LibraryError):
                await rotations.publish_single(self.target, send, admission=live)
        finally:
            PUBLICATION_SCOPE.reset(token)
        self.assertEqual(
            (await rotations.call(rotations.store.original, run.id)).status, RunStatus.ACTIVE
        )

        token = PUBLICATION_SCOPE.set(PublicationScope(bob, expected_run=uuid4(), confirmed=True))
        try:
            with self.assertRaises(RotationConflict):
                await rotations.publish_single(self.target, send, admission=live)
        finally:
            PUBLICATION_SCOPE.reset(token)
        token = PUBLICATION_SCOPE.set(PublicationScope(bob, expected_run=run.id, confirmed=True))
        try:
            await rotations.publish_single(self.target, send, admission=live)
        finally:
            PUBLICATION_SCOPE.reset(token)
        self.assertEqual(len(self.sends), 2)
        self.assertEqual(
            (await rotations.call(rotations.store.original, run.id)).status, RunStatus.REPLACED
        )

    async def test_original_lookup_does_not_replay_with_a_later_server_clock(self):
        rotations = self.library.connected_rotations
        rotations.clock = lambda: self.now
        definition, access, _ = await self.rotation()
        identity = str(uuid4())
        original = await rotations.start(access, BOARD, definition, "Synthetic", identity, live)
        from datetime import timedelta

        self.now += timedelta(seconds=30)
        repeated = await rotations.start(access, BOARD, definition, "Synthetic", identity, live)
        self.assertEqual(repeated, original)
        self.assertEqual(len(self.sends), 1)

    async def test_shutdown_drains_real_host_claim_settlement_before_storage_close(self):
        rotations = self.library.connected_rotations
        rotations.clock = lambda: self.now
        definition, access, _ = await self.rotation()
        entered = asyncio.Event()

        async def hang():
            entered.set()
            await asyncio.Event().wait()

        self.before_send = hang
        identity = uuid4()
        task = asyncio.create_task(
            rotations.start(access, BOARD, definition, "Synthetic", str(identity), live)
        )
        await entered.wait()
        await self.library.async_stop(None)
        self.assertTrue(task.cancelled())
        self.assertEqual(self.library.service.state, "closed")
        self.assertIsNone(self.library.error)
        self.assertTrue(rotations.runtime.shutdown.done())

    async def test_slow_first_provider_does_not_serialize_other_target_startup(self):
        from types import SimpleNamespace

        from custom_components.vestahome.gateway_shared_settings import BoardBindings

        host = self.library.connected_rotations
        host.clock = lambda: self.now
        definition, access, _ = await self.rotation()
        second = str(uuid4())
        self.binding = BoardBindings(
            {BOARD: "synthetic", second: "second"}, frozenset({BOARD, second})
        )
        entered, release = asyncio.Event(), asyncio.Event()
        second_sends = []

        async def hold():
            entered.set()
            await release.wait()

        async def publish(message, *, admission, **options):
            admission()
            second_sends.append(message)

        target = SimpleNamespace(closed=False, async_publish=publish)
        host.resolve = lambda native: (
            self.target if native == "synthetic" else target if native == "second" else None
        )
        self.before_send = hold
        first = asyncio.create_task(
            host.start(access, BOARD, definition, "First", str(uuid4()), live)
        )
        try:
            await asyncio.wait_for(entered.wait(), 2)
            run = await asyncio.wait_for(
                host.start(access, second, definition, "Second", str(uuid4()), live), 2
            )
            self.assertEqual(run.last.outcome, SlotOutcome.PUBLISHED)
            self.assertEqual(len(second_sends), 1)
            self.assertFalse(first.done())
        finally:
            release.set()
            await first
