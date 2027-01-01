"""Offline atomic Note publication History through the shared History repository."""

import hashlib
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
from custom_components.vestahome.domain.scheduling import LIMIT, ScheduleError
from custom_components.vestahome.gateway_approvals import ApprovalError
from custom_components.vestahome.gateway_commit_fence import CommitFence
from custom_components.vestahome.history_installation import HistoryInstallation
from custom_components.vestahome.history_repository import (
    TYPED_HISTORY_VERSION,
    HistoryRepository,
)
from custom_components.vestahome.library_database import LibraryStorageError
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
from custom_components.vestahome.publication_author import ASSISTANT_ACTOR, computer_actor
from custom_components.vestahome.schedule_runtime import ScheduleRuntime
from custom_components.vestahome.schedule_store import ScheduleStore, encode
from custom_components.vestahome.schedule_wire import dispatch as schedule_wire
from tests.attribution_fixture import leave_one_attribution_slot
from tests.note_history_fixture import bind_seeded_note_partition
from tests.schedule_due_fixture import review_due, target_change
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
        self.path = Path(directory) / "publication.sqlite3"
        self.installation = HistoryInstallation(self.path)
        self.pool = self.enterContext(ThreadPoolExecutor(max_workers=1))
        await self.execute(self.installation.initialize)
        self.history = await self.execute(lambda: self.installation.repository)

    async def execute(self, call, *args):
        return await PollingWorkerLoop.wait_for_storage(self.pool.submit(call, *args))

    async def reopen(self, *, attribution=None):
        self.installation = HistoryInstallation(self.path, attribution=attribution)
        await self.execute(self.installation.validate_startup)
        self.history = await self.execute(lambda: self.installation.repository)
        ledger = ScheduleStore(self.path, history=self.installation)
        return await open_installed_note(
            SimpleNamespace(
                _history_owner=lambda: self.installation,
                _schedules=ledger,
                async_startup_read=self.execute,
                _call=self.execute,
            )
        )

    async def history_rows(self):
        state, rows = await self.execute(self.history.list_metadata)
        return [await self.execute(self.history.get, row.identity, state.revision) for row in rows]

    async def test_batched_note_history_keeps_distinct_savers_and_rolls_back_together(self):
        from custom_components.vestahome import content_backup
        from custom_components.vestahome.history_wire import project
        from custom_components.vestahome.library_installation import InstallationRepository

        attribution = AttributionStore(self.path.with_name(content_backup.ATTRIBUTION_DATABASE))
        store = (await self.reopen(attribution=attribution))._store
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
        await self.reopen(attribution=attribution)
        state, rows = await self.execute(self.history.list_metadata)
        self.assertEqual(len(rows), 2)
        self.assertEqual(len(await self.execute(attribution.snapshot)), 2)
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

        def verify_backup():
            InstallationRepository(self.path.with_name("library.sqlite3"))._create_catalog()
            directory = self.path.with_name("backup")
            expected = content_backup.backup(self.path.parent, directory)
            self.assertEqual(content_backup.validate_backup(directory), expected)
            owner = HistoryInstallation(directory / self.path.name)
            owner.validate_startup()
            page = project(
                owner,
                AttributionStore(directory / attribution.path.name),
                lambda actor: dict(name="Publisher" if actor == ACTOR else "Saver", accent=None),
                include_saver=True,
            )
            self.assertEqual([row["author"] for row in page["entries"]], ["Publisher"] * 2)
            self.assertEqual(
                [row["last_saver"]["name"] for row in page["entries"]], ["Saver", "Publisher"]
            )

        await self.execute(verify_backup)
        await self.execute(
            self.history.delete,
            state.store_id,
            state.revision,
            str(uuid4()),
            tuple(row.identity for row in rows),
        )
        self.assertEqual(await self.execute(attribution.snapshot), ())
        self.assertEqual(await self.history_rows(), [])

    async def test_manual_note_schedule_commits_current_history_and_actor_original_once(self):
        from custom_components.vestahome.domain.assistant_playground import (
            VIRTUAL_NOTE_SCHEDULE_STORE_ID,
        )
        from custom_components.vestahome.note_schedule_request import execute_note_schedule

        now = datetime(2026, 12, 2, 12, tzinfo=UTC)
        note = await self.reopen()
        scheduled = await target_change(
            note,
            (await note.schedules())["revision"],
            "create",
            now,
            local="2026-12-02T12:01",
            repeat="once",
            timezone="UTC",
            proposed=frame_with("A"),
        )
        revision = scheduled["revision"]
        key = dict(product="Note", store_id=VIRTUAL_NOTE_SCHEDULE_STORE_ID)
        operation = str(uuid4())
        change = dict(
            **key,
            op="publish_now",
            generation=str(revision),
            request_id=operation,
            id=scheduled["entries"][0]["id"],
            revision=revision,
            confirm=True,
            override_quiet=False,
        )
        original = dict(**key, op="original", operation=operation)

        scheduler = ScheduleRuntime(
            SimpleNamespace(), lambda _: None, lambda: "UTC", clock=lambda: now
        )

        async def call(request, actor="admin"):
            return await execute_note_schedule(
                note, request, "UTC", lambda: None, actor_id=actor, scheduler=scheduler
            )

        scheduler.service.connected_schedules = object()
        with self.assertRaisesRegex(ScheduleError, "connected_policy_required"):
            await call(change)
        scheduler.service.connected_schedules = None
        with self.assertRaisesRegex(ScheduleError, "stale_schedules"):
            await call(change | {"revision": revision + 1})
        scheduler.native_rotations = SimpleNamespace(target_key=lambda key: ("rotation", key))
        reserved = scheduler.native_rotations.target_key(VIRTUAL_NOTE_SCHEDULE_STORE_ID)
        scheduler._reserved.add(reserved)
        with self.assertRaisesRegex(ScheduleError, "schedule_running"):
            await call(change)
        scheduler._reserved.remove(reserved)
        with (
            patch.object(self.history, "_before_commit", side_effect=ScheduleError("blocked")),
            self.assertRaisesRegex(ScheduleError, "blocked"),
        ):
            await call(change)
        note = await self.reopen()
        self.assertEqual(await note.schedules(), scheduled)
        self.assertEqual(await self.history_rows(), [])
        self.assertIsNone((await call(original))["receipt"])
        reply = await call(change)
        self.assertEqual(reply["publication_outcome"], "published")
        note = await self.reopen()
        self.assertIsNone((await call(original, "another"))["receipt"])
        self.assertEqual((await call(original))["receipt"], reply["receipt"])
        self.assertEqual((await note.snapshot())["frame"], frame_with("A").to_data())
        self.assertEqual((await note.schedules())["entries"], [])
        with self.assertRaisesRegex(ScheduleError, "schedule_action_pending"):
            await call(change)
        self.assertEqual([row.message for row in await self.history_rows()], [frame_with("A")])

    async def test_note_schedule_preview_survives_publication_and_history_keeps_creator(self):
        now = datetime(2026, 12, 2, 12, tzinfo=UTC)
        before = MemoryStore()
        previous = NotePlayground(before)
        operation = str(uuid4())
        original = await target_change(
            previous,
            0,
            "create",
            now,
            local="2026-12-02T12:01",
            repeat="once",
            timezone="UTC",
            proposed=frame_with("A"),
            operation=(ACTOR, operation),
            decorate=lambda row: row.update(
                board_saver=[computer_actor("saving-computer"), "2026-12-01T12:00:00Z"]
            ),
        )
        before.data["schedules"][0]["ownership"] = dict(
            group=str(uuid4()),
            creator="making-computer",
            authorized_by="resuming-computer",
            private=False,
            approval=None,
        )
        path = self.path
        ledger = ScheduleStore(path)
        await self.execute(ledger.initialize)
        await self.execute(
            bind_seeded_note_partition,
            NoteHistoryStore(self.history, ledger, execute=self.execute),
            before.data,
        )
        attribution = AttributionStore(self.path.with_name("attribution.sqlite"))
        await self.execute(attribution.initialize)
        note = await self.reopen(attribution=attribution)
        generation = original["revision"]
        identity = original["entries"][0]["id"]
        self.assertTrue((await publish_frame(note, 1, frame_with("B")))[2])
        self.assertEqual((await note.snapshot())["revision"], 2)
        note = await self.reopen(attribution=attribution)
        self.assertEqual((await note.schedules())["revision"], generation)
        self.assertEqual(
            (await note.schedule_preview(generation, identity))["frame"], frame_with("A").to_data()
        )
        self.assertEqual(
            (await note.schedule_original(ACTOR, operation))["receipt"], original["receipt"]
        )

        async def review(rows):
            self.assertEqual(rows[0]["ownership"]["authorized_by"], "resuming-computer")
            return {row["id"]: row["ownership"]["group"] for row in rows}, None, None

        await review_due(note, now + timedelta(minutes=1), review_owned=review)
        after = await self.reopen(attribution=attribution)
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
        ledger = ScheduleStore(self.path)
        await self.execute(ledger.initialize)
        store = NoteHistoryStore(self.history, ledger, execute=self.execute)
        await self.execute(store.initialize_note_target)
        note = NotePlayground(store)
        request = {
            "op": "publish_execute",
            "operation": str(uuid4()),
            "collection": str(uuid4()),
            "revision": 0,
            "frame": frame_with("Heart"),
        }
        with patch.object(store, "_read_ledger", side_effect=AssertionError):
            published = await note.publication(request, ACTOR, admitted)
        lookup = request | {"op": "publish_original"}
        initial = await note.snapshot()

        def replace_logical_schedule_identity():
            with closing(ledger._connect()) as connection:
                (payload,) = connection.execute("SELECT payload FROM schedule_state").fetchone()
                replacement = encode(json.loads(payload) | {"store_id": str(uuid4())})
                connection.execute(
                    "UPDATE schedule_state SET payload=?,digest=?",
                    (replacement, hashlib.sha256(replacement.encode()).hexdigest()),
                )

        with patch.object(ledger, "_read", side_effect=AssertionError("unexpected schedule read")):
            self.assertEqual(await note.snapshot(), initial)
            frame, revision = await note.read()
            self.assertEqual(frame.to_data(), initial["frame"])
            self.assertEqual(revision, initial["revision"])
            self.assertEqual(await note.publication(lookup, ACTOR, admitted), published)
            await self.execute(replace_logical_schedule_identity)
            with self.assertRaisesRegex(HistoryError, "invalid_note_schedule_ledger"):
                await note.snapshot()
            with self.assertRaisesRegex(HistoryError, "invalid_note_schedule_ledger"):
                await note.publication(lookup, ACTOR, admitted)

    async def test_at_capacity_publication_rechecks_current_without_schedule_payloads(self):
        staged = MemoryStore()
        now = datetime(2026, 12, 2, 12, tzinfo=UTC)
        await target_change(
            NotePlayground(staged),
            0,
            "create",
            now,
            local="2026-12-02T12:01",
            repeat="once",
            timezone="UTC",
            proposed=frame_with("B"),
            operation=(ACTOR, str(uuid4())),
        )
        seed = staged.data["schedules"][0]
        for offset in range(2, LIMIT + 1):
            local = (now + timedelta(minutes=offset)).strftime("%Y-%m-%dT%H:%M")
            staged.data["schedules"].append(seed | {"id": str(uuid4()), "local": local})
        ledger = ScheduleStore(self.path)
        await self.execute(ledger.initialize)
        store = NoteHistoryStore(self.history, ledger, execute=self.execute)
        await self.execute(bind_seeded_note_partition, store, staged.data)
        before = await self.execute(ledger.snapshot)
        self.assertEqual(len(before["note_entries"]), LIMIT)
        self.assertTrue(before["note_receipts"])
        note = NotePlayground(store)
        request = {
            "op": "publish_execute",
            "operation": str(uuid4()),
            "collection": str(uuid4()),
            "revision": 1,
            "frame": frame_with("A"),
        }
        with (
            patch.object(ledger, "read_target_in_transaction", side_effect=AssertionError),
            patch.object(ledger, "apply_virtual_note_change", side_effect=AssertionError),
        ):
            published = await note.publication(request, ACTOR, admitted)
        self.assertTrue(published["receipt"]["committed"])
        reopened = await self.reopen()
        lookup = request | {"op": "publish_original"}
        self.assertEqual(await reopened.publication(lookup, ACTOR, admitted), published)
        self.assertEqual(await self.execute(ledger.snapshot), before)
        self.assertEqual(len(await self.history_rows()), 1)

    async def test_note_schedule_edit_and_dispatch_keep_unrelated_ledger_rows_opaque(self):
        ledger = ScheduleStore(self.path)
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
        row = await target_change(
            note,
            0,
            "create",
            now,
            row_id=first,
            local="2026-12-02T12:01",
            repeat="once",
            timezone="UTC",
            proposed=frame_with("B"),
        )
        row = await target_change(
            note,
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
            changed = await target_change(
                note,
                row["revision"],
                "edit",
                now,
                row_id=first,
                local="2026-12-02T12:02",
                repeat="once",
                timezone="UTC",
                operation=committed,
            )
            self.assertEqual([entry["id"] for entry in changed["entries"]], [first, second])
            await review_due(note, datetime(2026, 12, 2, 12, 2, tzinfo=UTC))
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

    async def test_note_room_edit_recovers_after_native_effect_and_tracks_external_changes(self):
        from tests.note_history_fixture import edit_note_profile, note_editor

        ledger = ScheduleStore(self.path)
        await self.execute(ledger.initialize)
        await self.execute(NoteHistoryStore(self.history, ledger).initialize_note_target)
        note = await self.reopen()
        owner = note_editor(note)
        manager = owner.management
        native = manager.native
        commit = manager.transaction.store.replace_intent

        def crash(before, after):
            if after.completed:
                raise OSError("interrupted after native write")
            return commit(before, after)

        with patch.object(manager.transaction.store, "replace_intent", side_effect=crash):
            with self.assertRaises(BoardSettingsError):
                await edit_note_profile(owner, "White", "area-a")
        preview = await manager.workspace(lambda: None)
        self.assertEqual(
            preview["note"]["profile"],
            {"appearance": "Black", "area_id": "area-a", "name": "Playground Assistant Note"},
        )
        self.assertTrue(preview["boards"]["recovery"]["can_finish"])
        self.assertEqual(
            preview["boards"]["recovery"]["requested"]["note"],
            {"appearance": "White", "area_id": "area-a", "name": "Playground Assistant Note"},
        )
        native.devices.note_device.id = "replacement"
        with self.assertRaisesRegex(BoardSettingsError, "board_settings_changed"):
            await manager.dispatch(
                "finish",
                {"baseline": preview["boards"]["baseline"], "confirm": True},
                lambda: None,
            )
        conflict = (await manager.workspace(lambda: None))["boards"]["recovery"]
        self.assertFalse(conflict["can_finish"])
        native.devices.note_device.id = "native-note"
        await manager.dispatch(
            "finish", {"baseline": preview["boards"]["baseline"], "confirm": True}, lambda: None
        )
        self.assertEqual(len(native.devices.writes), 1)
        self.assertIsNone(native.devices.device.area_id)
        self.assertEqual(
            (await note.snapshot())["profile"], {"appearance": "White", "area_id": "area-a"}
        )
        completed = await self.execute(owner.store.load_intent)
        await self.execute(owner.store.replace_intent, completed, None)
        await self.execute(owner.store.replace_intent, None, completed)
        self.assertEqual((await note.snapshot())["revision"], 1)
        before = native.capture()
        native.devices.note_device.area_id = "area-b"
        await manager.observe_external_rooms(before, native.capture(), lambda: None)
        self.assertEqual((await note.settings_snapshot())["profile"]["area_id"], "area-b")
        self.assertEqual((await note.target_presentation())[2], "White")
        self.assertEqual(
            (await manager.workspace(lambda: None))["note"]["profile"]["area_id"], "area-b"
        )
        self.assertIsNone((await manager.workspace(lambda: None))["boards"]["recovery"])
        untouched = await edit_note_profile(owner, "White", "area-b")
        self.assertEqual(len(native.devices.writes), 1)
        changed = await edit_note_profile(owner, "White", None)
        self.assertEqual(changed["note"]["revision"], untouched["note"]["revision"])
        self.assertIsNone(changed["note"]["profile"]["area_id"])
        self.assertIsNone(native.devices.device.area_id)
        self.assertEqual(len(native.devices.writes), 2)

    async def test_reviewed_note_edit_keeps_current_and_schedules_and_survives_lost_reply(self):
        ledger = ScheduleStore(self.path)
        await self.execute(ledger.initialize)
        await self.execute(NoteHistoryStore(self.history, ledger).initialize_note_target)
        note = await self.reopen()
        from tests.note_history_fixture import note_editor

        owner = note_editor(note)
        manager = owner.management
        hass = manager.hass
        manager.native.area_registry.async_list_areas()[1].id = "office"

        async def request(action="read_workspace", payload=None):
            return await owner.run_management(
                lambda: manager.dispatch(action, payload, lambda: None)
            )

        before = await self.execute(ledger.snapshot)
        with patch.object(ScheduleStore, "read_target_in_transaction", side_effect=AssertionError):
            with patch(
                "custom_components.vestahome.note_history_store.read_frame",
                side_effect=AssertionError,
            ):
                review = await request()
            change = {
                "entry_id": VIRTUAL_NOTE_STARTUP_ENTRY_ID,
                "revision": review["boards"]["revision"],
                "baseline": review["boards"]["baseline"],
                "target_revision": review["note"]["revision"],
                "profile": {"appearance": "White", "area_id": "office"},
            }
            with self.assertRaisesRegex(BoardSettingsError, "board_settings_changed"):
                await request("save_target", change | {"target_revision": 99})
            unchanged = await request(
                "save_target", change | {"profile": review["note"]["profile"]}
            )
            self.assertEqual(unchanged, review)
            await request("save_target", change)
        hass.data[STORAGE_KEY] = await self.reopen()
        with patch.object(hass.data[STORAGE_KEY], "set_preferences") as resend:
            current = await request()
            resend.assert_not_awaited()
        self.assertEqual(
            current["note"]["profile"], change["profile"] | {"name": "Playground Assistant Note"}
        )
        self.assertEqual(current["note"]["revision"], change["target_revision"] + 1)
        self.assertEqual(current["boards"]["boards"], review["boards"]["boards"])
        rename = {
            **change,
            "revision": current["boards"]["revision"],
            "baseline": current["boards"]["baseline"],
            "target_revision": current["note"]["revision"],
            "profile": change["profile"] | {"name": "Office Note"},
        }
        devices = manager.native.devices
        await request("save_target", rename)
        hass.data[STORAGE_KEY] = await self.reopen()
        renamed = await request()
        self.assertIsNone(renamed["boards"]["recovery"])
        self.assertEqual(renamed["note"]["profile"], rename["profile"])
        self.assertEqual(renamed["note"]["revision"], current["note"]["revision"])
        self.assertEqual(renamed["note"]["device_id"], current["note"]["device_id"])
        self.assertEqual(renamed["boards"]["boards"], current["boards"]["boards"])
        self.assertEqual(devices.writes, [{"area_id": "office"}, {"name_by_user": "Office Note"}])
        with self.assertRaisesRegex(BoardSettingsError, "board_settings_changed"):
            await request("save_target", rename)
        self.assertEqual(len(devices.writes), 2)
        prior = manager.native.capture()
        devices.note_device.name_by_user = "Guest Note"
        await manager.observe_external_rooms(prior, manager.native.capture(), lambda: None)
        external = await request()
        self.assertIsNone(external["boards"]["recovery"])
        self.assertEqual(external["note"]["profile"]["name"], "Guest Note")
        self.assertEqual(external["note"]["revision"], renamed["note"]["revision"])
        self.assertEqual(len(devices.writes), 2)
        self.assertEqual(await self.execute(ledger.snapshot), before)
        self.assertEqual(await self.history_rows(), [])

    async def test_hide_pauses_shared_note_rotations_in_the_visibility_transaction(self):
        from custom_components.vestahome.domain.assistant_playground import (
            VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
        )
        from custom_components.vestahome.domain.message import NoteMessage
        from custom_components.vestahome.domain.publication_content import encode
        from custom_components.vestahome.domain.rotation_sources import BLANK_SOURCE_ID
        from custom_components.vestahome.domain.rotations import BoardRotation, RotationEntry

        path = self.path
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
        note = await self.reopen()
        before = await self.execute(ledger.snapshot)
        with self.assertRaisesRegex(ScheduleError, "note_schedule_conflict"):
            await target_change(
                note,
                0,
                "create",
                now,
                local=local,
                repeat="once",
                timezone="UTC",
                proposed=frame_with("A"),
            )
        self.assertEqual(await self.execute(ledger.snapshot), before)
        await target_change(
            note,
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
        settings = BoardSettingsStore(self.path.parent)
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
        cleared = preferred.select_startup(str(preferred.revision), None, available=())
        clear = BoardSaveIntent(preferred, cleared, (), (), completed=True)
        await self.execute(settings.save, empty, preferred)
        self.assertNotIn("favorite", await note.snapshot())
        self.assertEqual(
            (await self.execute(settings.load)).preferred, VIRTUAL_NOTE_STARTUP_ENTRY_ID
        )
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
        native = SimpleNamespace(capture=lambda: (), areas=lambda: [])
        hass = SimpleNamespace(data={STORAGE_KEY: note})
        owner = BoardSettingsHost(settings)
        manager = BoardManagement(
            owner,
            CombinedBoardSave(settings, self.execute, native),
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

        def read_preferences(connection):
            fields = {row[1] for row in connection.execute("PRAGMA table_info(target_preferences)")}
            self.assertTrue(fields.isdisjoint({"favorite", "area_id"}))
            return connection.execute(
                "SELECT target_id,appearance,hidden FROM target_preferences ORDER BY target_id"
            ).fetchall()

        self.assertEqual(
            dict(
                (key, (color, hidden))
                for key, color, hidden in await self.execute(settings._run, read_preferences)
            ),
            {key: ("White", 0) for key in native_targets}
            | {VIRTUAL_NOTE_STARTUP_ENTRY_ID: (None, 1)},
        )
        note = await self.reopen()
        self.assertFalse((await note.snapshot())["visible"])
        self.assertEqual(
            await note.review_visibility(original, lambda: None), (revision + 1, False, False)
        )
        self.assertEqual((await note.schedules())["entries"][0]["state"], "paused")
        hass.data[STORAGE_KEY] = note
        with patch.dict(sys.modules, {"homeassistant.helpers.dispatcher": dispatcher}):
            review = await manager.dispatch("read_workspace", None, lambda: None)
            shown = await owner.run_management(
                lambda: manager.dispatch(
                    "save_target",
                    {
                        "entry_id": VIRTUAL_NOTE_STARTUP_ENTRY_ID,
                        "revision": review["boards"]["revision"],
                        "baseline": review["boards"]["baseline"],
                        "target_revision": revision + 1,
                        "visible": True,
                    },
                    lambda: None,
                ),
            )
        self.assertTrue(shown["note"]["visible"])
        self.assertEqual(notify.call_args_list, [call(hass, VISIBILITY_SIGNAL)] * 2)
        rows = {row["id"]: row for row in (await self.execute(ledger.snapshot))["entries"]}
        self.assertEqual(rows[note_row["id"]]["state"], "paused")
        self.assertEqual(rows[note_row["id"]]["revision"], 2)
        self.assertEqual(rows[other["id"]]["state"], "active")
        paused = await note.schedules()
        self.assertEqual(paused["entries"][0]["state"], "paused")
        resumed = await target_change(
            note, paused["revision"], "resume", now, row_id=paused["entries"][0]["id"]
        )
        self.assertEqual(resumed["entries"][0]["state"], "active")
        await target_change(
            note,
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

    async def test_once_note_displaces_recurring_rotation_in_the_frame_transaction(self):
        from custom_components.vestahome import publication_activity
        from custom_components.vestahome.domain.message import NoteMessage
        from custom_components.vestahome.domain.publication_content import encode
        from custom_components.vestahome.domain.rotation_sources import BLANK_SOURCE_ID
        from custom_components.vestahome.domain.rotations import BoardRotation, RotationEntry

        now = datetime(2026, 12, 2, 12, tzinfo=UTC)
        due = now + timedelta(minutes=1)
        local = "2026-12-02T12:01"
        seed = MemoryStore()
        operation = ACTOR, str(uuid4())
        await target_change(
            NotePlayground(seed),
            0,
            "create",
            now,
            local=local,
            repeat="once",
            timezone="UTC",
            proposed=frame_with("A"),
            operation=operation,
            decorate=lambda row: row.update(board_saver=[OTHER_ACTOR, "2026-12-01T12:00:00Z"]),
        )
        ledger = ScheduleStore(self.path)
        state = await self.execute(ledger.initialize)
        rotation = BoardRotation(
            tuple(RotationEntry(uuid4(), BLANK_SOURCE_ID, NoteMessage.blank()) for _ in range(2))
        )
        fields = definition(local, "daily", VIRTUAL_NOTE_PLAYBACK_TARGET_ID)
        fields["message"] = encode(rotation)
        change = schedule_request(state, id=str(uuid4()), definition=fields)
        await self.execute(ledger.mutate, change, now, "UTC")
        await self.execute(
            bind_seeded_note_partition, NoteHistoryStore(self.history, ledger), seed.data
        )
        before = await self.execute(ledger.snapshot)
        attribution = AttributionStore(self.path.with_name("attribution.sqlite"))
        await self.execute(attribution.initialize)
        note = await self.reopen(attribution=attribution)
        original = await note.schedule_original(*operation)
        event = publication_activity.PublicationActivity(
            str(uuid4()), "synthetic", True, "schedule", due.isoformat()
        )

        def queue():
            return self.history._run(partial(publication_activity._page, after=0))

        stale = before["entries"][0] | {"id": str(uuid4())}
        for candidates in ([], [*before["entries"], stale]):
            with self.assertRaisesRegex(ScheduleError, "stale_note_history_state"):
                await review_due(note, due, entries=candidates, started=now)
            self.assertEqual(await self.execute(ledger.snapshot), before)

        for target, hook in (
            (ScheduleStore, "_before_commit"),
            (HistoryRepository, "_append_record"),
            (publication_activity, "append"),
            (attribution, "write"),
            (HistoryRepository, "_before_commit"),
        ):
            with self.subTest(hook=hook):
                note._publication_activity = lambda _: event
                with (
                    patch.object(target, hook, side_effect=OSError("rollback")) as fault,
                    self.assertRaises(HistoryError),
                ):
                    await review_due(note, due, entries=before["entries"], started=now)
                self.assertTrue(fault.called)
                note = await self.reopen(attribution=attribution)
                self.assertEqual(await self.execute(ledger.snapshot), before)
                self.assertEqual((await note.read())[0], NoteMessage.blank())
                self.assertEqual(await self.history_rows(), [])
                self.assertEqual(await self.execute(attribution.snapshot), ())
                self.assertEqual(await self.execute(queue), [])

        note._publication_activity = lambda _: event
        with (
            patch.object(self.history, "_after_commit", side_effect=OSError("lost reply")),
            self.assertRaises(HistoryError),
        ):
            await review_due(note, due, entries=before["entries"], started=now)
        reopened = await self.reopen(attribution=attribution)
        after = await self.execute(ledger.snapshot)
        await review_due(reopened, due, entries=after["entries"], started=now)
        self.assertEqual(await self.execute(ledger.snapshot), after)
        self.assertEqual(after["note_entries"], [])
        self.assertEqual(after["receipts"], before["receipts"])
        receipt = await reopened.schedule_original(*operation)
        self.assertEqual(receipt["receipt"], original["receipt"])
        self.assertEqual((await reopened.read())[0], frame_with("A"))
        self.assertEqual([row.message for row in await self.history_rows()], [frame_with("A")])
        self.assertTrue(await self.execute(attribution.snapshot))
        self.assertEqual([row[1] for row in await self.execute(queue)], [event])
        self.assertCountEqual(
            [(row["local"], row["state"], row["reason"]) for row in after["entries"]],
            [("2026-12-03T12:01", "active", ""), (local, "missed", "schedule_conflict")],
        )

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
        await target_change(
            NotePlayground(seed),
            0,
            "create",
            now,
            local=local,
            repeat="daily",
            timezone="UTC",
            proposed=frame_with("A"),
        )
        path = self.path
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

        note = await self.reopen()
        await review_due(note, due, started=now, entries=before["entries"])
        note = await self.reopen()
        await review_due(note, due, started=now, entries=before["entries"])
        schedules = await self.execute(ledger.snapshot)
        missed, upcoming = schedules["note_entries"]
        self.assertEqual(missed["local"], local)
        self.assertEqual(missed["reason"], "schedule_conflict")
        self.assertEqual(upcoming["local"], "2026-12-03T12:01")
        self.assertEqual(await self.history_rows(), [])
        self.assertIsNotNone((await self.execute(ledger.claim, change["id"], 1))[0])

    async def test_scoped_publication_rolls_back_each_write_before_reopen(self):
        from custom_components.vestahome import note_history_store, publication_activity

        attribution = AttributionStore(self.path.with_name("attribution.sqlite"))
        await self.execute(attribution.initialize)
        note = await self.reopen(attribution=attribution)
        ledger = ScheduleStore(self.path)
        before = await self.execute(ledger.snapshot)
        request = {
            "op": "publish_execute",
            "operation": str(uuid4()),
            "collection": str(uuid4()),
            "revision": 0,
            "frame": frame_with("A"),
        }
        event = publication_activity.PublicationActivity(
            str(uuid4()), "synthetic", True, "schedule", datetime.now(UTC).isoformat()
        )

        def queue():
            return self.history._run(partial(publication_activity._page, after=0))

        for target, hook in (
            (note_history_store, "retain_revision"),
            (NoteHistoryStore, "_write_state"),
            (HistoryRepository, "_append_record"),
            (publication_activity, "append"),
            (attribution, "write"),
            (HistoryRepository, "_before_commit"),
        ):
            with self.subTest(hook=hook):
                note._publication_activity = lambda _: event
                with (
                    patch.object(target, hook, side_effect=OSError("rollback")) as fault,
                    self.assertRaises(HistoryError),
                ):
                    await note.publication(
                        request,
                        ACTOR,
                        admitted,
                        publisher=ACTOR,
                        saver=(OTHER_ACTOR, "2026-12-01T12:00:00Z"),
                    )
                self.assertTrue(fault.called)
                note = await self.reopen(attribution=attribution)
                original = await note.publication(
                    request | {"op": "publish_original"}, ACTOR, admitted
                )
                self.assertEqual(original["revision"], 0)
                self.assertIsNone(original["receipt"])
                self.assertEqual(await self.history_rows(), [])
                self.assertEqual(await self.execute(attribution.snapshot), ())
                self.assertEqual(await self.execute(queue), [])
                self.assertEqual(await self.execute(ledger.snapshot), before)

    async def test_full_attribution_keeps_note_original_and_frees_only_the_deleted_saver(self):
        audit = AttributionStore(self.path.with_name("attribution.sqlite3"))
        await self.execute(audit.initialize)
        await self.execute(leave_one_attribution_slot, audit)
        note = await self.reopen(attribution=audit)
        before = await self.execute(audit.snapshot)
        request = dict(
            op="publish_execute",
            operation=str(uuid4()),
            collection=str(uuid4()),
            revision=0,
            frame=frame_with("A"),
        )
        saver = (OTHER_ACTOR, "2026-12-01T12:00:00Z")
        # The publisher is embedded. The final free slot is enough for its saver.
        first = await note.publication(request, ACTOR, admitted, publisher=ACTOR, saver=saver)
        self.assertTrue(first["receipt"]["committed"])
        second = dict(request, operation=str(uuid4()), revision=1, frame=frame_with("B"))
        with self.assertRaisesRegex(LibraryStorageError, "attribution_capacity"):
            await note.publication(second, ACTOR, admitted, publisher=ACTOR, saver=saver)

        note = await self.reopen(attribution=audit)
        lookup = dict(request, op="publish_original")
        self.assertEqual(await note.publication(lookup, ACTOR, admitted), first)
        self.assertIsNone((await note.publication(lookup, OTHER_ACTOR, admitted))["receipt"])
        refused = await note.publication(dict(second, op="publish_original"), ACTOR, admitted)
        self.assertIsNone(refused["receipt"])
        self.assertEqual(refused["revision"], 1)
        self.assertEqual((await note.snapshot())["frame"], request["frame"].to_data())
        state, rows = await self.execute(self.history.list_metadata)
        self.assertEqual(len(rows), 1)
        capture = rows[0].identity
        self.assertEqual((await self.history_rows())[0].actor_id, ACTOR)
        keys = set(await self.execute(audit.snapshot)) - set(before)
        self.assertEqual(
            keys, {(state.store_id, "history_saver", capture + ":" + saver[1], saver[0])}
        )
        await self.execute(
            self.history.delete, state.store_id, state.revision, str(uuid4()), (capture,)
        )
        self.assertEqual(await self.execute(audit.snapshot), before)
        note = await self.reopen(attribution=audit)
        self.assertEqual(await note.publication(lookup, ACTOR, admitted), first)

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
        self.assertEqual(changes, [("note_history", "note_current")])
        note = await self.reopen()
        self.history._refresh_notify = changes.append
        lookup = request | {"op": "publish_original"}
        self.assertIsNone((await note.publication(lookup, OTHER_ACTOR, admitted))["receipt"])
        original = await note.publication(lookup, ACTOR, admitted)
        self.assertTrue(original["receipt"]["committed"])
        self.assertEqual(await note.publication(request, ACTOR, admitted), original)
        self.assertEqual(changes, [("note_history", "note_current")])
        rows = await self.history_rows()
        self.assertEqual(len(rows), 2)
        capture = next(row for row in rows if row.summary.target_id == TARGET_ID)
        self.assertEqual(capture.message, frame)
        self.assertEqual(capture.actor_id, "reviewed_user")
        self.assertIn(flagship, rows)
        state, _ = await self.execute(self.history.list_metadata)
        await self.execute(self.check_product_scoped_computer_history, state, capture, flagship)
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
        path = self.path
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
            _history_owner=lambda: self.installation,
            _schedules=ledger,
            async_startup_read=self.execute,
            _call=self.execute,
        )
        history_bytes = self.path.read_bytes()
        with self.assertRaisesRegex(HistoryError, "unsupported_history_schema"):
            await self.execute(HistoryRepository(self.path).validate_startup)
        with self.assertRaisesRegex(HistoryError, "unsupported_history_schema"):
            await open_installed_note(service)
        self.assertEqual(self.path.read_bytes(), history_bytes)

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

    def check_product_scoped_computer_history(self, state, capture, flagship):
        collection = str(uuid4())

        def transaction(operation, *, access, rotation, write, before_commit):
            self.assertTrue(rotation)
            return self.history._run(
                lambda connection, _: operation(
                    SimpleNamespace(
                        records=SimpleNamespace(connection=connection, rotation_schema="main")
                    )
                ),
                write=write,
                before_commit=before_commit,
            )

        service = SimpleNamespace(
            _startup_collection=collection,
            backup_paused=False,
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
            history_authors=lambda _roles: None,
            repository=SimpleNamespace(
                query=lambda _access, _request: {"collection": collection}, _transaction=transaction
            ),
        )
        from custom_components.vestahome.connected_library_repository import (
            ConnectedLibraryRepository,
        )

        host.repository.require_collection = ConnectedLibraryRepository.require_collection.__get__(
            host.repository
        )
        access = SimpleNamespace(check=lambda: None, verified_roles=lambda: {})
        captured = SimpleNamespace(
            access=access, request={"collection": collection, "op": "history_list"}
        )
        targets = {"Note": {capture.summary.target_id: capture.summary.target_id}, "Flagship": {}}
        fence = SimpleNamespace(claim=lambda: None)
        result = json.loads(computer_history(host, captured, fence, targets))["result"]
        self.assertEqual(result["schema_version"], 5)
        self.assertEqual(result["capture_schema_version"], 4)
        self.assertCountEqual(
            [(row["id"], row["product"]) for row in result["entries"]],
            [(flagship.summary.identity, "Flagship"), (capture.summary.identity, "Note")],
        )
        captured.request.update(
            op="history_get",
            store_id=state.store_id,
            revision=state.revision,
            identity=capture.summary.identity,
        )
        with self.assertRaisesRegex(LibraryError, "history_unavailable"):
            computer_history(host, captured, None, targets)
        captured.request.update(identity=flagship.summary.identity, revision=state.revision - 1)
        self.assertEqual(
            json.loads(computer_history(host, captured, None, targets))["result"],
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
            "collection": collection,
        }
        captured.request = parse(json.dumps(note_list))
        for change in (
            {"op": "note_history_list"},
            {"product": "Note"},
            {"product": "Unknown"},
            {"include_saver": "true"},
        ):
            with self.subTest(change=change), self.assertRaises(LibraryError):
                parse(json.dumps(note_list | change))
        captured.request = parse(json.dumps(note_list | {"include_saver": True}))
        page = json.loads(computer_history(host, captured, fence, targets))["result"]
        self.assertNotIn("product", page)
        self.assertTrue(all("message" not in entry for entry in page["entries"]))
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
        detail = json.loads(computer_history(host, captured, None, targets))["result"]
        self.assertEqual(detail["record"]["message"], capture.message.to_data())
        with self.assertRaisesRegex(LibraryError, "history_unavailable"):
            captured.request["identity"] = flagship.summary.identity
            computer_history(host, captured, None, targets)
        captured.request.update(identity=capture.summary.identity, revision=state.revision - 1)
        self.assertEqual(
            json.loads(computer_history(host, captured, None, targets))["result"]["status"], "stale"
        )
        captured.request = parse(json.dumps(note_list))
        collections = iter((collection, str(uuid4())))
        host.repository.query = lambda _access, _request: {"collection": next(collections)}
        with self.assertRaisesRegex(LibraryError, "connected_library_changed"):
            computer_history(host, captured, fence, targets)

    async def test_paused_schedule_and_atomic_retry_never_replay_missed_slots(self):
        previous = MemoryStore()
        draft = NotePlayground(previous)
        now = datetime(2026, 12, 2, 12, 0, tzinfo=UTC)
        await target_change(
            draft,
            0,
            "create",
            now,
            local="2026-12-02T12:01",
            repeat="once",
            timezone="UTC",
            proposed=frame_with("A"),
        )
        await draft.set_preferences(1, visible=False)
        ledger = ScheduleStore(self.path)
        initialized = await self.execute(ledger.initialize)
        incumbent = schedule_request(
            initialized, id=str(uuid4()), definition=definition(local="2026-12-02T12:10")
        )
        before = await self.execute(ledger.mutate, incumbent, now, "UTC")
        owner = NoteHistoryStore(self.history, ledger, execute=self.execute)
        with patch.object(
            self.history, "_before_commit", side_effect=OSError("rollback partition binding")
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
            NoteHistoryStore(self.history, None, execute=self.execute)
        note = await self.reopen()
        self.assertEqual((await note.schedules())["entries"][0]["state"], "paused")
        await review_due(note, now + timedelta(minutes=2))
        await note.set_preferences(2, visible=True)
        schedule = await note.schedules()
        self.assertEqual(schedule["entries"][0]["state"], "paused")
        # An ordinary operation and a virtual Board can share a request UUID.
        # Their exact receipt keys must still recover independently after restart.
        operation = (ACTOR, incumbent["request_id"])

        async def resume(admission=None):
            return await target_change(
                note,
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
        note = await self.reopen()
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
        note = await self.reopen()
        self.assertIsNone((await note.schedule_original(OTHER_ACTOR, operation[1]))["receipt"])
        ordinary = await self.execute(partial(ledger.read_snapshot, original=operation[1]))
        self.assertEqual(ordinary["receipts"], before["receipts"])
        self.assertEqual(ordinary["note_receipts"], [])
        self.assertEqual(
            (await note.schedule_original(*operation))["receipt"],
            resumed["receipt"],
        )
        self.assertEqual(await self.history_rows(), [])
        due = now + timedelta(minutes=3)
        changes = []
        self.history._refresh_notify = changes.append
        clock = due

        def expire_at_commit(_connection):
            nonlocal clock
            clock = due + timedelta(minutes=2)

        with patch.object(self.history, "_before_commit", side_effect=expire_at_commit):
            with self.assertRaisesRegex(ScheduleError, "late"):
                await review_due(note, due, started=now, clock=lambda: clock)
        self.assertEqual(changes, [])
        self.assertEqual(await self.history_rows(), [])
        self.assertEqual((await note.schedules())["entries"][0]["state"], "active")
        with patch.object(self.history, "_before_commit", side_effect=OSError("rollback")):
            with self.assertRaisesRegex(HistoryError, "history_unavailable"):
                await review_due(note, due)
        self.assertEqual(changes, [])
        self.assertEqual(await self.history_rows(), [])
        note = await self.reopen()
        self.assertEqual((await note.schedules())["entries"][0]["state"], "active")
        self.history._refresh_notify = changes.append
        with patch.object(self.history, "_after_commit", side_effect=OSError("lost reply")):
            with self.assertRaisesRegex(HistoryError, "history_unavailable"):
                await review_due(note, due)
        self.assertEqual(changes, [("note_history", "note_schedules", "note_current")])
        note = await self.reopen()
        self.history._refresh_notify = changes.append
        await review_due(note, due)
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
        ledger = ScheduleStore(self.path)
        await self.execute(ledger.initialize)
        service = SimpleNamespace(
            _history_owner=lambda: self.installation,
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
        ledger = ScheduleStore(history._store._path, history=history)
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
        result = await target_change(
            opened,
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
        service._schedules = ScheduleStore(ledger.path, history=history)
        reopened = await open_installed_note(service)
        with patch.object(
            service._schedules,
            "read_target_in_transaction",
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
        service._schedules = ScheduleStore(ledger.path, history=history)

        def drop_settings():
            with closing(ledger._connect()) as connection:
                connection.execute("DELETE FROM target_preferences")

        await self.execute(drop_settings)
        with self.assertRaisesRegex(HistoryError, "invalid_history_store"):
            await open_installed_note(service)
        self.assertTrue(ledger.path.is_file())

    async def test_note_original_outlives_the_former_256_receipt_limit_on_restart(self):
        from custom_components.vestahome.publication_originals import read_revision, retain_revision

        note = await self.reopen()
        request = dict(
            op="publish_execute",
            operation=str(uuid4()),
            collection=str(uuid4()),
            revision=0,
            frame=frame_with("Heart"),
        )
        first = await note.publication(request, ACTOR, admitted)

        def fill(connection, _state):
            owner = (ACTOR, request["collection"], request["operation"])
            original = read_revision(connection, owner)
            for _ in range(256):
                retain_revision(
                    connection,
                    original | {"owner": [*owner[:2], str(uuid4())], "committed": False},
                )

        await self.execute(partial(self.history._run, fill, write=True))
        reopened = await self.reopen()
        with patch.object(self.history, "_run", wraps=self.history._run) as lookup:
            recovered = await reopened.publication(
                request | {"op": "publish_original"}, ACTOR, admitted
            )
        lookup.assert_called_once()
        self.assertFalse(lookup.call_args.kwargs.get("write", False))
        self.assertEqual(recovered, first)
        self.assertEqual(len(await self.history_rows()), 1)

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
        settings = BoardSettingsStore(self.path.parent)
        _, (_, preferences), _, settings_originals = await self.execute(
            settings._run, settings.backup_snapshot
        )
        self.assertNotIn("frame", preferences)
        self.assertEqual(settings_originals, ())
        reopened = await self.reopen()
        with patch.object(self.history, "_run", wraps=self.history._run) as read:
            recovered = await reopened.publication(
                request | {"op": "publish_original"}, ACTOR, admitted
            )
        read.assert_called_once()
        self.assertFalse(read.call_args.kwargs.get("write", False))
        self.assertEqual(recovered["receipt"], published["receipt"])
        self.assertEqual(len(await self.history_rows()), 1)

        original = (ACTOR, request["collection"], request["operation"])
        with self.assertRaisesRegex(ValueError, "already used"):
            await reopened.review_visibility(original, lambda: None)
        owner = (ACTOR, request["collection"], str(uuid4()))
        with patch.object(self.history, "_after_commit", side_effect=OSError("lost response")):
            with self.assertRaisesRegex(HistoryError, "history_unavailable"):
                await reopened.set_preferences(
                    recovered["revision"],
                    visible=False,
                    visibility_original=owner,
                    before_commit=lambda: None,
                )
        reopened = await self.reopen()
        with patch.object(self.history, "_run", wraps=self.history._run) as read:
            revision, visible, retained = await reopened.review_visibility(owner, lambda: None)
        self.assertFalse(visible)
        self.assertFalse(retained)
        self.assertTrue(all(not item.kwargs.get("write", False) for item in read.call_args_list))
        other = (OTHER_ACTOR, *owner[1:])
        self.assertIsNone((await reopened.review_visibility(other, lambda: None))[2])
        _, _, _, settings_originals = await self.execute(settings._run, settings.backup_snapshot)
        self.assertEqual([row["kind"] for row in settings_originals], ["visibility"])
        self.assertEqual(tuple(settings_originals[0]["owner"]), owner)
        self.assertEqual(
            (await reopened.publication(request | {"op": "publish_original"}, ACTOR, admitted))[
                "receipt"
            ],
            published["receipt"],
        )

        snapshot = await reopened.snapshot()
        edited = await reopened.set_preferences(snapshot["revision"], visible=True)
        self.assertTrue(edited["visible"])
        self.assertEqual((await reopened.review_visibility(owner, lambda: None))[2], False)
        self.assertEqual((await reopened.snapshot())["frame"], frame)

    async def test_same_frame_publications_keep_distinct_revision_domains_across_backup(self):
        import sqlite3

        from custom_components.vestahome import content_backup, note_history_store
        from custom_components.vestahome.history_publication import publish_playground
        from custom_components.vestahome.library_installation import InstallationRepository
        from custom_components.vestahome.native_playground_authority import access
        from custom_components.vestahome.virtual_board_current import read_flagship
        from tests.test_history_repository import capture

        note = await self.reopen()
        library = InstallationRepository(self.path.with_name("library.sqlite3"))
        await self.execute(library._create_catalog)
        await self.execute(library.validate_startup)
        writes = set()
        connect = self.history._connect

        def trace(action, table, column, database, _source):
            if (
                database == "main"
                and table in ("virtual_board_current", "state")
                and action in (sqlite3.SQLITE_UPDATE, sqlite3.SQLITE_INSERT)
            ):
                writes.add((table, column))
            return sqlite3.SQLITE_OK

        def traced(*, readonly):
            connection = connect(readonly=readonly)
            connection.set_authorizer(trace)
            return connection

        def publish(record, previous):
            repo = library.repository
            return publish_playground(
                self.history, repo, record, previous, previous, access=access(repo)
            )

        with patch.object(self.history, "_connect", side_effect=traced):
            # A blank default has no durable Flagship row until the first publication.
            await self.execute(publish, capture(0, source="playground"), 0)
            self.assertIn(("virtual_board_current", None), writes)
            writes.clear()
            same = capture(2, source="playground")
            with patch.object(self.history, "_before_commit", side_effect=OSError("rollback")):
                with self.assertRaises(HistoryError):
                    await self.execute(publish, same, 1)
            self.assertEqual((await self.execute(self.history._run, read_flagship)).revision, 1)
            writes.clear()
            flagship = await self.execute(publish, same, 1)
            self.assertEqual(
                (flagship.revision, flagship.published_utc), (2, same.summary.published_utc)
            )
            history = {("state", "revision"), ("state", "content_hash")}
            self.assertEqual(
                writes,
                history
                | {
                    ("virtual_board_current", "revision"),
                    ("virtual_board_current", "published_utc"),
                },
            )
            writes.clear()
            self.assertEqual(await self.execute(publish, same, 1), flagship)
            await target_change(
                note,
                0,
                "create",
                datetime(2026, 12, 2, 12, tzinfo=UTC),
                local="2026-12-02T12:01",
                repeat="once",
                timezone="UTC",
                proposed=frame_with("A"),
            )
            hidden = await note.set_preferences(1, visible=False)
            self.assertEqual(hidden["revision"], 2)
            self.assertEqual((await note.schedules())["revision"], 2)
            self.assertEqual((await note.set_preferences(2, visible=True))["revision"], 3)
            self.assertFalse(writes)
            request = {
                "op": "publish_execute",
                "operation": str(uuid4()),
                "collection": str(uuid4()),
                "revision": 3,
                "frame": frame_with("Heart"),
            }
            await note.publication(request, ACTOR, admitted)
            self.assertIn(("virtual_board_current", None), writes)
            writes.clear()
            repeated = request | {"operation": str(uuid4()), "revision": 4}
            result = await note.publication(repeated, ACTOR, admitted)
            self.assertEqual(writes, history)
            self.assertEqual(result["revision"], 5)

        note = await self.reopen()
        self.assertEqual(await note.read(), (request["frame"], 5))
        self.assertEqual(await self.execute(self.history._run, read_flagship), flagship)
        recovered = await note.publication(repeated | {"op": "publish_original"}, ACTOR, admitted)
        self.assertEqual(recovered, result)
        self.assertEqual(len(await self.history_rows()), 4)

        def verify_backup():
            directory = self.path.with_name("backup")
            expected = content_backup.backup(self.path.parent, directory)
            self.assertEqual(content_backup.validate_backup(directory), expected)
            owner = HistoryInstallation(directory / self.path.name)
            self.assertEqual(owner.validate_startup().revision, 4)
            self.assertEqual(owner.repository._run(read_flagship), flagship)
            return owner.repository._run(note_history_store.read_note_state)

        copied = await self.execute(verify_backup)
        self.assertEqual((copied["revision"], copied["schedule_revision"]), (5, 3))
        self.assertEqual(copied["frame"], request["frame"].to_data())

    async def test_fresh_row_store_preserves_the_original_across_reopen_and_dispatch(self):
        ledger = ScheduleStore(self.path)
        await self.execute(ledger.initialize)
        adapter = NoteHistoryStore(self.history, ledger, execute=self.execute)
        await self.execute(adapter.initialize_note_target)
        service = SimpleNamespace(
            _history_owner=lambda: self.installation,
            _schedules=ledger,
            async_startup_read=self.execute,
            _call=self.execute,
        )
        installed = await open_installed_note(service)
        now = datetime(2026, 12, 2, 12, 0, tzinfo=UTC)
        operation = (ACTOR, str(uuid4()))
        scheduled = await target_change(
            installed,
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
            other = await target_change(
                installed,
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
                connection.execute(
                    "SELECT payload FROM schedule_state WHERE singleton=1"
                ).fetchone()[0]
            )
            self.assertNotIn("virtual_note_initialized", payload)
            self.assertNotIn("row_groups", payload)
            self.assertEqual(
                connection.execute("PRAGMA user_version").fetchone(), (TYPED_HISTORY_VERSION,)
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
            await review_due(installed, now - timedelta(days=2))
        original_current = await installed.read()
        scheduler = ScheduleRuntime(
            service,
            lambda _identity: None,
            lambda: "UTC",
            clock=lambda: now,
            owner=SimpleNamespace(note_playground=installed, connected_library=None),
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
                    await review_due(installed, due)
        self.assertEqual(await installed.read(), original_current)
        self.assertEqual(await self.history_rows(), [])

        decoded.clear()
        with patch("custom_components.vestahome.schedule_store.json.loads", side_effect=track):
            await review_due(installed, due)
        self.assertNotIn(operation[1], decoded)
        self.assertNotIn(other_operation[1], decoded)
        reopened = await open_installed_note(service)
        await review_due(reopened, due)
        self.assertEqual((await reopened.read())[0], frame_with("B"))
        self.assertEqual(len(await self.history_rows()), 1)
        self.assertEqual(
            [row["id"] for row in (await reopened.schedules())["entries"]], [other_id, row_id]
        )
        self.assertEqual(
            (await reopened.schedule_original(*operation))["receipt"], scheduled["receipt"]
        )

    async def test_native_note_original_binds_reviewed_transition_after_restart(self):
        note = await self.reopen()
        published = []
        note._activity = lambda kind, **_: published.append(kind)
        operation = str(uuid4())
        frame = frame_with("Heart")
        options = {"strategy": "column", "step_size": 2, "step_interval_ms": 0}

        async def send(owner, **changes):
            fields = dict(revision=0, frame=frame, transition=options)
            return await native_virtual_note_publication(
                owner, "admin", operation, lambda: None, **(fields | changes)
            )

        committed = await send(note)
        # Shared direct Note vector with the browser recovery test.
        self.assertEqual(
            committed["receipt"]["fingerprint"],
            "59532929c9361a9c7a7557b67d3a3841e60fe0f30e6b7089f8ea51aa4de9f7b7",
        )
        reopened = await self.reopen()
        reopened._activity = note._activity
        original = await native_virtual_note_publication(reopened, "admin", operation, lambda: None)
        self.assertEqual(original, committed)
        self.assertEqual(await send(reopened, transition=dict(reversed(options.items()))), original)
        for changed in (
            dict(transition=options | {"strategy": "reverse-column"}),
            dict(transition=options | {"step_size": 3}),
            dict(transition=options | {"step_interval_ms": 1}),
            dict(transition={}),
            dict(frame=frame_with("A")),
            dict(revision=1),
        ):
            with self.subTest(changed=tuple(changed)), self.assertRaises(ValueError):
                await send(reopened, **changed)
        self.assertEqual(await reopened.read(), (frame, 1))
        self.assertEqual(len(await self.history_rows()), 1)
        self.assertEqual(published, ["published"])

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
        self.assertEqual([row.actor_id for row in await self.history_rows()], [ASSISTANT_ACTOR])

    async def test_missed_occurrence_creates_no_history_after_reopen(self):
        ledger = ScheduleStore(self.path)
        await self.execute(ledger.initialize)
        await self.execute(
            NoteHistoryStore(self.history, ledger, execute=self.execute).initialize_note_target
        )
        note = await self.reopen()
        now = datetime(2026, 12, 2, 12, 0, tzinfo=UTC)
        await target_change(
            note,
            0,
            "create",
            now,
            local="2026-12-02T12:01",
            repeat="once",
            timezone="UTC",
            proposed=frame_with("B"),
        )
        note = await self.reopen()
        started = now + timedelta(minutes=2)
        await review_due(note, started, started=started)
        note = await self.reopen()
        await review_due(note, started + timedelta(minutes=1), started=started)
        self.assertEqual((await note.schedules())["entries"][0]["state"], "missed")
        self.assertEqual(await self.history_rows(), [])
        self.assertEqual((await note.read())[0], frame_with("Blank"))
