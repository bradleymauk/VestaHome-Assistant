"""Native projections use an owned synthetic worker, never HA/device I/O or SQL."""

import asyncio
import sys
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace as NS
from typing import TypedDict
from unittest.mock import AsyncMock, patch

from custom_components.vestahome.const import DOMAIN
from custom_components.vestahome.domain.history import NOTE_HISTORY_TARGET
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.native_read import (
    NativeRead,
    NativeScopeChanged,
    calendar_events,
    visibility_stamp,
)
from tests.test_gateway_guarded_ledger import PollingWorkerLoop
from tests.test_schedule_authority import production_body

STATUS_SOURCE = Path(__file__).parents[1] / "custom_components/vestahome/native_status.py"


class Coordinator:
    def __class_getitem__(cls, _item):
        return cls

    def __init__(self, hass, _logger, **_kwargs):
        self.hass = hass
        self.async_refresh = AsyncMock()


class UpdateFailed(RuntimeError):
    def __init__(self, message, *, translation_domain, translation_key):
        super().__init__(message)
        self.translation_domain = translation_domain
        self.translation_key = translation_key


def status_type():
    namespace = dict(
        DataUpdateCoordinator=Coordinator,
        TypedDict=TypedDict,
        datetime=datetime,
        timedelta=timedelta,
        NativeRead=NativeRead,
        NativeScopeChanged=NativeScopeChanged,
        UpdateFailed=UpdateFailed,
        DOMAIN=DOMAIN,
        visibility_stamp=visibility_stamp,
        NOTE_HISTORY_TARGET=NOTE_HISTORY_TARGET,
        callback=lambda function: function,
    )
    production_body(STATUS_SOURCE, "StatusProjection", namespace)
    return production_body(STATUS_SOURCE, "NativeStatus", namespace)


class NativeReadTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop

    async def asyncSetUp(self):
        self.pool = ThreadPoolExecutor(max_workers=2)

    async def asyncTearDown(self):
        self.pool.shutdown(wait=True)

    def status(self, hass):
        kind = status_type()
        status = object.__new__(kind)
        status.hass = hass
        status.entry = NS(entry_id="virtual", runtime_data=NS(closed=False))
        status.board = status.entry.runtime_data
        status.note = False
        return status

    async def test_initial_status_waits_for_ha_started_and_retired_board_never_reads(self):
        pending, cleanup = [], []
        remove = AsyncMock()

        def at_started(hass, callback):
            pending.append((hass, callback))
            return remove

        kind = status_type()
        hass = NS()
        entry = NS(runtime_data=NS(closed=False), async_on_unload=cleanup.append)
        with patch.dict(
            sys.modules, {"homeassistant.helpers.start": NS(async_at_started=at_started)}
        ):
            status = kind(hass, entry)
        status.async_refresh.assert_not_awaited()
        self.assertFalse(status.last_update_success)
        self.assertEqual(cleanup, [remove])
        await pending[0][1](hass)
        status.async_refresh.assert_awaited_once()
        entry.runtime_data.closed = True
        await pending[0][1](hass)
        status.async_refresh.assert_awaited_once()

    async def test_unbound_target_cannot_report_an_empty_schedule(self):
        hass, owner, _ = self.fixture()
        binding = NS(available=set(), native={})
        owner.connected_schedules = NS(bindings=lambda: binding)
        self.assertEqual(await self.status(hass)._async_update_data(), {})

    async def test_status_scope_turnover_restarts_pair_once_with_fresh_owners(self):
        hass, owner, row = self.fixture()
        status = self.status(hass)
        reads = 0

        async def changing(function):
            nonlocal reads
            reads += 1
            result = await self.worker(function)
            if reads == 1:
                owner.connected_library = object()
                row["local"] = "2101-01-01T12:00"
            return result

        row["local"] = "2100-01-01T12:00"
        owner.service._read = changing
        value = await status._async_update_data()
        self.assertEqual(reads, 2)
        self.assertEqual(value["next_publication"].year, 2101)
        self.assertIsNone(value["rotation"])

    async def test_status_repeated_turnover_is_bounded_and_storage_failure_never_retries(self):
        from custom_components.vestahome.domain.library import LibraryError
        from custom_components.vestahome.library_database import LibraryStorageError

        hass, owner, row = self.fixture()
        status = self.status(hass)
        calls = 0

        async def changing(function):
            nonlocal calls
            calls += 1
            result = await self.worker(function)
            owner.connected_library = object()
            return result

        owner.service._read = changing
        with self.assertRaisesRegex(UpdateFailed, "status is unavailable") as failure:
            await status._async_update_data()
        self.assertEqual(failure.exception.translation_domain, DOMAIN)
        self.assertEqual(failure.exception.translation_key, "native_status_unavailable")
        self.assertEqual(calls, 2)

        async def corrupt(_function):
            nonlocal calls
            calls += 1
            raise LibraryStorageError("invalid_library_store")

        owner.service._read = corrupt
        with self.assertRaisesRegex(RuntimeError, "status is unavailable"):
            await status._async_update_data()
        self.assertEqual(calls, 3)

        async def revoked(_function):
            nonlocal calls
            calls += 1
            raise LibraryError("connected_unauthorized")

        owner.service._read = revoked
        with self.assertRaisesRegex(RuntimeError, "status is unavailable"):
            await status._async_update_data()
        self.assertEqual(calls, 4)

    async def test_status_cancellation_never_retries_or_abandons_the_owned_wave(self):
        hass, owner, _row = self.fixture()
        status = self.status(hass)
        entered, release = asyncio.Event(), asyncio.Event()
        calls = 0

        async def held(function):
            nonlocal calls
            calls += 1
            entered.set()
            await release.wait()
            return await self.worker(function)

        owner.service._read = held
        task = asyncio.create_task(status._async_update_data())
        await entered.wait()
        wave = hass.data["vestahome_native_schedule_wave"].task
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertFalse(wave.done())
        release.set()
        await wave
        self.assertEqual(calls, 1)

    async def worker(self, function):
        future = self.pool.submit(function)
        deadline = time.monotonic() + 4
        while not future.done():
            if time.monotonic() > deadline:
                raise AssertionError("Synthetic worker did not drain")
            await asyncio.sleep(0.001)
        return future.result()

    def fixture(self):
        row = dict(
            id="one",
            content_kind="board",
            target_id="virtual",
            local="2026-11-25T12:00",
            zone="UTC",
            repeat="daily",
            state="active",
        )
        schedules = NS(snapshot=lambda: dict(state="ready", entries=[row]))

        def read_native_targets(targets, *, status):
            data = schedules.snapshot()
            if status:
                return data
            return data | {
                "entries": [
                    entry
                    for entry in data["entries"]
                    if entry["target_id"] in targets and entry["state"] == "active"
                ]
            }

        schedules.read_native_targets = read_native_targets
        service = NS(
            backup_paused=False,
            attribution_store=None,
            _schedules=schedules,
        )
        service._read = self.worker
        owner = NS(
            service=service,
            _stop_task=None,
            connected_schedules=None,
            connected_library=None,
            connected_rotations=None,
        )
        return (
            NS(
                data={"vestahome_library": owner},
                async_create_background_task=lambda coroutine, _name: asyncio.create_task(
                    coroutine
                ),
            ),
            owner,
            row,
        )

    async def test_empty_installed_ledger_needs_no_handoff_for_native_reads(self):
        hass, owner, _ = self.fixture()
        binding = NS(available=("target",), native={"target": "virtual"})
        owner.connected_schedules = NS(bindings=lambda: binding)
        checks = []
        access = NS(check=lambda: checks.append(True))
        owner.connected_library = NS(authority=NS(capture=lambda _actor: access))
        owner.service._startup_collection = "current"
        store = owner.service._schedules
        empty = dict(state="ready", entries=[], has_existing_data=False)
        store.snapshot = lambda: empty
        read = NativeRead(hass)
        for note in (False, True):
            for status in (False, True):
                rows, _ = await read.schedules(
                    calendar=not status,
                    active_for=(NOTE_HISTORY_TARGET if note else "virtual",),
                    status=status,
                )
                self.assertEqual(rows, [])
        self.assertEqual(len(checks), 4)
        for change in (
            dict(has_existing_data=True),
            dict(note_entries=[]),
            dict(note_receipts=[]),
            dict(connected=dict(collection="different")),
            dict(state="failed"),
        ):
            store.snapshot = lambda value=empty | change: value
            with self.assertRaisesRegex(LibraryError, "native_metadata_unavailable"):
                await read.schedules(status=True)

    async def test_calendar_expansion_runs_on_worker_and_closes_current_scope(self):
        for target in ("virtual", NOTE_HISTORY_TARGET):
            for outcome in ("retired", "cancelled"):
                with self.subTest(target=target, outcome=outcome):
                    await self.check_held_calendar(target, outcome)

    async def check_held_calendar(self, target, outcome):
        from custom_components.vestahome.note_playground import STORAGE_KEY

        hass, owner, _ = self.fixture()
        note = NS(visibility_epoch=0, native_schedule_visibility=AsyncMock(return_value=(True, 0)))
        hass.data[STORAGE_KEY] = note
        entered, release = threading.Event(), threading.Event()
        loop_thread = threading.get_ident()
        from custom_components.vestahome.native_projection import schedule_occurrences

        def blocked(*args):
            self.assertNotEqual(threading.get_ident(), loop_thread)
            entered.set()
            if not release.wait(3):
                raise AssertionError("Synthetic projection was not released")
            return schedule_occurrences(*args)

        start = datetime(2026, 11, 25, tzinfo=UTC)
        with self.assertRaisesRegex(LibraryError, "native_projection_unavailable"):
            await calendar_events(hass, target, start, start + timedelta(days=367))
        with patch(
            "custom_components.vestahome.native_projection.schedule_occurrences",
            side_effect=blocked,
        ):
            task = asyncio.create_task(
                calendar_events(hass, target, start, start + timedelta(days=1))
            )
            try:
                deadline = time.monotonic() + 3
                while not entered.is_set():
                    self.assertLess(time.monotonic(), deadline)
                    await asyncio.sleep(0.001)
                # This executes on the loop while actual expansion is retained.
                self.assertFalse(task.done())
                if outcome == "cancelled":
                    task.cancel()
                    with self.assertRaises(asyncio.CancelledError):
                        await task
                elif target == NOTE_HISTORY_TARGET:
                    note.visibility_epoch += 1
                else:
                    owner._stop_task = object()
            finally:
                release.set()
            if outcome == "retired":
                with self.assertRaises(NativeScopeChanged):
                    await task

    async def test_overlapping_status_reads_share_one_worker_but_never_completed_evidence(self):
        hass, owner, row = self.fixture()
        row["local"] = "2100-01-01T12:00"
        release = asyncio.Event()
        entered = asyncio.Event()
        reads = 0

        async def held(function):
            nonlocal reads
            reads += 1
            entered.set()
            await release.wait()
            return await self.worker(function)

        owner.service._read = held
        first = asyncio.create_task(NativeRead(hass).schedule_status("virtual"))
        await entered.wait()
        second = asyncio.create_task(NativeRead(hass).schedule_status("virtual"))
        await asyncio.sleep(0)
        first.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await first
        release.set()
        self.assertIsNotNone((await second)[0])
        self.assertEqual(reads, 1)
        await NativeRead(hass).schedule_status("virtual")
        self.assertEqual(reads, 2)
        await asyncio.sleep(0)
        self.assertNotIn("vestahome_native_schedule_wave", hass.data)

    async def test_status_is_paused_only_for_nonempty_entirely_paused_public_target(self):
        hass, owner, base = self.fixture()
        store = owner.service._schedules
        paused = dict(base, state="paused")
        other = dict(base, id="other", target_id="other", local="2100-01-01T12:00")
        secret = dict(base, id="private", ownership={"private": True})
        for rows, expected in (
            ([], False),
            ([dict(secret, state="paused")], False),
            ([paused, secret, other], True),
            ([dict(base, id="earlier", state="missed"), paused], True),
            ([dict(base, id="claimed", state="claimed"), paused], False),
            ([paused, dict(base, id="pending", state="uncertain")], False),
            ([dict(base, id="overdue", local="2000-01-01T12:00"), paused], False),
        ):
            with self.subTest(states=[row["state"] for row in rows]):
                store.snapshot = lambda rows=rows: dict(state="ready", entries=rows)
                self.assertEqual(
                    await NativeRead(hass).schedule_status("virtual"), (None, expected, None)
                )
        store.snapshot = lambda: dict(state="ready", entries=[paused, other])
        paused_status, active_status = await asyncio.gather(
            NativeRead(hass).schedule_status("virtual"), NativeRead(hass).schedule_status("other")
        )
        self.assertEqual(paused_status, (None, True, None))
        self.assertEqual(active_status, (datetime(2100, 1, 1, 12, tzinfo=UTC), False, None))

    async def test_current_public_minute_and_next_due_are_independent(self):
        hass, owner, current = self.fixture()
        later = dict(current, id="later", local="2026-11-25T12:05")
        start = datetime(2026, 11, 25, 12, tzinfo=UTC)
        upcoming = start + timedelta(minutes=5)
        data = dict(state="ready", entries=[later, current])
        owner.service._schedules.snapshot = lambda: data
        read = NativeRead(hass)
        with patch("custom_components.vestahome.native_read.datetime") as clock:
            for seconds in (0, 15, 59, 60):
                clock.now.return_value = start + timedelta(seconds=seconds)
                expected = (upcoming if seconds else start, False, start if seconds < 60 else None)
                self.assertEqual(await read.schedule_status("virtual"), expected)
            clock.now.return_value = start + timedelta(seconds=15)
            current["ownership"] = {"private": True}
            self.assertEqual(await read.schedule_status("virtual"), (upcoming, False, None))
            data["entries"] = [later]
            self.assertEqual(await read.schedule_status("virtual"), (upcoming, False, None))

    async def test_note_status_combines_targets_and_checks_visibility_before_and_after_read(self):
        from custom_components.vestahome.domain.assistant_playground import (
            VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
        )
        from custom_components.vestahome.note_playground import STORAGE_KEY

        hass, owner, base = self.fixture()
        note = NS(visibility_epoch=1)
        note.native_schedule_visibility = AsyncMock(return_value=(True, 1))
        hass.data[STORAGE_KEY] = note
        board = dict(base, target_id=VIRTUAL_NOTE_PLAYBACK_TARGET_ID, state="paused")
        rotation = dict(board, id="rotation")
        state = dict(state="ready", entries=[rotation], note_entries=[board])
        owner.service._schedules.snapshot = lambda: state
        read = NativeRead(hass)
        with patch.object(owner.service, "_read", wraps=owner.service._read) as worker:
            primary, secondary = await asyncio.gather(
                read.board_schedule_status("virtual"),
                read.board_schedule_status(NOTE_HISTORY_TARGET),
            )
        worker.assert_awaited_once()
        self.assertEqual(primary, (True, None, None, False, None))
        self.assertEqual(secondary, (True, (note, 1), None, True, None))
        rotation.update(state="active", local="2100-01-01T12:00")
        self.assertEqual(
            (await read.board_schedule_status(NOTE_HISTORY_TARGET))[2:],
            (datetime(2100, 1, 1, 12, tzinfo=UTC), False, None),
        )
        with patch("custom_components.vestahome.native_read.datetime") as clock:
            start = datetime(2100, 1, 1, 12, tzinfo=UTC)
            clock.now.return_value = start + timedelta(seconds=15)
            self.assertEqual(
                (await read.board_schedule_status(NOTE_HISTORY_TARGET))[2:], (None, False, start)
            )
        rotation["ownership"] = {"private": True}
        self.assertEqual(
            (await read.board_schedule_status(NOTE_HISTORY_TARGET))[2:], (None, True, None)
        )

        async def changed(function):
            result = await self.worker(function)
            note.visibility_epoch = 2
            return result

        owner.service._read = changed
        with self.assertRaises(NativeScopeChanged):
            await read.board_schedule_status(NOTE_HISTORY_TARGET)
        note.native_schedule_visibility.return_value = False, 2
        owner.service._read = AsyncMock(side_effect=AssertionError("hidden Note read"))
        self.assertEqual(
            await read.board_schedule_status(NOTE_HISTORY_TARGET),
            (False, (note, 2), None, False, None),
        )

    async def test_status_wave_rejects_scope_retired_while_projecting(self):
        hass, owner, row = self.fixture()
        row["local"] = "2100-01-01T12:00"

        async def retire(function):
            result = await self.worker(function)
            owner._stop_task = object()
            return result

        owner.service._read = retire
        with self.assertRaises(ValueError):
            await NativeRead(hass).schedule_status("virtual")

    async def test_failed_wave_is_not_cached_or_replayed(self):
        hass, owner, row = self.fixture()
        row["local"] = "2100-01-01T12:00"

        async def failed(_function):
            raise OSError("Synthetic read failure")

        owner.service._read = failed
        with self.assertRaises(OSError):
            await NativeRead(hass).schedule_status("virtual")
        owner.service._read = self.worker
        self.assertIsNotNone((await NativeRead(hass).schedule_status("virtual"))[0])

    async def test_single_board_does_not_parse_unrelated_schedule_dates(self):
        from custom_components.vestahome.native_projection import instant

        hass, owner, row = self.fixture()
        row["local"] = "2100-01-01T12:00"
        other = [dict(row, id=str(index), target_id="other") for index in range(100)]
        store = owner.service._schedules

        def scoped(targets, *, status):
            self.assertTrue(status)
            return dict(
                state="ready",
                entries=[entry for entry in [row, *other] if entry["target_id"] in targets],
            )

        with (
            patch.object(store, "snapshot", side_effect=AssertionError("full schedule read")),
            patch.object(store, "read_native_targets", side_effect=scoped) as read,
            patch("custom_components.vestahome.native_projection.instant", wraps=instant) as parse,
        ):
            self.assertIsNotNone((await NativeRead(hass).schedule_status("virtual"))[0])
            read.assert_called_once_with({"virtual": "virtual"}, status=True)
            self.assertEqual(parse.call_count, 1)

    async def test_late_unprojected_target_starts_fresh_work(self):
        hass, owner, row = self.fixture()
        row["local"] = "2100-01-01T12:00"
        other = dict(row, id="other", target_id="other")
        owner.service._schedules.snapshot = lambda: dict(state="ready", entries=[row, other])
        entered, release = asyncio.Event(), asyncio.Event()
        calls = 0

        async def held(function):
            nonlocal calls
            calls += 1
            entered.set()
            await release.wait()
            return await self.worker(function)

        owner.service._read = held
        first = asyncio.create_task(NativeRead(hass).schedule_status("virtual"))
        await entered.wait()
        second = asyncio.create_task(NativeRead(hass).schedule_status("other"))
        for _ in range(4):
            await asyncio.sleep(0)
        release.set()
        self.assertIsNotNone((await first)[0])
        self.assertIsNotNone((await second)[0])
        self.assertEqual(calls, 2)

    async def test_new_owner_never_joins_or_retires_an_old_owners_wave(self):
        hass, owner, row = self.fixture()
        row["local"] = "2100-01-01T12:00"
        entered, release = asyncio.Event(), asyncio.Event()

        async def held(function):
            entered.set()
            await release.wait()
            return await self.worker(function)

        owner.service._read = held
        old = asyncio.create_task(NativeRead(hass).schedule_status("virtual"))
        await entered.wait()
        _other, replacement, fresh = self.fixture()
        fresh["local"] = "2101-01-01T12:00"
        hass.data["vestahome_library"] = replacement
        current, _, _ = await NativeRead(hass).schedule_status("virtual")
        self.assertEqual(current.year, 2101)
        release.set()
        with self.assertRaises(ValueError):
            await old
        self.assertEqual((await NativeRead(hass).schedule_status("virtual"))[0].year, 2101)

    async def test_private_metadata_filter_and_target_are_preserved_in_worker(self):
        hass, owner, row = self.fixture()
        secret = dict(
            row, id="private", ownership={"private": True}, message="synthetic private payload"
        )
        owner.service._schedules.snapshot = lambda: dict(
            state="ready", store_id="local", entries=[row, secret]
        )
        owner.service.attribution_store = NS(
            snapshot=lambda: (
                ("local", "schedule_creator", "private", "synthetic_native_actor"),
                ("another-store", "schedule_creator", "one", "synthetic_native_actor"),
            )
        )
        start = datetime(2026, 11, 25, tzinfo=UTC)
        events = await calendar_events(hass, "virtual", start, start + timedelta(days=1))
        self.assertEqual(len(events), 2)
        self.assertNotIn("synthetic private payload", str(events))
        self.assertIsNone(next(event for event in events if event["private"])["author"])
        self.assertIsNone(next(event for event in events if not event["private"])["author"])
        self.assertEqual(
            await calendar_events(hass, "another", start, start + timedelta(days=1)), []
        )
        with self.assertRaises(ValueError):
            await calendar_events(hass, "virtual", start, start + timedelta(days=367))

    async def test_captured_read_refuses_owner_service_backup_and_binding_replacement(self):
        for change in ("owner", "service", "backup", "schedules", "library", "rotations"):
            hass, owner, _ = self.fixture()
            read = NativeRead(hass)
            if change == "owner":
                hass.data["vestahome_library"] = object()
            elif change == "service":
                owner.service = object()
            elif change == "backup":
                owner.service.backup_paused = True
            else:
                setattr(owner, "connected_" + change, object())
            with self.assertRaises(ValueError):
                await read.schedules(active_for={"virtual"})
