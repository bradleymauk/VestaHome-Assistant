"""Corrupt-ledger admission and finite-calendar completion, with no real providers."""

import asyncio
import json
import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from test_note_schedule_failures import synthetic_clock
from test_scheduling import NOW, definition, request

from custom_components.vestahome import content_backup
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.scheduling import (
    ScheduleError,
    next_local,
    recurrence_settlement,
)
from custom_components.vestahome.library_repository import SqliteLibrary
from custom_components.vestahome.library_service import LibraryService
from custom_components.vestahome.schedule_runtime import ScheduleRuntime
from custom_components.vestahome.schedule_store import ScheduleStore
from tests.test_animation_player import SocketFreeTestLoop


class ScheduleHardeningTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory(prefix="vestahome-schedule-hardening-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.store = ScheduleStore(self.root / "schedules.sqlite3")
        self.store.initialize()

    def create(self, *, local="2026-10-19T12:01", repeat="daily"):
        value = request(
            self.store.snapshot(),
            id="00000000-0000-0000-0000-000000000861",
            definition=definition(local=local, repeat=repeat),
        )
        self.store.mutate(value, NOW, "UTC")
        return value

    def test_invalid_singleton_refuses_reads_claims_and_mutations_without_repair(self):
        descriptor = self.create()
        state = self.store.snapshot()
        change = request(state, "quiet", quiet={**state["quiet"], "enabled": True})
        for singleton in (0, 2, -1):
            with closing(sqlite3.connect(self.store.path, autocommit=True)) as connection:
                connection.execute("PRAGMA ignore_check_constraints=ON")
                connection.execute("UPDATE state SET singleton=?", (singleton,))
            original = self.store.path.read_bytes()
            for operation in (
                self.store.snapshot,
                lambda: self.store.claim(descriptor["id"], 1),
                lambda: self.store.mutate(change, NOW, "UTC"),
            ):
                with self.assertRaisesRegex(ScheduleError, "invalid_schedule_store"):
                    operation()
                self.assertEqual(self.store.path.read_bytes(), original)

    def test_save_refuses_zero_affected_rows_and_transaction_preserves_original(self):
        value = self.store.snapshot()
        value.pop("state")
        original = self.store.path.read_bytes()
        with closing(sqlite3.connect(self.store.path, autocommit=True)) as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute("DELETE FROM state")
            with self.assertRaisesRegex(ScheduleError, "invalid_schedule_store"):
                self.store._save(connection, value)
            connection.execute("ROLLBACK")
        self.assertEqual(self.store.path.read_bytes(), original)

    def test_corrupt_singleton_cannot_be_sealed_into_a_four_store_backup(self):
        library = SqliteLibrary(self.root / "library.sqlite3")
        library.database.create()
        with closing(sqlite3.connect(self.store.path, autocommit=True)) as connection:
            connection.execute("PRAGMA ignore_check_constraints=ON")
            connection.execute("UPDATE state SET singleton=2")
        destination = self.root / "backup"
        with self.assertRaises(content_backup.BackupError):
            content_backup.backup(self.root, destination)
        self.assertFalse(destination.exists())

    def test_next_recurrence_exhausts_only_after_the_final_representable_occurrence(self):
        for repeat, local, now, expected in (
            ("daily", "9999-12-31T12:01", NOW, None),
            ("weekly", "9999-12-25T12:01", NOW, None),
            ("daily", "9999-12-30T12:01", NOW, "9999-12-31T12:01"),
            ("weekly", "9999-12-24T12:01", NOW, "9999-12-31T12:01"),
            ("daily", "9999-12-30T12:01", datetime(9999, 12, 31, 23, 59, tzinfo=UTC), None),
        ):
            with self.subTest(repeat=repeat, local=local, now=now):
                self.assertEqual(
                    next_local({"repeat": repeat, "local": local, "zone": "UTC"}, now), expected
                )

    def test_settlement_retains_elapsed_first_fold_before_the_repeated_local_time(self):
        timezone = synthetic_clock()
        row = {"local": "2026-10-24T01:30", "repeat": "daily", "zone": timezone.key}
        now = datetime(2026, 10, 25, 1, 15, tzinfo=UTC)
        with patch("custom_components.vestahome.domain.scheduling.ZoneInfo", return_value=timezone):
            upcoming, elapsed = recurrence_settlement(row, now, delivered=False)
        self.assertEqual(upcoming, "2026-10-26T01:30")
        self.assertEqual(elapsed, ["2026-10-24T01:30", "2026-10-25T01:30"])

    def test_calendar_exhaustion_commits_published_manual_receipt_and_removes_finished_job(self):
        for repeat in ("daily", "weekly"):
            self.create(local="9999-12-31T12:01", repeat=repeat)
            state = self.store.snapshot()
            entry = state["entries"][0]
            manual = request(
                state,
                "publish_now",
                id=entry["id"],
                revision=entry["revision"],
                override_quiet=False,
                confirm=True,
            )
            captured, _ = self.store.claim(
                entry["id"], entry["revision"], manual=True, request=manual
            )
            self.store.finish(captured, "published", NOW)
            completed = ScheduleStore(self.store.path).snapshot()
            self.assertEqual(completed["entries"], [])
            self.assertEqual(completed["receipts"][-1]["outcome"], "published")
            self.assertEqual(
                self.store.claim(entry["id"], entry["revision"], manual=True, request=manual)[0],
                None,
            )

    def test_calendar_exhaustion_retains_uncertain_occurrence_and_allows_explicit_delete(self):
        for outcome in ("interrupted", "delivery_uncertain"):
            self.create(local="9999-12-31T12:01")
            entry = self.store.snapshot()["entries"][0]
            captured, _ = self.store.claim(entry["id"], entry["revision"])
            self.store.finish(captured, outcome, NOW)
            state = ScheduleStore(self.store.path).snapshot()
            final = state["entries"][0]
            self.assertEqual(
                (final["state"], final["reason"], final["repeat"], final["claim"]),
                ("uncertain", outcome, "once", None),
            )
            self.assertEqual(final["message"], entry["message"])
            self.store.mutate(request(state, "delete", id=entry["id"], confirm=True), NOW, "UTC")
            self.assertEqual(self.store.snapshot()["entries"], [])


class ScheduleHardeningRuntimeTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    async def asyncSetUp(self):
        temporary = TemporaryDirectory(prefix="vestahome-schedule-runtime-hardening-")
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.addCleanup(self.pool.shutdown, wait=True)
        self.store = ScheduleStore(root / "schedules.sqlite3")
        self.library = SqliteLibrary(root / "library.sqlite3")
        await self.worker(self.store.initialize)
        await self.worker(self.library.database.create)
        self.service = LibraryService(self.library, self.worker, schedules=self.store)
        self.addAsyncCleanup(self.service.async_close)
        await self.service.async_start()
        self.sends = 0

        async def publish(_message, *, admission=None, **_options):
            if admission:
                admission()
            self.sends += 1

        target = SimpleNamespace(closed=False, virtual=True, async_publish=publish)
        self.runtime = ScheduleRuntime(
            self.service, lambda _: target, lambda: "UTC", clock=lambda: NOW.replace(minute=2)
        )
        self.addAsyncCleanup(self.runtime.close)

    async def worker(self, call):
        future = self.pool.submit(call)
        async with asyncio.timeout(5):
            while not future.done():
                await asyncio.sleep(0.001)
        return future.result()

    async def create(self, *, local="2026-10-19T12:01"):
        state = await self.worker(self.store.snapshot)
        descriptor = request(
            state,
            id="00000000-0000-0000-0000-000000000862",
            definition=definition(local=local, repeat="daily"),
        )
        await self.worker(lambda: self.store.mutate(descriptor, NOW, "UTC"))
        return descriptor

    async def test_corrupt_singleton_never_dispatches_on_tick_or_explicit_publish(self):
        descriptor = await self.create()
        state = await self.worker(self.store.snapshot)

        def corrupt():
            with closing(sqlite3.connect(self.store.path, autocommit=True)) as connection:
                connection.execute("PRAGMA ignore_check_constraints=ON")
                connection.execute("UPDATE state SET singleton=2")

        await self.worker(corrupt)
        for _ in range(2):
            with self.assertRaisesRegex(LibraryError, "invalid_schedule_store"):
                await self.runtime.tick()
        manual = request(
            state,
            "publish_now",
            id=descriptor["id"],
            revision=1,
            override_quiet=False,
            confirm=True,
        )
        with self.assertRaisesRegex(LibraryError, "invalid_schedule_store"):
            await self.runtime.manual(json.dumps(manual))
        self.assertEqual(self.sends, 0)

    async def test_restart_reconciles_final_calendar_claim_without_sending_or_getting_stuck(self):
        descriptor = await self.create(local="9999-12-31T12:01")
        await self.worker(lambda: self.store.claim(descriptor["id"], 1))
        await self.runtime.tick()
        state = await self.worker(self.store.snapshot)
        self.assertEqual(
            (state["entries"][0]["state"], state["entries"][0]["claim"]), ("uncertain", None)
        )
        await self.runtime.tick()
        self.assertEqual(await self.worker(self.store.snapshot), state)
        self.assertEqual(self.sends, 0)
