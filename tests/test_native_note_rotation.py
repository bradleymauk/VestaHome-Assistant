"""Direct Note schedules using real Schedule and Rotation stores and a fake board."""

import asyncio
import json
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from custom_components.vestahome import schedule_wire
from custom_components.vestahome.attribution_store import AttributionStore
from custom_components.vestahome.domain.history import HistoryError, identity
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage
from custom_components.vestahome.domain.publication_content import decode, encode, product
from custom_components.vestahome.domain.rotation_execution import RunStatus, SlotOutcome
from custom_components.vestahome.domain.rotation_sources import CAPTURED_BOARD_SOURCE_ID
from custom_components.vestahome.domain.rotations import (
    BoardRotation,
    RotationEntry,
    RotationTransition,
)
from custom_components.vestahome.domain.scheduling import ScheduleError, definition_content
from custom_components.vestahome.errors import DeliveryUncertain, LocalApiError
from custom_components.vestahome.frontend_targets import shared_execution_required
from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.library_host import LibraryHost
from custom_components.vestahome.library_installation import InstallationRepository
from custom_components.vestahome.native_read import NativeRead, NativeScopeChanged
from custom_components.vestahome.native_rotation_host import (
    NativeRotationHost,
    native_rotation_actor,
    validate_native_rotation,
)
from custom_components.vestahome.publication_author import ASSISTANT_ACTOR
from custom_components.vestahome.publication_scope import PUBLICATION_SCOPE, ROTATION_SLOT
from custom_components.vestahome.publish_action_dispatch import ROTATION_ACTION_METADATA
from custom_components.vestahome.schedule_runtime import ScheduleRuntime
from custom_components.vestahome.schedule_store import ScheduleStore
from custom_components.vestahome.schedule_wire import (
    NATIVE_SCHEDULE_MAX_BYTES,
    NativeSchedulePayload,
    dispatch,
)
from custom_components.vestahome.schedule_wire import encode as encode_wire
from tests.rotation_evidence import recent_runs
from tests.test_gateway_guarded_ledger import PollingWorkerLoop
from tests.test_schedule_authority import production_body
from tests.test_scheduling import original_reference


class NativeNoteRotationTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop

    async def asyncSetUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.addCleanup(self.pool.shutdown)
        content = root / "content"
        self.store = ScheduleStore(content / "publication.sqlite3")
        repository = InstallationRepository(content / "library.sqlite3")
        self.library = LibraryHost(repository, self.worker, schedules=self.store)
        self.service = self.library.service
        self.addAsyncCleanup(self.service.async_close)
        await self.service.async_start()
        await self.worker(self.store.initialize)
        self.sent = []
        self.action_slots = []
        self.uncertain = False
        self.visible = True
        self.now = datetime(2026, 12, 6, 12, tzinfo=UTC)
        self.elapsed = 0

        async def publish(message, *, admission, **options):
            admission()
            self.sent.append((message, options["strategy"]))
            self.action_slots.append(
                (ROTATION_ACTION_METADATA.get(), ROTATION_SLOT.get(), PUBLICATION_SCOPE.get())
            )
            if self.uncertain:
                raise DeliveryUncertain()

        async def refresh():
            return None

        self.target = SimpleNamespace(
            product="Note",
            closed=False,
            _async_publish_captured=publish,
            data=NoteMessage.blank(),
            last_update_success=True,
            async_request_refresh=refresh,
        )
        self.scheduler = ScheduleRuntime(
            self.service,
            lambda identity: self.target if identity == "physical-note" else None,
            lambda: "UTC",
            clock=lambda: self.now,
            target_visible=lambda _: self.visible,
            owner=self.library,
        )
        self.native = self.scheduler.native_rotations = NativeRotationHost(
            self.scheduler,
            monotonic_ticks=lambda: self.elapsed,
        )
        self.addAsyncCleanup(self.native.runtime.close)
        self.addAsyncCleanup(self.scheduler.close)
        self.rotation = BoardRotation(
            tuple(
                RotationEntry(
                    uuid4(),
                    CAPTURED_BOARD_SOURCE_ID,
                    NoteMessage.blank(),
                    RotationTransition(strategy),
                )
                for strategy in ("column", "reverse-column")
            )
        )

    async def worker(self, call):
        result = self.pool.submit(call)
        while not result.done():
            await asyncio.sleep(0.001)
        return result.result()

    async def request(self, value):
        result = await self.worker(
            partial(dispatch, self.store, json.dumps(value), "UTC", now=self.now)
        )
        return json.loads(result)

    async def create(self, *, repeat="once"):
        page = await self.request({"op": "list"})
        change = dict(
            op="create",
            store_id=page["store_id"],
            generation=page["generation"],
            request_id=str(uuid4()),
            id=str(uuid4()),
            definition=dict(
                target_id="physical-note",
                local="2026-12-06T12:01",
                repeat=repeat,
                options={},
                message=encode(self.rotation),
            ),
        )
        return change, await self.request(change)

    async def test_native_status_reads_idle_before_execution_and_rechecks_authority(self):
        owner = SimpleNamespace(
            scheduler=self.scheduler,
            service=self.service,
            _stop_task=None,
            connected_schedules=None,
        )
        hass = SimpleNamespace(data={"vestahome_library": owner})
        read = NativeRead(hass)
        targets = {
            "physical-note": self.target,
            "physical-flagship": SimpleNamespace(product="Flagship"),
        }
        self.scheduler.resolve = targets.get
        for entry_id in targets:
            self.assertEqual(await read.rotation_status(entry_id), "idle")
        self.assertIsNone(await read.rotation_status("unbound"))
        self.visible = False
        self.assertIsNone(await read.rotation_status("physical-note"))
        self.visible = True
        self.assertFalse(self.native.runtime.initialized)
        self.assertEqual(self.sent, [])
        original = self.service._read

        async def change_authority(call):
            result = await original(call)
            self.library.connected_required = True
            return result

        with patch.object(self.service, "_read", change_authority):
            with self.assertRaises(NativeScopeChanged):
                await read.rotation_status("physical-note")
        self.assertIsNone(await read.rotation_status("physical-note"))

    async def test_native_schedule_receipt_and_elapsed_slots(self):
        change, page = await self.create(repeat="daily")
        original = await self.request(original_reference(change))
        self.assertEqual(original["operation_id"], change["request_id"])
        self.assertIsNotNone(original["original_outcome"])
        await self.scheduler.tick()
        self.now += timedelta(minutes=1)
        await self.scheduler.tick()
        self.assertEqual(len(self.action_slots), 1)
        identity, is_slot, authority = self.action_slots[0]
        self.assertTrue(is_slot)
        self.assertIsNone(authority)
        self.assertEqual(identity[1:], (str(self.rotation.entries[0].id), 0))
        self.assertIsNone(ROTATION_ACTION_METADATA.get())
        self.assertEqual([strategy for _, strategy in self.sent], ["column"])
        self.assertEqual(
            (await self.request({"op": "list"}))["entries"][0]["local"], "2026-12-07T12:01"
        )
        self.now += timedelta(minutes=5)
        self.elapsed = 5 * 600_000_000
        await self.scheduler.tick()
        self.assertEqual([strategy for _, strategy in self.sent], ["column", "reverse-column"])
        self.assertEqual(len(page["entries"]), 1)

    def configure_flagship(self):
        self.target.product = "Flagship"
        self.target.data = LogicalMessage.blank()
        self.rotation = BoardRotation(
            tuple(
                RotationEntry(entry.id, entry.board_id, self.target.data, entry.transition)
                for entry in self.rotation.entries
            )
        )

    async def test_flagship_schedule_uses_same_receipt_and_elapsed_slot_path(self):
        self.configure_flagship()
        await self.test_native_schedule_receipt_and_elapsed_slots()

    async def test_cancelled_note_slot_claim_drains_without_dispatch_or_replay(self):
        await self.check_cancelled_claim(slot=True)

    async def test_cancelled_flagship_slot_claim_drains_without_dispatch_or_replay(self):
        self.configure_flagship()
        await self.check_cancelled_claim(slot=True)

    async def test_cancelled_schedule_claim_drains_before_the_next_tick(self):
        await self.check_cancelled_claim(slot=False)

    async def check_cancelled_claim(self, *, slot):
        await self.create()
        await self.scheduler.tick()
        self.now += timedelta(minutes=1)
        entered, release = asyncio.Event(), asyncio.Event()
        finishing, finish = asyncio.Event(), asyncio.Event()
        owner = self.native.runtime if slot else self.scheduler
        call = owner.call

        async def hold_reply(method, *args, **kwargs):
            if (
                method == self.store.finish
                or getattr(method, "__name__", None) == "finish_physical"
            ):
                finishing.set()
                await finish.wait()
            result = await call(method, *args, **kwargs)
            if method == owner.store.claim:
                entered.set()
                await release.wait()
            return result

        with patch.object(owner, "call", new=hold_reply):
            task = asyncio.create_task(self.scheduler.tick())
            try:
                for barrier in (entered, finishing):
                    await asyncio.wait_for(barrier.wait(), 5)
                    task.cancel()
                    await asyncio.sleep(0)
                    self.assertFalse(task.done())
                    release.set()
                self.assertTrue(self.scheduler.running)
                if slot:
                    target = self.native.target_key("physical-note")
                    self.assertTrue(self.native.runtime.gate(target).locked())
                self.assertEqual(self.sent, [])
            finally:
                release.set()
                finish.set()
                with self.assertRaises(asyncio.CancelledError):
                    await asyncio.wait_for(task, 5)
        self.assertFalse(self.native.runtime.clocks)
        self.assertFalse(self.native.runtime.operations)
        await self.native.runtime.close()
        reopened = self.service._schedules = ScheduleStore(self.store.path)
        self.native = self.scheduler.native_rotations = NativeRotationHost(self.scheduler)
        self.addAsyncCleanup(self.native.runtime.close)
        await self.scheduler.tick()
        (row,) = (await self.worker(reopened.snapshot))["entries"]
        reason = "rotation_conflict" if slot else "target_unavailable"
        self.assertEqual((row["state"], row["reason"], row["claim"]), ("missed", reason, None))
        runs = await self.scheduler.call(recent_runs, self.native.store, 10)
        if slot:
            (run,) = runs
            self.assertEqual(
                (run.status, run.last.outcome), (RunStatus.BLOCKED, SlotOutcome.BLOCKED)
            )
        else:
            self.assertEqual(len(runs), 0)
        self.assertEqual(self.sent, [])

    async def test_first_slot_rollback_keeps_both_claims_until_restart_without_resending(self):
        await self.create()
        await self.scheduler.tick()
        self.now += timedelta(minutes=1)
        history = await self.worker(lambda: self.store.history.repository)
        settle = self.store.settle_publication_in_transaction
        stages = []

        def after_slot(connection, captured, *args, **kwargs):
            stages.append(
                connection.execute(
                    "SELECT outcome FROM main.rotation_run_slots WHERE slot=0"
                ).fetchone()
            )
            if len(stages) == 1:
                raise OSError("interrupted between slot and occurrence")
            return settle(connection, captured, *args, **kwargs)

        with (
            patch.object(self.store, "settle_publication_in_transaction", after_slot),
            patch.object(history, "_before_commit", side_effect=OSError("rollback")) as commit,
        ):
            await self.scheduler.tick()
        self.assertEqual(stages, [("published",), ("published",)])
        commit.assert_called_once()
        (row,) = (await self.worker(self.store.snapshot))["entries"]
        (run,) = await self.scheduler.call(recent_runs, self.native.store, 10)
        self.assertEqual((row["state"], row["claim"]), ("claimed", str(run.id)))
        self.assertEqual(run.last.outcome, SlotOutcome.CLAIMED)
        await self.native.runtime.close()
        reopened = self.service._schedules = ScheduleStore(self.store.path)
        self.native = self.scheduler.native_rotations = NativeRotationHost(self.scheduler)
        self.addAsyncCleanup(self.native.runtime.close)
        await self.scheduler.tick()
        await self.scheduler.tick()
        (row,) = (await self.worker(reopened.snapshot))["entries"]
        self.assertEqual((row["state"], row["reason"]), ("uncertain", "interrupted"))
        original = await self.scheduler.call(self.native.store.original, run.id)
        self.assertEqual(original.status, RunStatus.UNCERTAIN)
        self.assertEqual(len(self.sent), 1)

    async def test_flagship_recovery_uses_exact_current_without_replay(self):
        self.configure_flagship()
        await self.test_uncertain_original_requires_matching_review_and_never_resends()

    async def test_flagship_stop_uses_the_same_authorized_runtime(self):
        self.configure_flagship()
        await self.test_direct_note_stop_service_with_fresh_library_interrupts_exact_runtime()

    async def test_flagship_authority_change_between_slots_blocks_later_send(self):
        self.configure_flagship()
        await self.test_authority_change_between_slots_blocks_later_send()

    async def test_flagship_delivery_can_settle_after_direct_authority_retires(self):
        self.configure_flagship()
        await self.test_note_delivery_can_settle_after_direct_authority_retires()

    async def test_flagship_quiet_hours_begin_between_slots_without_uncertain_send(self):
        self.configure_flagship()
        await self.test_quiet_hours_begin_between_slots_without_uncertain_send()

    async def test_flagship_stop_cannot_overtake_held_original_result(self):
        self.configure_flagship()
        await self.test_stop_cannot_overtake_held_original_result()

    async def test_mismatched_product_and_shared_execution_block_native_start(self):
        rotation = self.rotation
        self.configure_flagship()
        actor = native_rotation_actor("offline-admin")
        for candidate, reason in (
            (rotation, "target_unavailable"),
            (self.rotation, "target_unavailable"),
        ):
            with self.assertRaisesRegex(ScheduleError, reason):
                await self.native.start_now(
                    "physical-note",
                    str(uuid4()),
                    candidate,
                    actor,
                    lambda: None,
                    lambda: None,
                    confirmed=False,
                )
            self.library.connected_required = True
        self.assertEqual(self.sent, [])

    async def test_native_transaction_refuses_any_other_repository_before_sql(self):
        def legacy_transaction(*_args, **_kwargs):
            self.fail("Native Rotation opened a transaction on a retired repository")

        with patch.object(
            self.service, "_repository", SimpleNamespace(_transaction=legacy_transaction)
        ):
            for write in (False, True):
                with self.assertRaisesRegex(ScheduleError, "connected_policy_required"):
                    await self.worker(
                        partial(self.native.transaction, legacy_transaction, write=write)
                    )

    async def test_uncertain_original_requires_matching_review_and_never_resends(self):
        await self.create()
        await self.scheduler.tick()
        self.uncertain = True
        self.now += timedelta(minutes=1)
        await self.scheduler.tick()
        self.assertEqual((await self.request({"op": "list"}))["entries"][0]["state"], "uncertain")
        await self.native.runtime.close()
        self.native = self.scheduler.native_rotations = NativeRotationHost(
            self.scheduler, monotonic_ticks=lambda: self.elapsed
        )
        self.addAsyncCleanup(self.native.runtime.close)
        await self.scheduler.tick()
        review = await self.native.review("physical-note", lambda: None)
        with self.assertRaisesRegex(ScheduleError, "stale_schedules"):
            await self.native.review(
                "physical-note",
                lambda: None,
                original=review["operation"],
                revision=review["revision"] + 1,
                frame=review["frame"],
            )
        stale_frame = self.target.data.to_data()
        stale_frame["bits"][0][0] = "Heart"
        with self.assertRaisesRegex(ScheduleError, "stale_schedules"):
            await self.native.review(
                "physical-note",
                lambda: None,
                original=review["operation"],
                revision=review["revision"],
                frame=stale_frame,
            )
        await self.native.review(
            "physical-note",
            lambda: None,
            original=review["operation"],
            revision=review["revision"],
            frame=review["frame"],
        )
        await self.native.review(
            "physical-note",
            lambda: None,
            original=review["operation"],
            revision=review["revision"],
            frame=review["frame"],
        )
        self.assertIsNone(await self.native.review("physical-note", lambda: None))
        run = await self.scheduler.call(
            self.native.store.active, self.native.target_key("physical-note")
        )
        self.assertEqual(run.status, RunStatus.ACKNOWLEDGED)
        self.assertEqual(len(self.sent), 1)

    async def test_authority_change_between_slots_blocks_later_send(self):
        await self.create()
        await self.scheduler.tick()
        self.now += timedelta(minutes=1)
        await self.scheduler.tick()
        self.library.connected_required = True
        self.now += timedelta(minutes=5)
        self.elapsed = 5 * 600_000_000
        await self.scheduler.tick()
        self.assertEqual(len(self.sent), 1)

    async def test_note_delivery_can_settle_after_direct_authority_retires(self):
        publish = self.target._async_publish_captured

        async def retire_after_delivery(*args, **kwargs):
            await publish(*args, **kwargs)
            self.library.connected_required = True

        self.target._async_publish_captured = retire_after_delivery
        change, _ = await self.create()
        await self.scheduler.tick()
        self.now += timedelta(minutes=1)
        await self.scheduler.tick()
        run_id = next(iter(self.native.runtime.clocks.values()))[0]
        original = await self.scheduler.call(self.native.store.original, run_id)
        self.assertEqual(original.last.outcome, SlotOutcome.PUBLISHED)
        self.assertEqual(len(self.sent), 1)
        receipt = await self.request(original_reference(change))
        self.assertIsNotNone(receipt["original_outcome"])

        await self.native.runtime.close()
        retained = await self.scheduler.call(self.native.store.original, run_id)
        self.assertEqual(retained.status, RunStatus.INTERRUPTED)
        self.assertEqual(retained.last, original.last)
        self.assertEqual(len(self.sent), 1)

    async def test_rejects_claim_to_an_unverified_library_source(self):
        foreign = BoardRotation(
            tuple(RotationEntry(uuid4(), uuid4(), NoteMessage.blank()) for _ in range(2))
        )
        with self.assertRaisesRegex(ScheduleError, "rotation_source"):
            validate_native_rotation(foreign)

    async def test_quiet_hours_begin_between_slots_without_uncertain_send(self):
        await self.create()
        await self.scheduler.tick()
        self.now += timedelta(minutes=1)
        await self.scheduler.tick()
        page = await self.request({"op": "list"})
        periods = [dict(enabled=True, start="12:05", end="13:00") for _ in range(7)]
        await self.request(
            dict(
                op="quiet",
                store_id=page["store_id"],
                generation=page["generation"],
                request_id=str(uuid4()),
                quiet=dict(enabled=True, periods=periods),
            )
        )
        self.now += timedelta(minutes=5)
        self.elapsed = 5 * 600_000_000
        await self.scheduler.tick()
        self.assertEqual(len(self.sent), 1)
        run = await self.scheduler.call(
            self.native.store.active, self.native.target_key("physical-note")
        )
        self.assertEqual(run.status, RunStatus.BLOCKED)

    async def test_start_in_progress_is_distinct_from_missing(self):
        actor, operation = native_rotation_actor("offline-admin"), str(uuid4())
        entered, release = asyncio.Event(), asyncio.Event()
        publication_guard = self.scheduler.publication_guard

        async def held(*args, **kwargs):
            entered.set()
            await release.wait()
            return await publication_guard(*args, **kwargs)

        with patch.object(self.scheduler, "publication_guard", held):
            work = asyncio.create_task(
                self.native.start_now(
                    "physical-note",
                    operation,
                    self.rotation,
                    actor,
                    lambda: None,
                    lambda: None,
                    confirmed=False,
                )
            )
            try:
                await asyncio.wait_for(entered.wait(), 2)
                with self.assertRaisesRegex(ScheduleError, "publication_in_progress"):
                    await self.native.original("physical-note", operation, actor, lambda: None)
                with self.assertRaisesRegex(ScheduleError, "connected_unauthorized"):
                    await self.native.original("physical-note", operation, "wrong", lambda: None)
            finally:
                release.set()
                result = await work
        self.assertEqual(
            await self.native.original("physical-note", operation, actor, lambda: None), result
        )
        self.assertEqual(len(self.sent), 1)

    async def test_stop_cannot_overtake_held_original_result(self):
        actor, operation = native_rotation_actor("offline-admin"), str(uuid4())
        target = "physical-note"
        await self.native.start_now(
            target, operation, self.rotation, actor, lambda: None, lambda: None, confirmed=False
        )
        active = await self.native.active(target, lambda: None)
        expected, release = asyncio.Event(), asyncio.Event()
        read_original = self.native._original

        async def held(*args, **kwargs):
            result = await read_original(*args, **kwargs)
            expected.set()
            await release.wait()
            return result

        with patch.object(self.native, "_original", held):
            read = asyncio.create_task(
                self.native.read_stop_run_outcome(target, operation, lambda: None)
            )
            await asyncio.wait_for(expected.wait(), 2)
            stop = asyncio.create_task(
                self.native.stop(
                    target, lambda: None, operation=operation, revision=active["revision"]
                )
            )
            try:
                while (target, operation) not in self.native.stopping:
                    await asyncio.sleep(0)
                self.assertFalse(stop.done())
            finally:
                release.set()
            with self.assertRaisesRegex(ScheduleError, "publication_in_progress"):
                await read
            self.assertEqual((await stop)["state"], "interrupted")
        self.assertEqual(
            (await self.native.read_stop_run_outcome(target, operation, lambda: None))["state"],
            "interrupted",
        )
        self.assertEqual(len(self.sent), 1)

    async def test_cancelled_stop_finishes_clock_settlement_after_commit(self):
        actor, operation = native_rotation_actor("offline-admin"), str(uuid4())
        target = "physical-note"
        await self.native.start_now(
            target, operation, self.rotation, actor, lambda: None, lambda: None, confirmed=False
        )
        active = await self.native.active(target, lambda: None)
        committed, release = asyncio.Event(), asyncio.Event()
        call = self.scheduler.call

        async def hold_reply(function, *args, **kwargs):
            result = await call(function, *args, **kwargs)
            if function.__name__ == "end":
                committed.set()
                await release.wait()
            return result

        with patch.object(self.scheduler, "call", hold_reply):
            stop = asyncio.create_task(
                self.native.stop(
                    target, lambda: None, operation=operation, revision=active["revision"]
                )
            )
            try:
                await asyncio.wait_for(committed.wait(), 2)
                stop.cancel()
                with self.assertRaisesRegex(ScheduleError, "publication_in_progress"):
                    await self.native.read_stop_run_outcome(target, operation, lambda: None)
            finally:
                release.set()
                with self.assertRaises(asyncio.CancelledError):
                    await stop
        self.assertNotIn(self.native.target_key(target), self.native.runtime.clocks)
        original = await self.native.read_stop_run_outcome(target, operation, lambda: None)
        self.assertEqual(original["state"], "interrupted")
        self.assertEqual(len(self.sent), 1)

    async def test_archived_original_returns_verified_outcome_without_resending(self):
        actor = native_rotation_actor("offline-admin")
        operations = [str(uuid4()) for _ in range(3)]
        with patch(
            "custom_components.vestahome.rotation_run_records.RETAINED_TERMINAL_PAYLOADS", 1
        ):
            for operation in operations:
                await self.native.start_now(
                    "physical-note",
                    operation,
                    self.rotation,
                    actor,
                    lambda: None,
                    lambda: None,
                    confirmed=False,
                )
        self.assertEqual(
            await self.native.original("physical-note", operations[0], actor, lambda: None),
            {"operation": operations[0], "state": "replaced"},
        )
        with self.assertRaisesRegex(ScheduleError, "connected_unauthorized"):
            await self.native.original("physical-note", operations[0], "wrong", lambda: None)
        with self.assertRaisesRegex(ScheduleError, "publication_original_required"):
            await self.native.start_now(
                "physical-note",
                operations[0],
                self.rotation,
                actor,
                lambda: None,
                lambda: None,
                confirmed=False,
            )
        self.assertEqual(len(self.sent), 3)

    async def test_stop_lookup_distinguishes_queued_stop_from_active_original(self):
        actor, operation = native_rotation_actor("offline-admin"), str(uuid4())
        target = "physical-note"
        await self.native.start_now(
            target,
            operation,
            self.rotation,
            actor,
            lambda: None,
            lambda: None,
            confirmed=False,
        )
        run = await self.native.active(target, lambda: None)
        async with self.native.runtime.gate(self.native.target_key(target)):
            stop = asyncio.create_task(
                self.native.stop(
                    target,
                    lambda: None,
                    operation=operation,
                    revision=run["revision"],
                )
            )
            await asyncio.sleep(0)
            with self.assertRaisesRegex(ScheduleError, "publication_in_progress"):
                await self.native.read_stop_run_outcome(target, operation, lambda: None)
        self.assertEqual((await stop)["state"], "interrupted")
        self.assertEqual(
            (await self.native.read_stop_run_outcome(target, operation, lambda: None))["state"],
            "interrupted",
        )
        self.assertEqual(len(self.sent), 1)

    async def test_native_note_history_before_execution_provisioning(self):
        await self.check_native_history()

    async def test_native_flagship_history_before_execution_provisioning(self):
        self.configure_flagship()
        await self.check_native_history()

    async def check_native_history(self):
        from custom_components.vestahome.connected_library_authority import ServerActor

        self.library.scheduler = self.scheduler
        self.service._history = self.store.history
        await self.library.async_attach_existing_connected(lambda: None)
        controller = ServerActor(None, "admin", "offline", True)

        async def send(op, **fields):
            payload = json.dumps(dict(version=2, op=op, **fields))
            reply = await self.library.connected_library.request(controller, payload, lambda: None)
            return json.loads(reply)["result"]

        policy = await send("policy")
        self.assertNotIn("rotation_execution", policy)
        collection = policy["collection"]
        actor, operation = native_rotation_actor("admin"), str(uuid4())
        await self.native.start_now(
            "physical-note",
            operation,
            self.rotation,
            actor,
            lambda: None,
            lambda: None,
            confirmed=False,
        )
        page = await send("rotation_history_mixed", collection=collection)
        (row,) = page["entries"]
        self.assertEqual(row["identity"], operation)
        self.assertEqual(row["source"], "physical")
        self.assertEqual(row["author"], "VestaHome Assistant")
        point = await send(
            "rotation_history_get",
            collection=collection,
            identity=operation,
            revision=row["revision"],
            cursor=0,
            **({"product": "Note"} if self.target.product == "Note" else {}),
        )
        self.assertEqual([slot["slot"] for slot in point["slots"]], [0])
        self.assertEqual(len(self.sent), 1)

    async def test_direct_note_stop_service_with_fresh_library_interrupts_exact_runtime(self):
        from custom_components.vestahome.native_actions import execute

        entry = SimpleNamespace(entry_id="physical-note")
        library = self.library
        library.scheduler = self.scheduler
        await library.async_attach_existing_connected(lambda: None)
        self.assertIsNotNone(library.connected_library)
        self.assertFalse(shared_execution_required(library))
        hass = SimpleNamespace(data={"owner": library})
        user = SimpleNamespace(is_admin=False, is_active=True)

        async def read_user(_):
            return user

        hass.auth = SimpleNamespace(async_get_user=read_user)
        call = SimpleNamespace(
            data={"config_entry_id": "physical-note"},
            service="stop_rotation",
            context=SimpleNamespace(user_id="admin"),
        )
        actor, operation = native_rotation_actor("admin"), str(uuid4())
        await self.native.start_now(
            entry.entry_id,
            operation,
            self.rotation,
            actor,
            lambda: None,
            lambda: None,
            confirmed=False,
        )
        module = SimpleNamespace(_loaded_board=lambda *_: (entry, self.target))
        with (
            patch("custom_components.vestahome.library_host.DATA_KEY", "owner"),
            patch.dict(sys.modules, {"custom_components.vestahome.websocket": module}),
        ):
            with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                await execute(hass, call)
            user.is_admin = True
            # Provisioning can change execution mode without replacing the Library.
            async with self.native.runtime.gate(self.native.target_key(entry.entry_id)):
                held = asyncio.create_task(execute(hass, call))
                await asyncio.sleep(0)
                library.native_execution_unprovisioned = False
            with self.assertRaisesRegex(LibraryError, "connected_policy_required"):
                await held
            # Once provisioned, loss of the shared owner cannot enable native Stop.
            with patch.object(library, "connected_library", None):
                with self.assertRaisesRegex(LibraryError, "connected_policy_required"):
                    await execute(hass, call)
            with self.assertRaisesRegex(ScheduleError, "target_unavailable"):
                await self.native.active(entry.entry_id, lambda: None)
            library.native_execution_unprovisioned = True
            self.assertEqual(
                (await self.native.active(entry.entry_id, lambda: None))["operation"], operation
            )
            self.assertEqual((await execute(hass, call))["outcome"], "stopped")
            await self.native.runtime.close()
            self.service._schedules = ScheduleStore(self.store.path)
            self.native = self.scheduler.native_rotations = NativeRotationHost(self.scheduler)
            self.addAsyncCleanup(self.native.runtime.close)
            self.assertEqual((await execute(hass, call))["outcome"], "idle")
        self.assertEqual(
            await self.native.original(entry.entry_id, operation, actor, lambda: None),
            {"operation": operation, "state": "interrupted"},
        )
        self.assertEqual(len(self.sent), 1)

    def native_socket(self):
        root = Path(__file__).parents[1] / "custom_components/vestahome"
        entry = object()
        lease = production_body(root / "library_websocket.py", "_RequestLease", {})
        owner = SimpleNamespace(scheduler=self.scheduler, service=self.service)
        adapter = production_body(
            root / "schedule_websocket.py",
            "websocket_schedules",
            dict(
                __name__="custom_components.vestahome.schedule_websocket",
                __package__="custom_components.vestahome",
                asyncio=asyncio,
                DATA_KEY="owner",
                LEASE="lease",
                _RequestLease=lease,
                _loaded_board=lambda _hass, key: (
                    (entry, self.target) if key == "physical-note" else None
                ),
                NativeSchedulePayload=NativeSchedulePayload,
                ASSISTANT_ACTOR=ASSISTANT_ACTOR,
                shared_execution_required=shared_execution_required,
                decode=decode,
                encode=encode_wire,
                definition_content=definition_content,
                identity=identity,
                product=product,
                BoardRotation=BoardRotation,
                HistoryError=HistoryError,
                ScheduleError=ScheduleError,
                LibraryError=LibraryError,
                LibraryStorageError=LibraryStorageError,
                LocalApiError=LocalApiError,
                native_rotation_publication=production_body(
                    root / "schedule_websocket.py",
                    "native_rotation_publication",
                    dict(
                        __package__="custom_components.vestahome",
                        ScheduleError=ScheduleError,
                        identity=identity,
                        decode=decode,
                        encode=encode_wire,
                    ),
                ),
            ),
        )
        user = SimpleNamespace(id="browser", is_admin=True)
        hass = SimpleNamespace(
            data={"owner": owner},
            config=SimpleNamespace(time_zone="UTC"),
            auth=SimpleNamespace(
                async_get_refresh_token=lambda _: SimpleNamespace(token_type="normal")
            ),
        )
        replies = []
        connection = SimpleNamespace(
            user=user,
            subscriptions={},
            refresh_token_id="browser",
            send_result=lambda _id, reply: replies.append(json.loads(reply["payload"])),
            send_error=lambda _id, code, _msg: replies.append(code),
        )
        return adapter, hass, connection, replies

    def schedule_client(self):
        adapter, hass, connection, replies = self.native_socket()

        async def send(request):
            count = len(replies)
            await adapter(
                hass,
                connection,
                dict(
                    id=count + 1,
                    type="vestahome/schedules",
                    payload=request if type(request) is str else encode_wire(request),
                ),
            )
            self.assertEqual(len(replies), count + 1)
            self.assertFalse(connection.subscriptions)
            return replies[-1]

        return send

    def rotation_change(self, page, size):
        definition = encode(self.rotation)
        entries = definition["definition"]["entries"]
        definition["definition"]["entries"] = [
            entries[index % 2] | {"id": str(uuid4())} for index in range(size)
        ]
        return dict(
            op="create",
            store_id=page["store_id"],
            generation=page["generation"],
            request_id=str(uuid4()),
            id=str(uuid4()),
            definition=dict(
                target_id="physical-note",
                local="2099-01-01T12:01",
                repeat="once",
                options={},
                message=definition,
            ),
        )

    async def check_large_schedule(self, size):
        send = self.schedule_client()
        audit = self.service.attribution_store = AttributionStore(
            self.store.path.with_name("attribution.sqlite3")
        )
        create = self.rotation_change(await send({"op": "list"}), size)
        self.assertGreater(len(encode_wire(create)), 16_384)
        self.assertLess(len(encode_wire(create).encode()), NATIVE_SCHEDULE_MAX_BYTES)
        saved = await send(create)
        self.assertIsInstance(saved, dict)
        edit = create | dict(
            op="edit",
            request_id=str(uuid4()),
            generation=saved["generation"],
            definition=create["definition"] | {"local": "2099-01-02T12:01"},
        )
        edited = await send(edit)
        self.assertIsInstance(edited, dict)
        self.assertEqual(edited["operation_id"], edit["request_id"])
        self.service.attribution_store = AttributionStore(audit.path)
        self.service._schedules = ScheduleStore(self.store.path)
        send = self.schedule_client()
        for operation in (create, edit):
            original = await send(original_reference(operation))
            self.assertEqual(original["operation_id"], operation["request_id"])
            self.assertEqual(original["original_outcome"], "committed")
            self.assertEqual(original["generation"], edited["generation"])
        current = await send(
            dict(
                op="get",
                store_id=create["store_id"],
                generation=edited["generation"],
                id=create["id"],
            )
        )
        self.assertEqual(current["entry"]["revision"], 2)
        self.assertEqual(current["entry"]["local"], edit["definition"]["local"])
        self.assertEqual(current["entry"]["message"], create["definition"]["message"])
        actor = await self.worker(
            partial(
                self.service.attribution_store.resolve,
                create["store_id"],
                "schedule_creator",
                create["id"],
            )
        )
        self.assertEqual(actor, ASSISTANT_ACTOR)
        self.assertEqual(len((await self.worker(self.store.snapshot))["receipts"]), 2)
        self.assertFalse(self.sent)

    async def test_note_schedule_fifty_entries(self):
        await self.check_large_schedule(50)

    async def test_note_schedule_maximum_entries(self):
        await self.check_large_schedule(120)

    async def test_flagship_schedule_fifty_entries(self):
        self.configure_flagship()
        await self.check_large_schedule(50)

    async def test_flagship_schedule_maximum_entries(self):
        self.configure_flagship()
        await self.check_large_schedule(120)

    async def test_native_schedule_validates_utf8_and_shape_before_any_change(self):
        send = self.schedule_client()
        audit = self.service.attribution_store = AttributionStore(
            self.store.path.with_name("attribution.sqlite3")
        )
        page = await send({"op": "list"})
        create = self.rotation_change(page, 50)
        raw = encode_wire(create)
        padded = raw + " " * (NATIVE_SCHEDULE_MAX_BYTES - len(raw.encode()))
        multi = raw.replace("physical-note", "physical-n\u00f6t\u00e9")
        multi += " " * (NATIVE_SCHEDULE_MAX_BYTES - len(multi.encode()))
        self.assertLess(len(multi) + 1, NATIVE_SCHEDULE_MAX_BYTES)
        # At the byte limit the non-ASCII target reaches domain validation.
        self.assertEqual(await send(multi), "invalid_schedule")
        duplicate = raw.replace('"repeat":"once"', '"repeat":"once","repeat":"once"')
        self.assertNotEqual(duplicate, raw)
        for bad in (multi + " ", padded + " ", raw[:-1], duplicate, create | {"actor": "fake"}):
            self.assertEqual(await send(bad), "invalid_schedule_request")
        self.assertEqual(await send(self.rotation_change(page, 121)), "invalid_schedule")
        self.assertEqual(await send({"op": "list"}), page)
        self.assertFalse(await self.worker(audit.snapshot))
        self.assertFalse((await self.worker(self.store.snapshot))["receipts"])
        self.assertFalse(self.sent)
        with patch.object(
            schedule_wire, "decode_request", wraps=schedule_wire.decode_request
        ) as decoded:
            saved = await send(padded)
        self.assertEqual(decoded.call_count, 1)
        self.assertEqual(saved["operation_id"], create["request_id"])

    async def test_native_schedule_rechecks_authority_before_large_commit(self):
        adapter, hass, connection, replies = self.native_socket()
        audit = self.service.attribution_store = AttributionStore(
            self.store.path.with_name("attribution.sqlite3")
        )
        page = await self.request({"op": "list"})
        create = self.rotation_change(page, 120)

        def revoke(_connection):
            connection.user.is_admin = False

        with patch.object(self.store, "_before_commit", side_effect=revoke):
            await adapter(
                hass,
                connection,
                {"id": 1, "type": "vestahome/schedules", "payload": encode_wire(create)},
            )
        self.assertEqual(replies, ["unauthorized"])
        self.assertFalse(connection.subscriptions)
        self.assertEqual(await self.request({"op": "list"}), page)
        self.assertFalse(await self.worker(audit.snapshot))
        self.assertFalse((await self.worker(self.store.snapshot))["receipts"])
        self.assertFalse(self.sent)

    async def test_native_websocket_uses_regular_ledger_and_refuses_shared_fallback(self):
        adapter, hass, connection, replies = self.native_socket()
        owner = hass.data["owner"]
        user = connection.user
        page = await self.request({"op": "list"})
        change = dict(
            op="create",
            store_id=page["store_id"],
            generation=page["generation"],
            request_id=str(uuid4()),
            id=str(uuid4()),
            definition=dict(
                target_id="physical-note",
                local="2099-01-01T12:01",
                repeat="once",
                options={},
                message=encode(self.rotation),
            ),
        )
        await adapter(
            hass,
            connection,
            {"id": 1, "type": "vestahome/schedules", "payload": json.dumps(change)},
        )
        self.assertEqual(replies[-1]["entries"][0]["target_id"], "physical-note")
        self.assertEqual(replies[-1]["operation_id"], change["request_id"])
        owner.connected_required = True
        await adapter(
            hass,
            connection,
            {"id": 2, "type": "vestahome/schedules", "payload": json.dumps(change)},
        )
        self.assertEqual(replies[-1], "connected_policy_required")
        self.assertEqual(len((await self.request({"op": "list"}))["entries"]), 1)
        self.assertEqual(self.sent, [])

        async def send(payload):
            await adapter(
                hass,
                connection,
                {"id": 3, "type": "vestahome/schedules", "payload": json.dumps(payload)},
            )
            return replies[-1]

        operation = str(uuid4())
        start = dict(
            op="rotation_start",
            target_id="physical-note",
            operation=operation,
            definition=encode(self.rotation)["definition"],
            confirmed=False,
        )
        self.assertEqual(await send(start), "connected_policy_required")
        owner.connected_required = False
        page = await self.request({"op": "list"})
        await self.request(
            dict(
                op="quiet",
                store_id=page["store_id"],
                generation=page["generation"],
                request_id=str(uuid4()),
                quiet=dict(
                    enabled=True, periods=[dict(enabled=True, start="11:00", end="13:00")] * 7
                ),
            )
        )
        self.assertEqual(await send(start), "quiet_hours")
        self.assertEqual(self.sent, [])
        started = await send(start | {"confirmed": True})
        self.assertEqual(started["original"], {"operation": operation, "state": "active"})
        self.assertEqual([strategy for _, strategy in self.sent], ["column"])
        original = {key: start[key] for key in ("target_id", "operation")}
        original["op"] = "rotation_start_original"
        self.assertEqual(await send(original), started)
        connection.user = SimpleNamespace(id="other-admin", is_admin=True)
        self.assertEqual(await send(original), "connected_unauthorized")
        connection.user = user
        self.assertEqual(await send(start | {"confirmed": True}), started)
        different = start["definition"] | {"duration_minutes": 25}
        self.assertEqual(await send(start | {"definition": different}), "stale_schedules")
        self.assertEqual(len(self.sent), 1)
        self.now += timedelta(minutes=5)
        self.elapsed = 5 * 600_000_000
        await self.scheduler.tick()
        self.assertEqual(len(self.sent), 1)
        self.assertEqual((await send(original))["original"]["state"], "blocked")
        operation = str(uuid4())
        self.assertEqual(
            (await send(start | {"operation": operation, "confirmed": True}))["original"]["state"],
            "active",
        )
        active = await send(dict(op="rotation_active", target_id="physical-note"))
        reviewed = active["original"]
        stop = dict(
            op="rotation_stop",
            target_id="physical-note",
            operation=operation,
            revision=reviewed["revision"],
        )
        self.assertEqual(
            await send(stop | {"revision": reviewed["revision"] + 1}), "rotation_original_changed"
        )
        self.assertEqual((await send(stop))["original"]["state"], "interrupted")
        retained = await send(
            dict(op="rotation_stop_original", target_id="physical-note", operation=operation)
        )
        self.assertEqual(retained["original"], {"operation": operation, "state": "interrupted"})
        self.now += timedelta(minutes=5)
        self.elapsed += 5 * 600_000_000
        await self.scheduler.tick()
        self.assertEqual(len(self.sent), 2)
