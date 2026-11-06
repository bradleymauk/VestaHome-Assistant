"""Real isolated worker publication captures and bounded History read commands."""

import asyncio
import json
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from custom_components.vestahome.domain.history import HistoryError
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.history_capture import PublishHistory
from custom_components.vestahome.history_installation import HistoryInstallation
from custom_components.vestahome.library_host import LibraryHost
from custom_components.vestahome.library_installation import InstallationRepository
from custom_components.vestahome.library_repository import SqliteLibrary
from tests.queued_work import assert_queued
from tests.test_animation_player import SocketFreeTestLoop


class HistoryPublishTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    async def asyncSetUp(self):
        directory = TemporaryDirectory(prefix="vestahome-publish-test-")
        self.addCleanup(directory.cleanup)
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.addCleanup(self.pool.shutdown, wait=True)
        path = Path(directory.name)
        self.library = SqliteLibrary(path / "library.sqlite3")
        self.history = HistoryInstallation(path / "history.sqlite3")
        await self.worker(self.library.database.create)
        self.host = LibraryHost(self.library, self.worker, history=self.history)
        self.service = self.host.service
        self.addAsyncCleanup(self.service.async_close)
        await self.host.async_start()
        self.message = LogicalMessage([["A"] * 22 for _ in range(6)])

    async def worker(self, call):
        future = self.pool.submit(call)
        while not future.done():
            await asyncio.sleep(0.001)
        return future.result()

    async def request(self, request):
        return json.loads(await self.service.async_history_request(json.dumps(request)))

    async def initialize(self):
        return await self.request({"op": "initialize", "confirm": True})

    def publisher(self, source="physical", name=lambda: "Synthetic target"):
        result = PublishHistory(
            self.service,
            "synthetic-target",
            name,
            source,
            clock=lambda: datetime(2026, 10, 18, 12, tzinfo=UTC),
        )
        self.addAsyncCleanup(result.async_close)
        return result

    async def test_admitted_physical_ack_is_captured_while_host_stop_fences_external_work(self):
        await self.initialize()
        publisher = self.publisher()
        capture = publisher.prepare(self.message)
        entered, acknowledge = asyncio.Event(), asyncio.Event()

        async def admitted():
            self.service.begin_publication_history()
            entered.set()
            try:
                await acknowledge.wait()
                self.assertTrue(await publisher.acknowledged(capture))
            finally:
                self.service.end_publication_history()

        task = asyncio.create_task(admitted())
        await entered.wait()
        stop = asyncio.create_task(self.host.async_stop(None))
        try:
            await asyncio.sleep(0)
            self.assertEqual(self.service.state, "closing")
            self.assertFalse(stop.done())
        finally:
            acknowledge.set()
            await task
            await stop
        self.assertEqual(publisher.status, "saved")
        self.assertEqual(self.service.state, "closed")

    async def test_explicit_initialize_then_virtual_publication_is_one_captured_commit(self):
        page = await self.initialize()
        publisher = self.publisher("playground")
        capture = publisher.prepare(self.message)
        current = await publisher.async_virtual(capture, 0)
        self.assertEqual((current.revision, publisher.status), (1, "saved"))
        page = await self.request({"op": "list"})
        self.assertEqual(page["revision"], "1")
        self.assertNotIn("message", page["entries"][0])
        point = await self.request(
            {
                "op": "get",
                "identity": page["entries"][0]["id"],
                "store_id": page["store_id"],
                "revision": page["revision"],
            }
        )
        self.assertEqual(point["record"]["message"], json.loads(self.message.to_json()))
        self.assertEqual(point["record"]["source"], "playground")
        self.assertEqual(self.library.database._path.exists(), True)

    async def test_first_virtual_publication_initializes_history_without_a_separate_setup_step(
        self,
    ):
        self.assertFalse(self.history._store._path.exists())
        self.assertFalse(self.history._marker.exists())
        publisher = self.publisher("playground")
        current = await publisher.async_virtual(publisher.prepare(self.message), 0)
        self.assertEqual((current.revision, publisher.status), (1, "saved"))
        page = await self.request({"op": "list"})
        self.assertEqual(len(page["entries"]), 1)

    async def test_first_owned_virtual_capture_needs_no_pairing_and_commits_current_with_history(
        self,
    ):
        directory = self.library.database._path.parent / "owned"
        installation = InstallationRepository(directory / "library.sqlite3", connected_fresh=True)
        history = HistoryInstallation(directory / "history.sqlite3")
        host = LibraryHost(installation, self.worker, history=history)
        self.addAsyncCleanup(host.service.async_close)
        await host.async_start()
        publisher = PublishHistory(
            host.service, "virtual", lambda: "Synthetic Playground", "playground"
        )
        self.addAsyncCleanup(publisher.async_close)
        current = await publisher.async_virtual(publisher.prepare(self.message), 0)
        self.assertEqual((current.revision, publisher.status), (1, "saved"))
        metadata, entries = await host.service.async_history_metadata()
        self.assertEqual((metadata.revision, len(entries)), (1, 1))

    async def test_missing_history_blocks_virtual_current_without_empty_fallback(self):
        await self.initialize()
        await self.worker(self.history._store._path.unlink)
        await self.worker(self.history._marker.unlink)
        publisher = self.publisher("playground")
        with self.assertRaises(HistoryError):
            await publisher.async_virtual(publisher.prepare(self.message), 0)
        self.assertEqual(publisher.status, "failed")
        self.assertEqual((await self.service.async_get_playground()).revision, 0)
        self.assertFalse(self.history._store._path.exists())

    async def test_physical_ack_captures_submission_and_admission_label_not_later_edits(self):
        await self.initialize()
        label = ["Original name"]
        publisher = self.publisher(name=lambda: label[0])
        capture = publisher.prepare(self.message)
        label[0] = "Later name"
        self.assertTrue(await publisher.acknowledged(capture))
        page = await self.request({"op": "list"})
        self.assertEqual(page["entries"][0]["target_name"], "Original name")
        self.assertEqual(publisher.status, "saved")
        self.assertEqual((await self.service.async_get_playground()).revision, 0)

    async def test_physical_history_failure_is_safe_local_outcome_never_provider_io(self):
        await self.worker(lambda: self.history._marker.write_bytes(b"Interrupted initialization"))
        publisher = self.publisher()
        result = await publisher.acknowledged(publisher.prepare(self.message))
        self.assertFalse(result)
        self.assertEqual(publisher.status, "failed")
        self.assertEqual(self.service.state, "ready")
        self.assertFalse(self.history._store._path.exists())

    async def test_failed_or_uncertain_sends_cannot_append_through_prepare_or_reads(self):
        await self.initialize()
        publisher = self.publisher()
        publisher.prepare(self.message)
        for _ in range(3):
            self.assertEqual((await self.request({"op": "list"}))["entries"], [])
        self.assertEqual(publisher.status, "idle")

    async def test_stale_store_revision_or_unknown_point_never_transfers_another_record(self):
        await self.initialize()
        publisher = self.publisher()
        await publisher.acknowledged(publisher.prepare(self.message))
        page = await self.request({"op": "list"})
        request = {
            "op": "get",
            "identity": page["entries"][0]["id"],
            "store_id": page["store_id"],
            "revision": "1",
        }
        for changes in ({"revision": "0"}, {"store_id": "00000000-0000-0000-0000-000000000001"}):
            with self.assertRaisesRegex(HistoryError, "stale_history"):
                await self.request({**request, **changes})

    async def test_unconfirmed_initialize_duplicate_fields_and_write_commands_are_rejected(self):
        for request in (
            {"op": "initialize"},
            {"op": "initialize", "confirm": 1},
            {"op": "append"},
            {"op": "list", "message": "private"},
        ):
            with self.assertRaisesRegex(HistoryError, "invalid_history_request"):
                await self.request(request)
        for payload in ('{"op":"list","op":"initialize"}', "X" * 8193, '"private"'):
            with self.assertRaisesRegex(HistoryError, "invalid_history_request"):
                await self.service.async_history_request(payload)
        self.assertFalse(self.history._store._path.exists())

    async def test_rejected_reinitialization_preserves_admitted_store(self):
        await self.initialize()
        with self.assertRaisesRegex(HistoryError, "history_already_exists"):
            await self.initialize()
        self.assertEqual((await self.request({"op": "list"}))["entries"], [])

    async def test_pending_physical_capture_retains_worker_when_waiter_is_cancelled(self):
        await self.initialize()
        publisher = self.publisher()
        entered, release = threading.Event(), threading.Event()

        def hold(_connection):
            entered.set()
            if not release.wait(3):
                raise RuntimeError("synthetic timeout")

        with patch.object(self.history._store, "_before_commit", side_effect=hold):
            task = publisher.acknowledged(publisher.prepare(self.message))

            async def wait():
                return await asyncio.shield(task)

            caller = asyncio.create_task(wait())
            try:
                async with asyncio.timeout(2):
                    while not entered.is_set():
                        await asyncio.sleep(0.001)
                caller.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await caller
                self.assertFalse(task.cancelled())
                await assert_queued(self, self.service.async_history_metadata())
            finally:
                release.set()
                await task
        self.assertEqual(publisher.status, "saved")
        self.assertEqual((await self.request({"op": "list"}))["revision"], "1")

    async def test_bad_label_and_presentation_failure_do_not_lose_ack_capture(self):
        await self.initialize()
        publisher = self.publisher(name=lambda: "bad\nname")
        publisher.notify = lambda: (_ for _ in ()).throw(RuntimeError("private callback"))
        await publisher.acknowledged(publisher.prepare(self.message))
        page = await self.request({"op": "list"})
        self.assertEqual(page["entries"][0]["target_name"], "Configured board")
        self.assertEqual(publisher.status, "saved")

    async def test_cancelled_observation_retains_admitted_sql_and_never_replays_capture(self):
        await self.initialize()
        publisher = self.publisher()
        await publisher.observed(LogicalMessage.blank())
        entered, release = threading.Event(), threading.Event()

        def hold(_connection):
            entered.set()
            if not release.wait(3):
                raise RuntimeError("Synthetic worker release timeout")

        with patch.object(self.history._store, "_before_commit", side_effect=hold):
            caller = asyncio.create_task(publisher.observed(self.message))
            try:
                async with asyncio.timeout(2):
                    while not entered.is_set():
                        await asyncio.sleep(0.001)
                retained = self.service._worker
                caller.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await caller
                self.assertEqual(publisher.status, "failed")
                self.assertFalse(retained.cancelled())
                await assert_queued(self, self.service.async_history_metadata())
            finally:
                release.set()
                await asyncio.gather(caller, return_exceptions=True)
                async with asyncio.timeout(2):
                    while self.service._worker is not None:
                        await asyncio.sleep(0.001)
        page = await self.request({"op": "list"})
        self.assertEqual(page["revision"], "1")
        self.assertEqual(page["entries"][0]["source"], "observed")
        self.assertEqual(len(page["entries"]), 1)
        await publisher.observed(self.message)
        self.assertEqual((await self.request({"op": "list"}))["revision"], "1")
        self.assertEqual(publisher.status, "failed")
