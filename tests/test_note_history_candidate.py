"""Offline atomic Note publication History through the shared History repository."""

import asyncio
import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import UTC, datetime, timedelta
from functools import partial
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from custom_components.vestahome.connected_history import read as computer_history
from custom_components.vestahome.connected_library_wire import parse
from custom_components.vestahome.domain.history import HistoryError, HistoryRecord, HistorySummary
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.domain.publication import PublishStatus
from custom_components.vestahome.domain.scheduling import ScheduleError
from custom_components.vestahome.gateway_approvals import ApprovalError
from custom_components.vestahome.gateway_commit_fence import CommitFence
from custom_components.vestahome.history_repository import NOTE_SCHEMA, SCHEMA, HistoryRepository
from custom_components.vestahome.note_history_store import (
    NoteHistoryStore,
    open_installed_note,
    read_note_state,
)
from custom_components.vestahome.note_playground import TARGET_ID, NotePlayground
from custom_components.vestahome.owned_merge_history import schema as imported_history_schema
from custom_components.vestahome.publication_author import computer_actor
from custom_components.vestahome.schedule_runtime import ScheduleRuntime
from custom_components.vestahome.schedule_store import (
    NOTE_ORIGINALS_SCHEMA,
    ScheduleStore,
)
from custom_components.vestahome.schedule_store import SCHEMA as SCHEDULE_SCHEMA
from custom_components.vestahome.schedule_store import encode as encode_schedule
from custom_components.vestahome.schedule_wire import dispatch as schedule_wire
from tests.note_history_fixture import prepare_offline_candidate
from tests.test_gateway_guarded_ledger import PollingWorkerLoop
from tests.test_note_playground import ACTOR, OTHER_ACTOR, MemoryStore, frame_with, publish_frame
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

    async def test_note_schedule_preview_survives_publication_and_history_keeps_creator(self):
        now = datetime(2026, 12, 2, 12, tzinfo=UTC)
        before = MemoryStore()
        previous = NotePlayground(before)
        operation = str(uuid4())
        original = await previous.change_schedule(
            0,
            "create",
            now,
            local="2026-12-02T12:01",
            repeat="once",
            timezone="UTC",
            proposed=frame_with("A"),
            operation=(ACTOR, operation),
        )
        del before.data["schedule_revision"]
        before.data["schedules"][0]["ownership"] = dict(
            group=str(uuid4()),
            creator="making-computer",
            authorized_by="resuming-computer",
            private=False,
            approval=None,
        )
        await self.execute(prepare_offline_candidate, self.history, before.data)
        path = self.path.with_name("schedules.sqlite")
        ledger = ScheduleStore(path)
        await self.execute(ledger.initialize)
        await self.execute(
            NoteHistoryStore(self.history, ledger, execute=self.execute).migrate_shared_schedules
        )
        note = await self.reopen(path)
        generation = original["revision"]
        identity = original["entries"][0]["id"]
        self.assertTrue((await publish_frame(note, 1, frame_with("B")))[2])
        self.assertEqual((await note.snapshot())["revision"], 2)
        note = await self.reopen(path)
        self.assertEqual((await note.schedules())["revision"], generation)
        self.assertEqual(
            (await note.schedule_preview(generation, identity))["frame"], frame_with("A").to_data()
        )
        self.assertEqual(
            (await note.schedule_original(ACTOR, operation))["receipt"], original["receipt"]
        )

        async def review(rows):
            self.assertEqual(rows[0]["ownership"]["authorized_by"], "resuming-computer")
            return set(), None, None

        await note.dispatch_schedules(now + timedelta(minutes=1), review_owned=review)
        after = await self.reopen(path)
        self.assertEqual((await after.schedules())["revision"], generation + 1)
        self.assertEqual((await after.snapshot())["frame"], frame_with("A").to_data())
        captured = next(row for row in await self.history_rows() if row.message == frame_with("A"))
        self.assertEqual(captured.actor_id, computer_actor("making-computer"))
        self.assertNotEqual(captured.actor_id, computer_actor("resuming-computer"))

    async def test_current_checks_the_ledger_binding_without_expanding_schedules(self):
        await self.execute(prepare_offline_candidate, self.history)
        ledger = ScheduleStore(self.path.with_name("schedules.sqlite"))
        await self.execute(ledger.initialize)
        store = NoteHistoryStore(self.history, ledger, execute=self.execute)
        await self.execute(store.migrate_shared_schedules)
        note = NotePlayground(store)
        initial = await note.snapshot()
        with patch.object(
            ledger, "_split_mixed_payload", side_effect=AssertionError("unexpected schedule read")
        ):
            self.assertEqual(await note.snapshot(), initial)
            frame, revision = await note.read()
            self.assertEqual(frame.to_data(), initial["frame"])
            self.assertEqual(revision, initial["revision"])
            await self.execute(ledger.marker.write_text, f"{uuid4()}\n", "ascii")
            with self.assertRaisesRegex(HistoryError, "invalid_note_schedule_ledger"):
                await note.snapshot()

    async def test_favorite_commit_signals_only_note_current(self):
        await self.execute(prepare_offline_candidate, self.history)
        note = await self.reopen()
        events = []
        self.history._refresh_notify = events.append
        with patch.object(self.history, "_before_commit", side_effect=OSError("rollback")):
            with self.assertRaisesRegex(HistoryError, "history_unavailable"):
                await note.set_preferences(0, favorite=True)
        self.assertEqual(events, [])
        await note.set_preferences(0, favorite=True)
        self.assertEqual(events, [("note_current",)])
        self.assertEqual(await self.history_rows(), [])

    async def test_hide_pauses_shared_note_rotations_in_the_visibility_transaction(self):
        from custom_components.vestahome.domain.assistant_playground import (
            VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
        )
        from custom_components.vestahome.domain.message import NoteMessage
        from custom_components.vestahome.domain.publication_content import encode
        from custom_components.vestahome.domain.rotation_sources import BLANK_SOURCE_ID
        from custom_components.vestahome.domain.rotations import BoardRotation, RotationEntry

        await self.execute(prepare_offline_candidate, self.history)
        path = self.path.with_name("schedules.sqlite")
        ledger = ScheduleStore(path)
        current = await self.execute(ledger.initialize)
        now = datetime(2026, 12, 2, 12, tzinfo=UTC)
        local = "2026-12-02T12:10"
        rotation = BoardRotation(
            tuple(RotationEntry(uuid4(), BLANK_SOURCE_ID, NoteMessage.blank()) for _ in range(2))
        )
        note_fields = definition(local=local, target=VIRTUAL_NOTE_PLAYBACK_TARGET_ID) | {
            "message": encode(rotation)
        }
        note_row = schedule_request(current, id=str(uuid4()), definition=note_fields)
        current = await self.execute(ledger.mutate, note_row, now, "UTC")
        other = schedule_request(current, id=str(uuid4()), definition=definition(local=local))
        await self.execute(ledger.mutate, other, now, "UTC")
        await self.execute(NoteHistoryStore(self.history, ledger).migrate_shared_schedules)
        note = await self.reopen(path)
        before = await self.execute(ledger.snapshot)
        with self.assertRaisesRegex(ScheduleError, "note_schedule_conflict"):
            await note.change_schedule(
                0,
                "create",
                now,
                local=local,
                repeat="once",
                timezone="UTC",
                proposed=frame_with("A"),
            )
        self.assertEqual(await self.execute(ledger.snapshot), before)
        events = []
        self.history._refresh_notify = events.append
        with patch.object(self.history, "_before_commit", side_effect=OSError("rollback")):
            with self.assertRaisesRegex(HistoryError, "history_unavailable"):
                await note.set_preferences(0, visible=False)
        self.assertEqual(await self.execute(ledger.snapshot), before)
        self.assertTrue((await note.snapshot())["visible"])
        self.assertEqual(events, [])
        await note.set_preferences(0, visible=False)
        self.assertEqual(events, [("note_schedules", "boards", "note_current", "schedules")])
        note = await self.reopen(path)
        self.assertFalse((await note.snapshot())["visible"])
        await note.set_preferences(1, visible=True)
        rows = {row["id"]: row for row in (await self.execute(ledger.snapshot))["entries"]}
        self.assertEqual(rows[note_row["id"]]["state"], "paused")
        self.assertEqual(rows[note_row["id"]]["revision"], 2)
        self.assertEqual(rows[other["id"]]["state"], "active")
        await note.change_schedule(
            2, "create", now, local=local, repeat="once", timezone="UTC", proposed=frame_with("A")
        )
        before_resume = await self.execute(ledger.snapshot)
        resume = schedule_request(
            before_resume, "resume", id=note_row["id"], revision=rows[note_row["id"]]["revision"]
        )
        with self.assertRaisesRegex(ScheduleError, "schedule_conflict"):
            await self.execute(
                partial(ledger.mutate, resume, now, "UTC", is_visible=lambda _: True)
            )
        self.assertEqual(await self.execute(ledger.snapshot), before_resume)

    async def test_existing_note_overlap_settles_before_rotation_claim(self):
        from custom_components.vestahome.domain.assistant_playground import (
            VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
        )
        from custom_components.vestahome.domain.message import NoteMessage
        from custom_components.vestahome.domain.publication_content import encode
        from custom_components.vestahome.domain.rotation_sources import BLANK_SOURCE_ID
        from custom_components.vestahome.domain.rotations import BoardRotation, RotationEntry

        now = datetime(2026, 12, 2, 12, tzinfo=UTC)
        due = now + timedelta(minutes=1)
        local = "2026-12-02T12:01"
        seed = MemoryStore()
        await NotePlayground(seed).change_schedule(
            0,
            "create",
            now,
            local=local,
            repeat="daily",
            timezone="UTC",
            proposed=frame_with("A"),
        )
        await self.execute(prepare_offline_candidate, self.history, seed.data)
        path = self.path.with_name("schedules.sqlite")
        ledger = ScheduleStore(path)
        current = await self.execute(ledger.initialize)
        rotation = BoardRotation(
            tuple(RotationEntry(uuid4(), BLANK_SOURCE_ID, NoteMessage.blank()) for _ in range(2))
        )
        fields = definition(local=local, target=VIRTUAL_NOTE_PLAYBACK_TARGET_ID) | {
            "message": encode(rotation)
        }
        change = schedule_request(current, id=str(uuid4()), definition=fields)
        await self.execute(ledger.mutate, change, now, "UTC")
        await self.execute(NoteHistoryStore(self.history, ledger).migrate_shared_schedules)
        self.assertIsNone((await self.execute(ledger.claim, change["id"], 1))[0])
        before = await self.execute(ledger.snapshot)
        runtime = ScheduleRuntime(
            SimpleNamespace(_schedules=ledger, _call=self.execute),
            lambda _: None,
            "UTC",
            clock=lambda: now,
        )
        manual = schedule_request(
            before, "publish_now", id=change["id"], revision=1, override_quiet=False, confirm=True
        )
        with self.assertRaisesRegex(ScheduleError, "schedule_conflict"):
            await runtime.manual(json.dumps(manual))
        self.assertEqual(await self.execute(ledger.snapshot), before)

        note = await self.reopen(path)
        await note.dispatch_schedules(due, started=now)
        note = await self.reopen(path)
        await note.dispatch_schedules(due, started=now)
        schedules = await self.execute(ledger.snapshot)
        missed, upcoming = schedules["note_entries"]
        self.assertEqual(missed["local"], local)
        self.assertTrue(missed["schedule_conflict"])
        self.assertEqual(upcoming["local"], "2026-12-03T12:01")
        self.assertEqual(await self.history_rows(), [])
        self.assertIsNotNone((await self.execute(ledger.claim, change["id"], 1))[0])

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
        changes = []
        self.history._refresh_notify = changes.append
        await note.set_preferences(0, favorite=True)
        self.assertEqual(changes, [("note_current",)])
        frame = frame_with("Heart")
        request = {
            "op": "publish_execute",
            "operation": str(uuid4()),
            "collection": str(uuid4()),
            "revision": (await note.snapshot())["revision"],
            "frame": frame,
        }
        with patch.object(self.history, "_after_commit", side_effect=OSError("lost response")):
            with self.assertRaisesRegex(HistoryError, "history_unavailable"):
                await note.publication(request, ACTOR, admitted, publisher="reviewed_user")
        self.assertEqual(changes, [("note_current",), ("note_history", "note_current")])
        note = await self.reopen()
        self.history._refresh_notify = changes.append
        lookup = request | {"op": "publish_original"}
        self.assertIsNone((await note.publication(lookup, OTHER_ACTOR, admitted))["receipt"])
        original = await note.publication(lookup, ACTOR, admitted)
        self.assertTrue(original["receipt"]["committed"])
        self.assertEqual(await note.publication(request, ACTOR, admitted), original)
        self.assertEqual(changes, [("note_current",), ("note_history", "note_current")])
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
        self.assertEqual(await note.publication(lookup, ACTOR, admitted), original)
        self.assertEqual(await self.history_rows(), [flagship])

    async def test_note_publication_activity_observes_one_new_commit(self):
        await self.execute(prepare_offline_candidate, self.history)
        owner = await self.reopen()
        events = []
        note = NotePlayground(
            owner._store, activity=lambda kind, **details: events.append((kind, details))
        )
        request = {
            "op": "publish_execute",
            "operation": str(uuid4()),
            "collection": str(uuid4()),
            "revision": 0,
            "frame": frame_with("Heart"),
        }
        first = await note.publication(request, ACTOR, admitted)
        self.assertTrue(first["receipt"]["committed"])
        await note.publication(request | {"op": "publish_original"}, ACTOR, admitted)
        await note.publication(request, ACTOR, admitted)
        stale = await note.publication(request | {"operation": str(uuid4())}, ACTOR, admitted)
        self.assertFalse(stale["receipt"]["committed"])
        self.assertEqual(events, [("published", {"source": "manual", "context": None})])

    async def test_startup_moves_v5_publishers_into_rows_without_changing_originals(self):
        path = self.path.with_name("schedules.sqlite")
        ledger = ScheduleStore(path)
        await self.execute(ledger.initialize)
        adapter = NoteHistoryStore(self.history, ledger, execute=self.execute)
        await self.execute(prepare_offline_candidate, self.history)
        await self.execute(adapter.migrate_shared_schedules)
        owner = NotePlayground(adapter)
        request = {
            "op": "publish_execute",
            "operation": str(uuid4()),
            "collection": str(uuid4()),
            "revision": 0,
            "frame": frame_with("B"),
        }
        outcome = await owner.publication(request, ACTOR, admitted, publisher="reviewed_user")
        expected = await self.execute(self.history.validate_startup)
        capture = (await self.history_rows())[0]

        def seed_v5(connection, _state):
            connection.execute("ALTER TABLE entries RENAME TO v6_entries")
            connection.execute(imported_history_schema(SCHEMA)[1])
            connection.execute(
                "INSERT INTO entries SELECT sequence,id,target_id,target_name,source,published_utc,payload FROM v6_entries"
            )
            connection.execute(NOTE_SCHEMA[1])
            connection.execute("INSERT INTO note_publishers SELECT id,actor FROM v6_entries")
            connection.execute("DROP TABLE v6_entries")
            connection.execute("PRAGMA user_version=5")

        await self.execute(lambda: self.history._run(seed_v5, write=True))
        service = SimpleNamespace(
            _history_owner=lambda: SimpleNamespace(repository=self.history),
            _schedules=ledger,
            async_startup_read=self.execute,
            _call=self.execute,
        )
        before = await self.execute(self.history.validate_startup)
        self.assertEqual(before.schema_version, 5)
        with patch.object(
            self.history, "_before_commit", side_effect=OSError("interrupted History upgrade")
        ):
            with self.assertRaisesRegex(HistoryError, "history_unavailable"):
                await open_installed_note(service)
        self.assertEqual(await self.execute(self.history.validate_startup), before)
        self.assertEqual((await self.history_rows())[0].actor_id, "reviewed_user")
        installed = await open_installed_note(service)
        self.assertEqual(await self.execute(self.history.validate_startup), expected)
        migrated = (await self.history_rows())[0]
        self.assertEqual(migrated, capture)
        self.assertEqual(migrated.actor_id, capture.actor_id)
        lookup = request | {"op": "publish_original"}
        self.assertEqual(await installed.publication(lookup, ACTOR, admitted), outcome)
        self.assertIsNone((await installed.publication(lookup, OTHER_ACTOR, admitted))["receipt"])
        await open_installed_note(service)
        self.assertEqual(await self.execute(self.history.validate_startup), expected)

    async def test_paired_authority_loss_at_commit_rolls_back_current_receipt_and_history(self):
        await self.execute(prepare_offline_candidate, self.history)
        note = await self.reopen()
        changes = []
        self.history._refresh_notify = changes.append
        frame = frame_with("Heart")
        request = {
            "op": "publish_execute",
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
                    await note.publication(request, ACTOR, admitted, before_commit=fence.claim)
        finally:
            fence.retire()
        self.assertEqual(changes, [])

        reopened = await self.reopen()
        outcome = await reopened.publication(request | {"op": "publish_original"}, ACTOR, admitted)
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
        host = SimpleNamespace(
            library=library,
            history_author=None,
            repository=SimpleNamespace(query=lambda _access, _request: {"collection": collection}),
        )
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
        captured.request.update(identity=flagship.summary.identity, revision=state.revision - 1)
        self.assertEqual(
            json.loads(computer_history(host, captured, None))["result"],
            {
                "collection": collection,
                "store_id": state.store_id,
                "revision": str(state.revision - 1),
                "product": "Flagship",
                "status": "stale",
            },
        )
        note_list = {
            "version": 2,
            "op": "history_list",
            "product": "Note",
            "collection": collection,
        }
        captured.request = parse(json.dumps(note_list))
        for change in (
            {"op": "note_history_list"},
            {"product": "Unknown"},
            {"include_saver": "true"},
        ):
            with self.subTest(change=change), self.assertRaises(LibraryError):
                parse(json.dumps(note_list | change))
        captured.request = parse(json.dumps(note_list | {"include_saver": True}))
        page = json.loads(computer_history(host, captured, None))["result"]
        self.assertEqual(page["product"], "Note")
        self.assertEqual([entry["id"] for entry in page["entries"]], [capture.summary.identity])
        self.assertNotIn("message", page["entries"][0])
        captured.request = parse(
            json.dumps(
                {
                    "version": 2,
                    "op": "history_get",
                    "product": "Note",
                    "collection": collection,
                    "store_id": state.store_id,
                    "revision": page["revision"],
                    "identity": capture.summary.identity,
                }
            )
        )
        detail = json.loads(computer_history(host, captured, None))["result"]
        self.assertEqual(detail["record"]["message"], capture.message.to_data())
        with self.assertRaisesRegex(LibraryError, "history_unavailable"):
            captured.request["identity"] = flagship.summary.identity
            computer_history(host, captured, None)
        captured.request.update(identity=capture.summary.identity, revision=state.revision - 1)
        self.assertEqual(
            json.loads(computer_history(host, captured, None))["result"]["status"], "stale"
        )
        captured.request = parse(json.dumps(note_list))
        collections = iter((collection, str(uuid4())))
        host.repository.query = lambda _access, _request: {"collection": next(collections)}
        with self.assertRaisesRegex(LibraryError, "connected_library_changed"):
            computer_history(host, captured, None)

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
        operation = (ACTOR, str(uuid4()))

        async def resume(admission=None):
            return await note.change_schedule(
                schedule["revision"],
                "resume",
                now + timedelta(minutes=2),
                row_id=schedule["entries"][0]["id"],
                local="2026-12-02T12:03",
                operation=operation,
                admission=admission,
            )

        with patch.object(self.history, "_before_commit", side_effect=OSError("rollback")):
            with self.assertRaisesRegex(HistoryError, "history_unavailable"):
                await resume()
        note = await self.reopen(schedule_path)
        checks = 0

        def retired_at_commit():
            nonlocal checks
            checks += 1
            if checks == 2:
                raise ScheduleError("blocked")

        with self.assertRaisesRegex(ScheduleError, "blocked"):
            await resume(retired_at_commit)
        self.assertEqual(checks, 2)
        self.assertIsNone((await note.schedule_original(*operation))["receipt"])
        self.assertEqual((await note.schedules())["entries"][0]["state"], "paused")
        resumed = await resume()
        note = await self.reopen(schedule_path)
        self.assertEqual(
            (await note.schedule_original(*operation))["receipt"],
            resumed["receipt"],
        )
        self.assertEqual(await self.history_rows(), [])
        due = now + timedelta(minutes=3)
        changes = []
        self.history._refresh_notify = changes.append
        with patch.object(self.history, "_before_commit", side_effect=OSError("rollback")):
            with self.assertRaisesRegex(HistoryError, "history_unavailable"):
                await note.dispatch_schedules(due)
        self.assertEqual(changes, [])
        self.assertEqual(await self.history_rows(), [])
        note = await self.reopen(schedule_path)
        self.assertEqual((await note.schedules())["entries"][0]["state"], "active")
        self.history._refresh_notify = changes.append
        with patch.object(self.history, "_after_commit", side_effect=OSError("lost reply")):
            with self.assertRaisesRegex(HistoryError, "history_unavailable"):
                await note.dispatch_schedules(due)
        self.assertEqual(changes, [("note_history", "note_schedules", "note_current")])
        note = await self.reopen(schedule_path)
        self.history._refresh_notify = changes.append
        await note.dispatch_schedules(due)
        self.assertEqual(changes, [("note_history", "note_schedules", "note_current")])
        rows = await self.history_rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].message, frame_with("A"))
        self.assertEqual((await note.read())[0], frame_with("A"))
        self.assertEqual((await note.schedules())["entries"], [])
        after = await self.execute(ledger.snapshot)
        self.assertEqual(after["note_entries"], [])
        self.assertEqual(after["entries"], before["entries"])
        self.assertEqual(after["receipts"], before["receipts"])
        self.assertEqual((await note.schedule_original(*operation))["receipt"], resumed["receipt"])

    async def test_registered_store_seeds_only_verified_absent_legacy_state(self):
        ledger = ScheduleStore(self.path.with_name("schedules.sqlite"))
        await self.execute(ledger.initialize)
        service = SimpleNamespace(
            _history_owner=lambda: SimpleNamespace(repository=self.history),
            _schedules=ledger,
            async_startup_read=self.execute,
            _call=self.execute,
        )
        legacy = MemoryStore()
        with self.assertRaisesRegex(HistoryError, "invalid_note_schedule_ledger"):
            await open_installed_note(service, legacy, legacy_absent=lambda: False)
        self.assertNotIn("note_entries", await self.execute(ledger.snapshot))

        installed = await open_installed_note(service, legacy, legacy_absent=lambda: True)
        self.assertEqual((await installed.schedules())["entries"], [])
        before = await self.execute(ledger.snapshot)
        self.assertEqual(before["note_receipts"], [])

        def add_obsolete_field(connection, state):
            data = json.loads(read_note_state(connection, state))
            NoteHistoryStore._write_state(
                connection, json.dumps(data | {"schedules": []}, separators=(",", ":"))
            )

            self.history._advance(connection, state, state.revision)

        await self.execute(lambda: self.history._run(add_obsolete_field, write=True))
        with patch.object(
            self.history, "_before_commit", side_effect=OSError("interrupted cleanup")
        ):
            with self.assertRaisesRegex(HistoryError, "history_unavailable"):
                await open_installed_note(service, legacy)

        def read():
            return self.history._run(read_note_state)

        self.assertIn("schedules", json.loads(await self.execute(read)))
        await open_installed_note(service, legacy)
        self.assertNotIn("schedules", json.loads(await self.execute(read)))
        self.assertEqual(await self.execute(ledger.snapshot), before)

    async def test_registered_stores_claim_legacy_note_file_at_startup(self):
        legacy = MemoryStore()
        note = NotePlayground(legacy)
        now = datetime(2026, 12, 2, 12, 0, tzinfo=UTC)
        operation = (ACTOR, str(uuid4()))
        saved = await note.change_schedule(
            0,
            "create",
            now,
            local="2026-12-02T12:01",
            repeat="once",
            timezone="UTC",
            proposed=frame_with("B"),
            operation=operation,
        )
        ledger = ScheduleStore(self.path.with_name("schedules.sqlite"))
        service = SimpleNamespace(
            _history_owner=lambda: SimpleNamespace(repository=self.history),
            _schedules=ledger,
            async_startup_read=self.execute,
            _call=self.execute,
        )
        self.assertIsNone(await open_installed_note(service, legacy))
        self.assertFalse(ledger.path.exists())
        await self.execute(ledger.initialize)
        previous = await self.execute(self.history.validate_startup)
        with patch.object(
            legacy, "async_load", return_value=legacy.data | {"schedule_ledger": str(uuid4())}
        ):
            with self.assertRaisesRegex(HistoryError, "invalid_note_schedule_ledger"):
                await open_installed_note(service, legacy)
        with patch.object(
            self.history, "_before_commit", side_effect=OSError("interrupted upgrade")
        ):
            with self.assertRaisesRegex(HistoryError, "history_unavailable"):
                await open_installed_note(service, legacy)
        self.assertEqual(await self.execute(self.history.validate_startup), previous)
        self.assertNotIn("note_entries", await self.execute(ledger.snapshot))

        installed = await open_installed_note(service, legacy)
        self.assertEqual((await installed.schedules())["entries"], saved["entries"])
        self.assertEqual(
            (await installed.schedule_original(*operation))["receipt"], saved["receipt"]
        )
        self.assertEqual((await self.execute(self.history.validate_startup)).schema_version, 6)
        final = await self.execute(ledger.snapshot)
        with patch.object(legacy, "async_load", side_effect=AssertionError("obsolete source")):
            await open_installed_note(service, legacy)
        self.assertEqual(await self.execute(ledger.snapshot), final)

    async def test_installed_v2_migration_moves_retained_schedule_original_with_occurrence(self):
        previous = MemoryStore()
        note = NotePlayground(previous)
        now = datetime(2026, 12, 2, 12, 0, tzinfo=UTC)
        operation = (ACTOR, str(uuid4()))
        saved = await note.change_schedule(
            0,
            "create",
            now,
            local="2026-12-02T12:01",
            repeat="once",
            timezone="UTC",
            proposed=frame_with("B"),
            operation=operation,
        )
        await self.execute(prepare_offline_candidate, self.history, previous.data)
        ledger = ScheduleStore(self.path.with_name("schedules.sqlite"))
        await self.execute(ledger.initialize)
        adapter = NoteHistoryStore(self.history, ledger, execute=self.execute)

        def seed_v2(connection, state):
            current = adapter._read_ledger(connection)
            current["note_entries"] = previous.data["schedules"]
            connection.execute("PRAGMA note_ledger.user_version=2")
            ledger._save(connection, current, schema="note_ledger")
            bound = previous.data | {"schedules": [], "schedule_ledger": current["store_id"]}
            adapter._write_state(connection, json.dumps(bound))
            self.history._advance(connection, state, state.revision)

        await self.execute(lambda: self.history._run(seed_v2, write=True, prepare=adapter._prepare))
        service = SimpleNamespace(
            _history_owner=lambda: SimpleNamespace(repository=self.history),
            _schedules=ledger,
            async_startup_read=self.execute,
            _call=self.execute,
        )
        before = await self.execute(ledger.snapshot)
        with patch.object(
            self.history, "_before_commit", side_effect=OSError("interrupted upgrade")
        ):
            with self.assertRaisesRegex(HistoryError, "history_unavailable"):
                await open_installed_note(service)
        self.assertEqual(await self.execute(ledger.snapshot), before)

        installed = await open_installed_note(service)
        upgraded = await self.execute(ledger.snapshot)
        state = json.loads(await self.execute(self.history._run, read_note_state))
        self.assertNotIn("schedule_receipts", state)
        self.assertNotIn("schedules", state)
        self.assertEqual(upgraded["note_entries"], before["note_entries"])
        self.assertEqual(upgraded["note_receipts"], previous.data["schedule_receipts"])
        self.assertEqual(
            (await installed.schedule_original(*operation))["receipt"], saved["receipt"]
        )
        self.assertIsNone((await installed.schedule_original(OTHER_ACTOR, operation[1]))["receipt"])
        installed = await open_installed_note(service)
        self.assertEqual(await self.execute(ledger.snapshot), upgraded)
        installed = await self.verify_v3_mixed_schedule_upgrade(service, adapter, now, operation)

        due = now + timedelta(minutes=1)
        await installed.dispatch_schedules(due)
        after = await open_installed_note(service)
        await after.dispatch_schedules(due)
        self.assertEqual((await after.read())[0], frame_with("B"))
        self.assertEqual(len(await self.history_rows()), 1)
        self.assertEqual((await after.schedule_original(*operation))["receipt"], saved["receipt"])

    async def verify_v3_mixed_schedule_upgrade(self, service, adapter, now, operation):
        ledger = service._schedules
        current = await self.execute(ledger.snapshot)
        flag = schedule_request(
            current, id=str(uuid4()), definition=definition(local="2026-12-02T12:10")
        )
        await self.execute(ledger.mutate, flag, now, "UTC")
        expected = await self.execute(ledger.snapshot)

        def seed_v3(connection, _state):
            current = adapter._read_ledger(connection)
            connection.execute("DROP TABLE note_ledger.state")
            connection.execute(
                "CREATE TABLE note_ledger." + SCHEDULE_SCHEMA.removeprefix("CREATE TABLE ")
            )
            connection.execute(
                "CREATE TABLE note_ledger." + NOTE_ORIGINALS_SCHEMA.removeprefix("CREATE TABLE ")
            )
            connection.execute("PRAGMA note_ledger.user_version=3")
            ledger._save(connection, current, insert=True, schema="note_ledger")
            originals = encode_schedule(current["note_receipts"])
            connection.execute(
                "INSERT INTO note_ledger.note_schedule_originals VALUES(1,?,?)",
                (originals, ledger._originals_digest(current["store_id"], originals)),
            )

        def persisted():
            with closing(ledger._connect(readonly=True)) as connection:
                version = connection.execute("PRAGMA user_version").fetchone()[0]
                payload = connection.execute("SELECT payload FROM state").fetchone()[0]
                originals = (
                    connection.execute("SELECT * FROM note_schedule_originals").fetchall()
                    if version == 3
                    else None
                )
                return version, json.loads(payload), originals

        await self.execute(lambda: self.history._run(seed_v3, write=True, prepare=adapter._prepare))
        before = await self.execute(persisted)
        self.assertEqual(before[0], 3)
        self.assertIn("note_entries", before[1])
        with patch.object(
            self.history, "_before_commit", side_effect=OSError("interrupted upgrade")
        ):
            with self.assertRaisesRegex(HistoryError, "history_unavailable"):
                await open_installed_note(service)
        self.assertEqual(await self.execute(persisted), before)

        installed = await open_installed_note(service)
        version, payload, originals = await self.execute(persisted)
        self.assertEqual(version, 4)
        self.assertNotIn("note_entries", payload)
        self.assertEqual(payload["entries"], expected["entries"] + expected["note_entries"])
        self.assertIsNone(originals)
        self.assertEqual(
            payload["receipts"],
            expected["receipts"] + [row | {"product": "Note"} for row in expected["note_receipts"]],
        )
        with closing(ledger._connect(readonly=True)) as connection:
            self.assertIsNone(
                connection.execute(
                    "SELECT 1 FROM sqlite_master WHERE name='note_schedule_originals'"
                ).fetchone()
            )
        self.assertEqual(await self.execute(ledger.snapshot), expected)
        self.assertIsNotNone((await installed.schedule_original(*operation))["receipt"])
        await open_installed_note(service)
        self.assertEqual(await self.execute(persisted), (version, payload, originals))
        return installed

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
