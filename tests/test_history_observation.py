"""Observed changes stay distinct from acknowledgements and never republish."""

import asyncio
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from test_history_repository import capture

from custom_components.vestahome.domain.history import HistoryError
from custom_components.vestahome.domain.publication import PublishStatus
from custom_components.vestahome.history_capture import PublishHistory
from custom_components.vestahome.history_repository import SCHEMA_V2, HistoryRepository
from tests.test_animation_player import SocketFreeTestLoop


class ObservationStorageTests(unittest.TestCase):
    def test_matching_read_after_publish_is_quiet_but_external_changes_are_retained(self):
        with TemporaryDirectory(prefix="vestahome-observed-") as name:
            store = HistoryRepository(Path(name) / "history.sqlite3")
            store.create()
            published = store.append(capture(0), PublishStatus.ACKNOWLEDGED, 0)
            self.assertEqual(store.observe(capture(0, source="observed"), 1), published)
            self.assertEqual(store.observe(capture(1, source="observed"), 1).revision, 2)
            self.assertEqual(store.observe(capture(0, source="observed"), 2).revision, 3)

    def test_observation_is_typed_and_cannot_be_claimed_as_acknowledged(self):
        with TemporaryDirectory(prefix="vestahome-observed-") as name:
            path = Path(name) / "history.sqlite3"
            store = HistoryRepository(path)
            store.create()
            record = capture(source="observed")
            state = store.observe(record, 0)
            self.assertEqual(HistoryRepository(path).validate_startup(), state)
            self.assertEqual(store.get(record.summary.identity, 1), record)
            self.assertEqual(store.observe(record, 0), state)
            with self.assertRaisesRegex(HistoryError, "unconfirmed_history"):
                store.append(record, PublishStatus.ACKNOWLEDGED, 1)
            with self.assertRaisesRegex(HistoryError, "invalid_history_observation"):
                store.observe(capture(), 1)

    def test_v2_requires_explicit_upgrade_preserving_existing_deletion_receipt(self):
        with TemporaryDirectory(prefix="vestahome-history-v2-") as name:
            path = Path(name) / "history.sqlite3"
            store = HistoryRepository(path)
            state = store.create()
            record = capture()
            store.append(record, PublishStatus.ACKNOWLEDGED, 0)
            operation = capture().summary.identity
            store.delete(state.store_id, 1, operation, (record.summary.identity,))
            # A real prior schema-two shape, not merely a changed version pragma.
            with closing(sqlite3.connect(path, autocommit=True)) as connection:
                connection.execute("BEGIN")
                connection.execute("ALTER TABLE entries RENAME TO v3_entries")
                connection.execute(SCHEMA_V2[1])
                connection.execute("INSERT INTO entries SELECT * FROM v3_entries")
                connection.execute("DROP TABLE v3_entries")
                connection.execute("PRAGMA user_version=2")
                connection.execute("COMMIT")
            old = HistoryRepository(path)
            self.assertEqual(old.validate_startup().schema_version, 2)
            before = path.read_bytes()
            with self.assertRaisesRegex(HistoryError, "history_upgrade_required"):
                old.observe(capture(source="observed"), 2)
            self.assertEqual(path.read_bytes(), before)
            upgraded = old.upgrade(state.store_id, 2)
            self.assertEqual(upgraded.schema_version, 3)
            self.assertEqual(upgraded.revision, 3)
            replay = old.delete(state.store_id, 1, operation, (record.summary.identity,))
            self.assertEqual(replay[1:], (2, 1))
            old.observe(capture(source="observed"), 3)
            self.assertEqual(HistoryRepository(path).validate_startup().revision, 4)


class ObservationCaptureTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    async def cancelled_capture(self, boundary):
        entered, release = asyncio.Event(), asyncio.Event()
        writes = []

        async def metadata():
            if boundary == "metadata":
                entered.set()
                await release.wait()
            return SimpleNamespace(revision=0), []

        async def observe(record, revision):
            writes.append((record, revision))
            entered.set()
            await release.wait()

        owner = PublishHistory(
            SimpleNamespace(async_history_metadata=metadata, async_observe_history=observe),
            "synthetic",
            lambda: "Synthetic",
            "physical",
        )
        self.addAsyncCleanup(owner.async_close)
        await owner.observed(capture(0).message)
        changed = capture(1).message
        task = asyncio.create_task(owner.observed(changed))
        try:
            async with asyncio.timeout(2):
                await entered.wait()
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            self.assertEqual(owner.status, "failed")
            await owner.observed(changed)
            self.assertEqual(len(writes), 0 if boundary == "metadata" else 1)
        finally:
            release.set()
            if not task.done():
                task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    async def test_cancelled_observation_metadata_does_not_remain_pending_or_retry(self):
        await self.cancelled_capture("metadata")

    async def test_cancelled_observation_write_does_not_remain_pending_or_retry(self):
        await self.cancelled_capture("write")

    async def test_cancelled_older_observation_cannot_replace_newer_saved_feedback(self):
        entered, release = asyncio.Event(), asyncio.Event()
        calls = 0
        saved = []

        async def metadata():
            nonlocal calls
            calls += 1
            if calls == 1:
                entered.set()
                await release.wait()
            return SimpleNamespace(revision=0), []

        async def observe(record, _revision):
            saved.append(record)

        owner = PublishHistory(
            SimpleNamespace(async_history_metadata=metadata, async_observe_history=observe),
            "synthetic",
            lambda: "Synthetic",
            "physical",
        )
        self.addAsyncCleanup(owner.async_close)
        await owner.observed(capture(0).message)
        task = asyncio.create_task(owner.observed(capture(1).message))
        try:
            async with asyncio.timeout(2):
                await entered.wait()
            await owner.observed(capture(0).message)
            self.assertEqual(owner.status, "saved")
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            self.assertEqual(owner.status, "saved")
            self.assertEqual(len(saved), 1)
        finally:
            release.set()
            if not task.done():
                task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    async def test_initial_unchanged_and_ack_readback_are_quiet_external_change_is_recorded_once(
        self,
    ):
        calls = []

        async def metadata():
            return SimpleNamespace(revision=len(calls)), []

        async def observe(record, revision):
            calls.append((record, revision))

        async def publish(record, status, revision):
            calls.append((record, revision))

        service = SimpleNamespace(
            async_prepare_history_capture=metadata,
            async_history_metadata=metadata,
            async_observe_history=observe,
            async_record_history=publish,
            retain_history_capture=lambda task: None,
        )
        owner = PublishHistory(service, "synthetic", lambda: "Synthetic", "physical")
        a, b = capture(0).message, capture(1).message
        await owner.observed(a)
        await owner.observed(a)
        self.assertEqual(calls, [])
        await owner.observed(b)
        self.assertEqual(calls[-1][0].summary.source, "observed")
        await owner.observed(b)
        self.assertEqual(len(calls), 1)
        await owner.acknowledged(owner.prepare(a))
        await owner.observed(a)
        self.assertEqual(len(calls), 2)
        await owner.observed(b)
        self.assertEqual(len(calls), 3)
        await owner.observed(a, capture=False)
        self.assertEqual(len(calls), 3)
        owner.reset_observation()
        await owner.observed(b)
        self.assertEqual(len(calls), 3)
        await owner.async_close()
        await owner.observed(a)
        self.assertEqual(len(calls), 3)

    async def test_failed_capture_is_separate_from_successful_observation_and_never_retries_a_send(
        self,
    ):
        async def unavailable():
            raise HistoryError("history_upgrade_required")

        owner = PublishHistory(
            SimpleNamespace(async_history_metadata=unavailable),
            "synthetic",
            lambda: "Synthetic",
            "physical",
        )
        await owner.observed(capture(0).message)
        await owner.observed(capture(1).message)
        self.assertEqual(owner.status, "failed")
        await owner.async_close()
