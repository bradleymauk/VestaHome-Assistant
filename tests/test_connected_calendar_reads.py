"""Native calendar reads over actual disposable connected SQL and role owners."""

import asyncio
import json
import unittest
from contextlib import closing
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace as NS
from unittest.mock import patch
from uuid import uuid4

from custom_components.vestahome.domain.assistant_playground import VIRTUAL_NOTE_PLAYBACK_TARGET_ID
from custom_components.vestahome.domain.history import NOTE_HISTORY_TARGET
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import NoteMessage
from custom_components.vestahome.domain.publication_content import encode
from custom_components.vestahome.domain.shared_settings import SharedSettings
from custom_components.vestahome.gateway_shared_settings import BoardBindings
from custom_components.vestahome.native_read import NativeRead, NativeScopeChanged, calendar_events
from custom_components.vestahome.note_playground import STORAGE_KEY
from custom_components.vestahome.shared_settings_host import SharedSettingsHost
from custom_components.vestahome.shared_settings_store import SharedSettingsStore
from tests import test_connected_scheduling as scheduling_fixture
from tests.test_connected_library import ConnectedLibraryFixture, live
from tests.test_gateway_guarded_ledger import PollingWorkerLoop
from tests.test_scheduling import definition, request
from tests.test_shared_settings import BOARD, BOARDS, ZONES, profile_state


class ConnectedCalendarReadTests(ConnectedLibraryFixture, unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop
    asyncSetUp = scheduling_fixture.ConnectedScheduleTests.asyncSetUp
    worker = scheduling_fixture.ConnectedScheduleTests.worker
    send = scheduling_fixture.ConnectedScheduleTests.send

    async def seed(self, local, *, private=False, repeat="once"):
        state = await self.worker(self.store.snapshot)
        content = definition(target=BOARD, local=local, repeat=repeat)
        if getattr(self.target, "product", None) == "Note":
            content["message"] = encode(NoteMessage.blank())
        change = request(state, id=str(uuid4()), definition=content)
        await self.send("alice", "schedule_change", change=change, private=private, confirmed=False)
        return change["id"]

    async def test_connected_sql_calendar_shows_scheduler_only_for_public_slots(self):
        await self.verify_calendar_privacy_and_attribution()

    async def test_connected_note_calendar_shares_privacy_and_attribution(self):
        previous = self.library.shared_settings.host
        settings = profile_state(await previous.read(live)).document()
        settings["boards"][0]["device_type"] = "Note"
        settings["preferred"] = None
        await previous.stop()
        snapshot = SharedSettings(json.dumps(settings).encode())
        store = SharedSettingsStore(self.directory / "calendar-note-settings", snapshot.context)
        await self.worker(lambda: store.initialize(snapshot, BOARDS, ZONES))
        self.library.shared_settings = NS(host=SharedSettingsHost(store, self.worker), zones=ZONES)
        self.library.connected_schedules.settings = self.library.shared_settings
        self.target.product = "Note"
        await self.verify_calendar_privacy_and_attribution()

    async def test_virtual_note_calendar_combines_both_partitions_and_fences_visibility(self):
        await self.seed("2026-11-25T11:00")
        board, rotation = str(uuid4()), str(uuid4())
        before = await self.worker(self.store.snapshot)
        occurrence = {
            "local": "2026-11-25T12:00",
            "zone": "UTC",
            "repeat": "daily",
            "state": "active",
        }
        ledger = before | {
            "note_entries": [
                occurrence
                | {
                    "id": board,
                    "target_id": VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
                    "content_kind": "board",
                    "ownership": {"private": True},
                }
            ],
            "entries": [
                occurrence
                | {
                    "id": rotation,
                    "target_id": VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
                    "content_kind": "rotation",
                },
            ],
        }
        note = NS(visibility_epoch=0)

        async def visibility():
            return note.visibility_epoch == 0, note.visibility_epoch

        note.native_schedule_visibility = visibility
        hass = NS(data={"vestahome_library": self.library, STORAGE_KEY: note})
        start = datetime(2026, 11, 25, tzinfo=UTC)
        end = start + timedelta(days=1)
        with (
            patch.object(self.store, "read_native_targets", return_value=ledger) as scoped,
            patch.object(self.store, "snapshot", side_effect=AssertionError("full Schedule read")),
        ):
            rows = await calendar_events(hass, NOTE_HISTORY_TARGET, start, end)
            self.assertEqual(
                {
                    (row["uid"].split(":", 1)[0], row["private"], row["publication_type"])
                    for row in rows
                },
                {(board, True, None), (rotation, False, "rotation")},
            )
            scoped.assert_called_once_with(
                {VIRTUAL_NOTE_PLAYBACK_TARGET_ID: NOTE_HISTORY_TARGET}, status=False
            )

            original = self.library.service._read

            async def hide(read):
                result = await original(read)
                note.visibility_epoch += 1
                return result

            with patch.object(self.library.service, "_read", hide):
                with self.assertRaises(NativeScopeChanged):
                    await calendar_events(hass, NOTE_HISTORY_TARGET, start, end)
            self.assertEqual(await calendar_events(hass, NOTE_HISTORY_TARGET, start, end), [])
        self.assertEqual(await self.worker(self.store.snapshot), before)
        self.assertEqual(self.sends, [])

    async def test_virtual_note_calendar_reads_target_rows_from_shared_sqlite(self):
        from custom_components.vestahome.domain.assistant_playground import (
            VIRTUAL_NOTE_SCHEDULE_STORE_ID,
        )
        from custom_components.vestahome.domain.rotation_sources import BLANK_SOURCE_ID
        from custom_components.vestahome.domain.rotations import BoardRotation, RotationEntry
        from custom_components.vestahome.note_history_store import open_installed_note

        self.library.service._history = self.store.history
        note = self.library.note_playground = await open_installed_note(self.library.service)
        start = (datetime.now(UTC) + timedelta(days=2)).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        board, rotation = str(uuid4()), str(uuid4())
        await self.seed((start + timedelta(hours=10)).strftime("%Y-%m-%dT%H:%M"))
        await self.send(
            "alice",
            "schedule_change",
            product="Note",
            private=False,
            confirmed=False,
            change={
                "op": "create",
                "store_id": VIRTUAL_NOTE_SCHEDULE_STORE_ID,
                "generation": "0",
                "request_id": str(uuid4()),
                "id": board,
                "definition": {
                    "target_id": VIRTUAL_NOTE_SCHEDULE_STORE_ID,
                    "local": (start + timedelta(hours=11)).strftime("%Y-%m-%dT%H:%M"),
                    "repeat": "once",
                    "message": NoteMessage.blank().to_data(),
                    "options": {},
                },
            },
        )
        state = await self.worker(self.store.snapshot)
        content = BoardRotation(
            tuple(RotationEntry(uuid4(), BLANK_SOURCE_ID, NoteMessage.blank()) for _ in range(2))
        )
        fields = definition(
            target=VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
            local=(start + timedelta(hours=12)).strftime("%Y-%m-%dT%H:%M"),
        ) | {"message": encode(content)}
        await self.send(
            "alice",
            "schedule_rotation_change",
            change=request(state, id=rotation, definition=fields),
            private=True,
            confirmed=False,
        )
        before = self.store.path.read_bytes()
        hass = NS(
            data={"vestahome_library": self.library, STORAGE_KEY: note},
            async_create_background_task=lambda coroutine, _name: asyncio.create_task(coroutine),
        )
        end = start + timedelta(days=1)
        with (
            patch.object(self.store, "snapshot", side_effect=AssertionError("full Schedule read")),
            patch(
                "custom_components.vestahome.schedule_rows._decode_row",
                side_effect=AssertionError("Calendar opened an occurrence definition"),
            ),
        ):
            self.assertEqual(
                (await NativeRead(hass).board_schedule_status(NOTE_HISTORY_TARGET))[2:],
                (start + timedelta(hours=11), False, None),
            )
            rows = await calendar_events(hass, NOTE_HISTORY_TARGET, start, end)
            self.assertEqual(
                {
                    (row["uid"].split(":", 1)[0], row["private"], row["publication_type"])
                    for row in rows
                },
                {(board, False, "board"), (rotation, True, None)},
            )
            self.assertEqual(len(await calendar_events(hass, "synthetic", start, end)), 1)
        self.assertEqual(self.store.path.read_bytes(), before)
        await note.set_preferences((await note.snapshot())["revision"], visible=False)
        self.assertEqual(await calendar_events(hass, NOTE_HISTORY_TARGET, start, end), [])
        self.assertFalse((await NativeRead(hass).board_schedule_status(NOTE_HISTORY_TARGET))[0])
        await note.set_preferences((await note.snapshot())["revision"], visible=True)
        self.assertEqual(
            (await NativeRead(hass).board_schedule_status(NOTE_HISTORY_TARGET))[2:],
            (None, True, None),
        )
        self.assertEqual(self.sends, [])

    async def verify_calendar_privacy_and_attribution(self):
        await self.send(
            "alice",
            "customization_initialize",
            operation=str(uuid4()),
            profile=dict(name="Alex", accent="#F59E0B", preview="Realistic"),
        )
        public = await self.seed("2026-11-25T12:00", repeat="weekly")
        private = await self.seed("2026-11-25T13:00", private=True, repeat="daily")
        before = await self.worker(self.store.snapshot)
        roles = self.roles.path.read_bytes()
        hass = NS(data={"vestahome_library": self.library})
        start = datetime(2026, 11, 25, tzinfo=UTC)
        with (
            patch.object(self.store, "snapshot", side_effect=AssertionError("full schedule read")),
            patch.object(
                self.store, "read_native_targets", wraps=self.store.read_native_targets
            ) as read,
        ):
            result = await calendar_events(hass, "synthetic", start, start + timedelta(days=1))
            read.assert_called_once_with({BOARD: "synthetic"}, status=False)
        self.assertEqual(len(result), 2)
        self.assertTrue(result[0]["uid"].startswith(public + ":"))
        self.assertEqual(result[0]["start"], start + timedelta(hours=12))
        self.assertEqual(result[0]["author"], "Alex")
        self.assertEqual(result[0]["repeat"], "weekly")
        self.assertEqual(result[0]["publication_type"], "board")
        self.assertTrue(result[1]["uid"].startswith(private + ":"))
        self.assertTrue(result[1]["private"])
        self.assertIsNone(result[1]["author"])
        self.assertEqual(result[1]["repeat"], "daily")
        self.assertIsNone(result[1]["publication_type"])
        self.assertEqual(
            set(result[0]),
            {"uid", "start", "end", "target", "private", "author", "repeat", "publication_type"},
        )
        self.assertEqual(
            await calendar_events(hass, "unbound", start, start + timedelta(days=1)), []
        )
        self.assertEqual(await self.worker(self.store.snapshot), before)
        self.assertEqual(self.roles.path.read_bytes(), roles)
        self.assertEqual(self.sends, [])

    async def test_connected_sql_calendar_rejects_retired_binding_after_actual_read(self):
        await self.seed("2026-11-25T12:00")
        before = await self.worker(self.store.snapshot)
        original = self.library.service._read
        calls = 0

        async def retire(method):
            nonlocal calls
            result = await original(method)
            calls += 1
            self.binding = BoardBindings({BOARD: "replacement"}, frozenset({BOARD}))
            return result

        self.library.service._read = retire
        start = datetime(2026, 11, 25, tzinfo=UTC)
        try:
            with self.assertRaises(NativeScopeChanged):
                await calendar_events(
                    NS(data={"vestahome_library": self.library}),
                    "synthetic",
                    start,
                    start + timedelta(days=1),
                )
        finally:
            self.library.service._read = original
        self.assertEqual(calls, 1)
        self.assertEqual(await self.worker(self.store.snapshot), before)
        self.assertEqual(self.sends, [])

    async def test_corrupt_sql_snapshot_is_not_an_empty_calendar_or_silently_repaired(self):
        await self.seed("2026-11-25T12:00")

        def corrupt():
            with closing(self.store._connect(readonly=False)) as connection:
                connection.execute("UPDATE schedule_state SET digest=?", ("0" * 64,))
                return connection.execute("SELECT payload,digest FROM schedule_state").fetchone()

        damaged = await self.worker(corrupt)
        start = datetime(2026, 11, 25, tzinfo=UTC)
        with self.assertRaisesRegex(LibraryError, "invalid_schedule_store"):
            await calendar_events(
                NS(data={"vestahome_library": self.library}),
                "synthetic",
                start,
                start + timedelta(days=1),
            )
        # A refused independent schedule ledger must not poison unrelated Library
        # admission. The original invalid ledger remains present and unmodified.
        self.assertEqual(self.library.service.state, "ready")
        self.assertTrue((await self.send("alice", "policy"))["collection"])

        def raw():
            with closing(self.store._connect(readonly=True)) as connection:
                return connection.execute("SELECT payload,digest FROM schedule_state").fetchone()

        self.assertEqual(await self.worker(raw), damaged)
        self.assertEqual(self.sends, [])
