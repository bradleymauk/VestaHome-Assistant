"""Real temporary SQLite and injected providers; sockets/HA are never used."""

import asyncio
import json
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from functools import partial
from pathlib import Path
from unittest.mock import patch
from uuid import UUID, uuid4

from custom_components.vestahome import content_backup, rotation_run_records
from custom_components.vestahome.connected_library_authority import ConnectedAuthority, ServerActor
from custom_components.vestahome.connected_library_repository import ConnectedLibraryRepository
from custom_components.vestahome.connected_library_wire import dispatch
from custom_components.vestahome.connected_role_store import ConnectedRoleStore
from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.history import HistoryError
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.domain.rotation_execution import (
    RunError,
    RunRecord,
    RunStatus,
    SlotOutcome,
)
from custom_components.vestahome.domain.rotations import (
    TICKS_PER_MINUTE,
    BoardRotation,
    RotationEntry,
    RotationTiming,
)
from custom_components.vestahome.history_installation import HistoryInstallation
from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.library_installation import InstallationRepository
from custom_components.vestahome.rotation_run_records import (
    RETAINED_TERMINAL_PAYLOADS,
    RotationConflict,
    RotationOriginalArchived,
    RotationRuns,
    insert_run,
)
from custom_components.vestahome.rotation_runtime import RotationRuntime, RotationSourceUnavailable
from tests.rotation_evidence import recent_runs
from tests.test_connected_library import Fence, live
from tests.test_gateway_guarded_ledger import PollingWorkerLoop


class RotationRuntimeFixture:
    """Share installed-schema storage setup across runtime and native HA tests."""

    loop_factory = PollingWorkerLoop

    async def asyncSetUp(self):
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.executor = self.enterContext(ThreadPoolExecutor(max_workers=1))
        self.path = directory / "content" / "library.sqlite3"
        self.ticks, self.sent = 0, []
        # Preparing several SQLite stores and three committed Boards can exceed
        # one operation's budget on hosted Windows. Keep the runtime bound below.
        await PollingWorkerLoop.wait_for_storage(self.executor.submit(self.prepare))
        self.runtime = RotationRuntime(
            self.store, self.call, self.publish, self.authorize, monotonic_ticks=lambda: self.ticks
        )
        self.run = RunRecord(
            uuid4(),
            uuid4(),
            "computer:synthetic",
            uuid4(),
            "Synthetic rotation",
            BoardRotation(
                tuple(
                    RotationEntry(uuid4(), UUID(row.id), LogicalMessage.blank())
                    for row in self.items
                ),
                RotationTiming(5, 25),
            ),
            datetime(2026, 10, 31, tzinfo=UTC),
        )

    def prepare(self):
        installation = InstallationRepository(self.path)
        installation.validate_startup()
        self.library = installation.repository
        self.authority = ConnectedAuthority(
            ConnectedRoleStore(self.path.with_name("roles.sqlite3"))
        )
        self.actor = ServerActor(None, "runtime-admin", "runtime-browser", True)
        self.items = tuple(
            self.change(
                "create",
                {
                    "name": name,
                    "category_id": SAVED_CATEGORY_ID,
                    "message": LogicalMessage.blank().to_data(),
                },
            )
            for name in ("One", "Two", "Three")
        )
        self.store = RotationRuns(
            self.transaction,
            lambda records, _run: {
                UUID(row[0])
                for row in records.connection.execute("SELECT id FROM items WHERE trashed=0")
            },
        )

    def transaction(self, operation, *, write=False, repository=None, before_commit=None):
        return (repository or self.library)._native_rotation_transaction(
            lambda catalog: operation(catalog.records),
            write=write,
            admission=live,
            before_commit=before_commit,
        )

    def history_sql(self, statement, values=()):
        with closing(
            sqlite3.connect(self.path.with_name("publication.sqlite3"), autocommit=True)
        ) as connection:
            return connection.execute(statement, values).fetchone()

    def change(self, command, arguments):
        def send(request):
            return json.loads(
                dispatch(self.library, self.authority, self.actor, json.dumps(request), Fence())
            )["result"]

        policy = send({"version": 2, "op": "policy"})
        intent = {
            "version": 2,
            "collection": policy["collection"],
            "generation": policy["generation"],
            "command": command,
            "arguments": arguments,
        }
        token = send(intent | {"op": "prepare"})["token"]
        ((identity, _revision),) = send(
            intent | {"op": "execute", "token": token, "confirmed": True}
        )["references"]
        return self.transaction(lambda records: records.item(identity), write=False)

    def delete(self, identity, revision):
        return self.change("delete", {"identity": identity, "revision": str(revision)})

    def restore(self, identity, revision):
        return self.change("restore", {"identity": identity, "revision": str(revision)})

    async def call(self, method, *args, **kwargs):
        future = self.executor.submit(method, *args, **kwargs)
        return await PollingWorkerLoop.wait_for_storage(future, timeout=5)

    async def authorize(self, _run):
        return True

    async def publish(self, run, slot):
        self.sent.append(
            (run.publisher, slot.slot, run.definition.entries[slot.entry_index].board_id)
        )

    async def asyncTearDown(self):
        await self.runtime.close()


class RotationRuntimeTests(RotationRuntimeFixture, unittest.IsolatedAsyncioTestCase):
    async def test_cancel_after_ack_drains_settlement_before_releasing_target(self):
        entered, release = asyncio.Event(), asyncio.Event()
        events = []

        async def publish(run, slot):
            await self.publish(run, slot)
            return lambda: events.append(run.id)

        async def call(method, *args, **kwargs):
            if method == self.store.settle:
                entered.set()
                await release.wait()
            return await self.call(method, *args, **kwargs)

        self.runtime.publish, self.runtime.call = publish, call
        request = asyncio.create_task(self.runtime.start(self.run))
        try:
            await asyncio.wait_for(entered.wait(), 5)
            request.cancel()
            await asyncio.sleep(0)
            self.assertFalse(request.done())
            self.assertTrue(self.runtime.gate(self.run.target).locked())
            self.assertEqual(events, [])
        finally:
            release.set()
            with self.assertRaises(asyncio.CancelledError):
                await request
        recovered = await self.runtime.start(self.run)
        self.assertEqual(recovered.last.outcome, SlotOutcome.PUBLISHED)
        self.assertEqual(events, [self.run.id])
        self.assertEqual(len(self.sent), 1)

    async def test_lost_settlement_reply_recovers_exact_delivery_before_notifying(self):
        events, attempts, original_checks = [], [], []

        async def publish(run, slot):
            await self.publish(run, slot)
            return lambda: events.append(run.id)

        async def call(method, *args, **kwargs):
            result = await self.call(method, *args, **kwargs)
            if method == self.store.settle:
                attempts.append(result.last.outcome)
                if len(attempts) == 1:
                    self.assertEqual(events, [])
                    raise TimeoutError("Synthetic lost SQLite worker reply.")
            elif method == self.store.confirmed_claim:
                original_checks.append((result.id, result.last.slot))
            return result

        self.runtime.publish, self.runtime.call = publish, call
        delivered = await self.runtime.start(self.run)
        recovered = await self.runtime.start(self.run)
        self.assertEqual(delivered, recovered)
        self.assertEqual(delivered.last.outcome, SlotOutcome.PUBLISHED)
        self.assertEqual(delivered.publisher, self.run.publisher)
        self.assertEqual(attempts, [SlotOutcome.PUBLISHED])
        self.assertEqual(original_checks, [(delivered.id, delivered.last.slot)])
        self.assertEqual(events, [self.run.id])
        self.assertEqual(len(self.sent), 1)
        rows = await self.call(
            self.transaction,
            lambda records: records.connection.execute(
                "SELECT run FROM rotation_delivery_feed WHERE sequence > 0"
            ).fetchall(),
            write=False,
        )
        self.assertEqual(rows, [(str(self.run.id),)])

    async def test_post_claim_authority_failure_settles_blocked_before_provider_dispatch(
        self,
    ):
        async def authorize(run):
            if run.last is not None and run.last.outcome == SlotOutcome.CLAIMED:
                raise RuntimeError("Synthetic authority loss.")
            return True

        self.runtime.authorize = authorize
        with self.assertRaisesRegex(RuntimeError, "Synthetic authority loss"):
            await self.runtime.start(self.run)
        original = await self.call(self.store.original, self.run.id)
        self.assertEqual(
            (original.status, original.last.outcome), (RunStatus.BLOCKED, SlotOutcome.BLOCKED)
        )
        self.assertEqual(self.sent, [])

    async def test_activity_reports_verified_run_lifecycle_without_replaying_originals(self):
        events = []
        self.runtime.activity = lambda run, status: events.append((run.id, status))
        await self.runtime.start(self.run)
        self.assertEqual(events, [(self.run.id, "started")])
        await self.runtime.start(self.run)
        self.assertEqual(len(events), 1)
        self.ticks = 25 * TICKS_PER_MINUTE
        await self.runtime.tick()
        self.assertEqual(events[-1], (self.run.id, "completed"))
        self.assertFalse(self.runtime.activity_runs)

    async def test_activity_failure_cannot_prevent_rotation_publication(self):
        def failing(_run, _status):
            raise RuntimeError("Synthetic Activity failure")

        self.runtime.activity = failing
        await self.runtime.start(self.run)
        self.assertEqual(len(self.sent), 1)

    async def test_color_field_new_run_is_refused_and_retained_original_lookup_never_dispatches(
        self,
    ):
        import hashlib

        from custom_components.vestahome.domain import rotation_run_json
        from custom_components.vestahome.domain.connected_access import COLOR_FIELD

        invalid = replace(
            self.run,
            definition=BoardRotation(
                tuple(
                    replace(entry, board_id=UUID(COLOR_FIELD))
                    for entry in self.run.definition.entries
                )
            ),
        )
        with self.assertRaises(RunError):
            await self.runtime.start(invalid)
        self.assertIsNone(await self.call(self.store.original, invalid.id))
        retained = replace(invalid, revision=1, status=RunStatus.INTERRUPTED)

        def restore(records):
            insert_run(
                records,
                retained,
                hashlib.sha256(rotation_run_json.to_json(invalid).encode()).digest(),
            )

        await self.call(self.store._write, restore)
        original = await self.runtime.start(invalid)
        self.assertEqual(original, retained)
        await self.runtime.tick()
        self.assertEqual(self.sent, [])
        await self.call(self.library.validate_startup)

    async def test_claims_skip_elapsed_slots_and_restore_cannot_reenroll_a_source(self):
        await self.runtime.start(self.run)
        await self.runtime.start(self.run)
        self.assertEqual(len(self.sent), 1)
        self.ticks = 5 * TICKS_PER_MINUTE
        await self.runtime.tick()
        deleted = await self.call(self.delete, self.items[1].id, self.items[1].revision)
        self.ticks = 10 * TICKS_PER_MINUTE
        await self.runtime.tick()
        await self.call(self.restore, deleted.id, deleted.revision)
        self.ticks = 20 * TICKS_PER_MINUTE
        await self.runtime.tick()
        self.assertEqual(len(self.sent), 4)
        self.assertEqual(self.sent[-1][2], UUID(self.items[2].id))
        self.assertTrue(all(row[0] == "computer:synthetic" for row in self.sent))
        self.ticks = 25 * TICKS_PER_MINUTE
        await self.runtime.tick()
        self.assertEqual(
            (await self.call(self.store.original, self.run.id)).status, RunStatus.COMPLETED
        )
        await self.call(self.library.validate_startup)

    async def test_one_occurrence_is_readable_but_cannot_admit_a_new_run(self):
        run = replace(self.run, definition=BoardRotation(self.run.definition.entries[:1]))
        from custom_components.vestahome.domain import rotation_run_json

        self.assertEqual(rotation_run_json.from_json(rotation_run_json.to_json(run)), run)
        with self.assertRaises(RunError):
            await self.runtime.start(run)
        self.assertIsNone(await self.call(self.store.original, run.id))
        self.assertEqual(self.sent, [])

    async def test_deletion_termination_archives_payloads_and_preserves_original_receipts(self):
        identities = []
        for _ in range(RETAINED_TERMINAL_PAYLOADS):
            completed = replace(self.run, id=uuid4())
            identities.append(completed.id)
            await self.call(self.store.admit, completed)
            await self.call(self.store.end, completed.id, RunStatus.COMPLETED)
        active = replace(self.run, definition=BoardRotation(self.run.definition.entries[:2]))
        await self.call(self.store.admit, active)
        await self.call(self.delete, self.items[1].id, self.items[1].revision)
        projected = await self.call(self.store.original, active.id)
        self.assertEqual(projected.status, RunStatus.INTERRUPTED)
        self.assertIsNone(await self.call(self.store.active_status, active.target))
        await self.call(self.delete, self.items[0].id, self.items[0].revision)
        self.assertEqual(await self.call(self.store.original, active.id), projected)
        # The Library commit leaves execution rows untouched. The next execution
        # write folds terminal status into its own retention transaction.
        await self.call(self.store.end, active.id, RunStatus.COMPLETED)
        count = await self.call(
            lambda: self.transaction(
                lambda records: records.connection.execute(
                    "SELECT COUNT(*) FROM rotation_runs"
                ).fetchone()[0],
                write=False,
            )
        )
        self.assertEqual(count, RETAINED_TERMINAL_PAYLOADS)
        with self.assertRaises(RotationOriginalArchived) as original:
            await self.call(self.store.original, identities[0])
        self.assertEqual(original.exception.original[0], str(identities[0]))
        self.assertEqual(await self.call(self.store.original, active.id), projected)
        self.assertEqual(self.sent, [])
        await self.call(self.library.validate_startup)

    async def test_deletion_during_claim_drains_ack_or_preserves_uncertainty_without_replay(self):
        run = replace(self.run, definition=BoardRotation(self.run.definition.entries[:2]))
        entered, release = asyncio.Event(), asyncio.Event()

        async def publish(current, slot):
            entered.set()
            await release.wait()
            await self.publish(current, slot)

        self.runtime.publish = publish
        start = asyncio.create_task(self.runtime.start(run))
        try:
            await asyncio.wait_for(entered.wait(), 5)
            deleted = await self.call(self.delete, self.items[1].id, self.items[1].revision)
            self.assertEqual(
                (await self.call(self.store.original, run.id)).last.outcome, SlotOutcome.CLAIMED
            )
        finally:
            release.set()
        result = await start
        self.assertEqual(result.status, RunStatus.INTERRUPTED)
        self.assertEqual(result.last.outcome, SlotOutcome.PUBLISHED)
        await self.call(self.restore, deleted.id, deleted.revision)
        self.ticks = 5 * TICKS_PER_MINUTE
        await self.runtime.tick()
        self.assertEqual(len(self.sent), 1)
        self.assertEqual((await self.runtime.start(run)).status, RunStatus.INTERRUPTED)
        await self.call(self.library.validate_startup)

    async def test_deletion_during_unknown_delivery_keeps_the_target_hold(self):
        run = replace(self.run, definition=BoardRotation(self.run.definition.entries[:2]))

        async def publish(_run, _slot):
            await self.call(self.delete, self.items[1].id, self.items[1].revision)
            raise RunError()

        self.runtime.publish = publish
        with self.assertRaises(RunError):
            await self.runtime.start(run)
        original = await self.call(self.store.original, run.id)
        self.assertEqual(original.status, RunStatus.UNCERTAIN)
        self.assertEqual(original.last.outcome, SlotOutcome.UNCERTAIN)
        await self.runtime.tick()
        self.assertEqual(self.sent, [])
        await self.call(self.library.validate_startup)

    async def test_due_guard_runs_after_target_wait_and_is_not_retained_for_later_slots(self):
        entered, release = asyncio.Event(), asyncio.Event()

        async def publish(run, slot):
            if slot.slot == 0:
                entered.set()
                await release.wait()
            await self.publish(run, slot)

        self.runtime.publish = publish
        first = asyncio.create_task(self.runtime.start(self.run))
        await entered.wait()

        def late():
            raise RunError("late")

        incoming = replace(self.run, id=uuid4())
        second = asyncio.create_task(self.runtime.start(incoming, scheduled=True, admission=late))
        try:
            with self.assertRaises(RotationConflict):
                await self.runtime.start(replace(incoming, group=uuid4()), scheduled=True)
            self.assertFalse(second.done())
        finally:
            release.set()
            await first
        with self.assertRaisesRegex(RunError, "late"):
            await second
        self.assertEqual((await self.call(self.store.active, self.run.target)).id, self.run.id)
        self.assertIsNone(await self.call(self.store.original, incoming.id))
        self.ticks = 5 * TICKS_PER_MINUTE
        await self.runtime.tick()
        self.assertEqual(len(self.sent), 2)

    async def test_restart_retains_unknown_claim_and_never_replays_or_bypasses_it(self):
        await self._check_restart()

    async def test_slow_target_cannot_delay_another_target_or_escape_parent_ownership(self):
        release, entered, other_sent = asyncio.Event(), asyncio.Event(), asyncio.Event()
        other = replace(self.run, id=uuid4(), target=uuid4())

        async def publish(run, slot):
            if run.id == self.run.id and slot.slot == 1:
                entered.set()
                await release.wait()
            await self.publish(run, slot)
            if run.id == other.id and slot.slot == 1:
                other_sent.set()

        self.runtime.publish = publish
        await self.runtime.start(self.run)
        await self.runtime.start(other)
        self.ticks = 5 * TICKS_PER_MINUTE
        task = asyncio.create_task(self.runtime.tick())
        try:
            async with asyncio.timeout(2):
                await entered.wait()
                await other_sent.wait()
            self.assertFalse(task.done())
        finally:
            release.set()
            await task
        self.assertEqual(len(self.sent), 4)

    async def test_failed_rotation_does_not_block_unrelated_schedules_or_run_its_own(self):
        from unittest.mock import patch

        other = uuid4()
        self.runtime.clocks[self.run.target] = (self.run.id, 0)
        executed = []

        async def fail(*_args):
            raise OSError("synthetic target failure")

        async def observe(target, advance):
            if advance is not None:
                await advance()
            executed.append(target)

        with patch.object(self.runtime, "_tick_target", fail), self.assertRaises(RunError):
            await self.runtime.tick(
                {
                    self.run.target: lambda advance: observe(self.run.target, advance),
                    other: lambda advance: observe(other, advance),
                }
            )
        self.assertEqual(executed, [other])

    async def test_preflight_skip_retires_source_even_when_available_again(self):
        skipped = self.run.definition.entries[0].board_id
        attempts = []

        async def publish(run, slot):
            attempts.append(run.definition.entries[slot.entry_index].board_id)
            if len(attempts) == 1:
                raise RotationSourceUnavailable()
            await self.publish(run, slot)

        self.runtime.publish = publish
        result = await self.runtime.start(self.run)
        self.assertEqual(result.last.outcome, SlotOutcome.SKIPPED)
        for minute in (5, 10, 15, 20):
            self.ticks = minute * TICKS_PER_MINUTE
            await self.runtime.tick()
        self.assertNotIn(skipped, attempts[1:])
        await self.call(self.library.validate_startup)
        single_source = replace(
            self.run,
            id=uuid4(),
            target=uuid4(),
            definition=BoardRotation(
                (
                    self.run.definition.entries[0],
                    replace(self.run.definition.entries[0], id=uuid4()),
                ),
                self.run.definition.timing,
            ),
        )
        attempts.clear()
        result = await self.runtime.start(single_source)
        self.assertEqual(result.status, RunStatus.EMPTY)
        self.assertEqual(result.last.outcome, SlotOutcome.SKIPPED)
        await self.call(self.library.validate_startup)

    async def _check_restart(self):
        await self.call(self.store.admit, self.run)
        claimed = await self.call(self.store.claim, self.run.id, 0)
        reopened = ConnectedLibraryRepository(self.path, self.library.text)
        await self.call(reopened.validate_startup)

        row = await self.call(
            self.transaction,
            lambda records: records.connection.execute(
                "SELECT r.revision, s.slot, s.entry_id, s.outcome "
                "FROM rotation_runs r JOIN rotation_run_slots s ON s.run_id=r.id WHERE r.id=?",
                (str(self.run.id),),
            ).fetchone(),
            repository=reopened,
        )
        self.assertEqual(row, (claimed.revision, 0, str(claimed.last.entry), "claimed"))
        reopened_store = RotationRuns(
            partial(self.transaction, repository=reopened), self.store.available
        )
        resumed = RotationRuntime(reopened_store, self.call, self.publish, self.authorize)
        self.addAsyncCleanup(resumed.close)
        await resumed.initialize()
        result = await resumed.start(self.run)
        self.assertEqual(result.status, RunStatus.UNCERTAIN)
        self.assertEqual(result.last, claimed.last)
        self.assertEqual(self.sent, [])
        with self.assertRaises(RunError):
            await resumed.start(replace(self.run, id=uuid4()))
        with self.assertRaises(RunError):
            await resumed.publish_single(
                self.run.target, self.run.group, lambda: self.publish(self.run, result.last)
            )
        self.assertEqual(self.sent, [])

    async def test_missing_immutable_definition_closes_startup_readiness(self):
        await self.runtime.start(self.run)
        (payload,) = await self.call(
            self.history_sql,
            "DELETE FROM rotation_run_definitions WHERE run_id=? RETURNING payload",
            (str(self.run.id),),
        )
        try:
            reopened = HistoryInstallation(self.path.with_name("publication.sqlite3"))
            with self.assertRaisesRegex(HistoryError, "invalid_history_store"):
                await self.call(reopened.validate_startup)
            with self.assertRaisesRegex(HistoryError, "history_not_admitted"):
                await self.call(lambda: reopened.repository)
        finally:
            await self.call(
                self.history_sql,
                "INSERT INTO rotation_run_definitions VALUES(?,?)",
                (str(self.run.id), payload),
            )

    async def test_missing_registered_rotation_history_never_becomes_an_empty_original_store(self):
        await self.runtime.start(self.run)
        original = await self.call(self.store.original, self.run.id)
        self.assertEqual(len(self.sent), 1)

        def move_registered_store_and_read_original():
            files = (
                self.path.with_name("publication.sqlite3"),
                self.path.with_name("publication.sqlite3.registered"),
            )
            held_files = tuple(path.with_name(path.name + ".held") for path in files)
            for path, held in zip(files, held_files, strict=True):
                path.rename(held)
            try:
                reopened = ConnectedLibraryRepository(self.path, self.library.text)
                reopened.validate_startup()
                store = RotationRuns(
                    partial(self.transaction, repository=reopened), self.store.available
                )
                with self.assertRaisesRegex(LibraryStorageError, "rotation_history_unavailable"):
                    store.original(self.run.id)
                self.assertFalse(any(path.exists() for path in files))
            finally:
                for path, held in zip(files, held_files, strict=True):
                    held.rename(path)
            restored = ConnectedLibraryRepository(self.path, self.library.text)
            restored.validate_startup()
            return RotationRuns(
                partial(self.transaction, repository=restored), self.store.available
            ).original(self.run.id)

        self.assertEqual(await self.call(move_registered_store_and_read_original), original)
        self.assertEqual(len(self.sent), 1)

    async def test_claim_and_settlement_write_only_execution_rows(self):
        await self.call(self.store.admit, self.run)
        statements = []

        def traced(operation, *, write):
            def observe(records):
                connection = records.connection
                connection.set_trace_callback(statements.append)
                try:
                    return operation(records)
                finally:
                    connection.set_trace_callback(None)

            return self.transaction(observe, write=write)

        store = RotationRuns(traced, self.store.available)
        claim = await self.call(store.claim, self.run.id, 0)
        settled = await self.call(store.settle, self.run.id, 0, SlotOutcome.PUBLISHED, claim=claim)
        mutations = [
            statement for statement in statements if statement.startswith(("INSERT", "UPDATE"))
        ]
        self.assertTrue(any("rotation_run_slots" in statement for statement in mutations))
        self.assertTrue(any("rotation_runs" in statement for statement in mutations))
        self.assertFalse(any("rotation_run_definitions" in statement for statement in mutations))
        self.assertEqual(settled.definition, self.run.definition)
        self.assertEqual(settled.last.outcome, SlotOutcome.PUBLISHED)

    async def test_uncertain_acknowledgement_is_revision_bound_and_never_resends(self):
        await self.call(self.store.admit, self.run)
        await self.call(self.store.claim, self.run.id, 0)
        await self.runtime.initialize()
        original = await self.call(self.store.original, self.run.id)
        with self.assertRaises(RunError):
            await self.runtime.acknowledge(
                replace(original, revision=original.revision - 1), original.group
            )
        with self.assertRaises(RunError):
            await self.runtime.acknowledge(original, uuid4())
        await self.runtime.acknowledge(original, original.group)
        acknowledged = await self.call(self.store.original, original.id)
        self.assertEqual(acknowledged.status, RunStatus.ACKNOWLEDGED)
        self.assertEqual(acknowledged.last.outcome, SlotOutcome.UNCERTAIN)
        await self.runtime.start(self.run)
        self.assertEqual(self.sent, [])
        await self.runtime.start(replace(self.run, id=uuid4()))
        self.assertEqual(len(self.sent), 1)

    async def test_cross_user_scheduled_conflict_and_exact_manual_override(self):
        await self.runtime.start(self.run)
        incoming = replace(self.run, id=uuid4(), group=uuid4())
        with self.assertRaises(RotationConflict):
            await self.runtime.start(incoming, scheduled=True)
        self.assertEqual(len(self.sent), 1)
        incoming = replace(incoming, id=uuid4())
        with self.assertRaises(RotationConflict):
            await self.runtime.start(incoming, self.run.id)
        with self.assertRaises(RotationConflict):
            await self.runtime.start(incoming, uuid4(), confirmed=True)
        await self.runtime.start(incoming, self.run.id, confirmed=True)
        self.assertEqual(len(self.sent), 2)
        calls = []

        async def single():
            calls.append(True)

        await self.runtime.publish_single(incoming.target, incoming.group, single)
        self.ticks = 10 * TICKS_PER_MINUTE
        await self.runtime.tick()
        self.assertEqual(len(self.sent), 2)
        self.assertEqual(calls, [True])
        self.assertEqual(
            (await self.call(self.store.original, incoming.id)).status, RunStatus.REPLACED
        )

    async def test_shutdown_drains_claim_settlement_before_the_borrowed_store_closes(self):
        entered = asyncio.Event()

        async def hanging(_run, _slot):
            entered.set()
            await asyncio.Event().wait()

        self.runtime.publish = hanging
        task = asyncio.create_task(self.runtime.start(self.run))
        await entered.wait()
        await self.runtime.close()
        self.assertTrue(task.cancelled())
        result = await self.call(self.store.original, self.run.id)
        self.assertEqual(result.status, RunStatus.UNCERTAIN)
        self.assertEqual(result.last.outcome, SlotOutcome.UNCERTAIN)
        await self.runtime.close()

    async def test_acknowledged_slot_remains_published_when_the_observer_fails(self):
        def fail():
            raise RuntimeError("Synthetic observer failure")

        async def publish(run, slot):
            await self.publish(run, slot)
            return fail

        self.runtime.publish = publish
        with self.assertLogs("custom_components.vestahome.rotation_runtime", level="ERROR"):
            result = await self.runtime.start(self.run)
        self.assertEqual(result.last.outcome, SlotOutcome.PUBLISHED)
        original = await self.call(self.store.original, self.run.id)
        self.assertEqual(original.last.outcome, SlotOutcome.PUBLISHED)
        await self.runtime.tick()
        self.assertEqual(len(self.sent), 1)
        with self.assertRaises(RunError):
            await self.runtime.start(replace(self.run, name="Different request"))

    async def test_payload_archive_and_sqlite_backup_preserve_originals_without_replay(self):
        await self.call(self.store.admit, self.run)
        await self.call(self.store.claim, self.run.id, 0)
        await self.call(self.store.interrupt)
        oldest = None
        for index in range(RETAINED_TERMINAL_PAYLOADS + 2):
            candidate = replace(
                self.run,
                id=uuid4(),
                target=uuid4(),
                started_utc=self.run.started_utc + timedelta(minutes=index + 1),
            )
            oldest = oldest or candidate
            await self.call(self.store.admit, candidate)
            await self.call(self.store.claim, candidate.id, 0)
            await self.call(self.store.settle, candidate.id, 0, SlotOutcome.PUBLISHED)
            await self.call(self.store.end, candidate.id, RunStatus.COMPLETED)
        self.assertEqual(
            len(await self.call(recent_runs, self.store, 1000)), RETAINED_TERMINAL_PAYLOADS + 1
        )
        self.assertEqual((await self.call(recent_runs, self.store, 1))[0].id, candidate.id)
        for sql, index in (
            (
                "SELECT id FROM rotation_runs ORDER BY started_utc DESC,id LIMIT 1",
                "rotation_runs_recent",
            ),
            ("SELECT id FROM rotation_runs WHERE status='active'", "rotation_runs_open"),
            (
                "SELECT at_utc FROM rotation_run_slots WHERE run_id='sample' "
                "AND outcome='published' ORDER BY slot LIMIT 1",
                "rotation_run_slots_published",
            ),
        ):
            plan = await self.call(
                self.transaction,
                lambda records, sql=sql: records.connection.execute(
                    "EXPLAIN QUERY PLAN " + sql
                ).fetchall(),
                write=False,
            )
            self.assertTrue(any(index in detail for _, _, _, detail in plan), plan)
        with self.assertRaises(RotationOriginalArchived) as expired:
            await self.call(self.store.original, oldest.id)
        self.assertEqual(expired.exception.original[0], str(oldest.id))
        self.assertIsNone(
            await self.call(
                self.transaction,
                lambda records: records.connection.execute(
                    "SELECT 1 FROM rotation_run_slots WHERE run_id=? UNION ALL "
                    "SELECT 1 FROM rotation_run_definitions WHERE run_id=?",
                    (str(oldest.id), str(oldest.id)),
                ).fetchone(),
            )
        )
        with self.assertRaises(RotationOriginalArchived):
            await self.call(self.store.admit, oldest)
        backup = self.path.parent.parent / "backup"
        await self.call(content_backup.backup, self.path.parent, backup)
        recovered = ConnectedLibraryRepository(backup / self.path.name, self.library.text)
        await self.call(recovered.validate_startup)
        restored = RotationRuns(
            partial(self.transaction, repository=recovered), self.store.available
        )
        runtime = RotationRuntime(restored, self.call, self.publish, self.authorize)
        try:
            await runtime.initialize()
            await runtime.tick()
            self.assertEqual(self.sent, [])
            self.assertEqual(
                (await self.call(restored.original, self.run.id)).status, RunStatus.UNCERTAIN
            )
            with self.assertRaises(RotationOriginalArchived):
                await runtime.start(oldest)
        finally:
            await runtime.close()

    async def test_startup_reuses_a_run_decode_only_within_one_snapshot(self):
        await self.runtime.start(self.run)
        history = self.library._rotation_history()
        with patch.object(
            rotation_run_records, "_decode_record", wraps=rotation_run_records._decode_record
        ) as decode:
            await self.call(history.validate_startup)
            self.assertEqual(decode.call_count, 1)
            await self.call(history.validate_startup)
            self.assertEqual(decode.call_count, 2)

    async def test_scalar_projection_corruption_is_rejected_at_startup(self):
        await self.runtime.start(self.run)
        await self.call(self.history_sql, "UPDATE rotation_runs SET target=?", (str(uuid4()),))
        reopened = HistoryInstallation(self.path.with_name("publication.sqlite3"))
        with self.assertRaisesRegex(HistoryError, "invalid_history_store"):
            await self.call(reopened.validate_startup)
        with self.assertRaisesRegex(HistoryError, "history_not_admitted"):
            await self.call(lambda: reopened.repository)
        # Restore only this fixture's deliberately corrupted scalar projection
        # so normal owned shutdown can still validate and drain the test store.
        await self.call(
            self.history_sql, "UPDATE rotation_runs SET target=?", (str(self.run.target),)
        )
        await self.call(reopened.validate_startup)
