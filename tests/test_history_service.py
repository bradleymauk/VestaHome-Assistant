"""Shared Library/History workers in disposable stores, without HA or sockets."""

import asyncio
import json
import sqlite3
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from test_history_repository import capture

from custom_components.vestahome import history_backup
from custom_components.vestahome.domain.history import HistoryError
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.publication import PublishStatus
from custom_components.vestahome.gateway_approvals import ApprovalError
from custom_components.vestahome.gateway_commit_fence import CommitFence
from custom_components.vestahome.history_installation import HistoryInstallation
from custom_components.vestahome.history_repository import HistoryRepository
from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.library_host import DATA_KEY, LibraryHost
from custom_components.vestahome.library_installation import InstallationRepository
from custom_components.vestahome.library_repository import SqliteLibrary
from custom_components.vestahome.library_service import LibraryService
from tests.queued_work import assert_queued
from tests.test_animation_player import SocketFreeTestLoop
from tests.test_schedule_authority import production_body


class HistoryServiceTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    async def asyncSetUp(self):
        directory = TemporaryDirectory(prefix="vestahome-history-worker-")
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "library.sqlite3"
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.addCleanup(self.pool.shutdown, wait=True)
        self.calls, self.threads = 0, []
        self.store = SqliteLibrary(self.path)
        self.history = HistoryRepository(self.path.with_name("history.sqlite3"))
        await self.run_worker(self.store.database.create)
        await self.run_worker(self.history.create)
        self.host = LibraryHost(self.store, self.run_worker, history=self.history)
        self.service = self.host.service
        self.addAsyncCleanup(self.service.async_close)

    async def run_worker(self, call):
        self.calls += 1

        def invoke():
            self.threads.append(threading.get_ident())
            return call()

        future = self.pool.submit(invoke)
        while not future.done():
            await asyncio.sleep(0.001)
        return future.result()

    async def wait_thread(self, event):
        async with asyncio.timeout(2):
            while not event.is_set():
                await asyncio.sleep(0.001)

    async def idle(self):
        async with asyncio.timeout(2):
            while self.service._worker is not None:
                await asyncio.sleep(0.001)

    def held(self, method="_before_commit", *, failure=None):
        entered, release = threading.Event(), threading.Event()

        def block(*_args):
            entered.set()
            if not release.wait(3):
                raise RuntimeError("synthetic release timeout")
            if failure is not None:
                raise failure

        return entered, release, patch.object(self.history, method, side_effect=block)

    async def test_host_start_point_reads_and_ack_capture_are_worker_only(self):
        await self.host.async_start()
        self.assertIsNone(self.host.error)
        self.assertIsNone(self.host.history_error)
        self.assertTrue(self.service.history_configured)
        state, summaries = await self.service.async_history_metadata()
        self.assertEqual((state.revision, summaries), (0, ()))
        record = capture()
        saved = await self.service.async_record_history(record, PublishStatus.ACKNOWLEDGED, 0)
        self.assertEqual(await self.service.async_history_get(record.summary.identity, 1), record)
        self.assertEqual((await self.service.async_history_metadata())[0], saved)
        self.assertTrue(all(ident != threading.get_ident() for ident in self.threads))
        self.assertEqual((await self.service.async_get_playground()).revision, 0)
        await self.host.async_stop(None)
        self.assertEqual(self.service.state, "closed")
        reopened = HistoryRepository(self.history._path)
        self.assertEqual((await self.run_worker(reopened.validate_startup)).revision, 1)

    async def test_cancelled_deletion_retains_shared_worker_and_exact_receipt(self):
        await self.host.async_start()
        record = capture()
        state = await self.service.async_record_history(record, PublishStatus.ACKNOWLEDGED, 0)
        request = json.dumps(
            {
                "op": "delete",
                "store_id": state.store_id,
                "revision": "1",
                "operation_id": "00000000-0000-0000-0000-000000000997",
                "identities": [record.summary.identity],
                "confirm": True,
            }
        )
        entered, release, block = self.held()
        with block:
            task = asyncio.create_task(self.service.async_history_request(request))
            try:
                await self.wait_thread(entered)
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
                await assert_queued(self, self.service.async_get_playground())
                self.assertFalse(self.service._worker.cancelled())
            finally:
                release.set()
                await self.idle()
        result = json.loads(await self.service.async_history_request(request))
        self.assertEqual(
            (result["revision"], result["entries"], result["deletion"]["deleted_count"]),
            ("2", [], 1),
        )
        self.assertEqual((await self.service.async_get_playground()).revision, 0)

    async def test_native_websocket_delete_rolls_back_when_admin_is_revoked_before_commit(self):
        await self.host.async_start()
        record = capture()
        state = await self.service.async_record_history(record, PublishStatus.ACKNOWLEDGED, 0)
        root = Path(__file__).parents[1] / "custom_components/vestahome"
        adapter = production_body(
            root / "history_websocket.py",
            "websocket_history",
            dict(
                asyncio=asyncio,
                DATA_KEY=DATA_KEY,
                LEASE="history-test",
                ERRORS={"history_original_missing", "unauthorized"},
                CommitFence=CommitFence,
                ApprovalError=ApprovalError,
                HistoryError=HistoryError,
                LibraryStorageError=LibraryStorageError,
                _RequestLease=production_body(root / "library_websocket.py", "_RequestLease", {}),
            ),
        )
        errors = []
        client = SimpleNamespace(
            user=SimpleNamespace(is_admin=True),
            subscriptions={},
            send_error=lambda _, code, _message: errors.append(code),
            send_result=lambda *_: self.fail("The retired request must not return data."),
        )
        hass = SimpleNamespace(data={DATA_KEY: self.host})
        command = dict(
            op="delete",
            store_id=state.store_id,
            revision=str(state.revision),
            operation_id="00000000-0000-0000-0000-000000000997",
            identities=[record.summary.identity],
            confirm=True,
        )
        entered, release, block = self.held()
        with block:
            task = asyncio.create_task(
                adapter(
                    hass,
                    client,
                    {"id": 1, "type": "vestahome/history", "payload": json.dumps(command)},
                )
            )
            try:
                await self.wait_thread(entered)
                client.user.is_admin = False
            finally:
                release.set()
                await task
        self.assertEqual(errors, ["unauthorized"])
        self.assertEqual(
            await self.service.async_history_get(record.summary.identity, state.revision), record
        )
        with self.assertRaisesRegex(HistoryError, "history_original_missing"):
            await self.service.async_history_request(json.dumps(command | {"original_only": True}))

    async def test_missing_history_is_not_created_and_library_stays_usable(self):
        self.history._path.unlink()
        await self.host.async_start()
        self.assertIsNone(self.host.error)
        self.assertEqual(self.host.history_error, "history_unavailable")
        self.assertEqual(self.service.state, "ready")
        self.assertFalse(self.history._path.exists())
        self.assertEqual((await self.service.async_get_playground()).revision, 0)
        with self.assertRaisesRegex(HistoryError, "history_not_admitted"):
            await self.service.async_history_metadata()
        self.assertEqual(self.service.state, "ready")
        await self.run_worker(self.history.create)
        await self.host.async_start()
        self.assertIsNone(self.host.history_error)

    async def test_future_history_is_preserved_and_does_not_disable_library(self):
        def future_schema():
            with closing(sqlite3.connect(self.history._path, autocommit=True)) as connection:
                connection.execute("PRAGMA user_version=999")

        await self.run_worker(future_schema)
        original = self.history._path.read_bytes()
        await self.host.async_start()
        self.assertEqual(self.host.history_error, "unsupported_history_schema")
        self.assertEqual(self.history._path.read_bytes(), original)
        self.assertEqual((await self.service.async_get_playground()).revision, 0)
        self.assertEqual(self.service.state, "ready")

    async def test_optional_history_never_creates_a_path_or_submits_a_worker(self):
        service = LibraryService(self.store, self.run_worker)
        self.addAsyncCleanup(service.async_close)
        await service.async_start()
        calls = self.calls
        self.assertFalse(service.history_configured)
        with self.assertRaisesRegex(HistoryError, "history_not_configured"):
            await service.async_start_history()
        self.assertEqual(self.calls, calls)
        self.assertEqual(service.state, "ready")

    async def test_typed_rejections_and_stale_reads_preserve_library_readiness(self):
        await self.host.async_start()
        record = capture()
        for status in (PublishStatus.FAILED, PublishStatus.UNCERTAIN, "acknowledged"):
            with self.assertRaisesRegex(HistoryError, "unconfirmed_history"):
                await self.service.async_record_history(record, status, 0)
        with self.assertRaises(LibraryError):
            await self.service.async_record_history({}, PublishStatus.ACKNOWLEDGED, 0)
        await self.service.async_record_history(record, PublishStatus.ACKNOWLEDGED, 0)
        with self.assertRaisesRegex(HistoryError, "stale_history"):
            await self.service.async_history_get(record.summary.identity, 0)
        self.assertEqual(self.service.state, "ready")

    async def test_cancelled_capture_holds_shared_gate_until_commit_finishes(self):
        await self.host.async_start()
        record = capture()
        entered, release, block = self.held()
        with block:
            task = asyncio.create_task(
                self.service.async_record_history(record, PublishStatus.ACKNOWLEDGED, 0)
            )
            try:
                await self.wait_thread(entered)
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
                before = self.calls
                for operation in (
                    self.service.async_history_metadata,
                    self.service.async_get_playground,
                    self.service.async_start_history,
                ):
                    await assert_queued(self, operation())
                self.assertEqual(self.calls, before)
                self.assertFalse(self.service._worker.cancelled())
            finally:
                release.set()
                await self.idle()
        self.assertEqual(await self.service.async_history_get(record.summary.identity, 1), record)

    async def test_shutdown_timeout_and_cancelled_waiter_retain_atomic_commit(self):
        await self.host.async_start()
        record = capture(source="playground")
        entered, release, block = self.held()
        with block:
            task = asyncio.create_task(self.service.async_publish_with_history(record, 0, 0))
            try:
                await self.wait_thread(entered)
                with self.assertRaisesRegex(LibraryStorageError, "library_shutdown_incomplete"):
                    await self.service.async_close(timeout=0.01)
                stopping = asyncio.create_task(self.service.async_close())
                await asyncio.sleep(0)
                stopping.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await stopping
                with self.assertRaisesRegex(LibraryStorageError, "library_closed"):
                    await self.service.async_history_metadata()
                self.assertFalse(self.service._worker.done())
            finally:
                release.set()
                await task
                await self.service.async_close()
        self.assertEqual(self.service.state, "closed")
        self.assertEqual((await self.run_worker(self.store.get_playground)).revision, 1)
        self.assertEqual((await self.run_worker(self.history.list_metadata))[1], (record.summary,))

    async def test_lost_atomic_reply_can_be_explicitly_reconciled_on_same_service(self):
        await self.host.async_start()
        record = capture(source="playground")
        with patch.object(self.history, "_after_commit", side_effect=OSError("private content")):
            with self.assertRaisesRegex(HistoryError, "history_unavailable"):
                await self.service.async_publish_with_history(record, 0, 0)
        self.assertEqual(self.service.state, "ready")
        self.assertEqual((await self.service.async_publish_with_history(record, 0, 0)).revision, 1)
        self.assertEqual((await self.service.async_history_metadata())[0].revision, 1)

    async def test_cancelled_start_is_retained_and_shared_stop_drains_admission(self):
        await self.service.async_start()
        entered, release = threading.Event(), threading.Event()
        validate = self.history.validate_startup

        def held_start():
            entered.set()
            if not release.wait(3):
                raise RuntimeError("synthetic release timeout")
            return validate()

        with patch.object(self.history, "validate_startup", side_effect=held_start):
            task = asyncio.create_task(self.service.async_start_history())
            try:
                await self.wait_thread(entered)
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
                with self.assertRaisesRegex(LibraryStorageError, "library_shutdown_incomplete"):
                    await self.service.async_close(timeout=0.01)
            finally:
                release.set()
                await self.service.async_close()
        self.assertEqual(self.service.state, "closed")

    async def test_detached_history_failure_is_consumed_and_library_remains_ready(self):
        await self.host.async_start()
        entered, release, block = self.held(failure=OSError("private history content"))
        unhandled = []
        loop = asyncio.get_running_loop()
        previous = loop.get_exception_handler()
        loop.set_exception_handler(lambda _loop, context: unhandled.append(context))
        try:
            with block:
                task = asyncio.create_task(
                    self.service.async_record_history(capture(), PublishStatus.ACKNOWLEDGED, 0)
                )
                try:
                    await self.wait_thread(entered)
                    task.cancel()
                    with self.assertRaises(asyncio.CancelledError):
                        await task
                finally:
                    release.set()
                    await self.idle()
            self.assertEqual(unhandled, [])
            self.assertEqual(self.service.state, "ready")
            self.assertEqual((await self.service.async_history_metadata())[0].revision, 0)
        finally:
            loop.set_exception_handler(previous)

    async def test_installation_selector_is_resolved_only_on_worker(self):
        service = LibraryService(
            InstallationRepository(self.path), self.run_worker, history=self.history
        )
        self.addAsyncCleanup(service.async_close)
        await service.async_start()
        await service.async_start_history()
        record = capture(source="playground")
        self.assertEqual((await service.async_publish_with_history(record, 0, 0)).revision, 1)
        self.assertEqual((await service.async_history_metadata())[1], (record.summary,))

    async def test_registered_history_owner_admits_and_publishes_on_same_worker(self):
        history = HistoryInstallation(self.path.with_name("registered.sqlite3"))
        await self.run_worker(history.initialize)
        host = LibraryHost(InstallationRepository(self.path), self.run_worker, history=history)
        self.addAsyncCleanup(host.service.async_close)
        await host.async_start()
        self.assertIsNone(host.history_error)
        record = capture(source="playground")
        self.assertEqual((await host.service.async_publish_with_history(record, 0, 0)).revision, 1)
        self.assertEqual(await host.service.async_history_get(record.summary.identity, 1), record)

    async def test_cancelled_backup_keeps_shared_worker_and_shutdown_drains_bundle(self):
        history = HistoryInstallation(self.path.with_name("registered.sqlite3"))
        await self.run_worker(history.initialize)
        host = LibraryHost(InstallationRepository(self.path), self.run_worker, history=history)
        self.addAsyncCleanup(host.service.async_close)
        await host.async_start()
        destination = self.path.with_name("backup")
        entered, release = threading.Event(), threading.Event()

        def hold(_directory, name):
            if name == "library.sqlite3":
                entered.set()
                if not release.wait(3):
                    raise RuntimeError("synthetic release timeout")

        with patch.object(history_backup, "_copied", side_effect=hold):
            task = asyncio.create_task(host.service.async_backup_history(str(destination)))
            try:
                await self.wait_thread(entered)
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
                await assert_queued(self, host.service.async_history_metadata())
                with self.assertRaisesRegex(LibraryStorageError, "library_shutdown_incomplete"):
                    await host.service.async_close(timeout=0.01)
                self.assertFalse(host.service._worker.cancelled())
            finally:
                release.set()
                await host.service.async_close()
        self.assertEqual(host.service.state, "closed")
        result = await self.run_worker(lambda: history_backup.validate_backup(destination))
        self.assertEqual((result.history.revision, result.current.revision), (0, 0))

    async def test_wrong_loop_and_unstarted_service_never_submit_history_work(self):
        before = self.calls
        with self.assertRaisesRegex(LibraryStorageError, "library_not_ready"):
            await self.service.async_start_history()
        self.assertEqual(self.calls, before)
        await self.host.async_start()
        before = self.calls
        with patch.object(asyncio, "get_running_loop", return_value=object()):
            with self.assertRaisesRegex(LibraryStorageError, "library_wrong_loop"):
                await self.service.async_history_metadata()
        self.assertEqual(self.calls, before)

    async def test_unexpected_worker_failure_is_redacted_and_requires_readmission(self):
        await self.host.async_start()
        with patch.object(
            self.history, "_before_commit", side_effect=RuntimeError("private synthetic payload")
        ):
            with self.assertRaisesRegex(LibraryStorageError, "^library_unavailable$"):
                await self.service.async_record_history(capture(), PublishStatus.ACKNOWLEDGED, 0)
        self.assertEqual(self.service.state, "failed")
        await self.host.async_start()
        self.assertEqual(self.service.state, "ready")
        self.assertEqual((await self.service.async_history_metadata())[0].revision, 0)

    async def test_host_stop_drains_history_write_using_the_existing_single_owner(self):
        await self.host.async_start()
        record = capture()
        entered, release, block = self.held()
        with block:
            task = asyncio.create_task(
                self.service.async_record_history(record, PublishStatus.ACKNOWLEDGED, 0)
            )
            stopping = None
            try:
                await self.wait_thread(entered)
                stopping = asyncio.create_task(self.host.async_stop(None))
                await asyncio.sleep(0)
                self.assertFalse(stopping.done())
                self.assertEqual(self.service.state, "closing")
                self.assertFalse(self.service._worker.cancelled())
            finally:
                release.set()
                await task
                if stopping is not None:
                    await stopping
        self.assertEqual(self.service.state, "closed")
        self.assertIsNone(self.host.error)
        self.assertEqual((await self.run_worker(self.history.list_metadata))[1], (record.summary,))
