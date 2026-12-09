"""Actual HA owner/worker/authority composition with disposable stores and fake providers."""

import asyncio
import unittest
from dataclasses import replace
from functools import partial
from uuid import UUID, uuid4

from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage
from custom_components.vestahome.domain.rotation_execution import RunStatus, SlotOutcome
from custom_components.vestahome.domain.rotations import (
    TICKS_PER_MINUTE,
    BoardRotation,
    RotationEntry,
    RotationTransition,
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

    def note_rotation(self):
        from custom_components.vestahome.domain.rotation_sources import BLANK_SOURCE_ID
        from custom_components.vestahome.note_playground import NotePlayground

        class Store:
            payload = None

            async def async_load(self):
                return self.payload

            async def async_save(self, payload):
                self.payload = payload

        owner = self.library.note_playground = NotePlayground(Store())
        definition = BoardRotation(
            tuple(RotationEntry(uuid4(), BLANK_SOURCE_ID, NoteMessage.blank()) for _ in range(2))
        )
        return owner, definition

    async def test_note_rotates_on_the_same_clock_and_recovers_verified_original(self):
        from custom_components.vestahome.domain.assistant_playground import (
            VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
        )
        from custom_components.vestahome.domain.rotation_json import to_data

        owner, definition = self.note_rotation()
        wave = RotationTransition("column", step_interval_ms=45, step_size=4)
        definition = replace(
            definition,
            entries=(replace(definition.entries[0], transition=wave), definition.entries[1]),
        )
        rotations = self.library.connected_rotations
        ticks = [0]
        rotations.clock = lambda: self.now
        rotations.runtime.clock = lambda: ticks[0]
        collection = (await self.send("alice", "policy"))["collection"]
        operation = str(uuid4())
        prepared = await self.send(
            "alice",
            "rotation_publish_prepare",
            collection=collection,
            operation=operation,
            target=VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
            product="Note",
            name="Note rotation",
            definition=to_data(definition),
        )
        executed = await self.send(
            "alice",
            "rotation_publish_execute",
            collection=collection,
            operation=operation,
            permit=prepared["permit"],
            confirmed=False,
        )
        self.assertTrue(executed["first_acknowledged"])
        snapshot = await owner.snapshot()
        self.assertEqual(snapshot["revision"], 1)
        self.assertEqual(
            snapshot["rotation_transition"],
            {"strategy": "column", "step_interval_ms": 45, "step_size": 4},
        )
        paired = await self.send(
            "alice",
            "target_current",
            collection=collection,
            product="Note",
            target=snapshot["target_id"],
        )
        self.assertEqual(paired["rotation_transition"], snapshot["rotation_transition"])
        ticks[0] = 5 * TICKS_PER_MINUTE
        await rotations.tick()
        original = await self.send(
            "alice", "rotation_publish_original", collection=collection, operation=operation
        )
        self.assertEqual(original["acknowledged_slots"], 2)
        snapshot = await owner.snapshot()
        self.assertEqual(snapshot["revision"], 2)
        self.assertEqual(snapshot["rotation_transition"], {})
        history = await self.send(
            "controller", "rotation_history_mixed", collection=collection, product="Note"
        )
        (row,) = history["entries"]
        self.assertEqual(row["target_id"], VIRTUAL_NOTE_PLAYBACK_TARGET_ID)
        with self.assertRaises(LibraryError) as wrong_product:
            await self.send(
                "controller",
                "rotation_history_get",
                collection=collection,
                identity=row["identity"],
                revision=row["revision"],
                cursor=0,
            )
        self.assertEqual(wrong_product.exception.code, "stale_rotation_history")
        captured = await self.send(
            "controller",
            "rotation_history_get",
            collection=collection,
            identity=row["identity"],
            revision=row["revision"],
            cursor=0,
            product="Note",
        )
        self.assertEqual(captured["record"]["target"], row["target_id"])
        self.assertEqual(captured["definition"]["product"], "Note")
        self.assertEqual([slot["slot"] for slot in captured["slots"]], [0, 1])
        self.assertEqual(
            [entry["message"] for entry in captured["definition"]["entries"]],
            [NoteMessage.blank().to_data()] * 2,
        )
        await self.verify_paired_note_rotation_history(collection, operation, original["revision"])
        await owner.set_preferences(2, visible=False)
        await owner.set_preferences(3, visible=True)
        ticks[0] = 10 * TICKS_PER_MINUTE
        await rotations.tick()
        self.assertEqual((await owner.snapshot())["revision"], 4)
        self.assertFalse(self.sends)

    async def verify_paired_note_rotation_history(self, collection, operation, revision):
        from custom_components.vestahome.history_repository import HistoryRepository
        from tests.note_history_fixture import prepare_offline_candidate

        def prepare():
            history = HistoryRepository(self.directory / "note-rotation-history.sqlite3")
            history.create()
            prepare_offline_candidate(history)
            self.library.service._history = history

        await self.worker(prepare)
        note = await self.send("alice", "history_list", collection=collection, product="Note")
        (rotation,) = note["entries"]
        self.assertEqual(
            (rotation["kind"], rotation["id"], rotation["rotation_revision"]),
            ("rotation", operation, revision),
        )
        point = await self.send(
            "alice",
            "rotation_history_get",
            collection=collection,
            identity=operation,
            revision=revision,
            cursor=0,
            product="Note",
        )
        self.assertEqual(point["record"]["target"], rotation["target"])
        self.assertNotIn("definition", rotation)
        self.assertEqual(
            (await self.send("alice", "history_list", collection=collection))["entries"], []
        )

    async def test_note_scheduled_rotation_uses_the_shared_claim_and_target(self):
        from datetime import timedelta

        from custom_components.vestahome.domain.assistant_playground import (
            VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
        )
        from custom_components.vestahome.domain.publication_content import encode
        from tests.test_scheduling import definition, request

        owner, rotation = self.note_rotation()
        self.library.connected_rotations.clock = lambda: self.now
        snapshot = await self.worker(self.store.snapshot)
        fields = definition(target=VIRTUAL_NOTE_PLAYBACK_TARGET_ID) | {"message": encode(rotation)}
        change = request(snapshot, id=str(uuid4()), definition=fields)
        result = await self.send(
            "alice", "schedule_rotation_change", change=change, private=True, confirmed=False
        )
        self.assertEqual(result["entries"][0]["id"], change["id"])
        await self.library.scheduler.tick()
        self.now += timedelta(minutes=1)
        await self.library.scheduler.tick()
        self.assertEqual((await owner.snapshot())["revision"], 1)
        await self.library.scheduler.tick()
        self.assertEqual((await owner.snapshot())["revision"], 1)
        self.assertFalse(self.sends)
        args = dict(store_id=change["store_id"], operation=change["request_id"])
        original = await self.send("alice", "schedule_original", **args)
        self.assertEqual(original["outcome"], "committed")
        self.assertEqual((await owner.snapshot())["revision"], 1)

    async def test_note_scheduled_rotation_resume_requires_visible_target(self):
        from custom_components.vestahome.domain.assistant_playground import (
            VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
        )
        from custom_components.vestahome.domain.publication_content import encode
        from custom_components.vestahome.domain.scheduling import ScheduleError
        from tests.test_scheduling import definition, request

        owner, rotation = self.note_rotation()
        snapshot = await self.worker(self.store.snapshot)
        fields = definition(target=VIRTUAL_NOTE_PLAYBACK_TARGET_ID, repeat="daily") | {
            "message": encode(rotation)
        }
        identity = str(uuid4())
        change = request(snapshot, id=identity, definition=fields)
        await self.send(
            "alice", "schedule_rotation_change", change=change, private=True, confirmed=False
        )
        await self.library.scheduler.pause_for_visibility({VIRTUAL_NOTE_PLAYBACK_TARGET_ID})
        state = await self.worker(self.store.snapshot)
        resume = request(state, "resume", id=identity, revision=state["entries"][0]["revision"])
        await owner.set_preferences(0, visible=False)
        hidden = await self.send("alice", "schedules")
        self.assertFalse(hidden["note_rotation_available"])
        with self.assertRaisesRegex(ScheduleError, "target_unavailable"):
            await self.send(
                "alice", "schedule_change", change=resume, private=False, confirmed=False
            )
        await owner.set_preferences(1, visible=True)
        shown = await self.send("alice", "schedules")
        self.assertTrue(shown["note_rotation_available"])
        self.assertEqual(hidden["generation"], shown["generation"])
        await self.send("alice", "schedule_change", change=resume, private=False, confirmed=False)
        self.assertEqual((await self.worker(self.store.snapshot))["entries"][0]["state"], "active")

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
