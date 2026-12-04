"""Offline atomic Note publication History through the shared History repository."""

import asyncio
import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from custom_components.vestahome.connected_history import read as computer_history
from custom_components.vestahome.connected_history import read_note
from custom_components.vestahome.connected_library_wire import parse
from custom_components.vestahome.domain.history import HistoryError, HistoryRecord, HistorySummary
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.domain.publication import PublishStatus
from custom_components.vestahome.gateway_approvals import ApprovalError
from custom_components.vestahome.gateway_commit_fence import CommitFence
from custom_components.vestahome.history_repository import HistoryRepository
from custom_components.vestahome.note_history_candidate import (
    NoteHistoryStore,
    prepare_offline_candidate,
)
from custom_components.vestahome.note_playground import TARGET_ID, NotePlayground
from custom_components.vestahome.schedule_store import ScheduleStore
from custom_components.vestahome.schedule_wire import dispatch as schedule_wire
from tests.test_gateway_guarded_ledger import PollingWorkerLoop
from tests.test_note_playground import ACTOR, OTHER_ACTOR, MemoryStore, frame_with
from tests.test_scheduling import definition
from tests.test_scheduling import request as schedule_request


async def admitted():
    pass


class NoteHistoryCandidateTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop

    async def asyncSetUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(directory) / "history.sqlite"
        self.history = HistoryRepository(self.path)
        self.pool = self.enterContext(ThreadPoolExecutor(max_workers=1))
        await self.execute(self.history.create)

    async def execute(self, call, *args):
        future = self.pool.submit(call, *args)
        async with asyncio.timeout(30):
            while not future.done():
                await asyncio.sleep(0.001)
        return future.result()

    async def reopen(self, schedule_path=None):
        self.history = HistoryRepository(self.path)
        await self.execute(self.history.validate_startup)
        return NotePlayground(
            NoteHistoryStore(
                self.history,
                ScheduleStore(schedule_path) if schedule_path else None,
                execute=self.execute,
            )
        )

    async def history_rows(self):
        state, rows = await self.execute(self.history.list_metadata)
        return [await self.execute(self.history.get, row.identity, state.revision) for row in rows]

    async def test_paired_commit_recovers_once_after_lost_reply_and_restart(self):
        flagship = HistoryRecord(
            HistorySummary(
                str(uuid4()), "playground", "Flagship", "playground", "2026-12-02T00:00:00Z"
            ),
            LogicalMessage.blank(),
        )
        await self.execute(self.history.append, flagship, PublishStatus.ACKNOWLEDGED, 0)
        await self.execute(prepare_offline_candidate, self.history)
        note = await self.reopen()
        frame = frame_with("Heart")
        request = {
            "op": "note_pair_publish",
            "operation": str(uuid4()),
            "collection": str(uuid4()),
            "revision": 0,
            "frame": frame,
        }
        with patch.object(self.history, "_after_commit", side_effect=OSError("lost response")):
            with self.assertRaisesRegex(HistoryError, "history_unavailable"):
                await note.paired(request, ACTOR, admitted, publisher="reviewed_user")
        note = await self.reopen()
        lookup = request | {"op": "note_pair_original"}
        self.assertIsNone((await note.paired(lookup, OTHER_ACTOR, admitted))["receipt"])
        original = await note.paired(lookup, ACTOR, admitted)
        self.assertTrue(original["receipt"]["committed"])
        self.assertEqual(await note.paired(request, ACTOR, admitted), original)
        rows = await self.history_rows()
        self.assertEqual(len(rows), 2)
        capture = next(row for row in rows if row.summary.target_id == TARGET_ID)
        self.assertEqual(capture.message, frame)
        self.assertEqual(capture.actor_id, "reviewed_user")
        self.assertIn(flagship, rows)
        state, _ = await self.execute(self.history.list_metadata)
        await self.execute(self.check_legacy_computer_history, state, capture, flagship)
        await self.execute(
            self.history.delete,
            state.store_id,
            state.revision,
            str(uuid4()),
            (capture.summary.identity,),
        )
        self.assertEqual(await note.paired(lookup, ACTOR, admitted), original)
        self.assertEqual(await self.history_rows(), [flagship])

    async def test_paired_authority_loss_at_commit_rolls_back_current_receipt_and_history(self):
        await self.execute(prepare_offline_candidate, self.history)
        note = await self.reopen()
        frame = frame_with("Heart")
        request = {
            "op": "note_pair_publish",
            "operation": str(uuid4()),
            "collection": str(uuid4()),
            "revision": 0,
            "frame": frame,
        }
        revoked = False

        def recheck():
            if revoked:
                raise ApprovalError()

        def revoke(_connection):
            nonlocal revoked
            revoked = True

        fence = CommitFence(recheck)
        try:
            with patch.object(self.history, "_before_commit", side_effect=revoke):
                with self.assertRaises(ApprovalError):
                    await note.paired(request, ACTOR, admitted, before_commit=fence.claim)
        finally:
            fence.retire()

        reopened = await self.reopen()
        outcome = await reopened.paired(request | {"op": "note_pair_original"}, ACTOR, admitted)
        self.assertEqual(outcome["revision"], 0)
        self.assertIsNone(outcome["receipt"])
        self.assertEqual(await self.history_rows(), [])

    def check_legacy_computer_history(self, state, capture, flagship):
        collection = str(uuid4())
        service = SimpleNamespace(
            _startup_collection=collection,
            _history_owner=lambda: self.history,
            attribution_store=None,
        )
        library = SimpleNamespace(
            service=service,
            board_provisioning=None,
            shared_settings=None,
            connected_rotations=None,
        )
        host = SimpleNamespace(library=library, history_author=None)
        access = SimpleNamespace(check=lambda: None)
        captured = SimpleNamespace(
            access=access, request={"collection": collection, "op": "history_list"}
        )
        result = json.loads(computer_history(host, captured, None))["result"]
        self.assertEqual(result["schema_version"], 4)
        self.assertEqual([row["id"] for row in result["entries"]], [flagship.summary.identity])
        captured.request.update(
            op="history_get",
            store_id=state.store_id,
            revision=state.revision,
            identity=capture.summary.identity,
        )
        with self.assertRaisesRegex(LibraryError, "history_unavailable"):
            computer_history(host, captured, None)
        captured.request = parse(
            json.dumps({"version": 2, "op": "note_history_list", "collection": collection})
        )
        page = read_note(host, captured)
        self.assertEqual(page["product"], "Note")
        self.assertEqual([entry["id"] for entry in page["entries"]], [capture.summary.identity])
        self.assertNotIn("message", page["entries"][0])
        captured.request = parse(
            json.dumps(
                {
                    "version": 2,
                    "op": "note_history_get",
                    "collection": collection,
                    "store_id": state.store_id,
                    "revision": page["revision"],
                    "identity": capture.summary.identity,
                }
            )
        )
        detail = read_note(host, captured)
        self.assertEqual(detail["record"]["message"], capture.message.to_data())
        with self.assertRaisesRegex(LibraryError, "history_unavailable"):
            captured.request["identity"] = flagship.summary.identity
            read_note(host, captured)
        captured.request.update(identity=capture.summary.identity, revision=state.revision - 1)
        self.assertEqual(read_note(host, captured)["status"], "stale")

    async def test_migrated_paused_schedule_and_atomic_retry_never_replay_missed_slots(self):
        previous = MemoryStore()
        legacy = NotePlayground(previous)
        now = datetime(2026, 12, 2, 12, 0, tzinfo=UTC)
        await legacy.change_schedule(
            0,
            "create",
            now,
            local="2026-12-02T12:01",
            repeat="once",
            timezone="UTC",
            proposed=frame_with("A"),
        )
        await legacy.set_preferences(1, visible=False)
        await self.execute(prepare_offline_candidate, self.history, previous.data)
        schedule_path = self.path.with_name("schedules.sqlite")
        ledger = ScheduleStore(schedule_path)
        initialized = await self.execute(ledger.initialize)
        incumbent = schedule_request(
            initialized, id=str(uuid4()), definition=definition(local="2026-12-02T12:10")
        )
        before = await self.execute(ledger.mutate, incumbent, now, "UTC")
        owner = NoteHistoryStore(self.history, ledger, execute=self.execute)
        with patch.object(
            self.history, "_before_commit", side_effect=OSError("rollback migration")
        ):
            with self.assertRaisesRegex(HistoryError, "history_unavailable"):
                await self.execute(owner.migrate_shared_schedules)
        self.assertEqual(await self.execute(ledger.snapshot), before)
        await self.execute(owner.migrate_shared_schedules)
        first = await self.execute(ledger.snapshot)
        await self.execute(owner.migrate_shared_schedules)
        self.assertEqual(await self.execute(ledger.snapshot), first)
        self.assertEqual(first["note_entries"][0]["state"], "paused")
        view = await self.execute(schedule_wire, ledger, '{"op":"list"}', "UTC")
        self.assertEqual([row["id"] for row in json.loads(view)["entries"]], [incumbent["id"]])
        with self.assertRaisesRegex(HistoryError, "invalid_note_schedule_ledger"):
            await NoteHistoryStore(self.history, execute=self.execute).async_load()
        note = await self.reopen(schedule_path)
        self.assertEqual((await note.schedules())["entries"][0]["state"], "paused")
        await note.dispatch_schedules(now + timedelta(minutes=2))
        await note.set_preferences(2, visible=True)
        schedule = await note.schedules()
        self.assertEqual(schedule["entries"][0]["state"], "paused")
        await note.change_schedule(
            schedule["revision"],
            "resume",
            now + timedelta(minutes=2),
            row_id=schedule["entries"][0]["id"],
            local="2026-12-02T12:03",
        )
        self.assertEqual(await self.history_rows(), [])
        due = now + timedelta(minutes=3)
        with patch.object(self.history, "_before_commit", side_effect=OSError("rollback")):
            with self.assertRaisesRegex(HistoryError, "history_unavailable"):
                await note.dispatch_schedules(due)
        self.assertEqual(await self.history_rows(), [])
        note = await self.reopen(schedule_path)
        self.assertEqual((await note.schedules())["entries"][0]["state"], "active")
        await note.dispatch_schedules(due)
        note = await self.reopen(schedule_path)
        await note.dispatch_schedules(due)
        rows = await self.history_rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].message, frame_with("A"))
        self.assertEqual((await note.read())[0], frame_with("A"))
        self.assertEqual((await note.schedules())["entries"], [])
        after = await self.execute(ledger.snapshot)
        self.assertEqual(after["note_entries"], [])
        self.assertEqual(after["entries"], before["entries"])
        self.assertEqual(after["receipts"], before["receipts"])

    async def test_missed_occurrence_creates_no_history_after_reopen(self):
        await self.execute(prepare_offline_candidate, self.history)
        schedule_path = self.path.with_name("schedules.sqlite")
        ledger = ScheduleStore(schedule_path)
        await self.execute(ledger.initialize)
        await self.execute(
            NoteHistoryStore(self.history, ledger, execute=self.execute).migrate_shared_schedules
        )
        note = await self.reopen(schedule_path)
        now = datetime(2026, 12, 2, 12, 0, tzinfo=UTC)
        await note.change_schedule(
            0,
            "create",
            now,
            local="2026-12-02T12:01",
            repeat="once",
            timezone="UTC",
            proposed=frame_with("B"),
        )
        note = await self.reopen(schedule_path)
        started = now + timedelta(minutes=2)
        await note.dispatch_schedules(started, started=started)
        note = await self.reopen(schedule_path)
        await note.dispatch_schedules(started + timedelta(minutes=1), started=started)
        self.assertEqual((await note.schedules())["entries"][0]["state"], "missed")
        self.assertEqual(await self.history_rows(), [])
        self.assertEqual((await note.read())[0], frame_with("Blank"))
