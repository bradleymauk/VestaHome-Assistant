"""Offline atomic Note publication History through the shared History repository."""

import asyncio
import json
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from functools import partial
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, call, patch
from uuid import uuid4

from custom_components.vestahome import schedule_rows
from custom_components.vestahome.attribution_store import AttributionStore
from custom_components.vestahome.board_management import BoardManagement
from custom_components.vestahome.board_save_journal import BoardSaveJournal
from custom_components.vestahome.board_save_transaction import CombinedBoardSave
from custom_components.vestahome.board_settings_host import BoardSettingsHost
from custom_components.vestahome.board_settings_store import BoardSettingsStore
from custom_components.vestahome.connected_history import read as computer_history
from custom_components.vestahome.connected_library_wire import parse
from custom_components.vestahome.domain.assistant_playground import VIRTUAL_NOTE_PLAYBACK_TARGET_ID
from custom_components.vestahome.domain.board_save import BoardSaveIntent
from custom_components.vestahome.domain.board_settings import (
    VIRTUAL_NOTE_STARTUP_ENTRY_ID,
    BoardSettings,
    BoardSettingsError,
)
from custom_components.vestahome.domain.history import (
    HistoryError,
    HistoryRecord,
    HistorySummary,
)
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.domain.publication import PublishStatus
from custom_components.vestahome.domain.scheduling import ScheduleError
from custom_components.vestahome.gateway_approvals import ApprovalError
from custom_components.vestahome.gateway_commit_fence import CommitFence
from custom_components.vestahome.history_installation import HistoryInstallation
from custom_components.vestahome.history_repository import (
    TYPED_HISTORY_VERSION,
    HistoryRepository,
)
from custom_components.vestahome.library_host import DATA_KEY as LIBRARY_KEY
from custom_components.vestahome.native_publication import (
    capture_native_publication_context,
    native_virtual_note_publication,
)
from custom_components.vestahome.note_history_store import (
    NoteHistoryStore,
    open_installed_note,
)
from custom_components.vestahome.note_playground import (
    STORAGE_KEY,
    TARGET_ID,
    VISIBILITY_SIGNAL,
    NotePlayground,
)
from custom_components.vestahome.publication_author import computer_actor
from custom_components.vestahome.schedule_runtime import ScheduleRuntime
from custom_components.vestahome.schedule_store import ROW_SCHEMA_VERSION, ScheduleStore
from custom_components.vestahome.schedule_wire import dispatch as schedule_wire
from tests.note_history_fixture import bind_seeded_note_partition, seed_note_preferences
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

    async def reopen(self, schedule_path=None, *, attribution=None):
        self.history = HistoryRepository(self.path, attribution=attribution)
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

    async def test_batched_note_history_keeps_distinct_savers_and_rolls_back_together(self):
        await self.execute(
            seed_note_preferences,
            self.history,
            {"revision": 0, "frame": frame_with("C").to_data(), "visible": True, "schedules": []},
        )
        attribution = AttributionStore(self.path.with_name("attribution.sqlite"))
        await self.reopen(attribution=attribution)
        store = NoteHistoryStore(self.history, execute=self.execute)
        baseline = await store.async_load()
        now = datetime(2026, 12, 2, 12, tzinfo=UTC)
        saved = "2026-12-01T12:00:00Z"
        first = NotePlayground._capture(frame_with("A"), now, ACTOR, (ACTOR, saved))
        second = NotePlayground._capture(
            frame_with("B"), now + timedelta(seconds=1), ACTOR, (OTHER_ACTOR, saved)
        )
        current = baseline | {
            "revision": baseline["revision"] + 1,
            "frame": second.message.to_data(),
        }
        write = attribution.write

        def fail_second(connection, scope, action, subject, actor):
            if action == "history_saver" and actor == OTHER_ACTOR:
                raise OSError("synthetic attribution write failure")
            write(connection, scope, action, subject, actor)

        with (
            patch.object(attribution, "write", side_effect=fail_second),
            self.assertRaises(HistoryError),
        ):
            await store.async_save_with_history(current, (first, second))
        self.assertEqual(await store.async_load(), baseline)
        self.assertEqual(await self.history_rows(), [])
        self.assertEqual(await self.execute(attribution.snapshot), ())

        await store.async_save_with_history(current, (first, second))
        state, rows = await self.execute(self.history.list_metadata)
        self.assertEqual(len(rows), 2)
        for capture, saver in ((first, ACTOR), (second, OTHER_ACTOR)):
            self.assertEqual(
                await self.execute(
                    attribution.resolve,
                    state.store_id,
                    "history_saver",
                    capture.summary.identity + ":" + saved,
                ),
                saver,
            )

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
            board_saver=(computer_actor("saving-computer"), "2026-12-01T12:00:00Z"),
        )
        del before.data["schedule_revision"]
        before.data["schedules"][0]["ownership"] = dict(
            group=str(uuid4()),
            creator="making-computer",
            authorized_by="resuming-computer",
            private=False,
            approval=None,
        )
        path = self.path.with_name("schedules.sqlite")
        ledger = ScheduleStore(path)
        await self.execute(ledger.initialize)
        await self.execute(
            bind_seeded_note_partition,
            NoteHistoryStore(self.history, ledger, execute=self.execute),
            before.data,
        )
        attribution = AttributionStore(self.path.with_name("attribution.sqlite"))
        await self.execute(attribution.initialize)
        note = await self.reopen(path, attribution=attribution)
        generation = original["revision"]
        identity = original["entries"][0]["id"]
        self.assertTrue((await publish_frame(note, 1, frame_with("B")))[2])
        self.assertEqual((await note.snapshot())["revision"], 2)
        note = await self.reopen(path, attribution=attribution)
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
        after = await self.reopen(path, attribution=attribution)
        self.assertEqual((await after.schedules())["revision"], generation + 1)
        self.assertEqual((await after.snapshot())["frame"], frame_with("A").to_data())
        captured = next(row for row in await self.history_rows() if row.message == frame_with("A"))
        self.assertEqual(captured.actor_id, computer_actor("making-computer"))
        self.assertNotEqual(captured.actor_id, computer_actor("resuming-computer"))
        state, _ = await self.execute(self.history.list_metadata)
        self.assertEqual(
            await self.execute(
                attribution.resolve,
                state.store_id,
                "history_saver",
                captured.summary.identity + ":2026-12-01T12:00:00Z",
            ),
            computer_actor("saving-computer"),
        )

    async def test_current_checks_the_ledger_binding_without_expanding_schedules(self):
        ledger = ScheduleStore(self.path.with_name("schedules.sqlite"))
        await self.execute(ledger.initialize)
        store = NoteHistoryStore(self.history, ledger, execute=self.execute)
        await self.execute(store.initialize_note_target)
        note = NotePlayground(store)
        initial = await note.snapshot()
        with patch.object(ledger, "_read", side_effect=AssertionError("unexpected schedule read")):
            self.assertEqual(await note.snapshot(), initial)
            frame, revision = await note.read()
            self.assertEqual(frame.to_data(), initial["frame"])
            self.assertEqual(revision, initial["revision"])
            await self.execute(ledger.marker.write_text, f"{uuid4()}\n", "ascii")
            with self.assertRaisesRegex(HistoryError, "invalid_note_schedule_ledger"):
                await note.snapshot()

    async def test_note_schedule_edit_and_dispatch_keep_unrelated_ledger_rows_opaque(self):
        ledger = ScheduleStore(self.path.with_name("schedules.sqlite"))
        now = datetime(2026, 12, 2, 12, tzinfo=UTC)
        state = await self.execute(ledger.initialize)
        unrelated = schedule_request(
            state, id=str(uuid4()), definition=definition(local="2026-12-05T12:00")
        )
        await self.execute(ledger.mutate, unrelated, now, "UTC")
        store = NoteHistoryStore(self.history, ledger, execute=self.execute)
        await self.execute(store.initialize_note_target)
        note = NotePlayground(store)
        first, second = str(uuid4()), str(uuid4())
        row = await note.change_schedule(
            0,
            "create",
            now,
            row_id=first,
            local="2026-12-02T12:01",
            repeat="once",
            timezone="UTC",
            proposed=frame_with("B"),
        )
        row = await note.change_schedule(
            row["revision"],
            "create",
            now,
            row_id=second,
            local="2026-12-02T12:05",
            repeat="once",
            timezone="UTC",
            proposed=frame_with("C"),
        )
        committed = (ACTOR, str(uuid4()))
        load = json.loads

        def track(payload, **kwargs):
            value = load(payload, **kwargs)
            if value.get("id") in {unrelated["id"], unrelated["request_id"]}:
                self.fail("Unrelated Schedule payload decoded in the attached Note transaction")
            return value

        with patch("custom_components.vestahome.schedule_store.json.loads", side_effect=track):
            changed = await note.change_schedule(
                row["revision"],
                "edit",
                now,
                row_id=first,
                local="2026-12-02T12:02",
                repeat="once",
                operation=committed,
            )
            self.assertEqual([entry["id"] for entry in changed["entries"]], [first, second])
            await note.dispatch_schedules(datetime(2026, 12, 2, 12, 2, tzinfo=UTC))
            self.assertEqual(
                (await note.schedule_original(*committed))["receipt"], changed["receipt"]
            )
        persisted = await self.execute(ledger.snapshot)
        self.assertEqual([entry["id"] for entry in persisted["entries"]], [unrelated["id"]])
        self.assertEqual(
            [receipt["id"] for receipt in persisted["receipts"]], [unrelated["request_id"]]
        )
        self.assertEqual([row["id"] for row in persisted["note_entries"]], [second])
        self.assertEqual((await note.read())[0], frame_with("B"))
        self.assertEqual(len(await self.history_rows()), 1)

    async def test_favorite_commit_signals_only_note_current(self):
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
        await self.execute(NoteHistoryStore(self.history, ledger).initialize_note_target)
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
        await note.change_schedule(
            0,
            "create",
            now,
            local="2026-12-02T12:11",
            repeat="once",
            timezone="UTC",
            proposed=frame_with("B"),
        )
        before = await self.execute(ledger.snapshot)
        revision = (await note.snapshot())["revision"]
        settings = BoardSettingsStore.for_content(self.path.parent)
        native_targets = ("physical-flagship", "physical-note", "virtual-flagship")
        empty = BoardSettings().edit(
            {
                "revision": "0",
                "preferred_entry_id": None,
                "appearances": [
                    {"entry_id": identity, "appearance": "White"} for identity in native_targets
                ],
            },
            native_targets,
        )
        await self.execute(settings.save, BoardSettings(), empty)
        preferred = empty.select_startup(
            str(empty.revision), VIRTUAL_NOTE_STARTUP_ENTRY_ID, available=(), note_revision=0
        )
        prior_intent = BoardSaveIntent(empty, preferred, (), (), completed=True)
        cleared = preferred.clear_hidden_note_startup()
        clear = BoardSaveIntent(preferred, cleared, (), (), completed=True)
        await self.execute(settings.save, empty, preferred)
        await self.execute(settings.replace_intent, None, prior_intent)
        events = []
        self.history._refresh_notify = events.append
        with self.assertRaisesRegex(BoardSettingsError, "board_settings_changed"):
            await note.set_preferences(
                revision, visible=False, startup_clear=(settings, None, clear)
            )
        self.assertEqual(await self.execute(ledger.snapshot), before)
        self.assertEqual(await self.execute(settings.load), preferred)
        with patch.object(self.history, "_before_commit", side_effect=OSError("rollback")):
            with self.assertRaisesRegex(HistoryError, "history_unavailable"):
                await note.set_preferences(
                    revision, visible=False, startup_clear=(settings, prior_intent, clear)
                )
        self.assertEqual(await self.execute(ledger.snapshot), before)
        self.assertTrue((await note.snapshot())["visible"])
        self.assertEqual(events, [])
        self.assertEqual(await self.execute(settings.load), preferred)
        original = (ACTOR, str(uuid4()), str(uuid4()))
        native = SimpleNamespace(capture=lambda: ())
        hass = SimpleNamespace(data={STORAGE_KEY: note})
        owner = BoardSettingsHost(settings)
        manager = BoardManagement(
            owner,
            CombinedBoardSave(settings, BoardSaveJournal(settings.directory), self.execute, native),
            native,
            hass=hass,
        )
        owner.management = manager
        notify = Mock()
        dispatcher = SimpleNamespace(async_dispatcher_send=notify)
        with patch.dict(sys.modules, {"homeassistant.helpers.dispatcher": dispatcher}):
            hidden = await owner.run_management(
                lambda: manager.commit_note_visibility(
                    note,
                    revision,
                    False,
                    lambda: None,
                    visibility_original=original,
                    before_commit=lambda: None,
                ),
                affects_native_state=False,
            )
        self.assertFalse(hidden["visible"])
        self.assertEqual(owner.state, cleared)
        self.assertEqual(await self.execute(settings.load), cleared)
        self.assertEqual(await self.execute(settings.load_intent), clear)
        self.assertEqual(events, [("note_schedules", "boards", "note_current", "schedules")])

        def read_preferences():
            with settings._transaction() as connection:
                return connection.execute(
                    "SELECT target_id,appearance,hidden FROM target_preferences ORDER BY target_id"
                ).fetchall()

        self.assertEqual(
            dict(
                (key, (color, hidden))
                for key, color, hidden in await self.execute(read_preferences)
            ),
            {key: ("White", 0) for key in native_targets}
            | {VIRTUAL_NOTE_STARTUP_ENTRY_ID: (None, 1)},
        )
        note = await self.reopen(path)
        self.assertFalse((await note.snapshot())["visible"])
        self.assertEqual(
            await note.review_visibility(original, lambda: None), (revision + 1, False, False)
        )
        self.assertEqual((await note.schedules())["entries"][0]["state"], "paused")
        hass.data[STORAGE_KEY] = note
        with patch.dict(sys.modules, {"homeassistant.helpers.dispatcher": dispatcher}):
            shown = await owner.run_management(
                lambda: manager.virtual_settings(
                    {
                        "target": VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
                        "revision": revision + 1,
                        "visible": True,
                    },
                    lambda: None,
                ),
                affects_native_state=False,
            )
        self.assertTrue(shown["visible"])
        self.assertEqual(notify.call_args_list, [call(hass, VISIBILITY_SIGNAL)] * 2)
        rows = {row["id"]: row for row in (await self.execute(ledger.snapshot))["entries"]}
        self.assertEqual(rows[note_row["id"]]["state"], "paused")
        self.assertEqual(rows[note_row["id"]]["revision"], 2)
        self.assertEqual(rows[other["id"]]["state"], "active")
        paused = await note.schedules()
        self.assertEqual(paused["entries"][0]["state"], "paused")
        resumed = await note.change_schedule(
            paused["revision"], "resume", now, row_id=paused["entries"][0]["id"]
        )
        self.assertEqual(resumed["entries"][0]["state"], "active")
        await note.change_schedule(
            (await note.schedules())["revision"],
            "create",
            now,
            local=local,
            repeat="once",
            timezone="UTC",
            proposed=frame_with("A"),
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
        await self.execute(
            bind_seeded_note_partition, NoteHistoryStore(self.history, ledger), seed.data
        )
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

    async def test_startup_refuses_older_history_without_rewriting_it(self):
        path = self.path.with_name("schedules.sqlite")
        ledger = ScheduleStore(path)
        await self.execute(ledger.initialize)
        adapter = NoteHistoryStore(self.history, ledger, execute=self.execute)
        await self.execute(adapter.initialize_note_target)
        owner = NotePlayground(adapter)
        request = {
            "op": "publish_execute",
            "operation": str(uuid4()),
            "collection": str(uuid4()),
            "revision": 0,
            "frame": frame_with("B"),
        }
        await owner.publication(request, ACTOR, admitted, publisher="reviewed_user")

        def mark_retired_version():
            with closing(self.history._connect(readonly=False)) as connection:
                connection.execute("PRAGMA user_version=5")

        await self.execute(mark_retired_version)
        service = SimpleNamespace(
            _history_owner=lambda: SimpleNamespace(repository=self.history),
            _schedules=ledger,
            async_startup_read=self.execute,
            _call=self.execute,
        )
        history_bytes = self.path.read_bytes()
        schedule_bytes = path.read_bytes()
        with self.assertRaisesRegex(HistoryError, "unsupported_history_schema"):
            await self.execute(HistoryRepository(self.path).validate_startup)
        with self.assertRaisesRegex(HistoryError, "unsupported_history_schema"):
            await open_installed_note(service)
        self.assertEqual(self.path.read_bytes(), history_bytes)
        self.assertEqual(path.read_bytes(), schedule_bytes)

    async def test_paired_authority_loss_at_commit_rolls_back_current_receipt_and_history(self):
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

    async def test_restored_paused_schedule_and_atomic_retry_never_replay_missed_slots(self):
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
                await self.execute(bind_seeded_note_partition, owner, previous.data)
        self.assertEqual(await self.execute(ledger.snapshot), before)
        await self.execute(bind_seeded_note_partition, owner, previous.data)
        first = await self.execute(ledger.snapshot)
        await self.execute(bind_seeded_note_partition, owner, previous.data)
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

    async def test_registered_store_binds_only_fresh_state_and_reopens_without_writes(self):
        ledger = ScheduleStore(self.path.with_name("schedules.sqlite"))
        await self.execute(ledger.initialize)
        service = SimpleNamespace(
            _history_owner=lambda: SimpleNamespace(repository=self.history),
            _schedules=ledger,
            async_startup_read=self.execute,
            _call=self.execute,
        )
        self.assertNotIn("note_entries", await self.execute(ledger.snapshot))
        with patch.object(self.history, "_before_commit", side_effect=OSError("rollback binding")):
            with self.assertRaisesRegex(HistoryError, "history_unavailable"):
                await open_installed_note(service)
        self.assertNotIn("note_entries", await self.execute(ledger.snapshot))
        installed = await open_installed_note(service)
        self.assertEqual((await installed.schedules())["entries"], [])
        with patch.object(self.history, "_before_commit", side_effect=AssertionError("write")):
            await open_installed_note(service)

    async def test_fresh_note_binds_shared_stores_and_recovers_original_after_restart(self):
        history = HistoryInstallation(self.path.with_name("installed.sqlite"))
        ledger = ScheduleStore(self.path.with_name("schedules.sqlite"))
        service = SimpleNamespace(
            _history_owner=lambda: history,
            _schedules=ledger,
            async_startup_read=self.execute,
            _call=self.execute,
        )
        opened = await open_installed_note(service)
        initial = await self.execute(history.validate_startup)
        self.assertEqual(initial.schema_version, TYPED_HISTORY_VERSION)
        operation = (ACTOR, str(uuid4()))
        result = await opened.change_schedule(
            0,
            "create",
            datetime(2026, 12, 2, 12, 0, tzinfo=UTC),
            local="2026-12-02T12:01",
            repeat="once",
            timezone="UTC",
            proposed=frame_with("B"),
            operation=operation,
        )
        publish_request = dict(
            op="publish_execute",
            operation=str(uuid4()),
            collection=str(uuid4()),
            revision=(await opened.snapshot())["revision"],
            frame=frame_with("A"),
        )
        publication = await opened.publication(publish_request, ACTOR, admitted)
        self.assertTrue(publication["receipt"]["committed"])
        history = HistoryInstallation(history._store._path)
        service._schedules = ScheduleStore(ledger.path)
        reopened = await open_installed_note(service)
        with patch.object(
            service._schedules,
            "read_attached_target",
            side_effect=AssertionError("Publication original expanded the Schedule partition"),
        ):
            self.assertEqual(
                await reopened.publication(
                    publish_request | {"op": "publish_original"}, ACTOR, admitted
                ),
                publication,
            )
        self.assertEqual(
            (await reopened.schedule_original(*operation))["receipt"], result["receipt"]
        )
        self.assertEqual((await reopened.schedules())["entries"], result["entries"])
        final = await self.execute(history.validate_startup)
        self.assertEqual(
            (final.store_id, final.schema_version), (initial.store_id, initial.schema_version)
        )
        missing = ScheduleStore(self.path.with_name("missing.sqlite"))
        service._schedules = missing
        with self.assertRaisesRegex(HistoryError, "invalid_note_schedule_ledger"):
            await open_installed_note(service)
        self.assertFalse(missing.path.exists())
        service._schedules = ScheduleStore(ledger.path)
        settings = BoardSettingsStore.for_content(ledger.path.parent)
        await self.execute(
            settings.directory.rename, settings.directory.with_name("removed-settings")
        )
        with self.assertRaisesRegex(HistoryError, "invalid_history_store"):
            await open_installed_note(service)
        self.assertFalse(settings.directory.exists())

    async def test_current_has_its_own_row_and_an_original_survives_reopen(self):
        note = await self.reopen()
        request = {
            "op": "publish_execute",
            "operation": str(uuid4()),
            "collection": str(uuid4()),
            "revision": 0,
            "frame": frame_with("Heart"),
        }
        published = await note.publication(request, ACTOR, admitted)
        self.assertTrue(published["receipt"]["committed"])

        def stored_rows(connection, _state):
            (frame,) = connection.execute(
                "SELECT frame FROM virtual_board_current WHERE product='Note'"
            ).fetchone()
            self.assertIsNone(
                connection.execute(
                    "SELECT name FROM sqlite_schema WHERE name='note_preferences'"
                ).fetchone()
            )
            return json.loads(frame)

        frame = await self.execute(self.history._run, stored_rows)
        self.assertEqual(frame, request["frame"].to_data())
        settings = BoardSettingsStore.for_content(self.path.parent)
        _, (_, preferences), _, settings_originals = await self.execute(settings.backup_snapshot)
        self.assertNotIn("frame", preferences)
        self.assertEqual(settings_originals, ())
        reopened = await self.reopen()
        recovered = await reopened.publication(
            request | {"op": "publish_original"}, ACTOR, admitted
        )
        self.assertEqual(recovered["receipt"], published["receipt"])
        self.assertEqual(len(await self.history_rows()), 1)

        favorite = {
            "op": "board_settings_update",
            "operation": request["operation"],
            "collection": request["collection"],
            "revision": recovered["revision"],
            "favorite": True,
        }
        with self.assertRaisesRegex(ValueError, "already used"):
            await reopened.publication(favorite, ACTOR, admitted)
        favorite["operation"] = str(uuid4())
        with patch.object(self.history, "_after_commit", side_effect=OSError("lost response")):
            with self.assertRaisesRegex(HistoryError, "history_unavailable"):
                await reopened.publication(favorite, ACTOR, admitted)
        reopened = await self.reopen()
        lookup = favorite | {"op": "board_settings_original"}
        self.assertTrue(
            (await reopened.publication(lookup, ACTOR, admitted))["receipt"]["committed"]
        )
        self.assertIsNone((await reopened.publication(lookup, OTHER_ACTOR, admitted))["receipt"])
        _, _, _, settings_originals = await self.execute(settings.backup_snapshot)
        self.assertEqual([row["kind"] for row in settings_originals], ["favorite"])
        self.assertEqual(
            tuple(settings_originals[0]["owner"]),
            (
                ACTOR,
                favorite["collection"],
                favorite["operation"],
            ),
        )
        self.assertEqual(
            (await reopened.publication(request | {"op": "publish_original"}, ACTOR, admitted))[
                "receipt"
            ],
            published["receipt"],
        )

        state_writes = []
        write_state = NoteHistoryStore._write_state

        def count_writes(connection, state, data):
            before = connection.total_changes
            write_state(connection, state, data)
            state_writes.append(connection.total_changes - before)

        snapshot = await reopened.snapshot()
        with patch.object(NoteHistoryStore, "_write_state", staticmethod(count_writes)):
            edited = await reopened.set_preferences(snapshot["revision"], favorite=False)
        self.assertFalse(edited["favorite"])
        self.assertEqual(state_writes, [1])
        self.assertEqual((await reopened.snapshot())["frame"], frame)

    async def test_fresh_row_store_preserves_the_original_across_reopen_and_dispatch(self):
        ledger = ScheduleStore(self.path.with_name("schedules.sqlite"))
        await self.execute(ledger.initialize)
        adapter = NoteHistoryStore(self.history, ledger, execute=self.execute)
        await self.execute(adapter.initialize_note_target)
        service = SimpleNamespace(
            _history_owner=lambda: SimpleNamespace(repository=self.history),
            _schedules=ledger,
            async_startup_read=self.execute,
            _call=self.execute,
        )
        installed = await open_installed_note(service)
        now = datetime(2026, 12, 2, 12, 0, tzinfo=UTC)
        operation = (ACTOR, str(uuid4()))
        scheduled = await installed.change_schedule(
            0,
            "create",
            now,
            local="2026-12-02T12:01",
            repeat="daily",
            timezone="UTC",
            proposed=frame_with("B"),
            operation=operation,
        )
        other_operation = (OTHER_ACTOR, str(uuid4()))
        with patch.object(
            schedule_rows, "write_reviewed_rows", wraps=schedule_rows.write_reviewed_rows
        ) as write:
            other = await installed.change_schedule(
                scheduled["revision"],
                "create",
                now,
                local="2026-12-02T12:02",
                repeat="once",
                timezone="UTC",
                proposed=frame_with("C"),
                operation=other_operation,
            )
        write.assert_called_once()
        changed = write.call_args.args[2]
        other_id = other["entries"][1]["id"]
        self.assertEqual([row["id"] for row in changed["note_entries"]], [other_id])
        self.assertEqual([row["id"] for row in changed["note_receipts"]], [other_operation[1]])
        row_id = scheduled["entries"][0]["id"]
        with closing(ledger._connect(readonly=True)) as connection:
            payload = json.loads(
                connection.execute("SELECT payload FROM state WHERE singleton=1").fetchone()[0]
            )
            self.assertNotIn("virtual_note_initialized", payload)
            self.assertNotIn("row_groups", payload)
            self.assertEqual(
                connection.execute("PRAGMA user_version").fetchone(), (ROW_SCHEMA_VERSION,)
            )
            self.assertEqual(
                connection.execute(
                    "SELECT target_id,content_kind,count(*) FROM schedule_occurrences "
                    "GROUP BY target_id,content_kind"
                ).fetchall(),
                [(VIRTUAL_NOTE_PLAYBACK_TARGET_ID, "board", 2)],
            )
            self.assertEqual(
                connection.execute(
                    "SELECT count(*) FROM schedule_originals WHERE target_id=?",
                    (VIRTUAL_NOTE_PLAYBACK_TARGET_ID,),
                ).fetchone(),
                (2,),
            )
        installed = await open_installed_note(service)
        decoded = []
        load = json.loads

        def track(payload, **kwargs):
            row = load(payload, **kwargs)
            if "id" in row and "local" in row:
                decoded.append(row["id"])
            if "committed_revision" in row and "actor" in row:
                decoded.append(row["id"])
            return row

        with patch("custom_components.vestahome.schedule_store.json.loads", side_effect=track):
            preview = await installed.schedule_preview(other["revision"], row_id)
            self.assertEqual(preview["frame"], frame_with("B").to_data())
            self.assertEqual(decoded, [row_id])
            decoded.clear()
            result = await installed.schedule_original(*operation)
            self.assertEqual(result["receipt"], scheduled["receipt"])
            self.assertEqual(decoded, [operation[1]])
            self.assertEqual(set(result), {"receipt", "revision"})
        self.assertEqual(
            (await installed.schedule_original(*operation))["receipt"], scheduled["receipt"]
        )
        self.assertIsNone((await installed.schedule_original(OTHER_ACTOR, operation[1]))["receipt"])
        due = now + timedelta(minutes=1)
        with patch.object(
            installed._store, "_read", side_effect=AssertionError("Decoded unrelated Note rows")
        ):
            await installed.dispatch_schedules(now - timedelta(days=2))
        original_current = await installed.read()
        scheduler = ScheduleRuntime(
            service,
            lambda _identity: None,
            lambda: "UTC",
            clock=lambda: now,
            virtual_note_host=SimpleNamespace(note_playground=installed, connected_library=None),
        )
        self.addAsyncCleanup(scheduler.close)
        persist = installed._store.async_save_with_history

        async def retire_before_sqlite(*args, **kwargs):
            scheduler.invalidate()
            return await persist(*args, **kwargs)

        scheduler.clock = lambda: due
        with patch.object(installed._store, "async_save_with_history", retire_before_sqlite):
            await scheduler.tick()
        self.assertEqual(await installed.read(), original_current)
        self.assertEqual(await self.history_rows(), [])
        self.assertEqual(
            (await installed.schedule_original(*operation))["receipt"], scheduled["receipt"]
        )

        for change_definition in (False, True):
            with self.subTest(change_definition=change_definition):

                async def stale_selection(
                    *args, dispatch_due, replace_definition=change_definition, **kwargs
                ):
                    selection = replace(
                        dispatch_due,
                        occurrences=frozenset(
                            (key, digest, "0" * 64)
                            if replace_definition
                            else (key, "0" * 64, definition)
                            for key, digest, definition in dispatch_due.occurrences
                        ),
                    )
                    return await persist(*args, dispatch_due=selection, **kwargs)

                with (
                    patch.object(installed._store, "async_save_with_history", stale_selection),
                    self.assertRaisesRegex(HistoryError, "stale_note_history_state"),
                ):
                    await installed.dispatch_schedules(due)
        self.assertEqual(await installed.read(), original_current)
        self.assertEqual(await self.history_rows(), [])

        decoded.clear()
        with patch("custom_components.vestahome.schedule_store.json.loads", side_effect=track):
            await installed.dispatch_schedules(due)
        self.assertNotIn(operation[1], decoded)
        self.assertNotIn(other_operation[1], decoded)
        reopened = await open_installed_note(service)
        await reopened.dispatch_schedules(due)
        self.assertEqual((await reopened.read())[0], frame_with("B"))
        self.assertEqual(len(await self.history_rows()), 1)
        self.assertEqual(
            [row["id"] for row in (await reopened.schedules())["entries"]], [other_id, row_id]
        )
        self.assertEqual(
            (await reopened.schedule_original(*operation))["receipt"], scheduled["receipt"]
        )

    async def test_native_note_original_survives_ownership_handoff(self):
        note = await self.reopen()
        library = SimpleNamespace(service=SimpleNamespace(backup_paused=False))
        hass = SimpleNamespace(data={LIBRARY_KEY: library})
        _, _, admission = capture_native_publication_context(hass, standalone_only=True)
        original = str(uuid4())
        frame = frame_with("B")
        result = await native_virtual_note_publication(
            note, "native-admin", original, admission, revision=0, frame=frame
        )
        self.assertTrue(result["receipt"]["committed"])
        library.connected_required = True
        with self.assertRaisesRegex(LibraryError, "connected_policy_required"):
            admission()
        reopened = await self.reopen()
        recovered = await native_virtual_note_publication(
            reopened, "native-admin", original, lambda: None
        )
        other = await native_virtual_note_publication(
            reopened, "other-admin", original, lambda: None
        )
        self.assertEqual(recovered["receipt"], result["receipt"])
        self.assertIsNone(other["receipt"])
        self.assertEqual((await reopened.read())[0], frame)
        self.assertEqual(len(await self.history_rows()), 1)

    async def test_missed_occurrence_creates_no_history_after_reopen(self):
        schedule_path = self.path.with_name("schedules.sqlite")
        ledger = ScheduleStore(schedule_path)
        await self.execute(ledger.initialize)
        await self.execute(
            NoteHistoryStore(self.history, ledger, execute=self.execute).initialize_note_target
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
