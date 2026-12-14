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
        from unittest.mock import patch

        from custom_components.vestahome.history_installation import HistoryInstallation

        history = self.library.service._history = HistoryInstallation(
            self.directory / "history.sqlite3"
        )
        await self.worker(history.initialize)
        records = await self.worker(lambda: history.repository)
        rotations = self.library.connected_rotations
        ticks = [0]
        rotations.clock = lambda: self.now
        rotations.runtime.clock = lambda: ticks[0]
        definition, access, _ = await self.rotation(private=True)
        with patch.object(records, "_after_commit", side_effect=OSError("lost worker reply")):
            run = await rotations.start(access, BOARD, definition, "Synthetic", str(uuid4()), live)
        self.assertEqual(run.last.outcome, SlotOutcome.PUBLISHED)
        self.assertEqual(len(self.sends), 1)
        ticks[0] = 5 * TICKS_PER_MINUTE
        await self.library.scheduler.tick()
        self.assertEqual(len(self.sends), 2)
        current = await rotations.call(rotations.store.original, run.id)
        self.assertEqual([slot.slot for slot in current.slots], [0, 1])

    async def test_virtual_flagship_recovers_atomic_current_slot_and_activity(self):
        from types import SimpleNamespace
        from unittest.mock import patch

        from custom_components.vestahome.domain.assistant_playground import (
            assistant_playground_identity,
        )
        from custom_components.vestahome.domain.rotation_execution import RunError
        from custom_components.vestahome.history_installation import HistoryInstallation
        from custom_components.vestahome.playground_presentation import AssistantPlaygroundTarget
        from custom_components.vestahome.publication_activity import PublicationActivity
        from tests.test_connected_playground_publication import playground_type

        history = HistoryInstallation(self.directory / "history.sqlite3")
        service = self.library.service
        service._history = history
        await self.worker(history.initialize)
        records = await self.worker(lambda: history.repository)
        target = playground_type()(self.library, target_id="virtual", name=lambda: "Playground")
        await target.async_start()
        self.addAsyncCleanup(target.async_shutdown)
        coordinator = self.library.shared_settings.host.store.context[0]
        descriptor = AssistantPlaygroundTarget(
            assistant_playground_identity(coordinator), "virtual", "Heart"
        )
        self.library.assistant_playground = lambda: descriptor
        rotations = self.library.connected_rotations
        rotations.resolve = lambda native: target if native == "virtual" else None
        ticks = [0]
        rotations.runtime.clock = lambda: ticks[0]

        def activity(identity, *, note, source):
            return PublicationActivity(str(uuid4()), identity, note, source, "2026-10-19T12:00:00Z")

        service.publication_activity = SimpleNamespace(capture=activity)
        self.addCleanup(delattr, service, "publication_activity")
        definition, access, _ = await self.rotation()
        operation = str(uuid4())
        with patch.object(records, "_after_commit", side_effect=OSError("lost worker reply")):
            first = await rotations.start(
                access, descriptor.identity, definition, "Virtual Rotation", operation, live
            )
        self.assertEqual(first.last.outcome, SlotOutcome.PUBLISHED)
        self.assertEqual((await service.async_get_playground()).revision, 1)
        self.assertEqual(target._snapshot.revision, 1)

        def events(connection, _state):
            return connection.execute(
                "SELECT entry_id,note,source FROM publication_activity ORDER BY sequence"
            ).fetchall()

        reopened = HistoryInstallation(records._path)
        await self.worker(reopened.validate_startup)
        self.assertEqual(
            await self.worker(lambda: reopened.repository._run(events)),
            [("virtual", 0, "rotation")],
        )
        ticks[0] = 5 * TICKS_PER_MINUTE
        await rotations.tick()
        self.assertEqual((await service.async_get_playground()).revision, 2)

        ticks[0] = 10 * TICKS_PER_MINUTE
        with (
            patch.object(records, "_before_commit", side_effect=OSError("rollback")),
            self.assertRaises(RunError),
        ):
            await rotations.tick()
        original = await rotations.call(rotations.store.original, first.id)
        self.assertEqual(
            [slot.outcome for slot in original.slots],
            [SlotOutcome.PUBLISHED, SlotOutcome.PUBLISHED, SlotOutcome.UNCERTAIN],
        )
        self.assertEqual((await service.async_get_playground()).revision, 2)
        self.assertEqual(
            await self.worker(lambda: reopened.repository._run(events)),
            [("virtual", 0, "rotation")] * 2,
        )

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
        from types import SimpleNamespace
        from unittest.mock import patch

        from custom_components.vestahome.domain.assistant_playground import (
            VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
        )
        from custom_components.vestahome.domain.rotation_json import to_data
        from custom_components.vestahome.history_installation import HistoryInstallation
        from custom_components.vestahome.note_history_store import NoteHistoryStore
        from custom_components.vestahome.publish_action_dispatch import ROTATION_ACTION_METADATA

        owner, definition = self.note_rotation()
        installation = self.library.service._history = HistoryInstallation(
            self.directory / "history.sqlite3"
        )
        await self.worker(installation.initialize)
        history = await self.worker(lambda: installation.repository)
        owner._store = NoteHistoryStore(history, self.store, execute=self.worker)
        await self.worker(owner._store.initialize_note_target)
        slots = []
        events = []

        def record_activity(kind, **_):
            if kind == "rotation_member":
                events.append(kind)

        owner._activity = record_activity
        owner._action_provider = lambda: SimpleNamespace(
            capture=lambda *_args, **_kwargs: ROTATION_ACTION_METADATA.get(),
            acknowledged=slots.append,
        )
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

        def checked_settlement(connection):
            self.assertFalse(slots)
            self.assertFalse(events)
            self.assertEqual(
                connection.execute(
                    "SELECT revision FROM board_settings.target_preferences "
                    "WHERE target_id='vestahome-virtual-note'"
                ).fetchone(),
                (1,),
            )
            row = connection.execute(
                "SELECT json_extract(record,'$.slots[0].outcome') "
                "FROM publication_rotation.rotation_runs WHERE id=?",
                (operation,),
            ).fetchone()
            self.assertEqual(row, ("published",))

        failures = []
        publish = rotations.runtime.publish

        async def recorded_publish(*args):
            try:
                return await publish(*args)
            except Exception as error:
                failures.append(error)
                raise

        with (
            patch.object(history, "_before_commit", checked_settlement),
            patch.object(rotations.runtime, "publish", recorded_publish),
        ):
            executed = await self.send(
                "alice",
                "rotation_publish_execute",
                collection=collection,
                operation=operation,
                permit=prepared["permit"],
                confirmed=False,
            )
        self.assertTrue(executed["first_acknowledged"], failures)
        self.assertEqual(len(events), 1)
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
            target=VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
        )
        self.assertEqual(paired["note"]["rotation_transition"], snapshot["rotation_transition"])
        ticks[0] = 5 * TICKS_PER_MINUTE
        await rotations.tick()
        original = await self.send(
            "alice", "rotation_publish_original", collection=collection, operation=operation
        )
        self.assertEqual(original["acknowledged_slots"], 2)
        self.assertEqual(len(events), 2)
        self.assertEqual(
            slots,
            [(operation, str(entry.id), index) for index, entry in enumerate(definition.entries)],
        )
        snapshot = await owner.snapshot()
        self.assertEqual(snapshot["revision"], 2)
        self.assertEqual(snapshot["rotation_transition"], {})
        _, board_history = await self.worker(history.list_metadata)
        self.assertFalse(board_history)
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

        def prepare():
            history = HistoryRepository(self.directory / "note-rotation-history.sqlite3")
            history.create()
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
        from unittest.mock import patch

        from custom_components.vestahome.domain.assistant_playground import (
            VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
        )
        from custom_components.vestahome.domain.publication_content import encode
        from custom_components.vestahome.history_installation import HistoryInstallation
        from custom_components.vestahome.note_history_store import NoteHistoryStore
        from tests.test_scheduling import definition, request

        owner, rotation = self.note_rotation()
        installation = self.library.service._history = HistoryInstallation(
            self.directory / "history.sqlite3"
        )
        await self.worker(installation.initialize)
        history = await self.worker(lambda: installation.repository)
        owner._store = NoteHistoryStore(history, self.store, execute=self.worker)
        await self.worker(owner._store.initialize_note_target)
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

        def check_atomic_parent(connection):
            self.assertIsNone(
                connection.execute(
                    "SELECT occurrence_state FROM note_ledger.schedule_occurrences WHERE id=?",
                    (change["id"],),
                ).fetchone()
            )
            slots = connection.execute(
                "SELECT json_extract(record,'$.slots[0].outcome') "
                "FROM publication_rotation.rotation_runs"
            ).fetchall()
            self.assertEqual(slots, [("published",)])

        with patch.object(history, "_before_commit", side_effect=check_atomic_parent) as commit:
            await self.library.scheduler.tick()
        commit.assert_called_once()
        self.assertEqual((await owner.snapshot())["revision"], 1)
        await self.library.scheduler.tick()
        self.assertEqual((await owner.snapshot())["revision"], 1)
        self.assertFalse(self.sends)
        args = dict(store_id=change["store_id"], operation=change["request_id"])
        original = await self.send("alice", "schedule_original", **args)
        self.assertEqual(original["outcome"], "committed")
        self.assertEqual((await owner.snapshot())["revision"], 1)

    async def test_running_note_rotation_settles_after_due_board_without_replay(self):
        from datetime import UTC, datetime, timedelta

        from custom_components.vestahome.domain.assistant_playground import (
            VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
        )
        from custom_components.vestahome.history_installation import HistoryInstallation
        from custom_components.vestahome.note_history_store import NoteHistoryStore
        from custom_components.vestahome.note_playground import NotePlayground
        from tests.test_note_playground import frame_with

        owner, rotation = self.note_rotation()
        path = self.directory / "history.sqlite3"
        installation = self.library.service._history = HistoryInstallation(path)
        await self.worker(installation.initialize)
        history = await self.worker(lambda: installation.repository)
        owner._store = NoteHistoryStore(history, self.store, execute=self.worker)
        await self.worker(owner._store.initialize_note_target)
        scheduler = self.library.scheduler
        scheduler.virtual_note_host = self.library
        self.now = (datetime.now(UTC) + timedelta(days=1)).replace(
            hour=12, minute=0, second=0, microsecond=0
        )
        events = []

        def activity(kind, **_):
            events.append(kind)

        owner._activity = activity
        target = VIRTUAL_NOTE_PLAYBACK_TARGET_ID
        due = self.now + timedelta(minutes=5)
        frame = frame_with("A")
        queued = await self.send(
            "alice",
            "schedule_change",
            product="Note",
            change=dict(
                op="create",
                store_id=target,
                generation=str((await owner.schedules())["revision"]),
                request_id=str(uuid4()),
                id=str(uuid4()),
                definition=dict(
                    target_id=target,
                    local=due.strftime("%Y-%m-%dT%H:%M"),
                    repeat="once",
                    message=frame.to_data(),
                    options={},
                ),
            ),
            private=False,
            confirmed=False,
        )
        self.assertEqual(len(queued["entries"]), 1)
        rotations = self.library.connected_rotations
        ticks = [0]
        rotations.clock = lambda: self.now
        rotations.runtime.clock = lambda: ticks[0]
        access = await self.worker(
            partial(self.library.connected_library.authority.capture, self.actors["alice"])
        )
        run = await rotations.start(access, target, rotation, "Note rotation", str(uuid4()), live)
        self.assertEqual(run.last.outcome, SlotOutcome.PUBLISHED)
        await scheduler.tick()
        _, before_due_revision = await owner.read()

        self.now = due
        ticks[0] = 5 * TICKS_PER_MINUTE
        await scheduler.tick()
        expected = ["rotation_started", "rotation_member", "published", "rotation_member"]
        self.assertEqual(events, expected)
        final_frame = (NoteMessage.blank(), before_due_revision + 2)
        self.assertEqual(await owner.read(), final_frame)
        self.assertEqual((await owner.schedules())["entries"], [])
        state, (board,) = await self.worker(history.list_metadata)
        captured = await self.worker(partial(history.get, board.identity, state.revision))
        self.assertEqual(captured.message, frame)
        reopened = self.library.service._history = HistoryInstallation(path)
        await self.worker(reopened.validate_startup)
        history = await self.worker(lambda: reopened.repository)
        owner = self.library.note_playground = NotePlayground(
            NoteHistoryStore(history, self.store, execute=self.worker), activity=activity
        )
        await scheduler.tick()
        self.assertEqual(await owner.read(), final_frame)
        self.assertEqual(
            [event for event in events if event in ("published", "rotation_member")],
            ["rotation_member", "published", "rotation_member"],
        )
        reopened_state, reopened_records = await self.worker(history.list_metadata)
        self.assertEqual(
            (reopened_state.revision, tuple(reopened_records)), (state.revision, (board,))
        )
        original = await rotations.call(rotations.store.original, run.id)
        self.assertEqual(
            [slot.slot for slot in original.slots if slot.outcome == SlotOutcome.PUBLISHED], [0, 1]
        )
        self.assertFalse(self.sends)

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
