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
from tests import role_fixture
from tests import test_connected_scheduling as fixture
from tests.rotation_evidence import recent_runs
from tests.test_connected_library import ConnectedLibraryFixture, live
from tests.test_gateway_guarded_ledger import PollingWorkerLoop
from tests.test_shared_settings import BOARD


class ConnectedRotationTests(
    ConnectedLibraryFixture, fixture.NativeDeviceFixture, unittest.IsolatedAsyncioTestCase
):
    loop_factory = PollingWorkerLoop
    worker = fixture.ConnectedScheduleTests.worker
    asyncSetUp = fixture.ConnectedScheduleTests.asyncSetUp
    send = fixture.ConnectedScheduleTests.send
    add_second_target = fixture.ConnectedScheduleTests.add_second_target
    update_targets = fixture.ConnectedScheduleTests.update_targets

    async def verify_virtual_tick(self, rotations, history):
        """Replay only the exact settlement inside SQLite, never the delivery."""
        from unittest.mock import patch

        from custom_components.vestahome.domain.history import HistoryError
        from custom_components.vestahome.history_publication import settle_publication
        from custom_components.vestahome.rotation_settlement import RotationPublicationCommit

        claims = []
        settle = RotationPublicationCommit.settle

        def observe(claim, connection):
            claims.append(claim)
            return settle(claim, connection)

        with patch.object(RotationPublicationCommit, "settle", observe):
            await rotations.tick()
        (claim,) = claims

        def retry_settlement():
            def revision():
                return history._run(lambda _connection, state: state.revision)

            before = revision()
            with self.assertRaisesRegex(HistoryError, "stale_history_publication"):
                settle_publication(history, lambda _connection, _state: None, rotation=claim)
            self.assertEqual(revision(), before)

        await self.worker(retry_settlement)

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

        history = self.library.service._history = self.store.history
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

    async def test_shutdown_retains_acknowledged_child_until_slot_and_feed_commit(self):
        await self.verify_shutdown_ack(elapsed=False)

    async def test_shutdown_retains_acknowledged_timer_slot_without_reporting_stop_failure(self):
        await self.verify_shutdown_ack(elapsed=True)

    async def verify_shutdown_ack(self, *, elapsed):
        from types import SimpleNamespace
        from unittest.mock import patch

        from custom_components.vestahome.history_installation import HistoryInstallation
        from custom_components.vestahome.publication_activity import PublicationActivity
        from custom_components.vestahome.publication_author import computer_actor

        service = self.library.service
        service._history = self.store.history
        rotations = self.library.connected_rotations
        rotations.clock = lambda: self.now
        ticks = [0]
        rotations.runtime.clock = lambda: ticks[0]
        definition, access, _ = await self.rotation()
        entered, release = asyncio.Event(), asyncio.Event()
        commit = rotations.runtime._commit_delivery

        def activity(identity, *, note, source):
            return PublicationActivity(str(uuid4()), identity, note, source, self.now.isoformat())

        async def hold(claim, delivery):
            entered.set()
            await release.wait()
            return await commit(claim, delivery)

        service.publication_activity = SimpleNamespace(capture=activity, begin_close=lambda: None)
        operation = str(uuid4())
        expected = 2 if elapsed else 1
        start_run = partial(
            rotations.start, access, BOARD, definition, "Synthetic", operation, live
        )
        if elapsed:
            await start_run()
            ticks[0] = 5 * TICKS_PER_MINUTE
        with patch.object(rotations.runtime, "_commit_delivery", hold):
            start = asyncio.create_task(self.library.scheduler.tick() if elapsed else start_run())
            try:
                await asyncio.wait_for(entered.wait(), 5)
                stopping = asyncio.create_task(self.library.async_stop(None))
                async with asyncio.timeout(5):
                    while service.state != "closing":
                        await asyncio.sleep(0.001)
                self.assertFalse(stopping.done())
            finally:
                release.set()
                await asyncio.gather(start, return_exceptions=True)
            await asyncio.wait_for(stopping, 5)
        self.assertEqual(service.state, "closed")
        self.assertIsNone(self.library.error)

        def verify(connection, _state):
            self.assertEqual(
                connection.execute("SELECT id,publisher FROM rotation_runs").fetchall(),
                [(operation, computer_actor("alice"))],
            )
            self.assertEqual(
                connection.execute(
                    "SELECT run_id,slot,outcome FROM rotation_run_slots ORDER BY slot"
                ).fetchall(),
                [(operation, index, "published") for index in range(expected)],
            )
            self.assertEqual(
                connection.execute(
                    "SELECT run FROM rotation_delivery_feed WHERE first=1"
                ).fetchall(),
                [(operation,)],
            )
            self.assertEqual(
                connection.execute("SELECT source FROM publication_activity").fetchall(),
                [("rotation",)] * expected,
            )

        reopened = HistoryInstallation(self.store.path)
        await self.worker(reopened.validate_startup)
        await self.worker(lambda: reopened.repository._run(verify))
        self.assertEqual(len(self.sends), expected)

    async def linked_flagship(self):
        from types import SimpleNamespace

        from custom_components.vestahome.domain.assistant_playground import (
            assistant_playground_identity,
        )
        from custom_components.vestahome.playground_presentation import AssistantPlaygroundTarget
        from custom_components.vestahome.publication_activity import PublicationActivity
        from tests.test_connected_playground_publication import playground_type

        history = self.store.history
        service = self.library.service
        service._history = history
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
            return PublicationActivity(str(uuid4()), identity, note, source, self.now.isoformat())

        service.publication_activity = SimpleNamespace(capture=activity)
        self.addCleanup(delattr, service, "publication_activity")
        self.library.connected_library.publications.resolve = rotations.resolve
        return rotations, records, service, target, descriptor, ticks

    async def test_manual_flagship_replacement_commits_with_current_and_original(self):
        import json
        from unittest.mock import patch

        from custom_components.vestahome.history_installation import HistoryInstallation

        rotations, records, service, target, descriptor, _ = await self.linked_flagship()
        definition, access, _ = await self.rotation()
        run = await rotations.start(
            access, descriptor.identity, definition, "Virtual Rotation", str(uuid4()), live
        )
        before = await service.async_get_playground()
        collection = (await self.send("alice", "policy"))["collection"]

        async def prepare():
            return await self.send(
                "alice",
                "publish_prepare",
                collection=collection,
                operation=str(uuid4()),
                target=descriptor.identity,
                message=json.loads(LogicalMessage(tuple(("A",) * 22 for _ in range(6))).to_json()),
                options={},
            )

        async def execute(review):
            return await self.send(
                "alice",
                "publish_execute",
                collection=collection,
                operation=review["operation"],
                permit=review["permit"],
                confirmed=False,
            )

        def veto(connection):
            if connection.execute("SELECT 1 FROM entries").fetchone():
                raise OSError("rollback")

        failed = await prepare()
        with patch.object(records, "_before_commit", side_effect=veto):
            self.assertEqual((await execute(failed))["state"], "uncertain")
        self.assertEqual(await service.async_get_playground(), before)
        self.assertEqual(
            (await rotations.call(rotations.store.original, run.id)).status, RunStatus.ACTIVE
        )
        self.assertIn(run.target, rotations.runtime.clocks)
        self.assertEqual(len((await service.async_history_metadata())[1]), 0)

        success = await prepare()
        publish = target._history.async_virtual

        async def lose_reply(*args, **kwargs):
            with patch.object(records, "_after_commit", side_effect=OSError("lost worker reply")):
                return await publish(*args, **kwargs)

        with patch.object(target._history, "async_virtual", side_effect=lose_reply):
            self.assertEqual((await execute(success))["state"], "uncertain")
        self.assertNotIn(run.target, rotations.runtime.clocks)
        self.assertEqual(
            (await rotations.call(rotations.store.original, run.id)).status, RunStatus.REPLACED
        )
        reopened = service._history = HistoryInstallation(records._path)
        await self.worker(reopened.validate_startup)
        publications = self.library.connected_library.publications
        self.library.connected_library.publications = type(publications)(
            self.library.connected_library, publications.resolve
        )
        original = await self.send(
            "alice",
            "publish_original",
            collection=collection,
            operation=success["operation"],
            permit=success["permit"],
        )
        self.assertEqual(original["state"], "published")
        self.assertEqual((await service.async_get_playground()).revision, before.revision + 1)
        self.assertEqual(len((await service.async_history_metadata())[1]), 1)

        def events(connection, _state):
            return connection.execute(
                "SELECT entry_id,note,source FROM publication_activity ORDER BY sequence"
            ).fetchall()

        self.assertEqual(
            await self.worker(lambda: reopened.repository._run(events)),
            [("virtual", 0, "rotation"), ("virtual", 0, None)],
        )

    async def test_cancelled_flagship_holds_predecessor_gate_until_sql_reply(self):
        from unittest.mock import patch

        rotations, _, service, target, descriptor, _ = await self.linked_flagship()
        definition, _, _ = await self.rotation()
        access = await self.worker(
            partial(self.library.connected_library.authority.capture, self.actors["controller"])
        )
        run = await rotations.start(
            access, descriptor.identity, definition, "Virtual Rotation", str(uuid4()), live
        )
        started, release = asyncio.Event(), asyncio.Event()
        save = target._history.async_virtual

        async def held(*args, **kwargs):
            started.set()
            await release.wait()
            return await save(*args, **kwargs)

        with patch.object(target._history, "async_virtual", side_effect=held):
            pending = asyncio.create_task(target.async_publish(LogicalMessage.blank()))
            try:
                await asyncio.wait_for(started.wait(), 5)
                for _ in range(2):
                    pending.cancel()
                    await asyncio.sleep(0)
                    self.assertFalse(pending.done())
                    self.assertIn(run.target, rotations.runtime.targets)
            finally:
                release.set()
                with self.assertRaises(asyncio.CancelledError):
                    await pending
        self.assertNotIn(run.target, rotations.runtime.clocks)
        self.assertEqual(
            (await rotations.call(rotations.store.original, run.id)).status, RunStatus.REPLACED
        )
        self.assertEqual((await service.async_get_playground()).revision, 2)
        self.assertEqual(len((await service.async_history_metadata())[1]), 1)

    async def test_virtual_flagship_recovers_atomic_current_slot_and_activity(self):
        from unittest.mock import patch

        from custom_components.vestahome.domain.rotation_execution import RunError
        from custom_components.vestahome.history_installation import HistoryInstallation

        rotations, records, service, target, descriptor, ticks = await self.linked_flagship()
        definition, access, _ = await self.rotation()
        operation = str(uuid4())
        with (
            patch("custom_components.vestahome.publication_originals.MAXIMUM_ORIGINALS", 1),
            patch.object(records, "_after_commit", side_effect=OSError("lost worker reply")),
        ):
            first = await rotations.start(
                access, descriptor.identity, definition, "Virtual Rotation", operation, live
            )
        self.assertEqual(first.last.outcome, SlotOutcome.PUBLISHED)
        self.assertEqual((await service.async_get_playground()).revision, 1)
        self.assertEqual(target._snapshot.revision, 1)

        def events(connection, _state):
            self.assertEqual(
                connection.execute("SELECT count(*) FROM publication_originals").fetchone(), (0,)
            )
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
        await self.verify_virtual_tick(rotations, records)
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
        from tests.test_note_playground import MemoryStore

        owner = self.library.note_playground = NotePlayground(MemoryStore())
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
        installation = self.library.service._history = HistoryInstallation(self.store.path)
        await self.worker(installation.validate_startup)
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
                connection.execute("SELECT count(*) FROM publication_originals").fetchone(), (0,)
            )
            self.assertEqual(
                connection.execute(
                    "SELECT revision FROM main.target_preferences "
                    "WHERE target_id='vestahome-virtual-note'"
                ).fetchone(),
                (1,),
            )
            row = connection.execute(
                "SELECT outcome FROM main.rotation_run_slots WHERE run_id=? AND slot=0",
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
        await self.check_publication_readback("alice", executed, rotation=True)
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
        with patch("custom_components.vestahome.publication_originals.MAXIMUM_ORIGINALS", 1):
            await self.verify_virtual_tick(rotations, history)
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
        reopened = HistoryInstallation(history._path)
        await self.worker(reopened.validate_startup)

        def originals(connection, _state):
            return connection.execute("SELECT count(*) FROM publication_originals").fetchone()

        self.assertEqual(await self.worker(lambda: reopened.repository._run(originals)), (0,))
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
        note = await self.send("alice", "history_list", collection=collection)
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
        self.assertEqual(rotation["product"], "Note")

    async def test_note_rotation_skip_follows_each_committed_occurrence_on_its_device(self):
        from datetime import UTC, datetime, timedelta
        from unittest.mock import patch

        from custom_components.vestahome import activity
        from custom_components.vestahome.domain.assistant_playground import (
            VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
        )
        from custom_components.vestahome.domain.publication_content import encode
        from custom_components.vestahome.history_installation import HistoryInstallation
        from custom_components.vestahome.note_history_store import NoteHistoryStore
        from custom_components.vestahome.schedule_store import ScheduleStore
        from tests.test_note_playground import frame_with
        from tests.test_scheduling import definition, request

        owner, rotation = self.note_rotation()
        events = await self.schedule_events(owner, note=True)
        installation = self.library.service._history = HistoryInstallation(self.store.path)
        await self.worker(installation.validate_startup)
        history = await self.worker(lambda: installation.repository)
        owner._store = NoteHistoryStore(history, self.store, execute=self.worker)
        await self.worker(owner._store.initialize_note_target)
        scheduler = self.library.scheduler
        scheduler.owner = self.library
        self.library.connected_rotations.clock = lambda: self.now
        self.now = (datetime.now(UTC) + timedelta(days=1)).replace(
            hour=12, minute=0, second=0, microsecond=0
        )
        due = self.now + timedelta(minutes=1)
        collision = due + timedelta(days=1)
        target = VIRTUAL_NOTE_PLAYBACK_TARGET_ID
        fields = definition(due.strftime("%Y-%m-%dT%H:%M"), "daily", target)
        change = request(
            await self.worker(self.store.snapshot),
            id=str(uuid4()),
            definition=fields | {"message": encode(rotation)},
        )
        await self.send(
            "alice", "schedule_rotation_change", change=change, private=False, confirmed=False
        )
        frame = frame_with("B")
        await self.send(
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
                    local=collision.strftime("%Y-%m-%dT%H:%M"),
                    repeat="once",
                    message=frame.to_data(),
                    options={},
                ),
            ),
            private=False,
            confirmed=False,
        )
        self.now = due + timedelta(minutes=2)
        await scheduler.tick()
        before = await self.worker(self.store.snapshot)
        self.assertCountEqual([row["reason"] for row in before["entries"]], ["late", ""])
        self.assertEqual(events.triggers, [events.identity])
        self.assertEqual(events.records, [(events.device, "late")])

        self.now = collision
        with patch.object(history, "_before_commit", side_effect=OSError("rollback")) as fault:
            await scheduler.tick()
        fault.assert_called_once()
        self.assertEqual(await self.worker(self.store.snapshot), before)
        self.assertEqual(events.triggers, [events.identity])
        self.assertEqual((await owner.read())[0], NoteMessage.blank())
        await scheduler.tick()
        self.assertEqual((await owner.read())[0], frame)
        after = await self.worker(self.store.snapshot)
        self.assertCountEqual(
            [row["reason"] for row in after["entries"]], ["late", "schedule_conflict", ""]
        )
        self.assertEqual(after["note_entries"], [])
        self.assertEqual(events.triggers, [events.identity] * 2)
        self.assertEqual(
            events.records, [(events.device, "late"), (events.device, "schedule_conflict")]
        )

        reopened = self.library.service._schedules = ScheduleStore(self.store.path)
        owner._store = NoteHistoryStore(history, reopened, execute=self.worker)
        current = await owner.read()
        state, records = await self.worker(history.list_metadata)
        self.assertEqual(len(records), 1)
        await scheduler.tick()
        await self.send(
            "alice",
            "schedule_original",
            store_id=change["store_id"],
            operation=change["request_id"],
        )
        self.assertEqual(await self.worker(reopened.snapshot), after)
        self.assertEqual(events.triggers, [events.identity] * 2)
        events.entry.options[activity.NOTE_OPTION]["schedule"] = False
        self.now += timedelta(days=1, minutes=2)
        await scheduler.tick()
        await scheduler.tick()
        self.assertEqual(events.triggers, [events.identity] * 3)
        self.assertEqual(len(events.records), 2)
        self.assertEqual(await owner.read(), current)
        self.assertEqual(await self.worker(history.list_metadata), (state, records))
        self.assertEqual(self.sends, [])

    async def test_note_scheduled_rotation_uses_the_shared_claim_and_target(self):
        from datetime import timedelta
        from unittest.mock import patch

        from custom_components.vestahome.domain.assistant_playground import (
            VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
        )
        from custom_components.vestahome.domain.publication_content import encode
        from custom_components.vestahome.history_installation import HistoryInstallation
        from custom_components.vestahome.note_history_store import NoteHistoryStore
        from custom_components.vestahome.refresh_changes import changed
        from tests.test_scheduling import definition, request

        owner, rotation = self.note_rotation()
        installation = self.library.service._history = HistoryInstallation(self.store.path)
        await self.worker(installation.validate_startup)
        history = await self.worker(lambda: installation.repository)
        owner._store = NoteHistoryStore(history, self.store, execute=self.worker)
        await self.worker(owner._store.initialize_note_target)
        self.library.connected_rotations.clock = lambda: self.now
        snapshot = await self.worker(self.store.snapshot)
        fields = definition(target=VIRTUAL_NOTE_PLAYBACK_TARGET_ID) | {"message": encode(rotation)}
        change = request(snapshot, id=str(uuid4()), definition=fields)
        result = await self.send(
            "alice", "schedule_rotation_change", change=change, private=False, confirmed=False
        )
        self.assertEqual(result["entries"][0]["id"], change["id"])
        self.assertFalse(result["entries"][0]["private"])
        self.assertFalse((await self.send("admin", "schedules"))["entries"][0]["redacted"])
        await self.library.scheduler.tick()
        self.now += timedelta(minutes=1)

        def check_atomic_parent(connection):
            self.assertIsNone(
                connection.execute(
                    "SELECT occurrence_state FROM schedule_occurrences WHERE id=?",
                    (change["id"],),
                ).fetchone()
            )
            slots = connection.execute(
                "SELECT outcome FROM main.rotation_run_slots WHERE slot=0"
            ).fetchall()
            self.assertEqual(slots, [("published",)])

        with (
            patch.object(history, "_before_commit", side_effect=check_atomic_parent) as commit,
            patch.object(history, "_after_commit", side_effect=OSError("lost reply")),
            patch("custom_components.vestahome.refresh_changes.changed", wraps=changed) as refresh,
        ):
            await self.library.scheduler.tick()
            await self.library.scheduler.tick()
        commit.assert_called_once()
        history_updates = [
            call.args[1:] for call in refresh.call_args_list if call.args[0] is history
        ]
        self.assertEqual(sum(scopes.count("schedules") for scopes in history_updates), 1)
        self.assertEqual((await owner.snapshot())["revision"], 1)
        await self.library.scheduler.tick()
        self.assertEqual((await owner.snapshot())["revision"], 1)
        self.assertFalse(self.sends)
        args = dict(store_id=change["store_id"], operation=change["request_id"])
        original = await self.send("alice", "schedule_original", **args)
        self.assertEqual(original["outcome"], "committed")
        self.assertEqual((await owner.snapshot())["revision"], 1)

    async def test_running_note_rotation_settles_after_due_board_without_replay(self):
        await self._due_note_board_against_running_rotation("alice")

    async def test_foreign_due_note_board_is_missed_without_writing_current(self):
        await self._due_note_board_against_running_rotation("bob")

    async def test_due_note_board_uses_the_linked_creators_current_group(self):
        await self._due_note_board_against_running_rotation("alice", linked=True)

    async def _due_note_board_against_running_rotation(self, schedule_actor, *, linked=False):
        from datetime import UTC, datetime, timedelta

        from custom_components.vestahome.domain.assistant_playground import (
            VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
        )
        from custom_components.vestahome.history_installation import HistoryInstallation
        from custom_components.vestahome.note_history_store import NoteHistoryStore
        from custom_components.vestahome.note_playground import NotePlayground
        from tests.test_note_playground import frame_with

        owner, rotation = self.note_rotation()
        path = self.store.path
        installation = self.library.service._history = HistoryInstallation(path)
        await self.worker(installation.validate_startup)
        history = await self.worker(lambda: installation.repository)
        owner._store = NoteHistoryStore(history, self.store, execute=self.worker)
        await self.worker(owner._store.initialize_note_target)
        scheduler = self.library.scheduler
        scheduler.owner = self.library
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
            schedule_actor,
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
        if linked:
            review = await self.send(
                "controller", "computer_review", kind="link", source="alice", target="bob"
            )
            await self.send(
                "controller",
                "computer_commit",
                operation=str(uuid4()),
                review=review,
                confirmed=True,
            )
        rotations = self.library.connected_rotations
        ticks = [0]
        rotations.clock = lambda: self.now
        rotations.runtime.clock = lambda: ticks[0]
        runner = self.actors["bob" if linked else "alice"]
        access = await self.worker(
            partial(self.library.connected_library.authority.capture, runner)
        )
        run = await rotations.start(access, target, rotation, "Note rotation", str(uuid4()), live)
        self.assertEqual(run.last.outcome, SlotOutcome.PUBLISHED)
        await scheduler.tick()
        _, before_due_revision = await owner.read()

        self.now = due
        if schedule_actor == "bob":
            before_frame = await owner.read()
            await scheduler.tick()
            self.assertEqual(await owner.read(), (before_frame[0], before_frame[1] + 1))
            (missed,) = (await owner.schedules())["entries"]
            self.assertEqual(missed["state"], "missed")
            self.assertEqual(missed["reason"], "schedule_conflict")
            self.assertEqual(
                (await rotations.call(rotations.store.original, run.id)).status, RunStatus.ACTIVE
            )
            self.assertEqual(events, ["rotation_started", "rotation_member", "schedule_skipped"])
            self.assertFalse(self.sends)
            return
        ticks[0] = 5 * TICKS_PER_MINUTE
        await scheduler.tick()
        expected = ["rotation_started", "rotation_member", "published", "rotation_replaced"]
        self.assertEqual(events, expected)
        final_frame = (frame, before_due_revision + 1)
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
            ["rotation_member", "published"],
        )
        reopened_state, reopened_records = await self.worker(history.list_metadata)
        self.assertEqual(
            (reopened_state.revision, tuple(reopened_records)), (state.revision, (board,))
        )
        original = await rotations.call(rotations.store.original, run.id)
        self.assertEqual(original.status, RunStatus.REPLACED)
        self.assertEqual(
            [slot.slot for slot in original.slots if slot.outcome == SlotOutcome.PUBLISHED], [0]
        )
        self.assertFalse(self.sends)

    async def test_manual_note_replacement_commits_with_current_and_original(self):
        from unittest.mock import patch

        from custom_components.vestahome.domain.assistant_playground import (
            VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
        )
        from custom_components.vestahome.history_installation import HistoryInstallation
        from custom_components.vestahome.note_history_store import NoteHistoryStore
        from tests.test_note_playground import frame_with

        owner, definition = self.note_rotation()
        installation = self.library.service._history = HistoryInstallation(self.store.path)
        await self.worker(installation.validate_startup)
        history = await self.worker(lambda: installation.repository)
        storage = owner._store = NoteHistoryStore(history, self.store, execute=self.worker)
        await self.worker(storage.initialize_note_target)
        rotations = self.library.connected_rotations
        access = await self.worker(
            partial(self.library.connected_library.authority.capture, self.actors["alice"])
        )
        target = VIRTUAL_NOTE_PLAYBACK_TARGET_ID
        with patch.object(storage, "_read_ledger", side_effect=AssertionError):
            run = await rotations.start(
                access, target, definition, "Note rotation", str(uuid4()), live
            )
        self.assertEqual(run.last.outcome, SlotOutcome.PUBLISHED)
        before = await owner.read()
        collection = (await self.send("alice", "policy"))["collection"]

        async def prepare(actor):
            return await self.send(
                actor,
                "publish_prepare",
                collection=collection,
                operation=str(uuid4()),
                target=target,
                note_revision=str(before[1]),
                message=dict(
                    version=1, kind="board", product="Note", frame=frame_with("A").to_data()
                ),
                options={},
            )

        async def execute(actor, receipt):
            return await self.send(
                actor,
                "publish_execute",
                collection=collection,
                operation=receipt["operation"],
                permit=receipt["permit"],
                confirmed=False,
            )

        foreign = await prepare("bob")
        self.assertEqual((await execute("bob", foreign))["state"], "blocked")
        self.assertEqual(await owner.read(), before)
        self.assertEqual(
            (await rotations.call(rotations.store.original, run.id)).status, RunStatus.ACTIVE
        )
        save = storage.async_save_with_history

        async def abort_before_commit(*args, **kwargs):
            with patch.object(history, "_before_commit", side_effect=OSError("rollback")):
                return await save(*args, **kwargs)

        failed = await prepare("alice")
        with patch.object(storage, "async_save_with_history", side_effect=abort_before_commit):
            self.assertEqual((await execute("alice", failed))["state"], "uncertain")
        self.assertEqual(await owner.read(), before)
        self.assertEqual(
            (await rotations.call(rotations.store.original, run.id)).status, RunStatus.ACTIVE
        )

        async def lose_reply(*args, **kwargs):
            await save(*args, **kwargs)
            raise OSError("lost settlement reply")

        success = await prepare("alice")
        with patch.object(storage, "async_save_with_history", side_effect=lose_reply):
            self.assertEqual((await execute("alice", success))["state"], "uncertain")
        self.assertEqual(await owner.read(), (frame_with("A"), before[1] + 1))
        self.assertEqual(
            (await rotations.call(rotations.store.original, run.id)).status, RunStatus.REPLACED
        )
        publications = self.library.connected_library.publications
        self.library.connected_library.publications = type(publications)(
            self.library.connected_library, publications.resolve
        )
        original = await self.send(
            "alice",
            "publish_original",
            collection=collection,
            operation=success["operation"],
            permit=success["permit"],
        )
        self.assertEqual(original["state"], "published")
        self.assertEqual(await owner.read(), (frame_with("A"), before[1] + 1))

        successor = await rotations.start(
            access, target, definition, "Note successor", str(uuid4()), live
        )
        claimed = await rotations.call(rotations.store.claim, successor.id, 5 * TICKS_PER_MINUTE)
        uncertain = await rotations.call(
            rotations.store.settle,
            claimed.id,
            claimed.last.slot,
            SlotOutcome.UNCERTAIN,
            claim=claimed,
        )
        self.assertEqual(uncertain.status, RunStatus.UNCERTAIN)
        before = await owner.read()
        while_uncertain = await prepare("alice")
        self.assertEqual((await execute("alice", while_uncertain))["state"], "blocked")
        self.assertEqual(await owner.read(), before)
        self.assertEqual(await rotations.call(rotations.store.original, uncertain.id), uncertain)
        self.assertFalse(self.sends)

    async def test_note_scheduled_rotation_resume_requires_visible_target(self):
        from unittest.mock import patch

        from custom_components.vestahome.domain.assistant_playground import (
            VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
        )
        from custom_components.vestahome.domain.publication_content import encode
        from custom_components.vestahome.domain.scheduling import ScheduleError
        from custom_components.vestahome.gateway_commit_fence import CommitFence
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
        self.assertTrue((await self.send("alice", "schedules"))["note_rotation_available"])
        timing = await self.send("admin", "schedules", timing_edits=1)
        self.assertTrue(timing["entries"][0]["redacted"])
        self.assertTrue(timing["note_rotation_available"])
        self.assertNotIn("content_kind", timing["entries"][0])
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
        recheck = CommitFence._check_on_loop

        def retire(fence):
            owner.visibility_epoch += 1
            recheck(fence)

        with (
            patch.object(CommitFence, "_check_on_loop", retire),
            self.assertRaisesRegex(LibraryError, "connected_unauthorized"),
        ):
            await self.send(
                "alice", "schedule_change", change=resume, private=False, confirmed=False
            )
        self.assertEqual(await self.worker(self.store.snapshot), state)
        resumed = await self.send(
            "alice", "schedule_change", change=resume, private=False, confirmed=False
        )
        self.assertTrue(resumed["entries"][0]["private"])
        self.assertTrue((await self.send("admin", "schedules"))["entries"][0]["redacted"])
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
        self.assertEqual(await rotations.call(recent_runs, rotations.store, 100), ())

    async def test_execution_accepts_profile_edits_but_refuses_alias_replacement(self):
        rotations = self.library.connected_rotations
        rotations.clock = lambda: self.now
        definition, access, _ = await self.rotation(private=True)
        await self.send(
            "alice",
            "customization_initialize",
            operation=str(uuid4()),
            profile=dict(name="Alex", accent="#F59E0B", preview="Realistic"),
        )
        with self.assertRaisesRegex(LibraryError, "connected_policy_changed"):
            await self.worker(access.check)
        self.assertTrue(await rotations.validate_sources(access, definition))
        run = await rotations.start(access, BOARD, definition, "Synthetic", str(uuid4()), live)
        self.assertEqual(len(self.sends), 1)
        review = await self.send(
            "controller",
            "computer_review",
            kind="link",
            source="bob",
            target="alice",
            primary=access.principal.group,
        )
        await self.send(
            "controller", "computer_commit", operation=str(uuid4()), review=review, confirmed=True
        )
        after = await self.worker(partial(access.authority.capture, self.actors["alice"]))
        self.assertEqual(after.principal, access.principal)
        self.assertNotEqual(after.aliases, access.aliases)
        with self.assertRaisesRegex(LibraryError, "connected_policy_changed"):
            await rotations.validate_sources(access, definition)
        with self.assertRaisesRegex(LibraryError, "rotation_execution_changed"):
            await rotations.capture(access, BOARD, live)
        self.assertEqual((await rotations.call(rotations.store.original, run.id)).id, run.id)
        self.assertEqual(len(self.sends), 1)

    async def test_revoke_and_regrant_while_authorizing_never_reaches_target_arbitration(self):
        from unittest.mock import patch

        from custom_components.vestahome.publication_scope import (
            PUBLICATION_SCOPE,
            PublicationScope,
        )

        rotations = self.library.connected_rotations
        _, access, _ = await self.rotation()
        call = rotations.call

        async def revoke_after_read(method, *args):
            result = await call(method, *args)
            for approved in (False, True):
                await self.worker(
                    partial(
                        role_fixture.set_approval,
                        self.roles,
                        self.roles.snapshot["revision"],
                        "alice",
                        approved,
                        before_commit=live,
                    )
                )
            return result

        for scheduled in (False, True):
            token = PUBLICATION_SCOPE.set(PublicationScope(access, scheduled=scheduled))
            try:
                with (
                    patch.object(rotations, "call", revoke_after_read),
                    patch.object(rotations, "publish_reviewed") as publish,
                    self.assertRaisesRegex(LibraryError, "rotation_execution_changed"),
                ):
                    await rotations.publish_single(self.target, self.target.async_publish)
                publish.assert_not_awaited()
                self.assertEqual(self.sends, [])
            finally:
                PUBLICATION_SCOPE.reset(token)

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
            with self.assertRaises(RotationConflict):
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

    async def test_held_rotation_slot_does_not_block_a_later_target_minute(self):
        from datetime import timedelta
        from types import SimpleNamespace

        self.library.service._history = self.store.history
        host = self.library.connected_rotations
        host.clock = lambda: self.now
        ticks = [0]
        host.runtime.clock = lambda: ticks[0]
        definition, access, _ = await self.rotation()
        second = await self.add_second_target()
        entered, release = asyncio.Event(), asyncio.Event()
        delivered = []

        async def hold():
            entered.set()
            await release.wait()

        async def publish(message, *, admission, **options):
            admission()
            delivered.append(message)

        other = SimpleNamespace(closed=False, async_publish=publish)
        host.resolve = self.library.scheduler.resolve = {
            "synthetic": self.target,
            "second": other,
        }.get
        await self.send(
            "alice",
            "schedule_change",
            private=False,
            confirmed=False,
            change=fixture.request(
                self.snapshot, id=str(uuid4()), definition=fixture.definition(target=second)
            ),
        )
        run = await host.start(access, BOARD, definition, "First", str(uuid4()), live)
        self.before_send = hold
        ticks[0] = 5 * TICKS_PER_MINUTE
        first = asyncio.create_task(self.library.scheduler.tick())
        try:
            await asyncio.wait_for(entered.wait(), 5)
            self.now += timedelta(minutes=1)
            await asyncio.wait_for(self.library.scheduler.tick(), 5)
            self.assertEqual(len(delivered), 1)
            self.assertFalse(first.done())
        finally:
            release.set()
            await first
        await self.library.scheduler.tick()
        current = await host.call(host.store.original, run.id)
        self.assertEqual([slot.slot for slot in current.slots], [0, 1])
        self.assertEqual((len(self.sends), len(delivered)), (2, 1))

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
