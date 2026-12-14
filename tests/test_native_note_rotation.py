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

from custom_components.vestahome.domain.history import HistoryError, identity
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage
from custom_components.vestahome.domain.publication_content import decode, encode, product
from custom_components.vestahome.domain.rotation_execution import RunStatus, SlotOutcome
from custom_components.vestahome.domain.rotation_sources import CAPTURED_NOTE_SOURCE_ID
from custom_components.vestahome.domain.rotations import (
    BoardRotation,
    RotationEntry,
    RotationTransition,
)
from custom_components.vestahome.domain.scheduling import ScheduleError, definition
from custom_components.vestahome.errors import DeliveryUncertain, LocalApiError
from custom_components.vestahome.frontend_targets import shared_execution_required
from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.library_installation import InstallationRepository
from custom_components.vestahome.library_service import LibraryService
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
    decode_request,
    dispatch,
    validate_request,
)
from custom_components.vestahome.schedule_wire import encode as encode_wire
from tests.test_gateway_guarded_ledger import PollingWorkerLoop
from tests.test_schedule_authority import production_body


class NativeNoteRotationTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop

    async def asyncSetUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.addCleanup(self.pool.shutdown)
        self.store = ScheduleStore(root / "schedules.sqlite3")
        repository = InstallationRepository(root / "content" / "library.sqlite3")
        await self.worker(self.store.initialize)
        self.service = LibraryService(repository, self.worker, schedules=self.store)
        self.addAsyncCleanup(self.service.async_close)
        await self.service.async_start()
        self.sent = []
        self.action_slots = []
        self.uncertain = False
        self.visible = True
        self.shared = False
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
            direct_note_allowed=lambda: not self.shared,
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
                    CAPTURED_NOTE_SOURCE_ID,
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

    async def test_native_schedule_receipt_and_elapsed_slots(self):
        change, page = await self.create(repeat="daily")
        original = await self.request({"op": "original", "request": change})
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

    async def test_flagship_recovery_uses_exact_current_without_replay(self):
        self.configure_flagship()
        await self.test_uncertain_original_requires_matching_review_and_never_resends()

    async def test_flagship_stop_uses_the_same_authorized_runtime(self):
        self.configure_flagship()
        await self.test_direct_note_stop_service_interrupts_the_exact_runtime()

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
            self.shared = True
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
        self.shared = True
        self.now += timedelta(minutes=5)
        self.elapsed = 5 * 600_000_000
        await self.scheduler.tick()
        self.assertEqual(len(self.sent), 1)

    async def test_note_delivery_can_settle_after_direct_authority_retires(self):
        publish = self.target._async_publish_captured

        async def retire_after_delivery(*args, **kwargs):
            await publish(*args, **kwargs)
            self.shared = True

        self.target._async_publish_captured = retire_after_delivery
        change, _ = await self.create()
        await self.scheduler.tick()
        self.now += timedelta(minutes=1)
        await self.scheduler.tick()
        run_id = next(iter(self.native.runtime.clocks.values()))[0]
        original = await self.scheduler.call(self.native.store.original, run_id)
        self.assertEqual(original.last.outcome, SlotOutcome.PUBLISHED)
        self.assertEqual(len(self.sent), 1)
        receipt = await self.request({"op": "original", "request": change})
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

    async def test_direct_note_stop_service_interrupts_the_exact_runtime(self):
        root = Path(__file__).parents[1] / "custom_components/vestahome"
        entry = SimpleNamespace(entry_id="physical-note")
        library = SimpleNamespace(
            connected_library=None,
            scheduler=self.scheduler,
            service=self.service,
            _stop_task=None,
        )
        hass = SimpleNamespace(data={"owner": library})
        user = SimpleNamespace(is_admin=False, is_active=True)

        async def read_user(_):
            return user

        hass.auth = SimpleNamespace(async_get_user=read_user)
        execute = production_body(
            root / "native_actions.py",
            "execute",
            dict(
                __package__="custom_components.vestahome",
                SERVICES={"stop_rotation"},
                LibraryError=LibraryError,
                uuid4=uuid4,
            ),
        )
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
            self.assertEqual((await execute(hass, call))["outcome"], "stopped")
            self.assertEqual((await execute(hass, call))["outcome"], "idle")
        self.assertEqual(
            await self.native.original(entry.entry_id, operation, actor, lambda: None),
            {"operation": operation, "state": "interrupted"},
        )
        self.assertEqual(len(self.sent), 1)

    async def test_native_websocket_uses_regular_ledger_and_refuses_shared_fallback(self):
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
                NATIVE_SCHEDULE_MAX_BYTES=NATIVE_SCHEDULE_MAX_BYTES,
                ASSISTANT_ACTOR=ASSISTANT_ACTOR,
                shared_execution_required=shared_execution_required,
                decode_request=decode_request,
                validate_request=validate_request,
                decode=decode,
                encode=encode_wire,
                definition=definition,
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
